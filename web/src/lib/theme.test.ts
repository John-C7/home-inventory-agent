import { describe, expect, it } from "vitest";
import { applyTheme, readFlag, readTheme, saveFlag, saveTheme, type StorageLike } from "./theme";

const SCENARIO = "SC-027-02";

const broken: StorageLike = {
  getItem: () => { throw new Error("SecurityError"); },
  setItem: () => { throw new Error("QuotaExceededError"); },
};

function memory(): StorageLike & { data: Record<string, string> } {
  const data: Record<string, string> = {};
  return { data, getItem: (k) => data[k] ?? null, setItem: (k, v) => { data[k] = v; } };
}

describe(`${SCENARIO} theme preference survives broken storage`, () => {
  it("nothing escapes and the theme falls back to system", () => {
    expect(() => saveTheme("dark", broken)).not.toThrow();
    expect(saveTheme("dark", broken)).toBe(false);
    expect(readTheme(broken)).toBe("system");
    expect(readTheme(null)).toBe("system");
    expect(readFlag("lastseen.gitDetails", broken)).toBe(false);
    expect(saveFlag("lastseen.gitDetails", true, broken)).toBe(false);
  });

  it("a working store remembers the choice and ignores junk", () => {
    const s = memory();
    expect(saveTheme("light", s)).toBe(true);
    expect(readTheme(s)).toBe("light");
    s.data["lastseen.theme"] = "purple";
    expect(readTheme(s)).toBe("system");
  });

  it("applyTheme sets data-theme only for light or dark", () => {
    const root = { dataset: {} as DOMStringMap };
    applyTheme("dark", root);
    expect(root.dataset.theme).toBe("dark");
    applyTheme("light", root);
    expect(root.dataset.theme).toBe("light");
    applyTheme("system", root);
    expect("theme" in root.dataset).toBe(false);
  });
});

describe("git details default (SC-049-06)", () => {
  it("is on until someone turns it off", () => {
    const mem = new Map<string, string>();
    const store = { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => void mem.set(k, v) };
    expect(readFlag("k", store, true)).toBe(true);
    saveFlag("k", false, store);
    expect(readFlag("k", store, true)).toBe(false);
  });
});
