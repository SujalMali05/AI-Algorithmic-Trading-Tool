import { useMemo, useState } from 'react';
import {
  Activity,
  BarChart3,
  Compass,
  Flame,
  Gauge,
  RefreshCw,
  ShieldCheck,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useIndexBreadth, useOptionChain } from '../hooks/useApi';
import { cn, formatCurrency, formatNumber, formatPercent } from '../lib/utils';
import { useChartTheme } from '../lib/theme';
import { KPICard } from '../components/common/KPICard';
import { StatusBadge } from '../components/common/StatusBadge';

const FNO_SYMBOLS = [
  'NIFTY',
  'BANKNIFTY',
  'SENSEX',
  'CRUDEOIL',
  'GOLD',
  'SILVER',
  'NATURALGAS',
] as const;

function formatOI(oi: number): string {
  if (oi >= 1e7) return `${(oi / 1e7).toFixed(2)} Cr`;
  if (oi >= 1e5) return `${(oi / 1e5).toFixed(2)} L`;
  if (oi >= 1e3) return `${(oi / 1e3).toFixed(1)} K`;
  return String(oi);
}

export function FnOOptions() {
  const chartTheme = useChartTheme();
  const [selectedIndex, setSelectedIndex] = useState<string>('NIFTY');
  const [numStrikes, setNumStrikes] = useState<number>(8);

  const supportsBreadth = ['NIFTY', 'BANKNIFTY', 'SENSEX'].includes(selectedIndex);

  const {
    data: chain,
    isLoading: chainLoading,
    isFetching: chainFetching,
    error: chainError,
    refetch: refetchChain,
  } = useOptionChain(selectedIndex, numStrikes);

  const {
    data: breadth,
    isLoading: breadthLoading,
    isFetching: breadthFetching,
    refetch: refetchBreadth,
  } = useIndexBreadth(selectedIndex);

  const maxOi = useMemo(() => {
    if (!chain?.strikes?.length) return 1;
    let peak = 1;
    for (const row of chain.strikes) {
      if (row.ce_oi > peak) peak = row.ce_oi;
      if (row.pe_oi > peak) peak = row.pe_oi;
    }
    return peak;
  }, [chain?.strikes]);

  const oiChartData = useMemo(
    () =>
      (chain?.strikes ?? []).map((s) => ({
        strike: String(s.strike),
        'Call OI': Math.round(s.ce_oi / 1000),
        'Put OI': Math.round(s.pe_oi / 1000),
      })),
    [chain?.strikes]
  );

  const sentimentVariant =
    chain?.oi_sentiment === 'BULLISH'
      ? 'profit'
      : chain?.oi_sentiment === 'BEARISH'
      ? 'loss'
      : 'warning';

  return (
    <div className="space-y-6">
      {/* Control Bar */}
      <div className="rounded-xl border border-border bg-bg-card p-4 shadow-lg">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-2">
            {FNO_SYMBOLS.map((sym) => {
              const active = selectedIndex === sym;
              return (
                <button
                  key={sym}
                  type="button"
                  onClick={() => setSelectedIndex(sym)}
                  className={cn(
                    'rounded-lg px-3.5 py-2 text-xs font-bold transition-all cursor-pointer border',
                    active
                      ? 'border-profit/55 bg-profit/15 text-profit'
                      : 'border-border bg-bg-secondary text-text-secondary hover:text-text-primary hover:border-accent/40'
                  )}
                >
                  {sym}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2.5">
            <label className="text-xs text-text-secondary flex items-center gap-2">
              Strikes (±):
              <select
                value={numStrikes}
                onChange={(e) => setNumStrikes(Number(e.target.value))}
                className="rounded-lg border border-border bg-bg-secondary px-2.5 py-1.5 text-xs font-semibold text-text-primary focus:border-profit focus:outline-none"
              >
                <option value={5}>±5 Strikes</option>
                <option value={8}>±8 Strikes</option>
                <option value={12}>±12 Strikes</option>
              </select>
            </label>
            <button
              type="button"
              onClick={() => {
                void refetchChain();
                if (supportsBreadth) void refetchBreadth();
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-bg-secondary px-3 py-1.5 text-xs font-semibold text-text-primary hover:border-accent/50 cursor-pointer"
            >
              <RefreshCw
                className={cn(
                  'h-3.5 w-3.5 text-accent',
                  (chainFetching || breadthFetching) && 'animate-spin'
                )}
              />
              Refresh
            </button>
          </div>
        </div>
      </div>

      {chainError && (
        <div className="rounded-xl border border-loss/45 bg-loss/10 p-4 text-xs text-loss">
          Failed to fetch option chain for {selectedIndex}: {chainError.message}
        </div>
      )}

      {/* Summary KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <KPICard
          title={`${selectedIndex} Spot & ATM`}
          value={chain ? formatCurrency(chain.spot_price) : '—'}
          loading={chainLoading}
          subtitle={
            chain
              ? `ATM ${formatNumber(chain.atm_strike)} · Exp ${chain.expiry_date}`
              : 'Loading spot...'
          }
          icon={<Compass className="h-4 w-4" />}
          accent="accent"
        />

        <KPICard
          title="Put-Call Ratio (PCR)"
          value={chain ? chain.pcr_oi.toFixed(2) : '—'}
          loading={chainLoading}
          subtitle={
            chain
              ? `Chg OI PCR: ${chain.pcr_chg_oi.toFixed(2)} · ${chain.oi_sentiment}`
              : ''
          }
          icon={<Gauge className="h-4 w-4" />}
          accent={sentimentVariant === 'profit' ? 'profit' : sentimentVariant === 'loss' ? 'loss' : 'warning'}
        />

        <KPICard
          title="Max Pain Strike"
          value={chain ? formatNumber(chain.max_pain_strike) : '—'}
          loading={chainLoading}
          subtitle={
            chain
              ? `DTE: ${chain.days_to_expiry.toFixed(1)}d · VIX: ${chain.india_vix.toFixed(2)}`
              : ''
          }
          icon={<ShieldCheck className="h-4 w-4" />}
          accent="warning"
        />

        <KPICard
          title="Key OI Walls"
          value={
            chain
              ? `R ${chain.resistance_strikes?.[0] ?? '—'} / S ${chain.support_strikes?.[0] ?? '—'}`
              : '—'
          }
          loading={chainLoading}
          subtitle={
            chain
              ? `CE ${formatOI(chain.total_ce_oi)} · PE ${formatOI(chain.total_pe_oi)}`
              : ''
          }
          icon={<BarChart3 className="h-4 w-4" />}
          accent="neutral"
        />

        <KPICard
          title="Chain Feed Source"
          value={
            chain?.data_source === 'ANGELONE_LIVE'
              ? 'AngelOne Live'
              : chain?.data_source === 'NSE_LIVE'
              ? 'NSE Live'
              : chain
              ? 'Live Spot + BS'
              : '—'
          }
          loading={chainLoading}
          subtitle={chain ? `Updated ${chain.timestamp}` : ''}
          icon={<Activity className="h-4 w-4" />}
          accent="profit"
        />
      </div>

      {/* OI Distribution Bar Chart */}
      <div className="rounded-xl border border-border bg-bg-card p-5 shadow-lg">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h3 className="text-sm font-bold text-text-primary">
              Open Interest Distribution by Strike (in K)
            </h3>
            <p className="text-xs text-text-secondary">
              Call OI walls (resistance) vs Put OI walls (support) around ATM {chain?.atm_strike ?? ''}
            </p>
          </div>
          {chain && (
            <StatusBadge
              label={`OI Bias: ${chain.oi_sentiment}`}
              variant={sentimentVariant}
              size="sm"
            />
          )}
        </div>

        {chainLoading ? (
          <div className="skeleton h-60 w-full rounded-lg" />
        ) : (
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={oiChartData} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid stroke={chartTheme.border} strokeDasharray="3 3" strokeOpacity={0.45} />
                <XAxis dataKey="strike" tick={{ fill: chartTheme.textSecondary, fontSize: 11 }} tickLine={false} />
                <YAxis tick={{ fill: chartTheme.textSecondary, fontSize: 11 }} tickLine={false} axisLine={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: chartTheme.bgSecondary,
                    borderColor: chartTheme.border,
                    borderRadius: '10px',
                    fontSize: '12px',
                    color: chartTheme.textPrimary,
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '12px', color: chartTheme.textSecondary }} />
                <Bar dataKey="Call OI" fill={chartTheme.loss} radius={[4, 4, 0, 0]} />
                <Bar dataKey="Put OI" fill={chartTheme.profit} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Interactive Option Chain Matrix */}
      <div className="rounded-xl border border-border bg-bg-card p-5 shadow-lg">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h3 className="text-sm font-bold text-text-primary">
              {selectedIndex} Option Chain & Black-Scholes Greeks
            </h3>
            <p className="text-xs text-text-secondary">
              Highlighted ATM row · Shaded ITM zones · OI bars scaled against peak strike OI
            </p>
          </div>
        </div>

        <div className="overflow-x-auto rounded-xl border border-border bg-bg-secondary">
          <table className="w-full border-collapse text-xs tabular-nums">
            <thead>
              <tr className="border-b border-border bg-bg-primary/90 text-[10px] font-bold uppercase tracking-wider text-text-secondary">
                <th className="px-3 py-2.5 text-right text-loss">CE OI</th>
                <th className="px-3 py-2.5 text-right">Chg OI</th>
                <th className="px-3 py-2.5 text-right">IV%</th>
                <th className="px-3 py-2.5 text-right">Delta</th>
                <th className="px-3 py-2.5 text-right">CE LTP</th>
                <th className="px-4 py-2.5 text-center bg-bg-card text-text-primary">STRIKE</th>
                <th className="px-3 py-2.5 text-left">PE LTP</th>
                <th className="px-3 py-2.5 text-left">Delta</th>
                <th className="px-3 py-2.5 text-left">IV%</th>
                <th className="px-3 py-2.5 text-left">Chg OI</th>
                <th className="px-3 py-2.5 text-left text-profit">PE OI</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/50">
              {chainLoading ? (
                <tr>
                  <td colSpan={11} className="p-6 text-center text-text-secondary">
                    Loading live option chain...
                  </td>
                </tr>
              ) : (
                (chain?.strikes ?? []).map((row) => {
                  const ceItm = chain ? row.strike < chain.spot_price : false;
                  const peItm = chain ? row.strike > chain.spot_price : false;
                  const ceBarPct = Math.min(100, Math.round((row.ce_oi / maxOi) * 100));
                  const peBarPct = Math.min(100, Math.round((row.pe_oi / maxOi) * 100));
                  return (
                    <tr
                      key={row.strike}
                      className={cn(
                        'transition-colors hover:bg-bg-hover/70',
                        row.is_atm && 'ring-1 ring-inset ring-warning/60 bg-warning/8'
                      )}
                    >
                      <td
                        className={cn(
                          'relative px-3 py-2 text-right font-medium text-text-primary',
                          ceItm && 'bg-loss/8'
                        )}
                      >
                        <div
                          className="absolute inset-y-0 right-0 bg-loss/15 pointer-events-none"
                          style={{ width: `${ceBarPct}%` }}
                        />
                        <span className="relative z-10">{formatOI(row.ce_oi)}</span>
                      </td>
                      <td
                        className={cn(
                          'px-3 py-2 text-right',
                          ceItm && 'bg-loss/8',
                          row.ce_chg_oi >= 0 ? 'text-profit' : 'text-loss'
                        )}
                      >
                        {row.ce_chg_oi >= 0 ? '+' : ''}
                        {formatOI(row.ce_chg_oi)}
                      </td>
                      <td className={cn('px-3 py-2 text-right text-text-secondary', ceItm && 'bg-loss/8')}>
                        {row.ce_iv.toFixed(1)}%
                      </td>
                      <td className={cn('px-3 py-2 text-right text-text-secondary', ceItm && 'bg-loss/8')}>
                        {row.ce_delta.toFixed(2)}
                      </td>
                      <td
                        className={cn(
                          'px-3 py-2 text-right font-bold text-text-primary',
                          ceItm && 'bg-loss/8'
                        )}
                      >
                        ₹{row.ce_ltp.toFixed(2)}
                      </td>

                      <td className="px-4 py-2 text-center font-extrabold bg-bg-card text-warning">
                        {formatNumber(row.strike)}
                        {row.is_atm && (
                          <span className="ml-1.5 rounded bg-warning/20 px-1 py-0.5 text-[9px] text-warning">
                            ATM
                          </span>
                        )}
                      </td>

                      <td
                        className={cn(
                          'px-3 py-2 text-left font-bold text-text-primary',
                          peItm && 'bg-profit/8'
                        )}
                      >
                        ₹{row.pe_ltp.toFixed(2)}
                      </td>
                      <td className={cn('px-3 py-2 text-left text-text-secondary', peItm && 'bg-profit/8')}>
                        {row.pe_delta.toFixed(2)}
                      </td>
                      <td className={cn('px-3 py-2 text-left text-text-secondary', peItm && 'bg-profit/8')}>
                        {row.pe_iv.toFixed(1)}%
                      </td>
                      <td
                        className={cn(
                          'px-3 py-2 text-left',
                          peItm && 'bg-profit/8',
                          row.pe_chg_oi >= 0 ? 'text-profit' : 'text-loss'
                        )}
                      >
                        {row.pe_chg_oi >= 0 ? '+' : ''}
                        {formatOI(row.pe_chg_oi)}
                      </td>
                      <td
                        className={cn(
                          'relative px-3 py-2 text-left font-medium text-text-primary',
                          peItm && 'bg-profit/8'
                        )}
                      >
                        <div
                          className="absolute inset-y-0 left-0 bg-profit/15 pointer-events-none"
                          style={{ width: `${peBarPct}%` }}
                        />
                        <span className="relative z-10">{formatOI(row.pe_oi)}</span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Constituent Breadth Heatmap for Equity Indices */}
      {supportsBreadth && (
        <div className="rounded-xl border border-border bg-bg-card p-5 shadow-lg space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-bold text-text-primary flex items-center gap-2">
                <Flame className="h-4 w-4 text-warning" />
                {selectedIndex} Heavyweight Constituent Breadth Heatmap
              </h3>
              <p className="text-xs text-text-secondary">
                Weighted multi-factor direction check across index constituents (VWAP + EMA + RSI)
              </p>
            </div>
            {breadth && (
              <div className="flex flex-wrap items-center gap-2 text-xs tabular-nums">
                <StatusBadge
                  label={`${breadth.breadth_signal} (${breadth.weighted_score >= 0 ? '+' : ''}${breadth.weighted_score.toFixed(1)})`}
                  variant={
                    breadth.weighted_score >= 20
                      ? 'profit'
                      : breadth.weighted_score <= -20
                      ? 'loss'
                      : 'warning'
                  }
                />
                <span className="rounded-lg border border-border bg-bg-secondary px-2.5 py-1 text-profit">
                  Bull Wt: {breadth.bullish_weight_pct.toFixed(1)}% ({breadth.advancers}↑)
                </span>
                <span className="rounded-lg border border-border bg-bg-secondary px-2.5 py-1 text-loss">
                  Bear Wt: {breadth.bearish_weight_pct.toFixed(1)}% ({breadth.decliners}↓)
                </span>
              </div>
            )}
          </div>

          {breadthLoading ? (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
              {Array.from({ length: 10 }).map((_, i) => (
                <div key={i} className="skeleton h-24 rounded-xl" />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
              {(breadth?.constituents ?? []).map((c) => {
                const bullish = c.bias === 'BULLISH';
                const bearish = c.bias === 'BEARISH';
                return (
                  <div
                    key={c.symbol}
                    className={cn(
                      'rounded-xl border p-3.5 transition-all tabular-nums',
                      bullish
                        ? 'border-profit/40 bg-profit/8'
                        : bearish
                        ? 'border-loss/40 bg-loss/8'
                        : 'border-border bg-bg-secondary'
                    )}
                  >
                    <div className="flex items-start justify-between gap-1">
                      <div>
                        <p className="text-xs font-bold text-text-primary">{c.name}</p>
                        <p className="text-[10px] text-text-muted">Wt {c.weight_pct.toFixed(1)}%</p>
                      </div>
                      {c.change_pct >= 0 ? (
                        <TrendingUp className="h-3.5 w-3.5 text-profit" />
                      ) : (
                        <TrendingDown className="h-3.5 w-3.5 text-loss" />
                      )}
                    </div>
                    <div className="mt-2 flex items-baseline justify-between">
                      <span className="text-sm font-extrabold text-text-primary">
                        ₹{c.price.toFixed(2)}
                      </span>
                      <span
                        className={cn(
                          'text-xs font-bold',
                          c.change_pct >= 0 ? 'text-profit' : 'text-loss'
                        )}
                      >
                        {formatPercent(c.change_pct)}
                      </span>
                    </div>
                    <div className="mt-2 flex items-center justify-between text-[10px] text-text-secondary">
                      <span>RSI {c.rsi.toFixed(0)}</span>
                      <span>{c.above_vwap ? 'VWAP+' : 'VWAP-'}</span>
                      <span>{c.ema_bullish ? 'EMA+' : 'EMA-'}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
