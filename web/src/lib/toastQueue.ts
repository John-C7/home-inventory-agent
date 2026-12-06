/** The toast queue as plain data (spec 027). The component only renders it and sets one timer for the
 * next expiry, so the rules (how long, when to pause, what Ctrl/⌘+Z undoes) are testable without a DOM. */

export type ToastKind = "ok" | "error";

export interface ToastAction {
  label: string;
  run: () => unknown;
}

export interface ToastInput {
  text: string;
  kind?: ToastKind;
  action?: ToastAction;
  /** ms; null keeps it until it is dismissed */
  duration?: number | null;
}

export interface Toast {
  id: number;
  text: string;
  kind: ToastKind;
  action?: ToastAction;
  duration: number | null;
  /** ms left when paused; while running it is the ms left at `since` */
  remaining: number | null;
  /** when the countdown (re)started; null while paused or sticky */
  since: number | null;
}

export interface ToastState {
  toasts: Toast[];
  nextId: number;
}

export const WITH_ACTION_MS = 8000;
export const PLAIN_MS = 4000;
export const ERROR_MS = 8000;
export const MAX_TOASTS = 4;

export const emptyToasts: ToastState = { toasts: [], nextId: 1 };

/** 8 s with an action, 4 s without; an error is 8 s, and an error you can act on (Try again) stays. */
export function durationFor(input: ToastInput): number | null {
  if (input.duration !== undefined) return input.duration;
  if (input.kind === "error") return input.action ? null : ERROR_MS;
  return input.action ? WITH_ACTION_MS : PLAIN_MS;
}

export function push(state: ToastState, input: ToastInput, now: number): ToastState {
  const duration = durationFor(input);
  const toast: Toast = {
    id: state.nextId, text: input.text, kind: input.kind ?? "ok", action: input.action,
    duration, remaining: duration, since: duration === null ? null : now,
  };
  const toasts = [...state.toasts, toast];
  return { toasts: toasts.slice(Math.max(0, toasts.length - MAX_TOASTS)), nextId: state.nextId + 1 };
}

export function dismiss(state: ToastState, id: number): ToastState {
  return { ...state, toasts: state.toasts.filter((t) => t.id !== id) };
}

/** ms left before `t` expires; null for a sticky toast. */
export function remainingMs(t: Toast, now: number): number | null {
  if (t.remaining === null) return null;
  return t.since === null ? t.remaining : t.remaining - (now - t.since);
}

export function pause(state: ToastState, id: number, now: number): ToastState {
  return {
    ...state,
    toasts: state.toasts.map((t) => (t.id === id && t.since !== null ? { ...t, remaining: remainingMs(t, now), since: null } : t)),
  };
}

export function resume(state: ToastState, id: number, now: number): ToastState {
  return {
    ...state,
    toasts: state.toasts.map((t) => (t.id === id && t.since === null && t.remaining !== null ? { ...t, since: now } : t)),
  };
}

/** Drops every toast whose time is up. */
export function expire(state: ToastState, now: number): ToastState {
  const toasts = state.toasts.filter((t) => {
    const left = remainingMs(t, now);
    return left === null || t.since === null || left > 0;
  });
  return toasts.length === state.toasts.length ? state : { ...state, toasts };
}

/** ms until the next running toast expires, or null when nothing is counting down. */
export function nextExpiry(state: ToastState, now: number): number | null {
  let next: number | null = null;
  for (const t of state.toasts) {
    if (t.since === null) continue;
    const left = remainingMs(t, now);
    if (left !== null && (next === null || left < next)) next = left;
  }
  return next === null ? null : Math.max(0, next);
}

/** The toast Ctrl/⌘+Z acts on: the newest one whose action is "Undo". */
export function newestUndo(state: ToastState): Toast | undefined {
  return [...state.toasts].reverse().find((t) => t.action?.label === "Undo");
}
