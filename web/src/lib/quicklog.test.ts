import { describe, expect, it } from "vitest";
import { both, canBoth, isStale, needsConfirm, normalise, pick, prune, repeats, type QuickPreview, type QuickRow } from "./quicklog";

const SCENARIO = "SC-029-10";

const keysRow: QuickRow = {
  text: "keys",
  match: { id: "house-keys", name: "House keys", category: "keys" },
  alternatives: [{ id: "car-key-fob", name: "Car key fob", category: "keys" }, { id: "keyboard", name: "Keyboard", category: "electronics" }],
};
const preview: QuickPreview = { text: "keys in the key bowl", items: [keysRow] };

describe(`${SCENARIO} quick-log choices and the second Enter`, () => {
  it("maps a chunk to the picked alternative, or to both", () => {
    expect(pick({}, keysRow, "car-key-fob")).toEqual({ keys: "car-key-fob" });
    expect(both({}, keysRow, "car-key-fob")).toEqual({ keys: ["house-keys", "car-key-fob"] });
    expect(both({}, { ...keysRow, match: null }, "car-key-fob")).toEqual({ keys: "car-key-fob" });
  });

  it("offers + both only for the same kind of thing", () => {
    expect(canBoth(keysRow, keysRow.alternatives[0])).toBe(true);
    expect(canBoth(keysRow, keysRow.alternatives[1])).toBe(false);
    expect(canBoth({ ...keysRow, also: [keysRow.alternatives[0]] }, keysRow.alternatives[0])).toBe(false);
    expect(canBoth({ ...keysRow, match: null }, keysRow.alternatives[0])).toBe(false);
  });

  it("marks the preview stale once the text differs from what it parsed", () => {
    expect(normalise("  keys   in the  key bowl ")).toBe("keys in the key bowl");
    expect(isStale(preview, "keys in the key bowl ")).toBe(false);
    expect(isStale(preview, "keys in the key bow")).toBe(true);
    expect(isStale(null, "anything")).toBe(true);
  });

  it("drops choices for chunks that are gone", () => {
    expect(prune({ keys: "car-key-fob", wallet: "passport" }, preview)).toEqual({ keys: "car-key-fob" });
    expect(prune({ keys: "car-key-fob" }, null)).toEqual({});
  });

  it("asks for a second Enter before logging a repeat use", () => {
    const used: QuickPreview = { text: "used watch", items: [{ text: "watch", match: { id: "w", name: "Watch" }, alternatives: [], used_today: 1 }] };
    expect(repeats(used)).toHaveLength(1);
    expect(needsConfirm(used, "used watch", null)).toBe(true);
    expect(needsConfirm(used, "used watch", "used watch")).toBe(false);   // the second Enter
    expect(needsConfirm(used, "used watches", null)).toBe(false);         // stale: the server decides
    expect(needsConfirm(preview, "keys in the key bowl", null)).toBe(false);
  });
});
