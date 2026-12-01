import { useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useStore } from '../store/useStore';
import type {
  BotLogEntry,
  BotStatus,
  LiveTick,
  PortfolioSnapshot,
  Position,
} from '../types/trading';
import { formatCurrency } from '../lib/utils';

interface WsPayload {
  type: 'portfolio' | 'positions' | 'bot_status' | 'logs' | 'ticks' | 'pong' | string;
  data: unknown;
}

function resolveWebSocketUrl(): string {
  const custom = import.meta.env.VITE_WS_URL as string | undefined;
  if (custom) return custom;
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${protocol}//${window.location.host}/ws/live`;
}

export function useWebSocket(): void {
  const queryClient = useQueryClient();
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

  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;
    let isDisposed = false;
    let retryAttempt = 0;

    const connect = () => {
      if (isDisposed) return;

      const url = resolveWebSocketUrl();
      try {
        ws = new WebSocket(url);
      } catch {
        setWsConnected(false, true);
        scheduleReconnect();
        return;
      }

      ws.onopen = () => {
        if (isDisposed) return;
        retryAttempt = 0;
        setWsConnected(true, false);

        if (pingTimer !== null) window.clearInterval(pingTimer);
        pingTimer = window.setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send('ping');
          }
        }, 25000);
      };

      ws.onmessage = (event) => {
        if (isDisposed) return;
        try {
          const msg = JSON.parse(event.data) as WsPayload;
          touchWsUpdate();

          switch (msg.type) {
            case 'portfolio': {
              const snap = msg.data as PortfolioSnapshot;
              setPortfolio(snap);
              queryClient.setQueryData(['portfolio'], snap);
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
                      title: `Position Opened: ${pos.symbol}`,
                      description: `${pos.side} ${pos.quantity} @ ${formatCurrency(pos.entry_price)}`,
                      variant: 'info',
                    });
                  }
                }
              }
              prevOpenIdsRef.current = new Set(openList.map((p) => p.id));

              if (openedNewPosition) {
                queryClient.invalidateQueries({ queryKey: ['orders'] });
              }

              if (
                prevClosedCountRef.current !== null &&
                closedCount > prevClosedCountRef.current
              ) {
                const diff = closedCount - prevClosedCountRef.current;
                addToast({
                  title: `${diff} Trade${diff > 1 ? 's' : ''} Closed`,
                  description: 'Portfolio & execution ledger updated live.',
                  variant: 'profit',
                });
                queryClient.invalidateQueries({ queryKey: ['positions', 'closed'] });
                queryClient.invalidateQueries({ queryKey: ['orders'] });
                queryClient.invalidateQueries({ queryKey: ['stats'] });
                queryClient.invalidateQueries({ queryKey: ['equity-curve'] });
              }
              prevClosedCountRef.current = closedCount;

              setPositions(openList, closedCount);
              queryClient.setQueryData(['positions', 'open'], openList);
              break;
            }
            case 'bot_status': {
              const status = msg.data as BotStatus;
              setBotStatus(status);
              queryClient.setQueryData(['bot', 'status'], status);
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
                    title: 'AutoTrader Trade Event',
                    description: top.message,
                    variant: 'profit',
                  });
                  queryClient.invalidateQueries({ queryKey: ['orders'] });
                  queryClient.invalidateQueries({ queryKey: ['positions', 'closed'] });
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

    return () => {
      isDisposed = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (pingTimer !== null) window.clearInterval(pingTimer);
      if (ws) {
        ws.onclose = null;
        ws.close();
      }
      setWsConnected(false, false);
    };
  }, [
    addToast,
    queryClient,
    setBotStatus,
    setLogs,
    setPortfolio,
    setPositions,
    setTicks,
    setWsConnected,
    touchWsUpdate,
  ]);
}
