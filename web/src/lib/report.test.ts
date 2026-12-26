import { describe, expect, it } from "vitest";
import { bought, csvHref, leftOut, missingLine, reportDay, totalsLine } from "./report";

describe("the contents report's words (spec 039)", () => {
  it("keeps currencies apart", () => {
    expect(totalsLine({ INR: 2500, EUR: 900.5 })).toBe("₹2,500 + €900.50");
    expect(totalsLine({})).toBe("no prices yet");
  });
  it("says what the total leaves out", () => {
    expect(leftOut({ unpriced: 0, left_out: { borrowed: 0 } })).toBe("");
    expect(leftOut({ unpriced: 1, left_out: { borrowed: 2 } }))
      .toBe("1 thing has no price, so the total is higher than this. 2 things you borrowed aren't listed.");
  });
  it("says where and when it was bought, as far as known", () => {
    expect(bought({ date: "2025-05-03", retailer: "Corner shop" })).toBe("3 May 2025, Corner shop");
    expect(bought({ date: null, retailer: null })).toBe("");
    expect(missingLine(["serial", "receipt"])).toBe("no serial number or receipt");
  });
  it("takes only a real past day from the address", () => {
    expect(reportDay("2026-11-30", "2026-12-26")).toBe("2026-11-30");
    for (const bad of [null, "2026-12-26", "2027-01-01", "soon", "2026-13-40"]) expect(reportDay(bad, "2026-12-26")).toBeNull();
    expect(csvHref(null)).toBe("/api/report/contents.csv");
    expect(csvHref("2026-11-30")).toBe("/api/report/contents.csv?as_of=2026-11-30");
  });
});
