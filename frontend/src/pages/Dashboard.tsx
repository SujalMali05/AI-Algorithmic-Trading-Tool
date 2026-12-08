import { useMemo } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Activity,
  ArrowRight,
  Award,
  Layers,
  Play,
  RefreshCw,
  Square,
  TrendingDown,
  TrendingUp,
  Wallet,
  Zap,
} from 'lucide-react';
import {
  useBotStatus,
  useClosedPositions,
  useEquityCurve,
  useMarketIndices,
  useOpenPositions,
  usePortfolio,
  useScanOnce,
  useStartBot,
  useStopBot,
} from '../hooks/useApi';
import { useStore } from '../store/useStore';
import {
  buildEnvSearch,
  cn,
  formatCompactCurrency,
  formatCurrency,
  formatPercent,
} from '../lib/utils';
import { KPICard } from '../components/common/KPICard';
import { DataTable, type DataTableColumn } from '../components/common/DataTable';
import { EnvComparisonBar } from '../components/common/EnvComparisonBar';
import { QtyCell } from '../components/common/QtyCell';
import { StatusBadge } from '../components/common/StatusBadge';
import { useChartTheme } from '../lib/theme';
import type { Position } from '../types/trading';

export function Dashboard() {
  const location = useLocation();
  const activeEnv = useStore((s) => s.activeEnv);
  const chartTheme = useChartTheme();
  const allocationColors = useMemo(
    () => [chartTheme.neutralSlice, chartTheme.profit, chartTheme.warning],
    [chartTheme]
  );
  const wsPortfolio = useStore((s) => s.portfolio);
  const wsOpenPositions = useStore((s) => s.openPositions);
  const wsBotStatus = useStore((s) => s.botStatus);
  const wsPositionsReceived = useStore((s) => s.wsPositionsReceived);
  const wsPortfolioReceived = useStore((s) => s.wsPortfolioReceived);

  const { data: restPortfolio, isLoading: portfolioLoading } = usePortfolio();
  const { data: restOpenPositions, isLoading: openLoading } = useOpenPositions();
  const { data: closedPositions = [], isLoading: closedLoading } = useClosedPositions(100);
  const { data: equityCurve = [], isLoading: curveLoading } = useEquityCurve();
  const { data: restBotStatus } = useBotStatus();
  const { data: indices, isLoading: indicesLoading } = useMarketIndices();

  const startBot = useStartBot();
  const stopBot = useStopBot();
  const scanOnce = useScanOnce();

  const portfolio = (wsPortfolioReceived ? wsPortfolio : null) ?? restPortfolio ?? wsPortfolio ?? null;
  const openPositions = useMemo(
    () => (wsPositionsReceived ? wsOpenPositions : (restOpenPositions ?? [])),
    [restOpenPositions, wsOpenPositions, wsPositionsReceived]
  );
  const botStatus = wsBotStatus ?? restBotStatus ?? null;
  const isBotRunning = Boolean(botStatus?.running);

  const { eqOpen, eqClosed, eqPnl, fnoOpen, fnoClosed, fnoPnl } = useMemo(() => {
    const openEq = openPositions.filter((p) => !p.is_fno);
    const openFno = openPositions.filter((p) => p.is_fno);
    const closedEq = closedPositions.filter((p) => !p.is_fno);
    const closedFno = closedPositions.filter((p) => p.is_fno);

    const eqTotalPnl =
      openEq.reduce((acc, p) => acc + p.unrealized_pnl, 0) +
      closedEq.reduce((acc, p) => acc + p.realized_pnl, 0);

    const fnoTotalPnl =
      openFno.reduce((acc, p) => acc + p.unrealized_pnl, 0) +
      closedFno.reduce((acc, p) => acc + p.realized_pnl, 0);

    return {
      eqOpen: openEq.length,
      eqClosed: closedEq.length,
      eqPnl: eqTotalPnl,
      fnoOpen: openFno.length,
      fnoClosed: closedFno.length,
      fnoPnl: fnoTotalPnl,
    };
  }, [closedPositions, openPositions]);

  const allocationData = useMemo(() => {
    const cash = Math.max(portfolio?.cash ?? 0, 0);
    const eqDeployed = openPositions
      .filter((p) => !p.is_fno)
      .reduce((sum, p) => sum + p.capital_used, 0);
    const fnoDeployed = openPositions
      .filter((p) => p.is_fno)
      .reduce((sum, p) => sum + p.capital_used, 0);

    return [
      { name: 'Available Cash', value: Math.round(cash) },
      { name: 'Equity / MIS', value: Math.round(eqDeployed) },
      { name: 'F&O / Commodity', value: Math.round(fnoDeployed) },
    ].filter((item) => item.value > 0);
  }, [openPositions, portfolio?.cash]);

  const chartCurveData = useMemo(() => {
    if (equityCurve.length > 0) {
      return equityCurve.map((pt) => ({
        time: pt.timestamp.slice(5, 16),
        value: pt.total_value,
        pnl: pt.realized_pnl + pt.unrealized_pnl,
      }));
    }
    if (portfolio) {
      return [
        {
          time: 'Start',
          value: portfolio.initial_capital || portfolio.total_value,
          pnl: 0,
        },
        {
          time: portfolio.timestamp.slice(11, 19) || 'Live',
          value: portfolio.total_value,
          pnl: portfolio.total_pnl,
        },
      ];
    }
    return [];
  }, [equityCurve, portfolio]);

  const recentTrades = useMemo(() => {
    return closedPositions.slice(0, 10);
  }, [closedPositions]);

  const recentColumns: DataTableColumn<Position>[] = [
    {
      key: 'symbol',
      header: 'Symbol',
      render: (row) => (
        <div className="flex items-center gap-2">
          <StatusBadge label={row.position_type} />
          <span className="font-semibold text-text-primary">{row.symbol}</span>
        </div>
      ),
    },
    {
      key: 'side',
      header: 'Side',
      render: (row) => <StatusBadge label={row.side} />,
    },
    {
      key: 'quantity',
      header: 'Qty',
      align: 'right',
      render: (row) => (
        <QtyCell
          quantity={row.quantity}
          symbol={row.symbol}
          isFno={row.is_fno}
          lotSize={row.lot_size}
        />
      ),
    },
    {
      key: 'entry_price',
      header: 'Entry',
      align: 'right',
      render: (row) => formatCurrency(row.entry_price),
    },
    {
      key: 'exit_price',
      header: 'Exit',
      align: 'right',
      render: (row) => formatCurrency(row.exit_price),
    },
    {
      key: 'realized_pnl',
      header: 'Realized P&L',
      align: 'right',
      tone: (row) => (row.realized_pnl >= 0 ? 'profit' : 'loss'),
      render: (row) => formatCurrency(row.realized_pnl, true),
    },
    {
      key: 'result',
      header: 'Result',
      align: 'center',
      sortValue: (row) => row.realized_pnl,
      render: (row) => (
        <StatusBadge
          label={row.realized_pnl > 0 ? 'WIN' : row.realized_pnl < 0 ? 'LOSS' : 'FLAT'}
        />
      ),
    },
    {
      key: 'grade',
      header: 'Grade',
      align: 'center',
      render: (row) => <StatusBadge label={row.grade || 'N/A'} />,
    },
    {
      key: 'exit_time',
      header: 'Exit Time',
      tone: () => 'muted',
      render: (row) => row.exit_time?.slice(0, 16) || '-',
    },
  ];

  const totalPnl = portfolio?.total_pnl ?? 0;
  const totalPnlPct = portfolio?.total_pnl_pct ?? 0;
  const isNetProfit = totalPnl >= 0;
  const isInitialLoading = (portfolioLoading || openLoading) && !portfolio;

  return (
    <div className="space-y-6">
      <EnvComparisonBar />

      {/* Top Action & Quick Market Strip */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 rounded-xl border border-border bg-gradient-to-r from-bg-card via-bg-elevated to-bg-secondary p-4 shadow-lg">
        <div className="flex flex-wrap items-center gap-3">
          {isBotRunning ? (
            <button
              type="button"
              onClick={() => stopBot.mutate()}
              disabled={stopBot.isPending}
              className="inline-flex items-center gap-2 rounded-xl bg-loss px-4 py-2.5 text-xs font-bold text-on-solid shadow-lg shadow-loss/20 hover:bg-loss-hover disabled:opacity-50 transition-all cursor-pointer"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
              {stopBot.isPending ? 'Stopping Bot...' : 'Stop Bot'}
            </button>
          ) : (
            <button
              type="button"
              onClick={() => startBot.mutate()}
              disabled={startBot.isPending}
              className="inline-flex items-center gap-2 rounded-xl bg-profit px-4 py-2.5 text-xs font-bold text-on-solid shadow-lg shadow-profit/25 hover:bg-profit-hover disabled:opacity-50 transition-all cursor-pointer"
            >
              <Play className="h-3.5 w-3.5 fill-current" />
              {startBot.isPending ? 'Starting Bot...' : 'Start Bot'}
            </button>
          )}

          <button
            type="button"
            onClick={() => scanOnce.mutate()}
            disabled={scanOnce.isPending}
            className="inline-flex items-center gap-2 rounded-xl border border-accent/40 bg-accent/10 px-4 py-2.5 text-xs font-bold text-accent hover:bg-accent/20 disabled:opacity-50 transition-all cursor-pointer"
          >
            <RefreshCw className={cn('h-3.5 w-3.5', scanOnce.isPending && 'animate-spin')} />
            {scanOnce.isPending ? 'Scanning Markets...' : 'Scan Now'}
          </button>

          <Link
            to={{
              pathname: '/auto-trader',
              search: buildEnvSearch(location.search, activeEnv),
            }}
            className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-bg-secondary px-3.5 py-2.5 text-xs font-semibold text-text-secondary hover:border-accent/40 hover:text-text-primary transition-colors"
          >
            <span>Terminal Controls</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {/* Live Market Indices Cards */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          {indicesLoading && !indices
            ? Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="skeleton h-12 w-28 rounded-lg" />
              ))
            : (['NIFTY', 'BANKNIFTY', 'SENSEX', 'VIX'] as const).map((key) => {
                const quote = indices?.[key];
                const up = (quote?.change_pct ?? 0) >= 0;
                return (
                  <div
                    key={key}
                    className="rounded-lg border border-border bg-bg-primary/75 px-3 py-1.5 tabular-nums"
                  >
                    <div className="flex items-center justify-between gap-2 text-[10px] font-semibold text-text-secondary">
                      <span>{key}</span>
                      <span className={up ? 'text-profit' : 'text-loss'}>
                        {formatPercent(quote?.change_pct ?? 0)}
                      </span>
                    </div>
                    <div className="mt-0.5 text-xs font-bold text-text-primary">
                      {quote && quote.price > 0
                        ? quote.price.toLocaleString('en-IN', { maximumFractionDigits: 2 })
                        : '—'}
                    </div>
                  </div>
                );
              })}
        </div>
      </div>

      {/* Top 5 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <KPICard
          title="Portfolio Value"
          value={portfolio?.total_value ?? 0}
          isCurrency
          loading={isInitialLoading}
          subtitle={`Cash: ${formatCompactCurrency(portfolio?.cash ?? 0)}`}
          trend={{
            label: `${openPositions.length} Open Positions`,
            direction: 'neutral',
          }}
          icon={<Wallet className="h-4 w-4" />}
          accent="accent"
        />

        <KPICard
          title="Total Net P&L"
          value={totalPnl}
          isCurrency
          showPlus
          loading={isInitialLoading}
          subtitle={`Unrealized: ${formatCurrency(portfolio?.unrealized_pnl ?? 0, true)}`}
          trend={{
            label: formatPercent(totalPnlPct),
            direction: isNetProfit ? 'up' : 'down',
          }}
          icon={
            isNetProfit ? (
              <TrendingUp className="h-4 w-4" />
            ) : (
              <TrendingDown className="h-4 w-4" />
            )
          }
          accent={isNetProfit ? 'profit' : 'loss'}
        />

        <KPICard
          title="Equity / MIS"
          value={`${eqOpen} Run · ${eqClosed} Done`}
          loading={isInitialLoading}
          subtitle={`Net: ${formatCurrency(eqPnl, true)}`}
          trend={{
            label: eqPnl >= 0 ? 'Net Positive' : 'Net Drawdown',
            direction: eqPnl > 0 ? 'up' : eqPnl < 0 ? 'down' : 'neutral',
          }}
          icon={<Layers className="h-4 w-4" />}
          accent={eqPnl >= 0 ? 'profit' : 'loss'}
        />

        <KPICard
          title="F&O / Commodity"
          value={`${fnoOpen} Run · ${fnoClosed} Done`}
          loading={isInitialLoading}
          subtitle={`Net: ${formatCurrency(fnoPnl, true)}`}
          trend={{
            label: fnoPnl >= 0 ? 'Net Positive' : 'Net Drawdown',
            direction: fnoPnl > 0 ? 'up' : fnoPnl < 0 ? 'down' : 'neutral',
          }}
          icon={<Zap className="h-4 w-4" />}
          accent={fnoPnl >= 0 ? 'profit' : 'loss'}
        />

        <KPICard
          title="Win Rate"
          value={`${(portfolio?.win_rate ?? 0).toFixed(1)}%`}
          loading={isInitialLoading}
          subtitle={`Avg R: ${(portfolio?.avg_r_multiple ?? 0).toFixed(2)}R`}
          trend={{
            label: `${portfolio?.num_closed_trades ?? 0} Closed Trades`,
            direction: (portfolio?.win_rate ?? 0) >= 50 ? 'up' : 'neutral',
          }}
          icon={<Award className="h-4 w-4" />}
          accent="warning"
        />
      </div>

      {/* Charts Row: Equity Curve + Capital Allocation */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Equity Curve AreaChart */}
        <div className="lg:col-span-2 rounded-xl border border-border bg-bg-card p-4 shadow-lg">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <div>
              <h2 className="text-sm font-bold text-text-primary flex items-center gap-2">
                <Activity className="h-4 w-4 text-profit" />
                Portfolio Equity Curve
              </h2>
              <p className="text-xs text-text-secondary">
                Real-time mark-to-market account valuation
              </p>
            </div>
            {portfolio && (
              <div className="text-right tabular-nums">
                <span className="text-xs text-text-secondary">Max Drawdown: </span>
                <span className="text-xs font-bold text-loss">
                  {portfolio.max_drawdown.toFixed(2)}%
                </span>
              </div>
            )}
          </div>

          {curveLoading && chartCurveData.length === 0 ? (
            <div className="skeleton h-64 w-full rounded-lg" />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartCurveData} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
                  <defs>
                    <linearGradient id="equityGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor={chartTheme.profit} stopOpacity={0.35} />
                      <stop offset="95%" stopColor={chartTheme.profit} stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke={chartTheme.border} opacity={0.45} />
                  <XAxis
                    dataKey="time"
                    stroke={chartTheme.textMuted}
                    fontSize={11}
                    tickLine={false}
                    axisLine={false}
                  />
                  <YAxis
                    stroke={chartTheme.textMuted}
                    fontSize={11}
                    tickLine={false}
                    axisLine={false}
                    width={72}
                    domain={['auto', 'auto']}
                    tickFormatter={(v) => formatCompactCurrency(Number(v))}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: chartTheme.bgSecondary,
                      border: `1px solid ${chartTheme.border}`,
                      borderRadius: '10px',
                      fontSize: '12px',
                      color: chartTheme.textPrimary,
                    }}
                    formatter={(value) => [
                      typeof value === 'number' ? formatCurrency(value) : String(value ?? ''),
                      'Equity',
                    ]}
                  />
                  <Area
                    type="monotone"
                    dataKey="value"
                    stroke={chartTheme.profit}
                    strokeWidth={2.2}
                    dot={chartCurveData.length <= 3 ? { r: 4, fill: chartTheme.profit, strokeWidth: 0 } : false}
                    fillOpacity={1}
                    fill="url(#equityGrad)"
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Capital Allocation Donut */}
        <div className="rounded-xl border border-border bg-bg-card p-4 shadow-lg flex flex-col">
          <div className="mb-2">
            <h2 className="text-sm font-bold text-text-primary">Capital Allocation</h2>
            <p className="text-xs text-text-secondary">Cash vs deployed margin across segments</p>
          </div>

          {isInitialLoading ? (
            <div className="skeleton h-52 w-full rounded-lg my-auto" />
          ) : allocationData.length === 0 ? (
            <div className="flex flex-1 items-center justify-center text-xs text-text-muted">
              No capital data available
            </div>
          ) : (
            <>
              <div className="h-48 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={allocationData}
                      cx="50%"
                      cy="50%"
                      innerRadius={52}
                      outerRadius={78}
                      paddingAngle={3}
                      dataKey="value"
                      stroke="none"
                      isAnimationActive={false}
                    >
                      {allocationData.map((entry, idx) => (
                        <Cell
                          key={entry.name}
                          fill={allocationColors[idx % allocationColors.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{
                        backgroundColor: chartTheme.bgSecondary,
                        border: `1px solid ${chartTheme.border}`,
                        borderRadius: '10px',
                        fontSize: '12px',
                        color: chartTheme.textPrimary,
                      }}
                      formatter={(value) => [
                        typeof value === 'number' ? formatCurrency(value) : String(value ?? ''),
                        'Amount',
                      ]}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>

              <div className="mt-2 space-y-2 border-t border-border pt-3">
                {allocationData.map((item, idx) => {
                  const total = allocationData.reduce((acc, x) => acc + x.value, 0) || 1;
                  const pct = (item.value / total) * 100;
                  return (
                    <div key={item.name} className="flex items-center justify-between text-xs">
                      <div className="flex items-center gap-2">
                        <span
                          className="h-2.5 w-2.5 rounded-full"
                          style={{
                            backgroundColor: allocationColors[idx % allocationColors.length],
                          }}
                        />
                        <span className="text-text-secondary">{item.name}</span>
                      </div>
                      <div className="font-semibold text-text-primary tabular-nums">
                        {formatCompactCurrency(item.value)}{' '}
                        <span className="text-text-muted">({pct.toFixed(1)}%)</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </div>
      </div>

      {/* Live Open Positions Quick Strip (if any open) */}
      {openPositions.length > 0 && (
        <div className="rounded-xl border border-border bg-bg-card p-4 shadow-lg">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-bold text-text-primary flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-profit animate-pulse-profit" />
                Active Running Positions ({openPositions.length})
              </h2>
              <p className="text-xs text-text-secondary">Updated every 2 seconds via live WebSocket</p>
            </div>
            <Link
              to={{
                pathname: '/auto-trader',
                search: buildEnvSearch(location.search, activeEnv),
              }}
              className="text-xs font-semibold text-accent hover:underline"
            >
              Manage in AutoTrader →
            </Link>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {openPositions.slice(0, 6).map((pos) => {
              const up = pos.unrealized_pnl >= 0;
              return (
                <div
                  key={pos.id}
                  className="rounded-xl border border-border bg-bg-secondary p-3 hover:border-accent/40 transition-colors"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <StatusBadge label={pos.position_type} />
                      <span className="text-xs font-bold text-text-primary truncate">
                        {pos.symbol}
                      </span>
                    </div>
                    <StatusBadge label={pos.side} />
                  </div>
                  <div className="mt-2.5 flex items-baseline justify-between tabular-nums">
                    <div className="text-xs text-text-secondary">
                      <QtyCell
                        quantity={pos.quantity}
                        symbol={pos.symbol}
                        isFno={pos.is_fno}
                        lotSize={pos.lot_size}
                        inline
                      />{' '}
                      · LTP{' '}
                      <span className="font-semibold text-text-primary">
                        {formatCurrency(pos.current_price)}
                      </span>
                    </div>
                    <div
                      className={cn(
                        'text-sm font-bold',
                        up ? 'text-profit' : 'text-loss'
                      )}
                    >
                      {formatCurrency(pos.unrealized_pnl, true)} ({formatPercent(pos.unrealized_pnl_pct)})
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Recent Trades Table (Last 10) */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-text-primary">Recent Trades (Last 10)</h2>
            <p className="text-xs text-text-secondary">Latest closed positions across Equity & F&O</p>
          </div>
          <Link
            to={{
              pathname: '/portfolio',
              search: buildEnvSearch(location.search, activeEnv),
            }}
            className="text-xs font-semibold text-accent hover:underline"
          >
            View Full Trade History →
          </Link>
        </div>

        <DataTable
          data={recentTrades}
          columns={recentColumns}
          rowKey={(row) => row.id}
          loading={closedLoading}
          emptyTitle="No closed trades yet"
          emptyDescription="Completed paper trades from AutoTrader or manual execution will appear here."
          maxHeightClass="max-h-[380px]"
        />
      </div>
    </div>
  );
}
