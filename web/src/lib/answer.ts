import { ago } from "../format";
import type { CheckedNotAt, LastTouched, Likely } from "../types";

/** The answer card's words (spec 030). Pure, so they're tested (answer.test.ts). The locator's numbers are
 * shown as they are (locator.py is the owner's); what changes is which place the card leads with. */

/** A "not there" counts for this long: after a day, the place is worth another look. */
export const RULED_OUT_MS = 24 * 60 * 60 * 1000;
export const ELSEWHERE = "elsewhere";

export interface AnswerInput {
  likely: Likely[];
  search_order: string[];
  checked_not_at: CheckedNotAt[];
  last_seen: { location: string; at: string } | null;
}

export interface AnswerPlan {
  /** the place the card leads with: the likeliest one that isn't Somewhere else or ruled out */
  heading: Likely | null;
  /** the check that ruled out where it was last seen ("Not at Coat hooks, Hall") */
  lastRuledOut: CheckedNotAt | null;
  /** the place that gets "check first": the first in the search order not checked lately */
  checkFirst: string | null;
  /** the rest of the search order, then Somewhere else */
  nextToTry: Likely[];
  /** every real place it could be was checked lately */
  allRuledOut: boolean;
  /** places checked in the last 24 h, with when */
  ruledOut: Map<string, string>;
}

/** Places checked within RULED_OUT_MS of `now`, newest check per place. */
export function ruledOutPlaces(checks: CheckedNotAt[], now = Date.now()): Map<string, string> {
  const out = new Map<string, string>();
  for (const c of checks) {
    const t = new Date(c.at).getTime();
    if (now - t > RULED_OUT_MS) continue;
    const prev = out.get(c.location);
    if (!prev || new Date(prev).getTime() < t) out.set(c.location, c.at);
  }
  return out;
}

export function answerPlan(r: AnswerInput, now = Date.now()): AnswerPlan {
  const ruledOut = ruledOutPlaces(r.checked_not_at, now);
  const open = (id: string) => id !== ELSEWHERE && !ruledOut.has(id);
  const heading = r.likely.find((l) => open(l.location)) ?? null;
  const lastRuledOut = r.last_seen && ruledOut.has(r.last_seen.location)
    ? r.checked_not_at.find((c) => c.location === r.last_seen!.location) ?? null
    : null;
  const checkFirst = r.search_order.find(open) ?? null;
  const byId = new Map(r.likely.map((l) => [l.location, l]));
  const rest = r.search_order.filter((id) => open(id) && id !== heading?.location && byId.has(id)).map((id) => byId.get(id)!);
  const elsewhere = byId.get(ELSEWHERE);
  const nextToTry = elsewhere && !ruledOut.has(ELSEWHERE) ? [...rest, elsewhere] : rest;
  const real = r.likely.filter((l) => l.location !== ELSEWHERE);
  const allRuledOut = real.length > 0 && real.every((l) => ruledOut.has(l.location));
  return { heading, lastRuledOut, checkFirst, nextToTry, allRuledOut, ruledOut };
}

const startOfDay = (t: number) => { const d = new Date(t); d.setHours(0, 0, 0, 0); return d.getTime(); };

/** "today", "yesterday", or "3 d ago": a calendar day for a use, which has no time that matters. */
export function dayWords(iso: string, now = Date.now()): string {
  const days = Math.round((startOfDay(now) - startOfDay(new Date(iso).getTime())) / 86400000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  return ago(iso, now);
}

/** "worn yesterday", "used today". */
export function touchedWords(t: LastTouched, now = Date.now()): string {
  return `${t.kind} ${dayWords(t.at, now)}`;
}

/** "Last seen 21 d ago · worn yesterday": the sighting and, when it's newer, the use (spec 030). */
export function seenLine(lastSeenAt: string | null | undefined, touched: LastTouched | null | undefined, now = Date.now()): string {
  const seen = lastSeenAt ? `Last seen ${ago(lastSeenAt, now)}` : "Not seen yet";
  return touched ? `${seen} · ${touchedWords(touched, now)}` : seen;
}

/** The newer of the last sighting and the last use, for sorting "Last seen" (ms, or null). */
export function touchedAt(item: { last_seen: { at: string } | null; last_touched?: LastTouched | null }): number | null {
  const times = [item.last_seen?.at, item.last_touched?.at].filter(Boolean).map((t) => new Date(t!).getTime());
  return times.length ? Math.max(...times) : null;
}

/** "you checked just now", "you checked 2 h ago". */
export const checkedWords = (at: string, now = Date.now()) => `you checked ${ago(at, now)}`;

/** The card's words as one sentence, for its accessible description: the same place the card leads with
 * and the same "Not at …" (the API's `answer` keeps saying where it was last seen, for other clients). */
export function answerSentence(r: {
  location: { id: string; phrase: string } | null;
  last_seen: { at: string } | null;
  last_touched?: LastTouched | null;
}, plan: AnswerPlan, now = Date.now()): string {
  if (!r.last_seen || !r.location) return "Not seen yet.";
  const parts: string[] = [];
  const atLast = !!plan.heading && plan.heading.location === r.location.id;
  if (plan.allRuledOut) parts.push("Not where it usually is: you checked every place it could be in the last day");
  else if (plan.heading) parts.push(`${atLast ? "Location" : "Most likely"}: ${plan.heading.phrase}`);
  else parts.push(`Location: ${r.location.phrase}`);
  if (plan.lastRuledOut) parts.push(`Not at ${plan.lastRuledOut.phrase} (${checkedWords(plan.lastRuledOut.at, now)})`);
  const where = atLast || (!plan.heading && !plan.allRuledOut) ? "" : ` at ${r.location.phrase}`;
  parts.push(`Last seen ${ago(r.last_seen.at, now)}${where}${r.last_touched ? `, ${touchedWords(r.last_touched, now)}` : ""}`);
  return `${parts.join(". ")}.`;
}
