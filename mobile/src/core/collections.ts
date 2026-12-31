import type { Category, Item } from "./types";

/** The catalog's collections (spec 062). The same rule as `backend/lastseen/catalog.py`: a test there reads the table below.
 *  The first that fits wins, so shoes are taken out of the clothes first. */
const ROOTS: Record<string, string[]> = /* rule */ {
  "shoes": ["footwear"],
  "wardrobe": ["clothing"],
  "desk": ["computing", "chargers-cables", "audio", "stationery"]
} /* end */;
export type CollectionId = "wardrobe" | "shoes" | "desk";

/** Works out which collection each thing is in, from the phone's own copy. */
export function collector(categories: Category[]): (item: Item) => CollectionId | null {
  const up = new Map(categories.map((c) => [c.id, c.parent])), known = new Map<string, CollectionId | null>();
  const byCategory = (id: string): CollectionId | null => {
    if (known.has(id)) return known.get(id)!;
    const chain: string[] = [];
    for (let c: string | null | undefined = id; c && !chain.includes(c); c = up.get(c)) chain.push(c);
    const found = (Object.keys(ROOTS) as CollectionId[]).find((k) => chain.some((c) => ROOTS[k]!.includes(c))) ?? null;
    known.set(id, found);
    return found;
  };
  return (item) => {
    const found = byCategory(item.category);
    if (found === "shoes" || found === "wardrobe") return found;
    return item.collection === "desk" ? "desk" : item.collection === "none" ? null : found;
  };
}

const s = (n: number, one: string, more: string) => `${n} ${n === 1 ? one : more}`;
/** The words of the dashboard's cabinet (web/src/lib/catalog.ts). */
export const COLLECTIONS: { id: CollectionId; name: string; count: (n: number) => string; empty: string; add: { category?: string; collection?: "desk" } }[] = [
  { id: "wardrobe", name: "Wardrobe", count: (n) => s(n, "piece", "pieces"), empty: "No clothes yet. Photograph one and it hangs here.", add: { category: "clothing" } },
  { id: "shoes", name: "Shoe rack", count: (n) => s(n, "pair", "pairs"), empty: "No shoes yet. Photograph a pair and it stands here.", add: { category: "footwear" } },
  { id: "desk", name: "Desk", count: (n) => s(n, "thing", "things"), empty: "Nothing on the desk yet. Photograph your keyboard, a charger or a notebook.", add: { collection: "desk" } },
];

/** Everything by collection, what you moved last first. */
export function inCollections(items: Item[], categories: Category[]): Record<CollectionId, Item[]> {
  const of = collector(categories), out: Record<CollectionId, Item[]> = { wardrobe: [], shoes: [], desk: [] };
  const when = (i: Item) => (i.last_seen ? Date.parse(i.last_seen.at) : 0);
  for (const i of items) { const c = i.archived ? null : of(i); if (c) out[c].push(i); }
  for (const list of Object.values(out)) list.sort((a, b) => when(b) - when(a) || a.name.localeCompare(b.name));
  return out;
}
