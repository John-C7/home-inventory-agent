import type { Page } from "@playwright/test";

/** Invented clothes, drawn on a wall: what the closet cuts out in the browser tests. */
export const TEE = "M36 15 L15 26 L8 45 L23 50 L27 43 V87 H73 V43 L77 50 L92 45 L85 26 L64 15 C61 23 39 23 36 15 Z";
export const TROUSERS = "M31 8 H69 L77 93 H57 L50 38 L43 93 H23 Z";

export async function drawn(page: Page, path: string, colour: string, back: string, creased: boolean): Promise<Buffer> {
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
