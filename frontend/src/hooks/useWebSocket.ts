import { useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useStore } from '../store/useStore';
import type {
  BotLogEntry,
  BotStatus,
  LiveTick,
  PortfolioSnapshot,
  Position,
  TradingEnvironmentSummary,
} from '../types/trading';
import { formatCurrency } from '../lib/utils';

interface WsPayload {
  type:
    | 'portfolio'
    | 'positions'
    | 'bot_status'
    | 'logs'
    | 'ticks'
    | 'environments'
    | 'pong'
    | string;
  data: unknown;
}

function resolveWebSocketUrl(envId: string): string {
  const custom = import.meta.env.VITE_WS_URL as string | undefined;
  const base = custom
    ? custom
    : `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}/ws/live`;
  const sep = base.includes('?') ? '&' : '?';
  return `${base}${sep}env=${encodeURIComponent(envId)}`;
}

export function useWebSocket(): void {
  const queryClient = useQueryClient();
  const activeEnv = useStore((s) => s.activeEnv);
  const setEnvironments = useStore((s) => s.setEnvironments);
  const setPortfolio = useStore((s) => s.setPortfolio);
  const setPositions = useStore((s) => s.setPositions);
  const setBotStatus = useStore((s) => s.setBotStatus);
  const setLogs = useStore((s) => s.setLogs);
  const setTicks = useStore((s) => s.setTicks);
  const setWsConnected = useStore((s) => s.setWsConnected);
  const touchWsUpdate = useStore((s) => s.touchWsUpdate);
  const addToast = useStore((s) => s.addToast);

  const prevOpenIdsRef = useRef<Set<number> | null>(null);
  const prevClosedCountRef = useRef<number | null>(null);
  const prevTopLogKeyRef = useRef<string | null>(null);
  const lastMessageAtRef = useRef<number>(0);
  const hasConnectedOnceRef = useRef<boolean>(false);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;
    let isDisposed = false;
    let retryAttempt = 0;
    let lastResumeRefreshAt = 0;

    prevOpenIdsRef.current = null;
    prevClosedCountRef.current = null;
    prevTopLogKeyRef.current = null;

    const refreshActiveQueries = () => {
      queryClient.invalidateQueries({ queryKey: ['environments'] });
      queryClient.invalidateQueries({ queryKey: ['market', 'indices'] });
      queryClient.invalidateQueries({ queryKey: ['portfolio', activeEnv] });
      queryClient.invalidateQueries({ queryKey: ['positions', 'open', activeEnv] });
      queryClient.invalidateQueries({ queryKey: ['positions', 'closed', activeEnv] });
      queryClient.invalidateQueries({ queryKey: ['orders', activeEnv] });
      queryClient.invalidateQueries({ queryKey: ['stats', activeEnv] });
      queryClient.invalidateQueries({ queryKey: ['equity-curve', activeEnv] });
      queryClient.invalidateQueries({ queryKey: ['bot', 'status', activeEnv] });
      queryClient.invalidateQueries({ queryKey: ['bot', 'logs', activeEnv] });
    };

    const connect = () => {
      if (isDisposed) return;

      const url = resolveWebSocketUrl(activeEnv);
      try {
        ws = new WebSocket(url);
      } catch {
        setWsConnected(false, true);
        scheduleReconnect();
        return;
      }

      ws.onopen = () => {
        if (isDisposed) return;
        const wasReconnect = hasConnectedOnceRef.current;
        hasConnectedOnceRef.current = true;
        retryAttempt = 0;
        lastMessageAtRef.current = Date.now();
        setWsConnected(true, false);

        if (wasReconnect) {
          refreshActiveQueries();
        }

        if (pingTimer !== null) window.clearInterval(pingTimer);
        pingTimer = window.setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send('ping');
          }
        }, 25000);
      };

      ws.onmessage = (event) => {
        if (isDisposed) return;
        lastMessageAtRef.current = Date.now();
        try {
          const msg = JSON.parse(event.data) as WsPayload;
          touchWsUpdate();

          switch (msg.type) {
            case 'portfolio': {
              const snap = msg.data as PortfolioSnapshot;
              setPortfolio(snap);
              queryClient.setQueryData(['portfolio', activeEnv], snap);
              break;
            }
            case 'positions': {
              const payload = msg.data as { open: Position[]; closed_count: number };
              const openList = Array.isArray(payload?.open) ? payload.open : [];
              const closedCount = Number(payload?.closed_count ?? 0);

              let openedNewPosition = false;
              if (prevOpenIdsRef.current !== null) {
                for (const pos of openList) {
                  if (!prevOpenIdsRef.current.has(pos.id)) {
                    openedNewPosition = true;
                    addToast({
                      title: `[${activeEnv.toUpperCase()}] Opened: ${pos.symbol}`,
                      description: `${pos.side} ${pos.quantity} @ ${formatCurrency(pos.entry_price)}`,
                      variant: 'info',
                    });
                  }
                }
              }
              prevOpenIdsRef.current = new Set(openList.map((p) => p.id));

              if (openedNewPosition) {
                queryClient.invalidateQueries({ queryKey: ['orders', activeEnv] });
              }

              if (
                prevClosedCountRef.current !== null &&
                closedCount > prevClosedCountRef.current
              ) {
                const diff = closedCount - prevClosedCountRef.current;
                addToast({
                  title: `[${activeEnv.toUpperCase()}] ${diff} Trade${diff > 1 ? 's' : ''} Closed`,
                  description: 'Portfolio & execution ledger updated live.',
                  variant: 'profit',
                });
                queryClient.invalidateQueries({ queryKey: ['positions', 'closed', activeEnv] });
                queryClient.invalidateQueries({ queryKey: ['orders', activeEnv] });
                queryClient.invalidateQueries({ queryKey: ['stats', activeEnv] });
                queryClient.invalidateQueries({ queryKey: ['equity-curve', activeEnv] });
              }
              prevClosedCountRef.current = closedCount;

              setPositions(openList, closedCount);
              queryClient.setQueryData(['positions', 'open', activeEnv], openList);
              break;
            }
            case 'bot_status': {
              const status = msg.data as BotStatus;
              setBotStatus(status);
              queryClient.setQueryData(['bot', 'status', activeEnv], status);
              break;
            }
            case 'logs': {
              const incomingLogs = Array.isArray(msg.data)
                ? (msg.data as BotLogEntry[])
                : [];
              if (incomingLogs.length > 0) {
                const top = incomingLogs[0];
                const topKey = `${top.time}|${top.level}|${top.message}`;
                if (
                  prevTopLogKeyRef.current !== null &&
                  prevTopLogKeyRef.current !== topKey &&
                  top.level === 'TRADE'
                ) {
                  addToast({
                    title: `AutoTrader (${activeEnv.toUpperCase()}) Trade Event`,
                    description: top.message,
                    variant: 'profit',
                  });
                  queryClient.invalidateQueries({ queryKey: ['orders', activeEnv] });
                  queryClient.invalidateQueries({ queryKey: ['positions', 'closed', activeEnv] });
                }
                prevTopLogKeyRef.current = topKey;
              }
              setLogs(incomingLogs);
              break;
            }
            case 'ticks': {
              const tickMap = (msg.data ?? {}) as Record<string, LiveTick>;
              setTicks(tickMap);
              break;
            }
            case 'environments': {
              const envList = Array.isArray(msg.data)
                ? (msg.data as TradingEnvironmentSummary[])
                : [];
              if (envList.length > 0) {
                setEnvironments(envList);
                queryClient.setQueryData(['environments'], envList);
              }
              break;
            }
            default:
              break;
          }
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        if (pingTimer !== null) {
          window.clearInterval(pingTimer);
          pingTimer = null;
        }
        if (!isDisposed) {
          setWsConnected(false, true);
          scheduleReconnect();
        }
      };

      ws.onerror = () => {
        if (!isDisposed) {
          ws?.close();
        }
      };
    };

    const scheduleReconnect = () => {
      if (isDisposed) return;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      const delay = Math.min(1500 * Math.pow(1.4, retryAttempt), 6000);
      retryAttempt += 1;
      reconnectTimer = window.setTimeout(connect, delay);
    };

    connect();

    const handleResume = () => {
      if (isDisposed || document.visibilityState === 'hidden') return;
      const now = Date.now();
      if (now - lastResumeRefreshAt > 4000) {
        lastResumeRefreshAt = now;
        refreshActiveQueries();
      }
      const wsStale =
        !ws ||
        ws.readyState !== WebSocket.OPEN ||
        (lastMessageAtRef.current > 0 && now - lastMessageAtRef.current > 7000);
      if (wsStale) {
        retryAttempt = 0;
        if (reconnectTimer !== null) {
          window.clearTimeout(reconnectTimer);
          reconnectTimer = null;
        }
        if (ws) {
          ws.onclose = null;
          ws.close();
          ws = null;
        }
        connect();
      }
    };

    document.addEventListener('visibilitychange', handleResume);
    window.addEventListener('focus', handleResume);

    return () => {
      isDisposed = true;
      document.removeEventListener('visibilitychange', handleResume);
      window.removeEventListener('focus', handleResume);
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (pingTimer !== null) window.clearInterval(pingTimer);
      if (ws) {
        ws.onclose = null;
        ws.close();
      }
      setWsConnected(false, false);
    };
  }, [
    activeEnv,
    addToast,
    queryClient,
    setBotStatus,
    setEnvironments,
    setLogs,
    setPortfolio,
    setPositions,
    setTicks,
    setWsConnected,
    touchWsUpdate,
  ]);
}
