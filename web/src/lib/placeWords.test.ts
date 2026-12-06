import { describe, expect, it } from "vitest";
import type { Place } from "../types";
import { confirmDone } from "./copy";
import { itselfHeading, moveOptions, searchCostWords } from "./placeWords";
import { menuSide } from "./popover";
import { sameWithout, softChange } from "./route";

const SCENARIO = "SC-031-10";

const node = (id: string, name: string, kind: Place["kind"], children: Place[] = []): Place => ({
  id, name, kind, parent: null, phrase: name, path: [], search_cost_s: null, effective_search_cost_s: 20, notes: "",
  item_count: 0, children,
});

const tree = [node("home", "Home", "home", [
  node("room-1", "Room 1", "room", [
    node("desk", "Desk", "zone", [node("desk-top", "Top shelf", "spot"), node("desk-drawer", "Drawer 1", "spot")]),
    node("wardrobe", "Wardrobe", "zone"),
  ]),
  node("kitchen", "Kitchen", "room", [node("counter", "Counter", "zone")]),
  node("bag", "Bag", "virtual"),
])];

describe(`${SCENARIO} place words and the soft address`, () => {
  it("says how long a place takes to check in plain words", () => {
    expect(searchCostWords(20)).toBe("Quick to check (~20 s)");
    expect(searchCostWords(120)).toBe("A few minutes to check (~2 min)");
    expect(searchCostWords(3600)).toBe("Slow to check (~1 h)");
    expect(searchCostWords(5400)).toBe("Slow to check (~1.5 h)");
  });

  it("says what a confirm did", () => {
    expect(confirmDone(["White tee", "Navy polo"], { kind: "zone", name: "Wardrobe", phrase: "Wardrobe, Room 1" }))
      .toBe("2 things still at the wardrobe, Room 1");
    expect(confirmDone(["Wallet"], { kind: "virtual", name: "Bag", phrase: "In your bag" })).toBe("Wallet still in your bag");
  });

  it("heads the things on a place with in or on", () => {
    expect(itselfHeading("in", "virtual")).toBe("In it");
    expect(itselfHeading("on", "zone")).toBe("On it");
    expect(itselfHeading("in", "room")).toBe("Somewhere in the room");
  });

  it("lists Here, then the rest of the room, then everything else, without where it is now", () => {
    const opts = moveOptions(tree, "desk", "room-1", "Room 1", "desk-top");
    const groups = [...new Set(opts.map((o) => o.group))];
    expect(groups).toEqual(["Here", "Elsewhere in Room 1", "Kitchen", "Away from home"]);
    expect(opts.filter((o) => o.group === "Here").map((o) => o.id)).toEqual(["desk", "desk-drawer"]);
    expect(opts.filter((o) => o.group === "Elsewhere in Room 1").map((o) => o.id)).toEqual(["room-1", "wardrobe"]);
    expect(opts.some((o) => o.id === "desk-top")).toBe(false);
    expect(opts.find((o) => o.id === "counter")?.group).toBe("Kitchen");
    // an away place has no room: Here, then everything else
    const bag = moveOptions(tree, "bag", null, null, "bag");
    expect([...new Set(bag.map((o) => o.group))]).toEqual(["Room 1", "Kitchen"]);
  });

  it("treats a change of only ?place= on the same page as soft", () => {
    expect(softChange("#/map", "#/map?place=desk")).toBe(true);
    expect(softChange("#/map?tab=3d&place=desk", "#/map?tab=3d")).toBe(true);
    expect(softChange("#/map?place=desk", "#/map?place=sofa")).toBe(true);
    expect(softChange("#/map", "#/map")).toBe(false);
    expect(softChange("#/map", "#/map?tab=3d")).toBe(false);
    expect(softChange("#/map?place=desk", "#/places")).toBe(false);
    expect(softChange("#/map?place=desk", "#/place/desk")).toBe(false);
  });

  it("closes the sheet with Back only when Back would take away nothing but ?place=", () => {
    expect(sameWithout("#/map?tab=3d&place=desk", "#/map?tab=3d", "place")).toBe(true);
    expect(sameWithout("#/map?place=desk&tab=3d", "#/map?tab=3d", "place")).toBe(true);
    // the tab (or Where's…) changed after the sheet opened: Back would switch it back too
    expect(sameWithout("#/map?place=desk&tab=3d", "#/map", "place")).toBe(false);
    expect(sameWithout("#/map?place=desk&item=keys", "#/map", "place")).toBe(false);
    expect(sameWithout("#/places", "#/map", "place")).toBe(false);
  });

  it("opens a ⋯ menu towards the side with room on a 375 px phone", () => {
    expect(menuSide(300, 344, 375)).toBe("right");      // near the right edge: line up with the button's right
    expect(menuSide(130, 174, 375)).toBe("left");       // a room's ⋯ near the left: open to the right
    expect(menuSide(1000, 1044, 1280)).toBe("right");
  });
});
