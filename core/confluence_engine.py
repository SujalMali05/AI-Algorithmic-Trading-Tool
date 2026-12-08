"""
core/confluence_engine.py — The Master Brain of AlgoTrade AI.
Combines all analysis layers (Market Regime, Multi-Timeframe Signals,
Volume, AI Sentiment, Chart Patterns, Support/Resistance, and Event Risk)
into a unified trade decision with a confluence score, grade, and execution levels.
"""

import sys
import os
import math
import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Tuple, Any

import numpy as np
import pandas as pd

# Set up logging
logger = logging.getLogger(__name__)
if not logger.handlers:
    handler = logging.StreamHandler()
    formatter = logging.Formatter("[%(asctime)s] [%(levelname)s] [ConfluenceEngine] %(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

# -------------------------------------------------------------------------
# Dynamic / Graceful Imports from Sibling Modules & Config
# -------------------------------------------------------------------------
try:
    from config.settings import (
        CONFLUENCE_A_PLUS,
        CONFLUENCE_A,
        CONFLUENCE_B,
        CONFLUENCE_C,
        DEFAULT_CAPITAL,
        MAX_RISK_PER_TRADE,
        MAX_POSITION_PCT,
        SL_MULTIPLIER_STRONG_TREND,
        SL_MULTIPLIER_WEAK_TREND,
        SL_MULTIPLIER_RANGING,
        TP1_RATIO,
        TP2_RATIO,
    )
except ImportError:
    CONFLUENCE_A_PLUS = 12
    CONFLUENCE_A = 10
    CONFLUENCE_B = 7
    CONFLUENCE_C = 5
    DEFAULT_CAPITAL = 1000000.0
    MAX_RISK_PER_TRADE = 0.02
    MAX_POSITION_PCT = 0.05
    SL_MULTIPLIER_STRONG_TREND = 2.5
    SL_MULTIPLIER_WEAK_TREND = 2.0
    SL_MULTIPLIER_RANGING = 1.5
    TP1_RATIO = 1.5
    TP2_RATIO = 2.5

try:
    from core.indicators import TechnicalIndicators
except ImportError:
    TechnicalIndicators = None

try:
    from core.regime_detector import RegimeDetector, MarketRegime, RegimeAnalysis
except ImportError:
    RegimeDetector = None
    MarketRegime = None
    RegimeAnalysis = None

try:
    from core.pattern_detector import (
        PatternDetector,
        CandlestickDetector,
        ChartPatternDetector,
        PatternSignal,
        PatternType,
    )
except ImportError:
    PatternDetector = None
    CandlestickDetector = None
    ChartPatternDetector = None
    PatternSignal = None
    PatternType = None

try:
    from core.sentiment_analyzer import SentimentResult, SentimentAnalyzer
except ImportError:
    SentimentResult = None
    SentimentAnalyzer = None

try:
    from core.data_fetcher import DataFetcher
except ImportError:
    DataFetcher = None


# -------------------------------------------------------------------------
# Core Enums and Dataclasses
# -------------------------------------------------------------------------
class TradeSignal(Enum):
    STRONG_BUY = "STRONG BUY"
    BUY = "BUY"
    WEAK_BUY = "WEAK BUY"
    HOLD = "HOLD"
    WEAK_SELL = "WEAK SELL"
    SELL = "SELL"
    STRONG_SELL = "STRONG SELL"
    NO_TRADE = "NO TRADE"


class TradeGrade(Enum):
    A_PLUS = "A+"
    A = "A"
    B = "B"
    C = "C"
    NO_TRADE = "NO TRADE"


@dataclass
class SignalDetail:
    name: str
    signal: str           # "BULLISH", "BEARISH", "NEUTRAL"
    score: int            # points contributed
    max_score: int        # max possible points
    description: str      # human-readable explanation


@dataclass
class TradeDecision:
    symbol: str
    timestamp: datetime
    signal: TradeSignal
    grade: TradeGrade
    confluence_score: int
    max_possible_score: int
    confidence: float              # 0-100%
    
    # Direction
    direction: str                 # "LONG", "SHORT", "NONE"
    
    # Price levels
    entry_price: float
    stop_loss: float
    target_1: float
    target_2: float
    target_3: float
    risk_reward_ratio: float
    
    # Position sizing recommendation
    position_size_pct: float       # % of capital to risk
    
    # Detailed breakdown
    signal_details: List[SignalDetail] = field(default_factory=list)
    
    # Regime info
    market_regime: str = ""
    regime_confidence: float = 0.0
    
    # Summary
    summary: str = ""
    reasons: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


# -------------------------------------------------------------------------
# Confluence Engine
# -------------------------------------------------------------------------
class ConfluenceEngine:
    """
    The Master Confluence Engine. Combines all analysis layers:
    1. Market Regime (0-2 pts)
    2. Higher Timeframe Trend (0-1 pts)  
    3. Primary Timeframe Signal (0-3 pts)
    4. Lower Timeframe Entry Pattern (0-1 pts)
    5. Volume Confirmation (0-2 pts)
    6. AI Sentiment (0-2 pts)
    7. Chart Pattern (0-2 pts)
    8. Clear Path (no major S/R ahead) (0-1 pts)
    9. No Earnings Soon (0-1 pts)
    Total: 0-15 points
    """

    def __init__(self, capital: float = DEFAULT_CAPITAL):
        self.capital = float(capital)
        
        # Instantiate detectors if available
        self.regime_detector = RegimeDetector() if RegimeDetector is not None else None
        self.pattern_detector = PatternDetector() if PatternDetector is not None else None
        self.candlestick_detector = CandlestickDetector() if CandlestickDetector is not None else None
        self.sentiment_analyzer = SentimentAnalyzer() if SentimentAnalyzer is not None else None

    # -------------------------------------------------------------------------
    # Main Analysis Orchestrator
    # -------------------------------------------------------------------------
    def analyze(
        self, 
        df: pd.DataFrame, 
        df_higher_tf: Optional[pd.DataFrame] = None,
        df_lower_tf: Optional[pd.DataFrame] = None,
        sentiment_result: Any = None,
        symbol: str = "",
        current_price: Optional[float] = None,
        precomputed: bool = False,
    ) -> TradeDecision:
        """
        Main method: run all analysis layers and produce a TradeDecision.
        
        Steps:
        1. Import and use RegimeDetector to get market regime
        2. Import and use TechnicalIndicators to calculate all indicators
        3. Import and use PatternDetector to detect patterns
        4. Score each layer
        5. Sum scores to get confluence score
        6. Determine trade grade (A+, A, B, C, NO TRADE)
        7. Calculate entry, stop-loss, targets using ATR
        8. Calculate position size based on grade and risk rules
        9. Generate human-readable summary and reasons
        
        If df_higher_tf is None, skip higher TF check (give 0 pts, not penalty).
        If df_lower_tf is None, skip lower TF check.
        If sentiment_result is None, skip sentiment (give 0 pts).
        """
        now = datetime.now()
        sym = symbol.upper() if symbol else "UNKNOWN"

        # Edge case: DataFrame empty or invalid
        if df is None or not isinstance(df, pd.DataFrame) or len(df) < 5:
            return TradeDecision(
                symbol=sym,
                timestamp=now,
                signal=TradeSignal.NO_TRADE,
                grade=TradeGrade.NO_TRADE,
                confluence_score=0,
                max_possible_score=15,
                confidence=0.0,
                direction="NONE",
                entry_price=0.0,
                stop_loss=0.0,
                target_1=0.0,
                target_2=0.0,
                target_3=0.0,
                risk_reward_ratio=0.0,
                position_size_pct=0.0,
                signal_details=[],
                market_regime="UNKNOWN",
                regime_confidence=0.0,
                summary=f"No trade generated for {sym}: Insufficient price data provided.",
                reasons=[],
                warnings=["Insufficient price data provided (< 5 candles)."]
            )

        # Standardize columns and calculate indicators
        df_proc = self._prepare_dataframe(df, precomputed=precomputed)

        # Determine current market price
        if current_price is None or current_price <= 0:
            current_price = float(df_proc["Close"].iloc[-1])
        else:
            current_price = float(current_price)

        # Collect warnings
        active_warnings: List[str] = []

        # -------------------------------------------------------------
        # 1. Market Regime Layer (0-2 pts)
        # -------------------------------------------------------------
        regime_detail, regime_name, regime_conf = self._score_regime_with_info(df_proc)
        if "Chop" in regime_name or "VOLATILE_CHOP" in regime_name:
            active_warnings.append("Market is in Volatile Chop — high false breakout risk.")
        elif "Extreme" in regime_name or "EXTREME_VOLATILITY" in regime_name:
            active_warnings.append("Extreme Volatility regime detected — reduce position size & widen stops.")

        # -------------------------------------------------------------
        # 2. Higher Timeframe Trend Layer (0-1 pts)
        # -------------------------------------------------------------
        if df_higher_tf is not None and isinstance(df_higher_tf, pd.DataFrame) and len(df_higher_tf) >= 5:
            df_htf_proc = self._prepare_dataframe(df_higher_tf, precomputed=precomputed)
            htf_detail = self._score_higher_tf(df_htf_proc)
        else:
            htf_detail = SignalDetail(
                name="Higher Timeframe Trend",
                signal="NEUTRAL",
                score=0,
                max_score=1,
                description="Higher timeframe data not provided — layer skipped (0 pts)."
            )
            active_warnings.append("Higher timeframe data not provided; multi-timeframe trend alignment unconfirmed.")

        # -------------------------------------------------------------
        # 3. Primary Timeframe Technical Signals (0-3 pts)
        # -------------------------------------------------------------
        primary_detail = self._score_primary_signal(df_proc)

        # -------------------------------------------------------------
        # 4. Lower Timeframe Entry Pattern (0-1 pts)
        # -------------------------------------------------------------
        if df_lower_tf is not None and isinstance(df_lower_tf, pd.DataFrame) and len(df_lower_tf) >= 3:
            df_ltf_proc = self._prepare_dataframe(df_lower_tf, precomputed=precomputed)
            ltf_detail = self._score_lower_tf_entry(df_ltf_proc)
        else:
            ltf_detail = SignalDetail(
                name="Lower Timeframe Entry Pattern",
                signal="NEUTRAL",
                score=0,
                max_score=1,
                description="Lower timeframe data not provided — layer skipped (0 pts)."
            )

        # -------------------------------------------------------------
        # 5. Volume Confirmation Layer (0-2 pts)
        # -------------------------------------------------------------
        volume_detail = self._score_volume(df_proc)
        if "divergence" in volume_detail.description.lower():
            active_warnings.append("Volume divergence detected: price moving without strong volume confirmation.")

        # -------------------------------------------------------------
        # 6. AI Sentiment Layer (0-2 pts)
        # -------------------------------------------------------------
        sentiment_detail = self._score_sentiment(sentiment_result)
        if sentiment_result is None:
            active_warnings.append("Sentiment data not provided — news sentiment skipped.")

        # -------------------------------------------------------------
        # 7. Chart Pattern Layer (0-2 pts)
        # -------------------------------------------------------------
        pattern_detail = self._score_chart_pattern(df_proc)

        # Collect preliminary signals to determine directional consensus
        preliminary_signals = [
            regime_detail,
            htf_detail,
            primary_detail,
            ltf_detail,
            volume_detail,
            sentiment_detail,
            pattern_detail,
        ]

        # Determine overall candidate direction: "LONG", "SHORT", or "NONE"
        direction = self._determine_direction(preliminary_signals)

        # Check for conflict between primary and higher timeframe
        if direction == "LONG" and htf_detail.signal == "BEARISH":
            active_warnings.append("Counter-trend setup: Primary trend is LONG but Higher Timeframe trend is BEARISH.")
        elif direction == "SHORT" and htf_detail.signal == "BULLISH":
            active_warnings.append("Counter-trend setup: Primary trend is SHORT but Higher Timeframe trend is BULLISH.")

        # -------------------------------------------------------------
        # 8. Clear Path Ahead (Support/Resistance) (0-1 pts)
        # -------------------------------------------------------------
        clear_path_detail = self._score_clear_path(df_proc, direction)
        if clear_path_detail.score == 0 and direction != "NONE":
            active_warnings.append(clear_path_detail.description)

        # -------------------------------------------------------------
        # 9. No Earnings Soon Layer (0-1 pts)
        # -------------------------------------------------------------
        earnings_detail = self._score_no_earnings(sym, sentiment_result)
        if earnings_detail.score == 0:
            active_warnings.append("Imminent earnings report or high-impact corporate announcement within 48h.")

        # Final list of all 9 signal details
        all_signals = [
            regime_detail,
            htf_detail,
            primary_detail,
            ltf_detail,
            volume_detail,
            sentiment_detail,
            pattern_detail,
            clear_path_detail,
            earnings_detail,
        ]

        # -------------------------------------------------------------
        # Sum Confluence Score
        # -------------------------------------------------------------
        max_possible_score = 15
        confluence_score = 0
        reasons: List[str] = []

        if direction == "LONG":
            for sig in all_signals:
                if sig.signal == "BULLISH":
                    confluence_score += sig.score
                    if sig.score > 0:
                        reasons.append(f"{sig.name} (+{sig.score} pts): {sig.description}")
                elif sig.name in ["Clear Path (no major S/R ahead)", "No Earnings Soon"] and sig.score > 0:
                    confluence_score += sig.score
                    reasons.append(f"{sig.name} (+{sig.score} pts): {sig.description}")
                elif sig.signal == "BEARISH" and sig.score > 0:
                    active_warnings.append(f"{sig.name} shows BEARISH conflict: {sig.description}")

        elif direction == "SHORT":
            for sig in all_signals:
                if sig.signal == "BEARISH":
                    confluence_score += sig.score
                    if sig.score > 0:
                        reasons.append(f"{sig.name} (+{sig.score} pts): {sig.description}")
                elif sig.name in ["Clear Path (no major S/R ahead)", "No Earnings Soon"] and sig.score > 0:
                    confluence_score += sig.score
                    reasons.append(f"{sig.name} (+{sig.score} pts): {sig.description}")
                elif sig.signal == "BULLISH" and sig.score > 0:
                    active_warnings.append(f"{sig.name} shows BULLISH conflict: {sig.description}")

        else:  # direction == "NONE"
            confluence_score = 0
            reasons.append("No clear directional consensus across technical and regime indicators.")

        # Cap confluence score at max
        confluence_score = min(max_possible_score, max(0, confluence_score))
        confidence = round((confluence_score / max_possible_score) * 100.0, 1)

        # -------------------------------------------------------------
        # Determine Grade and Trade Signal
        # -------------------------------------------------------------
        if direction == "NONE" or confluence_score < CONFLUENCE_C:
            grade = TradeGrade.NO_TRADE
            trade_signal = TradeSignal.NO_TRADE
        elif confluence_score >= CONFLUENCE_A_PLUS:
            grade = TradeGrade.A_PLUS
            trade_signal = TradeSignal.STRONG_BUY if direction == "LONG" else TradeSignal.STRONG_SELL
        elif confluence_score >= CONFLUENCE_A:
            grade = TradeGrade.A
            trade_signal = TradeSignal.BUY if direction == "LONG" else TradeSignal.SELL
        elif confluence_score >= CONFLUENCE_B:
            grade = TradeGrade.B
            trade_signal = TradeSignal.WEAK_BUY if direction == "LONG" else TradeSignal.WEAK_SELL
        elif confluence_score >= CONFLUENCE_C:
            grade = TradeGrade.C
            trade_signal = TradeSignal.HOLD  # Paper trade only
        else:
            grade = TradeGrade.NO_TRADE
            trade_signal = TradeSignal.NO_TRADE

        # -------------------------------------------------------------
        # Calculate Levels: Entry, Stop-Loss, Targets using ATR
        # -------------------------------------------------------------
        levels = self._calculate_levels(df_proc, direction, current_price, regime_name)
        entry_price = levels["entry_price"]
        stop_loss = levels["stop_loss"]
        target_1 = levels["target_1"]
        target_2 = levels["target_2"]
        target_3 = levels["target_3"]
        risk_reward_ratio = levels["risk_reward_ratio"]

        # -------------------------------------------------------------
        # Position Sizing (% of capital to risk)
        # -------------------------------------------------------------
        position_size_pct = self._calculate_position_size(grade, entry_price, stop_loss)

        # Build decision object
        decision = TradeDecision(
            symbol=sym,
            timestamp=now,
            signal=trade_signal,
            grade=grade,
            confluence_score=confluence_score,
            max_possible_score=max_possible_score,
            confidence=confidence,
            direction=direction,
            entry_price=entry_price,
            stop_loss=stop_loss,
            target_1=target_1,
            target_2=target_2,
            target_3=target_3,
            risk_reward_ratio=risk_reward_ratio,
            position_size_pct=position_size_pct,
            signal_details=all_signals,
            market_regime=regime_name,
            regime_confidence=regime_conf,
            summary="",
            reasons=reasons,
            warnings=active_warnings,
        )

        # Generate human-readable summary
        decision.summary = self._generate_summary(decision)

        return decision

    # -------------------------------------------------------------------------
    # Layer 1: Market Regime (0-2 pts)
    # -------------------------------------------------------------------------
    def _score_regime(self, df: pd.DataFrame) -> SignalDetail:
        """Score the market regime alignment. 0-2 points."""
        detail, _, _ = self._score_regime_with_info(df)
        return detail

    def _score_regime_with_info(self, df: pd.DataFrame) -> Tuple[SignalDetail, str, float]:
        """Internal helper returning SignalDetail along with regime name and confidence."""
        # Method 1: Use RegimeDetector if available
        if self.regime_detector is not None:
            try:
                analysis = self.regime_detector.detect(df)
                reg_name = getattr(analysis.regime, "value", str(analysis.regime))
                conf = float(getattr(analysis, "confidence", 75.0))
                trend_dir = getattr(analysis, "trend_direction", "NEUTRAL").upper()

                if "Strong Uptrend" in reg_name or "STRONG_TREND_UP" in reg_name:
                    return (
                        SignalDetail(
                            name="Market Regime",
                            signal="BULLISH",
                            score=2,
                            max_score=2,
                            description=f"Strong Uptrend ({conf:.0f}% confidence) — Trend-following mode active."
                        ),
                        reg_name,
                        conf
                    )
                elif "Strong Downtrend" in reg_name or "STRONG_TREND_DOWN" in reg_name:
                    return (
                        SignalDetail(
                            name="Market Regime",
                            signal="BEARISH",
                            score=2,
                            max_score=2,
                            description=f"Strong Downtrend ({conf:.0f}% confidence) — Short trend-following mode active."
                        ),
                        reg_name,
                        conf
                    )
                elif "Weak Uptrend" in reg_name or "WEAK_TREND_UP" in reg_name:
                    return (
                        SignalDetail(
                            name="Market Regime",
                            signal="BULLISH",
                            score=1,
                            max_score=2,
                            description=f"Weak Uptrend ({conf:.0f}% confidence) — Use tighter trailing stops."
                        ),
                        reg_name,
                        conf
                    )
                elif "Weak Downtrend" in reg_name or "WEAK_TREND_DOWN" in reg_name:
                    return (
                        SignalDetail(
                            name="Market Regime",
                            signal="BEARISH",
                            score=1,
                            max_score=2,
                            description=f"Weak Downtrend ({conf:.0f}% confidence) — Use tighter stops on short setups."
                        ),
                        reg_name,
                        conf
                    )
                elif "Sideways" in reg_name or "RANGING" in reg_name:
                    return (
                        SignalDetail(
                            name="Market Regime",
                            signal="NEUTRAL",
                            score=1,
                            max_score=2,
                            description="Ranging / Sideways market — Mean reversion setups favored."
                        ),
                        reg_name,
                        conf
                    )
                elif "Chop" in reg_name or "VOLATILE_CHOP" in reg_name:
                    return (
                        SignalDetail(
                            name="Market Regime",
                            signal="NEUTRAL",
                            score=0,
                            max_score=2,
                            description="Volatile Chop — Sit out, high risk of false breakouts."
                        ),
                        reg_name,
                        conf
                    )
                else:
                    return (
                        SignalDetail(
                            name="Market Regime",
                            signal="NEUTRAL",
                            score=1,
                            max_score=2,
                            description=f"Regime: {reg_name} (Confidence: {conf:.0f}%)."
                        ),
                        reg_name,
                        conf
                    )
            except Exception as e:
                logger.warning(f"RegimeDetector call failed ({e}), falling back to built-in rules.")

        # Method 2: Fallback regime logic based on ADX, ATR percentile, and Bollinger Band width
        return self._fallback_regime_detection(df)

    def _fallback_regime_detection(self, df: pd.DataFrame) -> Tuple[SignalDetail, str, float]:
        """Built-in regime classification matching the blueprint ADX + Volatility algorithm."""
        try:
            close = df["Close"]
            adx_val = df["ADX"].iloc[-1] if "ADX" in df.columns else 22.0
            atr_pct = df["ATR_Percentile"].iloc[-1] if "ATR_Percentile" in df.columns else 50.0
            bb_pct = df["BB_Width_Percentile"].iloc[-1] if "BB_Width_Percentile" in df.columns else 50.0

            ema55 = df["EMA_55"].iloc[-1] if "EMA_55" in df.columns else close.mean()
            current_close = close.iloc[-1]
            is_above_ema = current_close > ema55

            if adx_val > 25:
                reg_name = "STRONG_TREND_UP" if is_above_ema else "STRONG_TREND_DOWN"
                sig = "BULLISH" if is_above_ema else "BEARISH"
                desc = f"Strong Trend (ADX={adx_val:.1f} > 25, ATR pct={atr_pct:.0f}%) — {'Bullish' if is_above_ema else 'Bearish'} bias."
                return (SignalDetail(name="Market Regime", signal=sig, score=2, max_score=2, description=desc), reg_name, 85.0)

            elif 20 < adx_val <= 25:
                reg_name = "WEAK_TREND_UP" if is_above_ema else "WEAK_TREND_DOWN"
                sig = "BULLISH" if is_above_ema else "BEARISH"
                desc = f"Weak Trend (ADX={adx_val:.1f}, ATR pct={atr_pct:.0f}%) — Tighter stops recommended."
                return (SignalDetail(name="Market Regime", signal=sig, score=1, max_score=2, description=desc), reg_name, 65.0)

            elif adx_val <= 20 and bb_pct < 40:
                reg_name = "RANGING"
                desc = f"Ranging / Sideways (ADX={adx_val:.1f} <= 20, BB width pct={bb_pct:.0f}%) — Mean-reversion favorable."
                return (SignalDetail(name="Market Regime", signal="NEUTRAL", score=1, max_score=2, description=desc), reg_name, 60.0)

            elif adx_val <= 20 and bb_pct > 70:
                reg_name = "VOLATILE_CHOP"
                desc = f"Volatile Chop (ADX={adx_val:.1f} <= 20, BB width pct={bb_pct:.0f}%) — Stand aside."
                return (SignalDetail(name="Market Regime", signal="NEUTRAL", score=0, max_score=2, description=desc), reg_name, 80.0)

            else:
                reg_name = "NORMAL_MARKET"
                sig = "BULLISH" if is_above_ema else "BEARISH"
                desc = f"Normal Market conditions (ADX={adx_val:.1f})."
                return (SignalDetail(name="Market Regime", signal=sig, score=1, max_score=2, description=desc), reg_name, 50.0)

        except Exception as e:
            logger.error(f"Error in fallback regime detection: {e}")
            return (
                SignalDetail(
                    name="Market Regime",
                    signal="NEUTRAL",
                    score=1,
                    max_score=2,
                    description="Standard market regime applied (baseline)."
                ),
                "NEUTRAL",
                50.0
            )

    # -------------------------------------------------------------------------
    # Layer 2: Higher Timeframe Trend (0-1 pts)
    # -------------------------------------------------------------------------
    def _score_higher_tf(self, df_higher: Optional[pd.DataFrame]) -> SignalDetail:
        """
        Score higher timeframe trend alignment. 0-1 points.
        Bullish if price > EMA(55) on higher TF.
        Bearish if price < EMA(55) on higher TF.
        """
        name = "Higher Timeframe Trend"
        if df_higher is None or not isinstance(df_higher, pd.DataFrame) or len(df_higher) < 5:
            return SignalDetail(
                name=name,
                signal="NEUTRAL",
                score=0,
                max_score=1,
                description="Higher timeframe data not provided — layer skipped."
            )

        try:
            close_series = df_higher["Close"]
            current_price = float(close_series.iloc[-1])

            # Use existing EMA_55 or compute
            if "EMA_55" in df_higher.columns:
                ema55 = float(df_higher["EMA_55"].iloc[-1])
            else:
                span = min(55, max(5, len(df_higher)))
                ema55 = float(close_series.ewm(span=span, adjust=False).mean().iloc[-1])

            # Optional check on EMA 200 on higher TF if available
            ema200_msg = ""
            if "EMA_200" in df_higher.columns:
                ema200 = float(df_higher["EMA_200"].iloc[-1])
                ema200_msg = f" & > 200 EMA ({ema200:.2f})" if current_price > ema200 else f" & < 200 EMA ({ema200:.2f})"

            if current_price > ema55:
                pct_above = ((current_price - ema55) / ema55) * 100.0
                return SignalDetail(
                    name=name,
                    signal="BULLISH",
                    score=1,
                    max_score=1,
                    description=f"Higher TF price ({current_price:.2f}) > 55 EMA ({ema55:.2f}, +{pct_above:.1f}%){ema200_msg} — Bullish trend aligned."
                )
            elif current_price < ema55:
                pct_below = ((ema55 - current_price) / ema55) * 100.0
                return SignalDetail(
                    name=name,
                    signal="BEARISH",
                    score=1,
                    max_score=1,
                    description=f"Higher TF price ({current_price:.2f}) < 55 EMA ({ema55:.2f}, -{pct_below:.1f}%){ema200_msg} — Bearish trend aligned."
                )
            else:
                return SignalDetail(
                    name=name,
                    signal="NEUTRAL",
                    score=0,
                    max_score=1,
                    description=f"Higher TF price ({current_price:.2f}) is testing 55 EMA ({ema55:.2f}) — Indecision."
                )
        except Exception as e:
            logger.error(f"Error scoring higher timeframe: {e}")
            return SignalDetail(name=name, signal="NEUTRAL", score=0, max_score=1, description=f"Error analyzing higher TF: {e}")

    # -------------------------------------------------------------------------
    # Layer 3: Primary Timeframe Signal (0-3 pts)
    # -------------------------------------------------------------------------
    def _score_primary_signal(self, df: pd.DataFrame) -> SignalDetail:
        """
        Score primary timeframe technical signals. 0-3 points.
        Evaluates EMA alignment, momentum crossover, RSI, MACD, SuperTrend, and pullback value.
        """
        name = "Primary Timeframe Signal"
        try:
            last = df.iloc[-1]
            prev = df.iloc[-2] if len(df) > 1 else last
            prev2 = df.iloc[-3] if len(df) > 2 else prev

            current_close = float(last["Close"])
            ema8 = float(last.get("EMA_8", current_close))
            ema21 = float(last.get("EMA_21", current_close))
            ema55 = float(last.get("EMA_55", current_close))
            rsi = float(last.get("RSI", 50.0))

            # MACD Histogram
            macd_hist = float(last.get("MACD_Histogram", last.get("MACD_Hist", 0.0)))
            prev_macd_hist = float(prev.get("MACD_Histogram", prev.get("MACD_Hist", 0.0)))
            macd_rising = macd_hist > prev_macd_hist
            macd_falling = macd_hist < prev_macd_hist

            # SuperTrend
            st_val = float(last.get("SuperTrend", current_close))
            st_dir = float(last.get("SuperTrend_Direction", 1 if current_close >= st_val else -1))
            st_bullish = st_dir == 1 or current_close > st_val
            st_bearish = st_dir == -1 or current_close < st_val

            # Pullback to value (within 1.5% of EMA 21 or touched in last 5 candles)
            lookback_n = min(5, len(df))
            recent_lows = df["Low"].iloc[-lookback_n:]
            recent_highs = df["High"].iloc[-lookback_n:]
            recent_ema21 = df["EMA_21"].iloc[-lookback_n:] if "EMA_21" in df.columns else pd.Series([ema21] * lookback_n)

            touched_ema21_bull = any(recent_lows <= recent_ema21 * 1.01)
            touched_ema21_bear = any(recent_highs >= recent_ema21 * 0.99)
            near_ema21_pct = abs(current_close - ema21) / ema21 * 100.0

            # ---------------------
            # Bullish Criteria (out of 6)
            # ---------------------
            bull_conds = []
            if ema8 > ema21 > ema55:
                bull_conds.append("EMA stack (8 > 21 > 55)")
            
            # EMA 8/21 cross recently or expanding
            prev_ema8 = float(prev.get("EMA_8", ema8))
            prev_ema21 = float(prev.get("EMA_21", ema21))
            if (prev_ema8 <= prev_ema21 and ema8 > ema21) or (ema8 > ema21 and (ema8 - ema21) >= (prev_ema8 - prev_ema21)):
                bull_conds.append("EMA 8/21 momentum bullish")

            if 50.0 <= rsi <= 75.0:
                bull_conds.append(f"RSI bullish momentum ({rsi:.1f})")

            if macd_hist > 0 and macd_rising:
                bull_conds.append(f"MACD hist positive & rising (+{macd_hist:.2f})")

            if st_bullish:
                bull_conds.append("Price > SuperTrend")

            if touched_ema21_bull or near_ema21_pct < 1.5:
                bull_conds.append("Pullback to 21 EMA value zone")

            # ---------------------
            # Bearish Criteria (out of 6)
            # ---------------------
            bear_conds = []
            if ema8 < ema21 < ema55:
                bear_conds.append("EMA stack (8 < 21 < 55)")

            if (prev_ema8 >= prev_ema21 and ema8 < ema21) or (ema8 < ema21 and (ema21 - ema8) >= (prev_ema21 - prev_ema8)):
                bear_conds.append("EMA 8/21 momentum bearish")

            if 25.0 <= rsi <= 50.0:
                bear_conds.append(f"RSI bearish momentum ({rsi:.1f})")

            if macd_hist < 0 and macd_falling:
                bear_conds.append(f"MACD hist negative & falling ({macd_hist:.2f})")

            if st_bearish:
                bear_conds.append("Price < SuperTrend")

            if touched_ema21_bear or near_ema21_pct < 1.5:
                bear_conds.append("Retest of 21 EMA resistance zone")

            # Score assignment (0-3 pts)
            bull_count = len(bull_conds)
            bear_count = len(bear_conds)

            if bull_count > bear_count and bull_count >= 2:
                if bull_count >= 5:
                    score = 3
                elif bull_count >= 3:
                    score = 2
                else:
                    score = 1
                desc = f"Bullish technicals ({bull_count}/6 conditions met): " + ", ".join(bull_conds)
                return SignalDetail(name=name, signal="BULLISH", score=score, max_score=3, description=desc)

            elif bear_count > bull_count and bear_count >= 2:
                if bear_count >= 5:
                    score = 3
                elif bear_count >= 3:
                    score = 2
                else:
                    score = 1
                desc = f"Bearish technicals ({bear_count}/6 conditions met): " + ", ".join(bear_conds)
                return SignalDetail(name=name, signal="BEARISH", score=score, max_score=3, description=desc)

            else:
                return SignalDetail(
                    name=name,
                    signal="NEUTRAL",
                    score=0,
                    max_score=3,
                    description=f"Neutral indicators: RSI={rsi:.1f}, MACD Hist={macd_hist:.2f}, mixed EMA alignment."
                )

        except Exception as e:
            logger.error(f"Error scoring primary timeframe signals: {e}")
            return SignalDetail(name=name, signal="NEUTRAL", score=0, max_score=3, description=f"Indicator analysis error: {e}")

    # -------------------------------------------------------------------------
    # Layer 4: Lower Timeframe Entry Pattern (0-1 pts)
    # -------------------------------------------------------------------------
    def _score_lower_tf_entry(self, df_lower: Optional[pd.DataFrame]) -> SignalDetail:
        """
        Score lower timeframe entry pattern. 0-1 points.
        Look for bullish/bearish candlestick patterns.
        """
        name = "Lower Timeframe Entry Pattern"
        if df_lower is None or not isinstance(df_lower, pd.DataFrame) or len(df_lower) < 3:
            return SignalDetail(
                name=name,
                signal="NEUTRAL",
                score=0,
                max_score=1,
                description="Lower timeframe data not provided — layer skipped."
            )

        try:
            # Method 1: Use CandlestickDetector or PatternDetector if available
            if self.candlestick_detector is not None:
                try:
                    patterns = self.candlestick_detector.detect_all(df_lower)
                    if patterns:
                        top = patterns[0]
                        pat_name = getattr(top, "name", str(top))
                        pat_type = getattr(top, "pattern_type", None)
                        pat_type_str = getattr(pat_type, "value", str(pat_type)).upper()

                        if "BULL" in pat_type_str or "BULL" in pat_name.upper():
                            return SignalDetail(
                                name=name,
                                signal="BULLISH",
                                score=1,
                                max_score=1,
                                description=f"Bullish entry trigger ({pat_name}) confirmed on lower timeframe."
                            )
                        elif "BEAR" in pat_type_str or "BEAR" in pat_name.upper():
                            return SignalDetail(
                                name=name,
                                signal="BEARISH",
                                score=1,
                                max_score=1,
                                description=f"Bearish entry trigger ({pat_name}) confirmed on lower timeframe."
                            )
                except Exception as e:
                    logger.debug(f"CandlestickDetector failed ({e}), falling back to internal logic.")

            # Method 2: Internal candlestick pattern analysis on the last 3 candles
            pat = self._detect_candlestick_pattern(df_lower)
            if pat:
                p_name, p_bias, p_desc = pat
                return SignalDetail(
                    name=name,
                    signal=p_bias,
                    score=1,
                    max_score=1,
                    description=f"{p_bias.capitalize()} trigger on lower TF ({p_name}): {p_desc}"
                )

            return SignalDetail(
                name=name,
                signal="NEUTRAL",
                score=0,
                max_score=1,
                description="No clear candlestick entry trigger on lower timeframe."
            )

        except Exception as e:
            logger.error(f"Error scoring lower timeframe: {e}")
            return SignalDetail(name=name, signal="NEUTRAL", score=0, max_score=1, description=f"Lower TF check error: {e}")

    # -------------------------------------------------------------------------
    # Layer 5: Volume Confirmation (0-2 pts)
    # -------------------------------------------------------------------------
    def _score_volume(self, df: pd.DataFrame) -> SignalDetail:
        """
        Score volume confirmation. 0-2 points.
        Check volume vs SMA, OBV direction, VWAP position, and volume divergence.
        """
        name = "Volume Confirmation"
        try:
            if "Volume" not in df.columns or df["Volume"].dropna().empty:
                return SignalDetail(name=name, signal="NEUTRAL", score=0, max_score=2, description="Volume data not available.")

            vol_series = pd.to_numeric(df["Volume"], errors="coerce")
            close_series = df["Close"]

            latest_vol = float(vol_series.iloc[-1]) if pd.notna(vol_series.iloc[-1]) else 0.0
            # Live forming intraday candles on Yahoo/MCX feeds frequently report 0 volume
            # before bar close; fall back cleanly to the latest completed bar if non-zero.
            if latest_vol <= 0 and len(vol_series) >= 2 and pd.notna(vol_series.iloc[-2]) and float(vol_series.iloc[-2]) > 0:
                latest_vol = float(vol_series.iloc[-2])

            non_zero_bars = int((vol_series.tail(20) > 0).sum())
            vol_sma = float(df["Volume_SMA"].iloc[-1]) if "Volume_SMA" in df.columns else float(vol_series.rolling(20, min_periods=5).mean().iloc[-1])
            if pd.isna(vol_sma) or vol_sma <= 0 or latest_vol <= 0 or non_zero_bars < 5:
                return SignalDetail(
                    name=name,
                    signal="NEUTRAL",
                    score=0,
                    max_score=2,
                    description="Volume data unavailable or zero on feed — volume layer neutral."
                )

            vol_ratio = latest_vol / vol_sma

            # OBV slope over last 3 candles
            obv_rising = False
            obv_falling = False
            if "OBV" in df.columns and len(df) >= 3:
                obv = df["OBV"]
                obv_rising = float(obv.iloc[-1]) > float(obv.iloc[-3])
                obv_falling = float(obv.iloc[-1]) < float(obv.iloc[-3])

            # VWAP position
            latest_close = float(close_series.iloc[-1])
            above_vwap = True
            below_vwap = False
            if "VWAP" in df.columns and not pd.isna(df["VWAP"].iloc[-1]):
                vwap_val = float(df["VWAP"].iloc[-1])
                above_vwap = latest_close >= vwap_val
                below_vwap = latest_close < vwap_val

            # Price trend over last 3 candles
            price_rising = float(close_series.iloc[-1]) > float(close_series.iloc[-3]) if len(close_series) >= 3 else False
            price_falling = float(close_series.iloc[-1]) < float(close_series.iloc[-3]) if len(close_series) >= 3 else False

            # Check Divergence (Warning)
            if price_rising and obv_falling and vol_ratio < 0.9:
                return SignalDetail(
                    name=name,
                    signal="NEUTRAL",
                    score=0,
                    max_score=2,
                    description=f"Bearish volume divergence: Price rising on declining volume ({vol_ratio:.1f}x SMA) and falling OBV."
                )
            if price_falling and obv_rising and vol_ratio < 0.9:
                return SignalDetail(
                    name=name,
                    signal="NEUTRAL",
                    score=0,
                    max_score=2,
                    description=f"Bullish volume divergence: Price declining on low volume ({vol_ratio:.1f}x SMA) with accumulation."
                )

            # Bullish Volume Confirmation (+2 institutional surge, +1 VWAP+OBV or >=1.2x VWAP)
            if vol_ratio >= 1.5 and above_vwap and obv_rising:
                return SignalDetail(
                    name=name,
                    signal="BULLISH",
                    score=2,
                    max_score=2,
                    description=f"Strong institutional volume ({vol_ratio:.1f}x 20SMA) + price above VWAP + rising OBV."
                )
            elif (vol_ratio >= 1.2 and above_vwap) or (above_vwap and obv_rising):
                return SignalDetail(
                    name=name,
                    signal="BULLISH",
                    score=1,
                    max_score=2,
                    description=f"Moderate volume confirmation ({vol_ratio:.1f}x 20SMA) with price above VWAP."
                )

            # Bearish Volume Confirmation (+2 institutional surge, +1 VWAP+OBV or >=1.2x VWAP)
            elif vol_ratio >= 1.5 and below_vwap and obv_falling:
                return SignalDetail(
                    name=name,
                    signal="BEARISH",
                    score=2,
                    max_score=2,
                    description=f"Heavy distribution volume ({vol_ratio:.1f}x 20SMA) + price below VWAP + falling OBV."
                )
            elif (vol_ratio >= 1.2 and below_vwap) or (below_vwap and obv_falling):
                return SignalDetail(
                    name=name,
                    signal="BEARISH",
                    score=1,
                    max_score=2,
                    description=f"Moderate selling pressure ({vol_ratio:.1f}x 20SMA) with price below VWAP."
                )

            # Neutral
            else:
                return SignalDetail(
                    name=name,
                    signal="NEUTRAL",
                    score=0,
                    max_score=2,
                    description=f"Average volume activity ({vol_ratio:.1f}x 20SMA); no distinct volume edge."
                )

        except Exception as e:
            logger.error(f"Error scoring volume: {e}")
            return SignalDetail(name=name, signal="NEUTRAL", score=0, max_score=2, description=f"Volume analysis error: {e}")

    # -------------------------------------------------------------------------
    # Layer 6: AI Sentiment (0-2 pts)
    # -------------------------------------------------------------------------
    def _score_sentiment(self, sentiment_result: Any) -> SignalDetail:
        """
        Score sentiment analysis. 0-2 points.
        Accepts SentimentResult dataclass, dict, or float score.
        """
        name = "AI Sentiment"
        if sentiment_result is None:
            return SignalDetail(
                name=name,
                signal="NEUTRAL",
                score=0,
                max_score=2,
                description="Sentiment analysis not provided — skipped (0 pts)."
            )

        try:
            # Extract score and signal
            score_val = 0.0
            sig_label = "NEUTRAL"

            # Check if it has confluence_points directly
            if hasattr(sentiment_result, "confluence_points"):
                pts = int(getattr(sentiment_result, "confluence_points"))
                sig = str(getattr(sentiment_result, "signal", "NEUTRAL")).upper()
                sc = float(getattr(sentiment_result, "overall_score", 0.0))
                bias = "BULLISH" if "BULL" in sig else ("BEARISH" if "BEAR" in sig else "NEUTRAL")
                return SignalDetail(
                    name=name,
                    signal=bias,
                    score=min(2, max(0, pts)),
                    max_score=2,
                    description=f"AI news sentiment ({sc:+.2f}, {sig}) based on multi-source news pipeline."
                )

            elif isinstance(sentiment_result, dict):
                score_val = float(sentiment_result.get("overall_score", sentiment_result.get("score", 0.0)))
                sig_label = str(sentiment_result.get("signal", "NEUTRAL")).upper()

            elif isinstance(sentiment_result, (int, float)):
                score_val = float(sentiment_result)

            elif hasattr(sentiment_result, "overall_score"):
                score_val = float(getattr(sentiment_result, "overall_score"))
                sig_label = str(getattr(sentiment_result, "signal", "NEUTRAL")).upper()

            # Rule from blueprint:
            # score > 0.5: BULLISH (+2 pts)
            # score > 0.3: MILD_BULL (+1 pt)
            # score < -0.5: BEARISH (+2 pts)
            # score < -0.3: MILD_BEAR (+1 pt)
            if score_val >= 0.5:
                return SignalDetail(
                    name=name,
                    signal="BULLISH",
                    score=2,
                    max_score=2,
                    description=f"Strong bullish news sentiment ({score_val:+.2f}) confirms buying pressure."
                )
            elif score_val >= 0.3:
                return SignalDetail(
                    name=name,
                    signal="BULLISH",
                    score=1,
                    max_score=2,
                    description=f"Mild bullish news sentiment ({score_val:+.2f})."
                )
            elif score_val <= -0.5:
                return SignalDetail(
                    name=name,
                    signal="BEARISH",
                    score=2,
                    max_score=2,
                    description=f"Strong bearish news sentiment ({score_val:+.2f}) confirms selling pressure."
                )
            elif score_val <= -0.3:
                return SignalDetail(
                    name=name,
                    signal="BEARISH",
                    score=1,
                    max_score=2,
                    description=f"Mild bearish news sentiment ({score_val:+.2f})."
                )
            else:
                return SignalDetail(
                    name=name,
                    signal="NEUTRAL",
                    score=0,
                    max_score=2,
                    description=f"Neutral news sentiment ({score_val:+.2f}); no sentiment edge."
                )

        except Exception as e:
            logger.error(f"Error scoring sentiment: {e}")
            return SignalDetail(name=name, signal="NEUTRAL", score=0, max_score=2, description=f"Sentiment parsing error: {e}")

    # -------------------------------------------------------------------------
    # Layer 7: Chart Pattern (0-2 pts)
    # -------------------------------------------------------------------------
    def _score_chart_pattern(self, df: pd.DataFrame) -> SignalDetail:
        """
        Score chart patterns. 0-2 points.
        Checks for Double Bottom/Top, Triangles, Flags, or 20-candle channel breakouts.
        """
        name = "Chart Pattern"
        try:
            # Method 1: Use ChartPatternDetector directly when available (avoids unused candlestick/S&R passes)
            if self.pattern_detector is not None:
                try:
                    df_pat = df.tail(80) if len(df) > 80 else df
                    if hasattr(self.pattern_detector, "chart") and hasattr(self.pattern_detector.chart, "detect_all"):
                        chart_pats = self.pattern_detector.chart.detect_all(df_pat)
                    else:
                        res = self.pattern_detector.analyze(df_pat)
                        chart_pats = res.get("chart_patterns", [])
                    if chart_pats:
                        curr_close = float(df_pat["Close"].iloc[-1])
                        confirmed_pats = []
                        for cp in chart_pats:
                            p_name = getattr(cp, "name", str(cp))
                            p_desc = str(getattr(cp, "description", "") or "")
                            p_lower = p_name.lower()
                            is_bull = any(x in p_lower for x in ["bottom", "bull", "ascending", "inverse", "cup"])
                            is_bear = any(x in p_lower for x in ["top", "bear", "descending", "head and shoulders"])
                            brk_lvl = getattr(cp, "breakout_level", None)
                            if "awaiting" in p_desc.lower():
                                # Verify price actually crossed breakout level before treating as confirmed
                                if brk_lvl and float(brk_lvl) > 0:
                                    if is_bull and curr_close < float(brk_lvl):
                                        continue
                                    if is_bear and curr_close > float(brk_lvl):
                                        continue
                                else:
                                    continue
                            confirmed_pats.append((cp, is_bull, is_bear))

                        if confirmed_pats:
                            # If conflicting confirmed patterns exist at the same confidence tier, skip biased score
                            has_bull = any(b for _, b, _ in confirmed_pats)
                            has_bear = any(r for _, _, r in confirmed_pats)
                            if not (has_bull and has_bear):
                                top, is_bull, is_bear = confirmed_pats[0]
                                p_name = getattr(top, "name", str(top))
                                raw_conf = float(getattr(top, "confidence", 0.80) or 0.80)
                                conf_pct = raw_conf * 100.0 if raw_conf <= 1.0 else raw_conf
                                sig = "BULLISH" if is_bull else ("BEARISH" if is_bear else "NEUTRAL")
                                score = 2 if conf_pct >= 70.0 else 1
                                return SignalDetail(
                                    name=name,
                                    signal=sig,
                                    score=score,
                                    max_score=2,
                                    description=f"Confirmed {p_name} ({conf_pct:.0f}% confidence)."
                                )
                except Exception as e:
                    logger.debug(f"PatternDetector analyze failed ({e}), falling back to built-in.")

            # Method 2: Internal Chart Pattern Detection
            patterns = self._detect_chart_patterns(df)
            if patterns:
                top = patterns[0]
                return SignalDetail(
                    name=name,
                    signal=top["signal"],
                    score=top["score"],
                    max_score=2,
                    description=top["description"]
                )

            return SignalDetail(
                name=name,
                signal="NEUTRAL",
                score=0,
                max_score=2,
                description="No distinct classical chart pattern detected on the primary timeframe."
            )

        except Exception as e:
            logger.error(f"Error scoring chart pattern: {e}")
            return SignalDetail(name=name, signal="NEUTRAL", score=0, max_score=2, description=f"Pattern analysis error: {e}")

    # -------------------------------------------------------------------------
    # Layer 8: Clear Path Ahead (0-1 pts)
    # -------------------------------------------------------------------------
    def _score_clear_path(self, df: pd.DataFrame, direction: str) -> SignalDetail:
        """
        Check if there's major support/resistance ahead. 0-1 points.
        Bullish: Nearest resistance must be > 2% away (or > 1.5 ATR) for a clear path.
        Bearish: Nearest support must be > 2% below for a clear path down.
        """
        name = "Clear Path (no major S/R ahead)"
        if direction == "NONE":
            return SignalDetail(
                name=name,
                signal="NEUTRAL",
                score=0,
                max_score=1,
                description="No directional trade setup to assess path."
            )

        try:
            close = float(df["Close"].iloc[-1])
            atr_val = float(df["ATR"].iloc[-1]) if "ATR" in df.columns else (close * 0.015)

            # Find swing highs and swing lows as key S/R levels
            highs = df["High"].rolling(window=10, center=True).max().dropna().unique()
            lows = df["Low"].rolling(window=10, center=True).min().dropna().unique()

            # Add Bollinger Bands and 200 EMA to S/R consideration
            if "BB_Upper" in df.columns:
                highs = np.append(highs, float(df["BB_Upper"].iloc[-1]))
            if "BB_Lower" in df.columns:
                lows = np.append(lows, float(df["BB_Lower"].iloc[-1]))
            if "EMA_200" in df.columns:
                ema200 = float(df["EMA_200"].iloc[-1])
                if ema200 > close:
                    highs = np.append(highs, ema200)
                else:
                    lows = np.append(lows, ema200)

            if direction == "LONG":
                # Find resistance above current price
                overhead = [h for h in highs if h > close * 1.002]
                if overhead:
                    nearest_res = float(min(overhead))
                    dist_pct = ((nearest_res - close) / close) * 100.0
                    dist_atr = (nearest_res - close) / atr_val if atr_val > 0 else 2.0

                    if dist_pct >= 2.0 or dist_atr >= 1.5:
                        return SignalDetail(
                            name=name,
                            signal="BULLISH",
                            score=1,
                            max_score=1,
                            description=f"Clear path ahead. Nearest major resistance at {nearest_res:.2f} (+{dist_pct:.1f}%, {dist_atr:.1f} ATR away)."
                        )
                    else:
                        return SignalDetail(
                            name=name,
                            signal="NEUTRAL",
                            score=0,
                            max_score=1,
                            description=f"Resistance ceiling at {nearest_res:.2f} (+{dist_pct:.1f}%, only {dist_atr:.1f} ATR away) limits upside."
                        )
                else:
                    return SignalDetail(
                        name=name,
                        signal="BULLISH",
                        score=1,
                        max_score=1,
                        description="Blue sky territory: Price trading at multi-period highs with no immediate overhead resistance."
                    )

            elif direction == "SHORT":
                # Find support below current price
                underneath = [l for l in lows if l < close * 0.998]
                if underneath:
                    nearest_sup = float(max(underneath))
                    dist_pct = ((close - nearest_sup) / close) * 100.0
                    dist_atr = (close - nearest_sup) / atr_val if atr_val > 0 else 2.0

                    if dist_pct >= 2.0 or dist_atr >= 1.5:
                        return SignalDetail(
                            name=name,
                            signal="BEARISH",
                            score=1,
                            max_score=1,
                            description=f"Clear path below. Nearest major support at {nearest_sup:.2f} (-{dist_pct:.1f}%, {dist_atr:.1f} ATR away)."
                        )
                    else:
                        return SignalDetail(
                            name=name,
                            signal="NEUTRAL",
                            score=0,
                            max_score=1,
                            description=f"Strong support floor at {nearest_sup:.2f} (-{dist_pct:.1f}%, only {dist_atr:.1f} ATR away) limits downside."
                        )
                else:
                    return SignalDetail(
                        name=name,
                        signal="BEARISH",
                        score=1,
                        max_score=1,
                        description="Fresh breakdown: Price trading below key structural lows with open downside room."
                    )

            return SignalDetail(name=name, signal="NEUTRAL", score=0, max_score=1, description="Path neutral.")

        except Exception as e:
            logger.error(f"Error checking clear path: {e}")
            return SignalDetail(name=name, signal="NEUTRAL", score=0, max_score=1, description=f"S/R calculation error: {e}")

    # -------------------------------------------------------------------------
    # Layer 9: No Earnings Soon (0-1 pts)
    # -------------------------------------------------------------------------
    def _score_no_earnings(self, symbol: str, sentiment_result: Any = None) -> SignalDetail:
        """
        Check if there are earnings or binary corporate events scheduled within 48 hours.
        0-1 points. (1 pt if clear, 0 if earnings soon).
        """
        name = "No Earnings Soon"
        try:
            # Check sentiment result categories or keywords if available
            if sentiment_result is not None:
                # Check category in sentiment items
                all_news = getattr(sentiment_result, "all_news", [])
                if isinstance(all_news, list):
                    for item in all_news:
                        cat = getattr(item, "category", "")
                        title = getattr(item, "title", "").lower()
                        if cat == "earnings" or any(w in title for w in ["earnings call", "quarterly results", "q1 results", "q2 results", "q3 results", "q4 results"]):
                            return SignalDetail(
                                name=name,
                                signal="NEUTRAL",
                                score=0,
                                max_score=1,
                                description="Earnings announcement / quarterly results detected within lookback window — Event risk active."
                            )

            # In the absence of an imminent earnings event detected
            return SignalDetail(
                name=name,
                signal="BULLISH",  # Agrees with trade execution safety
                score=1,
                max_score=1,
                description="No imminent earnings or high-impact corporate announcements detected within 48h."
            )
        except Exception as e:
            logger.debug(f"Earnings check note: {e}")
            return SignalDetail(name=name, signal="BULLISH", score=1, max_score=1, description="No major corporate event risks found.")

    # -------------------------------------------------------------------------
    # Direction Determination
    # -------------------------------------------------------------------------
    def _determine_direction(self, signal_details: List[SignalDetail]) -> str:
        """
        Determine overall candidate direction from preliminary signal details.
        Counts bullish vs bearish votes weighted by their score and layer priority.
        """
        bullish_score = 0
        bearish_score = 0
        primary_dir = "NEUTRAL"
        regime_dir = "NEUTRAL"

        for s in signal_details:
            if s.signal == "BULLISH":
                bullish_score += s.score
            elif s.signal == "BEARISH":
                bearish_score += s.score

            if s.name == "Primary Timeframe Signal":
                primary_dir = s.signal
            elif s.name == "Market Regime":
                regime_dir = s.signal

        # Clear directional majority
        if bullish_score > bearish_score and bullish_score >= 3:
            return "LONG"
        elif bearish_score > bullish_score and bearish_score >= 3:
            return "SHORT"

        # Break close votes using Primary Signal, then Market Regime
        if primary_dir == "BULLISH" and bullish_score >= bearish_score and bullish_score >= 2:
            return "LONG"
        elif primary_dir == "BEARISH" and bearish_score >= bullish_score and bearish_score >= 2:
            return "SHORT"

        if regime_dir == "BULLISH" and bullish_score >= bearish_score and bullish_score >= 2:
            return "LONG"
        elif regime_dir == "BEARISH" and bearish_score >= bullish_score and bearish_score >= 2:
            return "SHORT"

        return "NONE"

    # -------------------------------------------------------------------------
    # Price Levels Calculation (ATR-based Stop-Loss and Targets)
    # -------------------------------------------------------------------------
    def _calculate_levels(
        self, 
        df: pd.DataFrame, 
        direction: str, 
        entry_price: float,
        regime: str = ""
    ) -> Dict[str, float]:
        """
        Calculate stop-loss and targets using ATR.
        Stop: entry -/+ ATR * multiplier (based on regime)
        T1: 1.5R, T2: 2.5R, T3: trailing / 3.5R
        """
        if direction == "NONE" or entry_price <= 0:
            return {
                "entry_price": round(entry_price, 2),
                "stop_loss": round(entry_price, 2),
                "target_1": round(entry_price, 2),
                "target_2": round(entry_price, 2),
                "target_3": round(entry_price, 2),
                "risk_reward_ratio": 0.0,
            }

        # Retrieve ATR or approximate as 1.5% of price
        atr = float(df["ATR"].iloc[-1]) if "ATR" in df.columns and not pd.isna(df["ATR"].iloc[-1]) else (entry_price * 0.015)
        if atr <= 0:
            atr = entry_price * 0.015

        # Multiplier based on regime
        reg_upper = regime.upper()
        if "STRONG_TREND" in reg_upper or "STRONG UPTREND" in reg_upper or "STRONG DOWNTREND" in reg_upper:
            multiplier = SL_MULTIPLIER_STRONG_TREND  # 2.5
        elif "WEAK_TREND" in reg_upper or "WEAK UPTREND" in reg_upper or "WEAK DOWNTREND" in reg_upper:
            multiplier = SL_MULTIPLIER_WEAK_TREND    # 2.0
        elif "RANGING" in reg_upper or "SIDEWAYS" in reg_upper:
            multiplier = SL_MULTIPLIER_RANGING       # 1.5
        else:
            multiplier = 2.0

        risk_per_share = atr * multiplier

        if direction == "LONG":
            stop_loss = entry_price - risk_per_share
            target_1 = entry_price + (risk_per_share * TP1_RATIO)  # 1.5R
            target_2 = entry_price + (risk_per_share * TP2_RATIO)  # 2.5R
            target_3 = entry_price + (risk_per_share * 3.5)        # 3.5R runner
            rr = round(TP2_RATIO, 2)
        else:  # SHORT
            stop_loss = entry_price + risk_per_share
            target_1 = entry_price - (risk_per_share * TP1_RATIO)  # 1.5R
            target_2 = entry_price - (risk_per_share * TP2_RATIO)  # 2.5R
            target_3 = entry_price - (risk_per_share * 3.5)        # 3.5R runner
            rr = round(TP2_RATIO, 2)

        def _tick05(px: float) -> float:
            return round(max(0.05, round(float(px) * 20.0) / 20.0), 2)

        return {
            "entry_price": _tick05(entry_price),
            "stop_loss": _tick05(stop_loss),
            "target_1": _tick05(target_1),
            "target_2": _tick05(target_2),
            "target_3": _tick05(target_3),
            "risk_reward_ratio": rr,
        }

    # -------------------------------------------------------------------------
    # Position Sizing
    # -------------------------------------------------------------------------
    def _calculate_position_size(self, grade: TradeGrade, entry: float, stop: float) -> float:
        """
        Calculate position size as % of capital to risk.
        A+ = full size (2.0% risk), A = 75% (1.5% risk), B = 50% (1.0% risk), C = paper only (0.0%).
        Never risk more than 2% of capital per trade.
        """
        max_risk_pct = MAX_RISK_PER_TRADE * 100.0  # 2.0%

        if grade == TradeGrade.A_PLUS:
            return round(max_risk_pct * 1.0, 2)     # 2.0%
        elif grade == TradeGrade.A:
            return round(max_risk_pct * 0.75, 2)    # 1.5%
        elif grade == TradeGrade.B:
            return round(max_risk_pct * 0.50, 2)    # 1.0%
        elif grade == TradeGrade.C:
            return 0.0  # Paper trade tracking only
        else:
            return 0.0  # No trade

    # -------------------------------------------------------------------------
    # Human-Readable Summary Generator
    # -------------------------------------------------------------------------
    def _generate_summary(self, decision: TradeDecision) -> str:
        """Generate a detailed, human-readable summary of the trade decision."""
        d = decision
        sym = d.symbol
        sig_str = d.signal.value
        grade_str = d.grade.value

        lines = [
            f"==================================================================",
            f"  TRADE DECISION REPORT: {sym} — {sig_str} (Grade: {grade_str})",
            f"==================================================================",
            f"Timestamp:          {d.timestamp.strftime('%Y-%m-%d %H:%M:%S')}",
            f"Confluence Score:   {d.confluence_score}/{d.max_possible_score} ({d.confidence:.1f}% Confidence)",
            f"Direction:          {d.direction}",
            f"Market Regime:      {d.market_regime} (Confidence: {d.regime_confidence:.0f}%)",
            "",
            "--- TRADE EXECUTION LEVELS ---",
            f"Entry Price:        {d.entry_price:,.2f}",
            f"Stop-Loss:          {d.stop_loss:,.2f} ({abs(d.entry_price - d.stop_loss):,.2f} risk/share, {abs((d.entry_price - d.stop_loss)/d.entry_price)*100:.2f}%)" if d.entry_price > 0 else "Stop-Loss: N/A",
            f"Target 1 (1.5R):    {d.target_1:,.2f} (Scale 33%)",
            f"Target 2 (2.5R):    {d.target_2:,.2f} (Scale 33%)",
            f"Target 3 (Runner):  {d.target_3:,.2f} (Trail stop for 34%)",
            f"Risk/Reward:        1 : {d.risk_reward_ratio:.2f}",
            f"Risk Allocation:    {d.position_size_pct:.2f}% of total capital",
            "",
            "--- ANALYSIS LAYERS BREAKDOWN ---",
        ]

        for s in d.signal_details:
            lines.append(f"  • {s.name:<32} [{s.signal:<7}] {s.score}/{s.max_score} pts — {s.description}")

        if d.reasons:
            lines.append("")
            lines.append("--- KEY REASONS FOR TRADE ---")
            for r in d.reasons:
                lines.append(f"  [+] {r}")

        if d.warnings:
            lines.append("")
            lines.append("--- RISK WARNINGS & WATCHOUTS ---")
            for w in d.warnings:
                lines.append(f"  [!] {w}")

        lines.append("==================================================================")
        return "\n".join(lines)

    # -------------------------------------------------------------------------
    # Watchlist Scanner
    # -------------------------------------------------------------------------
    def scan_watchlist(
        self, 
        symbols: List[str], 
        data_fetcher: Any = None
    ) -> List[TradeDecision]:
        """
        Scan a list of symbols and return trade decisions sorted by confluence score.
        Skip symbols with errors. Only return actionable signals (grade B or above).
        """
        decisions: List[TradeDecision] = []
        fetcher = data_fetcher

        # Try to initialize DataFetcher if not passed
        if fetcher is None and DataFetcher is not None:
            try:
                fetcher = DataFetcher()
            except Exception as e:
                logger.warning(f"Could not initialize DataFetcher: {e}")

        logger.info(f"Scanning watchlist of {len(symbols)} symbols...")

        for sym in symbols:
            try:
                df = None
                df_higher = None
                df_lower = None

                # Fetch using data_fetcher
                if fetcher is not None and hasattr(fetcher, "get_stock_data"):
                    try:
                        df = fetcher.get_stock_data(sym, period="1y", interval="1d")
                        # Try to get higher timeframe (e.g. weekly) if method supports it
                        try:
                            df_higher = fetcher.get_stock_data(sym, period="2y", interval="1wk")
                        except Exception:
                            df_higher = None
                    except Exception as e:
                        logger.warning(f"Fetcher failed for {sym}: {e}")

                # Fallback to yfinance if df is empty
                if df is None or df.empty:
                    try:
                        import yfinance as yf
                        ticker = yf.Ticker(sym)
                        df = ticker.history(period="1y", interval="1d")
                        try:
                            df_higher = ticker.history(period="2y", interval="1wk")
                        except Exception:
                            df_higher = None
                    except Exception as yf_err:
                        logger.warning(f"yfinance failed for {sym}: {yf_err}")
                        continue

                if df is None or len(df) < 10:
                    logger.warning(f"Skipping {sym}: Insufficient historical data.")
                    continue

                # Run confluence analysis
                decision = self.analyze(
                    df=df,
                    df_higher_tf=df_higher,
                    df_lower_tf=df_lower,
                    symbol=sym
                )

                # Filter actionable signals: Grade B or above (A+, A, B)
                if decision.grade in [TradeGrade.A_PLUS, TradeGrade.A, TradeGrade.B]:
                    decisions.append(decision)
                    logger.info(f"Found actionable setup: {sym} -> {decision.signal.value} (Grade: {decision.grade.value}, Score: {decision.confluence_score}/15)")

            except Exception as e:
                logger.error(f"Error scanning {sym}: {e}")
                continue

        # Sort descending by confluence score and confidence
        decisions.sort(key=lambda x: (x.confluence_score, x.confidence), reverse=True)
        logger.info(f"Scan complete. {len(decisions)} actionable trades found.")
        return decisions

    @staticmethod
    def passes_quality_filters(
        decision: Any,
        is_intraday: bool = True,
        effective_score: Optional[int] = None,
        bar_hour_ist: Optional[int] = None,
        bar_minute_ist: int = 0,
        is_mcx: bool = False,
        breadth_score: Optional[float] = None,
    ) -> Tuple[bool, str]:
        """
        Shared directional entry quality gate used by both AutoTrader and Backtester:
        1. Counter-trend setups vs Higher Timeframe (1d) on intraday require Score >= 8/15
           unless Index Constituent Breadth strongly confirms the intraday move (>= ±40%).
        2. Sideways/Ranging or Volatile Chop intraday regimes require Score >= 8/15;
           Extreme Volatility requires Score >= 9/15.
        3. Equity & Index F&O skip the noisy 09:15–09:29 IST opening range and block new entries
           after 15:10 IST (ahead of 15:15/15:25 square-off).
        4. MCX commodities during low-liquidity morning chop (< 14:00 IST) require Score >= 8/15
           and pause new intraday entries at >= 23:00 IST (ahead of 23:25 square-off).
        """
        score = int(effective_score if effective_score is not None else getattr(decision, "confluence_score", 0))
        direction = str(getattr(decision, "direction", "NONE"))
        if direction not in ("LONG", "SHORT"):
            return True, ""

        if not is_intraday:
            return True, ""

        if bar_hour_ist is not None:
            if is_mcx:
                if bar_hour_ist >= 23:
                    return False, "MCX late-session cutoff (>= 23:00 IST)"
            else:
                if (bar_hour_ist == 9 and bar_minute_ist < 30) or bar_hour_ist < 9:
                    return False, "NSE/BSE opening range guard (< 09:30 IST)"
                if (bar_hour_ist == 15 and bar_minute_ist >= 10) or bar_hour_ist >= 16:
                    return False, "NSE/BSE late-session cutoff (>= 15:10 IST)"

        breadth_confirms = (
            breadth_score is not None
            and (
                (direction == "LONG" and float(breadth_score) >= 40.0)
                or (direction == "SHORT" and float(breadth_score) <= -40.0)
            )
        )

        warnings = getattr(decision, "warnings", []) or []
        is_counter_trend = any("Counter-trend setup" in str(w) for w in warnings)
        if is_counter_trend and not breadth_confirms and score < 8:
            return False, f"Counter-trend vs 1D HTF blocked (Score {score}/15 < 8)"

        regime_up = str(getattr(decision, "market_regime", "") or "").upper()
        if "EXTREME" in regime_up and score < 9:
            return False, f"Extreme Volatility blocked (Score {score}/15 < 9)"
        if ("RANGING" in regime_up or "SIDEWAYS" in regime_up or "CHOP" in regime_up) and score < 8:
            return False, f"{getattr(decision, 'market_regime', 'Choppy')} regime blocked (Score {score}/15 < 8)"

        if is_mcx and bar_hour_ist is not None and bar_hour_ist < 14 and score < 8:
            return False, f"MCX morning low-liquidity (< 14:00 IST) requires Score >= 8 (got {score}/15)"

        return True, ""

    # -------------------------------------------------------------------------
    # Internal DataFrame & Indicator Helper
    # -------------------------------------------------------------------------
    def _prepare_dataframe(self, df: pd.DataFrame, precomputed: bool = False) -> pd.DataFrame:
        """
        Standardizes columns and computes all needed indicators.
        Uses TechnicalIndicators if available, or calculates reliable fallbacks.
        When precomputed=True and core indicator columns exist, avoids redundant O(N) recomputation.
        """
        if precomputed and all(
            c in df.columns for c in ("EMA_8", "EMA_21", "EMA_55", "EMA_200", "ATR", "RSI", "MACD")
        ):
            return df

        df_out = df.copy()

        # Standardize column casing
        col_map = {c: c.capitalize() for c in df_out.columns if c.lower() in ["open", "high", "low", "close", "volume"]}
        df_out.rename(columns=col_map, inplace=True)

        # Use TechnicalIndicators module if imported
        if TechnicalIndicators is not None:
            try:
                df_out = TechnicalIndicators.add_all_indicators(df_out)
            except Exception as e:
                logger.debug(f"TechnicalIndicators.add_all_indicators encountered error: {e}")

        # Ensure all required indicators are present
        close = df_out["Close"]
        high = df_out["High"] if "High" in df_out.columns else close
        low = df_out["Low"] if "Low" in df_out.columns else close
        volume = df_out["Volume"] if "Volume" in df_out.columns else pd.Series(100000, index=df_out.index)

        # EMAs
        for p in [8, 21, 55, 200]:
            col = f"EMA_{p}"
            if col not in df_out.columns:
                df_out[col] = close.ewm(span=p, adjust=False).mean()

        # ATR(14)
        if "ATR" not in df_out.columns:
            prev_close = close.shift(1).fillna(close)
            tr = pd.concat([
                high - low,
                (high - prev_close).abs(),
                (low - prev_close).abs()
            ], axis=1).max(axis=1)
            df_out["ATR"] = tr.rolling(window=14, min_periods=1).mean()

        # ATR Percentile Rank (lookback 50)
        if "ATR_Percentile" not in df_out.columns:
            atr = df_out["ATR"]
            df_out["ATR_Percentile"] = atr.rolling(window=50, min_periods=10).apply(
                lambda s: (s < s.iloc[-1]).mean() * 100.0 if len(s) > 0 else 50.0, raw=False
            ).fillna(50.0)

        # RSI(14)
        if "RSI" not in df_out.columns:
            delta = close.diff()
            gain = delta.clip(lower=0)
            loss = -delta.clip(upper=0)
            avg_gain = gain.rolling(window=14, min_periods=1).mean()
            avg_loss = loss.rolling(window=14, min_periods=1).mean()
            rs = avg_gain / avg_loss.replace(0, 1e-9)
            df_out["RSI"] = 100.0 - (100.0 / (1.0 + rs))

        # MACD(12, 26, 9)
        if "MACD_Histogram" not in df_out.columns and "MACD_Hist" not in df_out.columns:
            ema12 = close.ewm(span=12, adjust=False).mean()
            ema26 = close.ewm(span=26, adjust=False).mean()
            macd_line = ema12 - ema26
            macd_signal = macd_line.ewm(span=9, adjust=False).mean()
            df_out["MACD"] = macd_line
            df_out["MACD_Signal"] = macd_signal
            df_out["MACD_Histogram"] = macd_line - macd_signal

        # Bollinger Bands(20, 2)
        if "BB_Upper" not in df_out.columns:
            sma20 = close.rolling(window=20, min_periods=1).mean()
            std20 = close.rolling(window=20, min_periods=1).std().fillna(0)
            df_out["BB_Middle"] = sma20
            df_out["BB_Upper"] = sma20 + (2.0 * std20)
            df_out["BB_Lower"] = sma20 - (2.0 * std20)
            df_out["BB_Width"] = (df_out["BB_Upper"] - df_out["BB_Lower"]) / sma20.replace(0, 1e-9)
            df_out["BB_Width_Percentile"] = df_out["BB_Width"].rolling(window=50, min_periods=10).apply(
                lambda s: (s < s.iloc[-1]).mean() * 100.0 if len(s) > 0 else 50.0, raw=False
            ).fillna(50.0)

        # ADX(14)
        if "ADX" not in df_out.columns:
            df_out["ADX"] = self._calculate_adx(high, low, close, period=14)

        # SuperTrend(10, 3)
        if "SuperTrend" not in df_out.columns:
            st_val, st_dir = self._calculate_supertrend(high, low, close, period=10, multiplier=3.0)
            df_out["SuperTrend"] = st_val
            df_out["SuperTrend_Direction"] = st_dir

        # Volume SMA(20)
        if "Volume_SMA" not in df_out.columns:
            df_out["Volume_SMA"] = volume.rolling(window=20, min_periods=1).mean()

        # OBV
        if "OBV" not in df_out.columns:
            price_change = close.diff().fillna(0)
            obv_dir = np.where(price_change > 0, 1, np.where(price_change < 0, -1, 0))
            df_out["OBV"] = (obv_dir * volume).cumsum()

        # VWAP
        if "VWAP" not in df_out.columns:
            hlc3 = (high + low + close) / 3.0
            cum_vol = volume.cumsum().replace(0, 1e-9)
            df_out["VWAP"] = (hlc3 * volume).cumsum() / cum_vol

        return df_out

    # -------------------------------------------------------------------------
    # Mathematical Helpers (ADX, SuperTrend, Pattern Detectors)
    # -------------------------------------------------------------------------
    @staticmethod
    def _calculate_adx(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
        """Calculate Average Directional Index (ADX)."""
        up_move = high.diff()
        down_move = -low.diff()

        plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
        minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

        prev_close = close.shift(1).fillna(close)
        tr = pd.concat([
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs()
        ], axis=1).max(axis=1)

        tr_smooth = tr.ewm(alpha=1.0 / period, adjust=False).mean().replace(0, 1e-9)
        plus_di = 100.0 * (pd.Series(plus_dm, index=high.index).ewm(alpha=1.0 / period, adjust=False).mean() / tr_smooth)
        minus_di = 100.0 * (pd.Series(minus_dm, index=low.index).ewm(alpha=1.0 / period, adjust=False).mean() / tr_smooth)

        dx = 100.0 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, 1e-9))
        adx = dx.ewm(alpha=1.0 / period, adjust=False).mean()
        return adx.fillna(20.0)

    @staticmethod
    def _calculate_supertrend(
        high: pd.Series, 
        low: pd.Series, 
        close: pd.Series, 
        period: int = 10, 
        multiplier: float = 3.0
    ) -> Tuple[pd.Series, pd.Series]:
        """Calculate SuperTrend indicator."""
        prev_close = close.shift(1).fillna(close)
        tr = pd.concat([
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs()
        ], axis=1).max(axis=1)
        atr = tr.rolling(window=period, min_periods=1).mean()

        hl2 = (high + low) / 2.0
        upper_band = hl2 + (multiplier * atr)
        lower_band = hl2 - (multiplier * atr)

        st = pd.Series(index=close.index, dtype=float)
        st_dir = pd.Series(index=close.index, dtype=int)

        current_dir = 1
        for i in range(len(close)):
            c = close.iloc[i]
            ub = upper_band.iloc[i]
            lb = lower_band.iloc[i]

            if i == 0:
                st.iloc[i] = lb
                st_dir.iloc[i] = 1
                continue

            prev_st = st.iloc[i - 1]
            prev_c = close.iloc[i - 1]

            if current_dir == 1:
                if c < lb:
                    current_dir = -1
                    st.iloc[i] = ub
                else:
                    st.iloc[i] = max(lb, prev_st) if prev_c >= prev_st else lb
            else:
                if c > ub:
                    current_dir = 1
                    st.iloc[i] = lb
                else:
                    st.iloc[i] = min(ub, prev_st) if prev_c <= prev_st else ub

            st_dir.iloc[i] = current_dir

        return st, st_dir

    def _detect_candlestick_pattern(self, df: pd.DataFrame) -> Optional[Tuple[str, str, str]]:
        """
        Detects primary candlestick reversal/continuation patterns on recent candles.
        Returns (name, bias, description) or None.
        """
        if len(df) < 3:
            return None

        c_now = df.iloc[-1]
        c_prev = df.iloc[-2]
        c_prev2 = df.iloc[-3]

        o, h, l, c = float(c_now["Open"]), float(c_now["High"]), float(c_now["Low"]), float(c_now["Close"])
        po, ph, pl, pc = float(c_prev["Open"]), float(c_prev["High"]), float(c_prev["Low"]), float(c_prev["Close"])
        p2o, p2h, p2l, p2c = float(c_prev2["Open"]), float(c_prev2["High"]), float(c_prev2["Low"]), float(c_prev2["Close"])

        body = abs(c - o)
        rng = h - l if (h - l) > 0 else 0.001
        lower_shadow = min(o, c) - l
        upper_shadow = h - max(o, c)

        prev_body = abs(pc - po)
        prev_rng = ph - pl if (ph - pl) > 0 else 0.001

        # Hammer (Bullish Reversal): lower shadow >= 2x body, tiny upper shadow
        if lower_shadow >= 2.0 * body and upper_shadow <= 0.15 * rng and pc <= po:
            return ("Hammer", "BULLISH", "Long lower shadow with small upper body at support.")

        # Shooting Star (Bearish Reversal): upper shadow >= 2x body, tiny lower shadow
        if upper_shadow >= 2.0 * body and lower_shadow <= 0.15 * rng and pc >= po:
            return ("Shooting Star", "BEARISH", "Long upper shadow rejection at resistance.")

        # Bullish Engulfing: previous red, current green covering previous body
        if pc < po and c > o and c >= po and o <= pc:
            return ("Bullish Engulfing", "BULLISH", "Strong green candle fully engulfs previous red candle body.")

        # Bearish Engulfing: previous green, current red covering previous body
        if pc > po and c < o and c <= po and o >= pc:
            return ("Bearish Engulfing", "BEARISH", "Heavy red candle fully engulfs previous green candle body.")

        # Morning Star (3-candle bullish): Red -> Small body -> Big Green
        if p2c < p2o and prev_body <= 0.3 * prev_rng and c > o and c > (p2o + p2c) / 2.0:
            return ("Morning Star", "BULLISH", "3-candle bullish reversal pattern completed.")

        # Evening Star (3-candle bearish): Green -> Small body -> Big Red
        if p2c > p2o and prev_body <= 0.3 * prev_rng and c < o and c < (p2o + p2c) / 2.0:
            return ("Evening Star", "BEARISH", "3-candle bearish reversal pattern completed.")

        # Three White Soldiers: 3 consecutive green candles closing near highs
        if p2c > p2o and pc > po and c > o and c > pc > p2c:
            return ("Three White Soldiers", "BULLISH", "Three consecutive advancing green candles.")

        # Three Black Crows: 3 consecutive red candles closing near lows
        if p2c < p2o and pc < po and c < o and c < pc < p2c:
            return ("Three Black Crows", "BEARISH", "Three consecutive declining red candles.")

        return None

    def _detect_chart_patterns(self, df: pd.DataFrame) -> List[Dict[str, Any]]:
        """
        Detects classical chart patterns (Double Bottom/Top, Triangles, Channel Breakouts).
        Returns a list of dicts: [{'name': ..., 'signal': ..., 'score': ..., 'description': ...}].
        """
        patterns = []
        if len(df) < 20:
            return patterns

        close = df["Close"]
        high = df["High"]
        low = df["Low"]
        current_close = float(close.iloc[-1])

        # Swing pivots over last 30 candles
        window = 5
        lookback = min(len(df), 40)
        recent_lows = low.iloc[-lookback:].rolling(window=window, center=True).min().dropna()
        recent_highs = high.iloc[-lookback:].rolling(window=window, center=True).max().dropna()

        # Check Double Bottom (within 2% tolerance)
        low_vals = [float(x) for x in recent_lows.unique() if not pd.isna(x)]
        if len(low_vals) >= 2:
            l1, l2 = low_vals[-2], low_vals[-1]
            if abs(l1 - l2) / l1 <= 0.02 and current_close > max(l1, l2):
                patterns.append({
                    "name": "Double Bottom",
                    "signal": "BULLISH",
                    "score": 2,
                    "description": f"Double Bottom reversal structure formed near {min(l1, l2):.2f} with neckline breakout."
                })

        # Check Double Top (within 2% tolerance)
        high_vals = [float(x) for x in recent_highs.unique() if not pd.isna(x)]
        if len(high_vals) >= 2:
            h1, h2 = high_vals[-2], high_vals[-1]
            if abs(h1 - h2) / h1 <= 0.02 and current_close < min(h1, h2):
                patterns.append({
                    "name": "Double Top",
                    "signal": "BEARISH",
                    "score": 2,
                    "description": f"Double Top distribution structure formed near {max(h1, h2):.2f} with neckline breakdown."
                })

        # 20-candle Breakout / Breakdown
        high_20 = float(high.iloc[-21:-1].max()) if len(high) >= 21 else float(high.max())
        low_20 = float(low.iloc[-21:-1].min()) if len(low) >= 21 else float(low.min())

        if current_close > high_20:
            patterns.append({
                "name": "20-Day Range Breakout",
                "signal": "BULLISH",
                "score": 2,
                "description": f"Price broke above the 20-candle high ({high_20:.2f}) with upward expansion."
            })
        elif current_close < low_20:
            patterns.append({
                "name": "20-Day Range Breakdown",
                "signal": "BEARISH",
                "score": 2,
                "description": f"Price broke below the 20-candle low ({low_20:.2f}) with downward expansion."
            })

        return patterns


# -------------------------------------------------------------------------
# Self-Test Execution Block
# -------------------------------------------------------------------------
if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("🚀 AlgoTrade AI — Confluence Engine Self-Test Verification")
    print("=" * 70)

    # 1. Generate Synthetic Bullish Market Data (60 Daily Candles)
    np.random.seed(42)
    n = 60
    base_price = 2800.0
    drift = 4.0  # steady upward trend
    noise = np.random.normal(0, 10, n)
    close_prices = base_price + np.cumsum(drift + noise)

    data = {
        "Open": close_prices - np.random.uniform(0, 5, n),
        "High": close_prices + np.random.uniform(2, 12, n),
        "Low": close_prices - np.random.uniform(2, 10, n),
        "Close": close_prices,
        "Volume": np.random.randint(500000, 2000000, n),
    }
    df_daily = pd.DataFrame(data)

    # Make the last candle a strong breakout on heavy volume
    df_daily.loc[df_daily.index[-1], "Close"] = df_daily["Close"].iloc[-2] + 25.0
    df_daily.loc[df_daily.index[-1], "High"] = df_daily["Close"].iloc[-1] + 5.0
    df_daily.loc[df_daily.index[-1], "Volume"] = int(df_daily["Volume"].mean() * 2.2)

    # Generate Weekly Data for Higher Timeframe (Price > EMA 55)
    df_weekly = df_daily.iloc[::5].copy()

    # Generate Intraday Data for Lower Timeframe (Hammer/Engulfing entry)
    df_intraday = df_daily.iloc[-10:].copy()

    # Mock Sentiment Object
    @dataclass
    class MockSentiment:
        overall_score: float = 0.72
        signal: str = "BULLISH"
        confluence_points: int = 2

    mock_sentiment = MockSentiment()

    # Initialize Engine
    engine = ConfluenceEngine(capital=1000000)

    # Run Analysis
    print("\n[+] Running analyze() for RELIANCE.NS ...")
    decision = engine.analyze(
        df=df_daily,
        df_higher_tf=df_weekly,
        df_lower_tf=df_intraday,
        sentiment_result=mock_sentiment,
        symbol="RELIANCE.NS"
    )

    # Output Results
    print(decision.summary)

    print("\n[+] Verification Check:")
    print(f"  • Symbol:             {decision.symbol}")
    print(f"  • Direction:          {decision.direction}")
    print(f"  • Signal:             {decision.signal.value}")
    print(f"  • Grade:              {decision.grade.value}")
    print(f"  • Confluence Score:   {decision.confluence_score}/{decision.max_possible_score} ({decision.confidence}%)")
    print(f"  • Entry:              ₹{decision.entry_price:,.2f}")
    print(f"  • Stop Loss:          ₹{decision.stop_loss:,.2f}")
    print(f"  • Target 1:           ₹{decision.target_1:,.2f}")
    print(f"  • Target 2:           ₹{decision.target_2:,.2f}")
    print(f"  • Target 3:           ₹{decision.target_3:,.2f}")
    print(f"  • Risk/Reward Ratio:  1 : {decision.risk_reward_ratio}")
    print(f"  • Position Size Risk: {decision.position_size_pct}% of capital")
    print(f"  • Total Reasons:      {len(decision.reasons)}")
    print(f"  • Total Warnings:     {len(decision.warnings)}")

    # Test Graceful Missing Data Handling
    print("\n[+] Testing Graceful Handling with Missing Higher TF and Sentiment...")
    decision_partial = engine.analyze(
        df=df_daily,
        df_higher_tf=None,
        df_lower_tf=None,
        sentiment_result=None,
        symbol="TCS.NS"
    )
    print(f"  • TCS.NS Signal: {decision_partial.signal.value}, Grade: {decision_partial.grade.value}, Score: {decision_partial.confluence_score}/15")
    assert decision_partial.confluence_score >= 0, "Score should be >= 0"
    assert len(decision_partial.warnings) >= 1, "Should record warnings for missing data"

    # Test Watchlist Scanner with mock data
    print("\n[+] Testing scan_watchlist mock...")
    class MockFetcher:
        def get_stock_data(self, sym, period="1y", interval="1d"):
            return df_daily

    scan_res = engine.scan_watchlist(["RELIANCE.NS", "TCS.NS", "INFY.NS"], data_fetcher=MockFetcher())
    print(f"  • Scanned 3 stocks, found {len(scan_res)} actionable trade candidates.")
    for res in scan_res:
        print(f"    - {res.symbol}: {res.signal.value} (Grade: {res.grade.value}, Confluence: {res.confluence_score}/15)")

    print("\n" + "=" * 70)
    print("✅ All Confluence Engine verification tests completed successfully!")
    print("=" * 70)
