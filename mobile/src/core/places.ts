import type { Item, Place } from "./types";

/** What was last seen where, newest first. */
export function thingsByPlace(items: Item[]): Map<string, Item[]> {
  const at = new Map<string, Item[]>();
  const live = items.filter((i) => i.last_seen && !i.archived).sort((a, b) => Date.parse(b.last_seen!.at) - Date.parse(a.last_seen!.at));
  for (const i of live) at.set(i.last_seen!.location, [...(at.get(i.last_seen!.location) ?? []), i]);
  return at;
}

/** A place and everything inside it. */
export function under(places: Place[], id: string): string[] {
  const out = [id];
  for (const p of out) out.push(...places.filter((x) => x.parent === p && !out.includes(x.id)).map((x) => x.id));
  return out;
}
