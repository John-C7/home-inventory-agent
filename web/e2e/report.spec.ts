import { expect, test } from "@playwright/test";
import { H, noSideways, shot, watchErrors } from "./helpers";

/** Spec 039 (SC-039-11) on the invented sample home. */
test("read the contents report, go back a week, and print it", async ({ page }, info) => {
  const noErrors = watchErrors(page, /status of 404/);     // 2001 is refused on purpose, and the browser logs it
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/#/report");
  const report = page.locator("article.report");
  await expect(report.getByText(/things, \d+ with a price/)).toBeVisible();
  await expect(report.getByRole("heading", { name: "Room 1" })).toBeVisible();
  await noSideways(page);
  await shot(page, info, "report");
  await report.getByRole("heading", { name: "Room 1" }).evaluate((el) => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 90));
  await shot(page, info, "report-room");
  await page.getByRole("radio", { name: "By category" }).check();
  await expect(report.getByRole("heading", { name: "Electronics" })).toBeVisible();
  const week = new Date(Date.now() - 7 * 86400000).toISOString().slice(0, 10);
  await page.getByLabel("As of").fill(week);
  await expect(page).toHaveURL(new RegExp(`as_of=${week}`));
  await page.getByRole("button", { name: "Back to today" }).click();
  await page.getByLabel("As of").fill("2001-01-01");
  await expect(page.getByText(/Nothing was recorded by 2001-01-01/)).toBeVisible();
  await page.getByRole("button", { name: "Back to today" }).click();
  await expect(report).toBeVisible();
  await page.emulateMedia({ media: "print", colorScheme: "dark" });
  await expect(page.locator(".topbar")).toBeHidden();
  await expect(page.getByRole("button", { name: /^Print/ })).toBeHidden();
  await expect(report).toBeVisible();
  await page.setViewportSize({ width: 690, height: 975 });                      // A4 less its margins, at 96 dpi
  await noSideways(page);
  await page.screenshot({ path: `shots/${info.project.name}/report-print.png` });
  noErrors();
});

test("a receipt is kept with the thing", async ({ page }, info) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const items = await (await page.request.get("/api/items")).json();
  const item = items.find((i: { purchase: { price: number | null } | null }) => i.purchase?.price);
  await page.goto(`/#/item/${item.id}`);
  const svg = "<svg xmlns='http://www.w3.org/2000/svg' width='300' height='420'><rect width='300' height='420' fill='white'/></svg>";
  const png = await page.evaluate(async (src) => {
    const img = new Image();
    img.src = `data:image/svg+xml,${encodeURIComponent(src)}`;
    await img.decode();
    const c = document.createElement("canvas");
    c.width = 300; c.height = 420;
    const g = c.getContext("2d")!;
    g.drawImage(img, 0, 0);
    g.fillStyle = "black"; g.font = "18px sans-serif";
    g.fillText("SAMPLE RECEIPT (invented)", 20, 60);
    return c.toDataURL("image/png").split(",")[1];
  }, svg);
  await page.getByText("Add a photo of the receipt").locator("input").setInputFiles({ name: "receipt.png", mimeType: "image/png", buffer: Buffer.from(png, "base64") });
  await expect(page.getByText("Change receipt")).toBeVisible();
  await page.goto("/#/report");
  await page.getByLabel("Add the receipt photos").check();
  await expect(page.getByAltText(`Receipt for ${item.name}`)).toBeVisible();
  await page.getByAltText(`Receipt for ${item.name}`).scrollIntoViewIfNeeded();
  await shot(page, info, "report-receipts");
  await page.request.patch(`/api/items/${item.id}`, { headers: H, data: { purchase: { ...item.purchase, receipt_ref: null } } });
});
