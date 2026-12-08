import { useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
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
  Award,
  Download,
  Flame,
  Scale,
  ShieldAlert,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import {
  useClosedPositions,
  useEquityCurve,
  useStats,
} from '../hooks/useApi';
import {
  downloadCsv,
  formatCompactCurrency,
  formatCurrency,
  formatPercent,
  matchesDatePeriod,
  matchesEventFilter,
  matchesSegment,
} from '../lib/utils';
import { KPICard } from '../components/common/KPICard';
import { DataTable, type DataTableColumn } from '../components/common/DataTable';
import { FilterBar } from '../components/common/FilterBar';
import { QtyCell } from '../components/common/QtyCell';
import { StatusBadge } from '../components/common/StatusBadge';
import { useChartTheme } from '../lib/theme';
import type {
  Position,
  SegmentFilter,
  TimePeriodFilter,
  TradeEventFilter,
} from '../types/trading';

export function Portfolio() {
  const chartTheme = useChartTheme();
  const distColors = useMemo(
    () => [chartTheme.profit, chartTheme.loss, chartTheme.textMuted],
    [chartTheme]
  );
  const { data: stats, isLoading: statsLoading } = useStats();
  const { data: equityCurve = [], isLoading: curveLoading } = useEquityCurve();
  const { data: closedPositions = [], isLoading: closedLoading } = useClosedPositions(1000);

  const [period, setPeriod] = useState<TimePeriodFilter>('All Data');
  const [customStart, setCustomStart] = useState('');
  const [customEnd, setCustomEnd] = useState('');
  const [eventFilter, setEventFilter] = useState<TradeEventFilter>('All Events');
  const [segmentFilter, setSegmentFilter] = useState<SegmentFilter>('All Segments');
  const [selectedGrades, setSelectedGrades] = useState<string[]>([]);
  const [searchQuery, setSearchQuery] = useState('');

  const clearFilters = () => {
    setPeriod('All Data');
    setCustomStart('');
    setCustomEnd('');
    setEventFilter('All Events');
    setSegmentFilter('All Segments');
    setSelectedGrades([]);
    setSearchQuery('');
  };

  const filteredTrades = useMemo(() => {
    const q = searchQuery.trim().toUpperCase();
    return closedPositions.filter((p) => {
      if (q && !p.symbol.toUpperCase().includes(q)) return false;
      if (!matchesSegment(segmentFilter, p.symbol, p.is_fno)) return false;
      if (!matchesDatePeriod(p.exit_time || p.entry_time, period, customStart, customEnd)) {
        return false;
      }
      if (!matchesEventFilter(eventFilter, p.notes, p.realized_pnl, false, false)) {
        return false;
      }
      if (selectedGrades.length > 0 && !selectedGrades.includes((p.grade || 'N/A').toUpperCase())) {
        return false;
      }
      return true;
    });
  }, [
    closedPositions,
    customEnd,
    customStart,
    eventFilter,
    period,
    searchQuery,
    segmentFilter,
    selectedGrades,
  ]);

  const winLossDistribution = useMemo(() => {
    const wins = filteredTrades.filter((t) => t.realized_pnl > 0).length;
    const losses = filteredTrades.filter((t) => t.realized_pnl < 0).length;
    const flat = filteredTrades.filter((t) => t.realized_pnl === 0).length;
    return [
      { name: 'Winning Trades', value: wins },
      { name: 'Losing Trades', value: losses },
      { name: 'Breakeven', value: flat },
    ].filter((d) => d.value > 0);
  }, [filteredTrades]);

  const gradePnlBreakdown = useMemo(() => {
    const map = new Map<string, { grade: string; pnl: number; count: number }>();
    for (const t of filteredTrades) {
      const g = t.grade || 'N/A';
      const cur = map.get(g) ?? { grade: g, pnl: 0, count: 0 };
      cur.pnl += t.realized_pnl;
      cur.count += 1;
      map.set(g, cur);
    }
    return Array.from(map.values()).map((x) => ({
      ...x,
      pnl: Number(x.pnl.toFixed(2)),
    }));
  }, [filteredTrades]);

  const curveChartData = useMemo(() => {
    return equityCurve.map((pt) => ({
      time: pt.timestamp.slice(5, 16),
      totalValue: pt.total_value,
      drawdownPct: -Math.abs(pt.drawdown_pct),
    }));
  }, [equityCurve]);

  const handleExportCsv = () => {
    const rows = filteredTrades.map((t) => ({
      ID: t.id,
      Type: t.position_type,
      Segment: t.segment,
      Symbol: t.symbol,
      Side: t.side,
      Quantity: t.quantity,
      EntryPrice: t.entry_price,
      ExitPrice: t.exit_price,
      StopLoss: t.stop_loss,
      CapitalUsed: t.capital_used,
      RealizedPnL: t.realized_pnl,
      RMultiple: t.r_multiple,
      Grade: t.grade,
      EntryTime: t.entry_time,
      ExitTime: t.exit_time,
      Notes: t.notes,
    }));
    downloadCsv(
      `algotrade_portfolio_history_${new Date().toISOString().slice(0, 10)}.csv`,
      rows
    );
  };

  const tradeColumns: DataTableColumn<Position>[] = [
    {
      key: 'position_type',
      header: 'Type',
      render: (row) => <StatusBadge label={row.position_type} />,
    },
    {
      key: 'symbol',
      header: 'Symbol',
      render: (row) => <span className="font-bold text-text-primary">{row.symbol}</span>,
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
      key: 'capital_used',
      header: 'Capital',
      align: 'right',
      render: (row) => formatCurrency(row.capital_used),
    },
    {
      key: 'realized_pnl',
      header: 'Realized P&L',
      align: 'right',
      tone: (row) => (row.realized_pnl >= 0 ? 'profit' : 'loss'),
      render: (row) => formatCurrency(row.realized_pnl, true),
    },
    {
      key: 'r_multiple',
      header: 'R-Multiple',
      align: 'right',
      tone: (row) => (row.r_multiple >= 0 ? 'profit' : 'loss'),
      render: (row) => `${row.r_multiple.toFixed(2)}R`,
    },
    {
      key: 'result',
      header: 'Outcome',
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
      render: (row) => <StatusBadge label={row.grade || '-'} />,
    },
    {
      key: 'exit_time',
      header: 'Exit Time',
      tone: () => 'muted',
      render: (row) => row.exit_time?.slice(0, 16) || '-',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Performance Stats Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KPICard
          title="Total Net P&L"
          value={stats?.total_pnl ?? 0}
          isCurrency
          showPlus
          loading={statsLoading}
          subtitle={`Realized: ${formatCompactCurrency(stats?.realized_pnl ?? 0)}`}
          trend={{
            label: formatPercent(stats?.total_pnl_pct ?? 0),
            direction: (stats?.total_pnl ?? 0) >= 0 ? 'up' : 'down',
          }}
          icon={
            (stats?.total_pnl ?? 0) >= 0 ? (
              <TrendingUp className="h-4 w-4" />
            ) : (
              <TrendingDown className="h-4 w-4" />
            )
          }
          accent={(stats?.total_pnl ?? 0) >= 0 ? 'profit' : 'loss'}
        />

        <KPICard
          title="Profit Factor"
          value={(stats?.profit_factor ?? 0).toFixed(2)}
          loading={statsLoading}
          subtitle={`Expectancy: ${formatCurrency(stats?.expectancy ?? 0)}`}
          trend={{
            label: `Payoff: ${(stats?.payoff_ratio ?? 0).toFixed(2)}x`,
            direction: (stats?.profit_factor ?? 0) >= 1.5 ? 'up' : 'neutral',
          }}
          icon={<Scale className="h-4 w-4" />}
          accent="accent"
        />

        <KPICard
          title="Win Rate & Streak"
          value={`${(stats?.win_rate ?? 0).toFixed(1)}%`}
          loading={statsLoading}
          subtitle={`${stats?.wins ?? 0}W / ${stats?.losses ?? 0}L (${stats?.total_trades ?? 0})`}
          trend={{
            label: `Streak: ${stats?.current_streak ?? 'None'}`,
            direction: (stats?.win_rate ?? 0) >= 50 ? 'up' : 'neutral',
          }}
          icon={<Flame className="h-4 w-4" />}
          accent="warning"
        />

        <KPICard
          title="Max Drawdown & Sharpe"
          value={`${(stats?.max_drawdown ?? 0).toFixed(2)}%`}
          loading={statsLoading}
          subtitle={`Sharpe: ${(stats?.sharpe_ratio ?? 0).toFixed(2)} · Avg R: ${(stats?.avg_r_multiple ?? 0).toFixed(2)}R`}
          trend={{
            label: `Avg Hold: ${stats?.average_holding_period ?? '-'}`,
            direction: 'neutral',
          }}
          icon={<ShieldAlert className="h-4 w-4" />}
          accent="loss"
        />
      </div>

      {/* Best & Worst Trade Highlights */}
      {stats && (stats.best_trade || stats.worst_trade) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-profit/30 bg-bg-card p-4 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-profit/15 text-profit">
                <Award className="h-5 w-5" />
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wider text-text-secondary">Best Trade</p>
                <p className="text-sm font-bold text-text-primary">
                  {stats.best_trade?.symbol ?? '—'}
                </p>
                <p className="text-xs text-text-muted">{stats.best_trade?.exit_time ?? ''}</p>
              </div>
            </div>
            <div className="text-right tabular-nums">
              <p className="text-base font-bold text-profit">
                {formatCurrency(stats.best_trade?.pnl ?? 0, true)}
              </p>
              <p className="text-xs text-text-secondary">
                Avg Win: {formatCurrency(stats.avg_win)}
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-loss/30 bg-bg-card p-4 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-loss/15 text-loss">
                <TrendingDown className="h-5 w-5" />
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wider text-text-secondary">Worst Trade</p>
                <p className="text-sm font-bold text-text-primary">
                  {stats.worst_trade?.symbol ?? '—'}
                </p>
                <p className="text-xs text-text-muted">{stats.worst_trade?.exit_time ?? ''}</p>
              </div>
            </div>
            <div className="text-right tabular-nums">
              <p className="text-base font-bold text-loss">
                {formatCurrency(stats.worst_trade?.pnl ?? 0, true)}
              </p>
              <p className="text-xs text-text-secondary">
                Avg Loss: {formatCurrency(stats.avg_loss)}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Equity Curve + Drawdown Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-border bg-bg-card p-4 shadow-lg">
          <h2 className="text-sm font-bold text-text-primary mb-1">Equity Curve</h2>
          <p className="text-xs text-text-secondary mb-3">Historical portfolio value progression</p>
          {curveLoading ? (
            <div className="skeleton h-64 w-full rounded-lg" />
          ) : curveChartData.length === 0 ? (
            <div className="flex h-64 items-center justify-center text-xs text-text-muted">
              Not enough historical points recorded yet.
            </div>
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={curveChartData}>
                  <defs>
                    <linearGradient id="portEqGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor={chartTheme.profit} stopOpacity={0.35} />
                      <stop offset="95%" stopColor={chartTheme.profit} stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke={chartTheme.border} opacity={0.4} />
                  <XAxis dataKey="time" stroke={chartTheme.textMuted} fontSize={11} />
                  <YAxis
                    stroke={chartTheme.textMuted}
                    fontSize={11}
                    width={70}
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
                      'Total Value',
                    ]}
                  />
                  <Area
                    type="monotone"
                    dataKey="totalValue"
                    stroke={chartTheme.profit}
                    strokeWidth={2}
                    dot={curveChartData.length <= 3 ? { r: 4, fill: chartTheme.profit, strokeWidth: 0 } : false}
                    fill="url(#portEqGrad)"
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-border bg-bg-card p-4 shadow-lg">
          <h2 className="text-sm font-bold text-text-primary mb-1">Drawdown (%)</h2>
          <p className="text-xs text-text-secondary mb-3">Peak-to-trough underwater equity curve</p>
          {curveLoading ? (
            <div className="skeleton h-64 w-full rounded-lg" />
          ) : curveChartData.length === 0 ? (
            <div className="flex h-64 items-center justify-center text-xs text-text-muted">
              Not enough historical points recorded yet.
            </div>
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={curveChartData}>
                  <defs>
                    <linearGradient id="ddGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor={chartTheme.loss} stopOpacity={0.05} />
                      <stop offset="95%" stopColor={chartTheme.loss} stopOpacity={0.4} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke={chartTheme.border} opacity={0.4} />
                  <XAxis dataKey="time" stroke={chartTheme.textMuted} fontSize={11} />
                  <YAxis
                    stroke={chartTheme.textMuted}
                    fontSize={11}
                    tickFormatter={(v) => `${Number(v).toFixed(1)}%`}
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
                      typeof value === 'number' ? `${value.toFixed(2)}%` : String(value ?? ''),
                      'Drawdown',
                    ]}
                  />
                  <Area
                    type="monotone"
                    dataKey="drawdownPct"
                    stroke={chartTheme.loss}
                    strokeWidth={2}
                    dot={curveChartData.length <= 3 ? { r: 4, fill: chartTheme.loss, strokeWidth: 0 } : false}
                    fill="url(#ddGrad)"
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Filter Bar */}
      <FilterBar
        period={period}
        onPeriodChange={setPeriod}
        customStart={customStart}
        customEnd={customEnd}
        onCustomStartChange={setCustomStart}
        onCustomEndChange={setCustomEnd}
        eventFilter={eventFilter}
        onEventFilterChange={setEventFilter}
        segmentFilter={segmentFilter}
        onSegmentFilterChange={setSegmentFilter}
        multiSelectLabel="Grades"
        multiSelectOptions={[
          { label: 'Grade A+', value: 'A+' },
          { label: 'Grade A', value: 'A' },
          { label: 'Grade B', value: 'B' },
          { label: 'Grade C', value: 'C' },
        ]}
        selectedMultiValues={selectedGrades}
        onMultiSelectChange={setSelectedGrades}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        onClearFilters={clearFilters}
      />

      {/* Trade Distribution Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-border bg-bg-card p-4 shadow-lg">
          <h3 className="text-sm font-bold text-text-primary mb-1">Outcome Distribution</h3>
          <p className="text-xs text-text-secondary mb-3">Win vs Loss count in current filter</p>
          {winLossDistribution.length === 0 ? (
            <div className="flex h-56 items-center justify-center text-xs text-text-muted">
              No closed trades match current filters.
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 items-center gap-4">
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={winLossDistribution}
                      cx="50%"
                      cy="50%"
                      innerRadius={45}
                      outerRadius={74}
                      paddingAngle={3}
                      dataKey="value"
                      stroke="none"
                    >
                      {winLossDistribution.map((entry, idx) => (
                        <Cell
                          key={entry.name}
                          fill={distColors[idx % distColors.length]}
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
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="space-y-2.5 text-xs">
                {winLossDistribution.map((item, idx) => (
                  <div
                    key={item.name}
                    className="flex items-center justify-between rounded-lg border border-border bg-bg-secondary px-3 py-2"
                  >
                    <div className="flex items-center gap-2">
                      <span
                        className="h-2.5 w-2.5 rounded-full"
                        style={{ backgroundColor: distColors[idx % distColors.length] }}
                      />
                      <span className="text-text-secondary">{item.name}</span>
                    </div>
                    <span className="font-bold text-text-primary tabular-nums">{item.value}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-border bg-bg-card p-4 shadow-lg">
          <h3 className="text-sm font-bold text-text-primary mb-1">P&L by Confluence Grade</h3>
          <p className="text-xs text-text-secondary mb-3">Net realized performance across signal grades</p>
          {gradePnlBreakdown.length === 0 ? (
            <div className="flex h-56 items-center justify-center text-xs text-text-muted">
              No grade breakdown data available.
            </div>
          ) : (
            <div className="h-52 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={gradePnlBreakdown}>
                  <CartesianGrid strokeDasharray="3 3" stroke={chartTheme.border} opacity={0.4} />
                  <XAxis dataKey="grade" stroke={chartTheme.textMuted} fontSize={11} />
                  <YAxis
                    stroke={chartTheme.textMuted}
                    fontSize={11}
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
                      typeof value === 'number' ? formatCurrency(value, true) : String(value ?? ''),
                      'Realized P&L',
                    ]}
                  />
                  <Bar dataKey="pnl" radius={[4, 4, 0, 0]}>
                    {gradePnlBreakdown.map((g) => (
                      <Cell key={g.grade} fill={g.pnl >= 0 ? chartTheme.profit : chartTheme.loss} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      {/* Detailed Trade History Table + CSV Export */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-text-primary">
              Detailed Trade History ({filteredTrades.length})
            </h2>
            <p className="text-xs text-text-secondary">
              Complete record of realized trades, R-multiples, and exit reasons
            </p>
          </div>
          <button
            type="button"
            onClick={handleExportCsv}
            disabled={filteredTrades.length === 0}
            className="inline-flex items-center gap-2 rounded-xl border border-accent/45 bg-accent/10 px-4 py-2 text-xs font-bold text-accent hover:bg-accent/20 disabled:opacity-40 disabled:cursor-not-allowed transition-colors cursor-pointer"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </button>
        </div>

        <DataTable
          data={filteredTrades}
          columns={tradeColumns}
          rowKey={(r) => r.id}
          loading={closedLoading}
          maxHeightClass="max-h-[480px]"
          emptyTitle="No closed trades found"
          emptyDescription="Adjust your filters or complete paper trades to view historical trade performance."
        />
      </div>
    </div>
  );
}
