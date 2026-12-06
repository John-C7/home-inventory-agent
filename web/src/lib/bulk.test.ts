import { describe, expect, it } from "vitest";
import type { BulkRow } from "../types";
import { applyBody, applyLabel, bulkAddedDone, bulkSummary, editRow, summaryWords, withProblems } from "./bulk";

const SCENARIO = "SC-035-15";

const shelf = { phrase: "Shelf 2, Garage" };

function row(name: string, extra: Partial<BulkRow> = {}): BulkRow {
  return {
    line: 1, name, brand: "", model: "", color: "", category: "tools", category_suggested: true, score: 0.6,
    location: "garage-shelf-2", location_text: null, home: null, qty: 1, copy: 1, tags: [], aliases: [], price: null,
    currency: null, purchase_date: null, notes: "", seen_at: null, duplicate_of: null, duplicate_name: null,
    action: "new", problem: null, note: null, ...extra,
  };
}

describe(`${SCENARIO} the words after a bulk add`, () => {
  it("names a few things, counts many, and says where", () => {
    expect(bulkAddedDone({ names: ["Drill", "Spirit level", "Allen keys"], place: shelf, places: 1 }))
      .toBe("Added Drill, Spirit level and Allen keys → Shelf 2, Garage");
    const five = ["A", "B", "C", "D", "E"];
    expect(bulkAddedDone({ names: five, place: shelf, places: 1 })).toBe("Added 5 things → Shelf 2, Garage");
    expect(bulkAddedDone({ names: five, place: null, places: 3 })).toBe("Added 5 things in 3 places");
    expect(bulkAddedDone({ names: five, place: null, places: 0 })).toBe("Added 5 things");
    expect(bulkAddedDone({ names: five, place: shelf, places: 1, merged: ["Spirit level"] }))
      .toBe("Added 5 things → Shelf 2, Garage; Spirit level was already there");
    expect(bulkAddedDone({ names: [], places: 1, merged: ["Spirit level", "Drill"] })).toBe("Updated Spirit level and Drill");
  });

  it("counts the preview and labels the button", () => {
    const rows = [row("Drill"), row("Saw"), row("Spirit level", { action: "merge", duplicate_of: "spirit-level" }),
      row("Tape", { action: "skip", problem: "Give it a name." }), row("", { problem: "Give it a name." })];
    const s = bulkSummary(rows);
    expect(s).toEqual({ add: 3, same: 1, skip: 1, problems: 1 });
    expect(summaryWords(s)).toBe("3 things to add · 1 you have · 1 left out");
    expect(applyLabel(s)).toBe("Add 3 things and update 1");
    expect(applyLabel({ add: 1, same: 0, skip: 0, problems: 0 })).toBe("Add 1 thing");
    expect(applyLabel({ add: 0, same: 2, skip: 0, problems: 0 })).toBe("Update 2 things");
  });

  it("puts an apply error's rows on the right preview rows", () => {
    const rows = [row("Lead", { line: 4, qty: 2 }), row("Lead 2", { line: 4, qty: 2, copy: 2 }), row("Saw", { line: 5, problem: "old" })];
    const out = withProblems(rows, [{ line: 4, index: 1, problem: "Names are at most 80 characters." }]);
    expect(out.map((r) => r.problem)).toEqual([null, "Names are at most 80 characters.", null]);
    // an error without an index lands on every row of its line
    expect(withProblems(rows, [{ line: 4, problem: "x" }]).map((r) => r.problem)).toEqual(["x", "x", null]);
  });

  it("sends what Apply needs and marks your edits", () => {
    const body = applyBody([row(" Drill ", { problem: "p", note: "n" })]);
    expect(body.rows[0]).toMatchObject({ line: 1, name: "Drill", category: "tools", category_suggested: true, action: "new" });
    expect(body.rows[0]).not.toHaveProperty("problem");
    expect(body.rows[0]).not.toHaveProperty("note");
    const picked = editRow(row("Drill"), { category: "other" });
    expect(picked.category_suggested).toBe(false);
    expect(editRow(row("", { problem: "Give it a name." }), { name: "Drill" }).problem).toBeNull();
    expect(editRow(row("x", { problem: "price “abc” isn't a number." }), { name: "Drill" }).problem).not.toBeNull();
  });
});
