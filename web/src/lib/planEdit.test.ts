import { describe, expect, it } from "vitest";
import type { Box, Plan } from "../types";
import {
  clampView, emptyStack, fitView, fitsInside, HANDLES, handlePoint, moveBoxes, overlaps, pinchView, planProblems,
  pxPerMetre, record, redoStep, resizeBox, rotateAbout, rotateGroup, toMetres, undoStep, withAspect, zoomAt,
} from "./planEdit";

const SCENARIO = "SC-031-09";

const box = (x: number, y: number, w: number, d: number): Box => ({ x, y, w, d, h: 0.8, z: 0 });

describe(`${SCENARIO} plan editing maths`, () => {
  const desk = box(1, 1, 1.4, 0.7);

  it("resizes from every handle, keeping the opposite edges", () => {
    expect(resizeBox(desk, "e", 0.31, 0)).toMatchObject({ x: 1, w: 1.7, d: 0.7 });
    expect(resizeBox(desk, "w", -0.2, 0)).toMatchObject({ x: 0.8, w: 1.6 });
    expect(resizeBox(desk, "n", 0, 0.2)).toMatchObject({ y: 1.2, d: 0.5 });
    expect(resizeBox(desk, "s", 0, 0.3)).toMatchObject({ y: 1, d: 1 });
    const nw = resizeBox(desk, "nw", 0.1, 0.1);
    expect(nw.x + nw.w).toBeCloseTo(2.4);
    expect(nw.y + nw.d).toBeCloseTo(1.7);
    const se = resizeBox(desk, "se", 0.1, 0.1);
    expect([se.x, se.y, se.w, se.d]).toEqual([1, 1, 1.5, 0.8]);
    // never under 10 cm, and the far edge doesn't move when you overshoot
    const tiny = resizeBox(desk, "w", 5, 0);
    expect(tiny.w).toBeCloseTo(0.1);
    expect(tiny.x + tiny.w).toBeCloseTo(2.4);
    expect(resizeBox(desk, "s", 0, -5).d).toBeCloseTo(0.1);
  });

  it("puts the 8 handles on corners and edge middles", () => {
    expect(HANDLES).toHaveLength(8);
    expect(handlePoint(desk, "nw")).toEqual({ x: 1, y: 1 });
    expect(handlePoint(desk, "e")).toEqual({ x: 2.4, y: 1.35 });
    expect(handlePoint(desk, "s")).toEqual({ x: 1.7, y: 1.7 });
  });

  it("turns a box about its centre, and a room with its furniture", () => {
    const turned = rotateAbout(desk, 1.7, 1.35);
    expect(turned).toMatchObject({ w: 0.7, d: 1.4 });
    expect(turned.x + turned.w / 2).toBeCloseTo(1.7);
    expect(turned.y + turned.d / 2).toBeCloseTo(1.35);
    const room = box(0, 0, 4, 2);
    const group = rotateGroup({ room, desk: box(0, 0, 1, 0.5) }, "room");
    expect(group.room).toMatchObject({ x: 1, y: -1, w: 2, d: 4 });
    expect(fitsInside(group.desk, group.room)).toBe(true);
    // the desk was in the top-left corner; turned clockwise it's in the top-right
    expect(group.desk.x + group.desk.w).toBeCloseTo(3);
    expect(group.desk.y).toBeCloseTo(-1);
  });

  it("nudges and moves, snapping to 5 cm", () => {
    expect(moveBoxes({ a: desk }, 0.05, 0, false).a.x).toBeCloseTo(1.05);
    expect(moveBoxes({ a: desk, b: box(2, 2, 1, 1) }, 0.52, 0.49)).toMatchObject({ a: { x: 1.5, y: 1.5 }, b: { x: 2.5, y: 2.5 } });
  });

  it("counts an overlap only past 5 cm both ways, like the server", () => {
    expect(overlaps(box(0, 0, 2, 2), box(1.9, 0, 2, 2))).toBe(true);
    expect(overlaps(box(0, 0, 2, 2), box(1.96, 0, 2, 2))).toBe(false);
    expect(overlaps(box(0, 0, 2, 2), box(0, 2, 2, 2))).toBe(false);
    expect(fitsInside(box(-0.04, 0, 1, 1), box(0, 0, 3, 3))).toBe(true);
    expect(fitsInside(box(2.5, 0, 1, 1), box(0, 0, 3, 3))).toBe(false);
  });

  it("names the boxes you changed that overlap or stick out", () => {
    const zone = (id: string, name: string, g: Box) => ({ id, name, kind: "zone" as const, phrase: name, geometry: g, proposed: false, heat: 0, items: [], spots: [] });
    const plan = {
      rooms: [{ id: "r1", name: "Room 1", kind: "room", phrase: "Room 1", geometry: box(0, 0, 4, 3), proposed: false, heat: 0, items: [],
        zones: [zone("desk", "Desk", box(0.1, 0.1, 1.4, 0.7)), zone("night", "Nightstand", box(3, 1, 0.5, 0.5))],
        shots: [], map: { points: false, topdown: false, box: null, built_at: null, walls: [] } }],
      away: [], bounds: { x0: 0, y0: 0, x1: 4, y1: 3 }, item: null, unsaved: 0,
    } as unknown as Plan;
    expect(planProblems(plan, {})).toEqual([]);
    const p = planProblems(plan, { desk: box(2.8, 0.9, 1.4, 0.7) });
    expect(p.map((x) => x.text)).toEqual(["Desk sticks out of Room 1; it has to fit inside to save.", "Desk overlaps Nightstand."]);
  });

  it("walks undo and redo through snapshots", () => {
    let s = emptyStack<number>();
    s = record(s, 1);
    s = record(s, 2);
    const u = undoStep(s, 3)!;
    expect(u.value).toBe(2);
    const u2 = undoStep(u.stack, u.value)!;
    expect(u2.value).toBe(1);
    expect(undoStep(u2.stack, 1)).toBeNull();
    const r = redoStep(u2.stack, 1)!;
    expect(r.value).toBe(2);
    expect(redoStep(record(r.stack, 9), 9)).toBeNull();       // a new edit forgets what was undone
    expect(record({ past: [1, 2, 3], future: [] }, 4, 3).past).toEqual([2, 3, 4]);
  });

  it("fits, zooms about a point and pinches without the plan sliding away", () => {
    const home = fitView({ x: 0, y: 0, w: 10, d: 4 }, 0.5, 2);
    expect(home.w / home.h).toBeCloseTo(2);
    expect(home.x + home.w / 2).toBeCloseTo(5);
    const p = { x: 2, y: 1 };
    const z = zoomAt(home, 2, p);
    expect(z.w).toBeCloseTo(home.w / 2);
    // p sits at the same fraction of the view before and after
    expect((p.x - z.x) / z.w).toBeCloseTo((p.x - home.x) / home.w);
    expect(clampView(zoomAt(home, 0.25, p), home)).toEqual(home);              // not further out than the fit
    expect(clampView(zoomAt(home, 100, p), home).w).toBeCloseTo(home.w / 14);
    expect(withAspect(home, 1).w).toBeCloseTo(withAspect(home, 1).h);
    // 400 × 200 px element: the metre under the fingers' midpoint stays under it
    const W = 400, H = 200;
    const a0 = { x: 150, y: 100 }, b0 = { x: 250, y: 100 }, a1 = { x: 100, y: 120 }, b1 = { x: 300, y: 120 };
    const before = toMetres(home, W, H, 200, 100);
    const v = pinchView(home, W, H, a0, b0, a1, b1);
    expect(v.w).toBeCloseTo(home.w / 2);
    const after = toMetres(v, W, H, 200, 120);
    expect(after.x).toBeCloseTo(before.x);
    expect(after.y).toBeCloseTo(before.y);
    expect(pxPerMetre(v, W, H)).toBeCloseTo(2 * pxPerMetre(home, W, H));
  });
});
