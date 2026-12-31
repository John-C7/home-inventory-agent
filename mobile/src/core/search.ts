import type { Category, Item, Place } from "./types";

const plain = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
const words = (s: string) => plain(s).split(/[^\p{L}\p{N}]+/u).filter(Boolean);

/** Letters that differ, up to `most`: a missing, extra, changed or swapped letter counts as one. */
function apart(a: string, b: string, most: number): number {
  if (Math.abs(a.length - b.length) > most) return most + 1;
  let before: number[] = [], last = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const row = [i];
    for (let j = 1; j <= b.length; j++) {
      const same = a[i - 1] === b[j - 1];
      row[j] = Math.min(row[j - 1]! + 1, last[j]! + 1, last[j - 1]! + (same ? 0 : 1));
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) row[j] = Math.min(row[j]!, before[j - 2]! + 1);
    }
    [before, last] = [last, row];
  }
  return last[b.length]!;
}

function score(asked: string, word: string): number {
  if (word === asked) return 1;
  if (word.startsWith(asked)) return 0.9;
  if (asked.length > 2 && word.includes(asked)) return 0.6;
  const most = asked.length > 6 ? 2 : asked.length > 3 || (asked.length === 3 && asked[0] === word[0]) ? 1 : 0;
  return most && apart(asked, word, most) <= most ? 0.5 : 0;
}

const FIELDS: [weight: number, of: (i: Item, category: string) => string][] = [
  [1, (i) => i.name], [0.95, (i) => i.aliases.join(" ")], [0.7, (i) => `${i.brand ?? ""} ${i.model ?? ""} ${i.product?.code ?? ""}`],
  [0.6, (i) => i.tags.join(" ")], [0.6, (_, c) => c], [0.4, (i) => `${i.color ?? ""} ${i.notes ?? ""}`],
];

/** Things that fit every word you typed, best first. Works without the computer: it's the phone's own copy. Nothing typed: what you
 *  moved last, pinned things first. */
export function search(items: Item[], query: string, categories: Category[] = [], limit = 50): Item[] {
  const live = items.filter((i) => !i.archived), asked = words(query);
  const recent = (a: Item, b: Item) => Date.parse(b.last_seen?.at ?? "1970-01-01") - Date.parse(a.last_seen?.at ?? "1970-01-01");
  if (!asked.length) return live.sort((a, b) => Number(b.pinned) - Number(a.pinned) || recent(a, b)).slice(0, limit);
  const called = new Map(categories.map((c) => [c.id, c.name]));
  return live
    .map((item) => {
      const fields = FIELDS.map(([w, of]) => [w, words(of(item, called.get(item.category) ?? ""))] as const);
      const each = asked.map((a) => Math.max(0, ...fields.flatMap(([w, ws]) => ws.map((x) => w * score(a, x)))));
      return { item, points: Math.min(...each) > 0 ? each.reduce((s, x) => s + x, 0) / each.length : 0 };
    })
    .filter((r) => r.points > 0)
    .sort((a, b) => b.points - a.points || recent(a.item, b.item))
    .slice(0, limit).map((r) => r.item);
}

/** Places a thing can be put, for a picker: the ones used lately first, then the tree in order. Not people (that's a loan) and not
 *  the whole home (too vague). */
export function searchPlaces(places: Place[], query: string, recent: string[] = []): Place[] {
  const live = places.filter((p) => p.kind !== "person" && p.kind !== "home"), asked = words(query);
  if (!asked.length) {
    const first = recent.map((id) => live.find((p) => p.id === id)).filter((p): p is Place => !!p);
    return [...first, ...live.filter((p) => !first.includes(p))];
  }
  return live
    .map((p) => ({ p, points: Math.min(...asked.map((a) => Math.max(0, ...words(p.name).map((w) => score(a, w)),
      ...words(`${p.path.join(" ")} ${p.phrase}`).map((w) => 0.7 * score(a, w))))) }))
    .filter((r) => r.points > 0).sort((a, b) => b.points - a.points).map((r) => r.p);
}

/** The places where things were put last, newest first. */
export function recentPlaces(items: Item[], n = 6): string[] {
  const seen = items.filter((i) => i.last_seen).sort((a, b) => Date.parse(b.last_seen!.at) - Date.parse(a.last_seen!.at));
  return [...new Set(seen.map((i) => i.last_seen!.location))].slice(0, n);
}
