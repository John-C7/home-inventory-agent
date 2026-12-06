import { ago, pct } from "../format";
import type { CheckedNotAt, Likely, LostView } from "../types";
import { ELSEWHERE, ruledOutPlaces } from "./answer";
import { placeWords } from "./copy";

/** Lost mode's words and choices (spec 033). Pure, so they're tested without a DOM (lost.test.ts). */

/** A place to look: from the order, a place like it, a hint, or one you picked. */
export interface Target {
  location: string;
  phrase: string;
  kind?: string | null;
  p?: number;
  cost_s?: number;
  source: "order" | "similar" | "hint" | "picked";
  /** why it's offered, for places like it and hints ("MacBook charger is here") */
  reason?: string;
  /** for a place it has been before: when */
  seen_at?: string | null;
}

/** Places this search, or the last day, ruled out. */
export function ruledOut(view: Pick<LostView, "order" | "stops">): Set<string> {
  const out = new Set(view.stops.map((s) => s.location));
  for (const r of view.order) if (r.checked_at) out.add(r.location);
  return out;
}

/** Where to look now: the place you picked, unless it's ruled out; else the first place in the order that isn't;
 * else the first place like it; else nothing (every place lastseen can think of was ruled out). */
export function nextStop(view: Pick<LostView, "order" | "stops" | "similar">, picked?: Target | null): Target | null {
  const out = ruledOut(view);
  if (picked && !out.has(picked.location)) return picked;
  const row = view.order.find((r) => !r.checked_at && !out.has(r.location));
  if (row) {
    return { location: row.location, phrase: row.phrase, kind: row.kind, p: row.p, cost_s: row.cost_s, source: "order", seen_at: row.seen_at };
  }
  const like = view.similar.find((s) => !out.has(s.location));
  return like ? { location: like.location, phrase: like.phrase, kind: like.kind, cost_s: like.cost_s, source: "similar", reason: like.reason } : null;
}

/** The places still to try after `current`, in order: the strip's numbered stops. */
export function stillToTry(view: Pick<LostView, "order" | "stops">, current: Target | null) {
  const out = ruledOut(view);
  return view.order.filter((r) => !r.checked_at && !out.has(r.location) && r.location !== current?.location);
}

/** "0:42", "12:05", "1:02:05": how long you've been looking. */
export function timerText(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  const two = (n: number) => String(n).padStart(2, "0");
  return h ? `${h}:${two(m)}:${two(sec)}` : `${m}:${two(sec)}`;
}

/** The timer for a screen reader, which shouldn't hear every second: "Looking for 2 minutes". */
export function timerLabel(ms: number): string {
  const min = Math.floor(Math.max(0, ms) / 60000);
  if (min < 1) return "Looking for less than a minute";
  if (min < 60) return `Looking for ${min} ${min === 1 ? "minute" : "minutes"}`;
  const h = Math.floor(min / 60);
  return `Looking for ${h} ${h === 1 ? "hour" : "hours"}${min % 60 ? ` ${min % 60} min` : ""}`;
}

export const stopsWords = (n: number) => (n === 1 ? "1 stop" : `${n} stops`);

/** How long a finished search took: "under a minute", "6 min", "1 h 5 min" (the commit body's words). */
export function durationWords(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000));
  if (s < 60) return "under a minute";
  const min = Math.round(s / 60);
  if (min < 60) return `${min} min`;
  return min % 60 ? `${Math.floor(min / 60)} h ${min % 60} min` : `${Math.floor(min / 60)} h`;
}

/** "Found Umbrella after 3 stops", "Found Umbrella in the first place you looked". */
export const foundToast = (name: string, stops: number) =>
  stops <= 1 ? `Found ${name} in the first place you looked` : `Found ${name} after ${stopsWords(stops)}`;

/** "Found Passport in your bag" for the finished screen. */
export const foundLine = (name: string, phrase: string | null | undefined, kind?: string | null) =>
  phrase ? `Found ${name} ${placeWords({ phrase, kind })}` : `Found ${name}`;

/** "Stopped looking for Passport. The 4 places you ruled out stay ruled out for a day." */
export const gaveUpToast = (name: string, places: number) =>
  `Stopped looking for ${name}. The ${places === 1 ? "place" : `${places} places`} you ruled out stay${places === 1 ? "s" : ""} ruled out for a day.`;

/** "Not in your bag. Next: Side table of the sofa, Living room" after a Not here. */
export function notHereToast(phrase: string, kind: string | null | undefined, next: Target | null): string {
  const where = placeWords({ phrase, kind });
  const not = `Not ${where}.`;
  return next ? `${not} Next: ${next.phrase}` : `${not} That was the last place lastseen knows.`;
}

/** A search time: "90 s", "4 min", "1 h", "1 h 30 min". */
export function costWords(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  if (s < 120) return `${s} s`;
  if (s < 3600) return `${Math.round(s / 60)} min`;
  const h = Math.floor(s / 3600), m = Math.round((s % 3600) / 60);
  return m ? `${h} h ${m} min` : `${h} h`;
}

/** The small line under the place to look: "41% · about 20 s to look", "had it there 3 d ago · about 30 s". */
export function stopMeta(t: Target, now = Date.now()): string {
  const parts: string[] = [];
  if (t.source === "order" && t.p && t.p >= 0.01) parts.push(`${pct(t.p)} likely`);
  else if (t.seen_at) parts.push(`it was here ${ago(t.seen_at, now)}`);
  if (t.reason) parts.push(t.reason);
  if (t.cost_s) parts.push(`about ${costWords(t.cost_s)} to look`);
  return parts.join(" · ");
}

/** The map's "Check: 1 … → 2 …" (spec 033): the search order without Somewhere else and places ruled out in the last
 * day, at most `limit`, each with its chance. */
export function mapOrder(item: { likely: Likely[]; search_order: string[]; checked_not_at?: CheckedNotAt[] },
  limit = 4, now = Date.now()): { location: string; phrase: string; p: number; n: number }[] {
  const out = ruledOutPlaces(item.checked_not_at ?? [], now);
  const byId = new Map(item.likely.map((l) => [l.location, l]));
  return item.search_order
    .filter((id) => id !== ELSEWHERE && !out.has(id) && byId.has(id))
    .slice(0, limit)
    .map((id, i) => ({ location: id, phrase: byId.get(id)!.phrase, p: byId.get(id)!.p, n: i + 1 }));
}
