import { describe, expect, it } from "vitest";
import { isCode } from "./drawing";
import { askAgain, assign, chunks, redrawAgain, remarks, type Likely } from "./studio";

const like = (id: string, distance: number, compared = true): Likely => ({ id, name: id, distance, compared, changes: [] });
const pic = (hint: string | null, ...likely: Likely[]) => ({ hint, likely });

describe("SC-066-07 which picture is which thing", () => {
  it("believes the file name, unless the picture plainly looks like another one", () => {
    expect(assign([pic("polo", like("polo", 0.2), like("tee", 0.18))])).toEqual([{ id: "polo", sure: true }]);
    expect(assign([pic("polo", like("polo", 0.5), like("tee", 0.05))])).toEqual([{ id: "tee", sure: false }]);
  });
  it("gives each thing one picture before any gets a second", () => {
    const got = assign([pic(null, like("polo", 0.1), like("tee", 0.12)), pic(null, like("polo", 0.05), like("tee", 0.3))]);
    expect(got.map((g) => g.id)).toEqual(["tee", "polo"]);
    expect(assign([pic(null, like("polo", 0.1)), pic(null, like("polo", 0.05))])).toEqual([{ id: "polo", sure: false }, { id: "polo", sure: true }]);
  });
  it("is sure of one picture per thing, also when names repeat or an earlier upload has it", () => {
    expect(assign([pic("a", like("a", 0.1)), pic("a", like("a", 0.1))]).map((g) => g.sure)).toEqual([true, false]);
    expect(assign([pic("a", like("a", 0.1))], ["a"])).toEqual([{ id: "a", sure: false }]);
    expect(assign([pic(null, like("a", 0.1), like("b", 0.2))], ["a"])).toEqual([{ id: "a", sure: false }]);
    expect(assign([pic(null, like("a", 0.05), like("b", 0.08)), pic(null, like("a", 0.06), like("b", 0.09))]).map((g) => g.sure)).toEqual([false, false]);
    expect(assign([pic(null, like("a", 0.2), like("b", 1, false))])[0].sure).toBe(false);
  });
  it("is unsure between twins, and says nothing about a stranger", () => {
    expect(assign([pic(null, like("a", 0.1), like("b", 0.12))])[0].sure).toBe(false);
    expect(assign([pic(null, like("a", 0.9))])).toEqual([{ id: null, sure: false }]);
    expect(assign([pic(null, like("a", 1, false))])[0].id).toBeNull();
  });
  it("keeps a named thing that has nothing to compare with", () => {
    expect(assign([pic("a", like("a", 1, false), like("b", 0.4))])).toEqual([{ id: "a", sure: false }]);
    expect(remarks({ id: "a", sure: false }, like("a", 1, false))[0]).toContain("couldn't compare");
  });
});

describe("SC-066-08 the words", () => {
  it("cuts packs, and asks again with what changed", () => {
    expect(chunks([1, 2, 3, 4, 5], 4)).toEqual([[1, 2, 3, 4], [5]]);
    expect(remarks({ id: null, sure: false }, undefined)[0]).toContain("Choose which");
    const again = askAgain("Navy polo", [{ what: "colour", say: "x" }]);
    expect(again).toContain("Navy polo");
    expect(again).toContain("match the colour");
    expect(askAgain("Navy polo", [])).toContain("Stay closer");
  });
});

describe("SC-066-14 drawings by Claude", () => {
  it("tells code from pictures, and asks for one drawing again under its own id", () => {
    expect(["lastseen-drawings.svg", "page.HTML", "answer.md"].map((name) => isCode({ name, type: "" }))).toEqual([true, true, true]);
    expect([{ name: "a.png", type: "image/png" }, { name: "all.zip", type: "application/zip" }].map(isCode)).toEqual([false, false]);
    expect(isCode({ name: "download", type: "image/svg+xml" })).toBe(true);
    const again = redrawAgain("Navy polo", "4b1f0c9", [{ what: "print", say: "x" }]);
    expect(again).toContain('id="ls4b1f0c9"');
    expect(again).toContain("count it");
    expect(redrawAgain("Navy polo", "4b1f0c9", [])).toContain("left out");
  });
});
