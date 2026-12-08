"""
AlgoTrade AI - Index Constituent Breadth Engine
Deeply analyzes the weighted constituent stocks of BANKNIFTY, NIFTY, and SENSEX
to:
1. Confirm real institutional heavyweight participation (increase winning trades)
2. Reject low-breadth fakeouts where heavyweights disagree (reduce losing trades)
3. Power the live Index Constituent Heatmap UI
"""

import time
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Dict, List, Optional
import pandas as pd

from core.data_fetcher import DataFetcher
from core.indicators import TechnicalIndicators

logger = logging.getLogger(__name__)
_SHARED_BREADTH_LOCK = threading.Lock()
_SHARED_BREADTH_CACHE: Dict[str, tuple] = {}
_BREADTH_KEY_LOCKS: Dict[str, threading.Lock] = {}


def _get_breadth_key_lock(key: str) -> threading.Lock:
    with _SHARED_BREADTH_LOCK:
        lk = _BREADTH_KEY_LOCKS.get(key)
        if lk is None:
            lk = threading.Lock()
            _BREADTH_KEY_LOCKS[key] = lk
        return lk

# Approximate free-float constituent weights
INDEX_CONSTITUENTS: Dict[str, List[Dict]] = {
    "BANKNIFTY": [
        {"symbol": "HDFCBANK.NS", "name": "HDFC Bank", "weight": 28.0},
        {"symbol": "ICICIBANK.NS", "name": "ICICI Bank", "weight": 24.0},
        {"symbol": "SBIN.NS", "name": "SBI", "weight": 11.0},
        {"symbol": "KOTAKBANK.NS", "name": "Kotak Mahindra", "weight": 9.5},
        {"symbol": "AXISBANK.NS", "name": "Axis Bank", "weight": 9.5},
        {"symbol": "INDUSINDBK.NS", "name": "IndusInd Bank", "weight": 5.0},
        {"symbol": "BANKBARODA.NS", "name": "Bank of Baroda", "weight": 3.0},
        {"symbol": "PNB.NS", "name": "PNB", "weight": 2.5},
        {"symbol": "FEDERALBNK.NS", "name": "Federal Bank", "weight": 2.5},
        {"symbol": "AUBANK.NS", "name": "AU Small Finance", "weight": 2.0},
        {"symbol": "IDFCFIRSTB.NS", "name": "IDFC First Bank", "weight": 1.5},
        {"symbol": "CANBK.NS", "name": "Canara Bank", "weight": 1.5},
    ],
    "NIFTY": [
        {"symbol": "HDFCBANK.NS", "name": "HDFC Bank", "weight": 12.0},
        {"symbol": "RELIANCE.NS", "name": "Reliance Ind", "weight": 9.5},
        {"symbol": "ICICIBANK.NS", "name": "ICICI Bank", "weight": 8.5},
        {"symbol": "INFY.NS", "name": "Infosys", "weight": 6.0},
        {"symbol": "TCS.NS", "name": "TCS", "weight": 4.0},
        {"symbol": "BHARTIARTL.NS", "name": "Bharti Airtel", "weight": 4.0},
        {"symbol": "LT.NS", "name": "L&T", "weight": 4.0},
        {"symbol": "ITC.NS", "name": "ITC", "weight": 4.0},
        {"symbol": "SBIN.NS", "name": "SBI", "weight": 3.5},
        {"symbol": "AXISBANK.NS", "name": "Axis Bank", "weight": 3.5},
    ],
    "SENSEX": [
        {"symbol": "HDFCBANK.NS", "name": "HDFC Bank", "weight": 13.0},
        {"symbol": "RELIANCE.NS", "name": "Reliance Ind", "weight": 10.5},
        {"symbol": "ICICIBANK.NS", "name": "ICICI Bank", "weight": 9.5},
        {"symbol": "INFY.NS", "name": "Infosys", "weight": 7.0},
        {"symbol": "TCS.NS", "name": "TCS", "weight": 4.5},
        {"symbol": "BHARTIARTL.NS", "name": "Bharti Airtel", "weight": 4.5},
        {"symbol": "LT.NS", "name": "L&T", "weight": 4.5},
        {"symbol": "ITC.NS", "name": "ITC", "weight": 4.5},
        {"symbol": "SBIN.NS", "name": "SBI", "weight": 3.5},
        {"symbol": "AXISBANK.NS", "name": "Axis Bank", "weight": 3.5},
    ],
}


@dataclass
class ConstituentStatus:
    symbol: str
    name: str
    weight_pct: float
    price: float
    change_pct: float
    above_vwap: bool
    ema_bullish: bool
    rsi: float
    stock_score: float       # -1.0 to +1.0
    bias: str                # "BULLISH", "BEARISH", "NEUTRAL"


@dataclass
class IndexBreadthResult:
    index_symbol: str
    weighted_score: float          # -100.0 to +100.0
    bullish_weight_pct: float      # 0 to 100
    bearish_weight_pct: float      # 0 to 100
    advancers: int
    decliners: int
    breadth_signal: str            # "STRONG_BULLISH", "BULLISH", "NEUTRAL", "BEARISH", "STRONG_BEARISH"
    constituents: List[ConstituentStatus] = field(default_factory=list)
    timestamp: str = ""


class IndexBreadthEngine:
    """
    Analyzes constituent stocks of BANKNIFTY, NIFTY, and SENSEX in parallel
    to produce a weighted directional breadth score & live heatmap data.
    """

    def __init__(self, fetcher: Optional[DataFetcher] = None):
        self.fetcher = fetcher or DataFetcher()
        self._cache: Dict[str, tuple] = {}
        self._cache_ttl = 60  # seconds

    @staticmethod
    def is_supported(index_symbol: str) -> bool:
        return index_symbol.upper() in INDEX_CONSTITUENTS

    def _analyze_one(self, item: dict, interval: str) -> Optional[ConstituentStatus]:
        sym = item["symbol"]
        period = "5d" if interval == "5m" else ("1mo" if interval == "15m" else "3mo")
        try:
            df = self.fetcher.get_stock_data(sym, period=period, interval=interval)
            if df is None or df.empty or len(df) < 25:
                return None

            close = float(df["Close"].iloc[-1])
            prev_close = float(df["Close"].iloc[-2])
            # Prefer daily prev close if intraday to get true day % change
            if interval in ("5m", "15m"):
                df_d = self.fetcher.get_stock_data(sym, period="5d", interval="1d")
                if df_d is not None and len(df_d) >= 2:
                    prev_close = float(df_d["Close"].iloc[-2])

            chg_pct = ((close - prev_close) / prev_close * 100.0) if prev_close > 0 else 0.0

            ema8 = TechnicalIndicators.ema(df, 8).iloc[-1]
            ema21 = TechnicalIndicators.ema(df, 21).iloc[-1]
            rsi_val = float(TechnicalIndicators.rsi(df, 14).iloc[-1])
            vwap_series = TechnicalIndicators.vwap(df)
            vwap_val = float(vwap_series.iloc[-1]) if not vwap_series.empty else close

            above_vwap = bool(close >= vwap_val)
            ema_bullish = bool(ema8 >= ema21)

            score = 0.0
            score += 0.35 if above_vwap else -0.35
            score += 0.30 if ema_bullish else -0.30
            if rsi_val >= 55:
                score += 0.20
            elif rsi_val <= 45:
                score -= 0.20
            if chg_pct > 0.05:
                score += 0.15
            elif chg_pct < -0.05:
                score -= 0.15

            bias = "BULLISH" if score >= 0.25 else ("BEARISH" if score <= -0.25 else "NEUTRAL")

            return ConstituentStatus(
                symbol=sym,
                name=item["name"],
                weight_pct=round(item["weight"], 2),
                price=round(close, 2),
                change_pct=round(chg_pct, 2),
                above_vwap=above_vwap,
                ema_bullish=ema_bullish,
                rsi=round(rsi_val, 1),
                stock_score=round(score, 2),
                bias=bias,
            )
        except Exception as e:
            logger.debug(f"Breadth constituent error for {sym}: {e}")
            return None

    def analyze(self, index_symbol: str, interval: str = "15m", force_refresh: bool = False) -> Optional[IndexBreadthResult]:
        idx = index_symbol.upper()
        if idx not in INDEX_CONSTITUENTS:
            return None

        cache_key = f"{idx}_{interval}"
        now_ts = time.time()
        with _SHARED_BREADTH_LOCK:
            cached = _SHARED_BREADTH_CACHE.get(cache_key)
            if not force_refresh and cached and (now_ts - cached[0] < self._cache_ttl):
                self._cache[cache_key] = cached
                return cached[1]

        with _get_breadth_key_lock(cache_key):
            now_ts = time.time()
            with _SHARED_BREADTH_LOCK:
                cached = _SHARED_BREADTH_CACHE.get(cache_key)
                if not force_refresh and cached and (now_ts - cached[0] < self._cache_ttl):
                    self._cache[cache_key] = cached
                    return cached[1]

            items = INDEX_CONSTITUENTS[idx]
            results: List[ConstituentStatus] = []

            with ThreadPoolExecutor(max_workers=3) as pool:
                futures = [pool.submit(self._analyze_one, it, interval) for it in items]
                for f in futures:
                    r = f.result()
                    if r is not None:
                        results.append(r)

            if not results:
                return None

            total_w = sum(c.weight_pct for c in results) or 1.0
            weighted_score = sum(c.stock_score * c.weight_pct for c in results) / total_w * 100.0
            bull_w = sum(c.weight_pct for c in results if c.bias == "BULLISH") / total_w * 100.0
            bear_w = sum(c.weight_pct for c in results if c.bias == "BEARISH") / total_w * 100.0
            adv = sum(1 for c in results if c.change_pct > 0)
            dec = sum(1 for c in results if c.change_pct < 0)

            if weighted_score >= 45.0:
                sig = "STRONG_BULLISH"
            elif weighted_score >= 20.0:
                sig = "BULLISH"
            elif weighted_score <= -45.0:
                sig = "STRONG_BEARISH"
            elif weighted_score <= -20.0:
                sig = "BEARISH"
            else:
                sig = "NEUTRAL"

            # Sort by weight descending so heavyweights appear first
            results.sort(key=lambda c: c.weight_pct, reverse=True)

            out = IndexBreadthResult(
                index_symbol=idx,
                weighted_score=round(weighted_score, 1),
                bullish_weight_pct=round(bull_w, 1),
                bearish_weight_pct=round(bear_w, 1),
                advancers=adv,
                decliners=dec,
                breadth_signal=sig,
                constituents=results,
                timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
            )
            entry = (now_ts, out)
            with _SHARED_BREADTH_LOCK:
                _SHARED_BREADTH_CACHE[cache_key] = entry
            self._cache[cache_key] = entry
            return out
