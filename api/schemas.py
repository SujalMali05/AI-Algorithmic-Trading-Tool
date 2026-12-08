"""Pydantic request and response models for the AlgoTrade AI FastAPI backend."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


VALID_TRADING_CATEGORIES = (
    "NIFTY_OPTIONS",
    "BANKNIFTY_OPTIONS",
    "SENSEX_OPTIONS",
    "COMMODITIES",
    "NSE_STOCKS",
)
VALID_MIN_GRADES = ("A+", "A", "B")
VALID_TIMEFRAMES = ("5m", "15m", "1d")
VALID_FNO_EXIT_PROFILES = ("BOTH", "INTRADAY", "SWING")


# ════════════════════════════════════════════════════════
# PORTFOLIO & PERFORMANCE SCHEMAS
# ════════════════════════════════════════════════════════


class PortfolioSnapshotResponse(BaseModel):
    timestamp: str
    total_value: float
    cash: float
    invested: float
    market_value: float = 0.0
    unrealized_pnl: float
    realized_pnl: float
    total_pnl: float
    total_pnl_pct: float
    initial_capital: float = 0.0
    num_open_positions: int
    num_closed_trades: int
    win_rate: float
    avg_r_multiple: float
    max_drawdown: float


class TradeSummary(BaseModel):
    symbol: str
    pnl: float
    entry_price: float
    exit_price: float
    exit_time: str


class StreakDetails(BaseModel):
    type: str
    count: int


class PerformanceStatsResponse(BaseModel):
    total_pnl: float
    total_pnl_pct: float
    realized_pnl: float
    unrealized_pnl: float
    total_trades: int
    wins: int
    losses: int
    breakeven: int
    win_rate: float
    loss_rate: float
    gross_profit: float
    gross_loss: float
    profit_factor: float
    avg_win: float
    avg_loss: float
    payoff_ratio: float
    avg_r_multiple: float
    sharpe_ratio: float
    max_drawdown: float
    best_trade: Optional[TradeSummary] = None
    worst_trade: Optional[TradeSummary] = None
    average_holding_period: str
    current_streak: str
    streak_details: StreakDetails
    expectancy: float


class EquityCurvePoint(BaseModel):
    timestamp: str
    total_value: float
    cash: float
    invested: float
    unrealized_pnl: float
    realized_pnl: float
    peak: float
    drawdown: float
    drawdown_pct: float


# ════════════════════════════════════════════════════════
# POSITIONS & ORDERS SCHEMAS
# ════════════════════════════════════════════════════════


class ParsedPositionNotes(BaseModel):
    type: str
    segment: str
    underlying: str
    strike: Optional[float] = None
    option_type: Optional[str] = None
    expiry: Optional[str] = None
    flag: str
    flags: List[str] = Field(default_factory=list)
    trade_mode: Optional[str] = None
    strategy: Optional[str] = None
    source: Optional[str] = None
    leverage: Optional[str] = None
    breadth: Optional[str] = None
    close_reason: Optional[str] = None


class PositionResponse(BaseModel):
    id: int
    symbol: str
    side: str
    quantity: int
    entry_price: float
    current_price: float
    stop_loss: float
    target_1: float
    target_2: float
    target_3: float
    unrealized_pnl: float
    unrealized_pnl_pct: float
    status: str
    entry_time: str
    exit_time: str
    exit_price: float
    realized_pnl: float
    grade: str
    confluence_score: int
    notes: str
    # Parsed metadata & derived analytics
    is_fno: bool
    position_type: str
    segment: str
    expiry: Optional[str] = None
    lot_size: Optional[int] = None
    lots: Optional[float] = None
    trade_mode: Optional[str] = None
    flag: str
    flags: List[str] = Field(default_factory=list)
    strategy: Optional[str] = None
    parsed_notes: ParsedPositionNotes
    capital_used: float
    current_value: float
    risk_at_sl: float
    r_multiple: float


class PositionsWsPayload(BaseModel):
    open: List[PositionResponse]
    closed_count: int


class OrderResponse(BaseModel):
    id: int
    symbol: str
    side: str
    order_type: str
    quantity: int
    price: float
    stop_price: float
    filled_price: float
    status: str
    timestamp: str
    fill_timestamp: str
    commission: float
    notes: str
    is_fno: bool
    lot_size: Optional[int] = None
    lots: Optional[float] = None
    position_type: str
    order_value: float
    event_type: str


# ════════════════════════════════════════════════════════
# AUTO-TRADER BOT SCHEMAS
# ════════════════════════════════════════════════════════


class AutoTraderConfigSchema(BaseModel):
    mode: str = "ALL"
    active_categories: List[str] = Field(
        default_factory=lambda: list(VALID_TRADING_CATEGORIES)
    )
    min_grade: str = "B"
    timeframe: str = "15m"
    interval_seconds: int = 120
    max_open_positions: int = 5
    max_daily_trades: int = 8
    lots_per_fno_trade: int = 1
    demo_24_7: bool = True
    mis_intraday_mode: bool = True
    mis_leverage: int = 5
    enable_reversal_guardian: bool = True
    fno_exit_profile: str = "BOTH"
    fno_max_one_per_underlying: bool = True
    enable_index_breadth: bool = True
    fno_intraday_square_off: bool = True
    max_trade_capital_pct: float = 50.0


class AutoTraderConfigUpdate(BaseModel):
    mode: Optional[str] = None
    active_categories: Optional[List[str]] = None
    min_grade: Optional[str] = None
    timeframe: Optional[str] = None
    interval_seconds: Optional[int] = Field(default=None, ge=10, le=3600)
    max_open_positions: Optional[int] = Field(default=None, ge=1, le=50)
    max_daily_trades: Optional[int] = Field(default=None, ge=1, le=100)
    lots_per_fno_trade: Optional[int] = Field(default=None, ge=1, le=50)
    demo_24_7: Optional[bool] = None
    mis_intraday_mode: Optional[bool] = None
    mis_leverage: Optional[int] = Field(default=None, ge=1, le=5)
    enable_reversal_guardian: Optional[bool] = None
    fno_exit_profile: Optional[str] = None
    fno_max_one_per_underlying: Optional[bool] = None
    enable_index_breadth: Optional[bool] = None
    fno_intraday_square_off: Optional[bool] = None
    max_trade_capital_pct: Optional[float] = Field(default=None, ge=10.0, le=100.0)

    @field_validator("active_categories")
    @classmethod
    def validate_categories(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return None
        deduped: List[str] = []
        for item in v:
            norm = str(item).strip().upper()
            if norm not in VALID_TRADING_CATEGORIES:
                raise ValueError(
                    f"Invalid category '{item}'. Allowed: {list(VALID_TRADING_CATEGORIES)}"
                )
            if norm not in deduped:
                deduped.append(norm)
        return deduped

    @field_validator("min_grade")
    @classmethod
    def validate_min_grade(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        norm = v.strip().upper()
        if norm not in VALID_MIN_GRADES:
            raise ValueError(
                f"Invalid min_grade '{v}'. Allowed: {list(VALID_MIN_GRADES)}"
            )
        return norm

    @field_validator("timeframe")
    @classmethod
    def validate_timeframe(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        norm = v.strip().lower()
        if norm not in VALID_TIMEFRAMES:
            raise ValueError(
                f"Invalid timeframe '{v}'. Allowed: {list(VALID_TIMEFRAMES)}"
            )
        return norm

    @field_validator("fno_exit_profile")
    @classmethod
    def validate_fno_exit_profile(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        norm = v.strip().upper()
        if norm not in VALID_FNO_EXIT_PROFILES:
            raise ValueError(
                f"Invalid fno_exit_profile '{v}'. Allowed: {list(VALID_FNO_EXIT_PROFILES)}"
            )
        return norm


class BotStatusResponse(BaseModel):
    running: bool
    cycles: int
    last_scan: str
    daily_trades: int
    mode: str
    min_grade: str
    demo_24_7: bool
    market_session: str
    config: AutoTraderConfigSchema


class BotActionResponse(BaseModel):
    status: str
    message: str
    running: bool
    bot_status: BotStatusResponse


class BotConfigUpdateResponse(BaseModel):
    status: str
    message: str
    config: AutoTraderConfigSchema
    bot_status: BotStatusResponse


class BotScanResponse(BaseModel):
    status: str
    trades_placed: int
    closed: int
    bot_status: BotStatusResponse


class BotLogEntry(BaseModel):
    time: str
    level: str
    message: str


class ActionResponse(BaseModel):
    status: str
    message: str


# ════════════════════════════════════════════════════════
# BROKER & MARKET DATA SCHEMAS
# ════════════════════════════════════════════════════════


class BrokerStatusResponse(BaseModel):
    broker: str = "Angel One SmartAPI"
    has_credentials: bool
    logged_in: bool
    trading_mode: str
    last_login_at: Optional[str] = None
    ws_connected: bool
    ws_last_error: Optional[str] = None
    scrip_master_synced: bool
    scrip_master_count: int = 0
    live_ticks_count: int = 0


class MarketSessionResponse(BaseModel):
    session_mode: str
    nse_market_open: bool
    timestamp_ist: str
    description: str
    active_windows: Dict[str, bool]


class IndexQuote(BaseModel):
    name: str
    symbol: str
    price: float
    change: float
    change_pct: float
    volume: int = 0
    timestamp: str
    source: Optional[str] = None
    error: Optional[str] = None


class MarketIndicesResponse(BaseModel):
    NIFTY: IndexQuote
    BANKNIFTY: IndexQuote
    SENSEX: IndexQuote
    VIX: IndexQuote


class StockPriceResponse(BaseModel):
    symbol: str
    price: float
    change: float
    change_pct: float
    volume: int
    timestamp: str
    source: Optional[str] = None


class CandleBar(BaseModel):
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    returns: Optional[float] = None
    log_returns: Optional[float] = None


class StockCandlesResponse(BaseModel):
    symbol: str
    period: str
    interval: str
    count: int
    candles: List[CandleBar]


# ════════════════════════════════════════════════════════
# WEBSOCKET ENVELOPE SCHEMA
# ════════════════════════════════════════════════════════


class WsLiveMessage(BaseModel):
    type: str
    data: Any


# ════════════════════════════════════════════════════════
# MANUAL PAPER TRADING, F&O CHAIN, BREADTH & BACKTEST SCHEMAS
# ════════════════════════════════════════════════════════


class ManualOrderRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=64)
    side: str = Field(default="BUY")
    order_type: str = Field(default="MARKET")
    quantity: int = Field(..., gt=0, le=1000000)
    price: Optional[float] = Field(default=None, gt=0)
    stop_loss: Optional[float] = Field(default=None, ge=0)
    target_1: Optional[float] = Field(default=None, ge=0)
    target_2: Optional[float] = Field(default=None, ge=0)
    target_3: Optional[float] = Field(default=None, ge=0)
    notes: str = Field(default="Manual Web UI Order", max_length=256)

    @field_validator("side")
    @classmethod
    def validate_side(cls, v: str) -> str:
        norm = v.strip().upper()
        if norm in ("LONG", "BUY"):
            return "BUY"
        if norm in ("SHORT", "SELL"):
            return "SELL"
        raise ValueError("side must be BUY/LONG or SELL/SHORT")

    @field_validator("order_type")
    @classmethod
    def validate_order_type(cls, v: str) -> str:
        norm = v.strip().upper()
        if norm not in ("MARKET", "LIMIT"):
            raise ValueError("order_type must be MARKET or LIMIT")
        return norm


class ClosePositionRequest(BaseModel):
    exit_price: Optional[float] = Field(default=None, gt=0)
    quantity: Optional[int] = Field(default=None, gt=0)
    reason: str = Field(default="Manual Web UI Close", max_length=160)


class ClosePositionResponse(BaseModel):
    position_id: int
    symbol: str
    quantity: int
    entry_price: float
    exit_price: float
    pnl: float
    pnl_pct: float
    commission: float
    reason: str
    status: str
    timestamp: str


class AddFundsRequest(BaseModel):
    amount: float = Field(..., gt=0, le=100000000)


class OptionStrikeRow(BaseModel):
    strike: int
    ce_oi: int = 0
    ce_chg_oi: int = 0
    ce_volume: int = 0
    ce_iv: float = 0.0
    ce_ltp: float = 0.0
    ce_delta: float = 0.0
    ce_theta: float = 0.0
    pe_oi: int = 0
    pe_chg_oi: int = 0
    pe_volume: int = 0
    pe_iv: float = 0.0
    pe_ltp: float = 0.0
    pe_delta: float = 0.0
    pe_theta: float = 0.0
    is_atm: bool = False


class OptionChainResponse(BaseModel):
    symbol: str
    spot_price: float
    atm_strike: int
    expiry_date: str
    days_to_expiry: float
    india_vix: float
    total_ce_oi: int
    total_pe_oi: int
    pcr_oi: float
    pcr_chg_oi: float
    max_pain_strike: int
    resistance_strikes: List[int] = Field(default_factory=list)
    support_strikes: List[int] = Field(default_factory=list)
    oi_sentiment: str
    data_source: str
    timestamp: str
    strikes: List[OptionStrikeRow] = Field(default_factory=list)


class ConstituentBreadthItem(BaseModel):
    symbol: str
    name: str
    weight_pct: float
    price: float
    change_pct: float
    above_vwap: bool
    ema_bullish: bool
    rsi: float
    stock_score: float
    bias: str


class IndexBreadthResponse(BaseModel):
    index_symbol: str
    weighted_score: float
    bullish_weight_pct: float
    bearish_weight_pct: float
    advancers: int
    decliners: int
    breadth_signal: str
    timestamp: str
    constituents: List[ConstituentBreadthItem] = Field(default_factory=list)


class ConfluenceSignalDetailItem(BaseModel):
    name: str
    score: int
    max_score: int
    status: str
    description: str


class StockAnalysisResponse(BaseModel):
    symbol: str
    timestamp: str
    current_price: float
    regime: str
    signal: str
    grade: str
    total_score: int
    max_score: int
    confidence_pct: float
    entry_price: float
    stop_loss: float
    target_1: float
    target_2: float
    target_3: float
    risk_reward_t1: float
    risk_reward_t2: float
    position_size_shares: int
    summary: str
    signals: List[ConfluenceSignalDetailItem] = Field(default_factory=list)
    indicators: Dict[str, Optional[float]] = Field(default_factory=dict)


class BacktestRequest(BaseModel):
    symbol: str = Field(default="RELIANCE.NS", min_length=1, max_length=40)
    period: str = Field(default="6mo")
    interval: str = Field(default="1d")
    min_confluence_score: int = Field(default=7, ge=2, le=15)
    initial_capital: float = Field(default=1000000.0, ge=10000.0, le=100000000.0)


class BacktestTradeItem(BaseModel):
    symbol: str
    direction: str
    entry_date: str
    entry_price: float
    exit_date: str
    exit_price: float
    quantity: int
    pnl: float
    pnl_pct: float
    r_multiple: float
    holding_days: int
    exit_reason: str
    confluence_score: int
    grade: str


class BacktestEquityPoint(BaseModel):
    date: str
    equity: float
    buy_hold_equity: float
    drawdown_pct: float


class BacktestResponse(BaseModel):
    strategy_name: str
    symbol: str
    period: str
    interval: str
    initial_capital: float
    final_capital: float
    total_return: float
    total_return_pct: float
    annualized_return: float
    buy_hold_return: float
    buy_hold_return_pct: float
    alpha: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    max_drawdown_duration: int
    calmar_ratio: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    avg_win: float
    avg_loss: float
    profit_factor: float
    avg_r_multiple: float
    best_trade: float
    worst_trade: float
    avg_holding_days: float
    max_consecutive_wins: int
    max_consecutive_losses: int
    trades: List[BacktestTradeItem] = Field(default_factory=list)
    equity_curve: List[BacktestEquityPoint] = Field(default_factory=list)


class TradingEnvironmentSummary(BaseModel):
    id: str
    label: str
    short_label: str
    initial_capital: float
    total_value: float
    cash: float
    total_pnl: float
    total_pnl_pct: float
    num_open_positions: int
    num_closed_trades: int
    win_rate: float
    bot_running: bool
    cycles: int
    daily_trades: int
    min_grade: str
    timeframe: str
    lots_per_fno_trade: int
    mis_leverage: int
