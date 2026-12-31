import { expect, test, type Page } from "@playwright/test";
import { H, noSideways, shot, watchErrors } from "./helpers";

/** Spec 066 (SC-066-10) on the invented sample home. No AI app is asked for anything: what comes back is drawn here. */
const TEE = "M36 15 L15 26 L8 45 L23 50 L27 43 V87 H73 V43 L77 50 L92 45 L85 26 L64 15 C61 23 39 23 36 15 Z";
const TROUSERS = "M31 8 H69 L77 93 H57 L50 38 L43 93 H23 Z";

async function drawn(page: Page, path: string, colour: string, back: string, creased: boolean): Promise<Buffer> {
  const b64 = await page.evaluate(([d, fill, wall, folds]) => {
    const c = document.createElement("canvas");
    c.width = c.height = 1000;
    const g = c.getContext("2d")!;
    g.fillStyle = wall; g.fillRect(0, 0, 1000, 1000);
    g.translate(80, 80); g.scale(8.4, 8.4);
    const p = new Path2D(d);
    g.fillStyle = fill; g.fill(p); g.clip(p);
    if (folds) for (const x of [28, 41, 55, 66]) {
      const fold = g.createLinearGradient(x, 0, x + 7, 0);
      fold.addColorStop(0, "rgba(0,0,0,.2)"); fold.addColorStop(1, "rgba(0,0,0,0)");
      g.fillStyle = fold; g.fillRect(x, 18, 7, 70);
    }
    return c.toDataURL("image/png").split(",")[1];
  }, [path, colour, back, creased ? "1" : ""] as const);
  return Buffer.from(b64, "base64");
}

test("a pack goes out, its pictures come back to the right things, and Undo works", async ({ page }, info) => {
  const noErrors = watchErrors(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/#/wardrobe");
  const at = info.project.name;
  const names = [`Maroon ${at} tee`, `Teal ${at} chinos`];
  const items = [];
  for (const [i, [path, colour, category]] of ([[TEE, "#6d2230", "tops"], [TROUSERS, "#1f7a78", "bottoms"]] as const).entries()) {
    const r = await page.request.post("/api/closet/digitise", { headers: { "X-Lastseen": "1" }, multipart: { file: { name: "a.png", mimeType: "image/png", buffer: await drawn(page, path, colour, "#d8d0c0", true) } } });
    const d = await r.json();
    items.push({ name: names[i], category, color: d.suggestion.color, photo: d.photo, picture: d.picture });
  }
  const added = await (await page.request.post("/api/closet/items", { headers: H, data: { items } })).json();
  const ids: string[] = added.items.map((i: { id: string }) => i.id);

  await page.goto("/#/studio");
  await expect(page.getByRole("heading", { name: "Shop-style pictures" })).toBeVisible();
  for (const n of names) await page.getByLabel(`Improve ${n}`).check({ force: true });
  await expect(page.getByText("2 chosen")).toBeVisible();
  await noSideways(page);
  await shot(page, info, "studio-choose");
  await page.getByRole("button", { name: "Make the pack" }).click();
  await expect(page.locator(".studio-files img")).toHaveCount(2);
  await expect(page.getByRole("button", { name: "Save the 2 pictures" })).toBeEnabled();
  await page.getByText("See the words").click();
  await expect(page.locator(".studio-words")).toContainText(names[0]);
  await noSideways(page);
  await shot(page, info, "studio-pack");

  // closed and opened again: the pack is still there
  await page.reload();
  await expect(page.locator(".studio-files img")).toHaveCount(2);

  // back in the wrong order, under the names an AI app gives, one of them in the wrong colour
  await page.locator(".studio-drop input[type=file]").setInputFiles([
    { name: "Generated Image 1.png", mimeType: "image/png", buffer: await drawn(page, TROUSERS, "#1f6f4a", "#ffffff", false) },
    { name: "Generated Image 2.png", mimeType: "image/png", buffer: await drawn(page, TEE, "#6d2230", "#ffffff", false) },
  ]);
  const rows = page.locator(".studio-rows > li");
  await expect(rows).toHaveCount(2);
  const tee = rows.filter({ has: page.getByLabel("What Generated Image 2.png is a picture of") });
  const chinos = rows.filter({ has: page.getByLabel("What Generated Image 1.png is a picture of") });
  await expect(tee.locator("select")).toHaveValue(ids[0]);
  await expect(chinos.locator("select")).toHaveValue(ids[1]);
  await expect(chinos.locator(".studio-notes")).toContainText("colour");
  await expect(tee.getByRole("button", { name: /^Using it/ })).toBeVisible();
  await expect(chinos.getByRole("button", { name: /^Use it/ })).toBeVisible();
  await noSideways(page);
  await rows.first().scrollIntoViewIfNeeded();
  await shot(page, info, "studio-look");
  await chinos.getByRole("button", { name: /^Use it/ }).click();
  await page.getByRole("button", { name: "Keep 2 new pictures" }).click();
  await expect(rows).toHaveCount(0);
  await expect(page.getByText("That's the whole pack.")).toBeVisible();

  const versions = async (id: string) => (await (await page.request.get(`/api/items/${id}`)).json()).versions as { kind: string; shown: boolean }[];
  expect((await versions(ids[0])).find((v) => v.shown)?.kind).toBe("improved");
  await page.getByRole("button", { name: "Undo", exact: true }).click();
  await expect.poll(async () => (await versions(ids[0])).find((v) => v.shown)?.kind).toBe("cutout");

  await page.goto(`/#/item/${ids[0]}`);
  const choices = page.getByRole("list", { name: "Which picture shows" });
  await choices.scrollIntoViewIfNeeded();
  await choices.getByRole("button", { name: "Show improved" }).click();
  await expect(choices.getByRole("button", { name: "Show improved" })).toHaveAttribute("aria-pressed", "true");
  await noSideways(page);
  await shot(page, info, "studio-versions");
  await page.goto("/#/wardrobe");
  const undone = await page.request.post(`/api/commits/${added.commit}/undo`, { headers: H });
  expect(undone.ok()).toBe(true);
  noErrors();
});

/** What Claude would give back: one file, a square per thing, under the ids that the words asked for. Drawn by hand here. */
const claudes = (tags: string[]) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2000 1000">
  <defs><linearGradient id="light" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity=".16"/><stop offset=".45" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".2"/></linearGradient>
    <filter id="soft"><feGaussianBlur stdDeviation="14"/></filter></defs>
  <svg id="ls${tags[0]}" x="0" width="1000" height="1000" viewBox="0 0 1000 1000">
    <clipPath id="tee"><path id="body" d="M385 118 C300 140 235 170 180 240 L70 470 L215 540 L262 450 C272 600 268 760 262 900 C420 926 580 926 738 900 C732 760 728 600 738 450 L785 540 L930 470 L820 240 C765 170 700 140 615 118 C570 190 430 190 385 118 Z"/></clipPath>
    <path d="M385 118 C450 150 550 150 615 118 C570 200 430 200 385 118 Z" fill="#4a1520"/><use href="#body" fill="#6d2230"/>
    <g clip-path="url(#tee)"><g stroke="#e9e0d2" stroke-width="16">${[330, 430, 530, 630, 730, 830].map((y) => `<path d="M40 ${y} H960"/>`).join("")}</g>
      <use href="#body" fill="url(#light)"/><path d="M300 480 C340 640 330 760 310 900 M700 480 C670 650 680 760 690 900" stroke="#2c0b12" stroke-opacity=".45" stroke-width="22" fill="none" filter="url(#soft)"/></g>
    <path d="M385 118 C430 215 570 215 615 118" fill="none" stroke="#55182a" stroke-width="22"/><path d="M262 450 C262 380 270 300 300 215 M738 450 C738 380 730 300 700 215" fill="none" stroke="#3d0f19" stroke-width="3"/>
    <path d="M266 878 C420 904 580 904 734 878" fill="none" stroke="#e9e0d2" stroke-opacity=".5" stroke-width="3" stroke-dasharray="10 6"/></svg>
  <svg id="ls${tags[1]}" x="1000" width="1000" height="1000" viewBox="0 0 1000 1000"><script>alert(1)</script>
    <path id="legs" d="M320 60 H680 C705 330 735 640 750 940 H560 C545 720 525 520 500 360 C475 520 455 720 440 940 H250 C265 640 295 330 320 60 Z" fill="#1f7a78"/><use href="#legs" fill="url(#light)"/>
    <path d="M318 82 H682 V126 H314 Z" fill="#1a6765"/><circle cx="500" cy="104" r="11" fill="#d9c9a4"/><path d="M500 126 V360 M345 126 C345 190 335 220 306 240 M655 126 C655 190 665 220 694 240" fill="none" stroke="#0f4543" stroke-width="4"/></svg>
</svg>`;

test("Claude's drawings come back as code and are kept as drawings", async ({ page }, info) => {
  const noErrors = watchErrors(page, /422/);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/#/wardrobe");
  const names = [`Striped ${info.project.name} tee`, `Sea ${info.project.name} chinos`];
  const items = [];
  for (const [i, [path, colour, category]] of ([[TEE, "#6d2230", "tops"], [TROUSERS, "#1f7a78", "bottoms"]] as const).entries()) {
    const r = await page.request.post("/api/closet/digitise", { headers: { "X-Lastseen": "1" }, multipart: { file: { name: "a.png", mimeType: "image/png", buffer: await drawn(page, path, colour, "#d8d0c0", true) } } });
    const d = await r.json();
    items.push({ name: names[i], category, color: d.suggestion.color, photo: d.photo, picture: d.picture });
  }
  const added = await (await page.request.post("/api/closet/items", { headers: H, data: { items } })).json();
  const ids: string[] = added.items.map((i: { id: string }) => i.id);

  await page.goto(`/#/studio?${ids.map((i) => `item=${i}`).join("&")}`);
  const app = page.getByRole("group", { name: "Your app" }).or(page.getByRole("radiogroup", { name: "Your app" }));
  await app.getByRole("radio", { name: "Claude" }).check({ force: true });
  await app.scrollIntoViewIfNeeded();
  await noSideways(page);
  await shot(page, info, "studio-claude-choose");
  await page.getByRole("button", { name: "Make the pack" }).click();
  await expect(page.locator(".studio-files img")).toHaveCount(2);
  await expect(page.getByRole("link", { name: "Claude" })).toBeVisible();
  const words = (await page.locator(".studio-words").textContent()) ?? "";
  const tags = [...words.matchAll(/<svg id="ls([0-9a-f]{7})"/g)].map((m) => m[1]);
  expect(tags).toHaveLength(2);

  await page.locator(".studio-drop input[type=file]").setInputFiles([{ name: "lastseen-drawings.svg", mimeType: "image/svg+xml", buffer: Buffer.from(claudes(tags)) }]);
  const rows = page.locator(".studio-rows > li");
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0).locator("select")).toHaveValue(ids[0]);
  await expect(rows.nth(1).locator("select")).toHaveValue(ids[1]);
  await expect(rows.first()).toContainText("Drawing, full size");
  await noSideways(page);
  await rows.first().scrollIntoViewIfNeeded();
  await shot(page, info, "studio-claude-look");

  // the same code, pasted, after taking the first ones away
  for (let n = 2; n > 0; n--) { await rows.first().getByRole("button", { name: /^Remove/ }).click(); await expect(rows).toHaveCount(n - 1); }
  await page.getByText("Paste the code instead").click();
  await page.getByLabel("Claude's code").fill("nothing here");
  await page.getByRole("button", { name: "Read the code" }).click();
  await expect(page.getByText("There's no drawing in this.")).toBeVisible();
  await page.getByLabel("Claude's code").fill(`Here it is:\n${claudes(tags)}`);
  await page.getByRole("button", { name: "Read the code" }).click();
  await expect(rows).toHaveCount(2);
  for (const row of [rows.nth(0), rows.nth(1)]) {
    const use = row.getByRole("button", { name: /^(Use it|Using it)/ });
    if (await use.getAttribute("aria-pressed") === "false") await use.click();
  }
  await page.getByRole("button", { name: "Keep 2 new pictures" }).click();
  await expect(rows).toHaveCount(0);

  await page.goto(`/#/item/${ids[0]}`);
  const choices = page.getByRole("list", { name: "Which picture shows" });
  await choices.scrollIntoViewIfNeeded();
  await expect(choices.getByRole("button", { name: "Show drawing" })).toHaveAttribute("aria-pressed", "true");
  await shot(page, info, "studio-claude-kept");
  const undone = await page.request.post(`/api/commits/${added.commit}/undo`, { headers: H });
  expect(undone.ok()).toBe(true);
  noErrors();
});
