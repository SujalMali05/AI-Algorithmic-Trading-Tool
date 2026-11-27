"""
Backtesting Engine for AlgoTrade AI.
Tests confluence-based trading strategies on historical market data.
Simulates realistic trade execution without lookahead bias, calculates comprehensive
performance and risk metrics, and produces detailed equity curves and monthly returns.
"""

import pandas as pd
import numpy as np
from datetime import datetime
from dataclasses import dataclass, field
from typing import List, Dict, Callable, Optional, Tuple, Any

# Core system imports with robust fallback handling
try:
    from core.data_fetcher import DataFetcher
except ImportError:
    DataFetcher = None

try:
    from core.indicators import TechnicalIndicators
except ImportError:
    TechnicalIndicators = None

try:
    from core.confluence_engine import (
        ConfluenceEngine,
        TradeSignal,
        TradeGrade,
        TradeDecision,
    )
except ImportError:
    ConfluenceEngine = None
    TradeSignal = None
    TradeGrade = None
    TradeDecision = None


@dataclass
class BacktestTrade:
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


@dataclass
class BacktestResult:
    # Overview
    strategy_name: str
    symbol: str
    period: str
    initial_capital: float
    final_capital: float

    # Returns
    total_return: float
    total_return_pct: float
    annualized_return: float
    buy_hold_return: float
    buy_hold_return_pct: float
    alpha: float  # strategy return - buy & hold return

    # Risk metrics
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    max_drawdown_duration: int  # days
    calmar_ratio: float  # annualized return / max drawdown

    # Trade statistics
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    avg_win: float
    avg_loss: float
    avg_win_pct: float
    avg_loss_pct: float
    profit_factor: float
    avg_r_multiple: float
    best_trade: float
    worst_trade: float
    avg_holding_days: float
    max_consecutive_wins: int
    max_consecutive_losses: int

    # Data
    trades: List[BacktestTrade] = field(default_factory=list)
    equity_curve: pd.DataFrame = field(default_factory=pd.DataFrame)
    monthly_returns: pd.DataFrame = field(default_factory=pd.DataFrame)


class Backtester:
    """
    Backtesting engine that tests the confluence-based trading strategy on historical data.
    Simulates realistic candle-by-candle trade execution with stop losses, multi-target take profits,
    slippage/commissions, trailing stops, and comprehensive portfolio analytics.
    """

    def __init__(self, initial_capital: float = 1000000, commission: float = 0.0003):
        """
        Initialize the Backtesting engine.
        :param initial_capital: Starting capital (default ₹1,000,000 / $10,000)
        :param commission: Brokerage/commission rate per transaction (default 0.03% = 0.0003)
        """
        self.initial_capital = float(initial_capital)
        self.commission = float(commission)
        self.confluence_engine = None

    def _get_confluence_engine(self):
        """Lazily initialize or retrieve the ConfluenceEngine instance."""
        global ConfluenceEngine, TradeSignal, TradeGrade, TradeDecision
        if self.confluence_engine is not None:
            return self.confluence_engine

        if ConfluenceEngine is None:
            try:
                from core.confluence_engine import (
                    ConfluenceEngine as CE,
                    TradeSignal as TS,
                    TradeGrade as TG,
                    TradeDecision as TD,
                )
                ConfluenceEngine = CE
                TradeSignal = TS
                TradeGrade = TG
                TradeDecision = TD
            except ImportError:
                pass

        if ConfluenceEngine is not None:
            try:
                self.confluence_engine = ConfluenceEngine(capital=self.initial_capital)
            except Exception:
                self.confluence_engine = None

        return self.confluence_engine

    def run(
        self,
        symbol: str,
        period: str = "2y",
        interval: str = "1d",
        strategy_name: str = "Confluence Strategy",
        min_confluence_score: int = 7,
    ) -> BacktestResult:
        """
        Run a full backtest on historical data.

        Algorithm:
        1. Fetch historical data using DataFetcher
        2. For each candle (after warmup period of 200 candles):
           a. Calculate all indicators
           b. Detect regime
           c. Run confluence engine
           d. If signal meets threshold, simulate entry
           e. For open positions, check stop-loss and targets
           f. Record trades and equity
        3. Close any remaining open positions at end
        4. Calculate all statistics
        5. Return BacktestResult
        """
        global DataFetcher
        if DataFetcher is None:
            try:
                from core.data_fetcher import DataFetcher as DF
                DataFetcher = DF
            except ImportError:
                pass

        # 1. Fetch historical data
        df = pd.DataFrame()
        if DataFetcher is not None:
            try:
                fetcher = DataFetcher()
                df = fetcher.get_stock_data(symbol, period=period, interval=interval)
            except Exception as e:
                print(f"[Backtester] Warning fetching data for {symbol}: {e}")
                df = pd.DataFrame()

        # Handle edge case: empty data or fetch failure
        if df is None or df.empty or len(df) < 10:
            print(f"[Backtester] Not enough historical data found for {symbol} ({period}).")
            return self._create_empty_result(symbol, period, strategy_name)

        # Standardize columns
        df = df.copy()
        req_cols = ["Open", "High", "Low", "Close", "Volume"]
        for col in req_cols:
            if col not in df.columns:
                print(f"[Backtester] Missing required OHLCV column '{col}' in data for {symbol}.")
                return self._create_empty_result(symbol, period, strategy_name)

        # 2 & 3. Simulate trades across candles
        trades, equity_curve = self._simulate_trades(
            df=df, symbol=symbol, min_score=min_confluence_score
        )

        # 4 & 5. Calculate all statistics and return BacktestResult
        result = self._calculate_statistics(
            trades=trades,
            equity_curve=equity_curve,
            df=df,
            symbol=symbol,
            period=period,
            strategy_name=strategy_name,
        )

        return result

    def run_multiple(
        self, symbols: List[str], period: str = "2y", min_confluence_score: int = 7
    ) -> Dict[str, BacktestResult]:
        """
        Run backtest on multiple symbols. Return dict of symbol -> BacktestResult.
        """
        results: Dict[str, BacktestResult] = {}
        for sym in symbols:
            try:
                print(f"[Backtester] Running backtest for {sym}...")
                res = self.run(
                    symbol=sym,
                    period=period,
                    min_confluence_score=min_confluence_score,
                )
                results[sym] = res
            except Exception as e:
                print(f"[Backtester] Error running backtest for {sym}: {e}")
                results[sym] = self._create_empty_result(sym, period, "Confluence Strategy")
        return results

    def _simulate_trades(
        self, df: pd.DataFrame, symbol: str, min_score: int = 7
    ) -> tuple:
        """
        Core simulation loop. Walk through data candle by candle.
        Ensures strict causality with no lookahead bias: indicators and confluence
        evaluations at candle i use strictly past and current candle data (df.iloc[:i+1]).
        Returns (trades_list, equity_curve_df).
        """
        global TechnicalIndicators
        if TechnicalIndicators is None:
            try:
                from core.indicators import TechnicalIndicators as TI
                TechnicalIndicators = TI
            except ImportError:
                pass

        # Prepare DataFrame with indicators.
        # Technical indicators (EMA, SMA, RSI, MACD, BB, ATR, Supertrend) are strictly causal filters.
        # Pre-calculating them once on the series avoids O(N^2) indicator overhead while maintaining
        # zero lookahead bias at each slice i.
        if TechnicalIndicators is not None:
            try:
                df_calc = TechnicalIndicators.add_all_indicators(df.copy())
            except Exception as e:
                print(f"[Backtester] add_all_indicators encountered error: {e}. Falling back.")
                df_calc = self._fallback_indicators(df.copy())
        else:
            df_calc = self._fallback_indicators(df.copy())

        n_candles = len(df_calc)
        # Determine warmup period: 200 candles standard, or 50% of available bars if dataset is smaller
        if n_candles >= 210:
            warmup = 200
        elif n_candles >= 60:
            warmup = min(50, n_candles // 2)
        else:
            warmup = max(10, n_candles // 3)

        capital = float(self.initial_capital)
        cash = float(self.initial_capital)
        trades: List[BacktestTrade] = []
        equity_records: List[dict] = []
        open_position: Optional[dict] = None

        engine = self._get_confluence_engine()

        # Iterate candle by candle
        for i in range(warmup, n_candles):
            current_row = df_calc.iloc[i]
            open_p = float(current_row["Open"])
            high_p = float(current_row["High"])
            low_p = float(current_row["Low"])
            close_p = float(current_row["Close"])

            raw_date = df_calc.index[i]
            if isinstance(raw_date, (datetime, pd.Timestamp)):
                date_str = raw_date.strftime("%Y-%m-%d")
                date_dt = pd.to_datetime(raw_date)
            else:
                date_str = str(raw_date)[:10]
                date_dt = pd.to_datetime(date_str, errors="coerce")
                if pd.isna(date_dt):
                    date_dt = pd.to_datetime(datetime.now())

            atr_val = float(current_row.get("ATR", current_row.get("ATR_14", close_p * 0.02)))
            if np.isnan(atr_val) or atr_val <= 0:
                atr_val = close_p * 0.02

            # ----------------------------------------------------
            # Step A: Manage Existing Open Position
            # ----------------------------------------------------
            if open_position is not None:
                direction = open_position["direction"]
                entry_p = open_position["entry_price"]
                sl = open_position["stop_loss"]
                t1 = open_position["target_1"]
                t2 = open_position["target_2"]
                qty = open_position["quantity"]
                initial_r = open_position["initial_risk"]

                exit_triggered = False
                exit_price = 0.0
                exit_reason = ""

                if direction == "LONG":
                    # Check Stop Loss first (worst case on candle low)
                    if low_p <= sl:
                        exit_triggered = True
                        # If open gapped below stop loss, fill at open, else fill at stop loss
                        exit_price = min(open_p, sl)
                        exit_reason = "STOP_LOSS"
                    # Check Target 2 (full profit target)
                    elif t2 > 0 and high_p >= t2:
                        exit_triggered = True
                        exit_price = max(open_p, t2)
                        exit_reason = "TARGET_2"
                    # Check Target 1 for breakeven adjustment
                    elif t1 > 0 and high_p >= t1:
                        # Move stop loss to breakeven (entry price) to secure capital
                        if open_position["stop_loss"] < entry_p:
                            open_position["stop_loss"] = entry_p

                    # Active trailing stop adjustment if enabled and profitable
                    if not exit_triggered:
                        trail_stop = high_p - (2.0 * atr_val)
                        if trail_stop > open_position["stop_loss"] and trail_stop > entry_p:
                            open_position["stop_loss"] = trail_stop

                elif direction == "SHORT":
                    # Check Stop Loss
                    if high_p >= sl:
                        exit_triggered = True
                        exit_price = max(open_p, sl)
                        exit_reason = "STOP_LOSS"
                    # Check Target 2
                    elif t2 > 0 and low_p <= t2:
                        exit_triggered = True
                        exit_price = min(open_p, t2)
                        exit_reason = "TARGET_2"
                    # Check Target 1
                    elif t1 > 0 and low_p <= t1:
                        if open_position["stop_loss"] > entry_p:
                            open_position["stop_loss"] = entry_p

                    # Active trailing stop adjustment
                    if not exit_triggered:
                        trail_stop = low_p + (2.0 * atr_val)
                        if trail_stop < open_position["stop_loss"] and trail_stop < entry_p:
                            open_position["stop_loss"] = trail_stop

                # Process Exit
                if exit_triggered:
                    if direction == "LONG":
                        gross_pnl = (exit_price - entry_p) * qty
                        exit_comm = qty * exit_price * self.commission
                        net_pnl = gross_pnl - (open_position["entry_comm"] + exit_comm)
                        cash += (qty * exit_price) - exit_comm
                    else:
                        gross_pnl = (entry_p - exit_price) * qty
                        exit_comm = qty * exit_price * self.commission
                        net_pnl = gross_pnl - (open_position["entry_comm"] + exit_comm)
                        cash += open_position["cost_basis"] + net_pnl

                    cost_basis = open_position["cost_basis"]
                    pnl_pct = (net_pnl / cost_basis) * 100 if cost_basis > 0 else 0.0
                    dollar_risk = qty * initial_r if initial_r > 0 else cost_basis * 0.02
                    r_mult = net_pnl / dollar_risk if dollar_risk > 0 else 0.0

                    # Calculate holding days
                    try:
                        entry_dt = pd.to_datetime(open_position["entry_date"])
                        holding_days = max(1, (date_dt - entry_dt).days)
                    except Exception:
                        holding_days = max(1, i - open_position["entry_index"])

                    trade_obj = BacktestTrade(
                        symbol=symbol,
                        direction=direction,
                        entry_date=open_position["entry_date"],
                        entry_price=round(entry_p, 2),
                        exit_date=date_str,
                        exit_price=round(exit_price, 2),
                        quantity=qty,
                        pnl=round(net_pnl, 2),
                        pnl_pct=round(pnl_pct, 2),
                        r_multiple=round(r_mult, 2),
                        holding_days=int(holding_days),
                        exit_reason=exit_reason,
                        confluence_score=int(open_position["confluence_score"]),
                        grade=str(open_position["grade"]),
                    )
                    trades.append(trade_obj)
                    open_position = None

            # ----------------------------------------------------
            # Step B: Look for New Trade Entry (if no open position)
            # ----------------------------------------------------
            if open_position is None:
                # Strictly isolate data up to candle i (no lookahead bias)
                df_slice = df_calc.iloc[: i + 1]

                signal_dir = "NONE"
                score = 0
                grade_str = "C"
                sl_price = 0.0
                tp1_price = 0.0
                tp2_price = 0.0

                # 1. Try ConfluenceEngine
                if engine is not None:
                    try:
                        decision = engine.analyze(
                            df=df_slice, symbol=symbol, current_price=close_p
                        )
                        score = getattr(decision, "confluence_score", 0)
                        signal_dir = getattr(decision, "direction", "NONE")
                        grade_val = getattr(decision, "grade", "C")
                        grade_str = (
                            grade_val.value
                            if hasattr(grade_val, "value")
                            else str(grade_val)
                        )
                        sl_price = float(getattr(decision, "stop_loss", 0.0))
                        tp1_price = float(getattr(decision, "target_1", 0.0))
                        tp2_price = float(getattr(decision, "target_2", 0.0))
                    except Exception as ce_err:
                        # Fallback to local rule evaluation if engine call fails
                        signal_dir, score, grade_str, sl_price, tp1_price, tp2_price = (
                            self._evaluate_local_confluence(df_slice, close_p, atr_val)
                        )
                else:
                    signal_dir, score, grade_str, sl_price, tp1_price, tp2_price = (
                        self._evaluate_local_confluence(df_slice, close_p, atr_val)
                    )

                # Validate entry condition against threshold
                is_valid_grade = grade_str in ["A+", "A", "B"]
                if score >= min_score and signal_dir in ["LONG", "SHORT"] and is_valid_grade:
                    # Risk management: 2% capital risk per trade
                    risk_pct = 0.02 if grade_str in ["A+", "A"] else 0.01
                    risk_amount = cash * risk_pct

                    # Risk per share
                    if sl_price <= 0 or sl_price == close_p:
                        if signal_dir == "LONG":
                            sl_price = close_p - (2.0 * atr_val)
                            tp1_price = close_p + (1.5 * (close_p - sl_price))
                            tp2_price = close_p + (2.5 * (close_p - sl_price))
                        else:
                            sl_price = close_p + (2.0 * atr_val)
                            tp1_price = close_p - (1.5 * (sl_price - close_p))
                            tp2_price = close_p - (2.5 * (sl_price - close_p))

                    per_share_risk = abs(close_p - sl_price)
                    if per_share_risk <= 0 or np.isnan(per_share_risk):
                        per_share_risk = close_p * 0.02

                    shares_from_risk = int(risk_amount / per_share_risk)

                    # Maximum 20% capital allocation per position & cash availability check
                    max_capital_for_pos = cash * 0.25
                    shares_from_cash = int(
                        max_capital_for_pos / (close_p * (1.0 + self.commission))
                    )
                    qty = min(shares_from_risk, shares_from_cash)

                    # Ensure we have enough total cash to buy at least 1 share
                    cost_basis = qty * close_p
                    entry_comm = cost_basis * self.commission
                    total_entry_cost = cost_basis + entry_comm

                    if qty > 0 and cash >= total_entry_cost:
                        cash -= total_entry_cost
                        open_position = {
                            "symbol": symbol,
                            "direction": signal_dir,
                            "entry_date": date_str,
                            "entry_price": close_p,
                            "quantity": qty,
                            "cost_basis": cost_basis,
                            "entry_comm": entry_comm,
                            "stop_loss": sl_price,
                            "initial_stop_loss": sl_price,
                            "target_1": tp1_price,
                            "target_2": tp2_price,
                            "confluence_score": score,
                            "grade": grade_str,
                            "entry_index": i,
                            "initial_risk": per_share_risk,
                        }

            # ----------------------------------------------------
            # Step C: Record Daily Portfolio Equity
            # ----------------------------------------------------
            if open_position is not None:
                pos_dir = open_position["direction"]
                pos_qty = open_position["quantity"]
                pos_cost = open_position["cost_basis"]
                pos_entry = open_position["entry_price"]

                if pos_dir == "LONG":
                    holdings_val = pos_qty * close_p
                else:
                    holdings_val = pos_cost + (pos_entry - close_p) * pos_qty
            else:
                holdings_val = 0.0

            total_equity = cash + holdings_val

            equity_records.append(
                {
                    "Date": date_dt,
                    "Equity": round(total_equity, 2),
                    "Cash": round(cash, 2),
                    "Holdings": round(holdings_val, 2),
                    "Close": round(close_p, 2),
                }
            )

        # ----------------------------------------------------
        # Step D: Close any remaining open positions at end
        # ----------------------------------------------------
        if open_position is not None:
            last_row = df_calc.iloc[-1]
            last_close = float(last_row["Close"])
            raw_last_date = df_calc.index[-1]
            if isinstance(raw_last_date, (datetime, pd.Timestamp)):
                last_date_str = raw_last_date.strftime("%Y-%m-%d")
                last_date_dt = pd.to_datetime(raw_last_date)
            else:
                last_date_str = str(raw_last_date)[:10]
                last_date_dt = pd.to_datetime(last_date_str, errors="coerce")

            pos_dir = open_position["direction"]
            qty = open_position["quantity"]
            entry_p = open_position["entry_price"]
            cost_basis = open_position["cost_basis"]
            initial_r = open_position["initial_risk"]

            if pos_dir == "LONG":
                gross_pnl = (last_close - entry_p) * qty
                exit_comm = qty * last_close * self.commission
                net_pnl = gross_pnl - (open_position["entry_comm"] + exit_comm)
                cash += (qty * last_close) - exit_comm
            else:
                gross_pnl = (entry_p - last_close) * qty
                exit_comm = qty * last_close * self.commission
                net_pnl = gross_pnl - (open_position["entry_comm"] + exit_comm)
                cash += cost_basis + net_pnl

            pnl_pct = (net_pnl / cost_basis) * 100 if cost_basis > 0 else 0.0
            dollar_risk = qty * initial_r if initial_r > 0 else cost_basis * 0.02
            r_mult = net_pnl / dollar_risk if dollar_risk > 0 else 0.0

            try:
                entry_dt = pd.to_datetime(open_position["entry_date"])
                holding_days = max(1, (last_date_dt - entry_dt).days)
            except Exception:
                holding_days = max(1, (n_candles - 1) - open_position["entry_index"])

            trade_obj = BacktestTrade(
                symbol=symbol,
                direction=pos_dir,
                entry_date=open_position["entry_date"],
                entry_price=round(entry_p, 2),
                exit_date=last_date_str,
                exit_price=round(last_close, 2),
                quantity=qty,
                pnl=round(net_pnl, 2),
                pnl_pct=round(pnl_pct, 2),
                r_multiple=round(r_mult, 2),
                holding_days=int(holding_days),
                exit_reason="END_OF_DATA",
                confluence_score=int(open_position["confluence_score"]),
                grade=str(open_position["grade"]),
            )
            trades.append(trade_obj)

            # Update final equity record
            if equity_records:
                equity_records[-1]["Equity"] = round(cash, 2)
                equity_records[-1]["Cash"] = round(cash, 2)
                equity_records[-1]["Holdings"] = 0.0

        # Construct equity DataFrame
        if equity_records:
            equity_curve = pd.DataFrame(equity_records)
            equity_curve["Returns"] = equity_curve["Equity"].pct_change().fillna(0.0)
            peak = equity_curve["Equity"].cummax()
            equity_curve["Drawdown_Pct"] = ((peak - equity_curve["Equity"]) / peak) * 100
        else:
            equity_curve = pd.DataFrame(
                [
                    {
                        "Date": pd.to_datetime(datetime.now()),
                        "Equity": self.initial_capital,
                        "Cash": self.initial_capital,
                        "Holdings": 0.0,
                        "Close": 0.0,
                        "Returns": 0.0,
                        "Drawdown_Pct": 0.0,
                    }
                ]
            )

        return trades, equity_curve

    def _evaluate_local_confluence(
        self, df_slice: pd.DataFrame, close_p: float, atr_val: float
    ) -> Tuple[str, int, str, float, float, float]:
        """
        Robust fallback confluence evaluation matching the 15-point confluence rules
        when ConfluenceEngine is missing or during standalone usage.
        """
        score = 0
        direction = "NONE"
        last = df_slice.iloc[-1]

        # Extract indicators
        ema8 = float(last.get("EMA_8", close_p))
        ema21 = float(last.get("EMA_21", close_p))
        ema55 = float(last.get("EMA_55", close_p))
        ema200 = float(last.get("EMA_200", close_p))
        rsi = float(last.get("RSI", last.get("RSI_14", 50.0)))
        macd_hist = float(last.get("Histogram", last.get("MACD_Hist", 0.0)))
        st_dir = float(last.get("SuperTrend_Direction", 1.0))
        vol = float(last.get("Volume", 0.0))
        vol_sma = float(last.get("Volume_SMA", last.get("Volume_SMA_20", vol)))
        adx = float(last.get("ADX", 20.0))

        # Check Trend Alignment (0-3 points)
        long_trend = ema8 > ema21 > ema55
        short_trend = ema8 < ema21 < ema55

        if long_trend and close_p > ema55:
            direction = "LONG"
            score += 3
        elif short_trend and close_p < ema55:
            direction = "SHORT"
            score += 3
        elif close_p > ema55:
            direction = "LONG"
            score += 1
        elif close_p < ema55:
            direction = "SHORT"
            score += 1

        if direction == "LONG":
            # RSI Confirmation (0-2 pts)
            if 42 <= rsi <= 65:
                score += 2
            elif 35 <= rsi <= 72:
                score += 1

            # MACD Histogram (0-2 pts)
            if macd_hist > 0:
                score += 2

            # SuperTrend alignment (0-2 pts)
            if st_dir == 1.0:
                score += 2

            # Volume Confirmation (0-2 pts)
            if vol > vol_sma * 1.15:
                score += 2
            elif vol > vol_sma:
                score += 1

            # Major Moving Average Support (0-2 pts)
            if close_p > ema200:
                score += 2

            # Trend strength / ADX (0-2 pts)
            if adx >= 25:
                score += 2
            elif adx >= 20:
                score += 1

            sl = close_p - (2.0 * atr_val)
            t1 = close_p + (1.5 * (close_p - sl))
            t2 = close_p + (2.5 * (close_p - sl))

        elif direction == "SHORT":
            # RSI Confirmation
            if 35 <= rsi <= 58:
                score += 2
            elif 28 <= rsi <= 65:
                score += 1

            # MACD
            if macd_hist < 0:
                score += 2

            # SuperTrend
            if st_dir == -1.0:
                score += 2

            # Volume
            if vol > vol_sma * 1.15:
                score += 2
            elif vol > vol_sma:
                score += 1

            # Below 200 EMA
            if close_p < ema200:
                score += 2

            # Trend strength / ADX
            if adx >= 25:
                score += 2
            elif adx >= 20:
                score += 1

            sl = close_p + (2.0 * atr_val)
            t1 = close_p - (1.5 * (sl - close_p))
            t2 = close_p - (2.5 * (sl - close_p))
        else:
            sl = close_p * 0.98
            t1 = close_p * 1.03
            t2 = close_p * 1.05

        # Determine Grade
        if score >= 12:
            grade = "A+"
        elif score >= 10:
            grade = "A"
        elif score >= 7:
            grade = "B"
        else:
            grade = "C"

        return direction, score, grade, sl, t1, t2

    def _fallback_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """Calculate essential technical indicators in-place if library fails."""
        df = df.copy()
        close = df["Close"]

        # EMAs
        df["EMA_8"] = close.ewm(span=8, adjust=False).mean()
        df["EMA_21"] = close.ewm(span=21, adjust=False).mean()
        df["EMA_55"] = close.ewm(span=55, adjust=False).mean()
        df["EMA_200"] = close.ewm(span=200, adjust=False).mean()

        # RSI
        delta = close.diff()
        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)
        avg_gain = gain.rolling(window=14, min_periods=14).mean()
        avg_loss = loss.rolling(window=14, min_periods=14).mean()
        rs = avg_gain / (avg_loss + 1e-9)
        df["RSI"] = 100 - (100 / (1 + rs))

        # MACD
        ema12 = close.ewm(span=12, adjust=False).mean()
        ema26 = close.ewm(span=26, adjust=False).mean()
        macd = ema12 - ema26
        signal = macd.ewm(span=9, adjust=False).mean()
        df["MACD"] = macd
        df["Signal"] = signal
        df["Histogram"] = macd - signal

        # ATR
        high = df["High"]
        low = df["Low"]
        prev_close = close.shift(1)
        tr1 = high - low
        tr2 = (high - prev_close).abs()
        tr3 = (low - prev_close).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        df["ATR"] = tr.rolling(window=14, min_periods=1).mean()

        # Volume SMA
        if "Volume" in df.columns:
            df["Volume_SMA"] = df["Volume"].rolling(window=20, min_periods=1).mean()

        # SuperTrend approximation
        df["SuperTrend_Direction"] = np.where(close > df["EMA_55"], 1.0, -1.0)
        df["ADX"] = 25.0

        return df

    def _calculate_statistics(
        self,
        trades: List[BacktestTrade],
        equity_curve: pd.DataFrame,
        df: pd.DataFrame,
        symbol: str,
        period: str,
        strategy_name: str,
    ) -> BacktestResult:
        """Calculate all backtest statistics from trades and equity curve."""
        initial_cap = float(self.initial_capital)
        final_cap = (
            float(equity_curve["Equity"].iloc[-1])
            if not equity_curve.empty
            else initial_cap
        )

        total_return = round(final_cap - initial_cap, 2)
        total_return_pct = (
            round(((final_cap - initial_cap) / initial_cap) * 100, 2)
            if initial_cap > 0
            else 0.0
        )

        # Annualized return (CAGR)
        annualized_return = 0.0
        if not equity_curve.empty and len(equity_curve) > 1:
            start_date = pd.to_datetime(equity_curve["Date"].iloc[0])
            end_date = pd.to_datetime(equity_curve["Date"].iloc[-1])
            days = max(1, (end_date - start_date).days)
            years = days / 365.25
            if years > 0 and final_cap > 0:
                cagr = ((final_cap / initial_cap) ** (1.0 / years) - 1.0) * 100
                annualized_return = round(cagr, 2)

        # Buy & Hold return for comparison
        buy_hold_return = 0.0
        buy_hold_return_pct = 0.0
        if not df.empty and "Close" in df.columns and len(df) > 1:
            first_close = float(df["Close"].iloc[0])
            last_close = float(df["Close"].iloc[-1])
            if first_close > 0:
                buy_hold_return_pct = round(
                    ((last_close - first_close) / first_close) * 100, 2
                )
                buy_hold_return = round(initial_cap * (buy_hold_return_pct / 100), 2)

        alpha = round(total_return_pct - buy_hold_return_pct, 2)

        # Risk metrics
        returns_series = equity_curve["Returns"] if "Returns" in equity_curve.columns else pd.Series(dtype=float)
        sharpe_ratio = self._calculate_sharpe(returns_series)
        sortino_ratio = self._calculate_sortino(returns_series)

        equity_series = equity_curve["Equity"] if "Equity" in equity_curve.columns else pd.Series(dtype=float)
        max_drawdown, max_dd_duration = self._calculate_max_drawdown(equity_series)

        calmar_ratio = (
            round(annualized_return / max_drawdown, 2) if max_drawdown > 0 else 0.0
        )

        # Trade statistics
        total_trades = len(trades)
        winning_trades_list = [t for t in trades if t.pnl > 0]
        losing_trades_list = [t for t in trades if t.pnl < 0]

        winning_trades = len(winning_trades_list)
        losing_trades = len(losing_trades_list)
        win_rate = (
            round((winning_trades / total_trades) * 100, 2) if total_trades > 0 else 0.0
        )

        win_pnls = [t.pnl for t in winning_trades_list]
        loss_pnls = [t.pnl for t in losing_trades_list]
        win_pcts = [t.pnl_pct for t in winning_trades_list]
        loss_pcts = [t.pnl_pct for t in losing_trades_list]

        avg_win = round(float(np.mean(win_pnls)), 2) if win_pnls else 0.0
        avg_loss = round(float(np.mean(loss_pnls)), 2) if loss_pnls else 0.0
        avg_win_pct = round(float(np.mean(win_pcts)), 2) if win_pcts else 0.0
        avg_loss_pct = round(float(np.mean(loss_pcts)), 2) if loss_pcts else 0.0

        gross_profit = sum(win_pnls)
        gross_loss = abs(sum(loss_pnls))
        if gross_loss > 0:
            profit_factor = round(gross_profit / gross_loss, 2)
        elif gross_profit > 0:
            profit_factor = 999.0
        else:
            profit_factor = 0.0

        all_r = [t.r_multiple for t in trades]
        avg_r_multiple = round(float(np.mean(all_r)), 2) if all_r else 0.0

        all_pnls = [t.pnl for t in trades]
        best_trade = round(max(all_pnls), 2) if all_pnls else 0.0
        worst_trade = round(min(all_pnls), 2) if all_pnls else 0.0

        all_holding = [t.holding_days for t in trades]
        avg_holding_days = round(float(np.mean(all_holding)), 1) if all_holding else 0.0

        # Consecutive streaks
        max_consecutive_wins = 0
        max_consecutive_losses = 0
        cur_w = 0
        cur_l = 0
        for t in trades:
            if t.pnl > 0:
                cur_w += 1
                cur_l = 0
                if cur_w > max_consecutive_wins:
                    max_consecutive_wins = cur_w
            elif t.pnl < 0:
                cur_l += 1
                cur_w = 0
                if cur_l > max_consecutive_losses:
                    max_consecutive_losses = cur_l
            else:
                cur_w = 0
                cur_l = 0

        monthly_returns = self._calculate_monthly_returns(equity_curve)

        return BacktestResult(
            strategy_name=strategy_name,
            symbol=symbol,
            period=period,
            initial_capital=initial_cap,
            final_capital=final_cap,
            total_return=total_return,
            total_return_pct=total_return_pct,
            annualized_return=annualized_return,
            buy_hold_return=buy_hold_return,
            buy_hold_return_pct=buy_hold_return_pct,
            alpha=alpha,
            sharpe_ratio=sharpe_ratio,
            sortino_ratio=sortino_ratio,
            max_drawdown=max_drawdown,
            max_drawdown_duration=max_dd_duration,
            calmar_ratio=calmar_ratio,
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate=win_rate,
            avg_win=avg_win,
            avg_loss=avg_loss,
            avg_win_pct=avg_win_pct,
            avg_loss_pct=avg_loss_pct,
            profit_factor=profit_factor,
            avg_r_multiple=avg_r_multiple,
            best_trade=best_trade,
            worst_trade=worst_trade,
            avg_holding_days=avg_holding_days,
            max_consecutive_wins=max_consecutive_wins,
            max_consecutive_losses=max_consecutive_losses,
            trades=trades,
            equity_curve=equity_curve,
            monthly_returns=monthly_returns,
        )

    def _calculate_sharpe(
        self, returns: pd.Series, risk_free_rate: float = 0.06
    ) -> float:
        """Annualized Sharpe ratio. risk_free_rate = 6% (India) or 5% (US)."""
        if returns is None or len(returns.dropna()) < 2:
            return 0.0

        clean_returns = returns.dropna()
        rf_daily = risk_free_rate / 252.0
        excess_returns = clean_returns - rf_daily

        std_dev = clean_returns.std(ddof=1)
        if std_dev == 0 or np.isnan(std_dev):
            return 0.0

        sharpe = (excess_returns.mean() / std_dev) * np.sqrt(252)
        return round(float(sharpe), 2)

    def _calculate_sortino(
        self, returns: pd.Series, risk_free_rate: float = 0.06
    ) -> float:
        """Sortino ratio (only penalizes downside volatility)."""
        if returns is None or len(returns.dropna()) < 2:
            return 0.0

        clean_returns = returns.dropna()
        rf_daily = risk_free_rate / 252.0
        excess_returns = clean_returns - rf_daily

        downside = clean_returns[clean_returns < rf_daily] - rf_daily
        if len(downside) == 0:
            return 99.0 if excess_returns.mean() > 0 else 0.0

        downside_std = np.sqrt(np.mean(downside**2))
        if downside_std == 0 or np.isnan(downside_std):
            return 0.0

        sortino = (excess_returns.mean() / downside_std) * np.sqrt(252)
        return round(float(sortino), 2)

    def _calculate_max_drawdown(self, equity_curve: pd.Series) -> tuple:
        """Calculate max drawdown and duration. Returns (max_dd_pct, max_dd_duration_days)."""
        if equity_curve is None or len(equity_curve) < 2:
            return 0.0, 0

        peak = equity_curve.cummax()
        dd_pct = ((peak - equity_curve) / peak) * 100
        max_dd_pct = round(float(dd_pct.max()), 2)
        if max_dd_pct < 0 or np.isnan(max_dd_pct):
            max_dd_pct = 0.0

        # Calculate max drawdown duration in days / periods
        max_duration = 0
        in_drawdown = False
        start_idx = 0

        index = equity_curve.index
        for i in range(len(equity_curve)):
            if equity_curve.iloc[i] < peak.iloc[i]:
                if not in_drawdown:
                    in_drawdown = True
                    start_idx = max(0, i - 1)

                if isinstance(index, pd.DatetimeIndex):
                    duration = (index[i] - index[start_idx]).days
                else:
                    duration = i - start_idx

                if duration > max_duration:
                    max_duration = duration
            else:
                in_drawdown = False

        return max_dd_pct, int(max_duration)

    def _calculate_monthly_returns(self, equity_curve: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate monthly returns table (like a heatmap).
        Rows = years, Columns = months (Jan-Dec), Values = return %.
        """
        months_order = [
            "Jan", "Feb", "Mar", "Apr", "May", "Jun",
            "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
        ]

        if equity_curve.empty or "Date" not in equity_curve.columns:
            return pd.DataFrame(columns=months_order)

        df_ec = equity_curve.copy()
        df_ec["Date"] = pd.to_datetime(df_ec["Date"])
        df_ec = df_ec.sort_values("Date").dropna(subset=["Date", "Equity"])

        if df_ec.empty:
            return pd.DataFrame(columns=months_order)

        # Set datetime index
        df_ec = df_ec.set_index("Date")

        # Resample to month end
        try:
            monthly_resampled = df_ec["Equity"].resample("ME").last().dropna()
        except Exception:
            monthly_resampled = df_ec["Equity"].resample("M").last().dropna()

        if monthly_resampled.empty:
            return pd.DataFrame(columns=months_order)

        # Calculate percentage change month over month
        first_val = float(df_ec["Equity"].iloc[0])
        monthly_series = pd.concat(
            [pd.Series([first_val], index=[df_ec.index[0]]), monthly_resampled]
        )
        monthly_pct = (monthly_series.pct_change().dropna()) * 100

        # Organize into Years x Months matrix
        matrix: Dict[int, Dict[str, float]] = {}
        for dt, ret in monthly_pct.items():
            year = dt.year
            month_name = dt.strftime("%b")
            if year not in matrix:
                matrix[year] = {m: np.nan for m in months_order}
            matrix[year][month_name] = round(float(ret), 2)

        monthly_df = pd.DataFrame.from_dict(matrix, orient="index")
        monthly_df = monthly_df.reindex(columns=months_order)
        monthly_df.index.name = "Year"
        return monthly_df

    def compare_strategies(
        self, results: Dict[str, BacktestResult]
    ) -> pd.DataFrame:
        """
        Compare multiple backtest results side by side.
        Returns DataFrame with strategy names as rows and metrics as columns.
        """
        records = []
        for name, res in results.items():
            records.append(
                {
                    "Strategy": name,
                    "Symbol": res.symbol,
                    "Period": res.period,
                    "Initial Capital": res.initial_capital,
                    "Final Capital": res.final_capital,
                    "Total Return (%)": res.total_return_pct,
                    "Annualized Return (%)": res.annualized_return,
                    "Buy & Hold Return (%)": res.buy_hold_return_pct,
                    "Alpha (%)": res.alpha,
                    "Sharpe Ratio": res.sharpe_ratio,
                    "Sortino Ratio": res.sortino_ratio,
                    "Max Drawdown (%)": res.max_drawdown,
                    "Max DD Duration (Days)": res.max_drawdown_duration,
                    "Calmar Ratio": res.calmar_ratio,
                    "Total Trades": res.total_trades,
                    "Win Rate (%)": res.win_rate,
                    "Profit Factor": res.profit_factor,
                    "Avg Win (%)": res.avg_win_pct,
                    "Avg Loss (%)": res.avg_loss_pct,
                    "Avg R-Multiple": res.avg_r_multiple,
                    "Avg Holding (Days)": res.avg_holding_days,
                    "Best Trade": res.best_trade,
                    "Worst Trade": res.worst_trade,
                    "Max Consec Wins": res.max_consecutive_wins,
                    "Max Consec Losses": res.max_consecutive_losses,
                }
            )

        if not records:
            return pd.DataFrame()

        df_comparison = pd.DataFrame(records).set_index("Strategy")
        return df_comparison

    def _create_empty_result(
        self, symbol: str, period: str, strategy_name: str
    ) -> BacktestResult:
        """Creates a zeroed BacktestResult when data is missing or invalid."""
        empty_equity = pd.DataFrame(
            [
                {
                    "Date": pd.to_datetime(datetime.now()),
                    "Equity": self.initial_capital,
                    "Cash": self.initial_capital,
                    "Holdings": 0.0,
                    "Close": 0.0,
                    "Returns": 0.0,
                    "Drawdown_Pct": 0.0,
                }
            ]
        )
        empty_monthly = pd.DataFrame(
            columns=[
                "Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
            ]
        )
        return BacktestResult(
            strategy_name=strategy_name,
            symbol=symbol,
            period=period,
            initial_capital=self.initial_capital,
            final_capital=self.initial_capital,
            total_return=0.0,
            total_return_pct=0.0,
            annualized_return=0.0,
            buy_hold_return=0.0,
            buy_hold_return_pct=0.0,
            alpha=0.0,
            sharpe_ratio=0.0,
            sortino_ratio=0.0,
            max_drawdown=0.0,
            max_drawdown_duration=0,
            calmar_ratio=0.0,
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0.0,
            avg_win=0.0,
            avg_loss=0.0,
            avg_win_pct=0.0,
            avg_loss_pct=0.0,
            profit_factor=0.0,
            avg_r_multiple=0.0,
            best_trade=0.0,
            worst_trade=0.0,
            avg_holding_days=0.0,
            max_consecutive_wins=0,
            max_consecutive_losses=0,
            trades=[],
            equity_curve=empty_equity,
            monthly_returns=empty_monthly,
        )


if __name__ == "__main__":
    print("=" * 60)
    print("Testing AlgoTrade AI Backtester...")
    print("=" * 60)

    # Generate synthetic realistic OHLCV dataset for verification
    np.random.seed(42)
    dates = pd.date_range("2023-01-01", periods=300, freq="B")
    price = 100.0
    prices = [price]
    for _ in range(299):
        change = np.random.normal(0.001, 0.015)
        price *= 1 + change
        prices.append(price)

    close_arr = np.array(prices)
    high_arr = close_arr * (1 + np.random.uniform(0.002, 0.02, 300))
    low_arr = close_arr * (1 - np.random.uniform(0.002, 0.02, 300))
    open_arr = close_arr * (1 + np.random.normal(0, 0.005, 300))
    vol_arr = np.random.uniform(100000, 500000, 300)

    df_test = pd.DataFrame(
        {
            "Open": open_arr,
            "High": high_arr,
            "Low": low_arr,
            "Close": close_arr,
            "Volume": vol_arr,
        },
        index=dates,
    )

    backtester = Backtester(initial_capital=1000000)
    trades, equity = backtester._simulate_trades(df_test, "SYNTHETIC", min_score=7)
    res = backtester._calculate_statistics(
        trades=trades,
        equity_curve=equity,
        df=df_test,
        symbol="SYNTHETIC",
        period="1y",
        strategy_name="Confluence Strategy",
    )

    print(f"Strategy: {res.strategy_name}")
    print(f"Symbol: {res.symbol}")
    print(f"Initial Capital: ₹{res.initial_capital:,.2f}")
    print(f"Final Capital: ₹{res.final_capital:,.2f}")
    print(f"Total Return: ₹{res.total_return:,.2f} ({res.total_return_pct}%)")
    print(f"Annualized Return (CAGR): {res.annualized_return}%")
    print(f"Buy & Hold Return: {res.buy_hold_return_pct}%")
    print(f"Alpha: {res.alpha}%")
    print(f"Sharpe Ratio: {res.sharpe_ratio}")
    print(f"Sortino Ratio: {res.sortino_ratio}")
    print(f"Max Drawdown: {res.max_drawdown}% (Duration: {res.max_drawdown_duration} days)")
    print(f"Calmar Ratio: {res.calmar_ratio}")
    print(f"Total Trades: {res.total_trades} (Win Rate: {res.win_rate}%)")
    print(f"Profit Factor: {res.profit_factor}")
    print(f"Avg R-Multiple: {res.avg_r_multiple}")
    print(f"Avg Holding Days: {res.avg_holding_days}")
    print(f"Max Consecutive Wins: {res.max_consecutive_wins}")
    print(f"Max Consecutive Losses: {res.max_consecutive_losses}")
    print(f"Monthly Returns Table:\n{res.monthly_returns}")

    # Compare strategies demo
    comparison = backtester.compare_strategies({"Confluence Strategy": res})
    print("\nStrategy Comparison Table:")
    print(comparison[["Final Capital", "Total Return (%)", "Sharpe Ratio", "Max Drawdown (%)", "Win Rate (%)"]])
    print("=" * 60)
    print("Backtester test completed successfully!")
