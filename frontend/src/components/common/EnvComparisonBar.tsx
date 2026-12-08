import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ExternalLink, Play, RotateCcw, Square, Wallet } from 'lucide-react';
import {
  useEnvironments,
  useResetTestEnvironment,
  useStartBot,
  useStopBot,
} from '../../hooks/useApi';
import { useStore } from '../../store/useStore';
import { buildEnvSearch, cn, formatCurrency, formatPercent } from '../../lib/utils';
import type { TradingEnvId } from '../../types/trading';

const FALLBACK_CARDS: Array<{ id: TradingEnvId; label: string; capital: number }> = [
  { id: 'main', label: 'Main (Active)', capital: 1000000 },
  { id: '10k', label: 'Test ₹10,000', capital: 10000 },
  { id: '20k', label: 'Test ₹20,000', capital: 20000 },
  { id: '30k', label: 'Test ₹30,000', capital: 30000 },
];

export function EnvComparisonBar() {
  const location = useLocation();
  const navigate = useNavigate();
  const activeEnv = useStore((s) => s.activeEnv);
  const setActiveEnv = useStore((s) => s.setActiveEnv);

  const selectEnvironment = (envId: TradingEnvId, openInNewTab = false) => {
    const search = buildEnvSearch(location.search, envId);
    if (openInNewTab) {
      window.open(`${location.pathname}${search}`, '_blank', 'noopener,noreferrer');
      return;
    }
    setActiveEnv(envId);
    navigate({ pathname: location.pathname, search });
  };
  const wsEnvironments = useStore((s) => s.environments);
  const { data: restEnvironments } = useEnvironments();

  const startBot = useStartBot();
  const stopBot = useStopBot();
  const resetEnv = useResetTestEnvironment();

  const environments = wsEnvironments.length > 0 ? wsEnvironments : (restEnvironments ?? []);

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 2xl:grid-cols-4 gap-3">
      {FALLBACK_CARDS.map((card) => {
        const env = environments.find((e) => e.id === card.id);
        const isSelected = activeEnv === card.id;
        const botRunning = Boolean(env?.bot_running);
        const totalValue = env?.total_value ?? card.capital;
        const totalPnl = env?.total_pnl ?? 0;
        const totalPnlPct = env?.total_pnl_pct ?? 0;
        const up = totalPnl >= 0;

        return (
          <div
            key={card.id}
            onClick={(e) => selectEnvironment(card.id, e.ctrlKey || e.metaKey)}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                selectEnvironment(card.id);
              }
            }}
            className={cn(
              'rounded-xl border p-3.5 transition-all cursor-pointer select-none',
              isSelected
                ? 'border-profit/70 bg-bg-secondary ring-1 ring-profit/30 shadow-sm'
                : 'border-border bg-bg-secondary/70 hover:border-border-muted hover:bg-bg-card/70'
            )}
          >
            <div className="flex items-center justify-between gap-2 mb-2">
              <div className="flex items-center gap-2 min-w-0">
                <Wallet
                  className={cn(
                    'h-4 w-4 shrink-0',
                    isSelected ? 'text-profit' : 'text-text-secondary'
                  )}
                />
                <span className="text-sm font-bold text-text-primary truncate">
                  {env?.label ?? card.label}
                </span>
                {isSelected && (
                  <span className="rounded bg-profit/20 px-1.5 py-0.5 text-[10px] font-bold text-profit">
                    VIEWING
                  </span>
                )}
              </div>

              <div
                className="flex items-center gap-1.5"
                onClick={(e) => e.stopPropagation()}
              >
                <Link
                  to={{
                    pathname: location.pathname,
                    search: buildEnvSearch(location.search, card.id),
                  }}
                  target="_blank"
                  rel="noopener noreferrer"
                  title={`Open ${card.label} in new browser tab`}
                  className="inline-flex h-6 w-6 items-center justify-center rounded-lg border border-border bg-bg-elevated text-text-secondary hover:text-text-primary hover:bg-bg-card transition-colors"
                >
                  <ExternalLink className="h-3 w-3" />
                </Link>
                <button
                  type="button"
                  onClick={() =>
                    botRunning ? stopBot.mutate(card.id) : startBot.mutate(card.id)
                  }
                  disabled={startBot.isPending || stopBot.isPending}
                  className={cn(
                    'inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-bold transition-colors cursor-pointer disabled:opacity-50',
                    botRunning
                      ? 'bg-loss/15 text-loss border border-loss/40 hover:bg-loss/25'
                      : 'bg-profit/15 text-profit border border-profit/40 hover:bg-profit/25'
                  )}
                >
                  {botRunning ? (
                    <>
                      <Square className="h-3 w-3" />
                      <span>Stop</span>
                    </>
                  ) : (
                    <>
                      <Play className="h-3 w-3" />
                      <span>Start</span>
                    </>
                  )}
                </button>

                {card.id !== 'main' && (
                  <button
                    type="button"
                    title={`Reset ${card.label} to ₹${card.capital.toLocaleString('en-IN')}`}
                    onClick={() => {
                      if (
                        window.confirm(
                          `Reset ${card.label} back to ₹${card.capital.toLocaleString('en-IN')}? All test trades and logs for this environment will be cleared.`
                        )
                      ) {
                        resetEnv.mutate(card.id);
                      }
                    }}
                    disabled={resetEnv.isPending}
                    className="inline-flex items-center justify-center rounded-lg border border-border bg-bg-primary p-1 text-text-secondary hover:text-text-primary hover:border-border-muted cursor-pointer disabled:opacity-50"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            </div>

            <div className="flex items-baseline justify-between gap-2 tabular-nums">
              <div className="min-w-0">
                <div className="text-base font-bold text-text-primary whitespace-nowrap">
                  {formatCurrency(totalValue)}
                </div>
                <div className="text-[11px] text-text-secondary whitespace-nowrap">
                  Cash {formatCurrency(env?.cash ?? card.capital)}
                </div>
              </div>
              <div className="text-right shrink-0">
                <div
                  className={cn(
                    'text-sm font-bold whitespace-nowrap',
                    up ? 'text-profit' : 'text-loss'
                  )}
                >
                  {formatCurrency(totalPnl, true)} ({formatPercent(totalPnlPct)})
                </div>
                <div className="text-[11px] text-text-secondary whitespace-nowrap">
                  Open {env?.num_open_positions ?? 0} · Closed {env?.num_closed_trades ?? 0}
                  {env && env.num_closed_trades > 0 ? ` · WR ${env.win_rate.toFixed(0)}%` : ''}
                </div>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
