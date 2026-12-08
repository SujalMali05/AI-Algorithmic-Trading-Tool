import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  HistogramSeries,
  TickMarkType,
  createChart,
  type CandlestickData,
  type HistogramData,
  type IChartApi,
  type ISeriesApi,
  type Time,
  type UTCTimestamp,
} from 'lightweight-charts';
import {
  Activity,
  BarChart2,
  RefreshCw,
  Search,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { useStockAnalysis, useStockCandles, useStockPrice } from '../hooks/useApi';
import { cn, formatCurrency, formatNumber, formatPercent } from '../lib/utils';
import { CHART_PALETTES, useChartTheme } from '../lib/theme';
import { useStore } from '../store/useStore';
import { StatusBadge } from '../components/common/StatusBadge';
import type { CandleBar } from '../types/trading';

const POPULAR_SYMBOLS = [
  'RELIANCE.NS',
  'TCS.NS',
  'HDFCBANK.NS',
  'INFY.NS',
  'ICICIBANK.NS',
  'SBIN.NS',
  'BHARTIARTL.NS',
  'LT.NS',
  'NIFTY',
  'BANKNIFTY',
  'SENSEX',
];

const PERIOD_OPTIONS = ['1d', '5d', '1mo', '3mo', '6mo', '1y', '2y'];
const INTERVAL_OPTIONS = ['5m', '15m', '30m', '1h', '1d', '1wk'];

function parseTimestampToUnix(ts: string): number {
  const iso = ts.includes('T') ? ts : ts.replace(' ', 'T') + '+05:30';
  const ms = Date.parse(iso);
  if (!Number.isNaN(ms)) return Math.floor(ms / 1000);
  const fallbackMs = Date.parse(ts.replace(' ', 'T') + 'Z');
  return Number.isNaN(fallbackMs) ? 0 : Math.floor(fallbackMs / 1000);
}

interface CrosshairOhlc {
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export function StockAnalysis() {
  const chartTheme = useChartTheme();
  const [symbolInput, setSymbolInput] = useState('RELIANCE.NS');
  const [activeSymbol, setActiveSymbol] = useState('RELIANCE.NS');
  const [period, setPeriod] = useState('3mo');
  const [interval, setInterval] = useState('1d');
  const [hoveredBar, setHoveredBar] = useState<CrosshairOhlc | null>(null);

  const chartContainerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null);

  const {
    data: priceData,
    isLoading: priceLoading,
    isFetching: priceFetching,
    error: priceError,
    refetch: refetchPrice,
  } = useStockPrice(activeSymbol);

  const {
    data: candlesData,
    isLoading: candlesLoading,
    isFetching: candlesFetching,
    error: candlesError,
    refetch: refetchCandles,
  } = useStockCandles(activeSymbol, period, interval);

  const {
    data: analysisData,
    isLoading: analysisLoading,
    error: analysisError,
    refetch: refetchAnalysis,
  } = useStockAnalysis(activeSymbol, period, interval);

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = symbolInput.trim().toUpperCase();
    if (cleaned) {
      setActiveSymbol(cleaned);
    }
  };

  const { candlePoints, volumePoints, barLookup, latestBar } = useMemo(() => {
    const raw: CandleBar[] = candlesData?.candles ?? [];
    const dedupMap = new Map<number, CandleBar>();
    for (const c of raw) {
      const unix = parseTimestampToUnix(c.timestamp);
      if (unix > 0 && c.open > 0 && c.high > 0 && c.low > 0 && c.close > 0) {
        dedupMap.set(unix, c);
      }
    }

    const sortedTimes = Array.from(dedupMap.keys()).sort((a, b) => a - b);
    const candles: CandlestickData<UTCTimestamp>[] = [];
    const volumes: HistogramData<UTCTimestamp>[] = [];
    const lookup = new Map<number, CrosshairOhlc>();

    for (const t of sortedTimes) {
      const bar = dedupMap.get(t)!;
      const ut = t as UTCTimestamp;
      candles.push({
        time: ut,
        open: bar.open,
        high: bar.high,
        low: bar.low,
        close: bar.close,
      });
      volumes.push({
        time: ut,
        value: bar.volume,
        color: bar.close >= bar.open ? chartTheme.volUp : chartTheme.volDown,
      });
      lookup.set(t, {
        open: bar.open,
        high: bar.high,
        low: bar.low,
        close: bar.close,
        volume: bar.volume,
      });
    }

    const last = candles.length > 0 ? lookup.get(candles[candles.length - 1].time as number) ?? null : null;
    return { candlePoints: candles, volumePoints: volumes, barLookup: lookup, latestBar: last };
  }, [candlesData, chartTheme.volDown, chartTheme.volUp]);

  // Initialize TradingView Lightweight Charts v5 instance
  useEffect(() => {
    const container = chartContainerRef.current;
    if (!container) return;

    const palette = CHART_PALETTES[useStore.getState().theme];
    const chart = createChart(container, {
      layout: {
        background: { type: ColorType.Solid, color: palette.bgSecondary },
        textColor: palette.textSecondary,
        fontFamily: "'Inter', system-ui, sans-serif",
      },
      grid: {
        vertLines: { color: palette.grid },
        horzLines: { color: palette.grid },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: palette.accent, labelBackgroundColor: palette.bgCard },
        horzLine: { color: palette.accent, labelBackgroundColor: palette.bgCard },
      },
      rightPriceScale: {
        borderColor: palette.border,
      },
      localization: {
        timeFormatter: (time: Time) => {
          if (typeof time !== 'number') return String(time);
          const d = new Date(time * 1000);
          const hhmm = new Intl.DateTimeFormat('en-IN', {
            timeZone: 'Asia/Kolkata',
            hour: '2-digit',
            minute: '2-digit',
            hour12: false,
          }).format(d);
          if (hhmm === '00:00') {
            return new Intl.DateTimeFormat('en-IN', {
              timeZone: 'Asia/Kolkata',
              day: '2-digit',
              month: 'short',
              year: 'numeric',
            }).format(d);
          }
          return new Intl.DateTimeFormat('en-IN', {
            timeZone: 'Asia/Kolkata',
            day: '2-digit',
            month: 'short',
            hour: '2-digit',
            minute: '2-digit',
            hour12: false,
          }).format(d);
        },
      },
      timeScale: {
        borderColor: palette.border,
        timeVisible: true,
        secondsVisible: false,
        tickMarkFormatter: (time: Time, tickMarkType: TickMarkType) => {
          if (typeof time !== 'number') return null;
          const d = new Date(time * 1000);
          if (tickMarkType === TickMarkType.Year) {
            return new Intl.DateTimeFormat('en-IN', {
              timeZone: 'Asia/Kolkata',
              year: 'numeric',
            }).format(d);
          }
          if (tickMarkType === TickMarkType.Month) {
            return new Intl.DateTimeFormat('en-IN', {
              timeZone: 'Asia/Kolkata',
              month: 'short',
            }).format(d);
          }
          if (tickMarkType === TickMarkType.DayOfMonth) {
            return new Intl.DateTimeFormat('en-IN', {
              timeZone: 'Asia/Kolkata',
              day: '2-digit',
              month: 'short',
            }).format(d);
          }
          return new Intl.DateTimeFormat('en-IN', {
            timeZone: 'Asia/Kolkata',
            hour: '2-digit',
            minute: '2-digit',
            hour12: false,
          }).format(d);
        },
      },
      width: container.clientWidth,
      height: 430,
    });

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: palette.profit,
      downColor: palette.loss,
      borderVisible: false,
      wickUpColor: palette.profit,
      wickDownColor: palette.loss,
    });

    const volumeSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    });

    volumeSeries.priceScale().applyOptions({
      scaleMargins: {
        top: 0.8,
        bottom: 0,
      },
    });

    chartRef.current = chart;
    candleSeriesRef.current = candleSeries;
    volumeSeriesRef.current = volumeSeries;

    const resizeObserver = new ResizeObserver((entries) => {
      if (!entries.length || !chartRef.current) return;
      const { width } = entries[0].contentRect;
      if (width > 0) {
        chartRef.current.applyOptions({ width });
      }
    });
    resizeObserver.observe(container);

    return () => {
      resizeObserver.disconnect();
      chart.remove();
      chartRef.current = null;
      candleSeriesRef.current = null;
      volumeSeriesRef.current = null;
    };
  }, []);

  // Live-update TradingView chart colors when Light / Dark theme changes
  useEffect(() => {
    const chart = chartRef.current;
    const candleSeries = candleSeriesRef.current;
    if (!chart || !candleSeries) return;

    chart.applyOptions({
      layout: {
        background: { type: ColorType.Solid, color: chartTheme.bgSecondary },
        textColor: chartTheme.textSecondary,
      },
      grid: {
        vertLines: { color: chartTheme.grid },
        horzLines: { color: chartTheme.grid },
      },
      crosshair: {
        vertLine: { color: chartTheme.accent, labelBackgroundColor: chartTheme.bgCard },
        horzLine: { color: chartTheme.accent, labelBackgroundColor: chartTheme.bgCard },
      },
      rightPriceScale: {
        borderColor: chartTheme.border,
      },
      timeScale: {
        borderColor: chartTheme.border,
      },
    });

    candleSeries.applyOptions({
      upColor: chartTheme.profit,
      downColor: chartTheme.loss,
      wickUpColor: chartTheme.profit,
      wickDownColor: chartTheme.loss,
    });
  }, [chartTheme]);

  // Push updated series data + crosshair listener
  useEffect(() => {
    const chart = chartRef.current;
    const candleSeries = candleSeriesRef.current;
    const volumeSeries = volumeSeriesRef.current;
    if (!chart || !candleSeries || !volumeSeries) return;

    candleSeries.setData(candlePoints);
    volumeSeries.setData(volumePoints);
    chart.timeScale().fitContent();
    setHoveredBar(latestBar);

    const handleCrosshair = (param: { time?: unknown }) => {
      if (typeof param.time === 'number') {
        const hit = barLookup.get(param.time);
        if (hit) {
          setHoveredBar(hit);
          return;
        }
      }
      setHoveredBar(latestBar);
    };

    chart.subscribeCrosshairMove(handleCrosshair);
    return () => {
      chart.unsubscribeCrosshairMove(handleCrosshair);
    };
  }, [barLookup, candlePoints, latestBar, volumePoints]);

  const isUp = (priceData?.change ?? 0) >= 0;
  const displayBar = hoveredBar ?? latestBar;

  return (
    <div className="space-y-6">
      {/* Search & Symbol Selector Bar */}
      <div className="rounded-xl border border-border bg-bg-card p-4 shadow-lg space-y-3">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
          <form onSubmit={handleSearch} className="flex flex-wrap items-center gap-2 flex-1">
            <div className="relative flex-1 min-w-[200px] max-w-md">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted" />
              <input
                type="text"
                value={symbolInput}
                onChange={(e) => setSymbolInput(e.target.value.toUpperCase())}
                placeholder="Search NSE ticker or index (e.g. RELIANCE.NS, NIFTY)"
                className="h-10 w-full rounded-xl border border-border bg-bg-secondary pl-9 pr-3 text-xs font-semibold text-text-primary placeholder-text-muted focus:border-accent focus:outline-none"
              />
            </div>
            <button
              type="submit"
              className="h-10 rounded-xl bg-accent px-4 text-xs font-bold text-on-solid hover:bg-accent-hover transition-colors cursor-pointer"
            >
              Load Chart
            </button>
            <button
              type="button"
              onClick={() => {
                void refetchPrice();
                void refetchCandles();
              }}
              className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-border bg-bg-secondary px-3 text-xs font-semibold text-text-secondary hover:border-accent/50 hover:text-text-primary cursor-pointer"
            >
              <RefreshCw
                className={cn(
                  'h-3.5 w-3.5',
                  (priceFetching || candlesFetching) && 'animate-spin'
                )}
              />
              Refresh
            </button>
          </form>

          {/* Period & Interval Selectors */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center rounded-xl border border-border bg-bg-secondary p-1">
              {PERIOD_OPTIONS.map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setPeriod(p)}
                  className={cn(
                    'rounded-lg px-2.5 py-1 text-[11px] font-bold uppercase transition-colors cursor-pointer',
                    period === p
                      ? 'bg-accent/20 text-accent'
                      : 'text-text-secondary hover:text-text-primary'
                  )}
                >
                  {p}
                </button>
              ))}
            </div>

            <div className="flex items-center rounded-xl border border-border bg-bg-secondary p-1">
              {INTERVAL_OPTIONS.map((iv) => (
                <button
                  key={iv}
                  type="button"
                  onClick={() => setInterval(iv)}
                  className={cn(
                    'rounded-lg px-2.5 py-1 text-[11px] font-bold transition-colors cursor-pointer',
                    interval === iv
                      ? 'bg-profit/20 text-profit'
                      : 'text-text-secondary hover:text-text-primary'
                  )}
                >
                  {iv}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Popular Watchlist Quick Pills */}
        <div className="flex flex-wrap items-center gap-1.5 pt-1">
          <span className="text-[11px] font-medium text-text-muted mr-1">Watchlist:</span>
          {POPULAR_SYMBOLS.map((sym) => (
            <button
              key={sym}
              type="button"
              onClick={() => {
                setSymbolInput(sym);
                setActiveSymbol(sym);
              }}
              className={cn(
                'rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition-colors cursor-pointer',
                activeSymbol === sym
                  ? 'border-profit/60 bg-profit/15 text-profit'
                  : 'border-border bg-bg-secondary text-text-secondary hover:text-text-primary'
              )}
            >
              {sym.replace('.NS', '')}
            </button>
          ))}
        </div>
      </div>

      {/* Price Header Banner */}
      <div className="rounded-xl border border-border bg-bg-card p-5 shadow-lg">
        {priceLoading ? (
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-2">
              <div className="skeleton h-6 w-40 rounded" />
              <div className="skeleton h-8 w-52 rounded" />
            </div>
            <div className="skeleton h-12 w-48 rounded" />
          </div>
        ) : priceError ? (
          <div className="flex items-center justify-between text-xs text-loss">
            <span>Failed to load live price for {activeSymbol}: {priceError.message}</span>
            <StatusBadge label="UNAVAILABLE" variant="loss" />
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2.5">
                <h2 className="text-xl font-extrabold tracking-tight text-text-primary">
                  {priceData?.symbol ?? activeSymbol}
                </h2>
                {priceData?.source && (
                  <StatusBadge label={priceData.source} variant="accent" />
                )}
              </div>
              <div className="mt-1.5 flex items-baseline gap-3 tabular-nums">
                <span className="text-3xl font-extrabold text-text-primary">
                  {formatCurrency(priceData?.price ?? 0)}
                </span>
                <span
                  className={cn(
                    'inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold',
                    isUp
                      ? 'bg-profit/15 text-profit'
                      : 'bg-loss/15 text-loss'
                  )}
                >
                  {isUp ? (
                    <TrendingUp className="h-3.5 w-3.5" />
                  ) : (
                    <TrendingDown className="h-3.5 w-3.5" />
                  )}
                  {formatCurrency(priceData?.change ?? 0, true)} ({formatPercent(priceData?.change_pct ?? 0)})
                </span>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs tabular-nums">
              <div className="rounded-lg border border-border bg-bg-secondary px-3.5 py-2">
                <span className="text-text-secondary">Volume</span>
                <p className="mt-0.5 font-bold text-text-primary">
                  {formatNumber(
                    (priceData?.volume ?? 0) > 0
                      ? (priceData?.volume ?? 0)
                      : (latestBar?.volume ?? 0)
                  )}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-bg-secondary px-3.5 py-2">
                <span className="text-text-secondary">Candles Loaded</span>
                <p className="mt-0.5 font-bold text-accent">
                  {candlesData?.count ?? 0} bars
                </p>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* TradingView Lightweight Chart Container */}
      <div className="rounded-xl border border-border bg-bg-card p-4 shadow-lg">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div className="flex items-center gap-2">
            <BarChart2 className="h-4 w-4 text-accent" />
            <h3 className="text-sm font-bold text-text-primary">
              {activeSymbol} · Candlestick & Volume ({period} / {interval})
            </h3>
          </div>

          {displayBar && (
            <div className="flex flex-wrap items-center gap-3 text-xs font-mono-tabular">
              <span className="text-text-secondary">
                O: <b className="text-text-primary">{displayBar.open.toFixed(2)}</b>
              </span>
              <span className="text-text-secondary">
                H: <b className="text-profit">{displayBar.high.toFixed(2)}</b>
              </span>
              <span className="text-text-secondary">
                L: <b className="text-loss">{displayBar.low.toFixed(2)}</b>
              </span>
              <span className="text-text-secondary">
                C:{' '}
                <b
                  className={
                    displayBar.close >= displayBar.open ? 'text-profit' : 'text-loss'
                  }
                >
                  {displayBar.close.toFixed(2)}
                </b>
              </span>
              <span className="text-text-secondary">
                Vol: <b className="text-accent">{formatNumber(displayBar.volume)}</b>
              </span>
            </div>
          )}
        </div>

        <div className="relative rounded-xl border border-border bg-bg-secondary overflow-hidden">
          {candlesLoading && (
            <div className="absolute inset-0 z-10 flex items-center justify-center bg-bg-secondary/85">
              <div className="space-y-3 w-4/5">
                <div className="skeleton h-6 w-48 rounded" />
                <div className="skeleton h-64 w-full rounded-lg" />
              </div>
            </div>
          )}
          {candlesError && !candlesLoading && (
            <div className="absolute inset-0 z-10 flex flex-col items-center justify-center bg-bg-secondary/95 p-6 text-center">
              <Activity className="h-8 w-8 text-loss mb-2" />
              <p className="text-sm font-semibold text-text-primary">
                Candle Data Unavailable
              </p>
              <p className="mt-1 text-xs text-text-secondary max-w-md">
                {candlesError.message}
              </p>
            </div>
          )}
          <div ref={chartContainerRef} className="w-full h-[430px]" />
        </div>
      </div>

      {/* AI Confluence Scorecard & Trade Setup */}
      <div className="rounded-xl border border-border bg-bg-card p-5 shadow-lg space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-text-primary flex items-center gap-2">
              <Activity className="h-4 w-4 text-profit" />
              AI Confluence Engine & Regime Scorecard
            </h3>
            <p className="text-xs text-text-secondary mt-0.5">
              Multi-factor technical confluence score, regime classification & suggested levels
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {analysisData && (
              <>
                <StatusBadge label={`Regime: ${analysisData.regime}`} variant="accent" />
                <StatusBadge
                  label={`Signal: ${analysisData.signal}`}
                  variant={
                    analysisData.signal.includes('BUY')
                      ? 'profit'
                      : analysisData.signal.includes('SELL')
                      ? 'loss'
                      : 'warning'
                  }
                />
                <StatusBadge label={`Grade ${analysisData.grade}`} />
              </>
            )}
            <button
              type="button"
              onClick={() => void refetchAnalysis()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-bg-secondary px-2.5 py-1 text-xs font-semibold text-text-secondary hover:text-text-primary cursor-pointer"
            >
              <RefreshCw className="h-3 w-3" />
              Re-Score
            </button>
          </div>
        </div>

        {analysisLoading ? (
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="skeleton h-20 rounded-xl" />
            ))}
          </div>
        ) : analysisError ? (
          <div className="rounded-xl border border-border bg-bg-secondary p-4 text-xs text-text-secondary">
            AI Confluence analysis unavailable for {activeSymbol} on {period}/{interval}:{' '}
            {analysisError.message}
          </div>
        ) : analysisData ? (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 tabular-nums">
              <div className="rounded-xl border border-border bg-bg-secondary p-3">
                <span className="text-[11px] uppercase text-text-muted">Confluence Score</span>
                <p className="mt-1 text-lg font-extrabold text-profit">
                  {analysisData.total_score} / {analysisData.max_score}
                </p>
                <span className="text-[11px] text-text-secondary">
                  Confidence {analysisData.confidence_pct.toFixed(1)}%
                </span>
              </div>
              <div className="rounded-xl border border-border bg-bg-secondary p-3">
                <span className="text-[11px] uppercase text-text-muted">Suggested Entry</span>
                <p className="mt-1 text-lg font-extrabold text-text-primary">
                  {formatCurrency(analysisData.entry_price)}
                </p>
                <span className="text-[11px] text-text-secondary">
                  Size ~{analysisData.position_size_shares} qty
                </span>
              </div>
              <div className="rounded-xl border border-border bg-bg-secondary p-3">
                <span className="text-[11px] uppercase text-text-muted">Stop-Loss</span>
                <p className="mt-1 text-lg font-extrabold text-loss">
                  {analysisData.stop_loss > 0 ? formatCurrency(analysisData.stop_loss) : '-'}
                </p>
                <span className="text-[11px] text-text-secondary">ATR-adaptive</span>
              </div>
              <div className="rounded-xl border border-border bg-bg-secondary p-3">
                <span className="text-[11px] uppercase text-text-muted">Target 1</span>
                <p className="mt-1 text-lg font-extrabold text-profit">
                  {analysisData.target_1 > 0 ? formatCurrency(analysisData.target_1) : '-'}
                </p>
                <span className="text-[11px] text-text-secondary">
                  R:R {analysisData.risk_reward_t1.toFixed(2)}
                </span>
              </div>
              <div className="rounded-xl border border-border bg-bg-secondary p-3">
                <span className="text-[11px] uppercase text-text-muted">Target 2</span>
                <p className="mt-1 text-lg font-extrabold text-accent">
                  {analysisData.target_2 > 0 ? formatCurrency(analysisData.target_2) : '-'}
                </p>
                <span className="text-[11px] text-text-secondary">
                  R:R {analysisData.risk_reward_t2.toFixed(2)}
                </span>
              </div>
              <div className="rounded-xl border border-border bg-bg-secondary p-3">
                <span className="text-[11px] uppercase text-text-muted">RSI / ADX</span>
                <p className="mt-1 text-lg font-extrabold text-warning">
                  {(analysisData.indicators.rsi_14 ?? 0).toFixed(1)} /{' '}
                  {(analysisData.indicators.adx_14 ?? 0).toFixed(1)}
                </p>
                <span className="text-[11px] text-text-secondary">
                  EMA21 {analysisData.indicators.ema_21 ? formatCurrency(analysisData.indicators.ema_21) : '-'}
                </span>
              </div>
            </div>

            {analysisData.signals.length > 0 && (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                {analysisData.signals.map((sig) => {
                  const pct =
                    sig.max_score > 0
                      ? Math.max(0, Math.min(100, (sig.score / sig.max_score) * 100))
                      : 0;
                  return (
                    <div
                      key={sig.name}
                      className="rounded-xl border border-border bg-bg-secondary/90 p-3.5 space-y-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-text-primary">{sig.name}</span>
                        <div className="flex items-center gap-2">
                          <StatusBadge
                            label={sig.status}
                            variant={
                              sig.status === 'BULLISH'
                                ? 'profit'
                                : sig.status === 'BEARISH'
                                ? 'loss'
                                : 'neutral'
                            }
                          />
                          <span className="text-xs font-extrabold text-accent tabular-nums">
                            {sig.score}/{sig.max_score}
                          </span>
                        </div>
                      </div>
                      <div className="h-1.5 w-full rounded-full bg-bg-card overflow-hidden">
                        <div
                          className="h-full rounded-full bg-gradient-to-r from-accent to-profit"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      <p className="text-[11px] text-text-secondary leading-snug">
                        {sig.description}
                      </p>
                    </div>
                  );
                })}
              </div>
            )}
          </>
        ) : null}
      </div>
    </div>
  );
}
