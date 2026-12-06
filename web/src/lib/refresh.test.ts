import { describe, expect, it } from "vitest";
import { bump, refreshKey, ZERO } from "./refresh";

const SCENARIO = "SC-027-11";

describe(`${SCENARIO} a write refreshes only what it touched`, () => {
  it("bumping uses changes the uses key and not the places key", () => {
    const after = bump(ZERO, ["uses"]);
    expect(refreshKey(after, ["uses"])).not.toBe(refreshKey(ZERO, ["uses"]));
    expect(refreshKey(after, ["places"])).toBe(refreshKey(ZERO, ["places"]));
    expect(refreshKey(after, ["items", "uses"])).not.toBe(refreshKey(ZERO, ["items", "uses"]));
  });

  it("a write with no scopes changes every key", () => {
    const after = bump(ZERO);
    for (const s of ["items", "places", "categories", "uses", "events", "lists"] as const) {
      expect(refreshKey(after, [s])).not.toBe(refreshKey(ZERO, [s]));
    }
    expect(refreshKey(after, "all")).not.toBe(refreshKey(ZERO, "all"));
    expect(ZERO.items).toBe(0);
  });
});
