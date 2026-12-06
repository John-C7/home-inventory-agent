import { createContext } from "react";

/** Scoped refresh (spec 027): a write says what it touched, and only the data that depends on that
 * is fetched again. A write that names no scope refreshes everything, as before. */

export const SCOPES = ["items", "places", "categories", "uses", "events", "lists"] as const;
export type Scope = (typeof SCOPES)[number];
export type Counters = Record<Scope, number>;

export const ZERO: Counters = { items: 0, places: 0, categories: 0, uses: 0, events: 0, lists: 0 };

export function bump(c: Counters, scopes?: readonly Scope[]): Counters {
  const next = { ...c };
  for (const s of scopes?.length ? scopes : SCOPES) next[s] += 1;
  return next;
}

/** Changes exactly when one of `scopes` (every scope when "all") was bumped. */
export function refreshKey(c: Counters, scopes: readonly Scope[] | "all"): string {
  return (scopes === "all" ? SCOPES : scopes).map((s) => c[s]).join(".");
}

export const RefreshCtx = createContext<Counters>(ZERO);
