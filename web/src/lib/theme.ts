/** Theme and the other per-browser settings (spec 027). Storage can throw (private windows, blocked site
 * data), so every read and write is guarded and the app falls back to following the system. */

export type Theme = "system" | "light" | "dark";

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export const THEME_KEY = "lastseen.theme";
// v2 (spec 049): git details are on unless you turn them off; the old key saved "off" for everyone on first load.
export const GIT_DETAILS_KEY = "lastseen.gitDetails.v2";

export function browserStorage(): StorageLike | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export function readPref(key: string, storage: StorageLike | null = browserStorage()): string | null {
  try {
    return storage?.getItem(key) ?? null;
  } catch {
    return null;
  }
}

/** True when it was stored. */
export function writePref(key: string, value: string, storage: StorageLike | null = browserStorage()): boolean {
  try {
    if (!storage) return false;
    storage.setItem(key, value);
    return true;
  } catch {
    return false;
  }
}

export function readTheme(storage: StorageLike | null = browserStorage()): Theme {
  const v = readPref(THEME_KEY, storage);
  return v === "light" || v === "dark" ? v : "system";
}

export function saveTheme(theme: Theme, storage: StorageLike | null = browserStorage()): boolean {
  return writePref(THEME_KEY, theme, storage);
}

/** `data-theme` on <html> pins light or dark; without it the system decides (tokens.css). */
export function applyTheme(theme: Theme, root: { dataset: DOMStringMap } = document.documentElement): void {
  if (theme === "light" || theme === "dark") root.dataset.theme = theme;
  else delete root.dataset.theme;
}

export function readFlag(key: string, storage: StorageLike | null = browserStorage(), fallback = false): boolean {
  const v = readPref(key, storage);
  return v === null ? fallback : v === "1";
}

export function saveFlag(key: string, on: boolean, storage: StorageLike | null = browserStorage()): boolean {
  return writePref(key, on ? "1" : "0", storage);
}
