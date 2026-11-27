"""
AlgoTrade AI — Stock Analysis Page
==================================
Deep-dive single-stock analysis page featuring interactive multi-panel Plotly charts,
6-layer confluence analysis, technical indicators table, pattern detection,
and AI news sentiment scoring.
"""

import sys
import os
from datetime import datetime, timedelta

# Add project root to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
import yfinance as yf

# Import UI styling and helper badges
from ui.styles import (
    CUSTOM_CSS,
    signal_badge,
    grade_badge,
    format_currency,
    format_pct,
    regime_emoji,
    score_bar,
)

# Optional sentiment analyzer
try:
    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
    vader_analyzer = SentimentIntensityAnalyzer()
except ImportError:
    vader_analyzer = None

# Attempt imports from core.* modules
CORE_MODULES = {}
try:
    from core.indicators import TechnicalIndicators
    CORE_MODULES['indicators'] = True
except Exception:
    TechnicalIndicators = None
    CORE_MODULES['indicators'] = False

try:
    from core.data_fetcher import DataFetcher
    CORE_MODULES['data_fetcher'] = True
except Exception:
    DataFetcher = None
    CORE_MODULES['data_fetcher'] = False

try:
    from core.regime_detector import RegimeDetector
    CORE_MODULES['regime_detector'] = True
except Exception:
    RegimeDetector = None
    CORE_MODULES['regime_detector'] = False

try:
    from core.pattern_detector import PatternDetector
    CORE_MODULES['pattern_detector'] = True
except Exception:
    PatternDetector = None
    CORE_MODULES['pattern_detector'] = False

try:
    from core.sentiment_analyzer import SentimentAnalyzer
    CORE_MODULES['sentiment_analyzer'] = True
except Exception:
    SentimentAnalyzer = None
    CORE_MODULES['sentiment_analyzer'] = False

try:
    from core.confluence_engine import ConfluenceEngine
    CORE_MODULES['confluence_engine'] = True
except Exception:
    ConfluenceEngine = None
    CORE_MODULES['confluence_engine'] = False

try:
    from core.risk_manager import RiskManager
    CORE_MODULES['risk_manager'] = True
except Exception:
    RiskManager = None
    CORE_MODULES['risk_manager'] = False

# ════════════════════════════════════════════════════════
# STREAMLIT PAGE CONFIGURATION
# ════════════════════════════════════════════════════════
st.set_page_config(
    page_title="Stock Analysis | AlgoTrade AI",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Inject custom dark theme CSS
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Custom supplemental CSS for analysis cards and layout
st.markdown("""
<style>
    /* Metric / Overview Cards */
    .analysis-card {
        background: linear-gradient(135deg, #1A1D23 0%, #232830 100%);
        border: 1px solid #2D3139;
        border-radius: 12px;
        padding: 18px 20px;
        height: 100%;
        box-shadow: 0 4px 15px rgba(0,0,0,0.25);
        transition: transform 0.2s, border-color 0.2s;
    }
    .analysis-card:hover {
        border-color: #3D4554;
        transform: translateY(-2px);
    }
    .card-title {
        color: #8B95A5;
        font-size: 0.8rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.8px;
        margin-bottom: 12px;
    }
    .level-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 5px 0;
        border-bottom: 1px solid #262B34;
        font-size: 0.88rem;
    }
    .level-row:last-child {
        border-bottom: none;
    }
    .level-label {
        color: #8B95A5;
        font-weight: 500;
    }
    .level-val {
        font-weight: 700;
        color: #FAFAFA;
        font-family: 'JetBrains Mono', 'Segoe UI Mono', monospace;
    }
    
    /* Breakdown Tree Box */
    .breakdown-box {
        background: #14181F;
        border: 1px solid #262B34;
        border-radius: 10px;
        padding: 18px 22px;
        margin-top: 15px;
        font-family: 'JetBrains Mono', monospace, Consolas;
    }
    .breakdown-item {
        padding: 6px 0;
        font-size: 0.92rem;
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 8px;
        border-bottom: 1px dashed #1E232C;
    }
    .breakdown-item:last-child {
        border-bottom: none;
    }
    
    /* Pattern & Sentiment items */
    .pattern-card {
        background: #1A1D23;
        border: 1px solid #2D3139;
        border-radius: 8px;
        padding: 12px 16px;
        margin-bottom: 8px;
    }
    .news-card {
        background: #1A1D23;
        border: 1px solid #2D3139;
        border-radius: 10px;
        padding: 14px 18px;
        margin-bottom: 10px;
        transition: border-color 0.2s;
    }
    .news-card:hover {
        border-color: #00D4AA;
    }
</style>
""", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════
# CACHED DATA FETCHING
# ════════════════════════════════════════════════════════
@st.cache_data(ttl=300, show_spinner=False)
def fetch_stock_history(symbol: str, period: str, interval: str):
    """
    Fetch historical market data from yfinance with caching and formatting.
    """
    clean_sym = symbol.strip().upper()
    try:
        ticker = yf.Ticker(clean_sym)
        df = ticker.history(period=period, interval=interval)
        
        # Fallback to download if history is empty
        if df is None or df.empty:
            df = yf.download(clean_sym, period=period, interval=interval, progress=False)

        if df is None or df.empty:
            return None, {}

        # Flatten multi-index if returned by yfinance
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [col[0] for col in df.columns]

        # Standardize index
        if hasattr(df.index, 'tz') and df.index.tz is not None:
            df.index = df.index.tz_localize(None)

        # Drop rows where Open/High/Low/Close are NaN
        df = df.dropna(subset=['Open', 'High', 'Low', 'Close'])
        
        info = {}
        try:
            info = ticker.info or {}
        except Exception:
            info = {}

        return df, info
    except Exception as e:
        st.error(f"Error fetching data for {clean_sym}: {e}")
        return None, {}


@st.cache_data(ttl=600, show_spinner=False)
def fetch_news_sentiment(symbol: str):
    """
    Fetch recent news articles and compute VADER NLP sentiment scores.
    """
    clean_sym = symbol.strip().upper()
    try:
        ticker = yf.Ticker(clean_sym)
        raw_news = ticker.news or []
    except Exception:
        raw_news = []

    parsed_news = []
    compound_scores = []

    for item in raw_news:
        if not isinstance(item, dict):
            continue

        # Handle both newer (content object) and older yfinance news schemas
        if 'content' in item and isinstance(item['content'], dict):
            cnt = item['content']
            title = cnt.get('title', '')
            summary = cnt.get('summary', '') or ''
            prov = cnt.get('provider', {})
            provider = prov.get('displayName', 'Yahoo Finance') if isinstance(prov, dict) else 'Yahoo Finance'
            pub_date = cnt.get('pubDate', '') or cnt.get('displayTime', '')
            c_url = cnt.get('canonicalUrl', {})
            link = c_url.get('url', '#') if isinstance(c_url, dict) else '#'
        else:
            title = item.get('title', '')
            summary = item.get('summary', '') or ''
            provider = item.get('publisher', 'Yahoo Finance')
            pub_date = item.get('providerPublishTime', '')
            link = item.get('link', '#')

        if not title:
            continue

        # Convert epoch timestamp if necessary
        if isinstance(pub_date, (int, float)):
            try:
                pub_date = datetime.fromtimestamp(pub_date).strftime('%Y-%m-%d %H:%M')
            except Exception:
                pub_date = str(pub_date)
        elif isinstance(pub_date, str) and 'T' in pub_date:
            pub_date = pub_date.replace('T', ' ').replace('Z', '')[:16]

        # Calculate sentiment
        compound = 0.0
        pos = 0.0
        neg = 0.0
        neu = 1.0

        if vader_analyzer is not None:
            text_to_score = f"{title}. {summary}" if summary else title
            scores = vader_analyzer.polarity_scores(text_to_score)
            compound = scores.get('compound', 0.0)
            pos = scores.get('pos', 0.0)
            neg = scores.get('neg', 0.0)
            neu = scores.get('neu', 1.0)
            compound_scores.append(compound)

        parsed_news.append({
            'title': title,
            'summary': summary,
            'provider': provider,
            'published': pub_date,
            'url': link,
            'compound': compound,
            'pos': pos,
            'neg': neg,
            'neu': neu
        })

    # Aggregate sentiment
    if compound_scores:
        avg_score = float(np.mean(compound_scores))
        pos_cnt = sum(1 for s in compound_scores if s >= 0.05)
        neg_cnt = sum(1 for s in compound_scores if s <= -0.05)
        neu_cnt = len(compound_scores) - pos_cnt - neg_cnt
    else:
        avg_score = 0.0
        pos_cnt = 0
        neg_cnt = 0
        neu_cnt = 0

    return {
        'articles': parsed_news,
        'avg_score': avg_score,
        'pos_count': pos_cnt,
        'neg_count': neg_cnt,
        'neu_count': neu_cnt,
        'total': len(parsed_news)
    }


# ════════════════════════════════════════════════════════
# TECHNICAL INDICATORS COMPUTATION
# ════════════════════════════════════════════════════════
def compute_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    Ensure all required technical indicators are present in DataFrame.
    Leverages TechnicalIndicators module if available, otherwise calculates manually.
    """
    if df is None or df.empty:
        return df

    if TechnicalIndicators is not None:
        try:
            return TechnicalIndicators.add_all_indicators(df)
        except Exception:
            pass

    # Built-in fallback indicator calculation
    res = df.copy()
    close = res['Close'].astype(float)
    high = res['High'].astype(float)
    low = res['Low'].astype(float)
    vol = res['Volume'].astype(float)

    # EMAs
    for p in [8, 21, 55, 200]:
        res[f'EMA_{p}'] = close.ewm(span=p, adjust=False).mean()
    res['SMA_50'] = close.rolling(50, min_periods=50).mean()

    # RSI (14)
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    res['RSI'] = 100.0 - (100.0 / (1.0 + rs))

    # MACD
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    res['MACD'] = ema12 - ema26
    res['Signal'] = res['MACD'].ewm(span=9, adjust=False).mean()
    res['Histogram'] = res['MACD'] - res['Signal']
    res['MACD_Signal'] = res['Signal']
    res['MACD_Hist'] = res['Histogram']

    # Bollinger Bands (20, 2)
    bb_mid = close.rolling(20, min_periods=20).mean()
    bb_std = close.rolling(20, min_periods=20).std()
    res['BB_Upper'] = bb_mid + (2.0 * bb_std)
    res['BB_Middle'] = bb_mid
    res['BB_Lower'] = bb_mid - (2.0 * bb_std)
    res['BB_Width'] = (res['BB_Upper'] - res['BB_Lower']) / bb_mid.replace(0, np.nan)

    # ATR (14)
    prev_close = close.shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    res['ATR'] = tr.ewm(alpha=1/14, min_periods=14, adjust=False).mean()

    # ADX (14)
    up_m = high.diff()
    down_m = -low.diff()
    p_dm = np.where((up_m > down_m) & (up_m > 0), up_m, 0.0)
    m_dm = np.where((down_m > up_m) & (down_m > 0), down_m, 0.0)
    s_tr = tr.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    s_p = pd.Series(p_dm, index=res.index).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    s_m = pd.Series(m_dm, index=res.index).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    res['DI_Plus'] = 100.0 * (s_p / s_tr.replace(0, np.nan))
    res['DI_Minus'] = 100.0 * (s_m / s_tr.replace(0, np.nan))
    dx = 100.0 * ((res['DI_Plus'] - res['DI_Minus']).abs() / (res['DI_Plus'] + res['DI_Minus']).replace(0, np.nan))
    res['ADX'] = dx.ewm(alpha=1/14, min_periods=14, adjust=False).mean()

    # Volume SMA
    res['Volume_SMA'] = vol.rolling(20, min_periods=20).mean()

    # Pivot Points
    pp = (high + low + close) / 3.0
    res['PP'] = pp
    res['R1'] = (2.0 * pp) - low
    res['S1'] = (2.0 * pp) - high
    res['R2'] = pp + (high - low)
    res['S2'] = pp - (high - low)
    res['R3'] = high + 2.0 * (pp - low)
    res['S3'] = low - 2.0 * (high - pp)

    return res


# ════════════════════════════════════════════════════════
# PATTERN DETECTION
# ════════════════════════════════════════════════════════
def detect_patterns(df: pd.DataFrame):
    """
    Detect classic candlestick formations and chart pattern setups.
    Returns a list of detected pattern dicts.
    """
    if df is None or len(df) < 5:
        return []

    patterns = []
    n = len(df)
    
    # Analyze the latest 3 bars
    for idx in range(max(1, n - 3), n):
        row = df.iloc[idx]
        prev = df.iloc[idx - 1]
        
        c = float(row['Close'])
        o = float(row['Open'])
        h = float(row['High'])
        l = float(row['Low'])
        
        pc = float(prev['Close'])
        po = float(prev['Open'])
        
        body = abs(c - o)
        candle_range = h - l if (h - l) > 0 else 1e-6
        upper_shadow = h - max(o, c)
        lower_shadow = min(o, c) - l
        
        is_latest = (idx == n - 1)
        bar_label = "Latest Bar" if is_latest else f"{n - 1 - idx} Bar(s) Ago"
        
        # 1. Bullish Engulfing
        if pc < po and c > o and o <= pc and c >= po and body > (abs(pc - po) * 1.1):
            patterns.append({
                'name': 'Bullish Engulfing',
                'category': 'Candlestick',
                'bias': 'Bullish',
                'strength': 'High',
                'time': bar_label,
                'desc': 'Strong buyers overtook sellers after a down bar, signaling bullish reversal.'
            })
            
        # 2. Bearish Engulfing
        if pc > po and c < o and o >= pc and c <= po and body > (abs(pc - po) * 1.1):
            patterns.append({
                'name': 'Bearish Engulfing',
                'category': 'Candlestick',
                'bias': 'Bearish',
                'strength': 'High',
                'time': bar_label,
                'desc': 'Sellers aggressively overpowered buyers after an up bar, signaling downward pressure.'
            })
            
        # 3. Hammer (Bullish)
        if lower_shadow >= (2.0 * body) and upper_shadow <= (0.25 * body) and c >= o:
            patterns.append({
                'name': 'Hammer',
                'category': 'Candlestick',
                'bias': 'Bullish',
                'strength': 'Medium',
                'time': bar_label,
                'desc': 'Long lower wick shows deep rejection of lower prices by buyers.'
            })

        # 4. Shooting Star (Bearish)
        if upper_shadow >= (2.0 * body) and lower_shadow <= (0.25 * body) and c <= o:
            patterns.append({
                'name': 'Shooting Star',
                'category': 'Candlestick',
                'bias': 'Bearish',
                'strength': 'Medium',
                'time': bar_label,
                'desc': 'Long upper wick highlights rejection of higher levels.'
            })

        # 5. Inverted Hammer
        if upper_shadow >= (2.0 * body) and lower_shadow <= (0.25 * body) and c > o and pc < po:
            patterns.append({
                'name': 'Inverted Hammer',
                'category': 'Candlestick',
                'bias': 'Bullish',
                'strength': 'Medium',
                'time': bar_label,
                'desc': 'Potential bullish reversal after downtrend with strong test of higher prices.'
            })

        # 6. Doji
        if body <= (0.1 * candle_range):
            patterns.append({
                'name': 'Doji (Indecision)',
                'category': 'Candlestick',
                'bias': 'Neutral',
                'strength': 'Medium',
                'time': bar_label,
                'desc': 'Open and Close are virtually equal, reflecting market equilibrium and pause.'
            })

        # 7. Bullish Marubozu
        if body >= (0.85 * candle_range) and c > o:
            patterns.append({
                'name': 'Bullish Marubozu',
                'category': 'Candlestick',
                'bias': 'Bullish',
                'strength': 'High',
                'time': bar_label,
                'desc': 'Solid green candle with little to no shadows indicating powerful buying dominance.'
            })

    # Chart / Indicator Setups on Latest Data
    latest = df.iloc[-1]
    curr_c = float(latest['Close'])

    # Fast EMA Bullish Alignment
    if 'EMA_8' in df.columns and 'EMA_21' in df.columns and 'EMA_55' in df.columns:
        if latest['EMA_8'] > latest['EMA_21'] > latest['EMA_55']:
            patterns.append({
                'name': 'EMA Triple Bullish Alignment',
                'category': 'Chart Trend',
                'bias': 'Bullish',
                'strength': 'High',
                'time': 'Active',
                'desc': 'EMA 8 > EMA 21 > EMA 55 confirms orderly and robust uptrend momentum.'
            })
        elif latest['EMA_8'] < latest['EMA_21'] < latest['EMA_55']:
            patterns.append({
                'name': 'EMA Triple Bearish Alignment',
                'category': 'Chart Trend',
                'bias': 'Bearish',
                'strength': 'High',
                'time': 'Active',
                'desc': 'EMA 8 < EMA 21 < EMA 55 indicates clear downward trend continuation.'
            })

    # Golden Cross / Death Cross
    if 'SMA_50' in df.columns and 'EMA_200' in df.columns and len(df) >= 10:
        if latest['SMA_50'] > latest['EMA_200'] and df['SMA_50'].iloc[-10] <= df['EMA_200'].iloc[-10]:
            patterns.append({
                'name': 'Golden Cross (50 / 200)',
                'category': 'Major Formation',
                'bias': 'Bullish',
                'strength': 'High',
                'time': 'Recent',
                'desc': 'Medium-term 50 SMA has crossed above the 200 EMA anchor, confirming major bull cycle.'
            })
        elif latest['SMA_50'] < latest['EMA_200'] and df['SMA_50'].iloc[-10] >= df['EMA_200'].iloc[-10]:
            patterns.append({
                'name': 'Death Cross (50 / 200)',
                'category': 'Major Formation',
                'bias': 'Bearish',
                'strength': 'High',
                'time': 'Recent',
                'desc': 'Medium-term 50 SMA has dropped below the 200 EMA, confirming major bear cycle.'
            })

    # Bollinger Band Squeeze
    if 'BB_Width' in df.columns and len(df) >= 30:
        recent_width = latest['BB_Width']
        pct_rank = (df['BB_Width'].iloc[-50:] < recent_width).mean()
        if pct_rank < 0.20:
            patterns.append({
                'name': 'Bollinger Band Squeeze',
                'category': 'Volatility Setup',
                'bias': 'Neutral',
                'strength': 'High',
                'time': 'Active',
                'desc': 'Bands are tightly contracted (lowest 20% volatility), anticipating a sharp directional breakout.'
            })

    # Support / Resistance tests
    if 'S1' in df.columns and 'R1' in df.columns:
        s1 = float(latest['S1'])
        r1 = float(latest['R1'])
        if abs(curr_c - s1) / curr_c < 0.01:
            patterns.append({
                'name': 'Testing Key Support (S1)',
                'category': 'Price Level',
                'bias': 'Bullish',
                'strength': 'Medium',
                'time': 'Active',
                'desc': f'Price is hovering right at primary pivot support S1 ({s1:.2f}).'
            })
        elif abs(curr_c - r1) / curr_c < 0.01:
            patterns.append({
                'name': 'Testing Key Resistance (R1)',
                'category': 'Price Level',
                'bias': 'Bearish',
                'strength': 'Medium',
                'time': 'Active',
                'desc': f'Price is testing primary pivot resistance R1 ({r1:.2f}).'
            })

    return patterns


# ════════════════════════════════════════════════════════
# 6-LAYER CONFLUENCE & REGIME ENGINE
# ════════════════════════════════════════════════════════
def evaluate_confluence(df: pd.DataFrame, sentiment_data: dict, patterns: list):
    """
    Evaluate market regime and calculate 15-point confluence score across 6 layers:
    1. Regime Alignment (2 pts)
    2. Higher Timeframe (1 pt)
    3. Primary Technical Signal (3 pts)
    4. Volume Confirmation (2 pts)
    5. Sentiment Analysis (2 pts)
    6. Patterns & Levels (2 pts)
    Plus Risk-Reward trade management levels (3 pts implicit in scoring).
    """
    if df is None or len(df) < 20:
        return {
            'signal': 'NEUTRAL',
            'grade': 'C',
            'score': 5,
            'regime': 'Ranging / Insufficient Data',
            'regime_emoji': '↔️',
            'entry': 0, 'sl': 0, 't1': 0, 't2': 0,
            'breakdown': {}
        }

    latest = df.iloc[-1]
    prev = df.iloc[-2]
    close = float(latest['Close'])

    # 1. Market Regime Detection
    adx_val = float(latest.get('ADX', 20.0)) if not pd.isna(latest.get('ADX')) else 20.0
    ema8 = float(latest.get('EMA_8', close))
    ema21 = float(latest.get('EMA_21', close))
    ema55 = float(latest.get('EMA_55', close))
    ema200 = float(latest.get('EMA_200', close))
    atr_val = float(latest.get('ATR', close * 0.02)) if not pd.isna(latest.get('ATR')) else (close * 0.02)

    is_bullish_trend = (close >= ema21) and (ema8 >= ema21)
    is_bearish_trend = (close < ema21) and (ema8 < ema21)

    if adx_val >= 25:
        if is_bullish_trend and (ema21 >= ema55):
            regime = "Strong Uptrend"
            r_emoji = "🚀"
        elif is_bearish_trend and (ema21 <= ema55):
            regime = "Strong Downtrend"
            r_emoji = "📉"
        else:
            regime = "Strong Trend"
            r_emoji = "⚡"
    elif adx_val >= 18:
        if is_bullish_trend:
            regime = "Weak Uptrend"
            r_emoji = "📈"
        elif is_bearish_trend:
            regime = "Weak Downtrend"
            r_emoji = "🔻"
        else:
            regime = "Ranging / Consolidating"
            r_emoji = "↔️"
    else:
        bb_width = latest.get('BB_Width', 0.05)
        if bb_width is not None and not pd.isna(bb_width) and bb_width > 0.10:
            regime = "Volatile Chop"
            r_emoji = "🌊"
        else:
            regime = "Sideways / Ranging"
            r_emoji = "↔️"

    # Layer 1: Regime Aligned (0 to 2 pts)
    regime_score = 0
    if "Uptrend" in regime:
        regime_score += 1
        if adx_val >= 22:
            regime_score += 1
            regime_desc = f"ADX {adx_val:.1f} confirms strong trending environment"
        else:
            regime_desc = f"Upward trend with moderate ADX {adx_val:.1f}"
    elif "Ranging" in regime:
        regime_score = 1
        regime_desc = f"Market ranging (ADX {adx_val:.1f}) — suitable for swing bounds"
    else:
        regime_desc = f"Downtrend or chop (ADX {adx_val:.1f}) — headwind for longs"

    # Layer 2: Higher Timeframe (0 to 1 pt)
    htf_score = 0
    if close >= ema200:
        htf_score = 1
        htf_desc = f"Price ({close:.2f}) trading above 200 EMA anchor ({ema200:.2f})"
    else:
        htf_desc = f"Price ({close:.2f}) trading below 200 EMA anchor ({ema200:.2f})"

    # Layer 3: Primary Technical Signal (0 to 3 pts)
    primary_score = 0
    details = []

    # Fast EMA alignment
    if ema8 >= ema21:
        primary_score += 1
        details.append("EMA 8 > 21")

    # MACD momentum
    macd_val = float(latest.get('MACD', 0))
    signal_val = float(latest.get('Signal', 0))
    hist_val = float(latest.get('Histogram', 0))
    if macd_val > signal_val or hist_val > 0:
        primary_score += 1
        details.append("MACD Bullish")

    # RSI momentum zone (40 - 70)
    rsi_val = float(latest.get('RSI', 50))
    if 40 <= rsi_val <= 68:
        primary_score += 1
        details.append(f"RSI Healthy ({rsi_val:.1f})")
    elif rsi_val > 68:
        details.append(f"RSI Elevated ({rsi_val:.1f})")
    else:
        details.append(f"RSI Subdued ({rsi_val:.1f})")

    primary_desc = " · ".join(details) if details else "No clear technical confluence"

    # Layer 4: Volume Confirmation (0 to 2 pts)
    vol_score = 0
    curr_vol = float(latest.get('Volume', 0))
    vol_sma = float(latest.get('Volume_SMA', curr_vol)) if not pd.isna(latest.get('Volume_SMA')) else curr_vol

    if vol_sma > 0 and curr_vol >= vol_sma:
        vol_score += 1
        vol_ratio = curr_vol / vol_sma
        if vol_ratio >= 1.25 and close >= float(latest.get('Open', close)):
            vol_score += 1
            vol_desc = f"Volume {vol_ratio:.1f}x 20-SMA with strong bullish expansion"
        else:
            vol_desc = f"Volume above 20-SMA ({vol_ratio:.1f}x average)"
    else:
        vol_ratio = (curr_vol / vol_sma) if vol_sma > 0 else 0
        vol_desc = f"Volume subdued ({vol_ratio:.2f}x 20-SMA)"

    # Layer 5: Sentiment Analysis (0 to 2 pts)
    sent_score = 0
    avg_compound = sentiment_data.get('avg_score', 0.0)
    if avg_compound >= 0.25:
        sent_score = 2
        sent_desc = f"Bullish AI news tone (Score: +{avg_compound:.2f})"
    elif avg_compound >= 0.05:
        sent_score = 1
        sent_desc = f"Mildly positive AI news tone (+{avg_compound:.2f})"
    elif avg_compound > -0.1:
        sent_score = 1
        sent_desc = f"Neutral news sentiment ({avg_compound:.2f})"
    else:
        sent_desc = f"Bearish sentiment detected ({avg_compound:.2f})"

    # Layer 6: Patterns & Levels (0 to 2 pts)
    pat_score = 0
    bull_patterns = [p for p in patterns if p.get('bias') == 'Bullish']
    if len(bull_patterns) >= 2:
        pat_score = 2
        pat_desc = f"{len(bull_patterns)} bullish patterns confirmed: {bull_patterns[0]['name']}"
    elif len(bull_patterns) == 1:
        pat_score = 1
        pat_desc = f"Bullish setup: {bull_patterns[0]['name']}"
    else:
        pat_desc = "No distinct bullish reversal candle pattern"

    # Additional Bonus Points for Support/Resistance & Momentum
    extra_score = 0
    if close > float(latest.get('PP', close)):
        extra_score += 1
    if "Strong" in regime and is_bullish_trend:
        extra_score += 1
    if hist_val > float(prev.get('Histogram', 0)):
        extra_score += 1

    total_score = min(15, regime_score + htf_score + primary_score + vol_score + sent_score + pat_score + extra_score)

    # Determine Trade Signal & Grade
    if total_score >= 12:
        signal = "BUY"
        grade = "A+"
    elif total_score >= 10:
        signal = "BUY"
        grade = "A"
    elif total_score >= 7:
        signal = "BUY" if is_bullish_trend else "HOLD"
        grade = "B"
    elif total_score >= 5:
        signal = "HOLD"
        grade = "C"
    else:
        signal = "SELL" if is_bearish_trend else "HOLD"
        grade = "C"

    # Trade Levels (ATR based stop-loss & take-profit)
    mult = 2.5 if "Strong" in regime else (2.0 if "Weak" in regime else 1.5)
    stop_distance = max(atr_val * mult, close * 0.015)
    
    if "BUY" in signal:
        entry = close
        sl = max(0.1, entry - stop_distance)
        t1 = entry + (1.5 * stop_distance)
        t2 = entry + (2.5 * stop_distance)
    elif "SELL" in signal:
        entry = close
        sl = entry + stop_distance
        t1 = max(0.1, entry - (1.5 * stop_distance))
        t2 = max(0.1, entry - (2.5 * stop_distance))
    else:
        entry = close
        sl = max(0.1, entry - stop_distance)
        t1 = entry + (1.5 * stop_distance)
        t2 = entry + (2.5 * stop_distance)

    return {
        'signal': signal,
        'grade': grade,
        'score': total_score,
        'regime': regime,
        'regime_emoji': r_emoji,
        'adx': adx_val,
        'atr': atr_val,
        'entry': entry,
        'sl': sl,
        't1': t1,
        't2': t2,
        'breakdown': {
            'regime': {'score': regime_score, 'max': 2, 'desc': regime_desc},
            'htf': {'score': htf_score, 'max': 1, 'desc': htf_desc},
            'primary': {'score': primary_score, 'max': 3, 'desc': primary_desc},
            'volume': {'score': vol_score, 'max': 2, 'desc': vol_desc},
            'sentiment': {'score': sent_score, 'max': 2, 'desc': sent_desc},
            'patterns': {'score': pat_score, 'max': 2, 'desc': pat_desc},
        }
    }


# ════════════════════════════════════════════════════════
# PLOTLY INTERACTIVE CHART BUILDER
# ════════════════════════════════════════════════════════
def build_plotly_chart(
    df: pd.DataFrame,
    symbol: str,
    chart_type: str,
    overlays: dict,
    panels: dict,
    currency: str
):
    """
    Build professional dark-themed interactive multi-panel stock chart with Plotly.
    """
    if df is None or df.empty:
        return go.Figure()

    # Determine visible rows
    active_rows = ['Price']
    if panels.get('volume', True):
        active_rows.append('Volume')
    if panels.get('rsi', True):
        active_rows.append('RSI')
    if panels.get('macd', True):
        active_rows.append('MACD')

    n_rows = len(active_rows)
    if n_rows == 4:
        row_heights = [0.55, 0.15, 0.15, 0.15]
    elif n_rows == 3:
        row_heights = [0.66, 0.17, 0.17]
    elif n_rows == 2:
        row_heights = [0.78, 0.22]
    else:
        row_heights = [1.0]

    row_indices = {name: i + 1 for i, name in enumerate(active_rows)}

    # Subplot titles
    subplot_titles = []
    for r in active_rows:
        if r == 'Price':
            subplot_titles.append(f"{symbol} Price Action")
        elif r == 'Volume':
            subplot_titles.append("Volume")
        elif r == 'RSI':
            subplot_titles.append("Relative Strength Index (RSI 14)")
        elif r == 'MACD':
            subplot_titles.append("MACD (12, 26, 9)")

    fig = make_subplots(
        rows=n_rows,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.035,
        row_heights=row_heights,
        subplot_titles=subplot_titles
    )

    # 1. Main Price Trace
    if chart_type == "Candlestick":
        fig.add_trace(
            go.Candlestick(
                x=df.index,
                open=df['Open'],
                high=df['High'],
                low=df['Low'],
                close=df['Close'],
                name=symbol,
                increasing=dict(line=dict(color='#00D4AA', width=1), fillcolor='#00D4AA'),
                decreasing=dict(line=dict(color='#FF6B6B', width=1), fillcolor='#FF6B6B'),
                showlegend=False
            ),
            row=1, col=1
        )
    elif chart_type == "OHLC":
        fig.add_trace(
            go.Ohlc(
                x=df.index,
                open=df['Open'],
                high=df['High'],
                low=df['Low'],
                close=df['Close'],
                name=symbol,
                increasing_line_color='#00D4AA',
                decreasing_line_color='#FF6B6B',
                showlegend=False
            ),
            row=1, col=1
        )
    else:  # Line chart
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df['Close'],
                mode='lines',
                name=f"{symbol} Close",
                line=dict(color='#00D4AA', width=2),
                showlegend=False
            ),
            row=1, col=1
        )

    # Overlays: EMAs
    if overlays.get('ema8', True) and 'EMA_8' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index, y=df['EMA_8'],
                mode='lines', name='EMA 8 (Cyan)',
                line=dict(color='#00E5FF', width=1.4)
            ),
            row=1, col=1
        )

    if overlays.get('ema21', True) and 'EMA_21' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index, y=df['EMA_21'],
                mode='lines', name='EMA 21 (Yellow)',
                line=dict(color='#FFD93D', width=1.4)
            ),
            row=1, col=1
        )

    if overlays.get('ema55', True) and 'EMA_55' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index, y=df['EMA_55'],
                mode='lines', name='EMA 55 (Orange)',
                line=dict(color='#FF9F43', width=1.4)
            ),
            row=1, col=1
        )

    if overlays.get('ema200', True) and 'EMA_200' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index, y=df['EMA_200'],
                mode='lines', name='EMA 200 (White)',
                line=dict(color='#FAFAFA', width=1.8)
            ),
            row=1, col=1
        )

    # Overlays: Bollinger Bands
    if overlays.get('bb', True) and 'BB_Upper' in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df.index, y=df['BB_Upper'],
                mode='lines', name='BB Upper',
                line=dict(color='rgba(0, 212, 170, 0.45)', width=1, dash='dot')
            ),
            row=1, col=1
        )
        fig.add_trace(
            go.Scatter(
                x=df.index, y=df['BB_Lower'],
                mode='lines', name='BB Lower',
                line=dict(color='rgba(0, 212, 170, 0.45)', width=1, dash='dot'),
                fill='tonexty',
                fillcolor='rgba(0, 212, 170, 0.05)'
            ),
            row=1, col=1
        )
        fig.add_trace(
            go.Scatter(
                x=df.index, y=df['BB_Middle'],
                mode='lines', name='BB Mid',
                line=dict(color='rgba(255, 255, 255, 0.3)', width=1, dash='dash')
            ),
            row=1, col=1
        )

    # Overlays: Support & Resistance horizontal levels
    if overlays.get('sr_levels', True) and 'R1' in df.columns and 'S1' in df.columns:
        latest = df.iloc[-1]
        r1 = float(latest['R1'])
        s1 = float(latest['S1'])
        pp = float(latest['PP'])
        
        # Add horizontal guide lines across the latest section of chart
        fig.add_hline(
            y=r1, line_dash="dash", line_color="rgba(255, 107, 107, 0.65)",
            annotation_text=f"R1: {currency}{r1:,.1f}", annotation_position="top right",
            annotation_font=dict(color="#FF6B6B", size=10),
            row=1, col=1
        )
        fig.add_hline(
            y=pp, line_dash="dot", line_color="rgba(255, 217, 61, 0.65)",
            annotation_text=f"PP: {currency}{pp:,.1f}", annotation_position="top right",
            annotation_font=dict(color="#FFD93D", size=10),
            row=1, col=1
        )
        fig.add_hline(
            y=s1, line_dash="dash", line_color="rgba(0, 212, 170, 0.65)",
            annotation_text=f"S1: {currency}{s1:,.1f}", annotation_position="bottom right",
            annotation_font=dict(color="#00D4AA", size=10),
            row=1, col=1
        )

    # 2. Volume Subplot
    if 'Volume' in row_indices:
        v_row = row_indices['Volume']
        bar_colors = [
            '#00D4AA' if c >= o else '#FF6B6B'
            for c, o in zip(df['Close'], df['Open'])
        ]
        fig.add_trace(
            go.Bar(
                x=df.index,
                y=df['Volume'],
                name='Volume',
                marker=dict(color=bar_colors, line=dict(width=0)),
                opacity=0.75,
                showlegend=False
            ),
            row=v_row, col=1
        )
        if 'Volume_SMA' in df.columns:
            fig.add_trace(
                go.Scatter(
                    x=df.index,
                    y=df['Volume_SMA'],
                    name='Vol SMA (20)',
                    line=dict(color='#4ECDC4', width=1.2),
                    showlegend=False
                ),
                row=v_row, col=1
            )

    # 3. RSI Subplot
    if 'RSI' in row_indices and 'RSI' in df.columns:
        rsi_row = row_indices['RSI']
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df['RSI'],
                mode='lines',
                name='RSI (14)',
                line=dict(color='#A29BFE', width=1.6),
                showlegend=False
            ),
            row=rsi_row, col=1
        )
        # Guide thresholds: 70 & 30
        fig.add_hline(y=70, line_dash="dash", line_color="rgba(255, 107, 107, 0.6)", row=rsi_row, col=1)
        fig.add_hline(y=30, line_dash="dash", line_color="rgba(0, 212, 170, 0.6)", row=rsi_row, col=1)
        fig.add_hline(y=50, line_dash="dot", line_color="rgba(139, 149, 165, 0.35)", row=rsi_row, col=1)
        fig.update_yaxes(range=[10, 90], row=rsi_row, col=1)

    # 4. MACD Subplot
    if 'MACD' in row_indices and 'Histogram' in df.columns:
        macd_row = row_indices['MACD']
        hist_colors = [
            '#00D4AA' if h >= 0 else '#FF6B6B'
            for h in df['Histogram']
        ]
        fig.add_trace(
            go.Bar(
                x=df.index,
                y=df['Histogram'],
                name='MACD Hist',
                marker=dict(color=hist_colors, line=dict(width=0)),
                opacity=0.8,
                showlegend=False
            ),
            row=macd_row, col=1
        )
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df['MACD'],
                mode='lines',
                name='MACD',
                line=dict(color='#00D4AA', width=1.4),
                showlegend=False
            ),
            row=macd_row, col=1
        )
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df['Signal'],
                mode='lines',
                name='Signal',
                line=dict(color='#FF9F43', width=1.4),
                showlegend=False
            ),
            row=macd_row, col=1
        )

    # Layout Styling
    fig.update_layout(
        plot_bgcolor='#0E1117',
        paper_bgcolor='#0E1117',
        height=720,
        margin=dict(l=15, r=15, t=45, b=15),
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="right",
            x=1,
            bgcolor="rgba(14, 17, 23, 0.85)",
            bordercolor="#2D3139",
            borderwidth=1,
            font=dict(size=10, color="#FAFAFA")
        )
    )

    # Rangeslider removed & Range Selector Buttons for quick zoom
    fig.update_xaxes(
        rangeslider_visible=False,
        showgrid=True,
        gridwidth=1,
        gridcolor='#1E2229',
        zeroline=False,
        showline=True,
        linecolor='#2D3139'
    )
    
    # Configure Zoom Buttons on row 1 x-axis
    fig.update_xaxes(
        rangeselector=dict(
            buttons=[
                dict(count=7, label="1W", step="day", stepmode="backward"),
                dict(count=1, label="1M", step="month", stepmode="backward"),
                dict(count=3, label="3M", step="month", stepmode="backward"),
                dict(count=6, label="6M", step="month", stepmode="backward"),
                dict(count=1, label="1Y", step="year", stepmode="backward"),
                dict(step="all", label="All")
            ],
            bgcolor="#1A1D23",
            activecolor="#00D4AA",
            font=dict(color="#FAFAFA", size=10),
            bordercolor="#2D3139",
            borderwidth=1
        ),
        row=1, col=1
    )

    # Filter out weekend trading gaps for non-crypto
    is_crypto = ("-USD" in symbol.upper()) or ("BTC" in symbol.upper()) or ("ETH" in symbol.upper())
    if not is_crypto:
        fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])

    # Y-axes grid formatting
    fig.update_yaxes(
        showgrid=True,
        gridwidth=1,
        gridcolor='#1E2229',
        zeroline=False,
        showline=True,
        linecolor='#2D3139'
    )

    return fig


# ════════════════════════════════════════════════════════
# SIDEBAR CONTROLS & QUICK ACTIONS
# ════════════════════════════════════════════════════════
if "symbol_input" not in st.session_state:
    st.session_state.symbol_input = "RELIANCE.NS"

def set_quick_symbol(sym: str):
    st.session_state.symbol_input = sym

with st.sidebar:
    st.markdown("### 🔍 Stock Explorer")
    
    # Popular Stocks Quick Buttons
    with st.expander("⚡ Quick Select (Popular)", expanded=True):
        st.markdown("<p style='color: #8B95A5; font-size: 0.75rem;'>INDIAN EQUITIES (NSE)</p>", unsafe_allow_html=True)
        col_in1, col_in2 = st.columns(2)
        with col_in1:
            st.button("RELIANCE", on_click=set_quick_symbol, args=("RELIANCE.NS",), use_container_width=True)
            st.button("HDFCBANK", on_click=set_quick_symbol, args=("HDFCBANK.NS",), use_container_width=True)
            st.button("TATAMOTORS", on_click=set_quick_symbol, args=("TATAMOTORS.NS",), use_container_width=True)
        with col_in2:
            st.button("TCS", on_click=set_quick_symbol, args=("TCS.NS",), use_container_width=True)
            st.button("INFY", on_click=set_quick_symbol, args=("INFY.NS",), use_container_width=True)
            st.button("ICICIBANK", on_click=set_quick_symbol, args=("ICICIBANK.NS",), use_container_width=True)

        st.markdown("<p style='color: #8B95A5; font-size: 0.75rem; margin-top: 8px;'>US EQUITIES</p>", unsafe_allow_html=True)
        col_us1, col_us2 = st.columns(2)
        with col_us1:
            st.button("AAPL", on_click=set_quick_symbol, args=("AAPL",), use_container_width=True)
            st.button("NVDA", on_click=set_quick_symbol, args=("NVDA",), use_container_width=True)
        with col_us2:
            st.button("TSLA", on_click=set_quick_symbol, args=("TSLA",), use_container_width=True)
            st.button("MSFT", on_click=set_quick_symbol, args=("MSFT",), use_container_width=True)

        st.markdown("<p style='color: #8B95A5; font-size: 0.75rem; margin-top: 8px;'>CRYPTO</p>", unsafe_allow_html=True)
        col_cr1, col_cr2 = st.columns(2)
        with col_cr1:
            st.button("BTC-USD", on_click=set_quick_symbol, args=("BTC-USD",), use_container_width=True)
        with col_cr2:
            st.button("ETH-USD", on_click=set_quick_symbol, args=("ETH-USD",), use_container_width=True)

    st.markdown("---")

    # Chart Type Selector
    st.markdown("##### 📊 Chart Settings")
    chart_type = st.selectbox(
        "Chart Type",
        options=["Candlestick", "Line", "OHLC"],
        index=0,
        help="Select primary price action visualization type"
    )

    # Indicator Overlays Toggles
    with st.expander("📈 Chart Overlays", expanded=True):
        show_ema8 = st.checkbox("EMA 8 (Cyan)", value=True)
        show_ema21 = st.checkbox("EMA 21 (Yellow)", value=True)
        show_ema55 = st.checkbox("EMA 55 (Orange)", value=True)
        show_ema200 = st.checkbox("EMA 200 (White)", value=True)
        show_bb = st.checkbox("Bollinger Bands", value=True)
        show_sr = st.checkbox("Support / Resistance Lines", value=True)

    # Sub-panels Toggles
    with st.expander("📉 Sub-Panels", expanded=True):
        show_vol = st.checkbox("Volume Panel", value=True)
        show_rsi = st.checkbox("RSI Sub-Panel", value=True)
        show_macd = st.checkbox("MACD Sub-Panel", value=True)

    overlays = {
        'ema8': show_ema8,
        'ema21': show_ema21,
        'ema55': show_ema55,
        'ema200': show_ema200,
        'bb': show_bb,
        'sr_levels': show_sr
    }
    panels = {
        'volume': show_vol,
        'rsi': show_rsi,
        'macd': show_macd
    }


# ════════════════════════════════════════════════════════
# MAIN INTERFACE — TOP SEARCH & CONTROLS
# ════════════════════════════════════════════════════════
st.markdown("""
<div style="margin-bottom: 15px;">
    <h1 style="color: #FAFAFA; font-size: 2.2rem; margin: 0; display: flex; align-items: center; gap: 10px;">
        🔍 Stock Analysis
    </h1>
    <p style="color: #8B95A5; font-size: 0.95rem; margin: 4px 0 0 0;">
        Multi-layer technical diagnostics, AI sentiment scoring, and algorithmic confluence engine
    </p>
</div>
""", unsafe_allow_html=True)

# Input Row
with st.container():
    col_input, col_period, col_interval, col_btn = st.columns([3.5, 1.8, 1.8, 1.5])
    
    with col_input:
        symbol = st.text_input(
            "Enter Stock Symbol",
            value=st.session_state.symbol_input,
            key="symbol_input",
            placeholder="e.g. RELIANCE.NS, TCS.NS, AAPL, BTC-USD"
        )
    with col_period:
        period = st.selectbox(
            "Period",
            options=["1M", "3M", "6M", "1Y", "2Y", "5Y"],
            index=3,
            help="Historical data range"
        )
    with col_interval:
        interval = st.selectbox(
            "Interval",
            options=["1d", "1h", "15m"],
            index=0,
            help="Candle time interval"
        )
    with col_btn:
        st.write("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        analyze_clicked = st.button("🚀 Analyze", type="primary", use_container_width=True)

# Check core module status and inform user if using direct yfinance fallback
missing_core = [name for name, loaded in CORE_MODULES.items() if not loaded]
if missing_core:
    st.warning("⚠️ Full core analysis engine is not available. Using yfinance directly with built-in indicator calculations.")

# ════════════════════════════════════════════════════════
# DATA FETCHING & CALCULATIONS
# ════════════════════════════════════════════════════════
with st.spinner(f"Analyzing {symbol.strip().upper()}..."):
    df_raw, ticker_info = fetch_stock_history(symbol, period=period.lower(), interval=interval)

if df_raw is None or df_raw.empty:
    st.error(f"❌ Could not retrieve market data for symbol **{symbol}**. Please check the ticker symbol and try again.")
    st.info("💡 **Tip:** Indian stocks on NSE require `.NS` (e.g. `RELIANCE.NS`, `INFY.NS`), BSE requires `.BO`, and US stocks use standard tickers (`AAPL`, `NVDA`).")
    st.stop()

# Detect currency and market info
sym_clean = symbol.strip().upper()
if sym_clean.endswith(".NS"):
    currency = "₹"
    exchange = "NSE"
elif sym_clean.endswith(".BO"):
    currency = "₹"
    exchange = "BSE"
elif "-USD" in sym_clean:
    currency = "$"
    exchange = "Crypto"
else:
    currency = "$"
    exchange = ticker_info.get("exchange", "US Exchange")

company_name = ticker_info.get("shortName") or ticker_info.get("longName") or sym_clean
current_price = float(df_raw['Close'].iloc[-1])
prev_close = float(df_raw['Close'].iloc[-2]) if len(df_raw) > 1 else current_price
price_change = current_price - prev_close
price_change_pct = (price_change / prev_close) * 100 if prev_close > 0 else 0.0

# Compute technical indicators
df = compute_all_indicators(df_raw)

# Fetch news and NLP sentiment
sentiment_data = fetch_news_sentiment(symbol)

# Detect Candlestick and Chart Patterns
patterns_detected = detect_patterns(df)

# Run 6-layer Confluence Engine
confluence = evaluate_confluence(df, sentiment_data, patterns_detected)


# ════════════════════════════════════════════════════════
# STOCK HEADER DISPLAY
# ════════════════════════════════════════════════════════
st.markdown("<hr style='border-color: #1E2229; margin: 15px 0 20px 0;'>", unsafe_allow_html=True)

header_col1, header_col2, header_col3, header_col4 = st.columns([3.5, 2, 2, 2])

with header_col1:
    delta_color = "#00D4AA" if price_change >= 0 else "#FF6B6B"
    sign = "+" if price_change >= 0 else ""
    st.markdown(f"""
    <div>
        <h2 style='color: #FAFAFA; margin: 0; font-size: 1.6rem; font-weight: 700;'>
            {company_name}
        </h2>
        <div style='display: flex; align-items: baseline; gap: 12px; margin-top: 4px;'>
            <span style='color: #FAFAFA; font-size: 1.8rem; font-weight: 800; font-family: monospace;'>
                {format_currency(current_price, currency)}
            </span>
            <span style='color: {delta_color}; font-size: 1.05rem; font-weight: 700;'>
                {sign}{format_currency(price_change, currency)} ({format_pct(price_change_pct)})
            </span>
            <span style='background: #1A1D23; border: 1px solid #2D3139; color: #8B95A5; font-size: 0.75rem; padding: 2px 8px; border-radius: 4px; font-weight: 600;'>
                {exchange}
            </span>
        </div>
    </div>
    """, unsafe_allow_html=True)

with header_col2:
    day_high = float(df['High'].iloc[-1])
    day_low = float(df['Low'].iloc[-1])
    st.metric(
        label="Day Range (Low - High)",
        value=f"{format_currency(day_low, currency)} - {format_currency(day_high, currency)}"
    )

with header_col3:
    latest_vol = float(df['Volume'].iloc[-1])
    avg_vol = float(df['Volume_SMA'].iloc[-1]) if 'Volume_SMA' in df.columns else latest_vol
    vol_ratio = (latest_vol / avg_vol) if avg_vol > 0 else 1.0
    vol_str = f"{latest_vol:,.0f}" if latest_vol < 1000000 else f"{latest_vol/1000000:.2f}M"
    st.metric(
        label="Volume (vs 20-SMA)",
        value=vol_str,
        delta=f"{vol_ratio:.1f}x Avg"
    )

with header_col4:
    mkt_cap = ticker_info.get("marketCap")
    if mkt_cap:
        mkt_str = format_currency(mkt_cap, currency)
    else:
        mkt_str = "N/A"
    st.metric(
        label="Market Cap / PE",
        value=mkt_str,
        delta=f"PE: {ticker_info.get('trailingPE', 'N/A')}"
    )


# ════════════════════════════════════════════════════════
# MAIN INTERACTIVE PLOTLY CHART
# ════════════════════════════════════════════════════════
st.markdown("<br>", unsafe_allow_html=True)
fig_chart = build_plotly_chart(
    df=df,
    symbol=sym_clean,
    chart_type=chart_type,
    overlays=overlays,
    panels=panels,
    currency=currency
)
st.plotly_chart(fig_chart, use_container_width=True, config={'displayModeBar': True, 'scrollZoom': True})


# ════════════════════════════════════════════════════════
# DETAILED ANALYSIS TABS
# ════════════════════════════════════════════════════════
tab_overview, tab_indicators, tab_patterns, tab_sentiment = st.tabs([
    "🎯 Overview",
    "📊 Indicators",
    "🕯️ Patterns",
    "📰 Sentiment"
])

# ────────────────────────────────────────────────────────
# TAB 1: OVERVIEW
# ────────────────────────────────────────────────────────
with tab_overview:
    st.markdown("<br>", unsafe_allow_html=True)
    
    # 3 Summary Cards
    col_sig, col_regime, col_score = st.columns(3)

    # 1. Trade Signal Card
    with col_sig:
        sig_str = confluence['signal']
        grade_str = confluence['grade']
        entry_val = confluence['entry']
        sl_val = confluence['sl']
        t1_val = confluence['t1']
        t2_val = confluence['t2']

        sl_pct = abs(entry_val - sl_val) / entry_val * 100 if entry_val > 0 else 0
        t1_pct = abs(t1_val - entry_val) / entry_val * 100 if entry_val > 0 else 0
        t2_pct = abs(t2_val - entry_val) / entry_val * 100 if entry_val > 0 else 0
        
        st.markdown(f"""
        <div class="analysis-card">
            <div class="card-title">🎯 Trade Signal & Levels</div>
            <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px;">
                <div>{signal_badge(sig_str)}</div>
                <div>{grade_badge(f"Grade {grade_str}")}</div>
            </div>
            <div class="level-row">
                <span class="level-label">Entry Price</span>
                <span class="level-val">{format_currency(entry_val, currency)}</span>
            </div>
            <div class="level-row">
                <span class="level-label">Stop Loss (SL)</span>
                <span class="level-val" style="color: #FF6B6B;">{format_currency(sl_val, currency)} <span style="font-size: 0.75rem;">(-{sl_pct:.1f}%)</span></span>
            </div>
            <div class="level-row">
                <span class="level-label">Target 1 (1.5R)</span>
                <span class="level-val" style="color: #00D4AA;">{format_currency(t1_val, currency)} <span style="font-size: 0.75rem;">(+{t1_pct:.1f}%)</span></span>
            </div>
            <div class="level-row">
                <span class="level-label">Target 2 (2.5R)</span>
                <span class="level-val" style="color: #4ECDC4;">{format_currency(t2_val, currency)} <span style="font-size: 0.75rem;">(+{t2_pct:.1f}%)</span></span>
            </div>
        </div>
        """, unsafe_allow_html=True)

    # 2. Market Regime Card
    with col_regime:
        r_name = confluence['regime']
        r_ico = confluence['regime_emoji']
        adx_num = confluence['adx']
        atr_num = confluence['atr']
        atr_pct = (atr_num / current_price) * 100 if current_price > 0 else 0

        st.markdown(f"""
        <div class="analysis-card">
            <div class="card-title">🌐 Market Regime</div>
            <div style="display: flex; align-items: center; gap: 14px; margin-bottom: 15px;">
                <span style="font-size: 2.4rem;">{r_ico}</span>
                <div>
                    <h3 style="color: #FAFAFA; margin: 0; font-size: 1.25rem;">{r_name}</h3>
                    <p style="color: #00D4AA; font-size: 0.8rem; margin: 2px 0 0 0; font-weight: 600;">
                        Trend Strength: {"Strong" if adx_num >= 25 else ("Moderate" if adx_num >= 18 else "Weak / Ranging")}
                    </p>
                </div>
            </div>
            <div class="level-row">
                <span class="level-label">ADX (14) Trend Power</span>
                <span class="level-val">{adx_num:.1f}</span>
            </div>
            <div class="level-row">
                <span class="level-label">Daily ATR Volatility</span>
                <span class="level-val">{format_currency(atr_num, currency)} ({atr_pct:.2f}%)</span>
            </div>
            <div class="level-row">
                <span class="level-label">Execution Strategy</span>
                <span class="level-val" style="color: #FFD93D; font-size: 0.8rem;">
                    {"Pullback Buy / Trend Ride" if "Uptrend" in r_name else ("Range Bound Mean Reversion" if "Ranging" in r_name else "Defensive / Hedge")}
                </span>
            </div>
        </div>
        """, unsafe_allow_html=True)

    # 3. Confluence Score Card
    with col_score:
        tot_score = confluence['score']
        conf_pct = (tot_score / 15) * 100
        conf_text = "High Conviction" if tot_score >= 10 else ("Moderate Setup" if tot_score >= 7 else "Low Conviction")
        
        st.markdown(f"""
        <div class="analysis-card">
            <div class="card-title">⚡ Confluence Score</div>
            <div style="display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 6px;">
                <span style="font-size: 2.2rem; font-weight: 800; color: #FAFAFA; font-family: monospace;">
                    {tot_score}<span style="font-size: 1.1rem; color: #8B95A5;">/15</span>
                </span>
                <span style="color: #00D4AA; font-weight: 700; font-size: 0.85rem;">{conf_text}</span>
            </div>
            {score_bar(tot_score, 15)}
            <div style="margin-top: 15px;">
                <div class="level-row">
                    <span class="level-label">Confluence Agreement</span>
                    <span class="level-val">{conf_pct:.0f}%</span>
                </div>
                <div class="level-row">
                    <span class="level-label">Quality Classification</span>
                    <span class="level-val">{grade_str}-Tier Setup</span>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

    # Signal Breakdown Section
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("##### 📋 Signal Breakdown")

    bd = confluence['breakdown']
    
    def get_status_badge(score: int, max_s: int):
        if score == max_s:
            return "✅"
        elif score > 0:
            return "🟡"
        else:
            return "❌"

    reg_icon = get_status_badge(bd['regime']['score'], bd['regime']['max'])
    htf_icon = get_status_badge(bd['htf']['score'], bd['htf']['max'])
    pri_icon = get_status_badge(bd['primary']['score'], bd['primary']['max'])
    vol_icon = get_status_badge(bd['volume']['score'], bd['volume']['max'])
    sen_icon = get_status_badge(bd['sentiment']['score'], bd['sentiment']['max'])
    pat_icon = get_status_badge(bd['patterns']['score'], bd['patterns']['max'])

    st.markdown(f"""
    <div class="breakdown-box">
        <div class="breakdown-item">
            <span style="color: #4ECDC4;">├──</span>
            <strong>Regime aligned</strong>
            <span>{reg_icon} {bd['regime']['score']}/{bd['regime']['max']}</span>
            <span style="color: #8B95A5; font-size: 0.85rem;">— {bd['regime']['desc']}</span>
        </div>
        <div class="breakdown-item">
            <span style="color: #4ECDC4;">├──</span>
            <strong>Higher TF (200 EMA)</strong>
            <span>{htf_icon} {bd['htf']['score']}/{bd['htf']['max']}</span>
            <span style="color: #8B95A5; font-size: 0.85rem;">— {bd['htf']['desc']}</span>
        </div>
        <div class="breakdown-item">
            <span style="color: #4ECDC4;">├──</span>
            <strong>Primary Signal</strong>
            <span>{pri_icon} {bd['primary']['score']}/{bd['primary']['max']}</span>
            <span style="color: #8B95A5; font-size: 0.85rem;">— {bd['primary']['desc']}</span>
        </div>
        <div class="breakdown-item">
            <span style="color: #4ECDC4;">├──</span>
            <strong>Volume</strong>
            <span>{vol_icon} {bd['volume']['score']}/{bd['volume']['max']}</span>
            <span style="color: #8B95A5; font-size: 0.85rem;">— {bd['volume']['desc']}</span>
        </div>
        <div class="breakdown-item">
            <span style="color: #4ECDC4;">├──</span>
            <strong>Sentiment</strong>
            <span>{sen_icon} {bd['sentiment']['score']}/{bd['sentiment']['max']}</span>
            <span style="color: #8B95A5; font-size: 0.85rem;">— {bd['sentiment']['desc']}</span>
        </div>
        <div class="breakdown-item">
            <span style="color: #4ECDC4;">└──</span>
            <strong>Patterns</strong>
            <span>{pat_icon} {bd['patterns']['score']}/{bd['patterns']['max']}</span>
            <span style="color: #8B95A5; font-size: 0.85rem;">— {bd['patterns']['desc']}</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Position Sizing & Risk Management Guide
    st.markdown("<br>", unsafe_allow_html=True)
    with st.expander("🛡️ Smart Position Sizing & Risk Calculator", expanded=False):
        c_risk1, c_risk2, c_risk3, c_risk4 = st.columns(4)
        with c_risk1:
            total_account = st.number_input(
                "Account Capital",
                value=1000000 if currency == "₹" else 10000,
                step=50000 if currency == "₹" else 1000
            )
        with c_risk2:
            risk_pct = st.slider("Risk Per Trade (%)", min_value=0.5, max_value=5.0, value=2.0, step=0.5)
        
        risk_amt = total_account * (risk_pct / 100)
        risk_per_share = abs(entry_val - sl_val) if abs(entry_val - sl_val) > 0 else 1.0
        rec_shares = int(risk_amt // risk_per_share)
        total_trade_capital = rec_shares * entry_val
        portfolio_exposure = (total_trade_capital / total_account) * 100 if total_account > 0 else 0

        with c_risk3:
            st.metric("Max Capital Risked", format_currency(risk_amt, currency), f"{risk_pct:.1f}%")
        with c_risk4:
            st.metric("Recommended Size", f"{rec_shares:,} shares", f"{portfolio_exposure:.1f}% Portfolio")

        st.info(f"💡 **Trade Plan:** Buy {rec_shares:,} shares at {format_currency(entry_val, currency)}. Place hard stop at {format_currency(sl_val, currency)}. Partial target 1 at {format_currency(t1_val, currency)} (lock 50%), trail remainder to target 2 at {format_currency(t2_val, currency)}.")


# ────────────────────────────────────────────────────────
# TAB 2: INDICATORS
# ────────────────────────────────────────────────────────
with tab_indicators:
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("##### 📊 Current Technical Indicator Values")

    latest_row = df.iloc[-1]
    
    # Build complete indicator table
    indicator_data = [
        # Trend
        {"Category": "Trend", "Indicator": "EMA 8 (Fast)", "Value": f"{currency}{latest_row.get('EMA_8', 0):,.2f}",
         "Signal": "🟢 Bullish" if current_price >= latest_row.get('EMA_8', 0) else "🔴 Bearish",
         "Description": "Short-term momentum guide"},
        {"Category": "Trend", "Indicator": "EMA 21 (Medium)", "Value": f"{currency}{latest_row.get('EMA_21', 0):,.2f}",
         "Signal": "🟢 Bullish" if current_price >= latest_row.get('EMA_21', 0) else "🔴 Bearish",
         "Description": "Dynamic pullback support in trends"},
        {"Category": "Trend", "Indicator": "EMA 55 (Slow)", "Value": f"{currency}{latest_row.get('EMA_55', 0):,.2f}",
         "Signal": "🟢 Bullish" if current_price >= latest_row.get('EMA_55', 0) else "🔴 Bearish",
         "Description": "Intermediate cycle baseline"},
        {"Category": "Trend", "Indicator": "EMA 200 (Anchor)", "Value": f"{currency}{latest_row.get('EMA_200', 0):,.2f}",
         "Signal": "🟢 Bullish" if current_price >= latest_row.get('EMA_200', 0) else "🔴 Bearish",
         "Description": "Institutional long-term trend boundary"},
        {"Category": "Trend", "Indicator": "SMA 50", "Value": f"{currency}{latest_row.get('SMA_50', 0):,.2f}",
         "Signal": "🟢 Bullish" if current_price >= latest_row.get('SMA_50', 0) else "🔴 Bearish",
         "Description": "Medium-term benchmark average"},
        {"Category": "Trend", "Indicator": "ADX (14)", "Value": f"{latest_row.get('ADX', 0):.2f}",
         "Signal": "🚀 Trending" if latest_row.get('ADX', 0) >= 25 else "↔️ Non-Trending",
         "Description": "Trend strength regardless of direction (>25 strong)"},

        # Momentum
        {"Category": "Momentum", "Indicator": "RSI (14)", "Value": f"{latest_row.get('RSI', 50):.2f}",
         "Signal": "⚠️ Overbought" if latest_row.get('RSI', 50) > 70 else ("💎 Oversold" if latest_row.get('RSI', 50) < 30 else "🟢 Favorable"),
         "Description": "Relative Strength Index (30-70 standard range)"},
        {"Category": "Momentum", "Indicator": "MACD Line", "Value": f"{latest_row.get('MACD', 0):.2f}",
         "Signal": "🟢 Bullish" if latest_row.get('MACD', 0) > 0 else "🔴 Bearish",
         "Description": "12-period EMA minus 26-period EMA"},
        {"Category": "Momentum", "Indicator": "MACD Signal", "Value": f"{latest_row.get('Signal', 0):.2f}",
         "Signal": "🟢 Bullish" if latest_row.get('MACD', 0) >= latest_row.get('Signal', 0) else "🔴 Bearish",
         "Description": "9-period EMA smoothing of MACD"},
        {"Category": "Momentum", "Indicator": "MACD Histogram", "Value": f"{latest_row.get('Histogram', 0):.2f}",
         "Signal": "🟢 Expanding" if latest_row.get('Histogram', 0) > 0 else "🔴 Contracting",
         "Description": "Divergence between MACD and Signal"},

        # Volatility
        {"Category": "Volatility", "Indicator": "Bollinger Upper", "Value": f"{currency}{latest_row.get('BB_Upper', 0):,.2f}",
         "Signal": "🔴 Resistance" if current_price >= latest_row.get('BB_Upper', 0) else "⚪ Normal",
         "Description": "2 standard deviations above 20 SMA"},
        {"Category": "Volatility", "Indicator": "Bollinger Middle", "Value": f"{currency}{latest_row.get('BB_Middle', 0):,.2f}",
         "Signal": "🟢 Support" if current_price >= latest_row.get('BB_Middle', 0) else "🔴 Resistance",
         "Description": "20-period simple moving average"},
        {"Category": "Volatility", "Indicator": "Bollinger Lower", "Value": f"{currency}{latest_row.get('BB_Lower', 0):,.2f}",
         "Signal": "🟢 Support" if current_price <= latest_row.get('BB_Lower', 0) else "⚪ Normal",
         "Description": "2 standard deviations below 20 SMA"},
        {"Category": "Volatility", "Indicator": "BB Bandwidth (%)", "Value": f"{latest_row.get('BB_Width', 0)*100:.2f}%",
         "Signal": "🌀 Squeeze" if latest_row.get('BB_Width', 0) < 0.05 else "🌊 Normal/Wide",
         "Description": "Measures volatility contraction & expansion"},
        {"Category": "Volatility", "Indicator": "ATR (14)", "Value": f"{currency}{latest_row.get('ATR', 0):,.2f}",
         "Signal": "📊 Range",
         "Description": "Average True Range (normal price span per bar)"},

        # Volume
        {"Category": "Volume", "Indicator": "Volume", "Value": f"{latest_row.get('Volume', 0):,.0f}",
         "Signal": "🟢 Above Avg" if latest_row.get('Volume', 0) >= latest_row.get('Volume_SMA', 0) else "🟡 Below Avg",
         "Description": "Total shares/contracts traded in period"},
        {"Category": "Volume", "Indicator": "Volume SMA (20)", "Value": f"{latest_row.get('Volume_SMA', 0):,.0f}",
         "Signal": "⚪ Benchmark",
         "Description": "20-period moving average of volume"},

        # Levels
        {"Category": "Levels", "Indicator": "Pivot Point (PP)", "Value": f"{currency}{latest_row.get('PP', 0):,.2f}",
         "Signal": "🟢 Above" if current_price >= latest_row.get('PP', 0) else "🔴 Below",
         "Description": "Classic central pivot level"},
        {"Category": "Levels", "Indicator": "Resistance 1 (R1)", "Value": f"{currency}{latest_row.get('R1', 0):,.2f}",
         "Signal": "🔴 Resistance",
         "Description": "First major overhead pivot resistance"},
        {"Category": "Levels", "Indicator": "Support 1 (S1)", "Value": f"{currency}{latest_row.get('S1', 0):,.2f}",
         "Signal": "🟢 Support",
         "Description": "First major pivot support floor"},
    ]

    ind_df = pd.DataFrame(indicator_data)

    # Category Filter
    col_f1, col_f2 = st.columns([2, 5])
    with col_f1:
        cat_filter = st.selectbox("Filter Category", ["All", "Trend", "Momentum", "Volatility", "Volume", "Levels"])

    if cat_filter != "All":
        filtered_df = ind_df[ind_df['Category'] == cat_filter]
    else:
        filtered_df = ind_df

    st.dataframe(
        filtered_df[['Category', 'Indicator', 'Value', 'Signal', 'Description']],
        use_container_width=True,
        hide_index=True
    )


# ────────────────────────────────────────────────────────
# TAB 3: PATTERNS
# ────────────────────────────────────────────────────────
with tab_patterns:
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("##### 🕯️ Detected Candlestick & Technical Setups")

    if patterns_detected:
        st.write(f"Found **{len(patterns_detected)}** active patterns across recent price action:")
        
        for pat in patterns_detected:
            bias_color = "#00D4AA" if pat['bias'] == 'Bullish' else ("#FF6B6B" if pat['bias'] == 'Bearish' else "#FFD93D")
            st.markdown(f"""
            <div class="pattern-card">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                    <div>
                        <strong style="color: #FAFAFA; font-size: 1rem;">{pat['name']}</strong>
                        <span style="color: #8B95A5; font-size: 0.8rem; margin-left: 8px;">({pat['category']})</span>
                    </div>
                    <div>
                        <span style="color: {bias_color}; border: 1px solid {bias_color}; border-radius: 4px; padding: 2px 8px; font-size: 0.75rem; font-weight: 700;">
                            {pat['bias'].upper()}
                        </span>
                        <span style="color: #8B95A5; font-size: 0.75rem; margin-left: 6px;">{pat['time']}</span>
                    </div>
                </div>
                <p style="color: #CCCCCC; font-size: 0.88rem; margin: 0;">
                    {pat['desc']}
                </p>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.info("ℹ️ No specific single-bar reversal candlestick pattern detected on the latest bars. General trend indicators remain active.")

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("##### 🧭 Key Price Action Structures")
    c_pa1, c_pa2, c_pa3 = st.columns(3)
    
    with c_pa1:
        st.markdown("""
        <div class="pattern-card">
            <strong style="color: #00D4AA;">📈 Trend Structure</strong>
            <p style="color: #CCCCCC; font-size: 0.85rem; margin-top: 4px;">
                Identifies whether the asset is constructing Higher Highs & Higher Lows (Uptrend) or Lower Highs & Lower Lows (Downtrend).
            </p>
        </div>
        """, unsafe_allow_html=True)

    with c_pa2:
        st.markdown("""
        <div class="pattern-card">
            <strong style="color: #4ECDC4;">🛡️ S/R Confluence</strong>
            <p style="color: #CCCCCC; font-size: 0.85rem; margin-top: 4px;">
                Pivot Points (PP, R1, S1) aligned with EMAs provide high-probability horizontal reaction zones.
            </p>
        </div>
        """, unsafe_allow_html=True)

    with c_pa3:
        st.markdown("""
        <div class="pattern-card">
            <strong style="color: #FFD93D;">⚡ Volatility Cycles</strong>
            <p style="color: #CCCCCC; font-size: 0.85rem; margin-top: 4px;">
                Band squeezes indicate accumulation phases, often leading into powerful breakout trends.
            </p>
        </div>
        """, unsafe_allow_html=True)


# ────────────────────────────────────────────────────────
# TAB 4: SENTIMENT
# ────────────────────────────────────────────────────────
with tab_sentiment:
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("##### 📰 Real-Time News & AI Sentiment Analysis")

    articles = sentiment_data.get('articles', [])
    avg_s = sentiment_data.get('avg_score', 0.0)
    pos_c = sentiment_data.get('pos_count', 0)
    neu_c = sentiment_data.get('neu_count', 0)
    neg_c = sentiment_data.get('neg_count', 0)
    tot_c = sentiment_data.get('total', 0)

    # Sentiment Metrics Header
    s_col1, s_col2, s_col3, s_col4 = st.columns(4)
    with s_col1:
        overall_badge = "Bullish" if avg_s >= 0.1 else ("Bearish" if avg_s <= -0.1 else "Neutral")
        color_s = "#00D4AA" if avg_s >= 0.1 else ("#FF6B6B" if avg_s <= -0.1 else "#FFD93D")
        st.metric("Aggregate Score", f"{avg_s:+.2f}", overall_badge)
    with s_col2:
        st.metric("Bullish Headlines", f"{pos_c}", f"{(pos_c/tot_c*100):.0f}%" if tot_c > 0 else "0%")
    with s_col3:
        st.metric("Neutral Headlines", f"{neu_c}", f"{(neu_c/tot_c*100):.0f}%" if tot_c > 0 else "0%")
    with s_col4:
        st.metric("Bearish Headlines", f"{neg_c}", f"{(neg_c/tot_c*100):.0f}%" if tot_c > 0 else "0%")

    st.markdown("<hr style='border-color: #1E2229; margin: 15px 0;'>", unsafe_allow_html=True)

    if articles:
        for item in articles:
            comp = item['compound']
            if comp >= 0.1:
                badge_html = f"<span style='color: #00D4AA; background: rgba(0,212,170,0.15); border: 1px solid #00D4AA; padding: 2px 8px; border-radius: 4px; font-weight: 700; font-size: 0.75rem;'>🟢 BULLISH ({comp:+.2f})</span>"
            elif comp <= -0.1:
                badge_html = f"<span style='color: #FF6B6B; background: rgba(255,107,107,0.15); border: 1px solid #FF6B6B; padding: 2px 8px; border-radius: 4px; font-weight: 700; font-size: 0.75rem;'>🔴 BEARISH ({comp:+.2f})</span>"
            else:
                badge_html = f"<span style='color: #FFD93D; background: rgba(255,217,61,0.15); border: 1px solid #FFD93D; padding: 2px 8px; border-radius: 4px; font-weight: 700; font-size: 0.75rem;'>⚪ NEUTRAL ({comp:+.2f})</span>"

            link_html = f"<a href='{item['url']}' target='_blank' style='color: #FAFAFA; text-decoration: none; font-weight: 600; font-size: 0.95rem;'>{item['title']}</a>" if item['url'] != '#' else f"<span style='color: #FAFAFA; font-weight: 600; font-size: 0.95rem;'>{item['title']}</span>"

            st.markdown(f"""
            <div class="news-card">
                <div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; margin-bottom: 6px;">
                    <div>{link_html}</div>
                    <div style="white-space: nowrap;">{badge_html}</div>
                </div>
                <div style="display: flex; justify-content: space-between; align-items: center; color: #8B95A5; font-size: 0.78rem;">
                    <span>📰 {item['provider']}</span>
                    <span>🕒 {item['published']}</span>
                </div>
                {f'<p style="color: #AAAAAA; font-size: 0.85rem; margin: 8px 0 0 0;">{item["summary"][:200]}...</p>' if item['summary'] else ''}
            </div>
            """, unsafe_allow_html=True)
    else:
        st.info(f"No recent news articles found for **{symbol}**. Sentiment layer defaults to neutral.")


# ════════════════════════════════════════════════════════
# FOOTER
# ════════════════════════════════════════════════════════
st.markdown("<br><br>", unsafe_allow_html=True)
st.markdown("""
<div style="text-align: center; padding: 20px 0; border-top: 1px solid #1E2229; color: #8B95A5; font-size: 0.8rem;">
    AlgoTrade AI • Comprehensive Multi-Layer Technical & Sentiment Engine • For educational & simulation purposes only
</div>
""", unsafe_allow_html=True)
