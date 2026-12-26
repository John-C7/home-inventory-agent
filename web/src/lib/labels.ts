import { qr, qrPath } from "./qr";
import type { Place } from "../types";

/** Printable QR labels (spec 037, ADR-0024). Pure: which sheet, where each label goes, and what its code opens. */

/** An A4 sheet of stickers, in millimetres. `px`/`py` are from one label's edge to the next one's. */
export interface Sheet { id: string; label: string; w: number; h: number; cols: number; rows: number; left: number; top: number; px: number; py: number }

export const SHEETS: Sheet[] = [
  { id: "big", label: "Big, 99 × 68 mm, 8 on a sheet", w: 99.1, h: 67.7, cols: 2, rows: 4, left: 4.65, top: 13.1, px: 101.6, py: 67.7 },
  { id: "medium", label: "Medium, 64 × 38 mm, 21 on a sheet", w: 63.5, h: 38.1, cols: 3, rows: 7, left: 7.25, top: 15.15, px: 66.04, py: 38.1 },
  { id: "small", label: "Small, 38 × 21 mm, 65 on a sheet", w: 38.1, h: 21.2, cols: 5, rows: 13, left: 4.75, top: 10.7, px: 40.6, py: 21.2 },
];
export const sheetOf = (id: string | null): Sheet => SHEETS.find((s) => s.id === id) ?? SHEETS[1];
export const perSheet = (s: Sheet) => s.cols * s.rows;

export interface LabelThing { key: string; kind: "place" | "item"; id: string; name: string; under: string }
export interface Slot extends LabelThing { x: number; y: number }

/** The labels on pages, left to right and down, leaving free the ones already peeled off the first sheet. */
export function pages(things: LabelThing[], s: Sheet, start = 1): Slot[][] {
  const n = perSheet(s), skip = Math.min(Math.max(1, Math.floor(start) || 1), n) - 1;
  const out: Slot[][] = [];
  things.forEach((t, i) => {
    const at = i + skip, page = Math.floor(at / n), cell = at % n;
    (out[page] ??= []).push({ ...t, x: s.left + (cell % s.cols) * s.px, y: s.top + Math.floor(cell / s.cols) * s.py });
  });
  return out;
}

/** What a label opens: a place's page or a container's, by the id that never changes when it's renamed or moved. */
export const labelLink = (base: string, t: Pick<LabelThing, "kind" | "id">): string =>
  `${base.replace(/\/+$/, "")}/#/${t.kind === "place" ? "places" : "item"}/${encodeURIComponent(t.id)}`;

/** A code's path and the width of its square, with the four clear modules the standard asks for on each side. */
export function labelCode(link: string): { d: string; box: number } {
  const code = qr(link, "M");
  return { d: qrPath(code), box: code.size + 8 };
}

const LOOPBACK = /^(localhost|127(\.\d+){3}|\[::1\])$/;
/** The address this page was opened at, when another device could open it too. */
export const ownBase = (origin: string): string | null => {
  try { return LOOPBACK.test(new URL(origin).hostname) ? null : origin; } catch { return null; }
};

/** Every room, piece of furniture and spot you can stick a label on, in the order of the Places page. */
export function labelPlaces(tree: Place[]): LabelThing[] {
  const out: LabelThing[] = [];
  const walk = (p: Place, above: string[]) => {
    const real = p.kind === "room" || p.kind === "zone" || p.kind === "spot";
    if (real) out.push({ key: `place:${p.id}`, kind: "place", id: p.id, name: p.name, under: above.join(" › ") });
    p.children.forEach((c) => walk(c, real ? [...above, p.name] : above));
  };
  tree.forEach((p) => walk(p, []));
  return out;
}
