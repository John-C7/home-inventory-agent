/** History as a git log (spec 049): the view switch, the chips a commit's trailers become, and the filters. Pure. */
import type { CommitRow } from "../types";

export type HistoryView = "git" | "diary";
export type ViaFilter = "" | "any" | "journal" | "mcp" | "agent";
export const HISTORY_VIEW_KEY = "lastseen.historyView";
export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;
export const WEEKDAY_PLURAL = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"] as const;

export const VIA_OPTIONS: readonly { value: ViaFilter; label: string }[] = [
  { value: "", label: "Any source" },
  { value: "any", label: "Any assistant" },
  { value: "journal", label: "Journal" },
  { value: "mcp", label: "MCP" },
  { value: "agent", label: "HTTP Agent" },
] as const;

/** Git first: only "diary" (chosen on the page) switches to sentences. */
export function readView(value: string | null): HistoryView {
  return value === "diary" ? "diary" : "git";
}

export function readViaFilter(value: string | null): ViaFilter {
  return value === "any" || value === "journal" || value === "mcp" || value === "agent" ? value : "";
}

export function viaChipLabel(via: string): string {
  const v = via.trim();
  if (v === "mcp" || v.startsWith("mcp ")) return "from MCP";
  if (v === "agent" || v.startsWith("agent ")) return "from AI agent";
  if (v === "journal" || v.startsWith("journal ")) return "from journal";
  return v;
}

export interface TrailerChip { key: string; label: string; title: string; href?: string }

/** The facts a commit's trailers carry that a reader scans for: its outing (and routine), the way back, who asked,
 * the undo, and when it happened when that isn't when it was committed (a journal line, a backdated sample). */
export function trailerChips(
  c: Pick<CommitRow, "event" | "event_title" | "routine" | "returns" | "via" | "by" | "undoes" | "at" | "happened_at">,
  routineName?: (id: string) => string | undefined,
): TrailerChip[] {
  const out: TrailerChip[] = [];
  if (c.routine) out.push({ key: "routine", label: `routine ${routineName?.(c.routine) ?? c.routine}`, title: `Routine: ${c.routine}` });
  else if (c.event && !c.returns) out.push({ key: "event", label: "outing", title: `Event: ${c.event}` });
  if (c.returns) out.push({ key: "returns", label: "↩ way back", title: `Returns: ${c.returns}` });
  if (c.via) out.push({ key: "via", label: viaChipLabel(c.via), title: `Via: ${c.via}` });
  if (c.by) out.push({ key: "by", label: `By: ${c.by}`, title: `By: ${c.by}`, href: `#/history?by=${encodeURIComponent(c.by)}` });
  if (c.undoes) out.push({ key: "undoes", label: `undoes ${c.undoes.slice(0, 7)}`, title: `Undoes: ${c.undoes}`, href: `#/history?commit=${c.undoes}` });
  if (c.happened_at && c.happened_at.slice(0, 16) !== c.at.slice(0, 16)) {
    out.push({ key: "when", label: `happened ${c.happened_at.slice(11, 16)}`, title: `When: ${c.happened_at}` });
  }
  return out;
}

/** `/api/commits?…` for the History filters, defaults left out. */
export function commitQuery(f: {
  kinds: string[]; item: string; q: string; day: string; place: string; weekday: string; via: ViaFilter; by: string;
}): string {
  const p = new URLSearchParams({ limit: "60" });
  if (f.kinds.length) p.set("kind", f.kinds.join(","));
  if (f.item) p.set("item", f.item);
  if (f.q) p.set("q", f.q);
  if (f.day) p.set("day", f.day);
  if (f.place) p.set("place", f.place);
  if (f.weekday) p.set("weekday", f.weekday);
  if (f.via) p.set("via", f.via);
  if (f.by.trim()) p.set("by", f.by.trim());
  return p.toString();
}
