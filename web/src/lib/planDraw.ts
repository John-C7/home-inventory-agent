/** Drawing on the floor plan (spec 041), pure: the rubber band, what its corners snap to, which room a piece of
 * furniture was drawn in, and the first free stretch of wall for a template. Boxes are metres, x right, y down. */
import type { Box, Plan, PlanRoom } from "../types";
import { overlaps, snap } from "./planEdit";

export type DrawKind = "room" | "zone";
export interface Rect { x: number; y: number; w: number; d: number }
export interface Pt { x: number; y: number }
/** An edge something can snap to: vertical at x = `at` from y `from` to `to`, or horizontal the other way round. */
export interface SnapLine { axis: "x" | "y"; at: number; from: number; to: number }
export interface Snapped extends Pt { lines: SnapLine[] }

/** Smaller than this is a tap or a slip, not a drawing. */
export const MIN_DRAWN: Record<DrawKind, number> = { room: 0.5, zone: 0.1 };

const r3 = (v: number) => Math.round(v * 1000) / 1000;
const asBox = (r: Rect): Box => ({ ...r, h: 1, z: 0 });
const edges = (b: Rect): SnapLine[] => [
  { axis: "x", at: b.x, from: b.y, to: b.y + b.d }, { axis: "x", at: r3(b.x + b.w), from: b.y, to: b.y + b.d },
  { axis: "y", at: b.y, from: b.x, to: b.x + b.w }, { axis: "y", at: r3(b.y + b.d), from: b.x, to: b.x + b.w },
];

/** What a drawing can snap to. A room: the walls of rooms you drew (a suggested room moves once you draw one). Furniture:
 * every room's walls, and the furniture you drew. */
export function snapLines(plan: Plan, kind: DrawKind): SnapLine[] {
  const rooms = kind === "room" ? plan.rooms.filter((r) => !r.proposed) : plan.rooms;
  return rooms.flatMap((r) => [...edges(r.geometry),
    ...(kind === "zone" ? r.zones.filter((z) => !z.proposed).flatMap((z) => edges(z.geometry)) : [])]);
}

/** The point moved onto the nearest edge within `tol` metres, each axis on its own; else onto the 5 cm grid. Of two
 * edges as close as each other, the one the point is beside wins over one that only lines up with it. */
export function snapPoint(p: Pt, lines: SnapLine[], tol: number): Snapped {
  const hits: SnapLine[] = [];
  const along = (axis: "x" | "y") => {
    const v = p[axis], other = axis === "x" ? p.y : p.x;
    const away = (l: SnapLine) => Math.max(0, l.from - other, other - l.to);
    let best: SnapLine | null = null;
    for (const l of lines) {
      const gap = Math.abs(l.at - v);
      if (l.axis !== axis || gap > tol) continue;
      const bestGap = best ? Math.abs(best.at - v) : Infinity;
      if (gap < bestGap - 1e-6 || (gap < bestGap + 1e-6 && away(l) < away(best!))) best = l;
    }
    if (best) hits.push(best);
    return best ? best.at : snap(v);
  };
  return { x: along("x"), y: along("y"), lines: hits };
}

/** The box between two corners, whichever way it was dragged. */
export function rubberBand(a: Pt, b: Pt): Rect {
  return { x: r3(Math.min(a.x, b.x)), y: r3(Math.min(a.y, b.y)), w: r3(Math.abs(a.x - b.x)), d: r3(Math.abs(a.y - b.y)) };
}

export const bigEnough = (r: Rect, kind: DrawKind) => r.w >= MIN_DRAWN[kind] - 1e-9 && r.d >= MIN_DRAWN[kind] - 1e-9;

function common(a: Rect, b: Rect): Rect | null {
  const x = Math.max(a.x, b.x), y = Math.max(a.y, b.y);
  const w = Math.min(a.x + a.w, b.x + b.w) - x, d = Math.min(a.y + a.d, b.y + b.d) - y;
  return w > 0 && d > 0 ? { x: r3(x), y: r3(y), w: r3(w), d: r3(d) } : null;
}

/** The room a piece of furniture was drawn in (the one it covers most of) and the box kept inside its walls. */
export function roomFor(plan: Plan, rect: Rect): { room: PlanRoom; rect: Rect } | null {
  let best: { room: PlanRoom; rect: Rect } | null = null;
  for (const room of plan.rooms) {
    const inside = common(rect, room.geometry);
    if (inside && (!best || inside.w * inside.d > best.rect.w * best.rect.d)) best = { room, rect: inside };
  }
  return best;
}

/** A first free place for a w × d box against a wall: along the top, the bottom, then turned along the left and right.
 * `turned` means it was rotated a quarter. Null when it fits nowhere. */
export function freeWall(room: Rect, taken: Rect[], w: number, d: number): (Rect & { turned: boolean }) | null {
  const step = 0.05;
  const free = (r: Rect) => !taken.some((t) => overlaps(asBox(r), asBox(t), 0.001));
  const walk = (bw: number, bd: number, at: (s: number) => Pt, length: number, turned: boolean) => {
    if (bw > room.w + 1e-9 || bd > room.d + 1e-9) return null;
    for (let i = 0; i * step <= length + 1e-9; i++) {
      const p = at(i * step);
      const r = { x: r3(p.x), y: r3(p.y), w: bw, d: bd };
      if (free(r)) return { ...r, turned };
    }
    return null;
  };
  const right = room.x + room.w, bottom = room.y + room.d;
  return walk(w, d, (s) => ({ x: room.x + s, y: room.y }), room.w - w, false)
    ?? walk(w, d, (s) => ({ x: room.x + s, y: bottom - d }), room.w - w, false)
    ?? walk(d, w, (s) => ({ x: room.x, y: room.y + s }), room.d - w, true)
    ?? walk(d, w, (s) => ({ x: right - d, y: room.y + s }), room.d - w, true);
}

/** Where a new room or home goes: sharing the right-hand wall of what's drawn, level with its top. An empty plan starts
 * at 0, 0. */
export function besideHome(plan: Plan): Pt {
  const drawn = plan.rooms.filter((r) => !r.proposed).map((r) => r.geometry);
  if (!drawn.length) return { x: 0, y: 0 };
  return { x: r3(Math.max(...drawn.map((g) => g.x + g.w))), y: r3(Math.min(...drawn.map((g) => g.y))) };
}

export const sizeText = (r: Rect) => `${r.w.toFixed(2)} × ${r.d.toFixed(2)} m`;
