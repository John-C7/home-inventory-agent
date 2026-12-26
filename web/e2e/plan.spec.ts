import { expect, test } from "@playwright/test";
import { drag, noSideways, onPlan, shot, watchErrors } from "./helpers";

/** Spec 041 (SC-041-11) on the invented sample home. Every test undoes what it made: the home is shared. */
test.describe("Draw on the plan, and templates", () => {
  test("draw a room, name it, and undo it", async ({ page }, info) => {
    const noErrors = watchErrors(page);
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/#/map");
    await expect(page.locator(".plan-svg").getByRole("button", { name: /^Kitchen/ })).toBeVisible();
    await shot(page, info, "map-before");

    await page.getByRole("button", { name: "Add to plan" }).click();
    await page.getByRole("radio", { name: "Room" }).check();
    // beside the Hall, under the Kitchen: close to its right-hand wall (x = 8.6), so it snaps there
    const from = await onPlan(page, 8.63, 4.02), to = await onPlan(page, 11.4, 5.9);
    await drag(page, info, from, to, async () => {
      await expect(page.locator(".plan-badge-text")).toHaveText(/^\d\.\d\d × \d\.\d\d m$/);
      await expect(page.locator(".plan-snap").first()).toBeAttached();
      await shot(page, info, "draw-room");
    });
    const dialog = page.getByRole("dialog", { name: "What room is it?" });
    await expect(dialog).toBeVisible();
    await shot(page, info, "draw-room-name");
    await dialog.getByRole("button", { name: "Study" }).click();
    await dialog.getByRole("button", { name: "Add it" }).click();
    await expect(page.locator(".plan-svg").getByRole("button", { name: /^Study/ })).toBeVisible();
    await noSideways(page);

    const plan = await (await page.request.get("/api/plan")).json();
    const study = plan.rooms.find((r: { name: string }) => r.name === "Study");
    expect(study.geometry.x).toBe(8.6);

    await page.getByRole("button", { name: "Undo", exact: true }).click();
    await expect(page.getByText("Undone: Study is off the plan")).toBeVisible();
    await expect(page.locator(".plan-svg").getByRole("button", { name: /^Study/ })).toHaveCount(0);
    noErrors();
  });

  test("draw furniture in a room, with its drawers", async ({ page }, info) => {
    const noErrors = watchErrors(page);
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/#/map");
    await page.getByRole("button", { name: "Add to plan" }).click();
    await drag(page, info, await onPlan(page, 7.0, 1.6), await onPlan(page, 8.3, 2.4));
    const dialog = page.getByRole("dialog", { name: "What is it?" });
    await expect(dialog).toContainText("in Living room");
    await dialog.getByRole("textbox", { name: "Name" }).fill("Sideboard");
    await dialog.getByRole("button", { name: "2 drawers" }).click();
    await shot(page, info, "draw-furniture-name");
    await dialog.getByRole("button", { name: "Add it" }).click();
    await expect(page.getByText("Added Sideboard with 2 spots")).toBeVisible();
    await shot(page, info, "draw-furniture-added");
    await page.getByRole("button", { name: "Undo", exact: true }).click();
    await expect(page.getByText(/Undone: Sideboard is off the plan/)).toBeVisible();
    noErrors();
  });

  test("a template goes in a free place, and comes off again", async ({ page }, info) => {
    const noErrors = watchErrors(page);
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/#/map");
    await page.getByRole("button", { name: "Add to plan" }).click();
    await page.getByRole("button", { name: "Templates" }).click();
    const dialog = page.getByRole("dialog", { name: "Add from a template" });
    await dialog.getByRole("combobox").selectOption({ label: "Living room" });
    await shot(page, info, "templates-furniture");
    await dialog.getByRole("radio", { name: "Rooms" }).check();
    await shot(page, info, "templates-rooms");
    await dialog.getByRole("radio", { name: "Furniture" }).check();
    await dialog.getByRole("button", { name: /Study desk with 3 shelves/ }).click();
    await expect(page.getByText("Added Study desk with 4 spots")).toBeVisible();
    await noSideways(page);
    await shot(page, info, "template-added");
    await page.getByRole("button", { name: "Undo", exact: true }).click();
    await expect(page.getByText(/Undone: Study desk is off the plan, with its 4 spots/)).toBeVisible();
    noErrors();
  });
});
