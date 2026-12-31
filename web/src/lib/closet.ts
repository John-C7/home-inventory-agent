import type { Garment } from "../types";

/** The digital closet (spec 053): words, colours and filters, no React. */

/** The same words and colours as `backend/lastseen/closet.py` (SC-053-14 keeps them alike). */
export const COLOURS: Record<string, string> = {
  white: "#f4f4f2", cream: "#efe6d2", beige: "#d9c7a7", khaki: "#a99a6c", brown: "#6e4a2f", black: "#1c1c1e", charcoal: "#3b3f45",
  grey: "#8a8f98", "light grey": "#c6c9cd", navy: "#1f2d4d", blue: "#3563a8", "light blue": "#9cc0e8", teal: "#1f7a78", green: "#3f7d4e",
  olive: "#6b6b3a", yellow: "#e3bf3c", gold: "#c9a54b", orange: "#d9772b", red: "#b8332f", maroon: "#6d2230", pink: "#e29db2",
  purple: "#6f4c94", lilac: "#b9a5d6",
};
const ALIASES: Record<string, string> = { gray: "grey", "light gray": "light grey", burgundy: "maroon", silver: "light grey", tan: "beige", "dark blue": "navy", violet: "purple" };

/** The colour to draw a garment in, or null for a word that isn't in the table. */
export function colourHex(word: string | null | undefined): string | null {
  const w = (word ?? "").trim().toLowerCase();
  return COLOURS[ALIASES[w] ?? w] ?? null;
}
/** Dark cloth gets light seams. */
export function isDark(hex: string): boolean {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return 0.299 * r + 0.587 * g + 0.114 * b < 110;
}

export const ALL = "all", WASH = "wash";
const ORDER = ["tops", "bottoms", "outerwear", "footwear", "hats-scarves"];

export interface Group { id: string; name: string; garments: Garment[] }

/** Clothes by category, top to toe, each by name; categories of your own come after. */
export function groupClothes(garments: Garment[]): Group[] {
  const groups = new Map<string, Group>();
  for (const g of garments) {
    const id = g.item.category;
    const group = groups.get(id) ?? { id, name: g.item.category_path.slice(1).join(" › ") || (g.item.category_path[0] === "Clothing" ? "Other clothes" : g.item.category_path[0] ?? "Other"), garments: [] };
    group.garments.push(g);
    groups.set(id, group);
  }
  const rank = (id: string) => (ORDER.indexOf(id) + 1) || ORDER.length + 1;
  for (const g of groups.values()) g.garments.sort((a, b) => a.item.name.localeCompare(b.item.name));
  return [...groups.values()].sort((a, b) => rank(a.id) - rank(b.id) || a.name.localeCompare(b.name));
}

/** What the chips and the search box leave: words match the name, colour, brand and category, and the start of a tag. */
export function filterClothes(garments: Garment[], show: string, query: string): Garment[] {
  const words = query.toLowerCase().replaceAll("#", "").split(/\s+/).filter(Boolean);
  return garments.filter((g) => {
    if (show === WASH ? g.laundry.state !== "needs_wash" : show !== ALL && g.item.category !== show) return false;
    if (!words.length) return true;
    const text = [g.item.name, g.item.color, g.item.brand, ...g.item.category_path].join(" ").toLowerCase();
    return words.every((w) => text.includes(w) || (w.length >= 4 && g.tag.startsWith(w)));
  });
}

/** The first `room` garments, still on their shelves; `total` is what each shelf holds in all. */
export function firstClothes(groups: Group[], room: number): { shelves: (Group & { total: number })[]; more: boolean } {
  const shelves: (Group & { total: number })[] = [];
  let left = room;
  for (const g of groups) {
    if (left <= 0) return { shelves, more: true };
    shelves.push({ ...g, total: g.garments.length, garments: g.garments.length > left ? g.garments.slice(0, left) : g.garments });
    left -= g.garments.length;
  }
  return { shelves, more: left < 0 };
}

/** "15 pieces, 2 need a wash": the closet in one line. */
export function closetLine(total: number, wash: number): string {
  if (!total) return "Nothing here yet.";
  const pieces = `${total} ${total === 1 ? "piece" : "pieces"}`;
  return wash ? `${pieces}, ${wash} ${wash === 1 ? "needs" : "need"} a wash` : `${pieces}, all clean enough to wear`;
}

/** Run `job` over `list`, at most `width` at a time, in order. */
export async function pooled<T>(list: T[], width: number, job: (item: T, index: number) => Promise<void>): Promise<void> {
  let next = 0;
  await Promise.all(Array.from({ length: Math.min(width, list.length) }, async () => {
    while (next < list.length) { const i = next++; await job(list[i], i); }
  }));
}
