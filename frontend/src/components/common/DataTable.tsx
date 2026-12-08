import { useMemo, useState, type ReactNode } from 'react';
import { ArrowDown, ArrowUp, ArrowUpDown, Inbox, Search } from 'lucide-react';
import { cn } from '../../lib/utils';

export interface DataTableColumn<T> {
  key: string;
  header: string;
  align?: 'left' | 'right' | 'center';
  sortable?: boolean;
  sortValue?: (row: T) => string | number;
  render: (row: T, index: number) => ReactNode;
  tone?: (row: T) => 'profit' | 'loss' | 'warning' | 'muted' | 'default';
  widthClass?: string;
}

interface DataTableProps<T> {
  data: T[];
  columns: DataTableColumn<T>[];
  rowKey: (row: T, index: number) => string | number;
  loading?: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
  searchable?: boolean;
  searchPlaceholder?: string;
  searchFilter?: (row: T, query: string) => boolean;
  maxHeightClass?: string;
  defaultSortKey?: string;
  defaultSortDirection?: 'asc' | 'desc';
  onRowClick?: (row: T) => void;
  className?: string;
}

export function DataTable<T>({
  data,
  columns,
  rowKey,
  loading = false,
  emptyTitle = 'No records found',
  emptyDescription = 'Try adjusting your filters or wait for new trading activity.',
  searchable = false,
  searchPlaceholder = 'Filter table rows...',
  searchFilter,
  maxHeightClass = 'max-h-[440px]',
  defaultSortKey,
  defaultSortDirection = 'desc',
  onRowClick,
  className,
}: DataTableProps<T>) {
  const [searchQuery, setSearchQuery] = useState('');
  const [sortKey, setSortKey] = useState<string | null>(defaultSortKey ?? null);
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>(defaultSortDirection);

  const filteredData = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return data;
    if (searchFilter) return data.filter((row) => searchFilter(row, q));
    return data.filter((row) => JSON.stringify(row).toLowerCase().includes(q));
  }, [data, searchFilter, searchQuery]);

  const sortedData = useMemo(() => {
    if (!sortKey) return filteredData;
    const col = columns.find((c) => c.key === sortKey);
    if (!col) return filteredData;

    const getVal = (row: T): string | number => {
      if (col.sortValue) return col.sortValue(row);
      const raw = (row as Record<string, unknown>)[col.key];
      if (typeof raw === 'number' || typeof raw === 'string') return raw;
      return String(raw ?? '');
    };

    return [...filteredData].sort((a, b) => {
      const av = getVal(a);
      const bv = getVal(b);
      let cmp = 0;
      if (typeof av === 'number' && typeof bv === 'number') {
        cmp = av - bv;
      } else {
        cmp = String(av).localeCompare(String(bv), undefined, { numeric: true });
      }
      return sortDir === 'asc' ? cmp : -cmp;
    });
  }, [columns, filteredData, sortDir, sortKey]);

  const handleSort = (col: DataTableColumn<T>) => {
    if (col.sortable === false) return;
    if (sortKey === col.key) {
      setSortDir((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(col.key);
      setSortDir('desc');
    }
  };

  if (loading) {
    return (
      <div className={cn('rounded-xl border border-border bg-bg-card overflow-hidden', className)}>
        <div className="border-b border-border bg-bg-secondary px-4 py-3 flex gap-4">
          {columns.slice(0, 6).map((c) => (
            <div key={c.key} className="skeleton h-3.5 w-20 rounded" />
          ))}
        </div>
        <div className="divide-y divide-border/60 p-3 space-y-3">
          {Array.from({ length: 5 }).map((_, idx) => (
            <div key={idx} className="flex items-center justify-between gap-4 py-1.5">
              {columns.slice(0, 6).map((c) => (
                <div key={c.key} className="skeleton h-4 flex-1 rounded" />
              ))}
            </div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className={cn('rounded-xl border border-border bg-bg-card overflow-hidden', className)}>
      {searchable && (
        <div className="flex items-center justify-between gap-3 border-b border-border bg-bg-secondary/70 px-4 py-2.5">
          <div className="relative w-full max-w-xs">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={searchPlaceholder}
              className="w-full rounded-lg border border-border bg-bg-primary py-1.5 pl-8 pr-3 text-xs text-text-primary placeholder-text-muted focus:border-accent focus:outline-none"
            />
          </div>
          <span className="text-xs text-text-muted tabular-nums">
            {sortedData.length} {sortedData.length === 1 ? 'row' : 'rows'}
          </span>
        </div>
      )}

      {sortedData.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-12 px-4 text-center">
          <div className="flex h-11 w-11 items-center justify-center rounded-full border border-border bg-bg-secondary text-text-muted mb-3">
            <Inbox className="h-5 w-5" />
          </div>
          <p className="text-sm font-semibold text-text-primary">{emptyTitle}</p>
          <p className="mt-1 text-xs text-text-secondary max-w-md">{emptyDescription}</p>
        </div>
      ) : (
        <div className={cn('overflow-auto', maxHeightClass)}>
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 z-10 bg-bg-secondary text-text-secondary shadow-[0_1px_0_0_var(--color-border)]">
              <tr>
                {columns.map((col) => {
                  const isSortable = col.sortable !== false;
                  const isActive = sortKey === col.key;
                  return (
                    <th
                      key={col.key}
                      onClick={() => handleSort(col)}
                      className={cn(
                        'px-3.5 py-3 font-semibold uppercase tracking-wider text-[11px] whitespace-nowrap select-none',
                        isSortable && 'cursor-pointer hover:text-text-primary transition-colors',
                        col.align === 'right' && 'text-right',
                        col.align === 'center' && 'text-center',
                        col.widthClass
                      )}
                    >
                      <span
                        className={cn(
                          'inline-flex items-center gap-1',
                          col.align === 'right' && 'flex-row-reverse',
                          col.align === 'center' && 'justify-center'
                        )}
                      >
                        <span>{col.header}</span>
                        {isSortable && (
                          <span className="text-text-muted">
                            {isActive ? (
                              sortDir === 'asc' ? (
                                <ArrowUp className="h-3 w-3 text-accent" />
                              ) : (
                                <ArrowDown className="h-3 w-3 text-accent" />
                              )
                            ) : (
                              <ArrowUpDown className="h-3 w-3 opacity-50" />
                            )}
                          </span>
                        )}
                      </span>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-border/50">
              {sortedData.map((row, idx) => (
                <tr
                  key={rowKey(row, idx)}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  className={cn(
                    'odd:bg-bg-card/50 even:bg-bg-secondary/40 hover:bg-bg-hover transition-colors',
                    onRowClick && 'cursor-pointer'
                  )}
                >
                  {columns.map((col) => {
                    const tone = col.tone ? col.tone(row) : 'default';
                    return (
                      <td
                        key={col.key}
                        className={cn(
                          'px-3.5 py-2.5 whitespace-nowrap tabular-nums',
                          col.align === 'right' && 'text-right',
                          col.align === 'center' && 'text-center',
                          tone === 'profit' && 'text-profit font-semibold',
                          tone === 'loss' && 'text-loss font-semibold',
                          tone === 'warning' && 'text-warning font-medium',
                          tone === 'muted' && 'text-text-secondary',
                          tone === 'default' && 'text-text-primary'
                        )}
                      >
                        {col.render(row, idx)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
