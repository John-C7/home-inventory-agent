import type { ComboOption } from "./combobox";

/** Suggested places for a picker (spec 029): the screen's own places (a piece of furniture's spots), then
 * the thing's likeliest three, then where you logged things lately. Pure, so it's tested without a DOM. */

export interface Near { id: string; phrase: string }
export interface LikelyPlace { location: string; phrase: string; p: number }

const NEVER = new Set(["home", "elsewhere"]);

export function suggestPlaces({ here = [], likely = [], recent = [], exclude, max = 6 }: {
  here?: Near[]; likely?: LikelyPlace[]; recent?: Near[]; exclude?: string | null; max?: number;
}): ComboOption[] {
  const out: ComboOption[] = [];
  const seen = new Set<string>(exclude ? [exclude] : []);
  const add = (id: string, label: string, hint: string) => {
    if (out.length >= max || seen.has(id) || NEVER.has(id)) return;
    seen.add(id);
    out.push({ id, label, hint, group: "Suggested" });
  };
  for (const h of here) add(h.id, h.phrase, "here");
  for (const l of likely.slice(0, 3)) add(l.location, l.phrase, `${Math.round(l.p * 100)}% likely`);
  for (const r of recent) add(r.id, r.phrase, "recent");
  return out;
}
