import { expect, test, type Page } from "@playwright/test";
import { H, noSideways, onPhone, shot, watchErrors } from "./helpers";

/** Spec 054 (SC-054-11) on the invented sample home. The phone comes in by another name, so lastseen treats it as another
 * device; the computer is `page.request`, at 127.0.0.1. */
const PHONE = "http://phone.localhost:8124";

/** The home is shared by every test: start with no phones. */
async function forget(page: Page): Promise<void> {
  for (const d of (await (await page.request.get("/api/devices")).json()).devices) await page.request.delete(`/api/devices/${d.id}`, { headers: H });
}

test("pair a phone, photograph a thing, open it with the computer away, and remove the phone", async ({ page, context }, info) => {
  const noErrors = watchErrors(page, /401|403|Failed to load resource|ERR_INTERNET_DISCONNECTED|ERR_FAILED/);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await forget(page);

  await page.goto(`${PHONE}/#/items`);
  await expect(page.getByRole("heading", { level: 1, name: "Pair this phone" })).toBeVisible();
  await expect(page.locator(".tabbar, .topbar")).toHaveCount(0);
  await page.getByLabel("Code", { exact: true }).fill("2222-2222");
  await page.getByRole("button", { name: "Pair this phone" }).click();
  await expect(page.getByRole("alert")).toContainText("That code doesn't work");
  const { code } = await (await page.request.post("/api/devices/code", { headers: H })).json();
  await page.goto(`${PHONE}/#/pair/${code.toLowerCase()}`);
  await expect(page.getByLabel("Code", { exact: true })).toHaveValue(code);
  await page.getByLabel("Name of this phone").fill("Test phone");
  await noSideways(page);
  await shot(page, info, "phone-pair");
  await page.getByRole("button", { name: "Pair this phone" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Pair this phone" })).toHaveCount(0);
  await expect(page).toHaveURL(`${PHONE}/#/`);

  // a photo becomes a thing with a place
  const jpg = Buffer.from(await page.evaluate(() => {
    const c = document.createElement("canvas"); c.width = 600; c.height = 800;
    const g = c.getContext("2d")!; g.fillStyle = "#cfc6b6"; g.fillRect(0, 0, 600, 800); g.fillStyle = "#24506e"; g.fillRect(150, 250, 300, 260);
    return c.toDataURL("image/jpeg").split(",")[1];
  }), "base64");
  const picture = { name: "IMG_1.jpg", mimeType: "image/jpeg", buffer: jpg };
  const name = `Blue lunch box ${info.project.name}`;
  if (onPhone(info)) {
    await page.locator(".tabbar-log").click();
    await expect(page.getByLabel("Photograph something new")).toHaveAttribute("capture", "environment");
    await page.getByLabel("Photograph something new").setInputFiles(picture);
  } else {
    await page.goto(`${PHONE}/#/items`);
    await expect(page.getByText("Photograph", { exact: true })).toHaveCount(0);          // no touch screen, no camera button
    await page.getByRole("button", { name: "Add item" }).click();
    await page.getByLabel("Choose…").setInputFiles(picture);
  }
  const dialog = page.getByRole("dialog", { name: "Add an item to track" });
  await expect(dialog.getByAltText("The photo you picked")).toBeVisible();
  await dialog.getByLabel("Name", { exact: true }).fill(name);
  await noSideways(page);
  await shot(page, info, "phone-add");
  await dialog.getByRole("button", { name: "Add item" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await expect(page.locator(".item-head .pic img")).toHaveJSProperty("complete", true);
  expect(await page.locator(".item-head .pic img").evaluate((i: HTMLImageElement) => i.naturalWidth)).toBeGreaterThan(0);   // the cookie reaches pictures

  // the page says what a phone can do, and doesn't list phones
  await page.goto(`${PHONE}/#/phone`);
  await expect(page.getByRole("heading", { name: "This phone is paired" })).toBeVisible();
  await shot(page, info, "phone-paired");

  // the computer is away: the app still opens and says so
  await page.evaluate(async () => { await navigator.serviceWorker.ready; });
  await expect.poll(() => page.evaluate(async () => (await (await caches.open("lastseen-shell-1")).keys()).length)).toBeGreaterThan(2);
  const stored = await page.evaluate(async () => (await (await caches.open("lastseen-shell-1")).keys()).map((r) => new URL(r.url).pathname));
  expect(stored.filter((p) => p.startsWith("/api"))).toEqual([]);
  await context.setOffline(true);
  await page.goto(`${PHONE}/#/`);
  await page.reload();
  await expect(page.getByText("Can't reach your computer. Check that it's on")).toBeVisible();
  await shot(page, info, "phone-offline");
  await context.setOffline(false);                            // back: it notices by itself
  await expect(page.getByText("Can't reach your computer. Check that it's on")).toHaveCount(0);

  const { devices } = await (await page.request.get("/api/devices")).json();
  expect(devices.map((d: { name: string }) => d.name)).toEqual(["Test phone"]);
  await page.request.delete(`/api/devices/${devices[0].id}`, { headers: H });
  await page.goto(`${PHONE}/#/items`);
  await expect(page.getByRole("heading", { level: 1, name: "Pair this phone" })).toBeVisible();
  noErrors();
});

test("the computer shows the steps, a code to scan, and who is paired", async ({ page, browser }, info) => {
  const noErrors = watchErrors(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await forget(page);
  await page.request.put("/api/labels/base", { headers: H, data: { base: "" } });
  await page.goto("/#/phone");
  await expect(page.getByRole("button", { name: "Show a code" })).toBeDisabled();
  await page.getByLabel("The address your phone opens").fill("https://my-mac.tail1234.ts.net");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("lastseen turns that name away")).toBeVisible();
  await page.getByLabel("The address your phone opens").fill(PHONE);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Ready")).toBeVisible();
  await page.getByRole("button", { name: "Show a code" }).click();
  await expect(page.getByRole("img", { name: /^QR code that opens/ })).toBeVisible();
  await noSideways(page);
  await shot(page, info, "phone-steps");
  const code = (await page.locator(".phone-code-text").textContent())!;
  const other = await browser.newContext();
  const phone = await other.newPage();
  await phone.goto(`${PHONE}/#/pair/${code}`);
  await phone.getByLabel("Name of this phone").fill("Pixel");
  await phone.getByRole("button", { name: "Pair this phone" }).click();
  await expect(page.getByText("Pixel is paired")).toBeVisible();
  await expect(page.locator(".phone-code")).toHaveCount(0);
  await other.close();
  await page.getByRole("button", { name: "Remove Pixel" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove", exact: true }).click();
  await expect(page.getByText("None yet. No other device can see your things.")).toBeVisible();
  await page.request.put("/api/labels/base", { headers: H, data: { base: "" } });
  noErrors();
});
