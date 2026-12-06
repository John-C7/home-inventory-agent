import { useCallback, useEffect, useRef, useState } from "react";
import {
  dismiss, emptyToasts, expire, newestUndo, nextExpiry, pause, push, resume, type Toast, type ToastInput, type ToastState,
} from "../lib/toastQueue";
import { Icon } from "./ui/Icon";

/** The toast queue in React (spec 027): the rules live in lib/toastQueue.ts; this owns one timer. */
export function useToasts() {
  const [state, setState] = useState<ToastState>(emptyToasts);
  const stateRef = useRef(state);
  stateRef.current = state;

  useEffect(() => {
    const ms = nextExpiry(state, Date.now());
    if (ms === null) return;
    const t = window.setTimeout(() => setState((s) => expire(s, Date.now())), ms + 20);
    return () => window.clearTimeout(t);
  }, [state]);

  const add = useCallback((input: ToastInput) => setState((s) => push(s, input, Date.now())), []);
  const close = useCallback((id: number) => setState((s) => dismiss(s, id)), []);
  const hold = useCallback((id: number) => setState((s) => pause(s, id, Date.now())), []);
  const release = useCallback((id: number) => setState((s) => resume(s, id, Date.now())), []);
  /** Run a toast's action once: it closes first, so a second press can't run it again. */
  const act = useCallback((t: Toast) => {
    setState((s) => dismiss(s, t.id));
    void t.action?.run();
  }, []);
  /** Ctrl/⌘+Z: the newest toast whose action is Undo. True when there was one. */
  const undoNewest = useCallback(() => {
    const t = newestUndo(stateRef.current);
    if (!t) return false;
    act(t);
    return true;
  }, [act]);
  return { state, add, close, hold, release, act, undoNewest };
}

type ToastApi = ReturnType<typeof useToasts>;

function ToastView({ t, api }: { t: Toast; api: ToastApi }) {
  return (
    <div className="toast" data-kind={t.kind}
      onMouseEnter={() => api.hold(t.id)} onMouseLeave={() => api.release(t.id)}
      onFocus={() => api.hold(t.id)}
      onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) api.release(t.id); }}>
      {t.kind === "error" && <Icon name="alert" size="sm" />}
      <span className="toast-text">{t.text}</span>
      {t.action && (
        <button type="button" className="toast-action" onClick={() => api.act(t)}>
          {t.action.label === "Undo" && <Icon name="undo" size="sm" />} {t.action.label}
        </button>
      )}
      <button type="button" className="icon-btn" aria-label="Close this message" title="Close" onClick={() => api.close(t.id)}>
        <Icon name="close" size="sm" />
      </button>
    </div>
  );
}

/** Two live regions: saves are announced politely, failures at once. */
export function Toasts({ api }: { api: ToastApi }) {
  const ok = api.state.toasts.filter((t) => t.kind !== "error");
  const errors = api.state.toasts.filter((t) => t.kind === "error");
  return (
    <div className="toasts">
      <div role="status" aria-live="polite">{ok.map((t) => <ToastView key={t.id} t={t} api={api} />)}</div>
      <div role="alert" aria-live="assertive">{errors.map((t) => <ToastView key={t.id} t={t} api={api} />)}</div>
    </div>
  );
}
