import type { ReactNode } from 'react';
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react';
import { cn, formatCurrency } from '../../lib/utils';

export interface KPICardProps {
  title: string;
  value: string | number;
  isCurrency?: boolean;
  showPlus?: boolean;
  subtitle?: string;
  trend?: {
    label: string;
    direction: 'up' | 'down' | 'neutral';
  };
  icon?: ReactNode;
  accent?: 'profit' | 'loss' | 'accent' | 'warning' | 'neutral';
  loading?: boolean;
  className?: string;
}

const ACCENT_ICON_BG: Record<NonNullable<KPICardProps['accent']>, string> = {
  profit: 'bg-[#00d4aa]/12 text-[#00d4aa] border-[#00d4aa]/25',
  loss: 'bg-[#ff6b6b]/12 text-[#ff6b6b] border-[#ff6b6b]/25',
  accent: 'bg-[#4ecdc4]/12 text-[#4ecdc4] border-[#4ecdc4]/25',
  warning: 'bg-[#ffd93d]/12 text-[#ffd93d] border-[#ffd93d]/25',
  neutral: 'bg-[#242b3d] text-[#94a3b8] border-[#2d3748]',
};

export function KPICard({
  title,
  value,
  isCurrency = false,
  showPlus = false,
  subtitle,
  trend,
  icon,
  accent = 'accent',
  loading = false,
  className,
}: KPICardProps) {
  if (loading) {
    return (
      <div
        className={cn(
          'rounded-xl border border-[#2d3748] bg-[#1a1f2e] p-4 shadow-lg',
          className
        )}
      >
        <div className="flex items-center justify-between mb-3">
          <div className="skeleton h-3.5 w-24 rounded" />
          <div className="skeleton h-8 w-8 rounded-lg" />
        </div>
        <div className="skeleton h-7 w-32 rounded mb-2" />
        <div className="skeleton h-3 w-28 rounded" />
      </div>
    );
  }

  const formattedValue =
    typeof value === 'number' && isCurrency ? formatCurrency(value, showPlus) : String(value);

  const valueColorClass =
    accent === 'profit'
      ? 'text-[#00d4aa]'
      : accent === 'loss'
        ? 'text-[#ff6b6b]'
        : 'text-[#f8fafc]';

  return (
    <div
      className={cn(
        'group rounded-xl border border-[#2d3748] bg-[#1a1f2e] p-4 transition-all duration-200 hover:border-[#4ecdc4]/45 hover:bg-[#1e2436] shadow-lg shadow-black/20',
        className
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium uppercase tracking-wider text-[#94a3b8]">
          {title}
        </span>
        {icon && (
          <div
            className={cn(
              'flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border transition-transform duration-200 group-hover:scale-105',
              ACCENT_ICON_BG[accent]
            )}
          >
            {icon}
          </div>
        )}
      </div>

      <div className={cn('mt-2 text-lg xl:text-xl font-bold tracking-tight tabular-nums whitespace-nowrap', valueColorClass)}>
        {formattedValue}
      </div>

      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        {trend ? (
          <span
            className={cn(
              'inline-flex items-center gap-1 font-semibold tabular-nums',
              trend.direction === 'up'
                ? 'text-[#00d4aa]'
                : trend.direction === 'down'
                  ? 'text-[#ff6b6b]'
                  : 'text-[#94a3b8]'
            )}
          >
            {trend.direction === 'up' && <ArrowUpRight className="h-3.5 w-3.5" />}
            {trend.direction === 'down' && <ArrowDownRight className="h-3.5 w-3.5" />}
            {trend.direction === 'neutral' && <Minus className="h-3.5 w-3.5" />}
            {trend.label}
          </span>
        ) : (
          <span />
        )}
        {subtitle && (
          <span className="text-[#94a3b8] truncate max-w-full tabular-nums">{subtitle}</span>
        )}
      </div>
    </div>
  );
}
