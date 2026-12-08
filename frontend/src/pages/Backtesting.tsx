import { useMemo, useState, type FormEvent } from 'react';
import {
  Activity,
  Award,
  BarChart3,
  Play,
  ShieldAlert,
  TrendingUp,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useRunBacktest } from '../hooks/useApi';
import { cn, formatCompactCurrency, formatCurrency, formatPercent } from '../lib/utils';
import { useChartTheme } from '../lib/theme';
import { KPICard } from '../components/common/KPICard';
import { DataTable, type DataTableColumn } from '../components/common/DataTable';
import { StatusBadge } from '../components/common/StatusBadge';
import type { BacktestTradeItem } from '../types/trading';

const PRESET_SYMBOLS = [
  'RELIANCE.NS',
  'TCS.NS',
  'HDFCBANK.NS',
  'INFY.NS',
  'ICICIBANK.NS',
  'SBIN.NS',
  'NIFTY',
  'BANKNIFTY',
  'SENSEX',
  'GOLD',
  'SILVER',
  'CRUDEOIL',
  'NATURALGAS',
];

const PERIODS = ['1mo', '3mo', '6mo', '1y', '2y'];
const INTERVALS = ['15m', '1h', '1d'];

export function Backtesting() {
  const chartTheme = useChartTheme();
  const [symbol, setSymbol] = useState('RELIANCE.NS');
  const [period, setPeriod] = useState('6mo');
  const [interval, setInterval] = useState('1d');
  const [minScore, setMinScore] = useState(7);
  const [initialCapital, setInitialCapital] = useState(1000000);

  const runBacktest = useRunBacktest();
  const result = runBacktest.data;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!symbol.trim()) return;
    runBacktest.mutate({
      symbol: symbol.trim().toUpperCase(),
      period,
      interval,
      min_confluence_score: minScore,
      initial_capital: initialCapital,
    });
  };

  const tradeColumns = useMemo<DataTableColumn<BacktestTradeItem>[]>(
    () => [
      {
        key: 'direction',
        header: 'Side',
        render: (row) => <StatusBadge label={row.direction} />,
      },
      {
        key: 'entry_date',
        header: 'Entry Date',
        render: (row) => <span className="text-text-secondary">{row.entry_date}</span>,
      },
      {
        key: 'entry_price',
        header: 'Entry',
        align: 'right',
        render: (row) => <span className="tabular-nums">{formatCurrency(row.entry_price)}</span>,
      },
      {
        key: 'exit_date',
        header: 'Exit Date',
        render: (row) => <span className="text-text-secondary">{row.exit_date}</span>,
      },
      {
        key: 'exit_price',
        header: 'Exit',
        align: 'right',
        render: (row) => <span className="tabular-nums">{formatCurrency(row.exit_price)}</span>,
      },
      {
        key: 'quantity',
        header: 'Qty',
        align: 'right',
        render: (row) => <span className="tabular-nums font-semibold">{row.quantity}</span>,
      },
      {
        key: 'pnl',
        header: 'Net P&L',
        align: 'right',
        render: (row) => (
          <span
            className={cn(
              'font-bold tabular-nums',
              row.pnl >= 0 ? 'text-profit' : 'text-loss'
            )}
          >
            {formatCurrency(row.pnl, true)}
          </span>
        ),
      },
      {
        key: 'pnl_pct',
        header: 'Return',
        align: 'right',
        render: (row) => (
          <span
            className={cn(
              'font-semibold tabular-nums',
              row.pnl_pct >= 0 ? 'text-profit' : 'text-loss'
            )}
          >
            {formatPercent(row.pnl_pct)}
          </span>
        ),
      },
      {
        key: 'r_multiple',
        header: 'R-Mult',
        align: 'right',
        render: (row) => <span className="tabular-nums">{row.r_multiple.toFixed(2)}R</span>,
      },
      {
        key: 'grade',
        header: 'Grade',
        render: (row) => <StatusBadge label={`Grade ${row.grade}`} />,
      },
      {
        key: 'exit_reason',
        header: 'Exit Reason',
        render: (row) => <StatusBadge label={row.exit_reason} variant="neutral" />,
      },
    ],
    []
  );

  return (
    <div className="space-y-6">
      {/* Parameters Bar */}
      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-border bg-bg-card p-5 shadow-lg space-y-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-text-primary flex items-center gap-2">
              <BarChart3 className="h-5 w-5 text-accent" />
              Confluence Strategy Backtesting Studio
            </h2>
            <p className="text-xs text-text-secondary">
              Candle-by-candle AutoTrader Confluence replay (15-pt MTF + Regime) with Target 1 partial profit-locking, breakeven lock, trailing stops, Reversal Guardian &amp; 0.03% brokerage
            </p>
          </div>
          <button
            type="submit"
            disabled={runBacktest.isPending}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-profit to-accent px-5 py-2.5 text-xs font-extrabold text-on-solid hover:opacity-95 disabled:opacity-60 transition-opacity cursor-pointer"
          >
            <Play className="h-4 w-4 fill-current" />
            {runBacktest.isPending ? 'Running Simulation...' : 'Run Backtest'}
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-text-secondary mb-1">
              Symbol
            </label>
            <input
              type="text"
              value={symbol}
              onChange={(e) => setSymbol(e.target.value.toUpperCase())}
              className="w-full rounded-lg border border-border bg-bg-secondary px-3 py-2 text-xs font-bold text-text-primary focus:border-profit focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-text-secondary mb-1">
              Lookback Period
            </label>
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              className="w-full rounded-lg border border-border bg-bg-secondary px-3 py-2 text-xs font-semibold text-text-primary focus:border-profit focus:outline-none"
            >
              {PERIODS.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-text-secondary mb-1">
              Candle Interval
            </label>
            <select
              value={interval}
              onChange={(e) => setInterval(e.target.value)}
              className="w-full rounded-lg border border-border bg-bg-secondary px-3 py-2 text-xs font-semibold text-text-primary focus:border-profit focus:outline-none"
            >
              {INTERVALS.map((iv) => (
                <option key={iv} value={iv}>
                  {iv}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-text-secondary mb-1">
              Min Confluence Score ({minScore}/15)
            </label>
            <input
              type="range"
              min={4}
              max={13}
              value={minScore}
              onChange={(e) => setMinScore(Number(e.target.value))}
              className="w-full accent-profit mt-2"
            />
          </div>

          <div>
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-text-secondary mb-1">
              Initial Capital (₹)
            </label>
            <input
              type="number"
              min={10000}
              step={10000}
              value={initialCapital}
              onChange={(e) => setInitialCapital(Number(e.target.value) || 1000000)}
              className="w-full rounded-lg border border-border bg-bg-secondary px-3 py-2 text-xs font-semibold text-text-primary focus:border-profit focus:outline-none"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] text-text-muted mr-1">Presets:</span>
          {PRESET_SYMBOLS.map((sym) => (
            <button
              key={sym}
              type="button"
              onClick={() => setSymbol(sym)}
              className={cn(
                'rounded-md border px-2.5 py-1 text-[11px] font-semibold transition-colors cursor-pointer',
                symbol === sym
                  ? 'border-profit/50 bg-profit/15 text-profit'
                  : 'border-border bg-bg-secondary text-text-secondary hover:text-text-primary'
              )}
            >
              {sym}
            </button>
          ))}
        </div>
      </form>

      {runBacktest.isError && (
        <div className="rounded-xl border border-loss/40 bg-loss/10 p-4 text-xs text-loss">
          Backtest failed: {runBacktest.error instanceof Error ? runBacktest.error.message : 'Unable to execute simulation.'}
        </div>
      )}

      {!result && !runBacktest.isPending && !runBacktest.isError && (
        <div className="rounded-xl border border-dashed border-border bg-bg-secondary/70 p-10 text-center">
          <Activity className="h-10 w-10 text-accent mx-auto mb-3 opacity-80" />
          <h3 className="text-sm font-bold text-text-primary">Ready to Simulate Historical Performance</h3>
          <p className="mt-1 text-xs text-text-secondary max-w-lg mx-auto">
            Select a symbol, timeframe, and minimum Confluence threshold above, then click{' '}
            <strong className="text-profit">Run Backtest</strong> to evaluate win rate, Sharpe ratio, alpha vs Buy & Hold, and max drawdown.
          </p>
        </div>
      )}

      {(result || runBacktest.isPending) && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <KPICard
              title="Strategy Total Return"
              value={result ? formatCurrency(result.total_return, true) : '—'}
              loading={runBacktest.isPending}
              trend={
                result
                  ? {
                      label: formatPercent(result.total_return_pct),
                      direction: result.total_return > 0 ? 'up' : result.total_return < 0 ? 'down' : 'neutral',
                    }
                  : undefined
              }
              subtitle={
                result
                  ? `vs Buy & Hold ${formatPercent(result.buy_hold_return_pct)} · Alpha ${formatPercent(result.alpha)}`
                  : ''
              }
              icon={<TrendingUp className="h-4 w-4" />}
              accent={result && result.total_return >= 0 ? 'profit' : 'loss'}
            />

            <KPICard
              title="Win Rate & Profit Factor"
              value={result ? `${result.win_rate.toFixed(1)}%` : '—'}
              loading={runBacktest.isPending}
              subtitle={
                result
                  ? `${result.winning_trades}W / ${result.losing_trades}L (${result.total_trades} total) · PF ${result.profit_factor.toFixed(2)}`
                  : ''
              }
              icon={<Award className="h-4 w-4" />}
              accent="accent"
            />

            <KPICard
              title="Sharpe & Sortino Ratio"
              value={result ? result.sharpe_ratio.toFixed(2) : '—'}
              loading={runBacktest.isPending}
              subtitle={
                result
                  ? `Sortino: ${result.sortino_ratio.toFixed(2)} · Avg ${result.avg_r_multiple.toFixed(2)}R`
                  : ''
              }
              icon={<Activity className="h-4 w-4" />}
              accent="profit"
            />

            <KPICard
              title="Max Drawdown"
              value={result ? `${result.max_drawdown.toFixed(2)}%` : '—'}
              loading={runBacktest.isPending}
              subtitle={
                result
                  ? `Calmar ${result.calmar_ratio.toFixed(2)} · Avg hold ${result.avg_holding_days.toFixed(1)}d`
                  : ''
              }
              icon={<ShieldAlert className="h-4 w-4" />}
              accent="warning"
            />
          </div>

          {/* Equity Curve Chart */}
          <div className="rounded-xl border border-border bg-bg-card p-5 shadow-lg">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
              <div>
                <h3 className="text-sm font-bold text-text-primary">
                  Equity Curve vs Buy & Hold ({result?.symbol})
                </h3>
                <p className="text-xs text-text-secondary">
                  Final Capital: {result ? formatCurrency(result.final_capital) : '—'}
                </p>
              </div>
            </div>

            {runBacktest.isPending ? (
              <div className="skeleton h-72 w-full rounded-lg" />
            ) : (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart
                    data={result?.equity_curve ?? []}
                    margin={{ top: 10, right: 16, left: 0, bottom: 0 }}
                  >
                    <defs>
                      <linearGradient id="btStrategyGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor={chartTheme.profit} stopOpacity={0.35} />
                        <stop offset="95%" stopColor={chartTheme.profit} stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid stroke={chartTheme.border} strokeDasharray="3 3" strokeOpacity={0.45} />
                    <XAxis
                      dataKey="date"
                      tick={{ fill: chartTheme.textSecondary, fontSize: 11 }}
                      tickLine={false}
                      minTickGap={30}
                    />
                    <YAxis
                      tick={{ fill: chartTheme.textSecondary, fontSize: 11 }}
                      tickLine={false}
                      axisLine={false}
                      domain={['auto', 'auto']}
                      tickFormatter={(v) => formatCompactCurrency(Number(v))}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: chartTheme.bgSecondary,
                        borderColor: chartTheme.border,
                        borderRadius: '10px',
                        fontSize: '12px',
                        color: chartTheme.textPrimary,
                      }}
                      formatter={(val: unknown) => formatCurrency(Number(val))}
                    />
                    <Legend wrapperStyle={{ fontSize: '12px', color: chartTheme.textSecondary }} />
                    <Area
                      type="monotone"
                      dataKey="equity"
                      name="Confluence Strategy"
                      stroke={chartTheme.profit}
                      strokeWidth={2}
                      fill="url(#btStrategyGrad)"
                    />
                    <Area
                      type="monotone"
                      dataKey="buy_hold_equity"
                      name="Buy & Hold Benchmark"
                      stroke={chartTheme.textSecondary}
                      strokeDasharray="4 4"
                      strokeWidth={1.5}
                      fill="none"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          {/* Simulated Trades Table */}
          <div className="rounded-xl border border-border bg-bg-card p-5 shadow-lg space-y-3">
            <h3 className="text-sm font-bold text-text-primary">
              Simulated Trade Executions ({result?.trades.length ?? 0})
            </h3>
            <DataTable
              data={result?.trades ?? []}
              columns={tradeColumns}
              rowKey={(r, i) => `${r.symbol}-${r.entry_date}-${i}`}
              loading={runBacktest.isPending}
              emptyTitle="No trades triggered"
              emptyDescription="No trades triggered at this confluence threshold during the selected window."
            />
          </div>
        </>
      )}
    </div>
  );
}
