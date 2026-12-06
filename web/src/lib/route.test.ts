import { describe, expect, it } from "vitest";
import { parseHash, ScrollMemory } from "./route";

const SCENARIO = "SC-027-13";

describe(`${SCENARIO} Back restores the scroll position, a new page starts at the top`, () => {
  it("new entries start at 0 and Back finds the saved position", () => {
    const m = new ScrollMemory(0);
    const items = m.arrive(undefined);            // #/items, a new entry
    expect(items.restore).toBeNull();
    m.save(1400);                                 // scrolled to row 30
    const item = m.arrive(undefined);             // open House keys: a new entry
    expect(item.restore).toBeNull();
    expect(item.idx).not.toBe(items.idx);
    m.save(200);
    expect(m.arrive(items.idx).restore).toBe(1400);   // Back
    expect(m.arrive(item.idx).restore).toBe(200);     // Forward
    expect(m.arrive(999).restore).toBeNull();          // an entry from before a reload
  });

  it("parses the path and the query", () => {
    const r = parseHash("#/map?tab=3d&item=keys");
    expect(r.path).toBe("#/map");
    expect(r.params.get("tab")).toBe("3d");
    expect(parseHash("").path).toBe("#/");
  });
});

describe("SC-029-13 ← Back only when the page before is lastseen's", () => {
  it("opened from a link: Items; after a move inside the app: Back; Back to the first page: Items again", () => {
    const m = new ScrollMemory(100);
    const first = m.arrive(undefined);            // a link straight to #/item/house-keys
    expect(m.canGoBack()).toBe(false);
    const items = m.arrive(undefined);            // ← Items
    expect(m.canGoBack()).toBe(true);
    m.arrive(first.idx);                          // browser Back to the first page
    expect(m.canGoBack()).toBe(false);
    m.arrive(items.idx);                          // Forward
    expect(m.canGoBack()).toBe(true);
  });

  it("after a reload, the entry it reloaded on is the first one", () => {
    const m = new ScrollMemory(5000);
    m.arrive(42);                                 // reloaded on an entry an earlier load stamped
    expect(m.canGoBack()).toBe(false);
    m.arrive(undefined);
    expect(m.canGoBack()).toBe(true);
    m.arrive(41);                                 // Back past it: still lastseen, but nothing known before
    expect(m.canGoBack()).toBe(false);
  });
});
