import { expect, test } from "@playwright/test";
import { H, noSideways, shot, watchErrors } from "./helpers";

/** Spec 062 (SC-062-09) on the invented sample home: the cabinet, the shoe rack and the desk. */
const LAMP = "M62 10 L88 36 C82 42 74 44 67 41 L60 48 L42 30 L49 23 C52 17 56 13 62 10 Z M44 32 L50 38 L30 58 L46 80 H66 V88 H20 V80 H37 L20 57 Z";

test("the cabinet opens on three collections", async ({ page }, info) => {
  const noErrors = watchErrors(page);
  await page.goto("/#/catalog");
  await expect(page.locator(".cabinet-part")).toHaveCount(3);
  await expect(page.locator('[data-kind="wardrobe"] .gp')).toHaveCount(8);
  await expect(page.locator('[data-kind="shoes"] .gp')).toHaveCount(3);
  await noSideways(page);
  await shot(page, info, "catalog");
  await page.locator('[data-kind="desk"]').scrollIntoViewIfNeeded();
  await shot(page, info, "catalog-lower");
  await page.getByRole("link", { name: "Shoe rack", exact: true }).first().click();
  await expect(page.getByRole("heading", { name: "Shoe rack" })).toBeVisible();
  await expect(page.locator(".plate")).toHaveCount(3);
  await expect(page.locator(".plate", { hasText: "Brown boots" })).toContainText("Shoe rack, Hall");
  await noSideways(page);
  await shot(page, info, "shoes");
  noErrors();
});

test("a thing gets on the desk from a photo, is used, moved and taken off", async ({ page }, info) => {
  const noErrors = watchErrors(page);
  await page.goto("/#/desk");
  await expect(page.locator(".plate", { hasText: "Keyboard" })).toBeVisible();
  await noSideways(page);
  await shot(page, info, "desk");
  const b64 = await page.evaluate((d) => {
    const c = document.createElement("canvas");
    c.width = 900; c.height = 900;
    const g = c.getContext("2d")!;
    g.fillStyle = "#d8d2c6"; g.fillRect(0, 0, 900, 900);
    g.translate(90, 90); g.scale(7.2, 7.2); g.fillStyle = "#b8332f"; g.fill(new Path2D(d));
    return c.toDataURL("image/jpeg", 0.92).split(",")[1];
  }, LAMP);
  await page.getByRole("button", { name: "Add from photos" }).click();
  const dialog = page.getByRole("dialog", { name: "Add desk things from photos" });
  await dialog.locator("input[type=file][multiple]").setInputFiles([{ name: "lamp.jpg", mimeType: "image/jpeg", buffer: Buffer.from(b64, "base64") }]);
  await expect(dialog.locator(".closet-rows .gp:not(.gp-photo)")).toHaveCount(1);
  await dialog.getByLabel("Name of lamp.jpg").fill("Red test lamp");
  await noSideways(page);
  await shot(page, info, "desk-add");
  const saved = page.waitForResponse((r) => r.url().endsWith("/api/closet/items"));
  await dialog.getByRole("button", { name: "Add 1 thing" }).click();
  const { commit } = await (await saved).json();
  const plate = page.locator(".plate", { hasText: "Red test lamp" });
  await expect(plate.locator("img.gp")).toBeVisible();
  await plate.locator(".plate-pic").click();
  await page.getByRole("button", { name: "Move to…" }).click();
  await page.getByLabel("Place", { exact: true }).fill("sofa");
  await page.getByRole("option", { name: /Sofa/ }).first().click();
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(plate).toContainText(/sofa/i);
  await plate.locator(".plate-pic").click();
  await page.getByRole("button", { name: "Used today" }).click();
  await expect(plate).toContainText(/today/i);
  await plate.locator(".plate-pic").click();
  await page.getByRole("button", { name: "Take off the desk" }).click();
  await expect(plate).toHaveCount(0);
  await page.goto("/#/item/red-test-lamp");
  await expect(page.getByLabel("In the catalog")).toHaveValue("none");
  await expect(page.locator(".item-head .pic img.gp:not(.gp-photo)")).toBeVisible();
  expect((await page.request.patch("/api/items/red-test-lamp", { headers: H, data: { archived: true } })).ok()).toBe(true);
  expect(commit).toBeTruthy();
  noErrors();
});
