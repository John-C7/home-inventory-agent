import { expect, test } from "@playwright/test";
import { noSideways, onPhone, shot, watchErrors } from "./helpers";

const AT_HAND = "SC-063-02", FURNITURE = "SC-063-04", FITS = "SC-063-05";

/** Spec 063 on the invented sample home: pictures wherever a thing is, and every page in the menu. */
test(`${AT_HAND} Find opens on pictures, and "SC-063-01" answers with one`, async ({ page }, info) => {
  const noErrors = watchErrors(page);
  await page.goto("/#/");
  const hand = page.locator(".hand");
  await expect(hand.first()).toBeVisible();
  expect(await hand.count()).toBeLessThanOrEqual(12);
  // Counted again until it agrees: the list grows once what's used often has arrived.
  await expect.poll(async () => (await hand.count()) - (await hand.locator(".pic .gp").count())).toBe(0);
  await noSideways(page);
  await shot(page, info, "look-find");
  const name = (await hand.first().locator(".hand-name").textContent())!;
  await hand.first().click();
  const answer = page.locator(".answer.primary");
  await expect(answer).toContainText(name);
  await expect(answer.locator(".answer-pic .gp")).toBeVisible();
  const size = (sel: string) => answer.locator(sel).first().evaluate((el) => parseFloat(getComputedStyle(el).fontSize));
  expect(await size(".where")).toBeGreaterThan(await size("h3"));
  await noSideways(page);
  await shot(page, info, "look-answer");
  noErrors();
});

test("SC-063-03 every page is in the menu", async ({ page }, info) => {
  const noErrors = watchErrors(page);
  await page.goto("/#/history");
  await expect(page.getByRole("heading", { name: "History", level: 1 })).toBeVisible();
  if (onPhone(info)) {
    await expect(page.locator(".topbar .nav")).toBeHidden();
    await page.locator(".tabbar").getByRole("button", { name: "More" }).click();
    const sheet = page.getByRole("dialog", { name: "More pages" });
    await expect(sheet.getByRole("link")).toHaveCount(14);
    await expect(sheet.locator('[aria-current="page"]')).toHaveText("History");
    await shot(page, info, "look-more");
  } else {
    const nav = page.locator(".topbar .nav");
    await expect(nav.getByRole("link")).toHaveCount(17);
    await expect(nav.locator('[aria-current="page"]')).toHaveText("History");
    await nav.getByRole("link", { name: "Places" }).click();
    await expect(page.getByRole("heading", { name: "Places", level: 1 })).toBeVisible();
    await page.getByRole("button", { name: "Settings" }).click();
    const box = page.getByRole("region", { name: "Settings" });
    await expect(box).toBeInViewport({ ratio: 1 });
    for (const b of await box.locator(".popover-actions .btn").all()) expect(await b.evaluate((e) => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(0);
    await shot(page, info, "look-settings");
  }
  noErrors();
});

test(`${FURNITURE} ${FITS} things are pictures on every page, and nothing runs off the side`, async ({ page }, info) => {
  const noErrors = watchErrors(page);
  await page.goto("/#/places");
  await expect(page.locator(".zone-things .gp").first()).toBeVisible();
  for (const row of await page.locator(".zone-things").all()) expect(await row.locator("a").count()).toBeLessThanOrEqual(6);
  await noSideways(page);
  await shot(page, info, "look-places");
  for (const [path, ready] of [["items", ".pic .gp"], ["item/navy-polo", ".item-head .pic .gp"], ["today", ".use-tile .pic .gp"], ["organise", "h1"], ["events", "h1"]]) {
    await page.goto(`/#/${path}`);
    await expect(page.locator(ready).first()).toBeVisible();
    for (const art of await page.locator(ready).all()) if (ready.endsWith(".gp") && await art.isVisible()) expect((await art.boundingBox())!.width).toBeGreaterThan(24);
    await noSideways(page);
    await shot(page, info, `look-${path.split("/")[0]}`);
  }
  noErrors();
});

test("SC-063-05 the menu and All things fit at the widths in between", async ({ page }, info) => {
  const noErrors = watchErrors(page);
  await page.goto("/#/items");
  for (const width of onPhone(info) ? [320, 360, 412] : [860, 1024, 1240]) {
    await page.setViewportSize({ width, height: 800 });
    await expect(page.locator(".pic .gp").first()).toBeVisible();
    // The body clips what sticks out, so each part is measured by itself.
    const out = await page.evaluate(() => [...document.querySelectorAll(".topbar, .topbar-head, .items-actions > *, .item-cards li > *, .toolbar > *")]
      .filter((e) => e.getBoundingClientRect().right > window.innerWidth + 0.5 || (e.matches(".topbar, .topbar-head") && e.scrollWidth > e.clientWidth + 0.5))
      .map((e) => e.className || e.tagName));
    expect(out, `at ${width} px`).toEqual([]);
  }
  noErrors();
});
