"""
AlgoTrade AI - Technical Indicators Module
Provides comprehensive technical indicator calculations using pandas_ta with robust
manual NumPy/pandas fallbacks for reliability and zero-dependency execution.
"""

from typing import Optional, Union
import logging
import numpy as np
import pandas as pd

# Attempt to import pandas_ta
try:
    import pandas_ta as ta  # type: ignore
    HAS_PANDAS_TA = True
except ImportError:
    ta = None
    HAS_PANDAS_TA = False

# Attempt to import application settings for defaults
try:
    from config import settings
except ImportError:
    settings = None

logger = logging.getLogger(__name__)


class TechnicalIndicators:
    """Calculate all technical indicators needed by the trading system."""

    @staticmethod
    def _get_series(df: pd.DataFrame, col_name: str) -> pd.Series:
        """
        Retrieve a column from df in a case-insensitive manner.
        Supports 'Close', 'close', 'CLOSE', etc.
        """
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        if col_name in df.columns:
            return df[col_name]

        # Case-insensitive search
        col_lower = col_name.strip().lower()
        for c in df.columns:
            if str(c).strip().lower() == col_lower:
                return df[c]

        raise KeyError(
            f"Required column '{col_name}' not found in DataFrame. "
            f"Available columns: {list(df.columns)}"
        )

    @staticmethod
    def add_all_indicators(df: pd.DataFrame, config: dict = None) -> pd.DataFrame:
        """
        Add ALL indicators to the DataFrame in one call. Return the modified df.
        config dict can override default periods.
        """
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        # Create working copy to avoid modifying original dataframe
        res = df.copy()
        if res.empty:
            return res

        cfg = config or {}

        def get_val(key: str, default_val):
            # Check config case-insensitively
            for k, v in cfg.items():
                if k.lower() == key.lower():
                    return v
            # Check config.settings if available
            if settings is not None and hasattr(settings, key.upper()):
                return getattr(settings, key.upper())
            return default_val

        # Retrieve configuration periods
        ema_fast = int(get_val('EMA_FAST', 8))
        ema_medium = int(get_val('EMA_MEDIUM', 21))
        ema_slow = int(get_val('EMA_SLOW', 55))
        ema_anchor = int(get_val('EMA_ANCHOR', 200))
        sma_periods = get_val('SMA_PERIODS', [20, 50, 200])

        rsi_period = int(get_val('RSI_PERIOD', 14))
        macd_fast = int(get_val('MACD_FAST', 12))
        macd_slow = int(get_val('MACD_SLOW', 26))
        macd_signal = int(get_val('MACD_SIGNAL', 9))
        bb_period = int(get_val('BB_PERIOD', 20))
        bb_std = float(get_val('BB_STD', 2.0))
        atr_period = int(get_val('ATR_PERIOD', 14))
        adx_period = int(get_val('ADX_PERIOD', 14))
        st_period = int(get_val('SUPERTREND_PERIOD', 10))
        st_multiplier = float(get_val('SUPERTREND_MULTIPLIER', 3.0))
        stoch_k = int(get_val('STOCH_K', 14))
        stoch_d = int(get_val('STOCH_D', 3))
        stoch_smooth = int(get_val('STOCH_SMOOTH', 3))
        mfi_period = int(get_val('MFI_PERIOD', 14))
        vol_sma_period = int(get_val('VOLUME_SMA_PERIOD', 20))

        # 1. EMAs
        for p in [ema_fast, ema_medium, ema_slow, ema_anchor]:
            res[f"EMA_{p}"] = TechnicalIndicators.ema(res, period=p)

        # 2. SMAs
        if isinstance(sma_periods, (list, tuple)):
            for p in sma_periods:
                res[f"SMA_{p}"] = TechnicalIndicators.sma(res, period=int(p))

        # 3. RSI
        rsi_series = TechnicalIndicators.rsi(res, period=rsi_period)
        res['RSI'] = rsi_series
        res[f"RSI_{rsi_period}"] = rsi_series

        # 4. MACD
        macd_df = TechnicalIndicators.macd(
            res, fast=macd_fast, slow=macd_slow, signal=macd_signal
        )
        res['MACD'] = macd_df['MACD']
        res['Signal'] = macd_df['Signal']
        res['Histogram'] = macd_df['Histogram']
        res['MACD_Signal'] = macd_df['Signal']
        res['MACD_Hist'] = macd_df['Histogram']

        # 5. Bollinger Bands
        bb_df = TechnicalIndicators.bollinger_bands(res, period=bb_period, std=bb_std)
        res['BB_Upper'] = bb_df['BB_Upper']
        res['BB_Middle'] = bb_df['BB_Middle']
        res['BB_Lower'] = bb_df['BB_Lower']
        res['BB_Width'] = bb_df['BB_Width']

        # 6. ATR
        atr_series = TechnicalIndicators.atr(res, period=atr_period)
        res['ATR'] = atr_series
        res[f"ATR_{atr_period}"] = atr_series

        # 7. ADX
        adx_df = TechnicalIndicators.adx(res, period=adx_period)
        res['ADX'] = adx_df['ADX']
        res['DI_Plus'] = adx_df['DI_Plus']
        res['DI_Minus'] = adx_df['DI_Minus']

        # 8. SuperTrend
        st_df = TechnicalIndicators.supertrend(res, period=st_period, multiplier=st_multiplier)
        res['SuperTrend'] = st_df['SuperTrend']
        res['SuperTrend_Direction'] = st_df['SuperTrend_Direction']

        # 9. Stochastic Oscillator
        stoch_df = TechnicalIndicators.stochastic(
            res, k_period=stoch_k, d_period=stoch_d, smooth=stoch_smooth
        )
        res['Stoch_K'] = stoch_df['Stoch_K']
        res['Stoch_D'] = stoch_df['Stoch_D']

        # 10. OBV
        res['OBV'] = TechnicalIndicators.obv(res)

        # 11. MFI
        mfi_series = TechnicalIndicators.mfi(res, period=mfi_period)
        res['MFI'] = mfi_series
        res[f"MFI_{mfi_period}"] = mfi_series

        # 12. VWAP
        res['VWAP'] = TechnicalIndicators.vwap(res)

        # 13. Volume SMA
        vol_sma_series = TechnicalIndicators.volume_sma(res, period=vol_sma_period)
        res['Volume_SMA'] = vol_sma_series
        res[f"Volume_SMA_{vol_sma_period}"] = vol_sma_series

        # 14. Pivot Points
        pp_df = TechnicalIndicators.pivot_points(res)
        for col in ['PP', 'R1', 'R2', 'R3', 'S1', 'S2', 'S3']:
            res[col] = pp_df[col]

        # 15. Ichimoku Cloud
        ichimoku_df = TechnicalIndicators.ichimoku(res)
        for col in ['Tenkan', 'Kijun', 'Senkou_A', 'Senkou_B', 'Chikou']:
            res[col] = ichimoku_df[col]

        return res

    @staticmethod
    def ema(df: pd.DataFrame, period: int, column: str = 'Close') -> pd.Series:
        """Exponential Moving Average."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        close = TechnicalIndicators._get_series(df, column).astype(float)
        series_name = f"EMA_{period}"

        if len(close) == 0:
            return pd.Series(dtype=float, index=df.index, name=series_name)

        if HAS_PANDAS_TA:
            try:
                res = ta.ema(close=close, length=period)
                if res is not None and len(res) == len(df):
                    res = pd.Series(res, index=df.index, name=series_name)
                    return res
            except Exception as e:
                logger.debug("pandas_ta.ema failed, falling back to manual: %s", e)

        # Manual calculation
        res = close.ewm(span=period, adjust=False).mean()
        res.name = series_name
        return res

    @staticmethod
    def sma(df: pd.DataFrame, period: int, column: str = 'Close') -> pd.Series:
        """Simple Moving Average."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        close = TechnicalIndicators._get_series(df, column).astype(float)
        series_name = f"SMA_{period}"

        if len(close) == 0:
            return pd.Series(dtype=float, index=df.index, name=series_name)

        if HAS_PANDAS_TA:
            try:
                res = ta.sma(close=close, length=period)
                if res is not None and len(res) == len(df):
                    res = pd.Series(res, index=df.index, name=series_name)
                    return res
            except Exception as e:
                logger.debug("pandas_ta.sma failed, falling back to manual: %s", e)

        # Manual calculation
        res = close.rolling(window=period, min_periods=period).mean()
        res.name = series_name
        return res

    @staticmethod
    def rsi(df: pd.DataFrame, period: int = 14) -> pd.Series:
        """Relative Strength Index. Manual calculation for reliability."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        close = TechnicalIndicators._get_series(df, 'Close').astype(float)
        series_name = f"RSI_{period}"

        if len(close) == 0:
            return pd.Series(dtype=float, index=df.index, name=series_name)

        if len(close) < period:
            return pd.Series(np.nan, index=df.index, name=series_name)

        # Standard Wilder's RSI calculation
        delta = close.diff()
        gain = delta.clip(lower=0.0)
        loss = (-delta).clip(lower=0.0)

        # Wilder's exponential smoothing (alpha = 1 / period)
        avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()

        rs = avg_gain / avg_loss.replace(0, np.nan)
        rsi_series = 100.0 - (100.0 / (1.0 + rs))

        # Handle edge cases (zero loss -> 100, zero gain & loss -> 50)
        rsi_series = rsi_series.where(~((avg_loss == 0) & (avg_gain > 0)), 100.0)
        rsi_series = rsi_series.where(~((avg_loss == 0) & (avg_gain == 0)), 50.0)

        rsi_series.name = series_name
        return rsi_series

    @staticmethod
    def macd(df: pd.DataFrame, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
        """MACD: returns DataFrame with MACD, Signal, Histogram columns."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        close = TechnicalIndicators._get_series(df, 'Close').astype(float)
        out_cols = ['MACD', 'Signal', 'Histogram']

        if len(close) == 0:
            return pd.DataFrame(columns=out_cols, index=df.index, dtype=float)

        if HAS_PANDAS_TA:
            try:
                res = ta.macd(close=close, fast=fast, slow=slow, signal=signal)
                if res is not None and not res.empty:
                    macd_cols = [c for c in res.columns if str(c).startswith('MACD_')]
                    signal_cols = [c for c in res.columns if str(c).startswith('MACDs_')]
                    hist_cols = [c for c in res.columns if str(c).startswith('MACDh_')]

                    if macd_cols and signal_cols and hist_cols:
                        return pd.DataFrame({
                            'MACD': res[macd_cols[0]],
                            'Signal': res[signal_cols[0]],
                            'Histogram': res[hist_cols[0]]
                        }, index=df.index)
            except Exception as e:
                logger.debug("pandas_ta.macd failed, falling back to manual: %s", e)

        # Manual calculation
        ema_fast = close.ewm(span=fast, adjust=False).mean()
        ema_slow = close.ewm(span=slow, adjust=False).mean()
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=signal, adjust=False).mean()
        histogram = macd_line - signal_line

        return pd.DataFrame({
            'MACD': macd_line,
            'Signal': signal_line,
            'Histogram': histogram
        }, index=df.index)

    @staticmethod
    def bollinger_bands(df: pd.DataFrame, period: int = 20, std: float = 2.0) -> pd.DataFrame:
        """Bollinger Bands: returns DataFrame with BB_Upper, BB_Middle, BB_Lower, BB_Width columns."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        close = TechnicalIndicators._get_series(df, 'Close').astype(float)
        out_cols = ['BB_Upper', 'BB_Middle', 'BB_Lower', 'BB_Width']

        if len(close) == 0:
            return pd.DataFrame(columns=out_cols, index=df.index, dtype=float)

        if HAS_PANDAS_TA:
            try:
                res = ta.bbands(close=close, length=period, std=std)
                if res is not None and not res.empty:
                    bbu_cols = [c for c in res.columns if str(c).startswith('BBU_')]
                    bbm_cols = [c for c in res.columns if str(c).startswith('BBM_')]
                    bbl_cols = [c for c in res.columns if str(c).startswith('BBL_')]

                    if bbu_cols and bbm_cols and bbl_cols:
                        upper = res[bbu_cols[0]]
                        middle = res[bbm_cols[0]]
                        lower = res[bbl_cols[0]]
                        width = (upper - lower) / middle.replace(0, np.nan)
                        return pd.DataFrame({
                            'BB_Upper': upper,
                            'BB_Middle': middle,
                            'BB_Lower': lower,
                            'BB_Width': width
                        }, index=df.index)
            except Exception as e:
                logger.debug("pandas_ta.bbands failed, falling back to manual: %s", e)

        # Manual calculation
        middle = close.rolling(window=period, min_periods=period).mean()
        rolling_std = close.rolling(window=period, min_periods=period).std()
        upper = middle + (std * rolling_std)
        lower = middle - (std * rolling_std)
        width = (upper - lower) / middle.replace(0, np.nan)

        return pd.DataFrame({
            'BB_Upper': upper,
            'BB_Middle': middle,
            'BB_Lower': lower,
            'BB_Width': width
        }, index=df.index)

    @staticmethod
    def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
        """Average True Range."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        series_name = f"ATR_{period}"
        if df.empty:
            return pd.Series(dtype=float, index=df.index, name=series_name)

        high = TechnicalIndicators._get_series(df, 'High').astype(float)
        low = TechnicalIndicators._get_series(df, 'Low').astype(float)
        close = TechnicalIndicators._get_series(df, 'Close').astype(float)

        if HAS_PANDAS_TA:
            try:
                res = ta.atr(high=high, low=low, close=close, length=period)
                if res is not None and len(res) == len(df):
                    return pd.Series(res, index=df.index, name=series_name)
            except Exception as e:
                logger.debug("pandas_ta.atr failed, falling back to manual: %s", e)

        # Manual calculation (Wilder's Smoothing)
        prev_close = close.shift(1)
        tr1 = high - low
        tr2 = (high - prev_close).abs()
        tr3 = (low - prev_close).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        atr_series = tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
        atr_series.name = series_name
        return atr_series

    @staticmethod
    def adx(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
        """Average Directional Index. Returns DataFrame with ADX, DI_Plus, DI_Minus."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        out_cols = ['ADX', 'DI_Plus', 'DI_Minus']
        if df.empty:
            return pd.DataFrame(columns=out_cols, index=df.index, dtype=float)

        high = TechnicalIndicators._get_series(df, 'High').astype(float)
        low = TechnicalIndicators._get_series(df, 'Low').astype(float)
        close = TechnicalIndicators._get_series(df, 'Close').astype(float)

        if HAS_PANDAS_TA:
            try:
                res = ta.adx(high=high, low=low, close=close, length=period)
                if res is not None and not res.empty:
                    adx_cols = [c for c in res.columns if str(c).startswith('ADX_')]
                    dmp_cols = [c for c in res.columns if str(c).startswith('DMP_')]
                    dmn_cols = [c for c in res.columns if str(c).startswith('DMN_')]

                    if adx_cols and dmp_cols and dmn_cols:
                        return pd.DataFrame({
                            'ADX': res[adx_cols[0]],
                            'DI_Plus': res[dmp_cols[0]],
                            'DI_Minus': res[dmn_cols[0]]
                        }, index=df.index)
            except Exception as e:
                logger.debug("pandas_ta.adx failed, falling back to manual: %s", e)

        # Manual Wilder's ADX calculation
        up_move = high.diff()
        down_move = -low.diff()

        plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
        minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

        prev_close = close.shift(1)
        tr1 = high - low
        tr2 = (high - prev_close).abs()
        tr3 = (low - prev_close).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        alpha = 1.0 / period
        smoothed_tr = tr.ewm(alpha=alpha, min_periods=period, adjust=False).mean()
        smoothed_plus = pd.Series(plus_dm, index=df.index).ewm(alpha=alpha, min_periods=period, adjust=False).mean()
        smoothed_minus = pd.Series(minus_dm, index=df.index).ewm(alpha=alpha, min_periods=period, adjust=False).mean()

        di_plus = 100.0 * (smoothed_plus / smoothed_tr.replace(0, np.nan))
        di_minus = 100.0 * (smoothed_minus / smoothed_tr.replace(0, np.nan))

        di_sum = di_plus + di_minus
        di_diff = (di_plus - di_minus).abs()
        dx = 100.0 * (di_diff / di_sum.replace(0, np.nan))
        adx_series = dx.ewm(alpha=alpha, min_periods=period, adjust=False).mean()

        return pd.DataFrame({
            'ADX': adx_series,
            'DI_Plus': di_plus,
            'DI_Minus': di_minus
        }, index=df.index)

    @staticmethod
    def supertrend(df: pd.DataFrame, period: int = 10, multiplier: float = 3.0) -> pd.DataFrame:
        """SuperTrend indicator. Returns DataFrame with SuperTrend, SuperTrend_Direction (1=up, -1=down)."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        out_cols = ['SuperTrend', 'SuperTrend_Direction']
        if df.empty:
            return pd.DataFrame(columns=out_cols, index=df.index, dtype=float)

        high = TechnicalIndicators._get_series(df, 'High').astype(float)
        low = TechnicalIndicators._get_series(df, 'Low').astype(float)
        close = TechnicalIndicators._get_series(df, 'Close').astype(float)

        if HAS_PANDAS_TA:
            try:
                res = ta.supertrend(high=high, low=low, close=close, length=period, multiplier=multiplier)
                if res is not None and not res.empty:
                    st_cols = [c for c in res.columns if str(c).startswith('SUPERT_')]
                    std_cols = [c for c in res.columns if str(c).startswith('SUPERTd_')]
                    if st_cols and std_cols:
                        return pd.DataFrame({
                            'SuperTrend': res[st_cols[0]],
                            'SuperTrend_Direction': res[std_cols[0]]
                        }, index=df.index)
            except Exception as e:
                logger.debug("pandas_ta.supertrend failed, falling back to manual: %s", e)

        # Manual calculation
        atr_val = TechnicalIndicators.atr(df, period=period)
        hl2 = (high + low) / 2.0
        basic_upper = hl2 + (multiplier * atr_val)
        basic_lower = hl2 - (multiplier * atr_val)

        n = len(df)
        final_upper = np.zeros(n)
        final_lower = np.zeros(n)
        supertrend_vals = np.zeros(n)
        direction_vals = np.ones(n, dtype=int)

        c_arr = close.values
        bu_arr = basic_upper.values
        bl_arr = basic_lower.values

        for i in range(n):
            if i == 0 or np.isnan(bu_arr[i]) or np.isnan(bl_arr[i]):
                final_upper[i] = bu_arr[i] if not np.isnan(bu_arr[i]) else 0.0
                final_lower[i] = bl_arr[i] if not np.isnan(bl_arr[i]) else 0.0
                supertrend_vals[i] = np.nan
                direction_vals[i] = 1
                continue

            # Upper Band logic
            if bu_arr[i] < final_upper[i - 1] or c_arr[i - 1] > final_upper[i - 1]:
                final_upper[i] = bu_arr[i]
            else:
                final_upper[i] = final_upper[i - 1]

            # Lower Band logic
            if bl_arr[i] > final_lower[i - 1] or c_arr[i - 1] < final_lower[i - 1]:
                final_lower[i] = bl_arr[i]
            else:
                final_lower[i] = final_lower[i - 1]

            # Direction & SuperTrend logic
            prev_dir = direction_vals[i - 1]
            if prev_dir == 1:
                if c_arr[i] < final_lower[i]:
                    direction_vals[i] = -1
                    supertrend_vals[i] = final_upper[i]
                else:
                    direction_vals[i] = 1
                    supertrend_vals[i] = final_lower[i]
            else:
                if c_arr[i] > final_upper[i]:
                    direction_vals[i] = 1
                    supertrend_vals[i] = final_lower[i]
                else:
                    direction_vals[i] = -1
                    supertrend_vals[i] = final_upper[i]

        nan_mask = np.isnan(bu_arr) | np.isnan(bl_arr)
        supertrend_vals = np.where(nan_mask, np.nan, supertrend_vals)
        direction_series = pd.Series(np.where(nan_mask, np.nan, direction_vals), index=df.index)

        return pd.DataFrame({
            'SuperTrend': pd.Series(supertrend_vals, index=df.index),
            'SuperTrend_Direction': direction_series
        }, index=df.index)

    @staticmethod
    def stochastic(df: pd.DataFrame, k_period: int = 14, d_period: int = 3, smooth: int = 3) -> pd.DataFrame:
        """Stochastic Oscillator. Returns DataFrame with Stoch_K, Stoch_D."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        out_cols = ['Stoch_K', 'Stoch_D']
        if df.empty:
            return pd.DataFrame(columns=out_cols, index=df.index, dtype=float)

        high = TechnicalIndicators._get_series(df, 'High').astype(float)
        low = TechnicalIndicators._get_series(df, 'Low').astype(float)
        close = TechnicalIndicators._get_series(df, 'Close').astype(float)

        if HAS_PANDAS_TA:
            try:
                res = ta.stoch(
                    high=high, low=low, close=close,
                    k=k_period, d=d_period, smooth_k=smooth
                )
                if res is not None and not res.empty:
                    k_cols = [c for c in res.columns if str(c).startswith('STOCHk_')]
                    d_cols = [c for c in res.columns if str(c).startswith('STOCHd_')]
                    if k_cols and d_cols:
                        return pd.DataFrame({
                            'Stoch_K': res[k_cols[0]],
                            'Stoch_D': res[d_cols[0]]
                        }, index=df.index)
            except Exception as e:
                logger.debug("pandas_ta.stoch failed, falling back to manual: %s", e)

        # Manual calculation
        lowest_low = low.rolling(window=k_period, min_periods=k_period).min()
        highest_high = high.rolling(window=k_period, min_periods=k_period).max()

        denom = (highest_high - lowest_low).replace(0, np.nan)
        fast_k = 100.0 * (close - lowest_low) / denom

        if smooth > 1:
            stoch_k = fast_k.rolling(window=smooth, min_periods=smooth).mean()
        else:
            stoch_k = fast_k

        stoch_d = stoch_k.rolling(window=d_period, min_periods=d_period).mean()

        return pd.DataFrame({
            'Stoch_K': stoch_k,
            'Stoch_D': stoch_d
        }, index=df.index)

    @staticmethod
    def obv(df: pd.DataFrame) -> pd.Series:
        """On Balance Volume."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        series_name = "OBV"
        if df.empty:
            return pd.Series(dtype=float, index=df.index, name=series_name)

        close = TechnicalIndicators._get_series(df, 'Close').astype(float)
        volume = TechnicalIndicators._get_series(df, 'Volume').astype(float)

        if HAS_PANDAS_TA:
            try:
                res = ta.obv(close=close, volume=volume)
                if res is not None and len(res) == len(df):
                    return pd.Series(res, index=df.index, name=series_name)
            except Exception as e:
                logger.debug("pandas_ta.obv failed, falling back to manual: %s", e)

        # Manual calculation
        diff = close.diff()
        direction = np.where(diff > 0, 1.0, np.where(diff < 0, -1.0, 0.0))
        direction[0] = 0.0

        obv_series = (pd.Series(direction, index=df.index) * volume).cumsum()
        obv_series.name = series_name
        return obv_series

    @staticmethod
    def mfi(df: pd.DataFrame, period: int = 14) -> pd.Series:
        """Money Flow Index."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        series_name = f"MFI_{period}"
        if df.empty:
            return pd.Series(dtype=float, index=df.index, name=series_name)

        high = TechnicalIndicators._get_series(df, 'High').astype(float)
        low = TechnicalIndicators._get_series(df, 'Low').astype(float)
        close = TechnicalIndicators._get_series(df, 'Close').astype(float)
        volume = TechnicalIndicators._get_series(df, 'Volume').astype(float)

        if HAS_PANDAS_TA:
            try:
                res = ta.mfi(high=high, low=low, close=close, volume=volume, length=period)
                if res is not None and len(res) == len(df):
                    return pd.Series(res, index=df.index, name=series_name)
            except Exception as e:
                logger.debug("pandas_ta.mfi failed, falling back to manual: %s", e)

        # Manual calculation
        typical_price = (high + low + close) / 3.0
        money_flow = typical_price * volume

        tp_diff = typical_price.diff()
        pos_flow = np.where(tp_diff > 0, money_flow, 0.0)
        neg_flow = np.where(tp_diff < 0, money_flow, 0.0)

        pos_sum = pd.Series(pos_flow, index=df.index).rolling(window=period, min_periods=period).sum()
        neg_sum = pd.Series(neg_flow, index=df.index).rolling(window=period, min_periods=period).sum()

        total_flow = pos_sum + neg_sum
        mfi_series = 100.0 * (pos_sum / total_flow.replace(0, np.nan))

        # Handle boundary conditions
        mfi_series = mfi_series.where(~((pos_sum > 0) & (neg_sum == 0)), 100.0)
        mfi_series = mfi_series.where(~((pos_sum == 0) & (neg_sum == 0)), 50.0)

        mfi_series.name = series_name
        return mfi_series

    @staticmethod
    def vwap(df: pd.DataFrame) -> pd.Series:
        """Volume Weighted Average Price (intraday)."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        series_name = "VWAP"
        if df.empty:
            return pd.Series(dtype=float, index=df.index, name=series_name)

        high = TechnicalIndicators._get_series(df, 'High').astype(float)
        low = TechnicalIndicators._get_series(df, 'Low').astype(float)
        close = TechnicalIndicators._get_series(df, 'Close').astype(float)
        volume = TechnicalIndicators._get_series(df, 'Volume').astype(float)

        if HAS_PANDAS_TA:
            try:
                res = ta.vwap(high=high, low=low, close=close, volume=volume)
                if res is not None and len(res) == len(df):
                    return pd.Series(res, index=df.index, name=series_name)
            except Exception as e:
                logger.debug("pandas_ta.vwap failed, falling back to manual: %s", e)

        # Manual calculation
        typical_price = (high + low + close) / 3.0
        pv = typical_price * volume

        # Check if intraday datetime index to reset per session/day
        if isinstance(df.index, pd.DatetimeIndex) and len(np.unique(df.index.date)) > 1:
            date_group = df.index.date
            cum_pv = pv.groupby(date_group).cumsum()
            cum_vol = volume.groupby(date_group).cumsum()
        else:
            cum_pv = pv.cumsum()
            cum_vol = volume.cumsum()

        vwap_series = cum_pv / cum_vol.replace(0, np.nan)
        vwap_series.name = series_name
        return vwap_series

    @staticmethod
    def volume_sma(df: pd.DataFrame, period: int = 20) -> pd.Series:
        """Volume SMA for volume analysis."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        volume = TechnicalIndicators._get_series(df, 'Volume').astype(float)
        series_name = f"Volume_SMA_{period}"

        if len(volume) == 0:
            return pd.Series(dtype=float, index=df.index, name=series_name)

        if HAS_PANDAS_TA:
            try:
                res = ta.sma(close=volume, length=period)
                if res is not None and len(res) == len(df):
                    return pd.Series(res, index=df.index, name=series_name)
            except Exception as e:
                logger.debug("pandas_ta.sma for volume failed, falling back to manual: %s", e)

        res = volume.rolling(window=period, min_periods=period).mean()
        res.name = series_name
        return res

    @staticmethod
    def pivot_points(df: pd.DataFrame) -> pd.DataFrame:
        """Classic pivot points. Returns DataFrame with PP, R1, R2, R3, S1, S2, S3."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        out_cols = ['PP', 'R1', 'R2', 'R3', 'S1', 'S2', 'S3']
        if df.empty:
            return pd.DataFrame(columns=out_cols, index=df.index, dtype=float)

        high = TechnicalIndicators._get_series(df, 'High').astype(float)
        low = TechnicalIndicators._get_series(df, 'Low').astype(float)
        close = TechnicalIndicators._get_series(df, 'Close').astype(float)

        pp = (high + low + close) / 3.0
        r1 = (2.0 * pp) - low
        s1 = (2.0 * pp) - high
        r2 = pp + (high - low)
        s2 = pp - (high - low)
        r3 = high + 2.0 * (pp - low)
        s3 = low - 2.0 * (high - pp)

        return pd.DataFrame({
            'PP': pp,
            'R1': r1,
            'R2': r2,
            'R3': r3,
            'S1': s1,
            'S2': s2,
            'S3': s3
        }, index=df.index)

    @staticmethod
    def ichimoku(df: pd.DataFrame) -> pd.DataFrame:
        """Ichimoku Cloud. Returns DataFrame with Tenkan, Kijun, Senkou_A, Senkou_B, Chikou."""
        if df is None:
            raise ValueError("Input DataFrame cannot be None")

        out_cols = ['Tenkan', 'Kijun', 'Senkou_A', 'Senkou_B', 'Chikou']
        if df.empty:
            return pd.DataFrame(columns=out_cols, index=df.index, dtype=float)

        high = TechnicalIndicators._get_series(df, 'High').astype(float)
        low = TechnicalIndicators._get_series(df, 'Low').astype(float)
        close = TechnicalIndicators._get_series(df, 'Close').astype(float)

        if HAS_PANDAS_TA:
            try:
                res, _ = ta.ichimoku(
                    high=high, low=low, close=close,
                    tenkan=9, kijun=26, senkou=52
                )
                if res is not None and not res.empty:
                    t_cols = [c for c in res.columns if str(c).startswith('ITS_')]
                    k_cols = [c for c in res.columns if str(c).startswith('IKS_')]
                    sa_cols = [c for c in res.columns if str(c).startswith('ISA_')]
                    sb_cols = [c for c in res.columns if str(c).startswith('ISB_')]
                    c_cols = [c for c in res.columns if str(c).startswith('ICS_')]

                    if t_cols and k_cols and sa_cols and sb_cols and c_cols:
                        return pd.DataFrame({
                            'Tenkan': res[t_cols[0]],
                            'Kijun': res[k_cols[0]],
                            'Senkou_A': res[sa_cols[0]],
                            'Senkou_B': res[sb_cols[0]],
                            'Chikou': res[c_cols[0]]
                        }, index=df.index)
            except Exception as e:
                logger.debug("pandas_ta.ichimoku failed, falling back to manual: %s", e)

        # Manual calculation
        # Tenkan-sen (Conversion Line): (9-period high + 9-period low)/2
        tenkan = (
            high.rolling(window=9, min_periods=9).max() +
            low.rolling(window=9, min_periods=9).min()
        ) / 2.0

        # Kijun-sen (Base Line): (26-period high + 26-period low)/2
        kijun = (
            high.rolling(window=26, min_periods=26).max() +
            low.rolling(window=26, min_periods=26).min()
        ) / 2.0

        # Senkou Span A (Leading Span A): (Tenkan + Kijun)/2 plotted 26 periods ahead
        senkou_a = ((tenkan + kijun) / 2.0).shift(26)

        # Senkou Span B (Leading Span B): (52-period high + 52-period low)/2 plotted 26 periods ahead
        senkou_b = (
            high.rolling(window=52, min_periods=52).max() +
            low.rolling(window=52, min_periods=52).min()
        ) / 2.0
        senkou_b = senkou_b.shift(26)

        # Chikou Span (Lagging Span): Close plotted 26 periods behind
        chikou = close.shift(-26)

        return pd.DataFrame({
            'Tenkan': tenkan,
            'Kijun': kijun,
            'Senkou_A': senkou_a,
            'Senkou_B': senkou_b,
            'Chikou': chikou
        }, index=df.index)
