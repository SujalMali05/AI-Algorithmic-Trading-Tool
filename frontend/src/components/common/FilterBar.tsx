import { useState, useRef, useEffect } from 'react';
import { Calendar, ChevronDown, Filter, RotateCcw, Search, Check } from 'lucide-react';
import {
  cn,
  SEGMENT_OPTIONS,
  TIME_PERIOD_OPTIONS,
  TRADE_EVENT_OPTIONS,
} from '../../lib/utils';
import type { SegmentFilter, TimePeriodFilter, TradeEventFilter } from '../../types/trading';

export interface MultiSelectOption {
  label: string;
  value: string;
}

interface FilterBarProps {
  period: TimePeriodFilter;
  onPeriodChange: (period: TimePeriodFilter) => void;
  customStart?: string;
  customEnd?: string;
  onCustomStartChange?: (val: string) => void;
  onCustomEndChange?: (val: string) => void;

  eventFilter?: TradeEventFilter;
  onEventFilterChange?: (val: TradeEventFilter) => void;

  segmentFilter?: SegmentFilter;
  onSegmentFilterChange?: (val: SegmentFilter) => void;

  multiSelectLabel?: string;
  multiSelectOptions?: MultiSelectOption[];
  selectedMultiValues?: string[];
  onMultiSelectChange?: (values: string[]) => void;

  searchQuery: string;
  onSearchChange: (val: string) => void;
  searchPlaceholder?: string;

  onClearFilters: () => void;
  className?: string;
}

export function FilterBar({
  period,
  onPeriodChange,
  customStart = '',
  customEnd = '',
  onCustomStartChange,
  onCustomEndChange,
  eventFilter,
  onEventFilterChange,
  segmentFilter,
  onSegmentFilterChange,
  multiSelectLabel = 'Tags',
  multiSelectOptions,
  selectedMultiValues = [],
  onMultiSelectChange,
  searchQuery,
  onSearchChange,
  searchPlaceholder = 'Search symbol (NIFTY, RELIANCE, GOLD)...',
  onClearFilters,
  className,
}: FilterBarProps) {
  const [multiOpen, setMultiOpen] = useState(false);
  const multiRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (multiRef.current && !multiRef.current.contains(e.target as Node)) {
        setMultiOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const hasActiveFilter =
    period !== 'All Data' ||
    (eventFilter && eventFilter !== 'All Events') ||
    (segmentFilter && segmentFilter !== 'All Segments') ||
    selectedMultiValues.length > 0 ||
    searchQuery.trim().length > 0;

  const toggleMultiOption = (val: string) => {
    if (!onMultiSelectChange) return;
    if (selectedMultiValues.includes(val)) {
      onMultiSelectChange(selectedMultiValues.filter((v) => v !== val));
    } else {
      onMultiSelectChange([...selectedMultiValues, val]);
    }
  };

  return (
    <div
      className={cn(
        'rounded-xl border border-border bg-bg-card p-4 shadow-md',
        className
      )}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-text-secondary">
          <Filter className="h-3.5 w-3.5 text-accent" />
          <span>Filter Trades, Executions & Analytics</span>
        </div>
        {hasActiveFilter && (
          <button
            type="button"
            onClick={onClearFilters}
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-bg-secondary px-2.5 py-1 text-xs font-medium text-text-secondary hover:border-accent/50 hover:text-text-primary transition-colors cursor-pointer"
          >
            <RotateCcw className="h-3 w-3" />
            Clear Filters
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-5 gap-3">
        {/* Time Period */}
        <div className="flex flex-col gap-1">
          <label className="text-[11px] font-medium text-text-secondary flex items-center gap-1">
            <Calendar className="h-3 w-3 text-accent" />
            Time Period
          </label>
          <select
            value={period}
            onChange={(e) => onPeriodChange(e.target.value as TimePeriodFilter)}
            className="h-9 rounded-lg border border-border bg-bg-secondary px-3 text-xs text-text-primary focus:border-accent focus:outline-none"
          >
            {TIME_PERIOD_OPTIONS.map((opt) => (
              <option key={opt} value={opt}>
                {opt}
              </option>
            ))}
          </select>
        </div>

        {/* Trade Event */}
        {eventFilter !== undefined && onEventFilterChange && (
          <div className="flex flex-col gap-1">
            <label className="text-[11px] font-medium text-text-secondary">Trade Event</label>
            <select
              value={eventFilter}
              onChange={(e) => onEventFilterChange(e.target.value as TradeEventFilter)}
              className="h-9 rounded-lg border border-border bg-bg-secondary px-3 text-xs text-text-primary focus:border-accent focus:outline-none"
            >
              {TRADE_EVENT_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Segment */}
        {segmentFilter !== undefined && onSegmentFilterChange && (
          <div className="flex flex-col gap-1">
            <label className="text-[11px] font-medium text-text-secondary">Segment</label>
            <select
              value={segmentFilter}
              onChange={(e) => onSegmentFilterChange(e.target.value as SegmentFilter)}
              className="h-9 rounded-lg border border-border bg-bg-secondary px-3 text-xs text-text-primary focus:border-accent focus:outline-none"
            >
              {SEGMENT_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Optional Multi-Select Dropdown */}
        {multiSelectOptions && multiSelectOptions.length > 0 && onMultiSelectChange && (
          <div className="relative flex flex-col gap-1" ref={multiRef}>
            <label className="text-[11px] font-medium text-text-secondary">{multiSelectLabel}</label>
            <button
              type="button"
              onClick={() => setMultiOpen((o) => !o)}
              className="flex h-9 w-full items-center justify-between rounded-lg border border-border bg-bg-secondary px-3 text-xs text-text-primary hover:border-accent/50 focus:border-accent focus:outline-none cursor-pointer"
            >
              <span className="truncate">
                {selectedMultiValues.length === 0
                  ? `All ${multiSelectLabel}`
                  : `${selectedMultiValues.length} selected`}
              </span>
              <ChevronDown className="h-3.5 w-3.5 text-text-secondary shrink-0" />
            </button>
            {multiOpen && (
              <div className="absolute left-0 top-[62px] z-30 w-full min-w-[180px] rounded-lg border border-border bg-bg-secondary p-1.5 shadow-xl">
                {multiSelectOptions.map((opt) => {
                  const checked = selectedMultiValues.includes(opt.value);
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => toggleMultiOption(opt.value)}
                      className="flex w-full items-center justify-between rounded-md px-2.5 py-1.5 text-left text-xs text-text-primary hover:bg-bg-hover transition-colors cursor-pointer"
                    >
                      <span>{opt.label}</span>
                      <span
                        className={cn(
                          'flex h-4 w-4 items-center justify-center rounded border',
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
            )}
          </div>
        )}

        {/* Symbol Search */}
        <div className="flex flex-col gap-1 sm:col-span-2 lg:col-span-1">
          <label className="text-[11px] font-medium text-text-secondary">Symbol Search</label>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder={searchPlaceholder}
              className="h-9 w-full rounded-lg border border-border bg-bg-secondary pl-8 pr-3 text-xs text-text-primary placeholder-text-muted focus:border-accent focus:outline-none"
            />
          </div>
        </div>
      </div>

      {/* Custom Date Range Pickers */}
      {period === 'Custom Range' && onCustomStartChange && onCustomEndChange && (
        <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-3 pt-3 border-t border-border/60">
          <div className="flex flex-col gap-1">
            <label className="text-[11px] font-medium text-text-secondary">From Date</label>
            <input
              type="date"
              value={customStart}
              onChange={(e) => onCustomStartChange(e.target.value)}
              className="h-9 rounded-lg border border-border bg-bg-secondary px-3 text-xs text-text-primary focus:border-accent focus:outline-none"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-[11px] font-medium text-text-secondary">To Date</label>
            <input
              type="date"
              value={customEnd}
              onChange={(e) => onCustomEndChange(e.target.value)}
              className="h-9 rounded-lg border border-border bg-bg-secondary px-3 text-xs text-text-primary focus:border-accent focus:outline-none"
            />
          </div>
        </div>
      )}
    </div>
  );
}
