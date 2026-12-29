import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { Client, readAddress, readLink } from "../src/core/client";
import { recentPlaces, search, searchPlaces } from "../src/core/search";
import type { Item, Place } from "../src/core/types";
import { ago } from "../src/core/words";
import { TOKENS } from "../src/ui/tokens";

const thing = (id: string, more: Partial<Item> = {}): Item => ({
  id, name: id, brand: null, model: null, category: "", color: null, notes: null, importance: "normal", photo: null, home: null, owner: null,
  container: null, tags: [], aliases: [], pinned: false, archived: false, is_container: false, last_seen: null, ...more,
});
const seen = (location: string, at: string) => ({ location, at, source: "manual", photo: null });

describe("SC-061-02 finding without the computer", () => {
  const items = [thing("House keys", { aliases: ["door keys"], last_seen: seen("bowl", "2026-12-28T10:00:00Z") }), thing("Keyboard", { brand: "Logi" }),
    thing("Café mug", { color: "blue" }), thing("Wallet", { pinned: true, last_seen: seen("bag", "2026-12-01T10:00:00Z") }), thing("Old keys", { archived: true })];
  const names = (q: string) => search(items, q).map((i) => i.name);
  it("finds by name, other names, brand and colour, with accents and typing mistakes", () => {
    expect(names("keys")[0]).toBe("House keys");
    expect(names("dor keys")).toEqual(["House keys"]);
    expect(names("walelt")).toEqual(["Wallet"]);
    expect(names("cafe")).toEqual(["Café mug"]);
    expect(names("blue mug")).toEqual(["Café mug"]);
    expect(names("logi")).toEqual(["Keyboard"]);
    expect(names("blue keys")).toEqual([]);                       // every word has to fit
    expect(names("zzz")).toEqual([]);
  });
  it("shows pinned things and what moved last when nothing is typed, and never what's archived", () => {
    expect(names("")).toEqual(["Wallet", "House keys", "Keyboard", "Café mug"]);
  });
  it("offers places used lately first, and never a person or the whole home", () => {
    const place = (id: string, kind: string, p: string[]): Place => ({ id, name: p.at(-1)!, kind, parent: null, phrase: p.at(-1)!, path: p });
    const places = [place("home", "home", ["Home"]), place("hall", "room", ["Home", "Hall"]), place("bowl", "spot", ["Home", "Hall", "Key bowl"]),
      place("bag", "virtual", ["Home", "Bag"]), place("priya", "person", ["Home", "Priya"])];
    expect(recentPlaces(items)).toEqual(["bowl", "bag"]);
    expect(searchPlaces(places, "", ["bowl", "bag"]).map((p) => p.id)).toEqual(["bowl", "bag", "hall"]);
    expect(searchPlaces(places, "hall bowl").map((p) => p.id)).toEqual(["bowl"]);
    expect(searchPlaces(places, "priya")).toEqual([]);
  });
});

describe("SC-061-01 the address and the code", () => {
  it("reads the QR code, and only an address where nobody can read the key on the way", () => {
    expect(readLink("https://PC.tail1.ts.net/#/pair/abcd-efgh")).toEqual({ address: "https://pc.tail1.ts.net", code: "ABCD-EFGH" });
    for (const bad of ["http://pc.tail1.ts.net/#/pair/ABCD-EFGH", "https://pc.tail1.ts.net/", "javascript:alert(1)", "https://a.b/#/pair/", "https://a.b/x#/pair/ABCD-EFGH"]) expect(readLink(bad), bad).toBeNull();
    expect(readAddress(" pc.tail1.ts.net/ ")).toBe("https://pc.tail1.ts.net");
    for (const bad of ["http://pc.tail1.ts.net", "https://user:pw@pc.ts.net", "localhost", "https://pc.ts.net/x", ""]) expect(readAddress(bad), bad).toBeNull();
  });
  it("doesn't take a sign-in page or a proxy's error for lastseen", async () => {
    const says = (status: number, text: string) => new Client("https://x.ts.net", "k", (async () => new Response(text, { status })) as typeof fetch).call("GET", "/api/changes");
    expect((await says(200, "<html>Sign in</html>")).type).toBe("nothing");
    expect((await says(404, "{}")).type).toBe("nothing");
    expect((await says(503, '{"error":"busy","detail":"Busy."}'))).toMatchObject({ type: "nothing", why: "Busy." });
    expect((await says(404, '{"error":"not_found","detail":"No."}'))).toMatchObject({ type: "refused", status: 404 });
  });
  it("never follows an answer that sends it elsewhere, with its key", async () => {
    let asked: RequestInit = {};
    await new Client("https://x.ts.net", "k", (async (_: string, i: RequestInit) => { asked = i; return new Response("{}"); }) as typeof fetch).call("GET", "/api/changes");
    expect(asked).toMatchObject({ redirect: "error", credentials: "omit" });
  });
  it("gives up on an answer that never comes", async () => {
    const never = ((_: string, i: RequestInit) => new Promise((__, no) => i.signal!.addEventListener("abort", () => no(new Error("aborted"))))) as unknown as typeof fetch;
    expect((await new Client("https://x.ts.net", "k", never, 20).call("GET", "/api/health")).type).toBe("nothing");
  });
});

it("SC-061-09: the colours are the dashboard's", () => {
  const css = fs.readFileSync(path.resolve(__dirname, "../../web/src/styles/tokens.css"), "utf8");
  for (const [name, [light, dark]] of Object.entries(TOKENS)) expect(css, name).toContain(`--${name}: light-dark(${light}, ${dark})`);
});

it("says how long ago the way the dashboard does", () => {
  const now = Date.parse("2026-12-29T12:00:00Z");
  expect(["2026-12-29T11:59:50Z", "2026-12-29T11:20:00Z", "2026-12-28T12:00:00Z", "2026-12-20T12:00:00Z"].map((t) => ago(t, now)))
    .toEqual(["just now", "40 min ago", "24 h ago", "9 d ago"]);
});
