/** The Assistant page (spec 046): the pack's download links, the week as rows, and the words for journal lines.
 * Pure, so it is tested without a DOM. */
import type { Coverage, JournalStatus, WeekSlot } from "../types";

export type People = "names" | "initials" | "hide";
export interface PackOptions { days: number; people: People; notes: boolean }
export const DEFAULT_PACK: PackOptions = { days: 90, people: "names", notes: true };
export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;

/** `/api/context?…`: the Markdown file (default) or the JSON pack, as a download or to read on the page. Options at their
 * defaults are left out, so the common link stays short. */
export function contextUrl(o: PackOptions, format: "md" | "json" = "md", download = false): string {
  const q = new URLSearchParams();
  if (format !== "json") q.set("format", format);
  if (o.days !== DEFAULT_PACK.days) q.set("days", String(o.days));
  if (o.people !== DEFAULT_PACK.people) q.set("people", o.people);
  if (!o.notes) q.set("notes", "false");
  if (download) q.set("download", "1");
  const s = q.toString();
  return `/api/context${s ? `?${s}` : ""}`;
}

/** About four characters a token, as the server estimates: enough to say whether it fits a chat. */
export function tokenEstimate(text: string): number {
  return Math.max(1, Math.round(text.length / 4));
}

/** How far along a week of history is, 0–1, for the readiness bar (a week, on at least 4 days). */
export function readiness(c: Coverage): number {
  if (c.ready) return 1;
  return Math.max(0, Math.min(0.95, Math.min(c.span_days / 7, c.active_days / 4)));
}

/** The week, Monday first, with each day's activities likeliest first; days with nothing usual are kept, so the grid
 * always has seven columns. */
export function weekRows(week: Record<string, WeekSlot[]>): { day: string; slots: WeekSlot[] }[] {
  return WEEKDAYS.map((day) => ({ day, slots: [...(week[day] ?? [])].sort((a, b) => b.p - a.p || a.time.localeCompare(b.time)) }));
}

export const JOURNAL_STATUS: Record<JournalStatus, { label: string; tone: "ok" | "ink" | "crit" | "accent" }> = {
  ready: { label: "Ready", tone: "accent" },
  done: { label: "Already in", tone: "ok" },
  problem: { label: "Fix this", tone: "crit" },
  info: { label: "Nothing to record", tone: "ink" },
};

/** "- 2026-10-04 08:10 · put water bottle in the car": the line the assistant writes, for the example on the page. */
export function journalLine(at: Date, text: string): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `- ${at.getFullYear()}-${p(at.getMonth() + 1)}-${p(at.getDate())} ${p(at.getHours())}:${p(at.getMinutes())} · ${text}`;
}

/** "1 h 30 min", "45 min": an activity's usual length. */
export function minutesWords(m: number): string {
  if (m < 60) return `${Math.round(m)} min`;
  const h = Math.floor(m / 60), r = Math.round(m % 60);
  return r ? `${h} h ${r} min` : `${h} h`;
}
