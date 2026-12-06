import { useEffect, useState } from "react";

/** Hash routing (spec 027): `#/path?k=v`. A real navigation (a link, Back) remounts the page; `setParam`
 * only rewrites the address, so a tab switch can be bookmarked without losing what's on screen. */

export interface Route {
  hash: string;
  path: string;
  params: URLSearchParams;
  /** +1 on every navigation: pages are keyed by it */
  nav: number;
  /** where to scroll after this navigation: a saved position on Back, else null (the top) */
  restore: number | null;
}

export function parseHash(hash: string): { path: string; params: URLSearchParams } {
  const [path, query] = (hash || "#/").split("?");
  return { path: path || "#/", params: new URLSearchParams(query ?? "") };
}

/** Remembers the scroll position of every history entry this tab has shown. Entries are told apart by
 * an index stamped into `history.state`, so Back finds its position and a new page starts at the top. */
export class ScrollMemory {
  private positions = new Map<number, number>();
  private counter: number;
  current: number;
  /** the earliest entry this tab has shown: what's before it may not be lastseen */
  private lowest: number | null = null;

  constructor(seed = Date.now()) {
    this.counter = seed;
    this.current = seed;
  }

  /** True when the entry before this one is a lastseen page, so `history.back()` stays in the app
   * (spec 029: "← Back" vs "← Items"). Entries are numbered in the order they were made. */
  canGoBack(): boolean {
    return this.lowest !== null && this.current > this.lowest;
  }

  private seen(idx: number) {
    this.lowest = this.lowest === null ? idx : Math.min(this.lowest, idx);
  }

  save(y: number) {
    this.positions.set(this.current, y);
  }

  /** `stateIdx` is the index found in the entry's history.state, if any. */
  arrive(stateIdx: unknown): { idx: number; restore: number | null } {
    if (typeof stateIdx === "number") {
      this.current = stateIdx;
      this.seen(stateIdx);
      return { idx: stateIdx, restore: this.positions.get(stateIdx) ?? null };
    }
    this.counter += 1;
    this.current = this.counter;
    this.seen(this.counter);
    return { idx: this.counter, restore: null };
  }
}

const IDX = "lsIdx";
/** Marks a history entry `pushParam` made, so closing the sheet can go Back to the entry before it. */
const SOFT = "lsSoft";
/** The address `pushParam` left, so closing can tell whether Back would undo more than the sheet. */
const FROM = "lsFrom";
const ROUTE_EVENT = "lastseen:route";

/** Params that only open or close something on the page (the map's place sheet, spec 031). When nothing
 * but these changes on the same page the change is soft: the page keeps what's on screen (its zoom, its
 * unsaved edits) instead of remounting. */
export const SOFT_PARAMS = ["place"];

export function softChange(from: string, to: string, soft: readonly string[] = SOFT_PARAMS): boolean {
  if (from === to) return false;
  const a = parseHash(from), b = parseHash(to);
  if (a.path !== b.path) return false;
  let changed = false;
  for (const k of new Set([...a.params.keys(), ...b.params.keys()])) {
    if (a.params.getAll(k).join("\u0000") === b.params.getAll(k).join("\u0000")) continue;
    if (!soft.includes(k)) return false;
    changed = true;
  }
  return changed;
}

/** The address the router last acted on. `setParam` keeps it current, so a later soft change compares
 * against what's really in the address bar. */
let knownHash = typeof location === "undefined" ? "#/" : location.hash || "#/";

export const scrollMemory = new ScrollMemory();
/** True when Back goes to another lastseen page of this tab (not out of the app, and not past the page
 * it was opened on: a link straight to a thing, then Back and Forward, still shows "← Items"). */
export const cameFromApp = () => scrollMemory.canGoBack();
const stateIdx = () => (history.state as Record<string, unknown> | null)?.[IDX];
const stamp = (idx: number) => history.replaceState({ ...(history.state ?? {}), [IDX]: idx }, "");

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => {
    const first = scrollMemory.arrive(stateIdx());
    stamp(first.idx);
    return { hash: location.hash || "#/", ...parseHash(location.hash), nav: 0, restore: null };
  });

  useEffect(() => {
    try { history.scrollRestoration = "manual"; } catch { /* old browsers: the browser restores */ }
    knownHash = location.hash || "#/";
    let frame = 0;
    const onScroll = () => {
      if (frame) return;
      frame = requestAnimationFrame(() => { frame = 0; scrollMemory.save(window.scrollY); });
    };
    // Back fires popstate and hashchange for the same move; only the first one counts.
    const onHash = () => {
      const hash = location.hash || "#/";
      if (hash === knownHash) return;
      const soft = softChange(knownHash, hash);
      knownHash = hash;
      const next = scrollMemory.arrive(stateIdx());
      stamp(next.idx);
      setRoute((r) => soft ? { ...r, hash, ...parseHash(hash) }
        : { hash, ...parseHash(hash), nav: r.nav + 1, restore: next.restore });
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("hashchange", onHash);
    window.addEventListener("popstate", onHash);
    window.addEventListener(ROUTE_EVENT, onHash);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("popstate", onHash);
      window.removeEventListener(ROUTE_EVENT, onHash);
    };
  }, []);
  return route;
}

function withParam(key: string, value: string | null | undefined): string {
  const { path, params } = parseHash(location.hash);
  if (value === null || value === undefined || value === "") params.delete(key);
  else params.set(key, value);
  const q = params.toString();
  return `${location.pathname}${location.search}${path}${q ? `?${q}` : ""}`;
}

/** Rewrite one query parameter of the current page without a navigation (no remount, no history entry). */
export function setParam(key: string, value: string | null | undefined) {
  history.replaceState(history.state, "", withParam(key, value));
  knownHash = location.hash || "#/";
}

/** A soft param (`SOFT_PARAMS`) in a new history entry, so Back takes it away again: opening the map's place
 * sheet. The route's params follow; the page isn't remounted. */
export function pushParam(key: string, value: string | null | undefined) {
  history.pushState({ [SOFT]: true, [FROM]: location.hash || "#/" }, "", withParam(key, value));
  window.dispatchEvent(new Event(ROUTE_EVENT));
}

/** A soft param changed in place (another place in the open sheet), with the route's params following. */
export function replaceParam(key: string, value: string | null | undefined) {
  history.replaceState(history.state, "", withParam(key, value));
  window.dispatchEvent(new Event(ROUTE_EVENT));
}

/** True when this history entry was made by `pushParam` and Back would take away only `key`: after a tab
 * or a "Where's…" change (`setParam`), Back would also undo that, so the caller drops `key` in place instead. */
export function pushedHere(key = "place"): boolean {
  const st = history.state as Record<string, unknown> | null;
  return !!st?.[SOFT] && typeof st[FROM] === "string" && sameWithout(location.hash || "#/", st[FROM] as string, key);
}

/** Two addresses that are the same page with the same params, apart from `key`. */
export function sameWithout(a: string, b: string, key: string): boolean {
  const pa = parseHash(a), pb = parseHash(b);
  pa.params.delete(key);
  pb.params.delete(key);
  pa.params.sort();
  pb.params.sort();
  return pa.path === pb.path && pa.params.toString() === pb.params.toString();
}

/** "House keys · lastseen". `skip` lets a component that is sometimes a page and sometimes a panel
 * (PlaceView) leave the title alone when it's a panel. */
export function useTitle(name: string | null | undefined, skip = false) {
  useEffect(() => {
    if (skip) return;
    document.title = name ? `${name} · lastseen` : "lastseen";
  }, [name, skip]);
}

/** Retry `fn` every frame until it returns true, for up to `ms` (data arrives after the route renders).
 * Stops early when the person scrolls or types. Returns a cancel function. */
function untilDone(fn: () => boolean, ms = 1500): () => void {
  const start = performance.now();
  let frame = 0;
  let stopped = false;
  const stop = () => {
    stopped = true;
    cancelAnimationFrame(frame);
    window.removeEventListener("wheel", stop);
    window.removeEventListener("touchstart", stop);
    window.removeEventListener("keydown", stop);
  };
  const step = () => {
    if (stopped) return;
    if (fn() || performance.now() - start > ms) return stop();
    frame = requestAnimationFrame(step);
  };
  window.addEventListener("wheel", stop, { passive: true });
  window.addEventListener("touchstart", stop, { passive: true });
  window.addEventListener("keydown", stop);
  frame = requestAnimationFrame(step);
  return stop;
}

/** After a navigation: Back restores the old scroll position; a new page starts at the top with focus on
 * its heading, unless the page put the cursor in a field itself (Find, Today). */
export function useNavigationEffects(route: Route) {
  useEffect(() => {
    if (route.nav === 0) return;
    if (route.restore !== null) {
      const y = route.restore;
      return untilDone(() => {
        const max = document.documentElement.scrollHeight - window.innerHeight;
        window.scrollTo(0, Math.min(y, Math.max(0, max)));
        return max >= y;
      });
    }
    window.scrollTo(0, 0);
    return untilDone(() => {
      const active = document.activeElement;
      if (active instanceof HTMLElement && active.closest("main") && active.matches("input, textarea, select")) return true;
      const h1 = document.querySelector<HTMLElement>("main h1");
      if (!h1) return false;
      if (!h1.hasAttribute("tabindex")) h1.tabIndex = -1;
      h1.focus({ preventScroll: true });
      return true;
    });
  }, [route.nav, route.restore]);
}
