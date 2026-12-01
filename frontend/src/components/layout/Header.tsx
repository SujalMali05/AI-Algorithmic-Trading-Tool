import { useEffect, useState } from 'react';
import { Clock, Menu, Radio } from 'lucide-react';
import { cn, getIstClockFormatted, formatPercent } from '../../lib/utils';
import { useStore } from '../../store/useStore';
import { useBotStatus, useMarketIndices, useMarketSession } from '../../hooks/useApi';
import { StatusBadge } from '../common/StatusBadge';

interface HeaderProps {
  title: string;
  subtitle?: string;
  onOpenMobileMenu: () => void;
}

export function Header({ title, subtitle, onOpenMobileMenu }: HeaderProps) {
  const [istClock, setIstClock] = useState<string>(() => getIstClockFormatted());
  const wsBotStatus = useStore((s) => s.botStatus);
  const { data: restBotStatus } = useBotStatus();
  const { data: marketSession } = useMarketSession();
  const { data: indices } = useMarketIndices();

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
    <header className="sticky top-0 z-30 border-b border-[#2d3748] bg-[#111827]/90 backdrop-blur-md">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 lg:px-6">
        {/* Left: Mobile Menu + Page Title */}
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-[#2d3748] bg-[#1a1f2e] text-[#f8fafc] hover:bg-[#242b3d] lg:hidden cursor-pointer"
          >
            <Menu className="h-4 w-4" />
          </button>
          <div className="min-w-0">
            <h1 className="text-base sm:text-lg font-bold tracking-tight text-[#f8fafc] truncate">
              {title}
            </h1>
            {subtitle && (
              <p className="text-xs text-[#94a3b8] truncate hidden sm:block">{subtitle}</p>
            )}
          </div>
        </div>

        {/* Center/Right: Live Index Mini Strip (XL+) */}
        {indices && (
          <div className="hidden xl:flex items-center gap-4 rounded-xl border border-[#2d3748] bg-[#0a0e17]/70 px-3.5 py-1.5 text-xs tabular-nums">
            {(['NIFTY', 'BANKNIFTY', 'VIX'] as const).map((key) => {
              const q = indices[key];
              if (!q || q.price <= 0) return null;
              const up = q.change_pct >= 0;
              return (
                <div key={key} className="flex items-center gap-1.5">
                  <span className="font-semibold text-[#94a3b8]">{key}</span>
                  <span className="font-bold text-[#f8fafc]">
                    {q.price.toLocaleString('en-IN', { maximumFractionDigits: 1 })}
                  </span>
                  <span className={up ? 'text-[#00d4aa]' : 'text-[#ff6b6b]'}>
                    {formatPercent(q.change_pct)}
                  </span>
                </div>
              );
            })}
          </div>
        )}

        {/* Right: Session Badge, IST Clock, Bot Pulse Indicator */}
        <div className="flex flex-wrap items-center gap-2 sm:gap-3">
          <StatusBadge
            label={sessionMeta.label}
            variant={sessionMeta.variant}
            pulse={sessionMode !== 'CLOSED'}
            size="sm"
          />

          <div className="hidden md:flex items-center gap-1.5 rounded-lg border border-[#2d3748] bg-[#1a1f2e] px-2.5 py-1.5 text-xs text-[#94a3b8] tabular-nums">
            <Clock className="h-3.5 w-3.5 text-[#4ecdc4]" />
            <span>{istClock} IST</span>
          </div>

          <div
            className={cn(
              'inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-bold tracking-wide transition-colors',
              isRunning
                ? 'border-[#00d4aa]/50 bg-[#00d4aa]/15 text-[#00d4aa]'
                : 'border-[#ff6b6b]/40 bg-[#ff6b6b]/10 text-[#ff6b6b]'
            )}
          >
            <span className="relative flex h-2.5 w-2.5">
              {isRunning && (
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[#00d4aa] opacity-75" />
              )}
              <span
                className={cn(
                  'relative inline-flex h-2.5 w-2.5 rounded-full',
                  isRunning ? 'bg-[#00d4aa]' : 'bg-[#ff6b6b]'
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
