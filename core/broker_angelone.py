"""
Angel One SmartAPI Broker Integration (`core/broker_angelone.py`).
Handles:
  - Secure local-only credential storage (`data/angelone_credentials.json`, gitignored)
  - TOTP-based authentication via `SmartConnect` + `pyotp`
  - OpenAPIScripMaster.json download, caching, and fast token lookup
  - Real-time LTP & Historical Candle retrieval
  - Live WebSocket V2 tick streaming into thread-safe memory
  - Paper Trading Mode default (`PAPER` = live Angel One data + virtual orders)
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

import pandas as pd
import pyotp
import requests

# SmartApi.smartConnect performs a timeout-less GET https://api.ipify.org at class import
# and overwrites the result in its finally block; cap that call so offline/slow DNS never hangs 60s+.
_orig_requests_get = requests.get


def _fast_smartapi_get(url: Any, *args: Any, **kwargs: Any) -> Any:
    if isinstance(url, str) and "api.ipify.org" in url and "timeout" not in kwargs:
        kwargs["timeout"] = 1.0
    return _orig_requests_get(url, *args, **kwargs)


requests.get = _fast_smartapi_get
try:
    from SmartApi import SmartConnect
    from SmartApi.smartWebSocketV2 import SmartWebSocketV2
finally:
    requests.get = _orig_requests_get

from config.settings import DATA_DIR

CREDENTIALS_FILE = os.path.join(DATA_DIR, "angelone_credentials.json")
SCRIP_MASTER_FILE = os.path.join(DATA_DIR, "scrip_master.json")
SCRIP_MASTER_URL = (
    "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
)

# Angel One SmartAPI historical interval mapping
VALID_INTERVALS = {
    "1m": "ONE_MINUTE",
    "3m": "THREE_MINUTE",
    "5m": "FIVE_MINUTE",
    "10m": "TEN_MINUTE",
    "15m": "FIFTEEN_MINUTE",
    "30m": "THIRTY_MINUTE",
    "1h": "ONE_HOUR",
    "1d": "ONE_DAY",
}


class AngelOneBroker:
    """Thread-safe wrapper around Angel One SmartAPI & SmartWebSocketV2."""

    def __init__(self) -> None:
        os.makedirs(DATA_DIR, exist_ok=True)
        self._smart_api: Optional[SmartConnect] = None
        self._jwt_token: Optional[str] = None
        self._refresh_token: Optional[str] = None
        self._feed_token: Optional[str] = None
        self._client_code: Optional[str] = None
        self._api_key: Optional[str] = None
        self._last_login_at: Optional[str] = None
        self._last_login_mono: float = 0.0
        self._login_date: Optional[str] = None
        self._last_login_attempt: float = 0.0
        self._login_lock = threading.Lock()
        self._user_profile: Optional[Dict[str, Any]] = None

        self._scrip_cache: Optional[List[Dict[str, Any]]] = None
        self._scrip_index: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self._expiry_cache: Dict[Tuple[str, str, str], List[str]] = {}
        self._lot_size_cache: Dict[Tuple[str, str, str, str], Optional[int]] = {}

        # WebSocket V2 state
        self._ws: Optional[SmartWebSocketV2] = None
        self._ws_thread: Optional[threading.Thread] = None
        self._ws_connected: bool = False
        self._ws_last_error: Optional[str] = None
        self._ws_connecting_lock = threading.Lock()
        self._ws_last_start_ts: float = 0.0
        self._live_ticks: Dict[str, Dict[str, Any]] = {}
        self._token_meta: Dict[str, Dict[str, Any]] = {}
        self._subscribed_tokens: Dict[int, set] = {}
        self._tick_lock = threading.Lock()
        self._candle_lock = threading.Lock()
        self._last_candle_ts: float = 0.0
        self._unsupported_ltp_tokens: set = set()

    # ------------------------------------------------------------------
    # Local Credential Storage (never committed to git, never logged)
    # ------------------------------------------------------------------
    @staticmethod
    def save_credentials(
        api_key: str,
        client_code: str,
        pin: str,
        totp_secret: str,
        trading_mode: str = "PAPER",
    ) -> None:
        """Persist credentials strictly to local gitignored JSON."""
        os.makedirs(DATA_DIR, exist_ok=True)
        payload = {
            "api_key": api_key.strip(),
            "client_code": client_code.strip().upper(),
            "pin": pin.strip(),
            "totp_secret": totp_secret.strip().replace(" ", "").upper(),
            "trading_mode": trading_mode if trading_mode in ("PAPER", "LIVE") else "PAPER",
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        with open(CREDENTIALS_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

    @staticmethod
    def load_credentials() -> Dict[str, str]:
        """Load local credentials if present."""
        if not os.path.exists(CREDENTIALS_FILE):
            return {}
        try:
            with open(CREDENTIALS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    @staticmethod
    def has_credentials() -> bool:
        """Return True if all 4 required credentials are saved locally."""
        creds = AngelOneBroker.load_credentials()
        return all(
            bool(creds.get(k))
            for k in ("api_key", "client_code", "pin", "totp_secret")
        )

    @staticmethod
    def delete_credentials() -> bool:
        """Remove saved local credentials."""
        if os.path.exists(CREDENTIALS_FILE):
            os.remove(CREDENTIALS_FILE)
            return True
        return False

    @staticmethod
    def get_trading_mode() -> str:
        """Return active trading mode ('PAPER' by default)."""
        creds = AngelOneBroker.load_credentials()
        return creds.get("trading_mode", "PAPER")

    # ------------------------------------------------------------------
    # Authentication (TOTP)
    # ------------------------------------------------------------------
    @property
    def is_logged_in(self) -> bool:
        if not (self._smart_api and self._jwt_token and self._feed_token):
            return False
        today_str = datetime.now().strftime("%Y-%m-%d")
        if self._login_date and self._login_date != today_str:
            return False
        if self._last_login_mono > 0 and (time.time() - self._last_login_mono) > 43200:
            return False
        return True

    @staticmethod
    def _is_token_expired_resp(
        resp: Optional[Dict[str, Any]] = None, exc: Optional[Exception] = None
    ) -> bool:
        """Detect SmartAPI JWT/session expiry errors (AG8001 / Invalid Token)."""
        if isinstance(resp, dict):
            err = str(resp.get("errorcode") or resp.get("errorCode") or "").upper()
            msg = str(resp.get("message") or "").lower()
            if err in {"AG8001", "AG8002", "AG8003"}:
                return True
            if "invalid token" in msg or "token is expired" in msg or "session expired" in msg:
                return True
        if exc is not None:
            e_str = str(exc).lower()
            if "ag8001" in e_str or "invalid token" in e_str or "token is expired" in e_str:
                return True
        return False

    def _invalidate_session(self, reason: str = "") -> None:
        """Clear expired SmartAPI tokens and close any stale WebSocket connection."""
        logger.warning("Invalidating Angel One SmartAPI session (%s); will re-login.", reason or "expired")
        self._smart_api = None
        self._jwt_token = None
        self._refresh_token = None
        self._feed_token = None
        self._login_date = None
        self._last_login_mono = 0.0
        self._last_login_attempt = 0.0
        self.stop_websocket()

    def _handle_expired_token(self, source: str = "") -> bool:
        """Invalidate current expired token and immediately re-authenticate once."""
        with self._login_lock:
            # Another thread may already have just refreshed the session within the last 10s
            if self.is_logged_in and self._last_login_mono > 0 and (time.time() - self._last_login_mono) < 10.0:
                return True
            self._invalidate_session(source or "AG8001")
        return self.ensure_logged_in()

    def get_session_info(self) -> Dict[str, Any]:
        return {
            "logged_in": self.is_logged_in,
            "client_code": self._client_code,
            "last_login_at": self._last_login_at,
            "trading_mode": self.get_trading_mode(),
            "ws_connected": self._ws_connected,
            "ws_last_error": self._ws_last_error,
            "profile": self._user_profile or {},
        }

    def login(self) -> Tuple[bool, str]:
        """Authenticate with Angel One SmartAPI using local credentials + pyotp."""
        creds = self.load_credentials()
        if not all(creds.get(k) for k in ("api_key", "client_code", "pin", "totp_secret")):
            return False, "Missing credentials. Please save all 4 fields locally first."

        try:
            api_key = creds["api_key"]
            client_code = creds["client_code"]
            pin = creds["pin"]
            totp_secret = creds["totp_secret"]

            totp_code = pyotp.TOTP(totp_secret).now()
            smart_api = SmartConnect(api_key=api_key)
            resp = smart_api.generateSession(client_code, pin, totp_code)

            if not resp or not resp.get("status"):
                msg = (resp or {}).get("message", "Unknown SmartAPI login error")
                return False, f"Login failed: {msg}"

            data = resp.get("data", {})
            raw_jwt = data.get("jwtToken", "")
            # SmartConnect stores Bearer token internally; keep raw/clean token for WebSocketV2
            self._jwt_token = raw_jwt.replace("Bearer ", "").strip()
            self._refresh_token = data.get("refreshToken", "")
            self._feed_token = smart_api.getfeedToken()
            self._smart_api = smart_api
            self._api_key = api_key
            self._client_code = client_code
            now_dt = datetime.now()
            self._last_login_at = now_dt.strftime("%Y-%m-%d %H:%M:%S")
            self._login_date = now_dt.strftime("%Y-%m-%d")
            self._last_login_mono = time.time()

            try:
                prof = smart_api.getProfile(self._refresh_token)
                if prof and prof.get("status"):
                    self._user_profile = prof.get("data", {})
            except Exception:
                self._user_profile = {}

            self._last_candle_ts = time.time()
            self._unsupported_ltp_tokens.clear()
            self._ws_last_error = None
            return True, f"Connected as {client_code} at {self._last_login_at}"
        except Exception as exc:
            return False, f"Authentication error: {exc}"

    def ensure_logged_in(self) -> bool:
        """Auto-login using saved local credentials if not yet connected or expired."""
        if self.is_logged_in:
            return True
        if not self.has_credentials():
            return False
        with self._login_lock:
            if self.is_logged_in:
                return True
            now = time.time()
            if now - self._last_login_attempt < 15.0:
                return False
            self._last_login_attempt = now
            # Ensure stale WS from any previous day/token is torn down before fresh session
            self.stop_websocket()
            ok, msg = self.login()
            if ok:
                logger.info("Angel One auto-login succeeded: %s", msg)
            else:
                logger.warning("Angel One auto-login failed: %s", msg)
            return ok

    # Known index mappings from Yahoo Finance tickers to Angel One tokens
    _INDEX_SYMBOL_MAP: Dict[str, Tuple[str, str, str]] = {
        "^NSEI": ("NSE", "NIFTY", "26000"),
        "NIFTY": ("NSE", "NIFTY", "26000"),
        "^NSEBANK": ("NSE", "BANKNIFTY", "26009"),
        "BANKNIFTY": ("NSE", "BANKNIFTY", "26009"),
        "^BSESN": ("BSE", "SENSEX", "99919000"),
        "SENSEX": ("BSE", "SENSEX", "99919000"),
        "^INDIAVIX": ("NSE", "INDIAVIX", "26017"),
        "INDIAVIX": ("NSE", "INDIAVIX", "26017"),
    }

    _MCX_SYMBOL_MAP: Dict[str, str] = {
        "CL=F": "CRUDEOIL",
        "CRUDEOIL": "CRUDEOIL",
        "GC=F": "GOLD",
        "GOLD": "GOLD",
        "SI=F": "SILVER",
        "SILVER": "SILVER",
        "NG=F": "NATURALGAS",
        "NATURALGAS": "NATURALGAS",
    }

    def resolve_mcx_future(
        self, underlying: str, min_expiry_str: Optional[str] = None
    ) -> Optional[Tuple[str, str, str]]:
        """
        Resolve MCX commodity underlying ('CRUDEOIL', 'GOLD', 'SILVER', 'NATURALGAS')
        to the active liquid MCX FUTCOM contract (exchange, tradingsymbol, symboltoken).
        Automatically skips front-month contracts inside the final 3-day tender window
        (e.g. selects GOLD05FEB27FUT when GOLD04DEC26FUT is expiring or SILVER05MAR27FUT),
        or matches the first FUTCOM expiring >= min_expiry_str (option expiry).
        """
        name_u = self._MCX_SYMBOL_MAP.get(str(underlying or "").strip().upper(), str(underlying or "").strip().upper())
        if name_u not in ("CRUDEOIL", "GOLD", "SILVER", "NATURALGAS"):
            return None

        self._load_scrip_cache()
        if not self._scrip_cache:
            return None

        today = datetime.now().date()
        min_dt = today + timedelta(days=4)
        if min_expiry_str:
            for fmt in ("%d-%b-%Y", "%d%b%Y"):
                try:
                    parsed_min = datetime.strptime(min_expiry_str.strip(), fmt).date()
                    if parsed_min >= today:
                        min_dt = parsed_min
                    break
                except ValueError:
                    continue

        matches = []
        for row in self._scrip_cache:
            if str(row.get("exch_seg", "")).upper() != "MCX":
                continue
            if str(row.get("instrumenttype", "")).upper() != "FUTCOM":
                continue
            if str(row.get("name", "")).upper() != name_u:
                continue
            exp_raw = str(row.get("expiry", "")).strip().upper()
            try:
                exp_dt = datetime.strptime(exp_raw, "%d%b%Y").date()
            except ValueError:
                continue
            if exp_dt >= today:
                matches.append((exp_dt, row))

        if not matches:
            return None
        matches.sort(key=lambda x: x[0])

        chosen = None
        for exp_dt, row in matches:
            if exp_dt >= min_dt:
                chosen = row
                break
        if chosen is None:
            chosen = matches[0][1]

        return ("MCX", str(chosen["symbol"]), str(chosen["token"]))

    _INDEX_FUT_MAP: Dict[str, Tuple[str, str]] = {
        "^NSEI": ("NFO", "NIFTY"),
        "NIFTY": ("NFO", "NIFTY"),
        "^NSEBANK": ("NFO", "BANKNIFTY"),
        "BANKNIFTY": ("NFO", "BANKNIFTY"),
        "^BSESN": ("BFO", "SENSEX"),
        "SENSEX": ("BFO", "SENSEX"),
    }

    def resolve_index_future(
        self, underlying: str
    ) -> Optional[Tuple[str, str, str]]:
        """
        Resolve an Indian Index symbol ('^NSEI'/'NIFTY', '^NSEBANK'/'BANKNIFTY',
        '^BSESN'/'SENSEX') to its nearest active liquid FUTIDX contract
        (exchange, tradingsymbol, symboltoken) for futures volume enrichment.
        """
        key = str(underlying or "").strip().upper()
        spec = self._INDEX_FUT_MAP.get(key)
        if spec is None:
            return None
        target_exch, target_name = spec

        self._load_scrip_cache()
        if not self._scrip_cache:
            return None

        today = datetime.now().date()
        matches = []
        for row in self._scrip_cache:
            if str(row.get("exch_seg", "")).upper() != target_exch:
                continue
            if str(row.get("instrumenttype", "")).upper() != "FUTIDX":
                continue
            if str(row.get("name", "")).upper() != target_name:
                continue
            exp_raw = str(row.get("expiry", "")).strip().upper()
            try:
                exp_dt = datetime.strptime(exp_raw, "%d%b%Y").date()
            except ValueError:
                continue
            if exp_dt >= today:
                matches.append((exp_dt, row))

        if not matches:
            return None
        matches.sort(key=lambda x: x[0])
        chosen = matches[0][1]
        return (target_exch, str(chosen["symbol"]), str(chosen["token"]))

    def resolve_yfinance_symbol(self, symbol: str) -> Optional[Tuple[str, str, str]]:
        """
        Resolve a Yahoo Finance / internal symbol (e.g. 'HDFCBANK.NS', '^NSEBANK', 'CL=F', 'GC=F')
        to Angel One (exchange, tradingsymbol, symboltoken).
        """
        if not symbol:
            return None
        sym = symbol.strip().upper()
        if sym in self._INDEX_SYMBOL_MAP:
            return self._INDEX_SYMBOL_MAP[sym]

        if sym in self._MCX_SYMBOL_MAP:
            mcx_res = self.resolve_mcx_future(self._MCX_SYMBOL_MAP[sym])
            if mcx_res is not None:
                return mcx_res

        if sym.endswith(".NS"):
            base = sym[:-3]
            row = self.find_token("NSE", f"{base}-EQ") or self.find_token("NSE", base)
            if row and row.get("token"):
                return ("NSE", str(row["symbol"]), str(row["token"]))
        elif sym.endswith(".BO"):
            base = sym[:-3]
            row = self.find_token("BSE", base)
            if row and row.get("token"):
                return ("BSE", str(row["symbol"]), str(row["token"]))
        else:
            row = self.find_token("NSE", f"{sym}-EQ") or self.find_token("NSE", sym)
            if row and row.get("token"):
                return ("NSE", str(row["symbol"]), str(row["token"]))
        return None

    def get_best_ltp(
        self, exchange: str, tradingsymbol: str, symboltoken: str, max_ws_age_sec: float = 90.0
    ) -> Optional[float]:
        """Return fresh WebSocket tick LTP if live, otherwise REST ltpData."""
        tick = self.get_live_tick(symboltoken, max_age_sec=max_ws_age_sec)
        if tick and tick.get("ltp") and float(tick["ltp"]) > 0:
            return float(tick["ltp"])
        return self.get_ltp(exchange, tradingsymbol, symboltoken)

    # ------------------------------------------------------------------
    # OpenAPIScripMaster Sync & Token Lookup
    # ------------------------------------------------------------------
    def sync_scrip_master(self, force: bool = False) -> Tuple[bool, int]:
        """Download and cache Angel One OpenAPIScripMaster.json (refreshed once per 24h)."""
        if not force and os.path.exists(SCRIP_MASTER_FILE):
            age_sec = time.time() - os.path.getmtime(SCRIP_MASTER_FILE)
            if age_sec < 86400:
                self._load_scrip_cache()
                return True, len(self._scrip_cache or [])

        try:
            resp = requests.get(SCRIP_MASTER_URL, timeout=45)
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, list) or not data:
                return False, 0

            with open(SCRIP_MASTER_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f)

            self._build_scrip_index(data)
            return True, len(data)
        except Exception:
            if os.path.exists(SCRIP_MASTER_FILE):
                self._load_scrip_cache()
                return True, len(self._scrip_cache or [])
            return False, 0

    def _load_scrip_cache(self) -> None:
        if self._scrip_cache is not None:
            return
        if not os.path.exists(SCRIP_MASTER_FILE):
            return
        try:
            with open(SCRIP_MASTER_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                self._build_scrip_index(data)
        except Exception:
            self._scrip_cache = []
            self._scrip_index = {}

    def _build_scrip_index(self, data: List[Dict[str, Any]]) -> None:
        self._scrip_cache = data
        self._expiry_cache = {}
        self._lot_size_cache = {}
        idx: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for row in data:
            exch = str(row.get("exch_seg", "")).upper()
            sym = str(row.get("symbol", "")).upper()
            if exch and sym:
                idx[(exch, sym)] = row
        self._scrip_index = idx

    def find_token(self, exchange: str, tradingsymbol: str) -> Optional[Dict[str, Any]]:
        """Look up a contract/equity in OpenAPIScripMaster by (exchange, tradingsymbol)."""
        self._load_scrip_cache()
        if not self._scrip_index:
            return None
        return self._scrip_index.get((exchange.upper(), tradingsymbol.upper()))

    def get_upcoming_expiries(
        self, exchange: str, name: str, instrumenttype: str = ""
    ) -> List[str]:
        """
        Return sorted upcoming official exchange expiry dates (format 'DD-Mon-YYYY')
        from OpenAPIScripMaster for the given (exchange, name, instrumenttype).
        """
        self._load_scrip_cache()
        if not self._scrip_cache:
            return []
        key = (exchange.upper(), name.upper(), instrumenttype.upper())
        if key in self._expiry_cache:
            return list(self._expiry_cache[key])

        today = datetime.now().date()
        parsed_dates = set()
        for row in self._scrip_cache:
            if str(row.get("exch_seg", "")).upper() != key[0]:
                continue
            if str(row.get("name", "")).upper() != key[1]:
                continue
            if key[2] and str(row.get("instrumenttype", "")).upper() != key[2]:
                continue
            exp_raw = str(row.get("expiry", "")).strip()
            if not exp_raw:
                continue
            try:
                dt = datetime.strptime(exp_raw, "%d%b%Y").date()
                if dt >= today:
                    parsed_dates.add(dt)
            except ValueError:
                continue

        sorted_strs = [d.strftime("%d-%b-%Y") for d in sorted(parsed_dates)]
        self._expiry_cache[key] = sorted_strs
        return list(sorted_strs)

    def get_lot_size(
        self,
        exchange: str,
        name: str,
        instrumenttype: str = "",
        expiry_str: str = "",
    ) -> Optional[int]:
        """
        Return official exchange lotsize from OpenAPIScripMaster for the given
        (exchange, name, instrumenttype) and optional expiry ('DD-Mon-YYYY' or 'DDMONYYYY').
        If expiry_str is omitted, prefers the nearest active non-expired contract.
        """
        self._load_scrip_cache()
        if not self._scrip_cache:
            return None

        exch_u = exchange.upper()
        name_u = name.upper()
        inst_u = instrumenttype.upper()

        target_exp = ""
        if expiry_str:
            cleaned = expiry_str.strip()
            for fmt in ("%d-%b-%Y", "%d%b%Y"):
                try:
                    target_exp = datetime.strptime(cleaned, fmt).strftime("%d%b%Y").upper()
                    break
                except ValueError:
                    continue

        cache_key = (exch_u, name_u, inst_u, target_exp)
        if cache_key in self._lot_size_cache:
            return self._lot_size_cache[cache_key]

        today = datetime.now().date()
        nearest_dt = None
        nearest_lot: Optional[int] = None

        for row in self._scrip_cache:
            if str(row.get("exch_seg", "")).upper() != exch_u:
                continue
            if str(row.get("name", "")).upper() != name_u:
                continue
            if inst_u and str(row.get("instrumenttype", "")).upper() != inst_u:
                continue

            raw_lot = row.get("lotsize")
            try:
                lot_val = int(float(raw_lot))
            except (TypeError, ValueError):
                continue
            if lot_val <= 0:
                continue

            exp_raw = str(row.get("expiry", "")).strip().upper()
            if target_exp:
                if exp_raw == target_exp:
                    self._lot_size_cache[cache_key] = lot_val
                    return lot_val
                continue

            if exp_raw:
                try:
                    dt = datetime.strptime(exp_raw, "%d%b%Y").date()
                    if dt >= today and (nearest_dt is None or dt < nearest_dt):
                        nearest_dt = dt
                        nearest_lot = lot_val
                except ValueError:
                    if nearest_lot is None:
                        nearest_lot = lot_val
            elif nearest_lot is None:
                nearest_lot = lot_val

        self._lot_size_cache[cache_key] = nearest_lot
        return nearest_lot

    def search_scrips(
        self, query: str, exchange: Optional[str] = None, limit: int = 25
    ) -> List[Dict[str, Any]]:
        """Search cached Scrip Master by partial symbol or name."""
        self._load_scrip_cache()
        if not self._scrip_cache or not query.strip():
            return []
        q = query.strip().upper()
        exch_filter = exchange.upper() if exchange else None
        results: List[Dict[str, Any]] = []
        for row in self._scrip_cache:
            if exch_filter and str(row.get("exch_seg", "")).upper() != exch_filter:
                continue
            sym = str(row.get("symbol", "")).upper()
            name = str(row.get("name", "")).upper()
            if q in sym or q in name:
                results.append(row)
                if len(results) >= limit:
                    break
        return results

    # ------------------------------------------------------------------
    # Market Data (REST: LTP & Historical Candles)
    # ------------------------------------------------------------------
    def get_ltp(
        self, exchange: str, tradingsymbol: str, symboltoken: str
    ) -> Optional[float]:
        """Fetch live Last Traded Price via SmartConnect.ltpData (auto-relogins once on expired token)."""
        if not self.ensure_logged_in() or self._smart_api is None:
            return None
        tok_key = (str(exchange).upper(), str(symboltoken))
        if tok_key in self._unsupported_ltp_tokens:
            return None
        for attempt in range(2):
            try:
                api = self._smart_api
                if api is None:
                    return None
                resp = api.ltpData(exchange, tradingsymbol, symboltoken)
                if resp and resp.get("status") and resp.get("data"):
                    ltp = resp["data"].get("ltp")
                    return float(ltp) if ltp is not None else None
                if attempt == 0 and self._is_token_expired_resp(resp):
                    if self._handle_expired_token("ltpData"):
                        continue
                err = str((resp or {}).get("errorcode") or (resp or {}).get("errorCode") or "").upper()
                if err == "AB4046":
                    self._unsupported_ltp_tokens.add(tok_key)
                return None
            except Exception as exc:
                if attempt == 0 and self._is_token_expired_resp(exc=exc):
                    if self._handle_expired_token("ltpData"):
                        continue
                return None
        return None

    def get_historical_candles(
        self,
        exchange: str,
        symboltoken: str,
        interval: str,
        from_dt: str,
        to_dt: str,
    ) -> pd.DataFrame:
        """
        Fetch OHLCV candles via SmartConnect.getCandleData (auto-relogins on expired JWT).
        from_dt / to_dt format: 'YYYY-MM-DD HH:MM'
        """
        if not self.ensure_logged_in() or self._smart_api is None:
            return pd.DataFrame()
        mapped_interval = VALID_INTERVALS.get(interval, interval)
        params = {
            "exchange": exchange,
            "symboltoken": str(symboltoken),
            "interval": mapped_interval,
            "fromdate": from_dt,
            "todate": to_dt,
        }
        reauthed = False
        for attempt in range(3):
            try:
                api = self._smart_api
                if api is None:
                    return pd.DataFrame()
                with self._candle_lock:
                    elapsed = time.time() - self._last_candle_ts
                    if elapsed < 0.65:
                        time.sleep(0.65 - elapsed)
                    resp = api.getCandleData(params)
                    self._last_candle_ts = time.time()

                if resp and resp.get("status") and resp.get("data"):
                    df = pd.DataFrame(
                        resp["data"],
                        columns=["Timestamp", "Open", "High", "Low", "Close", "Volume"],
                    )
                    df["Timestamp"] = pd.to_datetime(df["Timestamp"])
                    df.set_index("Timestamp", inplace=True)
                    for col in ("Open", "High", "Low", "Close", "Volume"):
                        df[col] = pd.to_numeric(df[col], errors="coerce")
                    return df

                if not reauthed and self._is_token_expired_resp(resp):
                    reauthed = True
                    if self._handle_expired_token("getCandleData"):
                        continue

                msg = str((resp or {}).get("message", "") or "").lower()
                err = str((resp or {}).get("errorcode") or (resp or {}).get("errorCode") or "").upper()
                # Retry on transient rate limit / gateway errors
                if attempt < 2 and ("rate" in msg or "exceed" in msg or "too many" in msg or err in {"AB1004", "AB1019", "AB1021"} or not resp):
                    time.sleep(1.5 * (attempt + 1))
                    continue
                return pd.DataFrame()
            except Exception as exc:
                if not reauthed and self._is_token_expired_resp(exc=exc):
                    reauthed = True
                    if self._handle_expired_token("getCandleData"):
                        continue
                if attempt < 2:
                    exc_str = str(exc).lower()
                    delay = 2.0 * (attempt + 1) if ("rate" in exc_str or "exceed" in exc_str) else 1.1 * (attempt + 1)
                    time.sleep(delay)
                    continue
                return pd.DataFrame()
        return pd.DataFrame()

    # ------------------------------------------------------------------
    # Live WebSocket V2 Streaming
    # ------------------------------------------------------------------
    def _register_token_meta(self, token: str, symbol: str, exchange: str, exchange_type: int) -> None:
        self._token_meta[str(token)] = {
            "symbol": symbol,
            "exchange": exchange,
            "exchange_type": exchange_type,
        }

    def resolve_option_contract(
        self, contract_name: str, expiry_str: Optional[str] = None
    ) -> Optional[Tuple[str, str, str, int]]:
        """
        Resolve internal F&O symbol like 'NIFTY 25950 CE' + optional expiry '08-Dec-2026'
        to (exchange, tradingsymbol, token, exchange_type).
        """
        parts = str(contract_name or "").strip().upper().split()
        if len(parts) != 3 or parts[2] not in ("CE", "PE"):
            return None
        underlying, strike_str, opt_type = parts
        try:
            strike_val = float(strike_str)
        except ValueError:
            return None

        if underlying in ("CRUDEOIL", "GOLD", "SILVER", "NATURALGAS"):
            exch, inst, exch_type = "MCX", "OPTFUT", 5
        elif underlying == "SENSEX":
            exch, inst, exch_type = "BFO", "OPTIDX", 4
        else:
            exch, inst, exch_type = "NFO", "OPTIDX", 2

        self._load_scrip_cache()
        if not self._scrip_cache:
            return None

        target_exp = ""
        if expiry_str:
            for fmt in ("%d-%b-%Y", "%d%b%Y"):
                try:
                    target_exp = datetime.strptime(expiry_str.strip(), fmt).strftime("%d%b%Y").upper()
                    break
                except ValueError:
                    continue

        strike_paise = strike_val * 100.0
        candidates = []
        for row in self._scrip_cache:
            if str(row.get("exch_seg", "")).upper() != exch:
                continue
            if str(row.get("name", "")).upper() != underlying:
                continue
            if str(row.get("instrumenttype", "")).upper() != inst:
                continue
            tsym = str(row.get("symbol", "")).upper()
            if not tsym.endswith(opt_type):
                continue
            try:
                row_strike = float(row.get("strike", 0))
            except (TypeError, ValueError):
                continue
            if abs(row_strike - strike_paise) > 1.0 and abs(row_strike - strike_val) > 0.01:
                continue
            exp_raw = str(row.get("expiry", "")).strip().upper()
            if target_exp and exp_raw != target_exp:
                continue
            candidates.append(row)

        if not candidates:
            return None

        today = datetime.now().date()
        def _cand_exp(r: Dict[str, Any]) -> datetime.date:
            try:
                return datetime.strptime(str(r.get("expiry", "")).strip().upper(), "%d%b%Y").date()
            except ValueError:
                return datetime(2099, 1, 1).date()

        active = [r for r in candidates if _cand_exp(r) >= today] or candidates
        active.sort(key=_cand_exp)
        chosen = active[0]
        return (exch, str(chosen["symbol"]), str(chosen["token"]), exch_type)

    def get_market_data_full(self, exchange: str, tokens: List[str]) -> Dict[str, Dict[str, Any]]:
        """
        Batch-fetch FULL market quote (ltp, opnInterest, tradeVolume, netChange) via SmartConnect.getMarketData.
        Supports NFO, BFO, MCX, NSE, BSE in batches of up to 50 tokens. Auto-relogins once on expired token.
        """
        out: Dict[str, Dict[str, Any]] = {}
        if not self.ensure_logged_in() or self._smart_api is None or not tokens:
            return out

        exch_u = exchange.upper()
        unique_tokens = [str(t).strip() for t in dict.fromkeys(tokens) if str(t).strip()]
        reauthed = False
        for i in range(0, len(unique_tokens), 50):
            batch = unique_tokens[i:i + 50]
            for attempt in range(2):
                try:
                    api = self._smart_api
                    if api is None:
                        break
                    resp = api.getMarketData("FULL", {exch_u: batch})
                    if resp and resp.get("status") and isinstance(resp.get("data"), dict):
                        for item in resp["data"].get("fetched", []):
                            tok = str(item.get("symbolToken", "")).strip()
                            if not tok:
                                continue
                            out[tok] = item
                        break
                    if attempt == 0 and not reauthed and self._is_token_expired_resp(resp):
                        reauthed = True
                        if self._handle_expired_token("getMarketData"):
                            continue
                    break
                except Exception as exc:
                    if attempt == 0 and not reauthed and self._is_token_expired_resp(exc=exc):
                        reauthed = True
                        if self._handle_expired_token("getMarketData"):
                            continue
                    logger.debug("getMarketData FULL error (%s): %s", exch_u, exc)
                    break
        return out

    def get_option_strikes(self, underlying: str, expiry_str: str) -> List[float]:
        """Return sorted available option strikes from Scrip Master for an underlying + expiry."""
        self._load_scrip_cache()
        if not self._scrip_cache:
            return []
        idx = str(underlying or "").strip().upper()
        if idx in ("CRUDEOIL", "GOLD", "SILVER", "NATURALGAS"):
            exch, inst = "MCX", "OPTFUT"
        elif idx == "SENSEX":
            exch, inst = "BFO", "OPTIDX"
        else:
            exch, inst = "NFO", "OPTIDX"

        target_exp = ""
        for fmt in ("%d-%b-%Y", "%d%b%Y"):
            try:
                target_exp = datetime.strptime(str(expiry_str).strip(), fmt).strftime("%d%b%Y").upper()
                break
            except ValueError:
                continue
        if not target_exp:
            return []

        strikes_set = set()
        for row in self._scrip_cache:
            if str(row.get("exch_seg", "")).upper() != exch:
                continue
            if str(row.get("name", "")).upper() != idx:
                continue
            if str(row.get("instrumenttype", "")).upper() != inst:
                continue
            if str(row.get("expiry", "")).strip().upper() != target_exp:
                continue
            try:
                raw_s = float(row.get("strike", 0))
            except (TypeError, ValueError):
                continue
            if raw_s > 0:
                s_val = round(raw_s / 100.0, 2)
                strikes_set.add(int(round(s_val)) if s_val.is_integer() else s_val)
        return sorted(strikes_set)

    def get_option_chain_snapshot(
        self,
        underlying: str,
        expiry_str: str,
        strikes: List[float],
    ) -> Dict[Tuple[int, str], Dict[str, Any]]:
        """
        Fetch real exchange option quotes (ltp, oi, volume, net_change, token, symbol)
        for NFO, BFO, and MCX options around given strikes using OpenAPIScripMaster + getMarketData.
        Returns mapping {(strike_int, 'CE'|'PE'): {...}}.
        """
        if not self.ensure_logged_in():
            return {}
        self._load_scrip_cache()
        if not self._scrip_cache or not strikes:
            return {}

        idx = str(underlying or "").strip().upper()
        if idx in ("CRUDEOIL", "GOLD", "SILVER", "NATURALGAS"):
            exch, inst, exch_type = "MCX", "OPTFUT", 5
        elif idx == "SENSEX":
            exch, inst, exch_type = "BFO", "OPTIDX", 4
        else:
            exch, inst, exch_type = "NFO", "OPTIDX", 2

        target_exp = ""
        for fmt in ("%d-%b-%Y", "%d%b%Y"):
            try:
                target_exp = datetime.strptime(str(expiry_str).strip(), fmt).strftime("%d%b%Y").upper()
                break
            except ValueError:
                continue
        if not target_exp:
            return {}

        strike_set = {int(round(float(s))) for s in strikes}
        token_lookup: Dict[str, Tuple[int, str, str]] = {}

        for row in self._scrip_cache:
            if str(row.get("exch_seg", "")).upper() != exch:
                continue
            if str(row.get("name", "")).upper() != idx:
                continue
            if str(row.get("instrumenttype", "")).upper() != inst:
                continue
            if str(row.get("expiry", "")).strip().upper() != target_exp:
                continue
            tsym = str(row.get("symbol", "")).upper()
            if tsym.endswith("CE"):
                opt_type = "CE"
            elif tsym.endswith("PE"):
                opt_type = "PE"
            else:
                continue
            try:
                strike_int = int(round(float(row.get("strike", 0)) / 100.0))
            except (TypeError, ValueError):
                continue
            if strike_int not in strike_set:
                continue
            tok = str(row.get("token", "")).strip()
            if tok:
                token_lookup[tok] = (strike_int, opt_type, str(row.get("symbol", "")))

        if not token_lookup:
            return {}

        market_data = self.get_market_data_full(exch, list(token_lookup.keys()))
        result: Dict[Tuple[int, str], Dict[str, Any]] = {}
        now_hms = datetime.now().strftime("%H:%M:%S")

        for tok, (strike_int, opt_type, tsym) in token_lookup.items():
            quote = market_data.get(tok, {})
            ltp_val = float(quote.get("ltp") or 0.0)
            oi_val = int(float(quote.get("opnInterest") or 0))
            vol_val = int(float(quote.get("tradeVolume") or 0))
            net_chg = float(quote.get("netChange") or 0.0)

            # Prefer fresher WebSocket tick LTP/OI only if genuinely live (<= 90s old)
            ws_tick = self.get_live_tick(tok, max_age_sec=90.0)
            if ws_tick and ws_tick.get("ltp") and float(ws_tick["ltp"]) > 0:
                ltp_val = float(ws_tick["ltp"])
                if ws_tick.get("oi") is not None:
                    oi_val = int(float(ws_tick["oi"] or 0))
                if ws_tick.get("volume") is not None:
                    vol_val = int(float(ws_tick["volume"] or 0))

            if ltp_val > 0 and market_data.get(tok):
                with self._tick_lock:
                    self._live_ticks[tok] = {
                        "token": tok,
                        "symbol": f"{idx} {strike_int} {opt_type}",
                        "exchange": exch,
                        "ltp": ltp_val,
                        "volume": vol_val,
                        "oi": oi_val,
                        "received_at": now_hms,
                        "received_ts": time.time(),
                    }

            result[(strike_int, opt_type)] = {
                "ltp": ltp_val,
                "oi": oi_val,
                "volume": vol_val,
                "net_change": net_chg,
                "token": tok,
                "tradingsymbol": tsym,
                "exchange": exch,
                "exchange_type": exch_type,
            }

        return result

    def _build_default_token_list(self, extra_symbols: Optional[List[Any]] = None) -> List[Dict[str, Any]]:
        """Build exchangeType -> tokens payload for Indices, MCX Futures, NSE Equities, and open F&O contracts."""
        by_exch: Dict[int, List[str]] = {1: [], 2: [], 3: [], 4: [], 5: []}

        def _add(exch_type: int, token: str, label: str, exch_name: str) -> None:
            tok = str(token).strip()
            if not tok:
                return
            if tok not in by_exch[exch_type]:
                by_exch[exch_type].append(tok)
            self._register_token_meta(tok, label, exch_name, exch_type)

        # Core Indices
        _add(1, "26000", "NIFTY 50", "NSE")
        _add(1, "26009", "BANK NIFTY", "NSE")
        _add(3, "99919000", "SENSEX", "BSE")

        # Active liquid MCX Commodity Futures
        self._load_scrip_cache()
        for comm in ("CRUDEOIL", "GOLD", "SILVER", "NATURALGAS"):
            mcx_res = self.resolve_mcx_future(comm)
            if mcx_res:
                exch, tsym, tok = mcx_res
                _add(5, tok, tsym, exch)

        # Core NSE Constituents & Watchlist Equities
        core_equities = [
            "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
            "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
            "LT.NS", "AXISBANK.NS", "BAJFINANCE.NS",
        ]
        self._load_scrip_cache()
        for yf_sym in core_equities:
            resolved = self.resolve_yfinance_symbol(yf_sym)
            if resolved:
                exch, tsym, tok = resolved
                et = 1 if exch == "NSE" else (3 if exch == "BSE" else 1)
                _add(et, tok, tsym, exch)

        # Extra symbols (equities or (symbol, expiry) F&O contracts)
        for item in extra_symbols or []:
            if isinstance(item, (tuple, list)):
                sym, exp = str(item[0]), (str(item[1]) if len(item) > 1 and item[1] else None)
            else:
                sym, exp = str(item), None
            opt_res = self.resolve_option_contract(sym, exp)
            if opt_res:
                exch, tsym, tok, et = opt_res
                _add(et, tok, sym, exch)
                continue
            eq_res = self.resolve_yfinance_symbol(sym)
            if eq_res:
                exch, tsym, tok = eq_res
                et = 1 if exch == "NSE" else (3 if exch == "BSE" else 1)
                _add(et, tok, sym, exch)

        return [{"exchangeType": et, "tokens": toks} for et, toks in by_exch.items() if toks]

    def subscribe_tokens(self, token_list: List[Dict[str, Any]]) -> bool:
        """Dynamically subscribe additional tokens on an already-live SmartWebSocketV2."""
        if not self._ws_connected or self._ws is None or not token_list:
            return False
        new_items: List[Dict[str, Any]] = []
        for entry in token_list:
            et = int(entry.get("exchangeType", 1))
            subscribed = self._subscribed_tokens.setdefault(et, set())
            missing = [str(t) for t in entry.get("tokens", []) if str(t) not in subscribed]
            if missing:
                new_items.append({"exchangeType": et, "tokens": missing})
                subscribed.update(missing)
        if not new_items:
            return True
        try:
            self._ws.subscribe("algo_feed_1", 3, new_items)
            return True
        except Exception as exc:
            self._ws_last_error = str(exc)
            return False

    def start_default_stream(self, extra_symbols: Optional[List[Any]] = None) -> Tuple[bool, str]:
        """Auto-login via saved local vault if needed and start live SmartWebSocketV2 feed."""
        if not self.ensure_logged_in():
            return False, "Angel One SmartAPI session unavailable (check saved vault credentials)."
        tokens = self._build_default_token_list(extra_symbols=extra_symbols)
        if not tokens:
            return False, "No tokens resolved to subscribe."
        if self._ws_connected and self._ws is not None:
            self.subscribe_tokens(tokens)
            return True, "Live Angel One WebSocket already streaming (tokens synced)."
        with self._ws_connecting_lock:
            if self._ws_connected and self._ws is not None:
                self.subscribe_tokens(tokens)
                return True, "Live Angel One WebSocket already streaming (tokens synced)."
            now_ts = time.time()
            if now_ts - self._ws_last_start_ts < 20.0:
                return False, "SmartWebSocket V2 reconnect throttled (cooldown active)."
            self._ws_last_start_ts = now_ts
            # If the previous WebSocket closed with an error, refresh SmartAPI tokens cleanly before reconnecting
            if self._ws_last_error:
                self._handle_expired_token(f"ws:{self._ws_last_error}")
                if not self.ensure_logged_in():
                    return False, "Angel One re-login failed before WebSocket reconnect."
            return self.start_websocket(tokens)

    def start_websocket(self, token_list: List[Dict[str, Any]]) -> Tuple[bool, str]:
        """
        Start SmartWebSocketV2 in a daemon thread.
        token_list example: [{"exchangeType": 1, "tokens": ["26000", "26009"]}]
        """
        if not self.ensure_logged_in():
            return False, "Login required before starting WebSocket."
        if self._ws_connected and self._ws is not None:
            self.subscribe_tokens(token_list)
            return True, "WebSocket already running."
        if not token_list:
            return False, "No tokens provided to subscribe."

        self.stop_websocket()

        try:
            sws = SmartWebSocketV2(
                self._jwt_token,
                self._api_key,
                self._client_code,
                self._feed_token,
            )

            self._subscribed_tokens = {
                int(item["exchangeType"]): set(str(t) for t in item.get("tokens", []))
                for item in token_list
                if item.get("tokens")
            }

            def on_data(wsapp: Any, message: Dict[str, Any]) -> None:
                token = str(message.get("token", ""))
                if not token:
                    return
                raw_ltp = message.get("last_traded_price")
                ltp = round(float(raw_ltp) / 100.0, 2) if raw_ltp is not None else None
                meta = self._token_meta.get(token, {})
                with self._tick_lock:
                    self._live_ticks[token] = {
                        "token": token,
                        "symbol": meta.get("symbol", token),
                        "exchange": meta.get("exchange", str(message.get("exchange_type", ""))),
                        "ltp": ltp,
                        "volume": message.get("volume_trade_for_the_day"),
                        "oi": message.get("open_interest"),
                        "exchange_timestamp": message.get("exchange_timestamp"),
                        "received_at": datetime.now().strftime("%H:%M:%S"),
                        "received_ts": time.time(),
                    }

            def on_open(wsapp: Any) -> None:
                self._ws_connected = True
                self._ws_last_error = None
                sws.subscribe("algo_feed_1", 3, token_list)

            def on_error(wsapp: Any, error: Any) -> None:
                self._ws_last_error = str(error)

            def on_close(wsapp: Any, *args: Any) -> None:
                self._ws_connected = False

            sws.on_open = on_open
            sws.on_data = on_data
            sws.on_error = on_error
            sws.on_close = on_close
            sws._on_close = lambda wsapp, *args: on_close(wsapp, *args)

            self._ws = sws
            self._ws_thread = threading.Thread(target=sws.connect, daemon=True)
            self._ws_thread.start()

            # Brief wait for initial handshake so caller gets accurate connection state
            for _ in range(15):
                if self._ws_connected:
                    break
                time.sleep(0.1)

            return True, (
                "Angel One SmartWebSocket V2 connected & streaming live."
                if self._ws_connected
                else "Angel One SmartWebSocket V2 connecting in background..."
            )
        except Exception as exc:
            self._ws_last_error = str(exc)
            return False, f"WebSocket error: {exc}"

    def stop_websocket(self) -> None:
        """Close the SmartWebSocketV2 connection cleanly."""
        self._ws_connected = False
        self._subscribed_tokens = {}
        if self._ws is not None:
            try:
                self._ws.close_connection()
            except Exception:
                pass
            self._ws = None

    def get_live_tick(self, token: str, max_age_sec: Optional[float] = 90.0) -> Optional[Dict[str, Any]]:
        """Thread-safe read of the latest WebSocket tick if within max_age_sec."""
        with self._tick_lock:
            tick = self._live_ticks.get(str(token))
            if not tick:
                return None
            if max_age_sec is not None:
                ts = float(tick.get("received_ts") or 0.0)
                if ts <= 0.0 or (time.time() - ts) > float(max_age_sec):
                    return None
            return dict(tick)

    def get_all_live_ticks(self) -> Dict[str, Dict[str, Any]]:
        with self._tick_lock:
            return {k: dict(v) for k, v in self._live_ticks.items()}


# Shared singleton accessor for Streamlit session / engine use
_BROKER_SINGLETON: Optional[AngelOneBroker] = None
_SINGLETON_LOCK = threading.Lock()


def get_angelone_broker() -> AngelOneBroker:
    """Return process-wide AngelOneBroker singleton."""
    global _BROKER_SINGLETON
    with _SINGLETON_LOCK:
        if _BROKER_SINGLETON is None:
            _BROKER_SINGLETON = AngelOneBroker()
        return _BROKER_SINGLETON
