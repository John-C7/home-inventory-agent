/** Words and small decisions for routines, trips and the leaving guard (spec 032). Pure, so they're tested. */
import type { EventSuggestions, Missing, OpenEvent, Routine, RunPreview } from "../types";
import { namesLine } from "./copy";

type Store = Pick<Storage, "getItem" | "setItem">;

/** After this many hours the Out card turns amber: "Still out from Gym (20 h)". */
export const LATE_HOURS = 12;
/** The wardrobe nudge waits until this hour. */
export const NUDGE_HOUR = 10;
export const DISMISSED_TRIPS_KEY = "lastseen.tripsStayThere";
export const NUDGE_KEY = "lastseen.wearNudgeHidden";

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);

/** "3 weeks in a row · usually Tue, Thu". Encouraging, never a reproach: a gap just isn't mentioned. */
export function rhythmLine(r: Pick<Routine, "runs" | "streak_weeks" | "last_8_weeks" | "usual_days">): string {
  if (!r.runs) return "Not run yet";
  const recent = sum(r.last_8_weeks);
  const parts = [r.streak_weeks >= 2 ? `${r.streak_weeks} weeks in a row`
    : recent ? `${recent}× in 8 weeks` : `${r.runs}× so far`];
  if (r.usual_days.length) parts.push(`usually ${r.usual_days.join(", ")}`);
  return parts.join(" · ");
}

/** The 8-week strip's label for a screen reader: "Runs per week, oldest first: 0, 1, 2, 1". */
export const stripLabel = (weeks: number[]) => `Runs per week for the last ${weeks.length} weeks, this week last: ${weeks.join(", ")}`;

/** Why a thing is in "Not coming with you". */
export function missingReason(m: Missing): string {
  if (m.reason === "critical") return "you marked it critical, and it went out with you before";
  if (m.reason === "usually comes") return m.count && m.of ? `came on ${m.count} of the last ${m.of} runs` : "usually comes";
  if (m.list) return `on your list ${m.list.name}`;
  return m.reason;
}

/** "Key bowl of the entry table, Hall · 82%" */
export const missingWhere = (m: Missing) => `${m.phrase} · ${Math.round(m.p * 100)}%`;

/** "Water bottle · now in your bag, 9 h ago". `null` when it was never seen. */
export function nowLine(phrase: string | null, ago: string | null): string {
  if (!phrase) return "never placed";
  const low = phrase.slice(0, 1).toLowerCase() + phrase.slice(1);
  return ago ? `now ${low}, ${ago}` : `now ${low}`;
}

/** What a run leaves at home: every move you unticked. */
export function skipList(moves: RunPreview["moves"], ticked: ReadonlySet<string>): string[] {
  return moves.filter((m) => !ticked.has(m.item)).map((m) => m.item);
}

/** "Go · 2 things"; "Go" alone when nothing is ticked (the button is disabled then). */
export const goLabel = (n: number) => (n ? `Go · ${plural(n, "thing")}` : "Go");

/** The routines in the order you'd want them now: the ones you usually run at this time first, then as saved. */
export function byHabit<T extends { id: string }>(routines: T[], usual: EventSuggestions["routines"] | undefined): T[] {
  const n = new Map((usual ?? []).map((u) => [u.id, u.usual]));
  return routines.map((r, i) => ({ r, i })).sort((a, b) => (n.get(b.r.id) ?? 0) - (n.get(a.r.id) ?? 0) || a.i - b.i).map((x) => x.r);
}

/** The "Usually now" card: the routine you've run most at this time of the week, if you ever have. */
export function usuallyNow(usual: EventSuggestions["routines"] | undefined, weekday: string): { id: string; name: string; line: string } | null {
  const top = [...(usual ?? [])].sort((a, b) => b.usual - a.usual)[0];
  if (!top || top.usual <= 0) return null;
  return { id: top.id, name: top.name, line: `${weekday}${top.around ? ` around ${top.around}` : ""}, ${top.usual}×` };
}

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
export const weekdayOf = (d: Date) => WEEKDAYS[d.getDay()];

const hhmm = (d: Date) => `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;

/** The Out card. Calm while the trip is young; amber after LATE_HOURS ("Still out from Gym (20 h)"). */
export function outCard(e: OpenEvent, now: Date): { late: boolean; title: string; detail: string } {
  const at = new Date(e.at);
  const sameDay = at.toDateString() === now.toDateString();
  const since = sameDay ? hhmm(at) : `${weekdayOf(at)} ${hhmm(at)}`;
  const n = e.away.length;
  const late = e.hours >= LATE_HOURS;
  const names = namesLine(e.away.map((a) => a.name));
  return late
    ? { late, title: `Still out from ${e.title} (${Math.round(e.hours)} h)`, detail: `${n === 1 ? "Still away" : `${n} things still away`}: ${names}. Are they back?` }
    : { late, title: `Out: ${e.title} since ${since}`, detail: `${plural(n, "thing")} away: ${names}` };
}

/** The wardrobe nudge: after NUDGE_HOUR, when nothing you wore is logged today. */
export function wearNudgeDue(now: Date, usesToday: { source: string }[]): boolean {
  return now.getHours() >= NUDGE_HOUR && !usesToday.some((u) => u.source === "worn" || u.source === "outfit");
}

function storage(): Store | null {
  try {
    return typeof localStorage === "undefined" ? null : localStorage;
  } catch {
    return null;
  }
}

/** Ids kept in this browser (the Out cards you said stay there). Survives a browser that refuses storage. */
export function loadIds(key: string, store: Store | null = storage()): string[] {
  try {
    const raw = store?.getItem(key);
    const list: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(list) ? list.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

/** Keep `ids`, dropping any that are no longer in `live` (a trip that was brought back or is too old). */
export function saveIds(key: string, ids: string[], live?: string[], store: Store | null = storage()): string[] {
  const keep = live ? ids.filter((id) => live.includes(id)) : ids;
  try {
    store?.setItem(key, JSON.stringify([...new Set(keep)].slice(-50)));
  } catch {
    /* storage refused: it stays hidden until the page reloads */
  }
  return keep;
}

/** A day key, "2026-10-02", in local time (the nudge is hidden for one day). */
export const localDay = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
