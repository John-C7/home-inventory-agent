import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import path from "node:path";
import { noSideways, shot, watchErrors } from "./helpers";

const PEOPLE = "SC-065-05", SCREENS = "SC-065-09";
const python = path.resolve(import.meta.dirname, "../../backend", process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
/** What whoever runs the server does on it. */
const invitation = () => /Invitation: (\S+)/.exec(execFileSync(python, ["-m", "lastseen.cli", "host", "--folder", process.env.LASTSEEN_E2E_HOST!, "invite"], { encoding: "utf8" }))![1];
const PASSWORD = "four green umbrellas";

test(`${SCREENS} ${PEOPLE} join with an invitation, add a thing, invite someone, sign out and in`, async ({ page, browser }, info) => {
  const noErrors = watchErrors(page, /401/), who = `sam-${info.project.name}`;
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await shot(page, info, "host-sign-in");
  await page.goto(`/#/join/${invitation()}`);
  await page.getByLabel("Your name").fill("Sam");
  await page.getByLabel("Sign-in name").fill(who);
  await page.getByLabel("Password").fill(PASSWORD);
  await noSideways(page);
  await shot(page, info, "host-join");
  await page.getByRole("button", { name: "Join" }).click();
  await expect(page.getByRole("button", { name: "Start", exact: true })).toBeVisible();          // a new home begins with its rooms
  await expect(page.getByText("Explore a sample home")).toHaveCount(0);
  await page.goto("/#/items");
  await page.getByRole("button", { name: "Add item", exact: true }).first().click();
  const adding = page.getByRole("dialog");
  await adding.getByLabel("Name", { exact: true }).fill("Blue umbrella");
  await adding.getByRole("button", { name: "Add item", exact: true }).click();
  await expect(adding).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Blue umbrella" }).first()).toBeVisible();      // its own page opens

  await page.goto("/#/settings");
  await expect(page.getByText(`sign in as ${who}`)).toBeVisible();
  await page.getByRole("button", { name: "Invite someone" }).click();
  const link = (await page.locator(".command-text").textContent())!;
  await noSideways(page);
  await shot(page, info, "host-account");
  const other = await (await browser.newContext()).newPage();
  await other.goto(new URL(link).hash.replace(/^/, new URL(page.url()).origin + "/"));
  await other.getByLabel("Your name").fill("Kim");
  await other.getByLabel("Sign-in name").fill(`kim-${info.project.name}`);
  await other.getByLabel("Password").fill(PASSWORD);
  await other.getByRole("button", { name: "Join" }).click();
  await other.goto(new URL("/#/items", page.url()).href);
  await expect(other.getByRole("link", { name: "Blue umbrella" })).toBeVisible();

  await page.goto("/#/phone");
  await page.getByRole("button", { name: "Show a code" }).click();
  await expect(page.locator(".phone-code-text")).toHaveText(/^[A-Z2-9]{4}-[A-Z2-9]{4}$/);
  await noSideways(page);

  for (const at of ["", "today", "organise", "labels", "assistant", "start"]) {       // nothing on them asks for what a server doesn't do
    await page.goto(`/#/${at}`);
    await expect(page.locator("h1").first()).toBeVisible();
    await expect(page.getByText("run for you")).toHaveCount(0);
  }
  await page.goto("/#/settings");
  await page.reload();
  await page.getByRole("button", { name: "Remove Kim" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(page.getByRole("button", { name: "Remove Kim" })).toHaveCount(0);
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByLabel("Sign-in name").fill(who);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toHaveCount(0);
  noErrors();
});
