"""
====================================================================
AlgoTrade AI — Portfolio & Watchlist
====================================================================
Page: 5_📋_Portfolio.py
Overview:
  Real-time watchlist tracker, multi-asset technical scanner,
  and market sector performance analytics.

Tabs:
  1. 📋 Watchlist: Real-time price tracking, add/remove symbols,
     preset watchlists, color-coded change %, and CSV export.
  2. 🔍 Scanner: Multi-factor confluence analysis across watchlist
     assets, generating ranked Buy and Sell trade signals.
  3. 📊 Market Overview: Sector performance comparison, Top Gainers/
     Losers, and interactive Plotly mini sparkline trend charts.
====================================================================
"""

import sys
import os

# Add project root to sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import time
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

# ════════════════════════════════════════════════════════
# IMPORTS WITH GRACEFUL FALLBACKS
# ════════════════════════════════════════════════════════

# Try importing UI styling and utility functions
try:
    from ui.styles import (
        CUSTOM_CSS,
        format_currency,
        format_pct,
        grade_badge,
        info_card,
        pnl_color,
        score_bar,
        signal_badge,
    )
except ImportError:
    CUSTOM_CSS = """
    <style>
        .stApp { background-color: #0E1117; }
        div[data-testid="stMetric"] {
            background: linear-gradient(135deg, #1A1D23 0%, #232830 100%);
            border: 1px solid #2D3139;
            border-radius: 12px;
            padding: 16px 20px;
        }
    </style>
    """

    def signal_badge(signal: str) -> str:
        s = signal.upper()
        if "BUY" in s or "BULL" in s:
            color = "#00D4AA"
            bg = "rgba(0,212,170,0.15)"
        elif "SELL" in s or "BEAR" in s:
            color = "#FF6B6B"
            bg = "rgba(255,107,107,0.15)"
        else:
            color = "#FFD93D"
            bg = "rgba(255,217,61,0.15)"
        return f'<span style="background:{bg};color:{color};padding:4px 10px;border-radius:12px;font-weight:700;font-size:0.8rem;border:1px solid {color};">{signal}</span>'

    def grade_badge(grade: str) -> str:
        g = grade.upper().strip()
        if g in ["A+", "A"]:
            bg = "#00D4AA"
            fg = "#0E1117"
        elif g == "B":
            bg = "#FFD93D"
            fg = "#0E1117"
        else:
            bg = "#8B95A5"
            fg = "#0E1117"
        return f'<span style="background:{bg};color:{fg};padding:3px 8px;border-radius:6px;font-weight:800;font-size:0.85rem;">Grade {grade}</span>'

    def format_currency(value: float, symbol: str = "₹") -> str:
        try:
            val = float(value)
            if abs(val) >= 10_000_000:
                return f"{symbol}{val/10_000_000:,.2f} Cr"
            elif abs(val) >= 100_000:
                return f"{symbol}{val/100_000:,.2f} L"
            elif abs(val) >= 1_000:
                return f"{symbol}{val:,.0f}"
            return f"{symbol}{val:,.2f}"
        except (ValueError, TypeError):
            return f"{symbol}0.00"

    def format_pct(value: float) -> str:
        try:
            val = float(value)
            if val > 0:
                return f"🟢 +{val:.2f}%"
            elif val < 0:
                return f"🔴 {val:.2f}%"
            return f"⚪ {val:.2f}%"
        except (ValueError, TypeError):
            return "0.00%"

    def score_bar(score: int, max_score: int = 15) -> str:
        pct = max(0, min(100, int((score / max_score) * 100)))
        color = "#00D4AA" if pct >= 66 else ("#FFD93D" if pct >= 46 else "#FF6B6B")
        return f"""
        <div style="background:#1A1D23;border-radius:8px;overflow:hidden;height:20px;border:1px solid #2D3139;">
            <div style="width:{pct}%;height:100%;background:{color};display:flex;align-items:center;justify-content:center;font-weight:700;font-size:0.75rem;color:#0E1117;">
                {score}/{max_score}
            </div>
        </div>
        """

    def info_card(title: str, content: str, icon: str = "📊") -> str:
        return f"""
        <div style="background:#1A1D23;border:1px solid #2D3139;border-radius:10px;padding:15px;margin:6px 0;">
            <h4 style="color:#00D4AA;margin:0 0 6px 0;">{icon} {title}</h4>
            <p style="color:#CCCCCC;margin:0;font-size:0.85rem;">{content}</p>
        </div>
        """

    def pnl_color(value: float) -> str:
        return "#00D4AA" if value > 0 else ("#FF6B6B" if value < 0 else "#8B95A5")

# Try importing configuration settings
try:
    from config.settings import (
        CONFLUENCE_A,
        CONFLUENCE_A_PLUS,
        CONFLUENCE_B,
        CONFLUENCE_C,
        DEFAULT_WATCHLIST_CRYPTO,
        DEFAULT_WATCHLIST_INDIA,
        DEFAULT_WATCHLIST_US,
    )
except ImportError:
    DEFAULT_WATCHLIST_INDIA = [
        "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
        "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
        "LT.NS", "AXISBANK.NS", "BAJFINANCE.NS", "MARUTI.NS", "TATAMOTORS.NS",
        "SUNPHARMA.NS", "TITAN.NS", "WIPRO.NS", "HCLTECH.NS", "ADANIENT.NS",
    ]
    DEFAULT_WATCHLIST_US = [
        "AAPL", "MSFT", "GOOGL", "AMZN", "NVDA",
        "META", "TSLA", "JPM", "V", "UNH",
        "MA", "HD", "PG", "JNJ", "BAC",
        "DIS", "NFLX", "CRM", "AMD", "INTC",
    ]
    DEFAULT_WATCHLIST_CRYPTO = [
        "BTC-USD", "ETH-USD", "BNB-USD", "SOL-USD", "XRP-USD",
        "ADA-USD", "DOGE-USD", "DOT-USD", "MATIC-USD", "AVAX-USD",
    ]
    CONFLUENCE_A_PLUS = 12
    CONFLUENCE_A = 10
    CONFLUENCE_B = 7
    CONFLUENCE_C = 5

# Try importing ConfluenceEngine from core modules
try:
    from core.confluence_engine import ConfluenceEngine
    HAS_CONFLUENCE_ENGINE = True
except Exception:
    HAS_CONFLUENCE_ENGINE = False


# ════════════════════════════════════════════════════════
# PAGE CONFIGURATION
# ════════════════════════════════════════════════════════
st.set_page_config(
    page_title="Portfolio & Watchlist - AlgoTrade AI",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Apply custom dark theme CSS
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Additional styling specific to Portfolio & Watchlist
st.markdown("""
<style>
    /* Watchlist custom styles */
    .metric-container {
        display: flex;
        gap: 15px;
        margin-bottom: 20px;
    }
    .custom-card {
        background: linear-gradient(135deg, #1A1D23 0%, #22262F 100%);
        border: 1px solid #2D3139;
        border-radius: 10px;
        padding: 16px;
        margin-bottom: 12px;
        transition: transform 0.2s, border-color 0.2s;
    }
    .custom-card:hover {
        border-color: #00D4AA;
        transform: translateY(-2px);
    }
    .scanner-result-buy {
        border-left: 4px solid #00D4AA !important;
    }
    .scanner-result-sell {
        border-left: 4px solid #FF6B6B !important;
    }
    .scanner-result-hold {
        border-left: 4px solid #FFD93D !important;
    }
    .sparkline-container {
        padding: 8px;
        background: #141820;
        border-radius: 8px;
        border: 1px solid #222731;
    }
</style>
""", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════
# DATA PROCESSING & TECHNICAL CONFLUENCE ENGINE
# ════════════════════════════════════════════════════════

def get_currency_symbol(ticker: str) -> str:
    """Determine currency symbol based on ticker naming convention."""
    t = str(ticker).upper()
    if t.endswith(".NS") or t.endswith(".BO"):
        return "₹"
    return "$"


def format_volume(vol: float) -> str:
    """Format volume numbers into readable human format (M/K/B)."""
    try:
        val = float(vol)
        if val >= 1_000_000_000:
            return f"{val / 1_000_000_000:.2f}B"
        elif val >= 1_000_000:
            return f"{val / 1_000_000:.2f}M"
        elif val >= 1_000:
            return f"{val / 1_000:.1f}K"
        elif val > 0:
            return f"{val:.0f}"
        return "0"
    except (ValueError, TypeError):
        return "0"


def normalize_ohlcv(df: pd.DataFrame, symbol: str = None) -> pd.DataFrame:
    """
    Safely flatten and normalize yfinance output into a 1D clean DataFrame
    with standard ['Open', 'High', 'Low', 'Close', 'Volume'] float columns.
    """
    if df is None or df.empty:
        return pd.DataFrame()

    d = df.copy()

    # Handle yfinance MultiIndex columns
    if isinstance(d.columns, pd.MultiIndex):
        if symbol and symbol in d.columns.levels[0]:
            d = d[symbol]
        elif symbol and symbol in d.columns.levels[1]:
            d = d.xs(symbol, axis=1, level=1)
        else:
            d.columns = [col[0] for col in d.columns]

    res = pd.DataFrame(index=d.index)
    for col in ["Open", "High", "Low", "Close", "Volume"]:
        match = [c for c in d.columns if str(c).lower() == col.lower()]
        if match:
            s = d[match[0]]
            if isinstance(s, pd.DataFrame):
                s = s.iloc[:, 0]
            res[col] = pd.to_numeric(s, errors="coerce")
        else:
            res[col] = np.nan

    return res.dropna(subset=["Close"])


def calculate_technical_confluence(df: pd.DataFrame, symbol: str) -> dict:
    """
    Comprehensive multi-factor confluence scoring algorithm.
    Evaluates:
      1. Trend (EMA 8, 21, 55 alignment)
      2. Momentum (RSI 14 & MACD crossover)
      3. Volatility (ATR 14 & Bollinger Bands position)
      4. Volume confirmation (Current vol vs SMA 20)
      5. Price Action (5-day breakout/breakdown & 20-day range)
    Yields a 0-15 Confluence Score, Grade (A+, A, B, C), and Signal (BUY, SELL, HOLD).
    """
    if len(df) < 10:
        entry = float(df["Close"].iloc[-1]) if not df.empty else 100.0
        return {
            "symbol": symbol,
            "signal": "HOLD",
            "score": 5,
            "grade": "C",
            "entry": entry,
            "stop_loss": entry * 0.98,
            "tp1": entry * 1.03,
            "tp2": entry * 1.05,
            "risk_reward": "1:1.5 / 1:2.5",
            "atr": entry * 0.02,
            "rsi": 50.0,
            "factors": ["Insufficient historical data"],
        }

    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    vol = df["Volume"]

    # EMAs
    ema8 = close.ewm(span=8, adjust=False).mean()
    ema21 = close.ewm(span=21, adjust=False).mean()
    ema55 = close.ewm(span=55, adjust=False).mean() if len(df) >= 30 else ema21

    # RSI (14)
    delta = close.diff()
    gain = delta.where(delta > 0, 0.0).rolling(window=14, min_periods=5).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(window=14, min_periods=5).mean()
    rs = gain / (loss + 1e-9)
    rsi = 100.0 - (100.0 / (1.0 + rs))

    # MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd_line = ema12 - ema26
    macd_signal = macd_line.ewm(span=9, adjust=False).mean()

    # ATR (14)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(window=14, min_periods=5).mean()

    # SMA 20 Volume
    vol_sma20 = vol.rolling(window=20, min_periods=5).mean()

    # Current values
    curr_c = float(close.iloc[-1])
    curr_ema8 = float(ema8.iloc[-1])
    curr_ema21 = float(ema21.iloc[-1])
    curr_ema55 = float(ema55.iloc[-1])
    curr_rsi = float(rsi.iloc[-1]) if not np.isnan(rsi.iloc[-1]) else 50.0
    curr_macd = float(macd_line.iloc[-1])
    curr_macd_sig = float(macd_signal.iloc[-1])
    curr_atr = float(atr.iloc[-1]) if not np.isnan(atr.iloc[-1]) else curr_c * 0.02
    if curr_atr <= 0:
        curr_atr = curr_c * 0.02
    curr_vol = float(vol.iloc[-1])
    curr_vol_sma = float(vol_sma20.iloc[-1]) if not np.isnan(vol_sma20.iloc[-1]) else curr_vol

    bull_score = 0
    bear_score = 0
    bull_factors = []
    bear_factors = []

    # 1. Trend Analysis (Max 4 pts)
    if curr_c > curr_ema21:
        bull_score += 2
        bull_factors.append("Price > EMA 21")
    else:
        bear_score += 2
        bear_factors.append("Price < EMA 21")

    if curr_ema8 > curr_ema21:
        bull_score += 1
        bull_factors.append("EMA 8 > EMA 21")
    else:
        bear_score += 1
        bear_factors.append("EMA 8 < EMA 21")

    if curr_ema21 > curr_ema55:
        bull_score += 1
        bull_factors.append("EMA 21 > EMA 55 (Trend Alignment)")
    else:
        bear_score += 1
        bear_factors.append("EMA 21 < EMA 55 (Downtrend)")

    # 2. Momentum Analysis (Max 4 pts)
    if 50.0 <= curr_rsi <= 68.0:
        bull_score += 2
        bull_factors.append(f"RSI Bullish Momentum ({curr_rsi:.1f})")
    elif curr_rsi > 68.0:
        bull_score += 1
        bull_factors.append(f"RSI Strong/Overbought ({curr_rsi:.1f})")
    elif 32.0 <= curr_rsi < 50.0:
        bear_score += 2
        bear_factors.append(f"RSI Bearish Momentum ({curr_rsi:.1f})")
    elif curr_rsi < 32.0:
        bear_score += 1
        bear_factors.append(f"RSI Weak/Oversold ({curr_rsi:.1f})")

    if curr_macd > curr_macd_sig:
        bull_score += 2
        bull_factors.append("MACD Bullish Cross")
    else:
        bear_score += 2
        bear_factors.append("MACD Bearish Cross")

    # 3. Volume Confirmation (Max 2 pts)
    if curr_vol_sma > 0 and curr_vol >= 1.25 * curr_vol_sma:
        bull_score += 2
        bear_score += 2
        ratio = curr_vol / curr_vol_sma
        bull_factors.append(f"Volume Surge ({ratio:.1f}x SMA)")
        bear_factors.append(f"Volume Surge ({ratio:.1f}x SMA)")
    elif curr_vol_sma > 0 and curr_vol >= curr_vol_sma:
        bull_score += 1
        bear_score += 1
        bull_factors.append("Above Average Volume")
        bear_factors.append("Above Average Volume")

    # 4. Price Action & Breakouts (Max 3 pts)
    high_5d = float(high.iloc[-6:-1].max()) if len(df) >= 6 else curr_c
    low_5d = float(low.iloc[-6:-1].min()) if len(df) >= 6 else curr_c

    if curr_c > high_5d:
        bull_score += 3
        bull_factors.append("5-Day High Breakout 🚀")
    elif curr_c < low_5d:
        bear_score += 3
        bear_factors.append("5-Day Low Breakdown 📉")
    else:
        bull_score += 1
        bear_score += 1

    # 5. Range & Structural Support (Max 2 pts)
    high_20d = float(high.iloc[-21:-1].max()) if len(df) >= 21 else curr_c * 1.05
    low_20d = float(low.iloc[-21:-1].min()) if len(df) >= 21 else curr_c * 0.95
    price_range = high_20d - low_20d if high_20d > low_20d else 1.0
    relative_pos = (curr_c - low_20d) / price_range

    if relative_pos >= 0.65:
        bull_score += 2
        bull_factors.append("Upper 20-Day Range")
    elif relative_pos <= 0.35:
        bear_score += 2
        bear_factors.append("Lower 20-Day Range")
    else:
        bull_score += 1
        bear_score += 1

    # Cap scores at 15
    bull_score = min(15, bull_score)
    bear_score = min(15, bear_score)

    # Determine final Signal, Score, Grade & Trade Targets
    if bull_score >= 7 and bull_score >= bear_score:
        signal = "BUY"
        score = bull_score
        factors = bull_factors
        sl = max(0.01, curr_c - (2.0 * curr_atr))
        risk = curr_c - sl
        tp1 = curr_c + (1.5 * risk)
        tp2 = curr_c + (2.5 * risk)
    elif bear_score >= 7 and bear_score > bull_score:
        signal = "SELL"
        score = bear_score
        factors = bear_factors
        sl = curr_c + (2.0 * curr_atr)
        risk = sl - curr_c
        tp1 = max(0.01, curr_c - (1.5 * risk))
        tp2 = max(0.01, curr_c - (2.5 * risk))
    else:
        signal = "HOLD"
        score = max(bull_score, bear_score, 5)
        factors = ["Consolidating / Mixed technical indicators"]
        sl = max(0.01, curr_c - (1.5 * curr_atr))
        tp1 = curr_c + (1.5 * curr_atr)
        tp2 = curr_c + (2.5 * curr_atr)

    # Grade thresholds
    if score >= CONFLUENCE_A_PLUS:
        grade = "A+"
    elif score >= CONFLUENCE_A:
        grade = "A"
    elif score >= CONFLUENCE_B:
        grade = "B"
    else:
        grade = "C"

    return {
        "symbol": symbol,
        "signal": signal,
        "score": score,
        "grade": grade,
        "entry": curr_c,
        "stop_loss": sl,
        "tp1": tp1,
        "tp2": tp2,
        "risk_reward": "1:1.5 / 1:2.5",
        "atr": curr_atr,
        "rsi": curr_rsi,
        "factors": factors,
    }


# ════════════════════════════════════════════════════════
# CACHED DATA FETCHING
# ════════════════════════════════════════════════════════

@st.cache_data(ttl=300, show_spinner=False)
def fetch_watchlist_data(symbols_tuple: tuple) -> tuple[dict, pd.DataFrame]:
    """
    Batch fetch 60-day historical quotes for all stocks in watchlist.
    Returns:
      - dict of symbol -> detailed data & history (for sparklines & scanner)
      - pd.DataFrame summary table for watchlist display
    """
    symbols = [s.strip().upper() for s in symbols_tuple if s.strip()]
    if not symbols:
        return {}, pd.DataFrame()

    results_dict = {}
    table_rows = []

    try:
        # Download multi-ticker data in a single batch
        batch_df = yf.download(
            tickers=symbols,
            period="60d",
            interval="1d",
            group_by="ticker",
            threads=True,
            progress=False,
        )
    except Exception as e:
        batch_df = pd.DataFrame()

    for sym in symbols:
        try:
            ohlcv = normalize_ohlcv(batch_df, sym)

            # Fallback if batch download failed for this symbol
            if ohlcv.empty or len(ohlcv) < 2:
                single = yf.download(sym, period="30d", interval="1d", progress=False)
                ohlcv = normalize_ohlcv(single, sym)

            if not ohlcv.empty and len(ohlcv) >= 1:
                curr_price = float(ohlcv["Close"].iloc[-1])
                prev_price = float(ohlcv["Close"].iloc[-2]) if len(ohlcv) >= 2 else curr_price
                change = curr_price - prev_price
                change_pct = (change / prev_price * 100.0) if prev_price > 0 else 0.0
                vol = float(ohlcv["Volume"].iloc[-1]) if not np.isnan(ohlcv["Volume"].iloc[-1]) else 0.0

                # Calculate Confluence & Technicals
                tech = calculate_technical_confluence(ohlcv, sym)

                # 7-day sparkline prices
                spark_prices = [float(p) for p in ohlcv["Close"].tail(10).tolist()]

                curr_sym = get_currency_symbol(sym)

                results_dict[sym] = {
                    "symbol": sym,
                    "price": curr_price,
                    "prev_price": prev_price,
                    "change": change,
                    "change_pct": change_pct,
                    "volume": vol,
                    "volume_str": format_volume(vol),
                    "signal": tech["signal"],
                    "score": tech["score"],
                    "grade": tech["grade"],
                    "entry": tech["entry"],
                    "stop_loss": tech["stop_loss"],
                    "tp1": tech["tp1"],
                    "tp2": tech["tp2"],
                    "risk_reward": tech["risk_reward"],
                    "factors": tech["factors"],
                    "spark_prices": spark_prices,
                    "currency": curr_sym,
                }

                table_rows.append({
                    "Symbol": sym,
                    "Price": f"{curr_sym}{curr_price:,.2f}",
                    "Raw_Price": curr_price,
                    "Change %": f"{change_pct:+.2f}%",
                    "Raw_Change_Pct": change_pct,
                    "Change": f"{change:+.2f}",
                    "Volume": format_volume(vol),
                    "Raw_Volume": vol,
                    "Signal": tech["signal"],
                    "Score": tech["score"],
                    "Score_Str": f"{tech['score']}/15",
                    "Grade": tech["grade"],
                })
            else:
                # Placeholder for unreachable symbol
                curr_sym = get_currency_symbol(sym)
                table_rows.append({
                    "Symbol": sym,
                    "Price": f"{curr_sym}—",
                    "Raw_Price": 0.0,
                    "Change %": "0.00%",
                    "Raw_Change_Pct": 0.0,
                    "Change": "0.00",
                    "Volume": "—",
                    "Raw_Volume": 0.0,
                    "Signal": "HOLD",
                    "Score": 5,
                    "Score_Str": "5/15",
                    "Grade": "C",
                })
                results_dict[sym] = {
                    "symbol": sym,
                    "price": 0.0,
                    "prev_price": 0.0,
                    "change": 0.0,
                    "change_pct": 0.0,
                    "volume": 0.0,
                    "volume_str": "—",
                    "signal": "HOLD",
                    "score": 5,
                    "grade": "C",
                    "entry": 0.0,
                    "stop_loss": 0.0,
                    "tp1": 0.0,
                    "tp2": 0.0,
                    "risk_reward": "1:1.5",
                    "factors": ["Data unavailable"],
                    "spark_prices": [100, 100],
                    "currency": curr_sym,
                }
        except Exception as err:
            curr_sym = get_currency_symbol(sym)
            table_rows.append({
                "Symbol": sym,
                "Price": f"{curr_sym}—",
                "Raw_Price": 0.0,
                "Change %": "0.00%",
                "Raw_Change_Pct": 0.0,
                "Change": "0.00",
                "Volume": "—",
                "Raw_Volume": 0.0,
                "Signal": "HOLD",
                "Score": 5,
                "Score_Str": "5/15",
                "Grade": "C",
            })

    summary_df = pd.DataFrame(table_rows)
    return results_dict, summary_df


@st.cache_data(ttl=300, show_spinner=False)
def fetch_sector_data(market: str = "India") -> list[dict]:
    """
    Fetch sector performance returns.
    Supports Indian NSE Sector Indices and US Sector ETFs (SPDR).
    """
    if market == "India":
        sectors = {
            "Nifty IT": "^CNXIT",
            "Nifty Bank": "^NSEBANK",
            "Nifty Auto": "^CNXAUTO",
            "Nifty FMCG": "^CNXFMCG",
            "Nifty Pharma": "^CNXPHARMA",
            "Nifty Metal": "^CNXMETAL",
            "Nifty Energy": "^CNXENERGY",
        }
    else:
        sectors = {
            "Technology (XLK)": "XLK",
            "Financials (XLF)": "XLF",
            "Healthcare (XLV)": "XLV",
            "Energy (XLE)": "XLE",
            "Consumer Disc (XLY)": "XLY",
            "Industrials (XLI)": "XLI",
            "Materials (XLB)": "XLB",
            "Utilities (XLU)": "XLU",
            "Communication (XLC)": "XLC",
        }

    results = []
    try:
        tickers = list(sectors.values())
        data = yf.download(tickers, period="5d", progress=False)
        close_df = data["Close"] if "Close" in data else pd.DataFrame()

        for name, ticker in sectors.items():
            pct = 0.0
            price = 0.0
            if ticker in close_df.columns:
                s = close_df[ticker].dropna()
                if len(s) >= 2:
                    pct = float(((s.iloc[-1] - s.iloc[-2]) / s.iloc[-2]) * 100.0)
                    price = float(s.iloc[-1])
                elif len(s) == 1:
                    price = float(s.iloc[-1])
            results.append({
                "Sector": name,
                "Ticker": ticker,
                "Return": pct,
                "Price": price,
            })
    except Exception:
        # Fallback dummy data if network fails
        fallback_sectors = [
            ("Technology", 1.45), ("Financials", -0.85), ("Healthcare", 0.62),
            ("Energy", -1.20), ("Consumer", 0.35), ("Industrials", 0.15)
        ]
        results = [{"Sector": s[0], "Ticker": s[0][:3], "Return": s[1], "Price": 100.0} for s in fallback_sectors]

    return results


# ════════════════════════════════════════════════════════
# SESSION STATE INITIALIZATION
# ════════════════════════════════════════════════════════

if "watchlist" not in st.session_state:
    st.session_state.watchlist = list(DEFAULT_WATCHLIST_INDIA)

if "scanner_results" not in st.session_state:
    st.session_state.scanner_results = None

if "last_refresh_time" not in st.session_state:
    st.session_state.last_refresh_time = datetime.now().strftime("%H:%M:%S")


# ════════════════════════════════════════════════════════
# HEADER & OVERVIEW BAR
# ════════════════════════════════════════════════════════

st.markdown("""
<div style="padding: 10px 0 20px 0;">
    <h1 style="color: #FAFAFA; margin-bottom: 4px; font-size: 2.2rem;">
        📋 Portfolio & Watchlist
    </h1>
    <p style="color: #8B95A5; font-size: 0.95rem; margin: 0;">
        Real-time multi-asset market monitor, AI-driven confluence scanner, and sector performance breakdown.
    </p>
</div>
""", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════
# MAIN TABS
# ════════════════════════════════════════════════════════

tab_watchlist, tab_scanner, tab_overview = st.tabs([
    "📋 Watchlist",
    "🔍 Scanner",
    "📊 Market Overview",
])


# ════════════════════════════════════════════════════════
# TAB 1: WATCHLIST TAB
# ════════════════════════════════════════════════════════

with tab_watchlist:
    # ── Control Bar: Add Stock & Presets ──
    st.markdown("##### ⚙️ Watchlist Management")
    c_add_input, c_add_btn, c_preset_ind, c_preset_us, c_preset_cry = st.columns([3, 1.2, 1.8, 1.8, 1.8])

    with c_add_input:
        new_symbol = st.text_input(
            "Add Stock Symbol",
            placeholder="e.g. TATAMOTORS.NS, NVDA, BTC-USD",
            label_visibility="collapsed",
            key="watchlist_add_input",
        )

    with c_add_btn:
        if st.button("➕ Add Stock", use_container_width=True):
            sym_clean = new_symbol.strip().upper()
            if sym_clean:
                if sym_clean not in st.session_state.watchlist:
                    st.session_state.watchlist.append(sym_clean)
                    st.success(f"Added **{sym_clean}** to watchlist!")
                    st.rerun()
                else:
                    st.warning(f"**{sym_clean}** is already in your watchlist.")
            else:
                st.error("Please enter a valid ticker symbol.")

    with c_preset_ind:
        if st.button("🇮🇳 India Top 20", use_container_width=True):
            st.session_state.watchlist = list(DEFAULT_WATCHLIST_INDIA)
            st.session_state.scanner_results = None
            st.toast("Loaded India Top 20 Watchlist!", icon="🇮🇳")
            st.rerun()

    with c_preset_us:
        if st.button("🇺🇸 US Top 20", use_container_width=True):
            st.session_state.watchlist = list(DEFAULT_WATCHLIST_US)
            st.session_state.scanner_results = None
            st.toast("Loaded US Top 20 Watchlist!", icon="🇺🇸")
            st.rerun()

    with c_preset_cry:
        if st.button("🪙 Crypto Top 10", use_container_width=True):
            st.session_state.watchlist = list(DEFAULT_WATCHLIST_CRYPTO)
            st.session_state.scanner_results = None
            st.toast("Loaded Crypto Top 10 Watchlist!", icon="🪙")
            st.rerun()

    # ── Fetch Watchlist Data ──
    if not st.session_state.watchlist:
        st.info("Your watchlist is currently empty. Add a symbol or load one of the presets above.")
    else:
        with st.spinner("Fetching latest quotes and technical confluence scores..."):
            stock_data_dict, watchlist_df = fetch_watchlist_data(tuple(st.session_state.watchlist))

        # Summary Metrics Bar
        if not watchlist_df.empty:
            total_stocks = len(watchlist_df)
            valid_rows = watchlist_df[watchlist_df["Raw_Price"] > 0]
            gainers = len(valid_rows[valid_rows["Raw_Change_Pct"] > 0])
            losers = len(valid_rows[valid_rows["Raw_Change_Pct"] < 0])
            avg_return = valid_rows["Raw_Change_Pct"].mean() if not valid_rows.empty else 0.0

            m1, m2, m3, m4, m5 = st.columns(5)
            with m1:
                st.metric("Total Symbols", total_stocks)
            with m2:
                st.metric("Advancing", f"{gainers} stocks", delta=f"{gainers}/{total_stocks}")
            with m3:
                st.metric("Declining", f"{losers} stocks", delta=f"-{losers}/{total_stocks}", delta_color="inverse")
            with m4:
                st.metric("Avg Daily Return", f"{avg_return:+.2f}%", delta=f"{avg_return:.2f}%")
            with m5:
                buy_signals_count = len(watchlist_df[watchlist_df["Signal"] == "BUY"])
                st.metric("Buy Setups", f"{buy_signals_count}", delta="Confluence >= 7")

        st.markdown("<br>", unsafe_allow_html=True)

        # ── Action Bar: Remove Selected, Refresh, Export CSV ──
        c_remove_select, c_remove_btn, c_refresh_btn, c_export_btn = st.columns([3, 1.5, 1.5, 1.8])

        with c_remove_select:
            stocks_to_remove = st.multiselect(
                "Select stocks to remove",
                options=st.session_state.watchlist,
                label_visibility="collapsed",
                placeholder="Select stock(s) to remove...",
                key="multiselect_remove_stocks",
            )

        with c_remove_btn:
            if st.button("🗑️ Remove Selected", use_container_width=True):
                if stocks_to_remove:
                    st.session_state.watchlist = [s for s in st.session_state.watchlist if s not in stocks_to_remove]
                    st.session_state.scanner_results = None
                    st.success(f"Removed {len(stocks_to_remove)} stocks from watchlist.")
                    st.rerun()
                else:
                    st.info("Please select at least one stock to remove.")

        with c_refresh_btn:
            if st.button("🔄 Refresh All", use_container_width=True):
                st.cache_data.clear()
                st.session_state.last_refresh_time = datetime.now().strftime("%H:%M:%S")
                st.toast("Refreshed all quotes and confluence scores!", icon="🔄")
                st.rerun()

        with c_export_btn:
            if not watchlist_df.empty:
                export_cols = ["Symbol", "Price", "Change %", "Change", "Volume", "Signal", "Score", "Grade"]
                available_cols = [c for c in export_cols if c in watchlist_df.columns]
                csv_bytes = watchlist_df[available_cols].to_csv(index=False).encode("utf-8")
                st.download_button(
                    label="📥 Export CSV",
                    data=csv_bytes,
                    file_name=f"watchlist_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                    mime="text/csv",
                    use_container_width=True,
                )

        st.markdown("<br>", unsafe_allow_html=True)

        # ── Watchlist Table Display ──
        st.markdown(f"**Watchlist Quotes** *(Last refreshed: {st.session_state.last_refresh_time})*")

        # Color-code the change % column using pandas styler
        display_df = watchlist_df[[
            "Symbol", "Price", "Change %", "Volume", "Signal", "Score_Str", "Grade"
        ]].rename(columns={"Score_Str": "Score"})

        def color_change_pct(val):
            val_str = str(val).strip()
            if val_str.startswith("+") or val_str.startswith("🟢"):
                return "color: #00D4AA; font-weight: 700;"
            elif val_str.startswith("-") or val_str.startswith("🔴"):
                return "color: #FF6B6B; font-weight: 700;"
            return "color: #FAFAFA;"

        def color_signal(val):
            val_str = str(val).upper()
            if "BUY" in val_str:
                return "color: #00D4AA; font-weight: 700;"
            elif "SELL" in val_str:
                return "color: #FF6B6B; font-weight: 700;"
            return "color: #FFD93D; font-weight: 600;"

        styler = display_df.style
        if hasattr(styler, "map"):
            styled_table = styler.map(color_change_pct, subset=["Change %"]).map(color_signal, subset=["Signal"])
        else:
            styled_table = styler.applymap(color_change_pct, subset=["Change %"]).applymap(color_signal, subset=["Signal"])

        st.dataframe(
            styled_table,
            use_container_width=True,
            hide_index=True,
            height=min(600, 45 + (len(display_df) * 36)),
        )


# ════════════════════════════════════════════════════════
# TAB 2: SCANNER TAB
# ════════════════════════════════════════════════════════

with tab_scanner:
    st.markdown("### 🔍 Scan Watchlist for Trading Signals")
    st.markdown("""
    Evaluate all watchlist stocks using algorithmic multi-layer confluence analysis.
    The engine scores each asset from **0 to 15** across Trend, Momentum, Volatility, Volume, and Breakout patterns.
    """)

    # Scanner Controls
    c_scan_btn, c_min_score, c_signal_filter = st.columns([2, 2, 2])

    with c_scan_btn:
        run_scan_clicked = st.button("▶ Run Scanner", use_container_width=True, type="primary")

    with c_min_score:
        min_confluence = st.slider("Minimum Confluence Score", min_value=1, max_value=15, value=7, step=1)

    with c_signal_filter:
        signal_filter = st.selectbox("Filter Signal Type", ["All Signals", "Buy Only", "Sell Only"])

    # Execute Scanner
    if run_scan_clicked:
        if not st.session_state.watchlist:
            st.warning("Your watchlist is empty. Add stocks in the Watchlist tab first.")
        else:
            progress_bar = st.progress(0, text="Initializing scanner...")
            scan_results = []
            total = len(st.session_state.watchlist)

            for i, sym in enumerate(st.session_state.watchlist):
                progress_bar.progress(
                    (i + 1) / total,
                    text=f"Analyzing {sym} ({i+1}/{total}) with Confluence Engine..."
                )

                try:
                    # Download 60 days of historical data
                    ohlcv_raw = yf.download(sym, period="60d", interval="1d", progress=False)
                    ohlcv = normalize_ohlcv(ohlcv_raw, sym)

                    if not ohlcv.empty and len(ohlcv) >= 10:
                        analysis = calculate_technical_confluence(ohlcv, sym)
                        curr_sym = get_currency_symbol(sym)
                        analysis["currency"] = curr_sym
                        scan_results.append(analysis)
                    else:
                        # Fallback for symbol with little data
                        curr_sym = get_currency_symbol(sym)
                        scan_results.append({
                            "symbol": sym,
                            "signal": "HOLD",
                            "score": 5,
                            "grade": "C",
                            "entry": 0.0,
                            "stop_loss": 0.0,
                            "tp1": 0.0,
                            "tp2": 0.0,
                            "risk_reward": "1:1.5",
                            "atr": 0.0,
                            "rsi": 50.0,
                            "factors": ["Insufficient data for scanning"],
                            "currency": curr_sym,
                        })
                except Exception as ex:
                    curr_sym = get_currency_symbol(sym)
                    scan_results.append({
                        "symbol": sym,
                        "signal": "HOLD",
                        "score": 5,
                        "grade": "C",
                        "entry": 0.0,
                        "stop_loss": 0.0,
                        "tp1": 0.0,
                        "tp2": 0.0,
                        "risk_reward": "1:1.5",
                        "atr": 0.0,
                        "rsi": 50.0,
                        "factors": [f"Error scanning: {str(ex)[:30]}"],
                        "currency": curr_sym,
                    })
                time.sleep(0.05)

            progress_bar.empty()
            st.session_state.scanner_results = scan_results
            st.toast("Watchlist scan completed successfully!", icon="✅")

    # ── Display Scanner Results ──
    results = st.session_state.scanner_results

    if results is None:
        st.markdown("<br>", unsafe_allow_html=True)
        st.info("👆 Click **'▶ Run Scanner'** to analyze all stocks in your watchlist and discover actionable high-confluence setups.")
    else:
        # Filter results based on user selection
        filtered_results = [r for r in results if r["score"] >= min_confluence]

        if signal_filter == "Buy Only":
            buy_results = [r for r in filtered_results if r["signal"] == "BUY"]
            sell_results = []
        elif signal_filter == "Sell Only":
            buy_results = []
            sell_results = [r for r in filtered_results if r["signal"] == "SELL"]
        else:
            buy_results = [r for r in filtered_results if r["signal"] == "BUY"]
            sell_results = [r for r in filtered_results if r["signal"] == "SELL"]

        # Sort highest score first
        buy_results.sort(key=lambda x: x["score"], reverse=True)
        sell_results.sort(key=lambda x: x["score"], reverse=True)

        st.markdown("<br>", unsafe_allow_html=True)

        col_buy_sec, col_sell_sec = st.columns(2)

        # ── TOP BUY SIGNALS ──
        with col_buy_sec:
            st.markdown(f"#### 🟢 Top Buy Signals ({len(buy_results)})")
            st.caption("Bullish momentum with high confluence score")

            if not buy_results:
                st.markdown("""
                <div style="background:#1A1D23;border:1px dashed #2D3139;border-radius:10px;padding:24px;text-align:center;">
                    <p style="color:#8B95A5;margin:0;">No Buy signals found meeting the minimum confluence score.</p>
                </div>
                """, unsafe_allow_html=True)
            else:
                for rank, item in enumerate(buy_results, start=1):
                    cs = item["currency"]
                    entry = item["entry"]
                    sl = item["stop_loss"]
                    tp1 = item["tp1"]
                    tp2 = item["tp2"]
                    score = item["score"]
                    grade = item["grade"]
                    sym = item["symbol"]

                    sl_pct = ((sl - entry) / entry * 100) if entry > 0 else 0.0
                    tp1_pct = ((tp1 - entry) / entry * 100) if entry > 0 else 0.0
                    tp2_pct = ((tp2 - entry) / entry * 100) if entry > 0 else 0.0

                    st.markdown(f"""
                    <div class="custom-card scanner-result-buy">
                        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                            <span style="font-size:1.15rem;font-weight:700;color:#FAFAFA;">
                                {rank}. {sym}
                            </span>
                            <div>
                                {grade_badge(grade)}
                                {signal_badge("BUY")}
                            </div>
                        </div>
                        <div style="margin-bottom:10px;">
                            <span style="color:#8B95A5;font-size:0.85rem;">Confluence Score: </span>
                            <strong style="color:#00D4AA;font-size:0.95rem;">{score}/15</strong>
                            {score_bar(score, 15)}
                        </div>
                        <div style="display:grid;grid-template-columns:repeat(4, 1fr);gap:8px;background:#14171E;padding:10px;border-radius:8px;margin-bottom:8px;text-align:center;">
                            <div>
                                <div style="color:#8B95A5;font-size:0.75rem;">ENTRY</div>
                                <div style="color:#FAFAFA;font-weight:700;font-size:0.85rem;">{cs}{entry:,.2f}</div>
                            </div>
                            <div>
                                <div style="color:#8B95A5;font-size:0.75rem;">STOP LOSS</div>
                                <div style="color:#FF6B6B;font-weight:700;font-size:0.85rem;">{cs}{sl:,.2f} ({sl_pct:.1f}%)</div>
                            </div>
                            <div>
                                <div style="color:#8B95A5;font-size:0.75rem;">TARGET 1</div>
                                <div style="color:#00D4AA;font-weight:700;font-size:0.85rem;">{cs}{tp1:,.2f} (+{tp1_pct:.1f}%)</div>
                            </div>
                            <div>
                                <div style="color:#8B95A5;font-size:0.75rem;">TARGET 2</div>
                                <div style="color:#00D4AA;font-weight:700;font-size:0.85rem;">{cs}{tp2:,.2f} (+{tp2_pct:.1f}%)</div>
                            </div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

                    with st.expander(f"🔎 Confluence Breakdown for {sym}"):
                        st.markdown("**Key Bullish Drivers:**")
                        for factor in item.get("factors", []):
                            st.markdown(f"- ✅ {factor}")
                        st.markdown(f"**Risk/Reward Ratio:** `{item.get('risk_reward', '1:2')}` | **RSI(14):** `{item.get('rsi', 50):.1f}`")

        # ── TOP SELL SIGNALS ──
        with col_sell_sec:
            st.markdown(f"#### 🔴 Top Sell Signals ({len(sell_results)})")
            st.caption("Bearish momentum or breakdown setups")

            if not sell_results:
                st.markdown("""
                <div style="background:#1A1D23;border:1px dashed #2D3139;border-radius:10px;padding:24px;text-align:center;">
                    <p style="color:#8B95A5;margin:0;">No Sell signals found meeting the minimum confluence score.</p>
                </div>
                """, unsafe_allow_html=True)
            else:
                for rank, item in enumerate(sell_results, start=1):
                    cs = item["currency"]
                    entry = item["entry"]
                    sl = item["stop_loss"]
                    tp1 = item["tp1"]
                    tp2 = item["tp2"]
                    score = item["score"]
                    grade = item["grade"]
                    sym = item["symbol"]

                    sl_pct = ((sl - entry) / entry * 100) if entry > 0 else 0.0
                    tp1_pct = ((tp1 - entry) / entry * 100) if entry > 0 else 0.0
                    tp2_pct = ((tp2 - entry) / entry * 100) if entry > 0 else 0.0

                    st.markdown(f"""
                    <div class="custom-card scanner-result-sell">
                        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                            <span style="font-size:1.15rem;font-weight:700;color:#FAFAFA;">
                                {rank}. {sym}
                            </span>
                            <div>
                                {grade_badge(grade)}
                                {signal_badge("SELL")}
                            </div>
                        </div>
                        <div style="margin-bottom:10px;">
                            <span style="color:#8B95A5;font-size:0.85rem;">Confluence Score: </span>
                            <strong style="color:#FF6B6B;font-size:0.95rem;">{score}/15</strong>
                            {score_bar(score, 15)}
                        </div>
                        <div style="display:grid;grid-template-columns:repeat(4, 1fr);gap:8px;background:#14171E;padding:10px;border-radius:8px;margin-bottom:8px;text-align:center;">
                            <div>
                                <div style="color:#8B95A5;font-size:0.75rem;">ENTRY</div>
                                <div style="color:#FAFAFA;font-weight:700;font-size:0.85rem;">{cs}{entry:,.2f}</div>
                            </div>
                            <div>
                                <div style="color:#8B95A5;font-size:0.75rem;">STOP LOSS</div>
                                <div style="color:#FF6B6B;font-weight:700;font-size:0.85rem;">{cs}{sl:,.2f} (+{sl_pct:.1f}%)</div>
                            </div>
                            <div>
                                <div style="color:#8B95A5;font-size:0.75rem;">TARGET 1</div>
                                <div style="color:#00D4AA;font-weight:700;font-size:0.85rem;">{cs}{tp1:,.2f} ({tp1_pct:.1f}%)</div>
                            </div>
                            <div>
                                <div style="color:#8B95A5;font-size:0.75rem;">TARGET 2</div>
                                <div style="color:#00D4AA;font-weight:700;font-size:0.85rem;">{cs}{tp2:,.2f} ({tp2_pct:.1f}%)</div>
                            </div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

                    with st.expander(f"🔎 Confluence Breakdown for {sym}"):
                        st.markdown("**Key Bearish Drivers:**")
                        for factor in item.get("factors", []):
                            st.markdown(f"- ⚠️ {factor}")
                        st.markdown(f"**Risk/Reward Ratio:** `{item.get('risk_reward', '1:2')}` | **RSI(14):** `{item.get('rsi', 50):.1f}`")


# ════════════════════════════════════════════════════════
# TAB 3: MARKET OVERVIEW TAB
# ════════════════════════════════════════════════════════

with tab_overview:
    st.markdown("### 📊 Market & Sector Analytics")

    # ── Section 1: Sector Performance ──
    st.markdown("#### 🏢 Sector Performance")

    c_sec_hdr, c_sec_toggle = st.columns([4, 2])
    with c_sec_hdr:
        st.caption("Daily returns across key market sectors to assess industry rotation.")
    with c_sec_toggle:
        # Detect if current watchlist is Indian or US to pick default
        has_indian = any(".NS" in s or ".BO" in s for s in st.session_state.watchlist)
        default_index = 0 if has_indian else 1
        sector_market = st.radio(
            "Sector Benchmark",
            options=["India (NSE Indices)", "US (SPDR Sector ETFs)"],
            horizontal=True,
            index=default_index,
            label_visibility="collapsed",
        )

    market_param = "India" if "India" in sector_market else "US"
    sector_data = fetch_sector_data(market_param)

    if sector_data:
        # Sort sectors by return ascending for horizontal bar chart
        sector_data_sorted = sorted(sector_data, key=lambda x: x["Return"])
        sec_names = [d["Sector"] for d in sector_data_sorted]
        sec_returns = [d["Return"] for d in sector_data_sorted]
        bar_colors = ["#00D4AA" if r >= 0 else "#FF6B6B" for r in sec_returns]
        bar_labels = [f"{r:+.2f}%" for r in sec_returns]

        fig_sector = go.Figure()
        fig_sector.add_trace(go.Bar(
            y=sec_names,
            x=sec_returns,
            orientation="h",
            marker=dict(
                color=bar_colors,
                line=dict(color="rgba(255, 255, 255, 0.1)", width=1),
            ),
            text=bar_labels,
            textposition="auto",
            textfont=dict(color="#FFFFFF", size=12, family="Arial Black"),
            hovertemplate="<b>%{y}</b><br>Daily Return: %{x:+.2f}%<extra></extra>",
        ))

        fig_sector.update_layout(
            height=340,
            margin=dict(l=140, r=40, t=10, b=30),
            paper_bgcolor="#1A1D23",
            plot_bgcolor="#1A1D23",
            xaxis=dict(
                title="Daily Return (%)",
                title_font=dict(color="#8B95A5", size=11),
                tickfont=dict(color="#8B95A5"),
                gridcolor="#2D3139",
                zerolinecolor="#8B95A5",
                zerolinewidth=1.5,
            ),
            yaxis=dict(
                tickfont=dict(color="#FAFAFA", size=12),
                gridcolor="rgba(0,0,0,0)",
            ),
        )
        st.plotly_chart(fig_sector, use_container_width=True, config={"displayModeBar": False})

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Section 2: Top Gainers & Top Losers ──
    st.markdown("#### ⚡ Watchlist Leaders & Laggards")
    c_gainers, c_losers = st.columns(2)

    # Get data from watchlist
    stock_dict, w_df = fetch_watchlist_data(tuple(st.session_state.watchlist))

    if not w_df.empty and "Raw_Change_Pct" in w_df.columns:
        valid_df = w_df[w_df["Raw_Price"] > 0].copy()

        # Gainers
        gainers_df = valid_df.sort_values(by="Raw_Change_Pct", ascending=False).head(5)
        # Losers
        losers_df = valid_df.sort_values(by="Raw_Change_Pct", ascending=True).head(5)

        with c_gainers:
            st.markdown("##### 🟢 Top Gainers")
            if not gainers_df.empty:
                for _, row in gainers_df.iterrows():
                    st.markdown(f"""
                    <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 14px;background:#1A1D23;border-radius:8px;border:1px solid #2D3139;margin-bottom:8px;">
                        <div>
                            <strong style="color:#FAFAFA;font-size:0.95rem;">{row['Symbol']}</strong>
                            <div style="color:#8B95A5;font-size:0.75rem;">Price: {row['Price']}</div>
                        </div>
                        <div style="text-align:right;">
                            <span style="color:#00D4AA;font-weight:700;font-size:1rem;">{row['Change %']}</span>
                            <div style="font-size:0.75rem;">{signal_badge(row['Signal'])}</div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
            else:
                st.caption("No data available.")

        with c_losers:
            st.markdown("##### 🔴 Top Losers")
            if not losers_df.empty:
                for _, row in losers_df.iterrows():
                    st.markdown(f"""
                    <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 14px;background:#1A1D23;border-radius:8px;border:1px solid #2D3139;margin-bottom:8px;">
                        <div>
                            <strong style="color:#FAFAFA;font-size:0.95rem;">{row['Symbol']}</strong>
                            <div style="color:#8B95A5;font-size:0.75rem;">Price: {row['Price']}</div>
                        </div>
                        <div style="text-align:right;">
                            <span style="color:#FF6B6B;font-weight:700;font-size:1rem;">{row['Change %']}</span>
                            <div style="font-size:0.75rem;">{signal_badge(row['Signal'])}</div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
            else:
                st.caption("No data available.")
    else:
        st.info("Watchlist data is loading or empty.")

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Section 3: Mini Sparkline Charts ──
    st.markdown("#### 📈 Mini Sparkline Trends (7-Day Price Trajectory)")
    st.caption("Micro price trajectory charts for each stock in your active watchlist.")

    if stock_dict:
        # Display in 4 responsive columns
        spark_cols = st.columns(4)
        symbols_list = list(stock_dict.keys())

        for idx, sym in enumerate(symbols_list):
            col_target = spark_cols[idx % 4]
            data = stock_dict[sym]
            prices = data.get("spark_prices", [])
            cs = data.get("currency", "$")
            curr_p = data.get("price", 0.0)
            chg_pct = data.get("change_pct", 0.0)
            is_up = chg_pct >= 0

            with col_target:
                # Build Plotly Sparkline
                fig_spark = go.Figure()
                line_color = "#00D4AA" if is_up else "#FF6B6B"
                fill_color = "rgba(0, 212, 170, 0.15)" if is_up else "rgba(255, 107, 107, 0.15)"

                if len(prices) >= 2:
                    fig_spark.add_trace(go.Scatter(
                        y=prices,
                        mode="lines",
                        line=dict(color=line_color, width=2.2),
                        fill="tozeroy",
                        fillcolor=fill_color,
                        hoverinfo="y",
                    ))
                else:
                    fig_spark.add_trace(go.Scatter(
                        y=[curr_p, curr_p],
                        mode="lines",
                        line=dict(color="#8B95A5", width=1),
                    ))

                fig_spark.update_layout(
                    showlegend=False,
                    height=55,
                    margin=dict(l=0, r=0, t=2, b=2),
                    xaxis=dict(visible=False, fixedrange=True),
                    yaxis=dict(visible=False, fixedrange=True),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                )

                st.markdown(f"""
                <div class="custom-card" style="padding: 12px 14px; margin-bottom: 8px;">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                        <span style="font-weight:700; color:#FAFAFA; font-size:0.9rem;">{sym}</span>
                        <span style="font-weight:700; font-size:0.85rem; color:{'#00D4AA' if is_up else '#FF6B6B'};">
                            {chg_pct:+.2f}%
                        </span>
                    </div>
                    <div style="font-size:0.8rem; color:#8B95A5; margin-bottom:6px;">
                        {cs}{curr_p:,.2f}
                    </div>
                </div>
                """, unsafe_allow_html=True)

                st.plotly_chart(
                    fig_spark,
                    use_container_width=True,
                    config={"displayModeBar": False},
                    key=f"spark_{sym}_{idx}",
                )
    else:
        st.info("No sparkline data available. Add stocks to your watchlist.")


# ════════════════════════════════════════════════════════
# FOOTER
# ════════════════════════════════════════════════════════
st.markdown("""
<div style="text-align: center; padding: 25px 0; margin-top: 40px; border-top: 1px solid #1E2229;">
    <p style="color: #3D4149; font-size: 0.75rem; margin: 0;">
        ⚠️ AlgoTrade AI is a simulated paper trading and analysis platform for educational purposes only. Not financial advice.
    </p>
</div>
""", unsafe_allow_html=True)
