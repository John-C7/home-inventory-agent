/** Keyboard shortcuts as a pure matcher (spec 027). Single keys never fire while you're typing in a field,
 * or while a dialog is open; Ctrl/⌘+K works everywhere. */

export type ShortcutAction =
  | "search" | "log" | "new" | "help" | "palette" | "undo"
  | "go:find" | "go:today" | "go:items" | "go:map";

export interface KeyLike {
  key: string;
  ctrlKey?: boolean;
  metaKey?: boolean;
  altKey?: boolean;
  shiftKey?: boolean;
  repeat?: boolean;
  target?: unknown;
}

export interface ShortcutState {
  /** when `g` was pressed, for the two-key "go" shortcuts */
  g: number | null;
}

export const GO_WINDOW_MS = 1000;
export const noShortcut: ShortcutState = { g: null };

const GO: Record<string, ShortcutAction> = { f: "go:find", t: "go:today", i: "go:items", m: "go:map" };
const SINGLE: Record<string, ShortcutAction> = { "/": "search", l: "log", n: "new", "?": "help" };

/** Inputs, text areas, selects and anything editable. Duck-typed so it can be tested without a DOM. */
export function isTypingTarget(target: unknown): boolean {
  if (!target || typeof target !== "object") return false;
  const t = target as { tagName?: string; isContentEditable?: boolean; type?: string };
  const tag = (t.tagName ?? "").toUpperCase();
  if (tag === "TEXTAREA" || tag === "SELECT") return true;
  if (tag === "INPUT") return !["checkbox", "radio", "button", "submit", "reset", "range", "color", "file"].includes((t.type ?? "text").toLowerCase());
  return !!t.isContentEditable;
}

export function matchShortcut(e: KeyLike, state: ShortcutState, now: number, opts: { modal?: boolean } = {}):
  { action: ShortcutAction | null; state: ShortcutState } {
  const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  const mod = !!(e.ctrlKey || e.metaKey);
  if (mod && !e.altKey && key === "k") return { action: "palette", state: noShortcut };
  const typing = isTypingTarget(e.target);
  if (mod && !e.altKey && !e.shiftKey && key === "z") {
    return { action: typing || opts.modal ? null : "undo", state: noShortcut };
  }
  if (mod || e.altKey || e.repeat || typing || opts.modal) return { action: null, state: noShortcut };

  if (state.g !== null && now - state.g <= GO_WINDOW_MS && GO[key]) return { action: GO[key], state: noShortcut };
  if (key === "g") return { action: null, state: { g: now } };
  const single = e.key === "?" ? "help" : SINGLE[key];
  return { action: single ?? null, state: noShortcut };
}

/** For the "?" sheet and the menu hints. */
export const SHORTCUT_LIST: { keys: string[]; label: string }[] = [
  { keys: ["Ctrl/⌘", "K"], label: "Search, log or go anywhere" },
  { keys: ["/"], label: "Find something" },
  { keys: ["L"], label: "Log where something is" },
  { keys: ["N"], label: "Add a new item" },
  { keys: ["G", "F"], label: "Go to Find" },
  { keys: ["G", "T"], label: "Go to Today" },
  { keys: ["G", "I"], label: "Go to Items" },
  { keys: ["G", "M"], label: "Go to Map" },
  { keys: ["Ctrl/⌘", "Z"], label: "Undo the last change you can undo" },
  { keys: ["?"], label: "Show these shortcuts" },
  { keys: ["Esc"], label: "Close a dialog or sheet" },
];
