import { expect, test } from "@playwright/test";
import { H, noSideways, shot, watchErrors } from "./helpers";
import { drawn, TEE } from "./studio-kit";

/** Spec 067: the real product behind a thing. */
const SAMBA = "https://shop.example.com/samba";

test("SC-067-08 details while adding, buy again, share, a pack that names it, and finds from an AI app", async ({ page }, info) => {
  const noErrors = watchErrors(page), at = info.project.name, name = `White ${at} sneakers`;
  await page.addInitScript(() => {
    (window as unknown as { shared: unknown[] }).shared = [];
    Object.defineProperty(navigator, "share", { configurable: true, value: async (d: unknown) => { (window as unknown as { shared: unknown[] }).shared.push(d); } });
  });
  await page.goto("/#/items");
  await page.getByRole("button", { name: "Add item", exact: true }).first().click();
  const adding = page.getByRole("dialog");
  await adding.getByLabel("Name", { exact: true }).fill(name);
  await adding.getByLabel("Brand").fill("Adidas");
  await adding.getByLabel("Shop link").fill("http://192.168.0.1/x");
  await adding.getByRole("button", { name: "Add item", exact: true }).click();
  await expect(adding.getByRole("alert")).toContainText("isn't a web address");
  await adding.getByLabel("Shop link").fill(`${SAMBA}?utm_source=mail`);
  await adding.getByLabel("Product code").fill("B75806");
  await noSideways(page);
  await adding.getByRole("button", { name: "Add item", exact: true }).click();

  await expect(page).toHaveURL(/#\/item\//);
  const mine = page.url().split("#/item/")[1], product = page.getByRole("region", { name: "The product" });
  await expect(product.getByRole("link", { name: "Buy again" })).toHaveAttribute("href", SAMBA);
  await product.getByRole("button", { name: "Share" }).click();
  expect(await page.evaluate(() => (window as unknown as { shared: { text: string }[] }).shared[0].text)).toBe(`${name}: Adidas\nProduct code B75806\n${SAMBA}`);
  await product.getByLabel("Shop link").fill("other.example.org/like");
  await product.getByLabel("Product code").fill("B75806-2");            // leaving this field saves too: neither may undo the other
  await product.getByRole("button", { name: "Add", exact: true }).click();
  await product.getByRole("button", { name: "other.example.org has only a similar one" }).click();
  await expect(product.getByLabel("Product code")).toHaveValue("B75806-2");
  await expect(product.getByText("similar", { exact: true })).toBeVisible();
  // Two at once, on a page that hasn't caught up: the second may not bring the first back.
  const labels = ["Remove the link to other.example.org", "Remove the link to extra.example.net"];
  await product.getByLabel("Shop link").fill("extra.example.net/x");
  await product.getByRole("button", { name: "Add", exact: true }).click();
  await expect(product.getByRole("button", { name: labels[1] })).toBeEnabled();
  await page.route("**/api/items/*", async (route) => { if (route.request().method() === "GET") await new Promise((r) => setTimeout(r, 400)); await route.continue(); });
  await product.getByRole("button", { name: labels[1] }).click();
  await product.getByLabel("Product code").fill("B75806-3");
  await product.getByLabel("Product code").press("Enter");
  await expect(product.getByRole("button", { name: labels[1] })).toHaveCount(0);
  await page.unroute("**/api/items/*");
  await page.reload();
  await expect(product.getByLabel("Product code")).toHaveValue("B75806-3");
  await expect(product.getByRole("button", { name: labels[1] })).toHaveCount(0);
  await expect(product.getByRole("button", { name: labels[0] })).toBeVisible();
  // Undo takes back its own change and leaves the one after it.
  await product.getByLabel("Product code").fill("B75806");
  await product.getByLabel("Product code").press("Enter");
  const undo = page.getByRole("button", { name: "Undo" }).first();
  await expect(undo).toBeVisible();
  await undo.click();
  await expect(product.getByLabel("Product code")).toHaveValue("B75806-3");
  await expect(product.getByRole("button", { name: labels[0] })).toBeVisible();
  await noSideways(page);
  await product.scrollIntoViewIfNeeded();
  await shot(page, info, "product-panel");

  // your own AI app looks, by hand
  await product.getByRole("button", { name: "Find it in shops…" }).click();
  const find = page.getByRole("dialog");
  await expect(find.getByRole("link", { name: "Search the web for it" })).toHaveAttribute("href", /google\.com\/search\?q=Adidas/);
  await find.getByRole("button", { name: "Copy the search words" }).click();
  await find.getByText("See the words").click();
  const words = (await find.locator(".studio-words").textContent())!, tag = /id (ls[0-9a-f]{7}): /.exec(words)![1];
  expect(words).not.toContain("Adidas");
  const row = (more: object) => JSON.stringify({ id: tag, match: "same", title: "Samba OG", brand: "Adidas", model: "Samba OG", code: "B75806", url: "https://brand.example.com/samba-og", ...more });
  await find.getByLabel("The answer").fill(`Here you are:\n\`\`\`json\n${row({})}\n${row({ match: "similar", url: "https://third.example.com/a" })}\n${row({ url: "javascript:alert(1)" })}\n\`\`\``);
  await find.getByRole("button", { name: "Read the answer" }).click();
  await expect(find.getByRole("status")).toContainText("1 line couldn't be used");
  const keep = find.getByLabel(`Keep brand.example.com for ${name}`);
  await expect(keep).not.toBeChecked();
  await keep.check();
  await noSideways(page);
  await shot(page, info, "product-find");
  await find.getByRole("button", { name: "Keep the link" }).click();
  await expect(find.getByLabel(`Keep brand.example.com for ${name}`)).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(product.getByRole("link", { name: "Samba OG" })).toHaveAttribute("href", "https://brand.example.com/samba-og");
  await page.getByRole("button", { name: "Undo" }).first().click();
  await expect(product.getByRole("link", { name: "Samba OG" })).toHaveCount(0);

  // a pack says which product it is only when you tick it
  const d = await (await page.request.post("/api/closet/digitise", { headers: { "X-Lastseen": "1" }, multipart: { file: { name: "a.png", mimeType: "image/png", buffer: await drawn(page, TEE, "#6d2230", "#d8d0c0", true) } } })).json();
  const tee = `Plum ${at} tee`;
  const id = (await (await page.request.post("/api/closet/items", { headers: H, data: { items: [{ name: tee, category: "tops", brand: "Lumen", model: "Plain 5", photo: d.photo, picture: d.picture }] } })).json()).items[0].id;
  await page.goto(`/#/studio?item=${id}`);
  const box = page.getByLabel(/Include product details/);
  await expect(box).not.toBeChecked();
  await expect(page.getByText("1 of 1 has some.")).toBeVisible();
  await box.check();
  await shot(page, info, "studio-details");
  await page.getByRole("button", { name: "Make the pack" }).click();
  await page.getByText("See the words").click();
  await expect(page.locator(".studio-words")).toContainText("Lumen Plain 5");
  await expect(page.getByRole("heading", { name: /3\. Find it in shops/ })).toBeVisible();
  await noSideways(page);
  for (const i of [mine, id]) expect((await page.request.delete(`/api/items/${i}`, { headers: H })).ok()).toBe(true);       // other tests count what's in the sample home
  noErrors();
});
