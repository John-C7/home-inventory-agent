import { describe, expect, it } from "vitest";
import { awayKey, furnitureKey, placeRows, roomKey, routineOffers, spotKey, splitNames, suggestPlace, thingRows } from "./setup";

const SCENARIO = "SC-047-06";

describe(`Get started choices → requests (${SCENARIO})`, () => {
  it("makes rooms, then furniture with their template spots, then places you go, each once", () => {
    const rows = placeRows({ rooms: { Hall: ["Entry table", "Coat hooks"], hall: ["Entry table"], Den: ["Beanbag"] }, away: ["Gym", "Allotment"] });
    expect(rows.map((r) => r.key)).toEqual([
      "r:hall", "z:hall/entry table", "s:hall/entry table/key bowl", "s:hall/entry table/drawer", "z:hall/coat hooks",
      "r:den", "z:den/beanbag", "v:gym", "v:allotment"]);
    expect(rows.find((r) => r.key === "s:hall/entry table/key bowl")).toMatchObject({ kind: "spot", parent: "z:hall/entry table" });
    expect(rows.find((r) => r.key === "v:gym")).toMatchObject({ kind: "virtual", phrase: "At the gym", search_cost_s: 3600 });
    expect(rows.find((r) => r.key === "v:allotment")).toMatchObject({ phrase: "At Allotment" });
    expect(rows.some((r) => "search_cost_s" in r && r.key === "v:allotment")).toBe(false);
  });

  it("suggests where a thing starts: its spot, else its furniture, else its room, else the place it names", () => {
    const ids = { [spotKey("Hall", "Entry table", "Key bowl")]: "hall-entry-table-key-bowl", [furnitureKey("Study", "Desk")]: "study-desk",
      [roomKey("Kitchen")]: "kitchen", [awayKey("Bag")]: "bag" };
    expect(suggestPlace("House keys", ids)).toBe("hall-entry-table-key-bowl");
    expect(suggestPlace("laptop", ids)).toBe("study-desk");                 // its spot (Desk top) wasn't set up
    expect(suggestPlace("Water bottle", ids)).toBe("kitchen");
    expect(suggestPlace("ID card", ids)).toBe("bag");
    expect(suggestPlace("Sunglasses", ids)).toBeNull();                     // no Car
    expect(suggestPlace("Kazoo", ids)).toBeNull();
  });

  it("adds things placed and living where they are now, and offers routines only with things you picked", () => {
    expect(thingRows([{ name: " Keys ", place: "bowl" }, { name: "", place: null }, { name: "Torch", place: null }])).toEqual([
      { line: 1, action: "new", name: "Keys", location: "bowl", home: "bowl" },
      { line: 2, action: "new", name: "Torch", location: null, home: null }]);
    expect(routineOffers(["gym", "Car"], ["Water bottle", "Running shoes", "Passport"])).toEqual([
      { name: "Gym", kind: "sport", away: "Gym", things: ["Water bottle", "Running shoes"] }]);
    expect(routineOffers(["Office"], ["Passport"])).toEqual([]);
    expect(splitNames("drill, tape measure and two cables\nladder")).toEqual(["drill", "tape measure", "two cables", "ladder"]);
  });
});
