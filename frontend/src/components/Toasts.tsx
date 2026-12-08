import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { Icon, type IconName } from "./Icons";

type ToastTone = "success" | "error" | "info";

export interface ToastAction {
  label: string;
  onClick: () => void;
}

interface ToastItem {
  id: number;
  tone: ToastTone;
  title?: string;
  message: string;
  action?: ToastAction;
}

interface ToastApi {
  success: (message: string, title?: string, action?: ToastAction) => void;
  error: (message: string, title?: string, action?: ToastAction) => void;
  info: (message: string, title?: string, action?: ToastAction) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

const TONE_ICON: Record<ToastTone, IconName> = {
  success: "check",
  error: "alert",
  info: "info",
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const counter = useRef(0);

  const remove = useCallback((id: number) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const push = useCallback(
    (tone: ToastTone, message: string, title?: string, action?: ToastAction) => {
      counter.current += 1;
      const id = counter.current;
      setToasts((current) => [
        ...current.slice(-3),
        { id, tone, message, title, action },
      ]);
      window.setTimeout(() => remove(id), action ? 9000 : tone === "error" ? 8000 : 5200);
    },
    [remove],
  );

  const api = useMemo<ToastApi>(
    () => ({
      success: (message, title, action) => push("success", message, title, action),
      error: (message, title, action) => push("error", message, title, action),
      info: (message, title, action) => push("info", message, title, action),
    }),
    [push],
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="toast-viewport" aria-live="polite">
        {toasts.map((toast) => (
          <div key={toast.id} className={`toast toast-${toast.tone}`} role="status">
            <span className="toast-icon">
              <Icon name={TONE_ICON[toast.tone]} size={17} />
            </span>
            <div className="toast-copy">
              {toast.title ? <strong>{toast.title}</strong> : null}
              <p>{toast.message}</p>
            </div>
            {toast.action ? (
              <button
                type="button"
                className="toast-action"
                onClick={() => {
                  toast.action?.onClick();
                  remove(toast.id);
                }}
              >
                {toast.action.label}
              </button>
            ) : null}
            <button
              type="button"
              className="toast-close"
              onClick={() => remove(toast.id)}
              aria-label="Dismiss notification"
            >
              <Icon name="x" size={14} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const context = useContext(ToastContext);
  if (!context) throw new Error("useToast must be used inside ToastProvider");
  return context;
}
