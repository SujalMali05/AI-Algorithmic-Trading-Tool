"""
AlgoTrade AI — Risk Management Module
Handles position sizing using the Modified Kelly Criterion, stop-loss calculations,
trailing exits, partial profit taking, and portfolio-wide risk guardrails.
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from datetime import datetime, date, timedelta

# Try importing configuration defaults, fallback safely if run standalone
try:
    from config.settings import (
        DEFAULT_CAPITAL,
        MAX_RISK_PER_TRADE,
        MAX_RISK_PER_DAY,
        MAX_RISK_PER_WEEK,
        MAX_DRAWDOWN,
        MAX_POSITION_PCT,
        SL_MULTIPLIER_STRONG_TREND,
        SL_MULTIPLIER_WEAK_TREND,
        SL_MULTIPLIER_RANGING,
        TP1_RATIO,
        TP2_RATIO,
        TP1_SIZE_PCT,
        TP2_SIZE_PCT,
    )
except ImportError:
    DEFAULT_CAPITAL = 1000000
    MAX_RISK_PER_TRADE = 0.02
    MAX_RISK_PER_DAY = 0.05
    MAX_RISK_PER_WEEK = 0.10
    MAX_DRAWDOWN = 0.15
    MAX_POSITION_PCT = 0.05
    SL_MULTIPLIER_STRONG_TREND = 2.5
    SL_MULTIPLIER_WEAK_TREND = 2.0
    SL_MULTIPLIER_RANGING = 1.5
    TP1_RATIO = 1.5
    TP2_RATIO = 2.5
    TP1_SIZE_PCT = 0.33
    TP2_SIZE_PCT = 0.33


@dataclass
class PositionSize:
    shares: int
    total_value: float
    risk_amount: float
    risk_pct: float
    position_pct: float       # % of capital
    stop_loss: float
    target_1: float
    target_2: float
    target_3: float
    risk_reward: float


@dataclass
class RiskMetrics:
    total_capital: float
    used_capital: float
    available_capital: float
    daily_pnl: float
    daily_pnl_pct: float
    weekly_pnl: float
    weekly_pnl_pct: float
    current_drawdown: float
    max_drawdown: float
    peak_capital: float
    open_positions: int
    total_exposure_pct: float
    can_trade: bool
    block_reason: str


class RiskManager:
    """
    Manages all risk aspects of the trading system.
    Uses Modified Kelly Criterion for position sizing.
    Enforces daily/weekly loss limits and drawdown limits.
    """

    def __init__(self, capital: float = 1000000, 
                 max_risk_per_trade: float = 0.02,
                 max_risk_per_day: float = 0.05,
                 max_risk_per_week: float = 0.10,
                 max_drawdown: float = 0.15,
                 max_position_pct: float = 0.05):
        self.initial_capital = float(capital)
        self.current_capital = float(capital)
        self.peak_capital = float(capital)
        self.max_risk_per_trade = float(max_risk_per_trade)
        self.max_risk_per_day = float(max_risk_per_day)
        self.max_risk_per_week = float(max_risk_per_week)
        self.max_drawdown = float(max_drawdown)
        self.max_position_pct = float(max_position_pct)

        # Internal tracking
        self.max_drawdown_recorded = 0.0
        self.daily_pnl = 0.0
        self.weekly_pnl = 0.0
        self.open_positions_list: List[dict] = []
        self.trade_history_list: List[dict] = []
        self._last_date = date.today()
        self._last_week = date.today().isocalendar()[1]

    def _rollover_pnl_if_needed(self):
        """Reset daily and weekly PnL if a new trading day or calendar week began."""
        today = date.today()
        if today != self._last_date:
            self.daily_pnl = 0.0
            self._last_date = today

        current_week = today.isocalendar()[1]
        if current_week != self._last_week:
            self.weekly_pnl = 0.0
            self._last_week = current_week

    def calculate_position_size(self, entry_price: float, stop_loss: float, 
                                 grade: str = "B", regime: str = "STRONG_TREND",
                                 win_rate: float = 0.55, avg_win_loss_ratio: float = 1.5) -> PositionSize:
        """
        Calculate position size using Modified Kelly Criterion.
        
        1. kelly = win_rate - ((1 - win_rate) / avg_win_loss_ratio)
        2. half_kelly = kelly / 2  (conservative)
        3. Adjust by grade: A+ = 1.5x, A = 1.0x, B = 0.5x, C = 0 (no trade)
        4. Adjust by regime: EXTREME_VOL = 0.5x, VOLATILE_CHOP = 0x
        5. Clamp between 0.5% and 5% of capital
        6. Never risk more than max_risk_per_trade of capital
        7. Calculate shares = risk_amount / (entry - stop_loss)
        8. Calculate targets: T1 = 1.5R, T2 = 2.5R, T3 = trailing
        """
        # Validate prices
        if entry_price <= 0 or stop_loss <= 0 or entry_price == stop_loss:
            return PositionSize(
                shares=0,
                total_value=0.0,
                risk_amount=0.0,
                risk_pct=0.0,
                position_pct=0.0,
                stop_loss=float(stop_loss),
                target_1=0.0,
                target_2=0.0,
                target_3=0.0,
                risk_reward=0.0
            )

        is_long = entry_price > stop_loss
        risk_per_share = abs(entry_price - stop_loss)

        # 8. Calculate targets: T1 = 1.5R, T2 = 2.5R, T3 = 3.5R (trailing baseline)
        if is_long:
            target_1 = round(entry_price + 1.5 * risk_per_share, 2)
            target_2 = round(entry_price + 2.5 * risk_per_share, 2)
            target_3 = round(entry_price + 3.5 * risk_per_share, 2)
        else:
            target_1 = round(entry_price - 1.5 * risk_per_share, 2)
            target_2 = round(entry_price - 2.5 * risk_per_share, 2)
            target_3 = round(entry_price - 3.5 * risk_per_share, 2)

        risk_reward = 2.5

        # 1. Kelly formula: kelly = win_rate - ((1 - win_rate) / avg_win_loss_ratio)
        if avg_win_loss_ratio <= 0 or win_rate <= 0:
            kelly = 0.0
        else:
            kelly = win_rate - ((1.0 - win_rate) / avg_win_loss_ratio)

        # If mathematical edge is zero or negative, do not trade
        if kelly <= 0:
            return PositionSize(
                shares=0,
                total_value=0.0,
                risk_amount=0.0,
                risk_pct=0.0,
                position_pct=0.0,
                stop_loss=round(float(stop_loss), 2),
                target_1=target_1,
                target_2=target_2,
                target_3=target_3,
                risk_reward=risk_reward
            )

        # 2. Half Kelly (conservative)
        half_kelly = kelly / 2.0

        # 3. Adjust by grade: A+ = 1.5x, A = 1.0x, B = 0.5x, C = 0 (no trade)
        grade_clean = str(grade).upper().replace(" ", "").replace("_", "")
        grade_multipliers = {
            "A+": 1.5,
            "APLUS": 1.5,
            "A": 1.0,
            "B+": 0.75,
            "BPLUS": 0.75,
            "B": 0.5,
            "C": 0.0,
        }
        grade_mult = grade_multipliers.get(grade_clean, 0.0)

        # If grade is C or below, no trade allowed
        if grade_mult <= 0.0:
            return PositionSize(
                shares=0,
                total_value=0.0,
                risk_amount=0.0,
                risk_pct=0.0,
                position_pct=0.0,
                stop_loss=round(float(stop_loss), 2),
                target_1=target_1,
                target_2=target_2,
                target_3=target_3,
                risk_reward=risk_reward
            )

        # 4. Adjust by regime: EXTREME_VOL = 0.5x, VOLATILE_CHOP = 0x
        regime_clean = str(regime).upper().replace(" ", "_")
        if "VOLATILE_CHOP" in regime_clean or "CHOP" in regime_clean:
            regime_mult = 0.0
        elif "EXTREME_VOL" in regime_clean or "EXTREME_VOLATILITY" in regime_clean:
            regime_mult = 0.5
        elif "WEAK_TREND" in regime_clean:
            regime_mult = 0.8
        else:
            # STRONG_TREND, RANGING, BB_SQUEEZE, BB_EXPANSION, etc.
            regime_mult = 1.0

        if regime_mult <= 0.0:
            return PositionSize(
                shares=0,
                total_value=0.0,
                risk_amount=0.0,
                risk_pct=0.0,
                position_pct=0.0,
                stop_loss=round(float(stop_loss), 2),
                target_1=target_1,
                target_2=target_2,
                target_3=target_3,
                risk_reward=risk_reward
            )

        raw_risk_pct = half_kelly * grade_mult * regime_mult

        # 5. Clamp between 0.5% (0.005) and 5% (0.05) of capital
        clamped_risk_pct = max(0.005, min(0.05, raw_risk_pct))

        # 6. Never risk more than max_risk_per_trade of capital
        effective_risk_pct = min(clamped_risk_pct, self.max_risk_per_trade)
        target_risk_amount = self.current_capital * effective_risk_pct

        # 7. Calculate shares = risk_amount / (entry - stop_loss)
        shares_by_risk = int(target_risk_amount / risk_per_share)

        # Also enforce max position value limit (max_position_pct of capital)
        max_shares_by_position = int((self.current_capital * self.max_position_pct) / entry_price)
        shares = min(shares_by_risk, max_shares_by_position)

        if shares <= 0:
            return PositionSize(
                shares=0,
                total_value=0.0,
                risk_amount=0.0,
                risk_pct=0.0,
                position_pct=0.0,
                stop_loss=round(float(stop_loss), 2),
                target_1=target_1,
                target_2=target_2,
                target_3=target_3,
                risk_reward=risk_reward
            )

        total_value = round(shares * entry_price, 2)
        actual_risk_amount = round(shares * risk_per_share, 2)
        actual_risk_pct = round(actual_risk_amount / self.current_capital, 4) if self.current_capital > 0 else 0.0
        actual_position_pct = round(total_value / self.current_capital, 4) if self.current_capital > 0 else 0.0

        return PositionSize(
            shares=shares,
            total_value=total_value,
            risk_amount=actual_risk_amount,
            risk_pct=actual_risk_pct,
            position_pct=actual_position_pct,
            stop_loss=round(float(stop_loss), 2),
            target_1=target_1,
            target_2=target_2,
            target_3=target_3,
            risk_reward=risk_reward
        )

    def check_can_trade(self, daily_trades: List[dict] = None) -> RiskMetrics:
        """
        Check if we're allowed to take a new trade based on:
        - Daily loss limit not exceeded
        - Weekly loss limit not exceeded
        - Max drawdown not exceeded
        - Total exposure not too high
        Returns RiskMetrics with can_trade flag and block_reason if blocked.
        """
        return self.get_risk_metrics(open_positions=self.open_positions_list, trade_history=daily_trades)

    def update_capital(self, pnl: float):
        """Update capital after a trade closes. Track peak for drawdown calc."""
        self._rollover_pnl_if_needed()
        pnl = float(pnl)
        self.current_capital += pnl
        self.daily_pnl += pnl
        self.weekly_pnl += pnl

        # Track high watermark peak
        if self.current_capital > self.peak_capital:
            self.peak_capital = self.current_capital

        # Track maximum drawdown experienced
        if self.peak_capital > 0:
            current_dd = (self.peak_capital - self.current_capital) / self.peak_capital
            if current_dd > self.max_drawdown_recorded:
                self.max_drawdown_recorded = current_dd

        # Record trade in internal history
        self.trade_history_list.append({
            "pnl": pnl,
            "capital_after": self.current_capital,
            "timestamp": datetime.now(),
            "date": date.today().isoformat()
        })

    def get_risk_metrics(self, open_positions: List[dict] = None, trade_history: List[dict] = None) -> RiskMetrics:
        """Get current risk metrics."""
        self._rollover_pnl_if_needed()

        positions = open_positions if open_positions is not None else self.open_positions_list

        # Calculate used capital and total exposure
        used_capital = 0.0
        for pos in positions:
            if "total_value" in pos:
                used_capital += float(pos["total_value"])
            else:
                shares = float(pos.get("shares", pos.get("qty", pos.get("quantity", 0))))
                price = float(pos.get("current_price", pos.get("entry_price", pos.get("price", 0.0))))
                used_capital += shares * price

        available_capital = max(0.0, self.current_capital - used_capital)
        total_exposure_pct = round(used_capital / self.current_capital, 4) if self.current_capital > 0 else 0.0

        # Determine daily and weekly PnL
        daily_pnl = self.daily_pnl
        weekly_pnl = self.weekly_pnl

        if trade_history is not None:
            today_str = date.today().isoformat()
            seven_days_ago = datetime.now() - timedelta(days=7)
            hist_daily = 0.0
            hist_weekly = 0.0
            has_dates = False

            for t in trade_history:
                trade_pnl = float(t.get("pnl", t.get("realized_pnl", t.get("profit_loss", 0.0))))
                t_date = t.get("date")
                t_time = t.get("timestamp")

                if t_date or t_time:
                    has_dates = True
                    # Check daily match
                    if t_date == today_str:
                        hist_daily += trade_pnl
                    elif isinstance(t_time, (datetime, date)):
                        if (isinstance(t_time, datetime) and t_time.date() == date.today()) or t_time == date.today():
                            hist_daily += trade_pnl
                    elif isinstance(t_time, str) and today_str in t_time:
                        hist_daily += trade_pnl

                    # Check weekly match (within past 7 days)
                    if isinstance(t_time, datetime) and t_time >= seven_days_ago:
                        hist_weekly += trade_pnl
                    elif t_date:
                        try:
                            d = datetime.fromisoformat(t_date)
                            if d >= seven_days_ago:
                                hist_weekly += trade_pnl
                        except Exception:
                            hist_weekly += trade_pnl
                else:
                    # If trades have no dates attached, treat all passed trades as recent daily trades
                    hist_daily += trade_pnl
                    hist_weekly += trade_pnl

            if trade_history:
                daily_pnl = hist_daily
                weekly_pnl = hist_weekly if has_dates else hist_daily

        daily_pnl_pct = round(daily_pnl / self.current_capital, 4) if self.current_capital > 0 else 0.0
        weekly_pnl_pct = round(weekly_pnl / self.current_capital, 4) if self.current_capital > 0 else 0.0

        # Drawdown calculation relative to peak capital
        if self.peak_capital > 0:
            current_drawdown = max(0.0, round((self.peak_capital - self.current_capital) / self.peak_capital, 4))
        else:
            current_drawdown = 0.0

        # Update historical max drawdown
        if current_drawdown > self.max_drawdown_recorded:
            self.max_drawdown_recorded = current_drawdown

        # Enforce risk guardrails and determine if trading is allowed
        can_trade = True
        block_reason = ""

        # 1. Max Drawdown limit breached
        if current_drawdown >= self.max_drawdown:
            can_trade = False
            block_reason = f"Max drawdown limit exceeded: {current_drawdown * 100:.2f}% >= {self.max_drawdown * 100:.1f}% limit"
        # 2. Daily Loss limit breached
        elif daily_pnl < 0 and (abs(daily_pnl) / self.peak_capital) >= self.max_risk_per_day:
            can_trade = False
            block_reason = f"Daily loss limit exceeded: {abs(daily_pnl_pct) * 100:.2f}% loss >= {self.max_risk_per_day * 100:.1f}% limit"
        # 3. Weekly Loss limit breached
        elif weekly_pnl < 0 and (abs(weekly_pnl) / self.peak_capital) >= self.max_risk_per_week:
            can_trade = False
            block_reason = f"Weekly loss limit exceeded: {abs(weekly_pnl_pct) * 100:.2f}% loss >= {self.max_risk_per_week * 100:.1f}% limit"
        # 4. Total Exposure limit breached (e.g. >= 95% capital deployed)
        elif total_exposure_pct >= (1.0 - self.max_position_pct):
            can_trade = False
            block_reason = f"Total portfolio exposure limit reached: {total_exposure_pct * 100:.1f}% capital deployed"
        # 5. Zero or negative available capital
        elif available_capital <= (self.current_capital * 0.001):
            can_trade = False
            block_reason = "Insufficient available capital to open new positions"

        return RiskMetrics(
            total_capital=round(self.current_capital, 2),
            used_capital=round(used_capital, 2),
            available_capital=round(available_capital, 2),
            daily_pnl=round(daily_pnl, 2),
            daily_pnl_pct=daily_pnl_pct,
            weekly_pnl=round(weekly_pnl, 2),
            weekly_pnl_pct=weekly_pnl_pct,
            current_drawdown=current_drawdown,
            max_drawdown=round(self.max_drawdown, 4),
            peak_capital=round(self.peak_capital, 2),
            open_positions=len(positions),
            total_exposure_pct=total_exposure_pct,
            can_trade=can_trade,
            block_reason=block_reason
        )

    def calculate_trailing_stop(self, entry_price: float, current_price: float, 
                                 atr: float, direction: str = "LONG",
                                 regime: str = "STRONG_TREND") -> float:
        """
        Calculate trailing stop using Chandelier Exit method.
        LONG: highest_high - ATR * multiplier
        SHORT: lowest_low + ATR * multiplier
        """
        if atr <= 0:
            return float(entry_price)

        # ATR multiplier per market regime
        regime_clean = str(regime).upper().replace(" ", "_")
        if "STRONG_TREND" in regime_clean:
            multiplier = SL_MULTIPLIER_STRONG_TREND
        elif "WEAK_TREND" in regime_clean:
            multiplier = SL_MULTIPLIER_WEAK_TREND
        elif "RANGING" in regime_clean or "SIDEWAYS" in regime_clean or "BB_SQUEEZE" in regime_clean:
            multiplier = SL_MULTIPLIER_RANGING
        elif "EXTREME_VOL" in regime_clean:
            multiplier = 3.0
        elif "CHOP" in regime_clean:
            multiplier = 1.5
        else:
            multiplier = 2.5

        direction_clean = str(direction).upper().strip()

        if direction_clean == "LONG":
            highest_high = max(float(entry_price), float(current_price))
            trailing_stop = highest_high - (float(atr) * multiplier)
            # Trailing stop for LONG must never be above current market price
            trailing_stop = min(trailing_stop, float(current_price))
            return round(max(0.0, trailing_stop), 2)
        else:
            # SHORT position
            lowest_low = min(float(entry_price), float(current_price))
            trailing_stop = lowest_low + (float(atr) * multiplier)
            # Trailing stop for SHORT must never be below current market price
            trailing_stop = max(trailing_stop, float(current_price))
            return round(max(0.0, trailing_stop), 2)

    def should_scale_out(self, entry_price: float, current_price: float,
                          stop_loss: float, direction: str = "LONG") -> dict:
        """
        Check if we should take partial profits.
        Returns: {'action': 'HOLD'|'SCALE_OUT_T1'|'SCALE_OUT_T2', 'pct': float, 'reason': str}
        """
        entry_price = float(entry_price)
        current_price = float(current_price)
        stop_loss = float(stop_loss)
        direction_clean = str(direction).upper().strip()

        r_unit = abs(entry_price - stop_loss)
        if r_unit <= 0:
            return {
                "action": "HOLD",
                "pct": 0.0,
                "reason": "Invalid stop loss distance (R distance is zero)"
            }

        if direction_clean == "LONG":
            profit = current_price - entry_price
            r_multiple = profit / r_unit

            if r_multiple >= TP2_RATIO:
                return {
                    "action": "SCALE_OUT_T2",
                    "pct": round(TP2_SIZE_PCT, 2),
                    "reason": f"Target 2 reached ({r_multiple:.2f}R >= {TP2_RATIO}R at {current_price:.2f}). Scale out {int(TP2_SIZE_PCT * 100)}% and trail runner."
                }
            elif r_multiple >= TP1_RATIO:
                return {
                    "action": "SCALE_OUT_T1",
                    "pct": round(TP1_SIZE_PCT, 2),
                    "reason": f"Target 1 reached ({r_multiple:.2f}R >= {TP1_RATIO}R at {current_price:.2f}). Scale out {int(TP1_SIZE_PCT * 100)}% and move stop to breakeven."
                }
            else:
                return {
                    "action": "HOLD",
                    "pct": 0.0,
                    "reason": f"Current profit at {r_multiple:.2f}R (< {TP1_RATIO}R Target 1). Hold position."
                }
        else:
            # SHORT position
            profit = entry_price - current_price
            r_multiple = profit / r_unit

            if r_multiple >= TP2_RATIO:
                return {
                    "action": "SCALE_OUT_T2",
                    "pct": round(TP2_SIZE_PCT, 2),
                    "reason": f"Short Target 2 reached ({r_multiple:.2f}R >= {TP2_RATIO}R at {current_price:.2f}). Scale out {int(TP2_SIZE_PCT * 100)}% and trail runner."
                }
            elif r_multiple >= TP1_RATIO:
                return {
                    "action": "SCALE_OUT_T1",
                    "pct": round(TP1_SIZE_PCT, 2),
                    "reason": f"Short Target 1 reached ({r_multiple:.2f}R >= {TP1_RATIO}R at {current_price:.2f}). Scale out {int(TP1_SIZE_PCT * 100)}% and move stop to breakeven."
                }
            else:
                return {
                    "action": "HOLD",
                    "pct": 0.0,
                    "reason": f"Current short profit at {r_multiple:.2f}R (< {TP1_RATIO}R Target 1). Hold position."
                }

    def portfolio_heat(self, open_positions: List[dict]) -> dict:
        """
        Calculate total portfolio heat (total risk across all positions).
        Returns: {'total_heat_pct': float, 'positions': List, 'status': 'OK'|'WARNING'|'DANGER'}
        """
        if not open_positions:
            return {
                "total_heat_pct": 0.0,
                "positions": [],
                "status": "OK"
            }

        positions_detail = []
        total_risk_amount = 0.0

        for pos in open_positions:
            symbol = pos.get("symbol", pos.get("ticker", "UNKNOWN"))
            shares = float(pos.get("shares", pos.get("qty", pos.get("quantity", 0))))
            entry_price = float(pos.get("entry_price", pos.get("entry", 0.0)))
            stop_loss = float(pos.get("stop_loss", pos.get("sl", 0.0)))
            direction = str(pos.get("direction", "LONG")).upper().strip()

            if "risk_amount" in pos:
                risk_amount = float(pos["risk_amount"])
            else:
                if direction == "SHORT":
                    risk_per_share = max(0.0, stop_loss - entry_price) if stop_loss > entry_price else abs(stop_loss - entry_price)
                else:
                    risk_per_share = max(0.0, entry_price - stop_loss) if entry_price > stop_loss else abs(entry_price - stop_loss)
                risk_amount = shares * risk_per_share

            total_risk_amount += risk_amount
            pos_heat_pct = round((risk_amount / self.current_capital) * 100, 2) if self.current_capital > 0 else 0.0

            positions_detail.append({
                "symbol": symbol,
                "shares": int(shares),
                "entry_price": entry_price,
                "stop_loss": stop_loss,
                "direction": direction,
                "risk_amount": round(risk_amount, 2),
                "heat_pct": pos_heat_pct
            })

        total_heat_pct = round((total_risk_amount / self.current_capital) * 100, 2) if self.current_capital > 0 else 0.0

        # Status thresholds:
        # OK: <= 6.0% (healthy diversified risk)
        # WARNING: 6.0% to 10.0% (elevated heat, avoid adding risk)
        # DANGER: > 10.0% (excessive portfolio risk, circuit breaker level)
        if total_heat_pct > 10.0:
            status = "DANGER"
        elif total_heat_pct > 6.0:
            status = "WARNING"
        else:
            status = "OK"

        return {
            "total_heat_pct": total_heat_pct,
            "positions": positions_detail,
            "status": status
        }
