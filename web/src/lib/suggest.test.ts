import { describe, expect, it } from "vitest";
import { suggestPlaces } from "./suggest";

const SCENARIO = "SC-029-11";

const likely = [
  { location: "hall-entry-table-key-bowl", phrase: "Key bowl of the entry table, Hall", p: 0.62 },
  { location: "bag", phrase: "In your bag", p: 0.2 },
  { location: "elsewhere", phrase: "Somewhere else", p: 0.1 },
  { location: "car", phrase: "In the car", p: 0.08 },
];
const recent = [
  { id: "bag", phrase: "In your bag" },
  { id: "kitchen-counter", phrase: "Counter, Kitchen" },
  { id: "home", phrase: "Home" },
  { id: "living-room-sofa", phrase: "Sofa, Living room" },
  { id: "room-1-desk", phrase: "Desk, Room 1" },
  { id: "hall", phrase: "Hall" },
  { id: "office", phrase: "At the office" },
];

describe(`${SCENARIO} suggested places for a picker`, () => {
  it("puts the screen's places first, then the likeliest three, then recent ones, without repeats", () => {
    const out = suggestPlaces({ here: [{ id: "room-1-desk-top-shelf", phrase: "Top shelf of the desk, Room 1" }], likely, recent });
    expect(out.map((o) => o.id)).toEqual(["room-1-desk-top-shelf", "hall-entry-table-key-bowl", "bag", "kitchen-counter", "living-room-sofa", "room-1-desk"]);
    expect(out.map((o) => o.hint)).toEqual(["here", "62% likely", "20% likely", "recent", "recent", "recent"]);
    expect(out.every((o) => o.group === "Suggested")).toBe(true);
  });

  it("leaves out where the thing is when moving it, and never suggests the whole home", () => {
    const out = suggestPlaces({ likely, recent, exclude: "hall-entry-table-key-bowl" });
    expect(out.map((o) => o.id)).not.toContain("hall-entry-table-key-bowl");
    expect(out.map((o) => o.id)).not.toContain("home");
    expect(out.map((o) => o.id)).not.toContain("elsewhere");
    expect(out).toHaveLength(6);
  });

  it("works with nothing to go on", () => {
    expect(suggestPlaces({})).toEqual([]);
    expect(suggestPlaces({ recent, max: 2 }).map((o) => o.id)).toEqual(["bag", "kitchen-counter"]);
  });
});
