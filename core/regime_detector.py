import pandas as pd
import numpy as np
from dataclasses import dataclass
from enum import Enum
from typing import Tuple, Optional

try:
    from core.indicators import TechnicalIndicators
except ImportError:
    class TechnicalIndicators:
        """Fallback TechnicalIndicators placeholder if core.indicators is not yet present."""
        pass


class MarketRegime(Enum):
    STRONG_TREND_UP = "Strong Uptrend"
    STRONG_TREND_DOWN = "Strong Downtrend"
    WEAK_TREND_UP = "Weak Uptrend"
    WEAK_TREND_DOWN = "Weak Downtrend"
    RANGING = "Sideways/Ranging"
    VOLATILE_CHOP = "Volatile Chop"
    EXTREME_VOLATILITY = "Extreme Volatility"


@dataclass
class RegimeAnalysis:
    regime: MarketRegime
    confidence: float          # 0-100%
    adx_value: float
    atr_percentile: float
    bb_width_percentile: float
    trend_direction: str       # "BULLISH", "BEARISH", "NEUTRAL"
    recommended_strategy: str  # "TREND_FOLLOWING", "MEAN_REVERSION", "NO_TRADE"
    position_size_multiplier: float  # 0.0 to 1.5
    description: str           # Human-readable description


class RegimeDetector:
    """Detects the current market regime using ADX, ATR, Bollinger Band width, and trend analysis."""

    def __init__(self, adx_period: int = 14, atr_period: int = 14, bb_period: int = 20, lookback: int = 50):
        self.adx_period = adx_period
        self.atr_period = atr_period
        self.bb_period = bb_period
        self.lookback = lookback
        
        # Instantiate or reference TechnicalIndicators if available
        self.ti = None
        if TechnicalIndicators is not None:
            try:
                self.ti = TechnicalIndicators()
            except TypeError:
                self.ti = TechnicalIndicators

    def _extract_col(self, df: pd.DataFrame, name: str) -> pd.Series:
        """Retrieve column from dataframe case-insensitively."""
        for col in df.columns:
            if str(col).strip().lower() == name.lower():
                return df[col].astype(float)
        raise KeyError(f"Required column '{name}' not found in DataFrame. Available columns: {list(df.columns)}")

    def _native_adx(self, df: pd.DataFrame, period: int = 14) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """Calculate ADX, +DI, and -DI using Wilder smoothing."""
        close = self._extract_col(df, 'close')
        has_high = any(str(c).strip().lower() == 'high' for c in df.columns)
        has_low = any(str(c).strip().lower() == 'low' for c in df.columns)
        high = self._extract_col(df, 'high') if has_high else close
        low = self._extract_col(df, 'low') if has_low else close

        prev_close = close.shift(1)
        tr1 = high - low
        tr2 = (high - prev_close).abs()
        tr3 = (low - prev_close).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.ewm(alpha=1.0 / period, min_periods=1, adjust=False).mean()

        up_move = high - high.shift(1)
        down_move = low.shift(1) - low

        plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
        minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

        plus_dm_s = pd.Series(plus_dm, index=df.index, dtype=float)
        minus_dm_s = pd.Series(minus_dm, index=df.index, dtype=float)

        smoothed_plus_dm = plus_dm_s.ewm(alpha=1.0 / period, min_periods=1, adjust=False).mean()
        smoothed_minus_dm = minus_dm_s.ewm(alpha=1.0 / period, min_periods=1, adjust=False).mean()

        safe_atr = atr.replace(0, np.nan)
        plus_di = (100.0 * (smoothed_plus_dm / safe_atr)).fillna(0.0)
        minus_di = (100.0 * (smoothed_minus_dm / safe_atr)).fillna(0.0)

        di_sum = (plus_di + minus_di).replace(0, np.nan)
        dx = (100.0 * (plus_di - minus_di).abs() / di_sum).fillna(0.0)
        adx = dx.ewm(alpha=1.0 / period, min_periods=1, adjust=False).mean().fillna(0.0)

        return adx, plus_di, minus_di

    def _native_atr(self, df: pd.DataFrame, period: int = 14) -> pd.Series:
        """Calculate ATR using Wilder smoothing."""
        close = self._extract_col(df, 'close')
        has_high = any(str(c).strip().lower() == 'high' for c in df.columns)
        has_low = any(str(c).strip().lower() == 'low' for c in df.columns)
        high = self._extract_col(df, 'high') if has_high else close
        low = self._extract_col(df, 'low') if has_low else close

        prev_close = close.shift(1)
        tr1 = high - low
        tr2 = (high - prev_close).abs()
        tr3 = (low - prev_close).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.ewm(alpha=1.0 / period, min_periods=1, adjust=False).mean()
        return atr

    def _native_bb_width(self, df: pd.DataFrame, period: int = 20, std_dev: float = 2.0) -> pd.Series:
        """Calculate Bollinger Band width: (Upper - Lower) / Middle."""
        close = self._extract_col(df, 'close')
        effective_window = min(period, len(close)) if len(close) > 0 else period
        effective_window = max(1, effective_window)
        middle = close.rolling(window=effective_window, min_periods=1).mean()
        std = close.rolling(window=effective_window, min_periods=1).std(ddof=0).fillna(0.0)
        upper = middle + (std * std_dev)
        lower = middle - (std * std_dev)
        width = ((upper - lower) / middle.replace(0, np.nan)).fillna(0.0)
        return width

    def _native_ema(self, df: pd.DataFrame, period: int = 55) -> pd.Series:
        """Calculate Exponential Moving Average."""
        close = self._extract_col(df, 'close')
        return close.ewm(span=period, min_periods=1, adjust=False).mean()

    def _calculate_adx_components(self, df: pd.DataFrame) -> Tuple[pd.Series, pd.Series, pd.Series]:
        """Try computing ADX, +DI, and -DI via TechnicalIndicators, falling back to native math."""
        # 1. Pre-existing columns
        adx_c = next((c for c in df.columns if str(c).upper() in ['ADX', f'ADX_{self.adx_period}']), None)
        p_di_c = next((c for c in df.columns if any(k in str(c).upper() for k in ['+DI', f'+DI_{self.adx_period}', 'PLUS_DI', f'DMP_{self.adx_period}', 'DMP'])), None)
        m_di_c = next((c for c in df.columns if any(k in str(c).upper() for k in ['-DI', f'-DI_{self.adx_period}', 'MINUS_DI', f'DMN_{self.adx_period}', 'DMN'])), None)
        if adx_c and p_di_c and m_di_c:
            return df[adx_c].astype(float), df[p_di_c].astype(float), df[m_di_c].astype(float)

        # 2. Try TechnicalIndicators instance / class
        for target in [self.ti, TechnicalIndicators]:
            if target is None:
                continue
            for method_name in ['calculate_adx', 'adx', 'get_adx', 'compute_adx']:
                if hasattr(target, method_name):
                    method = getattr(target, method_name)
                    try:
                        try:
                            res = method(df, period=self.adx_period)
                        except TypeError:
                            try:
                                res = method(df, self.adx_period)
                            except TypeError:
                                res = method(df)

                        if isinstance(res, (tuple, list)) and len(res) >= 3:
                            return pd.Series(res[0], index=df.index, dtype=float), pd.Series(res[1], index=df.index, dtype=float), pd.Series(res[2], index=df.index, dtype=float)
                        elif isinstance(res, pd.DataFrame):
                            c_adx = next((c for c in res.columns if 'ADX' in str(c).upper()), None)
                            c_plus = next((c for c in res.columns if any(k in str(c).upper() for k in ['+DI', 'DMP', 'PLUS'])), None)
                            c_minus = next((c for c in res.columns if any(k in str(c).upper() for k in ['-DI', 'DMN', 'MINUS'])), None)
                            if c_adx and c_plus and c_minus:
                                return res[c_adx].astype(float), res[c_plus].astype(float), res[c_minus].astype(float)
                    except Exception:
                        pass

        # 3. Native fallback
        return self._native_adx(df, self.adx_period)

    def _calculate_atr_series(self, df: pd.DataFrame) -> pd.Series:
        """Try computing ATR via TechnicalIndicators, falling back to native math."""
        atr_c = next((c for c in df.columns if str(c).upper() in ['ATR', f'ATR_{self.atr_period}', f'ATRR_{self.atr_period}']), None)
        if atr_c:
            return df[atr_c].astype(float)

        for target in [self.ti, TechnicalIndicators]:
            if target is None:
                continue
            for method_name in ['calculate_atr', 'atr', 'get_atr', 'compute_atr']:
                if hasattr(target, method_name):
                    method = getattr(target, method_name)
                    try:
                        try:
                            res = method(df, period=self.atr_period)
                        except TypeError:
                            try:
                                res = method(df, self.atr_period)
                            except TypeError:
                                res = method(df)
                        if isinstance(res, pd.Series):
                            return res.astype(float)
                        elif isinstance(res, pd.DataFrame):
                            col = next((c for c in res.columns if 'ATR' in str(c).upper()), res.columns[0])
                            return res[col].astype(float)
                    except Exception:
                        pass

        return self._native_atr(df, self.atr_period)

    def _calculate_bb_width_series(self, df: pd.DataFrame) -> pd.Series:
        """Try computing Bollinger Band width via TechnicalIndicators, falling back to native math."""
        bb_w_c = next((c for c in df.columns if any(k in str(c).upper() for k in ['BB_WIDTH', 'BANDWIDTH', 'BBB'])), None)
        if bb_w_c:
            return df[bb_w_c].astype(float)

        for target in [self.ti, TechnicalIndicators]:
            if target is None:
                continue
            for method_name in ['calculate_bollinger_bands', 'calculate_bb', 'bollinger_bands', 'bb', 'get_bollinger_bands']:
                if hasattr(target, method_name):
                    method = getattr(target, method_name)
                    try:
                        try:
                            res = method(df, period=self.bb_period)
                        except TypeError:
                            try:
                                res = method(df, self.bb_period)
                            except TypeError:
                                res = method(df)

                        if isinstance(res, (tuple, list)):
                            if len(res) == 4:
                                return pd.Series(res[3], index=df.index, dtype=float)
                            elif len(res) >= 3:
                                upper = pd.Series(res[0], index=df.index, dtype=float)
                                middle = pd.Series(res[1], index=df.index, dtype=float)
                                lower = pd.Series(res[2], index=df.index, dtype=float)
                                return ((upper - lower) / middle.replace(0, np.nan)).fillna(0.0)
                        elif isinstance(res, pd.DataFrame):
                            w_col = next((c for c in res.columns if any(k in str(c).upper() for k in ['WIDTH', 'BANDWIDTH', 'BBB'])), None)
                            if w_col:
                                return res[w_col].astype(float)
                            u_col = next((c for c in res.columns if any(k in str(c).upper() for k in ['UPPER', 'BBU'])), None)
                            m_col = next((c for c in res.columns if any(k in str(c).upper() for k in ['MID', 'BBM'])), None)
                            l_col = next((c for c in res.columns if any(k in str(c).upper() for k in ['LOW', 'BBL'])), None)
                            if u_col and m_col and l_col:
                                return ((res[u_col] - res[l_col]) / res[m_col].replace(0, np.nan)).fillna(0.0)
                    except Exception:
                        pass

        return self._native_bb_width(df, self.bb_period)

    def _calculate_ema_series(self, df: pd.DataFrame, period: int = 55) -> pd.Series:
        """Try computing EMA via TechnicalIndicators, falling back to native math."""
        ema_c = next((c for c in df.columns if str(c).upper() in [f'EMA_{period}', f'EMA{period}']), None)
        if ema_c:
            return df[ema_c].astype(float)

        close_series = self._extract_col(df, 'close')
        for target in [self.ti, TechnicalIndicators]:
            if target is None:
                continue
            for method_name in ['calculate_ema', 'ema', 'get_ema', 'compute_ema']:
                if hasattr(target, method_name):
                    method = getattr(target, method_name)
                    try:
                        for arg in [df, close_series]:
                            try:
                                res = method(arg, period=period)
                                if isinstance(res, pd.Series):
                                    return res.astype(float)
                                elif isinstance(res, pd.DataFrame):
                                    col = next((c for c in res.columns if f'EMA_{period}' in str(c).upper() or 'EMA' in str(c).upper()), res.columns[0])
                                    return res[col].astype(float)
                            except TypeError:
                                try:
                                    res = method(arg, period)
                                    if isinstance(res, pd.Series):
                                        return res.astype(float)
                                    elif isinstance(res, pd.DataFrame):
                                        col = next((c for c in res.columns if f'EMA_{period}' in str(c).upper() or 'EMA' in str(c).upper()), res.columns[0])
                                        return res[col].astype(float)
                                except TypeError:
                                    pass
                    except Exception:
                        pass

        return self._native_ema(df, period)

    def _calculate_percentile(self, series: pd.Series, value: float, lookback: int = 50) -> float:
        """Calculate where 'value' sits as a percentile in the last 'lookback' values."""
        if series is None or len(series) == 0 or pd.isna(value):
            return 50.0

        clean = series.dropna()
        if len(clean) == 0:
            return 50.0

        window = clean.iloc[-lookback:] if len(clean) >= lookback else clean
        if len(window) == 0:
            return 50.0

        # If all values in the window are identical, default to 50%
        if float(window.max()) == float(window.min()):
            return 50.0

        percentile = float((window <= value).mean() * 100.0)
        return float(np.clip(percentile, 0.0, 100.0))

    def detect(self, df: pd.DataFrame) -> RegimeAnalysis:
        """
        Main method: analyze the DataFrame and return a RegimeAnalysis.
        
        Algorithm:
        1. Calculate ADX (trend strength)
        2. Calculate ATR percentile (volatility level)
        3. Calculate BB width percentile (squeeze/expansion)
        4. Determine trend direction using EMA(55) vs price
        5. Apply regime classification rules:
           - ADX > 25 AND ATR_pct > 60 → STRONG_TREND (up or down based on DI+/DI-)
           - ADX 20-25 → WEAK_TREND
           - ADX <= 20 AND BB_pct < 40 → RANGING
           - ADX <= 20 AND BB_pct > 70 → VOLATILE_CHOP
           - ATR_pct > 90 → EXTREME_VOLATILITY (overrides others)
        6. Set confidence based on how clearly the regime is defined
        7. Set recommended strategy and position size multiplier
        """
        if df is None or len(df) == 0:
            return RegimeAnalysis(
                regime=MarketRegime.RANGING,
                confidence=50.0,
                adx_value=0.0,
                atr_percentile=50.0,
                bb_width_percentile=50.0,
                trend_direction="NEUTRAL",
                recommended_strategy="NO_TRADE",
                position_size_multiplier=0.0,
                description="Empty DataFrame provided. No regime could be determined."
            )

        # 1. Calculate ADX and directional indicators
        adx_series, plus_di_series, minus_di_series = self._calculate_adx_components(df)
        adx_val = float(adx_series.iloc[-1]) if len(adx_series) > 0 and not pd.isna(adx_series.iloc[-1]) else 0.0
        plus_di_val = float(plus_di_series.iloc[-1]) if len(plus_di_series) > 0 and not pd.isna(plus_di_series.iloc[-1]) else 0.0
        minus_di_val = float(minus_di_series.iloc[-1]) if len(minus_di_series) > 0 and not pd.isna(minus_di_series.iloc[-1]) else 0.0

        # 2. Calculate ATR percentile
        atr_series = self._calculate_atr_series(df)
        atr_val = float(atr_series.iloc[-1]) if len(atr_series) > 0 and not pd.isna(atr_series.iloc[-1]) else 0.0
        atr_pct = self._calculate_percentile(atr_series, atr_val, lookback=self.lookback)

        # 3. Calculate BB width percentile
        bb_width_series = self._calculate_bb_width_series(df)
        bb_width_val = float(bb_width_series.iloc[-1]) if len(bb_width_series) > 0 and not pd.isna(bb_width_series.iloc[-1]) else 0.0
        bb_width_pct = self._calculate_percentile(bb_width_series, bb_width_val, lookback=self.lookback)

        # 4. Determine trend direction using EMA(55) vs price
        close_series = self._extract_col(df, 'close')
        price = float(close_series.iloc[-1]) if len(close_series) > 0 and not pd.isna(close_series.iloc[-1]) else 0.0
        ema_55_series = self._calculate_ema_series(df, period=55)
        ema_55_val = float(ema_55_series.iloc[-1]) if len(ema_55_series) > 0 and not pd.isna(ema_55_series.iloc[-1]) else price

        if price > ema_55_val:
            trend_direction = "BULLISH"
        elif price < ema_55_val:
            trend_direction = "BEARISH"
        else:
            trend_direction = "NEUTRAL"

        # 5. Apply regime classification rules & 6. Set confidence & 7. Set strategy and multiplier
        # Rule: ATR_pct > 90 → EXTREME_VOLATILITY (overrides others)
        if atr_pct > 90.0:
            regime = MarketRegime.EXTREME_VOLATILITY
            recommended_strategy = "NO_TRADE"
            position_size_multiplier = 0.0
            confidence = float(np.clip(85.0 + (atr_pct - 90.0) * 1.4, 85.0, 99.0))
            description = (
                f"Extreme volatility spike detected (ATR Percentile: {atr_pct:.1f}%). "
                f"Market conditions are chaotic with elevated tail risk. Trading halted (NO_TRADE)."
            )

        # Rule: ADX > 25 AND ATR_pct > 60 → STRONG_TREND (up or down based on DI+/DI-)
        elif adx_val > 25.0 and atr_pct > 60.0:
            if plus_di_val >= minus_di_val:
                regime = MarketRegime.STRONG_TREND_UP
                description = (
                    f"Strong bullish uptrend active (ADX: {adx_val:.1f}, ATR Percentile: {atr_pct:.1f}%, +DI > -DI). "
                    f"Robust directional momentum and expanding volatility favor trend-following long positions."
                )
            else:
                regime = MarketRegime.STRONG_TREND_DOWN
                description = (
                    f"Strong bearish downtrend active (ADX: {adx_val:.1f}, ATR Percentile: {atr_pct:.1f}%, -DI > +DI). "
                    f"Severe downside momentum and expanding volatility favor trend-following short/hedging strategies."
                )
            recommended_strategy = "TREND_FOLLOWING"
            position_size_multiplier = 1.25
            di_diff = abs(plus_di_val - minus_di_val) / (plus_di_val + minus_di_val + 1e-6)
            adx_factor = min(1.0, (adx_val - 25.0) / 25.0)
            atr_factor = min(1.0, (atr_pct - 60.0) / 40.0)
            confidence = float(np.clip(70.0 + 15.0 * adx_factor + 10.0 * atr_factor + 5.0 * di_diff, 70.0, 98.0))

        # Rule: ADX 20-25 → WEAK_TREND (or ADX > 25 with lower ATR volatility)
        elif (20.0 <= adx_val <= 25.0) or (adx_val > 25.0 and atr_pct <= 60.0):
            if plus_di_val >= minus_di_val:
                regime = MarketRegime.WEAK_TREND_UP
                description = (
                    f"Weak/developing bullish trend (ADX: {adx_val:.1f}, ATR Percentile: {atr_pct:.1f}%). "
                    f"Moderate directional momentum; use reduced position sizing with trailing stops."
                )
            else:
                regime = MarketRegime.WEAK_TREND_DOWN
                description = (
                    f"Weak/developing bearish trend (ADX: {adx_val:.1f}, ATR Percentile: {atr_pct:.1f}%). "
                    f"Moderate downward drift; exercise caution and tight risk management."
                )
            recommended_strategy = "TREND_FOLLOWING"
            position_size_multiplier = 0.75
            di_diff = abs(plus_di_val - minus_di_val) / (plus_di_val + minus_di_val + 1e-6)
            confidence = float(np.clip(55.0 + (adx_val - 20.0) * 2.5 + 10.0 * di_diff, 50.0, 75.0))

        # Rule: ADX <= 20 AND BB_pct > 70 → VOLATILE_CHOP
        elif adx_val <= 20.0 and bb_width_pct > 70.0:
            regime = MarketRegime.VOLATILE_CHOP
            recommended_strategy = "NO_TRADE"
            position_size_multiplier = 0.0
            bb_factor = min(1.0, (bb_width_pct - 70.0) / 30.0)
            adx_factor = max(0.0, (20.0 - adx_val) / 20.0)
            confidence = float(np.clip(65.0 + 15.0 * bb_factor + 10.0 * adx_factor, 65.0, 92.0))
            description = (
                f"Volatile chop detected (ADX: {adx_val:.1f}, BB Width Percentile: {bb_width_pct:.1f}%). "
                f"High volatility without directional consensus poses elevated whipsaw risk. Trading halted (NO_TRADE)."
            )

        # Rule: ADX <= 20 AND BB_pct < 40 → RANGING
        elif adx_val <= 20.0 and bb_width_pct < 40.0:
            regime = MarketRegime.RANGING
            recommended_strategy = "MEAN_REVERSION"
            position_size_multiplier = 1.0
            squeeze_factor = max(0.0, (40.0 - bb_width_pct) / 40.0)
            adx_factor = max(0.0, (20.0 - adx_val) / 20.0)
            confidence = float(np.clip(65.0 + 15.0 * squeeze_factor + 10.0 * adx_factor, 65.0, 92.0))
            description = (
                f"Sideways ranging market detected (ADX: {adx_val:.1f}, BB Width Percentile: {bb_width_pct:.1f}%). "
                f"Low momentum and volatility compression favor mean-reversion boundary trading."
            )

        # Intermediate/default: ADX <= 20 with moderate BB width (40 <= BB_pct <= 70)
        else:
            regime = MarketRegime.RANGING
            recommended_strategy = "MEAN_REVERSION"
            position_size_multiplier = 0.8
            adx_factor = max(0.0, (20.0 - adx_val) / 20.0)
            confidence = float(np.clip(55.0 + 15.0 * adx_factor, 50.0, 75.0))
            description = (
                f"Consolidation / sideways range (ADX: {adx_val:.1f}, BB Width Percentile: {bb_width_pct:.1f}%). "
                f"Market lacks strong directional bias; selective mean-reversion setups recommended."
            )

        return RegimeAnalysis(
            regime=regime,
            confidence=round(confidence, 1),
            adx_value=round(adx_val, 2),
            atr_percentile=round(atr_pct, 1),
            bb_width_percentile=round(bb_width_pct, 1),
            trend_direction=trend_direction,
            recommended_strategy=recommended_strategy,
            position_size_multiplier=round(position_size_multiplier, 2),
            description=description
        )

    def get_regime_history(self, df: pd.DataFrame, window: int = 20) -> pd.DataFrame:
        """
        Calculate regime for a rolling window across the entire DataFrame.
        Returns DataFrame with columns: Date, Regime, Confidence, Direction.
        Useful for seeing how regime changed over time.
        """
        columns = ["Date", "Regime", "Confidence", "Direction"]
        if df is None or len(df) == 0:
            return pd.DataFrame(columns=columns)

        # Identify date column or fallback to index
        date_series = None
        for col in df.columns:
            if str(col).strip().lower() in ['date', 'datetime', 'timestamp', 'time']:
                date_series = df[col]
                break
        if date_series is None:
            date_series = pd.Series(df.index, index=df.index)

        records = []
        start_idx = max(0, window - 1) if len(df) >= window else 0
        min_history = max(self.lookback, 55, window)

        for i in range(start_idx, len(df)):
            # Provide sufficient historical window for indicator stabilization without O(N^2) explosion
            slice_start = max(0, i - min_history * 3 + 1)
            sub_df = df.iloc[slice_start: i + 1]
            analysis = self.detect(sub_df)

            records.append({
                "Date": date_series.iloc[i],
                "Regime": analysis.regime.value,
                "Confidence": analysis.confidence,
                "Direction": analysis.trend_direction
            })

        return pd.DataFrame(records, columns=columns)
