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
import math
import time
import threading
import logging
from datetime import datetime, time as dt_time
from dataclasses import dataclass, asdict, field
from typing import List, Dict, Optional, Tuple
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
from core.index_breadth_engine import IndexBreadthEngine

logger = logging.getLogger(__name__)
IST = pytz.timezone("Asia/Kolkata")
LOG_FILE = os.path.join(DATA_DIR, "autotrader_logs.json")
CONFIG_FILE = os.path.join(DATA_DIR, "autotrader_config.json")
LOCK_FILE = os.path.join(DATA_DIR, "autotrader.lock")

TRADING_ENVIRONMENTS: Dict[str, Dict] = {
    "main": {
        "id": "main",
        "label": "Main (Active)",
        "short_label": "Main ₹10L",
        "capital": float(PAPER_TRADING_CAPITAL),
        "db_path": os.path.join(DATA_DIR, "algotrade.db"),
        "config_file": CONFIG_FILE,
        "log_file": LOG_FILE,
        "lock_file": LOCK_FILE,
        "default_lots": 1,
    },
    "10k": {
        "id": "10k",
        "label": "Test ₹10,000",
        "short_label": "₹10K Test",
        "capital": 10000.0,
        "db_path": os.path.join(DATA_DIR, "algotrade_10k.db"),
        "config_file": os.path.join(DATA_DIR, "autotrader_config_10k.json"),
        "log_file": os.path.join(DATA_DIR, "autotrader_logs_10k.json"),
        "lock_file": os.path.join(DATA_DIR, "autotrader_10k.lock"),
        "default_lots": 1,
    },
    "20k": {
        "id": "20k",
        "label": "Test ₹20,000",
        "short_label": "₹20K Test",
        "capital": 20000.0,
        "db_path": os.path.join(DATA_DIR, "algotrade_20k.db"),
        "config_file": os.path.join(DATA_DIR, "autotrader_config_20k.json"),
        "log_file": os.path.join(DATA_DIR, "autotrader_logs_20k.json"),
        "lock_file": os.path.join(DATA_DIR, "autotrader_20k.lock"),
        "default_lots": 1,
    },
    "30k": {
        "id": "30k",
        "label": "Test ₹30,000",
        "short_label": "₹30K Test",
        "capital": 30000.0,
        "db_path": os.path.join(DATA_DIR, "algotrade_30k.db"),
        "config_file": os.path.join(DATA_DIR, "autotrader_config_30k.json"),
        "log_file": os.path.join(DATA_DIR, "autotrader_logs_30k.json"),
        "lock_file": os.path.join(DATA_DIR, "autotrader_30k.lock"),
        "default_lots": 1,
    },
}


def get_trading_env_spec(env_id: Optional[str] = None) -> Dict:
    """Resolve environment key ('main', '10k', '20k', '30k') cleanly with fallback to 'main'."""
    key = str(env_id or "main").strip().lower()
    return dict(TRADING_ENVIRONMENTS.get(key, TRADING_ENVIRONMENTS["main"]))


# Module-level shared caches across concurrent environments (main / 10k / 20k / 30k)
# so identical indicator/confluence/sentiment work is computed once per candle/window.
_SHARED_CACHE_LOCK = threading.Lock()
_SHARED_MACRO_NEWS_CACHE: Dict[str, tuple] = {}
_SHARED_FNO_ANALYSIS_CACHE: Dict[tuple, tuple] = {}
_SHARED_BREADTH_HISTORY: Dict[str, List[tuple]] = {}  # index_symbol -> [(session_date_str, ts, weighted_score)]


def _is_pid_running(pid: int) -> bool:
    """Return True if a process with the given PID is currently alive (Windows & POSIX)."""
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            SYNCHRONIZE = 0x00100000
            WAIT_TIMEOUT = 0x00000102
            k32 = ctypes.windll.kernel32
            handle = k32.OpenProcess(SYNCHRONIZE, False, int(pid))
            if not handle:
                return False
            try:
                return k32.WaitForSingleObject(handle, 0) == WAIT_TIMEOUT
            finally:
                k32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False

GRADE_RANK = {"A+": 4, "A": 3, "B": 2, "C": 1, "NO TRADE": 0}
ALL_TRADING_CATEGORIES = [
    "NIFTY_OPTIONS",
    "BANKNIFTY_OPTIONS",
    "SENSEX_OPTIONS",
    "COMMODITIES",
    "NSE_STOCKS",
]


@dataclass
class AutoTraderConfig:
    mode: str = "ALL"                  # Summary label ("ALL", "NONE", or selected categories)
    active_categories: List[str] = field(default_factory=lambda: list(ALL_TRADING_CATEGORIES))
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
    enable_index_breadth: bool = True  # Weighted constituent breadth boost + fakeout filter for NIFTY/BANKNIFTY/SENSEX
    fno_intraday_square_off: bool = True  # Auto square-off NIFTY/BANKNIFTY/SENSEX at 3:25 PM & Commodities at 11:25 PM IST
    max_trade_capital_pct: float = 50.0   # Max % of total equity allocated to any single new trade (prevents small-account blowups)

    def is_category_active(self, category: str) -> bool:
        """Return True only if the given category checkbox is ticked."""
        cats = getattr(self, "active_categories", None)
        if cats is not None:
            return category in cats
        return self.mode in (category, "ALL")


class AutoTrader:
    """
    Autonomous Paper Trading Bot.
    Thread-safe singleton-friendly controller for Streamlit & headless execution.
    """

    def __init__(
        self,
        config: AutoTraderConfig = None,
        env_id: str = "main",
        fetcher: Optional[DataFetcher] = None,
    ):
        os.makedirs(DATA_DIR, exist_ok=True)
        self.env_spec = get_trading_env_spec(env_id)
        self.env_id: str = self.env_spec["id"]
        self._config_file: str = self.env_spec["config_file"]
        self._log_file: str = self.env_spec["log_file"]
        self._lock_file: str = self.env_spec["lock_file"]
        self._initial_capital: float = float(self.env_spec["capital"])

        self.config = config if config is not None else self._load_config()
        self.fetcher = fetcher if fetcher is not None else DataFetcher()
        self.confluence = ConfluenceEngine(capital=self._initial_capital)
        self.regime_detector = RegimeDetector()
        self.fno_engine = FnOEngine()
        self.paper_trader = PaperTrader(
            db_path=self.env_spec["db_path"],
            initial_capital=self._initial_capital,
        )
        self.risk_manager = RiskManager(capital=self._initial_capital)
        self.sentiment = SentimentAnalyzer()
        self.breadth_engine = IndexBreadthEngine(self.fetcher)

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._sq_off_lock = threading.Lock()
        self._cycle_count = 0
        self._last_scan_time: Optional[str] = None
        self._daily_trades_count = 0
        self._daily_date = datetime.now(IST).date()
        self._symbol_cooldown: Dict[str, float] = {}  # symbol -> unlock timestamp
        self._reversal_streak: Dict[int, int] = {}    # pos_id -> consecutive opposite high-score cycles
        self._dead_breadth_streak: Dict[int, int] = {}  # pos_id -> consecutive opposing breadth cycles for old losers
        self._dir_loss_cache: Dict[str, tuple] = {}   # f"{base}:{dir}" -> (date_str, ts, count)
        self._macro_news_cache: Dict[str, tuple] = {}
        self._symbol_sentiment_cache: Dict[str, tuple] = {}
        self._cash_skip_log_ts: Dict[str, float] = {}
        self._last_ws_retry_ts: float = 0.0
        self._entry_window_log_ts: Dict[str, float] = {}

        self._logs: List[Dict] = self._load_logs()

    @staticmethod
    def _parse_config_file(path: str) -> Optional[AutoTraderConfig]:
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                valid_keys = {k: v for k, v in raw.items() if k in AutoTraderConfig.__dataclass_fields__}
                if "active_categories" not in valid_keys:
                    saved_mode = valid_keys.get("mode", "ALL")
                    valid_keys["active_categories"] = (
                        list(ALL_TRADING_CATEGORIES)
                        if saved_mode == "ALL"
                        else ([saved_mode] if saved_mode in ALL_TRADING_CATEGORIES else [])
                    )
                return AutoTraderConfig(**valid_keys)
        except Exception as e:
            logger.warning(f"Failed loading AutoTraderConfig ({path}): {e}")
        return None

    def _load_config(self) -> AutoTraderConfig:
        loaded = self._parse_config_file(self._config_file)
        if loaded is not None:
            return loaded

        # First-time initialization for isolated small-capital test environments:
        # mirror active market selections from main config, enforcing 1 lot & 1x cash sizing.
        if self.env_id != "main":
            base_cfg = self._parse_config_file(CONFIG_FILE) or AutoTraderConfig()
            cfg_dict = asdict(base_cfg)
            cfg_dict["lots_per_fno_trade"] = int(self.env_spec.get("default_lots", 1))
            cfg_dict["mis_leverage"] = 1
            cfg_dict["max_trade_capital_pct"] = 100.0
            seeded = AutoTraderConfig(**cfg_dict)
            try:
                with open(self._config_file, "w", encoding="utf-8") as f:
                    json.dump(asdict(seeded), f, indent=2)
            except Exception:
                pass
            return seeded
        return AutoTraderConfig()

    def save_config(self, new_config: AutoTraderConfig):
        self.config = new_config
        try:
            with open(self._config_file, "w", encoding="utf-8") as f:
                json.dump(asdict(new_config), f, indent=2)
            self._add_log("INFO", f"Saved configuration permanently ({new_config.mode}, Grade {new_config.min_grade}, {new_config.timeframe}, {new_config.interval_seconds}s).")
        except Exception as e:
            logger.error(f"Failed saving AutoTraderConfig: {e}")

    def _load_logs(self) -> List[Dict]:
        if os.path.exists(self._log_file):
            try:
                with open(self._log_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        return data[-200:]
            except Exception:
                pass
        return []

    def _save_logs(self):
        try:
            with open(self._log_file, "w", encoding="utf-8") as f:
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
        logger.info(f"[AutoTrader:{self.env_id}:{level}] {message}")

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
        Real Indian exchange market schedule (IST):
        - 09:15 to 15:30 (Mon-Fri): FULL_MARKET (NSE/BSE Equity & Index F&O + MCX Commodities)
        - 09:00 to 09:15 & 15:30 to 23:30 (Mon-Fri): COMMODITY_ONLY (MCX active; Equity & Index F&O closed)
        - 23:30 to 09:00 or Weekends: CLOSED
        """
        now = datetime.now(IST)
        if now.weekday() >= 5:
            return "CLOSED"
        t = now.time()
        if dt_time(9, 15) <= t < dt_time(15, 30):
            return "FULL_MARKET"
        if (dt_time(9, 0) <= t < dt_time(9, 15)) or (dt_time(15, 30) <= t <= dt_time(23, 30)):
            return "COMMODITY_ONLY"
        return "CLOSED"

    @staticmethod
    def is_nse_market_open() -> bool:
        now = datetime.now(IST)
        if now.weekday() >= 5:  # Sat/Sun
            return False
        t = now.time()
        return dt_time(9, 15) <= t < dt_time(15, 30)

    def _acquire_process_lock(self) -> bool:
        """Ensure only ONE AutoTrader loop can run across all Python UI servers (FastAPI/Streamlit)."""
        my_pid = os.getpid()
        if os.path.exists(self._lock_file):
            try:
                with open(self._lock_file, "r", encoding="utf-8") as f:
                    raw = f.read().strip()
                holder_pid = int(raw) if raw else 0
                if holder_pid and holder_pid != my_pid and _is_pid_running(holder_pid):
                    return False
            except Exception:
                pass
        try:
            with open(self._lock_file, "w", encoding="utf-8") as f:
                f.write(str(my_pid))
        except Exception:
            pass
        return True

    def _release_process_lock(self):
        my_pid = os.getpid()
        try:
            if os.path.exists(self._lock_file):
                with open(self._lock_file, "r", encoding="utf-8") as f:
                    raw = f.read().strip()
                if not raw or int(raw) == my_pid:
                    os.remove(self._lock_file)
        except Exception:
            pass

    @staticmethod
    def _extract_expiry(notes: str) -> Optional[str]:
        import re
        m = re.search(r"Expiry[:\s]+([0-9]{1,2}-[A-Za-z]{3}-[0-9]{4})", str(notes or ""), re.IGNORECASE)
        return m.group(1).strip() if m else None

    def _ensure_live_socket_stream(self, force: bool = False) -> None:
        """Ensure Angel One SmartWebSocketV2 is connected & streaming open position tokens (Paper Mode data only)."""
        try:
            from core.broker_angelone import get_angelone_broker
            brk = get_angelone_broker()
            if not brk.has_credentials():
                return
            now_ts = time.time()
            ws_live = bool(getattr(brk, "_ws_connected", False))
            if not ws_live and not force and (now_ts - self._last_ws_retry_ts < 60.0):
                return
            if not ws_live:
                self._last_ws_retry_ts = now_ts
            extra = []
            for pos in self.paper_trader.get_open_positions():
                extra.append((pos.symbol, self._extract_expiry(pos.notes)))
            ok, msg = brk.start_default_stream(extra_symbols=extra)
            if ok and (not ws_live or not getattr(self, "_ws_boot_logged", False)):
                self._ws_boot_logged = True
                self._add_log("INFO", f"📡 Live Exchange Socket: {msg}")
        except Exception as exc:
            logger.debug("Live socket stream setup skipped: %s", exc)

    def _get_trade_budget(self, open_positions: Optional[List] = None) -> float:
        """
        Compute maximum single-trade capital allowed:
        - When max_trade_capital_pct >= 100: uncapped — allow full available cash (minus ~0.5% brokerage/fee buffer).
        - Otherwise: min(90% free cash, max_trade_capital_pct % of total equity).
        """
        cash = max(0.0, float(self.paper_trader.cash))
        pct = min(max(float(getattr(self.config, "max_trade_capital_pct", 50.0) or 50.0), 10.0), 100.0)
        if pct >= 100.0:
            return cash * 0.995
        available_cash = cash * 0.90
        pos_list = open_positions if open_positions is not None else self.paper_trader.get_open_positions()
        open_mkt = sum(max(0.0, float(p.quantity) * float(p.current_price)) for p in pos_list)
        total_equity = max(cash + open_mkt, float(self._initial_capital) * 0.25)
        cap_budget = total_equity * (pct / 100.0)
        return min(available_cash, cap_budget)

    def _sl_cooldown_seconds(self) -> int:
        """Timeframe-aware post-close cooldown: 10 min on 5m, 15 min on 15m, 30 min on 1h/1d."""
        tf = str(getattr(self.config, "timeframe", "15m") or "15m").lower()
        if tf == "5m":
            return 600
        if tf == "15m":
            return 900
        return 1800

    @staticmethod
    def _infer_directional_bias(symbol: str, side: str = "LONG") -> str:
        """Infer underlying LONG/SHORT directional bias for an option or equity position."""
        parts = str(symbol or "").split()
        pos_side = "SHORT" if str(side).upper() == "SHORT" else "LONG"
        if len(parts) == 3 and parts[2] in ("CE", "PE") and parts[0] in ALL_FNO_SPECS:
            opt_type = parts[2]
            if pos_side == "LONG":
                return "LONG" if opt_type == "CE" else "SHORT"
            return "SHORT" if opt_type == "CE" else "LONG"
        return pos_side

    def _set_post_close_cooldown(self, symbol: str, reason: str, side: str = "LONG") -> None:
        """Apply short contract cooldown and same-direction underlying cooldown on SL/Reversal."""
        if not symbol:
            return
        cd_secs = self._sl_cooldown_seconds()
        now_ts = time.time()
        self._symbol_cooldown[symbol] = now_ts + cd_secs
        r_low = str(reason or "").lower()
        if "stop" in r_low or "reversal" in r_low or "dead_trade" in r_low:
            parts = symbol.split()
            base_sym = parts[0] if (len(parts) == 3 and parts[2] in ("CE", "PE") and parts[0] in ALL_FNO_SPECS) else symbol
            bias = self._infer_directional_bias(symbol, side)
            self._symbol_cooldown[f"{base_sym}:{bias}"] = now_ts + cd_secs
            self._dir_loss_cache.pop(f"{base_sym}:{bias}", None)

    def _is_in_cooldown(self, key: str, confluence_score: Optional[int] = None) -> bool:
        """Return True if key is cooling down (only exceptional Grade A+ >= 12/15 bypasses cooldown)."""
        if confluence_score is not None and confluence_score >= 12:
            return False
        return time.time() < self._symbol_cooldown.get(key, 0.0)

    def _get_today_directional_sl_losses(self, base_sym: str, direction: str) -> int:
        """Count today's real SL/Guardian red losses for (underlying, direction); wins & BE slips excluded."""
        today_str = datetime.now(IST).strftime("%Y-%m-%d")
        cache_key = f"{base_sym}:{direction}"
        now_ts = time.time()
        cached = self._dir_loss_cache.get(cache_key)
        if cached and cached[0] == today_str and (now_ts - cached[1] < 10.0):
            return int(cached[2])

        count = 0
        try:
            with self.paper_trader._get_connection() as conn:
                rows = conn.execute(
                    "SELECT symbol, side, entry_price, quantity, realized_pnl, notes "
                    "FROM positions WHERE status != 'OPEN' AND exit_time LIKE ? AND realized_pnl < 0 "
                    "AND (symbol = ? OR symbol LIKE ?)",
                    (f"{today_str}%", base_sym, f"{base_sym} %"),
                ).fetchall()
            for row in rows:
                if self._infer_directional_bias(row["symbol"], row["side"]) != direction:
                    continue
                notes_up = str(row["notes"] or "").upper()
                is_risk_exit = any(
                    tok in notes_up
                    for tok in ("STOP LOSS", "STOP-LOSS", "REVERSAL_GUARDIAN", "NEWS_REVERSAL", "DEAD_TRADE")
                )
                if not is_risk_exit:
                    continue
                cap = float(row["entry_price"] or 0.0) * float(row["quantity"] or 0.0)
                loss_pct = (float(row["realized_pnl"] or 0.0) / cap * 100.0) if cap > 0 else -100.0
                # Ignore tiny < 3% commission slips on BREAKEVEN_LOCKED exits
                if "[BREAKEVEN_LOCKED]" in notes_up and loss_pct > -3.0:
                    continue
                count += 1
        except Exception as e:
            logger.debug("Directional loss count error (%s %s): %s", base_sym, direction, e)

        self._dir_loss_cache[cache_key] = (today_str, now_ts, count)
        return count

    def _apply_stepped_profit_trailing(self, pos, source_tag: str = "") -> bool:
        """
        Step SL upward as unrealized profit grows without prematurely exiting runner lots:
        +15% -> +0.5% (BE Lock), +20% -> +8.0%, +28% -> +16.0%.
        """
        if getattr(pos, "entry_price", 0.0) <= 0:
            return False
        pct = float(getattr(pos, "unrealized_pnl_pct", 0.0) or 0.0)
        if pct < 15.0:
            return False

        tiers = (
            (28.0, 0.16, "[PROFIT_LOCKED]"),
            (20.0, 0.08, "[PROFIT_LOCKED]"),
            (15.0, 0.005, "[BREAKEVEN_LOCKED]"),
        )
        lock_frac = 0.005
        tag = "[BREAKEVEN_LOCKED]"
        for min_pct, frac, tier_tag in tiers:
            if pct >= min_pct:
                lock_frac = frac
                tag = tier_tag
                break

        raw_sl = pos.entry_price * (1.0 + lock_frac) if pos.side == "LONG" else pos.entry_price * (1.0 - lock_frac)
        new_sl = self.paper_trader._round_tick(raw_sl, pos.symbol)
        needs_lock = (
            (pos.side == "LONG" and pos.stop_loss < new_sl)
            or (pos.side == "SHORT" and (pos.stop_loss <= 0 or pos.stop_loss > new_sl))
        )
        if not needs_lock:
            return False

        notes_str = str(getattr(pos, "notes", "") or "")
        suffix_parts = []
        if "[BREAKEVEN_LOCKED]" not in notes_str:
            suffix_parts.append("[BREAKEVEN_LOCKED]")
        if tag != "[BREAKEVEN_LOCKED]" and tag not in notes_str:
            suffix_parts.append(tag)
        note_suffix = " | ".join(suffix_parts)

        self.paper_trader.update_stop_loss(pos.id, new_sl, note_suffix=note_suffix)
        pos.stop_loss = new_sl
        prefix = f"{source_tag} " if source_tag else ""
        tier_label = "BREAKEVEN LOCKED" if lock_frac < 0.02 else f"PROFIT TRAILED (+{lock_frac * 100:.0f}%)"
        self._add_log(
            "TRADE",
            f"🛡️ {prefix}{tier_label} {pos.symbol}: SL moved to ₹{new_sl:,.2f} (+{pct:.1f}% live)",
        )
        return True

    def _monitor_live_ticks_fast(self) -> int:
        """
        Real-time 2-second Paper SL/Target & Breakeven monitor powered by Angel One SmartWebSocketV2 ticks.
        Executes strictly in local PaperTrader SQLite (zero real exchange orders).
        """
        session_mode = self.get_market_session_mode()
        if session_mode == "CLOSED" and not self.config.demo_24_7:
            return 0
        allow_eq_idx = (session_mode == "FULL_MARKET") or self.config.demo_24_7
        allow_comm = True

        try:
            from core.broker_angelone import get_angelone_broker
            brk = get_angelone_broker()
            if not brk.is_logged_in or not getattr(brk, "_ws_connected", False):
                return 0
        except Exception:
            return 0

        open_pos = self.paper_trader.get_open_positions()
        if not open_pos:
            return 0

        fast_prices: Dict[str, float] = {}
        spot_tokens = {"NIFTY": "26000", "BANKNIFTY": "26009", "SENSEX": "99919000"}
        vix_val = max(float(getattr(self.fno_engine, "_last_vix", 14.0) or 14.0), 10.0)

        for pos in open_pos:
            sym = pos.symbol
            parts = sym.split()
            is_fno = len(parts) == 3 and parts[2] in ("CE", "PE") and parts[0] in ALL_FNO_SPECS
            if is_fno:
                idx, strike_str, opt_type = parts[0], parts[1], parts[2]
                is_comm = idx in COMMODITY_SPECS
                if (is_comm and not allow_comm) or (not is_comm and not allow_eq_idx):
                    continue

                # 1. Prefer direct live Angel One WebSocket tick for the exact option contract (NFO/BFO/MCX)
                new_px: Optional[float] = None
                exp_str = self._extract_expiry(pos.notes)
                opt_res = brk.resolve_option_contract(sym, exp_str)
                if opt_res:
                    opt_tick = brk.get_live_tick(opt_res[2])
                    if opt_tick and opt_tick.get("ltp") and float(opt_tick["ltp"]) > 0:
                        new_px = float(opt_tick["ltp"])

                # 2. Fallback: Spot-anchored Greeks via live Index WebSocket tick
                if new_px is None and not is_comm:
                    tok = spot_tokens.get(idx)
                    tick = brk.get_live_tick(tok) if tok else None
                    if tick and tick.get("ltp") and float(tick["ltp"]) > 0:
                        live_spot = float(tick["ltp"])
                        try:
                            _, dte = self.fno_engine._next_weekly_expiry(idx)
                            iv_dec = max(vix_val, 10.0) / 100.0
                            g = calculate_option_greeks(
                                live_spot, float(strike_str), dte, iv_dec, option_type=opt_type
                            )
                            new_px = float(g["price"])
                        except Exception:
                            new_px = None

                if new_px is None or new_px <= 0:
                    continue
                if pos.current_price > 0 and (new_px < pos.current_price * 0.40 or new_px > pos.current_price * 2.50):
                    continue
                fast_prices[sym] = new_px
            else:
                if not allow_eq_idx:
                    continue
                resolved = brk.resolve_yfinance_symbol(sym)
                if not resolved:
                    continue
                tick = brk.get_live_tick(resolved[2])
                if tick and tick.get("ltp") and float(tick["ltp"]) > 0:
                    new_px = float(tick["ltp"])
                    if pos.current_price > 0 and (new_px < pos.current_price * 0.40 or new_px > pos.current_price * 2.50):
                        continue
                    fast_prices[sym] = new_px

        if not fast_prices:
            return 0

        side_map = {p.symbol: p.side for p in open_pos}
        closed_events = self.paper_trader.update_prices(fast_prices)
        for ev in closed_events:
            closed_sym = ev.get("symbol", "")
            reason_txt = str(ev.get("reason", "SL/Target"))
            if closed_sym:
                self._set_post_close_cooldown(closed_sym, reason_txt, side=side_map.get(closed_sym, "LONG"))
            self._add_log(
                "TRADE",
                f"⚡ SOCKET AUTO-CLOSED {closed_sym} ({reason_txt}): P&L ₹{ev.get('pnl', 0):,.2f}",
            )

        # Real-time stepped profit trailing (+15% -> +0.5%, +20% -> +8%, +28% -> +16%)
        if getattr(self.config, "enable_reversal_guardian", True):
            for pos in self.paper_trader.get_open_positions():
                if pos.symbol in fast_prices:
                    self._apply_stepped_profit_trailing(pos, source_tag="SOCKET")
        return len(closed_events)

    def start(self):
        if self.is_running:
            return
        if not self._acquire_process_lock():
            self._add_log(
                "WARN",
                "Auto-Trader is already running in another server process (duplicate start blocked).",
            )
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        threading.Thread(target=self._ensure_live_socket_stream, daemon=True).start()
        self._add_log(
            "INFO",
            f"Auto-Trader STARTED (Mode={self.config.mode}, MinGrade={self.config.min_grade}, 24/7Demo={self.config.demo_24_7})",
        )

    def stop(self):
        self._running = False
        self._release_process_lock()
        self._add_log("INFO", "Auto-Trader STOPPED by user.")

    def _run_loop(self):
        try:
            self._ensure_live_socket_stream(force=True)
            # Stagger secondary environments cleanly so bots reuse warmed caches & avoid SmartAPI bursts
            initial_stagger = {"10k": 3, "20k": 6, "30k": 9}.get(self.env_id, 0)
            for _ in range(initial_stagger):
                if not self._running:
                    return
                time.sleep(1)
            while self._running:
                try:
                    self.run_cycle()
                except Exception as e:
                    self._add_log("ERROR", f"Cycle error: {e}")

                # Sleep in 1s increments; monitor live WebSocket ticks every 2s for instant SL/Target execution
                total_wait = max(self.config.interval_seconds, 10)
                for sec in range(total_wait):
                    if not self._running:
                        break
                    if sec > 0 and sec % 2 == 0:
                        try:
                            self._monitor_live_ticks_fast()
                            self._run_scheduled_square_offs()
                        except Exception:
                            pass
                    time.sleep(1)
        finally:
            self._release_process_lock()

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
            self._add_log("INFO", "Markets Closed (23:30–09:00 IST). Waiting for 09:00 AM IST.")
            return {"status": "MARKET_CLOSED", "trades_placed": 0, "closed": 0}

        # Outside 09:15–15:30 IST (09:00–09:15 & 15:30–23:30) -> ONLY fetch & trade MCX Commodities
        if session_mode == "COMMODITY_ONLY":
            allow_equity_and_index = False
            allow_commodity = True
            self._add_log("INFO", "Commodity-Only Window (MCX 09:00–23:30 IST): NSE/BSE Equity & Index F&O closed.")
        elif session_mode == "FULL_MARKET":
            allow_equity_and_index = True
            allow_commodity = True
        else:
            # demo_24_7 enabled during 23:30-09:00 or weekend
            allow_equity_and_index = True
            allow_commodity = True

        # 1. Monitor & Update Open Positions (respecting 15:30 NSE/BSE cutoff)
        closed_count = self._monitor_open_positions(allow_equity_and_index, allow_commodity)

        # 1a. Smart Reversal Guardian (Breakeven Lock + News/Signal Reversal Exit)
        if getattr(self.config, "enable_reversal_guardian", True):
            closed_count += self._run_reversal_guardian(allow_equity_and_index, allow_commodity)

        # 1b. Scheduled Intraday Square-Offs (Mon-Fri IST):
        #     - 15:15-15:30 IST: Equity MIS
        #     - 15:25-15:30 IST: Index F&O (NIFTY, BANKNIFTY, SENSEX)
        #     - 23:25-23:30 IST: MCX Commodities (CRUDEOIL, GOLD, SILVER, NATURALGAS)
        windows = self._get_square_off_windows()
        closed_count += self._run_scheduled_square_offs()

        now_ist = datetime.now(IST)
        t_ist = now_ist.time()
        is_weekday = now_ist.weekday() < 5
        enforce_windows = is_weekday and not getattr(self.config, "demo_24_7", False)

        # New entry guards (monitoring & square-offs continue normally):
        # - Equity & Index F&O: skip 09:15-09:29 opening chop and >= 15:10 ahead of 15:15/15:25 sq-off
        # - MCX Commodities: stop new entries >= 23:00 ahead of 23:25 sq-off
        eq_idx_opening_guard = enforce_windows and (dt_time(9, 15) <= t_ist < dt_time(9, 30))
        eq_idx_late_cutoff = enforce_windows and (t_ist >= dt_time(15, 10))
        mcx_late_cutoff = enforce_windows and (t_ist >= dt_time(23, 0))

        skip_new_equity = (getattr(self.config, "mis_intraday_mode", True) and windows["equity"]) or eq_idx_opening_guard or eq_idx_late_cutoff
        skip_new_index_fno = (getattr(self.config, "fno_intraday_square_off", True) and windows["index_fno"]) or eq_idx_opening_guard or eq_idx_late_cutoff
        skip_new_commodity = (getattr(self.config, "fno_intraday_square_off", True) and windows["commodity"]) or mcx_late_cutoff

        now_log_ts = time.time()
        if allow_equity_and_index and eq_idx_opening_guard:
            if now_log_ts - self._entry_window_log_ts.get("open_guard", 0.0) >= 600:
                self._entry_window_log_ts["open_guard"] = now_log_ts
                self._add_log("INFO", "Opening Range Guard (09:15–09:30 IST): Pausing new Index F&O & Equity entries.")
        elif allow_equity_and_index and eq_idx_late_cutoff and not windows["index_fno"]:
            if now_log_ts - self._entry_window_log_ts.get("eq_idx_cutoff", 0.0) >= 600:
                self._entry_window_log_ts["eq_idx_cutoff"] = now_log_ts
                self._add_log("INFO", "Late Entry Cutoff (>= 15:10 IST): Pausing new Index F&O & Equity entries before square-off.")
        if allow_commodity and mcx_late_cutoff and not windows["commodity"]:
            if now_log_ts - self._entry_window_log_ts.get("mcx_cutoff", 0.0) >= 600:
                self._entry_window_log_ts["mcx_cutoff"] = now_log_ts
                self._add_log("INFO", "MCX Entry Cutoff (>= 23:00 IST): Pausing new Commodity entries before 23:25 square-off.")

        # 2. Check Risk Limits & Max Positions
        open_positions = self.paper_trader.get_open_positions()
        # Keep Angel One SmartWebSocketV2 alive & subscribed for 2s SL/Target protection
        self._ensure_live_socket_stream()
        if len(open_positions) >= self.config.max_open_positions:
            self._add_log("INFO", f"Max open positions reached ({len(open_positions)}/{self.config.max_open_positions}). Skipping new entries.")
            return {"status": "MAX_POSITIONS", "trades_placed": 0, "closed": closed_count}

        if self._daily_trades_count >= self.config.max_daily_trades:
            self._add_log("WARN", f"Max daily trades reached ({self._daily_trades_count}). Waiting for tomorrow.")
            return {"status": "MAX_DAILY_TRADES", "trades_placed": 0, "closed": closed_count}

        open_symbols = {p.symbol for p in open_positions}
        trades_placed = 0

        # 3. Scan Index F&O Options (NIFTY / BANKNIFTY / SENSEX) — paused at 15:25-15:30 square-off window
        if allow_equity_and_index and not skip_new_index_fno:
            if self.config.is_category_active("NIFTY_OPTIONS"):
                if self._scan_and_trade_fno("NIFTY", open_symbols):
                    trades_placed += 1
                    self._daily_trades_count += 1

            if self.config.is_category_active("BANKNIFTY_OPTIONS"):
                if self._scan_and_trade_fno("BANKNIFTY", open_symbols):
                    trades_placed += 1
                    self._daily_trades_count += 1

            if self.config.is_category_active("SENSEX_OPTIONS"):
                if self._scan_and_trade_fno("SENSEX", open_symbols):
                    trades_placed += 1
                    self._daily_trades_count += 1

        # 3b. Scan Commodity Options (CRUDEOIL / GOLD / SILVER / NATURALGAS) — paused at 23:25-23:30 square-off window
        if allow_commodity and not skip_new_commodity and self.config.is_category_active("COMMODITIES"):
            for comm_sym in COMMODITY_SPECS.keys():
                if len(self.paper_trader.get_open_positions()) >= self.config.max_open_positions:
                    break
                if self._daily_trades_count >= self.config.max_daily_trades:
                    break
                if self._scan_and_trade_fno(comm_sym, open_symbols):
                    trades_placed += 1
                    self._daily_trades_count += 1

        # 4. Scan NSE Equity Watchlist — only 09:15-15:30 IST (and not during 15:15-15:30 MIS square-off)
        if allow_equity_and_index and not skip_new_equity and self.config.is_category_active("NSE_STOCKS"):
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

        if trades_placed > 0:
            self._ensure_live_socket_stream()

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

                # Prefer live Angel One option contract LTP (SmartWebSocketV2 tick -> REST ltpData)
                new_px: Optional[float] = None
                try:
                    from core.broker_angelone import get_angelone_broker
                    brk = get_angelone_broker()
                    if brk.ensure_logged_in():
                        exp_str = self._extract_expiry(pos.notes)
                        opt_res = brk.resolve_option_contract(sym, exp_str)
                        if opt_res:
                            ao_ltp = brk.get_best_ltp(opt_res[0], opt_res[1], opt_res[2])
                            if ao_ltp is not None and ao_ltp > 0:
                                new_px = float(ao_ltp)
                except Exception:
                    new_px = None

                if new_px is None or new_px <= 0:
                    if idx not in oc_cache:
                        oc_cache[idx] = self.fno_engine.get_option_chain(idx, force_refresh=True)
                    oc_obj = oc_cache[idx]
                    if oc_obj.spot_price <= 0 or oc_obj.chain_df.empty:
                        continue
                    df_c = oc_obj.chain_df
                    match = df_c[df_c["Strike"] == float(strike_str)]
                    live_col = f"{opt_type}_Live"
                    has_live_flag = live_col in df_c.columns
                    if not match.empty and (not has_live_flag or bool(match.iloc[0][live_col])):
                        new_px = float(match.iloc[0][f"{opt_type}_LTP"])
                    elif is_comm:
                        # Never price/close live MCX commodity positions using Black-Scholes fallback
                        continue
                    elif not getattr(self.config, "demo_24_7", False):
                        try:
                            from core.broker_angelone import AngelOneBroker
                            if AngelOneBroker.has_credentials():
                                continue
                        except Exception:
                            pass
                        iv_val = ALL_FNO_SPECS[idx].get("base_iv", max(oc_obj.india_vix, 10.0)) / 100.0
                        g = calculate_option_greeks(
                            oc_obj.spot_price, float(strike_str), oc_obj.days_to_expiry, iv_val, option_type=opt_type
                        )
                        new_px = self.paper_trader._round_tick(float(g["price"]), sym)
                    else:
                        # Deep ITM/OTM strike in offline demo mode: compute tick-rounded BS price
                        iv_val = ALL_FNO_SPECS[idx].get("base_iv", max(oc_obj.india_vix, 10.0)) / 100.0
                        g = calculate_option_greeks(
                            oc_obj.spot_price, float(strike_str), oc_obj.days_to_expiry, iv_val, option_type=opt_type
                        )
                        new_px = self.paper_trader._round_tick(float(g["price"]), sym)

                # Circuit-breaker: reject >60% single-cycle glitch ticks
                if pos.current_price > 0 and (new_px < pos.current_price * 0.40 or new_px > pos.current_price * 2.50):
                    self._add_log("WARN", f"⚠️ Glitch tick ignored for {sym}: ₹{pos.current_price:.2f} -> ₹{new_px:.2f}")
                    continue
                prices[sym] = new_px
            else:
                if not allow_equity_and_index:
                    continue
                rt = self.fetcher.get_realtime_price(sym)
                if rt and rt.get("price", 0) > 0:
                    prices[sym] = float(rt["price"])

        if not prices:
            return 0

        side_map = {p.symbol: p.side for p in open_pos}
        closed_events = self.paper_trader.update_prices(prices)
        for ev in closed_events:
            closed_sym = ev.get("symbol", "")
            reason_txt = str(ev.get("reason", "SL/Target"))
            if closed_sym:
                self._set_post_close_cooldown(closed_sym, reason_txt, side=side_map.get(closed_sym, "LONG"))
            self._add_log(
                "TRADE",
                f"AUTO-CLOSED {closed_sym} ({reason_txt}): P&L ₹{ev.get('pnl', 0):,.2f}",
            )
        return len(closed_events)

    def _get_macro_news_sentiment(self, market: str = "india") -> dict:
        """Fetch market-aligned macro mood ('india' or 'global') every 5 minutes, shared across envs."""
        mkt_key = str(market or "india").strip().lower()
        now_ts = time.time()
        with _SHARED_CACHE_LOCK:
            cached_ts, cached_val = _SHARED_MACRO_NEWS_CACHE.get(
                mkt_key, (0.0, {"score": 0.0, "mood": "NEUTRAL"})
            )
            if now_ts - cached_ts < 300:
                self._macro_news_cache[mkt_key] = (cached_ts, cached_val)
                return cached_val
        try:
            mood = self.sentiment.get_market_mood(mkt_key)
            if isinstance(mood, dict):
                with _SHARED_CACHE_LOCK:
                    _SHARED_MACRO_NEWS_CACHE[mkt_key] = (now_ts, mood)
                self._macro_news_cache[mkt_key] = (now_ts, mood)
                return mood
        except Exception:
            pass
        return cached_val

    def _get_equity_sentiment(self, symbol: str):
        """Fetch and cache ticker-specific equity news sentiment for 15 minutes, falling back to India macro mood."""
        sym_key = str(symbol or "").strip().upper()
        now_ts = time.time()
        cached = self._symbol_sentiment_cache.get(sym_key)
        if cached and (now_ts - cached[0] < 900):
            return cached[1]
        try:
            res = self.sentiment.analyze(sym_key)
            if res is not None and getattr(res, "news_count", 0) > 0:
                self._symbol_sentiment_cache[sym_key] = (now_ts, res)
                return res
        except Exception:
            pass
        fallback = self._get_macro_news_sentiment("india")
        self._symbol_sentiment_cache[sym_key] = (now_ts, fallback)
        return fallback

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

            # Layer 1: Stepped Profit Trailing (+15% -> +0.5%, +20% -> +8%, +28% -> +16%)
            self._apply_stepped_profit_trailing(pos)

            # Layer 3 Dead-Trade / Slow-Bleed Guard check helper variables:
            age_minutes = 0.0
            try:
                if getattr(pos, "entry_time", ""):
                    ent_dt = datetime.strptime(str(pos.entry_time)[:19], "%Y-%m-%d %H:%M:%S")
                    now_naive = datetime.now(IST).replace(tzinfo=None)
                    age_minutes = max(0.0, (now_naive - ent_dt).total_seconds() / 60.0)
            except Exception:
                age_minutes = 0.0
            is_stale_loser = age_minutes >= 90.0 and float(getattr(pos, "unrealized_pnl_pct", 0.0) or 0.0) < 0.0

            pos_mkt = "global" if (is_fno and idx in COMMODITY_SPECS) else "india"
            macro = self._get_macro_news_sentiment(pos_mkt)
            macro_score = float(macro.get("score", 0.0))

            # Layer 2: Check Underlying Confluence & News Shock
            if underlying_yf not in decision_cache:
                df, df_higher = self._get_primary_and_higher_df(underlying_yf)
                if df.empty or len(df) < 60:
                    decision_cache[underlying_yf] = None
                else:
                    df_ind = TechnicalIndicators.add_all_indicators(df)
                    sent_ctx = macro if is_fno else self._get_equity_sentiment(underlying_yf)
                    decision_cache[underlying_yf] = self.confluence.analyze(
                        df=df_ind,
                        df_higher_tf=df_higher,
                        sentiment_result=sent_ctx,
                        symbol=underlying_yf,
                        precomputed=True,
                    )

            dec = decision_cache[underlying_yf]
            if dec is None:
                continue

            opposite_dir = "SHORT" if pos_bias == "LONG" else "LONG"
            is_opposite = dec.direction == opposite_dir
            news_against = (pos_bias == "LONG" and macro_score <= -0.55) or (pos_bias == "SHORT" and macro_score >= 0.55)

            min_opp_score = 7 if is_stale_loser else 9
            if is_opposite and dec.confluence_score >= min_opp_score:
                self._reversal_streak[pos.id] = self._reversal_streak.get(pos.id, 0) + 1
            else:
                self._reversal_streak[pos.id] = 0

            # Layer 3b: Old losing Index option whose constituent Breadth turned actively bearish/bullish against it
            breadth_against_msg = ""
            if (
                is_stale_loser
                and is_fno
                and pos.unrealized_pnl_pct <= -2.0
                and getattr(self.config, "enable_index_breadth", True)
                and IndexBreadthEngine.is_supported(idx)
            ):
                b_res = self.breadth_engine.analyze(idx, interval=getattr(self.config, "timeframe", "15m"))
                b_val = float(b_res.weighted_score) if b_res is not None else 0.0
                if b_res is not None and (
                    (pos_bias == "LONG" and b_val <= -15.0) or (pos_bias == "SHORT" and b_val >= 15.0)
                ):
                    self._dead_breadth_streak[pos.id] = self._dead_breadth_streak.get(pos.id, 0) + 1
                    if self._dead_breadth_streak[pos.id] >= 2:
                        breadth_against_msg = (
                            f"[REVERSAL_GUARDIAN] [DEAD_TRADE] Open {int(age_minutes)}m ({pos.unrealized_pnl_pct:.1f}%) "
                            f"+ Breadth flipped ({b_val:+.0f}%)"
                        )
                else:
                    self._dead_breadth_streak[pos.id] = 0
            else:
                self._dead_breadth_streak[pos.id] = 0

            trigger_reason = ""
            if news_against and is_opposite and dec.confluence_score >= 7:
                trigger_reason = f"[NEWS_REVERSAL] News ({macro_score:+.2f}) + {opposite_dir} Confluence {dec.confluence_score}/15"
            elif self._reversal_streak.get(pos.id, 0) >= 2:
                tag_lbl = "[REVERSAL_GUARDIAN] [DEAD_TRADE]" if (is_stale_loser and dec.confluence_score < 9) else "[REVERSAL_GUARDIAN]"
                trigger_reason = f"{tag_lbl} Confirmed {opposite_dir} Confluence {dec.confluence_score}/15 (2 cycles)"
            elif breadth_against_msg:
                trigger_reason = breadth_against_msg

            if trigger_reason:
                exit_px = pos.current_price if pos.current_price > 0 else pos.entry_price
                res = self.paper_trader.close_position(pos.id, exit_px, reason=trigger_reason)
                if res and "pnl" in res:
                    closed_rev += 1
                    self._set_post_close_cooldown(pos.symbol, trigger_reason, side=pos.side)
                    self._reversal_streak.pop(pos.id, None)
                    self._dead_breadth_streak.pop(pos.id, None)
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

    @staticmethod
    def _extract_intraday_structure(df_ind) -> Dict[str, float | str]:
        """Extract latest close, EMA8, and intraday VWAP (or session HLC3 anchor for zero-vol spot)."""
        close_px = float(df_ind["Close"].iloc[-1])
        ema8_val = float(df_ind["EMA_8"].iloc[-1]) if "EMA_8" in df_ind.columns else close_px
        if math.isnan(ema8_val):
            ema8_val = close_px

        try:
            today_df = df_ind[df_ind.index.date == df_ind.index[-1].date()] if hasattr(df_ind.index, "date") else df_ind.tail(25)
            if today_df.empty:
                today_df = df_ind.tail(25)
        except Exception:
            today_df = df_ind.tail(25)

        anchor_px = 0.0
        anchor_kind = "SessionAnchor"
        has_vol = "Volume" in today_df.columns and float(today_df["Volume"].fillna(0).sum()) > 0
        if has_vol and "VWAP" in df_ind.columns:
            vwap_raw = float(df_ind["VWAP"].iloc[-1])
            if not math.isnan(vwap_raw) and vwap_raw > 0:
                anchor_px = vwap_raw
                anchor_kind = "VWAP"

        if anchor_px <= 0 and not today_df.empty:
            typ = (today_df["High"].astype(float) + today_df["Low"].astype(float) + today_df["Close"].astype(float)) / 3.0
            mean_val = float(typ.mean())
            if not math.isnan(mean_val) and mean_val > 0:
                anchor_px = mean_val

        return {
            "close": close_px,
            "ema8": ema8_val,
            "anchor_px": anchor_px,
            "anchor_kind": anchor_kind,
        }

    def _passes_structure_and_breadth_decay(
        self,
        index_symbol: str,
        direction: str,
        eff_score: int,
        breadth,
        structure: Optional[Dict],
        is_intraday: bool,
    ) -> Tuple[bool, str]:
        """
        Block lagging EMA entries against intraday VWAP / constituent money flow
        or when index breadth has sharply decayed from its recent intraday peak.
        """
        if not is_intraday or direction not in ("LONG", "SHORT"):
            return True, ""

        b_score: Optional[float] = None
        if breadth is not None:
            b_score = float(breadth.weighted_score)
            today_str = datetime.now(IST).strftime("%Y-%m-%d")
            now_ts = time.time()
            with _SHARED_CACHE_LOCK:
                hist = _SHARED_BREADTH_HISTORY.get(index_symbol, [])
                hist = [
                    (d, ts, sc) for (d, ts, sc) in hist
                    if d == today_str and (now_ts - ts) <= 4500.0
                ]
                hist.append((today_str, now_ts, b_score))
                _SHARED_BREADTH_HISTORY[index_symbol] = hist
                recent_scores = [sc for (_, _, sc) in hist]

            constituents = getattr(breadth, "constituents", None) or []
            total_w = sum(float(getattr(c, "weight_pct", 0.0) or 0.0) for c in constituents)
            if total_w > 0:
                vwap_bull_pct = (
                    sum(float(c.weight_pct) for c in constituents if getattr(c, "above_vwap", False)) / total_w * 100.0
                )
                if direction == "LONG" and vwap_bull_pct < 40.0:
                    return False, f"Heavyweight VWAP bearish ({vwap_bull_pct:.0f}% above VWAP < 40%)"
                if direction == "SHORT" and vwap_bull_pct > 60.0:
                    return False, f"Heavyweight VWAP bullish ({vwap_bull_pct:.0f}% above VWAP > 60%)"

            if recent_scores:
                recent_peak = max(recent_scores)
                recent_trough = min(recent_scores)
                if direction == "LONG":
                    if (recent_peak - b_score) >= 30.0 and b_score < 25.0:
                        return False, f"Breadth decay ({recent_peak:+.0f}% -> {b_score:+.0f}%)"
                    if b_score < 10.0 and eff_score < 10:
                        return False, f"Weak index breadth ({b_score:+.0f}%) for Score {eff_score}/15"
                else:
                    if (b_score - recent_trough) >= 30.0 and b_score > -25.0:
                        return False, f"Breadth recovery ({recent_trough:+.0f}% -> {b_score:+.0f}%)"
                    if b_score > -10.0 and eff_score < 10:
                        return False, f"Weak bearish breadth ({b_score:+.0f}%) for Score {eff_score}/15"

        if structure and float(structure.get("anchor_px", 0.0) or 0.0) > 0:
            close_px = float(structure["close"])
            ema8_val = float(structure["ema8"])
            anchor_px = float(structure["anchor_px"])
            anchor_kind = str(structure.get("anchor_kind", "VWAP"))
            strong_breadth = b_score is not None and (
                (direction == "LONG" and b_score >= 55.0)
                or (direction == "SHORT" and b_score <= -55.0)
            )
            comm_override = (index_symbol in COMMODITY_SPECS) and eff_score >= 10
            if not strong_breadth and not comm_override:
                if direction == "LONG" and close_px < anchor_px and close_px < ema8_val:
                    return False, f"Spot below {anchor_kind} (₹{anchor_px:,.1f}) & EMA8"
                if direction == "SHORT" and close_px > anchor_px and close_px > ema8_val:
                    return False, f"Spot above {anchor_kind} (₹{anchor_px:,.1f}) & EMA8"

        return True, ""

    def _scan_and_trade_fno(self, index_symbol: str, open_symbols: set) -> bool:
        if getattr(self.config, "fno_max_one_per_underlying", True):
            if any(sym.startswith(f"{index_symbol} ") for sym in open_symbols):
                return False

        spec = ALL_FNO_SPECS[index_symbol]
        df, df_higher = self._get_primary_and_higher_df(spec["yf_symbol"])
        if df.empty or len(df) < 60:
            self._add_log(
                "WARN",
                f"{index_symbol}: Skipped scan — insufficient candle data ({len(df)} bars).",
            )
            return False

        tf_key = str(getattr(self.config, "timeframe", "15m") or "15m").lower()
        bar_sig = (len(df), str(df.index[-1]), round(float(df["Close"].iloc[-1]), 4))
        cache_key = (index_symbol, tf_key)
        now_scan_ts = time.time()

        regime = None
        decision = None
        structure_ctx = None
        with _SHARED_CACHE_LOCK:
            cached_scan = _SHARED_FNO_ANALYSIS_CACHE.get(cache_key)
            if cached_scan and (now_scan_ts - cached_scan[0] < 15.0) and cached_scan[1] == bar_sig:
                regime, decision = cached_scan[2], cached_scan[3]
                structure_ctx = cached_scan[4] if len(cached_scan) > 4 else None

        if regime is None or decision is None or structure_ctx is None:
            df_ind = TechnicalIndicators.add_all_indicators(df)
            structure_ctx = self._extract_intraday_structure(df_ind)
            if regime is None or decision is None:
                regime = self.regime_detector.detect(df_ind)
                macro_sent = self._get_macro_news_sentiment("global" if index_symbol in COMMODITY_SPECS else "india")
                decision = self.confluence.analyze(
                    df=df_ind,
                    df_higher_tf=df_higher,
                    sentiment_result=macro_sent,
                    symbol=spec["yf_symbol"],
                    precomputed=True,
                )
            with _SHARED_CACHE_LOCK:
                _SHARED_FNO_ANALYSIS_CACHE[cache_key] = (now_scan_ts, bar_sig, regime, decision, structure_ctx)

        eff_score = decision.confluence_score
        eff_grade = decision.grade.value
        breadth_note = ""
        b_score_val: Optional[float] = None
        breadth = None

        # Weighted Index Constituent Breadth Filter & Boost (NIFTY, BANKNIFTY, SENSEX)
        if getattr(self.config, "enable_index_breadth", True) and IndexBreadthEngine.is_supported(index_symbol):
            tf = getattr(self.config, "timeframe", "15m")
            breadth = self.breadth_engine.analyze(index_symbol, interval=tf)
            if breadth is not None:
                b_score = breadth.weighted_score
                b_score_val = float(b_score)
                breadth_note = f" | Breadth {b_score:+.0f}% ({breadth.breadth_signal})"

                # 1. Fakeout Filter: reject if heavyweights strongly oppose index direction
                if decision.direction == "LONG" and b_score <= -15.0:
                    self._add_log(
                        "WARN",
                        f"🚫 FAKEOUT BLOCKED {index_symbol} LONG (Score {eff_score}/15): Heavyweights bearish ({b_score:+.1f}%)",
                    )
                    return False
                if decision.direction == "SHORT" and b_score >= 15.0:
                    self._add_log(
                        "WARN",
                        f"🚫 FAKEOUT BLOCKED {index_symbol} SHORT (Score {eff_score}/15): Heavyweights bullish ({b_score:+.1f}%)",
                    )
                    return False

                # 2. High-Conviction Boost: upgrade when heavyweights strongly confirm
                boost = 0
                if decision.direction == "LONG" and b_score >= 45.0:
                    boost = 2 if b_score >= 65.0 else 1
                elif decision.direction == "SHORT" and b_score <= -45.0:
                    boost = 2 if b_score <= -65.0 else 1

                if boost > 0:
                    eff_score = min(15, eff_score + boost)
                    if eff_score >= 12:
                        eff_grade = "A+"
                    elif eff_score >= 10:
                        eff_grade = "A"
                    elif eff_score >= 7:
                        eff_grade = "B"

        min_req = GRADE_RANK.get(self.config.min_grade, 2)
        got_rank = GRADE_RANK.get(eff_grade, 0)

        if got_rank < min_req or decision.direction == "NONE":
            self._add_log(
                "SCAN",
                f"{index_symbol}: Score {eff_score}/15 (Grade {eff_grade}, Regime {regime.regime.value}{breadth_note}) — No F&O entry.",
            )
            return False

        now_ist = datetime.now(IST)
        tf = getattr(self.config, "timeframe", "15m")
        is_intraday_tf = tf in ("5m", "15m", "1h")
        use_ist_gate = not getattr(self.config, "demo_24_7", False)
        ok_quality, q_reason = ConfluenceEngine.passes_quality_filters(
            decision=decision,
            is_intraday=is_intraday_tf,
            effective_score=eff_score,
            bar_hour_ist=now_ist.hour if use_ist_gate else None,
            bar_minute_ist=now_ist.minute if use_ist_gate else 0,
            is_mcx=(index_symbol in COMMODITY_SPECS),
            breadth_score=b_score_val,
        )
        if not ok_quality:
            self._add_log(
                "SCAN",
                f"{index_symbol}: {q_reason}{breadth_note} — Entry skipped.",
            )
            return False

        ok_struct, s_reason = self._passes_structure_and_breadth_decay(
            index_symbol=index_symbol,
            direction=decision.direction,
            eff_score=eff_score,
            breadth=breadth,
            structure=structure_ctx,
            is_intraday=is_intraday_tf,
        )
        if not ok_struct:
            self._add_log(
                "SCAN",
                f"{index_symbol} {decision.direction}: {s_reason}{breadth_note} — Entry skipped.",
            )
            return False

        dir_losses = self._get_today_directional_sl_losses(index_symbol, decision.direction)
        if dir_losses >= 2:
            now_ts = time.time()
            skip_key = f"dirloss:{index_symbol}:{decision.direction}"
            if now_ts - self._cash_skip_log_ts.get(skip_key, 0.0) >= 600:
                self._cash_skip_log_ts[skip_key] = now_ts
                self._add_log(
                    "WARN",
                    f"{index_symbol} {decision.direction}: Halted same-direction re-entries today ({dir_losses}/2 SL losses); opposite direction remains open.",
                )
            return False

        if self._is_in_cooldown(f"{index_symbol}:{decision.direction}", eff_score):
            self._add_log(
                "SCAN",
                f"{index_symbol} {decision.direction}: Short SL cooldown active (Score {eff_score}/15 < 12) — Entry skipped.",
            )
            return False

        setup = self.fno_engine.recommend_option_trade(
            index_symbol=index_symbol,
            spot_direction=decision.direction,
            regime_name=regime.regime.value,
            confluence_score=eff_score,
            grade=eff_grade,
            lots=self.config.lots_per_fno_trade,
            exit_profile=getattr(self.config, "fno_exit_profile", "BOTH"),
            force_refresh=True,
            intraday_capped=bool(getattr(self.config, "fno_intraday_square_off", True)),
        )
        if not setup or setup.entry_premium < 0.50:
            self._add_log(
                "SCAN",
                f"{index_symbol} {decision.direction}: Score {eff_score}/15 (Grade {eff_grade}) passed, skipped by Option Chain / PCR filter.",
            )
            return False

        # Never place live/commodity F&O trades on synthetic USD-converted fallback pricing
        src = str(getattr(setup, "data_source", "") or "")
        is_comm = index_symbol in COMMODITY_SPECS
        need_live_mcx = is_comm and src != "ANGELONE_LIVE"
        need_live_idx = False
        has_ao_creds = False
        try:
            from core.broker_angelone import AngelOneBroker, get_angelone_broker
            has_ao_creds = AngelOneBroker.has_credentials()
        except Exception:
            has_ao_creds = False
        if not is_comm and src == "SYNTHETIC_LIVE_SPOT" and not getattr(self.config, "demo_24_7", False):
            need_live_idx = has_ao_creds
        if need_live_mcx or need_live_idx:
            now_ts = time.time()
            skip_key = f"synth:{index_symbol}"
            if now_ts - self._cash_skip_log_ts.get(skip_key, 0.0) >= 300:
                self._cash_skip_log_ts[skip_key] = now_ts
                self._add_log(
                    "WARN",
                    f"{index_symbol}: Skipped entry — live Angel One option feed unavailable (blocked synthetic {src} strike).",
                )
            return False

        # Verify contract resolves to a real listed exchange symbol & snap entry to latest live LTP
        if is_comm or (has_ao_creds and not getattr(self.config, "demo_24_7", False)):
            try:
                brk = get_angelone_broker()
                opt_res = brk.resolve_option_contract(setup.contract_name, setup.expiry_date)
                if not opt_res:
                    now_ts = time.time()
                    skip_key = f"unres:{index_symbol}"
                    if now_ts - self._cash_skip_log_ts.get(skip_key, 0.0) >= 300:
                        self._cash_skip_log_ts[skip_key] = now_ts
                        self._add_log(
                            "WARN",
                            f"{index_symbol}: Skipped {setup.contract_name} ({setup.expiry_date}) — contract not listed in Scrip Master.",
                        )
                    return False
                live_px = brk.get_best_ltp(opt_res[0], opt_res[1], opt_res[2], max_ws_age_sec=15.0)
                if live_px is None or live_px <= 0:
                    if is_comm:
                        now_ts = time.time()
                        skip_key = f"noltp:{index_symbol}"
                        if now_ts - self._cash_skip_log_ts.get(skip_key, 0.0) >= 300:
                            self._cash_skip_log_ts[skip_key] = now_ts
                            self._add_log(
                                "WARN",
                                f"{index_symbol}: Skipped {setup.contract_name} — live exchange LTP unavailable at order time.",
                            )
                        return False
                else:
                    old_ep = float(setup.entry_premium)
                    new_ep = self.paper_trader._round_tick(float(live_px), setup.contract_name)
                    if old_ep > 0 and new_ep > 0 and abs(new_ep - old_ep) / old_ep >= 0.002:
                        ratio = new_ep / old_ep
                        setup.entry_premium = new_ep
                        setup.stop_loss_premium = self.paper_trader._round_tick(setup.stop_loss_premium * ratio, setup.contract_name)
                        setup.target_1_premium = self.paper_trader._round_tick(setup.target_1_premium * ratio, setup.contract_name)
                        setup.target_2_premium = self.paper_trader._round_tick(setup.target_2_premium * ratio, setup.contract_name)
            except Exception as ver_err:
                if is_comm:
                    logger.debug("Contract live verification failed for %s: %s", setup.contract_name, ver_err)
                    return False

        # Re-check fresh SQLite open positions immediately before placing order to prevent duplicates
        fresh_open_list = self.paper_trader.get_open_positions()
        fresh_open = {p.symbol for p in fresh_open_list}
        open_symbols.update(fresh_open)
        if setup.contract_name in open_symbols:
            return False
        if getattr(self.config, "fno_max_one_per_underlying", True):
            if any(sym.startswith(f"{index_symbol} ") for sym in fresh_open):
                return False
        if self._is_in_cooldown(setup.contract_name, eff_score):
            return False

        # Enforce whole-lot affordability & max per-trade capital allocation cap
        qty = setup.quantity
        lot_cost = setup.lot_size * setup.entry_premium
        trade_budget = self._get_trade_budget(fresh_open_list)
        if qty * setup.entry_premium > trade_budget and lot_cost > 0:
            max_whole_lots = int(trade_budget // lot_cost)
            if max_whole_lots < 1:
                now_ts = time.time()
                last_skip = self._cash_skip_log_ts.get(setup.contract_name, 0.0)
                if now_ts - last_skip >= 900:
                    self._cash_skip_log_ts[setup.contract_name] = now_ts
                    cap_pct = float(getattr(self.config, "max_trade_capital_pct", 50.0) or 50.0)
                    limit_label = "available balance" if cap_pct >= 100.0 else f"{cap_pct:.0f}% cap / cash"
                    self._add_log(
                        "WARN",
                        f"Skipped {setup.contract_name}: 1 whole lot (x{setup.lot_size} @ ₹{setup.entry_premium:.2f} = ₹{lot_cost:,.0f}) exceeds trade budget ₹{trade_budget:,.0f} ({limit_label}).",
                    )
                return False
            qty = max_whole_lots * setup.lot_size

        order = self.paper_trader.place_order(
            symbol=setup.contract_name,
            side=setup.action,
            quantity=qty,
            order_type="MARKET",
            price=setup.entry_premium,
            stop_loss=setup.stop_loss_premium,
            target_1=setup.target_1_premium,
            target_2=setup.target_2_premium,
            target_3=round(setup.entry_premium * 5.0, 2) if setup.action == "BUY" else 0.0,
            grade=setup.grade,
            confluence_score=setup.confluence_score,
            notes=f"Auto-Trader F&O | {setup.strategy_name} | Expiry {setup.expiry_date}{breadth_note}",
        )
        if order.status == "FILLED":
            open_symbols.add(setup.contract_name)
            actual_lots = qty // max(setup.lot_size, 1)
            self._add_log(
                "TRADE",
                f"AUTO-EXECUTED {setup.action} {setup.contract_name} x{qty} ({actual_lots} lot{'s' if actual_lots != 1 else ''}, {setup.strategy_name}) @ ₹{setup.entry_premium:.2f} | SL ₹{setup.stop_loss_premium:.2f} | T1 ₹{setup.target_1_premium:.2f}",
            )
            return True
        return False

    def _scan_and_trade_equity(self, symbol: str) -> bool:
        df, df_higher = self._get_primary_and_higher_df(symbol)
        if df.empty or len(df) < 60:
            return False

        df_ind = TechnicalIndicators.add_all_indicators(df)
        eq_sent = self._get_equity_sentiment(symbol)
        decision = self.confluence.analyze(
            df=df_ind,
            df_higher_tf=df_higher,
            sentiment_result=eq_sent,
            symbol=symbol,
            precomputed=True,
        )

        min_req = GRADE_RANK.get(self.config.min_grade, 2)
        got_rank = GRADE_RANK.get(decision.grade.value, 0)

        if got_rank < min_req or decision.direction not in ("LONG", "SHORT"):
            return False

        if self._is_in_cooldown(f"{symbol}:{decision.direction}", decision.confluence_score) or self._is_in_cooldown(symbol, decision.confluence_score):
            return False

        now_ist = datetime.now(IST)
        tf = getattr(self.config, "timeframe", "15m")
        use_ist_gate = not getattr(self.config, "demo_24_7", False)
        ok_quality, _ = ConfluenceEngine.passes_quality_filters(
            decision=decision,
            is_intraday=(tf in ("5m", "15m", "1h")),
            effective_score=decision.confluence_score,
            bar_hour_ist=now_ist.hour if use_ist_gate else None,
            bar_minute_ist=now_ist.minute if use_ist_gate else 0,
        )
        if not ok_quality:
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
        trade_budget = self._get_trade_budget()
        if decision.entry_price > 0:
            max_affordable = int(trade_budget // decision.entry_price)
            if max_affordable < 1:
                now_ts = time.time()
                if now_ts - self._cash_skip_log_ts.get(symbol, 0.0) >= 900:
                    self._cash_skip_log_ts[symbol] = now_ts
                    self._add_log(
                        "WARN",
                        f"Skipped {symbol}: 1 share @ ₹{decision.entry_price:,.2f} exceeds trade budget (₹{trade_budget:,.0f}).",
                    )
                return False
            qty = max(1, min(qty * max(1, lev), max_affordable))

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

    @staticmethod
    def _classify_position_segment(symbol: str) -> str:
        """Classify a position symbol as 'INDEX_FNO', 'COMMODITY', or 'EQUITY'."""
        parts = str(symbol or "").split()
        if len(parts) == 3 and parts[2] in ("CE", "PE"):
            if parts[0] in INDEX_SPECS:
                return "INDEX_FNO"
            if parts[0] in COMMODITY_SPECS:
                return "COMMODITY"
        return "EQUITY"

    @staticmethod
    def _get_square_off_windows(now_ist: Optional[datetime] = None) -> Dict[str, bool]:
        """Return active Mon-Fri IST auto square-off windows per asset segment."""
        now = now_ist if now_ist is not None else datetime.now(IST)
        if now.weekday() >= 5:
            return {"equity": False, "index_fno": False, "commodity": False}
        t = now.time()
        return {
            "equity": dt_time(15, 15) <= t < dt_time(15, 30),
            "index_fno": dt_time(15, 25) <= t < dt_time(15, 30),
            "commodity": dt_time(23, 25) <= t < dt_time(23, 30),
        }

    def _get_live_exit_price(self, pos, oc_cache: Optional[dict] = None) -> float:
        """Resolve live Angel One / option-chain / realtime exit price for square-off."""
        sym = pos.symbol
        parts = sym.split()
        is_fno = len(parts) == 3 and parts[2] in ("CE", "PE") and parts[0] in ALL_FNO_SPECS
        if is_fno:
            idx, strike_str, opt_type = parts[0], parts[1], parts[2]
            try:
                from core.broker_angelone import get_angelone_broker
                brk = get_angelone_broker()
                if brk.ensure_logged_in():
                    exp_str = self._extract_expiry(pos.notes)
                    opt_res = brk.resolve_option_contract(sym, exp_str)
                    if opt_res:
                        ao_ltp = brk.get_best_ltp(opt_res[0], opt_res[1], opt_res[2])
                        if ao_ltp is not None and ao_ltp > 0:
                            return float(ao_ltp)
            except Exception:
                pass
            try:
                cache = oc_cache if oc_cache is not None else {}
                if idx not in cache:
                    cache[idx] = self.fno_engine.get_option_chain(idx, force_refresh=True)
                oc_obj = cache[idx]
                if oc_obj.spot_price > 0 and not oc_obj.chain_df.empty:
                    match = oc_obj.chain_df[oc_obj.chain_df["Strike"] == float(strike_str)]
                    live_col = f"{opt_type}_Live"
                    has_live_flag = live_col in oc_obj.chain_df.columns
                    if not match.empty and (not has_live_flag or bool(match.iloc[0][live_col])):
                        val = float(match.iloc[0][f"{opt_type}_LTP"])
                        if val > 0:
                            return val
            except Exception:
                pass
        else:
            try:
                rt = self.fetcher.get_realtime_price(sym)
                if rt and rt.get("price", 0) > 0:
                    return float(rt["price"])
            except Exception:
                pass
        return float(pos.current_price if pos.current_price > 0 else pos.entry_price)

    def _auto_square_off_segment(self, target_segment: str, reason: str, log_prefix: str) -> int:
        """Close all open positions belonging to target_segment ('EQUITY', 'INDEX_FNO', or 'COMMODITY')."""
        with self._sq_off_lock:
            open_pos = self.paper_trader.get_open_positions()
            targets = [p for p in open_pos if self._classify_position_segment(p.symbol) == target_segment]
            if not targets:
                return 0
            closed = 0
            oc_cache: dict = {}
            for pos in targets:
                exit_px = self._get_live_exit_price(pos, oc_cache)
                if exit_px <= 0:
                    continue
                res = self.paper_trader.close_position(pos.id, exit_px, reason=reason)
                if res and "pnl" in res:
                    closed += 1
                    self._set_post_close_cooldown(pos.symbol, reason, side=pos.side)
                    self._add_log(
                        "TRADE",
                        f"⏰ {log_prefix} {pos.symbol} @ ₹{exit_px:,.2f} | P&L ₹{res['pnl']:,.2f}",
                    )
            return closed

    def _run_scheduled_square_offs(self, now_ist: Optional[datetime] = None) -> int:
        """Execute segment-specific square-offs (3:15 PM Equity, 3:25 PM Index F&O, 11:25 PM Commodity)."""
        windows = self._get_square_off_windows(now_ist)
        closed = 0
        if windows["equity"] and getattr(self.config, "mis_intraday_mode", True):
            closed += self._auto_square_off_segment("EQUITY", "MIS 3:15 PM Auto Square-Off", "MIS AUTO SQUARE-OFF")
        if windows["index_fno"] and getattr(self.config, "fno_intraday_square_off", True):
            closed += self._auto_square_off_segment("INDEX_FNO", "Index F&O 3:25 PM Auto Square-Off", "F&O 3:25 PM SQUARE-OFF")
        if windows["commodity"] and getattr(self.config, "fno_intraday_square_off", True):
            closed += self._auto_square_off_segment("COMMODITY", "MCX Commodity 11:25 PM Auto Square-Off", "MCX 11:25 PM SQUARE-OFF")
        return closed

    def _auto_square_off_intraday(self) -> int:
        """Close all open Equity MIS positions at 3:15 PM IST."""
        return self._auto_square_off_segment("EQUITY", "MIS 3:15 PM Auto Square-Off", "MIS AUTO SQUARE-OFF")
