import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import plotly.express as px
import pandas as pd
import numpy as np
import datetime
import yfinance as yf

from ui.styles import CUSTOM_CSS, format_currency, format_pct

# ════════════════════════════════════════════════════════
# CORE ENGINE AVAILABILITY CHECK
# ════════════════════════════════════════════════════════
try:
    from core.backtester import BacktestEngine
    CORE_BACKTESTER_AVAILABLE = True
except (ImportError, ModuleNotFoundError):
    CORE_BACKTESTER_AVAILABLE = False

# ════════════════════════════════════════════════════════
# STREAMLIT PAGE CONFIGURATION
# ════════════════════════════════════════════════════════
st.set_page_config(
    page_title="Backtesting | AlgoTrade AI",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Apply custom dark theme styles
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# ════════════════════════════════════════════════════════
# TECHNICAL INDICATOR COMPUTATION (STANDALONE ENGINE)
# ════════════════════════════════════════════════════════
def calc_ema(series: pd.Series, span: int) -> pd.Series:
    """Calculate Exponential Moving Average."""
    return series.ewm(span=span, adjust=False).mean()

def calc_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Calculate Relative Strength Index."""
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-10)
    return 100.0 - (100.0 / (1.0 + rs))

def calc_macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    """Calculate MACD line, Signal line, and Histogram."""
    ema_fast = calc_ema(series, fast)
    ema_slow = calc_ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = calc_ema(macd_line, signal)
    macd_hist = macd_line - signal_line
    return macd_line, signal_line, macd_hist

def calc_bollinger_bands(series: pd.Series, period: int = 20, num_std: float = 2.0):
    """Calculate Bollinger Bands (Upper, Middle, Lower)."""
    middle = series.rolling(window=period).mean()
    std = series.rolling(window=period).std()
    upper = middle + (num_std * std)
    lower = middle - (num_std * std)
    return upper, middle, lower

def calc_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculate Average True Range."""
    high, low, close = df['High'], df['Low'], df['Close']
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()

def calc_adx(df: pd.DataFrame, period: int = 14):
    """Calculate ADX, +DI, and -DI."""
    high, low, close = df['High'], df['Low'], df['Close']
    up_move = high - high.shift(1)
    down_move = low.shift(1) - low

    pos_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    neg_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

    atr = calc_atr(df, period)
    pos_dm_smooth = pd.Series(pos_dm, index=df.index).ewm(alpha=1.0 / period, adjust=False).mean()
    neg_dm_smooth = pd.Series(neg_dm, index=df.index).ewm(alpha=1.0 / period, adjust=False).mean()

    pos_di = 100.0 * (pos_dm_smooth / (atr + 1e-10))
    neg_di = 100.0 * (neg_dm_smooth / (atr + 1e-10))
    dx = 100.0 * ((pos_di - neg_di).abs() / (pos_di + neg_di + 1e-10))
    adx = dx.ewm(alpha=1.0 / period, adjust=False).mean()
    return adx, pos_di, neg_di

def calc_stochastic(df: pd.DataFrame, k_period: int = 14, d_period: int = 3):
    """Calculate Stochastic Oscillator %K and %D."""
    low_min = df['Low'].rolling(window=k_period).min()
    high_max = df['High'].rolling(window=k_period).max()
    k = 100.0 * ((df['Close'] - low_min) / (high_max - low_min + 1e-10))
    d = k.rolling(window=d_period).mean()
    return k, d

def calc_supertrend(df: pd.DataFrame, period: int = 10, multiplier: float = 3.0):
    """Calculate Supertrend indicator direction and line."""
    atr = calc_atr(df, period)
    hl2 = (df['High'] + df['Low']) / 2.0
    upper_band = hl2 + (multiplier * atr)
    lower_band = hl2 - (multiplier * atr)

    st_dir = np.ones(len(df))
    close = df['Close']

    for i in range(1, len(df)):
        if close.iloc[i] > upper_band.iloc[i - 1]:
            st_dir[i] = 1
        elif close.iloc[i] < lower_band.iloc[i - 1]:
            st_dir[i] = -1
        else:
            st_dir[i] = st_dir[i - 1]
            if st_dir[i] == 1 and lower_band.iloc[i] < lower_band.iloc[i - 1]:
                lower_band.iloc[i] = lower_band.iloc[i - 1]
            if st_dir[i] == -1 and upper_band.iloc[i] > upper_band.iloc[i - 1]:
                upper_band.iloc[i] = upper_band.iloc[i - 1]

    return pd.Series(st_dir, index=df.index)

def compute_confluence(df: pd.DataFrame) -> pd.Series:
    """
    Compute a 15-factor algorithmic confluence score (0-15) for each bar.
    Factors cover trend alignment, momentum, volatility, volume, and breakout.
    """
    close = df['Close']
    high = df['High']
    vol = df['Volume']

    ema8 = calc_ema(close, 8)
    ema21 = calc_ema(close, 21)
    ema55 = calc_ema(close, 55)
    ema200 = calc_ema(close, 200)

    rsi = calc_rsi(close, 14)
    macd, macd_sig, macd_hist = calc_macd(close, 12, 26, 9)
    bb_up, bb_mid, bb_low = calc_bollinger_bands(close, 20, 2.0)
    adx, pos_di, neg_di = calc_adx(df, 14)
    vol_sma20 = vol.rolling(20).mean()
    stoch_k, stoch_d = calc_stochastic(df, 14, 3)
    st_dir = calc_supertrend(df, 10, 3.0)

    # 15 distinct confluence factors
    c1 = (close > ema200).astype(int)                     # 1. Macro trend bullish
    c2 = (ema8 > ema21).astype(int)                       # 2. Fast momentum alignment
    c3 = (ema21 > ema55).astype(int)                      # 3. Intermediate trend
    c4 = (ema21 > ema21.shift(3)).astype(int)             # 4. Upward EMA slope
    c5 = (rsi > 50).astype(int)                           # 5. RSI in bullish territory
    c6 = (rsi < 70).astype(int)                           # 6. RSI not overbought
    c7 = (macd > macd_sig).astype(int)                    # 7. MACD above signal line
    c8 = (macd_hist > 0).astype(int)                      # 8. MACD histogram positive
    c9 = (close > bb_mid).astype(int)                     # 9. Above 20 SMA mean
    c10 = (vol > vol_sma20).astype(int)                   # 10. Volume expansion
    c11 = (adx > 20).astype(int)                          # 11. Strong trending regime
    c12 = (pos_di > neg_di).astype(int)                   # 12. Bulls outperforming bears
    c13 = (close > close.shift(1)).astype(int)            # 13. Positive price action
    c14 = ((stoch_k > stoch_d) & (stoch_k < 80)).astype(int) # 14. Stochastic bull continuation
    c15 = (st_dir == 1).astype(int)                       # 15. Supertrend bullish

    score = (
        c1 + c2 + c3 + c4 + c5 +
        c6 + c7 + c8 + c9 + c10 +
        c11 + c12 + c13 + c14 + c15
    )
    return score

# ════════════════════════════════════════════════════════
# DATA FETCHING WITH CACHE
# ════════════════════════════════════════════════════════
@st.cache_data(ttl=3600, show_spinner=False)
def fetch_historical_data(symbol: str, period: str) -> pd.DataFrame:
    """Fetch and sanitize historical OHLCV data."""
    period_map = {
        "6M": "6mo",
        "1Y": "1y",
        "2Y": "2y",
        "3Y": "3y",
        "5Y": "5y"
    }
    yf_period = period_map.get(period, "2y")
    
    ticker = yf.Ticker(symbol)
    df = ticker.history(period=yf_period, auto_adjust=True)
    
    if df is None or df.empty:
        # Fallback using yf.download
        df = yf.download(symbol, period=yf_period, progress=False, auto_adjust=True)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [col[0] for col in df.columns]
            
    if df is None or df.empty or len(df) < 20:
        return pd.DataFrame()

    # Standardize column names
    col_dict = {c: c.capitalize() for c in df.columns}
    df = df.rename(columns=col_dict)
    
    # Strip timezone info from index
    df.index = pd.to_datetime(df.index).tz_localize(None)
    df = df[['Open', 'High', 'Low', 'Close', 'Volume']].dropna()
    return df

# ════════════════════════════════════════════════════════
# SIMULATION ENGINE
# ════════════════════════════════════════════════════════
def run_backtest_simulation(
    df: pd.DataFrame,
    symbol: str,
    initial_capital: float,
    min_confluence: int,
    commission_rate: float = 0.0003
) -> dict:
    """
    Simulate algorithmic trading based on confluence scores,
    position sizing, ATR stop loss, multi-target profit taking, and trailing stops.
    """
    close = df['Close']
    high = df['High']
    low = df['Low']
    n_bars = len(df)

    score = compute_confluence(df)
    atr = calc_atr(df, 14)
    ema21 = calc_ema(close, 21)

    cash = float(initial_capital)
    in_trade = False
    trades = []
    daily_equity = []
    cooldown = 0

    # Trade tracking variables
    entry_price = 0.0
    entry_date = None
    shares = 0
    sl = 0.0
    tp1 = 0.0
    tp2 = 0.0
    risk_per_share = 1.0
    entry_grade = "B"
    trailed = False
    entry_comm = 0.0

    for i in range(n_bars):
        curr_date = df.index[i]
        curr_close = close.iloc[i]
        curr_high = high.iloc[i]
        curr_low = low.iloc[i]
        curr_score = score.iloc[i]
        prev_score = score.iloc[i - 1] if i > 0 else 0
        curr_atr = atr.iloc[i] if not np.isnan(atr.iloc[i]) else (curr_close * 0.02)

        if cooldown > 0:
            cooldown -= 1

        if not in_trade:
            # Check for new entry signal
            # Fresh confluence breakout or cross above EMA 21
            signal_trigger = (
                (curr_score >= min_confluence) and
                (prev_score < min_confluence or (i > 0 and close.iloc[i] > ema21.iloc[i] and close.iloc[i - 1] <= ema21.iloc[i - 1])) and
                (cooldown == 0) and
                (i < n_bars - 1)
            )

            if signal_trigger:
                in_trade = True
                entry_date = curr_date
                entry_price = curr_close
                sl = entry_price - (2.0 * curr_atr)
                risk_per_share = max(1.0, entry_price - sl)
                tp1 = entry_price + (1.5 * risk_per_share)
                tp2 = entry_price + (2.5 * risk_per_share)

                # Position sizing: Risk 2% of capital, max 25% capital allocation
                risk_capital = cash * 0.02
                shares_by_risk = int(risk_capital / risk_per_share)
                shares_by_cap = int((cash * 0.25) / entry_price)
                shares = max(1, min(shares_by_risk, shares_by_cap))

                pos_val = shares * entry_price
                entry_comm = pos_val * commission_rate
                cash -= (pos_val + entry_comm)

                # Determine Grade
                if curr_score >= 12:
                    entry_grade = "A+"
                elif curr_score >= 10:
                    entry_grade = "A"
                elif curr_score >= 7:
                    entry_grade = "B"
                elif curr_score >= 5:
                    entry_grade = "C"
                else:
                    entry_grade = "D"

                trailed = False

            daily_equity.append(cash + (shares * curr_close if in_trade else 0.0))

        else:
            # Currently in position - evaluate exit conditions
            exit_price = None
            exit_reason = ""

            # 1. Stop loss hit
            if curr_low <= sl:
                exit_price = min(entry_price, sl)
                exit_reason = "Stop Loss"
            # 2. Take profit 2 hit (Full Target)
            elif curr_high >= tp2:
                exit_price = tp2
                exit_reason = "Target Hit (2.5R)"
            # 3. Take profit 1 hit - Move stop to breakeven
            elif curr_high >= tp1 and not trailed:
                sl = entry_price + (0.2 * curr_atr) # Lock in minor gain
                trailed = True
            # 4. Confluence breakdown / trend failure
            elif curr_score < 5 and curr_close < ema21.iloc[i] and (curr_date - entry_date).days >= 2:
                exit_price = curr_close
                exit_reason = "Confluence Exit"
            # 5. End of backtest period
            elif i == n_bars - 1:
                exit_price = curr_close
                exit_reason = "End of Period"

            if exit_price is not None:
                exit_val = shares * exit_price
                exit_comm = exit_val * commission_rate
                trade_net_pnl = (shares * (exit_price - entry_price)) - (entry_comm + exit_comm)
                trade_pnl_pct = ((exit_price - entry_price) / entry_price) * 100.0
                r_mult = (exit_price - entry_price) / risk_per_share

                cash += (exit_val - exit_comm)
                duration_days = max(1, (curr_date - entry_date).days)

                trades.append({
                    'Symbol': symbol,
                    'Direction': 'LONG',
                    'Entry Date': entry_date,
                    'Entry Price': entry_price,
                    'Exit Date': curr_date,
                    'Exit Price': exit_price,
                    'Shares': shares,
                    'P&L': trade_net_pnl,
                    'P&L%': trade_pnl_pct,
                    'R-Multiple': r_mult,
                    'Duration': duration_days,
                    'Grade': entry_grade,
                    'Reason': exit_reason,
                    'Commission': entry_comm + exit_comm
                })

                in_trade = False
                shares = 0
                cooldown = 2
                daily_equity.append(cash)
            else:
                daily_equity.append(cash + (shares * curr_close))

    equity_series = pd.Series(daily_equity, index=df.index)
    buy_hold_series = initial_capital * (close / close.iloc[0])

    # Drawdown series
    peak = equity_series.cummax()
    drawdown_pct = (equity_series - peak) / peak * 100.0

    # Calculate comprehensive statistics
    metrics = calculate_performance_metrics(trades, equity_series, buy_hold_series, initial_capital)
    monthly_matrix, monthly_text, monthly_ytd = calculate_monthly_returns(equity_series, initial_capital)

    return {
        'equity_series': equity_series,
        'buy_hold_series': buy_hold_series,
        'drawdown_pct': drawdown_pct,
        'trades': trades,
        'metrics': metrics,
        'monthly_matrix': monthly_matrix,
        'monthly_text': monthly_text,
        'monthly_ytd': monthly_ytd
    }

def calculate_performance_metrics(
    trades: list,
    equity_series: pd.Series,
    buy_hold_series: pd.Series,
    initial_capital: float
) -> dict:
    """Calculate key quantitative performance indicators."""
    total_trades = len(trades)
    final_equity = float(equity_series.iloc[-1])
    net_profit = final_equity - initial_capital
    total_return_pct = (final_equity / initial_capital - 1.0) * 100.0

    bh_final = float(buy_hold_series.iloc[-1])
    bh_return_pct = (bh_final / initial_capital - 1.0) * 100.0
    alpha_pct = total_return_pct - bh_return_pct

    # Drawdowns
    peaks = equity_series.cummax()
    dd_series = (equity_series - peaks) / peaks * 100.0
    max_dd_pct = float(dd_series.min())
    max_dd_val = float((peaks - equity_series).max())

    # Drawdown Duration
    dd_counter = 0
    max_dd_duration = 0
    for val in dd_series:
        if val < -0.01:
            dd_counter += 1
            max_dd_duration = max(max_dd_duration, dd_counter)
        else:
            dd_counter = 0

    # Daily Returns & Sharpe/Sortino
    daily_rets = equity_series.pct_change().dropna()
    rf_daily = 0.05 / 252.0  # 5% annual risk-free rate
    excess_rets = daily_rets - rf_daily

    daily_std = daily_rets.std()
    sharpe = float((excess_rets.mean() / (daily_std + 1e-10)) * np.sqrt(252)) if len(daily_rets) > 1 and daily_std > 0 else 0.0

    downside = daily_rets[daily_rets < 0]
    downside_std = np.sqrt((downside ** 2).mean()) if len(downside) > 0 else 1e-10
    sortino = float((excess_rets.mean() / downside_std) * np.sqrt(252)) if len(daily_rets) > 1 and downside_std > 0 else 0.0

    # CAGR and Calmar
    total_days = max(1, (equity_series.index[-1] - equity_series.index[0]).days)
    years = total_days / 365.25
    cagr = ((final_equity / initial_capital) ** (1.0 / years) - 1.0) * 100.0 if years >= 0.2 else total_return_pct
    calmar = abs(cagr / max_dd_pct) if abs(max_dd_pct) > 0.01 else 0.0

    if total_trades == 0:
        return {
            'total_trades': 0, 'winners': 0, 'losers': 0, 'win_rate': 0.0,
            'avg_win': 0.0, 'avg_win_pct': 0.0, 'avg_loss': 0.0, 'avg_loss_pct': 0.0,
            'profit_factor': 0.0, 'payoff_ratio': 0.0,
            'sharpe': sharpe, 'sortino': sortino, 'calmar': calmar,
            'max_drawdown_pct': max_dd_pct, 'max_drawdown_val': max_dd_val,
            'max_drawdown_duration_days': max_dd_duration,
            'best_trade_val': 0.0, 'best_trade_pct': 0.0,
            'worst_trade_val': 0.0, 'worst_trade_pct': 0.0,
            'max_consecutive_wins': 0, 'max_consecutive_losses': 0,
            'avg_duration_days': 0.0, 'total_return_pct': total_return_pct,
            'net_profit': net_profit, 'bh_return_pct': bh_return_pct,
            'alpha_pct': alpha_pct, 'final_equity': final_equity, 'cagr': cagr,
            'total_commissions': 0.0
        }

    wins = [t for t in trades if t['P&L'] > 0]
    losses = [t for t in trades if t['P&L'] <= 0]
    win_rate = (len(wins) / total_trades) * 100.0

    gross_profit = sum(t['P&L'] for t in wins)
    gross_loss = abs(sum(t['P&L'] for t in losses))
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else (999.0 if gross_profit > 0 else 0.0)

    avg_win = gross_profit / len(wins) if len(wins) > 0 else 0.0
    avg_win_pct = float(np.mean([t['P&L%'] for t in wins])) if len(wins) > 0 else 0.0
    avg_loss = gross_loss / len(losses) if len(losses) > 0 else 0.0
    avg_loss_pct = float(np.mean([t['P&L%'] for t in losses])) if len(losses) > 0 else 0.0
    payoff_ratio = abs(avg_win / avg_loss) if avg_loss > 0 else 0.0

    best_trade = max(trades, key=lambda x: x['P&L'])
    worst_trade = min(trades, key=lambda x: x['P&L'])

    # Consecutive streak tracking
    max_c_wins = 0
    max_c_losses = 0
    curr_w = 0
    curr_l = 0
    for t in trades:
        if t['P&L'] > 0:
            curr_w += 1
            curr_l = 0
            max_c_wins = max(max_c_wins, curr_w)
        else:
            curr_l += 1
            curr_w = 0
            max_c_losses = max(max_c_losses, curr_l)

    avg_duration = float(np.mean([t['Duration'] for t in trades]))
    total_commissions = sum(t.get('Commission', 0.0) for t in trades)

    return {
        'total_trades': total_trades,
        'winners': len(wins),
        'losers': len(losses),
        'win_rate': win_rate,
        'avg_win': avg_win,
        'avg_win_pct': avg_win_pct,
        'avg_loss': avg_loss,
        'avg_loss_pct': avg_loss_pct,
        'profit_factor': profit_factor,
        'payoff_ratio': payoff_ratio,
        'sharpe': sharpe,
        'sortino': sortino,
        'calmar': calmar,
        'max_drawdown_pct': max_dd_pct,
        'max_drawdown_val': max_dd_val,
        'max_drawdown_duration_days': max_dd_duration,
        'best_trade_val': best_trade['P&L'],
        'best_trade_pct': best_trade['P&L%'],
        'worst_trade_val': worst_trade['P&L'],
        'worst_trade_pct': worst_trade['P&L%'],
        'max_consecutive_wins': max_c_wins,
        'max_consecutive_losses': max_c_losses,
        'avg_duration_days': avg_duration,
        'total_return_pct': total_return_pct,
        'net_profit': net_profit,
        'bh_return_pct': bh_return_pct,
        'alpha_pct': alpha_pct,
        'final_equity': final_equity,
        'cagr': cagr,
        'total_commissions': total_commissions
    }

def calculate_monthly_returns(equity_series: pd.Series, initial_capital: float):
    """Calculate month-by-month percentage returns matrix and annual YTD."""
    monthly_eq = equity_series.resample('ME').last()
    if len(monthly_eq) == 0:
        monthly_eq = pd.Series([initial_capital], index=[equity_series.index[-1]])

    monthly_rets = monthly_eq.pct_change() * 100.0
    monthly_rets.iloc[0] = (monthly_eq.iloc[0] / initial_capital - 1.0) * 100.0

    data = []
    for dt, val in monthly_rets.items():
        data.append({
            'Year': dt.year,
            'Month': dt.strftime('%b'),
            'MonthNum': dt.month,
            'Return': val
        })
    df_m = pd.DataFrame(data)

    if df_m.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.Series(dtype=float)

    pivot_m = df_m.pivot(index='Year', columns='Month', values='Return')
    all_months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    for m in all_months:
        if m not in pivot_m.columns:
            pivot_m[m] = np.nan
    pivot_m = pivot_m[all_months]
    pivot_m.sort_index(ascending=True, inplace=True)

    # Calculate Year-to-Date (Annual) return for each year
    annual_ytd = {}
    for yr in pivot_m.index:
        yr_mask = (equity_series.index.year == yr)
        if yr_mask.any():
            yr_eq = equity_series[yr_mask]
            prev_mask = (equity_series.index.year < yr)
            start_val = equity_series[prev_mask].iloc[-1] if prev_mask.any() else initial_capital
            end_val = yr_eq.iloc[-1]
            annual_ytd[yr] = ((end_val / start_val) - 1.0) * 100.0
        else:
            annual_ytd[yr] = 0.0

    ytd_series = pd.Series(annual_ytd)

    # Format text labels for heatmap
    text_matrix = pivot_m.copy()
    for col in text_matrix.columns:
        text_matrix[col] = text_matrix[col].apply(lambda x: f"{x:+.1f}%" if pd.notnull(x) else "")

    return pivot_m, text_matrix, ytd_series

# ════════════════════════════════════════════════════════
# HEADER & INFORMATIONAL NOTICES
# ════════════════════════════════════════════════════════
st.markdown("<h1 style='margin-bottom: 2px;'>📈 Backtesting</h1>", unsafe_allow_html=True)
st.markdown(
    "<p style='color: #8B95A5; font-size: 0.95rem; margin-top: 0px; margin-bottom: 20px;'>"
    "Simulate institutional multi-factor confluence algorithms on historical market data with realistic execution."
    "</p>",
    unsafe_allow_html=True
)

if not CORE_BACKTESTER_AVAILABLE:
    st.info("ℹ️ Core backtesting engine (`core.backtester`) is loading. Built-in standalone simulation engine is active.")

# ════════════════════════════════════════════════════════
# CONFIGURATION PANEL
# ════════════════════════════════════════════════════════
with st.container():
    st.markdown("<h4 style='color: #FAFAFA; margin-bottom: 12px;'>Strategy Configuration</h4>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns([1.5, 1.0, 1.5])
    with c1:
        symbol_input = st.text_input(
            "Symbol",
            value="RELIANCE.NS",
            help="Enter NSE ticker (e.g. RELIANCE.NS, TCS.NS) or US ticker (e.g. AAPL, NVDA, BTC-USD)"
        ).strip().upper()
    with c2:
        period_input = st.selectbox(
            "Period",
            options=["6M", "1Y", "2Y", "3Y", "5Y"],
            index=2,
            help="Historical backtest lookback window"
        )
    with c3:
        capital_input = st.number_input(
            "Initial Capital (₹)",
            min_value=10000,
            max_value=100000000,
            value=1000000,
            step=50000,
            help="Starting cash portfolio balance"
        )

    col_slider, col_btn = st.columns([3, 1])
    with col_slider:
        min_confluence_input = st.slider(
            "Min Confluence Score",
            min_value=1,
            max_value=15,
            value=7,
            help="Minimum confluence score (1-15) required to execute an entry signal"
        )
    with col_btn:
        st.write("")
        st.write("")
        run_backtest_btn = st.button("▶ Run Backtest", type="primary", use_container_width=True)

# ════════════════════════════════════════════════════════
# RUN BACKTEST EXECUTION
# ════════════════════════════════════════════════════════
if run_backtest_btn:
    if not symbol_input:
        st.error("⚠️ Please specify a valid ticker symbol before running the backtest.")
    else:
        with st.spinner(f"Initiating quantitative backtest for {symbol_input}..."):
            prog_bar = st.progress(0, text="Fetching historical market data...")
            
            try:
                # 1. Load Data
                prog_bar.progress(20, text=f"Downloading {period_input} price history for {symbol_input}...")
                df_hist = fetch_historical_data(symbol_input, period_input)
                
                if df_hist.empty or len(df_hist) < 30:
                    prog_bar.empty()
                    st.error(
                        f"❌ Insufficient or invalid historical data received for symbol '{symbol_input}'. "
                        "Please verify the ticker symbol (e.g., RELIANCE.NS, TCS.NS, AAPL, NVDA) or select a longer period."
                    )
                else:
                    # 2. Indicator & Confluence Engine
                    prog_bar.progress(45, text="Computing 15 technical indicators and confluence matrices...")
                    
                    # 3. Simulation Execution
                    prog_bar.progress(70, text="Simulating trade execution, risk management & equity curves...")
                    results = run_backtest_simulation(
                        df=df_hist,
                        symbol=symbol_input,
                        initial_capital=float(capital_input),
                        min_confluence=min_confluence_input
                    )
                    
                    # 4. Finalizing Analytics
                    prog_bar.progress(95, text="Calculating performance metrics and monthly heatmaps...")
                    
                    # Store results in session state for persistence
                    st.session_state['backtest_results'] = {
                        'symbol': symbol_input,
                        'period': period_input,
                        'capital': capital_input,
                        'min_confluence': min_confluence_input,
                        'df': df_hist,
                        'results': results
                    }
                    
                    prog_bar.progress(100, text="Backtest execution completed!")
                    prog_bar.empty()
                    st.success(f"✅ Backtest completed successfully for **{symbol_input}** ({period_input})!")
            except Exception as e:
                prog_bar.empty()
                st.error(f"❌ An error occurred during backtest execution: {str(e)}")

# ════════════════════════════════════════════════════════
# DISPLAY BACKTEST RESULTS (FROM SESSION STATE)
# ════════════════════════════════════════════════════════
if 'backtest_results' in st.session_state:
    cached = st.session_state['backtest_results']
    res = cached['results']
    df_data = cached['df']
    sym = cached['symbol']
    metrics = res['metrics']
    trades_list = res['trades']
    equity_series = res['equity_series']
    buy_hold_series = res['buy_hold_series']
    drawdown_pct = res['drawdown_pct']
    monthly_matrix = res['monthly_matrix']
    monthly_text = res['monthly_text']
    monthly_ytd = res['monthly_ytd']

    st.markdown("<hr style='border-color: #2D3139; margin: 24px 0;'>", unsafe_allow_html=True)

    # ════════════════════════════════════════════════════
    # 1. RESULTS METRICS CARDS (5 METRICS)
    # ════════════════════════════════════════════════════
    m1, m2, m3, m4, m5 = st.columns(5)
    with m1:
        ret_val = metrics['total_return_pct']
        pnl_val = metrics['net_profit']
        pnl_sign = "+" if pnl_val >= 0 else "-"
        st.metric(
            label="Total Return",
            value=f"{ret_val:+.1f}%",
            delta=f"{pnl_sign}{format_currency(abs(pnl_val))}",
            delta_color="normal" if ret_val >= 0 else "inverse"
        )
    with m2:
        wr_val = metrics['win_rate']
        st.metric(
            label="Win Rate",
            value=f"{wr_val:.1f}%",
            delta=f"{metrics['winners']}W - {metrics['losers']}L",
            delta_color="normal" if wr_val >= 50 else "inverse"
        )
    with m3:
        st.metric(
            label="Sharpe Ratio",
            value=f"{metrics['sharpe']:.2f}",
            delta="Annualized",
            delta_color="off"
        )
    with m4:
        dd_val = metrics['max_drawdown_pct']
        st.metric(
            label="Max Drawdown",
            value=f"{dd_val:.1f}%",
            delta=f"-{format_currency(abs(metrics['max_drawdown_val']))}",
            delta_color="inverse"
        )
    with m5:
        alpha_val = metrics['alpha_pct']
        bh_val = metrics['bh_return_pct']
        st.metric(
            label="Alpha vs B&H",
            value=f"{alpha_val:+.1f}%",
            delta=f"B&H: {bh_val:+.1f}%",
            delta_color="normal" if alpha_val >= 0 else "inverse"
        )

    # ════════════════════════════════════════════════════
    # 2. EQUITY CURVE CHART (PLOTLY)
    # ════════════════════════════════════════════════════
    st.markdown("<h4 style='color: #FAFAFA; margin-top: 24px; margin-bottom: 8px;'>Equity Curve vs Benchmark</h4>", unsafe_allow_html=True)
    
    fig_equity = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.72, 0.28],
        subplot_titles=("Portfolio Value (₹)", "Drawdown (%)")
    )

    # Strategy Equity Curve
    fig_equity.add_trace(
        go.Scatter(
            x=equity_series.index,
            y=equity_series.values,
            mode='lines',
            name='Strategy Equity',
            line=dict(color='#00D4AA', width=2.5),
            hovertemplate='<b>Strategy</b>: ₹%{y:,.2f}<extra></extra>'
        ),
        row=1, col=1
    )

    # Buy & Hold Equity Curve
    fig_equity.add_trace(
        go.Scatter(
            x=buy_hold_series.index,
            y=buy_hold_series.values,
            mode='lines',
            name='Buy & Hold',
            line=dict(color='#8B95A5', width=1.8, dash='dash'),
            hovertemplate='<b>Buy & Hold</b>: ₹%{y:,.2f}<extra></extra>'
        ),
        row=1, col=1
    )

    # Reference Line: Starting Capital
    fig_equity.add_hline(
        y=cached['capital'],
        line_dash="dot",
        line_color="#4E5566",
        annotation_text="Starting Capital",
        annotation_position="bottom right",
        row=1, col=1
    )

    # Drawdown Shaded Area
    fig_equity.add_trace(
        go.Scatter(
            x=drawdown_pct.index,
            y=drawdown_pct.values,
            mode='lines',
            name='Drawdown',
            line=dict(color='#FF6B6B', width=1.2),
            fill='tozeroy',
            fillcolor='rgba(255, 107, 107, 0.25)',
            hovertemplate='<b>Drawdown</b>: %{y:.2f}%<extra></extra>'
        ),
        row=2, col=1
    )

    fig_equity.update_layout(
        template='plotly_dark',
        paper_bgcolor='#0E1117',
        plot_bgcolor='#151921',
        font=dict(color='#FAFAFA', family='sans-serif'),
        hovermode='x unified',
        height=480,
        margin=dict(l=40, r=40, t=30, b=30),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            font=dict(size=12, color='#FAFAFA')
        )
    )
    fig_equity.update_xaxes(gridcolor='#1E2229', showgrid=True)
    fig_equity.update_yaxes(gridcolor='#1E2229', showgrid=True)
    fig_equity.update_yaxes(ticksuffix="%", row=2, col=1)

    st.plotly_chart(fig_equity, use_container_width=True)

    # ════════════════════════════════════════════════════
    # 3. TRADE CHART (PLOTLY)
    # ════════════════════════════════════════════════════
    st.markdown("<h4 style='color: #FAFAFA; margin-top: 16px; margin-bottom: 8px;'>Trade Execution Chart</h4>", unsafe_allow_html=True)
    
    fig_trades = go.Figure()

    # Candlestick chart
    fig_trades.add_trace(
        go.Candlestick(
            x=df_data.index,
            open=df_data['Open'],
            high=df_data['High'],
            low=df_data['Low'],
            close=df_data['Close'],
            name=f"{sym} Price",
            increasing_line_color='#00D4AA',
            decreasing_line_color='#FF6B6B',
            increasing_fillcolor='rgba(0, 212, 170, 0.65)',
            decreasing_fillcolor='rgba(255, 107, 107, 0.65)'
        )
    )

    # Lines connecting entry to exit
    for t in trades_list:
        line_color = '#00D4AA' if t['P&L'] >= 0 else '#FF6B6B'
        fig_trades.add_trace(
            go.Scatter(
                x=[t['Entry Date'], t['Exit Date']],
                y=[t['Entry Price'], t['Exit Price']],
                mode='lines',
                line=dict(color=line_color, width=1.5, dash='dot'),
                hoverinfo='skip',
                showlegend=False
            )
        )

    # Buy / Entry Markers (▲)
    if len(trades_list) > 0:
        buy_x = [t['Entry Date'] for t in trades_list]
        buy_y = [t['Entry Price'] for t in trades_list]
        buy_hover = [
            f"<b>BUY / ENTRY</b><br>"
            f"Date: {t['Entry Date']:%Y-%m-%d}<br>"
            f"Price: ₹{t['Entry Price']:.2f}<br>"
            f"Grade: {t['Grade']}<br>"
            f"Shares: {t['Shares']:,}"
            for t in trades_list
        ]
        fig_trades.add_trace(
            go.Scatter(
                x=buy_x,
                y=buy_y,
                mode='markers',
                name='Buy Points (▲)',
                marker=dict(
                    symbol='triangle-up',
                    size=13,
                    color='#00D4AA',
                    line=dict(color='#FFFFFF', width=1.2)
                ),
                text=buy_hover,
                hoverinfo='text'
            )
        )

        # Sell / Exit Markers (▼)
        sell_x = [t['Exit Date'] for t in trades_list]
        sell_y = [t['Exit Price'] for t in trades_list]
        sell_hover = [
            f"<b>SELL / EXIT</b><br>"
            f"Date: {t['Exit Date']:%Y-%m-%d}<br>"
            f"Price: ₹{t['Exit Price']:.2f}<br>"
            f"P&L: ₹{t['P&L']:,.2f} ({t['P&L%']:+.2f}%)<br>"
            f"R-Mult: {t['R-Multiple']:+.2f}R<br>"
            f"Exit: {t['Reason']}"
            for t in trades_list
        ]
        fig_trades.add_trace(
            go.Scatter(
                x=sell_x,
                y=sell_y,
                mode='markers',
                name='Sell Points (▼)',
                marker=dict(
                    symbol='triangle-down',
                    size=13,
                    color='#FF6B6B',
                    line=dict(color='#FFFFFF', width=1.2)
                ),
                text=sell_hover,
                hoverinfo='text'
            )
        )

    fig_trades.update_layout(
        template='plotly_dark',
        paper_bgcolor='#0E1117',
        plot_bgcolor='#151921',
        font=dict(color='#FAFAFA', family='sans-serif'),
        xaxis_rangeslider_visible=False,
        height=520,
        margin=dict(l=40, r=40, t=30, b=30),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            font=dict(size=12, color='#FAFAFA')
        )
    )
    fig_trades.update_xaxes(gridcolor='#1E2229', showgrid=True)
    fig_trades.update_yaxes(gridcolor='#1E2229', showgrid=True)

    st.plotly_chart(fig_trades, use_container_width=True)

    # ════════════════════════════════════════════════════
    # 4. TABS: [Trades] [Monthly Returns] [Statistics]
    # ════════════════════════════════════════════════════
    tab_trades, tab_monthly, tab_stats = st.tabs(["📋 Trades", "📅 Monthly Returns", "📊 Statistics"])

    # ────────────────────────────────────────────────────
    # TAB 1: TRADES
    # ────────────────────────────────────────────────────
    with tab_trades:
        st.markdown("<h4 style='color: #FAFAFA; margin-bottom: 12px;'>Trade Log</h4>", unsafe_allow_html=True)
        if len(trades_list) == 0:
            st.info("No trades were triggered during this backtest period with the current minimum confluence score.")
        else:
            # Summary chips
            col_t1, col_t2, col_t3, col_t4 = st.columns(4)
            with col_t1:
                st.markdown(f"**Total Closed:** `{len(trades_list)}`")
            with col_t2:
                st.markdown(f"**Win Rate:** `{metrics['win_rate']:.1f}%` ({metrics['winners']}W / {metrics['losers']}L)")
            with col_t3:
                pf_str = f"{metrics['profit_factor']:.2f}" if metrics['profit_factor'] < 900 else "∞"
                st.markdown(f"**Profit Factor:** `{pf_str}`")
            with col_t4:
                net_pnl_str = f"{metrics['net_profit']:+,.2f}"
                st.markdown(f"**Total P&L:** `₹{net_pnl_str}`")

            # Format DataFrame for display
            display_rows = []
            for t in trades_list:
                pnl_color_symbol = "🟢" if t['P&L'] >= 0 else "🔴"
                display_rows.append({
                    "Symbol": t['Symbol'],
                    "Direction": t['Direction'],
                    "Entry Date": pd.to_datetime(t['Entry Date']).strftime('%Y-%m-%d'),
                    "Entry Price": f"₹{t['Entry Price']:,.2f}",
                    "Exit Date": pd.to_datetime(t['Exit Date']).strftime('%Y-%m-%d'),
                    "Exit Price": f"₹{t['Exit Price']:,.2f}",
                    "P&L": f"{pnl_color_symbol} ₹{t['P&L']:+,.2f}",
                    "P&L%": f"{t['P&L%']:+.2f}%",
                    "R-Multiple": f"{t['R-Multiple']:+.2f}R",
                    "Duration": f"{t['Duration']} days",
                    "Grade": t['Grade'],
                    "Exit Reason": t['Reason']
                })

            df_display = pd.DataFrame(display_rows)
            st.dataframe(df_display, use_container_width=True, hide_index=True)

            # CSV download option
            df_raw = pd.DataFrame(trades_list)
            csv_data = df_raw.to_csv(index=False)
            st.download_button(
                label="📥 Export Trades to CSV",
                data=csv_data,
                file_name=f"{sym}_backtest_trades.csv",
                mime="text/csv"
            )

    # ────────────────────────────────────────────────────
    # TAB 2: MONTHLY RETURNS
    # ────────────────────────────────────────────────────
    with tab_monthly:
        st.markdown("<h4 style='color: #FAFAFA; margin-bottom: 12px;'>Monthly Performance Heatmap</h4>", unsafe_allow_html=True)
        if monthly_matrix.empty:
            st.info("Insufficient duration to generate monthly returns heatmap.")
        else:
            years = [str(y) for y in monthly_matrix.index]
            months = list(monthly_matrix.columns)
            z_values = monthly_matrix.values.tolist()
            text_values = monthly_text.values.tolist()

            # Diverging color scale: Red (-), Neutral Dark (0), Green (+)
            fig_heatmap = go.Figure(
                data=go.Heatmap(
                    z=z_values,
                    x=months,
                    y=years,
                    colorscale=[
                        [0.0, '#FF4B4B'],
                        [0.45, '#3B2328'],
                        [0.5, '#1E2229'],
                        [0.55, '#1B3B32'],
                        [1.0, '#00D4AA']
                    ],
                    zmid=0.0,
                    text=text_values,
                    texttemplate="%{text}",
                    textfont=dict(color="#FAFAFA", size=11, family="sans-serif"),
                    colorbar=dict(
                        title=dict(text="Return %", font=dict(color="#FAFAFA")),
                        tickfont=dict(color="#8B95A5")
                    ),
                    hoverongaps=False,
                    hovertemplate='<b>%{y} %{x}</b>: %{z:.2f}%<extra></extra>'
                )
            )

            fig_heatmap.update_layout(
                template='plotly_dark',
                paper_bgcolor='#0E1117',
                plot_bgcolor='#151921',
                font=dict(color='#FAFAFA', family='sans-serif'),
                height=max(240, 60 * len(years) + 100),
                margin=dict(l=40, r=40, t=30, b=30),
                yaxis=dict(autorange='reversed')
            )
            st.plotly_chart(fig_heatmap, use_container_width=True)

            # Table view of monthly returns with YTD
            st.markdown("<h5 style='color: #FAFAFA; margin-top: 16px; margin-bottom: 8px;'>Monthly Breakdown & Annual YTD (%)</h5>", unsafe_allow_html=True)
            df_table_monthly = monthly_matrix.copy()
            df_table_monthly['YTD'] = monthly_ytd

            def format_cell_pct(val):
                if pd.isna(val):
                    return "-"
                return f"{val:+.2f}%"

            df_formatted_m = df_table_monthly.map(format_cell_pct)
            st.dataframe(df_formatted_m, use_container_width=True)

    # ────────────────────────────────────────────────────
    # TAB 3: STATISTICS
    # ────────────────────────────────────────────────────
    with tab_stats:
        st.markdown("<h4 style='color: #FAFAFA; margin-bottom: 12px;'>Comprehensive Performance Statistics</h4>", unsafe_allow_html=True)

        col_s1, col_s2, col_s3 = st.columns(3)

        with col_s1:
            st.markdown("""
            <div class="info-card" style="padding: 16px; margin-bottom: 16px;">
                <h5 style="color: #00D4AA; margin-bottom: 8px;">Trade Execution Analytics</h5>
            """, unsafe_allow_html=True)
            st.markdown(f"- **Total Trades:** `{metrics['total_trades']}`")
            st.markdown(f"- **Winning Trades:** `{metrics['winners']}`")
            st.markdown(f"- **Losing Trades:** `{metrics['losers']}`")
            st.markdown(f"- **Win Rate:** `{metrics['win_rate']:.2f}%`")
            pf_val_str = f"{metrics['profit_factor']:.2f}" if metrics['profit_factor'] < 900 else "∞"
            st.markdown(f"- **Profit Factor:** `{pf_val_str}`")
            st.markdown(f"- **Payoff Ratio:** `{metrics['payoff_ratio']:.2f}`")
            st.markdown(f"- **Average Duration:** `{metrics['avg_duration_days']:.1f} days`")
            st.markdown("</div>", unsafe_allow_html=True)

        with col_s2:
            st.markdown("""
            <div class="info-card" style="padding: 16px; margin-bottom: 16px;">
                <h5 style="color: #4ECDC4; margin-bottom: 8px;">Risk & Drawdown Metrics</h5>
            """, unsafe_allow_html=True)
            st.markdown(f"- **Sharpe Ratio:** `{metrics['sharpe']:.2f}`")
            st.markdown(f"- **Sortino Ratio:** `{metrics['sortino']:.2f}`")
            st.markdown(f"- **Calmar Ratio:** `{metrics['calmar']:.2f}`")
            st.markdown(f"- **Max Drawdown %:** `{metrics['max_drawdown_pct']:.2f}%`")
            st.markdown(f"- **Max Drawdown Value:** `₹{metrics['max_drawdown_val']:,.2f}`")
            st.markdown(f"- **Max DD Duration:** `{metrics['max_drawdown_duration_days']} trading days`")
            st.markdown(f"- **Total Commissions:** `₹{metrics['total_commissions']:,.2f}`")
            st.markdown("</div>", unsafe_allow_html=True)

        with col_s3:
            st.markdown("""
            <div class="info-card" style="padding: 16px; margin-bottom: 16px;">
                <h5 style="color: #FFD93D; margin-bottom: 8px;">Trade Extremes & Streaks</h5>
            """, unsafe_allow_html=True)
            st.markdown(f"- **Average Win:** `₹{metrics['avg_win']:,.2f}` (`{metrics['avg_win_pct']:+.2f}%`)")
            st.markdown(f"- **Average Loss:** `₹{metrics['avg_loss']:,.2f}` (`{metrics['avg_loss_pct']:+.2f}%`)")
            st.markdown(f"- **Best Trade:** `₹{metrics['best_trade_val']:,.2f}` (`{metrics['best_trade_pct']:+.2f}%`)")
            st.markdown(f"- **Worst Trade:** `₹{metrics['worst_trade_val']:,.2f}` (`{metrics['worst_trade_pct']:+.2f}%`)")
            st.markdown(f"- **Max Consecutive Wins:** `{metrics['max_consecutive_wins']}`")
            st.markdown(f"- **Max Consecutive Losses:** `{metrics['max_consecutive_losses']}`")
            st.markdown(f"- **CAGR (Annualized):** `{metrics['cagr']:+.2f}%`")
            st.markdown("</div>", unsafe_allow_html=True)

        # Detailed tabular format
        st.markdown("<h5 style='color: #FAFAFA; margin-top: 8px; margin-bottom: 8px;'>Full Statistical Summary</h5>", unsafe_allow_html=True)
        stats_table_data = [
            {"Metric": "Initial Capital", "Value": f"₹{cached['capital']:,.2f}", "Category": "Capital"},
            {"Metric": "Final Strategy Equity", "Value": f"₹{metrics['final_equity']:,.2f}", "Category": "Capital"},
            {"Metric": "Net Profit / Loss", "Value": f"₹{metrics['net_profit']:+,.2f}", "Category": "Capital"},
            {"Metric": "Strategy Total Return", "Value": f"{metrics['total_return_pct']:+.2f}%", "Category": "Returns"},
            {"Metric": "Buy & Hold Benchmark Return", "Value": f"{metrics['bh_return_pct']:+.2f}%", "Category": "Returns"},
            {"Metric": "Alpha vs Benchmark", "Value": f"{metrics['alpha_pct']:+.2f}%", "Category": "Returns"},
            {"Metric": "CAGR (Annualized Return)", "Value": f"{metrics['cagr']:+.2f}%", "Category": "Returns"},
            {"Metric": "Total Trades Executed", "Value": str(metrics['total_trades']), "Category": "Trade Stats"},
            {"Metric": "Winning Trades", "Value": str(metrics['winners']), "Category": "Trade Stats"},
            {"Metric": "Losing Trades", "Value": str(metrics['losers']), "Category": "Trade Stats"},
            {"Metric": "Win Rate", "Value": f"{metrics['win_rate']:.2f}%", "Category": "Trade Stats"},
            {"Metric": "Profit Factor", "Value": pf_val_str, "Category": "Trade Stats"},
            {"Metric": "Payoff Ratio (Avg Win / Avg Loss)", "Value": f"{metrics['payoff_ratio']:.2f}", "Category": "Trade Stats"},
            {"Metric": "Average Win", "Value": f"₹{metrics['avg_win']:,.2f} ({metrics['avg_win_pct']:+.2f}%)", "Category": "Trade Stats"},
            {"Metric": "Average Loss", "Value": f"₹{metrics['avg_loss']:,.2f} ({metrics['avg_loss_pct']:+.2f}%)", "Category": "Trade Stats"},
            {"Metric": "Best Single Trade", "Value": f"₹{metrics['best_trade_val']:,.2f} ({metrics['best_trade_pct']:+.2f}%)", "Category": "Trade Stats"},
            {"Metric": "Worst Single Trade", "Value": f"₹{metrics['worst_trade_val']:,.2f} ({metrics['worst_trade_pct']:+.2f}%)", "Category": "Trade Stats"},
            {"Metric": "Max Consecutive Wins", "Value": str(metrics['max_consecutive_wins']), "Category": "Streaks"},
            {"Metric": "Max Consecutive Losses", "Value": str(metrics['max_consecutive_losses']), "Category": "Streaks"},
            {"Metric": "Average Holding Period", "Value": f"{metrics['avg_duration_days']:.1f} days", "Category": "Execution"},
            {"Metric": "Sharpe Ratio (Rf=5%)", "Value": f"{metrics['sharpe']:.2f}", "Category": "Risk Adjust"},
            {"Metric": "Sortino Ratio", "Value": f"{metrics['sortino']:.2f}", "Category": "Risk Adjust"},
            {"Metric": "Calmar Ratio", "Value": f"{metrics['calmar']:.2f}", "Category": "Risk Adjust"},
            {"Metric": "Maximum Drawdown %", "Value": f"{metrics['max_drawdown_pct']:.2f}%", "Category": "Drawdown"},
            {"Metric": "Maximum Drawdown (₹)", "Value": f"₹{metrics['max_drawdown_val']:,.2f}", "Category": "Drawdown"},
            {"Metric": "Max Drawdown Duration", "Value": f"{metrics['max_drawdown_duration_days']} bars / days", "Category": "Drawdown"},
            {"Metric": "Total Brokerage & Commissions", "Value": f"₹{metrics['total_commissions']:,.2f}", "Category": "Costs"}
        ]
        df_stats = pd.DataFrame(stats_table_data)
        st.dataframe(df_stats, use_container_width=True, hide_index=True)

else:
    # ════════════════════════════════════════════════════
    # EMPTY STATE PLACEHOLDER
    # ════════════════════════════════════════════════════
    st.markdown("<hr style='border-color: #2D3139; margin: 24px 0;'>", unsafe_allow_html=True)
    st.markdown("""
    <div class="info-card" style="text-align: center; padding: 48px 24px;">
        <div style="font-size: 3rem; margin-bottom: 12px;">📊</div>
        <h3 style="color: #00D4AA; margin-bottom: 8px;">Ready to Backtest</h3>
        <p style="color: #8B95A5; max-width: 620px; margin: 0 auto 20px auto; font-size: 0.95rem; line-height: 1.5;">
            Configure your asset symbol, lookback period, initial trading capital, and minimum confluence score threshold above.
            Click <strong>▶ Run Backtest</strong> to simulate algorithmic execution, view the dual equity curve, analyze trade markers,
            and inspect monthly return distributions.
        </p>
    </div>
    """, unsafe_allow_html=True)
