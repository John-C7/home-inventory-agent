import start from "./start.json";
import type { Category, Copy, Place } from "./types";

/** A home that begins on this phone, without a computer (spec 064). `start.json` is written by `python -m lastseen.phone_api`, so the
 *  categories are the ones a computer starts with. */
export const CATEGORIES: Category[] = start.categories.map(({ id, name, parent, icon }) => ({ id, name, parent, icon }));
export const ROOMS = ["Bedroom", "Living room", "Kitchen", "Hall", "Bathroom", "Study"];
const FURNITURE: Record<string, string[]> = {
  Bedroom: ["Wardrobe", "Bedside table"], "Living room": ["Sofa", "Shelf"], Kitchen: ["Counter", "Drawers"], Hall: ["Shoe rack", "Entry table"],
  Bathroom: ["Cabinet"], Study: ["Desk", "Drawer"],
};
export const furnitureOf = (room: string) => FURNITURE[room] ?? [];

const HOME: Place = { id: "home", name: "Home", kind: "home", parent: null, phrase: "Home", path: ["Home"] };
export const emptyHome = (now: Date): Copy => ({
  here: true, head: "", syncedAt: now.toISOString(), items: {}, places: [HOME], categories: CATEGORIES, lists: [], routines: [],
});

/** A name's words, without a plural s, so "Socks" and "sock" are one. */
const words = (s: string) => s.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean).map((w) => (w.length > 3 ? w.replace(/(?<!s)s$/, "") : w));
const KEYWORDS = start.categories.flatMap((c) => [...c.keywords, c.name].map((k) => ({ id: c.id, words: words(k) }))).filter((k) => k.words.length);

/** What kind of thing it is, until the computer says so: the longest keyword in its name. Only for what this phone shows. */
export function guess(name: string): string {
  const said = words(name);
  const at = (k: string[]) => said.some((_, i) => k.every((w, j) => said[i + j] === w));
  return KEYWORDS.filter((k) => at(k.words)).sort((a, b) => b.words.length - a.words.length)[0]?.id ?? "other";
}
