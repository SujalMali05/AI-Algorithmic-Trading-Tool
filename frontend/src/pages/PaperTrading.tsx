import { useMemo, useState, type FormEvent } from 'react';
import {
  ArrowDownCircle,
  ArrowUpCircle,
  Info,
  RefreshCw,
  Search,
  Trash2,
  Wallet,
  XCircle,
} from 'lucide-react';
import {
  fetchStockQuoteDirect,
  useClosePosition,
  useOpenPositions,
  useOrders,
  usePlaceManualOrder,
  usePortfolio,
} from '../hooks/useApi';
import { useStore } from '../store/useStore';
import { cn, formatCurrency } from '../lib/utils';
import { KPICard } from '../components/common/KPICard';
import { DataTable, type DataTableColumn } from '../components/common/DataTable';
import { QtyCell, resolveLotSize } from '../components/common/QtyCell';
import { StatusBadge } from '../components/common/StatusBadge';
import type { Order, Position } from '../types/trading';

const QUICK_SYMBOLS = [
  'RELIANCE.NS',
  'TCS.NS',
  'HDFCBANK.NS',
  'INFY.NS',
  'ICICIBANK.NS',
  'SBIN.NS',
  'TATAMOTORS.NS',
  'ITC.NS',
];

export function PaperTrading() {
  const wsPortfolio = useStore((s) => s.portfolio);
  const wsOpenPositions = useStore((s) => s.openPositions);
  const wsConnected = useStore((s) => s.wsConnected);
  const simPositions = useStore((s) => s.simPositions);
  const simOrders = useStore((s) => s.simOrders);
  const simCashDelta = useStore((s) => s.simCashDelta);
  const closeSimulatedPosition = useStore((s) => s.closeSimulatedPosition);
  const clearSimulatedData = useStore((s) => s.clearSimulatedData);
  const addToast = useStore((s) => s.addToast);

  const placeManualOrder = usePlaceManualOrder();
  const closePosition = useClosePosition();

  const { data: restPortfolio, isLoading: portfolioLoading } = usePortfolio();
  const { data: restOpenPositions, isLoading: openLoading } = useOpenPositions();
  const { data: restOrders = [], isLoading: ordersLoading } = useOrders(100);

  const portfolio = wsPortfolio ?? restPortfolio ?? null;
  const backendPositions = useMemo(
    () => (wsOpenPositions.length > 0 || wsConnected ? wsOpenPositions : (restOpenPositions ?? [])),
    [restOpenPositions, wsConnected, wsOpenPositions]
  );

  const liveSimPositions = simPositions;

  // Form state
  const [symbol, setSymbol] = useState('RELIANCE.NS');
  const [side, setSide] = useState<'LONG' | 'SHORT'>('LONG');
  const [quantity, setQuantity] = useState<number>(10);
  const [price, setPrice] = useState<string>('');
  const [stopLoss, setStopLoss] = useState<string>('');
  const [target1, setTarget1] = useState<string>('');
  const [target2, setTarget2] = useState<string>('');
  const [target3, setTarget3] = useState<string>('');
  const [fetchingQuote, setFetchingQuote] = useState(false);

  const detectedFnoLot = useMemo(() => {
    const parts = symbol.trim().toUpperCase().split(/\s+/);
    if (parts.length === 3 && (parts[2] === 'CE' || parts[2] === 'PE')) {
      return resolveLotSize(symbol, true);
    }
    return null;
  }, [symbol]);

  const numericPrice = Number(price) || 0;
  const numericSl = Number(stopLoss) || 0;
  const orderValue = numericPrice * quantity;
  const brokerageEst = orderValue * 0.0003;
  const riskAmount = numericSl > 0 && numericPrice > 0 ? Math.abs(numericPrice - numericSl) * quantity : 0;

  const handleFetchLtp = async (targetSym?: string) => {
    const querySym = (targetSym ?? symbol).trim().toUpperCase();
    if (!querySym) return;
    setFetchingQuote(true);
    try {
      const quote = await fetchStockQuoteDirect(querySym);
      const px = Number(quote.price.toFixed(2));
      setPrice(String(px));
      const slSuggested =
        side === 'LONG' ? Number((px * 0.98).toFixed(2)) : Number((px * 1.02).toFixed(2));
      const risk = Math.abs(px - slSuggested);
      setStopLoss(String(slSuggested));
      setTarget1(
        String(
          Number((side === 'LONG' ? px + risk * 1.5 : px - risk * 1.5).toFixed(2))
        )
      );
      setTarget2(
        String(
          Number((side === 'LONG' ? px + risk * 2.5 : px - risk * 2.5).toFixed(2))
        )
      );
      setTarget3(
        String(
          Number((side === 'LONG' ? px + risk * 4.0 : px - risk * 4.0).toFixed(2))
        )
      );
      addToast({
        title: `Live Price Loaded: ${quote.symbol}`,
        description: `LTP: ${formatCurrency(px)} (${quote.source || 'Market Feed'})`,
        variant: 'info',
      });
    } catch (err) {
      addToast({
        title: 'Failed to Fetch LTP',
        description: err instanceof Error ? err.message : 'Unable to fetch quote',
        variant: 'loss',
      });
    } finally {
      setFetchingQuote(false);
    }
  };

  const handleSubmitOrder = (e: FormEvent) => {
    e.preventDefault();
    const sym = symbol.trim().toUpperCase();
    if (!sym) {
      addToast({ title: 'Symbol Required', description: 'Enter a ticker symbol.', variant: 'warning' });
      return;
    }
    if (quantity <= 0) {
      addToast({ title: 'Invalid Quantity', description: 'Quantity must be at least 1.', variant: 'warning' });
      return;
    }
    if (detectedFnoLot && quantity % detectedFnoLot !== 0) {
      addToast({
        title: 'Invalid F&O Lot Multiple',
        description: `${sym} requires exact multiples of ${detectedFnoLot} qty (1 lot = ${detectedFnoLot}).`,
        variant: 'loss',
      });
      return;
    }

    placeManualOrder.mutate({
      symbol: sym,
      side: side === 'LONG' ? 'BUY' : 'SELL',
      order_type: 'MARKET',
      quantity,
      price: numericPrice > 0 ? numericPrice : undefined,
      stop_loss: numericSl > 0 ? numericSl : undefined,
      target_1: Number(target1) > 0 ? Number(target1) : undefined,
      target_2: Number(target2) > 0 ? Number(target2) : undefined,
      target_3: Number(target3) > 0 ? Number(target3) : undefined,
      notes: 'Manual Order | React Terminal',
    });
  };

  const handleClosePosition = (pos: Position) => {
    if (pos.is_simulated) {
      closeSimulatedPosition(pos.id, pos.current_price);
      return;
    }
    closePosition.mutate({
      positionId: pos.id,
      exit_price: pos.current_price > 0 ? pos.current_price : undefined,
      reason: 'Manual Close via React Terminal',
    });
  };

  const combinedOpenPositions = useMemo(
    () => [...liveSimPositions, ...backendPositions],
    [backendPositions, liveSimPositions]
  );

  const combinedOrders = useMemo(
    () => [...simOrders, ...restOrders],
    [restOrders, simOrders]
  );

  const effectiveCash = (portfolio?.cash ?? 0) + simCashDelta;

  const positionColumns: DataTableColumn<Position>[] = [
    {
      key: 'symbol',
      header: 'Symbol',
      render: (row) => (
        <div className="flex items-center gap-2">
          <StatusBadge label={row.position_type} />
          <span className="font-bold text-[#f8fafc]">{row.symbol}</span>
          {row.is_simulated && <StatusBadge label="SANDBOX" variant="purple" />}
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
      key: 'current_price',
      header: 'Current',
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
      key: 'target_1',
      header: 'Targets (T1/T2)',
      align: 'right',
      tone: () => 'profit',
      render: (row) =>
        row.target_1 > 0
          ? `${formatCurrency(row.target_1)}${row.target_2 > 0 ? ` / ${formatCurrency(row.target_2)}` : ''}`
          : '—',
    },
    {
      key: 'unrealized_pnl',
      header: 'Unrealized P&L',
      align: 'right',
      tone: (row) => (row.unrealized_pnl >= 0 ? 'profit' : 'loss'),
      render: (row) => formatCurrency(row.unrealized_pnl, true),
    },
    {
      key: 'actions',
      header: 'Action',
      align: 'center',
      sortable: false,
      render: (row) => (
        <button
          type="button"
          onClick={() => handleClosePosition(row)}
          className={cn(
            'inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition-colors cursor-pointer',
            row.is_simulated
              ? 'border-[#ff6b6b]/50 bg-[#ff6b6b]/15 text-[#ff6b6b] hover:bg-[#ff6b6b]/25'
              : 'border-[#2d3748] bg-[#111827] text-[#94a3b8] hover:border-[#ffd93d]/50 hover:text-[#ffd93d]'
          )}
        >
          <XCircle className="h-3 w-3" />
          Close
        </button>
      ),
    },
  ];

  const orderColumns: DataTableColumn<Order>[] = [
    {
      key: 'timestamp',
      header: 'Time',
      tone: () => 'muted',
      render: (row) => (row.fill_timestamp || row.timestamp).slice(0, 19),
    },
    {
      key: 'symbol',
      header: 'Symbol',
      render: (row) => (
        <div className="flex items-center gap-2">
          <span className="font-bold text-[#f8fafc]">{row.symbol}</span>
          {row.is_simulated && <StatusBadge label="SANDBOX" variant="purple" />}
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
      key: 'filled_price',
      header: 'Fill Price',
      align: 'right',
      render: (row) => formatCurrency(row.filled_price > 0 ? row.filled_price : row.price),
    },
    {
      key: 'order_value',
      header: 'Value',
      align: 'right',
      render: (row) => formatCurrency(row.order_value),
    },
    {
      key: 'commission',
      header: 'Fee',
      align: 'right',
      tone: () => 'muted',
      render: (row) => formatCurrency(row.commission),
    },
    {
      key: 'status',
      header: 'Status',
      align: 'center',
      render: (row) => <StatusBadge label={row.status} />,
    },
  ];

  return (
    <div className="space-y-6">
      {/* Balance Display */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KPICard
          title="Available Cash"
          value={effectiveCash}
          isCurrency
          loading={portfolioLoading && !portfolio}
          subtitle={simCashDelta !== 0 ? 'Includes local sandbox orders' : 'Paper account liquidity'}
          icon={<Wallet className="h-4 w-4" />}
          accent="accent"
        />
        <KPICard
          title="Portfolio Total Value"
          value={portfolio?.total_value ?? 0}
          isCurrency
          loading={portfolioLoading && !portfolio}
          subtitle={`Initial: ${formatCurrency(portfolio?.initial_capital ?? 1000000)}`}
          accent="neutral"
        />
        <KPICard
          title="Invested Margin"
          value={portfolio?.invested ?? 0}
          isCurrency
          loading={portfolioLoading && !portfolio}
          subtitle={`${combinedOpenPositions.length} Open Positions`}
          accent="warning"
        />
        <KPICard
          title="Realized + Unrealized P&L"
          value={portfolio?.total_pnl ?? 0}
          isCurrency
          showPlus
          loading={portfolioLoading && !portfolio}
          subtitle={`Unrealized: ${formatCurrency(portfolio?.unrealized_pnl ?? 0, true)}`}
          accent={(portfolio?.total_pnl ?? 0) >= 0 ? 'profit' : 'loss'}
        />
      </div>

      {/* Main Grid: Order Form + Open Positions */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Manual Order Form */}
        <div className="xl:col-span-4 rounded-xl border border-[#2d3748] bg-[#1a1f2e] p-5 shadow-lg">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-bold text-[#f8fafc]">Manual Paper Order</h2>
              <p className="text-xs text-[#94a3b8]">Fetch live LTP & simulate order execution</p>
            </div>
            {simPositions.length + simOrders.length > 0 && (
              <button
                type="button"
                onClick={clearSimulatedData}
                title="Clear local sandbox orders"
                className="inline-flex items-center gap-1 rounded-lg border border-[#2d3748] bg-[#111827] px-2.5 py-1 text-[11px] text-[#94a3b8] hover:text-[#ff6b6b] cursor-pointer"
              >
                <Trash2 className="h-3 w-3" />
                Reset Sim
              </button>
            )}
          </div>

          {/* Quick-pick Symbol Pills */}
          <div className="flex flex-wrap gap-1.5 mb-4">
            {QUICK_SYMBOLS.map((sym) => (
              <button
                key={sym}
                type="button"
                onClick={() => {
                  setSymbol(sym);
                  void handleFetchLtp(sym);
                }}
                className={cn(
                  'rounded-md border px-2 py-1 text-[10px] font-semibold transition-colors cursor-pointer',
                  symbol === sym
                    ? 'border-[#4ecdc4] bg-[#4ecdc4]/15 text-[#4ecdc4]'
                    : 'border-[#2d3748] bg-[#111827] text-[#94a3b8] hover:text-[#f8fafc]'
                )}
              >
                {sym.replace('.NS', '')}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmitOrder} className="space-y-3.5">
            {/* Symbol + Fetch LTP */}
            <div>
              <label className="block text-[11px] text-[#94a3b8] mb-1">Symbol</label>
              <div className="flex gap-2">
                <div className="relative flex-1">
                  <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748b]" />
                  <input
                    type="text"
                    value={symbol}
                    onChange={(e) => setSymbol(e.target.value.toUpperCase())}
                    placeholder="RELIANCE.NS"
                    className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] pl-8 pr-3 text-xs font-semibold text-[#f8fafc] focus:border-[#4ecdc4] focus:outline-none"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => void handleFetchLtp()}
                  disabled={fetchingQuote}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#4ecdc4]/45 bg-[#4ecdc4]/10 px-3 text-xs font-bold text-[#4ecdc4] hover:bg-[#4ecdc4]/20 disabled:opacity-50 cursor-pointer"
                >
                  <RefreshCw className={cn('h-3.5 w-3.5', fetchingQuote && 'animate-spin')} />
                  LTP
                </button>
              </div>
            </div>

            {/* Side Toggle */}
            <div>
              <label className="block text-[11px] text-[#94a3b8] mb-1">Direction</label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setSide('LONG')}
                  className={cn(
                    'flex items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-bold transition-all cursor-pointer',
                    side === 'LONG'
                      ? 'border-[#00d4aa] bg-[#00d4aa]/20 text-[#00d4aa]'
                      : 'border-[#2d3748] bg-[#111827] text-[#94a3b8]'
                  )}
                >
                  <ArrowUpCircle className="h-3.5 w-3.5" />
                  BUY / LONG
                </button>
                <button
                  type="button"
                  onClick={() => setSide('SHORT')}
                  className={cn(
                    'flex items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-bold transition-all cursor-pointer',
                    side === 'SHORT'
                      ? 'border-[#ff6b6b] bg-[#ff6b6b]/20 text-[#ff6b6b]'
                      : 'border-[#2d3748] bg-[#111827] text-[#94a3b8]'
                  )}
                >
                  <ArrowDownCircle className="h-3.5 w-3.5" />
                  SELL / SHORT
                </button>
              </div>
            </div>

            {/* Quantity + Price */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] text-[#94a3b8] mb-1">
                  Quantity{' '}
                  {detectedFnoLot ? (
                    <span className="text-[#4ecdc4]">
                      ({quantity % detectedFnoLot === 0 ? `${quantity / detectedFnoLot} lot(s)` : 'Must be'} × {detectedFnoLot})
                    </span>
                  ) : null}
                </label>
                <input
                  type="number"
                  min={detectedFnoLot ?? 1}
                  step={detectedFnoLot ?? 1}
                  value={quantity}
                  onChange={(e) => setQuantity(Math.max(1, Number(e.target.value) || 1))}
                  className={cn(
                    'h-9 w-full rounded-lg border bg-[#111827] px-3 text-xs text-[#f8fafc] focus:outline-none tabular-nums',
                    detectedFnoLot && quantity % detectedFnoLot !== 0
                      ? 'border-[#ff6b6b] focus:border-[#ff6b6b]'
                      : 'border-[#2d3748] focus:border-[#4ecdc4]'
                  )}
                />
              </div>
              <div>
                <label className="block text-[11px] text-[#94a3b8] mb-1">Price (₹)</label>
                <input
                  type="number"
                  step="0.05"
                  min={0}
                  value={price}
                  onChange={(e) => setPrice(e.target.value)}
                  placeholder="Click LTP"
                  className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-3 text-xs text-[#f8fafc] focus:border-[#4ecdc4] focus:outline-none tabular-nums"
                />
              </div>
            </div>

            {/* Stop Loss + Targets */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] text-[#94a3b8] mb-1">Stop Loss (₹)</label>
                <input
                  type="number"
                  step="0.05"
                  min={0}
                  value={stopLoss}
                  onChange={(e) => setStopLoss(e.target.value)}
                  placeholder="Optional"
                  className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-3 text-xs text-[#f8fafc] focus:border-[#ff6b6b] focus:outline-none tabular-nums"
                />
              </div>
              <div>
                <label className="block text-[11px] text-[#94a3b8] mb-1">Target 1 (₹)</label>
                <input
                  type="number"
                  step="0.05"
                  min={0}
                  value={target1}
                  onChange={(e) => setTarget1(e.target.value)}
                  placeholder="1.5R"
                  className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-3 text-xs text-[#f8fafc] focus:border-[#00d4aa] focus:outline-none tabular-nums"
                />
              </div>
              <div>
                <label className="block text-[11px] text-[#94a3b8] mb-1">Target 2 (₹)</label>
                <input
                  type="number"
                  step="0.05"
                  min={0}
                  value={target2}
                  onChange={(e) => setTarget2(e.target.value)}
                  placeholder="2.5R"
                  className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-3 text-xs text-[#f8fafc] focus:border-[#00d4aa] focus:outline-none tabular-nums"
                />
              </div>
              <div>
                <label className="block text-[11px] text-[#94a3b8] mb-1">Target 3 (₹)</label>
                <input
                  type="number"
                  step="0.05"
                  min={0}
                  value={target3}
                  onChange={(e) => setTarget3(e.target.value)}
                  placeholder="4.0R"
                  className="h-9 w-full rounded-lg border border-[#2d3748] bg-[#111827] px-3 text-xs text-[#f8fafc] focus:border-[#00d4aa] focus:outline-none tabular-nums"
                />
              </div>
            </div>

            {/* Order Preview Box */}
            <div className="rounded-lg border border-[#2d3748] bg-[#111827] p-3 text-xs space-y-1.5 tabular-nums">
              <div className="flex justify-between">
                <span className="text-[#94a3b8]">Order Value</span>
                <span className="font-bold text-[#f8fafc]">{formatCurrency(orderValue)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#94a3b8]">Est. Brokerage (0.03%)</span>
                <span className="text-[#94a3b8]">{formatCurrency(brokerageEst)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[#94a3b8]">Risk at Stop Loss</span>
                <span className="font-semibold text-[#ffd93d]">{formatCurrency(riskAmount)}</span>
              </div>
            </div>

            <button
              type="submit"
              disabled={placeManualOrder.isPending}
              className={cn(
                'w-full rounded-xl py-2.5 text-xs font-bold text-[#0a0e17] shadow-lg transition-all cursor-pointer disabled:opacity-60',
                side === 'LONG'
                  ? 'bg-[#00d4aa] hover:bg-[#00e6b8] shadow-[#00d4aa]/20'
                  : 'bg-[#ff6b6b] hover:bg-[#ff5252] shadow-[#ff6b6b]/20'
              )}
            >
              {placeManualOrder.isPending
                ? 'Executing Paper Order...'
                : `Place ${side === 'LONG' ? 'BUY' : 'SELL'} Paper Order`}
            </button>

            <div className="flex items-start gap-2 rounded-lg border border-[#2d3748] bg-[#0a0e17]/70 p-2.5 text-[11px] text-[#94a3b8]">
              <Info className="h-3.5 w-3.5 text-[#4ecdc4] shrink-0 mt-0.5" />
              <span>
                Orders execute in your SQLite-backed PaperTrader ledger with 0.03% simulated brokerage and real-time mark-to-market tracking. Zero real exchange orders are sent.
              </span>
            </div>
          </form>
        </div>

        {/* Open Positions & Recent Orders */}
        <div className="xl:col-span-8 space-y-5">
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-[#f8fafc]">
                  Open Positions ({combinedOpenPositions.length})
                </h2>
                <p className="text-xs text-[#94a3b8]">
                  Active paper trades with live mark-to-market P&L
                </p>
              </div>
            </div>

            <DataTable
              data={combinedOpenPositions}
              columns={positionColumns}
              rowKey={(r) => `${r.is_simulated ? 'sim' : 'eng'}-${r.id}`}
              loading={openLoading && combinedOpenPositions.length === 0}
              maxHeightClass="max-h-[320px]"
              emptyTitle="No open positions"
              emptyDescription="Place a manual paper order on the left or start AutoTrader to open positions."
            />
          </div>

          <div className="space-y-3">
            <div>
              <h2 className="text-sm font-bold text-[#f8fafc]">
                Recent Orders ({combinedOrders.length})
              </h2>
              <p className="text-xs text-[#94a3b8]">Latest order executions and closures</p>
            </div>

            <DataTable
              data={combinedOrders}
              columns={orderColumns}
              rowKey={(r) => `${r.is_simulated ? 'sim' : 'eng'}-${r.id}`}
              loading={ordersLoading && combinedOrders.length === 0}
              maxHeightClass="max-h-[320px]"
              emptyTitle="No orders recorded yet"
              emptyDescription="Executed manual and AutoTrader orders will appear here."
            />
          </div>
        </div>
      </div>
    </div>
  );
}
