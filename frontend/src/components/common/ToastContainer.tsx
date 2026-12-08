import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react';
import { useStore } from '../../store/useStore';
import { cn } from '../../lib/utils';

export function ToastContainer() {
  const toasts = useStore((s) => s.toasts);
  const removeToast = useStore((s) => s.removeToast);

  if (toasts.length === 0) return null;

  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2.5 w-full max-w-sm px-4 sm:px-0 pointer-events-none">
      {toasts.map((toast) => {
        const icon =
          toast.variant === 'profit' ? (
            <CheckCircle2 className="h-4 w-4 text-profit shrink-0" />
          ) : toast.variant === 'loss' ? (
            <XCircle className="h-4 w-4 text-loss shrink-0" />
          ) : toast.variant === 'warning' ? (
            <AlertTriangle className="h-4 w-4 text-warning shrink-0" />
          ) : (
            <Info className="h-4 w-4 text-accent shrink-0" />
          );

        const borderClass =
          toast.variant === 'profit'
            ? 'border-profit/45'
            : toast.variant === 'loss'
              ? 'border-loss/45'
              : toast.variant === 'warning'
                ? 'border-warning/45'
                : 'border-accent/45';

        return (
          <div
            key={toast.id}
            className={cn(
              'pointer-events-auto flex items-start gap-3 rounded-xl border bg-bg-card/95 backdrop-blur-md p-3.5 shadow-xl shadow-black/15 dark:shadow-black/50 transition-all',
              borderClass
            )}
          >
            <div className="mt-0.5">{icon}</div>
            <div className="flex-1 min-w-0">
              <p className="text-xs font-semibold text-text-primary">{toast.title}</p>
              {toast.description && (
                <p className="mt-0.5 text-[11px] text-text-secondary leading-relaxed break-words">
                  {toast.description}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => removeToast(toast.id)}
              aria-label="Dismiss notification"
              className="rounded p-0.5 text-text-muted hover:bg-bg-hover hover:text-text-primary transition-colors cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
