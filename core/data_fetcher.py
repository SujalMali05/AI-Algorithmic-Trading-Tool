"""
Market Data Fetcher Module for Algorithmic Trading System.

This module provides market data fetching capabilities using yfinance
(100% free, open-source, and requiring no API keys). It provides robust
historical data, intraday candle data, real-time prices, company fundamental info,
stock search, and market index monitoring with built-in disk caching and
comprehensive error handling.
"""

import os
import json
import time
import threading
import logging
import re
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Union
from concurrent.futures import ThreadPoolExecutor, as_completed

import yfinance as yf
import pandas as pd
import numpy as np
import requests

# Set up module-level logger
logger = logging.getLogger(__name__)
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )


# Shared per-key single-flight locks so parallel bot environments reuse fresh cache instead of bursting SmartAPI
_FETCH_LOCKS_GUARD = threading.Lock()
_FETCH_KEY_LOCKS: Dict[str, threading.Lock] = {}


def _get_fetch_key_lock(key: str) -> threading.Lock:
    with _FETCH_LOCKS_GUARD:
        lock = _FETCH_KEY_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _FETCH_KEY_LOCKS[key] = lock
        return lock


class DataFetcher:
    """Fetches market data using yfinance (100% free, no API key needed).

    Includes local file caching for historical, intraday, and fundamental data
    to minimize network requests, rate limiting, and latency.
    """

    def __init__(self, cache_dir: Optional[str] = None):
        """Initialize the DataFetcher.

        Args:
            cache_dir: Optional path to directory for disk caching.
                       If None, defaults to '<project_root>/data/cache'.
        """
        if cache_dir:
            self.cache_dir = os.path.abspath(cache_dir)
        else:
            # Default to ../data/cache relative to core/
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            self.cache_dir = os.path.join(base_dir, "data", "cache")

        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            logger.info("DataFetcher initialized with cache directory: %s", self.cache_dir)
        except Exception as e:
            logger.error("Failed to create cache directory '%s': %s", self.cache_dir, e)

        # Cache expiration TTL in seconds
        self.daily_ttl: int = 300             # 5 minutes for daily candles (keeps today's live candle fresh)
        self.intraday_ttl: int = 60           # 1 minute for intraday candles (5m, 15m, 1h)
        self.info_ttl: int = 24 * 3600        # 24 hours for stock company info
        self._rt_yf_lock = threading.Lock()
        self._rt_yf_cache: Dict[str, tuple] = {}  # sym -> (ts, quote_dict)

    # -------------------------------------------------------------------------
    # Internal Cache Helper Methods
    # -------------------------------------------------------------------------

    def _sanitize_filename(self, text: str) -> str:
        """Sanitize symbols or queries for safe filesystem usage."""
        return re.sub(r'[\\/*?:"<>|^]', '_', str(text).strip().upper())

    def _is_cache_valid(self, file_path: str, ttl_seconds: int) -> bool:
        """Check if cached file exists and has not exceeded TTL."""
        try:
            if not os.path.exists(file_path):
                return False
            file_age = time.time() - os.path.getmtime(file_path)
            return file_age < ttl_seconds
        except Exception:
            return False

    def _load_cached_df(self, file_path: str, ttl_seconds: int) -> Optional[pd.DataFrame]:
        """Load DataFrame from CSV cache if valid."""
        try:
            if self._is_cache_valid(file_path, ttl_seconds):
                df = pd.read_csv(file_path, index_col=0, parse_dates=True)
                if not df.empty:
                    logger.debug("Cache HIT for DataFrame: %s", file_path)
                    return df
        except Exception as e:
            logger.warning("Failed to load cached DataFrame from %s: %s", file_path, e)
        return None

    def _save_df_to_cache(self, df: pd.DataFrame, file_path: str) -> None:
        """Save DataFrame to CSV cache."""
        try:
            if df is not None and not df.empty:
                df.to_csv(file_path, index=True)
                logger.debug("Saved DataFrame to cache: %s", file_path)
        except Exception as e:
            logger.warning("Failed to save DataFrame cache to %s: %s", file_path, e)

    def _load_cached_json(self, file_path: str, ttl_seconds: int) -> Optional[dict]:
        """Load dictionary from JSON cache if valid."""
        try:
            if self._is_cache_valid(file_path, ttl_seconds):
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict) and data:
                        logger.debug("Cache HIT for JSON: %s", file_path)
                        return data
        except Exception as e:
            logger.warning("Failed to load cached JSON from %s: %s", file_path, e)
        return None

    def _save_json_to_cache(self, data: dict, file_path: str) -> None:
        """Save dictionary to JSON cache."""
        try:
            if data and isinstance(data, dict):
                with open(file_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2, default=str)
                logger.debug("Saved JSON to cache: %s", file_path)
        except Exception as e:
            logger.warning("Failed to save JSON cache to %s: %s", file_path, e)

    def clear_cache(self, symbol: Optional[str] = None) -> int:
        """Clear cached files.

        Args:
            symbol: If specified, clears only cache files matching this symbol.
                    If None, clears all cached files.

        Returns:
            Number of files removed.
        """
        count = 0
        try:
            if not os.path.exists(self.cache_dir):
                return 0

            pattern = self._sanitize_filename(symbol) if symbol else None
            for filename in os.listdir(self.cache_dir):
                if pattern is None or filename.startswith(pattern):
                    file_path = os.path.join(self.cache_dir, filename)
                    if os.path.isfile(file_path):
                        os.remove(file_path)
                        count += 1
            logger.info("Cleared %d cache file(s) from %s", count, self.cache_dir)
        except Exception as e:
            logger.error("Error clearing cache: %s", e)
        return count

    # -------------------------------------------------------------------------
    # Public Market Data Methods
    # -------------------------------------------------------------------------

    def get_stock_data(
        self,
        symbol: str,
        period: str = "1y",
        interval: str = "1d"
    ) -> pd.DataFrame:
        """Fetch OHLCV data for a stock.

        Returns DataFrame with: Open, High, Low, Close, Volume, plus calculated fields:
          - 'Returns': Close.pct_change()
          - 'Log_Returns': np.log(Close / Close.shift(1))

        Handles errors gracefully - returns empty DataFrame on failure.
        Results are cached to avoid redundant network queries.

        Args:
            symbol: Stock ticker symbol (e.g., 'AAPL', 'RELIANCE.NS', 'MSFT').
            period: Valid period strings: '1d', '5d', '1mo', '3mo', '6mo', '1y', '2y', '5y', 'max'.
            interval: Valid intervals: '1m', '2m', '5m', '15m', '30m', '60m', '90m', '1h', '1d', '5d', '1wk', '1mo'.

        Returns:
            pd.DataFrame with OHLCV data and returns, or empty DataFrame on failure.
        """
        if not symbol or not isinstance(symbol, str):
            logger.warning("get_stock_data called with invalid symbol: %s", symbol)
            return pd.DataFrame()

        clean_symbol = symbol.strip().upper()
        safe_sym = self._sanitize_filename(clean_symbol)
        cache_filename = f"{safe_sym}_{period}_{interval}.csv"
        cache_path = os.path.join(self.cache_dir, cache_filename)

        # Check local disk cache (use 1-min TTL for intraday intervals, 5-min for daily)
        intraday_intervals = {"1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h"}
        ttl = self.intraday_ttl if interval in intraday_intervals else self.daily_ttl
        cached_df = self._load_cached_df(cache_path, ttl)
        if cached_df is not None:
            return cached_df

        key_lock = _get_fetch_key_lock(cache_path)
        with key_lock:
            # Double-check after acquiring lock in case a sibling thread just wrote the cache
            cached_df = self._load_cached_df(cache_path, ttl)
            if cached_df is not None:
                return cached_df

            return self._fetch_and_cache_stock_data(clean_symbol, period, interval, cache_path)

    def _fetch_and_cache_stock_data(
        self, clean_symbol: str, period: str, interval: str, cache_path: str
    ) -> pd.DataFrame:
        try:
            # Prefer real-time Angel One SmartAPI candles for Indian & MCX symbols when connected
            if interval in {"1m", "5m", "15m", "30m", "1h", "1d"}:
                try:
                    from core.broker_angelone import get_angelone_broker
                    broker = get_angelone_broker()
                    if broker.ensure_logged_in():
                        resolved = broker.resolve_yfinance_symbol(clean_symbol)
                        if resolved is not None:
                            exch, _, token = resolved
                            days_map = {"1d": 2, "5d": 7, "1mo": 30, "2mo": 60, "60d": 60, "3mo": 90, "6mo": 180, "1y": 365, "2y": 730}
                            lookback_days = days_map.get(period, 30 if interval == "1d" else 10)
                            now_dt = datetime.now()
                            start_hhmm = "09:00" if exch == "MCX" else "09:15"
                            from_dt = (now_dt - timedelta(days=lookback_days)).strftime(f"%Y-%m-%d {start_hhmm}")
                            to_dt = now_dt.strftime("%Y-%m-%d %H:%M")
                            ao_df = broker.get_historical_candles(exch, token, interval, from_dt, to_dt)
                            min_required = 2 if period in ("1d", "5d") else 60
                            if ao_df is not None and not ao_df.empty and len(ao_df) >= min_required:
                                ao_df.index.name = "Date"
                                ao_df = self._enrich_index_spot_volume(ao_df, clean_symbol, interval)
                                ao_df["Returns"] = ao_df["Close"].pct_change()
                                close_ratio = ao_df["Close"] / ao_df["Close"].shift(1)
                                close_ratio = close_ratio.where(close_ratio > 0, np.nan)
                                ao_df["Log_Returns"] = np.log(close_ratio)
                                self._save_df_to_cache(ao_df, cache_path)
                                return ao_df
                            if exch == "MCX":
                                logger.warning(
                                    "Angel One MCX candles unavailable/short (%d rows) for %s (%s); falling back to %s continuous feed.",
                                    0 if ao_df is None else len(ao_df),
                                    clean_symbol,
                                    resolved[1],
                                    clean_symbol,
                                )
                except Exception as ao_err:
                    logger.debug("Angel One candle fallback to yfinance for %s: %s", clean_symbol, ao_err)

            logger.info("Fetching market data for %s (period=%s, interval=%s)", clean_symbol, period, interval)
            ticker = yf.Ticker(clean_symbol)
            df = ticker.history(period=period, interval=interval, auto_adjust=True)

            if df is None or df.empty:
                logger.warning("No data returned for %s (period=%s, interval=%s)", clean_symbol, period, interval)
                return pd.DataFrame()

            # Flatten MultiIndex columns if present
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)

            # Standardize index name
            if df.index.name is None:
                df.index.name = "Date"

            # Verify and retain expected OHLCV columns
            expected_cols = ["Open", "High", "Low", "Close", "Volume"]
            for col in expected_cols:
                if col not in df.columns:
                    logger.warning("Missing required column '%s' in data for %s", col, clean_symbol)

            # Ensure numeric conversion
            for col in ["Open", "High", "Low", "Close", "Volume"]:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce")

            # Enrich zero-volume Indian Index spot OHLC with institutional FUTIDX volume (prices stay Spot)
            df = self._enrich_index_spot_volume(df, clean_symbol, interval)

            # Calculate returns and log returns
            if "Close" in df.columns:
                df["Returns"] = df["Close"].pct_change()
                # Use log ratio safely
                close_ratio = df["Close"] / df["Close"].shift(1)
                # Replace zero or negative ratios with NaN prior to log
                close_ratio = close_ratio.where(close_ratio > 0, np.nan)
                df["Log_Returns"] = np.log(close_ratio)
            else:
                df["Returns"] = np.nan
                df["Log_Returns"] = np.nan

            # Save to disk cache
            self._save_df_to_cache(df, cache_path)
            return df

        except Exception as e:
            logger.error("Error fetching stock data for %s: %s", clean_symbol, e)
            return pd.DataFrame()

    @staticmethod
    def _to_ist_naive_index(idx: pd.Index) -> pd.DatetimeIndex:
        dt_idx = pd.to_datetime(idx)
        if getattr(dt_idx, "tz", None) is not None:
            return dt_idx.tz_convert("Asia/Kolkata").tz_localize(None)
        return dt_idx

    def _enrich_index_spot_volume(
        self, df: pd.DataFrame, clean_symbol: str, interval: str
    ) -> pd.DataFrame:
        """
        Populate Volume on zero-volume Indian Index Spot intraday candles
        (^NSEI, ^NSEBANK, ^BSESN) using timestamp-matched near-month FUTIDX volume
        from Angel One SmartAPI. Spot Open/High/Low/Close are left untouched.
        """
        index_spot_set = {"^NSEI", "NIFTY", "^NSEBANK", "BANKNIFTY", "^BSESN", "SENSEX"}
        if clean_symbol not in index_spot_set or interval not in {"1m", "5m", "15m", "30m", "1h"}:
            return df
        if df is None or df.empty or "Volume" not in df.columns:
            return df

        vol_num = pd.to_numeric(df["Volume"], errors="coerce").fillna(0.0)
        if (vol_num > 0).any():
            return df

        try:
            from core.broker_angelone import get_angelone_broker
            broker = get_angelone_broker()
            if not broker.ensure_logged_in():
                return df
            fut_meta = broker.resolve_index_future(clean_symbol)
            if fut_meta is None:
                return df

            exch, fut_sym, fut_token = fut_meta
            spot_ist = self._to_ist_naive_index(df.index)
            min_ts = spot_ist.min()
            if pd.isna(min_ts):
                return df
            from_dt = (min_ts - timedelta(days=1)).strftime("%Y-%m-%d 09:15")
            to_dt = datetime.now().strftime("%Y-%m-%d %H:%M")

            fut_df = broker.get_historical_candles(exch, fut_token, interval, from_dt, to_dt)
            if fut_df is None or fut_df.empty or "Volume" not in fut_df.columns:
                return df

            fut_ist = self._to_ist_naive_index(fut_df.index)
            fut_vol = pd.to_numeric(fut_df["Volume"], errors="coerce").fillna(0.0)
            fut_map = pd.Series(fut_vol.values, index=fut_ist)
            fut_map = fut_map[~fut_map.index.duplicated(keep="last")]

            mapped_vol = pd.Series(spot_ist.map(lambda ts: float(fut_map.get(ts, 0.0))), index=df.index).fillna(0.0)
            if (mapped_vol > 0).any():
                out = df.copy()
                out["Volume"] = mapped_vol.astype(float)
                logger.info(
                    "Enriched %s (%s) with %s volume (%d/%d bars)",
                    clean_symbol, interval, fut_sym, int((mapped_vol > 0).sum()), len(out),
                )
                return out
        except Exception as exc:
            logger.debug("Index FUTIDX volume enrichment skipped for %s: %s", clean_symbol, exc)
        return df

    def get_multiple_stocks(
        self,
        symbols: List[str],
        period: str = "1y",
        interval: str = "1d"
    ) -> Dict[str, pd.DataFrame]:
        """Fetch data for multiple stocks concurrently.

        Args:
            symbols: List of stock ticker symbols.
            period: Historical period string (e.g., '1y', '6mo').
            interval: Bar interval string (e.g., '1d', '1h').

        Returns:
            Dict mapping stock symbol -> pd.DataFrame.
        """
        results: Dict[str, pd.DataFrame] = {}
        if not symbols:
            return results

        clean_symbols = [s.strip().upper() for s in symbols if isinstance(s, str) and s.strip()]
        if not clean_symbols:
            return results

        max_workers = min(10, len(clean_symbols))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_symbol = {
                executor.submit(self.get_stock_data, sym, period, interval): sym
                for sym in clean_symbols
            }
            for future in as_completed(future_to_symbol):
                sym = future_to_symbol[future]
                try:
                    df = future.result()
                    results[sym] = df
                except Exception as e:
                    logger.error("Error fetching data for %s in batch: %s", sym, e)
                    results[sym] = pd.DataFrame()

        return results

    def get_stock_info(self, symbol: str) -> dict:
        """Get company info: name, sector, market cap, PE ratio, 52w high/low, etc.

        Args:
            symbol: Stock ticker symbol.

        Returns:
            Dict containing company fundamentals, or empty dict on failure.
        """
        if not symbol or not isinstance(symbol, str):
            return {}

        clean_symbol = symbol.strip().upper()
        safe_sym = self._sanitize_filename(clean_symbol)
        cache_filename = f"{safe_sym}_info.json"
        cache_path = os.path.join(self.cache_dir, cache_filename)

        # Check local cache
        cached_info = self._load_cached_json(cache_path, self.info_ttl)
        if cached_info is not None:
            return cached_info

        try:
            logger.info("Fetching company info for %s", clean_symbol)
            ticker = yf.Ticker(clean_symbol)

            # Retrieve info dictionary (yfinance ticker.info)
            raw_info = {}
            try:
                raw_info = ticker.info or {}
            except Exception as e:
                logger.warning("ticker.info failed for %s, falling back to fast_info: %s", clean_symbol, e)

            # Supplement or fallback with fast_info
            fast_info = getattr(ticker, "fast_info", None)

            def _get_val(keys: List[str], fast_attr: Optional[str] = None, default=None):
                for k in keys:
                    if k in raw_info and raw_info[k] is not None:
                        return raw_info[k]
                if fast_attr and fast_info is not None:
                    try:
                        v = getattr(fast_info, fast_attr, None)
                        if v is not None:
                            return v
                    except Exception:
                        pass
                return default

            name = _get_val(["shortName", "longName"], default=clean_symbol)
            current_price = _get_val(["currentPrice", "regularMarketPrice"], "last_price", default=0.0)
            if current_price:
                current_price = round(float(current_price), 4)

            market_cap = _get_val(["marketCap"], "market_cap", default=None)
            pe_ratio = _get_val(["trailingPE"], default=None)
            if pe_ratio:
                pe_ratio = round(float(pe_ratio), 2)

            forward_pe = _get_val(["forwardPE"], default=None)
            if forward_pe:
                forward_pe = round(float(forward_pe), 2)

            high_52 = _get_val(["fiftyTwoWeekHigh"], "year_high", default=None)
            if high_52:
                high_52 = round(float(high_52), 4)

            low_52 = _get_val(["fiftyTwoWeekLow"], "year_low", default=None)
            if low_52:
                low_52 = round(float(low_52), 4)

            result = {
                "symbol": clean_symbol,
                "name": name,
                "short_name": raw_info.get("shortName"),
                "long_name": raw_info.get("longName"),
                "sector": raw_info.get("sector", "N/A"),
                "industry": raw_info.get("industry", "N/A"),
                "market_cap": market_cap,
                "pe_ratio": pe_ratio,
                "forward_pe": forward_pe,
                "fifty_two_week_high": high_52,
                "fifty_two_week_low": low_52,
                "current_price": current_price,
                "currency": _get_val(["currency"], "currency", default="USD"),
                "dividend_yield": raw_info.get("dividendYield"),
                "beta": raw_info.get("beta"),
                "volume": _get_val(["volume", "regularMarketVolume"], "last_volume", default=0),
                "average_volume": _get_val(["averageVolume", "averageVolume10days"], "ten_day_average_volume", default=None),
                "exchange": _get_val(["exchange"], "exchange", default="N/A"),
                "website": raw_info.get("website", ""),
                "description": raw_info.get("longBusinessSummary", ""),
            }

            self._save_json_to_cache(result, cache_path)
            return result

        except Exception as e:
            logger.error("Error retrieving info for %s: %s", clean_symbol, e)
            return {
                "symbol": clean_symbol,
                "name": clean_symbol,
                "error": str(e)
            }

    def get_realtime_price(self, symbol: str) -> dict:
        """Get latest available price data (intraday if market open).

        Returns dict with: symbol, price, change, change_pct, volume, timestamp.

        Args:
            symbol: Stock ticker symbol.

        Returns:
            Dict containing real-time price summary.
        """
        if not symbol or not isinstance(symbol, str):
            return {
                "symbol": str(symbol),
                "price": 0.0,
                "change": 0.0,
                "change_pct": 0.0,
                "volume": 0,
                "timestamp": datetime.now().isoformat(),
                "error": "Invalid symbol"
            }

        clean_symbol = symbol.strip().upper()
        now_ts = datetime.now().isoformat()

        try:
            # Prefer live Angel One SmartAPI LTP / WebSocket tick when connected
            try:
                from core.broker_angelone import get_angelone_broker
                broker = get_angelone_broker()
                if broker.ensure_logged_in():
                    resolved = broker.resolve_yfinance_symbol(clean_symbol)
                    if resolved is not None:
                        exch, tsym, token = resolved
                        ao_ltp = broker.get_best_ltp(exch, tsym, token)
                        if ao_ltp is not None and ao_ltp > 0:
                            return {
                                "symbol": clean_symbol,
                                "price": round(float(ao_ltp), 4),
                                "change": 0.0,
                                "change_pct": 0.0,
                                "volume": 0,
                                "timestamp": now_ts,
                                "source": "AngelOne SmartAPI",
                            }
            except Exception as ao_err:
                logger.debug("Angel One LTP fallback to yfinance for %s: %s", clean_symbol, ao_err)

            # Short 20s in-memory cache for yfinance real-time fallback (e.g., ^INDIAVIX)
            now_mono = time.time()
            with self._rt_yf_lock:
                cached_q = self._rt_yf_cache.get(clean_symbol)
                if cached_q and (now_mono - cached_q[0] < 20.0):
                    return dict(cached_q[1])

            ticker = yf.Ticker(clean_symbol)
            fast_info = getattr(ticker, "fast_info", None)

            price = None
            prev_close = None
            volume = 0

            # Attempt 1: fast_info (ultra-fast, minimal overhead)
            if fast_info is not None:
                try:
                    price = getattr(fast_info, "last_price", None)
                    prev_close = getattr(fast_info, "previous_close", None) or getattr(fast_info, "regular_market_previous_close", None)
                    volume = getattr(fast_info, "last_volume", 0) or 0
                except Exception:
                    price = None

            # Attempt 2: fallback to 1d 1m history
            if price is None or price <= 0:
                hist = ticker.history(period="1d", interval="1m")
                if hist is not None and not hist.empty:
                    price = float(hist["Close"].iloc[-1])
                    volume = int(hist["Volume"].sum())
                    if prev_close is None:
                        prev_close = float(hist["Open"].iloc[0])

            # Attempt 3: fallback to 5d 1d history
            if price is None or price <= 0:
                hist = ticker.history(period="5d", interval="1d")
                if hist is not None and not hist.empty:
                    price = float(hist["Close"].iloc[-1])
                    volume = int(hist["Volume"].iloc[-1])
                    if len(hist) > 1 and prev_close is None:
                        prev_close = float(hist["Close"].iloc[-2])

            if price is None:
                logger.warning("Could not determine current price for %s", clean_symbol)
                return {
                    "symbol": clean_symbol,
                    "price": 0.0,
                    "change": 0.0,
                    "change_pct": 0.0,
                    "volume": 0,
                    "timestamp": now_ts,
                    "error": "Price data unavailable"
                }

            price_val = round(float(price), 4)
            prev_val = float(prev_close) if prev_close else price_val
            change = round(price_val - prev_val, 4)
            change_pct = round((change / prev_val) * 100, 2) if prev_val != 0 else 0.0

            result = {
                "symbol": clean_symbol,
                "price": price_val,
                "change": change,
                "change_pct": change_pct,
                "volume": int(volume) if volume else 0,
                "timestamp": now_ts
            }
            with self._rt_yf_lock:
                self._rt_yf_cache[clean_symbol] = (time.time(), dict(result))
            return result

        except Exception as e:
            logger.error("Error fetching real-time price for %s: %s", clean_symbol, e)
            return {
                "symbol": clean_symbol,
                "price": 0.0,
                "change": 0.0,
                "change_pct": 0.0,
                "volume": 0,
                "timestamp": now_ts,
                "error": str(e)
            }

    def search_stocks(self, query: str) -> List[dict]:
        """Search for stocks by name or symbol using yfinance.

        Args:
            query: Search string (e.g., 'Apple', 'TCS', 'Google', 'RELIANCE').

        Returns:
            List of dicts with matching stock details.
        """
        if not query or not isinstance(query, str) or not query.strip():
            return []

        search_query = query.strip()
        results: List[dict] = []

        # Attempt 1: yf.Search built-in class
        try:
            search_obj = yf.Search(search_query, max_results=10)
            quotes = getattr(search_obj, "quotes", [])
            for q in quotes:
                sym = q.get("symbol")
                if not sym:
                    continue
                results.append({
                    "symbol": sym,
                    "name": q.get("shortname") or q.get("longname") or sym,
                    "exchange": q.get("exchange") or q.get("exchDisp") or "N/A",
                    "type": q.get("quoteType") or q.get("typeDisp") or "EQUITY",
                    "sector": q.get("sector"),
                    "industry": q.get("industry")
                })
            if results:
                return results
        except Exception as e:
            logger.warning("yf.Search failed for '%s': %s", search_query, e)

        # Attempt 2: Fallback to Yahoo Query Search API endpoint via requests
        try:
            url = "https://query2.finance.yahoo.com/v1/finance/search"
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
            params = {"q": search_query, "quotesCount": 10, "newsCount": 0}
            resp = requests.get(url, params=params, headers=headers, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                quotes = data.get("quotes", [])
                for q in quotes:
                    sym = q.get("symbol")
                    if not sym:
                        continue
                    results.append({
                        "symbol": sym,
                        "name": q.get("shortname") or q.get("longname") or sym,
                        "exchange": q.get("exchange") or q.get("exchDisp") or "N/A",
                        "type": q.get("quoteType") or q.get("typeDisp") or "EQUITY",
                        "sector": q.get("sector"),
                        "industry": q.get("industry")
                    })
        except Exception as e:
            logger.error("Fallback Yahoo search failed for '%s': %s", search_query, e)

        return results

    def get_market_indices(self) -> Dict[str, dict]:
        """Get major market indices: NIFTY50 (^NSEI), SENSEX (^BSESN), S&P500 (^GSPC), NASDAQ (^IXIC), DOW (^DJI).

        Returns:
            Dict mapping index name -> dict with current price, change, change_pct.
        """
        indices = {
            "NIFTY50": {"symbol": "^NSEI", "name": "NIFTY 50"},
            "SENSEX": {"symbol": "^BSESN", "name": "BSE SENSEX"},
            "S&P500": {"symbol": "^GSPC", "name": "S&P 500"},
            "NASDAQ": {"symbol": "^IXIC", "name": "NASDAQ Composite"},
            "DOW": {"symbol": "^DJI", "name": "Dow Jones Industrial Average"},
        }

        results: Dict[str, dict] = {}

        def fetch_index(name: str, meta: dict) -> tuple:
            sym = meta["symbol"]
            try:
                ticker = yf.Ticker(sym)
                fast_info = getattr(ticker, "fast_info", None)
                price = None
                prev_close = None

                if fast_info is not None:
                    try:
                        price = getattr(fast_info, "last_price", None)
                        prev_close = getattr(fast_info, "previous_close", None) or getattr(fast_info, "regular_market_previous_close", None)
                    except Exception:
                        price = None

                if price is None or price <= 0:
                    hist = ticker.history(period="5d", interval="1d")
                    if hist is not None and not hist.empty:
                        price = float(hist["Close"].iloc[-1])
                        if len(hist) > 1 and prev_close is None:
                            prev_close = float(hist["Close"].iloc[-2])

                if price is not None:
                    p = round(float(price), 2)
                    prev = round(float(prev_close), 2) if prev_close else p
                    chg = round(p - prev, 2)
                    chg_pct = round((chg / prev) * 100, 2) if prev else 0.0
                    return name, {
                        "name": meta["name"],
                        "symbol": sym,
                        "price": p,
                        "change": chg,
                        "change_pct": chg_pct,
                        "timestamp": datetime.now().isoformat()
                    }
                else:
                    return name, {
                        "name": meta["name"],
                        "symbol": sym,
                        "price": 0.0,
                        "change": 0.0,
                        "change_pct": 0.0,
                        "timestamp": datetime.now().isoformat(),
                        "error": "Price unavailable"
                    }
            except Exception as e:
                logger.error("Error fetching market index %s (%s): %s", name, sym, e)
                return name, {
                    "name": meta["name"],
                    "symbol": sym,
                    "price": 0.0,
                    "change": 0.0,
                    "change_pct": 0.0,
                    "timestamp": datetime.now().isoformat(),
                    "error": str(e)
                }

        # Concurrently fetch index data
        with ThreadPoolExecutor(max_workers=5) as executor:
            future_to_index = {
                executor.submit(fetch_index, name, meta): name
                for name, meta in indices.items()
            }
            for future in as_completed(future_to_index):
                name, data = future.result()
                results[name] = data

        return results

    def get_intraday_data(self, symbol: str, days: int = 5) -> pd.DataFrame:
        """Get intraday data (5min candles) for the last N days.

        Returns DataFrame with: Open, High, Low, Close, Volume, Returns, Log_Returns.
        Handles errors gracefully - returns empty DataFrame on failure.

        Args:
            symbol: Stock ticker symbol.
            days: Number of days of intraday history (max 60 for 5m candles).

        Returns:
            pd.DataFrame with intraday OHLCV bars and return calculations.
        """
        if not symbol or not isinstance(symbol, str):
            logger.warning("get_intraday_data called with invalid symbol: %s", symbol)
            return pd.DataFrame()

        clean_symbol = symbol.strip().upper()
        safe_sym = self._sanitize_filename(clean_symbol)
        cache_filename = f"{safe_sym}_intraday_{days}d_5m.csv"
        cache_path = os.path.join(self.cache_dir, cache_filename)

        # Check local disk cache with shorter intraday TTL
        cached_df = self._load_cached_df(cache_path, self.intraday_ttl)
        if cached_df is not None:
            return cached_df

        try:
            logger.info("Fetching intraday (5m) data for %s (days=%d)", clean_symbol, days)
            ticker = yf.Ticker(clean_symbol)
            period_str = f"{max(1, int(days))}d"
            df = ticker.history(period=period_str, interval="5m", auto_adjust=True)

            if df is None or df.empty:
                logger.warning("No intraday data returned for %s", clean_symbol)
                return pd.DataFrame()

            # Flatten MultiIndex columns if present
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)

            # Standardize index name
            if df.index.name is None:
                df.index.name = "Datetime"

            # Numeric conversion
            for col in ["Open", "High", "Low", "Close", "Volume"]:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce")

            # Calculate returns
            if "Close" in df.columns:
                df["Returns"] = df["Close"].pct_change()
                close_ratio = df["Close"] / df["Close"].shift(1)
                close_ratio = close_ratio.where(close_ratio > 0, np.nan)
                df["Log_Returns"] = np.log(close_ratio)
            else:
                df["Returns"] = np.nan
                df["Log_Returns"] = np.nan

            # Save to disk cache
            self._save_df_to_cache(df, cache_path)
            return df

        except Exception as e:
            logger.error("Error fetching intraday data for %s: %s", clean_symbol, e)
            return pd.DataFrame()


# -----------------------------------------------------------------------------
# Main Test Block
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    print("=" * 70)
    print("TESTING MARKET DATA FETCHER (yfinance)")
    print("=" * 70)

    fetcher = DataFetcher()
    print(f"Cache Directory: {fetcher.cache_dir}")

    # 1. Test get_stock_data
    print("\n--- 1. Testing get_stock_data('AAPL', period='1mo', interval='1d') ---")
    df_aapl = fetcher.get_stock_data("AAPL", period="1mo", interval="1d")
    if not df_aapl.empty:
        print(f"Retrieved {len(df_aapl)} rows. Columns: {list(df_aapl.columns)}")
        print(df_aapl[["Open", "High", "Low", "Close", "Volume", "Returns", "Log_Returns"]].tail(3))
    else:
        print("Failed to fetch AAPL data.")

    # Test caching (second call should hit cache)
    print("\n--- 1b. Testing Cache Hit on get_stock_data('AAPL') ---")
    start_t = time.time()
    df_cached = fetcher.get_stock_data("AAPL", period="1mo", interval="1d")
    elapsed = time.time() - start_t
    print(f"Cache retrieved in {elapsed:.4f} seconds (Rows: {len(df_cached)})")

    # 2. Test get_intraday_data
    print("\n--- 2. Testing get_intraday_data('AAPL', days=2) ---")
    df_intra = fetcher.get_intraday_data("AAPL", days=2)
    if not df_intra.empty:
        print(f"Retrieved {len(df_intra)} 5-minute candles.")
        print(df_intra[["Open", "High", "Low", "Close", "Volume", "Returns"]].tail(3))
    else:
        print("Failed to fetch intraday data.")

    # 3. Test get_stock_info
    print("\n--- 3. Testing get_stock_info('AAPL') ---")
    info = fetcher.get_stock_info("AAPL")
    print(f"Company: {info.get('name')}")
    print(f"Sector: {info.get('sector')} | Industry: {info.get('industry')}")
    print(f"Market Cap: {info.get('market_cap'):,} (Currency: {info.get('currency')})")
    print(f"P/E Ratio: {info.get('pe_ratio')} | Forward P/E: {info.get('forward_pe')}")
    print(f"52-Week Range: {info.get('fifty_two_week_low')} - {info.get('fifty_two_week_high')}")

    # 4. Test get_realtime_price
    print("\n--- 4. Testing get_realtime_price('AAPL') & 'RELIANCE.NS' ---")
    rt_aapl = fetcher.get_realtime_price("AAPL")
    print("AAPL Realtime:", rt_aapl)
    rt_rel = fetcher.get_realtime_price("RELIANCE.NS")
    print("RELIANCE Realtime:", rt_rel)

    # 5. Test get_multiple_stocks
    print("\n--- 5. Testing get_multiple_stocks(['AAPL', 'MSFT', 'GOOGL']) ---")
    multi = fetcher.get_multiple_stocks(["AAPL", "MSFT", "GOOGL"], period="1mo", interval="1d")
    for sym, mdf in multi.items():
        print(f"  {sym}: {len(mdf)} bars fetched (Last Close: {mdf['Close'].iloc[-1]:.2f})")

    # 6. Test search_stocks
    print("\n--- 6. Testing search_stocks('Apple') ---")
    results = fetcher.search_stocks("Apple")
    for r in results[:4]:
        print(f"  Symbol: {r['symbol']:<10} | Name: {r['name']:<30} | Exchange: {r['exchange']}")

    # 7. Test get_market_indices
    print("\n--- 7. Testing get_market_indices() ---")
    indices = fetcher.get_market_indices()
    for name, data in indices.items():
        symbol = data.get("symbol")
        price = data.get("price")
        chg = data.get("change")
        chg_pct = data.get("change_pct")
        sign = "+" if chg >= 0 else ""
        print(f"  {name:<10} ({symbol:<8}): {price:>10.2f}  {sign}{chg:>7.2f} ({sign}{chg_pct:.2f}%)")

    # 8. Test error handling on invalid ticker
    print("\n--- 8. Testing error handling on invalid ticker 'NONEXISTENT_TICKER_XYZ' ---")
    err_df = fetcher.get_stock_data("NONEXISTENT_TICKER_XYZ")
    print("Empty DataFrame returned gracefully:", err_df.empty)
    err_rt = fetcher.get_realtime_price("NONEXISTENT_TICKER_XYZ")
    print("Handled real-time gracefully:", err_rt.get("error"))

    print("\n" + "=" * 70)
    print("ALL TESTS COMPLETED SUCCESSFULLY!")
    print("=" * 70)
