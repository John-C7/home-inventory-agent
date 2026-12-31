import { emptyHome } from "./start";
import type { Box, Copy, Item, Op } from "./types";

/** How the phone keeps things: many small rows, so that a move writes a few hundred bytes and not the whole home (ADR-0035). */
export interface Kept extends Box { copy: Copy | null }

/** Everything as rows. A value is the same object as long as it didn't change, so only what changed has to be written. */
export function toRows({ copy, ops, ids, behind }: Kept): Map<string, unknown> {
  const rows = new Map<string, unknown>();
  for (const op of ops) rows.set(`op:${op.id}`, op);
  if (ops.length) rows.set("order", ops.map((o) => o.id).join(" "));
  if (Object.keys(ids).length) rows.set("ids", ids);
  if (behind) rows.set("behind", behind);
  if (copy) {
    rows.set("copy", `${copy.shape ?? 0} ${copy.syncedAt} ${copy.head}`);
    if (copy.here) rows.set("here", true);
    for (const key of LISTS) rows.set(key, copy[key]);
    for (const item of Object.values(copy.items)) rows.set(`item:${item.id}`, item);
  }
  return rows;
}
const LISTS = ["places", "categories", "lists", "routines"] as const;

/** What to write to get from `old` to `now`. Null: remove it. */
export function difference(old: Map<string, unknown>, now: Map<string, unknown>): Record<string, string | null> {
  const out: Record<string, string | null> = {};
  for (const [k, v] of now) if (old.get(k) !== v) out[k] = JSON.stringify(v);
  for (const k of old.keys()) if (!now.has(k)) out[k] = null;
  return out;
}

/** Rows as they were found. `broken` can't be read: it's set aside, and what the computer has of it is asked for again. */
export function fromRows(found: Record<string, string>): { kept: Kept; broken: string[] } {
  const broken: string[] = [], at = new Map<string, unknown>();
  for (const [k, text] of Object.entries(found)) {
    if (k.startsWith(ASIDE)) continue;
    try { at.set(k, JSON.parse(text)); } catch { broken.push(k); }
  }
  const all = <T>(prefix: string) => [...at].filter(([k]) => k.startsWith(prefix)).map(([, v]) => v as T);
  const order = String(at.get("order") ?? "").split(" "), place = (o: Op) => (order.indexOf(o.id) + 1 || Infinity);
  const ops = all<Op>("op:").sort((a, b) => place(a) - place(b) || a.at.localeCompare(b.at));
  const [shape, syncedAt, head] = String(at.get("copy") ?? "").split(" ");
  // Something of the copy is missing: without a `head` the computer sends all of it again.
  const whole = !broken.some((k) => !k.startsWith("op:") && k !== "order" && k !== "ids");
  // A home that began here has no computer to ask: what can't be read begins again, and what you did is put on top of it.
  const here = at.has("here") || broken.includes("here"), start = emptyHome(new Date(0));
  const list = <K extends (typeof LISTS)[number]>(key: K) => (at.get(key) ?? (here ? start[key] : [])) as Copy[K];
  const copy: Copy | null = here || at.has("places") ? {
    ...(here && { here }), head: whole ? head ?? "" : "", shape: Number(shape) || 0, syncedAt: syncedAt || new Date(0).toISOString(),
    items: Object.fromEntries(all<Item>("item:").map((i) => [i.id, i])), places: list("places"), categories: list("categories"), lists: list("lists"), routines: list("routines"),
  } : null;
  return { kept: { copy, ops, ids: (at.get("ids") ?? {}) as Box["ids"], behind: (at.get("behind") ?? 0) as number }, broken };
}
export const ASIDE = "unreadable:";

/** The three values the first version of this app kept (spec 061), as rows. What can't be read is set aside, and the rest still comes along. */
export function fromFirstVersion(copy: string | null, outbox: string | null, synced: string | null): Record<string, string> {
  const aside: Record<string, string> = {};
  const read = <T>(name: string, text: string | null): T | null => {
    try { return text ? (JSON.parse(text) as T) : null; } catch { aside[`${ASIDE}first.${name}`] = text!; return null; }
  };
  const c = read<Copy>("copy", copy), box = read<Box>("outbox", outbox) ?? { ops: [], ids: {}, behind: 0 }, when = read<string>("synced", synced);
  return { ...aside, ...difference(new Map(), toRows({ ...box, copy: c && { ...c, syncedAt: when ?? c.syncedAt } })) } as Record<string, string>;
}
