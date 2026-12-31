import { beforeAll, describe, expect, it } from "vitest";
import { cleanUrl, linkOf, readScan, searchUrl, shareText, shopOf, typed, withLink } from "./product";

const SCENARIO = "SC-067-02", SHARING = "SC-067-10";
let cases: [string, string | null][] = [];
beforeAll(async () => {
  const fs = "node:fs";                                      // no @types/node here, as in contrast.test.ts
  const { readFileSync } = await import(/* @vite-ignore */ fs) as { readFileSync: (p: URL, e: string) => string };
  cases = JSON.parse(readFileSync(new URL("../../../backend/tests/fixtures/links.json", import.meta.url), "utf-8"));
});
const samba = "https://www.adidas.co.uk/samba";

describe(`${SCENARIO} addresses`, () => {
  it("are read as the computer reads them", () => {
    expect(cases.length).toBeGreaterThan(30);
    expect(cases.map(([a]) => [a, cleanUrl(a)])).toEqual(cases);
    expect(cleanUrl(`https://shop.example.com/${"a".repeat(900)}`)).toBeNull();
    expect(cleanUrl("https://shop.example.com/\ud800")).toBeNull();
  });
  it("say which shop", () => {
    expect([samba, "https://shop.example.com/a", "https://amazon.in/x"].map(shopOf)).toEqual(["adidas.co.uk", "example.com", "amazon.in"]);
  });
  it("keep the very product first", () => {
    const p = withLink({ code: "1", links: [{ url: "https://a.com/", similar: true }] }, { url: samba })!;
    expect(p.code).toBe("1");
    expect(linkOf(p)).toBe(samba);
    expect(p.links!.map((l) => l.url)).toEqual([samba, "https://a.com/"]);
    expect(withLink({ links: Array.from({ length: 6 }, (_, n) => ({ url: `https://a.com/${n}` })) }, { url: samba })).toBeNull();
  });
  it("come from what's typed or scanned", () => {
    expect(typed("", " ")).toEqual({});
    expect(typed(" B75806 ", "adidas.co.uk/samba")).toEqual({ product: { code: "B75806", links: [{ url: "https://adidas.co.uk/samba" }] } });
    expect(typed("", "samba")).toHaveProperty("problem");
    expect(readScan("4066746633801")).toEqual({ code: "4066746633801" });
    expect(readScan(`${samba}?utm_source=qr`)).toEqual({ url: samba });
    expect(readScan("http://192.168.0.1/")).toBeNull();
    expect(readScan("WIFI:S:home;P:secret;;")).toBeNull();
  });
});

describe(`${SHARING} what a friend gets`, () => {
  const mine = { name: "White sneakers", brand: "Adidas", model: "Samba OG", color: "white", product: { code: "B75806", links: [{ url: samba }] },
    location: { phrase: "in the hall cupboard" }, notes: "gift from Asha", purchase: { price: 4321, serial: "SN-77" } };
  it("is the product and nothing of yours", () => {
    expect(shareText(mine)).toBe(`White sneakers: Adidas Samba OG\nProduct code B75806\n${samba}`);
    expect(shareText({ name: "Samba OG", color: "white" })).toBe("Samba OG, white");
    expect(shareText({ name: "Tee", product: { links: [{ url: samba, similar: true }] } })).toBe(`Tee\nSomething like it: ${samba}`);
    expect(searchUrl(mine)).toBe("https://www.google.com/search?q=Adidas%20Samba%20OG%20white%20B75806");
  });
});
