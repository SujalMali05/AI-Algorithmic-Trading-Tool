import { NavLink, useLocation } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Bot,
  Briefcase,
  LayoutDashboard,
  LineChart,
  Settings,
  Wallet,
  X,
  Zap,
} from 'lucide-react';
import { buildEnvSearch, cn, formatCurrency, formatPercent } from '../../lib/utils';
import { useStore } from '../../store/useStore';
import { usePortfolio } from '../../hooks/useApi';

interface SidebarProps {
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/auto-trader', label: 'AutoTrader', icon: Bot },
  { to: '/paper-trading', label: 'Paper Trading', icon: Wallet },
  { to: '/portfolio', label: 'Portfolio', icon: Briefcase },
  { to: '/stock-analysis', label: 'Stock Analysis', icon: LineChart },
  { to: '/backtesting', label: 'Backtesting', icon: BarChart3 },
  { to: '/fno-options', label: 'F&O Options', icon: Zap },
  { to: '/broker', label: 'Broker API', icon: Settings },
];

export function Sidebar({ mobileOpen, onCloseMobile }: SidebarProps) {
  const location = useLocation();
  const activeEnv = useStore((s) => s.activeEnv);
  const wsConnected = useStore((s) => s.wsConnected);
  const wsReconnecting = useStore((s) => s.wsReconnecting);
  const wsPortfolio = useStore((s) => s.portfolio);
  const botStatus = useStore((s) => s.botStatus);

  const { data: restPortfolio, isLoading: portfolioLoading } = usePortfolio();
  const portfolio = wsPortfolio ?? restPortfolio ?? null;

  const totalPnlPct = portfolio?.total_pnl_pct ?? 0;
  const totalPnl = portfolio?.total_pnl ?? 0;
  const isProfit = totalPnl >= 0;

  return (
    <>
      {/* Mobile backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/70 backdrop-blur-xs lg:hidden"
          onClick={onCloseMobile}
        />
      )}

      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-50 flex h-dvh w-64 flex-col border-r border-border bg-bg-secondary transition-transform duration-200 ease-out lg:sticky lg:top-0 lg:z-40 lg:h-screen lg:self-start lg:translate-x-0 shrink-0',
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        {/* Brand Header */}
        <div className="flex h-16 shrink-0 items-center justify-between border-b border-border px-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-profit to-accent text-on-solid shadow-lg shadow-profit/20">
              <Activity className="h-5 w-5 stroke-[2.5]" />
            </div>
            <div>
              <div className="flex items-center gap-1.5">
                <span className="text-sm font-extrabold tracking-tight text-text-primary">
                  AlgoTrade
                </span>
                <span className="rounded bg-profit/15 px-1.5 py-0.5 text-[10px] font-bold text-profit">
                  AI
                </span>
              </div>
              <p className="text-[10px] font-medium uppercase tracking-widest text-text-muted">
                Pro Terminal
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="rounded-lg p-1.5 text-text-secondary hover:bg-bg-hover hover:text-text-primary lg:hidden cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 min-h-0 overflow-y-auto px-3 py-4 space-y-1">
          <div className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-widest text-text-muted">
            Trading Workspace
          </div>
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={{
                  pathname: item.to,
                  search: buildEnvSearch(location.search, activeEnv),
                }}
                end={item.end}
                onClick={onCloseMobile}
                className={({ isActive }) =>
                  cn(
                    'group flex items-center justify-between rounded-xl px-3 py-2.5 text-sm font-medium transition-all duration-150',
                    isActive
                      ? 'bg-accent/12 text-accent border border-accent/30 shadow-sm'
                      : 'text-text-secondary border border-transparent hover:bg-bg-hover/70 hover:text-text-primary'
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    <div className="flex items-center gap-3">
                      <Icon
                        className={cn(
                          'h-4 w-4 transition-colors',
                          isActive
                            ? 'text-accent'
                            : 'text-text-muted group-hover:text-text-primary'
                        )}
                      />
                      <span>{item.label}</span>
                    </div>
                    {item.to === '/auto-trader' && botStatus?.running && (
                      <span className="h-2 w-2 rounded-full bg-profit animate-pulse-profit" />
                    )}
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Bottom Status & Portfolio Summary */}
        <div className="shrink-0 border-t border-border p-3.5 space-y-3 bg-bg-primary/40">
          {/* WebSocket Status */}
          <div className="flex items-center justify-between rounded-lg border border-border bg-bg-card px-3 py-2">
            <div className="flex items-center gap-2">
              <span
                className={cn(
                  'h-2.5 w-2.5 rounded-full',
                  wsConnected
                    ? 'bg-profit animate-pulse-profit'
                    : 'bg-loss'
                )}
              />
              <span className="text-xs font-medium text-text-primary">
                {wsConnected
                  ? 'Live Stream'
                  : wsReconnecting
                    ? 'Reconnecting...'
                    : 'Disconnected'}
              </span>
            </div>
            <span className="text-[10px] font-semibold uppercase tracking-wider text-text-muted">
              WS 2s
            </span>
          </div>

          {/* Portfolio Summary */}
          <div className="rounded-xl border border-border bg-bg-card p-3">
            <div className="flex items-center justify-between text-[11px] text-text-secondary">
              <span>Portfolio Value</span>
              <span className="text-[10px] uppercase tracking-wider text-text-muted">
                Paper
              </span>
            </div>

            {portfolioLoading && !portfolio ? (
              <div className="mt-2 space-y-2">
                <div className="skeleton h-5 w-28 rounded" />
                <div className="skeleton h-3.5 w-20 rounded" />
              </div>
            ) : (
              <>
                <div className="mt-1 text-base font-bold text-text-primary tabular-nums">
                  {formatCurrency(portfolio?.total_value ?? 0)}
                </div>
                <div className="mt-1 flex items-center justify-between text-xs tabular-nums">
                  <span className={isProfit ? 'text-profit font-semibold' : 'text-loss font-semibold'}>
                    {formatCurrency(totalPnl, true)}
                  </span>
                  <span
                    className={cn(
                      'rounded-full px-2 py-0.5 text-[11px] font-bold',
                      isProfit
                        ? 'bg-profit/15 text-profit'
                        : 'bg-loss/15 text-loss'
                    )}
                  >
                    {formatPercent(totalPnlPct)}
                  </span>
                </div>
              </>
            )}
          </div>
        </div>
      </aside>
    </>
  );
}
