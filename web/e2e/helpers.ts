import { expect, type Page, type TestInfo } from "@playwright/test";

export const H = { "X-Lastseen": "1", "Content-Type": "application/json" };
export const onPhone = (info: TestInfo) => info.project.name.endsWith("phone");

/** Errors a person would never see but we should: collected from the start of a test, checked at its end. */
export function watchErrors(page: Page, expected?: RegExp): () => void {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  return () => expect(errors.filter((e) => !expected?.test(e))).toEqual([]);
}

export async function noSideways(page: Page): Promise<void> {
  const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(over).toBeLessThanOrEqual(0);
}

/** The screen in light and dark, for a person to look at (web/shots/, uploaded by CI). */
export async function shot(page: Page, info: TestInfo, name: string): Promise<void> {
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
    await page.screenshot({ path: `shots/${info.project.name}/${name}-${scheme}.png` });
  }
  await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
}

/** Where a point of the plan (metres) is on the screen. */
export async function onPlan(page: Page, x: number, y: number): Promise<{ x: number; y: number }> {
  return page.locator(".map-page .plan-svg").evaluate((el, p) => {
    const at = new DOMPoint(p.x, p.y).matrixTransform((el as SVGSVGElement).getScreenCTM()!);
    return { x: at.x, y: at.y };
  }, { x, y });
}

/** Press at `from`, move to `to` in steps, optionally look before letting go. A finger on the phone, a mouse otherwise. */
export async function drag(page: Page, info: TestInfo, from: { x: number; y: number }, to: { x: number; y: number },
  before?: (moveTo: (p: { x: number; y: number }) => Promise<void>) => Promise<void>, holdMs = 0): Promise<void> {
  const at = (i: number) => ({ x: from.x + ((to.x - from.x) * i) / 10, y: from.y + ((to.y - from.y) * i) / 10 });
  if (onPhone(info)) {
    const cdp = await page.context().newCDPSession(page);
    const touch = (type: "touchStart" | "touchMove" | "touchEnd", p?: { x: number; y: number }) =>
      cdp.send("Input.dispatchTouchEvent", { type, touchPoints: p ? [p] : [] });
    await touch("touchStart", from);
    if (holdMs) await page.waitForTimeout(holdMs);
    for (let i = 1; i <= 10; i++) await touch("touchMove", at(i));
    await before?.(async (p) => { await touch("touchMove", p); });
    await touch("touchEnd");
    return;
  }
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  if (holdMs) await page.waitForTimeout(holdMs);
  for (let i = 1; i <= 10; i++) await page.mouse.move(at(i).x, at(i).y);
  await before?.(async (p) => { await page.mouse.move(p.x, p.y, { steps: 4 }); });
  await page.mouse.up();
}
