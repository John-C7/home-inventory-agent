import { describe, expect, it } from "vitest";
import { activeHash, MORE_ON_PHONE, NAV } from "../components/Shell/nav";
import type { HotItem, Item, Place, RecentItem } from "../types";
import { atHand, MAX_AT_HAND, thingsAt } from "./atHand";

const thing = (id: string, more = {}) => ({ id, name: id, pinned: null, ...more });

describe("SC-063-02", () => {
  it("SC-063-02: pinned, then recent, then frequent, each once and at most twelve", () => {
    const pinned = [thing("keys", { pinned: true })] as Item[];
    const recent = ["watch", "mug"].map((id) => thing(id, { touched: "used", ago: "2 h ago" })) as unknown as RecentItem[];
    const hot = [thing("keys", { hot_score: 9 }), thing("mug", { hot_score: 5 }), thing("bag", { hot_score: 3 }), thing("tent", { hot_score: 0 })] as unknown as HotItem[];
    const got = atHand(pinned, recent, hot);
    expect(got.map((x) => x.item.id)).toEqual(["keys", "watch", "mug", "bag"]);
    expect(got[1]).toMatchObject({ pinned: false, when: "used 2 h ago" });
    expect(atHand(Array.from({ length: 30 }, (_, n) => thing(`p${n}`, { pinned: true })) as Item[], recent, hot)).toHaveLength(MAX_AT_HAND);
  });
});

describe("SC-063-03", () => {
  it("SC-063-03: every page is in the menu once, and a phone reaches the same pages", () => {
    const all = NAV.flatMap((g) => g.links.map((l) => l.hash));
    expect(new Set(all).size).toBe(all.length);
    expect(new Set(["#/", "#/catalog", "#/items", ...MORE_ON_PHONE.map((l) => l.hash)])).toEqual(new Set(all));
    for (const inside of ["#/item/x", "#/place/x", "#/wardrobe", "#/desk", "#/shoes", "#/lost/x"]) expect(all).toContain(activeHash(inside));
  });
});

describe("SC-063-04", () => {
  it("SC-063-04: furniture has what's on it and on its spots", () => {
    const desk = { id: "desk", children: [{ id: "desk-top", children: [] }] } as unknown as Place;
    const at = (id: string, location: string | null) => thing(id, { last_seen: location && { location } }) as unknown as Item;
    expect(thingsAt(desk, [at("pen", "desk-top"), at("lamp", "desk"), at("mug", "kitchen"), at("lost", null)]).map((i) => i.id)).toEqual(["pen", "lamp"]);
  });
});
