import type { Changes, Copy, Item, Op } from "./types";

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

/** What you see: the copy, with your own changes that it doesn't have yet on top. */
export function withMine(copy: Copy, ops: Op[]): Record<string, Item> {
  const items = { ...copy.items };
  const real = names(ops);
  const taken = undone(ops);
  for (const op of ops) {
    if (op.state === "refused" || taken.has(op.id)) continue;
    const c = op.change;
    if (c.kind === "add") {
      const id = op.item ?? NEW + op.id;
      if (!items[id]) items[id] = blank(id, c.name, c.place ? { location: c.place, at: op.at, source: "manual", photo: null } : null);
    } else if (c.kind === "seen") {
      const item = items[real(c.item)];
      if (item && !(item.last_seen && Date.parse(item.last_seen.at) > Date.parse(op.at))) {
        items[item.id] = { ...item, last_seen: { location: c.place, at: op.at, source: "manual", photo: null } };
      }
    } else if (c.kind === "edit") {
      const item = items[real(c.item)];
      if (item) items[item.id] = { ...item, ...c.fields };
    }
  }
  return items;
}

/** Changes that a later undo takes back. */
function undone(ops: Op[]): Set<string> {
  return new Set(ops.flatMap((o) => (o.change.kind === "undo" && o.state !== "refused" ? [o.change.of] : [])));
}

/** A thing added on this phone is called "new:<op id>" until the computer has given it an id. */
export function names(ops: Op[]): (id: string) => string {
  const known = new Map(ops.filter((o) => o.change.kind === "add" && o.item).map((o) => [NEW + o.id, o.item as string]));
  return (id) => known.get(id) ?? id;
}

function blank(id: string, name: string, last_seen: Item["last_seen"]): Item {
  return {
    id, name, brand: null, model: null, category: "", color: null, notes: null, importance: "normal", photo: null, home: null, owner: null,
    container: null, tags: [], aliases: [], pinned: false, archived: false, is_container: false, last_seen,
  };
}
