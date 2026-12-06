import { describe, expect, it } from "vitest";
import { matchItem, type Matchable } from "./format";

const SCENARIO = "SC-029-07";

const charger: Matchable = {
  name: "MacBook charger", brand: "Apple", model: "70W USB-C", tags: [], aliases: [],
  category_path: ["Electronics", "Chargers & cables"],
  location: { phrase: "Drawer 1 of the desk, Room 1", path: ["Home", "Room 1", "Desk", "Drawer 1"] },
};
const pods: Matchable = {
  name: "AirPods Pro", brand: "Apple", aliases: ["earbuds", "airpods"], category_path: ["Electronics", "Audio"],
  location: { phrase: "In your bag" },
};
const keys: Matchable = { name: "House keys", tags: ["front door"], category_path: ["Keys"], location: null };
const all = [charger, pods, keys];
const find = (q: string) => all.filter((i) => matchItem(i, q)).map((i) => i.name);

describe(`${SCENARIO} one item filter for Items and Today`, () => {
  it("matches by place, category, brand and other name", () => {
    expect(find("drawer 1")).toEqual(["MacBook charger"]);
    expect(find("chargers")).toEqual(["MacBook charger"]);
    expect(find("apple")).toEqual(["MacBook charger", "AirPods Pro"]);
    expect(find("ear")).toEqual(["AirPods Pro"]);
  });

  it("needs every word, ignores case and accents, and an empty query matches everything", () => {
    expect(find("FRONT door")).toEqual(["House keys"]);
    expect(find("apple bag")).toEqual(["AirPods Pro"]);
    expect(find("café")).toEqual([]);
    expect(matchItem({ name: "Café mug" }, "cafe")).toBe(true);
    expect(find("  ")).toEqual(["MacBook charger", "AirPods Pro", "House keys"]);
  });

  it("finds nothing for a query that matches nothing", () => {
    expect(find("flux capacitor")).toEqual([]);
    expect(matchItem(keys, "drawer")).toBe(false);
  });
});
