"""
AlgoTrade AI - Configuration Settings
All settings for the trading system in one place.
"""
import os

# ════════════════════════════════════════════════════════
# APPLICATION SETTINGS
# ════════════════════════════════════════════════════════
APP_NAME = "AlgoTrade AI"
APP_VERSION = "1.0.0"
APP_ICON = "🤖"
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")

# ════════════════════════════════════════════════════════
# DATABASE
# ════════════════════════════════════════════════════════
DB_PATH = os.path.join(DATA_DIR, "algotrade.db")

# ════════════════════════════════════════════════════════
# DEFAULT MARKET
# ════════════════════════════════════════════════════════
DEFAULT_MARKET = "INDIA"  # NSE/BSE
CURRENCY_SYMBOL = "₹"
INDEX_SYMBOL = "^NSEI"    # NIFTY 50
INDEX_NAME = "NIFTY 50"

# ════════════════════════════════════════════════════════
# DEFAULT WATCHLIST
# ════════════════════════════════════════════════════════
DEFAULT_WATCHLIST = "INDIA"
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

# ════════════════════════════════════════════════════════
# TECHNICAL INDICATOR DEFAULTS
# ════════════════════════════════════════════════════════
EMA_FAST = 8
EMA_MEDIUM = 21
EMA_SLOW = 55
EMA_ANCHOR = 200
RSI_PERIOD = 14
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
BB_PERIOD = 20
BB_STD = 2.0
ADX_PERIOD = 14
ATR_PERIOD = 14
SUPERTREND_PERIOD = 10
SUPERTREND_MULTIPLIER = 3.0
STOCH_K = 14
STOCH_D = 3
STOCH_SMOOTH = 3
MFI_PERIOD = 14
VOLUME_SMA_PERIOD = 20

# ════════════════════════════════════════════════════════
# MARKET REGIME THRESHOLDS
# ════════════════════════════════════════════════════════
REGIME_STRONG_TREND_ADX = 25
REGIME_WEAK_TREND_ADX = 20
REGIME_ATR_HIGH_PERCENTILE = 60
REGIME_BB_SQUEEZE_PERCENTILE = 40
REGIME_BB_EXPAND_PERCENTILE = 70
REGIME_EXTREME_VOL_PERCENTILE = 90

# ════════════════════════════════════════════════════════
# CONFLUENCE ENGINE THRESHOLDS
# ════════════════════════════════════════════════════════
CONFLUENCE_A_PLUS = 12
CONFLUENCE_A = 10
CONFLUENCE_B = 7
CONFLUENCE_C = 5

# ════════════════════════════════════════════════════════
# RISK MANAGEMENT DEFAULTS
# ════════════════════════════════════════════════════════
DEFAULT_CAPITAL = 1000000  # ₹10 Lakhs or $10,000
MAX_RISK_PER_TRADE = 0.02  # 2% of capital
MAX_RISK_PER_DAY = 0.05   # 5% of capital
MAX_RISK_PER_WEEK = 0.10  # 10% of capital
MAX_DRAWDOWN = 0.15       # 15% from peak
MAX_POSITION_PCT = 0.05   # 5% of capital per position

# Stop-loss ATR multipliers per regime
SL_MULTIPLIER_STRONG_TREND = 2.5
SL_MULTIPLIER_WEAK_TREND = 2.0
SL_MULTIPLIER_RANGING = 1.5

# Take-profit levels (as multiples of risk)
TP1_RATIO = 1.5
TP2_RATIO = 2.5
TP1_SIZE_PCT = 0.33
TP2_SIZE_PCT = 0.33

# ════════════════════════════════════════════════════════
# PAPER TRADING DEFAULTS
# ════════════════════════════════════════════════════════
PAPER_TRADING_CAPITAL = 1000000
PAPER_TRADING_COMMISSION = 0.0003  # 0.03% per trade (like Zerodha)

# ════════════════════════════════════════════════════════
# SENTIMENT ANALYSIS
# ════════════════════════════════════════════════════════
NEWS_LOOKBACK_HOURS = 48
SENTIMENT_BULLISH_THRESHOLD = 0.5
SENTIMENT_MILD_BULL_THRESHOLD = 0.3
SENTIMENT_BEARISH_THRESHOLD = -0.5
SENTIMENT_MILD_BEAR_THRESHOLD = -0.3

# ════════════════════════════════════════════════════════
# UI THEME
# ════════════════════════════════════════════════════════
THEME_PRIMARY = "#00D4AA"      # Neon green
THEME_SECONDARY = "#FF6B6B"    # Red for sell
THEME_BG_DARK = "#0E1117"      # Dark background
THEME_BG_CARD = "#1A1D23"      # Card background
THEME_TEXT = "#FAFAFA"          # Light text
THEME_ACCENT = "#4ECDC4"       # Accent color
THEME_PROFIT = "#00D4AA"       # Green for profit
THEME_LOSS = "#FF6B6B"         # Red for loss
THEME_WARNING = "#FFD93D"      # Yellow for warning
