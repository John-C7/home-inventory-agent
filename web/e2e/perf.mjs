/** How much work the dashboard gives a processor, with no graphics card (spec 053). Not a test: a measuring stick.
 *
 *   node web/e2e/perf.mjs "main=http://127.0.0.1:8201" "branch=http://127.0.0.1:8202"
 *
 * Point it at running copies of lastseen on invented homes, never `data/`. It tops each up to 300 garments, then takes turns:
 * first load, opening the wardrobe, scrolling it, and opening the map and zooming. Chromium runs without a GPU and with its
 * page script slowed 4×. "cpu" is the processor time of all of Chromium's processes, painting included. */
import { chromium } from "@playwright/test";
import fs from "node:fs";

const targets = process.argv.slice(2).map((a) => { const i = a.indexOf("="); return { name: a.slice(0, i), url: a.slice(i + 1) }; });
const ROUNDS = Number(process.env.ROUNDS ?? 5);
const H = { "X-Lastseen": "1", "Content-Type": "application/json" };
const TICK = 10;                                                 // ms per clock tick on Linux
const median = (xs) => { const s = [...xs].sort((a, b) => a - b); return s[s.length >> 1]; };
const pct = (xs, p) => { const s = [...xs].sort((a, b) => a - b); return s[Math.min(s.length - 1, Math.floor(s.length * p))]; };

function cpuMs(root) {
  const kids = new Map(), ticks = new Map();
  for (const d of fs.readdirSync("/proc")) {
    if (!/^\d+$/.test(d)) continue;
    try {
      const f = fs.readFileSync(`/proc/${d}/stat`, "utf8"), rest = f.slice(f.lastIndexOf(")") + 2).split(" ");
      kids.set(+rest[1], [...(kids.get(+rest[1]) ?? []), +d]);
      ticks.set(+d, +rest[11] + +rest[12]);
    } catch { /* it ended */ }
  }
  let sum = 0;
  const walk = (p) => { sum += ticks.get(p) ?? 0; (kids.get(p) ?? []).forEach(walk); };
  walk(root);
  return sum * TICK;
}

async function fill(url) {
  const have = (await (await fetch(`${url}/api/wardrobe`)).json()).garments.length;
  const kinds = [["tee", "tops"], ["polo", "tops"], ["hoodie", "tops"], ["jeans", "bottoms"], ["chinos", "bottoms"], ["jacket", "outerwear"], ["sneakers", "footwear"], ["scarf", "hats-scarves"]];
  const colours = ["white", "navy", "grey", "olive", "blue", "black", "brown", "beige", "green"];
  const rows = Array.from({ length: Math.max(0, 300 - have) }, (_, i) => ({ line: i + 1, action: "new", name: `${colours[i % 9]} ${kinds[i % 8][0]} no ${i + 1}`, category: kinds[i % 8][1], color: colours[i % 9] }));
  for (let i = 0; i < rows.length; i += 150) {
    const r = await fetch(`${url}/api/items/bulk/apply`, { method: "POST", headers: H, body: JSON.stringify({ rows: rows.slice(i, i + 150) }) });
    if (!r.ok) throw new Error(await r.text());
  }
}

async function round(url) {
  const server = await chromium.launchServer({ headless: true, args: ["--disable-gpu"] });
  const pid = server.process().pid;
  const browser = await chromium.connect(server.wsEndpoint());
  const out = {};
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    const cdp = await page.context().newCDPSession(page);
    await cdp.send("Network.enable");
    await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
    let bytes = 0;
    const kinds = new Map();
    cdp.on("Network.responseReceived", (e) => kinds.set(e.requestId, e.type));
    cdp.on("Network.loadingFinished", (e) => { if (["Script", "Stylesheet"].includes(kinds.get(e.requestId))) bytes += e.encodedDataLength; });
    let t = Date.now();
    await page.goto(`${url}/#/`);
    await page.locator("input[type=search], .search-input").first().waitFor();
    out.load_ms = Date.now() - t;
    await page.waitForLoadState("networkidle");
    out.code_kB = bytes / 1000;

    await page.waitForTimeout(6000);                              // someone looks at Find for a moment before going on

    let c = cpuMs(pid);
    t = Date.now();
    await page.evaluate(() => { location.hash = "#/wardrobe"; });
    await page.locator(".garment, .plate").first().waitFor();
    out.wardrobe_ms = Date.now() - t;
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(400);
    out.wardrobe_cpu = cpuMs(pid) - c;

    await page.mouse.move(400, 500);
    await page.evaluate(() => { window.f = []; let last = performance.now(); const step = (n) => { window.f.push(n - last); last = n; requestAnimationFrame(step); }; requestAnimationFrame(step); });
    c = cpuMs(pid);
    for (let i = 0; i < 90; i++) { await page.mouse.wheel(0, i < 45 ? 220 : -220); await page.waitForTimeout(16); }
    const frames = await page.evaluate(() => window.f);
    out.scroll_cpu = cpuMs(pid) - c;
    out.scroll_p95 = pct(frames, 0.95);
    out.scroll_late = frames.filter((x) => x > 34).length;

    c = cpuMs(pid);
    await page.evaluate(() => { location.hash = "#/map"; });
    await page.locator(".map-page .plan-svg").waitFor();
    await page.waitForLoadState("networkidle");
    for (const name of ["Zoom in", "Zoom in", "Zoom in", "Zoom out", "Zoom out", "Zoom out"]) { await page.getByRole("button", { name }).click(); await page.waitForTimeout(300); }
    out.map_cpu = cpuMs(pid) - c;
  } finally {
    await browser.close();
    await server.close();
  }
  return out;
}

for (const t of targets) await fill(t.url);
const got = Object.fromEntries(targets.map((t) => [t.name, []]));
for (let r = 0; r < ROUNDS; r++) for (const t of r % 2 ? [...targets].reverse() : targets) got[t.name].push(await round(t.url));
const keys = Object.keys(got[targets[0].name][0]);
console.log(JSON.stringify(Object.fromEntries(targets.map((t) => [t.name, Object.fromEntries(keys.map((k) => [k, Math.round(median(got[t.name].map((x) => x[k])) * 10) / 10]))])), null, 1));
console.log(JSON.stringify(got));
