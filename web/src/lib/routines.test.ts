import { describe, expect, it } from "vitest";
import type { Missing, OpenEvent, RunPreview } from "../types";
import {
  byHabit, goLabel, LATE_HOURS, loadIds, missingReason, missingWhere, nowLine, outCard, rhythmLine, saveIds, skipList,
  usuallyNow, wearNudgeDue,
} from "./routines";

const RUN_SHEET = "SC-032-12";
const OUT_CARD = "SC-032-15";
const RHYTHM = "SC-032-07";

const move = (item: string): RunPreview["moves"][number] => ({
  item, name: item, from: "kitchen", from_phrase: "Counter, Kitchen", to: "gym", to_phrase: "At the gym",
  already_there: false, last_seen_ago: "2 d ago",
});

describe(`${RUN_SHEET} the run sheet`, () => {
  it("skips what you untick and says how many go", () => {
    const moves = [move("bottle"), move("headphones"), move("shoes")];
    expect(skipList(moves, new Set(["bottle", "shoes"]))).toEqual(["headphones"]);
    expect(goLabel(2)).toBe("Go · 2 things");
    expect(goLabel(1)).toBe("Go · 1 thing");
    expect(goLabel(0)).toBe("Go");
  });

  it("says where a thing is now and why it's in Not coming with you", () => {
    expect(nowLine("In your bag", "9 h ago")).toBe("now in your bag, 9 h ago");
    expect(nowLine(null, null)).toBe("never placed");
    const keys: Missing = { item: "keys", name: "House keys", likely_place: "bowl", phrase: "Key bowl of the entry table, Hall", p: 0.823, reason: "critical" };
    expect(missingWhere(keys)).toBe("Key bowl of the entry table, Hall · 82%");
    expect(missingReason(keys)).toMatch(/critical/);
    expect(missingReason({ ...keys, reason: "usually comes", count: 3, of: 5 })).toBe("came on 3 of the last 5 runs");
    expect(missingReason({ ...keys, reason: "on list Travel", list: { id: "travel", name: "Travel" } })).toBe("on your list Travel");
  });

  it("orders routines by habit, then as saved, and picks Usually now", () => {
    const rs = [{ id: "office" }, { id: "gym" }, { id: "tennis" }];
    const usual = [{ id: "gym", name: "Gym", usual: 6, around: "18:15" }, { id: "office", name: "Office", usual: 0, around: null },
      { id: "tennis", name: "Tennis", usual: 0, around: null }];
    expect(byHabit(rs, usual).map((r) => r.id)).toEqual(["gym", "office", "tennis"]);
    expect(byHabit(rs, undefined).map((r) => r.id)).toEqual(["office", "gym", "tennis"]);
    expect(usuallyNow(usual, "Tue")).toEqual({ id: "gym", name: "Gym", line: "Tue around 18:15, 6×" });
    expect(usuallyNow(usual.map((u) => ({ ...u, usual: 0 })), "Tue")).toBeNull();
  });
});

describe(`${RHYTHM} the rhythm line`, () => {
  it("is encouraging and never mentions a gap", () => {
    expect(rhythmLine({ runs: 0, streak_weeks: 0, last_8_weeks: [0, 0, 0, 0, 0, 0, 0, 0], usual_days: [] })).toBe("Not run yet");
    expect(rhythmLine({ runs: 9, streak_weeks: 3, last_8_weeks: [0, 1, 0, 0, 0, 1, 2, 1], usual_days: ["Tue", "Thu"] }))
      .toBe("3 weeks in a row · usually Tue, Thu");
    expect(rhythmLine({ runs: 4, streak_weeks: 1, last_8_weeks: [0, 0, 0, 1, 0, 0, 0, 1], usual_days: [] })).toBe("2× in 8 weeks");
    expect(rhythmLine({ runs: 4, streak_weeks: 0, last_8_weeks: [0, 0, 0, 0, 0, 0, 0, 0], usual_days: [] })).toBe("4× so far");
  });
});

describe(`${OUT_CARD} the Out card and the nudge`, () => {
  const trip = (hours: number): OpenEvent => ({
    id: "e1", title: "Gym", kind: "sport", at: new Date(2026, 9, 2, 18, 5).toISOString(), hours, routine: "gym",
    routine_name: "Gym", place: "gym", place_phrase: "At the gym",
    away: [{ item: "a", name: "Water bottle", phrase: "At the gym" }, { item: "b", name: "Towel", phrase: "At the gym" }],
  });
  it("is calm, then amber after 12 hours", () => {
    const calm = outCard(trip(1), new Date(2026, 9, 2, 19, 5));
    expect(calm).toEqual({ late: false, title: "Out: Gym since 18:05", detail: "2 things away: Water bottle and Towel" });
    const late = outCard(trip(LATE_HOURS + 8), new Date(2026, 9, 3, 14, 5));
    expect(late.late).toBe(true);
    expect(late.title).toBe("Still out from Gym (20 h)");
    expect(late.detail).toBe("2 things still away: Water bottle and Towel. Are they back?");
  });

  it("nudges about clothes after 10:00 when nothing worn is logged", () => {
    expect(wearNudgeDue(new Date(2026, 9, 2, 9, 59), [])).toBe(false);
    expect(wearNudgeDue(new Date(2026, 9, 2, 10, 0), [{ source: "click" }])).toBe(true);
    expect(wearNudgeDue(new Date(2026, 9, 2, 11, 0), [{ source: "outfit" }])).toBe(false);
  });

  it("remembers dismissed trips per device, and survives refused storage", () => {
    const mem = new Map<string, string>();
    const store = { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => void mem.set(k, v) };
    expect(saveIds("k", ["e1", "e2"], ["e2"], store)).toEqual(["e2"]);
    expect(loadIds("k", store)).toEqual(["e2"]);
    const broken = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); } };
    expect(loadIds("k", broken)).toEqual([]);
    expect(saveIds("k", ["e1"], undefined, broken)).toEqual(["e1"]);
    mem.set("k", "not json");
    expect(loadIds("k", store)).toEqual([]);
  });
});
