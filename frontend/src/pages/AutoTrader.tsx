import { useMemo, useState } from 'react';
import {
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
  Bot,
  Check,
  Play,
  RefreshCw,
  RotateCcw,
  Save,
  Settings2,
  Square,
  Terminal,
  Trash2,
} from 'lucide-react';
import {
  useBotLogs,
  useBotStatus,
  useClearBotLogs,
  useClosedPositions,
  useOpenPositions,
  useOrders,
  usePortfolio,
  useScanOnce,
  useStartBot,
  useStopBot,
  useUpdateConfig,
} from '../hooks/useApi';
import { useStore } from '../store/useStore';
import {
  cn,
  formatCompactCurrency,
  formatCurrency,
  formatPercent,
  matchesDatePeriod,
  matchesEventFilter,
  matchesSegment,
} from '../lib/utils';
import { KPICard } from '../components/common/KPICard';
import { DataTable, type DataTableColumn } from '../components/common/DataTable';
import { EnvComparisonBar } from '../components/common/EnvComparisonBar';
import { FilterBar } from '../components/common/FilterBar';
import { QtyCell } from '../components/common/QtyCell';
import { StatusBadge } from '../components/common/StatusBadge';
import { useChartTheme } from '../lib/theme';
import type {
  AutoTraderConfig,
  BotLogEntry,
  Order,
  Position,
  SegmentFilter,
  TimePeriodFilter,
  TradeEventFilter,
  TradingCategory,
  TradingEnvId,
} from '../types/trading';

const ALL_CATEGORIES: Array<{ key: TradingCategory; label: string }> = [
  { key: 'NIFTY_OPTIONS', label: 'NIFTY Options' },
  { key: 'BANKNIFTY_OPTIONS', label: 'BANKNIFTY Options' },
  { key: 'SENSEX_OPTIONS', label: 'SENSEX Options' },
  { key: 'COMMODITIES', label: 'Commodities (MCX)' },
  { key: 'NSE_STOCKS', label: 'NSE Stocks (MIS)' },
];

type PositionTab =
  | 'running_eq'
  | 'running_fno'
  | 'done_eq'
  | 'done_fno'
  | 'ledger'
  | 'analytics';

const DEFAULT_CONFIG: AutoTraderConfig = {
  mode: 'ALL',
  active_categories: ALL_CATEGORIES.map((c) => c.key),
  min_grade: 'B',
  timeframe: '15m',
  interval_seconds: 120,
  max_open_positions: 5,
  max_daily_trades: 8,
  lots_per_fno_trade: 1,
  demo_24_7: true,
  mis_intraday_mode: true,
  mis_leverage: 5,
  enable_reversal_guardian: true,
  fno_exit_profile: 'BOTH',
  fno_max_one_per_underlying: true,
  enable_index_breadth: true,
  fno_intraday_square_off: true,
  max_trade_capital_pct: 50,
};

export function AutoTrader() {
  const chartTheme = useChartTheme();
  const allocColors = useMemo(
    () => [chartTheme.neutralSlice, chartTheme.profit, chartTheme.warning],
    [chartTheme]
  );
  const activeEnv = useStore((s) => s.activeEnv);
  const wsPortfolio = useStore((s) => s.portfolio);
  const wsOpenPositions = useStore((s) => s.openPositions);
  const wsBotStatus = useStore((s) => s.botStatus);
  const wsLogs = useStore((s) => s.logs);
  const wsPositionsReceived = useStore((s) => s.wsPositionsReceived);
  const wsPortfolioReceived = useStore((s) => s.wsPortfolioReceived);

  const { data: restPortfolio } = usePortfolio();
  const { data: restOpenPositions } = useOpenPositions();
  const { data: closedPositions = [], isLoading: closedLoading } = useClosedPositions(500);
  const { data: orders = [] } = useOrders(500);
  const { data: restBotStatus } = useBotStatus();
  const { data: restLogs = [] } = useBotLogs(200);

  const startBot = useStartBot();
  const stopBot = useStopBot();
  const scanOnce = useScanOnce();
  const updateConfig = useUpdateConfig();
  const clearLogs = useClearBotLogs();

  const portfolio = (wsPortfolioReceived ? wsPortfolio : null) ?? restPortfolio ?? wsPortfolio ?? null;
  const openPositions = useMemo(
    () => (wsPositionsReceived ? wsOpenPositions : (restOpenPositions ?? [])),
    [restOpenPositions, wsOpenPositions, wsPositionsReceived]
  );
  const botStatus = wsBotStatus ?? restBotStatus ?? null;
  const logs: BotLogEntry[] = wsLogs.length > 0 ? wsLogs : restLogs;
  const isRunning = Boolean(botStatus?.running);

  // Merge user edits cleanly per-environment over live server config without effect setState
  const [draftByEnv, setDraftByEnv] = useState<
    Partial<Record<TradingEnvId, Partial<AutoTraderConfig>>>
  >({});
  const draftOverrides = useMemo(() => draftByEnv[activeEnv] ?? {}, [activeEnv, draftByEnv]);
  const configDirty = Object.keys(draftOverrides).length > 0;
  const serverConfig = botStatus?.config ?? DEFAULT_CONFIG;
  const draftConfig = useMemo<AutoTraderConfig>(
    () => ({ ...serverConfig, ...draftOverrides }),
    [draftOverrides, serverConfig]
  );

  const updateDraft = <K extends keyof AutoTraderConfig>(key: K, value: AutoTraderConfig[K]) => {
    setDraftByEnv((prev) => ({
      ...prev,
      [activeEnv]: { ...(prev[activeEnv] ?? {}), [key]: value },
    }));
  };
  const clearDraftForEnv = (envId: TradingEnvId) => {
    setDraftByEnv((prev) => {
      const copy = { ...prev };
      delete copy[envId];
      return copy;
    });
  };

  const toggleCategory = (cat: TradingCategory) => {
    const exists = draftConfig.active_categories.includes(cat);
    const nextCats = exists
      ? draftConfig.active_categories.filter((c) => c !== cat)
      : [...draftConfig.active_categories, cat];
    const nextMode =
      nextCats.length === ALL_CATEGORIES.length
        ? 'ALL'
        : nextCats.length === 0
          ? 'NONE'
          : nextCats.join(', ');
    setDraftByEnv((prev) => ({
      ...prev,
      [activeEnv]: {
        ...(prev[activeEnv] ?? {}),
        active_categories: nextCats,
        mode: nextMode,
      },
    }));
  };

  const handleSaveConfig = () => {
    const targetEnv = activeEnv;
    const modeSummary =
      draftConfig.active_categories.length === ALL_CATEGORIES.length
        ? 'ALL'
        : draftConfig.active_categories.length === 0
          ? 'NONE'
          : draftConfig.active_categories.join(', ');

    updateConfig.mutate(
      {
        ...draftConfig,
        mode: modeSummary,
      },
      {
        onSuccess: () => clearDraftForEnv(targetEnv),
      }
    );
  };

  // Filters & Tabs
  const [period, setPeriod] = useState<TimePeriodFilter>('All Data');
  const [customStart, setCustomStart] = useState('');
  const [customEnd, setCustomEnd] = useState('');
  const [eventFilter, setEventFilter] = useState<TradeEventFilter>('All Events');
  const [segmentFilter, setSegmentFilter] = useState<SegmentFilter>('All Segments');
  const [searchQuery, setSearchQuery] = useState('');
  const [activeTab, setActiveTab] = useState<PositionTab>('running_eq');
  const [logLevel, setLogLevel] = useState<'ALL' | 'TRADE' | 'SCAN' | 'INFO' | 'WARN' | 'ERROR'>('ALL');

  const clearAllFilters = () => {
    setPeriod('All Data');
    setCustomStart('');
    setCustomEnd('');
    setEventFilter('All Events');
    setSegmentFilter('All Segments');
    setSearchQuery('');
  };

  const { filteredOpen, filteredClosed, filteredOrders } = useMemo(() => {
    const q = searchQuery.trim().toUpperCase();

    const fOpen = openPositions.filter((p) => {
      if (q && !p.symbol.toUpperCase().includes(q)) return false;
      if (!matchesSegment(segmentFilter, p.symbol, p.is_fno)) return false;
      if (!matchesDatePeriod(p.entry_time, period, customStart, customEnd)) return false;
      return matchesEventFilter(eventFilter, p.notes, p.unrealized_pnl, true, false);
    });

    const fClosed = closedPositions.filter((p) => {
      if (q && !p.symbol.toUpperCase().includes(q)) return false;
      if (!matchesSegment(segmentFilter, p.symbol, p.is_fno)) return false;
      if (!matchesDatePeriod(p.exit_time || p.entry_time, period, customStart, customEnd)) {
        return false;
      }
      return matchesEventFilter(eventFilter, p.notes, p.realized_pnl, false, false);
    });

    const fOrders = orders.filter((o) => {
      if (q && !o.symbol.toUpperCase().includes(q)) return false;
      if (!matchesSegment(segmentFilter, o.symbol, o.is_fno)) return false;
      if (!matchesDatePeriod(o.fill_timestamp || o.timestamp, period, customStart, customEnd)) {
        return false;
      }
      return matchesEventFilter(eventFilter, o.notes, 0, false, true);
    });

    return { filteredOpen: fOpen, filteredClosed: fClosed, filteredOrders: fOrders };
  }, [
    closedPositions,
    customEnd,
    customStart,
    eventFilter,
    openPositions,
    orders,
    period,
    searchQuery,
    segmentFilter,
  ]);

  const openEq = useMemo(() => filteredOpen.filter((p) => !p.is_fno), [filteredOpen]);
  const openFno = useMemo(() => filteredOpen.filter((p) => p.is_fno), [filteredOpen]);
  const doneEq = useMemo(() => filteredClosed.filter((p) => !p.is_fno), [filteredClosed]);
  const doneFno = useMemo(() => filteredClosed.filter((p) => p.is_fno), [filteredClosed]);

  const filteredLogs = useMemo(() => {
    const q = searchQuery.trim().toUpperCase();
    return logs.filter((entry) => {
      if (logLevel !== 'ALL' && entry.level.toUpperCase() !== logLevel) return false;
      if (!matchesDatePeriod(entry.time, period, customStart, customEnd)) return false;
      if (q && !entry.message.toUpperCase().includes(q)) return false;
      return true;
    });
  }, [customEnd, customStart, logLevel, logs, period, searchQuery]);

  // Analytics Chart Data
  const allocationChartData = useMemo(() => {
    const cash = Math.max(portfolio?.cash ?? 0, 0);
    const eqCap = openPositions
      .filter((p) => !p.is_fno)
      .reduce((s, p) => s + p.capital_used, 0);
    const fnoCap = openPositions
      .filter((p) => p.is_fno)
      .reduce((s, p) => s + p.capital_used, 0);
    return [
      { name: 'Available Cash', value: Math.round(cash) },
      { name: 'Equity / MIS', value: Math.round(eqCap) },
      { name: 'F&O / Commodity', value: Math.round(fnoCap) },
    ].filter((x) => x.value > 0);
  }, [openPositions, portfolio?.cash]);

  const dailyPnlData = useMemo(() => {
    const map = new Map<string, number>();
    for (const p of filteredClosed) {
      const day = (p.exit_time || p.entry_time || '').slice(0, 10);
      if (!day) continue;
      map.set(day, (map.get(day) ?? 0) + p.realized_pnl);
    }
    return Array.from(map.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([date, pnl]) => ({ date: date.slice(5), pnl: Number(pnl.toFixed(2)) }));
  }, [filteredClosed]);

  // Table Columns for Running Positions
  const runningColumns: DataTableColumn<Position>[] = [
    {
      key: 'id',
      header: '#',
      sortable: false,
      render: (_row, idx) => <span className="text-text-muted">{idx + 1}</span>,
    },
    {
      key: 'position_type',
      header: 'Type',
      render: (row) => <StatusBadge label={row.position_type} />,
    },
    {
      key: 'symbol',
      header: 'Symbol',
      render: (row) => (
        <div className="flex flex-col">
          <span className="font-bold text-text-primary">{row.symbol}</span>
          {row.expiry && <span className="text-[10px] text-text-secondary">Exp: {row.expiry}</span>}
        </div>
      ),
    },
    {
      key: 'flag',
      header: 'Flag / Mode',
      render: (row) => (
        <div className="flex items-center gap-1">
          <StatusBadge label={row.flag} />
          {row.trade_mode && row.flag !== row.trade_mode && (
            <StatusBadge label={row.trade_mode} />
          )}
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
      key: 'capital_used',
      header: 'Capital Used',
      align: 'right',
      render: (row) => formatCurrency(row.capital_used),
    },
    {
      key: 'current_value',
      header: 'Current Value',
      align: 'right',
      render: (row) => formatCurrency(row.current_value),
    },
    {
      key: 'entry_price',
      header: 'Entry',
      align: 'right',
      render: (row) => formatCurrency(row.entry_price),
    },
    {
      key: 'current_price',
      header: 'LTP',
      align: 'right',
      render: (row) => formatCurrency(row.current_price),
    },
    {
      key: 'stop_loss',
      header: 'SL',
      align: 'right',
      tone: () => 'loss',
      render: (row) => (row.stop_loss > 0 ? formatCurrency(row.stop_loss) : '—'),
    },
    {
      key: 'risk_at_sl',
      header: 'Risk @ SL',
      align: 'right',
      tone: () => 'warning',
      render: (row) => formatCurrency(row.risk_at_sl),
    },
    {
      key: 'target_1',
      header: 'Target 1',
      align: 'right',
      tone: () => 'profit',
      render: (row) => (row.target_1 > 0 ? formatCurrency(row.target_1) : '—'),
    },
    {
      key: 'unrealized_pnl',
      header: 'Unrealized P&L',
      align: 'right',
      tone: (row) => (row.unrealized_pnl >= 0 ? 'profit' : 'loss'),
      render: (row) => formatCurrency(row.unrealized_pnl, true),
    },
    {
      key: 'unrealized_pnl_pct',
      header: 'P&L %',
      align: 'right',
      tone: (row) => (row.unrealized_pnl_pct >= 0 ? 'profit' : 'loss'),
      render: (row) => formatPercent(row.unrealized_pnl_pct),
    },
    {
      key: 'grade',
      header: 'Grade',
      align: 'center',
      render: (row) => <StatusBadge label={row.grade || '-'} />,
    },
    {
      key: 'entry_time',
      header: 'Entry Time',
      tone: () => 'muted',
      render: (row) => row.entry_time?.slice(0, 16) || '-',
    },
  ];

  // Table Columns for Done Positions
  const doneColumns: DataTableColumn<Position>[] = [
    {
      key: 'id',
      header: '#',
      sortable: false,
      render: (_row, idx) => <span className="text-text-muted">{idx + 1}</span>,
    },
    {
      key: 'position_type',
      header: 'Type',
      render: (row) => <StatusBadge label={row.position_type} />,
    },
    {
      key: 'symbol',
      header: 'Symbol',
      render: (row) => (
        <div className="flex flex-col">
          <span className="font-bold text-text-primary">{row.symbol}</span>
          {row.expiry && <span className="text-[10px] text-text-secondary">Exp: {row.expiry}</span>}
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
      key: 'capital_used',
      header: 'Capital Used',
      align: 'right',
      render: (row) => formatCurrency(row.capital_used),
    },
    {
      key: 'exit_value',
      header: 'Exit Value',
      align: 'right',
      sortValue: (row) => row.exit_price * row.quantity,
      render: (row) => formatCurrency(row.exit_price * row.quantity),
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
      key: 'return_pct',
      header: 'Return %',
      align: 'right',
      sortValue: (row) => (row.capital_used > 0 ? (row.realized_pnl / row.capital_used) * 100 : 0),
      tone: (row) => (row.realized_pnl >= 0 ? 'profit' : 'loss'),
      render: (row) => {
        const pct = row.capital_used > 0 ? (row.realized_pnl / row.capital_used) * 100 : 0;
        return formatPercent(pct);
      },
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
      key: 'flag',
      header: 'Flag',
      render: (row) => <StatusBadge label={row.flag} />,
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
    {
      key: 'notes',
      header: 'Notes',
      tone: () => 'muted',
      render: (row) => (
        <span title={row.notes} className="block max-w-[200px] truncate">
          {row.notes || '-'}
        </span>
      ),
    },
  ];

  // Execution Ledger Columns
  const orderColumns: DataTableColumn<Order>[] = [
    {
      key: 'timestamp',
      header: 'Time',
      tone: () => 'muted',
      render: (row) => (row.fill_timestamp || row.timestamp).slice(0, 19),
    },
    {
      key: 'event_type',
      header: 'Event',
      render: (row) => <StatusBadge label={row.event_type} />,
    },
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
      key: 'filled_price',
      header: 'Fill Price',
      align: 'right',
      render: (row) => formatCurrency(row.filled_price > 0 ? row.filled_price : row.price),
    },
    {
      key: 'order_value',
      header: 'Order Value',
      align: 'right',
      render: (row) => formatCurrency(row.order_value),
    },
    {
      key: 'commission',
      header: 'Commission',
      align: 'right',
      tone: () => 'muted',
      render: (row) => formatCurrency(row.commission),
    },
    {
      key: 'notes',
      header: 'Notes',
      tone: () => 'muted',
      render: (row) => (
        <span title={row.notes} className="block max-w-[240px] truncate">
          {row.notes || '-'}
        </span>
      ),
    },
  ];

  const renderRunningSummary = (list: Position[], labelPrefix = '') => {
    const cap = list.reduce((s, p) => s + p.capital_used, 0);
    const cur = list.reduce((s, p) => s + p.current_value, 0);
    const risk = list.reduce((s, p) => s + p.risk_at_sl, 0);
    const upnl = list.reduce((s, p) => s + p.unrealized_pnl, 0);
    return (
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
        <KPICard title={`${labelPrefix}Capital Used`} value={cap} isCurrency accent="accent" />
        <KPICard title="Current Value" value={cur} isCurrency accent="neutral" />
        <KPICard title="Max Risk at SL" value={risk} isCurrency accent="warning" />
        <KPICard
          title="Unrealized P&L"
          value={upnl}
          isCurrency
          showPlus
          accent={upnl >= 0 ? 'profit' : 'loss'}
        />
      </div>
    );
  };

  const renderDoneSummary = (list: Position[]) => {
    const wins = list.filter((p) => p.realized_pnl > 0).length;
    const losses = list.filter((p) => p.realized_pnl < 0).length;
    const capTraded = list.reduce((s, p) => s + p.capital_used, 0);
    const rpnl = list.reduce((s, p) => s + p.realized_pnl, 0);
    return (
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
        <KPICard title="Wins" value={wins} accent="profit" />
        <KPICard title="Losses" value={losses} accent="loss" />
        <KPICard title="Total Capital Traded" value={capTraded} isCurrency accent="accent" />
        <KPICard
          title="Realized P&L"
          value={rpnl}
          isCurrency
          showPlus
          accent={rpnl >= 0 ? 'profit' : 'loss'}
        />
      </div>
    );
  };

  return (
    <div className="space-y-6">
      <EnvComparisonBar />

      {/* Bot Control & Strategy Configuration Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Bot Control Panel */}
        <div className="xl:col-span-4 rounded-xl border border-border bg-bg-card p-5 shadow-lg flex flex-col justify-between gap-4">
          <div>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-accent/15 text-accent border border-accent/30">
                  <Bot className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-sm font-bold text-text-primary">Autopilot Controls</h2>
                  <p className="text-xs text-text-secondary">Background scanner & position manager</p>
                </div>
              </div>
              <StatusBadge
                label={isRunning ? 'LIVE AUTOPILOT' : 'STANDBY'}
                variant={isRunning ? 'profit' : 'loss'}
                pulse={isRunning}
                size="sm"
              />
            </div>

            {/* Action Buttons */}
            <div className="mt-5 grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => startBot.mutate()}
                disabled={isRunning || startBot.isPending}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-profit px-4 py-2.5 text-xs font-bold text-on-solid shadow-lg shadow-profit/20 hover:bg-profit-hover disabled:opacity-40 disabled:cursor-not-allowed transition-all cursor-pointer"
              >
                <Play className="h-3.5 w-3.5 fill-current" />
                {startBot.isPending ? 'Starting...' : 'Start Bot'}
              </button>

              <button
                type="button"
                onClick={() => stopBot.mutate()}
                disabled={!isRunning || stopBot.isPending}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-loss px-4 py-2.5 text-xs font-bold text-on-solid shadow-lg shadow-loss/20 hover:bg-loss-hover disabled:opacity-40 disabled:cursor-not-allowed transition-all cursor-pointer"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
                {stopBot.isPending ? 'Stopping...' : 'Stop Bot'}
              </button>
            </div>

            <button
              type="button"
              onClick={() => scanOnce.mutate()}
              disabled={scanOnce.isPending}
              className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl border border-accent/45 bg-accent/10 px-4 py-2.5 text-xs font-bold text-accent hover:bg-accent/20 disabled:opacity-50 transition-all cursor-pointer"
            >
              <RefreshCw className={cn('h-3.5 w-3.5', scanOnce.isPending && 'animate-spin')} />
              {scanOnce.isPending ? 'Running Scan Cycle...' : 'Scan Now (1 Cycle)'}
            </button>
          </div>

          {/* Runtime Metrics */}
          <div className="grid grid-cols-2 gap-2.5 border-t border-border pt-4 text-xs tabular-nums">
            <div className="rounded-lg border border-border bg-bg-secondary p-2.5">
              <span className="text-[11px] text-text-secondary">Scan Cycles</span>
              <p className="mt-0.5 text-sm font-bold text-text-primary">{botStatus?.cycles ?? 0}</p>
            </div>
            <div className="rounded-lg border border-border bg-bg-secondary p-2.5">
              <span className="text-[11px] text-text-secondary">Daily Trades</span>
              <p className="mt-0.5 text-sm font-bold text-text-primary">
                {botStatus?.daily_trades ?? 0} / {botStatus?.config?.max_daily_trades ?? draftConfig.max_daily_trades}
              </p>
            </div>
            <div className="col-span-2 rounded-lg border border-border bg-bg-secondary p-2.5 flex items-center justify-between">
              <span className="text-[11px] text-text-secondary">Last Scan</span>
              <span className="font-semibold text-accent">{botStatus?.last_scan ?? 'Never'}</span>
            </div>
            <div className="col-span-2 text-[11px] text-text-muted space-y-0.5 pt-1">
              <p>• Entry Windows: NSE/BSE 09:30–15:10 IST · MCX Commodities 09:00–23:00 IST</p>
              <p>• 09:00–09:15 &amp; 15:30–23:30 IST: Commodity-Only (Equity &amp; Index closed)</p>
              <p>• Auto Sq-Off: Equity 3:15 PM · NIFTY/BN/SENSEX 3:25 PM · MCX 11:25 PM</p>
            </div>
          </div>
        </div>

        {/* Strategy & Risk Configuration Panel */}
        <div className="xl:col-span-8 rounded-xl border border-border bg-bg-card p-5 shadow-lg">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <div className="flex items-center gap-2">
              <Settings2 className="h-4 w-4 text-accent" />
              <h2 className="text-sm font-bold text-text-primary">
                Strategy & Risk Configuration
              </h2>
              {configDirty && (
                <StatusBadge label="UNSAVED CHANGES" variant="warning" />
              )}
            </div>

            <div className="flex items-center gap-2">
              {configDirty && (
                <button
                  type="button"
                  onClick={() => clearDraftForEnv(activeEnv)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-bg-secondary px-3 py-2 text-xs font-semibold text-text-secondary hover:text-text-primary transition-colors cursor-pointer"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Reset
                </button>
              )}
              <button
                type="button"
                onClick={handleSaveConfig}
                disabled={updateConfig.isPending}
                className="inline-flex items-center gap-2 rounded-xl bg-accent px-4 py-2 text-xs font-bold text-on-solid hover:bg-accent-hover disabled:opacity-50 transition-all cursor-pointer"
              >
                <Save className="h-3.5 w-3.5" />
                {updateConfig.isPending ? 'Saving...' : 'Save Configuration'}
              </button>
            </div>
          </div>

          {/* Category Checkboxes */}
          <div className="mb-4">
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-text-secondary mb-2">
              Active Trading Universe
            </label>
            <div className="flex flex-wrap gap-2">
              {ALL_CATEGORIES.map((cat) => {
                const checked = draftConfig.active_categories.includes(cat.key);
                return (
                  <button
                    key={cat.key}
                    type="button"
                    onClick={() => toggleCategory(cat.key)}
                    className={cn(
                      'flex items-center justify-between gap-2.5 rounded-lg border px-3.5 py-2 text-left text-xs font-medium transition-all cursor-pointer',
                      checked
                        ? 'border-profit/60 bg-profit/12 text-text-primary'
                        : 'border-border bg-bg-secondary text-text-secondary hover:border-accent/40'
                    )}
                  >
                    <span className="whitespace-nowrap">{cat.label}</span>
                    <span
                      className={cn(
                        'flex h-4 w-4 shrink-0 items-center justify-center rounded border',
                        checked
                          ? 'border-profit bg-profit text-on-solid'
                          : 'border-border bg-bg-primary'
                      )}
                    >
                      {checked && <Check className="h-3 w-3 stroke-[3]" />}
                    </span>
                  </button>
                );
              })}
            </div>
            {draftConfig.active_categories.length === 0 && (
              <p className="mt-1.5 text-xs text-warning">
                Warning: No category selected — AutoTrader will not open new trades until at least 1 category is enabled.
              </p>
            )}
          </div>

          {/* Numeric & Select Parameters */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 mb-4">
            <div>
              <label className="block text-[11px] text-text-secondary mb-1">Min Grade</label>
              <select
                value={draftConfig.min_grade}
                onChange={(e) => updateDraft('min_grade', e.target.value)}
                className="h-9 w-full rounded-lg border border-border bg-bg-secondary px-2.5 text-xs text-text-primary focus:border-accent focus:outline-none"
              >
                <option value="A+">A+</option>
                <option value="A">A</option>
                <option value="B">B</option>
              </select>
            </div>

            <div>
              <label className="block text-[11px] text-text-secondary mb-1">Timeframe</label>
              <select
                value={draftConfig.timeframe}
                onChange={(e) => updateDraft('timeframe', e.target.value)}
                className="h-9 w-full rounded-lg border border-border bg-bg-secondary px-2.5 text-xs text-text-primary focus:border-accent focus:outline-none"
              >
                <option value="5m">5m</option>
                <option value="15m">15m</option>
                <option value="1d">1d</option>
              </select>
            </div>

            <div>
              <label className="block text-[11px] text-text-secondary mb-1">Interval (sec)</label>
              <input
                type="number"
                min={10}
                max={3600}
                step={10}
                value={draftConfig.interval_seconds}
                onChange={(e) =>
                  updateDraft('interval_seconds', Math.max(10, Number(e.target.value) || 120))
                }
                className="h-9 w-full rounded-lg border border-border bg-bg-secondary px-2.5 text-xs text-text-primary focus:border-accent focus:outline-none tabular-nums"
              />
            </div>

            <div>
              <label className="block text-[11px] text-text-secondary mb-1">Max Open Positions</label>
              <input
                type="number"
                min={1}
                max={50}
                value={draftConfig.max_open_positions}
                onChange={(e) =>
                  updateDraft('max_open_positions', Math.max(1, Number(e.target.value) || 5))
                }
                className="h-9 w-full rounded-lg border border-border bg-bg-secondary px-2.5 text-xs text-text-primary focus:border-accent focus:outline-none tabular-nums"
              />
            </div>

            <div>
              <label className="block text-[11px] text-text-secondary mb-1">Max Daily Trades</label>
              <input
                type="number"
                min={1}
                max={100}
                value={draftConfig.max_daily_trades}
                onChange={(e) =>
                  updateDraft('max_daily_trades', Math.max(1, Number(e.target.value) || 8))
                }
                className="h-9 w-full rounded-lg border border-border bg-bg-secondary px-2.5 text-xs text-text-primary focus:border-accent focus:outline-none tabular-nums"
              />
            </div>

            <div>
              <label className="block text-[11px] text-text-secondary mb-1">Lots per F&O</label>
              <input
                type="number"
                min={1}
                max={50}
                value={draftConfig.lots_per_fno_trade}
                onChange={(e) =>
                  updateDraft('lots_per_fno_trade', Math.max(1, Number(e.target.value) || 1))
                }
                className="h-9 w-full rounded-lg border border-border bg-bg-secondary px-2.5 text-xs text-text-primary focus:border-accent focus:outline-none tabular-nums"
              />
            </div>

            <div>
              <label className="block text-[11px] text-text-secondary mb-1">MIS Leverage</label>
              <select
                value={draftConfig.mis_leverage}
                onChange={(e) => updateDraft('mis_leverage', Number(e.target.value))}
                className="h-9 w-full rounded-lg border border-border bg-bg-secondary px-2.5 text-xs text-text-primary focus:border-accent focus:outline-none"
              >
                <option value={1}>1x (CNC)</option>
                <option value={2}>2x</option>
                <option value={3}>3x</option>
                <option value={5}>5x (MIS)</option>
              </select>
            </div>

            <div>
              <label className="block text-[11px] text-text-secondary mb-1">F&O Exit Profile</label>
              <select
                value={draftConfig.fno_exit_profile}
                onChange={(e) => updateDraft('fno_exit_profile', e.target.value)}
                className="h-9 w-full rounded-lg border border-border bg-bg-secondary px-2.5 text-xs text-text-primary focus:border-accent focus:outline-none"
              >
                <option value="BOTH">BOTH (Auto)</option>
                <option value="INTRADAY">INTRADAY</option>
                <option value="SWING">SWING</option>
              </select>
            </div>

            <div>
              <label className="block text-[11px] text-text-secondary mb-1">Max Capital / Trade (%)</label>
              <input
                type="number"
                min={10}
                max={100}
                step={5}
                value={draftConfig.max_trade_capital_pct ?? 50}
                onChange={(e) =>
                  updateDraft('max_trade_capital_pct', Math.min(100, Math.max(10, Number(e.target.value) || 50)))
                }
                className="h-9 w-full rounded-lg border border-border bg-bg-secondary px-2.5 text-xs text-text-primary focus:border-accent focus:outline-none tabular-nums"
              />
            </div>
          </div>

          {/* Toggle Switches */}
          <div className="flex flex-wrap gap-2.5">
            {(
              [
                { key: 'demo_24_7', label: 'Demo 24/7' },
                { key: 'mis_intraday_mode', label: 'MIS 3:15 Sq-Off' },
                { key: 'fno_intraday_square_off', label: 'F&O 3:25 / MCX 11:25 Sq-Off' },
                { key: 'enable_reversal_guardian', label: 'Reversal Guardian' },
                { key: 'enable_index_breadth', label: 'Index Breadth' },
                { key: 'fno_max_one_per_underlying', label: '1 F&O / Asset' },
              ] as const
            ).map((toggle) => {
              const on = Boolean(draftConfig[toggle.key]);
              return (
                <button
                  key={toggle.key}
                  type="button"
                  onClick={() => updateDraft(toggle.key, !on)}
                  className={cn(
                    'flex items-center justify-between gap-2.5 rounded-lg border px-3.5 py-2 text-xs font-medium transition-all cursor-pointer',
                    on
                      ? 'border-accent/50 bg-accent/10 text-text-primary'
                      : 'border-border bg-bg-secondary text-text-secondary'
                  )}
                >
                  <span className="whitespace-nowrap">{toggle.label}</span>
                  <span
                    className={cn(
                      'ml-2 h-4 w-7 rounded-full p-0.5 transition-colors flex items-center shrink-0',
                      on ? 'bg-profit justify-end' : 'bg-border justify-start'
                    )}
                  >
                    <span className="h-3 w-3 rounded-full bg-bg-primary" />
                  </span>
                </button>
              );
            })}
          </div>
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
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        onClearFilters={clearAllFilters}
      />

      {/* Tab-Based Positions & Analytics Section */}
      <div className="rounded-xl border border-border bg-bg-card p-4 shadow-lg">
        <div className="flex flex-wrap items-center gap-2 border-b border-border pb-3 mb-4">
          {(
            [
              { id: 'running_eq', label: `Running Equity (${openEq.length})` },
              { id: 'running_fno', label: `Running F&O (${openFno.length})` },
              { id: 'done_eq', label: `Done Equity (${doneEq.length})` },
              { id: 'done_fno', label: `Done F&O (${doneFno.length})` },
              { id: 'ledger', label: `Execution Ledger (${filteredOrders.length})` },
              { id: 'analytics', label: 'Capital & Analytics' },
            ] as Array<{ id: PositionTab; label: string }>
          ).map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={cn(
                  'rounded-lg px-3.5 py-2 text-xs font-bold transition-all cursor-pointer',
                  active
                    ? 'bg-accent/15 text-accent border border-accent/45'
                    : 'bg-bg-secondary text-text-secondary border border-border hover:text-text-primary'
                )}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        {activeTab === 'running_eq' && (
          <div>
            {renderRunningSummary(openEq)}
            <DataTable
              data={openEq}
              columns={runningColumns}
              rowKey={(r) => r.id}
              emptyTitle="No running Equity / MIS positions"
              emptyDescription="Running NSE Equity trades matching your active filters will appear here."
            />
          </div>
        )}

        {activeTab === 'running_fno' && (
          <div>
            {renderRunningSummary(openFno, 'F&O ')}
            <DataTable
              data={openFno}
              columns={runningColumns}
              rowKey={(r) => r.id}
              emptyTitle="No running F&O / Commodity positions"
              emptyDescription="Running NIFTY, BANKNIFTY, SENSEX, and MCX Commodity contracts will appear here."
            />
          </div>
        )}

        {activeTab === 'done_eq' && (
          <div>
            {renderDoneSummary(doneEq)}
            <DataTable
              data={doneEq}
              columns={doneColumns}
              rowKey={(r) => r.id}
              loading={closedLoading}
              emptyTitle="No completed Equity trades"
              emptyDescription="Closed Equity / MIS trades matching your active filters will appear here."
            />
          </div>
        )}

        {activeTab === 'done_fno' && (
          <div>
            {renderDoneSummary(doneFno)}
            <DataTable
              data={doneFno}
              columns={doneColumns}
              rowKey={(r) => r.id}
              loading={closedLoading}
              emptyTitle="No completed F&O / Commodity trades"
              emptyDescription="Closed F&O and Commodity trades matching your active filters will appear here."
            />
          </div>
        )}

        {activeTab === 'ledger' && (
          <DataTable
            data={filteredOrders}
            columns={orderColumns}
            rowKey={(r) => r.id}
            emptyTitle="No execution ledger entries"
            emptyDescription="Order fills, target profit bookings, and stop-loss exits will stream here."
          />
        )}

        {activeTab === 'analytics' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Capital Allocation Donut */}
            <div className="rounded-xl border border-border bg-bg-secondary p-4">
              <h3 className="text-xs font-bold uppercase tracking-wider text-text-secondary mb-3">
                Capital Allocation
              </h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={allocationChartData}
                      cx="50%"
                      cy="50%"
                      innerRadius={60}
                      outerRadius={92}
                      paddingAngle={3}
                      dataKey="value"
                      stroke="none"
                      isAnimationActive={false}
                    >
                      {allocationChartData.map((entry, idx) => (
                        <Cell
                          key={entry.name}
                          fill={allocColors[idx % allocColors.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{
                        backgroundColor: chartTheme.bgCard,
                        border: `1px solid ${chartTheme.border}`,
                        borderRadius: '10px',
                        fontSize: '12px',
                        color: chartTheme.textPrimary,
                      }}
                      formatter={(value) => [
                        typeof value === 'number' ? formatCurrency(value) : String(value ?? ''),
                        'Capital',
                      ]}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="flex flex-wrap justify-center gap-4 text-xs mt-2">
                {allocationChartData.map((item, idx) => (
                  <div key={item.name} className="flex items-center gap-1.5">
                    <span
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: allocColors[idx % allocColors.length] }}
                    />
                    <span className="text-text-secondary">{item.name}:</span>
                    <span className="font-bold text-text-primary tabular-nums">
                      {formatCompactCurrency(item.value)}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Daily Realized P&L Bar Chart */}
            <div className="rounded-xl border border-border bg-bg-secondary p-4">
              <h3 className="text-xs font-bold uppercase tracking-wider text-text-secondary mb-3">
                Daily Realized P&L ({period})
              </h3>
              {dailyPnlData.length === 0 ? (
                <div className="flex h-64 items-center justify-center text-xs text-text-muted">
                  No closed trades in selected filter to chart daily P&L.
                </div>
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={dailyPnlData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke={chartTheme.border} opacity={0.4} />
                      <XAxis dataKey="date" stroke={chartTheme.textMuted} fontSize={11} />
                      <YAxis
                        stroke={chartTheme.textMuted}
                        fontSize={11}
                        tickFormatter={(v) => formatCompactCurrency(Number(v))}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: chartTheme.bgCard,
                          border: `1px solid ${chartTheme.border}`,
                          borderRadius: '10px',
                          fontSize: '12px',
                          color: chartTheme.textPrimary,
                        }}
                        formatter={(value) => [
                          typeof value === 'number'
                            ? formatCurrency(value, true)
                            : String(value ?? ''),
                          'Realized P&L',
                        ]}
                      />
                      <Bar dataKey="pnl" radius={[4, 4, 0, 0]} isAnimationActive={false}>
                        {dailyPnlData.map((d) => (
                          <Cell
                            key={d.date}
                            fill={d.pnl >= 0 ? chartTheme.profit : chartTheme.loss}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Live Engine Console */}
      <div className="rounded-xl border border-border bg-bg-card p-4 shadow-lg">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div className="flex items-center gap-2">
            <Terminal className="h-4 w-4 text-profit" />
            <h2 className="text-sm font-bold text-text-primary">Live Engine Console</h2>
            <span className="text-xs text-text-muted">({filteredLogs.length} entries)</span>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={logLevel}
              onChange={(e) => setLogLevel(e.target.value as typeof logLevel)}
              className="h-8 rounded-lg border border-border bg-bg-secondary px-2.5 text-xs text-text-primary focus:border-accent focus:outline-none"
            >
              <option value="ALL">ALL LEVELS</option>
              <option value="INFO">INFO</option>
              <option value="WARN">WARN</option>
              <option value="ERROR">ERROR</option>
              <option value="TRADE">TRADE</option>
              <option value="SCAN">SCAN</option>
            </select>

            <button
              type="button"
              onClick={() => clearLogs.mutate()}
              disabled={clearLogs.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-bg-secondary px-3 py-1.5 text-xs font-medium text-text-secondary hover:border-loss/40 hover:text-loss transition-colors cursor-pointer"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear Logs
            </button>
          </div>
        </div>

        <div className="h-72 overflow-y-auto rounded-xl border border-border bg-bg-primary p-3 font-mono-tabular text-xs space-y-1.5">
          {filteredLogs.length === 0 ? (
            <div className="flex h-full items-center justify-center text-text-muted">
              No engine logs match the selected level or filters.
            </div>
          ) : (
            filteredLogs.map((entry, idx) => {
              const lvl = entry.level.toUpperCase();
              const lvlClass =
                lvl === 'TRADE'
                  ? 'text-profit bg-profit/15'
                  : lvl === 'SCAN'
                    ? 'text-accent bg-accent/15'
                    : lvl === 'WARN'
                      ? 'text-warning bg-warning/15'
                      : lvl === 'ERROR'
                        ? 'text-loss bg-loss/15'
                        : 'text-text-secondary bg-bg-hover';
              const shortTime =
                entry.time.length >= 19 ? entry.time.slice(11, 19) : entry.time;

              return (
                <div
                  key={`${entry.time}-${idx}`}
                  className="flex items-start gap-2.5 rounded px-2 py-1 hover:bg-bg-card/70 transition-colors"
                >
                  <span className="text-text-muted shrink-0">[{shortTime}]</span>
                  <span
                    className={cn(
                      'rounded px-1.5 py-0.5 text-[10px] font-bold tracking-wider shrink-0',
                      lvlClass
                    )}
                  >
                    {lvl}
                  </span>
                  <span className="text-text-primary break-words leading-relaxed">
                    {entry.message}
                  </span>
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
