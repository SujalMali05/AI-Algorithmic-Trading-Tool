import { create } from 'zustand';
import type {
  BotLogEntry,
  BotStatus,
  LiveTick,
  Order,
  PortfolioSnapshot,
  Position,
  ToastItem,
} from '../types/trading';

interface SimStorageState {
  positions: Position[];
  orders: Order[];
  cashDelta: number;
}

const SIM_STORAGE_KEY = 'algotrade_manual_sim_v1';

function loadSimState(): SimStorageState {
  try {
    const raw = localStorage.getItem(SIM_STORAGE_KEY);
    if (!raw) return { positions: [], orders: [], cashDelta: 0 };
    const parsed = JSON.parse(raw) as Partial<SimStorageState>;
    return {
      positions: Array.isArray(parsed.positions) ? parsed.positions : [],
      orders: Array.isArray(parsed.orders) ? parsed.orders : [],
      cashDelta: typeof parsed.cashDelta === 'number' ? parsed.cashDelta : 0,
    };
  } catch {
    return { positions: [], orders: [], cashDelta: 0 };
  }
}

function saveSimState(state: SimStorageState): void {
  try {
    localStorage.setItem(SIM_STORAGE_KEY, JSON.stringify(state));
  } catch {
    // ignore storage quota failures
  }
}

interface TradingStore {
  portfolio: PortfolioSnapshot | null;
  openPositions: Position[];
  closedCount: number;
  botStatus: BotStatus | null;
  logs: BotLogEntry[];
  ticks: Record<string, LiveTick>;
  wsConnected: boolean;
  wsReconnecting: boolean;
  lastWsUpdate: string | null;
  toasts: ToastItem[];

  // Local manual paper-trading sandbox fallback
  simPositions: Position[];
  simOrders: Order[];
  simCashDelta: number;

  setPortfolio: (portfolio: PortfolioSnapshot) => void;
  setPositions: (openPositions: Position[], closedCount: number) => void;
  setBotStatus: (botStatus: BotStatus) => void;
  setLogs: (logs: BotLogEntry[]) => void;
  setTicks: (ticks: Record<string, LiveTick>) => void;
  setWsConnected: (connected: boolean, reconnecting?: boolean) => void;
  touchWsUpdate: () => void;

  addToast: (toast: Omit<ToastItem, 'id' | 'createdAt'>) => void;
  removeToast: (id: string) => void;

  placeSimulatedOrder: (input: {
    symbol: string;
    side: 'LONG' | 'SHORT';
    quantity: number;
    price: number;
    stopLoss: number;
    target1: number;
    target2: number;
    target3: number;
    notes?: string;
  }) => void;
  closeSimulatedPosition: (positionId: number, exitPrice?: number) => void;
  clearSimulatedData: () => void;
}

const initialSim = typeof window !== 'undefined' ? loadSimState() : { positions: [], orders: [], cashDelta: 0 };

export const useStore = create<TradingStore>((set, get) => ({
  portfolio: null,
  openPositions: [],
  closedCount: 0,
  botStatus: null,
  logs: [],
  ticks: {},
  wsConnected: false,
  wsReconnecting: false,
  lastWsUpdate: null,
  toasts: [],

  simPositions: initialSim.positions,
  simOrders: initialSim.orders,
  simCashDelta: initialSim.cashDelta,

  setPortfolio: (portfolio) => set({ portfolio }),

  setPositions: (openPositions, closedCount) =>
    set({ openPositions, closedCount }),

  setBotStatus: (botStatus) => set({ botStatus }),

  setLogs: (logs) => set({ logs }),

  setTicks: (ticks) => set({ ticks }),

  setWsConnected: (wsConnected, wsReconnecting = false) =>
    set({ wsConnected, wsReconnecting }),

  touchWsUpdate: () => set({ lastWsUpdate: new Date().toISOString() }),

  addToast: (toast) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    const next: ToastItem = { ...toast, id, createdAt: Date.now() };
    set((state) => ({
      toasts: [next, ...state.toasts].slice(0, 5),
    }));
    window.setTimeout(() => {
      get().removeToast(id);
    }, 5500);
  },

  removeToast: (id) =>
    set((state) => ({
      toasts: state.toasts.filter((t) => t.id !== id),
    })),

  placeSimulatedOrder: (input) => {
    const now = new Date();
    const ts = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(
      now.getDate()
    ).padStart(2, '0')} ${String(now.getHours()).padStart(2, '0')}:${String(
      now.getMinutes()
    ).padStart(2, '0')}:${String(now.getSeconds()).padStart(2, '0')}`;

    const id = Date.now();
    const orderValue = Number((input.price * input.quantity).toFixed(2));
    const commission = Number((orderValue * 0.0003).toFixed(2));
    const riskAtSl =
      input.stopLoss > 0
        ? Number((Math.abs(input.price - input.stopLoss) * input.quantity).toFixed(2))
        : 0;

    const newPos: Position = {
      id,
      symbol: input.symbol.toUpperCase().trim(),
      side: input.side,
      quantity: input.quantity,
      entry_price: input.price,
      current_price: input.price,
      stop_loss: input.stopLoss,
      target_1: input.target1,
      target_2: input.target2,
      target_3: input.target3,
      unrealized_pnl: 0,
      unrealized_pnl_pct: 0,
      status: 'OPEN',
      entry_time: ts,
      exit_time: '',
      exit_price: 0,
      realized_pnl: 0,
      grade: 'MANUAL',
      confluence_score: 0,
      notes: input.notes || 'Manual Paper Order [LOCAL_SIM]',
      is_fno: /\s(CE|PE)$/i.test(input.symbol.trim()),
      position_type: /\s(CE|PE)$/i.test(input.symbol.trim()) ? 'F&O' : 'Equity',
      segment: 'EQUITY',
      expiry: null,
      trade_mode: 'INTRADAY',
      flag: 'MANUAL',
      flags: ['MANUAL', 'LOCAL_SIM'],
      strategy: 'Manual Entry',
      parsed_notes: {
        type: /\s(CE|PE)$/i.test(input.symbol.trim()) ? 'F&O' : 'Equity',
        segment: 'EQUITY',
        underlying: input.symbol.toUpperCase().split(/\s+/)[0] || input.symbol,
        flag: 'MANUAL',
        flags: ['MANUAL'],
        source: 'Manual',
      },
      capital_used: orderValue,
      current_value: orderValue,
      risk_at_sl: riskAtSl,
      r_multiple: 0,
      is_simulated: true,
    };

    const newOrder: Order = {
      id: id + 1,
      symbol: newPos.symbol,
      side: input.side === 'LONG' ? 'BUY' : 'SELL',
      order_type: 'MARKET',
      quantity: input.quantity,
      price: input.price,
      stop_price: input.stopLoss,
      filled_price: input.price,
      status: 'FILLED',
      timestamp: ts,
      fill_timestamp: ts,
      commission,
      notes: newPos.notes,
      is_fno: newPos.is_fno,
      position_type: newPos.position_type,
      order_value: orderValue,
      event_type: 'ORDER_EXECUTED',
      is_simulated: true,
    };

    set((state) => {
      const nextPositions = [newPos, ...state.simPositions];
      const nextOrders = [newOrder, ...state.simOrders];
      const nextCashDelta = state.simCashDelta - (orderValue + commission);
      saveSimState({
        positions: nextPositions,
        orders: nextOrders,
        cashDelta: nextCashDelta,
      });
      return {
        simPositions: nextPositions,
        simOrders: nextOrders,
        simCashDelta: nextCashDelta,
      };
    });
  },

  closeSimulatedPosition: (positionId, exitPrice) => {
    const now = new Date();
    const ts = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(
      now.getDate()
    ).padStart(2, '0')} ${String(now.getHours()).padStart(2, '0')}:${String(
      now.getMinutes()
    ).padStart(2, '0')}:${String(now.getSeconds()).padStart(2, '0')}`;

    set((state) => {
      const target = state.simPositions.find((p) => p.id === positionId);
      if (!target) return state;

      const px = exitPrice && exitPrice > 0 ? exitPrice : target.current_price;
      const pnl =
        target.side === 'LONG'
          ? (px - target.entry_price) * target.quantity
          : (target.entry_price - px) * target.quantity;
      const exitVal = Number((px * target.quantity).toFixed(2));
      const commission = Number((exitVal * 0.0003).toFixed(2));

      const closeOrder: Order = {
        id: Date.now(),
        symbol: target.symbol,
        side: target.side === 'LONG' ? 'SELL' : 'BUY',
        order_type: 'MARKET',
        quantity: target.quantity,
        price: px,
        stop_price: 0,
        filled_price: px,
        status: 'FILLED',
        timestamp: ts,
        fill_timestamp: ts,
        commission,
        notes: `Manual Position Closure [LOCAL_SIM] | Realized P&L: ₹${pnl.toFixed(2)}`,
        is_fno: target.is_fno,
        position_type: target.position_type,
        order_value: exitVal,
        event_type: 'POSITION_CLOSED',
        is_simulated: true,
      };

      const nextPositions = state.simPositions.filter((p) => p.id !== positionId);
      const nextOrders = [closeOrder, ...state.simOrders];
      const nextCashDelta = state.simCashDelta + exitVal - commission;

      saveSimState({
        positions: nextPositions,
        orders: nextOrders,
        cashDelta: nextCashDelta,
      });

      return {
        simPositions: nextPositions,
        simOrders: nextOrders,
        simCashDelta: nextCashDelta,
      };
    });
  },

  clearSimulatedData: () => {
    saveSimState({ positions: [], orders: [], cashDelta: 0 });
    set({ simPositions: [], simOrders: [], simCashDelta: 0 });
  },
}));
