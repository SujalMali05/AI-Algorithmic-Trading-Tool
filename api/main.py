import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict
from datetime import datetime
import logging
import math
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from fastapi import Depends, FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import pandas as pd
import pytz

from api.schemas import (
    ActionResponse,
    AddFundsRequest,
    AutoTraderConfigSchema,
    AutoTraderConfigUpdate,
    BacktestEquityPoint,
    BacktestRequest,
    BacktestResponse,
    BacktestTradeItem,
    BotActionResponse,
    BotConfigUpdateResponse,
    BotLogEntry,
    BotScanResponse,
    BotStatusResponse,
    BrokerStatusResponse,
    CandleBar,
    ClosePositionRequest,
    ClosePositionResponse,
    ConfluenceSignalDetailItem,
    ConstituentBreadthItem,
    EquityCurvePoint,
    IndexBreadthResponse,
    IndexQuote,
    ManualOrderRequest,
    MarketIndicesResponse,
    MarketSessionResponse,
    OptionChainResponse,
    OptionStrikeRow,
    OrderResponse,
    ParsedPositionNotes,
    PerformanceStatsResponse,
    PortfolioSnapshotResponse,
    PositionResponse,
    StockAnalysisResponse,
    StockCandlesResponse,
    StockPriceResponse,
    TradingEnvironmentSummary,
)
from api.ws_manager import ConnectionManager

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIST_DIR = os.path.join(PROJECT_ROOT, "frontend", "dist")
IST = pytz.timezone("Asia/Kolkata")

VALID_PERIODS = {"1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "ytd", "max"}
VALID_INTERVALS = {
    "1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "1d", "5d", "1wk", "1mo", "3mo"
}

INDEX_SYMBOL_ALIASES: Dict[str, str] = {
    "NIFTY": "^NSEI",
    "NIFTY50": "^NSEI",
    "NIFTY 50": "^NSEI",
    "BANKNIFTY": "^NSEBANK",
    "BANK NIFTY": "^NSEBANK",
    "SENSEX": "^BSESN",
    "VIX": "^INDIAVIX",
    "INDIAVIX": "^INDIAVIX",
    "INDIA VIX": "^INDIAVIX",
}

DEFAULT_INDEX_TARGETS: Dict[str, Tuple[str, str]] = {
    "NIFTY": ("^NSEI", "NIFTY 50"),
    "BANKNIFTY": ("^NSEBANK", "BANK NIFTY"),
    "SENSEX": ("^BSESN", "BSE SENSEX"),
    "VIX": ("^INDIAVIX", "India VIX"),
}

FNO_SPEC_KEYS = {
    "NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX",
    "CRUDEOIL", "GOLD", "SILVER", "NATURALGAS",
}
COMMODITY_SPEC_KEYS = {"CRUDEOIL", "GOLD", "SILVER", "NATURALGAS"}

EXPIRY_PATTERN = re.compile(
    r"Expiry[:\s]+([0-9]{1,2}-[A-Za-z]{3}-[0-9]{4}|[0-9]{4}-[0-9]{2}-[0-9]{2}|[^|\s]+)",
    re.IGNORECASE,
)
LEVERAGE_PATTERN = re.compile(r"\[(MIS\s*\d+x|CNC\s*\d+x)\]", re.IGNORECASE)
BREADTH_PATTERN = re.compile(r"Breadth\s+([^|]+)", re.IGNORECASE)


# ════════════════════════════════════════════════════════
# MODULE-LEVEL SINGLETONS (Initialized lazily / in lifespan)
# ════════════════════════════════════════════════════════

auto_trader: Any = None
paper_trader: Any = None
data_fetcher: Any = None
broker: Any = None

_env_bots: Dict[str, Any] = {}
_env_pts: Dict[str, Any] = {}
_env_locks: Dict[str, threading.Lock] = {}

_init_lock = threading.Lock()
_bot_lock = threading.Lock()
ws_manager = ConnectionManager()
_ws_broadcast_task: Optional[asyncio.Task] = None

VALID_ENV_IDS = ("main", "10k", "20k", "30k")


def _resolve_env_id(env: Optional[str] = None, x_trading_env: Optional[str] = None) -> str:
    raw = (env or x_trading_env or "main").strip().lower()
    if raw in VALID_ENV_IDS:
        return raw
    return "main"


def _get_env_id(
    env: Optional[str] = Query(default=None, description="Trading environment: main, 10k, 20k, or 30k"),
    x_trading_env: Optional[str] = Header(default=None, alias="X-Trading-Env"),
) -> str:
    return _resolve_env_id(env=env, x_trading_env=x_trading_env)


def _get_env_lock(env_id: str) -> threading.Lock:
    eid = _resolve_env_id(env_id)
    with _init_lock:
        if eid not in _env_locks:
            _env_locks[eid] = threading.Lock()
        return _env_locks[eid]


def _initialize_singletons(env_id: str = "main") -> None:
    """Thread-safe lazy initialization of shared data/broker and per-environment trading engines."""
    global auto_trader, paper_trader, data_fetcher, broker
    eid = _resolve_env_id(env_id)

    if (
        eid in _env_bots
        and eid in _env_pts
        and data_fetcher is not None
        and broker is not None
    ):
        return

    with _init_lock:
        if data_fetcher is None:
            from core.data_fetcher import DataFetcher
            data_fetcher = DataFetcher()

        if broker is None:
            from core.broker_angelone import get_angelone_broker
            broker = get_angelone_broker()

        if eid not in _env_bots:
            from core.auto_trader import AutoTrader
            bot_inst = AutoTrader(env_id=eid, fetcher=data_fetcher)
            _env_bots[eid] = bot_inst
            _env_pts[eid] = bot_inst.paper_trader
            if eid == "main":
                auto_trader = bot_inst
                paper_trader = bot_inst.paper_trader

        if eid not in _env_locks:
            _env_locks[eid] = threading.Lock()


def _get_singletons(env_id: str = "main") -> Tuple[Any, Any, Any, Any]:
    """Return initialized (auto_trader, paper_trader, data_fetcher, broker) for env_id."""
    eid = _resolve_env_id(env_id)
    _initialize_singletons(eid)
    return _env_bots[eid], _env_pts[eid], data_fetcher, broker


# ════════════════════════════════════════════════════════
# SANITIZATION & PARSING HELPERS
# ════════════════════════════════════════════════════════


def _finite_float(value: Any, default: float = 0.0, ndigits: Optional[int] = None) -> float:
    try:
        num = float(value)
        if not math.isfinite(num):
            return default
        return round(num, ndigits) if ndigits is not None else num
    except (TypeError, ValueError):
        return default


def _optional_finite_float(value: Any, ndigits: Optional[int] = 6) -> Optional[float]:
    if value is None:
        return None
    try:
        num = float(value)
        if not math.isfinite(num):
            return None
        return round(num, ndigits) if ndigits is not None else num
    except (TypeError, ValueError):
        return None


def _is_fno_symbol(symbol: str) -> Tuple[bool, str, Optional[float], Optional[str]]:
    """Inspect symbol for F&O contract structure like 'NIFTY 25900 CE'."""
    parts = str(symbol or "").strip().upper().split()
    if len(parts) == 3 and parts[2] in ("CE", "PE") and parts[0] in FNO_SPEC_KEYS:
        try:
            strike_val: Optional[float] = float(parts[1])
        except ValueError:
            strike_val = None
        return True, parts[0], strike_val, parts[2]
    return False, str(symbol or "").strip().upper(), None, None


def _parse_position_notes(symbol: str, notes: str) -> ParsedPositionNotes:
    """
    Parse structured type/expiry/flag/strategy metadata from Position.notes.
    Supports both engine format ('Auto-Trader F&O | ... | Expiry 31-Dec-2026')
    and compact formats ('F&O | NIFTY 25900 CE | Expiry: 01-Dec-2026 | INTRADAY | Auto-Trader').
    """
    notes_str = str(notes or "").strip()
    is_fno_sym, underlying, strike, opt_type = _is_fno_symbol(symbol)
    segments = [seg.strip() for seg in notes_str.split("|") if seg.strip()]

    has_fno_note = any(
        seg.upper() == "F&O" or seg.upper().startswith("AUTO-TRADER F&O")
        for seg in segments
    )
    is_fno = is_fno_sym or has_fno_note
    pos_type = "F&O" if is_fno else "Equity"

    if underlying in COMMODITY_SPEC_KEYS:
        asset_segment = "COMMODITY"
    elif is_fno:
        asset_segment = "INDEX_FNO"
    else:
        asset_segment = "EQUITY"

    expiry: Optional[str] = None
    exp_match = EXPIRY_PATTERN.search(notes_str)
    if exp_match:
        expiry = exp_match.group(1).strip()

    leverage: Optional[str] = None
    lev_match = LEVERAGE_PATTERN.search(notes_str)
    if lev_match:
        raw_lev = re.sub(r"\s+", " ", lev_match.group(1).strip())
        lev_parts = raw_lev.split()
        if len(lev_parts) == 2:
            leverage = f"{lev_parts[0].upper()} {lev_parts[1].lower()}"
        else:
            leverage = raw_lev.upper().replace("X", "x")

    breadth: Optional[str] = None
    breadth_match = BREADTH_PATTERN.search(notes_str)
    if breadth_match:
        breadth = breadth_match.group(1).strip()

    upper_notes = notes_str.upper()
    trade_mode: Optional[str] = None
    if "[INTRADAY]" in upper_notes or any(seg.upper() == "INTRADAY" for seg in segments):
        trade_mode = "INTRADAY"
    elif "[SWING]" in upper_notes or any(seg.upper() == "SWING" for seg in segments):
        trade_mode = "SWING"
    elif "MIS " in upper_notes or "[MIS" in upper_notes:
        trade_mode = "INTRADAY"
    elif "CNC" in upper_notes:
        trade_mode = "CNC"

    source: Optional[str] = "Auto-Trader" if "AUTO-TRADER" in upper_notes else (
        "Manual" if notes_str else None
    )

    close_reason: Optional[str] = None
    strategy: Optional[str] = None
    sym_upper = str(symbol or "").strip().upper()
    for seg in segments:
        seg_upper = seg.upper()
        if seg.startswith("Closed:"):
            close_reason = seg.split("Closed:", 1)[1].strip() or None
            continue
        if seg.startswith("Partial Close"):
            if ":" in seg:
                close_reason = seg.split(":", 1)[1].strip() or seg
            continue
        if seg_upper in ("F&O", "EQUITY", "AUTO-TRADER", "INTRADAY", "SWING", sym_upper):
            continue
        if seg_upper.startswith("AUTO-TRADER"):
            continue
        if seg_upper.startswith("EXPIRY"):
            continue
        if seg_upper.startswith("BREADTH "):
            continue
        if seg_upper.startswith("PARTIAL CLOSE"):
            continue
        if seg_upper.startswith("SCORE "):
            continue
        if seg.startswith("[") and seg.endswith("]"):
            continue
        if strategy is None:
            cleaned_strategy = re.sub(r"\[[^\]]+\]", "", seg).strip()
            if cleaned_strategy:
                strategy = cleaned_strategy

    flags: List[str] = []
    if "[NEWS_REVERSAL]" in upper_notes:
        flags.append("NEWS_REVERSAL")
    if "[REVERSAL_GUARDIAN]" in upper_notes:
        flags.append("REVERSAL_GUARDIAN")
    if "[BREAKEVEN_LOCKED]" in upper_notes:
        flags.append("BREAKEVEN_LOCKED")
    if "MIS 3:15 PM" in upper_notes:
        flags.append("MIS_SQUARE_OFF")
    if "STOP LOSS" in upper_notes or "STOP-LOSS" in upper_notes or "TARGET" in upper_notes:
        flags.append("SL_TARGET")
    if "PARTIAL CLOSE" in upper_notes:
        flags.append("PARTIAL_CLOSE")
    if trade_mode == "INTRADAY":
        flags.append("INTRADAY")
    elif trade_mode == "SWING":
        flags.append("SWING")
    elif trade_mode == "CNC":
        flags.append("CNC")
    if leverage:
        flags.append(leverage.replace(" ", "_"))
    if source == "Auto-Trader":
        flags.append("AUTO_TRADER")

    primary_flag = flags[0] if flags else "NORMAL"

    return ParsedPositionNotes(
        type=pos_type,
        segment=asset_segment,
        underlying=underlying,
        strike=strike,
        option_type=opt_type,
        expiry=expiry,
        flag=primary_flag,
        flags=flags,
        trade_mode=trade_mode,
        strategy=strategy,
        source=source,
        leverage=leverage,
        breadth=breadth,
        close_reason=close_reason,
    )


def _serialize_position(pos: Any) -> Dict[str, Any]:
    """Convert core.paper_trader.Position into validated PositionResponse dict."""
    parsed = _parse_position_notes(pos.symbol, pos.notes)
    entry_price = _finite_float(pos.entry_price)
    current_price = _finite_float(pos.current_price)
    stop_loss = _finite_float(pos.stop_loss)
    quantity = int(pos.quantity)
    exit_price = _finite_float(pos.exit_price)

    capital_used = round(entry_price * quantity, 2)
    current_value = round(current_price * quantity, 2)
    risk_at_sl = round(abs(entry_price - stop_loss) * quantity, 2) if stop_loss > 0 else 0.0

    r_multiple = 0.0
    if stop_loss > 0 and abs(entry_price - stop_loss) > 1e-6:
        risk_per_unit = abs(entry_price - stop_loss)
        ref_price = exit_price if pos.status == "CLOSED" and exit_price > 0 else current_price
        pnl_per_unit = (
            ref_price - entry_price
            if str(pos.side).upper() == "LONG"
            else entry_price - ref_price
        )
        r_multiple = round(pnl_per_unit / risk_per_unit, 2)

    lot_size: Optional[int] = None
    lots: Optional[float] = None
    if parsed.type == "F&O":
        try:
            from core.fno_engine import get_exchange_lot_size

            lot_val = int(get_exchange_lot_size(parsed.underlying, parsed.expiry))
            if lot_val > 0:
                lot_size = lot_val
                lots = int(quantity // lot_val) if quantity % lot_val == 0 else None
        except Exception:
            pass

    resp = PositionResponse(
        id=int(pos.id),
        symbol=str(pos.symbol),
        side=str(pos.side),
        quantity=quantity,
        entry_price=entry_price,
        current_price=current_price,
        stop_loss=stop_loss,
        target_1=_finite_float(pos.target_1),
        target_2=_finite_float(pos.target_2),
        target_3=_finite_float(pos.target_3),
        unrealized_pnl=_finite_float(pos.unrealized_pnl, ndigits=2),
        unrealized_pnl_pct=_finite_float(pos.unrealized_pnl_pct, ndigits=2),
        status=str(pos.status),
        entry_time=str(pos.entry_time or ""),
        exit_time=str(pos.exit_time or ""),
        exit_price=exit_price,
        realized_pnl=_finite_float(pos.realized_pnl, ndigits=2),
        grade=str(pos.grade or ""),
        confluence_score=int(pos.confluence_score or 0),
        notes=str(pos.notes or ""),
        is_fno=(parsed.type == "F&O"),
        position_type=parsed.type,
        segment=parsed.segment,
        expiry=parsed.expiry,
        lot_size=lot_size,
        lots=lots,
        trade_mode=parsed.trade_mode,
        flag=parsed.flag,
        flags=parsed.flags,
        strategy=parsed.strategy,
        parsed_notes=parsed,
        capital_used=capital_used,
        current_value=current_value,
        risk_at_sl=risk_at_sl,
        r_multiple=r_multiple,
    )
    return resp.model_dump()


def _classify_order_event(order: Any) -> str:
    notes_lower = str(order.notes or "").lower()
    if "partial" in notes_lower or "target" in notes_lower:
        return "TARGET_BOOKING"
    if "[reversal_guardian]" in notes_lower or "[news_reversal]" in notes_lower:
        return "REVERSAL_EXIT"
    if "stop loss" in notes_lower or "stop-loss" in notes_lower:
        return "BREAKEVEN_EXIT" if "[breakeven_locked]" in notes_lower else "STOP_LOSS_EXIT"
    if "closure" in notes_lower or "closed" in notes_lower:
        return "POSITION_CLOSED"
    return "ORDER_EXECUTED"


def _serialize_order(order: Any) -> Dict[str, Any]:
    is_fno, underlying, _, _ = _is_fno_symbol(order.symbol)
    filled_px = _finite_float(order.filled_price)
    px = _finite_float(order.price)
    eff_px = filled_px if filled_px > 0 else px
    qty = int(order.quantity)

    lot_size: Optional[int] = None
    lots: Optional[float] = None
    if is_fno:
        try:
            from core.fno_engine import get_exchange_lot_size

            lot_val = int(get_exchange_lot_size(underlying))
            if lot_val > 0:
                lot_size = lot_val
                lots = int(qty // lot_val) if qty % lot_val == 0 else None
        except Exception:
            pass

    resp = OrderResponse(
        id=int(order.id),
        symbol=str(order.symbol),
        side=str(order.side),
        order_type=str(order.order_type),
        quantity=qty,
        price=px,
        stop_price=_finite_float(order.stop_price),
        filled_price=filled_px,
        status=str(order.status),
        timestamp=str(order.timestamp or ""),
        fill_timestamp=str(order.fill_timestamp or ""),
        commission=_finite_float(order.commission, ndigits=4),
        notes=str(order.notes or ""),
        is_fno=is_fno,
        lot_size=lot_size,
        lots=lots,
        position_type="F&O" if is_fno else "Equity",
        order_value=round(eff_px * qty, 2),
        event_type=_classify_order_event(order),
    )
    return resp.model_dump()


def _serialize_config(cfg: Any) -> AutoTraderConfigSchema:
    raw = asdict(cfg) if hasattr(cfg, "__dataclass_fields__") else dict(cfg)
    return AutoTraderConfigSchema(**raw)


def _serialize_bot_status(bot: Any) -> BotStatusResponse:
    summary = bot.status_summary
    return BotStatusResponse(
        running=bool(summary.get("running", False)),
        cycles=int(summary.get("cycles", 0)),
        last_scan=str(summary.get("last_scan", "Never")),
        daily_trades=int(summary.get("daily_trades", 0)),
        mode=str(summary.get("mode", bot.config.mode)),
        min_grade=str(summary.get("min_grade", bot.config.min_grade)),
        demo_24_7=bool(summary.get("demo_24_7", bot.config.demo_24_7)),
        market_session=str(bot.get_market_session_mode()),
        config=_serialize_config(bot.config),
    )


def _build_portfolio_snapshot_readonly(
    pt: Any, serialize_open: bool = True
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], int]:
    """
    Compute live portfolio snapshot WITHOUT writing rows to portfolio_history.
    Used by read endpoints and the 2-second WebSocket broadcast loop so SQLite history isn't bloated.
    Returns (snapshot_dict, serialized_open_positions, closed_count).
    """
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cash_val = _finite_float(pt.cash)
    open_pos = pt.get_open_positions()

    with pt._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT quantity, entry_price, exit_price, stop_loss, side, realized_pnl
            FROM positions
            WHERE status = 'CLOSED'
            """
        )
        closed_rows = cursor.fetchall()

    invested = sum(float(p.quantity) * float(p.entry_price) for p in open_pos)
    market_val = sum(float(p.quantity) * float(p.current_price) for p in open_pos)
    unrealized_pnl = sum(float(p.unrealized_pnl) for p in open_pos)
    total_value = cash_val + market_val

    num_closed = len(closed_rows)
    realized_pnl = sum(float(r["realized_pnl"] or 0.0) for r in closed_rows)
    wins = sum(1 for r in closed_rows if float(r["realized_pnl"] or 0.0) > 0)
    win_rate = round((wins / num_closed) * 100, 2) if num_closed > 0 else 0.0

    r_list: List[float] = []
    for r in closed_rows:
        sl = float(r["stop_loss"] or 0.0)
        ep = float(r["entry_price"] or 0.0)
        xp = float(r["exit_price"] or 0.0)
        if sl > 0 and abs(ep - sl) > 1e-6:
            risk = abs(ep - sl)
            pnl_per_share = (xp - ep) if str(r["side"]).upper() == "LONG" else (ep - xp)
            r_list.append(pnl_per_share / risk)
    avg_r_multiple = round(sum(r_list) / len(r_list), 2) if r_list else 0.0

    init_cap = _finite_float(
        pt._get_setting("initial_capital", str(pt.initial_capital)),
        default=float(pt.initial_capital),
    )
    total_pnl = realized_pnl + unrealized_pnl
    total_pnl_pct = round((total_pnl / init_cap) * 100, 2) if init_cap > 0 else 0.0
    max_drawdown = _finite_float(pt._calculate_max_drawdown(current_total=total_value), ndigits=2)

    snap = PortfolioSnapshotResponse(
        timestamp=now_str,
        total_value=round(total_value, 2),
        cash=round(cash_val, 2),
        invested=round(invested, 2),
        market_value=round(market_val, 2),
        unrealized_pnl=round(unrealized_pnl, 2),
        realized_pnl=round(realized_pnl, 2),
        total_pnl=round(total_pnl, 2),
        total_pnl_pct=total_pnl_pct,
        initial_capital=round(init_cap, 2),
        num_open_positions=len(open_pos),
        num_closed_trades=num_closed,
        win_rate=win_rate,
        avg_r_multiple=avg_r_multiple,
        max_drawdown=max_drawdown,
    ).model_dump()

    open_serialized = [_serialize_position(p) for p in open_pos] if serialize_open else []
    return snap, open_serialized, num_closed


def _resolve_market_symbol(symbol: str) -> str:
    cleaned = symbol.strip().upper()
    return INDEX_SYMBOL_ALIASES.get(cleaned, cleaned)


def _enrich_quote_with_prev_close(
    fetcher: Any, canonical_symbol: str, quote: Dict[str, Any]
) -> Dict[str, Any]:
    """
    When live Angel One LTP is returned without previous close (change == 0),
    derive change and change_pct from cached daily OHLCV bars prior to today (IST).
    """
    price = _finite_float(quote.get("price"))
    change = _finite_float(quote.get("change"))
    source = quote.get("source")

    if price > 0 and source == "AngelOne SmartAPI" and change == 0.0:
        try:
            today_ist = datetime.now(IST).date()
            today_key = today_ist.isoformat()
            prev_close: Optional[float] = None
            with _prev_close_lock:
                c_entry = _prev_close_cache.get(canonical_symbol)
                if c_entry and c_entry[0] == today_key and c_entry[1] > 0:
                    prev_close = c_entry[1]

            if prev_close is None:
                df_daily = fetcher.get_stock_data(canonical_symbol, period="5d", interval="1d")
                if df_daily is not None and not df_daily.empty and "Close" in df_daily.columns:
                    for idx_ts, row in df_daily.iterrows():
                        bar_date = idx_ts.date() if hasattr(idx_ts, "date") else pd.to_datetime(idx_ts).date()
                        if bar_date < today_ist:
                            val = _finite_float(row["Close"])
                            if val > 0:
                                prev_close = val
                    if prev_close is None and len(df_daily) >= 2:
                        prev_close = _finite_float(df_daily["Close"].iloc[-2])
                    if prev_close and prev_close > 0:
                        with _prev_close_lock:
                            _prev_close_cache[canonical_symbol] = (today_key, prev_close)

            if prev_close and prev_close > 0:
                chg = round(price - prev_close, 4)
                chg_pct = round((chg / prev_close) * 100, 2)
                quote = dict(quote)
                quote["change"] = chg
                quote["change_pct"] = chg_pct
        except Exception as exc:
            logger.debug("Previous close enrichment skipped for %s: %s", canonical_symbol, exc)

    return quote


_env_summary_lock = threading.Lock()
_env_summary_cache: Tuple[float, Optional[List[Dict[str, Any]]]] = (0.0, None)
_indices_lock = threading.Lock()
_indices_cache: Tuple[float, Optional[MarketIndicesResponse]] = (0.0, None)
_indices_refreshing: bool = False
_prev_close_lock = threading.Lock()
_prev_close_cache: Dict[str, Tuple[str, float]] = {}


def _invalidate_env_summary_cache() -> None:
    global _env_summary_cache
    with _env_summary_lock:
        _env_summary_cache = (0.0, None)


def _build_environments_summary(force: bool = False) -> List[Dict[str, Any]]:
    """Build live comparative summary across all configured paper environments (cached 2.5s)."""
    global _env_summary_cache
    import time as _time

    now_ts = _time.time()
    if not force:
        with _env_summary_lock:
            cached_ts, cached_val = _env_summary_cache
            if cached_val is not None and (now_ts - cached_ts < 2.5):
                return cached_val

    summaries: List[Dict[str, Any]] = []
    for eid in VALID_ENV_IDS:
        bot, pt, _, _ = _get_singletons(eid)
        snap, _, closed_count = _build_portfolio_snapshot_readonly(pt, serialize_open=False)
        spec = getattr(bot, "env_spec", {}) or {}
        summaries.append(
            TradingEnvironmentSummary(
                id=eid,
                label=str(spec.get("label", eid)),
                short_label=str(spec.get("short_label", eid)),
                initial_capital=_finite_float(snap.get("initial_capital"), ndigits=2),
                total_value=_finite_float(snap.get("total_value"), ndigits=2),
                cash=_finite_float(snap.get("cash"), ndigits=2),
                total_pnl=_finite_float(snap.get("total_pnl"), ndigits=2),
                total_pnl_pct=_finite_float(snap.get("total_pnl_pct"), ndigits=2),
                num_open_positions=int(snap.get("num_open_positions", 0)),
                num_closed_trades=int(closed_count),
                win_rate=_finite_float(snap.get("win_rate"), ndigits=2),
                bot_running=bool(bot.is_running),
                cycles=int(getattr(bot, "_cycle_count", 0)),
                daily_trades=int(getattr(bot, "_daily_trades_count", 0)),
                min_grade=str(getattr(bot.config, "min_grade", "A")),
                timeframe=str(getattr(bot.config, "timeframe", "5m")),
                lots_per_fno_trade=int(getattr(bot.config, "lots_per_fno_trade", 1)),
                mis_leverage=int(getattr(bot.config, "mis_leverage", 1)),
            ).model_dump()
        )

    with _env_summary_lock:
        _env_summary_cache = (_time.time(), summaries)
    return summaries


def _collect_live_ws_messages(
    active_envs: Optional[List[str]] = None,
    include_environments: bool = True,
) -> Tuple[Dict[str, List[Dict[str, Any]]], List[Dict[str, Any]]]:
    """
    Build per-environment WebSocket messages + shared messages (ticks & environments summary)
    off the event loop cleanly.
    """
    envs = active_envs if active_envs else ["main"]
    per_env: Dict[str, List[Dict[str, Any]]] = {}
    _, _, _, brk = _get_singletons("main")

    for eid in envs:
        bot, pt, _, _ = _get_singletons(eid)
        portfolio_data, open_positions, closed_count = _build_portfolio_snapshot_readonly(pt)
        bot_status_data = _serialize_bot_status(bot).model_dump()
        logs_data = [
            BotLogEntry(
                time=str(entry.get("time", "")),
                level=str(entry.get("level", "INFO")),
                message=str(entry.get("message", "")),
            ).model_dump()
            for entry in bot.get_logs(limit=20)
        ]
        per_env[eid] = [
            {"type": "positions", "data": {"open": open_positions, "closed_count": closed_count}},
            {"type": "portfolio", "data": portfolio_data},
            {"type": "bot_status", "data": bot_status_data},
            {"type": "logs", "data": logs_data},
        ]

    shared: List[Dict[str, Any]] = [
        {"type": "ticks", "data": brk.get_all_live_ticks()},
    ]
    if include_environments:
        shared.append({"type": "environments", "data": _build_environments_summary()})
    return per_env, shared


async def _ws_broadcast_loop() -> None:
    """Broadcast live trading engine snapshots to all WebSocket clients every 2 seconds."""
    logger.info("WebSocket live broadcast loop started (interval=2.0s)")
    tick_idx = 0
    try:
        while True:
            await asyncio.sleep(2.0)
            if ws_manager.connection_count <= 0:
                continue
            try:
                tick_idx += 1
                include_envs = (tick_idx % 3 == 1)
                active_envs = ws_manager.get_active_envs()
                per_env, shared = await asyncio.to_thread(
                    _collect_live_ws_messages, active_envs, include_envs
                )
                for eid, env_msgs in per_env.items():
                    for msg in env_msgs:
                        if ws_manager.connection_count <= 0:
                            break
                        await ws_manager.broadcast(msg, env_id=eid)
                for msg in shared:
                    if ws_manager.connection_count <= 0:
                        break
                    await ws_manager.broadcast(msg)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception("Error in WebSocket broadcast loop: %s", exc)
    except asyncio.CancelledError:
        logger.info("WebSocket live broadcast loop stopped")
        raise


# ════════════════════════════════════════════════════════
# FASTAPI LIFESPAN & APP SETUP
# ════════════════════════════════════════════════════════


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _ws_broadcast_task

    await asyncio.to_thread(_initialize_singletons)

    def _boot_angelone_socket() -> None:
        try:
            _, pt, _, brk = _get_singletons()
            if brk.has_credentials():
                extra = [(p.symbol, _parse_position_notes(p.symbol, p.notes).expiry) for p in pt.get_open_positions()]
                ok, msg = brk.start_default_stream(extra_symbols=extra)
                logger.info("Angel One SmartWebSocketV2 startup (%s): %s", ok, msg)
        except Exception as exc:
            logger.warning("Angel One WebSocket startup skipped: %s", exc)

    threading.Thread(target=_boot_angelone_socket, daemon=True).start()
    _ws_broadcast_task = asyncio.create_task(_ws_broadcast_loop())
    logger.info("AlgoTrade AI FastAPI backend ready.")
    try:
        yield
    finally:
        if _ws_broadcast_task is not None:
            _ws_broadcast_task.cancel()
            with suppress(asyncio.CancelledError):
                await _ws_broadcast_task
            _ws_broadcast_task = None

        for eid, bot_inst in list(_env_bots.items()):
            if bot_inst is not None and getattr(bot_inst, "is_running", False):
                try:
                    await asyncio.to_thread(bot_inst.stop)
                except Exception as exc:
                    logger.warning("Error stopping AutoTrader(%s) during shutdown: %s", eid, exc)

        if broker is not None:
            try:
                await asyncio.to_thread(broker.stop_websocket)
            except Exception:
                pass


app = FastAPI(
    title="AlgoTrade AI API",
    description="Real-time REST & WebSocket backend for the AlgoTrade AI trading platform.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ════════════════════════════════════════════════════════
# PORTFOLIO, POSITIONS & PERFORMANCE ENDPOINTS
# ════════════════════════════════════════════════════════


@app.get("/api/environments", response_model=List[TradingEnvironmentSummary], tags=["Portfolio"])
async def list_trading_environments() -> List[Dict[str, Any]]:
    """Return live comparative stats & running state across all 3 paper trading environments."""
    try:
        return await asyncio.to_thread(_build_environments_summary)
    except Exception as exc:
        logger.exception("Failed to list trading environments: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to list trading environments")


@app.get("/api/portfolio", response_model=PortfolioSnapshotResponse, tags=["Portfolio"])
async def get_portfolio(env_id: str = Depends(_get_env_id)) -> PortfolioSnapshotResponse:
    """Return current portfolio valuation, P&L breakdown, win rate, and drawdown (read-only)."""
    try:
        _, pt, _, _ = _get_singletons(env_id)

        def _fetch() -> PortfolioSnapshotResponse:
            snap_dict, _, _ = _build_portfolio_snapshot_readonly(pt, serialize_open=False)
            return PortfolioSnapshotResponse(**snap_dict)

        return await asyncio.to_thread(_fetch)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to get portfolio snapshot: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve portfolio snapshot")


@app.get("/api/positions/open", response_model=List[PositionResponse], tags=["Positions"])
async def get_open_positions(env_id: str = Depends(_get_env_id)) -> List[Dict[str, Any]]:
    """Return all currently open and partially closed positions with parsed metadata."""
    try:
        _, pt, _, _ = _get_singletons(env_id)

        def _fetch() -> List[Dict[str, Any]]:
            positions = pt.get_open_positions()
            return [_serialize_position(p) for p in positions]

        return await asyncio.to_thread(_fetch)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to get open positions: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve open positions")


@app.get("/api/positions/closed", response_model=List[PositionResponse], tags=["Positions"])
async def get_closed_positions(
    limit: int = Query(default=50, ge=1, le=1000, description="Maximum closed positions to return"),
    env_id: str = Depends(_get_env_id),
) -> List[Dict[str, Any]]:
    """Return recently closed positions with parsed metadata and R-multiples."""
    try:
        _, pt, _, _ = _get_singletons(env_id)

        def _fetch() -> List[Dict[str, Any]]:
            positions = pt.get_closed_positions(limit=limit)
            return [_serialize_position(p) for p in positions]

        return await asyncio.to_thread(_fetch)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to get closed positions: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve closed positions")


@app.get("/api/orders", response_model=List[OrderResponse], tags=["Orders"])
async def get_orders(
    limit: int = Query(default=100, ge=1, le=1000, description="Maximum orders to return"),
    env_id: str = Depends(_get_env_id),
) -> List[Dict[str, Any]]:
    """Return recent orders (most recent first)."""
    try:
        _, pt, _, _ = _get_singletons(env_id)

        def _fetch() -> List[Dict[str, Any]]:
            orders = pt.get_orders(limit=limit)
            return [_serialize_order(o) for o in orders]

        return await asyncio.to_thread(_fetch)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to get orders: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve orders")


@app.get("/api/stats", response_model=PerformanceStatsResponse, tags=["Analytics"])
async def get_performance_stats(env_id: str = Depends(_get_env_id)) -> Dict[str, Any]:
    """Return comprehensive portfolio performance statistics."""
    try:
        _, pt, _, _ = _get_singletons(env_id)
        stats = await asyncio.to_thread(pt.get_performance_stats)
        for key in (
            "total_pnl",
            "total_pnl_pct",
            "realized_pnl",
            "unrealized_pnl",
            "win_rate",
            "loss_rate",
            "gross_profit",
            "gross_loss",
            "profit_factor",
            "avg_win",
            "avg_loss",
            "payoff_ratio",
            "avg_r_multiple",
            "sharpe_ratio",
            "max_drawdown",
            "expectancy",
        ):
            if key in stats:
                stats[key] = _finite_float(stats[key], ndigits=2)
        return stats
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to calculate performance stats: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve performance statistics")


@app.get("/api/equity-curve", response_model=List[EquityCurvePoint], tags=["Analytics"])
async def get_equity_curve(
    max_points: int = Query(default=300, ge=50, le=5000, description="Maximum points returned (preserves peaks & drawdowns)"),
    env_id: str = Depends(_get_env_id),
) -> List[Dict[str, Any]]:
    """Return historical portfolio value and drawdown curve points (downsampled cleanly for fast chart rendering)."""
    try:
        _, pt, _, _ = _get_singletons(env_id)

        def _fetch() -> List[Dict[str, Any]]:
            df = pt.get_equity_curve()
            if df is None or df.empty:
                return []

            n = len(df)
            if n > max_points:
                num_buckets = max(1, (max_points - 2) // 2)
                inner_start = 1
                inner_end = n - 1
                span = inner_end - inner_start
                keep_idx = {0, n - 1}
                tot_vals = df["total_value"].to_numpy()
                for b in range(num_buckets):
                    lo = inner_start + (b * span) // num_buckets
                    hi = inner_start + ((b + 1) * span) // num_buckets
                    if hi <= lo:
                        continue
                    seg = tot_vals[lo:hi]
                    keep_idx.add(lo + int(seg.argmin()))
                    keep_idx.add(lo + int(seg.argmax()))
                df = df.iloc[sorted(keep_idx)]

            ts_col = df["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S") if hasattr(df["timestamp"], "dt") else df["timestamp"].astype(str)
            return [
                {
                    "timestamp": str(ts),
                    "total_value": round(_finite_float(tv), 2),
                    "cash": round(_finite_float(ca), 2),
                    "invested": round(_finite_float(iv), 2),
                    "unrealized_pnl": round(_finite_float(up), 2),
                    "realized_pnl": round(_finite_float(rp), 2),
                    "peak": round(_finite_float(pk), 2),
                    "drawdown": round(_finite_float(dd), 2),
                    "drawdown_pct": round(_finite_float(dp), 2),
                }
                for ts, tv, ca, iv, up, rp, pk, dd, dp in zip(
                    ts_col,
                    df["total_value"],
                    df["cash"],
                    df["invested"],
                    df["unrealized_pnl"],
                    df["realized_pnl"],
                    df["peak"],
                    df["drawdown"],
                    df["drawdown_pct"],
                )
            ]

        return await asyncio.to_thread(_fetch)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to get equity curve: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve equity curve")


# ════════════════════════════════════════════════════════
# AUTO-TRADER BOT CONTROL & CONFIG ENDPOINTS
# ════════════════════════════════════════════════════════


@app.get("/api/bot/status", response_model=BotStatusResponse, tags=["Bot"])
async def get_bot_status(env_id: str = Depends(_get_env_id)) -> BotStatusResponse:
    """Return AutoTrader execution state, market session, and configuration."""
    try:
        bot, _, _, _ = _get_singletons(env_id)
        return await asyncio.to_thread(_serialize_bot_status, bot)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to get bot status: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve bot status")


@app.post("/api/bot/start", response_model=BotActionResponse, tags=["Bot"])
async def start_bot(env_id: str = Depends(_get_env_id)) -> BotActionResponse:
    """Start the AutoTrader background scanning thread."""
    try:
        bot, _, _, _ = _get_singletons(env_id)
        env_lock = _get_env_lock(env_id)

        def _start() -> BotActionResponse:
            with env_lock:
                already_running = bool(bot.is_running)
                if not already_running:
                    bot.start()
                    _invalidate_env_summary_cache()
                status_obj = _serialize_bot_status(bot)
                if already_running:
                    act_status, msg = "already_running", f"Auto-Trader ({env_id}) is already running."
                elif status_obj.running:
                    act_status, msg = "started", f"Auto-Trader ({bot.env_spec.get('label', env_id)}) started."
                else:
                    raise HTTPException(
                        status_code=409,
                        detail=f"Auto-Trader ({env_id}) is already running in another server process (e.g. Streamlit on 8501). Stop it there first to prevent duplicate trades.",
                    )
                return BotActionResponse(
                    status=act_status,
                    message=msg,
                    running=status_obj.running,
                    bot_status=status_obj,
                )

        return await asyncio.to_thread(_start)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to start AutoTrader: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to start AutoTrader")


@app.post("/api/bot/stop", response_model=BotActionResponse, tags=["Bot"])
async def stop_bot(env_id: str = Depends(_get_env_id)) -> BotActionResponse:
    """Stop the AutoTrader background scanning thread."""
    try:
        bot, _, _, _ = _get_singletons(env_id)
        env_lock = _get_env_lock(env_id)

        def _stop() -> BotActionResponse:
            with env_lock:
                was_running = bool(bot.is_running)
                if was_running:
                    bot.stop()
                    _invalidate_env_summary_cache()
                status_obj = _serialize_bot_status(bot)
                lbl = bot.env_spec.get("label", env_id)
                msg = f"Auto-Trader ({lbl}) stopped." if was_running else f"Auto-Trader ({lbl}) is already stopped."
                return BotActionResponse(
                    status="stopped" if was_running else "already_stopped",
                    message=msg,
                    running=status_obj.running,
                    bot_status=status_obj,
                )

        return await asyncio.to_thread(_stop)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to stop AutoTrader: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to stop AutoTrader")


@app.post("/api/bot/scan", response_model=BotScanResponse, tags=["Bot"])
async def run_bot_scan(env_id: str = Depends(_get_env_id)) -> BotScanResponse:
    """Trigger one manual AutoTrader scan & position management cycle."""
    try:
        bot, _, _, _ = _get_singletons(env_id)
        env_lock = _get_env_lock(env_id)

        def _scan() -> BotScanResponse:
            with env_lock:
                result = bot.run_cycle() or {}
                status_obj = _serialize_bot_status(bot)
                return BotScanResponse(
                    status=str(result.get("status", "OK")),
                    trades_placed=int(result.get("trades_placed", 0)),
                    closed=int(result.get("closed", 0)),
                    bot_status=status_obj,
                )

        return await asyncio.to_thread(_scan)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to run manual bot scan: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed to run bot scan cycle: {exc}")


@app.put("/api/bot/config", response_model=BotConfigUpdateResponse, tags=["Bot"])
async def update_bot_config(
    payload: AutoTraderConfigUpdate,
    env_id: str = Depends(_get_env_id),
) -> BotConfigUpdateResponse:
    """Update AutoTrader configuration permanently (supports partial or full updates)."""
    try:
        from core.auto_trader import ALL_TRADING_CATEGORIES, AutoTraderConfig

        bot, _, _, _ = _get_singletons(env_id)
        env_lock = _get_env_lock(env_id)
        updates = payload.model_dump(exclude_unset=True)

        def _apply_update() -> BotConfigUpdateResponse:
            with env_lock:
                merged = asdict(bot.config)
                merged.update(updates)

                if "active_categories" in updates and "mode" not in updates:
                    cats = merged.get("active_categories") or []
                    if len(cats) == len(ALL_TRADING_CATEGORIES):
                        merged["mode"] = "ALL"
                    elif len(cats) == 0:
                        merged["mode"] = "NONE"
                    else:
                        merged["mode"] = ", ".join(cats)
                elif "mode" in updates and "active_categories" not in updates:
                    raw_mode = str(merged.get("mode", "")).strip()
                    upper_mode = raw_mode.upper()
                    if upper_mode == "ALL":
                        merged["active_categories"] = list(ALL_TRADING_CATEGORIES)
                        merged["mode"] = "ALL"
                    elif upper_mode in ("NONE", ""):
                        merged["active_categories"] = []
                        merged["mode"] = "NONE"
                    else:
                        parsed_cats = [
                            c.strip().upper() for c in raw_mode.split(",") if c.strip()
                        ]
                        invalid = [c for c in parsed_cats if c not in ALL_TRADING_CATEGORIES]
                        if invalid:
                            raise HTTPException(
                                status_code=400,
                                detail=f"Invalid category in mode: {invalid}. Allowed: {ALL_TRADING_CATEGORIES}",
                            )
                        merged["active_categories"] = list(dict.fromkeys(parsed_cats))
                        merged["mode"] = ", ".join(merged["active_categories"])

                new_cfg = AutoTraderConfig(**merged)
                bot.save_config(new_cfg)
                cfg_schema = _serialize_config(bot.config)
                status_obj = _serialize_bot_status(bot)
                return BotConfigUpdateResponse(
                    status="updated",
                    message="Auto-Trader configuration updated and saved.",
                    config=cfg_schema,
                    bot_status=status_obj,
                )

        return await asyncio.to_thread(_apply_update)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.exception("Failed to update AutoTrader config: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to update bot configuration")


@app.get("/api/bot/logs", response_model=List[BotLogEntry], tags=["Bot"])
async def get_bot_logs(
    limit: int = Query(default=50, ge=1, le=500, description="Maximum log entries to return"),
    env_id: str = Depends(_get_env_id),
) -> List[BotLogEntry]:
    """Return latest AutoTrader engine log entries."""
    try:
        bot, _, _, _ = _get_singletons(env_id)

        def _fetch() -> List[BotLogEntry]:
            return [
                BotLogEntry(
                    time=str(entry.get("time", "")),
                    level=str(entry.get("level", "INFO")),
                    message=str(entry.get("message", "")),
                )
                for entry in bot.get_logs(limit=limit)
            ]

        return await asyncio.to_thread(_fetch)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to get bot logs: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve bot logs")


@app.delete("/api/bot/logs", response_model=ActionResponse, tags=["Bot"])
async def clear_bot_logs(env_id: str = Depends(_get_env_id)) -> ActionResponse:
    """Clear stored AutoTrader engine logs."""
    try:
        bot, _, _, _ = _get_singletons(env_id)
        env_lock = _get_env_lock(env_id)

        def _clear() -> ActionResponse:
            with env_lock:
                bot.clear_logs()
            return ActionResponse(status="ok", message="Auto-Trader logs cleared.")

        return await asyncio.to_thread(_clear)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to clear bot logs: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to clear bot logs")


# ════════════════════════════════════════════════════════
# BROKER & MARKET DATA ENDPOINTS
# ════════════════════════════════════════════════════════


@app.get("/api/broker/status", response_model=BrokerStatusResponse, tags=["Broker"])
async def get_broker_status() -> BrokerStatusResponse:
    """Return sanitized Angel One SmartAPI broker status (no credentials exposed)."""
    try:
        from core.broker_angelone import SCRIP_MASTER_FILE

        _, _, _, brk = _get_singletons()

        def _fetch() -> BrokerStatusResponse:
            session = brk.get_session_info() or {}
            has_creds = bool(brk.has_credentials())
            scrip_cache = getattr(brk, "_scrip_cache", None)
            scrip_synced = bool(scrip_cache) or os.path.exists(SCRIP_MASTER_FILE)
            scrip_count = len(scrip_cache) if isinstance(scrip_cache, list) else 0
            ticks_count = len(brk.get_all_live_ticks())

            raw_err = session.get("ws_last_error")
            ws_last_error = str(raw_err) if raw_err else None
            if ws_last_error and has_creds:
                creds = brk.load_credentials()
                for secret_val in creds.values():
                    s_val = str(secret_val or "").strip()
                    if len(s_val) >= 4 and s_val in ws_last_error:
                        ws_last_error = ws_last_error.replace(s_val, "***")

            return BrokerStatusResponse(
                broker="Angel One SmartAPI",
                has_credentials=has_creds,
                logged_in=bool(session.get("logged_in", brk.is_logged_in)),
                trading_mode=str(session.get("trading_mode", "PAPER")),
                last_login_at=session.get("last_login_at"),
                ws_connected=bool(session.get("ws_connected", False)),
                ws_last_error=ws_last_error,
                scrip_master_synced=scrip_synced,
                scrip_master_count=scrip_count,
                live_ticks_count=ticks_count,
            )

        return await asyncio.to_thread(_fetch)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to get broker status: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve broker status")


@app.get("/api/market/session", response_model=MarketSessionResponse, tags=["Market"])
async def get_market_session() -> MarketSessionResponse:
    """Return current Indian market session mode (FULL_MARKET, COMMODITY_ONLY, or CLOSED)."""
    try:
        bot, _, _, _ = _get_singletons()
        now_ist = datetime.now(IST)
        mode = str(bot.get_market_session_mode())
        nse_open = bool(bot.is_nse_market_open())

        descriptions = {
            "FULL_MARKET": "Full Market Window (09:15-15:30 IST): NSE/BSE Equity, Index F&O & MCX Commodities active.",
            "COMMODITY_ONLY": "Commodity-Only Window (09:00-09:15 & 15:30-23:30 IST): MCX Commodities active; Equity & Index F&O closed.",
            "CLOSED": "Market Closed (23:30-09:00 IST or weekend).",
        }
        is_weekday = now_ist.weekday() < 5
        t_now = now_ist.time()
        in_mis_window = is_weekday and (15, 15) <= (t_now.hour, t_now.minute) < (15, 30)
        in_fno_sq_window = is_weekday and (15, 25) <= (t_now.hour, t_now.minute) < (15, 30)
        in_mcx_sq_window = is_weekday and (23, 25) <= (t_now.hour, t_now.minute) < (23, 30)

        return MarketSessionResponse(
            session_mode=mode,
            nse_market_open=nse_open,
            timestamp_ist=now_ist.strftime("%Y-%m-%d %H:%M:%S IST"),
            description=descriptions.get(mode, "Unknown market session"),
            active_windows={
                "equity_and_index": mode == "FULL_MARKET",
                "commodity": mode in ("FULL_MARKET", "COMMODITY_ONLY"),
                "mis_square_off": in_mis_window,
                "index_fno_square_off": in_fno_sq_window,
                "commodity_square_off": in_mcx_sq_window,
            },
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to get market session: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve market session")


@app.get("/api/market/indices", response_model=MarketIndicesResponse, tags=["Market"])
async def get_market_indices() -> MarketIndicesResponse:
    """Return live quotes for NIFTY, BANKNIFTY, SENSEX, and VIX."""
    try:
        _, _, fetcher, _ = _get_singletons()

        def _fetch_one(key: str, yf_sym: str, display_name: str) -> Tuple[str, IndexQuote]:
            try:
                raw = fetcher.get_realtime_price(yf_sym)
                raw = _enrich_quote_with_prev_close(fetcher, yf_sym, raw)
                return key, IndexQuote(
                    name=display_name,
                    symbol=str(raw.get("symbol", yf_sym)),
                    price=_finite_float(raw.get("price"), ndigits=2),
                    change=_finite_float(raw.get("change"), ndigits=2),
                    change_pct=_finite_float(raw.get("change_pct"), ndigits=2),
                    volume=int(raw.get("volume") or 0),
                    timestamp=str(raw.get("timestamp", datetime.now().isoformat())),
                    source=raw.get("source"),
                    error=raw.get("error"),
                )
            except Exception as exc:
                return key, IndexQuote(
                    name=display_name,
                    symbol=yf_sym,
                    price=0.0,
                    change=0.0,
                    change_pct=0.0,
                    volume=0,
                    timestamp=datetime.now().isoformat(),
                    error=str(exc),
                )

        def _refresh_sync() -> MarketIndicesResponse:
            quotes: Dict[str, IndexQuote] = {}
            with ThreadPoolExecutor(max_workers=4) as executor:
                futures = [
                    executor.submit(_fetch_one, key, yf_sym, name)
                    for key, (yf_sym, name) in DEFAULT_INDEX_TARGETS.items()
                ]
                for fut in futures:
                    k, quote = fut.result()
                    quotes[k] = quote
            res = MarketIndicesResponse(**quotes)
            with _indices_lock:
                _indices_cache = (time.time(), res)
            return res

        def _fetch_all() -> MarketIndicesResponse:
            import time as _time
            global _indices_cache, _indices_refreshing
            now_mono = _time.time()
            with _indices_lock:
                c_ts, c_val = _indices_cache
                age = now_mono - c_ts
                if c_val is not None and age < 8.0:
                    return c_val
                if c_val is not None and age < 45.0:
                    # Stale-while-revalidate: return cached immediately while 1 thread refreshes asynchronously
                    if not _indices_refreshing:
                        _indices_refreshing = True
                        def _bg():
                            global _indices_refreshing
                            try:
                                _refresh_sync()
                            finally:
                                with _indices_lock:
                                    _indices_refreshing = False
                        threading.Thread(target=_bg, daemon=True).start()
                    return c_val
            return _refresh_sync()

        return await asyncio.to_thread(_fetch_all)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to fetch market indices: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve market indices")


@app.get("/api/stock/{symbol}/price", response_model=StockPriceResponse, tags=["Market"])
async def get_stock_price(symbol: str) -> StockPriceResponse:
    """Return live or latest market price quote for a ticker symbol."""
    if not symbol or not symbol.strip():
        raise HTTPException(status_code=400, detail="Symbol must not be empty")

    canonical_sym = _resolve_market_symbol(symbol)
    try:
        _, _, fetcher, _ = _get_singletons()

        def _fetch() -> Dict[str, Any]:
            raw = fetcher.get_realtime_price(canonical_sym)
            return _enrich_quote_with_prev_close(fetcher, canonical_sym, raw)

        raw = await asyncio.to_thread(_fetch)
        price = _finite_float(raw.get("price"))
        if raw.get("error") or price <= 0:
            raise HTTPException(
                status_code=404,
                detail=raw.get("error") or f"Price data unavailable for symbol '{symbol}'",
            )

        return StockPriceResponse(
            symbol=str(raw.get("symbol", canonical_sym)),
            price=_finite_float(price, ndigits=4),
            change=_finite_float(raw.get("change"), ndigits=4),
            change_pct=_finite_float(raw.get("change_pct"), ndigits=2),
            volume=int(raw.get("volume") or 0),
            timestamp=str(raw.get("timestamp", datetime.now().isoformat())),
            source=raw.get("source"),
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to fetch price for %s: %s", symbol, exc)
        raise HTTPException(status_code=500, detail=f"Failed to fetch price for '{symbol}'")


@app.get("/api/stock/{symbol}/candles", response_model=StockCandlesResponse, tags=["Market"])
async def get_stock_candles(
    symbol: str,
    period: str = Query(default="3mo", description="Lookback period (1d, 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y, max)"),
    interval: str = Query(default="1d", description="Candle interval (1m, 5m, 15m, 30m, 1h, 1d, 1wk, 1mo)"),
) -> StockCandlesResponse:
    """Return historical OHLCV candles for charting and analysis."""
    if not symbol or not symbol.strip():
        raise HTTPException(status_code=400, detail="Symbol must not be empty")

    norm_period = period.strip().lower()
    norm_interval = interval.strip().lower()
    if norm_period not in VALID_PERIODS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid period '{period}'. Allowed: {sorted(VALID_PERIODS)}",
        )
    if norm_interval not in VALID_INTERVALS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid interval '{interval}'. Allowed: {sorted(VALID_INTERVALS)}",
        )

    canonical_sym = _resolve_market_symbol(symbol)
    try:
        _, _, fetcher, _ = _get_singletons()
        df = await asyncio.to_thread(
            fetcher.get_stock_data, canonical_sym, norm_period, norm_interval
        )

        if df is None or df.empty:
            raise HTTPException(
                status_code=404,
                detail=f"No candle data found for symbol '{symbol}' (period={norm_period}, interval={norm_interval})",
            )

        candles: List[CandleBar] = []
        for idx_ts, row in df.iterrows():
            ts_str = (
                idx_ts.strftime("%Y-%m-%d %H:%M:%S")
                if hasattr(idx_ts, "strftime")
                else str(idx_ts)
            )
            candles.append(
                CandleBar(
                    timestamp=ts_str,
                    open=_finite_float(row.get("Open"), ndigits=4),
                    high=_finite_float(row.get("High"), ndigits=4),
                    low=_finite_float(row.get("Low"), ndigits=4),
                    close=_finite_float(row.get("Close"), ndigits=4),
                    volume=int(_finite_float(row.get("Volume"), default=0.0)),
                    returns=_optional_finite_float(row.get("Returns"), ndigits=6),
                    log_returns=_optional_finite_float(row.get("Log_Returns"), ndigits=6),
                )
            )

        return StockCandlesResponse(
            symbol=canonical_sym,
            period=norm_period,
            interval=norm_interval,
            count=len(candles),
            candles=candles,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to fetch candles for %s: %s", symbol, exc)
        raise HTTPException(status_code=500, detail=f"Failed to fetch candles for '{symbol}'")


# ════════════════════════════════════════════════════════
# MANUAL PAPER TRADING, BROKER ACTIONS, F&O, BREADTH & BACKTEST
# ════════════════════════════════════════════════════════


@app.post("/api/orders", response_model=OrderResponse, tags=["Orders"])
async def place_manual_order(
    payload: ManualOrderRequest,
    env_id: str = Depends(_get_env_id),
) -> Dict[str, Any]:
    """Place a manual paper trading order persisted in SQLite via PaperTrader."""
    try:
        _, pt, fetcher, _ = _get_singletons(env_id)
        canonical_sym = _resolve_market_symbol(payload.symbol)

        def _execute() -> Dict[str, Any]:
            fill_px = payload.price
            if not fill_px or fill_px <= 0:
                quote = fetcher.get_realtime_price(canonical_sym)
                fill_px = _finite_float(quote.get("price"))
            if not fill_px or fill_px <= 0:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unable to determine live price for '{canonical_sym}'. Please provide price.",
                )

            order = pt.place_order(
                symbol=canonical_sym,
                side=payload.side,
                quantity=payload.quantity,
                order_type=payload.order_type,
                price=float(fill_px),
                stop_loss=payload.stop_loss,
                target_1=payload.target_1,
                target_2=payload.target_2,
                target_3=payload.target_3,
                grade="MANUAL",
                confluence_score=0,
                notes=payload.notes or "Manual Web UI Order",
            )
            if str(order.status).upper() == "REJECTED":
                raise HTTPException(status_code=400, detail=order.notes or "Order rejected")
            return _serialize_order(order)

        return await asyncio.to_thread(_execute)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to place manual order for %s: %s", payload.symbol, exc)
        raise HTTPException(status_code=500, detail=f"Failed to place manual order: {exc}")


@app.post("/api/positions/{position_id}/close", response_model=ClosePositionResponse, tags=["Positions"])
async def close_paper_position(
    position_id: int,
    payload: Optional[ClosePositionRequest] = None,
    env_id: str = Depends(_get_env_id),
) -> ClosePositionResponse:
    """Close (or partially close) an open paper position at live LTP or given exit_price."""
    req = payload or ClosePositionRequest()
    try:
        bot, pt, fetcher, _ = _get_singletons(env_id)

        def _close() -> ClosePositionResponse:
            open_list = pt.get_open_positions()
            target_pos = next((p for p in open_list if int(p.id) == int(position_id)), None)
            if target_pos is None:
                raise HTTPException(status_code=404, detail=f"Open position #{position_id} not found")

            exit_px = req.exit_price
            if not exit_px or exit_px <= 0:
                # Prefer cached current_price if F&O, or live quote for equities
                if float(target_pos.current_price or 0) > 0:
                    exit_px = float(target_pos.current_price)
                else:
                    quote = fetcher.get_realtime_price(target_pos.symbol)
                    exit_px = _finite_float(quote.get("price"))
            if not exit_px or exit_px <= 0:
                raise HTTPException(status_code=400, detail="Valid exit_price is required to close position")

            result = pt.close_position(
                position_id=int(position_id),
                price=float(exit_px),
                quantity=req.quantity,
                reason=req.reason or "Manual Web UI Close",
            )
            try:
                bot._add_log(
                    "TRADE",
                    f"Manual Close #{position_id} {target_pos.symbol} @ ₹{exit_px:.2f} | P&L: ₹{result.get('pnl', 0):+,.2f}",
                )
            except Exception:
                pass
            return ClosePositionResponse(**result)

        return await asyncio.to_thread(_close)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.exception("Failed to close position #%s: %s", position_id, exc)
        raise HTTPException(status_code=500, detail=f"Failed to close position: {exc}")


@app.post("/api/paper/add-funds", response_model=ActionResponse, tags=["Portfolio"])
async def add_paper_funds(
    payload: AddFundsRequest,
    env_id: str = Depends(_get_env_id),
) -> ActionResponse:
    """Deposit additional virtual capital into PaperTrader."""
    try:
        _, pt, _, _ = _get_singletons(env_id)
        new_cash = await asyncio.to_thread(pt.add_funds, float(payload.amount))
        return ActionResponse(
            status="ok",
            message=f"Added ₹{payload.amount:,.2f} to {env_id}. New cash balance: ₹{new_cash:,.2f}",
        )
    except Exception as exc:
        logger.exception("Failed to add paper funds: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to add virtual funds")


@app.post("/api/paper/reset", response_model=ActionResponse, tags=["Portfolio"])
async def reset_test_environment(env_id: str = Depends(_get_env_id)) -> ActionResponse:
    """Reset a small-capital test environment ('10k' or '20k') cleanly back to starting balance."""
    if env_id == "main":
        raise HTTPException(
            status_code=400,
            detail="Reset is disabled on the Main Active environment to protect your primary history.",
        )
    try:
        bot, pt, _, _ = _get_singletons(env_id)
        env_lock = _get_env_lock(env_id)

        def _reset() -> ActionResponse:
            with env_lock:
                was_running = bool(bot.is_running)
                if was_running:
                    bot.stop()
                    _invalidate_env_summary_cache()
                pt.reset(initial_capital=pt.initial_capital)
                bot.clear_logs()
                bot._symbol_cooldown.clear()
                bot._reversal_streak.clear()
                bot._cash_skip_log_ts.clear()
                bot._cycle_count = 0
                bot._daily_trades_count = 0
                bot._add_log(
                    "INFO",
                    f"Reset {bot.env_spec.get('label', env_id)} wallet to ₹{pt.initial_capital:,.0f}.",
                )
                _invalidate_env_summary_cache()
            return ActionResponse(
                status="ok",
                message=f"Reset {bot.env_spec.get('label', env_id)} to ₹{pt.initial_capital:,.0f}.",
            )

        return await asyncio.to_thread(_reset)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to reset environment %s: %s", env_id, exc)
        raise HTTPException(status_code=500, detail=f"Failed to reset {env_id} environment")


@app.post("/api/broker/login", response_model=ActionResponse, tags=["Broker"])
async def broker_login_saved_vault() -> ActionResponse:
    """Authenticate Angel One SmartAPI using credentials stored strictly in local vault."""
    try:
        _, pt, _, brk = _get_singletons()

        def _login() -> ActionResponse:
            if not brk.has_credentials():
                raise HTTPException(
                    status_code=400,
                    detail="No saved credentials found in data/angelone_credentials.json.",
                )
            res = brk.login() or {}
            if not res.get("success"):
                raise HTTPException(
                    status_code=400,
                    detail=str(res.get("message") or "Angel One login failed"),
                )
            extra = [(p.symbol, _parse_position_notes(p.symbol, p.notes).expiry) for p in pt.get_open_positions()]
            ws_ok, ws_msg = brk.start_default_stream(extra_symbols=extra)
            msg = str(res.get("message") or "Angel One SmartAPI session authenticated.")
            if ws_ok:
                msg = f"{msg} · {ws_msg}"
            return ActionResponse(status="ok", message=msg)

        return await asyncio.to_thread(_login)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Broker login failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Broker login error: {exc}")


@app.post("/api/broker/sync-scrip-master", response_model=ActionResponse, tags=["Broker"])
async def broker_sync_scrip_master() -> ActionResponse:
    """Sync Angel One OpenAPIScripMaster instrument directory locally."""
    try:
        _, _, _, brk = _get_singletons()

        def _sync() -> ActionResponse:
            ok, count = brk.sync_scrip_master(force=True)
            if not ok:
                raise HTTPException(status_code=500, detail="Failed to sync OpenAPIScripMaster")
            return ActionResponse(
                status="ok",
                message=f"OpenAPIScripMaster synced successfully ({count:,} instruments cached).",
            )

        return await asyncio.to_thread(_sync)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed syncing scrip master: %s", exc)
        raise HTTPException(status_code=500, detail=f"Scrip master sync failed: {exc}")


@app.post("/api/broker/websocket/start", response_model=ActionResponse, tags=["Broker"])
async def broker_start_websocket() -> ActionResponse:
    """Start Angel One SmartWebSocketV2 live market data stream (read-only Paper Mode feed)."""
    try:
        _, pt, _, brk = _get_singletons()

        def _start() -> ActionResponse:
            extra = [(p.symbol, _parse_position_notes(p.symbol, p.notes).expiry) for p in pt.get_open_positions()]
            ok, msg = brk.start_default_stream(extra_symbols=extra)
            if not ok:
                raise HTTPException(status_code=400, detail=msg)
            return ActionResponse(status="ok", message=msg)

        return await asyncio.to_thread(_start)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed starting broker WebSocket: %s", exc)
        raise HTTPException(status_code=500, detail=f"Failed starting WebSocket: {exc}")


@app.post("/api/broker/websocket/stop", response_model=ActionResponse, tags=["Broker"])
async def broker_stop_websocket() -> ActionResponse:
    """Stop Angel One SmartWebSocketV2 tick stream."""
    try:
        _, _, _, brk = _get_singletons()
        await asyncio.to_thread(brk.stop_websocket)
        return ActionResponse(status="ok", message="Angel One SmartWebSocket V2 stream stopped.")
    except Exception as exc:
        logger.exception("Failed stopping broker WebSocket: %s", exc)
        raise HTTPException(status_code=500, detail="Failed stopping WebSocket")


@app.get("/api/fno/option-chain/{index_symbol}", response_model=OptionChainResponse, tags=["F&O"])
async def get_fno_option_chain(
    index_symbol: str,
    num_strikes: int = Query(default=10, ge=3, le=20),
    force_refresh: bool = Query(default=False),
) -> OptionChainResponse:
    """Return live/model Option Chain, PCR, Max Pain, and Black-Scholes Greeks for NIFTY/BANKNIFTY/SENSEX/MCX."""
    sym_upper = index_symbol.strip().upper()
    valid_fno = {"NIFTY", "BANKNIFTY", "SENSEX", "CRUDEOIL", "GOLD", "SILVER", "NATURALGAS"}
    if sym_upper not in valid_fno:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported F&O symbol '{index_symbol}'. Choose from: {sorted(valid_fno)}",
        )

    try:
        bot, _, _, _ = _get_singletons()
        fno = bot.fno_engine

        def _fetch() -> OptionChainResponse:
            summary = fno.get_option_chain(sym_upper, num_strikes=num_strikes, force_refresh=force_refresh)
            from core.fno_engine import calculate_option_greeks

            rows: List[OptionStrikeRow] = []
            df = getattr(summary, "chain_df", None)
            if df is not None and not df.empty:
                for _, r in df.iterrows():
                    strike_val = int(round(_finite_float(r.get("Strike"))))
                    ce_iv_pct = _finite_float(r.get("CE_IV"), default=float(summary.india_vix or 14.0), ndigits=2)
                    pe_iv_pct = _finite_float(r.get("PE_IV"), default=float(summary.india_vix or 14.0), ndigits=2)

                    ce_delta = r.get("CE_Delta")
                    ce_theta = r.get("CE_Theta")
                    if ce_delta is None or ce_theta is None:
                        cg = calculate_option_greeks(
                            summary.spot_price,
                            strike_val,
                            summary.days_to_expiry,
                            max(ce_iv_pct / 100.0, 0.05),
                            option_type="CE",
                        )
                        ce_delta = cg["delta"]
                        ce_theta = cg["theta"]

                    pe_delta = r.get("PE_Delta")
                    pe_theta = r.get("PE_Theta")
                    if pe_delta is None or pe_theta is None:
                        pg = calculate_option_greeks(
                            summary.spot_price,
                            strike_val,
                            summary.days_to_expiry,
                            max(pe_iv_pct / 100.0, 0.05),
                            option_type="PE",
                        )
                        pe_delta = pg["delta"]
                        pe_theta = pg["theta"]

                    rows.append(
                        OptionStrikeRow(
                            strike=strike_val,
                            ce_oi=int(_finite_float(r.get("CE_OI"))),
                            ce_chg_oi=int(_finite_float(r.get("CE_Chg_OI"))),
                            ce_volume=int(_finite_float(r.get("CE_Vol"))),
                            ce_iv=ce_iv_pct,
                            ce_ltp=_finite_float(r.get("CE_LTP"), ndigits=2),
                            ce_delta=_finite_float(ce_delta, ndigits=4),
                            ce_theta=_finite_float(ce_theta, ndigits=2),
                            pe_oi=int(_finite_float(r.get("PE_OI"))),
                            pe_chg_oi=int(_finite_float(r.get("PE_Chg_OI"))),
                            pe_volume=int(_finite_float(r.get("PE_Vol"))),
                            pe_iv=pe_iv_pct,
                            pe_ltp=_finite_float(r.get("PE_LTP"), ndigits=2),
                            pe_delta=_finite_float(pe_delta, ndigits=4),
                            pe_theta=_finite_float(pe_theta, ndigits=2),
                            is_atm=(strike_val == int(summary.atm_strike)),
                        )
                    )

            return OptionChainResponse(
                symbol=str(summary.symbol),
                spot_price=_finite_float(summary.spot_price, ndigits=2),
                atm_strike=int(summary.atm_strike),
                expiry_date=str(summary.expiry_date),
                days_to_expiry=_finite_float(summary.days_to_expiry, ndigits=2),
                india_vix=_finite_float(summary.india_vix, ndigits=2),
                total_ce_oi=int(summary.total_ce_oi),
                total_pe_oi=int(summary.total_pe_oi),
                pcr_oi=_finite_float(summary.pcr_oi, ndigits=2),
                pcr_chg_oi=_finite_float(summary.pcr_chg_oi, ndigits=2),
                max_pain_strike=int(summary.max_pain_strike),
                resistance_strikes=[int(x) for x in (summary.resistance_strikes or [])],
                support_strikes=[int(x) for x in (summary.support_strikes or [])],
                oi_sentiment=str(summary.oi_sentiment),
                data_source=str(summary.data_source),
                timestamp=str(summary.timestamp or datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")),
                strikes=rows,
            )

        return await asyncio.to_thread(_fetch)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed fetching option chain for %s: %s", index_symbol, exc)
        raise HTTPException(status_code=500, detail=f"Option chain fetch error: {exc}")


@app.get("/api/breadth/{index_symbol}", response_model=IndexBreadthResponse, tags=["F&O"])
async def get_index_breadth(
    index_symbol: str,
    interval: str = Query(default="5m"),
    force_refresh: bool = Query(default=False),
) -> IndexBreadthResponse:
    """Return weighted constituent breadth score and per-stock heatmap for NIFTY, BANKNIFTY, or SENSEX."""
    sym_upper = index_symbol.strip().upper()
    if sym_upper not in ("NIFTY", "BANKNIFTY", "SENSEX"):
        raise HTTPException(status_code=400, detail="Index breadth supports NIFTY, BANKNIFTY, or SENSEX")

    try:
        bot, _, _, _ = _get_singletons()
        res = await asyncio.to_thread(
            bot.breadth_engine.analyze, sym_upper, interval, force_refresh
        )
        constituents = [
            ConstituentBreadthItem(
                symbol=str(c.symbol),
                name=str(c.name),
                weight_pct=_finite_float(c.weight_pct, ndigits=2),
                price=_finite_float(c.price, ndigits=2),
                change_pct=_finite_float(c.change_pct, ndigits=2),
                above_vwap=bool(c.above_vwap),
                ema_bullish=bool(c.ema_bullish),
                rsi=_finite_float(c.rsi, ndigits=1),
                stock_score=_finite_float(c.stock_score, ndigits=3),
                bias=str(c.bias),
            )
            for c in (res.constituents or [])
        ]
        return IndexBreadthResponse(
            index_symbol=str(res.index_symbol),
            weighted_score=_finite_float(res.weighted_score, ndigits=1),
            bullish_weight_pct=_finite_float(res.bullish_weight_pct, ndigits=1),
            bearish_weight_pct=_finite_float(res.bearish_weight_pct, ndigits=1),
            advancers=int(res.advancers),
            decliners=int(res.decliners),
            breadth_signal=str(res.breadth_signal),
            timestamp=str(res.timestamp or datetime.now(IST).strftime("%H:%M:%S")),
            constituents=constituents,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed analyzing breadth for %s: %s", index_symbol, exc)
        raise HTTPException(status_code=500, detail=f"Index breadth analysis error: {exc}")


@app.get("/api/stock/{symbol}/analysis", response_model=StockAnalysisResponse, tags=["Market"])
async def get_stock_confluence_analysis(
    symbol: str,
    period: str = Query(default="3mo"),
    interval: str = Query(default="1d"),
) -> StockAnalysisResponse:
    """Run AI Confluence Engine & Regime Detector on a symbol and return scorecard + levels."""
    canonical_sym = _resolve_market_symbol(symbol)
    try:
        bot, _, fetcher, _ = _get_singletons()

        def _analyze() -> StockAnalysisResponse:
            df = fetcher.get_stock_data(canonical_sym, period=period, interval=interval)
            if df is None or df.empty or len(df) < 30:
                raise HTTPException(
                    status_code=404,
                    detail=f"Insufficient OHLCV history for AI analysis of '{symbol}'.",
                )
            quote = fetcher.get_realtime_price(canonical_sym)
            cur_px = _finite_float(quote.get("price"))
            if cur_px <= 0:
                cur_px = _finite_float(df["Close"].iloc[-1])

            df_higher = None
            if interval in {"1m", "5m", "15m", "30m", "1h"}:
                df_higher = fetcher.get_stock_data(canonical_sym, period="6mo", interval="1d")
                if df_higher is not None and df_higher.empty:
                    df_higher = None

            if canonical_sym in {"^NSEI", "^NSEBANK", "^BSESN"}:
                sent_ctx = bot._get_macro_news_sentiment("india")
            elif canonical_sym in {"CL=F", "GC=F", "SI=F", "NG=F"}:
                sent_ctx = bot._get_macro_news_sentiment("global")
            else:
                sent_ctx = bot._get_equity_sentiment(canonical_sym)

            prepared = bot.confluence._prepare_dataframe(df.copy())
            decision = bot.confluence.analyze(
                prepared,
                df_higher_tf=df_higher,
                df_lower_tf=None,
                sentiment_result=sent_ctx,
                symbol=canonical_sym,
                current_price=cur_px,
                precomputed=True,
            )

            latest = prepared.iloc[-1]
            indicators: Dict[str, Optional[float]] = {
                "ema_8": _optional_finite_float(latest.get("EMA_8"), ndigits=2),
                "ema_21": _optional_finite_float(latest.get("EMA_21"), ndigits=2),
                "ema_55": _optional_finite_float(latest.get("EMA_55"), ndigits=2),
                "rsi_14": _optional_finite_float(latest.get("RSI_14"), ndigits=2),
                "adx_14": _optional_finite_float(latest.get("ADX_14"), ndigits=2),
                "macd": _optional_finite_float(latest.get("MACD"), ndigits=2),
                "atr_14": _optional_finite_float(latest.get("ATR_14"), ndigits=2),
                "vwap": _optional_finite_float(latest.get("VWAP"), ndigits=2),
            }

            entry_p = _finite_float(decision.entry_price or cur_px, ndigits=2)
            sl_p = _finite_float(decision.stop_loss, ndigits=2)
            t1_p = _finite_float(decision.target_1, ndigits=2)
            t2_p = _finite_float(decision.target_2, ndigits=2)
            t3_p = _finite_float(decision.target_3, ndigits=2)

            risk_unit = abs(entry_p - sl_p)
            rr_t1 = round(abs(t1_p - entry_p) / risk_unit, 2) if risk_unit > 1e-6 and t1_p > 0 else 0.0
            rr_t2 = round(abs(t2_p - entry_p) / risk_unit, 2) if risk_unit > 1e-6 and t2_p > 0 else 0.0

            pos_pct = _finite_float(getattr(decision, "position_size_pct", 0.0))
            alloc_amt = (pos_pct / 100.0) * 1000000.0 if pos_pct > 0 else 0.0
            shares_est = int(alloc_amt / entry_p) if entry_p > 0 and alloc_amt > 0 else 0

            return StockAnalysisResponse(
                symbol=canonical_sym,
                timestamp=datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
                current_price=_finite_float(cur_px, ndigits=2),
                regime=str(decision.market_regime or "UNKNOWN"),
                signal=str(decision.signal.value if hasattr(decision.signal, "value") else decision.signal),
                grade=str(decision.grade.value if hasattr(decision.grade, "value") else decision.grade),
                total_score=int(decision.confluence_score),
                max_score=int(decision.max_possible_score),
                confidence_pct=_finite_float(decision.confidence, ndigits=1),
                entry_price=entry_p,
                stop_loss=sl_p,
                target_1=t1_p,
                target_2=t2_p,
                target_3=t3_p,
                risk_reward_t1=rr_t1,
                risk_reward_t2=rr_t2,
                position_size_shares=shares_est,
                summary=str(decision.summary or ""),
                signals=[
                    ConfluenceSignalDetailItem(
                        name=str(sd.name),
                        score=int(sd.score),
                        max_score=int(sd.max_score),
                        status=str(sd.signal),
                        description=str(sd.description),
                    )
                    for sd in (decision.signal_details or [])
                ],
                indicators=indicators,
            )

        return await asyncio.to_thread(_analyze)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed running AI analysis for %s: %s", symbol, exc)
        raise HTTPException(status_code=500, detail=f"AI analysis failed: {exc}")


@app.post("/api/backtest/run", response_model=BacktestResponse, tags=["Backtesting"])
async def run_strategy_backtest(payload: BacktestRequest) -> BacktestResponse:
    """Run historical Confluence strategy simulation via core.backtester.Backtester."""
    req_sym = payload.symbol.strip().upper()
    try:
        from core.backtester import Backtester

        def _run() -> BacktestResponse:
            bt = Backtester(initial_capital=float(payload.initial_capital))
            res = bt.run(
                symbol=req_sym,
                period=payload.period.strip().lower(),
                interval=payload.interval.strip().lower(),
                min_confluence_score=int(payload.min_confluence_score),
            )

            eq_points: List[BacktestEquityPoint] = []
            df_eq = getattr(res, "equity_curve", None)
            if df_eq is not None and not df_eq.empty:
                first_close = _finite_float(df_eq["Close"].iloc[0]) if "Close" in df_eq.columns else 0.0
                for _, row in df_eq.iterrows():
                    d_val = row.get("Date", "")
                    d_str = d_val.strftime("%Y-%m-%d %H:%M") if hasattr(d_val, "strftime") else str(d_val)
                    close_val = _finite_float(row.get("Close")) if "Close" in df_eq.columns else 0.0
                    bh_eq = (
                        float(payload.initial_capital) * (close_val / first_close)
                        if first_close > 0 and close_val > 0
                        else float(payload.initial_capital)
                    )
                    eq_points.append(
                        BacktestEquityPoint(
                            date=d_str,
                            equity=_finite_float(row.get("Equity"), ndigits=2),
                            buy_hold_equity=round(bh_eq, 2),
                            drawdown_pct=_finite_float(row.get("Drawdown_Pct"), ndigits=2),
                        )
                    )

            trades_out = [
                BacktestTradeItem(
                    symbol=str(t.symbol),
                    direction=str(t.direction),
                    entry_date=str(t.entry_date),
                    entry_price=_finite_float(t.entry_price, ndigits=2),
                    exit_date=str(t.exit_date),
                    exit_price=_finite_float(t.exit_price, ndigits=2),
                    quantity=int(t.quantity),
                    pnl=_finite_float(t.pnl, ndigits=2),
                    pnl_pct=_finite_float(t.pnl_pct, ndigits=2),
                    r_multiple=_finite_float(t.r_multiple, ndigits=2),
                    holding_days=int(t.holding_days),
                    exit_reason=str(t.exit_reason),
                    confluence_score=int(t.confluence_score),
                    grade=str(t.grade),
                )
                for t in (res.trades or [])
            ]

            return BacktestResponse(
                strategy_name=str(res.strategy_name),
                symbol=str(res.symbol),
                period=str(res.period),
                interval=payload.interval,
                initial_capital=_finite_float(res.initial_capital, ndigits=2),
                final_capital=_finite_float(res.final_capital, ndigits=2),
                total_return=_finite_float(res.total_return, ndigits=2),
                total_return_pct=_finite_float(res.total_return_pct, ndigits=2),
                annualized_return=_finite_float(res.annualized_return, ndigits=2),
                buy_hold_return=_finite_float(res.buy_hold_return, ndigits=2),
                buy_hold_return_pct=_finite_float(res.buy_hold_return_pct, ndigits=2),
                alpha=_finite_float(res.alpha, ndigits=2),
                sharpe_ratio=_finite_float(res.sharpe_ratio, ndigits=2),
                sortino_ratio=_finite_float(res.sortino_ratio, ndigits=2),
                max_drawdown=_finite_float(res.max_drawdown, ndigits=2),
                max_drawdown_duration=int(res.max_drawdown_duration),
                calmar_ratio=_finite_float(res.calmar_ratio, ndigits=2),
                total_trades=int(res.total_trades),
                winning_trades=int(res.winning_trades),
                losing_trades=int(res.losing_trades),
                win_rate=_finite_float(res.win_rate, ndigits=2),
                avg_win=_finite_float(res.avg_win, ndigits=2),
                avg_loss=_finite_float(res.avg_loss, ndigits=2),
                profit_factor=_finite_float(res.profit_factor, ndigits=2),
                avg_r_multiple=_finite_float(res.avg_r_multiple, ndigits=2),
                best_trade=_finite_float(res.best_trade, ndigits=2),
                worst_trade=_finite_float(res.worst_trade, ndigits=2),
                avg_holding_days=_finite_float(res.avg_holding_days, ndigits=1),
                max_consecutive_wins=int(res.max_consecutive_wins),
                max_consecutive_losses=int(res.max_consecutive_losses),
                trades=trades_out,
                equity_curve=eq_points,
            )

        return await asyncio.to_thread(_run)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Backtest run failed for %s: %s", payload.symbol, exc)
        raise HTTPException(status_code=500, detail=f"Backtest execution failed: {exc}")


# ════════════════════════════════════════════════════════
# LIVE WEBSOCKET ENDPOINT
# ════════════════════════════════════════════════════════


@app.websocket("/ws/live")
async def websocket_live(
    websocket: WebSocket,
    env: str = Query(default="main"),
) -> None:
    """Stream selected environment's portfolio, positions, bot status, logs, plus ticks & all env summaries every 2s."""
    env_id = _resolve_env_id(env=env)
    await ws_manager.connect(websocket, env_id=env_id)
    try:
        # Push selected environment snapshot immediately so open positions & portfolio render without delay.
        try:
            per_env, shared = await asyncio.to_thread(_collect_live_ws_messages, [env_id], False)
            for msg in per_env.get(env_id, []) + shared:
                sent = await ws_manager.send_personal_message(msg, websocket)
                if not sent:
                    return
            envs_payload = {"type": "environments", "data": await asyncio.to_thread(_build_environments_summary)}
            sent = await ws_manager.send_personal_message(envs_payload, websocket)
            if not sent:
                return
        except Exception as exc:
            logger.debug("Initial WebSocket push failed: %s", exc)

        while True:
            incoming = await websocket.receive_text()
            if incoming.strip().lower() == "ping":
                await ws_manager.send_personal_message(
                    {"type": "pong", "data": {"timestamp": datetime.now(IST).isoformat()}},
                    websocket,
                )
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("WebSocket connection closed unexpectedly: %s", exc)
    finally:
        ws_manager.disconnect(websocket)


# ════════════════════════════════════════════════════════
# FRONTEND STATIC FILES + SPA FALLBACK (MUST BE LAST ROUTE)
# ════════════════════════════════════════════════════════

if os.path.isdir(FRONTEND_DIST_DIR):
    assets_dir = os.path.join(FRONTEND_DIST_DIR, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_react_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/") or full_path == "api" or full_path.startswith("ws/"):
            raise HTTPException(status_code=404, detail="Endpoint not found")
        candidate = os.path.normpath(os.path.join(FRONTEND_DIST_DIR, full_path))
        if candidate.startswith(os.path.normpath(FRONTEND_DIST_DIR)) and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(FRONTEND_DIST_DIR, "index.html"))
else:
    @app.get("/", tags=["Frontend"])
    async def frontend_not_built() -> Dict[str, Any]:
        return {
            "status": "ok",
            "service": "AlgoTrade AI API",
            "message": "Frontend build not found at frontend/dist. Serve built React assets there or query /api/* and /docs.",
        }
