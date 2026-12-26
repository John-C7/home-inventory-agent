/** Dragging a thing on the plan, and the lost-and-found layer (spec 043), pure: where a drop lands, where the labels
 * of what's on a piece of furniture go, and how searches add up per piece of furniture. Metres, x right, y down. */
import type { LostPlaces, LostPlace, Plan, PlanThing } from "../types";
import type { Rect, Pt } from "./planDraw";
import type { View } from "./planEdit";

export interface DropBox { id: string; rect: Rect }

const inside = (p: Pt, r: Rect) => p.x >= r.x && p.x <= r.x + r.w && p.y >= r.y && p.y <= r.y + r.d;
const away = (p: Pt, r: Rect) => Math.hypot(Math.max(r.x - p.x, 0, p.x - r.x - r.w), Math.max(r.y - p.y, 0, p.y - r.y - r.d));

/** The place under a point: an open list first, then furniture (grown to a fingertip, `hit` metres; the nearest one wins),
 * then the room. Null outside everything. */
export function dropAt(p: Pt, list: DropBox[], zones: DropBox[], rooms: DropBox[], hit: number): string | null {
  const row = list.find((b) => inside(p, b.rect));
  if (row) return row.id;
  let best: { id: string; gap: number; mid: number } | null = null;
  for (const z of zones) {
    const { x, y, w, d } = z.rect;
    const gw = Math.max(0, hit - w) / 2, gd = Math.max(0, hit - d) / 2;
    if (!inside(p, { x: x - gw, y: y - gd, w: w + 2 * gw, d: d + 2 * gd })) continue;
    const gap = away(p, z.rect), mid = Math.hypot(p.x - x - w / 2, p.y - y - d / 2);
    if (!best || gap < best.gap - 1e-9 || (gap < best.gap + 1e-9 && mid < best.mid)) best = { id: z.id, gap, mid };
  }
  return best?.id ?? rooms.find((r) => inside(p, r.rect))?.id ?? null;
}

/** `n` rows of `w` × `h` beside a box: to its right when there's room in the view, else its left, else over it; moved up
 * or down to stay in view. */
export function rowsBeside(box: Rect, n: number, w: number, h: number, gap: number, view: View): Rect[] {
  const right = box.x + box.w + gap, left = box.x - gap - w;
  const fits = (x: number) => x >= view.x + gap && x + w <= view.x + view.w - gap;
  const x = fits(right) ? right : fits(left) ? left
    : Math.max(view.x + gap, Math.min(view.x + view.w - gap - w, box.x + box.w / 2 - w / 2));
  const tall = n * h;
  const y = Math.max(view.y + gap, Math.min(view.y + view.h - gap - tall, box.y + box.d / 2 - tall / 2));
  return Array.from({ length: n }, (_, i) => ({ x, y: y + i * h, w, d: h }));
}

/** How far to pan (pixels) while a thing is held this close to an edge: nothing away from it, faster at it. */
export function edgePan(p: Pt, width: number, height: number, band = 36, max = 9): Pt {
  const one = (v: number, size: number) => (v < band ? -max * Math.min(1, (band - v) / band) : v > size - band ? max * Math.min(1, (v - size + band) / band) : 0);
  return { x: one(p.x, width), y: one(p.y, height) };
}

export interface CarriedThing extends PlanThing { from: string }

/** What's on a piece of furniture or loose in a room, spots included, each with the place it's exactly at. */
export function thingsAt(plan: Plan, id: string): CarriedThing[] {
  const at = (n: { id: string; things?: PlanThing[] }) => (n.things ?? []).map((t) => ({ ...t, from: n.id }));
  for (const r of plan.rooms) {
    if (r.id === id) return at(r);
    for (const z of r.zones) if (z.id === id) return [...at(z), ...z.spots.flatMap(at)];
  }
  const a = plan.away.find((x) => x.id === id);
  return a ? at(a) : [];
}

/** "Drawer 1, Desk", "Desk, Room 1", "Room 1", "Bag": enough to know where you're dropping. */
export function placeLabel(plan: Plan, id: string): string {
  for (const r of plan.rooms) {
    if (r.id === id) return r.name;
    for (const z of r.zones) {
      if (z.id === id) return `${z.name}, ${r.name}`;
      const s = z.spots.find((x) => x.id === id);
      if (s) return `${s.name}, ${z.name}`;
    }
  }
  return plan.away.find((a) => a.id === id)?.name ?? "that place";
}

// ── the lost-and-found layer ────────────────────────────────────────────────
export type LostMetric = "found" | "missed";
/** Four steps of colour for a count, 0 for none: 1, 2–3, 4–6, 7 or more. */
export const LOST_STEPS = ["1", "2–3", "4–6", "7+"];
export const lostStep = (n: number) => (n <= 0 ? 0 : n === 1 ? 1 : n <= 3 ? 2 : n <= 6 ? 3 : 4);

/** The count to show on each box: furniture counts its spots too; a room counts only itself (its furniture is right there). */
export function lostCounts(plan: Plan, lost: LostPlaces, metric: LostMetric): Map<string, number> {
  const at = new Map(lost.places.map((p) => [p.id, p[metric]]));
  const out = new Map<string, number>();
  const put = (id: string, n: number) => { if (n > 0) out.set(id, n); };
  for (const r of plan.rooms) {
    put(r.id, at.get(r.id) ?? 0);
    for (const z of r.zones) put(z.id, (at.get(z.id) ?? 0) + z.spots.reduce((n, s) => n + (at.get(s.id) ?? 0), 0));
  }
  for (const a of plan.away) put(a.id, at.get(a.id) ?? 0);
  return out;
}

const times = (n: number) => (n === 1 ? "once" : n === 2 ? "twice" : `${n} times`);

/** The busiest places as sentences: "4 times: House keys 3, Wallet". */
export function lostRows(lost: LostPlaces, metric: LostMetric, limit = 6): { place: LostPlace; text: string }[] {
  return lost.places.filter((p) => p[metric] > 0).sort((a, b) => b[metric] - a[metric]).slice(0, limit).map((place) => {
    const items = place.items.filter((i) => i[metric] > 0).sort((a, b) => b[metric] - a[metric]);
    const names = items.slice(0, 3).map((i) => (i[metric] > 1 && items.length > 1 ? `${i.name} ${i[metric]}` : i.name)).join(", ");
    return { place, text: `${times(place[metric])}: ${names}${items.length > 3 ? ` and ${items.length - 3} more` : ""}` };
  });
}
