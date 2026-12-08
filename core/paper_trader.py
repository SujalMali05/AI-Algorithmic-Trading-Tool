"""
AlgoTrade AI - Paper Trading Engine
Simulates real trading with virtual money using SQLite persistence.
Tracks all orders, positions, and portfolio performance metrics.
"""

import sqlite3
import json
import os
import math
import re
import threading
from contextlib import contextmanager
from datetime import datetime, date
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Tuple, Any
from enum import Enum
import pandas as pd


# ════════════════════════════════════════════════════════
# ENUMS
# ════════════════════════════════════════════════════════

class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP_LOSS = "STOP_LOSS"
    STOP_LIMIT = "STOP_LIMIT"


class OrderSide(Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(Enum):
    PENDING = "PENDING"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


class PositionStatus(Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    PARTIALLY_CLOSED = "PARTIALLY_CLOSED"


# ════════════════════════════════════════════════════════
# DATACLASSES
# ════════════════════════════════════════════════════════

@dataclass
class Order:
    id: int = 0
    symbol: str = ""
    side: str = "BUY"
    order_type: str = "MARKET"
    quantity: int = 0
    price: float = 0.0
    stop_price: float = 0.0
    filled_price: float = 0.0
    status: str = "PENDING"
    timestamp: str = ""
    fill_timestamp: str = ""
    commission: float = 0.0
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Position:
    id: int = 0
    symbol: str = ""
    side: str = "LONG"
    quantity: int = 0
    entry_price: float = 0.0
    current_price: float = 0.0
    stop_loss: float = 0.0
    target_1: float = 0.0
    target_2: float = 0.0
    target_3: float = 0.0
    unrealized_pnl: float = 0.0
    unrealized_pnl_pct: float = 0.0
    status: str = "OPEN"
    entry_time: str = ""
    exit_time: str = ""
    exit_price: float = 0.0
    realized_pnl: float = 0.0
    grade: str = ""
    confluence_score: int = 0
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PortfolioSnapshot:
    timestamp: str
    total_value: float
    cash: float
    invested: float
    unrealized_pnl: float
    realized_pnl: float
    total_pnl: float
    total_pnl_pct: float
    num_open_positions: int
    num_closed_trades: int
    win_rate: float
    avg_r_multiple: float
    max_drawdown: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ════════════════════════════════════════════════════════
# PAPER TRADING ENGINE
# ════════════════════════════════════════════════════════

class PaperTrader:
    """
    Paper trading engine with SQLite persistence.
    Simulates real trading with virtual money.
    Tracks all orders, positions, and portfolio performance.
    """

    def __init__(self, db_path: str = None, initial_capital: float = 1000000.0, 
                 commission_rate: float = 0.0003):
        """Initialize paper trader. Create DB tables if they don't exist.
        
        Tables to create:
        - orders: id, symbol, side, order_type, quantity, price, stop_price, filled_price, status, timestamp, fill_timestamp, commission, notes
        - positions: id, symbol, side, quantity, entry_price, current_price, stop_loss, target_1, target_2, target_3, unrealized_pnl, unrealized_pnl_pct, status, entry_time, exit_time, exit_price, realized_pnl, grade, confluence_score, notes
        - portfolio_history: id, timestamp, total_value, cash, invested, unrealized_pnl, realized_pnl
        - settings: key, value (store capital, commission rate, etc.)
        """
        if db_path is None:
            # Default to data/algotrade.db in project root
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            self.db_path = os.path.join(base_dir, "data", "algotrade.db")
        else:
            self.db_path = os.path.abspath(db_path)

        # Ensure directory exists
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)

        self.initial_capital = float(initial_capital)
        self.commission_rate = float(commission_rate)
        self._dd_lock = threading.Lock()
        self._dd_last_id: int = 0
        self._dd_peak: Optional[float] = None
        self._dd_max_pct: float = 0.0

        # Initialize SQLite tables
        self._init_db()

    @contextmanager
    def _get_connection(self):
        """Create and configure a SQLite connection managed as a context manager."""
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000")
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self):
        """Create database tables if they don't exist."""
        with self._get_connection() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            cursor = conn.cursor()

            # Orders table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    order_type TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    price REAL DEFAULT 0.0,
                    stop_price REAL DEFAULT 0.0,
                    filled_price REAL DEFAULT 0.0,
                    status TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    fill_timestamp TEXT DEFAULT '',
                    commission REAL DEFAULT 0.0,
                    notes TEXT DEFAULT ''
                )
            """)

            # Positions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL DEFAULT 'LONG',
                    quantity INTEGER NOT NULL,
                    entry_price REAL NOT NULL,
                    current_price REAL NOT NULL,
                    stop_loss REAL DEFAULT 0.0,
                    target_1 REAL DEFAULT 0.0,
                    target_2 REAL DEFAULT 0.0,
                    target_3 REAL DEFAULT 0.0,
                    unrealized_pnl REAL DEFAULT 0.0,
                    unrealized_pnl_pct REAL DEFAULT 0.0,
                    status TEXT NOT NULL DEFAULT 'OPEN',
                    entry_time TEXT NOT NULL,
                    exit_time TEXT DEFAULT '',
                    exit_price REAL DEFAULT 0.0,
                    realized_pnl REAL DEFAULT 0.0,
                    grade TEXT DEFAULT '',
                    confluence_score INTEGER DEFAULT 0,
                    notes TEXT DEFAULT ''
                )
            """)

            # Portfolio history table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS portfolio_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    total_value REAL NOT NULL,
                    cash REAL NOT NULL,
                    invested REAL NOT NULL,
                    unrealized_pnl REAL NOT NULL,
                    realized_pnl REAL NOT NULL
                )
            """)

            # Settings table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)

            # Indexes for performance
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_orders_symbol ON orders(symbol)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_positions_status ON positions(status)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_positions_symbol ON positions(symbol)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_portfolio_history_ts ON portfolio_history(timestamp)")

            conn.commit()

            # Seed default settings if not present
            cursor.execute("SELECT value FROM settings WHERE key = 'initial_capital'")
            if cursor.fetchone() is None:
                cursor.execute("INSERT INTO settings (key, value) VALUES ('initial_capital', ?)",
                               (str(self.initial_capital),))

            cursor.execute("SELECT value FROM settings WHERE key = 'cash'")
            if cursor.fetchone() is None:
                cursor.execute("INSERT INTO settings (key, value) VALUES ('cash', ?)",
                               (str(self.initial_capital),))

            cursor.execute("SELECT value FROM settings WHERE key = 'commission_rate'")
            if cursor.fetchone() is None:
                cursor.execute("INSERT INTO settings (key, value) VALUES ('commission_rate', ?)",
                               (str(self.commission_rate),))

            # Record initial history snapshot if empty
            cursor.execute("SELECT COUNT(*) FROM portfolio_history")
            if cursor.fetchone()[0] == 0:
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cursor.execute("""
                    INSERT INTO portfolio_history (timestamp, total_value, cash, invested, unrealized_pnl, realized_pnl)
                    VALUES (?, ?, ?, 0.0, 0.0, 0.0)
                """, (now_str, self.initial_capital, self.initial_capital))

            conn.commit()

    # ════════════════════════════════════════════════════════
    # SETTINGS HELPERS
    # ════════════════════════════════════════════════════════

    def _get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        """Fetch setting value from database."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
            row = cursor.fetchone()
            return row["value"] if row else default

    def _set_setting(self, key: str, value: Any):
        """Save or update setting value in database."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
            conn.commit()

    # ════════════════════════════════════════════════════════
    # PROPERTIES
    # ════════════════════════════════════════════════════════

    @property
    def cash(self) -> float:
        """Current cash balance."""
        val = self._get_setting("cash")
        return float(val) if val is not None else float(self.initial_capital)

    @cash.setter
    def cash(self, value: float):
        self._set_setting("cash", float(value))

    @property
    def total_value(self) -> float:
        """Total portfolio value (cash + positions current value)."""
        open_pos = self.get_open_positions()
        positions_market_value = sum(p.quantity * p.current_price for p in open_pos)
        return self.cash + positions_market_value

    # ════════════════════════════════════════════════════════
    # ORDER PLACEMENT
    # ════════════════════════════════════════════════════════

    def place_order(self, symbol: str, side: str, quantity: int, 
                    order_type: str = "MARKET", price: float = None,
                    stop_loss: float = None, target_1: float = None,
                    target_2: float = None, target_3: float = None,
                    grade: str = "", confluence_score: int = 0,
                    notes: str = "") -> Order:
        """
        Place a paper trade order.
        For MARKET orders: fill immediately at the given price
        For LIMIT orders: store as pending (fill when price is reached)
        Deduct commission from cash
        Create/update position
        """
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        side_norm = side.upper()
        type_norm = order_type.upper()
        stop_loss = float(stop_loss) if stop_loss is not None else 0.0
        target_1 = float(target_1) if target_1 is not None else 0.0
        target_2 = float(target_2) if target_2 is not None else 0.0
        target_3 = float(target_3) if target_3 is not None else 0.0
        confluence_score = int(confluence_score) if confluence_score is not None else 0

        # Build metadata payload for limits or trailing
        meta_dict = {
            "stop_loss": stop_loss,
            "target_1": target_1,
            "target_2": target_2,
            "target_3": target_3,
            "grade": grade,
            "confluence_score": confluence_score,
            "custom_notes": notes
        }

        # ── 1. Validation ──────────────────────────────────────
        if quantity is None or quantity <= 0:
            return self._record_order(
                symbol=symbol, side=side_norm, order_type=type_norm, quantity=0,
                price=price or 0.0, stop_price=stop_loss, filled_price=0.0,
                status=OrderStatus.REJECTED.value, timestamp=now_str,
                notes=f"Invalid quantity: {quantity}. Quantity must be positive."
            )

        if side_norm not in (OrderSide.BUY.value, OrderSide.SELL.value):
            return self._record_order(
                symbol=symbol, side=side_norm, order_type=type_norm, quantity=quantity,
                price=price or 0.0, stop_price=stop_loss, filled_price=0.0,
                status=OrderStatus.REJECTED.value, timestamp=now_str,
                notes=f"Invalid side: {side}. Must be 'BUY' or 'SELL'."
            )

        if price is None or price <= 0.0:
            return self._record_order(
                symbol=symbol, side=side_norm, order_type=type_norm, quantity=quantity,
                price=0.0, stop_price=stop_loss, filled_price=0.0,
                status=OrderStatus.REJECTED.value, timestamp=now_str,
                notes="Price must be provided and greater than 0 for paper trade execution."
            )

        price = float(price)

        # Enforce official NSE / BSE / MCX lot-size multiples for all F&O / Commodity orders
        fno_lot = self._get_fno_lot_size_for(symbol, notes)
        if fno_lot > 0 and (int(quantity) % fno_lot != 0):
            return self._record_order(
                symbol=symbol, side=side_norm, order_type=type_norm, quantity=quantity,
                price=price, stop_price=stop_loss, filled_price=0.0,
                status=OrderStatus.REJECTED.value, timestamp=now_str,
                notes=f"Exchange rule rejection: {symbol} quantity ({quantity}) must be a multiple of 1 lot ({fno_lot})."
            )

        # ── 2. BUY Orders ──────────────────────────────────────
        if side_norm == OrderSide.BUY.value:
            trade_cost = quantity * price
            commission = round(trade_cost * self.commission_rate, 4)
            total_required = trade_cost + commission

            current_cash = self.cash
            if total_required > current_cash:
                return self._record_order(
                    symbol=symbol, side=side_norm, order_type=type_norm, quantity=quantity,
                    price=price, stop_price=stop_loss, filled_price=0.0,
                    status=OrderStatus.REJECTED.value, timestamp=now_str,
                    notes=f"Insufficient funds: Required ₹{total_required:,.2f}, Available ₹{current_cash:,.2f}"
                )

            if type_norm == OrderType.MARKET.value:
                # Deduct cash
                self.cash = current_cash - total_required

                # Record filled order
                order = self._record_order(
                    symbol=symbol, side=side_norm, order_type=type_norm, quantity=quantity,
                    price=price, stop_price=stop_loss, filled_price=price,
                    status=OrderStatus.FILLED.value, timestamp=now_str, fill_timestamp=now_str,
                    commission=commission, notes=notes
                )

                # Create Position
                with self._get_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute("""
                        INSERT INTO positions (
                            symbol, side, quantity, entry_price, current_price,
                            stop_loss, target_1, target_2, target_3, unrealized_pnl,
                            unrealized_pnl_pct, status, entry_time, exit_time, exit_price,
                            realized_pnl, grade, confluence_score, notes
                        ) VALUES (?, 'LONG', ?, ?, ?, ?, ?, ?, ?, 0.0, 0.0, 'OPEN', ?, '', 0.0, 0.0, ?, ?, ?)
                    """, (
                        symbol, quantity, price, price, stop_loss, target_1, target_2, target_3,
                        now_str, grade, confluence_score, notes
                    ))
                    conn.commit()

                self._record_portfolio_snapshot()
                return order

            elif type_norm in (OrderType.LIMIT.value, OrderType.STOP_LOSS.value, OrderType.STOP_LIMIT.value):
                # Stored as pending
                order = self._record_order(
                    symbol=symbol, side=side_norm, order_type=type_norm, quantity=quantity,
                    price=price, stop_price=stop_loss, filled_price=0.0,
                    status=OrderStatus.PENDING.value, timestamp=now_str,
                    commission=0.0, notes=json.dumps(meta_dict)
                )
                return order

        # ── 3. SELL Orders ─────────────────────────────────────
        elif side_norm == OrderSide.SELL.value:
            # Check owned shares
            open_positions = [
                p for p in self.get_open_positions() 
                if p.symbol.upper() == symbol.upper() and p.side == "LONG"
            ]
            total_owned = sum(p.quantity for p in open_positions)

            if quantity > total_owned:
                return self._record_order(
                    symbol=symbol, side=side_norm, order_type=type_norm, quantity=quantity,
                    price=price, stop_price=stop_loss, filled_price=0.0,
                    status=OrderStatus.REJECTED.value, timestamp=now_str,
                    notes=f"Insufficient shares to sell: Attempted {quantity}, Owned {total_owned}"
                )

            if type_norm == OrderType.MARKET.value:
                # Close positions FIFO
                remaining_to_sell = quantity
                total_comm = 0.0
                for pos in open_positions:
                    if remaining_to_sell <= 0:
                        break
                    close_qty = min(remaining_to_sell, pos.quantity)
                    res = self.close_position(
                        position_id=pos.id, price=price, quantity=close_qty,
                        reason=notes or "Market Sell Order"
                    )
                    total_comm += res.get("commission", 0.0)
                    remaining_to_sell -= close_qty

                order = self._record_order(
                    symbol=symbol, side=side_norm, order_type=type_norm, quantity=quantity,
                    price=price, stop_price=stop_loss, filled_price=price,
                    status=OrderStatus.FILLED.value, timestamp=now_str, fill_timestamp=now_str,
                    commission=round(total_comm, 4), notes=notes
                )
                self._record_portfolio_snapshot()
                return order

            elif type_norm in (OrderType.LIMIT.value, OrderType.STOP_LOSS.value, OrderType.STOP_LIMIT.value):
                order = self._record_order(
                    symbol=symbol, side=side_norm, order_type=type_norm, quantity=quantity,
                    price=price, stop_price=stop_loss, filled_price=0.0,
                    status=OrderStatus.PENDING.value, timestamp=now_str,
                    commission=0.0, notes=json.dumps(meta_dict)
                )
                return order

        # Fallback rejection for unhandled configurations
        return self._record_order(
            symbol=symbol, side=side_norm, order_type=type_norm, quantity=quantity,
            price=price, stop_price=stop_loss, filled_price=0.0,
            status=OrderStatus.REJECTED.value, timestamp=now_str, notes="Unsupported order parameters."
        )

    def _record_order(self, symbol: str, side: str, order_type: str, quantity: int,
                      price: float, stop_price: float, filled_price: float,
                      status: str, timestamp: str, fill_timestamp: str = "",
                      commission: float = 0.0, notes: str = "") -> Order:
        """Helper to insert an order into the orders table and return an Order dataclass."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO orders (
                    symbol, side, order_type, quantity, price, stop_price,
                    filled_price, status, timestamp, fill_timestamp, commission, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                symbol, side, order_type, quantity, price, stop_price,
                filled_price, status, timestamp, fill_timestamp, commission, notes
            ))
            order_id = cursor.lastrowid
            conn.commit()

        return Order(
            id=order_id, symbol=symbol, side=side, order_type=order_type,
            quantity=quantity, price=price, stop_price=stop_price,
            filled_price=filled_price, status=status, timestamp=timestamp,
            fill_timestamp=fill_timestamp, commission=commission, notes=notes
        )

    # ════════════════════════════════════════════════════════
    # POSITION CLOSURE
    # ════════════════════════════════════════════════════════

    def close_position(self, position_id: int, price: float, 
                       quantity: int = None, reason: str = "") -> dict:
        """
        Close (or partially close) a position.
        Calculate P&L including commission.
        Update position status and exit details.
        Return dict with pnl, pnl_pct, etc.
        """
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM positions WHERE id = ?", (position_id,))
            row = cursor.fetchone()

        if not row:
            raise ValueError(f"Position #{position_id} not found.")

        current_status = row["status"]
        if current_status == PositionStatus.CLOSED.value:
            raise ValueError(f"Position #{position_id} is already closed.")

        total_pos_qty = row["quantity"]
        entry_price = float(row["entry_price"])
        side = row["side"]
        symbol = row["symbol"]
        price = float(price)

        if quantity is None or quantity >= total_pos_qty:
            qty_to_close = total_pos_qty
            is_full_close = True
        elif quantity <= 0:
            raise ValueError(f"Quantity to close must be positive, got {quantity}")
        else:
            qty_to_close = int(quantity)
            is_full_close = False

        fno_lot = self._get_fno_lot_size_for(symbol, row["notes"] or "")
        if not is_full_close and fno_lot > 0 and (qty_to_close % fno_lot != 0) and "Align" not in str(reason or ""):
            raise ValueError(
                f"Exchange rule violation: {symbol} partial exit ({qty_to_close}) must be a multiple of 1 lot ({fno_lot})."
            )

        # Financial Calculations
        entry_cost = qty_to_close * entry_price
        exit_value = qty_to_close * price

        entry_commission = entry_cost * self.commission_rate
        exit_commission = exit_value * self.commission_rate
        total_commission = round(entry_commission + exit_commission, 4)

        if side == "LONG":
            gross_pnl = (price - entry_price) * qty_to_close
        else:
            gross_pnl = (entry_price - price) * qty_to_close

        realized_net_pnl = round(gross_pnl - total_commission, 4)
        pnl_pct = round((realized_net_pnl / entry_cost) * 100, 2) if entry_cost > 0 else 0.0

        # Cash adjustment: proceeds minus exit commission
        net_cash_proceeds = exit_value - exit_commission
        self.cash += net_cash_proceeds

        # Database update
        with self._get_connection() as conn:
            cursor = conn.cursor()

            if is_full_close:
                # Update existing position to CLOSED
                existing_notes = row["notes"] or ""
                closure_note = f"Closed: {reason}" if reason else "Closed"
                updated_notes = f"{existing_notes} | {closure_note}".strip(" |")

                cursor.execute("""
                    UPDATE positions
                    SET status = 'CLOSED', exit_time = ?, exit_price = ?,
                        realized_pnl = ?, current_price = ?, unrealized_pnl = 0.0,
                        unrealized_pnl_pct = 0.0, notes = ?
                    WHERE id = ?
                """, (now_str, price, realized_net_pnl, price, updated_notes, position_id))
            else:
                # Partial close:
                # 1. Insert closed position slice
                closure_note = f"Partial Close ({qty_to_close}/{total_pos_qty}): {reason}" if reason else f"Partial Close ({qty_to_close}/{total_pos_qty})"
                slice_notes = f"{row['notes']} | {closure_note}".strip(" |")

                cursor.execute("""
                    INSERT INTO positions (
                        symbol, side, quantity, entry_price, current_price,
                        stop_loss, target_1, target_2, target_3, unrealized_pnl,
                        unrealized_pnl_pct, status, entry_time, exit_time, exit_price,
                        realized_pnl, grade, confluence_score, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, 0.0, 'CLOSED', ?, ?, ?, ?, ?, ?, ?)
                """, (
                    symbol, side, qty_to_close, entry_price, price,
                    row["stop_loss"], row["target_1"], row["target_2"], row["target_3"],
                    row["entry_time"], now_str, price, realized_net_pnl,
                    row["grade"], row["confluence_score"], slice_notes
                ))

                # 2. Update remaining open position
                remaining_qty = total_pos_qty - qty_to_close
                if side == "LONG":
                    remaining_unrealized = (price - entry_price) * remaining_qty
                    remaining_unrealized_pct = ((price - entry_price) / entry_price) * 100 if entry_price > 0 else 0.0
                else:
                    remaining_unrealized = (entry_price - price) * remaining_qty
                    remaining_unrealized_pct = ((entry_price - price) / entry_price) * 100 if entry_price > 0 else 0.0

                update_note = f"{row['notes']} | Partial close: {qty_to_close} shares executed".strip(" |")
                cursor.execute("""
                    UPDATE positions
                    SET quantity = ?, status = 'PARTIALLY_CLOSED', current_price = ?,
                        unrealized_pnl = ?, unrealized_pnl_pct = ?, notes = ?
                    WHERE id = ?
                """, (
                    remaining_qty, price, round(remaining_unrealized, 4),
                    round(remaining_unrealized_pct, 2), update_note, position_id
                ))

            # Record corresponding SELL order in orders table
            cursor.execute("""
                INSERT INTO orders (
                    symbol, side, order_type, quantity, price, stop_price,
                    filled_price, status, timestamp, fill_timestamp, commission, notes
                ) VALUES (?, 'SELL', 'MARKET', ?, ?, 0.0, ?, 'FILLED', ?, ?, ?, ?)
            """, (
                symbol, qty_to_close, price, price, now_str, now_str,
                round(exit_commission, 4), f"Position #{position_id} closure ({reason})"
            ))

            conn.commit()

        self._record_portfolio_snapshot()

        return {
            "position_id": position_id,
            "symbol": symbol,
            "quantity": qty_to_close,
            "entry_price": entry_price,
            "exit_price": price,
            "pnl": round(realized_net_pnl, 2),
            "pnl_pct": round(pnl_pct, 2),
            "commission": round(total_commission, 2),
            "reason": reason,
            "status": PositionStatus.CLOSED.value if is_full_close else PositionStatus.PARTIALLY_CLOSED.value,
            "timestamp": now_str
        }

    # ════════════════════════════════════════════════════════
    # PRICE UPDATES & AUTOMATIC EXITS
    # ════════════════════════════════════════════════════════

    def _get_fno_lot_size_for(self, symbol: str, notes: str = "") -> int:
        """Return official exchange lot size for an F&O/Commodity contract symbol, or 0 for Equity."""
        parts = str(symbol or "").strip().upper().split()
        if len(parts) != 3 or parts[2] not in ("CE", "PE"):
            return 0
        underlying = parts[0]
        expiry_str = ""
        m = re.search(r"Expiry[:\s]+([0-9]{1,2}-[A-Za-z]{3}-[0-9]{4})", str(notes or ""), re.IGNORECASE)
        if m:
            expiry_str = m.group(1).strip()
        try:
            from core.fno_engine import ALL_FNO_SPECS, get_exchange_lot_size

            if underlying not in ALL_FNO_SPECS:
                return 0
            return int(get_exchange_lot_size(underlying, expiry_str or None))
        except Exception:
            return 0

    def _get_fno_lot_size(self, pos: "Position") -> int:
        """Return official exchange lot size for a Position, or 0 for Equity."""
        return self._get_fno_lot_size_for(pos.symbol, pos.notes)

    @staticmethod
    def _round_tick(price: float, symbol: str = "") -> float:
        parts = str(symbol or "").strip().upper().split()
        tick = 0.05
        if len(parts) == 3 and parts[2] in ("CE", "PE"):
            if parts[0] in ("GOLD", "SILVER"):
                tick = 0.50
            elif parts[0] == "CRUDEOIL":
                tick = 0.10
        return round(max(tick, round(float(price) / tick) * tick), 2)

    def update_stop_loss(self, position_id: int, new_sl: float, note_suffix: str = "") -> None:
        """Update stop-loss for an open position (e.g., Breakeven Lock)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if note_suffix:
                cursor.execute(
                    "UPDATE positions SET stop_loss = ?, notes = COALESCE(notes, '') || ? WHERE id = ?",
                    (round(float(new_sl), 2), f" | {note_suffix}", position_id),
                )
            else:
                cursor.execute(
                    "UPDATE positions SET stop_loss = ? WHERE id = ?",
                    (round(float(new_sl), 2), position_id),
                )
            conn.commit()

    def update_prices(self, prices: Dict[str, float]) -> List[dict]:
        """
        Update current prices for all open positions.
        Check if any stop-loss or target is hit.
        Auto-close positions where SL or targets are hit.
        Returns list of auto-closed positions.
        """
        if not prices:
            return []

        # Normalize lookup for case insensitivity
        prices_norm = {k.upper(): float(v) for k, v in prices.items()}
        auto_closed = []

        # ── 1. Process Pending Orders ───────────────────────────
        self._process_pending_orders(prices_norm)

        # ── 2. Check Open Positions ────────────────────────────
        open_positions = self.get_open_positions()

        for pos in open_positions:
            sym_key = pos.symbol.upper()
            if sym_key not in prices_norm:
                continue

            current_price = prices_norm[sym_key]
            if current_price <= 0:
                continue

            # Calculate updated unrealized P&L
            if pos.side == "LONG":
                unrealized = (current_price - pos.entry_price) * pos.quantity
                unrealized_pct = ((current_price - pos.entry_price) / pos.entry_price) * 100 if pos.entry_price > 0 else 0.0
            else:
                unrealized = (pos.entry_price - current_price) * pos.quantity
                unrealized_pct = ((pos.entry_price - current_price) / pos.entry_price) * 100 if pos.entry_price > 0 else 0.0

            # Update position row in database
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    UPDATE positions
                    SET current_price = ?, unrealized_pnl = ?, unrealized_pnl_pct = ?
                    WHERE id = ?
                """, (current_price, round(unrealized, 4), round(unrealized_pct, 2), pos.id))
                conn.commit()

            # ── 3. Check Stop-Loss and Targets ──────────────────
            if pos.side == "LONG":
                # Check Stop-Loss
                if pos.stop_loss > 0 and current_price <= pos.stop_loss:
                    res = self.close_position(
                        position_id=pos.id, price=current_price, quantity=pos.quantity,
                        reason=f"Stop Loss Hit (SL: ₹{pos.stop_loss:,.2f})"
                    )
                    auto_closed.append(res)
                    continue

                # Mid-Lock (between T1 and T2): after T1 is cleared, lock +10% (Intraday <=42% T2) or +22% (Swing)
                if pos.target_1 == 0 and pos.target_2 > 0 and pos.entry_price > 0:
                    t2_gain = (pos.target_2 - pos.entry_price) / pos.entry_price
                    cur_gain = (current_price - pos.entry_price) / pos.entry_price
                    if t2_gain <= 0.42 and cur_gain >= 0.22:
                        mid_sl = self._round_tick(pos.entry_price * 1.10, pos.symbol)
                    elif t2_gain > 0.42 and cur_gain >= 0.35:
                        mid_sl = self._round_tick(pos.entry_price * 1.18, pos.symbol)
                    else:
                        mid_sl = 0.0
                    if mid_sl > pos.stop_loss:
                        self.update_stop_loss(pos.id, mid_sl)
                        pos.stop_loss = mid_sl

                # Runner Trailing Stop: once T1 & T2 are cleared, trail SL 15% below live peak
                if pos.target_1 == 0 and pos.target_2 == 0 and pos.target_3 > 0 and current_price > 0:
                    trail_sl = self._round_tick(current_price * 0.85, pos.symbol)
                    if trail_sl > pos.stop_loss:
                        self.update_stop_loss(pos.id, trail_sl)
                        pos.stop_loss = trail_sl

                # Check Target 3
                if pos.target_3 > 0 and current_price >= pos.target_3:
                    res = self.close_position(
                        position_id=pos.id, price=current_price, quantity=pos.quantity,
                        reason=f"Target 3 Hit (T3: ₹{pos.target_3:,.2f})"
                    )
                    auto_closed.append(res)
                    continue

                # Check Target 2
                if pos.target_2 > 0 and current_price >= pos.target_2:
                    fno_lot = self._get_fno_lot_size(pos)
                    if fno_lot > 0:
                        total_lots = pos.quantity // fno_lot
                        if pos.target_3 > 0 and total_lots >= 2:
                            book_lots = max(1, min(total_lots - 1, total_lots // 2))
                            book_qty = book_lots * fno_lot
                            res = self.close_position(
                                position_id=pos.id, price=current_price, quantity=book_qty,
                                reason=f"Target 2 Hit Partial ({book_lots} lot(s) @ T2: ₹{pos.target_2:,.2f})"
                            )
                            auto_closed.append(res)
                            t1_floor = self._round_tick(pos.entry_price + (pos.target_2 - pos.entry_price) * 0.50, pos.symbol)
                            new_runner_sl = max(pos.stop_loss, t1_floor, self._round_tick(current_price * 0.85, pos.symbol))
                            self._trail_stop_and_clear_target(pos.id, new_sl=new_runner_sl, target_col="target_2")
                            continue
                        else:
                            # Single lot (or no runner T3): close whole lot at T2
                            res = self.close_position(
                                position_id=pos.id, price=current_price, quantity=pos.quantity,
                                reason=f"Target 2 Hit (T2: ₹{pos.target_2:,.2f})"
                            )
                            auto_closed.append(res)
                            continue
                    elif pos.target_3 > 0 and pos.quantity > 1:
                        # Equity: Partial close 50% of remaining shares, lock SL at T1 level (~50% of T2 gain)
                        half_qty = max(1, pos.quantity // 2)
                        res = self.close_position(
                            position_id=pos.id, price=current_price, quantity=half_qty,
                            reason=f"Target 2 Hit Partial (T2: ₹{pos.target_2:,.2f})"
                        )
                        auto_closed.append(res)
                        t1_floor = self._round_tick(pos.entry_price + (pos.target_2 - pos.entry_price) * 0.50, pos.symbol)
                        new_runner_sl = max(pos.stop_loss, t1_floor, self._round_tick(current_price * 0.85, pos.symbol))
                        self._trail_stop_and_clear_target(pos.id, new_sl=new_runner_sl, target_col="target_2")
                        continue
                    else:
                        res = self.close_position(
                            position_id=pos.id, price=current_price, quantity=pos.quantity,
                            reason=f"Target 2 Hit (T2: ₹{pos.target_2:,.2f})"
                        )
                        auto_closed.append(res)
                        continue

                # Check Target 1
                if pos.target_1 > 0 and current_price >= pos.target_1:
                    fno_lot = self._get_fno_lot_size(pos)
                    if fno_lot > 0:
                        total_lots = pos.quantity // fno_lot
                        if (pos.target_2 > 0 or pos.target_3 > 0):
                            be_plus = self._round_tick(pos.entry_price * 1.005, pos.symbol)
                            if total_lots >= 2:
                                # Book whole lots only (~33% of lots), keep >= 1 full lot running
                                book_lots = max(1, min(total_lots - 1, int(round(total_lots * 0.33))))
                                book_qty = book_lots * fno_lot
                                res = self.close_position(
                                    position_id=pos.id, price=current_price, quantity=book_qty,
                                    reason=f"Target 1 Hit Partial ({book_lots} lot(s) @ T1: ₹{pos.target_1:,.2f})"
                                )
                                auto_closed.append(res)
                            # Single lot (or after whole-lot booking): trail SL to BE + 0.5% and clear T1
                            self._trail_stop_and_clear_target(pos.id, new_sl=max(pos.stop_loss, be_plus), target_col="target_1")
                            continue
                        else:
                            res = self.close_position(
                                position_id=pos.id, price=current_price, quantity=pos.quantity,
                                reason=f"Target 1 Hit (T1: ₹{pos.target_1:,.2f})"
                            )
                            auto_closed.append(res)
                            continue
                    elif (pos.target_2 > 0 or pos.target_3 > 0) and pos.quantity > 1:
                        # Equity: Partial close 33% of shares and trail stop loss to Entry + 0.5% (covers brokerage)
                        third_qty = max(1, int(round(pos.quantity * 0.33)))
                        res = self.close_position(
                            position_id=pos.id, price=current_price, quantity=third_qty,
                            reason=f"Target 1 Hit Partial (T1: ₹{pos.target_1:,.2f})"
                        )
                        auto_closed.append(res)
                        be_plus = self._round_tick(pos.entry_price * 1.005, pos.symbol)
                        self._trail_stop_and_clear_target(pos.id, new_sl=max(pos.stop_loss, be_plus), target_col="target_1")
                        continue
                    else:
                        res = self.close_position(
                            position_id=pos.id, price=current_price, quantity=pos.quantity,
                            reason=f"Target 1 Hit (T1: ₹{pos.target_1:,.2f})"
                        )
                        auto_closed.append(res)
                        continue

            elif pos.side == "SHORT":
                # Check Stop Loss for Short
                if pos.stop_loss > 0 and current_price >= pos.stop_loss:
                    res = self.close_position(
                        position_id=pos.id, price=current_price, quantity=pos.quantity,
                        reason=f"Stop Loss Hit (SL: ₹{pos.stop_loss:,.2f})"
                    )
                    auto_closed.append(res)
                    continue

                # Mid-Lock for Short (between T1 and T2): after T1 is cleared
                if pos.target_1 == 0 and pos.target_2 > 0 and pos.entry_price > 0:
                    t2_drop = (pos.entry_price - pos.target_2) / pos.entry_price
                    cur_drop = (pos.entry_price - current_price) / pos.entry_price
                    if t2_drop <= 0.42 and cur_drop >= 0.22:
                        mid_sl = self._round_tick(pos.entry_price * 0.90, pos.symbol)
                    elif t2_drop > 0.42 and cur_drop >= 0.35:
                        mid_sl = self._round_tick(pos.entry_price * 0.82, pos.symbol)
                    else:
                        mid_sl = 0.0
                    if mid_sl > 0 and (pos.stop_loss <= 0 or mid_sl < pos.stop_loss):
                        self.update_stop_loss(pos.id, mid_sl)
                        pos.stop_loss = mid_sl

                # Runner Trailing Stop for Short: once T1 & T2 are cleared, trail SL 15% above live trough
                if pos.target_1 == 0 and pos.target_2 == 0 and pos.target_3 > 0 and current_price > 0:
                    trail_sl = self._round_tick(current_price * 1.15, pos.symbol)
                    if pos.stop_loss <= 0 or trail_sl < pos.stop_loss:
                        self.update_stop_loss(pos.id, trail_sl)
                        pos.stop_loss = trail_sl

                # Check Target 3 for Short
                if pos.target_3 > 0 and current_price <= pos.target_3:
                    res = self.close_position(
                        position_id=pos.id, price=current_price, quantity=pos.quantity,
                        reason=f"Target 3 Hit (T3: ₹{pos.target_3:,.2f})"
                    )
                    auto_closed.append(res)
                    continue

                # Check Target 2 for Short
                if pos.target_2 > 0 and current_price <= pos.target_2:
                    fno_lot = self._get_fno_lot_size(pos)
                    if fno_lot > 0:
                        total_lots = pos.quantity // fno_lot
                        if pos.target_3 > 0 and total_lots >= 2:
                            book_lots = max(1, min(total_lots - 1, total_lots // 2))
                            book_qty = book_lots * fno_lot
                            res = self.close_position(
                                position_id=pos.id, price=current_price, quantity=book_qty,
                                reason=f"Target 2 Hit Partial ({book_lots} lot(s) @ T2: ₹{pos.target_2:,.2f})"
                            )
                            auto_closed.append(res)
                            t1_ceil = self._round_tick(pos.entry_price - (pos.entry_price - pos.target_2) * 0.50, pos.symbol)
                            new_runner_sl = min(x for x in (pos.stop_loss or t1_ceil, t1_ceil, self._round_tick(current_price * 1.15, pos.symbol)) if x > 0)
                            self._trail_stop_and_clear_target(pos.id, new_sl=new_runner_sl, target_col="target_2", is_short=True)
                            continue
                        else:
                            res = self.close_position(
                                position_id=pos.id, price=current_price, quantity=pos.quantity,
                                reason=f"Target 2 Hit (T2: ₹{pos.target_2:,.2f})"
                            )
                            auto_closed.append(res)
                            continue
                    elif pos.target_3 > 0 and pos.quantity > 1:
                        half_qty = max(1, pos.quantity // 2)
                        res = self.close_position(
                            position_id=pos.id, price=current_price, quantity=half_qty,
                            reason=f"Target 2 Hit Partial (T2: ₹{pos.target_2:,.2f})"
                        )
                        auto_closed.append(res)
                        t1_ceil = self._round_tick(pos.entry_price - (pos.entry_price - pos.target_2) * 0.50, pos.symbol)
                        new_runner_sl = min(x for x in (pos.stop_loss or t1_ceil, t1_ceil, self._round_tick(current_price * 1.15, pos.symbol)) if x > 0)
                        self._trail_stop_and_clear_target(pos.id, new_sl=new_runner_sl, target_col="target_2", is_short=True)
                        continue
                    else:
                        res = self.close_position(
                            position_id=pos.id, price=current_price, quantity=pos.quantity,
                            reason=f"Target 2 Hit (T2: ₹{pos.target_2:,.2f})"
                        )
                        auto_closed.append(res)
                        continue

                # Check Target 1 for Short
                if pos.target_1 > 0 and current_price <= pos.target_1:
                    fno_lot = self._get_fno_lot_size(pos)
                    be_minus = self._round_tick(pos.entry_price * 0.995, pos.symbol)
                    if fno_lot > 0:
                        total_lots = pos.quantity // fno_lot
                        if pos.target_2 > 0 or pos.target_3 > 0:
                            if total_lots >= 2:
                                book_lots = max(1, min(total_lots - 1, int(round(total_lots * 0.33))))
                                book_qty = book_lots * fno_lot
                                res = self.close_position(
                                    position_id=pos.id, price=current_price, quantity=book_qty,
                                    reason=f"Target 1 Hit Partial ({book_lots} lot(s) @ T1: ₹{pos.target_1:,.2f})"
                                )
                                auto_closed.append(res)
                            new_sl = min(pos.stop_loss, be_minus) if pos.stop_loss > 0 else be_minus
                            self._trail_stop_and_clear_target(pos.id, new_sl=new_sl, target_col="target_1", is_short=True)
                            continue
                        else:
                            res = self.close_position(
                                position_id=pos.id, price=current_price, quantity=pos.quantity,
                                reason=f"Target 1 Hit (T1: ₹{pos.target_1:,.2f})"
                            )
                            auto_closed.append(res)
                            continue
                    elif (pos.target_2 > 0 or pos.target_3 > 0) and pos.quantity > 1:
                        third_qty = max(1, int(round(pos.quantity * 0.33)))
                        res = self.close_position(
                            position_id=pos.id, price=current_price, quantity=third_qty,
                            reason=f"Target 1 Hit Partial (T1: ₹{pos.target_1:,.2f})"
                        )
                        auto_closed.append(res)
                        new_sl = min(pos.stop_loss, be_minus) if pos.stop_loss > 0 else be_minus
                        self._trail_stop_and_clear_target(pos.id, new_sl=new_sl, target_col="target_1", is_short=True)
                        continue
                    else:
                        res = self.close_position(
                            position_id=pos.id, price=current_price, quantity=pos.quantity,
                            reason=f"Target 1 Hit (T1: ₹{pos.target_1:,.2f})"
                        )
                        auto_closed.append(res)
                        continue

        self._record_portfolio_snapshot()
        return auto_closed

    def _process_pending_orders(self, prices_norm: Dict[str, float]):
        """Fill eligible pending LIMIT / STOP orders when market price reaches them."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM orders WHERE status = 'PENDING'")
            pending_orders = cursor.fetchall()

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        for ord_row in pending_orders:
            order_id = ord_row["id"]
            sym = ord_row["symbol"].upper()
            if sym not in prices_norm:
                continue

            market_price = prices_norm[sym]
            ord_side = ord_row["side"]
            ord_type = ord_row["order_type"]
            ord_price = float(ord_row["price"])
            quantity = ord_row["quantity"]

            # Parse meta settings stored in notes
            meta = {}
            if ord_row["notes"]:
                try:
                    meta = json.loads(ord_row["notes"])
                except Exception:
                    meta = {}

            should_fill = False
            fill_price = market_price

            if ord_side == "BUY":
                if ord_type == OrderType.LIMIT.value and market_price <= ord_price:
                    should_fill = True
                    fill_price = ord_price  # Limit fills at limit price or better
                elif ord_type in (OrderType.STOP_LOSS.value, OrderType.STOP_LIMIT.value) and market_price >= ord_price:
                    should_fill = True
                    fill_price = market_price

                if should_fill:
                    trade_cost = quantity * fill_price
                    commission = round(trade_cost * self.commission_rate, 4)
                    total_req = trade_cost + commission

                    if self.cash >= total_req:
                        self.cash -= total_req
                        with self._get_connection() as conn:
                            cursor = conn.cursor()
                            cursor.execute("""
                                UPDATE orders
                                SET status = 'FILLED', filled_price = ?, fill_timestamp = ?,
                                    commission = ?, notes = ?
                                WHERE id = ?
                            """, (fill_price, now_str, commission, meta.get("custom_notes", ""), order_id))

                            cursor.execute("""
                                INSERT INTO positions (
                                    symbol, side, quantity, entry_price, current_price,
                                    stop_loss, target_1, target_2, target_3, unrealized_pnl,
                                    unrealized_pnl_pct, status, entry_time, exit_time, exit_price,
                                    realized_pnl, grade, confluence_score, notes
                                ) VALUES (?, 'LONG', ?, ?, ?, ?, ?, ?, ?, 0.0, 0.0, 'OPEN', ?, '', 0.0, 0.0, ?, ?, ?)
                            """, (
                                ord_row["symbol"], quantity, fill_price, fill_price,
                                float(meta.get("stop_loss", 0.0)), float(meta.get("target_1", 0.0)),
                                float(meta.get("target_2", 0.0)), float(meta.get("target_3", 0.0)),
                                now_str, meta.get("grade", ""), int(meta.get("confluence_score", 0)),
                                meta.get("custom_notes", "")
                            ))
                            conn.commit()
                    else:
                        with self._get_connection() as conn:
                            cursor = conn.cursor()
                            cursor.execute("""
                                UPDATE orders
                                SET status = 'REJECTED', notes = 'Insufficient funds when limit price was reached'
                                WHERE id = ?
                            """, (order_id,))
                            conn.commit()

            elif ord_side == "SELL":
                if ord_type == OrderType.LIMIT.value and market_price >= ord_price:
                    should_fill = True
                    fill_price = ord_price
                elif ord_type in (OrderType.STOP_LOSS.value, OrderType.STOP_LIMIT.value) and market_price <= ord_price:
                    should_fill = True
                    fill_price = market_price

                if should_fill:
                    # Close matching position
                    matching_positions = [
                        p for p in self.get_open_positions()
                        if p.symbol.upper() == sym and p.side == "LONG"
                    ]
                    total_owned = sum(p.quantity for p in matching_positions)

                    if total_owned >= quantity:
                        rem = quantity
                        total_comm = 0.0
                        for p in matching_positions:
                            if rem <= 0:
                                break
                            q = min(rem, p.quantity)
                            c_res = self.close_position(
                                position_id=p.id, price=fill_price, quantity=q,
                                reason="Limit Sell Triggered"
                            )
                            total_comm += c_res.get("commission", 0.0)
                            rem -= q

                        with self._get_connection() as conn:
                            cursor = conn.cursor()
                            cursor.execute("""
                                UPDATE orders
                                SET status = 'FILLED', filled_price = ?, fill_timestamp = ?,
                                    commission = ?, notes = ?
                                WHERE id = ?
                            """, (fill_price, now_str, round(total_comm, 4), meta.get("custom_notes", ""), order_id))
                            conn.commit()
                    else:
                        with self._get_connection() as conn:
                            cursor = conn.cursor()
                            cursor.execute("""
                                UPDATE orders
                                SET status = 'REJECTED', notes = 'Insufficient shares owned when limit price was reached'
                                WHERE id = ?
                            """, (order_id,))
                            conn.commit()

    def _clear_target(self, pos_id: int, target_col: str):
        """Zero out an achieved target so it does not trigger multiple times."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(f"UPDATE positions SET {target_col} = 0.0 WHERE id = ?", (pos_id,))
            conn.commit()

    def _trail_stop_and_clear_target(self, pos_id: int, new_sl: float, target_col: str, is_short: bool = False):
        """Move stop-loss in the favorable direction (up for LONG, down for SHORT) and clear the achieved target."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if is_short:
                cursor.execute(f"""
                    UPDATE positions
                    SET {target_col} = 0.0,
                        stop_loss = CASE WHEN stop_loss > 0 THEN MIN(stop_loss, ?) ELSE ? END
                    WHERE id = ?
                """, (new_sl, new_sl, pos_id))
            else:
                cursor.execute(f"""
                    UPDATE positions
                    SET {target_col} = 0.0, stop_loss = MAX(stop_loss, ?)
                    WHERE id = ?
                """, (new_sl, pos_id))
            conn.commit()

    # ════════════════════════════════════════════════════════
    # QUERY POSITIONS & ORDERS
    # ════════════════════════════════════════════════════════

    def get_open_positions(self) -> List[Position]:
        """Get all open positions."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, symbol, side, quantity, entry_price, current_price,
                       stop_loss, target_1, target_2, target_3, unrealized_pnl,
                       unrealized_pnl_pct, status, entry_time, exit_time,
                       exit_price, realized_pnl, grade, confluence_score, notes
                FROM positions
                WHERE status IN ('OPEN', 'PARTIALLY_CLOSED')
                ORDER BY id DESC
            """)
            rows = cursor.fetchall()

        positions = []
        for r in rows:
            positions.append(Position(
                id=r["id"],
                symbol=r["symbol"],
                side=r["side"],
                quantity=r["quantity"],
                entry_price=float(r["entry_price"]),
                current_price=float(r["current_price"]),
                stop_loss=float(r["stop_loss"]),
                target_1=float(r["target_1"]),
                target_2=float(r["target_2"]),
                target_3=float(r["target_3"]),
                unrealized_pnl=float(r["unrealized_pnl"]),
                unrealized_pnl_pct=float(r["unrealized_pnl_pct"]),
                status=r["status"],
                entry_time=r["entry_time"] or "",
                exit_time=r["exit_time"] or "",
                exit_price=float(r["exit_price"]),
                realized_pnl=float(r["realized_pnl"]),
                grade=r["grade"] or "",
                confluence_score=int(r["confluence_score"]),
                notes=r["notes"] or ""
            ))
        return positions

    def get_closed_positions(self, limit: int = 50) -> List[Position]:
        """Get closed positions (most recent first)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, symbol, side, quantity, entry_price, current_price,
                       stop_loss, target_1, target_2, target_3, unrealized_pnl,
                       unrealized_pnl_pct, status, entry_time, exit_time,
                       exit_price, realized_pnl, grade, confluence_score, notes
                FROM positions
                WHERE status = 'CLOSED'
                ORDER BY exit_time DESC, id DESC
                LIMIT ?
            """, (limit,))
            rows = cursor.fetchall()

        positions = []
        for r in rows:
            positions.append(Position(
                id=r["id"],
                symbol=r["symbol"],
                side=r["side"],
                quantity=r["quantity"],
                entry_price=float(r["entry_price"]),
                current_price=float(r["current_price"]),
                stop_loss=float(r["stop_loss"]),
                target_1=float(r["target_1"]),
                target_2=float(r["target_2"]),
                target_3=float(r["target_3"]),
                unrealized_pnl=float(r["unrealized_pnl"]),
                unrealized_pnl_pct=float(r["unrealized_pnl_pct"]),
                status=r["status"],
                entry_time=r["entry_time"] or "",
                exit_time=r["exit_time"] or "",
                exit_price=float(r["exit_price"]),
                realized_pnl=float(r["realized_pnl"]),
                grade=r["grade"] or "",
                confluence_score=int(r["confluence_score"]),
                notes=r["notes"] or ""
            ))
        return positions

    def get_orders(self, limit: int = 100) -> List[Order]:
        """Get orders history (most recent first)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id, symbol, side, order_type, quantity, price, stop_price,
                       filled_price, status, timestamp, fill_timestamp, commission, notes
                FROM orders
                ORDER BY id DESC
                LIMIT ?
            """, (limit,))
            rows = cursor.fetchall()

        orders = []
        for r in rows:
            orders.append(Order(
                id=r["id"],
                symbol=r["symbol"],
                side=r["side"],
                order_type=r["order_type"],
                quantity=r["quantity"],
                price=float(r["price"]),
                stop_price=float(r["stop_price"]),
                filled_price=float(r["filled_price"]),
                status=r["status"],
                timestamp=r["timestamp"] or "",
                fill_timestamp=r["fill_timestamp"] or "",
                commission=float(r["commission"]),
                notes=r["notes"] or ""
            ))
        return orders

    def get_trade_history(self, limit: int = 100) -> List[dict]:
        """Get trade history with P&L for each trade."""
        closed = self.get_closed_positions(limit=limit)
        history = []
        for p in closed:
            r_multiple = 0.0
            if p.stop_loss > 0 and abs(p.entry_price - p.stop_loss) > 1e-6:
                r_risk = abs(p.entry_price - p.stop_loss)
                pnl_per_share = p.exit_price - p.entry_price if p.side == "LONG" else p.entry_price - p.exit_price
                r_multiple = round(pnl_per_share / r_risk, 2)

            entry_cost = p.entry_price * p.quantity
            pnl_pct = round((p.realized_pnl / entry_cost) * 100, 2) if entry_cost > 0 else 0.0

            history.append({
                "position_id": p.id,
                "symbol": p.symbol,
                "side": p.side,
                "quantity": p.quantity,
                "entry_price": p.entry_price,
                "exit_price": p.exit_price,
                "entry_time": p.entry_time,
                "exit_time": p.exit_time,
                "realized_pnl": p.realized_pnl,
                "pnl_pct": pnl_pct,
                "r_multiple": r_multiple,
                "grade": p.grade,
                "confluence_score": p.confluence_score,
                "notes": p.notes
            })
        return history

    # ════════════════════════════════════════════════════════
    # SNAPSHOTS & PORTFOLIO METRICS
    # ════════════════════════════════════════════════════════

    def _record_portfolio_snapshot(self):
        """Internal helper to write the latest portfolio snapshot to portfolio_history."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cash_val = self.cash
        open_pos = self.get_open_positions()

        invested = sum(p.quantity * p.entry_price for p in open_pos)
        market_val = sum(p.quantity * p.current_price for p in open_pos)
        unrealized = sum(p.unrealized_pnl for p in open_pos)
        total_val = cash_val + market_val

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COALESCE(SUM(realized_pnl), 0.0) FROM positions WHERE status = 'CLOSED'")
            realized = float(cursor.fetchone()[0])

            cursor.execute("""
                INSERT INTO portfolio_history (
                    timestamp, total_value, cash, invested, unrealized_pnl, realized_pnl
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                now_str, round(total_val, 2), round(cash_val, 2),
                round(invested, 2), round(unrealized, 2), round(realized, 2)
            ))
            conn.commit()

    def get_portfolio_snapshot(self) -> PortfolioSnapshot:
        """Get current portfolio state with all metrics."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cash_val = self.cash
        open_pos = self.get_open_positions()
        closed_pos = self.get_closed_positions(limit=100000)

        invested = sum(p.quantity * p.entry_price for p in open_pos)
        market_val = sum(p.quantity * p.current_price for p in open_pos)
        unrealized_pnl = sum(p.unrealized_pnl for p in open_pos)
        total_value = cash_val + market_val
        realized_pnl = sum(p.realized_pnl for p in closed_pos)

        total_pnl = realized_pnl + unrealized_pnl
        init_cap = float(self._get_setting("initial_capital", str(self.initial_capital)))
        total_pnl_pct = round((total_pnl / init_cap) * 100, 2) if init_cap > 0 else 0.0

        num_open = len(open_pos)
        num_closed = len(closed_pos)
        wins = [p for p in closed_pos if p.realized_pnl > 0]
        win_rate = round((len(wins) / num_closed) * 100, 2) if num_closed > 0 else 0.0

        # Average R-multiple
        r_list = []
        for p in closed_pos:
            if p.stop_loss > 0 and abs(p.entry_price - p.stop_loss) > 1e-6:
                risk = abs(p.entry_price - p.stop_loss)
                pnl_per_share = p.exit_price - p.entry_price if p.side == "LONG" else p.entry_price - p.exit_price
                r_list.append(pnl_per_share / risk)
        avg_r_multiple = round(sum(r_list) / len(r_list), 2) if r_list else 0.0

        # Calculate Max Drawdown from history
        max_drawdown = self._calculate_max_drawdown(current_total=total_value)

        # Store latest snapshot in portfolio_history
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO portfolio_history (
                    timestamp, total_value, cash, invested, unrealized_pnl, realized_pnl
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                now_str, round(total_value, 2), round(cash_val, 2),
                round(invested, 2), round(unrealized_pnl, 2), round(realized_pnl, 2)
            ))
            conn.commit()

        return PortfolioSnapshot(
            timestamp=now_str,
            total_value=round(total_value, 2),
            cash=round(cash_val, 2),
            invested=round(invested, 2),
            unrealized_pnl=round(unrealized_pnl, 2),
            realized_pnl=round(realized_pnl, 2),
            total_pnl=round(total_pnl, 2),
            total_pnl_pct=round(total_pnl_pct, 2),
            num_open_positions=num_open,
            num_closed_trades=num_closed,
            win_rate=win_rate,
            avg_r_multiple=avg_r_multiple,
            max_drawdown=max_drawdown
        )

    def _calculate_max_drawdown(self, current_total: float = None) -> float:
        """Incrementally calculate maximum peak-to-trough drawdown percentage in O(delta_rows)."""
        with self._dd_lock:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id, total_value FROM portfolio_history WHERE id > ? ORDER BY id ASC",
                    (self._dd_last_id,),
                )
                new_rows = cursor.fetchall()

            if new_rows:
                if self._dd_peak is None:
                    init_cap = float(self._get_setting("initial_capital", str(self.initial_capital)))
                    self._dd_peak = max(init_cap, float(new_rows[0][1]))
                for row_id, raw_val in new_rows:
                    val = float(raw_val)
                    if val > self._dd_peak:
                        self._dd_peak = val
                    if self._dd_peak > 0:
                        dd_pct = ((self._dd_peak - val) / self._dd_peak) * 100.0
                        if dd_pct > self._dd_max_pct:
                            self._dd_max_pct = dd_pct
                    self._dd_last_id = int(row_id)

            peak = self._dd_peak
            max_dd_pct = self._dd_max_pct
            if current_total is not None:
                if peak is None:
                    init_cap = float(self._get_setting("initial_capital", str(self.initial_capital)))
                    peak = max(init_cap, current_total)
                if current_total > peak:
                    peak = current_total
                if peak > 0:
                    dd_cur = ((peak - current_total) / peak) * 100.0
                    if dd_cur > max_dd_pct:
                        max_dd_pct = dd_cur

            return round(max_dd_pct, 2)

    # ════════════════════════════════════════════════════════
    # PERFORMANCE STATISTICS
    # ════════════════════════════════════════════════════════

    def get_performance_stats(self) -> dict:
        """
        Calculate comprehensive performance statistics:
        - Total P&L (realized + unrealized)
        - Win rate
        - Average R-multiple
        - Profit factor (gross profit / gross loss)
        - Sharpe ratio (approximate)
        - Max drawdown
        - Best/worst trade
        - Average holding period
        - Total trades, wins, losses
        - Current streak
        """
        open_pos = self.get_open_positions()
        closed_pos = self.get_closed_positions(limit=100000)

        unrealized_pnl = sum(p.unrealized_pnl for p in open_pos)
        realized_pnl = sum(p.realized_pnl for p in closed_pos)
        total_pnl = realized_pnl + unrealized_pnl

        init_cap = float(self._get_setting("initial_capital", str(self.initial_capital)))
        total_pnl_pct = round((total_pnl / init_cap) * 100, 2) if init_cap > 0 else 0.0

        total_trades = len(closed_pos)
        wins = [p for p in closed_pos if p.realized_pnl > 0]
        losses = [p for p in closed_pos if p.realized_pnl < 0]
        breakevens = [p for p in closed_pos if p.realized_pnl == 0]

        win_rate = round((len(wins) / total_trades) * 100, 2) if total_trades > 0 else 0.0
        loss_rate = round((len(losses) / total_trades) * 100, 2) if total_trades > 0 else 0.0

        gross_profit = sum(p.realized_pnl for p in wins)
        gross_loss = abs(sum(p.realized_pnl for p in losses))

        if gross_loss > 0:
            profit_factor = round(gross_profit / gross_loss, 2)
        elif gross_profit > 0:
            profit_factor = 999.0  # Infinite profit factor
        else:
            profit_factor = 0.0

        avg_win = round(gross_profit / len(wins), 2) if wins else 0.0
        avg_loss = round(gross_loss / len(losses), 2) if losses else 0.0
        payoff_ratio = round(avg_win / avg_loss, 2) if avg_loss > 0 else 0.0

        # R-Multiple calculation
        r_multiples = []
        for p in closed_pos:
            if p.stop_loss > 0 and abs(p.entry_price - p.stop_loss) > 1e-6:
                risk = abs(p.entry_price - p.stop_loss)
                pnl_per_share = p.exit_price - p.entry_price if p.side == "LONG" else p.entry_price - p.exit_price
                r_multiples.append(pnl_per_share / risk)
        avg_r_multiple = round(sum(r_multiples) / len(r_multiples), 2) if r_multiples else 0.0

        # Best and worst trades
        best_trade = None
        worst_trade = None
        if closed_pos:
            sorted_by_pnl = sorted(closed_pos, key=lambda x: x.realized_pnl, reverse=True)
            b = sorted_by_pnl[0]
            w = sorted_by_pnl[-1]
            best_trade = {
                "symbol": b.symbol,
                "pnl": round(b.realized_pnl, 2),
                "entry_price": b.entry_price,
                "exit_price": b.exit_price,
                "exit_time": b.exit_time
            }
            worst_trade = {
                "symbol": w.symbol,
                "pnl": round(w.realized_pnl, 2),
                "entry_price": w.entry_price,
                "exit_price": w.exit_price,
                "exit_time": w.exit_time
            }

        # Average holding period
        holding_seconds = []
        for p in closed_pos:
            if p.entry_time and p.exit_time:
                try:
                    t1 = datetime.fromisoformat(p.entry_time)
                    t2 = datetime.fromisoformat(p.exit_time)
                    diff = (t2 - t1).total_seconds()
                    if diff >= 0:
                        holding_seconds.append(diff)
                except Exception:
                    continue

        if holding_seconds:
            avg_sec = sum(holding_seconds) / len(holding_seconds)
            days = int(avg_sec // 86400)
            hours = int((avg_sec % 86400) // 3600)
            minutes = int((avg_sec % 3600) // 60)
            if days > 0:
                avg_holding_period = f"{days}d {hours}h"
            elif hours > 0:
                avg_holding_period = f"{hours}h {minutes}m"
            else:
                avg_holding_period = f"{minutes}m {int(avg_sec % 60)}s"
        else:
            avg_holding_period = "0m"

        # Current streak (calculated from most recent closed trades backwards)
        streak_type = "NONE"
        streak_count = 0
        # Sort chronologically
        chrono_trades = sorted(closed_pos, key=lambda x: (x.exit_time, x.id))
        for trade in reversed(chrono_trades):
            if trade.realized_pnl > 0:
                if streak_type in ("NONE", "WIN"):
                    streak_type = "WIN"
                    streak_count += 1
                else:
                    break
            elif trade.realized_pnl < 0:
                if streak_type in ("NONE", "LOSS"):
                    streak_type = "LOSS"
                    streak_count += 1
                else:
                    break
            else:
                break

        current_streak_str = f"+{streak_count} Wins" if streak_type == "WIN" else (
            f"-{streak_count} Losses" if streak_type == "LOSS" else "0"
        )

        # Approximate Sharpe Ratio
        sharpe_ratio = self._calculate_approx_sharpe()

        # Max drawdown
        max_drawdown = self._calculate_max_drawdown(current_total=self.total_value)

        # Trade Expectancy
        expectancy = round(((win_rate / 100) * avg_win) - ((loss_rate / 100) * avg_loss), 2)

        return {
            "total_pnl": round(total_pnl, 2),
            "total_pnl_pct": total_pnl_pct,
            "realized_pnl": round(realized_pnl, 2),
            "unrealized_pnl": round(unrealized_pnl, 2),
            "total_trades": total_trades,
            "wins": len(wins),
            "losses": len(losses),
            "breakeven": len(breakevens),
            "win_rate": win_rate,
            "loss_rate": loss_rate,
            "gross_profit": round(gross_profit, 2),
            "gross_loss": round(gross_loss, 2),
            "profit_factor": profit_factor,
            "avg_win": avg_win,
            "avg_loss": avg_loss,
            "payoff_ratio": payoff_ratio,
            "avg_r_multiple": avg_r_multiple,
            "sharpe_ratio": sharpe_ratio,
            "max_drawdown": max_drawdown,
            "best_trade": best_trade,
            "worst_trade": worst_trade,
            "average_holding_period": avg_holding_period,
            "current_streak": current_streak_str,
            "streak_details": {"type": streak_type, "count": streak_count},
            "expectancy": expectancy
        }

    def _calculate_approx_sharpe(self) -> float:
        """Calculate approximate annualized Sharpe ratio from snapshots or closed trade returns."""
        with self._get_connection() as conn:
            df = pd.read_sql_query("SELECT total_value FROM portfolio_history ORDER BY id ASC", conn)

        if len(df) >= 3:
            returns = df["total_value"].pct_change().dropna()
            std = returns.std()
            if std > 1e-8:
                # Annualized assuming 252 daily intervals
                sharpe = (returns.mean() / std) * math.sqrt(252)
                return round(float(sharpe), 2)

        # Fallback to trade returns if history is short
        closed = self.get_closed_positions(limit=500)
        if len(closed) >= 3:
            trade_pcts = [
                p.realized_pnl / (p.entry_price * p.quantity) 
                for p in closed if (p.entry_price * p.quantity) > 0
            ]
            if len(trade_pcts) >= 3:
                s = pd.Series(trade_pcts)
                std = s.std()
                if std > 1e-8:
                    sharpe = (s.mean() / std) * math.sqrt(len(trade_pcts))
                    return round(float(sharpe), 2)

        return 0.0

    # ════════════════════════════════════════════════════════
    # EQUITY CURVE & RESET
    # ════════════════════════════════════════════════════════

    def get_equity_curve(self) -> pd.DataFrame:
        """Get equity curve as DataFrame with dates and portfolio values."""
        with self._get_connection() as conn:
            df = pd.read_sql_query("""
                SELECT timestamp, total_value, cash, invested, unrealized_pnl, realized_pnl
                FROM portfolio_history
                ORDER BY id ASC
            """, conn)

        if df.empty:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            tot_val = self.total_value
            c_val = self.cash
            df = pd.DataFrame([{
                "timestamp": now_str,
                "total_value": tot_val,
                "cash": c_val,
                "invested": 0.0,
                "unrealized_pnl": 0.0,
                "realized_pnl": 0.0,
                "peak": tot_val,
                "drawdown": 0.0,
                "drawdown_pct": 0.0
            }])
            return df

        # Ensure datetime parsing for proper time-series operations
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df["peak"] = df["total_value"].cummax()
        df["drawdown"] = df["peak"] - df["total_value"]
        df["drawdown_pct"] = (df["drawdown"] / df["peak"]) * 100
        df["drawdown_pct"] = df["drawdown_pct"].round(2)
        return df

    def add_funds(self, amount: float) -> float:
        """Deposit additional virtual capital without distorting trading P&L."""
        amount = float(amount)
        if amount <= 0:
            return self.cash
        new_cash = self.cash + amount
        cur_init = float(self._get_setting("initial_capital", str(self.initial_capital)))
        new_init = cur_init + amount
        self.initial_capital = new_init
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('cash', ?)", (str(new_cash),))
            cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('initial_capital', ?)", (str(new_init),))
            conn.commit()
        return round(new_cash, 2)

    def reset(self, initial_capital: float = None):
        """Reset paper trading account. Clear all trades and positions."""
        if initial_capital is not None:
            self.initial_capital = float(initial_capital)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM orders")
            cursor.execute("DELETE FROM positions")
            cursor.execute("DELETE FROM portfolio_history")

            cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('initial_capital', ?)",
                           (str(self.initial_capital),))
            cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('cash', ?)",
                           (str(self.initial_capital),))
            cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('commission_rate', ?)",
                           (str(self.commission_rate),))

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute("""
                INSERT INTO portfolio_history (
                    timestamp, total_value, cash, invested, unrealized_pnl, realized_pnl
                ) VALUES (?, ?, ?, 0.0, 0.0, 0.0)
            """, (now_str, self.initial_capital, self.initial_capital))

            conn.commit()
        with self._dd_lock:
            self._dd_last_id = 0
            self._dd_peak = None
            self._dd_max_pct = 0.0
