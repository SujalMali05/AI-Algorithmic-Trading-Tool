import { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Clock, Layers, Menu, Moon, Radio, Sun } from 'lucide-react';
import {
  buildEnvSearch,
  cn,
  getIstClockFormatted,
  formatCurrency,
  formatPercent,
} from '../../lib/utils';
import { useStore } from '../../store/useStore';
import { useBotStatus, useEnvironments, useMarketIndices, useMarketSession } from '../../hooks/useApi';
import { StatusBadge } from '../common/StatusBadge';
import type { TradingEnvId } from '../../types/trading';

const ENV_TABS: Array<{ id: TradingEnvId; shortLabel: string; fallbackCap: string }> = [
  { id: 'main', shortLabel: 'Main ₹10L', fallbackCap: '₹10L' },
  { id: '10k', shortLabel: '₹10K Test', fallbackCap: '₹10K' },
  { id: '20k', shortLabel: '₹20K Test', fallbackCap: '₹20K' },
  { id: '30k', shortLabel: '₹30K Test', fallbackCap: '₹30K' },
];

interface HeaderProps {
  title: string;
  subtitle?: string;
  onOpenMobileMenu: () => void;
}

export function Header({ title, subtitle, onOpenMobileMenu }: HeaderProps) {
  const location = useLocation();
  const [istClock, setIstClock] = useState<string>(() => getIstClockFormatted());
  const theme = useStore((s) => s.theme);
  const setTheme = useStore((s) => s.setTheme);
  const activeEnv = useStore((s) => s.activeEnv);
  const setActiveEnv = useStore((s) => s.setActiveEnv);
  const wsEnvironments = useStore((s) => s.environments);
  const wsBotStatus = useStore((s) => s.botStatus);
  const { data: restBotStatus } = useBotStatus();
  const { data: restEnvironments } = useEnvironments();
  const { data: marketSession } = useMarketSession();
  const { data: indices } = useMarketIndices();

  const environments = wsEnvironments.length > 0 ? wsEnvironments : (restEnvironments ?? []);
  const botStatus = wsBotStatus ?? restBotStatus;
  const isRunning = Boolean(botStatus?.running);
  const sessionMode = marketSession?.session_mode ?? botStatus?.market_session ?? 'CLOSED';

  useEffect(() => {
    const timer = window.setInterval(() => {
      setIstClock(getIstClockFormatted());
    }, 1000);
    return () => window.clearInterval(timer);
  }, []);

  const sessionMeta =
    sessionMode === 'FULL_MARKET'
      ? { label: 'FULL MARKET', variant: 'profit' as const }
      : sessionMode === 'COMMODITY_ONLY'
        ? { label: 'COMMODITY ONLY', variant: 'warning' as const }
        : { label: 'CLOSED', variant: 'neutral' as const };

  return (
    <header className="sticky top-0 z-30 border-b border-border bg-bg-secondary/90 backdrop-blur-md">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 lg:px-6">
        {/* Left: Mobile Menu + Page Title */}
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-border bg-bg-card text-text-primary hover:bg-bg-hover lg:hidden cursor-pointer"
          >
            <Menu className="h-4 w-4" />
          </button>
          <div className="min-w-0">
            <h1 className="text-base sm:text-lg font-bold tracking-tight text-text-primary truncate">
              {title}
            </h1>
            {subtitle && (
              <p className="text-xs text-text-secondary truncate hidden sm:block">{subtitle}</p>
            )}
          </div>
        </div>

        {/* Center/Right: Live Index Mini Strip (XL+) */}
        {indices && (
          <div className="hidden xl:flex items-center gap-4 rounded-xl border border-border bg-bg-primary/70 px-3.5 py-1.5 text-xs tabular-nums">
            {(['NIFTY', 'BANKNIFTY', 'VIX'] as const).map((key) => {
              const q = indices[key];
              if (!q || q.price <= 0) return null;
              const up = q.change_pct >= 0;
              return (
                <div key={key} className="flex items-center gap-1.5">
                  <span className="font-semibold text-text-secondary">{key}</span>
                  <span className="font-bold text-text-primary">
                    {q.price.toLocaleString('en-IN', { maximumFractionDigits: 1 })}
                  </span>
                  <span className={up ? 'text-profit' : 'text-loss'}>
                    {formatPercent(q.change_pct)}
                  </span>
                </div>
              );
            })}
          </div>
        )}

        {/* Right: 3-Env Switcher, Session Badge, IST Clock, Bot Pulse Indicator */}
        <div className="flex flex-wrap items-center gap-2 sm:gap-3">
          <div
            role="group"
            aria-label="Paper Trading Environment"
            className="inline-flex items-center gap-1 rounded-xl border border-border bg-bg-primary p-1"
          >
            <Layers className="h-3.5 w-3.5 text-accent ml-1.5 mr-0.5 hidden sm:block" />
            {ENV_TABS.map((tab) => {
              const summary = environments.find((e) => e.id === tab.id);
              const isActive = activeEnv === tab.id;
              const botOn = summary ? summary.bot_running : isActive && isRunning;
              const tip = summary
                ? `${summary.label} · Value ${formatCurrency(summary.total_value)} (${formatPercent(summary.total_pnl_pct)})`
                : `${tab.shortLabel} (${tab.fallbackCap})`;
              return (
                <Link
                  key={tab.id}
                  to={{
                    pathname: location.pathname,
                    search: buildEnvSearch(location.search, tab.id),
                  }}
                  title={`${tip} (Ctrl+Click or middle-click to open in a new tab)`}
                  onClick={(e) => {
                    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) {
                      return;
                    }
                    setActiveEnv(tab.id);
                  }}
                  className={cn(
                    'inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-semibold transition-all cursor-pointer',
                    isActive
                      ? 'bg-profit/20 text-profit border border-profit/50 shadow-sm'
                      : 'text-text-secondary hover:text-text-primary hover:bg-bg-card border border-transparent'
                  )}
                >
                  <span
                    className={cn(
                      'h-1.5 w-1.5 rounded-full',
                      botOn ? 'bg-profit' : 'bg-border-muted'
                    )}
                  />
                  <span>{tab.shortLabel}</span>
                </Link>
              );
            })}
          </div>

          <StatusBadge
            label={sessionMeta.label}
            variant={sessionMeta.variant}
            pulse={sessionMode !== 'CLOSED'}
            size="sm"
          />

          <div className="hidden md:flex items-center gap-1.5 rounded-lg border border-border bg-bg-card px-2.5 py-1.5 text-xs text-text-secondary tabular-nums">
            <Clock className="h-3.5 w-3.5 text-accent" />
            <span>{istClock} IST</span>
          </div>

          {/* Theme Switcher (Dark / Light) */}
          <div
            role="group"
            aria-label="Color Theme"
            className="inline-flex items-center gap-0.5 rounded-xl border border-border bg-bg-primary p-1"
          >
            <button
              type="button"
              onClick={() => setTheme('dark')}
              aria-label="Dark Mode"
              aria-pressed={theme === 'dark'}
              title="Dark Mode"
              className={cn(
                'inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold transition-all cursor-pointer',
                theme === 'dark'
                  ? 'bg-bg-card text-accent border border-border shadow-xs'
                  : 'text-text-muted hover:text-text-primary border border-transparent'
              )}
            >
              <Moon className="h-3.5 w-3.5" />
              <span className="hidden xl:inline">Dark</span>
            </button>
            <button
              type="button"
              onClick={() => setTheme('light')}
              aria-label="Light Mode"
              aria-pressed={theme === 'light'}
              title="Light Mode"
              className={cn(
                'inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold transition-all cursor-pointer',
                theme === 'light'
                  ? 'bg-bg-card text-warning border border-border shadow-xs'
                  : 'text-text-muted hover:text-text-primary border border-transparent'
              )}
            >
              <Sun className="h-3.5 w-3.5" />
              <span className="hidden xl:inline">Light</span>
            </button>
          </div>

          <div
            className={cn(
              'inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-bold tracking-wide transition-colors',
              isRunning
                ? 'border-profit/50 bg-profit/15 text-profit'
                : 'border-loss/40 bg-loss/10 text-loss'
            )}
          >
            <span className="relative flex h-2.5 w-2.5">
              {isRunning && (
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-profit opacity-75" />
              )}
              <span
                className={cn(
                  'relative inline-flex h-2.5 w-2.5 rounded-full',
                  isRunning ? 'bg-profit' : 'bg-loss'
                )}
              />
            </span>
            <Radio className="h-3.5 w-3.5 hidden sm:block" />
            <span>{isRunning ? 'BOT RUNNING' : 'BOT STOPPED'}</span>
          </div>
        </div>
      </div>
    </header>
  );
}
