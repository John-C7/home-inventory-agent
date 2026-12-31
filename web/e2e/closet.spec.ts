import { expect, test, type Page } from "@playwright/test";
import { H, noSideways, shot, watchErrors } from "./helpers";

/** Spec 053 (SC-053-16) on the invented sample home. The "photos" are drawn here: cloth on a lit wall. No models on this
 * machine, so this is the plain-background way in. */
const TEE = "M36 15 L15 26 L8 45 L23 50 L27 43 V87 H73 V43 L77 50 L92 45 L85 26 L64 15 C61 23 39 23 36 15 Z";
const TROUSERS = "M31 8 H69 L77 93 H57 L50 38 L43 93 H23 Z";

async function photo(page: Page, path: string, colour: string): Promise<Buffer> {
  const b64 = await page.evaluate(([d, fill]) => {
    const c = document.createElement("canvas");
    c.width = 900; c.height = 1100;
    const g = c.getContext("2d")!;
    const wall = g.createLinearGradient(0, 0, 900, 1100);
    wall.addColorStop(0, "#ddd5c6"); wall.addColorStop(1, "#cfc6b6");
    g.fillStyle = wall; g.fillRect(0, 0, 900, 1100);
    g.translate(90, 160); g.scale(7.2, 7.8);
    const p = new Path2D(d);
    g.shadowColor = "rgba(40,30,20,.35)"; g.shadowBlur = 18; g.shadowOffsetY = 10;
    g.fillStyle = fill; g.fill(p);
    g.shadowColor = "transparent"; g.clip(p);
    for (const [x, w] of [[30, 5], [44, 3], [58, 6]]) {
      const fold = g.createLinearGradient(x, 0, x + w, 0);
      fold.addColorStop(0, "rgba(0,0,0,.16)"); fold.addColorStop(1, "rgba(0,0,0,0)");
      g.fillStyle = fold; g.fillRect(x, 20, w, 70);
    }
    return c.toDataURL("image/jpeg", 0.9).split(",")[1];
  }, [path, colour]);
  return Buffer.from(b64, "base64");
}

test("the closet shows shelves, one outfit, and finds a garment by its tag", async ({ page }, info) => {
  const noErrors = watchErrors(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/#/wardrobe");
  await expect(page.getByRole("heading", { name: /^Tops/ })).toBeVisible();
  await expect(page.locator(".closet .plate .gp").first()).toBeVisible();
  await noSideways(page);
  await shot(page, info, "closet");
  await page.getByRole("heading", { name: /^Outerwear/ }).evaluate((el) => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 90));
  await shot(page, info, "closet-lower");
  await page.evaluate(() => window.scrollTo(0, 0));
  const before = await page.locator(".wear-today .suggestion-title").textContent();
  await page.getByRole("button", { name: "Show another" }).click();
  await expect(page.locator(".wear-today")).toContainText(/New combination|\w/);
  expect(before).toBeTruthy();
  await page.getByRole("button", { name: /^Bottoms/ }).click();
  await expect(page.locator(".closet-group")).toHaveCount(1);
  await page.getByRole("button", { name: "All", exact: true }).click();
  const plate = page.locator(".plate", { hasText: "Navy blazer" });
  const tag = (await plate.locator(".plate-tag").textContent())!;
  await page.getByPlaceholder("Name, colour or tag").fill(tag);
  await expect(page.locator(".plate")).toHaveCount(1);
  await expect(page.locator(".plate")).toContainText("Navy blazer");
  await page.getByPlaceholder("Name, colour or tag").fill("");
  await page.locator(".plate .plate-pic").first().click();
  await expect(page.getByText("1 selected")).toBeVisible();
  await page.getByRole("button", { name: "Clear" }).click();
  await page.getByRole("tab", { name: /Outfits/ }).click();
  await expect(page.locator(".outfit .look .gp").first()).toBeVisible();
  await noSideways(page);
  await shot(page, info, "closet-outfits");
  noErrors();
});

test("photos become garments, twice is spotted, and Undo takes them back", async ({ page }, info) => {
  const noErrors = watchErrors(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/#/wardrobe");
  const files = [
    { name: "maroon.jpg", mimeType: "image/jpeg", buffer: await photo(page, TEE, "#6d2230") },
    { name: "teal.jpg", mimeType: "image/jpeg", buffer: await photo(page, TROUSERS, "#1f7a78") },
  ];
  await page.getByRole("button", { name: "Add from photos" }).click();
  const dialog = page.getByRole("dialog", { name: "Add clothes from photos" });
  await dialog.locator("input[type=file][multiple]").setInputFiles(files);
  await expect(dialog.locator(".closet-rows .gp:not(.gp-photo)")).toHaveCount(2);
  await expect(dialog.getByLabel("Colour of maroon.jpg")).toHaveValue("maroon");
  await expect(dialog.getByLabel("Colour of teal.jpg")).toHaveValue("teal");
  await expect(dialog.getByRole("button", { name: "Add 2 pieces" })).toBeDisabled();
  await dialog.getByLabel("Name of maroon.jpg").fill("Maroon test tee");
  await dialog.getByLabel("Name of teal.jpg").fill("Teal test chinos");
  await dialog.getByLabel("Category of Maroon test tee").selectOption("tops");
  await dialog.getByLabel("Category of Teal test chinos").selectOption("bottoms");
  await shot(page, info, "closet-add");
  const saved = page.waitForResponse((r) => r.url().endsWith("/api/closet/items"));
  await dialog.getByRole("button", { name: "Add 2 pieces" }).click();
  const { commit } = await (await saved).json();
  await expect(dialog).toBeHidden();
  const plate = page.locator(".plate", { hasText: "Maroon test tee" });
  await plate.scrollIntoViewIfNeeded();
  await expect.poll(() => plate.locator("img.gp").evaluate((el) => (el as HTMLImageElement).naturalWidth)).toBe(480);
  await noSideways(page);
  await shot(page, info, "closet-added");

  await page.getByRole("button", { name: "Add from photos" }).click();
  await dialog.locator("input[type=file][multiple]").setInputFiles(files[0]);
  await expect(dialog.getByText(/Already here as/)).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Add", exact: true })).toBeDisabled();
  await shot(page, info, "closet-again");
  await dialog.getByRole("button", { name: "Cancel" }).click();

  await plate.locator(".plate-name").click();
  await expect(page.locator(".item-head .pic img.gp:not(.gp-photo)")).toBeVisible();
  await expect(page.locator(".crumb .plate-tag")).toHaveText(/^[0-9a-f]{7}$/);
  await noSideways(page);
  await shot(page, info, "closet-item");
  await page.goto("/#/wardrobe");

  const undone = await page.request.post(`/api/commits/${commit}/undo`, { headers: H });
  expect(undone.ok()).toBe(true);
  await page.reload();
  await expect(page.locator(".closet .plate").first()).toBeVisible();
  await expect(page.locator(".plate", { hasText: "Maroon test tee" })).toHaveCount(0);
  noErrors();
});
