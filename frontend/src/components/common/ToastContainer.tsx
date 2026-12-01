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
            <CheckCircle2 className="h-4 w-4 text-[#00d4aa] shrink-0" />
          ) : toast.variant === 'loss' ? (
            <XCircle className="h-4 w-4 text-[#ff6b6b] shrink-0" />
          ) : toast.variant === 'warning' ? (
            <AlertTriangle className="h-4 w-4 text-[#ffd93d] shrink-0" />
          ) : (
            <Info className="h-4 w-4 text-[#4ecdc4] shrink-0" />
          );

        const borderClass =
          toast.variant === 'profit'
            ? 'border-[#00d4aa]/45'
            : toast.variant === 'loss'
              ? 'border-[#ff6b6b]/45'
              : toast.variant === 'warning'
                ? 'border-[#ffd93d]/45'
                : 'border-[#4ecdc4]/45';

        return (
          <div
            key={toast.id}
            className={cn(
              'pointer-events-auto flex items-start gap-3 rounded-xl border bg-[#1a1f2e]/95 backdrop-blur-md p-3.5 shadow-2xl shadow-black/50 transition-all',
              borderClass
            )}
          >
            <div className="mt-0.5">{icon}</div>
            <div className="flex-1 min-w-0">
              <p className="text-xs font-semibold text-[#f8fafc]">{toast.title}</p>
              {toast.description && (
                <p className="mt-0.5 text-[11px] text-[#94a3b8] leading-relaxed break-words">
                  {toast.description}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => removeToast(toast.id)}
              aria-label="Dismiss notification"
              className="rounded p-0.5 text-[#64748b] hover:bg-[#242b3d] hover:text-[#f8fafc] transition-colors cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
