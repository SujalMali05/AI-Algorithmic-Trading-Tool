import type {
  TimePeriodFilter,
  TradeEventFilter,
  SegmentFilter,
  TradingEnvId,
} from '../types/trading';

const VALID_ENV_IDS = new Set<TradingEnvId>(['main', '10k', '20k', '30k']);

export function parseTradingEnvId(raw: unknown): TradingEnvId | null {
  if (typeof raw !== 'string') return null;
  const norm = raw.trim().toLowerCase() as TradingEnvId;
  return VALID_ENV_IDS.has(norm) ? norm : null;
}

export function buildEnvSearch(currentSearch: string, envId: TradingEnvId): string {
  const params = new URLSearchParams(currentSearch);
  params.set('env', envId);
  return `?${params.toString()}`;
}

export function getEnvBadgeTitle(envId: TradingEnvId): string {
  switch (envId) {
    case '10k':
      return '₹10K';
    case '20k':
      return '₹20K';
    case '30k':
      return '₹30K';
    default:
      return 'MAIN';
  }
}

export type BadgeVariant =
  | 'profit'
  | 'loss'
  | 'warning'
  | 'accent'
  | 'neutral'
  | 'purple';

export const TIME_PERIOD_OPTIONS: TimePeriodFilter[] = [
  'All Data',
  'Today',
  'Yesterday',
  'Last 7 Days',
  'This Month',
  'Custom Range',
];

export const TRADE_EVENT_OPTIONS: TradeEventFilter[] = [
  'All Events',
  'Trade Executed (Entries)',
  'Trade Closed (All Exits)',
  'Profit Booking (Wins & Partial T1/T2)',
  'Stop-Loss / Losses',
  'Breakeven & Trailing Locked',
];

export const SEGMENT_OPTIONS: SegmentFilter[] = [
  'All Segments',
  'F&O / Commodity Only',
  'Equity / MIS Only',
];

export function inferStatusBadgeVariant(rawLabel: string): BadgeVariant {
  const norm = rawLabel.trim().toUpperCase();
  if (
    norm === 'WIN' ||
    norm === 'LONG' ||
    norm === 'BUY' ||
    norm === 'FILLED' ||
    norm === 'OPEN' ||
    norm === 'A+' ||
    norm === 'GRADE A+' ||
    norm === 'FULL_MARKET' ||
    norm === 'FULL MARKET' ||
    norm === 'BREAKEVEN_LOCKED' ||
    norm === 'BE LOCKED' ||
    norm === 'PROFIT' ||
    norm === 'TARGET_BOOKING' ||
    norm === 'CONNECTED'
  ) {
    return 'profit';
  }
  if (
    norm === 'LOSS' ||
    norm === 'SHORT' ||
    norm === 'SELL' ||
    norm === 'STOP_LOSS_EXIT' ||
    norm === 'SL HIT' ||
    norm === 'ERROR' ||
    norm === 'REJECTED' ||
    norm === 'DISCONNECTED'
  ) {
    return 'loss';
  }
  if (
    norm === 'PARTIAL' ||
    norm === 'COMMODITY_ONLY' ||
    norm === 'COMMODITY ONLY' ||
    norm === 'WARN' ||
    norm === 'WARNING' ||
    norm === 'B' ||
    norm === 'GRADE B' ||
    norm === 'REVERSAL_GUARDIAN' ||
    norm === 'NEWS_REVERSAL' ||
    norm === 'REVERSAL_EXIT' ||
    norm === 'MIS_SQUARE_OFF' ||
    norm === 'F&O'
  ) {
    return 'warning';
  }
  if (
    norm === 'INTRADAY' ||
    norm === 'SWING' ||
    norm === 'A' ||
    norm === 'GRADE A' ||
    norm === 'SCAN' ||
    norm === 'AUTO_TRADER' ||
    norm === 'EQUITY'
  ) {
    return 'accent';
  }
  if (norm === 'CLOSED' || norm === 'C' || norm === 'GRADE C' || norm === 'CNC') {
    return 'neutral';
  }
  return 'neutral';
}

const FNO_UNDERLYINGS = new Set([
  'NIFTY',
  'BANKNIFTY',
  'FINNIFTY',
  'SENSEX',
  'CRUDEOIL',
  'GOLD',
  'SILVER',
  'NATURALGAS',
]);

const COMMODITY_UNDERLYINGS = new Set(['CRUDEOIL', 'GOLD', 'SILVER', 'NATURALGAS']);

export function cn(...classes: Array<string | false | null | undefined>): string {
  return classes.filter(Boolean).join(' ');
}

export function formatCurrency(value: number | null | undefined, showPlus = false): string {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return '₹0.00';

  const absVal = Math.abs(num);
  const prefix = num < 0 ? '-' : showPlus && num > 0 ? '+' : '';

  if (absVal >= 1e7) {
    return `${prefix}₹${(absVal / 1e7).toFixed(2)} Cr`;
  }
  if (absVal >= 1e5) {
    return `${prefix}₹${(absVal / 1e5).toFixed(2)} L`;
  }

  const formatted = absVal.toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  return `${prefix}₹${formatted}`;
}

export function formatCompactCurrency(
  value: number | null | undefined,
  showPlus = false
): string {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return '₹0';
  const prefix = num < 0 ? '-' : showPlus && num > 0 ? '+' : '';
  const abs = Math.abs(num);
  if (abs >= 1e7) return `${prefix}₹${(abs / 1e7).toFixed(2)} Cr`;
  if (abs >= 1e5) return `${prefix}₹${(abs / 1e5).toFixed(2)} L`;
  const hasFraction = Math.abs(abs - Math.round(abs)) > 0.004;
  return `${prefix}₹${abs.toLocaleString('en-IN', {
    minimumFractionDigits: hasFraction ? 2 : 0,
    maximumFractionDigits: 2,
  })}`;
}

export function formatPercent(value: number | null | undefined, digits = 2): string {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return '0.00%';
  const prefix = num > 0 ? '+' : '';
  return `${prefix}${num.toFixed(digits)}%`;
}

export function formatNumber(value: number | null | undefined, maximumFractionDigits = 0): string {
  const num = Number(value ?? 0);
  if (!Number.isFinite(num)) return '0';
  return num.toLocaleString('en-IN', {
    maximumFractionDigits,
  });
}

export function getTimeAgo(dateStr: string | null | undefined): string {
  if (!dateStr) return 'Never';
  const normalized = dateStr.includes('T') ? dateStr : dateStr.replace(' ', 'T');
  const parsed = new Date(normalized);
  if (Number.isNaN(parsed.getTime())) return dateStr;

  const diffSec = Math.floor((Date.now() - parsed.getTime()) / 1000);
  if (diffSec < 5) return 'just now';
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin} min ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDays = Math.floor(diffHr / 24);
  return `${diffDays}d ago`;
}

export interface ParsedNoteMetadata {
  type: 'Equity' | 'F&O';
  segment: 'EQUITY' | 'INDEX_FNO' | 'COMMODITY';
  underlying: string;
  strike: number | null;
  optionType: string | null;
  expiry: string;
  flag: string;
  flags: string[];
  tradeMode: string | null;
  strategy: string | null;
  source: string | null;
  leverage: string | null;
  breadth: string | null;
  closeReason: string | null;
}

export function parseNotes(notes: string, symbol = ''): ParsedNoteMetadata {
  const notesStr = String(notes || '').trim();
  const symParts = String(symbol || '').trim().toUpperCase().split(/\s+/);
  const isFnoSym =
    symParts.length === 3 &&
    (symParts[2] === 'CE' || symParts[2] === 'PE') &&
    FNO_UNDERLYINGS.has(symParts[0]);

  const underlying = symParts[0] || '';
  const strikeVal = isFnoSym && !Number.isNaN(Number(symParts[1])) ? Number(symParts[1]) : null;
  const optionType = isFnoSym ? symParts[2] : null;

  const segments = notesStr
    .split('|')
    .map((s) => s.trim())
    .filter(Boolean);

  const hasFnoNote = segments.some(
    (seg) => seg.toUpperCase() === 'F&O' || seg.toUpperCase().startsWith('AUTO-TRADER F&O')
  );
  const isFno = isFnoSym || hasFnoNote;
  const type: 'Equity' | 'F&O' = isFno ? 'F&O' : 'Equity';

  let segment: 'EQUITY' | 'INDEX_FNO' | 'COMMODITY' = 'EQUITY';
  if (COMMODITY_UNDERLYINGS.has(underlying)) {
    segment = 'COMMODITY';
  } else if (isFno) {
    segment = 'INDEX_FNO';
  }

  let expiry = '-';
  const expMatch = notesStr.match(/Expiry[:\s]+([0-9]{1,2}-[A-Za-z]{3}-[0-9]{4}|[0-9]{4}-[0-9]{2}-[0-9]{2}|[^|\s]+)/i);
  if (expMatch?.[1]) {
    expiry = expMatch[1].trim();
  }

  let leverage: string | null = null;
  const levMatch = notesStr.match(/\[(MIS\s*\d+x|CNC\s*\d+x)\]/i);
  if (levMatch?.[1]) {
    leverage = levMatch[1].replace(/\s+/g, ' ').trim().toUpperCase().replace(/X$/, 'x');
  }

  let breadth: string | null = null;
  const breadthMatch = notesStr.match(/Breadth\s+([^|]+)/i);
  if (breadthMatch?.[1]) {
    breadth = breadthMatch[1].trim();
  }

  const upperNotes = notesStr.toUpperCase();
  let tradeMode: string | null = null;
  if (upperNotes.includes('[INTRADAY]') || segments.some((s) => s.toUpperCase() === 'INTRADAY')) {
    tradeMode = 'INTRADAY';
  } else if (upperNotes.includes('[SWING]') || segments.some((s) => s.toUpperCase() === 'SWING')) {
    tradeMode = 'SWING';
  } else if (upperNotes.includes('MIS ') || upperNotes.includes('[MIS')) {
    tradeMode = 'INTRADAY';
  } else if (upperNotes.includes('CNC')) {
    tradeMode = 'CNC';
  }

  const source = upperNotes.includes('AUTO-TRADER') ? 'Auto-Trader' : notesStr ? 'Manual' : null;

  let closeReason: string | null = null;
  let strategy: string | null = null;
  const symUpper = symbol.trim().toUpperCase();

  for (const seg of segments) {
    const segUpper = seg.toUpperCase();
    if (seg.startsWith('Closed:')) {
      closeReason = seg.slice('Closed:'.length).trim() || null;
      continue;
    }
    if (seg.startsWith('Partial Close')) {
      const idx = seg.indexOf(':');
      if (idx !== -1) closeReason = seg.slice(idx + 1).trim() || seg;
      continue;
    }
    if (
      segUpper === 'F&O' ||
      segUpper === 'EQUITY' ||
      segUpper === 'AUTO-TRADER' ||
      segUpper === 'INTRADAY' ||
      segUpper === 'SWING' ||
      segUpper === symUpper ||
      segUpper.startsWith('AUTO-TRADER') ||
      segUpper.startsWith('EXPIRY') ||
      segUpper.startsWith('BREADTH ') ||
      segUpper.startsWith('PARTIAL CLOSE') ||
      segUpper.startsWith('SCORE ') ||
      (seg.startsWith('[') && seg.endsWith(']'))
    ) {
      continue;
    }
    if (!strategy) {
      const cleaned = seg.replace(/\[[^\]]+\]/g, '').trim();
      if (cleaned) strategy = cleaned;
    }
  }

  const flags: string[] = [];
  if (upperNotes.includes('[NEWS_REVERSAL]')) flags.push('NEWS_REVERSAL');
  if (upperNotes.includes('[REVERSAL_GUARDIAN]')) flags.push('REVERSAL_GUARDIAN');
  if (upperNotes.includes('[BREAKEVEN_LOCKED]')) flags.push('BREAKEVEN_LOCKED');
  if (upperNotes.includes('MIS 3:15 PM')) flags.push('MIS_SQUARE_OFF');
  if (upperNotes.includes('STOP LOSS') || upperNotes.includes('STOP-LOSS') || upperNotes.includes('TARGET')) {
    flags.push('SL_TARGET');
  }
  if (upperNotes.includes('PARTIAL CLOSE')) flags.push('PARTIAL_CLOSE');
  if (tradeMode === 'INTRADAY') flags.push('INTRADAY');
  else if (tradeMode === 'SWING') flags.push('SWING');
  else if (tradeMode === 'CNC') flags.push('CNC');
  if (leverage) flags.push(leverage.replace(' ', '_'));
  if (source === 'Auto-Trader') flags.push('AUTO_TRADER');

  return {
    type,
    segment,
    underlying,
    strike: strikeVal,
    optionType,
    expiry,
    flag: flags[0] ?? 'NORMAL',
    flags,
    tradeMode,
    strategy,
    source,
    leverage,
    breadth,
    closeReason,
  };
}

export function classifyPosition(
  notes: string,
  symbol = ''
): { type: 'Equity' | 'F&O'; segment: string; expiry: string; flag: string } {
  const parsed = parseNotes(notes, symbol);
  return {
    type: parsed.type,
    segment: parsed.segment,
    expiry: parsed.expiry,
    flag: parsed.flag,
  };
}

export function isFnoSymbol(symbol: string): boolean {
  const parts = String(symbol || '').trim().toUpperCase().split(/\s+/);
  return (
    parts.length === 3 &&
    (parts[2] === 'CE' || parts[2] === 'PE') &&
    FNO_UNDERLYINGS.has(parts[0])
  );
}

export function getIstTodayDateString(): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
}

export function getIstClockFormatted(): string {
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(new Date());
}

export function extractDateOnly(ts: string | null | undefined): string | null {
  if (!ts) return null;
  const match = String(ts).match(/^\d{4}-\d{2}-\d{2}/);
  return match ? match[0] : null;
}

export function matchesDatePeriod(
  timestamp: string | null | undefined,
  period: TimePeriodFilter,
  customStart?: string,
  customEnd?: string
): boolean {
  if (period === 'All Data') return true;
  const dStr = extractDateOnly(timestamp);
  if (!dStr) return false;

  const todayStr = getIstTodayDateString();
  const todayDate = new Date(`${todayStr}T00:00:00Z`);

  if (period === 'Today') return dStr === todayStr;

  if (period === 'Yesterday') {
    const yest = new Date(todayDate);
    yest.setUTCDate(yest.getUTCDate() - 1);
    return dStr === yest.toISOString().slice(0, 10);
  }

  if (period === 'Last 7 Days') {
    const start = new Date(todayDate);
    start.setUTCDate(start.getUTCDate() - 6);
    const startStr = start.toISOString().slice(0, 10);
    return dStr >= startStr && dStr <= todayStr;
  }

  if (period === 'This Month') {
    return dStr.slice(0, 7) === todayStr.slice(0, 7);
  }

  if (period === 'Custom Range') {
    if (!customStart && !customEnd) return true;
    const lo = customStart && customEnd && customStart > customEnd ? customEnd : customStart;
    const hi = customStart && customEnd && customStart > customEnd ? customStart : customEnd;
    if (lo && dStr < lo) return false;
    if (hi && dStr > hi) return false;
    return true;
  }

  return true;
}

export function matchesSegment(segmentFilter: SegmentFilter, symbol: string, isFno?: boolean): boolean {
  const fno = typeof isFno === 'boolean' ? isFno : isFnoSymbol(symbol);
  if (segmentFilter === 'F&O / Commodity Only') return fno;
  if (segmentFilter === 'Equity / MIS Only') return !fno;
  return true;
}

export function isCloseOrderNote(notes: string): boolean {
  const low = String(notes || '').toLowerCase();
  return low.includes('closure') || low.includes('partial close') || low.includes('closed');
}

export function matchesEventFilter(
  eventFilter: TradeEventFilter,
  notes: string,
  pnl: number,
  isOpen: boolean,
  isOrder = false
): boolean {
  if (eventFilter === 'All Events') return true;
  const low = String(notes || '').toLowerCase();
  const isCloseOrder = isOrder ? isCloseOrderNote(notes) : !isOpen;

  if (eventFilter === 'Trade Executed (Entries)') {
    return isOrder ? !isCloseOrder : true;
  }
  if (eventFilter === 'Trade Closed (All Exits)') {
    return isCloseOrder;
  }
  if (eventFilter === 'Profit Booking (Wins & Partial T1/T2)') {
    if (isOrder) {
      return (
        low.includes('partial') ||
        low.includes('target') ||
        (low.includes('closure') && !low.includes('stop loss') && !low.includes('stop-loss'))
      );
    }
    return (!isOpen && pnl > 0) || low.includes('partial close') || low.includes('target');
  }
  if (eventFilter === 'Stop-Loss / Losses') {
    if (isOrder) {
      return low.includes('stop loss') || low.includes('stop-loss');
    }
    return (!isOpen && pnl < 0) || low.includes('stop loss') || low.includes('stop-loss');
  }
  if (eventFilter === 'Breakeven & Trailing Locked') {
    return low.includes('[breakeven_locked]') || low.includes('runner') || low.includes('mid-lock');
  }
  return true;
}

export function downloadCsv(filename: string, rows: Array<Record<string, unknown>>): void {
  if (!rows.length) return;
  const headers = Object.keys(rows[0]);
  const escapeCell = (val: unknown) => {
    const str = String(val ?? '');
    if (str.includes(',') || str.includes('"') || str.includes('\n')) {
      return `"${str.replace(/"/g, '""')}"`;
    }
    return str;
  };
  const csv = [
    headers.join(','),
    ...rows.map((r) => headers.map((h) => escapeCell(r[h])).join(',')),
  ].join('\n');

  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
