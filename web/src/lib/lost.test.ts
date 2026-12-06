import { describe, expect, it } from "vitest";
import type { LostView } from "../types";
import { costWords, durationWords, foundLine, foundToast, gaveUpToast, mapOrder, nextStop, notHereToast, stillToTry, stopMeta, timerLabel, timerText } from "./lost";

const SCENARIO = "SC-033-14";

const NOW = new Date(2026, 9, 2, 12, 0).getTime();
const minsAgo = (m: number) => new Date(NOW - m * 60000).toISOString();

type Row = LostView["order"][number];
const row = (location: string, phrase: string, p: number, extra: Partial<Row> = {}): Row => ({
  location, phrase, p, kind: "spot", cost_s: 20, why: "likely", seen_at: null, checked_at: null, ...extra,
});

const view = (order: Row[], stops: LostView["stops"] = [], similar: LostView["similar"] = []) => ({ order, stops, similar });
const drawer = row("desk-drawer", "Drawer 1 of the desk, Room 1", 0.62);
const sofa = row("sofa-side", "Side table of the sofa, Living room", 0.18);
const bag = row("bag", "In your bag", 0.09, { kind: "virtual", cost_s: 30 });

describe(`${SCENARIO} lost mode's words`, () => {
  it("looks first where the order says, and moves on past what was ruled out", () => {
    expect(nextStop(view([drawer, sofa, bag]))?.location).toBe("desk-drawer");
    const ruled = view([sofa, bag, { ...drawer, checked_at: minsAgo(1) }],
      [{ location: "desk-drawer", phrase: drawer.phrase, at: minsAgo(1), result: "not_here", commit: "abc" }]);
    const next = nextStop(ruled);
    expect(next).toMatchObject({ location: "sofa-side", source: "order", p: 0.18 });
    expect(stillToTry(ruled, next).map((r) => r.location)).toEqual(["bag"]);
  });

  it("takes the place you picked, unless you ruled it out; then places like it; then nothing", () => {
    const v = view([drawer, sofa]);
    expect(nextStop(v, { location: "office", phrase: "At the office", source: "hint" })?.location).toBe("office");
    expect(nextStop(view([{ ...drawer, checked_at: minsAgo(3) }, sofa]), { location: "desk-drawer", phrase: drawer.phrase, source: "picked" })?.location)
      .toBe("sofa-side");
    const like = { location: "bag", phrase: "In your bag", kind: "virtual" as const, cost_s: 30, reason: "MacBook charger is here", checked_at: null };
    const allOut = view([{ ...drawer, checked_at: minsAgo(3) }], [], [like]);
    expect(nextStop(allOut)).toMatchObject({ location: "bag", source: "similar", reason: "MacBook charger is here" });
    expect(nextStop(view([{ ...drawer, checked_at: minsAgo(3) }]))).toBeNull();
  });

  it("reads the timer as m:ss, and h:mm:ss after an hour", () => {
    expect(timerText(42_000)).toBe("0:42");
    expect(timerText(12 * 60_000 + 5_000)).toBe("12:05");
    expect(timerText(3600_000 + 2 * 60_000 + 5_000)).toBe("1:02:05");
    expect(timerText(-5)).toBe("0:00");
    expect(timerLabel(30_000)).toBe("Looking for less than a minute");
    expect(timerLabel(2 * 60_000)).toBe("Looking for 2 minutes");
    expect(timerLabel(65 * 60_000)).toBe("Looking for 1 hour 5 min");
    expect(durationWords(40_000)).toBe("under a minute");
    expect(durationWords(6 * 60_000 + 10_000)).toBe("6 min");
    expect(durationWords(65 * 60_000)).toBe("1 h 5 min");
  });

  it("says what happened in the user's words", () => {
    expect(foundToast("Umbrella", 3)).toBe("Found Umbrella after 3 stops");
    expect(foundToast("Umbrella", 1)).toBe("Found Umbrella in the first place you looked");
    expect(foundLine("Passport", "In your bag", "virtual")).toBe("Found Passport in your bag");
    expect(foundLine("Passport", "Drawer 1 of the desk, Room 1", "spot")).toBe("Found Passport at Drawer 1 of the desk, Room 1");
    expect(gaveUpToast("Passport", 4)).toBe("Stopped looking for Passport. The 4 places you ruled out stay ruled out for a day.");
    expect(gaveUpToast("Passport", 1)).toBe("Stopped looking for Passport. The place you ruled out stays ruled out for a day.");
    expect(notHereToast("In your bag", "virtual", { location: "sofa-side", phrase: sofa.phrase, source: "order" }))
      .toBe("Not in your bag. Next: Side table of the sofa, Living room");
    expect(notHereToast("In your bag", "virtual", null)).toBe("Not in your bag. That was the last place lastseen knows.");
  });

  it("reads a search time in seconds, minutes or hours", () => {
    expect(costWords(90)).toBe("90 s");
    expect(costWords(240)).toBe("4 min");
    expect(costWords(3600)).toBe("1 h");
    expect(costWords(5400)).toBe("1 h 30 min");
    expect(stopMeta({ location: "desk-drawer", phrase: drawer.phrase, source: "order", p: 0.41, cost_s: 20 }))
      .toBe("41% likely · about 20 s to look");
    expect(stopMeta({ location: "bag", phrase: "In your bag", source: "order", p: 0, cost_s: 30, seen_at: minsAgo(3 * 24 * 60) }, NOW))
      .toBe("it was here 3 d ago · about 30 s to look");
  });

  it("numbers the map's order without Somewhere else or places ruled out in the last day", () => {
    const item = {
      likely: [{ location: "desk-drawer", phrase: drawer.phrase, p: 0.62 }, { location: "elsewhere", phrase: "Somewhere else", p: 0.2 },
        { location: "sofa-side", phrase: sofa.phrase, p: 0.18 }, { location: "bag", phrase: "In your bag", p: 0.09 }],
      search_order: ["desk-drawer", "sofa-side", "elsewhere", "bag"],
      checked_not_at: [{ location: "sofa-side", phrase: sofa.phrase, at: minsAgo(30) }],
    };
    expect(mapOrder(item, 4, NOW)).toEqual([
      { location: "desk-drawer", phrase: drawer.phrase, p: 0.62, n: 1 },
      { location: "bag", phrase: "In your bag", p: 0.09, n: 2 },
    ]);
    expect(mapOrder({ ...item, checked_not_at: [{ ...item.checked_not_at[0], at: minsAgo(25 * 60) }] }, 4, NOW).map((r) => r.location))
      .toEqual(["desk-drawer", "sofa-side", "bag"]);
  });
});
