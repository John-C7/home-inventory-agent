import { expect, test, type Page } from "@playwright/test";
import { drag, noSideways, onPhone, onPlan, shot, watchErrors } from "./helpers";

/** Spec 043 (SC-043-09) on the invented sample home. The first tests undo what they moved. */
const plan = (page: Page) => page.locator(".map-page .plan-svg");
const centre = async (page: Page, name: string) => {
  const at = await plan(page).getByRole("button", { name }).evaluate((el) => {
    const b = el.querySelector("rect")!.getBoundingClientRect();
    const p = { x: b.x + b.width / 2, y: b.y + b.height / 2 };
    return { ...p, hit: document.elementFromPoint(p.x, p.y)?.closest("[aria-label]")?.getAttribute("aria-label") };
  });
  expect(at.hit).toBe(name);
  return at;
};

test.describe("Move things on the plan", () => {
  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/#/map");
    await page.getByRole("button", { name: "Move things" }).click();
  });

  test("drag a thing onto a shelf of other furniture, and undo it", async ({ page }, info) => {
    const noErrors = watchErrors(page);
    await plan(page).getByRole("button", { name: /^Wardrobe/ }).click();
    await expect(plan(page).getByRole("button", { name: /^Move / }).first()).toBeVisible();
    await shot(page, info, "move-open");
    const label = plan(page).getByRole("button", { name: /^Move / }).first();
    const thing = (await label.getAttribute("aria-label"))!.replace("Move ", "");
    const from = await centre(page, `Move ${thing}`);
    // rest on the TV unit until its spots open, then drop on the Shelf
    const tv = await onPlan(page, 5.5, 0.32);
    await drag(page, info, from, tv, async (moveTo) => {
      await expect(page.locator(".plan-row")).toHaveCount(3);
      const row = (await page.locator(".plan-row", { hasText: "Shelf" }).boundingBox())!;
      await moveTo({ x: row.x + row.width / 2, y: row.y + row.height / 2 });
      await expect(page.locator(".plan-status")).toHaveText(`${thing} → Shelf, TV unit`);
      await shot(page, info, "move-carry");
    });
    await expect(page.getByText(`${thing} → Shelf, TV unit`)).toBeVisible();
    await noSideways(page);
    await page.getByRole("button", { name: "Undo", exact: true }).click();
    await expect(page.getByText(/^Undone: /)).toBeVisible();
    noErrors();
  });

  test("a drop where it was, or nowhere, changes nothing", async ({ page }, info) => {
    const head = async () => (await (await page.request.get("/api/commits?limit=1")).json()).commits[0].sha;
    const before = await head();
    await plan(page).getByRole("button", { name: /^Wardrobe/ }).click();
    const label = plan(page).getByRole("button", { name: /^Move / }).first();
    const from = await centre(page, (await label.getAttribute("aria-label"))!);
    await drag(page, info, from, await onPlan(page, -0.3, -0.3));
    await expect(label).toBeVisible();
    expect(await head()).toBe(before);
  });

  test("without dragging: pick the place from a list", async ({ page }, info) => {
    await plan(page).getByRole("button", { name: /^Wardrobe/ }).click();
    const label = plan(page).getByRole("button", { name: /^Move / }).first();
    if (onPhone(info)) await label.click();
    else { await label.focus(); await page.keyboard.press("Enter"); }
    const dialog = page.getByRole("dialog", { name: /^Move / });
    await dialog.getByRole("combobox").fill("sofa");
    await page.keyboard.press("Enter");
    await shot(page, info, "move-pick");
    await dialog.getByRole("button", { name: "Move it" }).click();
    await expect(dialog).toHaveCount(0);
    await page.getByRole("button", { name: "Undo", exact: true }).click();
    await expect(page.getByText(/^Undone: /)).toBeVisible();
  });
});

test("the desk, open beside the plan", async ({ page }, info) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/#/map");
  const desk = plan(page).getByRole("button", { name: /^Desk/ });
  if (onPhone(info)) await plan(page).getByRole("button", { name: /^Room 1/ }).first().click();
  await desk.click();
  await expect(page.getByRole("heading", { name: "Desk", exact: true })).toBeVisible();
  await noSideways(page);
  await shot(page, info, "map-desk");
});

test("Lost and found colours the plan by finished searches", async ({ page }, info) => {
  const noErrors = watchErrors(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/#/map");
  await page.getByRole("button", { name: "Lost and found" }).click();
  await expect(plan(page).getByRole("button", { name: "Sofa, Living room, 4 times" })).toBeVisible();
  await expect(page.getByText(/From 8 finished searches, 7 of them a find/)).toBeVisible();
  await noSideways(page);
  await shot(page, info, "lost-found");
  await page.getByRole("radio", { name: "Not there" }).check();
  await expect(plan(page).getByRole("button", { name: "Entry table, Hall, 3 times" })).toBeVisible();
  await shot(page, info, "lost-missed");
  await page.getByLabel("Searches from").selectOption("30");
  await expect(page).toHaveURL(/layer=lost/);
  noErrors();
});
