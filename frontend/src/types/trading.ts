export type TradingEnvId = 'main' | '10k' | '20k' | '30k';

export interface TradingEnvironmentSummary {
  id: TradingEnvId;
  label: string;
  short_label: string;
  initial_capital: number;
  total_value: number;
  cash: number;
  total_pnl: number;
  total_pnl_pct: number;
  num_open_positions: number;
  num_closed_trades: number;
  win_rate: number;
  bot_running: boolean;
  cycles: number;
  daily_trades: number;
  min_grade: string;
  timeframe: string;
  lots_per_fno_trade: number;
  mis_leverage: number;
}

export type TradingCategory =
  | 'NIFTY_OPTIONS'
  | 'BANKNIFTY_OPTIONS'
  | 'SENSEX_OPTIONS'
  | 'COMMODITIES'
  | 'NSE_STOCKS';

export interface PortfolioSnapshot {
  timestamp: string;
  total_value: number;
  cash: number;
  invested: number;
  market_value: number;
  unrealized_pnl: number;
  realized_pnl: number;
  total_pnl: number;
  total_pnl_pct: number;
  initial_capital: number;
  num_open_positions: number;
  num_closed_trades: number;
  win_rate: number;
  avg_r_multiple: number;
  max_drawdown: number;
}

export interface ParsedPositionNotes {
  type: 'Equity' | 'F&O' | string;
  segment: 'EQUITY' | 'INDEX_FNO' | 'COMMODITY' | string;
  underlying: string;
  strike?: number | null;
  option_type?: string | null;
  expiry?: string | null;
  flag: string;
  flags: string[];
  trade_mode?: string | null;
  strategy?: string | null;
  source?: string | null;
  leverage?: string | null;
  breadth?: string | null;
  close_reason?: string | null;
}

export interface Position {
  id: number;
  symbol: string;
  side: string;
  quantity: number;
  entry_price: number;
  current_price: number;
  stop_loss: number;
  target_1: number;
  target_2: number;
  target_3: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
  status: string;
  entry_time: string;
  exit_time: string;
  exit_price: number;
  realized_pnl: number;
  grade: string;
  confluence_score: number;
  notes: string;
  is_fno: boolean;
  lot_size?: number | null;
  lots?: number | null;
  position_type: string;
  segment: string;
  expiry?: string | null;
  trade_mode?: string | null;
  flag: string;
  flags: string[];
  strategy?: string | null;
  parsed_notes: ParsedPositionNotes;
  capital_used: number;
  current_value: number;
  risk_at_sl: number;
  r_multiple: number;
  is_simulated?: boolean;
}

export interface Order {
  id: number;
  symbol: string;
  side: string;
  order_type: string;
  quantity: number;
  price: number;
  stop_price: number;
  filled_price: number;
  status: string;
  timestamp: string;
  fill_timestamp: string;
  commission: number;
  notes: string;
  is_fno: boolean;
  lot_size?: number | null;
  lots?: number | null;
  position_type: string;
  order_value: number;
  event_type: string;
  is_simulated?: boolean;
}

export interface TradeSummary {
  symbol: string;
  pnl: number;
  entry_price: number;
  exit_price: number;
  exit_time: string;
}

export interface StreakDetails {
  type: string;
  count: number;
}

export interface PerformanceStats {
  total_pnl: number;
  total_pnl_pct: number;
  realized_pnl: number;
  unrealized_pnl: number;
  total_trades: number;
  wins: number;
  losses: number;
  breakeven: number;
  win_rate: number;
  loss_rate: number;
  gross_profit: number;
  gross_loss: number;
  profit_factor: number;
  avg_win: number;
  avg_loss: number;
  payoff_ratio: number;
  avg_r_multiple: number;
  sharpe_ratio: number;
  max_drawdown: number;
  best_trade?: TradeSummary | null;
  worst_trade?: TradeSummary | null;
  average_holding_period: string;
  current_streak: string;
  streak_details: StreakDetails;
  expectancy: number;
}

export interface EquityCurvePoint {
  timestamp: string;
  total_value: number;
  cash: number;
  invested: number;
  unrealized_pnl: number;
  realized_pnl: number;
  peak: number;
  drawdown: number;
  drawdown_pct: number;
}

export interface AutoTraderConfig {
  mode: string;
  active_categories: TradingCategory[];
  min_grade: 'A+' | 'A' | 'B' | string;
  timeframe: '5m' | '15m' | '1d' | string;
  interval_seconds: number;
  max_open_positions: number;
  max_daily_trades: number;
  lots_per_fno_trade: number;
  demo_24_7: boolean;
  mis_intraday_mode: boolean;
  mis_leverage: number;
  enable_reversal_guardian: boolean;
  fno_exit_profile: 'BOTH' | 'INTRADAY' | 'SWING' | string;
  fno_max_one_per_underlying: boolean;
  enable_index_breadth: boolean;
  fno_intraday_square_off?: boolean;
  max_trade_capital_pct?: number;
}

export type AutoTraderConfigUpdate = Partial<AutoTraderConfig>;

export interface BotStatus {
  running: boolean;
  cycles: number;
  last_scan: string;
  daily_trades: number;
  mode: string;
  min_grade: string;
  demo_24_7: boolean;
  market_session: 'FULL_MARKET' | 'COMMODITY_ONLY' | 'CLOSED' | string;
  config: AutoTraderConfig;
}

export interface BotActionResponse {
  status: string;
  message: string;
  running: boolean;
  bot_status: BotStatus;
}

export interface BotConfigUpdateResponse {
  status: string;
  message: string;
  config: AutoTraderConfig;
  bot_status: BotStatus;
}

export interface BotScanResponse {
  status: string;
  trades_placed: number;
  closed: number;
  bot_status: BotStatus;
}

export interface BotLogEntry {
  time: string;
  level: 'TRADE' | 'SCAN' | 'INFO' | 'WARN' | 'ERROR' | string;
  message: string;
}

export interface ActionResponse {
  status: string;
  message: string;
}

export interface BrokerStatus {
  broker: string;
  has_credentials: boolean;
  logged_in: boolean;
  trading_mode: 'PAPER' | 'LIVE' | string;
  last_login_at?: string | null;
  ws_connected: boolean;
  ws_last_error?: string | null;
  scrip_master_synced: boolean;
  scrip_master_count: number;
  live_ticks_count: number;
}

export interface MarketSession {
  session_mode: 'FULL_MARKET' | 'COMMODITY_ONLY' | 'CLOSED' | string;
  nse_market_open: boolean;
  timestamp_ist: string;
  description: string;
  active_windows: {
    equity_and_index: boolean;
    commodity: boolean;
    mis_square_off: boolean;
    [key: string]: boolean;
  };
}

export interface IndexQuote {
  name: string;
  symbol: string;
  price: number;
  change: number;
  change_pct: number;
  volume: number;
  timestamp: string;
  source?: string | null;
  error?: string | null;
}

export interface MarketIndices {
  NIFTY: IndexQuote;
  BANKNIFTY: IndexQuote;
  SENSEX: IndexQuote;
  VIX: IndexQuote;
}

export interface StockPrice {
  symbol: string;
  price: number;
  change: number;
  change_pct: number;
  volume: number;
  timestamp: string;
  source?: string | null;
}

export interface CandleBar {
  timestamp: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  returns?: number | null;
  log_returns?: number | null;
}

export interface StockCandles {
  symbol: string;
  period: string;
  interval: string;
  count: number;
  candles: CandleBar[];
}

export interface LiveTick {
  ltp?: number;
  price?: number;
  last_traded_price?: number;
  change?: number;
  change_pct?: number;
  volume?: number;
  timestamp?: string;
  [key: string]: unknown;
}

export type TimePeriodFilter =
  | 'All Data'
  | 'Today'
  | 'Yesterday'
  | 'Last 7 Days'
  | 'This Month'
  | 'Custom Range';

export type TradeEventFilter =
  | 'All Events'
  | 'Trade Executed (Entries)'
  | 'Trade Closed (All Exits)'
  | 'Profit Booking (Wins & Partial T1/T2)'
  | 'Stop-Loss / Losses'
  | 'Breakeven & Trailing Locked';

export type SegmentFilter =
  | 'All Segments'
  | 'F&O / Commodity Only'
  | 'Equity / MIS Only';

export interface ToastItem {
  id: string;
  title: string;
  description?: string;
  variant: 'profit' | 'loss' | 'warning' | 'info';
  createdAt: number;
}

export interface ManualOrderPayload {
  symbol: string;
  side: 'BUY' | 'SELL' | 'LONG' | 'SHORT';
  order_type?: 'MARKET' | 'LIMIT';
  quantity: number;
  price?: number;
  stop_loss?: number;
  target_1?: number;
  target_2?: number;
  target_3?: number;
  notes?: string;
}

export interface ClosePositionPayload {
  positionId: number;
  exit_price?: number;
  quantity?: number;
  reason?: string;
}

export interface ClosePositionResponse {
  position_id: number;
  symbol: string;
  quantity: number;
  entry_price: number;
  exit_price: number;
  pnl: number;
  pnl_pct: number;
  commission: number;
  reason: string;
  status: string;
  timestamp: string;
}

export interface OptionStrikeRow {
  strike: number;
  ce_oi: number;
  ce_chg_oi: number;
  ce_volume: number;
  ce_iv: number;
  ce_ltp: number;
  ce_delta: number;
  ce_theta: number;
  pe_oi: number;
  pe_chg_oi: number;
  pe_volume: number;
  pe_iv: number;
  pe_ltp: number;
  pe_delta: number;
  pe_theta: number;
  is_atm: boolean;
}

export interface OptionChainData {
  symbol: string;
  spot_price: number;
  atm_strike: number;
  expiry_date: string;
  days_to_expiry: number;
  india_vix: number;
  total_ce_oi: number;
  total_pe_oi: number;
  pcr_oi: number;
  pcr_chg_oi: number;
  max_pain_strike: number;
  resistance_strikes: number[];
  support_strikes: number[];
  oi_sentiment: string;
  data_source: string;
  timestamp: string;
  strikes: OptionStrikeRow[];
}

export interface ConstituentBreadthItem {
  symbol: string;
  name: string;
  weight_pct: number;
  price: number;
  change_pct: number;
  above_vwap: boolean;
  ema_bullish: boolean;
  rsi: number;
  stock_score: number;
  bias: string;
}

export interface IndexBreadthData {
  index_symbol: string;
  weighted_score: number;
  bullish_weight_pct: number;
  bearish_weight_pct: number;
  advancers: number;
  decliners: number;
  breadth_signal: string;
  timestamp: string;
  constituents: ConstituentBreadthItem[];
}

export interface ConfluenceSignalDetailItem {
  name: string;
  score: number;
  max_score: number;
  status: string;
  description: string;
}

export interface StockAnalysisData {
  symbol: string;
  timestamp: string;
  current_price: number;
  regime: string;
  signal: string;
  grade: string;
  total_score: number;
  max_score: number;
  confidence_pct: number;
  entry_price: number;
  stop_loss: number;
  target_1: number;
  target_2: number;
  target_3: number;
  risk_reward_t1: number;
  risk_reward_t2: number;
  position_size_shares: number;
  summary: string;
  signals: ConfluenceSignalDetailItem[];
  indicators: Record<string, number | null>;
}

export interface BacktestRequestPayload {
  symbol: string;
  period: string;
  interval: string;
  min_confluence_score: number;
  initial_capital: number;
}

export interface BacktestTradeItem {
  symbol: string;
  direction: string;
  entry_date: string;
  entry_price: number;
  exit_date: string;
  exit_price: number;
  quantity: number;
  pnl: number;
  pnl_pct: number;
  r_multiple: number;
  holding_days: number;
  exit_reason: string;
  confluence_score: number;
  grade: string;
}

export interface BacktestEquityPoint {
  date: string;
  equity: number;
  buy_hold_equity: number;
  drawdown_pct: number;
}

export interface BacktestResultData {
  strategy_name: string;
  symbol: string;
  period: string;
  interval: string;
  initial_capital: number;
  final_capital: number;
  total_return: number;
  total_return_pct: number;
  annualized_return: number;
  buy_hold_return: number;
  buy_hold_return_pct: number;
  alpha: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  max_drawdown: number;
  max_drawdown_duration: number;
  calmar_ratio: number;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  win_rate: number;
  avg_win: number;
  avg_loss: number;
  profit_factor: number;
  avg_r_multiple: number;
  best_trade: number;
  worst_trade: number;
  avg_holding_days: number;
  max_consecutive_wins: number;
  max_consecutive_losses: number;
  trades: BacktestTradeItem[];
  equity_curve: BacktestEquityPoint[];
}
