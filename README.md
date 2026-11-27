# AlgoTrade AI
# AI-Powered Algorithmic Trading System

## 🚀 Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the application
streamlit run app.py
```

## 📁 Project Structure

```
AlgoTrade AI/
├── app.py                          # Main entry point
├── requirements.txt                # Python dependencies
├── .streamlit/
│   └── config.toml                 # Streamlit theme config
├── config/
│   └── settings.py                 # All configuration settings
├── core/
│   ├── data_fetcher.py             # Market data (yfinance)
│   ├── indicators.py               # Technical indicators
│   ├── regime_detector.py          # Market regime detection
│   ├── pattern_detector.py         # Candlestick & chart patterns
│   ├── sentiment_analyzer.py       # AI news sentiment
│   ├── confluence_engine.py        # Master scoring engine
│   ├── risk_manager.py             # Position sizing & risk
│   ├── paper_trader.py             # Paper trading engine
│   └── backtester.py               # Backtesting engine
├── ui/
│   └── styles.py                   # Custom CSS & UI utilities
├── pages/
│   ├── 1_📊_Dashboard.py           # Market overview dashboard
│   ├── 2_🔍_Stock_Analysis.py      # Detailed stock analysis
│   ├── 3_💰_Paper_Trading.py       # Paper trading interface
│   ├── 4_📈_Backtesting.py         # Strategy backtesting
│   └── 5_📋_Portfolio.py           # Watchlist & scanner
├── data/
│   └── algotrade.db                # SQLite database (auto-created)
└── assets/
    └── (images/icons)
```

## 🔑 Key Features

- **6-Layer Confluence Analysis**: Only trades when multiple signals agree
- **AI Sentiment Analysis**: NLP-powered news scoring
- **Paper Trading**: Practice with ₹10 Lakhs virtual money
- **Backtesting**: Test strategies on years of historical data
- **Beautiful UI**: Professional dark theme with interactive charts

## 💡 100% Free & Open Source
- Market data: yfinance (free)
- Sentiment: VADER NLP (offline, free)
- News: RSS feeds (free)
- Database: SQLite (built-in)
- Charts: Plotly (free)
- Dashboard: Streamlit (free)

## ⚠️ Disclaimer
This is an educational tool for paper trading only. Not financial advice.
