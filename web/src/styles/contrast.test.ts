import { beforeAll, describe, expect, it } from "vitest";

const SCENARIO = "SC-027-08";

/** Every `--name: light-dark(#light, #dark)` in tokens.css. */
function readTokens(css: string): Record<string, [string, string]> {
  const out: Record<string, [string, string]> = {};
  for (const m of css.matchAll(/--([\w-]+):\s*light-dark\((#[0-9a-f]{6}),\s*(#[0-9a-f]{6})\)/gi)) out[m[1]] = [m[2], m[3]];
  return out;
}

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const channel = (v: number) => { const c = v / 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
const luminance = (hex: string) => { const [r, g, b] = rgb(hex).map(channel); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}
/** `color-mix(in srgb, a p%, b)` */
function mix(a: string, b: string, p: number): string {
  const A = rgb(a), B = rgb(b);
  return `#${A.map((v, i) => Math.round((v * p + B[i] * (100 - p)) / 100).toString(16).padStart(2, "0")).join("")}`;
}

type T = Record<string, string>;
/** [what, foreground, background, needed], as components.css and pages.css combine the tokens. */
const PAIRS: [string, (t: T) => string, (t: T) => string, number][] = [
  ["error toast text", (t) => t["crit-ink"], (t) => t["crit-soft"], 4.5],
  ["API-down banner", (t) => t["crit-ink"], (t) => t["crit-soft"], 4.5],
  ["pill, pin tone", (t) => t["pin-ink"], (t) => mix(t.pin, t.surface, 13), 4.5],
  ["pill, ok tone", (t) => t["ok-ink"], (t) => mix(t.ok, t.surface, 13), 4.5],
  ["pill, crit tone", (t) => t["crit-ink"], (t) => mix(t.crit, t.surface, 13), 4.5],
  ["pill, warn tone", (t) => t["pin-ink"], (t) => mix(t.warn, t.surface, 13), 4.5],
  ["chip, ok tone", (t) => t["ok-ink"], (t) => mix(t.ok, t.surface, 12), 4.5],
  ["field border on surface", (t) => t.control, (t) => t.surface, 3],
  ["field border on paper", (t) => t.control, (t) => t.paper, 3],
  ["field border on surface-2", (t) => t.control, (t) => t["surface-2"], 3],
  ["body text on paper", (t) => t.ink, (t) => t.paper, 4.5],
  ["quiet text on surface-2", (t) => t["ink-2"], (t) => t["surface-2"], 4.5],
  ["disabled button text", (t) => t["ink-3"], (t) => t["surface-2"], 4.5],
  ["primary button", (t) => t["on-accent"], (t) => t.accent, 4.5],
  ["link on paper", (t) => t["accent-ink"], (t) => t.paper, 4.5],
  ["toast text", (t) => t.surface, (t) => t.ink, 4.5],
  ["toast Undo", (t) => t["toast-action"], (t) => t.ink, 4.5],
  ["focus ring on surface", (t) => t.focus, (t) => t.surface, 3],
];

/** tokens.css as written (vitest blanks CSS imports, so it's read from disk; node:fs is a dev-only import). */
async function readTokensCss(): Promise<string> {
  const fsModule = "node:fs";
  const fs = (await import(/* @vite-ignore */ fsModule)) as { readFileSync: (p: URL, enc: "utf8") => string };
  return fs.readFileSync(new URL("./tokens.css", import.meta.url), "utf8");
}

describe(`${SCENARIO} contrast in both themes`, () => {
  let tokens: Record<string, [string, string]> = {};
  beforeAll(async () => { tokens = readTokens(await readTokensCss()); });

  it("reads every colour token used below", () => {
    for (const name of ["paper", "surface", "surface-2", "ink", "ink-2", "ink-3", "control", "accent", "on-accent", "accent-ink",
      "pin", "pin-ink", "on-pin", "ok", "ok-ink", "warn", "crit", "crit-ink", "crit-soft", "focus", "toast-action"]) {
      expect(tokens[name], `--${name} is a light-dark() pair of hex colours`).toBeDefined();
    }
  });

  for (const [side, i] of [["light", 0], ["dark", 1]] as const) {
    it(`text is at least 4.5:1 and field borders at least 3:1 in the ${side} theme`, () => {
      const t: T = Object.fromEntries(Object.entries(tokens).map(([k, v]) => [k, v[i]]));
      const failures = PAIRS
        .map(([what, fg, bg, need]) => ({ what, ratio: contrast(fg(t), bg(t)), need }))
        .filter((r) => r.ratio < r.need)
        .map((r) => `${r.what}: ${r.ratio.toFixed(2)} < ${r.need}`);
      expect(failures).toEqual([]);
    });
  }

  it("the check itself catches a failing pair", () => {
    expect(contrast("#ffffff", "#c47a12")).toBeLessThan(4.5);   // white on amber, the old dark-mode bug
    expect(contrast("#000000", "#ffffff")).toBeCloseTo(21, 0);
  });
});
