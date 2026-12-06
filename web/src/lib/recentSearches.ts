/** The last few searches on Find (spec 030), a per-viewer convenience: kept in this browser only, and
 * every read and write survives a browser that refuses storage (a private window, blocked site data). */

export const RECENT_SEARCHES_KEY = "lastseen.recentSearches";
export const MAX_RECENT_SEARCHES = 5;

type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;

const tidy = (q: string) => q.trim().replace(/\s+/g, " ");

/** `q` first, then the earlier ones without it (ignoring case and spacing), at most MAX_RECENT_SEARCHES. */
export function remember(list: string[], q: string): string[] {
  const next = tidy(q);
  if (!next) return list;
  const key = next.toLowerCase();
  return [next, ...list.filter((x) => tidy(x).toLowerCase() !== key)].slice(0, MAX_RECENT_SEARCHES);
}

function storage(): Store | null {
  try {
    return typeof localStorage === "undefined" ? null : localStorage;
  } catch {
    return null;
  }
}

export function loadRecent(store: Store | null = storage()): string[] {
  try {
    const raw = store?.getItem(RECENT_SEARCHES_KEY);
    const list: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(list) ? list.filter((x): x is string => typeof x === "string" && !!tidy(x)).slice(0, MAX_RECENT_SEARCHES) : [];
  } catch {
    return [];
  }
}

/** Remember `q` and return the new list (the list is still right when storing it fails). */
export function saveRecent(q: string, store: Store | null = storage()): string[] {
  const list = remember(loadRecent(store), q);
  try {
    store?.setItem(RECENT_SEARCHES_KEY, JSON.stringify(list));
  } catch {
    /* storage refused: the list lives for this page only */
  }
  return list;
}

export function clearRecent(store: Store | null = storage()): void {
  try {
    store?.removeItem(RECENT_SEARCHES_KEY);
  } catch {
    /* nothing to forget */
  }
}
