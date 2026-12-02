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
import { FilterBar } from '../components/common/FilterBar';
import { QtyCell } from '../components/common/QtyCell';
import { StatusBadge } from '../components/common/StatusBadge';
import type {
  AutoTraderConfig,
  BotLogEntry,
  Order,
  Position,
  SegmentFilter,
  TimePeriodFilter,
  TradeEventFilter,
  TradingCategory,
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

const ALLOC_COLORS = ['#334155', '#00d4aa', '#ffd93d'];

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
};

export function AutoTrader() {
  const wsPortfolio = useStore((s) => s.portfolio);
  const wsOpenPositions = useStore((s) => s.openPositions);
  const wsBotStatus = useStore((s) => s.botStatus);
  const wsLogs = useStore((s) => s.logs);
  const wsConnected = useStore((s) => s.wsConnected);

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

  const portfolio = wsPortfolio ?? restPortfolio ?? null;
  const openPositions = useMemo(
    () => (wsOpenPositions.length > 0 || wsConnected ? wsOpenPositions : (restOpenPositions ?? [])),
    [restOpenPositions, wsConnected, wsOpenPositions]
  );
  const botStatus = wsBotStatus ?? restBotStatus ?? null;
  const logs: BotLogEntry[] = wsLogs.length > 0 ? wsLogs : restLogs;
  const isRunning = Boolean(botStatus?.running);

  // Merge user edits cleanly over live server config without effect setState
  const [draftOverrides, setDraftOverrides] = useState<Partial<AutoTraderConfig>>({});
  const configDirty = Object.keys(draftOverrides).length > 0;
  const serverConfig = botStatus?.config ?? DEFAULT_CONFIG;
  const draftConfig = useMemo<AutoTraderConfig>(
    () => ({ ...serverConfig, ...draftOverrides }),
    [draftOverrides, serverConfig]
  );

  const updateDraft = <K extends keyof AutoTraderConfig>(key: K, value: AutoTraderConfig[K]) => {
    setDraftOverrides((prev) => ({ ...prev, [key]: value }));
  };

  const toggleCategory = (cat: TradingCategory) => {
    const exists = draftConfig.active_categories.includes(cat);
    const nextCats = exists
      ? draftConfig.active_categories.filter((c) => c !== cat)
      : [...draftConfig.active_categories, cat];
    setDraftOverrides((prev) => ({
      ...prev,
      active_categories: nextCats,
      mode:
        nextCats.length === ALL_CATEGORIES.length
          ? 'ALL'
          : nextCats.length === 0
            ? 'NONE'
            : nextCats.join(', '),
    }));
  };

  const handleSaveConfig = () => {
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
        onSuccess: () => setDraftOverrides({}),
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
      render: (_row, idx) => <span className="text-[#64748b]">{idx + 1}</span>,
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
          <span className="font-bold text-[#f8fafc]">{row.symbol}</span>
          {row.expiry && <span className="text-[10px] text-[#94a3b8]">Exp: {row.expiry}</span>}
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
      render: (_row, idx) => <span className="text-[#64748b]">{idx + 1}</span>,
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
          <span className="font-bold text-[#f8fafc]">{row.symbol}</span>
          {row.expiry && <span className="text-[10px] text-[#94a3b8]">Exp: {row.expiry}</span>}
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
      render: (row) => <span className="font-bold text-[#f8fafc]">{row.symbol}</span>,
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
      {/* Bot Control & Strategy Configuration Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Bot Control Panel */}
        <div className="xl:col-span-4 rounded-xl border border-[#2d3748] bg-[#1a1f2e] p-5 shadow-lg flex flex-col justify-between gap-4">
          <div>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#4ecdc4]/15 text-[#4ecdc4] border border-[#4ecdc4]/30">
                  <Bot className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-sm font-bold text-[#f8fafc]">Autopilot Controls</h2>
                  <p className="text-xs text-[#94a3b8]">Background scanner & position manager</p>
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
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#00d4aa] px-4 py-2.5 text-xs font-bold text-[#0a0e17] shadow-lg shadow-[#00d4aa]/20 hover:bg-[#00e6b8] disabled:opacity-40 disabled:cursor-not-allowed transition-all cursor-pointer"
              >
                <Play className="h-3.5 w-3.5 fill-current" />
                {startBot.isPending ? 'Starting...' : 'Start Bot'}
              </button>

              <button
                type="button"
                onClick={() => stopBot.mutate()}
                disabled={!isRunning || stopBot.isPending}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#ff6b6b] px-4 py-2.5 text-xs font-bold text-[#0a0e17] shadow-lg shadow-[#ff6b6b]/20 hover:bg-[#ff5252] disabled:opacity-40 disabled:cursor-not-allowed transition-all cursor-pointer"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
                {stopBot.isPending ? 'Stopping...' : 'Stop Bot'}
              </button>
            </div>

            <button
              type="button"
              onClick={() => scanOnce.mutate()}
              disabled={scanOnce.isPending}
              className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl border border-[#4ecdc4]/45 bg-[#4ecdc4]/10 px-4 py-2.5 text-xs font-bold text-[#4ecdc4] hover:bg-[#4ecdc4]/20 disabled:opacity-50 transition-all cursor-pointer"
            >
              <RefreshCw className={cn('h-3.5 w-3.5', scanOnce.isPending && 'animate-spin')} />
              {scanOnce.isPending ? 'Running Scan Cycle...' : 'Scan Now (1 Cycle)'}
            </button>
          </div>

          {/* Runtime Metrics */}
          <div className="grid grid-cols-2 gap-2.5 border-t border-[#2d3748] pt-4 text-xs tabular-nums">
            <div className="rounded-lg border border-[#2d3748] bg-[#111827] p-2.5">
              <span className="text-[11px] text-[#94a3b8]">Scan Cycles</span>
              <p className="mt-0.5 text-sm font-bold text-[#f8fafc]">{botStatus?.cycles ?? 0}</p>
            </div>
            <div className="rounded-lg border border-[#2d3748] bg-[#111827] p-2.5">
              <span className="text-[11px] text-[#94a3b8]">Daily Trades</span>
              <p className="mt-0.5 text-sm font-bold text-[#f8fafc]">
                {botStatus?.daily_trades ?? 0} / {botStatus?.config?.max_daily_trades ?? draftConfig.max_daily_trades}
              </p>
            </div>
            <div className="col-span-2 rounded-lg border border-[#2d3748] bg-[#111827] p-2.5 flex items-center justify-between">
              <span className="text-[11px] text-[#94a3b8]">Last Scan</span>
              <span className="font-semibold text-[#4ecdc4]">{botStatus?.last_scan ?? 'Never'}</span>
            </div>
            <div className="col-span-2 text-[11px] text-[#64748b] space-y-0.5 pt-1">
              <p>• 09:15–15:30 IST: NSE/BSE Equity + Index F&amp;O + MCX Commodities</p>
              <p>• 09:00–09:15 &amp; 15:30–23:30 IST: Commodity-Only (Equity &amp; Index closed)</p>
              <p>• Auto Sq-Off: Equity 3:15 PM · NIFTY/BN/SENSEX 3:25 PM · MCX 11:25 PM</p>
            </div>
          </div>
        </div>

        {/* Strategy & Risk Configuration Panel */}
        <div className="xl:col-span-8 rounded-xl border border-[#2d3748] bg-[#1a1f2e] p-5 shadow-lg">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <div className="flex items-center gap-2">
              <Settings2 className="h-4 w-4 text-[#4ecdc4]" />
              <h2 className="text-sm font-bold text-[#f8fafc]">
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
                  onClick={() => setDraftOverrides({})}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#2d3748] bg-[#111827] px-3 py-2 text-xs font-semibold text-[#94a3b8] hover:text-[#f8fafc] transition-colors cursor-pointer"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Reset
                </button>
              )}
              <button
                type="button"
                onClick={handleSaveConfig}
                disabled={updateConfig.isPending}
                className="inline-flex items-center gap-2 rounded-xl bg-[#4ecdc4] px-4 py-2 text-xs font-bold text-[#0a0e17] hover:bg-[#5ee0d7] disabled:opacity-50 transition-all cursor-pointer"
              >
                <Save className="h-3.5 w-3.5" />
                {updateConfig.isPending ? 'Saving...' : 'Save Configuration'}
              </button>
            </div>
          </div>

          {/* Category Checkboxes */}
          <div className="mb-4">
            <label className="block text-[11px] font-semibold uppercase tracking-wider text-[#94a3b8] mb-2">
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
                        ? 'border-[#00d4aa]/60 bg-[#00d4aa]/12 text-[#f8fafc]'
                        : 'border-[#2d3748] bg-[#111827] text-[#94a3b8] hover:border-[#4ecdc4]/40'
                    )}
                  >
                    <span className="whitespace-nowrap">{cat.label}</span>
                    <span
                      className={cn(
                        'flex h-4 w-4 shrink-0 items-center justify-center rounded border',
                        checked
                          ? 'border-[#00d4aa] bg-[#00d4aa] text-[#0a0e17]'
                          : 'border-[#2d3748] bg-[#0a0e17]'
                      )}
                    >
                      {checked && <Check className="h-3 w-3 stroke-[3]" />}
                    </span>
                  </button>
                );
              })}
            </div>
            {draftConfig.active_categories.length === 0 && (
              <p className="mt-1.5 text-xs text-[#ffd93d]">
                Warning: No category selected — AutoTrader will not open new trades until at least 1 category is enabled.
              </p>
            )}
          </div>

          {/* Numeric & Select Parameters */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 mb-4">
            <div>
              <label className="block text-[11px] text-[#94a3b8] mb-1">Min Grade</label>
              <select
                value={draftConfig.min_grade}
                onChange={(e) => updateDraft('min_grade', e.target.value)}
                className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-2.5 text-xs text-[#f8fafc] focus:border-[#4ecdc4] focus:outline-none"
              >
                <option value="A+">A+</option>
                <option value="A">A</option>
                <option value="B">B</option>
              </select>
            </div>

            <div>
              <label className="block text-[11px] text-[#94a3b8] mb-1">Timeframe</label>
              <select
                value={draftConfig.timeframe}
                onChange={(e) => updateDraft('timeframe', e.target.value)}
                className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-2.5 text-xs text-[#f8fafc] focus:border-[#4ecdc4] focus:outline-none"
              >
                <option value="5m">5m</option>
                <option value="15m">15m</option>
                <option value="1d">1d</option>
              </select>
            </div>

            <div>
              <label className="block text-[11px] text-[#94a3b8] mb-1">Interval (sec)</label>
              <input
                type="number"
                min={10}
                max={3600}
                step={10}
                value={draftConfig.interval_seconds}
                onChange={(e) =>
                  updateDraft('interval_seconds', Math.max(10, Number(e.target.value) || 120))
                }
                className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-2.5 text-xs text-[#f8fafc] focus:border-[#4ecdc4] focus:outline-none tabular-nums"
              />
            </div>

            <div>
              <label className="block text-[11px] text-[#94a3b8] mb-1">Max Open Positions</label>
              <input
                type="number"
                min={1}
                max={50}
                value={draftConfig.max_open_positions}
                onChange={(e) =>
                  updateDraft('max_open_positions', Math.max(1, Number(e.target.value) || 5))
                }
                className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-2.5 text-xs text-[#f8fafc] focus:border-[#4ecdc4] focus:outline-none tabular-nums"
              />
            </div>

            <div>
              <label className="block text-[11px] text-[#94a3b8] mb-1">Max Daily Trades</label>
              <input
                type="number"
                min={1}
                max={100}
                value={draftConfig.max_daily_trades}
                onChange={(e) =>
                  updateDraft('max_daily_trades', Math.max(1, Number(e.target.value) || 8))
                }
                className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-2.5 text-xs text-[#f8fafc] focus:border-[#4ecdc4] focus:outline-none tabular-nums"
              />
            </div>

            <div>
              <label className="block text-[11px] text-[#94a3b8] mb-1">Lots per F&O</label>
              <input
                type="number"
                min={1}
                max={50}
                value={draftConfig.lots_per_fno_trade}
                onChange={(e) =>
                  updateDraft('lots_per_fno_trade', Math.max(1, Number(e.target.value) || 1))
                }
                className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-2.5 text-xs text-[#f8fafc] focus:border-[#4ecdc4] focus:outline-none tabular-nums"
              />
            </div>

            <div>
              <label className="block text-[11px] text-[#94a3b8] mb-1">MIS Leverage</label>
              <select
                value={draftConfig.mis_leverage}
                onChange={(e) => updateDraft('mis_leverage', Number(e.target.value))}
                className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-2.5 text-xs text-[#f8fafc] focus:border-[#4ecdc4] focus:outline-none"
              >
                <option value={1}>1x (CNC)</option>
                <option value={2}>2x</option>
                <option value={3}>3x</option>
                <option value={5}>5x (MIS)</option>
              </select>
            </div>

            <div>
              <label className="block text-[11px] text-[#94a3b8] mb-1">F&O Exit Profile</label>
              <select
                value={draftConfig.fno_exit_profile}
                onChange={(e) => updateDraft('fno_exit_profile', e.target.value)}
                className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-2.5 text-xs text-[#f8fafc] focus:border-[#4ecdc4] focus:outline-none"
              >
                <option value="BOTH">BOTH (Auto)</option>
                <option value="INTRADAY">INTRADAY</option>
                <option value="SWING">SWING</option>
              </select>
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
                      ? 'border-[#4ecdc4]/50 bg-[#4ecdc4]/10 text-[#f8fafc]'
                      : 'border-[#2d3748] bg-[#111827] text-[#94a3b8]'
                  )}
                >
                  <span className="whitespace-nowrap">{toggle.label}</span>
                  <span
                    className={cn(
                      'ml-2 h-4 w-7 rounded-full p-0.5 transition-colors flex items-center shrink-0',
                      on ? 'bg-[#00d4aa] justify-end' : 'bg-[#2d3748] justify-start'
                    )}
                  >
                    <span className="h-3 w-3 rounded-full bg-[#0a0e17]" />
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
      <div className="rounded-xl border border-[#2d3748] bg-[#1a1f2e] p-4 shadow-lg">
        <div className="flex flex-wrap items-center gap-2 border-b border-[#2d3748] pb-3 mb-4">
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
                    ? 'bg-[#4ecdc4]/15 text-[#4ecdc4] border border-[#4ecdc4]/45'
                    : 'bg-[#111827] text-[#94a3b8] border border-[#2d3748] hover:text-[#f8fafc]'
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
            <div className="rounded-xl border border-[#2d3748] bg-[#111827] p-4">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#94a3b8] mb-3">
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
                    >
                      {allocationChartData.map((entry, idx) => (
                        <Cell
                          key={entry.name}
                          fill={ALLOC_COLORS[idx % ALLOC_COLORS.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#1a1f2e',
                        border: '1px solid #2d3748',
                        borderRadius: '10px',
                        fontSize: '12px',
                        color: '#f8fafc',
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
                      style={{ backgroundColor: ALLOC_COLORS[idx % ALLOC_COLORS.length] }}
                    />
                    <span className="text-[#94a3b8]">{item.name}:</span>
                    <span className="font-bold text-[#f8fafc] tabular-nums">
                      {formatCompactCurrency(item.value)}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Daily Realized P&L Bar Chart */}
            <div className="rounded-xl border border-[#2d3748] bg-[#111827] p-4">
              <h3 className="text-xs font-bold uppercase tracking-wider text-[#94a3b8] mb-3">
                Daily Realized P&L ({period})
              </h3>
              {dailyPnlData.length === 0 ? (
                <div className="flex h-64 items-center justify-center text-xs text-[#64748b]">
                  No closed trades in selected filter to chart daily P&L.
                </div>
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={dailyPnlData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#2d3748" opacity={0.4} />
                      <XAxis dataKey="date" stroke="#64748b" fontSize={11} />
                      <YAxis
                        stroke="#64748b"
                        fontSize={11}
                        tickFormatter={(v) => formatCompactCurrency(Number(v))}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#1a1f2e',
                          border: '1px solid #2d3748',
                          borderRadius: '10px',
                          fontSize: '12px',
                          color: '#f8fafc',
                        }}
                        formatter={(value) => [
                          typeof value === 'number'
                            ? formatCurrency(value, true)
                            : String(value ?? ''),
                          'Realized P&L',
                        ]}
                      />
                      <Bar dataKey="pnl" radius={[4, 4, 0, 0]}>
                        {dailyPnlData.map((d) => (
                          <Cell
                            key={d.date}
                            fill={d.pnl >= 0 ? '#00d4aa' : '#ff6b6b'}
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
      <div className="rounded-xl border border-[#2d3748] bg-[#1a1f2e] p-4 shadow-lg">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div className="flex items-center gap-2">
            <Terminal className="h-4 w-4 text-[#00d4aa]" />
            <h2 className="text-sm font-bold text-[#f8fafc]">Live Engine Console</h2>
            <span className="text-xs text-[#64748b]">({filteredLogs.length} entries)</span>
          </div>

          <div className="flex items-center gap-2">
            <select
              value={logLevel}
              onChange={(e) => setLogLevel(e.target.value as typeof logLevel)}
              className="h-8 rounded-lg border border-[#2d3748] bg-[#111827] px-2.5 text-xs text-[#f8fafc] focus:border-[#4ecdc4] focus:outline-none"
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
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#2d3748] bg-[#111827] px-3 py-1.5 text-xs font-medium text-[#94a3b8] hover:border-[#ff6b6b]/40 hover:text-[#ff6b6b] transition-colors cursor-pointer"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear Logs
            </button>
          </div>
        </div>

        <div className="h-72 overflow-y-auto rounded-xl border border-[#2d3748] bg-[#0a0e17] p-3 font-mono-tabular text-xs space-y-1.5">
          {filteredLogs.length === 0 ? (
            <div className="flex h-full items-center justify-center text-[#64748b]">
              No engine logs match the selected level or filters.
            </div>
          ) : (
            filteredLogs.map((entry, idx) => {
              const lvl = entry.level.toUpperCase();
              const lvlClass =
                lvl === 'TRADE'
                  ? 'text-[#00d4aa] bg-[#00d4aa]/15'
                  : lvl === 'SCAN'
                    ? 'text-[#4ecdc4] bg-[#4ecdc4]/15'
                    : lvl === 'WARN'
                      ? 'text-[#ffd93d] bg-[#ffd93d]/15'
                      : lvl === 'ERROR'
                        ? 'text-[#ff6b6b] bg-[#ff6b6b]/15'
                        : 'text-[#94a3b8] bg-[#242b3d]';
              const shortTime =
                entry.time.length >= 19 ? entry.time.slice(11, 19) : entry.time;

              return (
                <div
                  key={`${entry.time}-${idx}`}
                  className="flex items-start gap-2.5 rounded px-2 py-1 hover:bg-[#1a1f2e]/70 transition-colors"
                >
                  <span className="text-[#64748b] shrink-0">[{shortTime}]</span>
                  <span
                    className={cn(
                      'rounded px-1.5 py-0.5 text-[10px] font-bold tracking-wider shrink-0',
                      lvlClass
                    )}
                  >
                    {lvl}
                  </span>
                  <span className="text-[#f8fafc] break-words leading-relaxed">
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
