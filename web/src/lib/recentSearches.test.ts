import { describe, expect, it } from "vitest";
import { clearRecent, loadRecent, remember, saveRecent, RECENT_SEARCHES_KEY } from "./recentSearches";

const SCENARIO = "SC-030-12";

function memory() {
  const data = new Map<string, string>();
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => { data.set(k, v); },
    removeItem: (k: string) => { data.delete(k); },
    data,
  };
}

const refusing = {
  getItem: () => { throw new Error("SecurityError"); },
  setItem: () => { throw new Error("QuotaExceededError"); },
  removeItem: () => { throw new Error("SecurityError"); },
};

describe(`${SCENARIO} recent searches`, () => {
  it("keeps the last 5 distinct searches, newest first, ignoring case and spacing", () => {
    let list: string[] = [];
    for (const q of ["keys", "charger", "  Keys ", "passport", "watch", "airpods", "umbrella"]) list = remember(list, q);
    expect(list).toEqual(["umbrella", "airpods", "watch", "passport", "Keys"]);
    expect(remember(list, "   ")).toBe(list);
  });

  it("stores and reads them back, and forgets them", () => {
    const store = memory();
    saveRecent("where are my keys", store);
    saveRecent("charger", store);
    expect(loadRecent(store)).toEqual(["charger", "where are my keys"]);
    store.data.set(RECENT_SEARCHES_KEY, "{not json");
    expect(loadRecent(store)).toEqual([]);
    store.data.set(RECENT_SEARCHES_KEY, JSON.stringify(["ok", 3, "", null]));
    expect(loadRecent(store)).toEqual(["ok"]);
    clearRecent(store);
    expect(loadRecent(store)).toEqual([]);
  });

  it("still works when the browser refuses storage", () => {
    expect(loadRecent(refusing)).toEqual([]);
    expect(saveRecent("keys", refusing)).toEqual(["keys"]);
    expect(() => clearRecent(refusing)).not.toThrow();
    expect(loadRecent(null)).toEqual([]);
  });
});
