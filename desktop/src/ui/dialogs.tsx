import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

export type ConfirmTone = "default" | "danger";

export type ConfirmOptions = {
  title: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: ConfirmTone;
};

export type ToastTone = "info" | "success" | "warn" | "error";

export type ToastOptions = {
  title?: string;
  message: string;
  tone?: ToastTone;
  durationMs?: number;
};

type ConfirmState = ConfirmOptions & {
  resolve: (ok: boolean) => void;
};

type ToastItem = Required<Pick<ToastOptions, "message">> & {
  id: string;
  title?: string;
  tone: ToastTone;
  durationMs: number;
};

type DialogApi = {
  confirm: (options: ConfirmOptions) => Promise<boolean>;
  toast: (options: ToastOptions | string) => void;
};

const DialogContext = createContext<DialogApi | null>(null);

export function useDialogs(): DialogApi {
  const ctx = useContext(DialogContext);
  if (!ctx) {
    throw new Error("useDialogs must be used within DialogProvider");
  }
  return ctx;
}

export function DialogProvider({ children }: { children: ReactNode }) {
  const [confirmState, setConfirmState] = useState<ConfirmState | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const confirmRef = useRef<ConfirmState | null>(null);
  confirmRef.current = confirmState;

  const closeConfirm = useCallback((ok: boolean) => {
    const current = confirmRef.current;
    if (!current) return;
    setConfirmState(null);
    current.resolve(ok);
  }, []);

  const confirm = useCallback((options: ConfirmOptions) => {
    return new Promise<boolean>((resolve) => {
      setConfirmState({
        title: options.title,
        message: options.message,
        confirmLabel: options.confirmLabel ?? "Confirm",
        cancelLabel: options.cancelLabel ?? "Cancel",
        tone: options.tone ?? "default",
        resolve,
      });
    });
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const toast = useCallback((options: ToastOptions | string) => {
    const opts = typeof options === "string" ? { message: options } : options;
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    const item: ToastItem = {
      id,
      title: opts.title,
      message: opts.message,
      tone: opts.tone ?? "info",
      durationMs: opts.durationMs ?? 4200,
    };
    setToasts((prev) => [...prev.slice(-4), item]);
  }, []);

  const api = useMemo(() => ({ confirm, toast }), [confirm, toast]);

  useEffect(() => {
    if (!confirmState) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") {
        ev.preventDefault();
        closeConfirm(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [confirmState, closeConfirm]);

  return (
    <DialogContext.Provider value={api}>
      {children}
      {typeof document !== "undefined" &&
        createPortal(
          <>
            {confirmState && (
              <ConfirmModal state={confirmState} onClose={closeConfirm} />
            )}
            <ToastStack toasts={toasts} onDismiss={dismissToast} />
          </>,
          document.body,
        )}
    </DialogContext.Provider>
  );
}

function ConfirmModal({
  state,
  onClose,
}: {
  state: ConfirmState;
  onClose: (ok: boolean) => void;
}) {
  const titleId = useId();
  const messageId = useId();
  const confirmRef = useRef<HTMLButtonElement>(null);
  const tone = state.tone ?? "default";

  useEffect(() => {
    confirmRef.current?.focus();
  }, []);

  return (
    <div
      className="dlg-backdrop"
      role="presentation"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose(false);
      }}
    >
      <div
        className={`dlg-card ${tone === "danger" ? "danger" : ""}`}
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={messageId}
      >
        <div className={`dlg-mark ${tone === "danger" ? "danger" : ""}`} aria-hidden>
          {tone === "danger" ? "!" : "?"}
        </div>
        <div className="dlg-body">
          <h2 id={titleId} className="dlg-title">
            {state.title}
          </h2>
          <p id={messageId} className="dlg-message">
            {state.message}
          </p>
          <div className="dlg-actions">
            <button type="button" className="ghost" onClick={() => onClose(false)}>
              {state.cancelLabel ?? "Cancel"}
            </button>
            <button
              ref={confirmRef}
              type="button"
              className={tone === "danger" ? "cta danger-cta" : "cta"}
              onClick={() => onClose(true)}
            >
              {state.confirmLabel ?? "Confirm"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function ToastStack({
  toasts,
  onDismiss,
}: {
  toasts: ToastItem[];
  onDismiss: (id: string) => void;
}) {
  return (
    <div className="toast-stack" aria-live="polite" aria-relevant="additions">
      {toasts.map((t) => (
        <ToastCard key={t.id} item={t} onDismiss={onDismiss} />
      ))}
    </div>
  );
}

function ToastCard({ item, onDismiss }: { item: ToastItem; onDismiss: (id: string) => void }) {
  useEffect(() => {
    if (item.durationMs <= 0) return;
    const id = window.setTimeout(() => onDismiss(item.id), item.durationMs);
    return () => window.clearTimeout(id);
  }, [item.durationMs, item.id, onDismiss]);

  return (
    <div className={`toast-card tone-${item.tone}`} role="status">
      <div className="toast-copy">
        {item.title && <strong className="toast-title">{item.title}</strong>}
        <span className="toast-message">{item.message}</span>
      </div>
      <button
        type="button"
        className="toast-dismiss"
        aria-label="Dismiss"
        onClick={() => onDismiss(item.id)}
      >
        ×
      </button>
    </div>
  );
}
