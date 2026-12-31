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
