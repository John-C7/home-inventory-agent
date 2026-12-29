import type { Before, Box, Change, Changes, Copy, Item } from "./types";

/** The copy after an answer from GET /api/changes. Applying the same answer twice does no harm. */
export function applyChanges(copy: Copy | null, c: Changes, now: Date): Copy {
  const old = c.full || !copy ? null : copy;
  const items = { ...old?.items };
  for (const item of c.items) items[item.id] = item;
  for (const id of c.gone) delete items[id];
  return {
    head: c.head, syncedAt: now.toISOString(), items,
    places: c.places ?? old?.places ?? [], categories: c.categories ?? old?.categories ?? [],
    lists: c.lists ?? old?.lists ?? [], routines: c.routines ?? old?.routines ?? [],
  };
}

export const NEW = "new:";
const NOTICEABLE_MS = 60_000;

/** A time by this phone's clock, as the computer's clock has it. */
export const corrected = (at: string, behind: number) =>
  Math.abs(behind) > NOTICEABLE_MS ? new Date(Date.parse(at) + behind).toISOString() : at;

/** A thing added on this phone is called "new:<op id>" until the computer has given it an id. */
export const names = (ids: Box["ids"]) => (id: string) => (id.startsWith(NEW) ? ids[id.slice(NEW.length)] ?? id : id);

/** What you see: the copy, with your own changes that it doesn't have yet on top. */
export function withMine(copy: Copy, { ops, ids, behind }: Box): Record<string, Item> {
  const items = { ...copy.items }, real = names(ids);
  const undone = new Set(ops.flatMap((o) => (o.change.kind === "undo" && o.state !== "refused" ? [o.change.of] : [])));
  for (const op of ops) {
    if (op.state === "refused" || undone.has(op.id)) continue;
    const c = op.change, at = op.request ? op.at : corrected(op.at, behind);
    if (c.kind === "add") {
      const id = real(NEW + op.id);
      if (!items[id]) items[id] = blank(id, c.name, c.place ? { location: c.place, at, source: "manual", photo: null } : null);
    } else if (c.kind === "seen") {
      const item = items[real(c.item)];
      if (item && !(item.last_seen && Date.parse(item.last_seen.at) > Date.parse(at))) {
        items[item.id] = { ...item, last_seen: { location: c.place, at, source: "manual", photo: null } };
      }
    } else if (c.kind === "edit") {
      const item = items[real(c.item)];
      if (item) items[item.id] = { ...item, ...c.fields };
    } else if (c.kind === "undo") {
      takeBack(items, c.of, c.what, c.before, real);
    }
  }
  return items;
}

/** The copy may have the change already: show the thing as it was before, unless it changed again since. */
function takeBack(items: Record<string, Item>, of: string, what: Change | undefined, before: Before | undefined, real: (id: string) => string) {
  if (what?.kind === "add") delete items[real(NEW + of)];
  if (!before || (what?.kind !== "seen" && what?.kind !== "edit")) return;
  const item = items[real(what.item)];
  const still = item && (what.kind === "seen" ? item.last_seen?.location === what.place
    : Object.entries(what.fields).every(([k, v]) => (item[k as "name" | "notes"] ?? "") === (v ?? "")));
  if (still) items[item.id] = { ...item, ...before };
}

function blank(id: string, name: string, last_seen: Item["last_seen"]): Item {
  return {
    id, name, brand: null, model: null, category: "", color: null, notes: null, importance: "normal", photo: null, home: null, owner: null,
    container: null, tags: [], aliases: [], pinned: false, archived: false, is_container: false, last_seen,
  };
}
