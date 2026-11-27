"""
AlgoTrade AI — Paper Trading Interface
Streamlit multi-page interface for executing simulated trades,
managing open positions, reviewing trade history, and tracking performance analytics.
"""

import sys
import os

# Ensure the root project directory is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from contextlib import contextmanager
from datetime import datetime, timedelta
import sqlite3
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

# UI & Styling imports
from ui.styles import (
    CUSTOM_CSS,
    format_currency,
    format_pct,
    pnl_color,
    grade_badge,
    score_bar,
    signal_badge,
)

# Settings import with safe fallbacks
try:
    from config.settings import (
        DB_PATH,
        DEFAULT_CAPITAL,
        DEFAULT_WATCHLIST_INDIA,
        PAPER_TRADING_CAPITAL,
        PAPER_TRADING_COMMISSION,
        MAX_RISK_PER_TRADE,
    )
except ImportError:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    DB_PATH = os.path.join(BASE_DIR, "data", "algotrade.db")
    DEFAULT_CAPITAL = 1000000
    PAPER_TRADING_CAPITAL = 1000000
    PAPER_TRADING_COMMISSION = 0.0003
    MAX_RISK_PER_TRADE = 0.02
    DEFAULT_WATCHLIST_INDIA = [
        "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
        "SBIN.NS", "BHARTIARTL.NS", "TATAMOTORS.NS", "ITC.NS", "LT.NS"
    ]

# ════════════════════════════════════════════════════════
# CORE MODULE IMPORTS (WITH FALLBACKS & WARNING TRACKING)
# ════════════════════════════════════════════════════════
CORE_IMPORT_STATUS = {
    "core.paper_trader": False,
    "core.data_fetcher": False,
    "core.confluence_engine": False,
}

CorePaperTrader = None
CoreDataFetcher = None
CoreConfluenceEngine = None

try:
    from core.paper_trader import PaperTrader as CorePaperTrader
    CORE_IMPORT_STATUS["core.paper_trader"] = True
except Exception:
    CorePaperTrader = None

try:
    from core.data_fetcher import DataFetcher as CoreDataFetcher
    CORE_IMPORT_STATUS["core.data_fetcher"] = True
except Exception:
    CoreDataFetcher = None

try:
    from core.confluence_engine import ConfluenceEngine as CoreConfluenceEngine
    CORE_IMPORT_STATUS["core.confluence_engine"] = True
except Exception:
    CoreConfluenceEngine = None


# ════════════════════════════════════════════════════════
# SQLITE PERSISTENT PAPER TRADING ENGINE
# ════════════════════════════════════════════════════════
class LocalPaperTrader:
    """
    Robust SQLite-backed paper trading engine.
    Handles account portfolio, orders, open positions, closed trades,
    equity history snapshots, and statistical computations with automatic connection cleanup.
    """

    def __init__(self, db_path: str = DB_PATH, initial_capital: float = PAPER_TRADING_CAPITAL):
        self.db_path = db_path
        self.initial_capital = float(initial_capital)
        self._init_db()

    @contextmanager
    def _get_connection(self):
        """Context manager for SQLite connections with WAL mode and guaranteed closing."""
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self):
        """Initialize all required paper trading tables if they do not exist."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # Portfolio table
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS paper_portfolio (
                        id INTEGER PRIMARY KEY,
                        initial_capital REAL NOT NULL,
                        cash REAL NOT NULL,
                        commission_rate REAL NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                """)

                # Positions table (open / active trades)
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS paper_positions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        symbol TEXT NOT NULL,
                        side TEXT NOT NULL,
                        quantity INTEGER NOT NULL,
                        entry_price REAL NOT NULL,
                        current_price REAL NOT NULL,
                        stop_loss REAL,
                        target_1 REAL,
                        target_2 REAL,
                        target_3 REAL,
                        pnl REAL DEFAULT 0.0,
                        pnl_pct REAL DEFAULT 0.0,
                        grade TEXT DEFAULT 'A',
                        notes TEXT,
                        status TEXT DEFAULT 'OPEN',
                        opened_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                """)

                # Trades history table (closed trades)
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS paper_trades (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        position_id INTEGER,
                        symbol TEXT NOT NULL,
                        side TEXT NOT NULL,
                        quantity INTEGER NOT NULL,
                        entry_price REAL NOT NULL,
                        exit_price REAL NOT NULL,
                        stop_loss REAL,
                        target_1 REAL,
                        pnl REAL NOT NULL,
                        pnl_pct REAL NOT NULL,
                        r_multiple REAL DEFAULT 0.0,
                        grade TEXT DEFAULT 'A',
                        opened_at TEXT NOT NULL,
                        closed_at TEXT NOT NULL,
                        duration TEXT,
                        exit_reason TEXT DEFAULT 'Manual Close'
                    );
                """)

                # Equity curve history snapshots
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS paper_equity_snapshots (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TEXT NOT NULL,
                        equity REAL NOT NULL,
                        cash REAL NOT NULL,
                        positions_value REAL NOT NULL,
                        realized_pnl REAL NOT NULL,
                        unrealized_pnl REAL NOT NULL
                    );
                """)

                # Initialize portfolio record if missing
                cursor.execute("SELECT id, initial_capital, cash FROM paper_portfolio WHERE id = 1;")
                row = cursor.fetchone()
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                if row is None:
                    cursor.execute("""
                        INSERT INTO paper_portfolio (id, initial_capital, cash, commission_rate, created_at, updated_at)
                        VALUES (1, ?, ?, ?, ?, ?);
                    """, (self.initial_capital, self.initial_capital, PAPER_TRADING_COMMISSION, now_str, now_str))

                    # Insert initial equity snapshot
                    cursor.execute("""
                        INSERT INTO paper_equity_snapshots (timestamp, equity, cash, positions_value, realized_pnl, unrealized_pnl)
                        VALUES (?, ?, ?, 0.0, 0.0, 0.0);
                    """, (now_str, self.initial_capital, self.initial_capital))

                conn.commit()
        except Exception as e:
            st.error(f"Error initializing paper trading database: {e}")

    def get_portfolio(self) -> dict:
        """Calculate and return portfolio equity, cash, P&L, and win rates."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT initial_capital, cash FROM paper_portfolio WHERE id = 1;")
                port_row = cursor.fetchone()

                initial_capital = float(port_row["initial_capital"]) if port_row else self.initial_capital
                cash = float(port_row["cash"]) if port_row else self.initial_capital

                # Fetch open positions
                cursor.execute("SELECT * FROM paper_positions WHERE status = 'OPEN';")
                open_rows = [dict(row) for row in cursor.fetchall()]

                positions_value = 0.0
                unrealized_pnl = 0.0

                for pos in open_rows:
                    qty = int(pos["quantity"])
                    entry = float(pos["entry_price"])
                    curr = float(pos["current_price"])
                    side = pos["side"].upper()

                    if side == "BUY":
                        positions_value += curr * qty
                        unrealized_pnl += (curr - entry) * qty
                    else:  # SELL / SHORT
                        positions_value += entry * qty  # reserved margin
                        unrealized_pnl += (entry - curr) * qty

                # Fetch closed trades
                cursor.execute("SELECT pnl FROM paper_trades;")
                closed_pnls = [float(r["pnl"]) for r in cursor.fetchall()]
                realized_pnl = sum(closed_pnls)
                total_trades = len(closed_pnls)
                winning_trades = sum(1 for p in closed_pnls if p > 0)
                losing_trades = sum(1 for p in closed_pnls if p < 0)

                win_rate = (winning_trades / total_trades * 100.0) if total_trades > 0 else 0.0

                if all(p["side"].upper() == "BUY" for p in open_rows):
                    equity = cash + positions_value
                else:
                    equity = cash + positions_value + unrealized_pnl

                total_pnl = equity - initial_capital
                total_pnl_pct = (total_pnl / initial_capital * 100.0) if initial_capital > 0 else 0.0

                return {
                    "initial_capital": initial_capital,
                    "cash": cash,
                    "equity": equity,
                    "positions_value": positions_value,
                    "unrealized_pnl": unrealized_pnl,
                    "realized_pnl": realized_pnl,
                    "total_pnl": total_pnl,
                    "total_pnl_pct": total_pnl_pct,
                    "total_trades": total_trades,
                    "winning_trades": winning_trades,
                    "losing_trades": losing_trades,
                    "win_rate": win_rate,
                    "open_positions_count": len(open_rows),
                }
        except Exception as e:
            return {
                "initial_capital": self.initial_capital,
                "cash": self.initial_capital,
                "equity": self.initial_capital,
                "positions_value": 0.0,
                "unrealized_pnl": 0.0,
                "realized_pnl": 0.0,
                "total_pnl": 0.0,
                "total_pnl_pct": 0.0,
                "total_trades": 0,
                "winning_trades": 0,
                "losing_trades": 0,
                "win_rate": 0.0,
                "open_positions_count": 0,
                "error": str(e),
            }

    def place_order(
        self,
        symbol: str,
        side: str,
        quantity: int,
        price: float,
        stop_loss: float = None,
        target_1: float = None,
        target_2: float = None,
        target_3: float = None,
        grade: str = "A",
        notes: str = "",
    ) -> dict:
        """Place a paper trading order with capital verification and persistent state."""
        symbol = symbol.strip().upper()
        side = side.strip().upper()
        quantity = int(quantity)
        price = float(price)

        if quantity <= 0:
            return {"success": False, "message": "Quantity must be greater than 0."}
        if price <= 0:
            return {"success": False, "message": "Price must be greater than 0."}

        order_cost = price * quantity

        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT cash FROM paper_portfolio WHERE id = 1;")
                port_row = cursor.fetchone()
                current_cash = float(port_row["cash"]) if port_row else self.initial_capital

                if order_cost > current_cash:
                    return {
                        "success": False,
                        "message": f"Insufficient available cash. Required: {format_currency(order_cost)}, Available: {format_currency(current_cash)}",
                    }

                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                # Insert open position
                cursor.execute("""
                    INSERT INTO paper_positions (
                        symbol, side, quantity, entry_price, current_price,
                        stop_loss, target_1, target_2, target_3,
                        pnl, pnl_pct, grade, notes, status, opened_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, 0.0, ?, ?, 'OPEN', ?, ?);
                """, (
                    symbol, side, quantity, price, price,
                    stop_loss, target_1, target_2, target_3,
                    grade, notes, now_str, now_str
                ))
                pos_id = cursor.lastrowid

                # Deduct cash
                new_cash = current_cash - order_cost
                cursor.execute("""
                    UPDATE paper_portfolio
                    SET cash = ?, updated_at = ?
                    WHERE id = 1;
                """, (new_cash, now_str))

                # Snapshot equity
                self._record_equity_snapshot(conn, now_str)
                conn.commit()

                return {
                    "success": True,
                    "order_id": pos_id,
                    "symbol": symbol,
                    "side": side,
                    "quantity": quantity,
                    "price": price,
                    "cost": order_cost,
                    "stop_loss": stop_loss,
                    "target_1": target_1,
                    "opened_at": now_str,
                    "message": f"Successfully placed {side} order for {quantity} {symbol} @ {format_currency(price)}",
                }
        except Exception as e:
            return {"success": False, "message": f"Database error while placing order: {e}"}

    def get_open_positions(self) -> list:
        """Fetch all currently open positions."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT * FROM paper_positions
                    WHERE status = 'OPEN'
                    ORDER BY opened_at DESC;
                """)
                return [dict(row) for row in cursor.fetchall()]
        except Exception:
            return []

    def update_prices(self) -> dict:
        """
        Fetch latest live prices for all open positions using yfinance,
        update unrealized P&L, and save to database.
        """
        positions = self.get_open_positions()
        if not positions:
            return {"success": True, "updated": 0, "message": "No open positions to update."}

        unique_symbols = list(set(p["symbol"] for p in positions))
        price_map = {}

        # Fetch live prices via yfinance
        for sym in unique_symbols:
            try:
                t = yf.Ticker(sym)
                hist = t.history(period="1d")
                if not hist.empty:
                    price_map[sym] = float(hist["Close"].iloc[-1])
                else:
                    fast_info = getattr(t, "fast_info", None)
                    if fast_info and "lastPrice" in fast_info and fast_info["lastPrice"]:
                        price_map[sym] = float(fast_info["lastPrice"])
            except Exception:
                pass

        if not price_map:
            return {"success": False, "updated": 0, "message": "Could not fetch updated prices from yfinance."}

        updated_count = 0
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                for pos in positions:
                    sym = pos["symbol"]
                    if sym in price_map:
                        curr_price = price_map[sym]
                        qty = int(pos["quantity"])
                        entry = float(pos["entry_price"])
                        side = pos["side"].upper()

                        if side == "BUY":
                            pnl = (curr_price - entry) * qty
                            pnl_pct = ((curr_price - entry) / entry) * 100.0 if entry > 0 else 0.0
                        else:
                            pnl = (entry - curr_price) * qty
                            pnl_pct = ((entry - curr_price) / entry) * 100.0 if entry > 0 else 0.0

                        cursor.execute("""
                            UPDATE paper_positions
                            SET current_price = ?, pnl = ?, pnl_pct = ?, updated_at = ?
                            WHERE id = ?;
                        """, (curr_price, pnl, pnl_pct, now_str, pos["id"]))
                        updated_count += 1

                self._record_equity_snapshot(conn, now_str)
                conn.commit()

            return {
                "success": True,
                "updated": updated_count,
                "message": f"Successfully updated market prices for {updated_count} position(s).",
            }
        except Exception as e:
            return {"success": False, "updated": 0, "message": f"Error updating position prices: {e}"}

    def close_position(self, position_id: int, exit_price: float = None, reason: str = "Manual Close") -> dict:
        """Close an individual open position, realize P&L, and return capital to cash."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM paper_positions WHERE id = ? AND status = 'OPEN';", (position_id,))
                pos = cursor.fetchone()

                if not pos:
                    return {"success": False, "message": f"Position #{position_id} not found or already closed."}

                pos = dict(pos)
                symbol = pos["symbol"]
                side = pos["side"].upper()
                qty = int(pos["quantity"])
                entry_price = float(pos["entry_price"])

                # Determine exit price
                if exit_price is None or exit_price <= 0:
                    exit_price = float(pos["current_price"])
                    try:
                        t = yf.Ticker(symbol)
                        hist = t.history(period="1d")
                        if not hist.empty:
                            exit_price = float(hist["Close"].iloc[-1])
                    except Exception:
                        pass

                # Calculate realized P&L
                if side == "BUY":
                    pnl = (exit_price - entry_price) * qty
                    pnl_pct = ((exit_price - entry_price) / entry_price) * 100.0 if entry_price > 0 else 0.0
                    cash_return = (entry_price * qty) + pnl
                else:  # SELL
                    pnl = (entry_price - exit_price) * qty
                    pnl_pct = ((entry_price - exit_price) / entry_price) * 100.0 if entry_price > 0 else 0.0
                    cash_return = (entry_price * qty) + pnl

                # Calculate duration
                now_dt = datetime.now()
                now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
                duration_str = self._calc_duration(pos.get("opened_at", now_str), now_str)

                # Calculate R-multiple
                stop_loss = pos.get("stop_loss")
                r_mult = 0.0
                if stop_loss and stop_loss > 0:
                    risk_per_share = abs(entry_price - float(stop_loss))
                    if risk_per_share > 0:
                        r_mult = round(pnl / (risk_per_share * qty), 2)

                # Insert closed trade
                cursor.execute("""
                    INSERT INTO paper_trades (
                        position_id, symbol, side, quantity, entry_price, exit_price,
                        stop_loss, target_1, pnl, pnl_pct, r_multiple, grade,
                        opened_at, closed_at, duration, exit_reason
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """, (
                    position_id, symbol, side, qty, entry_price, exit_price,
                    stop_loss, pos.get("target_1"), pnl, pnl_pct, r_mult,
                    pos.get("grade", "A"), pos.get("opened_at", now_str),
                    now_str, duration_str, reason
                ))

                # Mark position CLOSED
                cursor.execute("""
                    UPDATE paper_positions
                    SET status = 'CLOSED', current_price = ?, pnl = ?, pnl_pct = ?, updated_at = ?
                    WHERE id = ?;
                """, (exit_price, pnl, pnl_pct, now_str, position_id))

                # Update portfolio cash
                cursor.execute("SELECT cash FROM paper_portfolio WHERE id = 1;")
                port = cursor.fetchone()
                current_cash = float(port["cash"]) if port else self.initial_capital
                updated_cash = max(0.0, current_cash + cash_return)

                cursor.execute("""
                    UPDATE paper_portfolio
                    SET cash = ?, updated_at = ?
                    WHERE id = 1;
                """, (updated_cash, now_str))

                # Snapshot equity
                self._record_equity_snapshot(conn, now_str)
                conn.commit()

                return {
                    "success": True,
                    "symbol": symbol,
                    "side": side,
                    "quantity": qty,
                    "entry_price": entry_price,
                    "exit_price": exit_price,
                    "pnl": pnl,
                    "pnl_pct": pnl_pct,
                    "message": f"Closed #{position_id} {symbol} @ {format_currency(exit_price)} | P&L: {format_currency(pnl)} ({format_pct(pnl_pct)})",
                }
        except Exception as e:
            return {"success": False, "message": f"Error closing position #{position_id}: {e}"}

    def close_all_positions(self) -> dict:
        """Close all open positions in a single batch operation."""
        positions = self.get_open_positions()
        if not positions:
            return {"success": True, "closed_count": 0, "total_pnl": 0.0, "message": "No open positions to close."}

        closed_count = 0
        total_pnl = 0.0

        for pos in positions:
            res = self.close_position(pos["id"], reason="Close All Action")
            if res.get("success"):
                closed_count += 1
                total_pnl += res.get("pnl", 0.0)

        return {
            "success": True,
            "closed_count": closed_count,
            "total_pnl": total_pnl,
            "message": f"Closed {closed_count} position(s). Total Realized P&L: {format_currency(total_pnl)}",
        }

    def get_closed_trades(self) -> pd.DataFrame:
        """Fetch all closed trades as a pandas DataFrame sorted newest first."""
        try:
            with self._get_connection() as conn:
                df = pd.read_sql_query("""
                    SELECT 
                        id, symbol, side, quantity, entry_price, exit_price,
                        pnl, pnl_pct, r_multiple, grade, opened_at, closed_at,
                        duration, exit_reason
                    FROM paper_trades
                    ORDER BY closed_at DESC;
                """, conn)
                return df
        except Exception:
            return pd.DataFrame()

    def get_equity_snapshots(self) -> pd.DataFrame:
        """Fetch equity curve snapshots or synthesize from trade history."""
        try:
            with self._get_connection() as conn:
                df = pd.read_sql_query("""
                    SELECT timestamp, equity, cash, positions_value, realized_pnl, unrealized_pnl
                    FROM paper_equity_snapshots
                    ORDER BY timestamp ASC;
                """, conn)
                if not df.empty and len(df) > 1:
                    df["timestamp"] = pd.to_datetime(df["timestamp"])
                    return df
        except Exception:
            pass

        # If snapshots are sparse, synthesize from trades
        trades_df = self.get_closed_trades()
        now_dt = datetime.now()
        start_dt = now_dt - timedelta(days=7)

        if trades_df.empty:
            return pd.DataFrame([
                {"timestamp": start_dt, "equity": self.initial_capital},
                {"timestamp": now_dt, "equity": self.initial_capital},
            ])

        trades_sorted = trades_df.sort_values(by="closed_at").copy()
        trades_sorted["timestamp"] = pd.to_datetime(trades_sorted["closed_at"])
        trades_sorted["cum_pnl"] = trades_sorted["pnl"].cumsum()
        trades_sorted["equity"] = self.initial_capital + trades_sorted["cum_pnl"]

        initial_row = pd.DataFrame([{"timestamp": trades_sorted["timestamp"].iloc[0] - timedelta(hours=1), "equity": self.initial_capital}])
        synth_df = pd.concat([initial_row, trades_sorted[["timestamp", "equity"]]], ignore_index=True)
        return synth_df

    def get_performance_stats(self) -> dict:
        """Calculate trading performance metrics: Win Rate, Profit Factor, Sharpe, Max DD, etc."""
        df = self.get_closed_trades()
        port = self.get_portfolio()
        initial_cap = port.get("initial_capital", self.initial_capital)

        if df.empty:
            return {
                "total_trades": 0,
                "win_rate": 0.0,
                "profit_factor": 0.0,
                "sharpe_ratio": 0.0,
                "max_drawdown_pct": 0.0,
                "max_drawdown_amount": 0.0,
                "avg_r": 0.0,
                "best_trade_pnl": 0.0,
                "best_trade_pct": 0.0,
                "worst_trade_pnl": 0.0,
                "worst_trade_pct": 0.0,
                "avg_win": 0.0,
                "avg_loss": 0.0,
                "expectancy": 0.0,
                "gross_profit": 0.0,
                "gross_loss": 0.0,
            }

        total_trades = len(df)
        wins = df[df["pnl"] > 0]
        losses = df[df["pnl"] < 0]

        win_rate = (len(wins) / total_trades * 100.0) if total_trades > 0 else 0.0
        gross_profit = float(wins["pnl"].sum()) if not wins.empty else 0.0
        gross_loss = float(abs(losses["pnl"].sum())) if not losses.empty else 0.0

        profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (gross_profit if gross_profit > 0 else 0.0)

        # Sharpe Ratio (annualized based on trade returns)
        returns = df["pnl_pct"] / 100.0
        if len(returns) >= 2 and returns.std() > 0:
            sharpe_ratio = float((returns.mean() / returns.std()) * (252 ** 0.5))
        else:
            sharpe_ratio = 0.0

        # Max Drawdown calculation
        sorted_trades = df.sort_values(by="closed_at")
        cum_equity = [initial_cap] + (initial_cap + sorted_trades["pnl"].cumsum()).tolist()
        peaks = np.maximum.accumulate(cum_equity)
        dds = (peaks - cum_equity) / peaks
        max_dd_pct = float(np.max(dds) * 100.0) if len(dds) > 0 else 0.0
        max_dd_amount = float(np.max(peaks - cum_equity)) if len(cum_equity) > 0 else 0.0

        avg_r = float(df["r_multiple"].mean()) if "r_multiple" in df.columns else 0.0
        best_trade_pnl = float(df["pnl"].max())
        best_trade_pct = float(df["pnl_pct"].max())
        worst_trade_pnl = float(df["pnl"].min())
        worst_trade_pct = float(df["pnl_pct"].min())

        avg_win = float(wins["pnl"].mean()) if not wins.empty else 0.0
        avg_loss = float(abs(losses["pnl"].mean())) if not losses.empty else 0.0

        win_prob = len(wins) / total_trades if total_trades > 0 else 0.0
        loss_prob = len(losses) / total_trades if total_trades > 0 else 0.0
        expectancy = (win_prob * avg_win) - (loss_prob * avg_loss)

        return {
            "total_trades": total_trades,
            "win_rate": win_rate,
            "profit_factor": profit_factor,
            "sharpe_ratio": sharpe_ratio,
            "max_drawdown_pct": max_dd_pct,
            "max_drawdown_amount": max_dd_amount,
            "avg_r": avg_r,
            "best_trade_pnl": best_trade_pnl,
            "best_trade_pct": best_trade_pct,
            "worst_trade_pnl": worst_trade_pnl,
            "worst_trade_pct": worst_trade_pct,
            "avg_win": avg_win,
            "avg_loss": avg_loss,
            "expectancy": expectancy,
            "gross_profit": gross_profit,
            "gross_loss": gross_loss,
        }

    def reset_account(self, capital: float = PAPER_TRADING_CAPITAL):
        """Reset paper trading portfolio, clear open positions and trade history."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM paper_positions;")
                cursor.execute("DELETE FROM paper_trades;")
                cursor.execute("DELETE FROM paper_equity_snapshots;")

                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cursor.execute("""
                    UPDATE paper_portfolio
                    SET initial_capital = ?, cash = ?, updated_at = ?
                    WHERE id = 1;
                """, (capital, capital, now_str))

                cursor.execute("""
                    INSERT INTO paper_equity_snapshots (timestamp, equity, cash, positions_value, realized_pnl, unrealized_pnl)
                    VALUES (?, ?, ?, 0.0, 0.0, 0.0);
                """, (now_str, capital, capital))

                conn.commit()
            return True
        except Exception:
            return False

    def _record_equity_snapshot(self, conn, timestamp_str: str):
        """Internal helper to capture an equity snapshot point."""
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT cash, initial_capital FROM paper_portfolio WHERE id = 1;")
            port = cursor.fetchone()
            cash = float(port["cash"]) if port else self.initial_capital

            cursor.execute("SELECT * FROM paper_positions WHERE status = 'OPEN';")
            open_pos = [dict(r) for r in cursor.fetchall()]

            pos_val = 0.0
            unrealized = 0.0
            for pos in open_pos:
                qty = int(pos["quantity"])
                curr = float(pos["current_price"])
                entry = float(pos["entry_price"])
                side = pos["side"].upper()
                if side == "BUY":
                    pos_val += curr * qty
                    unrealized += (curr - entry) * qty
                else:
                    pos_val += entry * qty
                    unrealized += (entry - curr) * qty

            cursor.execute("SELECT pnl FROM paper_trades;")
            realized = sum(float(r["pnl"]) for r in cursor.fetchall())
            equity = cash + pos_val

            cursor.execute("""
                INSERT INTO paper_equity_snapshots (timestamp, equity, cash, positions_value, realized_pnl, unrealized_pnl)
                VALUES (?, ?, ?, ?, ?, ?);
            """, (timestamp_str, equity, cash, pos_val, realized, unrealized))
        except Exception:
            pass

    def _calc_duration(self, start_str: str, end_str: str) -> str:
        """Helper to format elapsed trade duration."""
        try:
            t1 = datetime.strptime(start_str, "%Y-%m-%d %H:%M:%S")
            t2 = datetime.strptime(end_str, "%Y-%m-%d %H:%M:%S")
            diff = t2 - t1
            total_seconds = int(diff.total_seconds())

            if total_seconds < 60:
                return f"{total_seconds}s"
            minutes = total_seconds // 60
            if minutes < 60:
                return f"{minutes}m"
            hours = minutes // 60
            rem_m = minutes % 60
            if hours < 24:
                return f"{hours}h {rem_m}m"
            days = hours // 24
            rem_h = hours % 24
            return f"{days}d {rem_h}h"
        except Exception:
            return "1d"


# ════════════════════════════════════════════════════════
# AI CONFLUENCE & TECHNICAL TRADE SETUP GENERATOR
# ════════════════════════════════════════════════════════
def fetch_current_ticker_price(symbol: str) -> float:
    """Fetch current market price for a symbol using yfinance or CoreDataFetcher."""
    symbol = symbol.strip().upper()
    if CoreDataFetcher is not None:
        try:
            fetcher = CoreDataFetcher()
            if hasattr(fetcher, "get_price"):
                p = fetcher.get_price(symbol)
                if p and p > 0:
                    return float(p)
        except Exception:
            pass

    try:
        t = yf.Ticker(symbol)
        hist = t.history(period="5d")
        if not hist.empty:
            return round(float(hist["Close"].iloc[-1]), 2)
        fast_info = getattr(t, "fast_info", None)
        if fast_info and "lastPrice" in fast_info and fast_info["lastPrice"]:
            return round(float(fast_info["lastPrice"]), 2)
    except Exception:
        pass
    return 0.0


def calculate_ai_trade_setup(symbol: str, side: str = "BUY") -> dict:
    """
    Use ConfluenceEngine or technical analysis fallback to compute
    suggested Entry, Stop-Loss, Targets (T1, T2, T3), Confluence Score, and Grade.
    """
    symbol = symbol.strip().upper()
    side = side.strip().upper()

    # Try CoreConfluenceEngine if available
    if CoreConfluenceEngine is not None:
        try:
            engine = CoreConfluenceEngine()
            if hasattr(engine, "analyze_symbol"):
                res = engine.analyze_symbol(symbol)
                if res and isinstance(res, dict) and "entry" in res:
                    return res
        except Exception:
            pass

    # High-quality fallback using yfinance technical indicators
    try:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period="3mo")

        if df.empty or len(df) < 14:
            curr = fetch_current_ticker_price(symbol)
            if curr <= 0:
                curr = 1000.0
            atr_est = curr * 0.015
            risk = round(atr_est * 1.5, 2)
            if side == "BUY":
                return {
                    "entry": curr,
                    "stop_loss": round(curr - risk, 2),
                    "target_1": round(curr + (risk * 1.5), 2),
                    "target_2": round(curr + (risk * 2.5), 2),
                    "target_3": round(curr + (risk * 4.0), 2),
                    "atr": round(atr_est, 2),
                    "score": 10,
                    "grade": "A",
                    "reason": "Estimated ATR setup (limited data).",
                }
            else:
                return {
                    "entry": curr,
                    "stop_loss": round(curr + risk, 2),
                    "target_1": round(curr - (risk * 1.5), 2),
                    "target_2": round(curr - (risk * 2.5), 2),
                    "target_3": round(curr - (risk * 4.0), 2),
                    "atr": round(atr_est, 2),
                    "score": 10,
                    "grade": "A",
                    "reason": "Estimated ATR setup (limited data).",
                }

        # Calculate True Range & 14-period ATR
        high = df["High"]
        low = df["Low"]
        prev_close = df["Close"].shift(1)
        tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
        atr_series = tr.rolling(14).mean()
        atr = float(atr_series.iloc[-1]) if not pd.isna(atr_series.iloc[-1]) else float(df["Close"].iloc[-1] * 0.015)

        current_close = float(df["Close"].iloc[-1])
        ema_20 = float(df["Close"].ewm(span=20, adjust=False).mean().iloc[-1])
        ema_50 = float(df["Close"].ewm(span=50, adjust=False).mean().iloc[-1])

        # RSI 14
        delta = df["Close"].diff()
        gain = (delta.where(delta > 0, 0)).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
        rs = gain / loss.replace(0, np.nan)
        rsi_series = 100 - (100 / (1 + rs))
        rsi = float(rsi_series.iloc[-1]) if not pd.isna(rsi_series.iloc[-1]) else 50.0

        # Volume
        vol_sma = float(df["Volume"].rolling(20).mean().iloc[-1]) if "Volume" in df.columns else 1.0
        current_vol = float(df["Volume"].iloc[-1]) if "Volume" in df.columns else 1.0

        # Confluence Scoring (0 to 15 points)
        score = 0
        reasons = []

        # 1. Trend alignment (max 4 pts)
        if side == "BUY":
            if current_close > ema_20:
                score += 2
                reasons.append("Price > 20 EMA")
            if ema_20 > ema_50:
                score += 2
                reasons.append("Bullish Trend Alignment (20 EMA > 50 EMA)")
        else:
            if current_close < ema_20:
                score += 2
                reasons.append("Price < 20 EMA")
            if ema_20 < ema_50:
                score += 2
                reasons.append("Bearish Trend Alignment (20 EMA < 50 EMA)")

        # 2. RSI momentum (max 3 pts)
        if side == "BUY":
            if 42 <= rsi <= 68:
                score += 3
                reasons.append(f"Optimal Bullish RSI ({rsi:.1f})")
            elif rsi < 35:
                score += 2
                reasons.append(f"Oversold Bounce Potential (RSI {rsi:.1f})")
        else:
            if 32 <= rsi <= 58:
                score += 3
                reasons.append(f"Optimal Bearish RSI ({rsi:.1f})")
            elif rsi > 65:
                score += 2
                reasons.append(f"Overbought Reversal Potential (RSI {rsi:.1f})")

        # 3. Volume confirmation (max 3 pts)
        if current_vol >= vol_sma:
            score += 3
            reasons.append("Above-Average Volume Surge")
        else:
            score += 1

        # 4. Volatility / ATR health (max 3 pts)
        atr_pct = (atr / current_close) * 100.0
        if 0.8 <= atr_pct <= 3.5:
            score += 3
            reasons.append("Healthy Volatility Structure")
        else:
            score += 1

        # Base technical setup buffer
        score += 2
        score = min(15, max(3, score))

        if score >= 12:
            grade = "A+"
        elif score >= 10:
            grade = "A"
        elif score >= 7:
            grade = "B"
        else:
            grade = "C"

        risk_buffer = round(atr * 1.5, 2)
        entry_price = round(current_close, 2)

        if side == "BUY":
            stop_loss = round(entry_price - risk_buffer, 2)
            target_1 = round(entry_price + (risk_buffer * 1.5), 2)
            target_2 = round(entry_price + (risk_buffer * 2.5), 2)
            target_3 = round(entry_price + (risk_buffer * 4.0), 2)
        else:
            stop_loss = round(entry_price + risk_buffer, 2)
            target_1 = round(entry_price - (risk_buffer * 1.5), 2)
            target_2 = round(entry_price - (risk_buffer * 2.5), 2)
            target_3 = round(entry_price - (risk_buffer * 4.0), 2)

        reason_text = " | ".join(reasons) if reasons else "Multi-factor ATR & momentum setup."

        return {
            "entry": entry_price,
            "stop_loss": stop_loss,
            "target_1": target_1,
            "target_2": target_2,
            "target_3": target_3,
            "atr": round(atr, 2),
            "score": score,
            "grade": grade,
            "reason": reason_text,
        }
    except Exception as e:
        curr = fetch_current_ticker_price(symbol)
        if curr <= 0:
            curr = 2850.0
        return {
            "entry": curr,
            "stop_loss": round(curr * 0.97, 2) if side == "BUY" else round(curr * 1.03, 2),
            "target_1": round(curr * 1.045, 2) if side == "BUY" else round(curr * 0.955, 2),
            "target_2": round(curr * 1.075, 2) if side == "BUY" else round(curr * 0.925, 2),
            "target_3": round(curr * 1.12, 2) if side == "BUY" else round(curr * 0.88, 2),
            "atr": round(curr * 0.02, 2),
            "score": 9,
            "grade": "B",
            "reason": f"Fallback rule-based sizing ({e})",
        }


# ════════════════════════════════════════════════════════
# STREAMLIT PAGE SETUP & SESSION STATE INITIALIZATION
# ════════════════════════════════════════════════════════
st.set_page_config(
    page_title="Paper Trading | AlgoTrade AI",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Apply global dark styling
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Custom supplemental styling for trading interface
st.markdown("""
<style>
    .trade-card {
        background: linear-gradient(135deg, #1A1D23 0%, #232830 100%);
        border: 1px solid #2D3139;
        border-radius: 12px;
        padding: 20px;
        margin-bottom: 20px;
    }
    .badge-buy {
        background: rgba(0, 212, 170, 0.2);
        color: #00D4AA;
        padding: 3px 10px;
        border-radius: 6px;
        font-weight: 700;
        font-size: 0.85rem;
        border: 1px solid #00D4AA;
    }
    .badge-sell {
        background: rgba(255, 107, 107, 0.2);
        color: #FF6B6B;
        padding: 3px 10px;
        border-radius: 6px;
        font-weight: 700;
        font-size: 0.85rem;
        border: 1px solid #FF6B6B;
    }
    .pnl-positive {
        color: #00D4AA;
        font-weight: 700;
    }
    .pnl-negative {
        color: #FF6B6B;
        font-weight: 700;
    }
    .pos-header {
        color: #8B95A5;
        font-size: 0.8rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
</style>
""", unsafe_allow_html=True)

# Persistent PaperTrader in session_state
if "paper_trader" not in st.session_state:
    st.session_state.paper_trader = LocalPaperTrader(db_path=DB_PATH, initial_capital=PAPER_TRADING_CAPITAL)

paper_trader: LocalPaperTrader = st.session_state.paper_trader


# ════════════════════════════════════════════════════════
# SIDEBAR CONTROLS & SYSTEM NOTIFICATIONS
# ════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown("### 💼 Paper Account")
    portfolio_data = paper_trader.get_portfolio()

    st.markdown(f"""
    <div style="background: #151921; border: 1px solid #2D3139; border-radius: 10px; padding: 14px; margin-bottom: 15px;">
        <div style="color: #8B95A5; font-size: 0.8rem; text-transform: uppercase;">Simulated Account</div>
        <div style="color: #FAFAFA; font-weight: 700; font-size: 1.1rem; margin-top: 2px;">#PT-ALGO-DEMO</div>
        <hr style="border: 0; border-top: 1px solid #2D3139; margin: 10px 0;">
        <div style="display: flex; justify-content: space-between; font-size: 0.85rem;">
            <span style="color: #8B95A5;">Initial Capital:</span>
            <span style="color: #FAFAFA; font-weight: 600;">{format_currency(portfolio_data['initial_capital'])}</span>
        </div>
        <div style="display: flex; justify-content: space-between; font-size: 0.85rem; margin-top: 4px;">
            <span style="color: #8B95A5;">Available Cash:</span>
            <span style="color: #00D4AA; font-weight: 600;">{format_currency(portfolio_data['cash'])}</span>
        </div>
        <div style="display: flex; justify-content: space-between; font-size: 0.85rem; margin-top: 4px;">
            <span style="color: #8B95A5;">Commission:</span>
            <span style="color: #FAFAFA;">0.03% (Standard)</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Core Module Import Status Notice
    missing_core = [mod for mod, loaded in CORE_IMPORT_STATUS.items() if not loaded]
    if missing_core:
        for mod in missing_core:
            st.warning(f"⚠️ `{mod}` not found. Standalone paper trading engine active.")

    # Reset Paper Account Controls
    with st.expander("⚙️ Account Management", expanded=False):
        st.write("Reset your demo portfolio back to the initial starting capital:")
        confirm_reset = st.checkbox("Confirm wipe all positions & trades")
        if st.button("🔄 Reset Portfolio", disabled=not confirm_reset):
            paper_trader.reset_account(PAPER_TRADING_CAPITAL)
            st.success("Account reset to ₹10,00,000 successfully!")
            st.rerun()


# ════════════════════════════════════════════════════════
# HEADER & PAGE TITLE
# ════════════════════════════════════════════════════════
st.markdown("""
<div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px;">
    <div>
        <h1 style="margin: 0; color: #FAFAFA; font-weight: 800; font-size: 2.2rem; display: flex; align-items: center; gap: 10px;">
            💰 Paper Trading
        </h1>
        <p style="margin: 4px 0 0 0; color: #8B95A5; font-size: 0.95rem;">
            Execute simulated algorithmic & discretionary orders in real time without financial risk.
        </p>
    </div>
</div>
""", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════
# SECTION 1: PORTFOLIO METRICS ROW (4 METRIC CARDS)
# ════════════════════════════════════════════════════════
portfolio = paper_trader.get_portfolio()
open_positions = paper_trader.get_open_positions()

col_cap, col_pnl, col_win, col_trades = st.columns(4)

with col_cap:
    st.metric(
        label="Capital",
        value=format_currency(portfolio["equity"]),
        delta=f"Cash: {format_currency(portfolio['cash'])}",
        delta_color="off",
    )

with col_pnl:
    total_pnl = portfolio["total_pnl"]
    pnl_sign = "+" if total_pnl >= 0 else ""
    st.metric(
        label="P&L",
        value=f"{pnl_sign}{format_currency(total_pnl)}",
        delta=f"{pnl_sign}{portfolio['total_pnl_pct']:.2f}%",
        delta_color="normal",
    )

with col_win:
    st.metric(
        label="Win Rate",
        value=f"{portfolio['win_rate']:.1f}%",
        delta=f"{portfolio['winning_trades']}W / {portfolio['losing_trades']}L",
        delta_color="off",
    )

with col_trades:
    st.metric(
        label="Trades",
        value=str(portfolio["total_trades"]),
        delta=f"{len(open_positions)} Open",
        delta_color="off",
    )

st.markdown("<div style='margin-bottom: 25px;'></div>", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════
# SECTION 2: TABS INTERFACE
# ════════════════════════════════════════════════════════
tab_place, tab_positions, tab_history, tab_stats = st.tabs([
    "Place Trade",
    "Open Positions",
    "History",
    "Stats",
])


# ════════════════════════════════════════════════════════
# TAB 1: PLACE TRADE
# ════════════════════════════════════════════════════════
with tab_place:
    st.markdown("### 📝 Place Paper Order")

    # State management for order form fields
    if "pt_symbol" not in st.session_state:
        st.session_state.pt_symbol = "RELIANCE.NS"
    if "pt_side" not in st.session_state:
        st.session_state.pt_side = "BUY"
    if "pt_qty" not in st.session_state:
        st.session_state.pt_qty = 10
    if "pt_price" not in st.session_state:
        st.session_state.pt_price = 2850.00
    if "pt_sl" not in st.session_state:
        st.session_state.pt_sl = 2762.50
    if "pt_t1" not in st.session_state:
        st.session_state.pt_t1 = 2981.00
    if "pt_t2" not in st.session_state:
        st.session_state.pt_t2 = 3068.75
    if "pt_t3" not in st.session_state:
        st.session_state.pt_t3 = 3200.00
    if "pt_grade" not in st.session_state:
        st.session_state.pt_grade = "A"

    # Layout for Inputs
    col_input_1, col_input_2 = st.columns([2, 1])

    with col_input_1:
        # Stock symbol input with auto-complete from watchlist or manual text
        quick_symbols = DEFAULT_WATCHLIST_INDIA + ["AAPL", "MSFT", "NVDA", "BTC-USD"]
        selected_preset = st.selectbox(
            "Quick Select Watchlist Symbol (or type custom symbol below):",
            options=["-- Custom Symbol --"] + quick_symbols,
            index=quick_symbols.index(st.session_state.pt_symbol) + 1 if st.session_state.pt_symbol in quick_symbols else 0,
        )

        default_sym = selected_preset if selected_preset != "-- Custom Symbol --" else st.session_state.pt_symbol
        symbol_input = st.text_input("Stock Symbol:", value=default_sym).strip().upper()
        st.session_state.pt_symbol = symbol_input

    with col_input_2:
        side_input = st.radio(
            "Order Side:",
            options=["BUY", "SELL"],
            horizontal=True,
            index=0 if st.session_state.pt_side == "BUY" else 1,
        )
        st.session_state.pt_side = side_input

    # Row 2: Quantity and Price Inputs + Live Fetch
    col_qty, col_price, col_fetch_price = st.columns([1, 1.5, 1])

    with col_qty:
        quantity_input = st.number_input(
            "Quantity:",
            min_value=1,
            max_value=100000,
            value=int(st.session_state.pt_qty),
            step=1,
        )
        st.session_state.pt_qty = quantity_input

    with col_price:
        price_input = st.number_input(
            "Price (₹):",
            min_value=0.05,
            value=float(st.session_state.pt_price),
            step=0.50,
            format="%.2f",
        )
        st.session_state.pt_price = price_input

    with col_fetch_price:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if st.button("⚡ Fetch Live Price"):
            with st.spinner(f"Fetching market price for {symbol_input}..."):
                live_p = fetch_current_ticker_price(symbol_input)
                if live_p > 0:
                    st.session_state.pt_price = live_p
                    if side_input == "BUY":
                        st.session_state.pt_sl = round(live_p * 0.97, 2)
                        st.session_state.pt_t1 = round(live_p * 1.045, 2)
                        st.session_state.pt_t2 = round(live_p * 1.075, 2)
                        st.session_state.pt_t3 = round(live_p * 1.12, 2)
                    else:
                        st.session_state.pt_sl = round(live_p * 1.03, 2)
                        st.session_state.pt_t1 = round(live_p * 0.955, 2)
                        st.session_state.pt_t2 = round(live_p * 0.925, 2)
                        st.session_state.pt_t3 = round(live_p * 0.88, 2)
                    st.success(f"Updated live price: {format_currency(live_p)}")
                    st.rerun()
                else:
                    st.warning(f"Could not retrieve live price for {symbol_input}. Please enter manually.")

    # Row 3: Stop-loss and Targets (T1, T2, T3)
    col_sl, col_t1, col_t2, col_t3 = st.columns(4)

    with col_sl:
        sl_input = st.number_input(
            "Stop Loss:",
            min_value=0.01,
            value=float(st.session_state.pt_sl),
            step=0.50,
            format="%.2f",
        )
        st.session_state.pt_sl = sl_input

    with col_t1:
        t1_input = st.number_input(
            "Target 1 (T1):",
            min_value=0.01,
            value=float(st.session_state.pt_t1),
            step=0.50,
            format="%.2f",
        )
        st.session_state.pt_t1 = t1_input

    with col_t2:
        t2_input = st.number_input(
            "Target 2 (T2) [Optional]:",
            min_value=0.0,
            value=float(st.session_state.pt_t2),
            step=0.50,
            format="%.2f",
        )
        st.session_state.pt_t2 = t2_input

    with col_t3:
        t3_input = st.number_input(
            "Target 3 (T3) [Optional]:",
            min_value=0.0,
            value=float(st.session_state.pt_t3),
            step=0.50,
            format="%.2f",
        )
        st.session_state.pt_t3 = t3_input

    # ════════════════════════════════════════════════════════
    # RISK CALCULATOR & REWARD-TO-RISK ANALYSIS
    # ════════════════════════════════════════════════════════
    curr_capital = portfolio["cash"]
    pos_value = price_input * quantity_input

    if side_input == "BUY":
        risk_per_share = max(0.0, price_input - sl_input)
        reward_per_share = max(0.0, t1_input - price_input)
    else:  # SELL
        risk_per_share = max(0.0, sl_input - price_input)
        reward_per_share = max(0.0, price_input - t1_input)

    total_risk_amount = risk_per_share * quantity_input
    risk_pct_capital = (total_risk_amount / portfolio["equity"] * 100.0) if portfolio["equity"] > 0 else 0.0
    total_reward_amount = reward_per_share * quantity_input
    rr_ratio = (reward_per_share / risk_per_share) if risk_per_share > 0 else 0.0

    # Risk status badge & color
    if risk_pct_capital <= 2.0:
        risk_status = "🟢 Safe Risk (< 2% rule)"
        border_col = "#00D4AA"
    elif risk_pct_capital <= 5.0:
        risk_status = "🟡 Moderate Risk (2% - 5%)"
        border_col = "#FFD93D"
    else:
        risk_status = "🔴 High Risk (> 5% max exposure)"
        border_col = "#FF6B6B"

    st.markdown(f"""
    <div style="background: #151921; border-left: 4px solid {border_col}; border-radius: 8px; padding: 14px 18px; margin: 16px 0;">
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;">
            <div>
                <span style="color: #8B95A5; font-size: 0.9rem;">Risk:</span>
                <strong style="color: #FAFAFA; font-size: 1.05rem; margin-left: 5px;">{format_currency(total_risk_amount)}</strong>
                <span style="color: #8B95A5; font-size: 0.85rem;">({risk_pct_capital:.2f}%)</span>
            </div>
            <div>
                <span style="color: #8B95A5; font-size: 0.9rem;">R:R:</span>
                <strong style="color: #00D4AA; font-size: 1.05rem; margin-left: 5px;">1 : {rr_ratio:.2f}</strong>
            </div>
            <div>
                <span style="color: #8B95A5; font-size: 0.9rem;">Target 1 Reward:</span>
                <strong style="color: #FAFAFA; font-size: 1.05rem; margin-left: 5px;">{format_currency(total_reward_amount)}</strong>
            </div>
            <div>
                <span style="color: #8B95A5; font-size: 0.9rem;">Position Value:</span>
                <strong style="color: #FAFAFA; font-size: 1.05rem; margin-left: 5px;">{format_currency(pos_value)}</strong>
            </div>
            <div>
                <span style="font-size: 0.85rem; font-weight: 600;">{risk_status}</span>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ════════════════════════════════════════════════════════
    # ACTION BUTTONS: PLACE ORDER & AUTO-CALCULATE FROM AI
    # ════════════════════════════════════════════════════════
    col_btn_place, col_btn_ai = st.columns([1, 1])

    with col_btn_ai:
        if st.button("🤖 Auto-Calculate from AI", use_container_width=True):
            with st.spinner(f"Analyzing {symbol_input} with AI Confluence Engine..."):
                setup = calculate_ai_trade_setup(symbol_input, side_input)
                st.session_state.pt_price = setup["entry"]
                st.session_state.pt_sl = setup["stop_loss"]
                st.session_state.pt_t1 = setup["target_1"]
                st.session_state.pt_t2 = setup["target_2"]
                st.session_state.pt_t3 = setup["target_3"]
                st.session_state.pt_grade = setup["grade"]
                st.session_state.ai_calc_details = setup
                st.success(f"AI Setup generated for {symbol_input}! Grade: {setup['grade']} | Confluence: {setup['score']}/15")
                st.rerun()

    with col_btn_place:
        order_btn_label = f"🟢 Place {side_input} Order" if side_input == "BUY" else f"🔴 Place {side_input} Order"
        if st.button(order_btn_label, use_container_width=True):
            # Input validations
            if not symbol_input:
                st.error("Please enter a valid stock symbol.")
            elif quantity_input <= 0:
                st.error("Quantity must be greater than 0.")
            elif price_input <= 0:
                st.error("Price must be greater than 0.")
            elif side_input == "BUY" and sl_input >= price_input:
                st.error("For a BUY trade, Stop-Loss must be lower than the Entry Price.")
            elif side_input == "BUY" and t1_input <= price_input:
                st.error("For a BUY trade, Target 1 must be higher than the Entry Price.")
            elif side_input == "SELL" and sl_input <= price_input:
                st.error("For a SELL trade, Stop-Loss must be higher than the Entry Price.")
            elif side_input == "SELL" and t1_input >= price_input:
                st.error("For a SELL trade, Target 1 must be lower than the Entry Price.")
            else:
                # Execute order in paper trader
                res = paper_trader.place_order(
                    symbol=symbol_input,
                    side=side_input,
                    quantity=quantity_input,
                    price=price_input,
                    stop_loss=sl_input,
                    target_1=t1_input,
                    target_2=t2_input if t2_input > 0 else None,
                    target_3=t3_input if t3_input > 0 else None,
                    grade=st.session_state.get("pt_grade", "A"),
                    notes=f"R:R = 1:{rr_ratio:.2f}",
                )

                if res.get("success"):
                    st.success(f"""
                    **✅ Order Placed Successfully!**
                    - **Order ID:** #{res.get('order_id')}
                    - **Symbol:** `{symbol_input}` ({side_input})
                    - **Quantity:** {quantity_input} @ {format_currency(price_input)} (Total: {format_currency(pos_value)})
                    - **Stop Loss:** {format_currency(sl_input)} | **Target 1:** {format_currency(t1_input)}
                    - **Executed At:** {res.get('opened_at')}
                    """)
                else:
                    st.error(res.get("message", "Failed to place order."))

    # Show AI Confluence breakdown card if generated
    if "ai_calc_details" in st.session_state and st.session_state.ai_calc_details:
        ai_data = st.session_state.ai_calc_details
        st.markdown("<div style='margin-top: 15px;'></div>", unsafe_allow_html=True)
        with st.expander("🔍 AI Confluence Analysis Details", expanded=True):
            col_ai_score, col_ai_notes = st.columns([1, 2])
            with col_ai_score:
                st.markdown(f"**Confluence Grade:** {grade_badge(ai_data['grade'])}", unsafe_allow_html=True)
                st.markdown(f"**Confluence Score:** {ai_data['score']}/15")
                st.markdown(score_bar(ai_data["score"], 15), unsafe_allow_html=True)
            with col_ai_notes:
                st.markdown(f"**ATR Volatility:** ₹{ai_data.get('atr', 0):.2f}")
                st.markdown(f"**Setup Rationale:** {ai_data.get('reason', 'N/A')}")
                st.caption(f"Suggested Targets: T1 = ₹{ai_data.get('target_1'):.2f} | T2 = ₹{ai_data.get('target_2'):.2f} | T3 = ₹{ai_data.get('target_3'):.2f}")


# ════════════════════════════════════════════════════════
# TAB 2: OPEN POSITIONS
# ════════════════════════════════════════════════════════
with tab_positions:
    st.markdown("### 📊 Active Open Positions")

    # Control action buttons
    col_pos_btn1, col_pos_btn2, col_pos_spacer = st.columns([1.2, 1.2, 2.6])

    with col_pos_btn1:
        if st.button("🔄 Update Prices", use_container_width=True):
            with st.spinner("Fetching latest live market prices via yfinance..."):
                up_res = paper_trader.update_prices()
                if up_res.get("success"):
                    st.toast(up_res.get("message", "Prices updated!"))
                    st.rerun()
                else:
                    st.warning(up_res.get("message", "Could not update prices."))

    with col_pos_btn2:
        if st.button("🚨 Close All", use_container_width=True, disabled=len(open_positions) == 0):
            with st.spinner("Closing all active positions..."):
                close_res = paper_trader.close_all_positions()
                if close_res.get("success"):
                    st.success(close_res.get("message"))
                    st.rerun()
                else:
                    st.error("Error closing positions.")

    # Refresh open positions data
    current_open_positions = paper_trader.get_open_positions()

    if not current_open_positions:
        st.markdown("""
        <div style="background: #151921; border: 1px dashed #2D3139; border-radius: 12px; padding: 40px; text-align: center; margin-top: 20px;">
            <h3 style="color: #8B95A5; margin-bottom: 8px;">📭 No Open Positions</h3>
            <p style="color: #6C757D; margin: 0;">Use the <strong>Place Trade</strong> tab to execute your next simulated trade.</p>
        </div>
        """, unsafe_allow_html=True)
    else:
        # Summary bar for open positions
        total_open_unrealized = sum(float(p["pnl"]) for p in current_open_positions)
        unrealized_color = "#00D4AA" if total_open_unrealized >= 0 else "#FF6B6B"
        sign = "+" if total_open_unrealized >= 0 else ""

        st.markdown(f"""
        <div style="display: flex; justify-content: space-between; align-items: center; background: #1A1D23; border: 1px solid #2D3139; border-radius: 8px; padding: 10px 16px; margin: 15px 0;">
            <span style="color: #8B95A5; font-size: 0.9rem;">Open Positions: <strong style="color: #FAFAFA;">{len(current_open_positions)}</strong></span>
            <span style="color: #8B95A5; font-size: 0.9rem;">Total Unrealized P&L: <strong style="color: {unrealized_color}; font-size: 1.05rem;">{sign}{format_currency(total_open_unrealized)}</strong></span>
        </div>
        """, unsafe_allow_html=True)

        # Table Header
        h_sym, h_qty, h_entry, h_curr, h_pnl, h_pnl_pct, h_action = st.columns([1.5, 0.8, 1.2, 1.2, 1.2, 1.2, 1.0])
        with h_sym:
            st.markdown("<span class='pos-header'>Symbol</span>", unsafe_allow_html=True)
        with h_qty:
            st.markdown("<span class='pos-header'>Qty</span>", unsafe_allow_html=True)
        with h_entry:
            st.markdown("<span class='pos-header'>Entry</span>", unsafe_allow_html=True)
        with h_curr:
            st.markdown("<span class='pos-header'>Current</span>", unsafe_allow_html=True)
        with h_pnl:
            st.markdown("<span class='pos-header'>P&L</span>", unsafe_allow_html=True)
        with h_pnl_pct:
            st.markdown("<span class='pos-header'>P&L %</span>", unsafe_allow_html=True)
        with h_action:
            st.markdown("<span class='pos-header'>Close</span>", unsafe_allow_html=True)

        st.markdown("<hr style='border: 0; border-top: 1px solid #2D3139; margin: 6px 0 12px 0;'>", unsafe_allow_html=True)

        # Interactive Positions Table with Individual Close Buttons
        for pos in current_open_positions:
            pos_id = pos["id"]
            sym = pos["symbol"]
            side = pos["side"].upper()
            qty = int(pos["quantity"])
            entry_p = float(pos["entry_price"])
            curr_p = float(pos["current_price"])
            pnl_val = float(pos["pnl"])
            pnl_pct_val = float(pos["pnl_pct"])
            sl_val = pos.get("stop_loss")
            t1_val = pos.get("target_1")

            pnl_class = "pnl-positive" if pnl_val >= 0 else "pnl-negative"
            pnl_sign_str = "+" if pnl_val >= 0 else ""
            badge_class = "badge-buy" if side == "BUY" else "badge-sell"

            with st.container():
                c_sym, c_qty, c_entry, c_curr, c_pnl, c_pnl_pct, c_action = st.columns([1.5, 0.8, 1.2, 1.2, 1.2, 1.2, 1.0])

                with c_sym:
                    st.markdown(f"**{sym}** <span class='{badge_class}'>{side}</span>", unsafe_allow_html=True)
                    st.caption(f"SL: ₹{sl_val:.2f} | T1: ₹{t1_val:.2f}" if sl_val and t1_val else "Discretionary")

                with c_qty:
                    st.markdown(f"<span style='color: #FAFAFA; font-weight: 600;'>{qty}</span>", unsafe_allow_html=True)

                with c_entry:
                    st.markdown(f"<span style='color: #FAFAFA;'>{format_currency(entry_p)}</span>", unsafe_allow_html=True)

                with c_curr:
                    st.markdown(f"<span style='color: #FAFAFA; font-weight: 600;'>{format_currency(curr_p)}</span>", unsafe_allow_html=True)

                with c_pnl:
                    st.markdown(f"<span class='{pnl_class}'>{pnl_sign_str}{format_currency(pnl_val)}</span>", unsafe_allow_html=True)

                with c_pnl_pct:
                    st.markdown(f"<span class='{pnl_class}'>{format_pct(pnl_pct_val)}</span>", unsafe_allow_html=True)

                with c_action:
                    if st.button("✕", key=f"close_pos_{pos_id}", use_container_width=True, help=f"Close {sym} position"):
                        close_res = paper_trader.close_position(pos_id, exit_price=curr_p)
                        if close_res.get("success"):
                            st.success(close_res.get("message"))
                            st.rerun()
                        else:
                            st.error(close_res.get("message"))

                st.markdown("<hr style='border: 0; border-top: 1px solid #1E2229; margin: 8px 0;'>", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════
# TAB 3: HISTORY
# ════════════════════════════════════════════════════════
with tab_history:
    st.markdown("### 📜 Closed Trade History")

    history_df = paper_trader.get_closed_trades()

    if history_df.empty:
        st.markdown("""
        <div style="background: #151921; border: 1px dashed #2D3139; border-radius: 12px; padding: 40px; text-align: center; margin-top: 20px;">
            <h3 style="color: #8B95A5; margin-bottom: 8px;">No Closed Trades Recorded Yet</h3>
            <p style="color: #6C757D; margin: 0;">When you close open positions, their audited execution history and P&L metrics will appear here.</p>
        </div>
        """, unsafe_allow_html=True)
    else:
        # History filter & search
        col_hist_filter, col_hist_export = st.columns([3, 1])

        with col_hist_filter:
            search_sym = st.text_input("🔍 Filter by Symbol:", "").strip().upper()
            if search_sym:
                history_df = history_df[history_df["symbol"].str.contains(search_sym, na=False)]

        with col_hist_export:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            csv_data = history_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="📥 Export CSV",
                data=csv_data,
                file_name=f"algotrade_history_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                mime="text/csv",
                use_container_width=True,
            )

        # Performance summary cards for history
        total_realized_history = history_df["pnl"].sum()
        win_count = len(history_df[history_df["pnl"] > 0])
        loss_count = len(history_df[history_df["pnl"] < 0])
        win_rate_hist = (win_count / len(history_df) * 100.0) if len(history_df) > 0 else 0.0

        pnl_badge_col = "#00D4AA" if total_realized_history >= 0 else "#FF6B6B"
        sign_hist = "+" if total_realized_history >= 0 else ""

        st.markdown(f"""
        <div style="display: flex; gap: 20px; background: #151921; border: 1px solid #2D3139; border-radius: 10px; padding: 12px 18px; margin-bottom: 15px; flex-wrap: wrap;">
            <div>
                <span style="color: #8B95A5; font-size: 0.85rem;">Total Closed:</span>
                <strong style="color: #FAFAFA; font-size: 1rem; margin-left: 5px;">{len(history_df)}</strong>
            </div>
            <div>
                <span style="color: #8B95A5; font-size: 0.85rem;">Realized P&L:</span>
                <strong style="color: {pnl_badge_col}; font-size: 1rem; margin-left: 5px;">{sign_hist}{format_currency(total_realized_history)}</strong>
            </div>
            <div>
                <span style="color: #8B95A5; font-size: 0.85rem;">Win Rate:</span>
                <strong style="color: #FAFAFA; font-size: 1rem; margin-left: 5px;">{win_rate_hist:.1f}% ({win_count}W - {loss_count}L)</strong>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Format dataframe columns for display in exact requested order:
        # Symbol, Side, Entry, Exit, Qty, P&L, P&L%, Duration, Grade
        display_df = history_df.copy()
        display_df["Entry"] = display_df["entry_price"].apply(lambda v: f"₹{v:,.2f}")
        display_df["Exit"] = display_df["exit_price"].apply(lambda v: f"₹{v:,.2f}")
        display_df["P&L"] = display_df["pnl"].apply(lambda v: f"{'🟢 +' if v >= 0 else '🔴 -'}₹{abs(v):,.2f}")
        display_df["P&L %"] = display_df["pnl_pct"].apply(lambda v: format_pct(v))

        cols_to_show = [
            "symbol", "side", "Entry", "Exit", "quantity",
            "P&L", "P&L %", "duration", "grade", "closed_at"
        ]
        cols_to_show = [c for c in cols_to_show if c in display_df.columns]

        rename_map = {
            "symbol": "Symbol",
            "side": "Side",
            "quantity": "Qty",
            "duration": "Duration",
            "grade": "Grade",
            "closed_at": "Closed Date",
        }
        final_table = display_df[cols_to_show].rename(columns=rename_map)

        st.dataframe(
            final_table,
            use_container_width=True,
            hide_index=True,
        )


# ════════════════════════════════════════════════════════
# TAB 4: STATS & ANALYTICS
# ════════════════════════════════════════════════════════
with tab_stats:
    st.markdown("### 📈 Performance Statistics & Equity Curve")

    stats = paper_trader.get_performance_stats()
    equity_df = paper_trader.get_equity_snapshots()

    # 1. Equity Curve Plotly Line Chart
    fig_equity = go.Figure()

    if not equity_df.empty:
        fig_equity.add_trace(go.Scatter(
            x=equity_df["timestamp"],
            y=equity_df["equity"],
            mode="lines+markers",
            name="Portfolio Equity",
            line=dict(color="#00D4AA", width=3),
            fill="tozeroy",
            fillcolor="rgba(0, 212, 170, 0.08)",
            hovertemplate="<b>Date:</b> %{x}<br><b>Equity:</b> ₹%{y:,.2f}<extra></extra>",
        ))

        # Benchmark / Initial Capital Line
        init_cap = portfolio["initial_capital"]
        fig_equity.add_trace(go.Scatter(
            x=[equity_df["timestamp"].iloc[0], equity_df["timestamp"].iloc[-1]],
            y=[init_cap, init_cap],
            mode="lines",
            name="Starting Capital",
            line=dict(color="#8B95A5", width=1.5, dash="dash"),
            hoverinfo="skip",
        ))

    fig_equity.update_layout(
        title="<b>Portfolio Equity Curve</b>",
        title_font=dict(size=16, color="#FAFAFA"),
        paper_bgcolor="#1A1D23",
        plot_bgcolor="#1A1D23",
        xaxis=dict(
            gridcolor="#2D3139",
            zerolinecolor="#2D3139",
            color="#8B95A5",
            showline=True,
            linecolor="#2D3139",
        ),
        yaxis=dict(
            gridcolor="#2D3139",
            zerolinecolor="#2D3139",
            color="#8B95A5",
            tickprefix="₹",
            showline=True,
            linecolor="#2D3139",
        ),
        margin=dict(l=20, r=20, t=50, b=20),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            font=dict(color="#8B95A5"),
        ),
        height=380,
    )

    st.plotly_chart(fig_equity, use_container_width=True)

    # 2. Key Performance Indicators Row
    st.markdown("#### 🏆 Performance Metrics")
    m1, m2, m3, m4, m5, m6 = st.columns(6)

    with m1:
        st.metric("Win Rate", f"{stats['win_rate']:.1f}%")
    with m2:
        pf_display = f"{stats['profit_factor']:.2f}" if stats['profit_factor'] < 100 else "∞"
        st.metric("Profit Factor", pf_display)
    with m3:
        st.metric("Sharpe Ratio", f"{stats['sharpe_ratio']:.2f}")
    with m4:
        st.metric("Max Drawdown", f"{stats['max_drawdown_pct']:.2f}%", delta=f"-{format_currency(stats['max_drawdown_amount'])}", delta_color="inverse")
    with m5:
        st.metric("Avg R", f"{stats['avg_r']:.2f}R")
    with m6:
        st.metric("Total Trades", str(stats["total_trades"]))

    # Additional deep-dive metrics
    st.markdown("<div style='margin-top: 15px;'></div>", unsafe_allow_html=True)
    d1, d2, d3, d4 = st.columns(4)

    with d1:
        st.markdown(f"""
        <div style="background: #151921; border: 1px solid #2D3139; border-radius: 8px; padding: 14px;">
            <div style="color: #8B95A5; font-size: 0.8rem; text-transform: uppercase;">Best Trade</div>
            <div style="color: #00D4AA; font-weight: 700; font-size: 1.2rem; margin-top: 4px;">
                {'+' if stats['best_trade_pnl'] >= 0 else ''}{format_currency(stats['best_trade_pnl'])}
            </div>
            <div style="color: #8B95A5; font-size: 0.8rem;">({format_pct(stats['best_trade_pct'])})</div>
        </div>
        """, unsafe_allow_html=True)

    with d2:
        st.markdown(f"""
        <div style="background: #151921; border: 1px solid #2D3139; border-radius: 8px; padding: 14px;">
            <div style="color: #8B95A5; font-size: 0.8rem; text-transform: uppercase;">Worst Trade</div>
            <div style="color: #FF6B6B; font-weight: 700; font-size: 1.2rem; margin-top: 4px;">
                {format_currency(stats['worst_trade_pnl'])}
            </div>
            <div style="color: #8B95A5; font-size: 0.8rem;">({format_pct(stats['worst_trade_pct'])})</div>
        </div>
        """, unsafe_allow_html=True)

    with d3:
        st.markdown(f"""
        <div style="background: #151921; border: 1px solid #2D3139; border-radius: 8px; padding: 14px;">
            <div style="color: #8B95A5; font-size: 0.8rem; text-transform: uppercase;">Avg Win / Loss</div>
            <div style="color: #FAFAFA; font-weight: 700; font-size: 1.2rem; margin-top: 4px;">
                <span style="color: #00D4AA;">{format_currency(stats['avg_win'])}</span> / 
                <span style="color: #FF6B6B;">{format_currency(stats['avg_loss'])}</span>
            </div>
            <div style="color: #8B95A5; font-size: 0.8rem;">Win/Loss Expectancy: {format_currency(stats['expectancy'])}</div>
        </div>
        """, unsafe_allow_html=True)

    with d4:
        st.markdown(f"""
        <div style="background: #151921; border: 1px solid #2D3139; border-radius: 8px; padding: 14px;">
            <div style="color: #8B95A5; font-size: 0.8rem; text-transform: uppercase;">Gross Profit / Loss</div>
            <div style="color: #FAFAFA; font-weight: 700; font-size: 1.2rem; margin-top: 4px;">
                <span style="color: #00D4AA;">+{format_currency(stats['gross_profit'])}</span> / 
                <span style="color: #FF6B6B;">-{format_currency(stats['gross_loss'])}</span>
            </div>
            <div style="color: #8B95A5; font-size: 0.8rem;">Profit Factor: {stats['profit_factor']:.2f}</div>
        </div>
        """, unsafe_allow_html=True)

    # 3. Monthly Returns Heatmap / Bar Chart
    trades_for_monthly = paper_trader.get_closed_trades()
    if not trades_for_monthly.empty and "closed_at" in trades_for_monthly.columns:
        st.markdown("<div style='margin-top: 25px;'></div>", unsafe_allow_html=True)
        st.markdown("#### 📅 Monthly Performance Breakdown")

        try:
            trades_for_monthly["month"] = pd.to_datetime(trades_for_monthly["closed_at"]).dt.strftime("%Y-%m")
            monthly_summary = trades_for_monthly.groupby("month").agg(
                trades_count=("id", "count"),
                net_pnl=("pnl", "sum"),
                avg_return=("pnl_pct", "mean"),
            ).reset_index()

            monthly_summary["return_pct"] = (monthly_summary["net_pnl"] / portfolio["initial_capital"]) * 100.0
            colors = ["#00D4AA" if v >= 0 else "#FF6B6B" for v in monthly_summary["net_pnl"]]

            fig_monthly = go.Figure()
            fig_monthly.add_trace(go.Bar(
                x=monthly_summary["month"],
                y=monthly_summary["net_pnl"],
                marker_color=colors,
                hovertemplate="<b>Month:</b> %{x}<br><b>Net P&L:</b> ₹%{y:,.2f}<extra></extra>",
            ))

            fig_monthly.update_layout(
                title="<b>Monthly Net Realized P&L</b>",
                title_font=dict(size=14, color="#FAFAFA"),
                paper_bgcolor="#1A1D23",
                plot_bgcolor="#1A1D23",
                xaxis=dict(color="#8B95A5", gridcolor="#2D3139"),
                yaxis=dict(color="#8B95A5", gridcolor="#2D3139", tickprefix="₹"),
                margin=dict(l=20, r=20, t=40, b=20),
                height=280,
            )

            st.plotly_chart(fig_monthly, use_container_width=True)
        except Exception:
            pass
