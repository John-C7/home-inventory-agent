/** Words for a place (spec 031): how long it takes to check, the heading over what's on it, and the
 * "Move to…" list that starts with the place you're looking at. Pure. */
import { placeComboOptions } from "../format";
import type { Place } from "../types";
import type { ComboOption } from "./combobox";

function duration(s: number): string {
  if (s < 90) return `${Math.round(s)} s`;
  if (s < 3600) return `${Math.round(s / 60)} min`;
  const h = s / 3600;
  return `${Number.isInteger(h) ? h : h.toFixed(1)} h`;
}

/** "Quick to check (~20 s)", "A few minutes to check (~2 min)", "Slow to check (~1 h)". */
export function searchCostWords(seconds: number): string {
  const s = Math.max(1, Math.round(seconds));
  if (s <= 45) return `Quick to check (~${duration(s)})`;
  if (s <= 300) return `A few minutes to check (~${duration(s)})`;
  return `Slow to check (~${duration(s)})`;
}

/** The heading over the things on the place itself: "In it" for a bag, "On it" for a desk, and for a room
 * the things that aren't on any of its furniture. */
export function itselfHeading(preposition: "in" | "on", kind: string): string {
  if (kind === "room") return "Somewhere in the room";
  return preposition === "in" ? "In it" : "On it";
}

function subtree(p: Place | undefined): string[] {
  return p ? [p.id, ...p.children.flatMap(subtree)] : [];
}

function find(tree: Place[], id: string): Place | undefined {
  for (const p of tree) {
    if (p.id === id) return p;
    const hit = find(p.children, id);
    if (hit) return hit;
  }
  return undefined;
}

/** "Move to…" for a thing on this place: its own spots first ("Here"), then the rest of its room, then every
 * other place by room, then Away, without where the thing is now. */
export function moveOptions(tree: Place[], placeId: string, roomId: string | null, roomName: string | null,
  current: string | null | undefined): ComboOption[] {
  const all = placeComboOptions(tree);
  const here = new Set(subtree(find(tree, placeId)));
  const room = new Set(roomId && roomId !== placeId ? subtree(find(tree, roomId)) : []);
  const keep = (o: ComboOption) => o.id !== current;
  const first = all.filter((o) => here.has(o.id) && keep(o)).map((o) => ({ ...o, group: "Here" }));
  const second = all.filter((o) => room.has(o.id) && !here.has(o.id) && keep(o))
    .map((o) => ({ ...o, group: `Elsewhere in ${roomName ?? "the room"}` }));
  const rest = all.filter((o) => !here.has(o.id) && !room.has(o.id) && keep(o));
  return [...first, ...second, ...rest];
}
