"""
AlgoTrade AI — Custom CSS & UI Utilities
Beautiful dark theme with neon accents for the trading dashboard.
"""

CUSTOM_CSS = """
<style>
    /* ═══════════════════════════════════════════════
       GLOBAL STYLES
       ═══════════════════════════════════════════════ */
    
    /* Main background */
    .stApp {
        background: radial-gradient(circle at 15% 10%, #111827 0%, #0B0F17 55%, #070A10 100%);
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    }
    
    /* Hide Streamlit branding */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    
    /* ═══════════════════════════════════════════════
       METRIC CARDS
       ═══════════════════════════════════════════════ */
    
    div[data-testid="stMetric"] {
        background: linear-gradient(145deg, #131823 0%, #181F2C 100%);
        border: 1px solid #1F2937;
        border-radius: 12px;
        padding: 15px 18px;
        box-shadow: 0 4px 16px rgba(0,0,0,0.35);
        transition: transform 0.2s, box-shadow 0.2s, border-color 0.2s;
    }
    
    div[data-testid="stMetric"]:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 22px rgba(0,212,170,0.12);
        border-color: rgba(0,212,170,0.55);
    }
    
    div[data-testid="stMetric"] label {
        color: #94A3B8 !important;
        font-size: 0.76rem !important;
        font-weight: 600 !important;
        text-transform: uppercase;
        letter-spacing: 0.65px;
    }
    
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
        color: #F8FAFC !important;
        font-size: 1.65rem !important;
        font-weight: 700 !important;
    }
    
    /* Green delta (positive) */
    div[data-testid="stMetric"] [data-testid="stMetricDelta"] svg {
        fill: #00D4AA;
    }
    
    /* ═══════════════════════════════════════════════
       SIDEBAR
       ═══════════════════════════════════════════════ */
    
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #090D14 0%, #0F1520 100%);
        border-right: 1px solid #1E293B;
    }
    
    section[data-testid="stSidebar"] .stSelectbox label,
    section[data-testid="stSidebar"] .stMultiSelect label {
        color: #94A3B8 !important;
        font-weight: 500;
    }
    
    /* ═══════════════════════════════════════════════
       TABS
       ═══════════════════════════════════════════════ */
    
    .stTabs [data-baseweb="tab-list"] {
        gap: 6px;
        background-color: #0E131D;
        border: 1px solid #1E293B;
        border-radius: 10px;
        padding: 4px;
    }
    
    .stTabs [data-baseweb="tab"] {
        height: 36px;
        border-radius: 7px;
        color: #94A3B8;
        font-weight: 600;
        font-size: 0.84rem;
        padding: 0 14px;
    }
    
    .stTabs [aria-selected="true"] {
        background: linear-gradient(135deg, #00D4AA 0%, #00B894 100%) !important;
        color: #070A10 !important;
        font-weight: 700;
    }
    
    /* ═══════════════════════════════════════════════
       BUTTONS (Broker-grade hierarchy)
       ═══════════════════════════════════════════════ */
    
    .stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #00D4AA 0%, #00B894 100%);
        color: #070A10;
        border: none;
        border-radius: 8px;
        font-weight: 700;
        padding: 8px 20px;
        transition: all 0.2s;
        letter-spacing: 0.3px;
    }
    
    .stButton > button[kind="primary"]:hover {
        background: linear-gradient(135deg, #00E5BB 0%, #00CCA5 100%);
        box-shadow: 0 4px 16px rgba(0,212,170,0.35);
        transform: translateY(-1px);
    }

    .stButton > button[kind="secondary"] {
        background: #161C28;
        color: #E2E8F0;
        border: 1px solid #2A3447;
        border-radius: 8px;
        font-weight: 600;
        padding: 8px 20px;
        transition: all 0.2s;
    }

    .stButton > button[kind="secondary"]:hover {
        background: #1E2636;
        border-color: #00D4AA;
        color: #FFFFFF;
    }
    
    /* Sell / Stop Red button variant */
    .sell-button .stButton > button,
    .danger-btn .stButton > button {
        background: linear-gradient(135deg, #EF4444 0%, #DC2626 100%) !important;
        color: #FFFFFF !important;
        border: none !important;
    }

    .danger-btn .stButton > button:hover {
        box-shadow: 0 4px 14px rgba(239,68,68,0.35) !important;
    }
    
    /* ═══════════════════════════════════════════════
       DATAFRAMES & TABLES
       ═══════════════════════════════════════════════ */
    
    .stDataFrame {
        border-radius: 12px;
        overflow: hidden;
    }
    
    div[data-testid="stDataFrame"] > div {
        background-color: #1A1D23;
        border-radius: 12px;
    }
    
    /* ═══════════════════════════════════════════════
       EXPANDERS
       ═══════════════════════════════════════════════ */
    
    .streamlit-expanderHeader {
        background-color: #1A1D23;
        border-radius: 8px;
        color: #FAFAFA;
        font-weight: 600;
    }
    
    /* ═══════════════════════════════════════════════
       CUSTOM COMPONENTS
       ═══════════════════════════════════════════════ */
    
    /* Trade signal badge */
    .signal-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 20px;
        font-weight: 700;
        font-size: 0.8rem;
        text-transform: uppercase;
        letter-spacing: 1px;
    }
    
    .signal-buy {
        background: rgba(0,212,170,0.2);
        color: #00D4AA;
        border: 1px solid #00D4AA;
    }
    
    .signal-sell {
        background: rgba(255,107,107,0.2);
        color: #FF6B6B;
        border: 1px solid #FF6B6B;
    }
    
    .signal-hold {
        background: rgba(255,217,61,0.2);
        color: #FFD93D;
        border: 1px solid #FFD93D;
    }
    
    /* Grade badges */
    .grade-a-plus {
        background: linear-gradient(135deg, #00D4AA, #00B894);
        color: #0E1117;
        padding: 6px 16px;
        border-radius: 8px;
        font-weight: 800;
        font-size: 1.1rem;
    }
    
    .grade-a {
        background: linear-gradient(135deg, #4ECDC4, #26A69A);
        color: #0E1117;
    }
    
    .grade-b {
        background: linear-gradient(135deg, #FFD93D, #FFC107);
        color: #0E1117;
    }
    
    .grade-c {
        background: rgba(139,149,165,0.3);
        color: #8B95A5;
    }
    
    /* ═══════════════════════════════════════════════
       CARDS
       ═══════════════════════════════════════════════ */
    
    .info-card {
        background: linear-gradient(135deg, #1A1D23 0%, #232830 100%);
        border: 1px solid #2D3139;
        border-radius: 12px;
        padding: 20px;
        margin: 8px 0;
    }
    
    .info-card h3 {
        color: #00D4AA;
        margin-bottom: 10px;
    }
    
    /* ═══════════════════════════════════════════════
       SCROLLBAR
       ═══════════════════════════════════════════════ */
    
    ::-webkit-scrollbar {
        width: 8px;
        height: 8px;
    }
    
    ::-webkit-scrollbar-track {
        background: #0E1117;
    }
    
    ::-webkit-scrollbar-thumb {
        background: #2D3139;
        border-radius: 4px;
    }
    
    ::-webkit-scrollbar-thumb:hover {
        background: #3D4149;
    }
    
    /* ═══════════════════════════════════════════════
       ANIMATIONS
       ═══════════════════════════════════════════════ */
    
    @keyframes pulse-green {
        0%, 100% { box-shadow: 0 0 0 0 rgba(0,212,170,0.4); }
        50% { box-shadow: 0 0 0 8px rgba(0,212,170,0); }
    }
    
    .pulse-green {
        animation: pulse-green 2s infinite;
    }
    
    @keyframes fadeIn {
        from { opacity: 0; transform: translateY(10px); }
        to { opacity: 1; transform: translateY(0); }
    }
    
    .fade-in {
        animation: fadeIn 0.5s ease-out;
    }
    
    /* ═══════════════════════════════════════════════
       RESPONSIVE
       ═══════════════════════════════════════════════ */
    
    @media (max-width: 768px) {
        div[data-testid="stMetric"] [data-testid="stMetricValue"] {
            font-size: 1.3rem !important;
        }
    }
</style>
"""

# ════════════════════════════════════════════════════════
# UTILITY FUNCTIONS FOR UI COMPONENTS
# ════════════════════════════════════════════════════════

def signal_badge(signal: str) -> str:
    """Return HTML for a signal badge."""
    signal_upper = signal.upper()
    if "BUY" in signal_upper or "BULL" in signal_upper:
        css_class = "signal-buy"
    elif "SELL" in signal_upper or "BEAR" in signal_upper:
        css_class = "signal-sell"
    else:
        css_class = "signal-hold"
    return f'<span class="signal-badge {css_class}">{signal}</span>'

def grade_badge(grade: str) -> str:
    """Return HTML for a grade badge."""
    grade_upper = grade.upper().replace(" ", "")
    if grade_upper == "A+":
        css_class = "grade-a-plus"
    elif grade_upper == "A":
        css_class = "grade-a"
    elif grade_upper == "B":
        css_class = "grade-b"
    else:
        css_class = "grade-c"
    return f'<span class="signal-badge {css_class}">{grade}</span>'

def pnl_color(value: float) -> str:
    """Return color string based on P&L value."""
    if value > 0:
        return "#00D4AA"
    elif value < 0:
        return "#FF6B6B"
    return "#8B95A5"

def format_currency(value: float, symbol: str = "₹") -> str:
    """Format number as currency."""
    if abs(value) >= 10000000:  # 1 crore
        return f"{symbol}{value/10000000:,.2f} Cr"
    elif abs(value) >= 100000:  # 1 lakh
        return f"{symbol}{value/100000:,.2f} L"
    elif abs(value) >= 1000:
        return f"{symbol}{value:,.0f}"
    return f"{symbol}{value:,.2f}"

def format_pct(value: float) -> str:
    """Format percentage with color indicator."""
    if value > 0:
        return f"🟢 +{value:.2f}%"
    elif value < 0:
        return f"🔴 {value:.2f}%"
    return f"⚪ {value:.2f}%"

def regime_emoji(regime: str) -> str:
    """Get emoji for market regime."""
    regime_map = {
        "STRONG_TREND_UP": "🚀",
        "Strong Uptrend": "🚀",
        "STRONG_TREND_DOWN": "📉",
        "Strong Downtrend": "📉",
        "WEAK_TREND_UP": "📈",
        "Weak Uptrend": "📈",
        "WEAK_TREND_DOWN": "🔻",
        "Weak Downtrend": "🔻",
        "RANGING": "↔️",
        "Sideways/Ranging": "↔️",
        "VOLATILE_CHOP": "🌊",
        "Volatile Chop": "🌊",
        "EXTREME_VOLATILITY": "⚡",
        "Extreme Volatility": "⚡",
    }
    return regime_map.get(regime, "📊")

def info_card(title: str, content: str, icon: str = "📊") -> str:
    """Return HTML for an info card."""
    return f"""
    <div class="info-card fade-in">
        <h3>{icon} {title}</h3>
        <p style="color: #CCCCCC; margin: 0;">{content}</p>
    </div>
    """

def score_bar(score: int, max_score: int = 15) -> str:
    """Return HTML for a confluence score bar."""
    pct = (score / max_score) * 100
    if pct >= 80:
        color = "#00D4AA"
    elif pct >= 60:
        color = "#4ECDC4"
    elif pct >= 46:
        color = "#FFD93D"
    else:
        color = "#FF6B6B"
    
    return f"""
    <div style="background: #1A1D23; border-radius: 10px; overflow: hidden; height: 24px; margin: 4px 0;">
        <div style="width: {pct}%; height: 100%; background: {color}; border-radius: 10px; 
                    display: flex; align-items: center; justify-content: center; 
                    font-weight: 700; font-size: 0.8rem; color: #0E1117;
                    transition: width 0.5s ease;">
            {score}/{max_score}
        </div>
    </div>
    """
