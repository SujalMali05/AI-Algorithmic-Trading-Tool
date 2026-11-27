"""Core trading engine modules."""
from .data_fetcher import DataFetcher
from .indicators import TechnicalIndicators
from .sentiment_analyzer import SentimentAnalyzer, NewsItem, SentimentResult
from .risk_manager import RiskManager, PositionSize, RiskMetrics
from .paper_trader import (
    PaperTrader,
    Order,
    Position,
    PortfolioSnapshot,
    OrderType,
    OrderSide,
    OrderStatus,
    PositionStatus,
)
from .regime_detector import RegimeDetector, MarketRegime, RegimeAnalysis
from .pattern_detector import (
    PatternDetector,
    CandlestickDetector,
    ChartPatternDetector,
    PatternSignal,
    PatternType,
)
from .confluence_engine import (
    ConfluenceEngine,
    TradeSignal,
    TradeGrade,
    SignalDetail,
    TradeDecision,
)
from .backtester import (
    Backtester,
    BacktestTrade,
    BacktestResult,
)

__all__ = [
    "DataFetcher",
    "TechnicalIndicators",
    "SentimentAnalyzer",
    "NewsItem",
    "SentimentResult",
    "RiskManager",
    "PositionSize",
    "RiskMetrics",
    "PaperTrader",
    "Order",
    "Position",
    "PortfolioSnapshot",
    "OrderType",
    "OrderSide",
    "OrderStatus",
    "PositionStatus",
    "RegimeDetector",
    "MarketRegime",
    "RegimeAnalysis",
    "PatternDetector",
    "CandlestickDetector",
    "ChartPatternDetector",
    "PatternSignal",
    "PatternType",
    "ConfluenceEngine",
    "TradeSignal",
    "TradeGrade",
    "SignalDetail",
    "TradeDecision",
    "Backtester",
    "BacktestTrade",
    "BacktestResult",
]


