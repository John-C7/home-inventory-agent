import { describe, expect, it } from "vitest";
import { filterOptions, flatten, moveActive, type ComboOption } from "./combobox";

const SCENARIO = "SC-027-12";

const places: ComboOption[] = [
  { id: "hall", label: "Hall (anywhere)", group: "Hall" },
  { id: "hall-table", label: "Entry table", group: "Hall" },
  { id: "hall-table-drawer", label: "Entry table › Drawer", group: "Hall" },
  { id: "room-1-desk", label: "Desk", group: "Room 1" },
  { id: "room-1-desk-drawer-1", label: "Desk › Drawer 1", group: "Room 1" },
  { id: "bag", label: "In your bag", group: "Away from home" },
];

describe(`${SCENARIO} place and item pickers filter and group`, () => {
  it("keeps matching options under their room, suggestions first", () => {
    const groups = filterOptions(places, "drawer", [places[4]]);
    expect(groups.map((g) => g.label)).toEqual(["Suggested", "Hall"]);
    expect(groups[0].options.map((o) => o.id)).toEqual(["room-1-desk-drawer-1"]);
    expect(groups[1].options.map((o) => o.id)).toEqual(["hall-table-drawer"]);
    expect(flatten(filterOptions(places, "room 1 drawer")).map((o) => o.id)).toEqual(["room-1-desk-drawer-1"]);
    expect(filterOptions(places, "")).toHaveLength(3);
    expect(filterOptions(places, "zzz")).toEqual([]);
  });

  it("arrow keys wrap through every option", () => {
    const n = flatten(filterOptions(places, "")).length;
    expect(moveActive(n, -1, 1)).toBe(0);
    expect(moveActive(n, -1, -1)).toBe(n - 1);
    expect(moveActive(n, n - 1, 1)).toBe(0);
    expect(moveActive(n, 0, -1)).toBe(n - 1);
    const seen = new Set<number>();
    for (let i = -1, k = 0; k < n; k++) seen.add((i = moveActive(n, i, 1)));
    expect(seen.size).toBe(n);
    expect(moveActive(0, -1, 1)).toBe(-1);
  });
});
