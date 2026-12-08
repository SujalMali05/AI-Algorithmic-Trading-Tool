"""
AlgoTrade AI - F&O & Option Chain Engine
Supports NIFTY 50, BANK NIFTY, FINNIFTY, and MCX Commodities.
Provides:
- Free Live NSE Option Chain fetching (with Black-Scholes fallback using live spot)
- Black-Scholes Option Pricing & Greeks (Delta, Gamma, Theta, Vega)
- OI Analytics: PCR, Max Pain, Support/Resistance Walls, Short Covering Detection
- Smart Strike Selector combining Confluence Engine + Option Chain + Regime
"""

import math
import time
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
import pandas as pd
import numpy as np
import requests
import yfinance as yf

logger = logging.getLogger(__name__)

# Official NSE / BSE / MCX lot multipliers (P&L / margin per ₹1 quote move per 1 lot)
INDEX_SPECS = {
    "NIFTY": {
        "yf_symbol": "^NSEI",
        "nse_symbol": "NIFTY",
        "step": 50,
        "lot_size": 65,
        "name": "NIFTY 50",
    },
    "BANKNIFTY": {
        "yf_symbol": "^NSEBANK",
        "nse_symbol": "BANKNIFTY",
        "step": 100,
        "lot_size": 30,
        "name": "BANK NIFTY",
    },
    "FINNIFTY": {
        "yf_symbol": "NIFTY_FIN_SERVICE.NS",
        "nse_symbol": "FINNIFTY",
        "step": 50,
        "lot_size": 60,
        "name": "FIN NIFTY",
    },
    "SENSEX": {
        "yf_symbol": "^BSESN",
        "nse_symbol": "SENSEX",
        "step": 100,
        "lot_size": 20,
        "name": "BSE SENSEX",
    },
}

COMMODITY_SPECS = {
    "CRUDEOIL": {
        "yf_symbol": "CL=F", "nse_symbol": "CRUDEOIL", "step": 50,
        "name": "MCX Crude Oil (INR/bbl)", "lot_size": 100, "is_commodity": True, "mcx_unit": "barrel", "base_iv": 42.0,
    },
    "GOLD": {
        "yf_symbol": "GC=F", "nse_symbol": "GOLD", "step": 500,
        "name": "MCX Gold (INR/10g)", "lot_size": 100, "is_commodity": True, "mcx_unit": "10g", "base_iv": 18.0,
    },
    "SILVER": {
        "yf_symbol": "SI=F", "nse_symbol": "SILVER", "step": 1000,
        "name": "MCX Silver (INR/kg)", "lot_size": 30, "is_commodity": True, "mcx_unit": "1kg", "base_iv": 28.0,
    },
    "NATURALGAS": {
        "yf_symbol": "NG=F", "nse_symbol": "NATURALGAS", "step": 5,
        "name": "MCX Natural Gas (INR/mmBtu)", "lot_size": 1250, "is_commodity": True, "mcx_unit": "mmbtu", "base_iv": 55.0,
    },
}

ALL_FNO_SPECS = {**INDEX_SPECS, **COMMODITY_SPECS}


def get_exchange_tick_size(index_symbol: str) -> float:
    """Return official NSE / BSE / MCX option price tick size."""
    idx = str(index_symbol or "").strip().upper()
    if idx in ("GOLD", "SILVER"):
        return 0.50
    if idx == "CRUDEOIL":
        return 0.10
    return 0.05


def round_to_tick(price: float, tick_size: float = 0.05) -> float:
    """Round price to the nearest valid exchange tick increment."""
    tick = tick_size if tick_size and tick_size > 0 else 0.05
    rounded = round(round(float(price) / tick) * tick, 2)
    return max(tick, rounded)


_LOT_SIZE_CACHE: Dict[Tuple[str, str], int] = {}


def get_exchange_lot_size(index_symbol: str, expiry_date: Optional[str] = None) -> int:
    """
    Resolve official NSE / BSE / MCX lot size (quote multiplier per 1 lot).
    Prefers live Angel One OpenAPIScripMaster for the exact contract & expiry,
    falling back to verified 2026 ALL_FNO_SPECS defaults (memoized in O(1)).
    """
    idx = str(index_symbol or "").strip().upper()
    spec = ALL_FNO_SPECS.get(idx)
    if spec is None:
        return 1

    exp_key = str(expiry_date or "").strip().upper()
    cached = _LOT_SIZE_CACHE.get((idx, exp_key))
    if cached is not None:
        return cached

    default_lot = int(spec["lot_size"])
    try:
        from core.broker_angelone import get_angelone_broker

        broker = get_angelone_broker()
        if idx in COMMODITY_SPECS:
            exch, itype = "MCX", "OPTFUT"
        elif idx == "SENSEX":
            exch, itype = "BFO", "OPTIDX"
        else:
            exch, itype = "NFO", "OPTIDX"

        ao_lot = broker.get_lot_size(exch, idx, itype, expiry_str=expiry_date or "")
        if ao_lot is not None and ao_lot > 0:
            # Angel One encodes standard MCX GOLD (1 kg) lotsize as 1 while option LTP is quoted per 10g (100x multiplier)
            val = 100 if (idx == "GOLD" and ao_lot == 1) else int(ao_lot)
            _LOT_SIZE_CACHE[(idx, exp_key)] = val
            return val
    except Exception:
        pass

    _LOT_SIZE_CACHE[(idx, exp_key)] = default_lot
    return default_lot


# ════════════════════════════════════════════════════════
# BLACK-SCHOLES GREEKS (Pure Python Math - Zero Extra Deps)
# ════════════════════════════════════════════════════════

def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def calculate_option_greeks(
    spot: float,
    strike: float,
    days_to_expiry: float,
    iv: float = 0.14,
    risk_free_rate: float = 0.065,
    option_type: str = "CE",
) -> Dict[str, float]:
    """
    Calculate theoretical price & Greeks using Black-Scholes model.
    iv: implied volatility as decimal (e.g., 0.14 for 14%)
    Returns dict: price, delta, gamma, theta (per day), vega (per 1% IV)
    """
    T = max(days_to_expiry, 0.25) / 365.0
    sigma = max(iv, 0.01)
    r = risk_free_rate

    if spot <= 0 or strike <= 0:
        return {"price": 0.0, "delta": 0.0, "gamma": 0.0, "theta": 0.0, "vega": 0.0}

    sqrt_T = math.sqrt(T)
    d1 = (math.log(spot / strike) + (r + 0.5 * sigma * sigma) * T) / (sigma * sqrt_T)
    d2 = d1 - sigma * sqrt_T

    nd1 = _norm_pdf(d1)
    if option_type.upper() == "CE":
        price = spot * _norm_cdf(d1) - strike * math.exp(-r * T) * _norm_cdf(d2)
        delta = _norm_cdf(d1)
        theta_annual = (
            -(spot * nd1 * sigma) / (2.0 * sqrt_T)
            - r * strike * math.exp(-r * T) * _norm_cdf(d2)
        )
    else:
        price = strike * math.exp(-r * T) * _norm_cdf(-d2) - spot * _norm_cdf(-d1)
        delta = _norm_cdf(d1) - 1.0
        theta_annual = (
            -(spot * nd1 * sigma) / (2.0 * sqrt_T)
            + r * strike * math.exp(-r * T) * _norm_cdf(-d2)
        )

    gamma = nd1 / (spot * sigma * sqrt_T)
    theta_daily = theta_annual / 365.0
    vega_pct = (spot * nd1 * sqrt_T) / 100.0

    return {
        "price": round(max(price, 0.05), 2),
        "delta": round(delta, 4),
        "gamma": round(gamma, 6),
        "theta": round(theta_daily, 2),
        "vega": round(vega_pct, 2),
    }


# ════════════════════════════════════════════════════════
# DATACLASSES
# ════════════════════════════════════════════════════════

@dataclass
class OptionChainSummary:
    symbol: str
    spot_price: float
    atm_strike: int
    expiry_date: str
    days_to_expiry: float
    india_vix: float
    total_ce_oi: int
    total_pe_oi: int
    pcr_oi: float
    pcr_chg_oi: float
    max_pain_strike: int
    resistance_strikes: List[int]
    support_strikes: List[int]
    oi_sentiment: str          # "BULLISH", "BEARISH", "NEUTRAL"
    data_source: str           # "NSE_LIVE" or "SYNTHETIC_LIVE_SPOT"
    chain_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    timestamp: str = ""


@dataclass
class OptionTradeSetup:
    index_symbol: str
    contract_name: str         # e.g., "NIFTY 24200 CE"
    option_type: str           # "CE" or "PE"
    action: str                # "BUY" or "SELL"
    strike: int
    expiry_date: str
    lot_size: int
    lots: int
    quantity: int
    entry_premium: float
    stop_loss_premium: float
    target_1_premium: float
    target_2_premium: float
    delta: float
    theta: float
    iv: float
    strategy_name: str         # "Momentum Option Buying" / "Rangebound Theta Decay"
    confluence_score: int
    grade: str
    reasons: List[str] = field(default_factory=list)
    data_source: str = ""


# ════════════════════════════════════════════════════════
# F&O ENGINE
# ════════════════════════════════════════════════════════

class FnOEngine:
    """
    Handles Option Chain retrieval, OI Analytics, Black-Scholes Greeks,
    Max Pain, and Automated F&O Trade Setup Selection.
    """

    NSE_BASE = "https://www.nseindia.com"
    NSE_OC_URL = "https://www.nseindia.com/api/option-chain-indices?symbol={symbol}"

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/option-chain",
    }

    def __init__(self):
        self._session = requests.Session()
        self._session.headers.update(self.HEADERS)
        self._cache: Dict[str, Tuple[float, OptionChainSummary]] = {}
        self._cache_ttl = 15  # seconds (short TTL so option entries stay near live quotes)
        self._usdinr_cache: Tuple[float, float] = (0.0, 84.5)
        self._last_valid_spot: Dict[str, float] = {}
        self._last_vix: float = 14.0

    def _get_usdinr(self) -> float:
        """Fetch live USD/INR exchange rate (cached 5 min)."""
        now_ts = time.time()
        if now_ts - self._usdinr_cache[0] < 300:
            return self._usdinr_cache[1]
        rate = self._usdinr_cache[1]
        try:
            fx = yf.Ticker("USDINR=X").history(period="5d", interval="1d")
            if not fx.empty:
                rate = float(fx["Close"].iloc[-1])
        except Exception:
            pass
        self._usdinr_cache = (now_ts, rate)
        return rate

    def get_spot_and_vix(self, index_symbol: str = "NIFTY") -> Tuple[float, float]:
        """Fetch latest spot price (converted to MCX INR for commodities) and India VIX."""
        idx = index_symbol.upper()
        spec = ALL_FNO_SPECS.get(idx, INDEX_SPECS["NIFTY"])
        spot = self._last_valid_spot.get(idx, 0.0)
        vix = self._last_vix

        # Prefer real-time Angel One SmartAPI spot / MCX Futures & VIX when connected
        ao_spot_ok = False
        ao_vix_ok = False
        try:
            from core.broker_angelone import get_angelone_broker
            broker = get_angelone_broker()
            if broker.ensure_logged_in():
                if spec.get("is_commodity"):
                    exp_str, _ = self._next_weekly_expiry(idx)
                    resolved = broker.resolve_mcx_future(idx, min_expiry_str=exp_str)
                else:
                    resolved = broker.resolve_yfinance_symbol(spec["yf_symbol"])

                if resolved is not None:
                    ao_spot = broker.get_best_ltp(*resolved)
                    if ao_spot is not None and ao_spot > 0:
                        spot = float(ao_spot)
                        self._last_valid_spot[idx] = spot
                        ao_spot_ok = True

                vix_res = broker.resolve_yfinance_symbol("^INDIAVIX")
                if vix_res is not None:
                    ao_vix = broker.get_best_ltp(*vix_res)
                    if ao_vix is not None and ao_vix > 0:
                        vix = float(ao_vix)
                        self._last_vix = vix
                        ao_vix_ok = True
        except Exception:
            pass

        if not ao_spot_ok:
            # Never fabricate USD-converted MCX spot when Angel One credentials are saved
            # (USD Yahoo spot ignores MCX duties/basis and produces wrong option strikes).
            skip_usd_mcx = False
            if spec.get("is_commodity"):
                try:
                    from core.broker_angelone import AngelOneBroker
                    skip_usd_mcx = AngelOneBroker.has_credentials()
                except Exception:
                    skip_usd_mcx = False
            if not skip_usd_mcx:
                try:
                    ticker = yf.Ticker(spec["yf_symbol"])
                    hist = ticker.history(period="5d", interval="1d")
                    if not hist.empty:
                        raw_spot = float(hist["Close"].iloc[-1])
                        if raw_spot > 0:
                            if spec.get("is_commodity"):
                                usdinr = self._get_usdinr()
                                unit = spec.get("mcx_unit", "barrel")
                                if unit == "10g":
                                    spot = (raw_spot / 31.1035) * 10.0 * usdinr
                                elif unit == "1kg":
                                    spot = (raw_spot / 31.1035) * 1000.0 * usdinr
                                else:
                                    spot = raw_spot * usdinr
                            else:
                                spot = raw_spot
                            self._last_valid_spot[idx] = spot
                except Exception as e:
                    logger.warning(f"Failed fetching spot for {index_symbol}: {e} (keeping last valid spot ₹{spot:,.2f})")

        if not ao_vix_ok:
            try:
                vix_hist = yf.Ticker("^INDIAVIX").history(period="5d", interval="1d")
                if not vix_hist.empty:
                    vix_val = float(vix_hist["Close"].iloc[-1])
                    if vix_val > 0:
                        vix = vix_val
                        self._last_vix = vix
            except Exception:
                pass

        return round(spot, 2), round(vix, 2)

    @staticmethod
    def _next_mcx_expiry(sym: str, now: datetime) -> Tuple[str, float]:
        """
        Compute realistic MCX monthly option expiry (rolled if <= 2 days left):
        - CRUDEOIL: Monthly (~17th of each month, 2 days before 19th futures)
        - NATURALGAS: Monthly (~23rd of each month, 2 days before 25th futures)
        - GOLD: Bi-monthly even months (Feb, Apr, Jun, Aug, Oct, Dec ~5th)
        - SILVER: Mar, May, Jul, Sep, Dec (~5th)
        Adjusts weekend dates back to Friday.
        """
        def _adjust_biz_day(dt: datetime) -> datetime:
            while dt.weekday() >= 5:  # Sat/Sun -> Friday
                dt -= timedelta(days=1)
            return dt

        if sym == "CRUDEOIL":
            valid_months, target_day = list(range(1, 13)), 17
        elif sym == "NATURALGAS":
            valid_months, target_day = list(range(1, 13)), 23
        elif sym == "GOLD":
            valid_months, target_day = [2, 4, 6, 8, 10, 12], 5
        else:  # SILVER
            valid_months, target_day = [3, 5, 7, 9, 12], 5

        year, month = now.year, now.month
        for _ in range(14):
            if month in valid_months:
                cand = _adjust_biz_day(datetime(year, month, target_day))
                dte = (cand.date() - now.date()).days + (23.0 - now.hour) / 24.0
                if dte > 2.0:
                    return cand.strftime("%d-%b-%Y"), round(dte, 2)
            month += 1
            if month > 12:
                month = 1
                year += 1

        fallback = now + timedelta(days=14)
        return fallback.strftime("%d-%b-%Y"), 14.0

    @staticmethod
    def _next_weekly_expiry(index_symbol: str) -> Tuple[str, float]:
        """
        Compute upcoming expiry using real exchange contract dates from Angel One
        OpenAPIScripMaster first, with updated 2025/2026 exchange calendar fallback:
        - NIFTY: Weekly Tuesday (NFO OPTIDX)
        - BANKNIFTY: Monthly last Tuesday (NFO OPTIDX)
        - SENSEX: Weekly Thursday (BFO OPTIDX)
        - Commodities: Official MCX OPTFUT calendar (auto-rolled if <= 2 DTE)
        """
        now = datetime.now()
        sym = index_symbol.upper()

        # 1. Try real exchange expiry dates from Angel One Scrip Master
        try:
            from core.broker_angelone import get_angelone_broker
            broker = get_angelone_broker()
            if sym in COMMODITY_SPECS:
                exch, itype, min_days = "MCX", "OPTFUT", 2.0
                close_hour = 23.0
            elif sym == "SENSEX":
                exch, itype, min_days = "BFO", "OPTIDX", 1.0
                close_hour = 15.5
            else:
                exch, itype, min_days = "NFO", "OPTIDX", 1.0
                close_hour = 15.5

            expiries = broker.get_upcoming_expiries(exch, sym, itype)
            for exp_str in expiries:
                exp_dt = datetime.strptime(exp_str, "%d-%b-%Y")
                days_ahead = (exp_dt.date() - now.date()).days
                dte = days_ahead + (close_hour - now.hour) / 24.0
                if days_ahead >= int(min_days) and dte > 0.5:
                    return exp_str, round(max(dte, 1.0), 2)
        except Exception:
            pass

        # 2. Fallback calendar if Scrip Master is unavailable
        if sym in COMMODITY_SPECS:
            return FnOEngine._next_mcx_expiry(sym, now)

        if sym == "BANKNIFTY":
            # Monthly last Tuesday
            year, month = now.year, now.month
            for _ in range(3):
                next_m = month + 1 if month < 12 else 1
                next_y = year if month < 12 else year + 1
                last_day = datetime(next_y, next_m, 1) - timedelta(days=1)
                while last_day.weekday() != 1:  # Tuesday
                    last_day -= timedelta(days=1)
                days_ahead = (last_day.date() - now.date()).days
                if days_ahead >= 1:
                    dte = max(days_ahead + (15.5 - now.hour) / 24.0, 1.0)
                    return last_day.strftime("%d-%b-%Y"), round(dte, 2)
                month, year = next_m, next_y

        target_wd = 3 if sym == "SENSEX" else 1  # Thursday for SENSEX, Tuesday for NIFTY/FINNIFTY
        days_ahead = (target_wd - now.weekday()) % 7
        if days_ahead == 0:
            days_ahead = 7  # Roll on expiry day to avoid 0-DTE theta crush
        expiry_dt = now + timedelta(days=days_ahead)
        dte = max(days_ahead + (15.5 - now.hour) / 24.0, 1.0)
        return expiry_dt.strftime("%d-%b-%Y"), round(dte, 2)

    def get_option_chain(
        self, index_symbol: str = "NIFTY", num_strikes: int = 12, force_refresh: bool = False
    ) -> OptionChainSummary:
        """
        Fetch Option Chain for NIFTY / BANKNIFTY / FINNIFTY.
        Tries NSE official JSON API first; falls back to live-spot Black-Scholes
        option chain if NSE blocks automated requests or outside market hours.
        """
        idx = index_symbol.upper()
        if idx not in ALL_FNO_SPECS:
            idx = "NIFTY"

        now_ts = time.time()
        if not force_refresh and idx in self._cache:
            cached_ts, cached_summary = self._cache[idx]
            if now_ts - cached_ts < self._cache_ttl:
                return cached_summary

        spot, vix = self.get_spot_and_vix(idx)
        if spot <= 0:
            return OptionChainSummary(
                symbol=idx, spot_price=0.0, atm_strike=0, expiry_date="",
                days_to_expiry=0.0, india_vix=vix, total_ce_oi=0, total_pe_oi=0,
                pcr_oi=1.0, pcr_chg_oi=1.0, max_pain_strike=0,
                resistance_strikes=[], support_strikes=[], oi_sentiment="NEUTRAL",
                data_source="UNAVAILABLE", chain_df=pd.DataFrame(),
                timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )
        spec = ALL_FNO_SPECS[idx]
        step = spec["step"]
        atm_raw = round(spot / step) * step
        atm = int(atm_raw) if step >= 1 and float(step).is_integer() else round(atm_raw, 2)

        # 1. Try Angel One Live Exchange Option Chain first (works for NFO, BFO, and MCX!)
        ao_chain = self._fetch_angelone_live_chain(idx, spec, spot, vix, atm, num_strikes)
        if ao_chain is not None:
            self._cache[idx] = (now_ts, ao_chain)
            return ao_chain

        # 2. Try live NSE API (only for NSE indices)
        live_result = self._fetch_nse_live_chain(idx, spec, spot, vix, num_strikes)
        if live_result is not None:
            self._cache[idx] = (now_ts, live_result)
            return live_result

        # 3. Fallback: Synthetic Option Chain anchored to LIVE spot & LIVE India VIX
        synthetic = self._build_synthetic_chain(idx, spec, spot, vix, atm, num_strikes)
        self._cache[idx] = (now_ts, synthetic)
        return synthetic

    def _fetch_angelone_live_chain(
        self, idx: str, spec: dict, spot: float, vix: float, atm: int, num_strikes: int
    ) -> Optional[OptionChainSummary]:
        """
        Build Option Chain from real Angel One exchange quotes (`getMarketData FULL` + WebSocket ticks)
        across NFO, BFO, and MCX. Uses Black-Scholes only for analytical Delta/Theta (or unquoted tail strikes).
        """
        try:
            from core.broker_angelone import get_angelone_broker

            broker = get_angelone_broker()
            if not broker.ensure_logged_in():
                return None

            step = spec["step"]
            expiry_str, dte = self._next_weekly_expiry(idx)
            avail_strikes = broker.get_option_strikes(idx, expiry_str)
            if avail_strikes:
                nearest_idx = min(range(len(avail_strikes)), key=lambda k: abs(avail_strikes[k] - spot))
                atm = int(round(avail_strikes[nearest_idx])) if float(avail_strikes[nearest_idx]).is_integer() else avail_strikes[nearest_idx]
                lo = max(0, nearest_idx - num_strikes)
                hi = min(len(avail_strikes), nearest_idx + num_strikes + 1)
                strikes = avail_strikes[lo:hi]
            else:
                strikes = [
                    int(round(atm + i * step)) if step >= 1 and float(step).is_integer() else round(atm + i * step, 2)
                    for i in range(-num_strikes, num_strikes + 1)
                ]
            strikes = [s for s in strikes if s > 0]
            if not strikes:
                return None

            snap = broker.get_option_chain_snapshot(idx, expiry_str, strikes)
            if not snap:
                return None

            # Verify we have real non-zero quotes near ATM
            live_count = sum(1 for v in snap.values() if float(v.get("ltp") or 0) > 0)
            if live_count < 2:
                return None

            base_iv = spec.get("base_iv", max(vix, 10.0)) / 100.0
            tick = get_exchange_tick_size(idx)
            rows = []

            for strike in strikes:
                dist_steps = (strike - spot) / step
                ce_iv = base_iv + 0.004 * abs(dist_steps)
                pe_iv = base_iv + 0.005 * abs(dist_steps) + (0.01 if dist_steps < 0 else 0.0)
                ce_g = calculate_option_greeks(spot, strike, dte, ce_iv, option_type="CE")
                pe_g = calculate_option_greeks(spot, strike, dte, pe_iv, option_type="PE")

                ce_live = snap.get((int(round(strike)), "CE"), {})
                pe_live = snap.get((int(round(strike)), "PE"), {})

                ce_ltp_raw = float(ce_live.get("ltp") or 0.0)
                pe_ltp_raw = float(pe_live.get("ltp") or 0.0)
                ce_has_live = ce_ltp_raw > 0
                pe_has_live = pe_ltp_raw > 0
                ce_ltp = round_to_tick(ce_ltp_raw, tick) if ce_has_live else round_to_tick(ce_g["price"], tick)
                pe_ltp = round_to_tick(pe_ltp_raw, tick) if pe_has_live else round_to_tick(pe_g["price"], tick)

                ce_oi = int(ce_live.get("oi") or 0)
                pe_oi = int(pe_live.get("oi") or 0)
                ce_vol = int(ce_live.get("volume") or 0)
                pe_vol = int(pe_live.get("volume") or 0)
                ce_chg = int(round(float(ce_live.get("net_change") or 0.0)))
                pe_chg = int(round(float(pe_live.get("net_change") or 0.0)))

                rows.append({
                    "CE_OI": ce_oi,
                    "CE_Chg_OI": ce_chg,
                    "CE_Vol": ce_vol,
                    "CE_IV": round(ce_iv * 100, 2),
                    "CE_Delta": ce_g["delta"],
                    "CE_Theta": ce_g["theta"],
                    "CE_LTP": ce_ltp,
                    "CE_Live": ce_has_live,
                    "Strike": strike,
                    "PE_Live": pe_has_live,
                    "PE_LTP": pe_ltp,
                    "PE_Theta": pe_g["theta"],
                    "PE_Delta": pe_g["delta"],
                    "PE_IV": round(pe_iv * 100, 2),
                    "PE_Vol": pe_vol,
                    "PE_Chg_OI": pe_chg,
                    "PE_OI": pe_oi,
                })

            df_chain = pd.DataFrame(rows)
            return self._summarize_chain(
                idx, spot, atm, expiry_str, dte, vix, df_chain, "ANGELONE_LIVE"
            )
        except Exception as e:
            logger.debug(f"Angel One live option chain fallback for {idx}: {e}")
            return None

    def _fetch_nse_live_chain(
        self, idx: str, spec: dict, spot_fallback: float, vix: float, num_strikes: int
    ) -> Optional[OptionChainSummary]:
        """Attempt to fetch live option chain JSON from NSE India."""
        if idx == "SENSEX" or spec.get("is_commodity"):
            return None  # BSE Sensex & Commodities use live-spot Black-Scholes model
        try:
            self._session.get(self.NSE_BASE, timeout=4)
            resp = self._session.get(
                self.NSE_OC_URL.format(symbol=spec["nse_symbol"]), timeout=5
            )
            if resp.status_code != 200:
                return None

            payload = resp.json()
            records = payload.get("records", {})
            expiry_dates = records.get("expiryDates", [])
            data_rows = records.get("data", [])
            if not expiry_dates or not data_rows:
                return None

            nearest_expiry = expiry_dates[0]
            spot = float(records.get("underlyingValue", spot_fallback))
            step = spec["step"]
            atm = int(round(spot / step) * step)

            try:
                exp_dt = datetime.strptime(nearest_expiry, "%d-%b-%Y")
                dte = max((exp_dt - datetime.now()).total_seconds() / 86400.0, 0.3)
            except Exception:
                dte = 3.0

            rows = []
            for item in data_rows:
                if item.get("expiryDate") != nearest_expiry:
                    continue
                strike = int(item.get("strikePrice", 0))
                if abs(strike - atm) > num_strikes * step:
                    continue

                ce = item.get("CE", {})
                pe = item.get("PE", {})
                ce_iv = float(ce.get("impliedVolatility", vix)) or vix
                pe_iv = float(pe.get("impliedVolatility", vix)) or vix

                ce_greeks = calculate_option_greeks(spot, strike, dte, ce_iv / 100.0, option_type="CE")
                pe_greeks = calculate_option_greeks(spot, strike, dte, pe_iv / 100.0, option_type="PE")

                rows.append({
                    "CE_OI": int(ce.get("openInterest", 0)),
                    "CE_Chg_OI": int(ce.get("changeinOpenInterest", 0)),
                    "CE_Vol": int(ce.get("totalTradedVolume", 0)),
                    "CE_IV": round(ce_iv, 2),
                    "CE_Delta": ce_greeks["delta"],
                    "CE_Theta": ce_greeks["theta"],
                    "CE_LTP": float(ce.get("lastPrice", ce_greeks["price"])),
                    "Strike": strike,
                    "PE_LTP": float(pe.get("lastPrice", pe_greeks["price"])),
                    "PE_Theta": pe_greeks["theta"],
                    "PE_Delta": pe_greeks["delta"],
                    "PE_IV": round(pe_iv, 2),
                    "PE_Vol": int(pe.get("totalTradedVolume", 0)),
                    "PE_Chg_OI": int(pe.get("changeinOpenInterest", 0)),
                    "PE_OI": int(pe.get("openInterest", 0)),
                })

            if not rows:
                return None

            df_chain = pd.DataFrame(rows).sort_values("Strike").reset_index(drop=True)
            return self._summarize_chain(
                idx, spot, atm, nearest_expiry, dte, vix, df_chain, "NSE_LIVE"
            )
        except Exception as e:
            logger.debug(f"NSE live option chain unavailable ({e}); using live-spot model.")
            return None

    def _build_synthetic_chain(
        self, idx: str, spec: dict, spot: float, vix: float, atm: int, num_strikes: int
    ) -> OptionChainSummary:
        """
        Build a realistic option chain anchored to LIVE spot price & India VIX
        using Black-Scholes pricing + realistic OI distribution around ATM.
        """
        step = spec["step"]
        expiry_str, dte = self._next_weekly_expiry(idx)
        base_iv = spec.get("base_iv", max(vix, 10.0)) / 100.0

        strikes = [
            int(round(atm + i * step)) if step >= 1 and float(step).is_integer() else round(atm + i * step, 2)
            for i in range(-num_strikes, num_strikes + 1)
        ]
        strikes = [s for s in strikes if s > 0]
        rows = []

        # Deterministic seed based on ATM so UI doesn't jump wildly on refresh
        rng = np.random.default_rng(seed=max(int(atm * 10), 1))

        for strike in strikes:
            dist_steps = (strike - spot) / step
            # Volatility smile: slightly higher IV away from ATM
            ce_iv = base_iv + 0.004 * abs(dist_steps)
            pe_iv = base_iv + 0.005 * abs(dist_steps) + (0.01 if dist_steps < 0 else 0.0)

            ce_g = calculate_option_greeks(spot, strike, dte, ce_iv, option_type="CE")
            pe_g = calculate_option_greeks(spot, strike, dte, pe_iv, option_type="PE")

            # Realistic OI clustering: Call OI heavy at OTM resistance (+2..+6 steps), Put OI heavy at OTM support (-2..-6 steps)
            ce_oi_base = int(800000 * math.exp(-0.5 * ((dist_steps - 3.0) / 3.2) ** 2))
            pe_oi_base = int(850000 * math.exp(-0.5 * ((dist_steps + 3.0) / 3.2) ** 2))
            ce_oi = max(15000, ce_oi_base + int(rng.integers(-50000, 120000)))
            pe_oi = max(15000, pe_oi_base + int(rng.integers(-50000, 120000)))

            ce_chg = int(ce_oi * rng.uniform(-0.12, 0.25))
            pe_chg = int(pe_oi * rng.uniform(-0.12, 0.25))

            rows.append({
                "CE_OI": ce_oi,
                "CE_Chg_OI": ce_chg,
                "CE_Vol": int(ce_oi * rng.uniform(1.5, 4.5)),
                "CE_IV": round(ce_iv * 100, 2),
                "CE_Delta": ce_g["delta"],
                "CE_Theta": ce_g["theta"],
                "CE_LTP": ce_g["price"],
                "Strike": strike,
                "PE_LTP": pe_g["price"],
                "PE_Theta": pe_g["theta"],
                "PE_Delta": pe_g["delta"],
                "PE_IV": round(pe_iv * 100, 2),
                "PE_Vol": int(pe_oi * rng.uniform(1.5, 4.5)),
                "PE_Chg_OI": pe_chg,
                "PE_OI": pe_oi,
            })

        df_chain = pd.DataFrame(rows)
        return self._summarize_chain(
            idx, spot, atm, expiry_str, dte, vix, df_chain, "SYNTHETIC_LIVE_SPOT"
        )

    def _summarize_chain(
        self,
        idx: str,
        spot: float,
        atm: int,
        expiry_str: str,
        dte: float,
        vix: float,
        df_chain: pd.DataFrame,
        source: str,
    ) -> OptionChainSummary:
        total_ce_oi = int(df_chain["CE_OI"].sum())
        total_pe_oi = int(df_chain["PE_OI"].sum())
        pcr_oi = round(total_pe_oi / total_ce_oi, 2) if total_ce_oi > 0 else 1.0

        ce_chg_sum = int(df_chain["CE_Chg_OI"].sum())
        pe_chg_sum = int(df_chain["PE_Chg_OI"].sum())
        pcr_chg = round(pe_chg_sum / max(abs(ce_chg_sum), 1), 2) if ce_chg_sum != 0 else 1.0

        # Max Pain calculation
        max_pain_strike = self._calculate_max_pain(df_chain, atm)

        # Top 2 resistance (highest Call OI) & support (highest Put OI)
        res_strikes = (
            df_chain.sort_values("CE_OI", ascending=False)["Strike"].head(2).tolist()
        )
        sup_strikes = (
            df_chain.sort_values("PE_OI", ascending=False)["Strike"].head(2).tolist()
        )

        if pcr_oi >= 1.2:
            sentiment = "BULLISH"
        elif pcr_oi <= 0.75:
            sentiment = "BEARISH"
        else:
            sentiment = "NEUTRAL"

        return OptionChainSummary(
            symbol=idx,
            spot_price=spot,
            atm_strike=atm,
            expiry_date=expiry_str,
            days_to_expiry=dte,
            india_vix=vix,
            total_ce_oi=total_ce_oi,
            total_pe_oi=total_pe_oi,
            pcr_oi=pcr_oi,
            pcr_chg_oi=pcr_chg,
            max_pain_strike=max_pain_strike,
            resistance_strikes=res_strikes,
            support_strikes=sup_strikes,
            oi_sentiment=sentiment,
            data_source=source,
            chain_df=df_chain,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )

    @staticmethod
    def _calculate_max_pain(df_chain: pd.DataFrame, fallback_atm: int) -> int:
        """Find the strike where combined option buyer payout is minimized."""
        if df_chain.empty:
            return fallback_atm

        strikes = df_chain["Strike"].values
        ce_ois = df_chain["CE_OI"].values
        pe_ois = df_chain["PE_OI"].values

        min_pain = float("inf")
        best_strike = fallback_atm

        for test_expiry in strikes:
            call_payout = np.sum(np.maximum(0, test_expiry - strikes) * ce_ois)
            put_payout = np.sum(np.maximum(0, strikes - test_expiry) * pe_ois)
            total_pain = call_payout + put_payout
            if total_pain < min_pain:
                min_pain = total_pain
                best_strike = int(test_expiry)

        return best_strike

    def recommend_option_trade(
        self,
        index_symbol: str,
        spot_direction: str,
        regime_name: str,
        confluence_score: int,
        grade: str,
        lots: int = 1,
        exit_profile: str = "BOTH",
        force_refresh: bool = False,
        intraday_capped: bool = False,
    ) -> Optional[OptionTradeSetup]:
        """
        Convert a Confluence Engine spot decision into a concrete F&O Option Trade Setup.
        - If Trend is BULLISH -> Buy ATM Call (CE)
        - If Trend is BEARISH -> Buy ATM Put (PE)
        - If RANGING & neutral -> Suggest Theta Decay (Sell OTM CE/PE)
        """
        idx = index_symbol.upper()
        spec = ALL_FNO_SPECS.get(idx, INDEX_SPECS["NIFTY"])
        oc = self.get_option_chain(idx, force_refresh=force_refresh)
        df_c = oc.chain_df
        if df_c.empty:
            return None

        atm = oc.atm_strike
        step = spec["step"]
        lot_size = get_exchange_lot_size(idx, oc.expiry_date)
        qty = lots * lot_size
        reasons = []

        if spot_direction == "LONG":
            if idx in INDEX_SPECS and oc.pcr_oi < 0.65:
                return None  # Heavy Call resistance wall conflicts with bullish entry
            opt_type = "CE"
            action = "BUY"
            # Use 1-strike ITM when <= 2 DTE for stronger Delta & lower Theta decay
            target_strike = (atm - step) if (idx in INDEX_SPECS and oc.days_to_expiry <= 2.0) else atm
            strategy = "Momentum Option Buying (Call)"
            reasons.append(f"Spot Confluence is BULLISH ({confluence_score}/15, Grade {grade})")
            reasons.append(f"PCR is {oc.pcr_oi} ({oc.oi_sentiment}) | Max Pain: {oc.max_pain_strike}")
        elif spot_direction == "SHORT":
            if idx in INDEX_SPECS and oc.pcr_oi > 1.45:
                return None  # Heavy Put support wall conflicts with bearish entry
            opt_type = "PE"
            action = "BUY"
            target_strike = (atm + step) if (idx in INDEX_SPECS and oc.days_to_expiry <= 2.0) else atm
            strategy = "Momentum Option Buying (Put)"
            reasons.append(f"Spot Confluence is BEARISH ({confluence_score}/15, Grade {grade})")
            reasons.append(f"PCR is {oc.pcr_oi} ({oc.oi_sentiment}) | Max Pain: {oc.max_pain_strike}")
        else:
            # Sideways/Ranging -> Theta decay setup if VIX > 11
            if "RANGING" in regime_name.upper() or "SIDEWAYS" in regime_name.upper():
                opt_type = "CE"
                action = "SELL"
                target_strike = atm + 2 * step
                strategy = "Rangebound Theta Decay (OTM Short Call)"
                reasons.append(f"Market Regime is {regime_name} — ideal for Theta decay")
                reasons.append(f"Resistance wall at {oc.resistance_strikes}")
            else:
                return None

        live_col = f"{opt_type}_Live"
        if oc.data_source == "ANGELONE_LIVE" and live_col in df_c.columns:
            live_df = df_c[(df_c[live_col] == True) & (df_c[f"{opt_type}_LTP"] >= 0.50)]
            if live_df.empty:
                return None  # Never buy/sell synthetic fallback strike on a live-feed chain
            nearest_idx = (live_df["Strike"] - target_strike).abs().idxmin()
            row = live_df.loc[nearest_idx]
            target_strike = int(row["Strike"]) if float(row["Strike"]).is_integer() else float(row["Strike"])
        else:
            row_match = df_c[df_c["Strike"] == target_strike]
            if row_match.empty:
                nearest_idx = (df_c["Strike"] - target_strike).abs().idxmin()
                row = df_c.loc[nearest_idx]
                target_strike = int(row["Strike"]) if float(row["Strike"]).is_integer() else float(row["Strike"])
            else:
                row = row_match.iloc[0]

        ltp = float(row[f"{opt_type}_LTP"])
        if ltp < 0.50:
            return None  # Skip near-zero illiquid premiums (e.g., 0.05)

        delta = float(row[f"{opt_type}_Delta"])
        theta = float(row[f"{opt_type}_Theta"])
        iv = float(row[f"{opt_type}_IV"])

        prof = str(exit_profile).upper()
        if prof == "INTRADAY":
            use_intraday = True
        elif prof == "SWING":
            use_intraday = False
        else:  # BOTH (Auto): Strong Trend or Grade A/A+ -> SWING; otherwise -> INTRADAY
            is_strong = "STRONG" in str(regime_name).upper() or str(grade).upper() in ("A+", "A")
            use_intraday = not is_strong

        profile_tag = "INTRADAY" if use_intraday else "SWING"
        strategy_labeled = f"{strategy} [{profile_tag}]"

        tick = get_exchange_tick_size(idx)
        ltp = round_to_tick(ltp, tick)

        if action == "BUY":
            if use_intraday:
                sl = round_to_tick(min(ltp * 0.85, ltp - tick), tick)   # -15% SL
                t1 = round_to_tick(ltp * 1.20, tick)                    # +20% T1 (1.33R)
                t2 = round_to_tick(ltp * 1.38, tick)                    # +38% T2 (2.53R)
            elif intraday_capped:
                # Same-day square-off session: tighter SWING stops/targets so moves don't stall below +35%
                sl = round_to_tick(min(ltp * 0.82, ltp - tick), tick)   # -18% SL
                t1 = round_to_tick(ltp * 1.25, tick)                    # +25% T1 (1.39R)
                t2 = round_to_tick(ltp * 1.50, tick)                    # +50% T2 (2.78R)
            else:
                sl = round_to_tick(min(ltp * 0.72, ltp - tick), tick)   # -28% SL
                t1 = round_to_tick(ltp * 1.35, tick)                    # +35% T1
                t2 = round_to_tick(ltp * 1.75, tick)                    # +75% T2
        else:
            sl = round_to_tick(ltp * 1.35, tick)                        # 35% SL for option seller
            t1 = round_to_tick(max(ltp * 0.65, tick), tick)
            t2 = round_to_tick(max(ltp * 0.35, tick), tick)

        contract_name = f"{idx} {target_strike} {opt_type}"

        return OptionTradeSetup(
            index_symbol=idx,
            contract_name=contract_name,
            option_type=opt_type,
            action=action,
            strike=target_strike,
            expiry_date=oc.expiry_date,
            lot_size=lot_size,
            lots=lots,
            quantity=qty,
            entry_premium=ltp,
            stop_loss_premium=sl,
            target_1_premium=t1,
            target_2_premium=t2,
            delta=delta,
            theta=theta,
            iv=iv,
            strategy_name=strategy_labeled,
            confluence_score=confluence_score,
            grade=grade,
            reasons=reasons,
            data_source=str(oc.data_source or ""),
        )
