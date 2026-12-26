import { describe, expect, it } from "vitest";
import type { Box, Plan, PlanRoom } from "../types";
import { besideHome, bigEnough, freeWall, roomFor, rubberBand, sizeText, snapLines, snapPoint } from "./planDraw";
import { fitsInside, overlaps } from "./planEdit";
import { drawnRows, FURNITURE, furnitureRows, homeRows, HOMES, roomRows, ROOMS, spotCount, type PlaceRow } from "./planTemplates";

const SNAPS = "SC-041-08", WALL = "SC-041-09", VALID = "SC-041-10";

const box = (x: number, y: number, w: number, d: number): Box => ({ x, y, w, d, h: 1, z: 0 });
const node = { phrase: "", heat: 0, items: [] as string[], things: [], proposed: false };
const makeRoom = (id: string, g: Box, zones: [string, Box][] = [], proposed = false): PlanRoom => ({
  ...node, id, name: id, kind: "room", geometry: g, proposed,
  zones: zones.map(([zid, zg]) => ({ ...node, id: zid, name: zid, kind: "zone" as const, geometry: zg, spots: [] })),
});
const makePlan = (...rooms: PlanRoom[]): Plan => ({ rooms, away: [], bounds: { x0: 0, y0: 0, x1: 4, y1: 3 }, item: null, unsaved: 0 });

describe(`${SNAPS} drawing`, () => {
  const plan = makePlan(makeRoom("a", box(0, 0, 4, 3), [["desk", box(1, 0, 1.4, 0.72)]]), makeRoom("guess", box(0, 5, 3, 3), [], true));

  it("lands on a wall that's close, and says which", () => {
    const p = snapPoint({ x: 4.08, y: 1.52 }, snapLines(plan, "room"), 0.1);
    expect(p.x).toBe(4);
    expect(p.y).toBe(1.5);
    expect(p.lines).toEqual([{ axis: "x", at: 4, from: 0, to: 3 }]);
  });

  it("lands on the 5 cm grid when nothing is close", () => {
    expect(snapPoint({ x: 6.02, y: 7.48 }, snapLines(plan, "room"), 0.1)).toEqual({ x: 6, y: 7.5, lines: [] });
  });

  it("snaps furniture to furniture off the grid, but a room only to rooms you drew", () => {
    expect(snapPoint({ x: 2, y: 0.75 }, snapLines(plan, "zone"), 0.05).y).toBe(0.72);
    expect(snapPoint({ x: 2, y: 0.76 }, snapLines(plan, "room"), 0.05).y).toBe(0.75);
    expect(snapLines(plan, "room").some((l) => l.at === 5)).toBe(false);
    expect(snapLines(plan, "zone").some((l) => l.at === 5)).toBe(true);
  });

  it("prefers the edge beside the point over one that only lines up", () => {
    const lines = [{ axis: "x" as const, at: 1, from: 10, to: 12 }, { axis: "x" as const, at: 1, from: 0, to: 2 }];
    expect(snapPoint({ x: 1.02, y: 1 }, lines, 0.1).lines[0].from).toBe(0);
  });

  it("is the same box whichever way it's dragged", () => {
    const want = { x: 1, y: 2, w: 3, d: 1.5 };
    expect(rubberBand({ x: 1, y: 2 }, { x: 4, y: 3.5 })).toEqual(want);
    expect(rubberBand({ x: 4, y: 3.5 }, { x: 1, y: 2 })).toEqual(want);
    expect(sizeText(want)).toBe("3.00 × 1.50 m");
  });

  it("ignores a tap", () => {
    expect(bigEnough({ x: 0, y: 0, w: 0.4, d: 2 }, "room")).toBe(false);
    expect(bigEnough({ x: 0, y: 0, w: 0.4, d: 0.1 }, "zone")).toBe(true);
  });

  it("puts furniture in the room it covers most of, inside its walls", () => {
    const two = makePlan(makeRoom("a", box(0, 0, 4, 3)), makeRoom("b", box(4, 0, 4, 3)));
    const hit = roomFor(two, { x: 3.7, y: -0.2, w: 2, d: 1 })!;
    expect(hit.room.id).toBe("b");
    expect(hit.rect).toEqual({ x: 4, y: 0, w: 1.7, d: 0.8 });
    expect(roomFor(two, { x: 20, y: 0, w: 1, d: 1 })).toBeNull();
  });
});

describe(`${WALL} a free stretch of wall`, () => {
  const room = box(1, 1, 3, 2.5);
  const ok = (r: { x: number; y: number; w: number; d: number } | null, taken: Box[]) => {
    expect(r).not.toBeNull();
    expect(fitsInside(box(r!.x, r!.y, r!.w, r!.d), room, 0.001)).toBe(true);
    expect(taken.some((t) => overlaps(t, box(r!.x, r!.y, r!.w, r!.d), 0.001))).toBe(false);
  };

  it("starts in the corner, then moves along, then turns", () => {
    expect(freeWall(room, [], 1.4, 0.7)).toEqual({ x: 1, y: 1, w: 1.4, d: 0.7, turned: false });
    const one = [box(1, 1, 1.4, 0.7)];
    const next = freeWall(room, one, 1.4, 0.7);
    ok(next, one);
    expect(next!.y).toBe(1);
    const full = [box(1, 1, 3, 0.7), box(1, 2.8, 3, 0.7)];
    const turned = freeWall(room, full, 1, 0.4);
    ok(turned, full);
    expect(turned!.turned).toBe(true);
  });

  it("says when nothing fits", () => {
    expect(freeWall(room, [], 5, 4)).toBeNull();
    expect(freeWall(room, [room], 0.5, 0.5)).toBeNull();
  });

  it("puts a new room beside the ones you drew", () => {
    expect(besideHome(makePlan())).toEqual({ x: 0, y: 0 });
    expect(besideHome(makePlan(makeRoom("a", box(0, 1, 4, 3)), makeRoom("g", box(9, 9, 1, 1), [], true)))).toEqual({ x: 4, y: 1 });
  });
});

describe(`${VALID} templates`, () => {
  function check(rows: PlaceRow[]) {
    const by = new Map(rows.map((r) => [r.key, r]));
    expect(by.size).toBe(rows.length);
    for (const r of rows) {
      const p = r.parent ? by.get(r.parent) : undefined;
      if (r.kind === "room" || !p) continue;
      expect(fitsInside(r.geometry!, p.geometry!), `${r.name} in ${p.name}`).toBe(true);
      if (r.kind === "spot") {
        expect(r.geometry!.z).toBeGreaterThanOrEqual(p.geometry!.z);
        expect(r.geometry!.z).toBeLessThanOrEqual(p.geometry!.z + p.geometry!.h);
      }
    }
    for (const kind of ["room", "zone"]) {
      const same = rows.filter((r) => r.kind === kind);
      same.forEach((a, i) => same.slice(i + 1).forEach((b) => expect(overlaps(a.geometry!, b.geometry!), `${a.name} over ${b.name}`).toBe(false)));
    }
  }

  it("fit and don't overlap, turned or not", () => {
    for (const f of FURNITURE) {
      check(furnitureRows(f, { x: 1, y: 1 }, "elsewhere"));
      check(furnitureRows(f, { x: 1, y: 1, turned: true }, "elsewhere"));
    }
    for (const r of ROOMS) check(roomRows(r, { x: 2, y: 3 }));
    for (const h of HOMES) check(homeRows(h, { x: 0, y: 0 }));
  });

  it("has ids that are used once, and few enough places for one commit", () => {
    expect(new Set(FURNITURE.map((f) => f.id)).size).toBe(FURNITURE.length);
    for (const h of HOMES) expect(homeRows(h, { x: 0, y: 0 }).length).toBeLessThan(300);
  });

  it("turns a drawing and the spots you typed into rows", () => {
    const rows = drawnRows("zone", "Desk", { x: 0, y: 0, w: 1, d: 0.5 }, "study", ["Top", "Drawer"]);
    expect(rows.map((r) => [r.kind, r.name, r.parent])).toEqual([["zone", "Desk", "study"], ["spot", "Top", "drawn"], ["spot", "Drawer", "drawn"]]);
    expect(spotCount(rows)).toBe(2);
  });
});
