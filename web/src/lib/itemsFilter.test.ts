import { describe, expect, it } from "vitest";
import type { HotItem, Item } from "../types";
import {
  descendantContainerIds,
  eligibleTargetContainers,
  filterAndSortItems,
  pruneSelected,
} from "./itemsFilter";

function makeItem(overrides: Partial<Item> & { id: string; name: string }): Item {
  return {
    brand: "",
    model: "",
    category: "other",
    category_source: "manual",
    category_path: ["Other"],
    tags: [],
    aliases: [],
    color: "",
    importance: "normal",
    pinned: null,
    notes: "",
    photo: null,
    purchase: null,
    wardrobe: null,
    garment: false,
    created_at: "2026-01-01T00:00:00Z",
    archived: false,
    last_seen: null,
    location: null,
    version: { commit: null, short: null, blob: null },
    checked_not_at: [],
    last_touched: null,
    home: null,
    owner: null,
    home_place: null,
    owner_place: null,
    away_from_home: false,
    loan: null,
    ...overrides,
  };
}

function makeHot(item: Item, hot_score: number): HotItem {
  return {
    ...item,
    hot_score,
    activity: { uses: 1, sightings: 1, searches: 0, queries: 0 },
    reasons: [],
  };
}

describe("filterAndSortItems — hot filter", () => {
  it("preserves hotItems score ordering instead of sorting alphabetically", () => {
    const zebra = makeItem({ id: "z", name: "Zebra" });
    const apple = makeItem({ id: "a", name: "Apple" });
    const mango = makeItem({ id: "m", name: "Mango" });

    const result = filterAndSortItems({
      baseItems: [apple, mango, zebra],
      hotItems: [makeHot(zebra, 90), makeHot(mango, 60), makeHot(apple, 30)],
      invFilter: "hot",
      text: "",
      sort: "name",
    });

    expect(result.map((i) => i.id)).toEqual(["z", "m", "a"]);
  });

  it("excludes hot items missing from baseItems (category, location, archived filters)", () => {
    const inScope = makeItem({ id: "keys", name: "Keys", category: "keys" });
    const outOfScope = makeItem({ id: "drill", name: "Drill", category: "tools" });
    const archivedItem = makeItem({ id: "old", name: "Old wallet", archived: true });

    const result = filterAndSortItems({
      baseItems: [inScope],
      hotItems: [makeHot(outOfScope, 99), makeHot(archivedItem, 90), makeHot(inScope, 50)],
      invFilter: "hot",
      text: "",
      sort: "name",
    });

    expect(result.map((i) => i.id)).toEqual(["keys"]);
  });

  it("returns empty array when hotItems is undefined or null", () => {
    const base = [makeItem({ id: "keys", name: "Keys" })];
    expect(filterAndSortItems({ baseItems: base, hotItems: undefined, invFilter: "hot", text: "", sort: "name" })).toEqual([]);
    expect(filterAndSortItems({ baseItems: base, hotItems: null, invFilter: "hot", text: "", sort: "name" })).toEqual([]);
  });

  it("applies text query filtering on top of joined hot items", () => {
    const keys = makeItem({ id: "k", name: "House keys", tags: ["daily"] });
    const wallet = makeItem({ id: "w", name: "Leather wallet", tags: ["daily"] });

    const result = filterAndSortItems({
      baseItems: [keys, wallet],
      hotItems: [makeHot(wallet, 80), makeHot(keys, 70)],
      invFilter: "hot",
      text: "keys",
      sort: "name",
    });

    expect(result.map((i) => i.id)).toEqual(["k"]);
  });

  it("uses baseItems object fields rather than stale fields on hotItems", () => {
    const fresh = makeItem({
      id: "k",
      name: "House keys",
      location: { id: "desk", phrase: "On the desk", path: ["Office", "Desk"], kind: "zone" },
    });
    const stale = makeHot(
      makeItem({
        id: "k",
        name: "House keys",
        location: { id: "bowl", phrase: "In the bowl", path: ["Hall", "Bowl"], kind: "spot" },
      }),
      95,
    );

    const result = filterAndSortItems({
      baseItems: [fresh],
      hotItems: [stale],
      invFilter: "hot",
      text: "",
      sort: "name",
    });

    expect(result[0]?.location?.phrase).toBe("On the desk");
  });
});

describe("filterAndSortItems — status filters and sorting", () => {
  const box = makeItem({
    id: "box",
    name: "Toolbox",
    is_container: true,
    last_seen: { location: "garage", at: "2026-05-03T10:00:00Z", source: "manual", confidence: 1, sighting: "s1", photo: null },
  });
  const keys = makeItem({
    id: "keys",
    name: "Keys",
    away_from_home: true,
    last_seen: { location: "sofa", at: "2026-05-01T10:00:00Z", source: "manual", confidence: 1, sighting: "s2", photo: null },
    last_touched: { at: "2026-05-05T10:00:00Z", kind: "used", ago: "today" },
  });
  const batteriesZero = makeItem({
    id: "bat0",
    name: "AAA Batteries",
    inventory: { quantity: 0, min_quantity: 2 },
  });
  const batteriesEq = makeItem({
    id: "bateq",
    name: "AA Batteries",
    inventory: { quantity: 4, min_quantity: 4 },
  });
  const batteriesOk = makeItem({
    id: "batok",
    name: "9V Batteries",
    inventory: { quantity: 5, min_quantity: 2 },
  });
  const drill = makeItem({
    id: "drill",
    name: "Drill",
    loan: { id: "l1", person: "sam", person_name: "Sam", direction: "out", at: "2026-05-01T00:00:00Z", due: null, days: 4, overdue_days: null },
  });
  const all = [box, keys, batteriesZero, batteriesEq, batteriesOk, drill];

  it("filters containers, out_of_place, low_stock (incl. 0 and === min), on_loan, and all", () => {
    expect(filterAndSortItems({ baseItems: all, invFilter: "containers", text: "", sort: "name" }).map((i) => i.id)).toEqual(["box"]);
    expect(filterAndSortItems({ baseItems: all, invFilter: "out_of_place", text: "", sort: "name" }).map((i) => i.id)).toEqual(["keys"]);
    expect(filterAndSortItems({ baseItems: all, invFilter: "low_stock", text: "", sort: "name" }).map((i) => i.id)).toEqual(["bateq", "bat0"]);
    expect(filterAndSortItems({ baseItems: all, invFilter: "on_loan", text: "", sort: "name" }).map((i) => i.id)).toEqual(["drill"]);
    expect(filterAndSortItems({ baseItems: all, invFilter: "all", text: "", sort: "name" })).toHaveLength(all.length);
  });

  it("sorts by name, -name, seen, and -seen with never-seen last either way", () => {
    const subset = [box, keys, drill];
    expect(filterAndSortItems({ baseItems: subset, invFilter: "all", text: "", sort: "name" }).map((i) => i.id)).toEqual(["drill", "keys", "box"]);
    expect(filterAndSortItems({ baseItems: subset, invFilter: "all", text: "", sort: "-name" }).map((i) => i.id)).toEqual(["box", "keys", "drill"]);
    expect(filterAndSortItems({ baseItems: subset, invFilter: "all", text: "", sort: "seen" }).map((i) => i.id)).toEqual(["keys", "box", "drill"]);
    expect(filterAndSortItems({ baseItems: subset, invFilter: "all", text: "", sort: "-seen" }).map((i) => i.id)).toEqual(["box", "keys", "drill"]);
  });
});

describe("pruneSelected", () => {
  it("keeps visible non-archived IDs and drops missing or archived IDs", () => {
    const selected = new Set(["a", "b", "c", "d"]);
    const visible = [
      { id: "a", archived: false },
      { id: "b", archived: true },
      { id: "c", archived: false },
    ];
    const pruned = pruneSelected(selected, visible);
    expect([...pruned]).toEqual(["a", "c"]);
  });

  it("returns the exact same Set reference when nothing changed", () => {
    const selected = new Set(["a", "c"]);
    const visible = [
      { id: "a", archived: false },
      { id: "b", archived: true },
      { id: "c", archived: false },
    ];
    expect(pruneSelected(selected, visible)).toBe(selected);

    const empty = new Set<string>();
    expect(pruneSelected(empty, visible)).toBe(empty);
  });
});

describe("descendantContainerIds & eligibleTargetContainers", () => {
  it("excludes self and multi-level nested descendants while keeping sibling, parent, and unrelated containers", () => {
    const items = [
      makeItem({ id: "parent", name: "Parent box", is_container: true, container: null }),
      makeItem({ id: "a", name: "Box A", is_container: true, container: "parent" }),
      makeItem({ id: "b", name: "Box B", is_container: true, container: "a" }),
      makeItem({ id: "c", name: "Box C", is_container: true, container: "b" }),
      makeItem({ id: "item-in-c", name: "Passport", is_container: null, container: "c" }),
      makeItem({ id: "sibling", name: "Sibling box", is_container: true, container: "parent" }),
      makeItem({ id: "unrelated", name: "Crate", is_container: true, container: null }),
      makeItem({ id: "archived-box", name: "Old box", is_container: true, archived: true }),
      makeItem({ id: "book", name: "Book", is_container: null }),
    ];

    const desc = descendantContainerIds(items, ["a"]);
    expect([...desc].sort()).toEqual(["a", "b", "c", "item-in-c"]);

    const eligible = eligibleTargetContainers(items, ["a"]).map((i) => i.id).sort();
    expect(eligible).toEqual(["parent", "sibling", "unrelated"]);
  });

  it("excludes union of multiple seeds and their descendants for bulk packing", () => {
    const items = [
      makeItem({ id: "a", name: "Box A", is_container: true }),
      makeItem({ id: "a1", name: "Pouch A1", is_container: true, container: "a" }),
      makeItem({ id: "b", name: "Box B", is_container: true }),
      makeItem({ id: "b1", name: "Pouch B1", is_container: true, container: "b" }),
      makeItem({ id: "free", name: "Free box", is_container: true }),
    ];

    const eligible = eligibleTargetContainers(items, ["a", "b"]).map((i) => i.id);
    expect(eligible).toEqual(["free"]);
  });

  it("terminates cleanly on cyclic container graphs", () => {
    const items = [
      makeItem({ id: "a", name: "Box A", is_container: true, container: "b" }),
      makeItem({ id: "b", name: "Box B", is_container: true, container: "a" }),
      makeItem({ id: "ok", name: "Safe box", is_container: true, container: null }),
    ];

    const desc = descendantContainerIds(items, ["a"]);
    expect([...desc].sort()).toEqual(["a", "b"]);
    expect(eligibleTargetContainers(items, ["a"]).map((i) => i.id)).toEqual(["ok"]);
  });
});
