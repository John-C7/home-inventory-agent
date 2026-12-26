import { describe, expect, it } from "vitest";
import type { Place } from "../types";
import { labelCode, labelLink, labelPlaces, ownBase, pages, perSheet, sheetOf, SHEETS, type LabelThing } from "./labels";

const thing = (i: number): LabelThing => ({ key: `item:${i}`, kind: "item", id: `i${i}`, name: `Box ${i}`, under: "" });

const SHEET = "SC-037-03", OPENS = "SC-037-04";

describe(`sheets of labels (${SHEET})`, () => {
  it("keeps every label of every sheet on the A4 page, without overlap", () => {
    for (const s of SHEETS) {
      expect(s.left + (s.cols - 1) * s.px + s.w).toBeLessThanOrEqual(210);
      expect(s.top + (s.rows - 1) * s.py + s.h).toBeLessThanOrEqual(297);
      expect(s.px).toBeGreaterThanOrEqual(s.w);
      expect(s.py).toBeGreaterThanOrEqual(s.h);
    }
  });
  it("starts at the first label that's left, and goes on to a new sheet", () => {
    const s = sheetOf("medium");
    const p = pages(Array.from({ length: 21 }, (_, i) => thing(i)), s, 20);
    expect(p.map((x) => x.length)).toEqual([2, 19]);
    expect(p[0][0]).toMatchObject({ name: "Box 0", x: s.left + s.px, y: s.top + 6 * s.py });
    expect(p[1][0]).toMatchObject({ name: "Box 2", x: s.left, y: s.top });
    expect(pages([thing(1)], s, 999)[0][0].x).toBeCloseTo(s.left + 2 * s.px);
    expect(pages([thing(1)], s, Number.NaN)[0][0].x).toBe(s.left);
    expect(pages([], s)).toEqual([]);
    expect(perSheet(sheetOf("nope"))).toBe(21);
  });
});

describe(`what a label opens (${OPENS})`, () => {
  it("is the page of the place or the container, by id", () => {
    expect(labelLink("https://mac.ts.net/", { kind: "place", id: "desk-1" })).toBe("https://mac.ts.net/#/places/desk-1");
    expect(labelLink("https://mac.ts.net", { kind: "item", id: "a b" })).toBe("https://mac.ts.net/#/item/a%20b");
    const { d, box } = labelCode("https://mac.tail1234.ts.net/#/places/desk-1");
    expect(d.startsWith("M0 0h7")).toBe(true);
    expect(box).toBe(33 + 8);
  });
  it("is never this computer's own loopback address", () => {
    for (const o of ["http://127.0.0.1:8000", "http://localhost:5173", "http://[::1]:8000", "null"]) expect(ownBase(o)).toBeNull();
    expect(ownBase("https://mac.ts.net")).toBe("https://mac.ts.net");
  });
  it("offers rooms, furniture and spots, not people or the car", () => {
    const p = (id: string, kind: Place["kind"], children: Place[] = []) => ({ id, name: id.toUpperCase(), kind, children }) as Place;
    const tree = [p("home", "home", [p("r", "room", [p("z", "zone", [p("s", "spot")])]), p("car", "virtual"), p("sam", "person")])];
    expect(labelPlaces(tree).map((x) => [x.id, x.under])).toEqual([["r", ""], ["z", "R"], ["s", "R › Z"]]);
  });
});
