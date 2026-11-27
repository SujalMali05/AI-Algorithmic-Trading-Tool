"""
AlgoTrade AI - Automated Paper Trading Bot
Runs a background loop that:
1. Monitors open positions & auto-closes on Stop-Loss / Target hits
2. Scans NSE Equities & NIFTY/BANKNIFTY Option Chains using Confluence Engine
3. Automatically executes paper trades when high-grade setups appear
4. Logs all decisions & trades persistently for UI monitoring
"""

import os
import json
import time
import threading
import logging
from datetime import datetime, time as dt_time
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional
import pytz

from config.settings import (
    DATA_DIR,
    DEFAULT_WATCHLIST_INDIA,
    PAPER_TRADING_CAPITAL,
)
from core.data_fetcher import DataFetcher
from core.indicators import TechnicalIndicators
from core.regime_detector import RegimeDetector
from core.confluence_engine import ConfluenceEngine
from core.fno_engine import FnOEngine, INDEX_SPECS, COMMODITY_SPECS, ALL_FNO_SPECS, calculate_option_greeks
from core.paper_trader import PaperTrader
from core.risk_manager import RiskManager
from core.sentiment_analyzer import SentimentAnalyzer

logger = logging.getLogger(__name__)
IST = pytz.timezone("Asia/Kolkata")
LOG_FILE = os.path.join(DATA_DIR, "autotrader_logs.json")
CONFIG_FILE = os.path.join(DATA_DIR, "autotrader_config.json")

GRADE_RANK = {"A+": 4, "A": 3, "B": 2, "C": 1, "NO TRADE": 0}


@dataclass
class AutoTraderConfig:
    mode: str = "ALL"                  # "NSE_STOCKS", "NIFTY_OPTIONS", "BANKNIFTY_OPTIONS", "SENSEX_OPTIONS", "ALL"
    min_grade: str = "B"               # "A+", "A", or "B"
    timeframe: str = "15m"             # "5m", "15m", or "1d"
    interval_seconds: int = 120        # Scan frequency
    max_open_positions: int = 5
    max_daily_trades: int = 8
    lots_per_fno_trade: int = 1
    demo_24_7: bool = True             # Allow running outside 9:15-15:30 IST for testing
    mis_intraday_mode: bool = True     # Auto square-off open Equity trades at 3:15 PM IST
    mis_leverage: int = 5              # Intraday leverage multiplier (1x to 5x)
    enable_reversal_guardian: bool = True  # Breakeven lock (+15%) + News/Opposite Signal Reversal Exit
    fno_exit_profile: str = "BOTH"     # "BOTH" (Auto Intraday+Swing), "INTRADAY" (-15/+15/+28), "SWING" (-28/+35/+75)
    fno_max_one_per_underlying: bool = True  # Limit 1 active F&O contract per underlying (no overlapping strikes)


class AutoTrader:
    """
    Autonomous Paper Trading Bot.
    Thread-safe singleton-friendly controller for Streamlit & headless execution.
    """

    def __init__(self, config: AutoTraderConfig = None):
        os.makedirs(DATA_DIR, exist_ok=True)
        self.config = config if config is not None else self._load_config()
        self.fetcher = DataFetcher()
        self.confluence = ConfluenceEngine(capital=PAPER_TRADING_CAPITAL)
        self.regime_detector = RegimeDetector()
        self.fno_engine = FnOEngine()
        self.paper_trader = PaperTrader(initial_capital=PAPER_TRADING_CAPITAL)
        self.risk_manager = RiskManager(capital=PAPER_TRADING_CAPITAL)
        self.sentiment = SentimentAnalyzer()

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._cycle_count = 0
        self._last_scan_time: Optional[str] = None
        self._daily_trades_count = 0
        self._daily_date = datetime.now(IST).date()
        self._symbol_cooldown: Dict[str, float] = {}  # symbol -> unlock timestamp
        self._reversal_streak: Dict[int, int] = {}    # pos_id -> consecutive opposite high-score cycles
        self._macro_news_cache = (0.0, {"score": 0.0, "mood": "NEUTRAL"})

        self._logs: List[Dict] = self._load_logs()

    @staticmethod
    def _load_config() -> AutoTraderConfig:
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    valid_keys = {k: v for k, v in raw.items() if k in AutoTraderConfig.__dataclass_fields__}
                    return AutoTraderConfig(**valid_keys)
            except Exception as e:
                logger.warning(f"Failed loading saved AutoTraderConfig: {e}")
        return AutoTraderConfig()

    def save_config(self, new_config: AutoTraderConfig):
        self.config = new_config
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(asdict(new_config), f, indent=2)
            self._add_log("INFO", f"Saved configuration permanently ({new_config.mode}, Grade {new_config.min_grade}, {new_config.timeframe}, {new_config.interval_seconds}s).")
        except Exception as e:
            logger.error(f"Failed saving AutoTraderConfig: {e}")

    def _load_logs(self) -> List[Dict]:
        if os.path.exists(LOG_FILE):
            try:
                with open(LOG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        return data[-200:]
            except Exception:
                pass
        return []

    def _save_logs(self):
        try:
            with open(LOG_FILE, "w", encoding="utf-8") as f:
                json.dump(self._logs[-200:], f, indent=2)
        except Exception:
            pass

    def _add_log(self, level: str, message: str):
        entry = {
            "time": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
            "level": level,
            "message": message,
        }
        with self._lock:
            self._logs.append(entry)
            self._logs = self._logs[-200:]
            self._save_logs()
        logger.info(f"[AutoTrader:{level}] {message}")

    def get_logs(self, limit: int = 50) -> List[Dict]:
        with self._lock:
            return list(reversed(self._logs[-limit:]))

    def clear_logs(self):
        with self._lock:
            self._logs = []
            self._save_logs()

    @property
    def is_running(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()

    @property
    def status_summary(self) -> Dict:
        return {
            "running": self.is_running,
            "cycles": self._cycle_count,
            "last_scan": self._last_scan_time or "Never",
            "daily_trades": self._daily_trades_count,
            "mode": self.config.mode,
            "min_grade": self.config.min_grade,
            "demo_24_7": self.config.demo_24_7,
        }

    @staticmethod
    def get_market_session_mode() -> str:
        """
        Market data & trading schedule (IST):
        - 08:50 to 15:50 (Mon-Fri): FULL_MARKET (Equity + Index F&O + Commodities)
        - 15:50 to 23:00 (Mon-Fri): COMMODITY_ONLY (Stop Equity/Index F&O, fetch only Commodities)
        - 23:00 to 08:50 or Weekends: CLOSED
        """
        now = datetime.now(IST)
        if now.weekday() >= 5:
            return "CLOSED"
        t = now.time()
        if dt_time(8, 50) <= t < dt_time(15, 50):
            return "FULL_MARKET"
        if dt_time(15, 50) <= t <= dt_time(23, 0):
            return "COMMODITY_ONLY"
        return "CLOSED"

    @staticmethod
    def is_nse_market_open() -> bool:
        now = datetime.now(IST)
        if now.weekday() >= 5:  # Sat/Sun
            return False
        t = now.time()
        return dt_time(8, 50) <= t <= dt_time(15, 50)

    def start(self):
        if self.is_running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._add_log(
            "INFO",
            f"Auto-Trader STARTED (Mode={self.config.mode}, MinGrade={self.config.min_grade}, 24/7Demo={self.config.demo_24_7})",
        )

    def stop(self):
        self._running = False
        self._add_log("INFO", "Auto-Trader STOPPED by user.")

    def _run_loop(self):
        while self._running:
            try:
                self.run_cycle()
            except Exception as e:
                self._add_log("ERROR", f"Cycle error: {e}")

            # Sleep in 1s increments so stop() responds immediately
            for _ in range(max(self.config.interval_seconds, 10)):
                if not self._running:
                    break
                time.sleep(1)

    def run_cycle(self) -> Dict:
        """
        Execute one complete scan & trade management cycle.
        Returns summary dict of actions taken.
        """
        today = datetime.now(IST).date()
        if today != self._daily_date:
            self._daily_date = today
            self._daily_trades_count = 0

        self._cycle_count += 1
        self._last_scan_time = datetime.now(IST).strftime("%H:%M:%S IST")

        session_mode = self.get_market_session_mode()
        if not self.config.demo_24_7 and session_mode == "CLOSED":
            self._add_log("INFO", "Markets Closed (23:00–08:50 IST). Waiting for 08:50 AM IST.")
            return {"status": "MARKET_CLOSED", "trades_placed": 0, "closed": 0}

        # After 15:50 IST till 23:00 IST -> ONLY fetch & trade Commodities (never Equity/Index F&O)
        if session_mode == "COMMODITY_ONLY":
            allow_equity_and_index = False
            allow_commodity = True
            self._add_log("INFO", "Commodity-Only Window (15:50–23:00 IST): Equity & Index F&O data paused.")
        elif session_mode == "FULL_MARKET":
            allow_equity_and_index = True
            allow_commodity = True
        else:
            # demo_24_7 enabled during 23:00-08:50 or weekend
            allow_equity_and_index = True
            allow_commodity = True

        # 1. Monitor & Update Open Positions (respecting 15:50 cutoff)
        closed_count = self._monitor_open_positions(allow_equity_and_index, allow_commodity)

        # 1a. Smart Reversal Guardian (Breakeven Lock + News/Signal Reversal Exit)
        if getattr(self.config, "enable_reversal_guardian", True):
            closed_count += self._run_reversal_guardian(allow_equity_and_index, allow_commodity)

        # 1b. MIS Intraday Auto Square-Off at 3:15 PM IST (Mon-Fri)
        now_ist = datetime.now(IST)
        in_sq_off_window = (
            now_ist.weekday() < 5
            and dt_time(15, 15) <= now_ist.time() <= dt_time(15, 30)
        )
        if getattr(self.config, "mis_intraday_mode", True) and in_sq_off_window:
            sq_closed = self._auto_square_off_intraday()
            closed_count += sq_closed
            if not self.config.demo_24_7:
                self._add_log("INFO", f"MIS Square-Off Window (15:15-15:30 IST): Closed {sq_closed} equity position(s). No new entries.")
                return {"status": "MIS_SQUARE_OFF", "trades_placed": 0, "closed": closed_count}

        # 2. Check Risk Limits & Max Positions
        open_positions = self.paper_trader.get_open_positions()
        if len(open_positions) >= self.config.max_open_positions:
            self._add_log("INFO", f"Max open positions reached ({len(open_positions)}/{self.config.max_open_positions}). Skipping new entries.")
            return {"status": "MAX_POSITIONS", "trades_placed": 0, "closed": closed_count}

        if self._daily_trades_count >= self.config.max_daily_trades:
            self._add_log("WARN", f"Max daily trades reached ({self._daily_trades_count}). Waiting for tomorrow.")
            return {"status": "MAX_DAILY_TRADES", "trades_placed": 0, "closed": closed_count}

        open_symbols = {p.symbol for p in open_positions}
        trades_placed = 0

        # 3. Scan Index F&O Options (NIFTY / BANKNIFTY / SENSEX) — only 08:50-15:50 IST
        if allow_equity_and_index:
            if self.config.mode in ("NIFTY_OPTIONS", "ALL"):
                if self._scan_and_trade_fno("NIFTY", open_symbols):
                    trades_placed += 1
                    self._daily_trades_count += 1

            if self.config.mode in ("BANKNIFTY_OPTIONS", "ALL"):
                if self._scan_and_trade_fno("BANKNIFTY", open_symbols):
                    trades_placed += 1
                    self._daily_trades_count += 1

            if self.config.mode in ("SENSEX_OPTIONS", "ALL"):
                if self._scan_and_trade_fno("SENSEX", open_symbols):
                    trades_placed += 1
                    self._daily_trades_count += 1

        # 3b. Scan Commodity Options (CRUDEOIL / GOLD / SILVER / NATURALGAS) — 08:50-23:00 IST
        if allow_commodity and self.config.mode in ("COMMODITIES", "ALL"):
            for comm_sym in COMMODITY_SPECS.keys():
                if len(self.paper_trader.get_open_positions()) >= self.config.max_open_positions:
                    break
                if self._daily_trades_count >= self.config.max_daily_trades:
                    break
                if self._scan_and_trade_fno(comm_sym, open_symbols):
                    trades_placed += 1
                    self._daily_trades_count += 1

        # 4. Scan NSE Equity Watchlist — only 08:50-15:50 IST (and not during 15:15-15:30 MIS square-off)
        skip_new_mis = getattr(self.config, "mis_intraday_mode", True) and in_sq_off_window
        if allow_equity_and_index and not skip_new_mis and self.config.mode in ("NSE_STOCKS", "ALL"):
            for sym in DEFAULT_WATCHLIST_INDIA[:8]:
                if len(self.paper_trader.get_open_positions()) >= self.config.max_open_positions:
                    break
                if self._daily_trades_count >= self.config.max_daily_trades:
                    break
                if sym in open_symbols:
                    continue
                if self._scan_and_trade_equity(sym):
                    trades_placed += 1
                    self._daily_trades_count += 1
                    open_symbols.add(sym)

        self._add_log("INFO", f"Cycle #{self._cycle_count} finished. New trades: {trades_placed}, Auto-closed: {closed_count}.")
        return {"status": "OK", "trades_placed": trades_placed, "closed": closed_count}

    def _monitor_open_positions(self, allow_equity_and_index: bool = True, allow_commodity: bool = True) -> int:
        open_pos = self.paper_trader.get_open_positions()
        if not open_pos:
            return 0

        prices: Dict[str, float] = {}
        oc_cache = {}

        for pos in open_pos:
            sym = pos.symbol
            parts = sym.split()
            is_fno_contract = len(parts) == 3 and parts[2] in ("CE", "PE") and parts[0] in ALL_FNO_SPECS
            if is_fno_contract:
                idx, strike_str, opt_type = parts[0], parts[1], parts[2]
                is_comm = idx in COMMODITY_SPECS
                if is_comm and not allow_commodity:
                    continue
                if not is_comm and not allow_equity_and_index:
                    continue
                if idx not in oc_cache:
                    oc_cache[idx] = self.fno_engine.get_option_chain(idx)
                df_c = oc_cache[idx].chain_df
                match = df_c[df_c["Strike"] == float(strike_str)]
                if not match.empty:
                    prices[sym] = float(match.iloc[0][f"{opt_type}_LTP"])
                else:
                    # Deep ITM/OTM strike outside ±12 table: compute live price directly
                    oc_obj = oc_cache[idx]
                    iv_val = ALL_FNO_SPECS[idx].get("base_iv", max(oc_obj.india_vix, 10.0)) / 100.0
                    g = calculate_option_greeks(
                        oc_obj.spot_price, float(strike_str), oc_obj.days_to_expiry, iv_val, option_type=opt_type
                    )
                    prices[sym] = float(g["price"])
            else:
                if not allow_equity_and_index:
                    continue
                rt = self.fetcher.get_realtime_price(sym)
                if rt and rt.get("price", 0) > 0:
                    prices[sym] = float(rt["price"])

        if not prices:
            return 0

        closed_events = self.paper_trader.update_prices(prices)
        for ev in closed_events:
            closed_sym = ev.get("symbol", "")
            if closed_sym:
                self._symbol_cooldown[closed_sym] = time.time() + 1800  # 30-min re-entry cooldown
            self._add_log(
                "TRADE",
                f"AUTO-CLOSED {closed_sym} ({ev.get('reason', 'SL/Target')}): P&L ₹{ev.get('pnl', 0):,.2f}",
            )
        return len(closed_events)

    def _get_macro_news_sentiment(self) -> dict:
        """Fetch global/macro market mood every 5 minutes without spamming RSS feeds."""
        now_ts = time.time()
        if now_ts - self._macro_news_cache[0] < 300:
            return self._macro_news_cache[1]
        try:
            mood = self.sentiment.get_market_mood("global")
            if isinstance(mood, dict):
                self._macro_news_cache = (now_ts, mood)
                return mood
        except Exception:
            pass
        return self._macro_news_cache[1]

    def _run_reversal_guardian(self, allow_equity_and_index: bool, allow_commodity: bool) -> int:
        """
        Protect open positions from sudden macro/news/technical reversals:
        1. Breakeven Lock: At >= +15% unrealized profit, move SL to Entry Price.
        2. Reversal Exit: Close early if opposite Confluence >= 9/15 for 2 cycles,
           OR if Macro News Shock (|score| >= 0.55) aligns with opposite Confluence >= 7/15.
        """
        open_pos = self.paper_trader.get_open_positions()
        if not open_pos:
            return 0

        macro = self._get_macro_news_sentiment()
        macro_score = float(macro.get("score", 0.0))
        closed_rev = 0
        decision_cache = {}

        for pos in open_pos:
            parts = pos.symbol.split()
            is_fno = len(parts) == 3 and parts[2] in ("CE", "PE") and parts[0] in ALL_FNO_SPECS

            if is_fno:
                idx, opt_type = parts[0], parts[2]
                is_comm = idx in COMMODITY_SPECS
                if (is_comm and not allow_commodity) or (not is_comm and not allow_equity_and_index):
                    continue
                # Determine expected bullish/bearish bias of the open option position
                # Buying CE or Selling PE = BULLISH ("LONG"); Buying PE or Selling CE = BEARISH ("SHORT")
                if pos.side == "LONG":
                    pos_bias = "LONG" if opt_type == "CE" else "SHORT"
                else:
                    pos_bias = "SHORT" if opt_type == "CE" else "LONG"
                underlying_yf = ALL_FNO_SPECS[idx]["yf_symbol"]
            else:
                if not allow_equity_and_index:
                    continue
                pos_bias = "LONG" if pos.side == "LONG" else "SHORT"
                underlying_yf = pos.symbol

            # Layer 1: Breakeven Lock at >= +15% unrealized P&L (Entry + 0.5% to cover brokerage)
            if pos.unrealized_pnl_pct >= 15.0 and pos.entry_price > 0:
                be_sl = round(pos.entry_price * 1.005, 2) if pos.side == "LONG" else round(pos.entry_price * 0.995, 2)
                needs_lock = (
                    (pos.side == "LONG" and pos.stop_loss < be_sl)
                    or (pos.side == "SHORT" and pos.stop_loss > be_sl)
                )
                if needs_lock:
                    self.paper_trader.update_stop_loss(pos.id, be_sl, note_suffix="[BREAKEVEN_LOCKED]")
                    self._add_log(
                        "TRADE",
                        f"🛡️ BREAKEVEN LOCKED {pos.symbol}: SL moved to ₹{be_sl:,.2f} (+{pos.unrealized_pnl_pct:.1f}% profit)",
                    )

            # Layer 2: Check Underlying Confluence & News Shock
            if underlying_yf not in decision_cache:
                df, df_higher = self._get_primary_and_higher_df(underlying_yf)
                if df.empty or len(df) < 60:
                    decision_cache[underlying_yf] = None
                else:
                    df_ind = TechnicalIndicators.add_all_indicators(df)
                    decision_cache[underlying_yf] = self.confluence.analyze(
                        df=df_ind, df_higher_tf=df_higher, symbol=underlying_yf
                    )

            dec = decision_cache[underlying_yf]
            if dec is None:
                continue

            opposite_dir = "SHORT" if pos_bias == "LONG" else "LONG"
            is_opposite = dec.direction == opposite_dir
            news_against = (pos_bias == "LONG" and macro_score <= -0.55) or (pos_bias == "SHORT" and macro_score >= 0.55)

            if is_opposite and dec.confluence_score >= 9:
                self._reversal_streak[pos.id] = self._reversal_streak.get(pos.id, 0) + 1
            else:
                self._reversal_streak[pos.id] = 0

            trigger_reason = ""
            if news_against and is_opposite and dec.confluence_score >= 7:
                trigger_reason = f"[NEWS_REVERSAL] News ({macro_score:+.2f}) + {opposite_dir} Confluence {dec.confluence_score}/15"
            elif self._reversal_streak.get(pos.id, 0) >= 2:
                trigger_reason = f"[REVERSAL_GUARDIAN] Confirmed {opposite_dir} Confluence {dec.confluence_score}/15 (2 cycles)"

            if trigger_reason:
                exit_px = pos.current_price if pos.current_price > 0 else pos.entry_price
                res = self.paper_trader.close_position(pos.id, exit_px, reason=trigger_reason)
                if res and "pnl" in res:
                    closed_rev += 1
                    self._symbol_cooldown[pos.symbol] = time.time() + 1800
                    self._reversal_streak.pop(pos.id, None)
                    self._add_log(
                        "WARN",
                        f"🔄 REVERSAL EXIT {pos.symbol} @ ₹{exit_px:,.2f} | P&L ₹{res['pnl']:,.2f} | {trigger_reason}",
                    )

        return closed_rev

    def _get_primary_and_higher_df(self, symbol: str):
        """Fetch primary timeframe (5m/15m/1d) and higher timeframe (1d) data."""
        tf = getattr(self.config, "timeframe", "15m")
        if tf == "5m":
            df_primary = self.fetcher.get_stock_data(symbol, period="5d", interval="5m")
            df_higher = self.fetcher.get_stock_data(symbol, period="6mo", interval="1d")
        elif tf == "15m":
            df_primary = self.fetcher.get_stock_data(symbol, period="1mo", interval="15m")
            df_higher = self.fetcher.get_stock_data(symbol, period="6mo", interval="1d")
        else:
            df_primary = self.fetcher.get_stock_data(symbol, period="6mo", interval="1d")
            df_higher = None
        return df_primary, df_higher

    def _scan_and_trade_fno(self, index_symbol: str, open_symbols: set) -> bool:
        if getattr(self.config, "fno_max_one_per_underlying", True):
            if any(sym.startswith(f"{index_symbol} ") for sym in open_symbols):
                return False

        spec = ALL_FNO_SPECS[index_symbol]
        df, df_higher = self._get_primary_and_higher_df(spec["yf_symbol"])
        if df.empty or len(df) < 60:
            return False

        df_ind = TechnicalIndicators.add_all_indicators(df)
        regime = self.regime_detector.detect(df_ind)
        decision = self.confluence.analyze(df=df_ind, df_higher_tf=df_higher, symbol=spec["yf_symbol"])

        min_req = GRADE_RANK.get(self.config.min_grade, 2)
        got_rank = GRADE_RANK.get(decision.grade.value, 0)

        if got_rank < min_req or decision.direction == "NONE":
            self._add_log(
                "SCAN",
                f"{index_symbol}: Score {decision.confluence_score}/15 (Grade {decision.grade.value}, Regime {regime.regime.value}) — No F&O entry.",
            )
            return False

        setup = self.fno_engine.recommend_option_trade(
            index_symbol=index_symbol,
            spot_direction=decision.direction,
            regime_name=regime.regime.value,
            confluence_score=decision.confluence_score,
            grade=decision.grade.value,
            lots=self.config.lots_per_fno_trade,
            exit_profile=getattr(self.config, "fno_exit_profile", "BOTH"),
        )
        if not setup or setup.contract_name in open_symbols or setup.entry_premium < 0.50:
            return False
        if time.time() < self._symbol_cooldown.get(setup.contract_name, 0):
            return False

        order = self.paper_trader.place_order(
            symbol=setup.contract_name,
            side=setup.action,
            quantity=setup.quantity,
            order_type="MARKET",
            price=setup.entry_premium,
            stop_loss=setup.stop_loss_premium,
            target_1=setup.target_1_premium,
            target_2=setup.target_2_premium,
            target_3=round(setup.entry_premium * 5.0, 2) if setup.action == "BUY" else 0.0,
            grade=setup.grade,
            confluence_score=setup.confluence_score,
            notes=f"Auto-Trader F&O | {setup.strategy_name} | Expiry {setup.expiry_date}",
        )
        if order.status == "FILLED":
            open_symbols.add(setup.contract_name)
            self._add_log(
                "TRADE",
                f"AUTO-EXECUTED {setup.action} {setup.contract_name} x{setup.quantity} ({setup.strategy_name}) @ ₹{setup.entry_premium:.2f} | SL ₹{setup.stop_loss_premium:.2f} | T1 ₹{setup.target_1_premium:.2f}",
            )
            return True
        return False

    def _scan_and_trade_equity(self, symbol: str) -> bool:
        df, df_higher = self._get_primary_and_higher_df(symbol)
        if df.empty or len(df) < 60:
            return False

        df_ind = TechnicalIndicators.add_all_indicators(df)
        decision = self.confluence.analyze(df=df_ind, df_higher_tf=df_higher, symbol=symbol)

        min_req = GRADE_RANK.get(self.config.min_grade, 2)
        got_rank = GRADE_RANK.get(decision.grade.value, 0)

        if got_rank < min_req or decision.direction not in ("LONG", "SHORT"):
            return False

        pos_size = self.risk_manager.calculate_position_size(
            entry_price=decision.entry_price,
            stop_loss=decision.stop_loss,
            grade=decision.grade.value,
            regime=decision.market_regime,
        )
        if pos_size.shares <= 0:
            return False

        qty = pos_size.shares
        lev = getattr(self.config, "mis_leverage", 5) if getattr(self.config, "mis_intraday_mode", True) else 1
        if lev > 1 and decision.entry_price > 0:
            max_affordable = int((self.paper_trader.cash * 0.90) / decision.entry_price)
            qty = max(1, min(qty * lev, max_affordable))

        tag = f"MIS {lev}x" if getattr(self.config, "mis_intraday_mode", True) else "CNC 1x"
        side = "BUY" if decision.direction == "LONG" else "SELL"
        order = self.paper_trader.place_order(
            symbol=symbol,
            side=side,
            quantity=qty,
            order_type="MARKET",
            price=decision.entry_price,
            stop_loss=decision.stop_loss,
            target_1=decision.target_1,
            target_2=decision.target_2,
            target_3=decision.target_3,
            grade=decision.grade.value,
            confluence_score=decision.confluence_score,
            notes=f"Auto-Trader Equity [{tag}] | Score {decision.confluence_score}/15",
        )
        if order.status == "FILLED":
            self._add_log(
                "TRADE",
                f"AUTO-EXECUTED {side} {symbol} x{qty} [{tag}] @ ₹{decision.entry_price:,.2f} | Grade {decision.grade.value}",
            )
            return True
        return False

    def _auto_square_off_intraday(self) -> int:
        """Close all open Equity MIS positions at 3:15 PM IST (never closes F&O or Commodities)."""
        open_pos = self.paper_trader.get_open_positions()
        closed = 0
        for pos in open_pos:
            parts = pos.symbol.split()
            is_fno = len(parts) == 3 and parts[2] in ("CE", "PE") and parts[0] in ALL_FNO_SPECS
            if is_fno:
                continue
            rt = self.fetcher.get_realtime_price(pos.symbol)
            exit_px = float(rt["price"]) if (rt and rt.get("price", 0) > 0) else pos.current_price
            res = self.paper_trader.close_position(pos.id, exit_px, reason="MIS 3:15 PM Auto Square-Off")
            if res and "pnl" in res:
                closed += 1
                self._symbol_cooldown[pos.symbol] = time.time() + 1800
                self._add_log(
                    "TRADE",
                    f"MIS AUTO SQUARE-OFF {pos.symbol} @ ₹{exit_px:,.2f} | P&L ₹{res['pnl']:,.2f}",
                )
        return closed
