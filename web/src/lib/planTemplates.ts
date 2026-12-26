/** Ready-made furniture, rooms and small homes for the floor plan (spec 041), and the rows they become for
 * `POST /api/plan/places`. Pure. Sizes are ordinary ones, in metres; every number can be changed in Edit layout. */
import type { Box } from "../types";
import type { Rect } from "./planDraw";

/** A spot as a share of its furniture's footprint (0–1), at a height in metres. */
export interface SpotTemplate { name: string; fx?: number; fw?: number; z: number; h: number }
export interface FurnitureTemplate { id: string; name: string; title: string; w: number; d: number; h: number; z?: number; spots: SpotTemplate[] }
export interface RoomTemplate { id: string; name: string; w: number; d: number; furniture: { of: string; x: number; y: number; turned?: boolean }[] }
export interface HomeTemplate { id: string; name: string; rooms: { of: string; x: number; y: number }[] }

export interface PlaceRow { key: string; name: string; kind: "room" | "zone" | "spot"; parent?: string; geometry?: Box }

const r3 = (v: number) => Math.round(v * 1000) / 1000;
/** n shelves, "Top shelf" to "Bottom shelf" (or Shelf 1…n for more than three), spread over a height. */
function shelves(n: number, from: number, to: number): SpotTemplate[] {
  const names = n === 1 ? ["Shelf"] : n === 2 ? ["Top shelf", "Bottom shelf"] : n === 3 ? ["Top shelf", "Middle shelf", "Bottom shelf"]
    : Array.from({ length: n }, (_, i) => `Shelf ${i + 1}`);
  return names.map((name, i) => ({ name, z: r3(to - ((to - from) * i) / Math.max(1, n - 1)), h: 0.03 }));
}
/** n drawers from the top down. */
function drawers(n: number, from: number, to: number, side?: { fx: number; fw: number }): SpotTemplate[] {
  const h = r3((to - from) / n);
  return Array.from({ length: n }, (_, i) => ({ name: `Drawer ${i + 1}`, z: r3(to - h * (i + 1)), h, ...side }));
}

export const FURNITURE: FurnitureTemplate[] = [
  { id: "study-desk", name: "Study desk", title: "Study desk with 3 shelves", w: 1.4, d: 0.7, h: 1.6,
    spots: [...shelves(3, 0.95, 1.5), { name: "Desk top", z: 0.72, h: 0.03 }] },
  { id: "desk-drawers", name: "Desk", title: "Desk with 3 drawers", w: 1.4, d: 0.7, h: 0.75,
    spots: [{ name: "Desk top", z: 0.72, h: 0.03 }, ...drawers(3, 0.12, 0.7, { fx: 0.68, fw: 0.32 })] },
  { id: "kitchen-counter", name: "Kitchen counter", title: "Kitchen counter with 3 drawers", w: 1.8, d: 0.6, h: 0.9,
    spots: [{ name: "Counter top", z: 0.87, h: 0.03 }, ...drawers(3, 0.12, 0.84)] },
  { id: "wall-cupboard", name: "Wall cupboard", title: "Wall cupboard with 2 shelves", w: 1.2, d: 0.35, h: 0.7, z: 1.4,
    spots: shelves(2, 0.05, 0.4) },
  { id: "wardrobe", name: "Wardrobe", title: "Wardrobe with 4 sections", w: 1.8, d: 0.6, h: 2.1,
    spots: [{ name: "Top shelf", z: 1.8, h: 0.25 }, { name: "Hanging rail", fx: 0, fw: 0.6, z: 0.5, h: 1.25 },
      { name: "Side shelves", fx: 0.6, fw: 0.4, z: 0.5, h: 1.25 }, { name: "Bottom drawer", z: 0.08, h: 0.38 }] },
  { id: "chest", name: "Chest of drawers", title: "Chest with 4 drawers", w: 0.9, d: 0.45, h: 1.05,
    spots: [{ name: "Top", z: 1.02, h: 0.03 }, ...drawers(4, 0.06, 1)] },
  { id: "bookshelf", name: "Bookshelf", title: "Bookshelf with 5 shelves", w: 0.8, d: 0.3, h: 1.9, spots: shelves(5, 0.1, 1.6) },
  { id: "bed", name: "Bed", title: "Bed with storage under it", w: 1.6, d: 2, h: 0.5, spots: [{ name: "Under the bed", z: 0, h: 0.25 }] },
  { id: "bedside", name: "Bedside table", title: "Bedside table with a drawer", w: 0.45, d: 0.4, h: 0.55,
    spots: [{ name: "Top", z: 0.52, h: 0.03 }, { name: "Drawer", z: 0.3, h: 0.18 }] },
  { id: "tv-unit", name: "TV unit", title: "TV unit with 2 drawers", w: 1.6, d: 0.4, h: 0.5,
    spots: [{ name: "Top", z: 0.47, h: 0.03 }, { name: "Left drawer", fx: 0, fw: 0.5, z: 0.1, h: 0.3 },
      { name: "Right drawer", fx: 0.5, fw: 0.5, z: 0.1, h: 0.3 }] },
  { id: "sofa", name: "Sofa", title: "Sofa", w: 2, d: 0.9, h: 0.8, spots: [{ name: "Cushions", z: 0.42, h: 0.2 }] },
  { id: "entry-table", name: "Entry table", title: "Entry table with a key bowl", w: 0.9, d: 0.35, h: 0.85,
    spots: [{ name: "Key bowl", z: 0.82, h: 0.03 }, { name: "Drawer", z: 0.62, h: 0.15 }] },
  { id: "shoe-rack", name: "Shoe rack", title: "Shoe rack with 2 shelves", w: 0.8, d: 0.35, h: 0.5, spots: shelves(2, 0.08, 0.3) },
  { id: "cabinet", name: "Bathroom cabinet", title: "Bathroom cabinet with 2 shelves", w: 0.6, d: 0.2, h: 0.7, z: 1.3, spots: shelves(2, 0.05, 0.4) },
  { id: "storage-shelves", name: "Storage shelves", title: "Storage shelves with 4 shelves", w: 1.2, d: 0.5, h: 1.9, spots: shelves(4, 0.1, 1.5) },
];

export const ROOMS: RoomTemplate[] = [
  { id: "bedroom", name: "Bedroom", w: 4, d: 3.4, furniture: [
    { of: "bed", x: 1.2, y: 0 }, { of: "bedside", x: 0.7, y: 0 }, { of: "bedside", x: 2.85, y: 0 }, { of: "wardrobe", x: 0.4, y: 2.8 }] },
  { id: "kitchen", name: "Kitchen", w: 3.2, d: 2.8, furniture: [
    { of: "kitchen-counter", x: 0, y: 0 }, { of: "wall-cupboard", x: 2, y: 0 }, { of: "storage-shelves", x: 0, y: 2.3 }] },
  { id: "living-room", name: "Living room", w: 4.6, d: 3.8, furniture: [
    { of: "tv-unit", x: 1.5, y: 0 }, { of: "sofa", x: 1.3, y: 2.9 }, { of: "bookshelf", x: 4.3, y: 1, turned: true }] },
  { id: "study", name: "Study", w: 2.8, d: 2.6, furniture: [{ of: "study-desk", x: 0.7, y: 0 }, { of: "bookshelf", x: 0, y: 1, turned: true }] },
  { id: "hall", name: "Hall", w: 3.2, d: 1.6, furniture: [{ of: "entry-table", x: 0.2, y: 0 }, { of: "shoe-rack", x: 1.4, y: 0 }] },
  { id: "bathroom", name: "Bathroom", w: 2.2, d: 2, furniture: [{ of: "cabinet", x: 0.2, y: 0 }] },
];

export const HOMES: HomeTemplate[] = [
  { id: "one-bedroom", name: "One-bedroom flat", rooms: [
    { of: "bedroom", x: 0, y: 0 }, { of: "living-room", x: 4, y: 0 }, { of: "hall", x: 0, y: 3.8 },
    { of: "kitchen", x: 3.2, y: 3.8 }, { of: "bathroom", x: 6.4, y: 3.8 }] },
  { id: "two-room", name: "Two-room flat with a study", rooms: [
    { of: "bedroom", x: 0, y: 0 }, { of: "living-room", x: 4, y: 0 }, { of: "study", x: 0, y: 3.8 },
    { of: "kitchen", x: 2.8, y: 3.8 }, { of: "hall", x: 6, y: 3.8 }, { of: "bathroom", x: 6, y: 5.4 }] },
];

const furniture = (id: string) => FURNITURE.find((f) => f.id === id)!;
const room = (id: string) => ROOMS.find((r) => r.id === id)!;

/** A piece of furniture and its spots, with its top-left corner at `at`; `turned` swaps its width and depth. */
export function furnitureRows(t: FurnitureTemplate, at: { x: number; y: number; turned?: boolean }, parent: string, key = t.id): PlaceRow[] {
  const w = at.turned ? t.d : t.w, d = at.turned ? t.w : t.d, z = t.z ?? 0;
  return [
    { key, name: t.name, kind: "zone", parent, geometry: { x: r3(at.x), y: r3(at.y), w, d, h: t.h, z } },
    ...t.spots.map((s, i): PlaceRow => {
      const fx = s.fx ?? 0, fw = s.fw ?? 1;
      const across = { x: r3(at.x + fx * w), y: r3(at.y), w: r3(fw * w), d };
      const down = { x: r3(at.x), y: r3(at.y + fx * d), w, d: r3(fw * d) };
      return { key: `${key}/${i}`, name: s.name, kind: "spot", parent: key,
        geometry: { ...(at.turned ? down : across), h: s.h, z: r3(z + s.z) } };
    }),
  ];
}

export function roomRows(t: RoomTemplate, at: { x: number; y: number }, key = t.id): PlaceRow[] {
  return [
    { key, name: t.name, kind: "room", geometry: { x: r3(at.x), y: r3(at.y), w: t.w, d: t.d, h: 2.5, z: 0 } },
    ...t.furniture.flatMap((f, i) => furnitureRows(furniture(f.of), { x: at.x + f.x, y: at.y + f.y, turned: f.turned }, key, `${key}.${i}`)),
  ];
}

export function homeRows(t: HomeTemplate, at: { x: number; y: number }): PlaceRow[] {
  return t.rooms.flatMap((r, i) => roomRows(room(r.of), { x: at.x + r.x, y: at.y + r.y }, `${i}-${r.of}`));
}

/** Something you drew: the box, and the spots you typed on it. */
export function drawnRows(kind: "room" | "zone", name: string, box: Rect, parent: string | null, spots: string[]): PlaceRow[] {
  const h = kind === "room" ? 2.5 : 0.8;
  return [
    { key: "drawn", name, kind, ...(parent ? { parent } : {}), geometry: { ...box, h, z: 0 } },
    ...spots.map((s, i): PlaceRow => ({ key: `spot-${i}`, name: s, kind: "spot", parent: "drawn" })),
  ];
}

export const spotCount = (rows: PlaceRow[]) => rows.filter((r) => r.kind === "spot").length;
