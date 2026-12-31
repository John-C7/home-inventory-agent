import { guess } from "./start";
import type { Before, Box, Change, Changes, Copy, Editable, Item, Op, Place } from "./types";

/** The copy after an answer from GET /api/changes. Applying the same answer twice does no harm. */
export function applyChanges(copy: Copy | null, c: Changes, now: Date): Copy {
  const old = c.full || !copy ? null : copy;
  const items = { ...old?.items };
  for (const item of c.items) items[item.id] = item;
  for (const id of c.gone) delete items[id];
  return {
    head: c.head, shape: c.shape ?? 0, syncedAt: now.toISOString(), items,
    places: c.places ?? old?.places ?? [], categories: c.categories ?? old?.categories ?? [],
    lists: c.lists ?? old?.lists ?? [], routines: c.routines ?? old?.routines ?? [],
  };
}

export const NEW = "new:";
/** A picture that's still only on this phone, in place of a photo's id. */
export const HERE = "here:";
const NOTICEABLE_MS = 60_000;

/** A time by this phone's clock, as the computer's clock has it. */
export const corrected = (at: string, behind: number) =>
  Math.abs(behind) > NOTICEABLE_MS ? new Date(Date.parse(at) + behind).toISOString() : at;

/** A thing or place added on this phone is called "new:<op id>" until the computer has given it an id. */
export const names = (ids: Box["ids"]) => (id: string) => (id.startsWith(NEW) ? ids[id.slice(NEW.length)] ?? id : id);

const undoneBy = (ops: Op[]) => new Set(ops.flatMap((o) => (o.change.kind === "undo" && o.state !== "refused" ? [o.change.of] : [])));

/** The places, with the ones you made here that the copy doesn't have yet. In the computer's words (`World.phrase`). */
export function placesWithMine(copy: Copy, { ops, ids }: Box): Place[] {
  const real = names(ids), undone = undoneBy(ops), by = new Map(copy.places.map((p) => [p.id, p])), more: Place[] = [];
  for (const { id: op, change: c, state } of ops) {
    if (c.kind !== "place" || state === "refused" || undone.has(op)) continue;
    const id = real(NEW + op), parent = by.get(real(c.parent));
    if (!parent || by.has(id)) continue;
    const room = parent.kind === "zone" ? by.get(parent.parent ?? "")?.name : undefined;
    const phrase = c.is === "zone" ? `${c.name}, ${parent.name}` : c.is === "virtual" ? `${c.name} (away)`
      : c.is === "spot" ? `${c.name} of the ${/^.[^A-Z]*$/.test(parent.name) ? parent.name[0]!.toLowerCase() + parent.name.slice(1) : parent.name}${room ? `, ${room}` : ""}` : c.name;
    const place = { id, name: c.name, kind: c.is, parent: parent.id, phrase, path: [...parent.path, c.name] };
    by.set(id, place);
    more.push(place);
  }
  return more.length ? [...copy.places, ...more] : copy.places;
}

/** What you see: the copy, with your own changes that it doesn't have yet on top. */
export function withMine(copy: Copy, { ops, ids, behind }: Box): Record<string, Item> {
  const items = { ...copy.items }, real = names(ids), undone = undoneBy(ops);
  for (const op of ops) {
    if (op.state === "refused" || undone.has(op.id)) continue;
    const c = op.change, at = op.request ? op.at : corrected(op.at, behind);
    if (c.kind === "add") {
      const id = real(NEW + op.id);
      if (!items[id]) {
        const seen = c.place ? { location: real(c.place), at, source: "manual", photo: null } : null;
        items[id] = { ...blank(id, c.name, seen), category: c.category ?? guess(c.name), color: c.color ?? null, collection: c.collection ?? null,
          brand: c.brand ?? null, model: c.model ?? null, product: c.product ?? null };
      }
    } else if (c.kind === "seen") {
      const item = items[real(c.item)];
      if (item && !(item.last_seen && Date.parse(item.last_seen.at) > Date.parse(at))) {
        items[item.id] = { ...item, last_seen: { location: real(c.place), at, source: "manual", photo: null } };
      }
    } else if (c.kind === "edit") {
      const item = items[real(c.item)];
      if (item) items[item.id] = { ...item, ...c.fields };
    } else if (c.kind === "photo") {
      const item = items[real(c.item)];
      if (item) items[item.id] = { ...item, photo: HERE + c.file, picture: null };
    } else if (c.kind === "undo") {
      takeBack(items, c.of, c.what, c.before, real);
    }
  }
  return items;
}

/** Whether the other side keeps product details (spec 067): a computer that isn't updated yet would refuse them. */
export const keepsProducts = (copy: Copy | null) => !!copy?.here || (copy?.shape ?? 0) >= 3;

/** What a thing's fields were, for the ones that `change` touches. */
export function beforeOf(item: Item, change: Change): Before | undefined {
  if (change.kind === "seen") return { last_seen: item.last_seen };
  if (change.kind === "photo") return { photo: item.photo, picture: item.picture ?? null };
  if (change.kind !== "edit") return undefined;
  return Object.fromEntries(Object.keys(change.fields).map((k) => [k, item[k as keyof Editable] ?? null]));
}

/** The copy may have the change already: show the thing as it was before, unless it changed again since. */
function takeBack(items: Record<string, Item>, of: string, what: Change | undefined, before: Before | undefined, real: (id: string) => string) {
  if (what?.kind === "add") delete items[real(NEW + of)];
  if (!before || what?.kind !== "seen") return;                   // an edit is taken back with another edit
  const item = items[real(what.item)];
  if (item?.last_seen?.location === real(what.place)) items[item.id] = { ...item, ...before };
}

function blank(id: string, name: string, last_seen: Item["last_seen"]): Item {
  return {
    id, name, brand: null, model: null, category: "", color: null, notes: null, importance: "normal", photo: null, home: null, owner: null,
    container: null, tags: [], aliases: [], pinned: false, archived: false, is_container: false, last_seen,
  };
}
