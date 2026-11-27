"""
Core Pattern Detector Module for Algorithmic Trading.

Detects Japanese candlestick patterns and classic chart patterns with mathematical precision.
Provides support/resistance level identification, overall bias determination, and scoring.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple, Union
import numpy as np
import pandas as pd


class PatternType(Enum):
    BULLISH = "Bullish"
    BEARISH = "Bearish"
    NEUTRAL = "Neutral"


@dataclass
class PatternSignal:
    name: str
    pattern_type: PatternType
    reliability_score: int    # 1-3 (3 = most reliable)
    candle_index: int         # index in the dataframe where pattern was detected
    description: str


class CandlestickDetector:
    """Detects Japanese candlestick patterns."""

    @staticmethod
    def _get_ohlc(df: pd.DataFrame, i: int) -> Tuple[float, float, float, float]:
        """Extract (open, high, low, close) as floats for candle index i."""
        if 'close' in df.columns:
            return (
                float(df['open'].iloc[i]),
                float(df['high'].iloc[i]),
                float(df['low'].iloc[i]),
                float(df['close'].iloc[i]),
            )
        elif 'Close' in df.columns:
            return (
                float(df['Open'].iloc[i]),
                float(df['High'].iloc[i]),
                float(df['Low'].iloc[i]),
                float(df['Close'].iloc[i]),
            )
        else:
            col_map = {str(c).lower(): c for c in df.columns}
            return (
                float(df[col_map['open']].iloc[i]),
                float(df[col_map['high']].iloc[i]),
                float(df[col_map['low']].iloc[i]),
                float(df[col_map['close']].iloc[i]),
            )

    def detect_all(self, df: pd.DataFrame) -> List[PatternSignal]:
        """Detect all candlestick patterns on the LAST few candles of the DataFrame.
        Returns list of detected patterns, sorted by reliability."""
        if df is None or len(df) == 0:
            return []

        signals: List[PatternSignal] = []
        lookback = min(10, len(df))
        start_idx = len(df) - lookback

        for i in range(start_idx, len(df)):
            # Bullish patterns
            if self._is_bullish_engulfing(df, i):
                signals.append(PatternSignal(
                    name="Bullish Engulfing",
                    pattern_type=PatternType.BULLISH,
                    reliability_score=3,
                    candle_index=i,
                    description="Strong bullish reversal: current green body completely engulfs prior red body."
                ))
            if self._is_morning_star(df, i):
                signals.append(PatternSignal(
                    name="Morning Star",
                    pattern_type=PatternType.BULLISH,
                    reliability_score=3,
                    candle_index=i,
                    description="High-reliability 3-candle bullish reversal: tall red candle, gap star, and strong green candle."
                ))
            if self._is_three_white_soldiers(df, i):
                signals.append(PatternSignal(
                    name="Three White Soldiers",
                    pattern_type=PatternType.BULLISH,
                    reliability_score=3,
                    candle_index=i,
                    description="Strong bullish continuation/reversal: three consecutive tall green candles with higher closes."
                ))
            if self._is_hammer(df, i):
                signals.append(PatternSignal(
                    name="Hammer",
                    pattern_type=PatternType.BULLISH,
                    reliability_score=2,
                    candle_index=i,
                    description="Bullish reversal: lower shadow >= 2x body, small upper shadow, appearing after decline."
                ))
            if self._is_piercing_line(df, i):
                signals.append(PatternSignal(
                    name="Piercing Line",
                    pattern_type=PatternType.BULLISH,
                    reliability_score=2,
                    candle_index=i,
                    description="Bullish reversal: opens below prior low and closes above 50% of prior red body."
                ))
            if self._is_dragonfly_doji(df, i):
                signals.append(PatternSignal(
                    name="Dragonfly Doji",
                    pattern_type=PatternType.BULLISH,
                    reliability_score=2,
                    candle_index=i,
                    description="Bullish rejection: open and close near high with elongated lower shadow."
                ))

            # Bearish patterns
            if self._is_bearish_engulfing(df, i):
                signals.append(PatternSignal(
                    name="Bearish Engulfing",
                    pattern_type=PatternType.BEARISH,
                    reliability_score=3,
                    candle_index=i,
                    description="Strong bearish reversal: current red body completely engulfs prior green body."
                ))
            if self._is_evening_star(df, i):
                signals.append(PatternSignal(
                    name="Evening Star",
                    pattern_type=PatternType.BEARISH,
                    reliability_score=3,
                    candle_index=i,
                    description="High-reliability 3-candle bearish reversal: tall green candle, star at peak, and strong red candle."
                ))
            if self._is_three_black_crows(df, i):
                signals.append(PatternSignal(
                    name="Three Black Crows",
                    pattern_type=PatternType.BEARISH,
                    reliability_score=3,
                    candle_index=i,
                    description="Strong bearish continuation/reversal: three consecutive tall red candles with lower closes."
                ))
            if self._is_shooting_star(df, i):
                signals.append(PatternSignal(
                    name="Shooting Star",
                    pattern_type=PatternType.BEARISH,
                    reliability_score=2,
                    candle_index=i,
                    description="Bearish reversal: upper shadow >= 2x body, small lower shadow, appearing after advance."
                ))
            if self._is_dark_cloud_cover(df, i):
                signals.append(PatternSignal(
                    name="Dark Cloud Cover",
                    pattern_type=PatternType.BEARISH,
                    reliability_score=2,
                    candle_index=i,
                    description="Bearish reversal: opens above prior high and closes below 50% of prior green body."
                ))
            if self._is_gravestone_doji(df, i):
                signals.append(PatternSignal(
                    name="Gravestone Doji",
                    pattern_type=PatternType.BEARISH,
                    reliability_score=2,
                    candle_index=i,
                    description="Bearish rejection: open and close near low with elongated upper shadow."
                ))

            # Neutral patterns
            if self._is_doji(df, i):
                signals.append(PatternSignal(
                    name="Doji",
                    pattern_type=PatternType.NEUTRAL,
                    reliability_score=1,
                    candle_index=i,
                    description="Market indecision: open and close nearly identical (body < 10% of total range)."
                ))

        # Sort by reliability descending, secondary sort by candle index descending (most recent first)
        signals.sort(key=lambda s: (s.reliability_score, s.candle_index), reverse=True)
        return signals

    # BULLISH PATTERNS - implement each with exact rules:
    def _is_hammer(self, df: pd.DataFrame, i: int) -> bool:
        """Lower shadow >= 2x body, small upper shadow (<10% of range), appears after decline."""
        if i < 2 or i >= len(df):
            return False
        o, h, l, c = self._get_ohlc(df, i)
        rng = h - l
        if rng <= 1e-6:
            return False

        body = abs(c - o)
        lower_shadow = min(o, c) - l
        upper_shadow = h - max(o, c)

        # Body should not dominate (avoid normal long candle) and not be pure zero
        if body > 0.45 * rng:
            return False

        # Lower shadow >= 2x body, small upper shadow (<10% of range)
        if lower_shadow < 2.0 * max(body, 0.01 * rng):
            return False
        if upper_shadow > 0.10 * rng:
            return False

        # Appears after decline: check if recent prior closes were declining
        c_prev1 = self._get_ohlc(df, i - 1)[3]
        c_prev2 = self._get_ohlc(df, i - 2)[3]
        is_declining = (c_prev1 < c_prev2) or (c < c_prev2)
        if i >= 3:
            c_prev3 = self._get_ohlc(df, i - 3)[3]
            is_declining = is_declining or (c_prev1 < c_prev3)
        return is_declining

    def _is_bullish_engulfing(self, df: pd.DataFrame, i: int) -> bool:
        """Current green body completely covers previous red body."""
        if i < 1 or i >= len(df):
            return False
        o_prev, h_prev, l_prev, c_prev = self._get_ohlc(df, i - 1)
        o, h, l, c = self._get_ohlc(df, i)

        # Previous candle must be red, current must be green
        if c_prev >= o_prev or c <= o:
            return False

        body_prev = o_prev - c_prev
        body = c - o
        rng_prev = h_prev - l_prev

        if rng_prev <= 1e-6 or body_prev < 0.05 * rng_prev:
            return False

        # Current green body completely covers previous red body
        covers_bottom = o <= c_prev * 1.001
        covers_top = c >= o_prev * 0.999
        return covers_bottom and covers_top and (body > body_prev)

    def _is_morning_star(self, df: pd.DataFrame, i: int) -> bool:
        """3-candle: big red, small body (gap down), big green (gap up)."""
        if i < 2 or i >= len(df):
            return False
        o0, h0, l0, c0 = self._get_ohlc(df, i - 2)
        o1, h1, l1, c1 = self._get_ohlc(df, i - 1)
        o2, h2, l2, c2 = self._get_ohlc(df, i)

        # Candle 0: Big red candle
        rng0 = h0 - l0
        if rng0 <= 1e-6 or c0 >= o0:
            return False
        body0 = o0 - c0
        if body0 < 0.40 * rng0:
            return False

        # Candle 1: Small body (star)
        rng1 = h1 - l1
        body1 = abs(c1 - o1)
        if rng1 > 0 and body1 > 0.40 * rng1:
            return False
        if body1 > 0.50 * body0:
            return False
        # Star sits at bottom: below or around midpoint of candle 0
        if max(o1, c1) > (o0 + c0) / 2.0:
            return False

        # Candle 2: Big green candle closing above 50% of candle 0 body
        rng2 = h2 - l2
        if rng2 <= 1e-6 or c2 <= o2:
            return False
        body2 = c2 - o2
        if body2 < 0.40 * rng2:
            return False

        midpoint0 = (o0 + c0) / 2.0
        return c2 >= midpoint0

    def _is_three_white_soldiers(self, df: pd.DataFrame, i: int) -> bool:
        """3 consecutive green candles, each closing higher, small upper shadows."""
        if i < 2 or i >= len(df):
            return False
        o0, h0, l0, c0 = self._get_ohlc(df, i - 2)
        o1, h1, l1, c1 = self._get_ohlc(df, i - 1)
        o2, h2, l2, c2 = self._get_ohlc(df, i)

        # All three must be green
        if c0 <= o0 or c1 <= o1 or c2 <= o2:
            return False

        # Each closing higher
        if not (c2 > c1 > c0):
            return False

        # Each opens within or near previous candle's body
        if not (o1 >= o0 and o1 <= c0 * 1.002):
            return False
        if not (o2 >= o1 and o2 <= c1 * 1.002):
            return False

        rng0, rng1, rng2 = h0 - l0, h1 - l1, h2 - l2
        if rng0 <= 1e-6 or rng1 <= 1e-6 or rng2 <= 1e-6:
            return False

        # Small upper shadows (<25% of range)
        if (h0 - c0) > 0.25 * rng0 or (h1 - c1) > 0.25 * rng1 or (h2 - c2) > 0.25 * rng2:
            return False

        # Substantial real bodies (not dojis)
        if (c0 - o0) < 0.40 * rng0 or (c1 - o1) < 0.40 * rng1 or (c2 - o2) < 0.40 * rng2:
            return False

        return True

    def _is_piercing_line(self, df: pd.DataFrame, i: int) -> bool:
        """Opens below prior low, closes above 50% of prior red body."""
        if i < 1 or i >= len(df):
            return False
        o_prev, h_prev, l_prev, c_prev = self._get_ohlc(df, i - 1)
        o, h, l, c = self._get_ohlc(df, i)

        rng_prev = h_prev - l_prev
        if rng_prev <= 1e-6 or c_prev >= o_prev:
            return False
        body_prev = o_prev - c_prev
        if body_prev < 0.40 * rng_prev:
            return False

        # Current must be green
        if c <= o:
            return False

        # Opens below prior low (or opens with gap below prior close)
        opens_below = (o <= l_prev * 1.001) or (o < c_prev * 0.999)
        if not opens_below:
            return False

        # Closes above 50% of prior red body
        midpoint_prev = (o_prev + c_prev) / 2.0
        closes_above_mid = c > midpoint_prev

        # Does not close above prior open (otherwise it is Bullish Engulfing)
        not_engulfing = c <= o_prev * 1.001

        return closes_above_mid and not_engulfing

    def _is_dragonfly_doji(self, df: pd.DataFrame, i: int) -> bool:
        """Open ≈ Close at top, long lower shadow."""
        if i < 0 or i >= len(df):
            return False
        o, h, l, c = self._get_ohlc(df, i)
        rng = h - l
        if rng <= 1e-6:
            return False

        body = abs(c - o)
        upper_shadow = h - max(o, c)
        lower_shadow = min(o, c) - l

        return (body <= 0.08 * rng) and (upper_shadow <= 0.08 * rng) and (lower_shadow >= 0.60 * rng)

    # BEARISH PATTERNS:
    def _is_shooting_star(self, df: pd.DataFrame, i: int) -> bool:
        """Upper shadow >= 2x body, small lower shadow, appears after advance."""
        if i < 2 or i >= len(df):
            return False
        o, h, l, c = self._get_ohlc(df, i)
        rng = h - l
        if rng <= 1e-6:
            return False

        body = abs(c - o)
        upper_shadow = h - max(o, c)
        lower_shadow = min(o, c) - l

        # Body should not dominate
        if body > 0.45 * rng:
            return False

        # Upper shadow >= 2x body, small lower shadow (<10% of range)
        if upper_shadow < 2.0 * max(body, 0.01 * rng):
            return False
        if lower_shadow > 0.10 * rng:
            return False

        # Appears after advance: check if recent prior closes were advancing
        c_prev1 = self._get_ohlc(df, i - 1)[3]
        c_prev2 = self._get_ohlc(df, i - 2)[3]
        is_advancing = (c_prev1 > c_prev2) or (c > c_prev2)
        if i >= 3:
            c_prev3 = self._get_ohlc(df, i - 3)[3]
            is_advancing = is_advancing or (c_prev1 > c_prev3)
        return is_advancing

    def _is_bearish_engulfing(self, df: pd.DataFrame, i: int) -> bool:
        """Current red body completely covers previous green body."""
        if i < 1 or i >= len(df):
            return False
        o_prev, h_prev, l_prev, c_prev = self._get_ohlc(df, i - 1)
        o, h, l, c = self._get_ohlc(df, i)

        # Previous candle must be green, current must be red
        if c_prev <= o_prev or c >= o:
            return False

        body_prev = c_prev - o_prev
        body = o - c
        rng_prev = h_prev - l_prev

        if rng_prev <= 1e-6 or body_prev < 0.05 * rng_prev:
            return False

        # Current red body completely covers previous green body
        covers_top = o >= c_prev * 0.999
        covers_bottom = c <= o_prev * 1.001
        return covers_top and covers_bottom and (body > body_prev)

    def _is_evening_star(self, df: pd.DataFrame, i: int) -> bool:
        """3-candle: big green, small body, big red."""
        if i < 2 or i >= len(df):
            return False
        o0, h0, l0, c0 = self._get_ohlc(df, i - 2)
        o1, h1, l1, c1 = self._get_ohlc(df, i - 1)
        o2, h2, l2, c2 = self._get_ohlc(df, i)

        # Candle 0: Big green candle
        rng0 = h0 - l0
        if rng0 <= 1e-6 or c0 <= o0:
            return False
        body0 = c0 - o0
        if body0 < 0.40 * rng0:
            return False

        # Candle 1: Small body (star) at top
        rng1 = h1 - l1
        body1 = abs(c1 - o1)
        if rng1 > 0 and body1 > 0.40 * rng1:
            return False
        if body1 > 0.50 * body0:
            return False
        if min(o1, c1) < (o0 + c0) / 2.0:
            return False

        # Candle 2: Big red candle closing below 50% of candle 0 body
        rng2 = h2 - l2
        if rng2 <= 1e-6 or c2 >= o2:
            return False
        body2 = o2 - c2
        if body2 < 0.40 * rng2:
            return False

        midpoint0 = (o0 + c0) / 2.0
        return c2 <= midpoint0

    def _is_three_black_crows(self, df: pd.DataFrame, i: int) -> bool:
        """3 consecutive red candles, each closing lower."""
        if i < 2 or i >= len(df):
            return False
        o0, h0, l0, c0 = self._get_ohlc(df, i - 2)
        o1, h1, l1, c1 = self._get_ohlc(df, i - 1)
        o2, h2, l2, c2 = self._get_ohlc(df, i)

        # All three must be red
        if c0 >= o0 or c1 >= o1 or c2 >= o2:
            return False

        # Each closing lower
        if not (c2 < c1 < c0):
            return False

        # Each opens within or near previous candle's body
        if not (o1 <= o0 and o1 >= c0 * 0.998):
            return False
        if not (o2 <= o1 and o2 >= c1 * 0.998):
            return False

        rng0, rng1, rng2 = h0 - l0, h1 - l1, h2 - l2
        if rng0 <= 1e-6 or rng1 <= 1e-6 or rng2 <= 1e-6:
            return False

        # Small lower shadows (<25% of range)
        if (c0 - l0) > 0.25 * rng0 or (c1 - l1) > 0.25 * rng1 or (c2 - l2) > 0.25 * rng2:
            return False

        # Substantial real bodies (not dojis)
        if (o0 - c0) < 0.40 * rng0 or (o1 - c1) < 0.40 * rng1 or (o2 - c2) < 0.40 * rng2:
            return False

        return True

    def _is_dark_cloud_cover(self, df: pd.DataFrame, i: int) -> bool:
        """Opens above prior high, closes below 50% of prior green body."""
        if i < 1 or i >= len(df):
            return False
        o_prev, h_prev, l_prev, c_prev = self._get_ohlc(df, i - 1)
        o, h, l, c = self._get_ohlc(df, i)

        rng_prev = h_prev - l_prev
        if rng_prev <= 1e-6 or c_prev <= o_prev:
            return False
        body_prev = c_prev - o_prev
        if body_prev < 0.40 * rng_prev:
            return False

        # Current must be red
        if c >= o:
            return False

        # Opens above prior high (or opens with gap above prior close)
        opens_above = (o >= h_prev * 0.999) or (o > c_prev * 1.001)
        if not opens_above:
            return False

        # Closes below 50% of prior green body
        midpoint_prev = (o_prev + c_prev) / 2.0
        closes_below_mid = c < midpoint_prev

        # Does not close below prior open (otherwise it is Bearish Engulfing)
        not_engulfing = c >= o_prev * 0.999

        return closes_below_mid and not_engulfing

    def _is_gravestone_doji(self, df: pd.DataFrame, i: int) -> bool:
        """Open ≈ Close at bottom, long upper shadow."""
        if i < 0 or i >= len(df):
            return False
        o, h, l, c = self._get_ohlc(df, i)
        rng = h - l
        if rng <= 1e-6:
            return False

        body = abs(c - o)
        upper_shadow = h - max(o, c)
        lower_shadow = min(o, c) - l

        return (body <= 0.08 * rng) and (lower_shadow <= 0.08 * rng) and (upper_shadow >= 0.60 * rng)

    def _is_doji(self, df: pd.DataFrame, i: int) -> bool:
        """Open ≈ Close (body < 10% of total range). Neutral/indecision."""
        if i < 0 or i >= len(df):
            return False
        o, h, l, c = self._get_ohlc(df, i)
        rng = h - l
        if rng <= 1e-6:
            return False

        body = abs(c - o)
        upper_shadow = h - max(o, c)
        lower_shadow = min(o, c) - l

        # Body < 10% of total range
        if body >= 0.10 * rng:
            return False

        # Exclude pure dragonfly and gravestone dojis so it denotes neutral indecision
        if lower_shadow >= 0.60 * rng and upper_shadow <= 0.10 * rng:
            return False
        if upper_shadow >= 0.60 * rng and lower_shadow <= 0.10 * rng:
            return False

        return True


@dataclass 
class ChartPattern:
    name: str
    pattern_type: PatternType
    start_index: int
    end_index: int
    target_price: float
    stop_price: float
    breakout_level: float
    confidence: float
    description: str


class ChartPatternDetector:
    """Detects chart patterns like double top/bottom, head & shoulders, triangles, etc."""

    @staticmethod
    def _get_series(df: pd.DataFrame, name: str) -> pd.Series:
        """Extract a column as float series, matching case insensitively."""
        if name in df.columns:
            return df[name].astype(float)
        elif name.capitalize() in df.columns:
            return df[name.capitalize()].astype(float)
        elif name.lower() in df.columns:
            return df[name.lower()].astype(float)
        elif name.upper() in df.columns:
            return df[name.upper()].astype(float)
        else:
            col_map = {str(c).lower(): c for c in df.columns}
            if name.lower() in col_map:
                return df[col_map[name.lower()]].astype(float)
            raise KeyError(f"Column '{name}' not found in DataFrame.")

    def detect_all(self, df: pd.DataFrame) -> List[ChartPattern]:
        """Detect all chart patterns. Returns list sorted by confidence."""
        if df is None or len(df) < 10:
            return []

        swing_highs, swing_lows = self._find_swing_points(df)
        patterns: List[ChartPattern] = []

        db = self._detect_double_bottom(df, swing_lows)
        if db is not None:
            patterns.append(db)

        dt = self._detect_double_top(df, swing_highs)
        if dt is not None:
            patterns.append(dt)

        hs = self._detect_head_and_shoulders(df, swing_highs)
        if hs is not None:
            patterns.append(hs)

        ihs = self._detect_inverse_head_and_shoulders(df, swing_lows)
        if ihs is not None:
            patterns.append(ihs)

        triangles = self._detect_triangles(df, swing_highs, swing_lows)
        patterns.extend(triangles)

        # Sort by confidence descending
        patterns.sort(key=lambda p: p.confidence, reverse=True)
        return patterns

    def _find_swing_points(self, df: pd.DataFrame, window: int = 5) -> Tuple[List, List]:
        """Find swing highs and swing lows. Returns (highs, lows) as lists of (index, price)."""
        n = len(df)
        if n < 3:
            return [], []

        w = min(window, max(1, (n - 1) // 3))
        highs_series = self._get_series(df, 'high').values
        lows_series = self._get_series(df, 'low').values

        swing_highs = []
        swing_lows = []

        for i in range(w, n - w):
            left_h = highs_series[i - w:i]
            right_h = highs_series[i + 1:i + w + 1]
            if len(left_h) > 0 and len(right_h) > 0:
                if highs_series[i] >= left_h.max() and highs_series[i] >= right_h.max():
                    if not swing_highs or (i - swing_highs[-1][0] > 1):
                        swing_highs.append((int(i), round(float(highs_series[i]), 2)))

            left_l = lows_series[i - w:i]
            right_l = lows_series[i + 1:i + w + 1]
            if len(left_l) > 0 and len(right_l) > 0:
                if lows_series[i] <= left_l.min() and lows_series[i] <= right_l.min():
                    if not swing_lows or (i - swing_lows[-1][0] > 1):
                        swing_lows.append((int(i), round(float(lows_series[i]), 2)))

        return swing_highs, swing_lows

    def _detect_double_bottom(self, df: pd.DataFrame, swing_lows: List) -> Optional[ChartPattern]:
        """Two lows at same level (within 2%), peak between. Signal: break above neckline."""
        if len(swing_lows) < 2:
            return None

        high_series = self._get_series(df, 'high')
        low_series = self._get_series(df, 'low')
        close_series = self._get_series(df, 'close')

        # Check pairs of swing lows starting from the most recent
        for idx2 in range(len(swing_lows) - 1, 0, -1):
            i2, p2 = swing_lows[idx2]
            for idx1 in range(idx2 - 1, -1, -1):
                i1, p1 = swing_lows[idx1]

                # Troughs separation
                if (i2 - i1) < 4:
                    continue
                if (i2 - i1) > 120:
                    break

                # Two lows at same level (within 2%)
                min_p = min(p1, p2)
                diff_pct = abs(p1 - p2) / min_p
                if diff_pct > 0.02:
                    continue

                # Neckline peak between i1 and i2
                between_highs = high_series.iloc[i1:i2 + 1]
                neckline = float(between_highs.max())

                pattern_height = neckline - min_p
                if pattern_height <= 0.015 * min_p:
                    continue

                # In-between lows should not invalidate the formation
                between_lows = low_series.iloc[i1:i2 + 1]
                if float(between_lows.min()) < min_p * 0.985:
                    continue

                current_close = float(close_series.iloc[-1])
                highest_since = float(high_series.iloc[i2:].max())

                target_price = round(neckline + pattern_height, 2)
                stop_price = round(min_p * 0.99, 2)
                breakout_level = round(neckline, 2)

                confidence = 0.70
                if current_close >= neckline:
                    confidence += 0.15
                elif highest_since >= neckline:
                    confidence += 0.10
                elif current_close >= (min_p + 0.60 * pattern_height):
                    confidence += 0.05

                if diff_pct <= 0.008:
                    confidence += 0.05

                confidence = min(0.95, round(confidence, 2))

                desc = (f"Double Bottom formed with troughs at {p1:.2f} (bar {i1}) and {p2:.2f} (bar {i2}), "
                        f"neckline at {neckline:.2f}. "
                        f"{'Breakout confirmed! ' if current_close >= neckline else 'Awaiting neckline breakout. '}"
                        f"Target: {target_price:.2f}, Stop: {stop_price:.2f}.")

                return ChartPattern(
                    name="Double Bottom",
                    pattern_type=PatternType.BULLISH,
                    start_index=int(i1),
                    end_index=int(len(df) - 1),
                    target_price=target_price,
                    stop_price=stop_price,
                    breakout_level=breakout_level,
                    confidence=confidence,
                    description=desc
                )

        return None

    def _detect_double_top(self, df: pd.DataFrame, swing_highs: List) -> Optional[ChartPattern]:
        """Two highs at same level (within 2%), trough between. Signal: break below neckline."""
        if len(swing_highs) < 2:
            return None

        high_series = self._get_series(df, 'high')
        low_series = self._get_series(df, 'low')
        close_series = self._get_series(df, 'close')

        for idx2 in range(len(swing_highs) - 1, 0, -1):
            i2, p2 = swing_highs[idx2]
            for idx1 in range(idx2 - 1, -1, -1):
                i1, p1 = swing_highs[idx1]

                if (i2 - i1) < 4:
                    continue
                if (i2 - i1) > 120:
                    break

                # Two highs at same level (within 2%)
                max_p = max(p1, p2)
                diff_pct = abs(p1 - p2) / max_p
                if diff_pct > 0.02:
                    continue

                between_lows = low_series.iloc[i1:i2 + 1]
                neckline = float(between_lows.min())

                pattern_height = max_p - neckline
                if pattern_height <= 0.015 * max_p:
                    continue

                between_highs = high_series.iloc[i1:i2 + 1]
                if float(between_highs.max()) > max_p * 1.015:
                    continue

                current_close = float(close_series.iloc[-1])
                lowest_since = float(low_series.iloc[i2:].min())

                target_price = round(max(0.01, neckline - pattern_height), 2)
                stop_price = round(max_p * 1.01, 2)
                breakout_level = round(neckline, 2)

                confidence = 0.70
                if current_close <= neckline:
                    confidence += 0.15
                elif lowest_since <= neckline:
                    confidence += 0.10
                elif current_close <= (max_p - 0.60 * pattern_height):
                    confidence += 0.05

                if diff_pct <= 0.008:
                    confidence += 0.05

                confidence = min(0.95, round(confidence, 2))

                desc = (f"Double Top formed with peaks at {p1:.2f} (bar {i1}) and {p2:.2f} (bar {i2}), "
                        f"neckline at {neckline:.2f}. "
                        f"{'Breakdown confirmed! ' if current_close <= neckline else 'Awaiting neckline breakdown. '}"
                        f"Target: {target_price:.2f}, Stop: {stop_price:.2f}.")

                return ChartPattern(
                    name="Double Top",
                    pattern_type=PatternType.BEARISH,
                    start_index=int(i1),
                    end_index=int(len(df) - 1),
                    target_price=target_price,
                    stop_price=stop_price,
                    breakout_level=breakout_level,
                    confidence=confidence,
                    description=desc
                )

        return None

    def _detect_head_and_shoulders(self, df: pd.DataFrame, swing_highs: List) -> Optional[ChartPattern]:
        """Detect Head and Shoulders (bearish reversal)."""
        if len(swing_highs) < 3:
            return None

        i1, p1 = swing_highs[-3]
        i2, p2 = swing_highs[-2]
        i3, p3 = swing_highs[-1]

        # Head (p2) must be distinctly higher than shoulders (p1 and p3)
        if not (p2 > p1 * 1.015 and p2 > p3 * 1.015):
            return None

        # Shoulders (p1 and p3) should be within 3.5% of each other
        if abs(p1 - p3) / min(p1, p3) > 0.035:
            return None

        low_series = self._get_series(df, 'low')
        close_series = self._get_series(df, 'close')
        neckline = float(low_series.iloc[i1:i3 + 1].min())

        pattern_height = p2 - neckline
        if pattern_height <= 0.02 * p2:
            return None

        current_close = float(close_series.iloc[-1])
        target_price = round(max(0.01, neckline - pattern_height), 2)
        stop_price = round(p2 * 1.01, 2)
        breakout_level = round(neckline, 2)

        confidence = 0.85 if current_close <= neckline else 0.75
        desc = (f"Head and Shoulders formed: Left shoulder {p1:.2f} (bar {i1}), Head {p2:.2f} (bar {i2}), "
                f"Right shoulder {p3:.2f} (bar {i3}), neckline at {neckline:.2f}. "
                f"{'Breakdown confirmed! ' if current_close <= neckline else 'Awaiting neckline breakdown. '}"
                f"Target: {target_price:.2f}, Stop: {stop_price:.2f}.")

        return ChartPattern(
            name="Head and Shoulders",
            pattern_type=PatternType.BEARISH,
            start_index=int(i1),
            end_index=int(len(df) - 1),
            target_price=target_price,
            stop_price=stop_price,
            breakout_level=breakout_level,
            confidence=confidence,
            description=desc
        )

    def _detect_inverse_head_and_shoulders(self, df: pd.DataFrame, swing_lows: List) -> Optional[ChartPattern]:
        """Detect Inverse Head and Shoulders (bullish reversal)."""
        if len(swing_lows) < 3:
            return None

        i1, p1 = swing_lows[-3]
        i2, p2 = swing_lows[-2]
        i3, p3 = swing_lows[-1]

        # Head (p2) must be distinctly lower than shoulders (p1 and p3)
        if not (p2 < p1 * 0.985 and p2 < p3 * 0.985):
            return None

        # Shoulders (p1 and p3) should be within 3.5% of each other
        if abs(p1 - p3) / min(p1, p3) > 0.035:
            return None

        high_series = self._get_series(df, 'high')
        close_series = self._get_series(df, 'close')
        neckline = float(high_series.iloc[i1:i3 + 1].max())

        pattern_height = neckline - p2
        if pattern_height <= 0.02 * neckline:
            return None

        current_close = float(close_series.iloc[-1])
        target_price = round(neckline + pattern_height, 2)
        stop_price = round(p2 * 0.99, 2)
        breakout_level = round(neckline, 2)

        confidence = 0.85 if current_close >= neckline else 0.75
        desc = (f"Inverse Head and Shoulders formed: Left shoulder {p1:.2f} (bar {i1}), Head {p2:.2f} (bar {i2}), "
                f"Right shoulder {p3:.2f} (bar {i3}), neckline at {neckline:.2f}. "
                f"{'Breakout confirmed! ' if current_close >= neckline else 'Awaiting neckline breakout. '}"
                f"Target: {target_price:.2f}, Stop: {stop_price:.2f}.")

        return ChartPattern(
            name="Inverse Head and Shoulders",
            pattern_type=PatternType.BULLISH,
            start_index=int(i1),
            end_index=int(len(df) - 1),
            target_price=target_price,
            stop_price=stop_price,
            breakout_level=breakout_level,
            confidence=confidence,
            description=desc
        )

    def _detect_triangles(self, df: pd.DataFrame, swing_highs: List, swing_lows: List) -> List[ChartPattern]:
        """Detect Ascending, Descending, and Symmetrical Triangles."""
        if len(swing_highs) < 2 or len(swing_lows) < 2:
            return []

        patterns: List[ChartPattern] = []
        close_series = self._get_series(df, 'close')
        current_close = float(close_series.iloc[-1])

        h1_idx, h1_p = swing_highs[-2]
        h2_idx, h2_p = swing_highs[-1]
        l1_idx, l1_p = swing_lows[-2]
        l2_idx, l2_p = swing_lows[-1]

        start_idx = min(h1_idx, l1_idx)
        end_idx = max(h2_idx, l2_idx)
        if end_idx <= start_idx or (end_idx - start_idx) < 5:
            return []

        # Ascending Triangle: Flat resistance highs, rising lows
        is_flat_highs = abs(h1_p - h2_p) / max(h1_p, h2_p) <= 0.02
        is_higher_lows = l2_p > l1_p * 1.015

        if is_flat_highs and is_higher_lows:
            resistance = max(h1_p, h2_p)
            height = resistance - l1_p
            if height > 0.015 * resistance:
                target = round(resistance + height, 2)
                stop = round(l2_p * 0.99, 2)
                conf = 0.85 if current_close >= resistance else 0.72
                patterns.append(ChartPattern(
                    name="Ascending Triangle",
                    pattern_type=PatternType.BULLISH,
                    start_index=int(start_idx),
                    end_index=int(len(df) - 1),
                    target_price=target,
                    stop_price=stop,
                    breakout_level=round(resistance, 2),
                    confidence=conf,
                    description=f"Ascending Triangle: flat resistance at {resistance:.2f} with higher swing lows ({l1_p:.2f} -> {l2_p:.2f}). Target: {target:.2f}."
                ))

        # Descending Triangle: Flat support lows, falling highs
        is_flat_lows = abs(l1_p - l2_p) / min(l1_p, l2_p) <= 0.02
        is_lower_highs = h2_p < h1_p * 0.985

        if is_flat_lows and is_lower_highs:
            support = min(l1_p, l2_p)
            height = h1_p - support
            if height > 0.015 * support:
                target = round(max(0.01, support - height), 2)
                stop = round(h2_p * 1.01, 2)
                conf = 0.85 if current_close <= support else 0.72
                patterns.append(ChartPattern(
                    name="Descending Triangle",
                    pattern_type=PatternType.BEARISH,
                    start_index=int(start_idx),
                    end_index=int(len(df) - 1),
                    target_price=target,
                    stop_price=stop,
                    breakout_level=round(support, 2),
                    confidence=conf,
                    description=f"Descending Triangle: flat support at {support:.2f} with lower swing highs ({h1_p:.2f} -> {h2_p:.2f}). Target: {target:.2f}."
                ))

        # Symmetrical Triangle: Lower highs and higher lows (converging)
        if not is_flat_highs and not is_flat_lows and is_lower_highs and is_higher_lows:
            height = h1_p - l1_p
            if height > 0.02 * h1_p:
                upper_bound = h2_p
                lower_bound = l2_p
                target = round(upper_bound + height * 0.5, 2)
                stop = round(lower_bound * 0.99, 2)
                patterns.append(ChartPattern(
                    name="Symmetrical Triangle",
                    pattern_type=PatternType.NEUTRAL,
                    start_index=int(start_idx),
                    end_index=int(len(df) - 1),
                    target_price=target,
                    stop_price=stop,
                    breakout_level=round(upper_bound, 2),
                    confidence=0.70,
                    description=f"Symmetrical Triangle: converging trendlines between {lower_bound:.2f} and {upper_bound:.2f}. Awaiting breakout direction."
                ))

        return patterns

    def _detect_support_resistance(self, df: pd.DataFrame, swing_highs: List, swing_lows: List) -> dict:
        """Find key support and resistance levels. Returns dict with 'support': [...], 'resistance': [...]."""
        if df is None or len(df) == 0:
            return {'support': [], 'resistance': []}

        close_series = self._get_series(df, 'close')
        high_series = self._get_series(df, 'high')
        low_series = self._get_series(df, 'low')

        current_price = float(close_series.iloc[-1])
        raw_levels = [p for _, p in swing_highs] + [p for _, p in swing_lows]

        # Ensure sufficient reference points
        if len(raw_levels) < 3:
            raw_levels.extend([
                float(low_series.min()),
                float(low_series.tail(min(20, len(df))).min()),
                float(high_series.max()),
                float(high_series.tail(min(20, len(df))).max())
            ])

        raw_levels = sorted(list(set(raw_levels)))
        if not raw_levels:
            return {'support': [], 'resistance': []}

        # Cluster levels within 1.5% of each other
        clusters = []
        curr = [raw_levels[0]]
        for p in raw_levels[1:]:
            if (p - curr[0]) / curr[0] <= 0.015:
                curr.append(p)
            else:
                clusters.append(float(np.mean(curr)))
                curr = [p]
        if curr:
            clusters.append(float(np.mean(curr)))

        # Separate support (below current price) and resistance (above current price)
        support = [round(lvl, 2) for lvl in clusters if lvl <= current_price * 1.002]
        resistance = [round(lvl, 2) for lvl in clusters if lvl >= current_price * 0.998]

        # Sort: support descending (closest support first), resistance ascending (closest resistance first)
        support.sort(reverse=True)
        resistance.sort()

        return {
            'support': support[:5],
            'resistance': resistance[:5]
        }


class PatternDetector:
    """Unified pattern detector combining candlestick and chart patterns."""

    def __init__(self):
        self.candlestick = CandlestickDetector()
        self.chart = ChartPatternDetector()

    def analyze(self, df: pd.DataFrame) -> dict:
        """
        Run all pattern detection. Returns:
        {
            'candlestick_patterns': List[PatternSignal],
            'chart_patterns': List[ChartPattern],
            'support_levels': List[float],
            'resistance_levels': List[float],
            'overall_bias': str,  # "BULLISH", "BEARISH", "NEUTRAL"
            'pattern_score': int  # -5 to +5
        }
        """
        empty_result = {
            'candlestick_patterns': [],
            'chart_patterns': [],
            'support_levels': [],
            'resistance_levels': [],
            'overall_bias': "NEUTRAL",
            'pattern_score': 0
        }

        if df is None or len(df) == 0:
            return empty_result

        # Run candlestick patterns detection on last 5-10 candles
        candlestick_signals = self.candlestick.detect_all(df)

        # Run chart patterns detection on full dataframe
        chart_patterns = self.chart.detect_all(df)

        # Support and resistance levels
        swing_highs, swing_lows = self.chart._find_swing_points(df)
        sr_dict = self.chart._detect_support_resistance(df, swing_highs, swing_lows)
        support_levels = sr_dict.get('support', [])
        resistance_levels = sr_dict.get('resistance', [])

        # Calculate pattern score (-5 to +5) and overall bias
        raw_score = 0.0
        n = len(df)

        # Weight candlestick patterns by reliability and recency
        for s in candlestick_signals:
            distance = max(0, (n - 1) - s.candle_index)
            recency = max(0.4, 1.0 - 0.15 * distance)

            if s.pattern_type == PatternType.BULLISH:
                raw_score += (s.reliability_score * 0.7) * recency
            elif s.pattern_type == PatternType.BEARISH:
                raw_score -= (s.reliability_score * 0.7) * recency

        # Weight chart patterns by confidence
        for p in chart_patterns:
            if p.pattern_type == PatternType.BULLISH:
                raw_score += 2.5 * p.confidence
            elif p.pattern_type == PatternType.BEARISH:
                raw_score -= 2.5 * p.confidence

        pattern_score = int(np.clip(round(raw_score), -5, 5))

        if pattern_score > 0:
            overall_bias = "BULLISH"
        elif pattern_score < 0:
            overall_bias = "BEARISH"
        else:
            overall_bias = "NEUTRAL"

        return {
            'candlestick_patterns': candlestick_signals,
            'chart_patterns': chart_patterns,
            'support_levels': support_levels,
            'resistance_levels': resistance_levels,
            'overall_bias': overall_bias,
            'pattern_score': pattern_score
        }


if __name__ == "__main__":
    # Self-test demonstration with synthetic market data
    print("Testing PatternDetector module...")
    dates = pd.date_range("2026-01-01", periods=60, freq="D")
    
    # Simulate a downward trend followed by a double bottom and breakout
    base = np.linspace(150, 100, 20).tolist() + \
           np.linspace(101, 120, 15).tolist() + \
           np.linspace(119, 100.5, 15).tolist() + \
           np.linspace(101.5, 125, 10).tolist()
    
    test_df = pd.DataFrame({
        'Open': [b - 0.5 for b in base],
        'High': [b + 1.5 for b in base],
        'Low': [b - 1.5 for b in base],
        'Close': base,
        'Volume': [100000 + i * 1000 for i in range(60)]
    }, index=dates)

    detector = PatternDetector()
    results = detector.analyze(test_df)

    print("\n--- Pattern Detection Results ---")
    print(f"Overall Bias: {results['overall_bias']}")
    print(f"Pattern Score: {results['pattern_score']}")
    print(f"Support Levels: {results['support_levels']}")
    print(f"Resistance Levels: {results['resistance_levels']}")
    print(f"Candlestick Patterns Found: {len(results['candlestick_patterns'])}")
    for cp in results['candlestick_patterns']:
        print(f"  - {cp.name} ({cp.pattern_type.value}) at candle {cp.candle_index} [Reliability: {cp.reliability_score}]")
    print(f"Chart Patterns Found: {len(results['chart_patterns'])}")
    for cp in results['chart_patterns']:
        print(f"  - {cp.name} ({cp.pattern_type.value}) [Confidence: {cp.confidence:.2f}]: {cp.description}")
