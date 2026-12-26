import { describe, expect, it } from "vitest";
import type { Box, LostPlace, LostPlaces, Plan } from "../types";
import { dropAt, edgePan, lostCounts, lostRows, lostStep, placeLabel, rowsBeside, thingsAt } from "./planMove";

const DROP = "SC-043-07", COUNTS = "SC-043-08";
const r = (x: number, y: number, w: number, d: number) => ({ x, y, w, d });
const g = (x: number, y: number, w: number, d: number): Box => ({ x, y, w, d, h: 1, z: 0 });
const node = { phrase: "", heat: 0, items: [] as string[], proposed: false };
const thing = (id: string) => ({ id, name: id.toUpperCase() });

const plan: Plan = {
  rooms: [{ ...node, id: "room", name: "Room 1", kind: "room", geometry: g(0, 0, 4, 3), things: [thing("rug")], zones: [
    { ...node, id: "desk", name: "Desk", kind: "zone", geometry: g(0, 0, 1.4, 0.7), things: [thing("lamp")], spots: [
      { ...node, id: "drawer", name: "Drawer 1", kind: "spot", geometry: null, things: [thing("pen")] }] }] }],
  away: [{ ...node, id: "bag", name: "Bag", kind: "virtual", geometry: null, things: [thing("keys")] }],
  bounds: { x0: 0, y0: 0, x1: 4, y1: 3 }, item: null, unsaved: 0,
};

describe(`${DROP} where a drop lands`, () => {
  const rooms = [{ id: "room", rect: r(0, 0, 4, 3) }];
  const zones = [{ id: "desk", rect: r(1, 0, 1.4, 0.7) }, { id: "hook", rect: r(2.6, 0, 0.1, 0.1) }];

  it("an open list, then furniture, then the room, then nowhere", () => {
    const list = [{ id: "drawer", rect: r(1.5, 0.2, 1, 0.3) }];
    expect(dropAt({ x: 1.6, y: 0.3 }, list, zones, rooms, 0.4)).toBe("drawer");
    expect(dropAt({ x: 1.6, y: 0.3 }, [], zones, rooms, 0.4)).toBe("desk");
    expect(dropAt({ x: 3.5, y: 2 }, [], zones, rooms, 0.4)).toBe("room");
    expect(dropAt({ x: 9, y: 9 }, [], zones, rooms, 0.4)).toBeNull();
  });

  it("grows small furniture to a fingertip, and gives an overlap to the nearest", () => {
    expect(dropAt({ x: 2.8, y: 0.2 }, [], zones, rooms, 0.4)).toBe("hook");
    const two = [zones[1], { id: "peg", rect: r(2.9, 0, 0.1, 0.1) }];
    expect(dropAt({ x: 2.78, y: 0.05 }, [], two, rooms, 0.6)).toBe("hook");
    expect(dropAt({ x: 2.83, y: 0.05 }, [], two, rooms, 0.6)).toBe("peg");
  });

  it("puts the labels where there's room, and keeps them in view", () => {
    const view = { x: 0, y: 0, w: 10, h: 6 };
    expect(rowsBeside(r(1, 1, 1, 1), 2, 2, 0.5, 0.1, view)[0]).toEqual({ x: 2.1, y: 1, w: 2, d: 0.5 });
    expect(rowsBeside(r(8.5, 1, 1, 1), 1, 2, 0.5, 0.1, view)[0].x).toBe(6.4);
    const low = rowsBeside(r(1, 5.5, 1, 0.5), 4, 2, 0.5, 0.1, view);
    expect(low[3].y + 0.5).toBeLessThanOrEqual(6);
  });

  it("pans only near an edge", () => {
    expect(edgePan({ x: 200, y: 200 }, 400, 400)).toEqual({ x: 0, y: 0 });
    expect(edgePan({ x: 0, y: 200 }, 400, 400).x).toBeLessThan(0);
    expect(edgePan({ x: 400, y: 400 }, 400, 400).y).toBeGreaterThan(0);
  });

  it("knows what's on a place, and where exactly", () => {
    expect(thingsAt(plan, "desk").map((t) => [t.id, t.from])).toEqual([["lamp", "desk"], ["pen", "drawer"]]);
    expect(thingsAt(plan, "room").map((t) => t.id)).toEqual(["rug"]);
    expect(thingsAt(plan, "bag").map((t) => t.id)).toEqual(["keys"]);
    expect(["drawer", "desk", "room", "bag"].map((id) => placeLabel(plan, id))).toEqual(["Drawer 1, Desk", "Desk, Room 1", "Room 1", "Bag"]);
  });
});

describe(`${COUNTS} the lost-and-found layer`, () => {
  const place = (id: string, found: number, missed: number, items: LostPlace["items"] = []): LostPlace =>
    ({ id, name: id, kind: "spot", phrase: id, room: "room", found, missed, items });
  const lost: LostPlaces = { days: 90, searches: 6, found: 4, gave_up: 2, enough: true, unplaced: 0, places: [
    place("drawer", 2, 1, [{ id: "k", name: "Keys", found: 2, missed: 0 }, { id: "w", name: "Wallet", found: 0, missed: 1 }]),
    place("desk", 1, 0, [{ id: "k", name: "Keys", found: 1, missed: 0 }]), place("bag", 0, 5, [])] };

  it("adds a desk's spots to the desk", () => {
    expect([...lostCounts(plan, lost, "found")]).toEqual([["desk", 3]]);
    expect([...lostCounts(plan, lost, "missed")]).toEqual([["desk", 1], ["bag", 5]]);
  });

  it("has four steps", () => {
    expect([0, 1, 2, 3, 4, 6, 7, 40].map(lostStep)).toEqual([0, 1, 2, 2, 3, 3, 4, 4]);
  });

  it("says it in words, busiest first", () => {
    expect(lostRows(lost, "found").map((x) => `${x.place.id} ${x.text}`)).toEqual(["drawer twice: Keys", "desk once: Keys"]);
    expect(lostRows(lost, "missed")[0].place.id).toBe("bag");
  });
});
