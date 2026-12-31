import { expect, type Page, test, type TestInfo } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { startComputer } from "../test/computer";

/** SC-061-10: every screen, with the sample home behind it. Pictures go to dist/shots. */
const APP = "https://app.test", HOME = "https://home.tail1.ts.net", dist = path.resolve(__dirname, "../dist/web");
const TYPES: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".png": "image/png", ".ico": "image/x-icon", ".wasm": "application/wasm" };

async function app(page: Page) {
  await page.route(`${APP}/**`, (route) => {
    const p = path.join(dist, new URL(route.request().url()).pathname), file = path.extname(p) && fs.existsSync(p) ? p : path.join(dist, "index.html");
    return route.fulfill({ body: fs.readFileSync(file), contentType: TYPES[path.extname(file)] ?? "application/octet-stream" });
  });
}
async function serve(page: Page, address: string, away: { now: boolean }) {
  await app(page);
  // A browser may only ask lastseen from lastseen's own page. A phone app has no such rule, so stand in between.
  const open = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*, Authorization", "Access-Control-Allow-Methods": "*" };
  await page.route(`${HOME}/**`, async (route) => {
    const r = route.request();
    if (away.now) return route.abort();
    if (r.method() === "OPTIONS") return route.fulfill({ status: 204, headers: open });
    const { origin: _o, referer: _r, host: _h, ...headers } = await r.allHeaders();
    for (const k of Object.keys(headers)) if (k.startsWith("sec-") || k.startsWith(":")) delete headers[k];
    const answer = await fetch(r.url().replace(HOME, address), { method: r.method(), headers: { ...headers, "X-Forwarded-For": "100.64.0.9" }, body: r.postData() ?? undefined });
    return route.fulfill({ status: answer.status, headers: { ...open, "content-type": answer.headers.get("content-type") ?? "application/json" }, body: Buffer.from(await answer.arrayBuffer()) });
  });
}

const camera = (page: Page, info: TestInfo) => async (name: string) => {
  await page.waitForTimeout(400);
  const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(over, `${name} is wider than the phone`).toBeLessThanOrEqual(0);
  // A plate that shows neither a picture nor a drawing, or a tab whose name is cut off, is easy to miss in a list of files.
  const small = await page.evaluate(() => [...document.querySelectorAll("svg[viewBox='0 0 100 100']")].filter((e) => {
    // A screen that's behind this one has no size at all.
    const b = e.getBoundingClientRect(), plate = e.parentElement!.parentElement!.getBoundingClientRect();
    return plate.width > 0 && (b.width < 24 || b.height < 24);
  }).length);
  expect(small, `${name} has pictures too small to see`).toBe(0);
  for (const tab of await page.getByRole("tab").all()) if (await tab.isVisible()) expect(await tab.evaluate((e) => [...e.querySelectorAll("*")].every((x) => x.getBoundingClientRect().bottom <= window.innerHeight + 0.5)), `${name}: a tab's name is cut off`).toBe(true);
  await page.screenshot({ path: `dist/shots/${name}-${info.project.name}.png` });
};

/** Spec 064: a home that's only on this phone. Nothing but the app itself can be reached. */
test("without a computer", async ({ page }, info) => {
  const shot = camera(page, info), errors: string[] = [], asked: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.route(/.*/, (route) => { asked.push(route.request().url()); return route.abort(); });
  await app(page);
  await page.goto(`${APP}/`);
  await expect(page.getByRole("button", { name: "Start on this phone" })).toBeVisible();
  await shot("0-start");
  await page.getByRole("button", { name: "Start on this phone" }).click();
  await page.getByRole("button", { name: "Study" }).click();
  await shot("0-start-rooms");
  await page.getByRole("button", { name: "Start", exact: true }).click();
  const things: [string, string, RegExp][] = [["wardrobe", "Navy hoodie", /^Wardrobe/], ["wardrobe", "Blue jeans", /^Wardrobe/], ["wardrobe", "White shirt", /^Wardrobe/],
    ["shoes", "Brown boots", /^Shoe rack/], ["shoes", "White sneakers", /^Shoe rack/], ["desk", "Laptop", /^Desk/], ["desk", "Headphones", /^Desk/], ["desk", "Coffee mug", /^Desk/]];
  for (const [into, name, where] of things) {
    await page.goto(`${APP}/add?collection=${into}`);
    await page.getByLabel("What is it?").fill(name);
    if (name === "Coffee mug") await shot("0-add-to-desk");
    if (name === "Headphones") {
      await page.getByRole("button", { name: "Product details" }).click();
      await page.getByLabel("Brand").fill("Lumen Audio");
      await page.getByLabel("Product code").fill("LA-200");
      await page.getByLabel("Shop link").fill("https://shop.example.com/la-200");
      await shot("0-add-details");
      await page.getByRole("button", { name: "Done" }).click();
    }
    await page.getByRole("button", { name: where }).first().click();
    await expect(page.getByRole("button", { name: "Undo" })).toBeVisible();
  }
  await page.goto(`${APP}/`);
  await expect(page.getByRole("button", { name: /^Coffee mug/ })).toBeVisible();
  await page.getByRole("button", { name: /^Headphones/ }).click();
  await expect(page.getByRole("button", { name: "Buy again" })).toBeVisible();
  await shot("0-product");
  await page.goto(`${APP}/`);
  await expect(page.getByRole("button", { name: /^Coffee mug/ })).toBeVisible();
  await shot("0-find");
  await page.getByRole("tab", { name: /Catalog/ }).click();
  await expect(page.getByRole("button", { name: "Desk, 3 things" })).toBeVisible();
  await shot("0-catalog");
  await page.getByRole("button", { name: "Wardrobe, 3 pieces" }).click();
  await expect(page.getByRole("button", { name: /Blue jeans/ }).last()).toBeVisible();
  await shot("0-wardrobe");
  await page.goto(`${APP}/places`);
  await expect(page.getByRole("button", { name: "Desk, 3 things" })).toBeVisible();
  await shot("0-places");
  await page.goto(`${APP}/this-phone`);
  await expect(page.getByText("Your home is on this phone")).toBeVisible();
  await shot("0-this-phone");
  expect(errors).toEqual([]);
  expect(asked.filter((u) => u.startsWith("http"))).toEqual([]);
});

test("every screen", async ({ page }, info) => {
  const computer = await startComputer(), away = { now: false }, errors: string[] = [], shot = camera(page, info);
  page.on("pageerror", (e) => errors.push(String(e)));
  try {
    await serve(page, computer.address, away);
    await page.goto(`${APP}/pair`);
    await expect(page.getByRole("button", { name: "Scan the code" })).toBeVisible();
    await shot("1-pair");
    const { code } = await computer.api("POST", "/api/devices/code");
    await page.getByLabel("Address").fill(HOME);
    await page.getByLabel("Code", { exact: true }).fill(code);
    await page.getByRole("button", { name: "Pair", exact: true }).click();
    const find = page.getByLabel("Where did I last see…");
    await expect(find).toBeVisible();
    await expect(page.getByRole("button", { name: /^Wallet/ })).toBeVisible();
    await shot("2-find");
    await find.fill("walet");
    await page.getByRole("button", { name: /^Wallet/ }).click();
    await expect(page.getByRole("button", { name: "It's still here" })).toBeVisible();
    await shot("3-thing");
    await page.getByRole("button", { name: "It's somewhere else" }).click();
    await expect(page.getByLabel("Find a place")).toBeVisible();
    await shot("4-where");
    away.now = true;
    await page.getByLabel("Find a place").fill("office");
    await page.getByRole("button", { name: /^Office/ }).first().click();
    await expect(page.getByRole("button", { name: "Undo" })).toBeVisible();
    await shot("5-logged-offline");
    await page.goto(`${APP}/this-phone`);                       // as if the app was closed and opened again
    await expect(page.getByText(/^Wallet: At the office/)).toBeVisible();
    await shot("6-waiting");
    away.now = false;
    await page.getByRole("button", { name: "Sync now" }).click();
    await expect(page.getByText(/It has everything you did here/)).toBeVisible();
    expect((await computer.api("GET", "/api/items/wallet")).last_seen.location).toBe("office");
    await page.goto(`${APP}/catalog`);
    await expect(page.getByRole("button", { name: /^Shoe rack, 3 pairs/ })).toBeVisible();
    await shot("8-catalog");
    await page.goto(`${APP}/places`);
    await shot("9-places");
    await page.goto(`${APP}/add`);
    await page.getByLabel("What is it?").fill("Blue umbrella");
    await shot("7-add");
    expect(errors).toEqual([]);
  } finally {
    await computer.end();
  }
});
