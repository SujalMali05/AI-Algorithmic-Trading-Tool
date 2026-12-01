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
  profit: 'bg-[#00d4aa]/15 text-[#00d4aa] border-[#00d4aa]/35',
  loss: 'bg-[#ff6b6b]/15 text-[#ff6b6b] border-[#ff6b6b]/35',
  warning: 'bg-[#ffd93d]/15 text-[#ffd93d] border-[#ffd93d]/35',
  accent: 'bg-[#4ecdc4]/15 text-[#4ecdc4] border-[#4ecdc4]/35',
  purple: 'bg-indigo-500/15 text-indigo-300 border-indigo-400/35',
  neutral: 'bg-[#242b3d] text-[#94a3b8] border-[#2d3748]',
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
              ? 'bg-[#00d4aa]'
              : resolvedVariant === 'loss'
                ? 'bg-[#ff6b6b]'
                : resolvedVariant === 'warning'
                  ? 'bg-[#ffd93d]'
                  : 'bg-[#4ecdc4]'
          )}
        />
      )}
      {icon}
      <span>{label}</span>
    </span>
  );
}
