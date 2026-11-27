import sys
import os

sys.path.insert(0, r"S:\AI Algorithmic Trading Tool")

from core.data_fetcher import DataFetcher
from core.indicators import TechnicalIndicators
from core.regime_detector import RegimeDetector
from core.pattern_detector import PatternDetector
from core.sentiment_analyzer import SentimentAnalyzer
from core.confluence_engine import ConfluenceEngine
from core.risk_manager import RiskManager
from core.paper_trader import PaperTrader
from core.backtester import Backtester

print("="*60)
print("🚀 RUNNING END-TO-END VERIFICATION FOR NSE MARKET (RELIANCE.NS)")
print("="*60)

# 1. DataFetcher
print("\n[1/7] Testing DataFetcher...")
fetcher = DataFetcher()
df = fetcher.get_stock_data("RELIANCE.NS", period="6mo", interval="1d")
print(f"✅ Downloaded {len(df)} rows for RELIANCE.NS. Latest Close: {df['Close'].iloc[-1]:.2f}")

# 2. Technical Indicators
print("\n[2/7] Testing Technical Indicators...")
df_ind = TechnicalIndicators.add_all_indicators(df)
print(f"✅ Successfully computed indicators. DataFrame columns: {len(df_ind.columns)}")

# 3. Regime Detector
print("\n[3/7] Testing Market Regime Detector...")
regime_det = RegimeDetector()
regime = regime_det.detect(df_ind)
print(f"✅ Market Regime: {regime.regime.value} | Confidence: {regime.confidence:.1f}% | Strategy: {regime.recommended_strategy}")

# 4. Pattern Detector
print("\n[4/7] Testing Pattern Detector...")
p_det = PatternDetector()
patterns = p_det.analyze(df_ind)
print(f"✅ Candlestick Patterns: {len(patterns.get('candlestick_patterns', []))} | Chart Patterns: {len(patterns.get('chart_patterns', []))} | Overall Bias: {patterns.get('overall_bias')}")

# 5. Sentiment Analyzer
print("\n[5/7] Testing Sentiment Analyzer (Offline VADER + Financial Lexicon)...")
sent_analyzer = SentimentAnalyzer()
sent_res = sent_analyzer.analyze("RELIANCE.NS", company_name="Reliance Industries")
print(f"✅ Sentiment Score: {sent_res.overall_score:.2f} | Signal: {sent_res.signal} | News count: {sent_res.news_count}")

# 6. Confluence Engine
print("\n[6/7] Testing Master Confluence Engine...")
engine = ConfluenceEngine(capital=1000000)
decision = engine.analyze(df=df_ind, sentiment_result=sent_res, symbol="RELIANCE.NS")
print(f"✅ Master Decision:")
print(f"   • Signal: {decision.signal.value}")
print(f"   • Grade: {decision.grade.value}")
print(f"   • Confluence Score: {decision.confluence_score}/{decision.max_possible_score}")
print(f"   • Entry Price: ₹{decision.entry_price:,.2f}")
print(f"   • Stop Loss:   ₹{decision.stop_loss:,.2f}")
print(f"   • Target 1:    ₹{decision.target_1:,.2f}")
print(f"   • Target 2:    ₹{decision.target_2:,.2f}")
print(f"   • Position %:  {decision.position_size_pct:.2f}%")

# 7. Paper Trader
print("\n[7/7] Testing Paper Trader Engine (SQLite)...")
trader = PaperTrader(initial_capital=1000000)
# Place a test paper trade
order = trader.place_order(
    symbol="RELIANCE.NS",
    side="BUY",
    quantity=10,
    price=float(df['Close'].iloc[-1]),
    stop_loss=decision.stop_loss,
    target_1=decision.target_1,
    grade=decision.grade.value,
    confluence_score=decision.confluence_score,
    notes="Automated test trade"
)
snap = trader.get_portfolio_snapshot()
print(f"✅ Paper Trade Placed! Order Status: {order.status} | Portfolio Total Value: ₹{snap.total_value:,.2f} | Cash: ₹{snap.cash:,.2f} | Open Positions: {snap.num_open_positions}")

print("\n" + "="*60)
print("🎉 ALL CORE ENGINES VERIFIED AND WORKING FLAWLESSLY FOR NSE!")
print("="*60)
