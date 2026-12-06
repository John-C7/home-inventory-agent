import { describe, expect, it } from "vitest";
import { contextUrl, DEFAULT_PACK, journalLine, minutesWords, readiness, tokenEstimate, weekRows } from "./assistant";

const SCENARIO = "SC-046-12";

const cov = (span: number, active: number, ready = false) => ({ first: null, last: null, span_days: span, active_days: active,
  sightings: 0, outings: 0, checks: 0, uses: 0, ready, days_to_go: 0, summary: "" });

describe(`the Assistant page's helpers (${SCENARIO})`, () => {
  it("builds the pack links, leaving defaults out", () => {
    expect(contextUrl(DEFAULT_PACK)).toBe("/api/context?format=md");
    expect(contextUrl(DEFAULT_PACK, "json", true)).toBe("/api/context?download=1");
    expect(contextUrl({ days: 30, people: "initials", notes: false }, "md", true))
      .toBe("/api/context?format=md&days=30&people=initials&notes=false&download=1");
  });

  it("measures readiness by days and active days, and is full only when ready", () => {
    expect(readiness(cov(3, 3))).toBeCloseTo(3 / 7);
    expect(readiness(cov(14, 2))).toBe(0.5);
    expect(readiness(cov(30, 30))).toBe(0.95);
    expect(readiness(cov(8, 5, true))).toBe(1);
  });

  it("keeps seven days in order, likeliest first", () => {
    const rows = weekRows({ Wed: [{ activity: "A", key: "a", n: 2, of: 4, p: 0.5, time: "09:00" },
      { activity: "B", key: "b", n: 4, of: 4, p: 1, time: "18:00" }] });
    expect(rows.map((r) => r.day)).toEqual(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]);
    expect(rows[2].slots.map((s) => s.activity)).toEqual(["B", "A"]);
    expect(rows[0].slots).toEqual([]);
  });

  it("writes journal lines and durations the way the pack reads them", () => {
    expect(journalLine(new Date(2026, 9, 4, 8, 5), "put keys in the bag")).toBe("- 2026-10-04 08:05 · put keys in the bag");
    expect(minutesWords(45)).toBe("45 min");
    expect(minutesWords(90)).toBe("1 h 30 min");
    expect(minutesWords(120)).toBe("2 h");
    expect(tokenEstimate("x".repeat(400))).toBe(100);
  });
});
