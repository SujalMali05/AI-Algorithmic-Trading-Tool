"""
🤖 AlgoTrade AI — Main Application Entry Point
=================================================
An AI-powered algorithmic trading system with paper trading.

Run with: streamlit run app.py
"""

import streamlit as st
import sys
import os

# Add project root to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ui.styles import CUSTOM_CSS

# ════════════════════════════════════════════════════════
# PAGE CONFIGURATION
# ════════════════════════════════════════════════════════
st.set_page_config(
    page_title="AlgoTrade AI",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        'About': "# 🤖 AlgoTrade AI\nAI-Powered Algorithmic Trading System\nVersion 1.0.0"
    }
)

# Apply custom CSS
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# ════════════════════════════════════════════════════════
# SIDEBAR
# ════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown("""
    <div style="text-align: center; padding: 20px 0;">
        <h1 style="color: #00D4AA; font-size: 2rem; margin: 0;">🤖</h1>
        <h2 style="color: #FAFAFA; font-size: 1.3rem; margin: 5px 0;">AlgoTrade AI</h2>
        <p style="color: #8B95A5; font-size: 0.8rem; margin: 0;">AI-Powered Trading System</p>
        <p style="color: #4ECDC4; font-size: 0.7rem; margin: 5px 0;">v1.0.0 • Paper Trading Mode</p>
    </div>
    <hr style="border-color: #2D3139; margin: 10px 0;">
    """, unsafe_allow_html=True)
    
    # Quick navigation info
    st.markdown("""
    <div style="padding: 10px; background: #1A1D23; border-radius: 8px; margin: 10px 0;">
        <p style="color: #8B95A5; font-size: 0.75rem; margin: 0 0 8px 0;">📌 NAVIGATION</p>
        <p style="color: #CCCCCC; font-size: 0.85rem; margin: 2px 0;">📊 Dashboard — Market overview</p>
        <p style="color: #CCCCCC; font-size: 0.85rem; margin: 2px 0;">🔍 Stock Analysis — Deep analysis</p>
        <p style="color: #CCCCCC; font-size: 0.85rem; margin: 2px 0;">💰 Paper Trading — Virtual trades</p>
        <p style="color: #CCCCCC; font-size: 0.85rem; margin: 2px 0;">📈 Backtesting — Test strategies</p>
        <p style="color: #CCCCCC; font-size: 0.85rem; margin: 2px 0;">📋 Portfolio — Watchlist & scanner</p>
    </div>
    """, unsafe_allow_html=True)
    
    st.markdown("---")
    
    # System status
    st.markdown("##### ⚙️ System Status")
    
    modules_status = {}
    module_names = {
        'core.data_fetcher': 'Data Fetcher',
        'core.indicators': 'Technical Indicators', 
        'core.regime_detector': 'Regime Detector',
        'core.pattern_detector': 'Pattern Detector',
        'core.sentiment_analyzer': 'Sentiment Analyzer',
        'core.confluence_engine': 'Confluence Engine',
        'core.risk_manager': 'Risk Manager',
        'core.paper_trader': 'Paper Trader',
        'core.backtester': 'Backtester',
    }
    
    all_ok = True
    for module, name in module_names.items():
        try:
            __import__(module)
            modules_status[name] = "✅"
        except Exception:
            modules_status[name] = "⏳"
            all_ok = False
    
    for name, status in modules_status.items():
        st.markdown(f"<span style='font-size: 0.8rem;'>{status} {name}</span>", unsafe_allow_html=True)
    
    if all_ok:
        st.success("All systems operational! 🚀")
    else:
        st.info("Some modules are loading...")

# ════════════════════════════════════════════════════════
# MAIN CONTENT — LANDING PAGE
# ════════════════════════════════════════════════════════

# Hero Section
st.markdown("""
<div style="text-align: center; padding: 60px 20px 40px 20px;">
    <h1 style="font-size: 3.5rem; color: #FAFAFA; margin-bottom: 10px;">
        🤖 AlgoTrade <span style="color: #00D4AA;">AI</span>
    </h1>
    <p style="font-size: 1.2rem; color: #8B95A5; max-width: 700px; margin: 0 auto 30px auto;">
        AI-Powered Algorithmic Trading System with Multi-Layer Confluence Analysis, 
        Real-time Sentiment Scoring, and Smart Risk Management.
    </p>
    <p style="font-size: 0.9rem; color: #4ECDC4; margin-bottom: 10px;">
        📊 6-Layer Analysis Engine · 🧠 AI Sentiment · 📈 Paper Trading · 🔬 Backtesting
    </p>
</div>
""", unsafe_allow_html=True)

# Feature Cards
col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("""
    <div style="background: linear-gradient(135deg, #1A1D23 0%, #232830 100%); 
                border: 1px solid #2D3139; border-radius: 12px; padding: 25px; 
                text-align: center; height: 220px;">
        <div style="font-size: 2.5rem; margin-bottom: 10px;">📊</div>
        <h3 style="color: #00D4AA; margin: 10px 0;">Multi-Layer Analysis</h3>
        <p style="color: #8B95A5; font-size: 0.9rem;">
            6 independent analysis layers: Market Regime, Technical Analysis, 
            Volume, Sentiment, Pattern Detection & Risk Management
        </p>
    </div>
    """, unsafe_allow_html=True)

with col2:
    st.markdown("""
    <div style="background: linear-gradient(135deg, #1A1D23 0%, #232830 100%); 
                border: 1px solid #2D3139; border-radius: 12px; padding: 25px; 
                text-align: center; height: 220px;">
        <div style="font-size: 2.5rem; margin-bottom: 10px;">🧠</div>
        <h3 style="color: #4ECDC4; margin: 10px 0;">AI Confluence Engine</h3>
        <p style="color: #8B95A5; font-size: 0.9rem;">
            Trades only when multiple signals agree. 15-point scoring system 
            grades every trade from A+ to C, reducing false signals.
        </p>
    </div>
    """, unsafe_allow_html=True)

with col3:
    st.markdown("""
    <div style="background: linear-gradient(135deg, #1A1D23 0%, #232830 100%); 
                border: 1px solid #2D3139; border-radius: 12px; padding: 25px; 
                text-align: center; height: 220px;">
        <div style="font-size: 2.5rem; margin-bottom: 10px;">💰</div>
        <h3 style="color: #FFD93D; margin: 10px 0;">Paper Trading</h3>
        <p style="color: #8B95A5; font-size: 0.9rem;">
            Practice with virtual money. Full order management, P&L tracking, 
            equity curves, and performance analytics.
        </p>
    </div>
    """, unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

col4, col5, col6 = st.columns(3)

with col4:
    st.markdown("""
    <div style="background: linear-gradient(135deg, #1A1D23 0%, #232830 100%); 
                border: 1px solid #2D3139; border-radius: 12px; padding: 25px; 
                text-align: center; height: 220px;">
        <div style="font-size: 2.5rem; margin-bottom: 10px;">🔬</div>
        <h3 style="color: #FF6B6B; margin: 10px 0;">Backtesting</h3>
        <p style="color: #8B95A5; font-size: 0.9rem;">
            Test strategies on years of historical data. See equity curves, 
            drawdowns, Sharpe ratios, and trade-by-trade results.
        </p>
    </div>
    """, unsafe_allow_html=True)

with col5:
    st.markdown("""
    <div style="background: linear-gradient(135deg, #1A1D23 0%, #232830 100%); 
                border: 1px solid #2D3139; border-radius: 12px; padding: 25px; 
                text-align: center; height: 220px;">
        <div style="font-size: 2.5rem; margin-bottom: 10px;">📰</div>
        <h3 style="color: #00D4AA; margin: 10px 0;">Sentiment Analysis</h3>
        <p style="color: #8B95A5; font-size: 0.9rem;">
            AI-powered news analysis using NLP. Scores headlines as 
            bullish/bearish and factors into trade decisions.
        </p>
    </div>
    """, unsafe_allow_html=True)

with col6:
    st.markdown("""
    <div style="background: linear-gradient(135deg, #1A1D23 0%, #232830 100%); 
                border: 1px solid #2D3139; border-radius: 12px; padding: 25px; 
                text-align: center; height: 220px;">
        <div style="font-size: 2.5rem; margin-bottom: 10px;">🛡️</div>
        <h3 style="color: #4ECDC4; margin: 10px 0;">Risk Management</h3>
        <p style="color: #8B95A5; font-size: 0.9rem;">
            Kelly Criterion position sizing, ATR-based stops, daily loss limits, 
            and automatic drawdown protection.
        </p>
    </div>
    """, unsafe_allow_html=True)

# How it works
st.markdown("<br>", unsafe_allow_html=True)
st.markdown("""
<div style="text-align: center; padding: 30px 20px; background: linear-gradient(135deg, #1A1D23 0%, #232830 100%);
            border: 1px solid #2D3139; border-radius: 12px; margin: 20px 0;">
    <h2 style="color: #FAFAFA; margin-bottom: 20px;">⚡ How It Works</h2>
    <div style="display: flex; justify-content: center; gap: 15px; flex-wrap: wrap; max-width: 900px; margin: 0 auto;">
        <div style="background: #0E1117; border-radius: 8px; padding: 15px; width: 150px;">
            <div style="color: #00D4AA; font-size: 1.5rem;">①</div>
            <div style="color: #CCCCCC; font-size: 0.85rem;">Detect Market<br>Regime</div>
        </div>
        <div style="color: #3D4149; font-size: 2rem; align-self: center;">→</div>
        <div style="background: #0E1117; border-radius: 8px; padding: 15px; width: 150px;">
            <div style="color: #4ECDC4; font-size: 1.5rem;">②</div>
            <div style="color: #CCCCCC; font-size: 0.85rem;">Analyze<br>Indicators</div>
        </div>
        <div style="color: #3D4149; font-size: 2rem; align-self: center;">→</div>
        <div style="background: #0E1117; border-radius: 8px; padding: 15px; width: 150px;">
            <div style="color: #FFD93D; font-size: 1.5rem;">③</div>
            <div style="color: #CCCCCC; font-size: 0.85rem;">Score<br>Confluence</div>
        </div>
        <div style="color: #3D4149; font-size: 2rem; align-self: center;">→</div>
        <div style="background: #0E1117; border-radius: 8px; padding: 15px; width: 150px;">
            <div style="color: #FF6B6B; font-size: 1.5rem;">④</div>
            <div style="color: #CCCCCC; font-size: 0.85rem;">Manage<br>Risk</div>
        </div>
        <div style="color: #3D4149; font-size: 2rem; align-self: center;">→</div>
        <div style="background: #0E1117; border-radius: 8px; padding: 15px; width: 150px;">
            <div style="color: #00D4AA; font-size: 1.5rem;">⑤</div>
            <div style="color: #CCCCCC; font-size: 0.85rem;">Execute<br>Trade</div>
        </div>
    </div>
</div>
""", unsafe_allow_html=True)

# Getting started
st.markdown("<br>", unsafe_allow_html=True)
st.markdown("""
<div style="text-align: center; padding: 20px;">
    <p style="color: #8B95A5; font-size: 0.9rem;">
        👈 Use the <strong style="color: #00D4AA;">sidebar navigation</strong> to explore different sections.
        Start with the <strong style="color: #4ECDC4;">Dashboard</strong> for a market overview,
        or go to <strong style="color: #FFD93D;">Stock Analysis</strong> to analyze a specific stock.
    </p>
</div>
""", unsafe_allow_html=True)

# Footer
st.markdown("""
<div style="text-align: center; padding: 30px 20px; margin-top: 40px; border-top: 1px solid #1E2229;">
    <p style="color: #3D4149; font-size: 0.75rem;">
        ⚠️ This is a paper trading system for educational purposes only. 
        Not financial advice. Past performance does not guarantee future results.
        Always do your own research before investing real money.
    </p>
    <p style="color: #2D3139; font-size: 0.7rem; margin-top: 5px;">
        Built with ❤️ using Python, Streamlit, Plotly, and AI
    </p>
</div>
""", unsafe_allow_html=True)
