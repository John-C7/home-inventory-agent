import { describe, expect, it } from "vitest";
import { clampNumber, rangeProblem } from "./numbers";

const SCENARIO = "SC-032-16";

describe(`${SCENARIO} category numbers stay in range`, () => {
  it("clamps, keeps blank as inherit and refuses text", () => {
    expect(clampNumber("250", 0, 100)).toBe(100);
    expect(clampNumber("-50", 0, 100)).toBe(0);
    expect(clampNumber("  ", 0, 100)).toBeNull();
    expect(clampNumber("abc", 0, 100)).toBeUndefined();
    expect(clampNumber("12", 1, 8760)).toBe(12);
  });

  it("says what will be saved while the value is out of range", () => {
    expect(rangeProblem("250", 0, 100, "%")).toBe("From 0 to 100%: it will be saved as 100%.");
    expect(rangeProblem("40", 0, 100, "%")).toBe("");
    expect(rangeProblem("", 0, 100)).toBe("");
    expect(rangeProblem("x", 1, 8760)).toMatch(/Type a number/);
  });
});
