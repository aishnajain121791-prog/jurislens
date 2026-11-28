import { useCallback, useMemo, useState, type ReactNode } from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import {
  ToastContext,
  type ToastItem,
  type ToastTone,
} from "../../hooks/useToast";

const TONE_STYLES: Record<ToastTone, { border: string; icon: ReactNode }> = {
  info: {
    border: "border-border-strong",
    icon: <Info className="h-4 w-4 text-accent" aria-hidden="true" />,
  },
  success: {
    border: "border-risk-low-border",
    icon: <CheckCircle2 className="h-4 w-4 text-risk-low" aria-hidden="true" />,
  },
  warning: {
    border: "border-risk-medium-border",
    icon: <AlertCircle className="h-4 w-4 text-risk-medium" aria-hidden="true" />,
  },
  error: {
    border: "border-risk-high-border",
    icon: <AlertCircle className="h-4 w-4 text-risk-high" aria-hidden="true" />,
  },
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const pushToast = useCallback(
    (toast: Omit<ToastItem, "id">) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      setToasts((prev) => [...prev, { ...toast, id }]);
      window.setTimeout(() => {
        dismissToast(id);
      }, 4500);
    },
    [dismissToast],
  );

  const value = useMemo(
    () => ({ pushToast, dismissToast }),
    [pushToast, dismissToast],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        aria-label="Notifications"
        className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0"
      >
        {toasts.map((toast) => {
          const style = TONE_STYLES[toast.tone];
          return (
            <div
              key={toast.id}
              role="status"
              className={`pointer-events-auto flex items-start gap-3 rounded-lg border bg-surface p-3.5 shadow-lg ${style.border}`}
            >
              <div className="mt-0.5 shrink-0">{style.icon}</div>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-ink-primary">{toast.title}</p>
                {toast.description ? (
                  <p className="mt-0.5 text-xs text-ink-secondary">
                    {toast.description}
                  </p>
                ) : null}
              </div>
              <button
                type="button"
                onClick={() => dismissToast(toast.id)}
                aria-label="Dismiss notification"
                className="rounded-sm p-1 text-ink-muted transition-colors hover:bg-elevated hover:text-ink-primary"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}
