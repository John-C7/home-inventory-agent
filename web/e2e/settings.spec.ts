import { expect, test } from "@playwright/test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { noSideways, shot, watchErrors } from "./helpers";

/** SC-057-11 and SC-058-12: background work, and the nightly backup from turning it on to testing it. */
test("Settings: turn the nightly backup on, keep the key, test it", async ({ page, request }, info) => {
  const clean = watchErrors(page, /422/);
  await request.delete("/api/backup", { headers: { "X-Lastseen": "1" } });
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "lastseen-e2e-usb-"));
  await page.goto("/#/settings");
  const panel = page.getByRole("region", { name: "Nightly backup" });
  await panel.getByLabel("Folder on this computer").fill(path.join(folder, "nope"));
  await panel.getByRole("button", { name: /Turn on|Use this folder/ }).click();
  await expect(page.getByText(/There's no folder at/)).toBeVisible();

  const answer = page.waitForResponse((r) => r.url().endsWith("/api/backup") && r.request().method() === "PUT");
  await panel.getByLabel("Folder on this computer").fill(folder);
  await panel.getByRole("button", { name: /Turn on|Use this folder/ }).click();
  let key = (await (await answer).json()).recovery_key as string | null;
  if (!key) {                                                   // the second project finds the first one's key in place
    await panel.getByRole("button", { name: "I lost my key" }).click();
    const again = page.waitForResponse((r) => r.url().endsWith("/api/backup") && r.request().method() === "PUT");
    await page.getByRole("button", { name: "Make a new key" }).click();
    key = (await (await again).json()).recovery_key as string;
  }
  await expect(panel.getByText(key)).toBeVisible();
  await noSideways(page);
  await panel.scrollIntoViewIfNeeded();
  await shot(page, info, "settings-backup-key");
  await panel.getByRole("button", { name: "I've put it somewhere safe" }).click();
  await expect(page.getByText(key)).toHaveCount(0);

  await expect(panel.getByText(/Last backup: (?!none)/)).toBeVisible({ timeout: 30_000 });
  await panel.getByRole("button", { name: "Test it now" }).click();
  await expect(panel.getByText(/Last test: (?!none)/)).toBeVisible({ timeout: 30_000 });
  await panel.getByRole("button", { name: "Check my key" }).click();
  await page.getByRole("textbox", { name: "Recovery key" }).fill(key.toLowerCase());
  await page.getByRole("button", { name: "Check", exact: true }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);

  await page.reload();
  const jobs = page.getByRole("region", { name: "Background work" });
  await expect(jobs.getByRole("listitem").filter({ hasText: "Test the backup" })).toContainText("It restores");
  await expect(jobs.getByRole("listitem").filter({ hasText: "Push to the backup remote" })).toContainText("Not yet");
  await noSideways(page);
  await jobs.scrollIntoViewIfNeeded();
  await shot(page, info, "settings-jobs");
  clean();
});
