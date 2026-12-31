import type { CollectionId } from "../types";

/** The words around each collection (spec 062). */
export interface CollectionWords { id: CollectionId; hash: string; name: string; one: string; many: string; lead: string; empty: string; example: string; verb: string }
export const COLLECTIONS: CollectionWords[] = [
  { id: "wardrobe", hash: "#/wardrobe", name: "Wardrobe", one: "piece", many: "pieces", verb: "Wore today",
    lead: "One garment per photo, laid flat or hung up. Pictures you saved from Google Photos' Wardrobe work too, and anything already here is spotted.",
    empty: "Take a photo of each piece, or save the pictures Google Photos already made of them.", example: "Name it: Navy polo" },
  { id: "shoes", hash: "#/shoes", name: "Shoe rack", one: "pair", many: "pairs", verb: "Wore today",
    lead: "One pair per photo, from the side or from above. Anything already on the rack is spotted.",
    empty: "Take a photo of each pair on a plain floor, and see which ones you never wear.", example: "Name it: White sneakers" },
  { id: "desk", hash: "#/desk", name: "Desk", one: "thing", many: "things", verb: "Used today",
    lead: "One thing per photo, on a plain surface: a keyboard, a lamp, a notebook. Anything already here is spotted.",
    empty: "Take a photo of what's on your desk: keyboard, chargers, notebooks, the good pen.", example: "Name it: Mechanical keyboard" },
];
export const collectionWords = (id: CollectionId) => COLLECTIONS.find((c) => c.id === id)!;

export const countOf = (n: number, c: Pick<CollectionWords, "one" | "many">) => `${n} ${n === 1 ? c.one : c.many}`;

/** "12 pairs, 3 without a picture": what the catalog's front page says under a collection. */
export function collectionLine(count: number, pictured: number, c: Pick<CollectionWords, "one" | "many">): string {
  if (!count) return "Nothing here yet";
  const bare = count - pictured;
  return bare === count ? `${countOf(count, c)}, no photos yet` : bare ? `${countOf(count, c)}, ${bare} without a photo` : countOf(count, c);
}
/** The button that adds a checked list: "Add 2 pairs". */
export const addLabel = (n: number, c: Pick<CollectionWords, "one" | "many">) => `Add ${countOf(n, c)}`;
