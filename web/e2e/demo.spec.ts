import { expect, type Locator, test } from "@playwright/test";
import fs from "node:fs";
import { H } from "./helpers";

/** The stills behind the README's demo, on the invented sample home. `scripts/demo_video.py` turns them into the video. */
test("a tour for the README", async ({ page }) => {
  const dir = "shots/demo", steps: { scene: string; file: string; at: number[] | null; press: boolean }[] = [];
  fs.mkdirSync(dir, { recursive: true });
  let scene = "find", at: number[] | null = null;
  const still = async (press = false) => {
    const file = `${String(steps.length).padStart(3, "0")}.png`;
    await page.screenshot({ path: `${dir}/${file}` });
    steps.push({ scene, file, at, press });
  };
  const press = async (what: Locator) => {
    const b = (await what.boundingBox())!;
    at = [b.x + Math.min(b.width / 2, 90), b.y + b.height / 2];
    await still(true);
    await what.click();
    await page.mouse.move(at[0], at[1]);
  };
  const settle = () => page.waitForTimeout(350);
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: "light" });

  await page.goto("/#/");
  await expect(page.locator(".hand .gp").first()).toBeVisible();
  await settle();
  await still();
  const words = "water bottle";
  for (let i = 1; i <= words.length; i++) {
    await page.locator("#q").fill(words.slice(0, i));
    if (i === words.length) { await expect(page.locator(".answer.primary")).toContainText("Water bottle"); await settle(); }
    await still();
  }

  scene = "map";
  await page.goto("/#/map");
  const desk = page.locator(".plan-svg").getByRole("button", { name: /^Desk/ }).first();
  await expect(desk).toBeVisible();
  await settle();
  await press(desk);
  await expect(page.getByRole("heading", { name: "Desk", exact: true })).toBeVisible();
  await settle();
  await still();

  scene = "catalog";
  await page.goto("/#/catalog");
  await expect(page.locator('[data-kind="wardrobe"] .gp').first()).toBeVisible();
  await settle();
  await press(page.locator('[data-kind="wardrobe"]').getByRole("link", { name: "Wardrobe", exact: true }));
  await expect(page.locator(".plate").first()).toBeVisible();
  await settle();
  await still();

  scene = "product";
  const items = await (await page.request.get("/api/items")).json(), list = Array.isArray(items) ? items : items.items;
  const id = list.find((i: { name: string }) => i.name === "White sneakers").id, there = `/api/items/${id}`;
  await page.request.patch(there, { headers: H, data: { product: { code: "WS-43", links: [{ url: "https://shop.example.com/white-sneakers" }] } } });
  try {
    await page.goto(`/#/item/${id}`);
    const product = page.getByRole("region", { name: "The product" });
    await page.setViewportSize({ width: 1280, height: 900 });
    await expect(product.getByRole("link", { name: "Buy again" })).toBeVisible();
    await settle();
    await page.screenshot({ path: `${dir}/product.png` });
    await page.setViewportSize({ width: 1280, height: 720 });
    await product.scrollIntoViewIfNeeded();
    await settle();
    const buy = (await product.getByRole("link", { name: "Buy again" }).boundingBox())!;
    at = [buy.x + buy.width / 2, buy.y + buy.height / 2];
    await still(true);
    await press(product.getByRole("button", { name: "Find it in shops…" }));
    await expect(page.getByRole("dialog")).toBeVisible();
    await settle();
    await still();
  } finally { await page.request.patch(there, { headers: H, data: { product: null } }); }
  fs.writeFileSync(`${dir}/steps.json`, JSON.stringify(steps));
});
