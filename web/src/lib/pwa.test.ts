import { describe, expect, it, vi } from "vitest";
import { ownBase } from "./host";
import { codeFrom, tidyCode } from "./pwa";

const CODE = "SC-054-10", WORKER = "SC-054-09";

describe(`the pairing code (${CODE})`, () => {
  it("reads the code however it's typed", () => {
    for (const t of ["K7QM-4TXP", "k7qm4txp", " k7qm 4txp ", "K7QM–4TXP"]) expect(tidyCode(t)).toBe("K7QM-4TXP");
    for (const t of ["", "K7QM-4TX", "K7QM-4TXPA", "K7QM-4TX0", "K7QM-4TXI"]) expect(tidyCode(t)).toBe("");
  });
  it("finds it in the link", () => {
    expect(codeFrom("#/pair/k7qm-4txp")).toBe("K7QM-4TXP");
    for (const h of ["", "#/", "#/pair/", "#/pair/nope", "#/pair/%E0%A4%A", "#/items/K7QM-4TXP"]) expect(codeFrom(h)).toBe("");
  });
  it("knows this computer's own names", () => {
    expect(ownBase("http://127.0.0.1:8000")).toBeNull();
    expect(ownBase("http://localhost:5173")).toBeNull();
    expect(ownBase("https://mac.tail1.ts.net")).toBe("https://mac.tail1.ts.net");
  });
});

/** public/sw.js, run with a pretend cache and network. */
async function worker() {
  const fs = "node:fs";                                      // no @types/node here, as in contrast.test.ts
  const { readFileSync } = await import(/* @vite-ignore */ fs) as { readFileSync: (p: URL, e: string) => string };
  const code = readFileSync(new URL("../../public/sw.js", import.meta.url), "utf8");
  const kept = new Map<string, Response>();
  const path = (r: string | { url: string }) => new URL(typeof r === "string" ? r : r.url, "https://x.ts.net").pathname;
  const network = vi.fn(async (r: string | { url: string }) => {
    const res = new Response(path(r) === "/" ? `<script src="/assets/a-1.js"></script><link href="/assets/a-1.css">` : `file ${path(r)}`);
    Object.defineProperty(res, "url", { value: `https://x.ts.net${path(r)}` });
    return res;
  });
  const cache = {
    put: async (r: string | { url: string }, v: Response) => { kept.set(path(r), v); },
    match: async (r: string | { url: string }) => kept.get(path(r))?.clone(),
    addAll: async (rs: string[]) => { for (const r of rs) kept.set(path(r), await network(r)); },
    keys: async () => [...kept.keys()].map((k) => ({ url: `https://x.ts.net${k}` })),
    delete: async (r: { url: string }) => kept.delete(path(r)),
  };
  const on: Record<string, (e: unknown) => void> = {};
  const self = { addEventListener: (n: string, f: (e: unknown) => void) => { on[n] = f; }, location: { origin: "https://x.ts.net" }, skipWaiting: async () => undefined, clients: { claim: async () => undefined } };
  const caches = { open: async () => cache, keys: async () => ["lastseen-shell-1"], delete: async () => true };
  new Function("self", "caches", "fetch", code)(self, caches, network);
  const waits: Promise<unknown>[] = [];
  const waitUntil = (p: Promise<unknown>) => { waits.push(p); };
  const get = (p: string, mode = "cors", method = "GET") => {
    let answer: Promise<Response> | undefined;
    on.fetch({ request: { url: `https://x.ts.net${p}`, mode, method }, waitUntil, respondWith: (r: Promise<Response>) => { answer = r; } });
    return answer;
  };
  on.install({ waitUntil });
  await Promise.all(waits);
  return { kept, network, get, settle: () => Promise.all(waits) };
}

describe(`the worker (${WORKER})`, () => {
  it("keeps the page and the files it names when it's installed", async () => {
    expect([...(await worker()).kept.keys()].sort()).toEqual(["/", "/assets/a-1.css", "/assets/a-1.js"]);
  });
  it("never touches the API, a write, or another site", async () => {
    const w = await worker();
    for (const p of ["/api/items", "/api/photos/abc", "/api/health"]) expect(w.get(p)).toBeUndefined();
    expect(w.get("/api/items", "navigate")).toBeUndefined();
    expect(w.get("/assets/x.js", "cors", "POST")).toBeUndefined();
    await w.settle();
    expect([...w.kept.keys()].some((k) => k.startsWith("/api"))).toBe(false);
  });
  it("asks the computer for the page, and opens the kept one when it doesn't answer", async () => {
    const w = await worker();
    w.network.mockClear();
    expect(await (await w.get("/", "navigate")!).text()).toContain("a-1.js");
    expect(w.network).toHaveBeenCalledTimes(1);
    w.network.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    expect(await (await w.get("/", "navigate")!).text()).toContain("a-1.js");
    vi.useFakeTimers();
    w.network.mockReturnValueOnce(new Promise(() => undefined));       // asleep: neither an answer nor an error
    const slow = w.get("/", "navigate")!;
    await vi.advanceTimersByTimeAsync(4100);
    vi.useRealTimers();
    expect(await (await slow).text()).toContain("a-1.js");
  });
  it("takes hashed files from the cache, and drops the oldest past 150", async () => {
    const w = await worker();
    w.network.mockClear();
    await w.get("/assets/a-1.js");
    expect(w.network).not.toHaveBeenCalled();
    for (let i = 0; i < 160; i++) { await w.get(`/assets/b-${i}.js`); await w.settle(); }
    expect(w.kept.size).toBeLessThanOrEqual(151);
    expect(w.kept.has("/")).toBe(true);
    expect(w.kept.has("/assets/b-159.js")).toBe(true);
  });
});
