import type { HotItem, Item, Place, RecentItem } from "../types";

export const MAX_AT_HAND = 12;
const MAX_RECENT = 6, MAX_HOT = 5;

export interface AtHand { item: Item | RecentItem | HotItem; pinned: boolean; when: string | null }

/** What Find's front page shows as pictures (spec 063): pinned things, then recent ones, then the ones you use most. Each once. */
export function atHand(pinned: Item[], recent: RecentItem[], hot: HotItem[]): AtHand[] {
  const all: AtHand[] = [
    ...pinned.map((item) => ({ item, pinned: true, when: null })),
    ...recent.filter((r) => !r.pinned).slice(0, MAX_RECENT).map((item) => ({ item, pinned: false, when: `${item.touched} ${item.ago}` })),
    ...hot.filter((h) => h.hot_score > 0).slice(0, MAX_RECENT + MAX_HOT).map((item) => ({ item, pinned: false, when: null })),
  ];
  return all.filter((x, n) => all.findIndex((y) => y.item.id === x.item.id) === n).slice(0, MAX_AT_HAND);
}

/** What was last seen on a piece of furniture or one of its spots. */
export function thingsAt(zone: Place, items: Item[]): Item[] {
  const here = new Set([zone.id, ...zone.children.map((c) => c.id)]);
  return items.filter((i) => i.last_seen && here.has(i.last_seen.location));
}
