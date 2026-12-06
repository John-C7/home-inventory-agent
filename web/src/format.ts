import type { Place } from "./types";

const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const two = (n: number) => String(n).padStart(2, "0");

/** "Tue 29 Sep 2026, 21:40", the same wording the API's answer line uses. */
export function when(iso: string): string {
  const d = new Date(iso);
  return `${DAYS[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}, ${two(d.getHours())}:${two(d.getMinutes())}`;
}

export function day(iso: string): string {
  const d = new Date(iso);
  return `${d.getDate()} ${MONTHS[d.getMonth()]}`;
}

export function ago(iso: string, now = Date.now()): string {
  const mins = Math.max(0, Math.round((now - new Date(iso).getTime()) / 60000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 36) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days < 60 ? `${days} d ago` : `${Math.round(days / 30)} mo ago`;
}

export const pct = (p: number) => `${Math.round(p * 100)}%`;

export const SOURCE_LABEL: Record<string, string> = {
  manual: "seen", placed: "placed", photo: "photo", detector: "detected",
};

export const CHANGE_LABEL: Record<string, string> = {
  created: "created", moved: "moved", seen_again: "seen again", edited: "edited",
};

/** Flatten the place tree into picker options grouped by room. */
export function placeOptions(tree: Place[]): { group: string; options: { id: string; label: string }[] }[] {
  const home = tree[0];
  if (!home) return [];
  const groups: { group: string; options: { id: string; label: string }[] }[] = [];
  const away: { id: string; label: string }[] = [];
  for (const node of home.children) {
    if (node.kind === "person") continue;      // a person isn't somewhere you put things: lend it instead (spec 034)
    if (node.kind === "virtual") {
      away.push({ id: node.id, label: node.phrase });
      continue;
    }
    const options = [{ id: node.id, label: `${node.name} (anywhere)` }];
    for (const zone of node.children) {
      options.push({ id: zone.id, label: zone.name });
      for (const spot of zone.children) options.push({ id: spot.id, label: `${zone.name} › ${spot.name}` });
    }
    groups.push({ group: node.name, options });
  }
  if (away.length) groups.push({ group: "Away from home", options: away });
  return groups;
}

/** "€12.50", "₹1,200" — per currency, never converted. */
export function money(value: number | null | undefined, currency?: string | null): string {
  if (value === null || value === undefined) return "–";
  const symbol: Record<string, string> = { EUR: "€", INR: "₹", USD: "$", GBP: "£" };
  const s = symbol[currency ?? "EUR"];
  const n = value.toLocaleString("en-GB", { minimumFractionDigits: value % 1 ? 2 : 0, maximumFractionDigits: 2 });
  return s ? `${s}${n}` : `${n} ${currency}`;
}

/** "Thu 1" from "2026-10-01" (calendar days, no time zone shift). */
export function dayShort(isoDay: string): string {
  const [y, m, d] = isoDay.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  return `${DAYS[dt.getDay()]} ${d}`;
}

/** "8 Sep" from "2026-09-08" (a calendar day, no time zone shift). */
export function dayMonth(isoDay: string): string {
  const [, m, d] = isoDay.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]}`;
}

export function dayLong(isoDay: string): string {
  const [y, m, d] = isoDay.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  return `${DAYS[dt.getDay()]} ${d} ${MONTHS[m - 1]} ${y}`;
}

export function daysAgo(isoDay: string | null, today = new Date()): string {
  if (!isoDay) return "never";
  const [y, m, d] = isoDay.slice(0, 10).split("-").map(Number);
  const diff = Math.round((new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime()
    - new Date(y, m - 1, d).getTime()) / 86400000);
  return diff <= 0 ? "today" : diff === 1 ? "yesterday" : `${diff} d ago`;
}

export const LAUNDRY_LABEL: Record<string, string> = {
  clean: "clean", worn: "worn", needs_wash: "needs a wash", "n/a": "",
};

/** The place tree as combobox options: grouped by room, with the room's name as a keyword. */
export function placeComboOptions(tree: Place[]): { id: string; label: string; group: string; keywords: string }[] {
  return placeOptions(tree).flatMap((g) => g.options.map((o) => ({ ...o, group: g.group, keywords: g.group })));
}

/** A place by id anywhere in the tree. */
export function findPlace(tree: Place[], id: string | null | undefined): Place | undefined {
  if (!id) return undefined;
  for (const p of tree) {
    if (p.id === id) return p;
    const hit = findPlace(p.children, id);
    if (hit) return hit;
  }
  return undefined;
}

/** What the item filters look at: anything shaped like an item (Item, Lite, a list row's item). */
export interface Matchable {
  name: string;
  brand?: string | null;
  model?: string | null;
  color?: string | null;
  tags?: string[];
  aliases?: string[];
  category_path?: string[];
  location?: { phrase: string; path?: string[] } | null;
}

const foldText = (s: string) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase();

/** The one item filter (spec 029), on Items and Today alike: every word typed appears in the name, brand,
 * model, colour, tags, other names, category or place ("drawer 1", "chargers", "apple", "ear"). */
export function matchItem(item: Matchable, q: string): boolean {
  const words = foldText(q).split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const hay = foldText([
    item.name, item.brand, item.model, item.color, ...(item.tags ?? []), ...(item.aliases ?? []),
    ...(item.category_path ?? []), item.location?.phrase, ...(item.location?.path ?? []),
  ].filter(Boolean).join(" "));
  return words.every((w) => hay.includes(w));
}
