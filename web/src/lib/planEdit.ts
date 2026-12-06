/** The floor plan's maths (spec 031), pure so it's tested without a DOM: resizing by any of 8 handles,
 * turning a box 90° (with what's on it), nudging, the overlap and "sticks out" checks the server makes,
 * an undo stack for unsaved edits, and the zoomable view (a viewBox in metres). */
import type { Box, Plan } from "../types";

export const SNAP = 0.05;
export const MIN_SIZE = 0.1;
/** the server's TOLERANCE_M: overlaps thinner than this either way don't count (spec 040, B-18) */
export const TOLERANCE = 0.05;

const r3 = (v: number) => Math.round(v * 1000) / 1000;
export const snap = (v: number) => r3(Math.round(v / SNAP) * SNAP);

// ── editing ─────────────────────────────────────────────────────────────────
export type Handle = "nw" | "n" | "ne" | "e" | "se" | "s" | "sw" | "w";
export const HANDLES: Handle[] = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];

/** Where a handle sits on a box. */
export function handlePoint(b: Box, h: Handle): { x: number; y: number } {
  const x = h.includes("w") ? b.x : h.includes("e") ? b.x + b.w : b.x + b.w / 2;
  const y = h.includes("n") ? b.y : h.includes("s") ? b.y + b.d : b.y + b.d / 2;
  return { x, y };
}

/** The box after dragging one handle by (dx, dy) metres from where the drag started. The opposite edge stays
 * put, sizes snap to 5 cm and never go under `min`. */
export function resizeBox(b: Box, h: Handle, dx: number, dy: number, min = MIN_SIZE): Box {
  let { x, y, w, d } = b;
  const right = b.x + b.w, bottom = b.y + b.d;
  if (h.includes("w")) { x = Math.min(snap(b.x + dx), r3(right - min)); w = right - x; }
  if (h.includes("e")) w = Math.max(min, snap(b.w + dx));
  if (h.includes("n")) { y = Math.min(snap(b.y + dy), r3(bottom - min)); d = bottom - y; }
  if (h.includes("s")) d = Math.max(min, snap(b.d + dy));
  return { ...b, x: r3(x), y: r3(y), w: r3(w), d: r3(d) };
}

/** Every box moved by (dx, dy), each corner snapped to 5 cm (a room carries its furniture). */
export function moveBoxes(boxes: Record<string, Box>, dx: number, dy: number, snapped = true): Record<string, Box> {
  const out: Record<string, Box> = {};
  for (const [id, b] of Object.entries(boxes)) {
    out[id] = { ...b, x: snapped ? snap(b.x + dx) : r3(b.x + dx), y: snapped ? snap(b.y + dy) : r3(b.y + dy) };
  }
  return out;
}

/** A box turned 90° clockwise (as drawn: x right, y down) about a point: its centre moves around the point
 * and its width and depth swap. */
export function rotateAbout(b: Box, cx: number, cy: number): Box {
  const bx = b.x + b.w / 2, by = b.y + b.d / 2;
  const nx = cx - (by - cy), ny = cy + (bx - cx);
  return { ...b, x: r3(nx - b.d / 2), y: r3(ny - b.w / 2), w: b.d, d: b.w };
}

/** `boxes` turned together about the centre of the box `pivot` names: a room turns with its furniture. */
export function rotateGroup(boxes: Record<string, Box>, pivot: string): Record<string, Box> {
  const p = boxes[pivot];
  if (!p) return boxes;
  const cx = p.x + p.w / 2, cy = p.y + p.d / 2;
  const out: Record<string, Box> = {};
  for (const [id, b] of Object.entries(boxes)) out[id] = rotateAbout(b, cx, cy);
  return out;
}

/** True when two boxes overlap by more than the server's tolerance both ways. */
export function overlaps(a: Box, b: Box, tol = TOLERANCE): boolean {
  const ix = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
  const iy = Math.min(a.y + a.d, b.y + b.d) - Math.max(a.y, b.y);
  return ix > tol + 1e-9 && iy > tol + 1e-9;
}

/** True when `child` fits inside `parent` (with the server's tolerance). */
export function fitsInside(child: Box, parent: Box, tol = TOLERANCE): boolean {
  return child.x >= parent.x - tol && child.y >= parent.y - tol
    && child.x + child.w <= parent.x + parent.w + tol && child.y + child.d <= parent.y + parent.d + tol;
}

export interface PlanProblem { id: string; kind: "overlap" | "outside"; other: string; text: string }

/** What's wrong with the boxes you changed: a room over another room, a piece of furniture over another one
 * in the same room, or furniture sticking out of its room (the server refuses that one). */
export function planProblems(plan: Plan, drafts: Record<string, Box>): PlanProblem[] {
  const box = (id: string, g: Box) => drafts[id] ?? g;
  const out: PlanProblem[] = [];
  const seen = new Set<string>();
  const pair = (a: string, b: string) => [a, b].sort().join("|");
  for (const room of plan.rooms) {
    const rg = box(room.id, room.geometry);
    if (drafts[room.id]) {
      for (const other of plan.rooms) {
        if (other.id === room.id || seen.has(pair(room.id, other.id))) continue;
        if (overlaps(rg, box(other.id, other.geometry))) {
          seen.add(pair(room.id, other.id));
          out.push({ id: room.id, kind: "overlap", other: other.id, text: `${room.name} overlaps ${other.name}.` });
        }
      }
    }
    for (const z of room.zones) {
      const changed = !!drafts[z.id] || !!drafts[room.id];
      if (!changed) continue;
      const zg = box(z.id, z.geometry);
      if (!fitsInside(zg, rg)) {
        out.push({ id: z.id, kind: "outside", other: room.id, text: `${z.name} sticks out of ${room.name}; it has to fit inside to save.` });
      }
      if (!drafts[z.id]) continue;
      for (const o of room.zones) {
        if (o.id === z.id || seen.has(pair(z.id, o.id))) continue;
        if (overlaps(zg, box(o.id, o.geometry))) {
          seen.add(pair(z.id, o.id));
          out.push({ id: z.id, kind: "overlap", other: o.id, text: `${z.name} overlaps ${o.name}.` });
        }
      }
    }
  }
  return out;
}

// ── undo for unsaved edits ──────────────────────────────────────────────────
export interface EditStack<T> { past: T[]; future: T[] }
export const emptyStack = <T,>(): EditStack<T> => ({ past: [], future: [] });

/** Remember `before` (the state just before an edit); a new edit forgets what was undone. */
export function record<T>(s: EditStack<T>, before: T, limit = 100): EditStack<T> {
  return { past: [...s.past, before].slice(-limit), future: [] };
}

export function undoStep<T>(s: EditStack<T>, current: T): { stack: EditStack<T>; value: T } | null {
  if (!s.past.length) return null;
  return { stack: { past: s.past.slice(0, -1), future: [current, ...s.future] }, value: s.past[s.past.length - 1] };
}

export function redoStep<T>(s: EditStack<T>, current: T): { stack: EditStack<T>; value: T } | null {
  if (!s.future.length) return null;
  return { stack: { past: [...s.past, current], future: s.future.slice(1) }, value: s.future[0] };
}

// ── the view: a viewBox in metres, kept at the element's aspect ─────────────
export interface View { x: number; y: number; w: number; h: number }
export interface Frame { x: number; y: number; w: number; d: number }

/** The frame plus `pad` metres all round, widened to `aspect` (width / height) and centred. */
export function fitView(f: Frame, pad: number, aspect: number): View {
  let w = f.w + 2 * pad, h = f.d + 2 * pad;
  if (aspect > 0 && Number.isFinite(aspect)) {
    if (w / h < aspect) w = h * aspect;
    else h = w / aspect;
  }
  const cx = f.x + f.w / 2, cy = f.y + f.d / 2;
  return { x: cx - w / 2, y: cy - h / 2, w, h };
}

/** Zoomed in by `factor` (2 = twice as close) keeping the point `p` (metres) where it is on screen. */
export function zoomAt(v: View, factor: number, p: { x: number; y: number }): View {
  return { x: p.x - (p.x - v.x) / factor, y: p.y - (p.y - v.y) / factor, w: v.w / factor, h: v.h / factor };
}

export function panBy(v: View, dx: number, dy: number): View {
  return { ...v, x: v.x + dx, y: v.y + dy };
}

/** Never further out than `home` (the fitted view) or closer than `maxZoom` times it, and the centre stays
 * over the home so you can't lose the plan off the edge. */
export function clampView(v: View, home: View, maxZoom = 14): View {
  const w = Math.min(home.w, Math.max(home.w / maxZoom, v.w));
  const h = w * (v.h / v.w);
  let cx = v.x + v.w / 2, cy = v.y + v.h / 2;
  cx = Math.min(home.x + home.w, Math.max(home.x, cx));
  cy = Math.min(home.y + home.h, Math.max(home.y, cy));
  if (w >= home.w - 1e-9) { cx = home.x + home.w / 2; cy = home.y + home.h / 2; }
  return { x: cx - w / 2, y: cy - h / 2, w, h };
}

/** The same view at another aspect (the element was resized), around its centre. */
export function withAspect(v: View, aspect: number): View {
  const cx = v.x + v.w / 2, cy = v.y + v.h / 2;
  const area = v.w * v.h;
  const w = Math.sqrt(area * aspect), h = w / aspect;
  return { x: cx - w / 2, y: cy - h / 2, w, h };
}

/** Screen pixels per metre for a view shown in a `width` × `height` element (preserveAspectRatio meet). */
export function pxPerMetre(v: View, width: number, height: number): number {
  return Math.min(width / v.w, height / v.h);
}

/** A point on the element (pixels from its top-left) in metres. */
export function toMetres(v: View, width: number, height: number, sx: number, sy: number): { x: number; y: number } {
  const k = pxPerMetre(v, width, height);
  const ox = (width - v.w * k) / 2, oy = (height - v.h * k) / 2;
  return { x: v.x + (sx - ox) / k, y: v.y + (sy - oy) / k };
}

type Pt = { x: number; y: number };

/** Two fingers moved from (a0, b0) to (a1, b1) (pixels on the element): zoom by how far apart they are now
 * and move with their midpoint, so the spot under the fingers stays under them. */
export function pinchView(start: View, width: number, height: number, a0: Pt, b0: Pt, a1: Pt, b1: Pt): View {
  const d0 = Math.hypot(b0.x - a0.x, b0.y - a0.y), d1 = Math.hypot(b1.x - a1.x, b1.y - a1.y);
  const factor = d0 > 0 && d1 > 0 ? d1 / d0 : 1;
  const m0 = { x: (a0.x + b0.x) / 2, y: (a0.y + b0.y) / 2 }, m1 = { x: (a1.x + b1.x) / 2, y: (a1.y + b1.y) / 2 };
  const anchor = toMetres(start, width, height, m0.x, m0.y);
  const zoomed = zoomAt(start, factor, anchor);
  const k = pxPerMetre(zoomed, width, height);
  return panBy(zoomed, -(m1.x - m0.x) / k, -(m1.y - m0.y) / k);
}

/** A view part of the way from `a` to `b` (0–1, eased), for a short glide. */
export function between(a: View, b: View, t: number): View {
  const e = 1 - (1 - t) ** 3;
  return { x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e, w: a.w + (b.w - a.w) * e, h: a.h + (b.h - a.h) * e };
}

export const viewBoxOf = (v: View) => `${r3(v.x)} ${r3(v.y)} ${r3(v.w)} ${r3(v.h)}`;
