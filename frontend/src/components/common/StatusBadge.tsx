import type { ReactNode } from 'react';
import { cn, inferStatusBadgeVariant, type BadgeVariant } from '../../lib/utils';

export type { BadgeVariant };

interface StatusBadgeProps {
  label: string;
  variant?: BadgeVariant;
  icon?: ReactNode;
  pulse?: boolean;
  size?: 'xs' | 'sm';
  className?: string;
}

const VARIANT_CLASSES: Record<BadgeVariant, string> = {
  profit: 'bg-profit/15 text-profit border-profit/35',
  loss: 'bg-loss/15 text-loss border-loss/35',
  warning: 'bg-warning/15 text-warning border-warning/35',
  accent: 'bg-accent/15 text-accent border-accent/35',
  purple: 'bg-indigo-500/12 text-indigo-700 dark:text-indigo-300 border-indigo-500/35 dark:border-indigo-400/35',
  neutral: 'bg-bg-hover text-text-secondary border-border',
};

export function StatusBadge({
  label,
  variant,
  icon,
  pulse = false,
  size = 'xs',
  className,
}: StatusBadgeProps) {
  const resolvedVariant = variant ?? inferStatusBadgeVariant(label);

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border font-semibold tracking-wide whitespace-nowrap transition-colors',
        size === 'xs' ? 'px-2.5 py-0.5 text-[11px]' : 'px-3 py-1 text-xs',
        VARIANT_CLASSES[resolvedVariant],
        className
      )}
    >
      {pulse && (
        <span
          className={cn(
            'h-1.5 w-1.5 rounded-full animate-pulse',
            resolvedVariant === 'profit'
              ? 'bg-profit'
              : resolvedVariant === 'loss'
                ? 'bg-loss'
                : resolvedVariant === 'warning'
                  ? 'bg-warning'
                  : 'bg-accent'
          )}
        />
      )}
      {icon}
      <span>{label}</span>
    </span>
  );
}
