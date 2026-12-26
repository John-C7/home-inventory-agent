import { expect, test } from "@playwright/test";
import { H, noSideways, shot, watchErrors } from "./helpers";

/** Spec 037 (SC-037-07) on the invented sample home. The address is invented too. */
test("pick a box and some places, see the sheet, and print it", async ({ page }, info) => {
  const noErrors = watchErrors(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.request.put("/api/labels/base", { headers: H, data: { base: "" } });
  const box = await (await page.request.post("/api/items", { headers: H, data: { name: "Winter clothes box", is_container: true } })).json();
  await page.goto(`/#/labels?item=${box.id}`);
  // opened at 127.0.0.1, so a phone couldn't follow the codes: it asks for an address first
  await expect(page.getByRole("button", { name: /^Print/ })).toBeDisabled();
  await page.getByLabel("The address your phone opens lastseen at").fill("https://my-mac.tail1234.ts.net/");
  await page.getByRole("button", { name: "Use this address" }).click();
  await expect(page.getByText("Codes open https://my-mac.tail1234.ts.net")).toBeVisible();
  await expect(page.getByText(/turns that name away until/)).toBeVisible();
  for (const name of ["Desk Room 1", "Shoe rack Hall", "Key bowl Hall › Entry table"]) await page.getByRole("checkbox", { name, exact: true }).check();
  await page.getByLabel("Start at label").fill("3");
  await expect(page.getByRole("img", { name: /^QR code for/ })).toHaveCount(4);
  await page.getByRole("button", { name: "Close this message" }).first().click();
  await noSideways(page);
  await page.getByLabel("Sticker sheet (A4)").selectOption("small");
  await page.locator(".label-sheet").screenshot({ path: `shots/${info.project.name}/labels-small.png` });
  await page.getByLabel("Sticker sheet (A4)").selectOption("medium");
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot(page, info, "labels");
  await page.locator(".label-sheet").scrollIntoViewIfNeeded();
  await page.locator(".label-sheet").screenshot({ path: `shots/${info.project.name}/labels-sheet.png` });
  await page.evaluate(() => { window.print = () => { document.title = "printed"; }; });
  await page.getByRole("button", { name: "Print 4 labels" }).click();
  await expect(page).toHaveTitle("printed");
  // on paper: only the sheet, in real millimetres (96 dpi: 210 mm is 793.7 px)
  await page.setViewportSize({ width: 794, height: 1123 });
  await page.emulateMedia({ media: "print", colorScheme: "dark" });
  await expect(page.locator(".topbar")).toBeHidden();
  const sheet = (await page.locator(".label-sheet").boundingBox())!;
  expect(sheet.width).toBeCloseTo(793.7, 0);
  expect(sheet.x).toBeCloseTo(0, 0);
  expect(sheet.y).toBeCloseTo(0, 0);
  const label = (await page.locator(".qr-label").first().boundingBox())!;
  expect(label.width).toBeCloseTo((63.5 / 25.4) * 96, 0);
  await page.screenshot({ path: `shots/${info.project.name}/labels-print.png` });
  if (info.project.name === "desktop") {
    const pdf = await page.pdf({ preferCSSPageSize: true });
    expect(pdf.toString("latin1").match(/\/Type\s*\/Page[^s]/g)).toHaveLength(1);
  }
  noErrors();
});

test("a label's address opens the place", async ({ page }) => {
  const rooms = await (await page.request.get("/api/locations")).json();
  const flat = (ps: { id: string; name: string; children: never[] }[]): { id: string; name: string }[] => ps.flatMap((p) => [p, ...flat(p.children)]);
  const desk = flat(rooms).find((p) => p.name === "Desk")!;
  await page.goto(`/#/places/${desk.id}`);
  await expect(page.getByRole("heading", { level: 1, name: "Desk" })).toBeVisible();
  await page.getByRole("link", { name: /Print a QR label/ }).click();
  await expect(page.getByRole("img", { name: "QR code for Desk" })).toBeVisible();
});
