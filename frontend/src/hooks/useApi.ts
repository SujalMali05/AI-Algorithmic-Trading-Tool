import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { formatCurrency } from '../lib/utils';
import { useStore } from '../store/useStore';
import type {
  ActionResponse,
  AutoTraderConfigUpdate,
  BacktestRequestPayload,
  BacktestResultData,
  BotActionResponse,
  BotConfigUpdateResponse,
  BotLogEntry,
  BotScanResponse,
  BotStatus,
  BrokerStatus,
  ClosePositionPayload,
  ClosePositionResponse,
  EquityCurvePoint,
  IndexBreadthData,
  ManualOrderPayload,
  MarketIndices,
  MarketSession,
  OptionChainData,
  Order,
  PerformanceStats,
  PortfolioSnapshot,
  Position,
  StockAnalysisData,
  StockCandles,
  StockPrice,
} from '../types/trading';

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) || '';

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
    ...init,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = (await res.json()) as { detail?: string; message?: string };
      detail = errBody.detail || errBody.message || detail;
    } catch {
      // ignore non-json body
    }
    throw new Error(detail);
  }

  return (await res.json()) as T;
}

export function usePortfolio() {
  return useQuery<PortfolioSnapshot>({
    queryKey: ['portfolio'],
    queryFn: () => fetchJson<PortfolioSnapshot>('/api/portfolio'),
    refetchInterval: 15000,
  });
}

export function useOpenPositions() {
  return useQuery<Position[]>({
    queryKey: ['positions', 'open'],
    queryFn: () => fetchJson<Position[]>('/api/positions/open'),
    refetchInterval: 15000,
  });
}

export function useClosedPositions(limit = 200) {
  return useQuery<Position[]>({
    queryKey: ['positions', 'closed', limit],
    queryFn: () => fetchJson<Position[]>(`/api/positions/closed?limit=${limit}`),
    refetchInterval: 30000,
  });
}

export function useOrders(limit = 200) {
  return useQuery<Order[]>({
    queryKey: ['orders', limit],
    queryFn: () => fetchJson<Order[]>(`/api/orders?limit=${limit}`),
    refetchInterval: 30000,
  });
}

export function useStats() {
  return useQuery<PerformanceStats>({
    queryKey: ['stats'],
    queryFn: () => fetchJson<PerformanceStats>('/api/stats'),
    refetchInterval: 30000,
  });
}

export function useEquityCurve() {
  return useQuery<EquityCurvePoint[]>({
    queryKey: ['equity-curve'],
    queryFn: () => fetchJson<EquityCurvePoint[]>('/api/equity-curve'),
    refetchInterval: 30000,
  });
}

export function useBotStatus() {
  return useQuery<BotStatus>({
    queryKey: ['bot', 'status'],
    queryFn: () => fetchJson<BotStatus>('/api/bot/status'),
    refetchInterval: 15000,
  });
}

export function useBotLogs(limit = 200) {
  return useQuery<BotLogEntry[]>({
    queryKey: ['bot', 'logs', limit],
    queryFn: () => fetchJson<BotLogEntry[]>(`/api/bot/logs?limit=${limit}`),
    refetchInterval: 15000,
  });
}

export function useBrokerStatus() {
  return useQuery<BrokerStatus>({
    queryKey: ['broker', 'status'],
    queryFn: () => fetchJson<BrokerStatus>('/api/broker/status'),
    refetchInterval: 15000,
  });
}

export function useMarketSession() {
  return useQuery<MarketSession>({
    queryKey: ['market', 'session'],
    queryFn: () => fetchJson<MarketSession>('/api/market/session'),
    refetchInterval: 30000,
  });
}

export function useMarketIndices() {
  return useQuery<MarketIndices>({
    queryKey: ['market', 'indices'],
    queryFn: () => fetchJson<MarketIndices>('/api/market/indices'),
    refetchInterval: 20000,
  });
}

export function useStockPrice(symbol: string) {
  return useQuery<StockPrice>({
    queryKey: ['stock', 'price', symbol],
    queryFn: () => fetchJson<StockPrice>(`/api/stock/${encodeURIComponent(symbol)}/price`),
    enabled: Boolean(symbol.trim()),
    refetchInterval: 15000,
    retry: 1,
  });
}

export function useStockCandles(
  symbol: string,
  period = '3mo',
  interval = '1d'
) {
  return useQuery<StockCandles>({
    queryKey: ['stock', 'candles', symbol, period, interval],
    queryFn: () =>
      fetchJson<StockCandles>(
        `/api/stock/${encodeURIComponent(symbol)}/candles?period=${encodeURIComponent(
          period
        )}&interval=${encodeURIComponent(interval)}`
      ),
    enabled: Boolean(symbol.trim()),
    retry: 1,
  });
}

export function useStartBot() {
  const queryClient = useQueryClient();
  const setBotStatus = useStore((s) => s.setBotStatus);
  const addToast = useStore((s) => s.addToast);

  return useMutation<BotActionResponse, Error>({
    mutationFn: () => fetchJson<BotActionResponse>('/api/bot/start', { method: 'POST' }),
    onSuccess: (data) => {
      setBotStatus(data.bot_status);
      queryClient.setQueryData(['bot', 'status'], data.bot_status);
      addToast({
        title: 'AutoTrader Activated',
        description: data.message,
        variant: 'profit',
      });
    },
    onError: (err) => {
      addToast({
        title: 'Failed to Start AutoTrader',
        description: err.message,
        variant: 'loss',
      });
    },
  });
}

export function useStopBot() {
  const queryClient = useQueryClient();
  const setBotStatus = useStore((s) => s.setBotStatus);
  const addToast = useStore((s) => s.addToast);

  return useMutation<BotActionResponse, Error>({
    mutationFn: () => fetchJson<BotActionResponse>('/api/bot/stop', { method: 'POST' }),
    onSuccess: (data) => {
      setBotStatus(data.bot_status);
      queryClient.setQueryData(['bot', 'status'], data.bot_status);
      addToast({
        title: 'AutoTrader Paused',
        description: data.message,
        variant: 'warning',
      });
    },
    onError: (err) => {
      addToast({
        title: 'Failed to Stop AutoTrader',
        description: err.message,
        variant: 'loss',
      });
    },
  });
}

export function useScanOnce() {
  const queryClient = useQueryClient();
  const setBotStatus = useStore((s) => s.setBotStatus);
  const addToast = useStore((s) => s.addToast);

  return useMutation<BotScanResponse, Error>({
    mutationFn: () => fetchJson<BotScanResponse>('/api/bot/scan', { method: 'POST' }),
    onSuccess: (data) => {
      setBotStatus(data.bot_status);
      queryClient.setQueryData(['bot', 'status'], data.bot_status);
      queryClient.invalidateQueries({ queryKey: ['portfolio'] });
      queryClient.invalidateQueries({ queryKey: ['positions'] });
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['bot', 'logs'] });
      addToast({
        title: `Scan Complete (${data.status})`,
        description: `New trades: ${data.trades_placed} · Closed: ${data.closed}`,
        variant: data.trades_placed > 0 ? 'profit' : 'info',
      });
    },
    onError: (err) => {
      addToast({
        title: 'Manual Scan Failed',
        description: err.message,
        variant: 'loss',
      });
    },
  });
}

export function useUpdateConfig() {
  const queryClient = useQueryClient();
  const setBotStatus = useStore((s) => s.setBotStatus);
  const addToast = useStore((s) => s.addToast);

  return useMutation<BotConfigUpdateResponse, Error, AutoTraderConfigUpdate>({
    mutationFn: (payload) =>
      fetchJson<BotConfigUpdateResponse>('/api/bot/config', {
        method: 'PUT',
        body: JSON.stringify(payload),
      }),
    onSuccess: (data) => {
      setBotStatus(data.bot_status);
      queryClient.setQueryData(['bot', 'status'], data.bot_status);
      addToast({
        title: 'Configuration Saved',
        description: data.message,
        variant: 'profit',
      });
    },
    onError: (err) => {
      addToast({
        title: 'Config Update Failed',
        description: err.message,
        variant: 'loss',
      });
    },
  });
}

export function useClearBotLogs() {
  const queryClient = useQueryClient();
  const setLogs = useStore((s) => s.setLogs);
  const addToast = useStore((s) => s.addToast);

  return useMutation<ActionResponse, Error>({
    mutationFn: () => fetchJson<ActionResponse>('/api/bot/logs', { method: 'DELETE' }),
    onSuccess: (data) => {
      setLogs([]);
      queryClient.setQueryData(['bot', 'logs', 200], []);
      addToast({
        title: 'Console Cleared',
        description: data.message,
        variant: 'info',
      });
    },
    onError: (err) => {
      addToast({
        title: 'Failed to Clear Logs',
        description: err.message,
        variant: 'loss',
      });
    },
  });
}

export async function fetchStockQuoteDirect(symbol: string): Promise<StockPrice> {
  return fetchJson<StockPrice>(`/api/stock/${encodeURIComponent(symbol)}/price`);
}

export function usePlaceManualOrder() {
  const queryClient = useQueryClient();
  const addToast = useStore((s) => s.addToast);

  return useMutation<Order, Error, ManualOrderPayload>({
    mutationFn: (payload) =>
      fetchJson<Order>('/api/orders', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    onSuccess: (order) => {
      queryClient.invalidateQueries({ queryKey: ['portfolio'] });
      queryClient.invalidateQueries({ queryKey: ['positions'] });
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      addToast({
        title: `Order Executed: ${order.symbol}`,
        description: `${order.side} ${order.quantity} @ ${formatCurrency(order.filled_price || order.price)}`,
        variant: 'profit',
      });
    },
    onError: (err) => {
      addToast({
        title: 'Order Rejected',
        description: err.message,
        variant: 'loss',
      });
    },
  });
}

export function useClosePosition() {
  const queryClient = useQueryClient();
  const addToast = useStore((s) => s.addToast);

  return useMutation<ClosePositionResponse, Error, ClosePositionPayload>({
    mutationFn: ({ positionId, ...body }) =>
      fetchJson<ClosePositionResponse>(`/api/positions/${positionId}/close`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['portfolio'] });
      queryClient.invalidateQueries({ queryKey: ['positions'] });
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['stats'] });
      addToast({
        title: `Position Closed: ${res.symbol}`,
        description: `${res.quantity} qty @ ${formatCurrency(res.exit_price)} · P&L: ${formatCurrency(res.pnl, true)}`,
        variant: res.pnl >= 0 ? 'profit' : 'loss',
      });
    },
    onError: (err) => {
      addToast({
        title: 'Failed to Close Position',
        description: err.message,
        variant: 'loss',
      });
    },
  });
}

export function useBrokerLogin() {
  const queryClient = useQueryClient();
  const addToast = useStore((s) => s.addToast);

  return useMutation<ActionResponse, Error>({
    mutationFn: () => fetchJson<ActionResponse>('/api/broker/login', { method: 'POST' }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['broker', 'status'] });
      addToast({
        title: 'Broker Session Authenticated',
        description: res.message,
        variant: 'profit',
      });
    },
    onError: (err) => {
      addToast({
        title: 'Broker Login Failed',
        description: err.message,
        variant: 'loss',
      });
    },
  });
}

export function useSyncScripMaster() {
  const queryClient = useQueryClient();
  const addToast = useStore((s) => s.addToast);

  return useMutation<ActionResponse, Error>({
    mutationFn: () =>
      fetchJson<ActionResponse>('/api/broker/sync-scrip-master', { method: 'POST' }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['broker', 'status'] });
      addToast({
        title: 'Scrip Master Synced',
        description: res.message,
        variant: 'profit',
      });
    },
    onError: (err) => {
      addToast({
        title: 'Scrip Master Sync Failed',
        description: err.message,
        variant: 'loss',
      });
    },
  });
}

export function useStartBrokerSocket() {
  const queryClient = useQueryClient();
  const addToast = useStore((s) => s.addToast);

  return useMutation<ActionResponse, Error>({
    mutationFn: () =>
      fetchJson<ActionResponse>('/api/broker/websocket/start', { method: 'POST' }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['broker', 'status'] });
      addToast({
        title: 'Live Exchange Socket Active',
        description: res.message,
        variant: 'profit',
      });
    },
    onError: (err) => {
      addToast({
        title: 'Failed to Start Socket Feed',
        description: err.message,
        variant: 'loss',
      });
    },
  });
}

export function useStopBrokerSocket() {
  const queryClient = useQueryClient();
  const addToast = useStore((s) => s.addToast);

  return useMutation<ActionResponse, Error>({
    mutationFn: () =>
      fetchJson<ActionResponse>('/api/broker/websocket/stop', { method: 'POST' }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['broker', 'status'] });
      addToast({
        title: 'Exchange Socket Paused',
        description: res.message,
        variant: 'warning',
      });
    },
    onError: (err) => {
      addToast({
        title: 'Failed to Stop Socket Feed',
        description: err.message,
        variant: 'loss',
      });
    },
  });
}

export function useOptionChain(indexSymbol: string, numStrikes = 10) {
  return useQuery<OptionChainData>({
    queryKey: ['fno', 'option-chain', indexSymbol, numStrikes],
    queryFn: () =>
      fetchJson<OptionChainData>(
        `/api/fno/option-chain/${encodeURIComponent(indexSymbol)}?num_strikes=${numStrikes}`
      ),
    enabled: Boolean(indexSymbol),
    refetchInterval: 30000,
    retry: 1,
  });
}

export function useIndexBreadth(indexSymbol: string, interval = '5m') {
  return useQuery<IndexBreadthData>({
    queryKey: ['breadth', indexSymbol, interval],
    queryFn: () =>
      fetchJson<IndexBreadthData>(
        `/api/breadth/${encodeURIComponent(indexSymbol)}?interval=${encodeURIComponent(interval)}`
      ),
    enabled: ['NIFTY', 'BANKNIFTY', 'SENSEX'].includes(indexSymbol.toUpperCase()),
    refetchInterval: 45000,
    retry: 1,
  });
}

export function useStockAnalysis(symbol: string, period = '3mo', interval = '1d') {
  return useQuery<StockAnalysisData>({
    queryKey: ['stock', 'analysis', symbol, period, interval],
    queryFn: () =>
      fetchJson<StockAnalysisData>(
        `/api/stock/${encodeURIComponent(symbol)}/analysis?period=${encodeURIComponent(
          period
        )}&interval=${encodeURIComponent(interval)}`
      ),
    enabled: Boolean(symbol.trim()),
    retry: 1,
  });
}

export function useRunBacktest() {
  const addToast = useStore((s) => s.addToast);

  return useMutation<BacktestResultData, Error, BacktestRequestPayload>({
    mutationFn: (payload) =>
      fetchJson<BacktestResultData>('/api/backtest/run', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    onSuccess: (res) => {
      addToast({
        title: `Backtest Complete: ${res.symbol}`,
        description: `${res.total_trades} trades · Return: ${res.total_return_pct >= 0 ? '+' : ''}${res.total_return_pct.toFixed(2)}%`,
        variant: res.total_return >= 0 ? 'profit' : 'warning',
      });
    },
    onError: (err) => {
      addToast({
        title: 'Backtest Failed',
        description: err.message,
        variant: 'loss',
      });
    },
  });
}
