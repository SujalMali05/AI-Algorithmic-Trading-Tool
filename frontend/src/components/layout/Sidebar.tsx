import { NavLink } from 'react-router-dom';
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
import { cn, formatCurrency, formatPercent } from '../../lib/utils';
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
          'fixed inset-y-0 left-0 z-50 flex h-dvh w-64 flex-col border-r border-[#2d3748] bg-[#111827] transition-transform duration-200 ease-out lg:sticky lg:top-0 lg:z-40 lg:h-screen lg:self-start lg:translate-x-0 shrink-0',
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        {/* Brand Header */}
        <div className="flex h-16 shrink-0 items-center justify-between border-b border-[#2d3748] px-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#00d4aa] to-[#4ecdc4] text-[#0a0e17] shadow-lg shadow-[#00d4aa]/20">
              <Activity className="h-5 w-5 stroke-[2.5]" />
            </div>
            <div>
              <div className="flex items-center gap-1.5">
                <span className="text-sm font-extrabold tracking-tight text-[#f8fafc]">
                  AlgoTrade
                </span>
                <span className="rounded bg-[#00d4aa]/15 px-1.5 py-0.5 text-[10px] font-bold text-[#00d4aa]">
                  AI
                </span>
              </div>
              <p className="text-[10px] font-medium uppercase tracking-widest text-[#64748b]">
                Pro Terminal
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="rounded-lg p-1.5 text-[#94a3b8] hover:bg-[#242b3d] hover:text-[#f8fafc] lg:hidden cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 min-h-0 overflow-y-auto px-3 py-4 space-y-1">
          <div className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-widest text-[#64748b]">
            Trading Workspace
          </div>
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={onCloseMobile}
                className={({ isActive }) =>
                  cn(
                    'group flex items-center justify-between rounded-xl px-3 py-2.5 text-sm font-medium transition-all duration-150',
                    isActive
                      ? 'bg-[#4ecdc4]/12 text-[#4ecdc4] border border-[#4ecdc4]/30 shadow-sm'
                      : 'text-[#94a3b8] border border-transparent hover:bg-[#242b3d]/70 hover:text-[#f8fafc]'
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
                            ? 'text-[#4ecdc4]'
                            : 'text-[#64748b] group-hover:text-[#f8fafc]'
                        )}
                      />
                      <span>{item.label}</span>
                    </div>
                    {item.to === '/auto-trader' && botStatus?.running && (
                      <span className="h-2 w-2 rounded-full bg-[#00d4aa] animate-pulse-profit" />
                    )}
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Bottom Status & Portfolio Summary */}
        <div className="shrink-0 border-t border-[#2d3748] p-3.5 space-y-3 bg-[#0a0e17]/40">
          {/* WebSocket Status */}
          <div className="flex items-center justify-between rounded-lg border border-[#2d3748] bg-[#1a1f2e] px-3 py-2">
            <div className="flex items-center gap-2">
              <span
                className={cn(
                  'h-2.5 w-2.5 rounded-full',
                  wsConnected
                    ? 'bg-[#00d4aa] animate-pulse-profit'
                    : 'bg-[#ff6b6b]'
                )}
              />
              <span className="text-xs font-medium text-[#f8fafc]">
                {wsConnected
                  ? 'Live Stream'
                  : wsReconnecting
                    ? 'Reconnecting...'
                    : 'Disconnected'}
              </span>
            </div>
            <span className="text-[10px] font-semibold uppercase tracking-wider text-[#64748b]">
              WS 2s
            </span>
          </div>

          {/* Portfolio Summary */}
          <div className="rounded-xl border border-[#2d3748] bg-[#1a1f2e] p-3">
            <div className="flex items-center justify-between text-[11px] text-[#94a3b8]">
              <span>Portfolio Value</span>
              <span className="text-[10px] uppercase tracking-wider text-[#64748b]">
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
                <div className="mt-1 text-base font-bold text-[#f8fafc] tabular-nums">
                  {formatCurrency(portfolio?.total_value ?? 0)}
                </div>
                <div className="mt-1 flex items-center justify-between text-xs tabular-nums">
                  <span className={isProfit ? 'text-[#00d4aa] font-semibold' : 'text-[#ff6b6b] font-semibold'}>
                    {formatCurrency(totalPnl, true)}
                  </span>
                  <span
                    className={cn(
                      'rounded-full px-2 py-0.5 text-[11px] font-bold',
                      isProfit
                        ? 'bg-[#00d4aa]/15 text-[#00d4aa]'
                        : 'bg-[#ff6b6b]/15 text-[#ff6b6b]'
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
