import { describe, expect, it } from "vitest";
import type { Garment } from "../types";
import { ALL, closetLine, colourHex, filterClothes, firstClothes, groupClothes, isDark, pooled, WASH } from "./closet";
import { ART_KINDS, artFor, garmentArt } from "./garmentArt";

const g = (name: string, category: string, color = "", tag = "aaaaaaa", state = "clean") => ({
  tag, laundry: { state }, item: { id: name, name, color, brand: "", category, category_path: ["Clothing", category === "tops" ? "Tops" : category] } }) as unknown as Garment;
const some = [g("Running shoes", "footwear"), g("White tee", "tops", "white", "4b1f0c9", "needs_wash"), g("Blue jeans", "bottoms", "blue"), g("Navy polo", "tops", "navy")];

describe("the closet", () => {
  it("SC-053-12 groups top to toe, filters and finds", () => {
    const SCENARIO = "SC-053-12";
    expect(SCENARIO).toBeTruthy();
    expect(groupClothes(some).map((x) => x.id)).toEqual(["tops", "bottoms", "footwear"]);
    expect(groupClothes(some)[0].garments.map((x) => x.item.name)).toEqual(["Navy polo", "White tee"]);
    const names = (show: string, q: string) => filterClothes(some, show, q).map((x) => x.item.name);
    expect(names("tops", "")).toEqual(["White tee", "Navy polo"]);
    expect(names(WASH, "")).toEqual(["White tee"]);
    expect(names(ALL, "NAVY po")).toEqual(["Navy polo"]);
    expect(names(ALL, "#4b1f")).toEqual(["White tee"]);
    expect(names(ALL, "4b1")).toEqual([]);
    const first = firstClothes(groupClothes(some), 1);
    expect([first.more, first.shelves.length, first.shelves[0].garments.length, first.shelves[0].total]).toEqual([true, 1, 1, 2]);
    expect(firstClothes(groupClothes(some), 4).more).toBe(false);
    expect(closetLine(15, 2)).toBe("15 pieces, 2 need a wash");
    expect(closetLine(1, 0)).toBe("1 piece, all clean enough to wear");
  });

  it("SC-053-13 draws every garment", () => {
    const SCENARIO = "SC-053-13";
    expect(SCENARIO).toBeTruthy();
    const want: Record<string, string> = { "White tee": "tee", "Black t-shirt": "tee", "Navy polo": "polo", "Grey hoodie": "hoodie", "Blue oxford shirt": "shirt",
      "Linen shirt": "shirt", "Blue jeans": "trousers", "Black chinos": "trousers", "Rain jacket": "jacket", "Navy blazer": "blazer", "White sneakers": "sneaker",
      "Brown boots": "boot", "Wool beanie": "beanie", "Cotton kurta": "kurta", "Silk saree": "saree", "Flip-flops": "sandal", "Chappals": "sandal", "Red dress": "dress",
      "Denim shorts": "shorts", "Wool scarf": "scarf", "Grey sweatshirt": "sweater", "Checked socks": "socks" };
    for (const [name, kind] of Object.entries(want)) expect([name, artFor(name)]).toEqual([name, kind]);
    expect(artFor("Uniqlo Airism", "tops")).toBe("tee");
    expect(artFor("Mystery")).toBe("hanger");
    for (const k of ART_KINDS) expect(garmentArt(k).body).toMatch(/^M.*Z$/);
  });

  it("knows its colours", () => {
    expect(colourHex("Navy")).toBe("#1f2d4d");
    expect(colourHex("gray")).toBe(colourHex("grey"));
    expect(colourHex("sparkly")).toBeNull();
    expect([isDark("#1f2d4d"), isDark("#f4f4f2")]).toEqual([true, false]);
  });

  it("runs a few at a time, in order", async () => {
    let now = 0, most = 0;
    const started: number[] = [];
    await pooled([1, 2, 3, 4, 5], 2, async (n) => { started.push(n); most = Math.max(most, ++now); await new Promise((r) => setTimeout(r, 2)); now--; });
    expect(most).toBe(2);
    expect(started).toEqual([1, 2, 3, 4, 5]);
  });

  it("SC-053-15 has nothing that moves for show", async () => {
    const SCENARIO = "SC-053-15";
    expect(SCENARIO).toBeTruthy();
    const fs = "node:fs";                                    // no @types/node here, as in contrast.test.ts
    const { readFileSync } = await import(/* @vite-ignore */ fs) as { readFileSync: (p: URL, e: string) => string };
    const css = ["tokens", "base", "components", "pages", "utilities"].map((f) => readFileSync(new URL(`../styles/${f}.css`, import.meta.url), "utf8"))
      .join("\n").replace(/\/\*[\s\S]*?\*\//g, "");
    expect(css).not.toMatch(/backdrop-filter|blur\(|transition\s*:/);
    expect([...css.matchAll(/animation\s*:\s*([\w-]+)/g)].every((m) => m[1] === "spin")).toBe(true);
    expect([...css.matchAll(/@keyframes\s+([\w-]+)/g)].map((m) => m[1])).toEqual(["spin"]);
  });
});
