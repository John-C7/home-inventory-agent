import type { Client } from "./client";
import { corrected, NEW, names } from "./copy";
import type { Before, Box, Change, Clash, Editable, Op } from "./types";

/** Changes wait here until the computer has them. Pure functions: `Phone` writes the result down before it does anything else. */

export function add(ops: Op[], id: string, change: Change, at: Date, before?: Before): Op[] {
  const more = (kept: Op[], c: Change): Op[] => [...kept, { id, change: c, at: at.toISOString(), state: "waiting", before }];
  if (change.kind !== "undo") return more(ops, change);
  const target = ops.find((o) => o.id === change.of), { what, before: old } = change;
  // Never tried: it's as if it never happened. Otherwise the computer may have it, and has to take it back.
  if (target && (!target.request ? target.state !== "saved" : target.state === "refused" && !target.unsure)) return drop(ops, target.id);
  const kept = target?.unsure ? retry(ops, target.id) : ops;       // ask what became of it, then take that back
  if (what?.kind === "photo") return more(kept, { kind: "edit", item: what.item, fields: { photo: old?.photo ?? null, picture: old?.picture ?? null }, was: {} });
  if (what?.kind !== "edit") return more(kept, change);
  // An edit is taken back by editing it back: the computer's own undo is for sightings and new things (ADR-0013).
  const fields = Object.fromEntries(Object.keys(what.fields).map((k) => [k, old?.[k as keyof Editable] ?? (k === "archived" ? false : k === "product" ? null : "")]));
  return more(kept, { kind: "edit", item: what.item, fields, was: what.fields });
}

/** It holds product details (spec 067), which a computer that isn't updated yet refuses. */
export const aboutProduct = (o: Op) => (o.change.kind === "add" && !!o.change.product) || (o.change.kind === "edit" && "product" in o.change.fields);

/** What a change can't do without: the thing it's about, and the place. */
const refs = (c: Change): string[] => [..."item" in c ? [c.item] : [], ..."place" in c && c.place ? [c.place] : [], ..."parent" in c ? [c.parent] : []];
/** `o` is about the thing or the place that `id` added. */
const needs = (o: Op, id: string) => refs(o.change).includes(NEW + id);

/** Without that change, and without what only made sense with it. A thing you added in a place that's gone stays, without the place. */
export function drop(ops: Op[], id: string): Op[] {
  const gone = [id], kept: Op[] = [];
  for (const o of ops) {
    if (o.id === id) continue;
    if (!gone.some((g) => needs(o, g))) kept.push(o);
    else if (o.change.kind === "add") kept.push({ ...o, change: { ...o.change, place: null } });
    else gone.push(o.id);
  }
  return revive(kept, ops.filter((o) => o.change.kind === "add" && refs(o.change).some((r) => gone.some((g) => r === NEW + g))).map((o) => o.id));
}

/** Those, and all that was refused only because one of them was, however far down, wait again. */
function revive(ops: Op[], ids: string[]): Op[] {
  const back = new Set(ids);
  return ops.map((o) => {
    if (o.state !== "refused" || !(back.has(o.id) || (!o.request && refs(o.change).some((r) => r.startsWith(NEW) && back.has(r.slice(NEW.length)))))) return o;
    back.add(o.id);
    return { ...o, state: "waiting" as const, crashes: 0, unsure: undefined, why: undefined };
  });
}

/** Until a computer has it, everything you did is kept here. A thing's last twenty moves are enough of that. */
const MOVES = 20;
export function tidy(ops: Op[]): Op[] {
  const last = ops[ops.length - 1]?.change;
  if (last?.kind !== "seen") return ops;
  const moves = ops.filter((o) => o.change.kind === "seen" && o.change.item === last.item && !o.request && o.state === "waiting");
  const old = new Set(moves.slice(0, -MOVES));
  return old.size ? ops.filter((o) => !old.has(o)) : ops;
}

/** Once more, and everything that was refused only because of it. The request stays the same, so it's still saved once. */
export function retry(ops: Op[], id: string): Op[] {
  return revive(ops, [id]);
}

/** The next change to send. Always the oldest: later ones may build on it. */
export const next = (ops: Op[]) => ops.find((o) => o.state === "waiting");

/** Fix the request before its first try. With a clock that's wrong, a time could be refused as "in the future", so it's put right by
 *  the computer's clock and is never later than `now` there. */
export function prepare({ ops, ids, behind }: Box, op: Op, now: number): Op {
  if (op.request) return op;
  const right = corrected(op.at, behind), at = Date.parse(right) > now ? new Date(now).toISOString() : right;
  const real = names(ids), c = op.change;
  const post = (path: string, body: object) => ({ ...op, at, request: { method: "POST" as const, path, body: JSON.stringify(body) } });
  switch (c.kind) {
    case "seen": return post("/api/sightings", { item: real(c.item), location: real(c.place), seen_at: at });
    case "not-here": return post("/api/checks", { item: real(c.item), location: real(c.place), checked_at: at });
    case "add": return post("/api/items", { name: c.name, ...(c.category && { category: c.category }), ...(c.collection && { collection: c.collection }),
      ...(c.color && { color: c.color }), ...(c.brand && { brand: c.brand }), ...(c.model && { model: c.model }), ...(c.product && { product: c.product }), ...(c.place && { location: real(c.place), seen_at: at }) });
    case "place": return post("/api/setup/places", { places: [{ key: "mine", name: c.name, kind: c.is, parent: real(c.parent) }] });
    case "photo": return { ...op, at, request: { method: "PATCH", path: `/api/items/${encodeURIComponent(real(c.item))}`, body: JSON.stringify(op.uploaded) } };
    case "edit": return { ...op, at, request: { method: "PATCH", path: `/api/items/${encodeURIComponent(real(c.item))}`, body: JSON.stringify({ ...c.fields, was: c.was }) } };
    case "undo": return post(`/api/commits/${toUndo(ops, c)}/undo`, {});
  }
}

const toUndo = (ops: Op[], c: { of: string; commit?: string }) => c.commit ?? ops.find((o) => o.id === c.of)?.commit;

/** A change that can't be sent any more, because what it's about never came to be. */
export function hopeless({ ops, ids }: Box, op: Op): string | null {
  const c = op.change;
  if (op.request) return null;                                // it was sent before, so it can be again
  const missing = refs(c).find((id) => names(ids)(id).startsWith(NEW));
  if (missing) {
    const what = "item" in c && c.item === missing ? "thing it's about" : "place";
    return ops.some((o) => NEW + o.id === missing && o.unsure) ? `First see whether the ${what} was added.` : `The ${what} wasn't added.`;
  }
  if (c.kind === "undo" && !toUndo(ops, c)) return "There was nothing to undo.";
  return null;
}

export const CRASHES = 5;

export type Outcome = "sent" | "refused" | "later" | "not paired";

/** Send one change. The caller has already kept `op.request`. */
export async function send(client: Client, op: Op): Promise<{ op: Op; outcome: Outcome; why?: string; item?: string }> {
  const { method, path, body } = op.request!;
  // A place that's there already is reused, so this one needs no id to be saved once, and its answer always says what it's called.
  const r = await client.call(method, path, body, op.change.kind === "place" ? undefined : op.id);
  if (r.type === "nothing") {
    const crashes = (op.crashes ?? 0) + Number(!!r.crashed);
    // One change that always goes wrong mustn't hold up all the others for good.
    if (crashes >= CRASHES) return { op: { ...op, crashes, state: "refused", unsure: true, why: r.why }, outcome: "refused" };
    return { op: { ...op, crashes }, outcome: "later", why: r.why };
  }
  if (r.type === "ok") {
    const item = op.change.kind === "place" ? r.body.ids?.mine : op.change.kind !== "add" ? undefined : r.body.already_saved ? r.body.items?.[0] : r.body.id;
    return { op: { ...op, state: "saved", commit: r.body.commit ?? undefined }, outcome: "sent", item };
  }
  if (r.status === 401) return { op, outcome: "not paired", why: r.body.detail };
  if (r.body.error === "bad_host") return { op, outcome: "later", why: r.body.detail };
  // Undone already, on the computer or by an earlier try: that's what you wanted.
  if (op.change.kind === "undo" && r.body.error === "already_undone") return { op: { ...op, state: "saved" }, outcome: "sent" };
  const clashes = r.body.error === "changed_since" ? (r.body.fields as Record<string, Clash>) : undefined;
  return { op: { ...op, state: "refused", why: r.body.detail, clashes }, outcome: "refused" };
}

/** You chose your own version in a clash: a new change, made on what the computer has now. */
export function insist(ops: Op[], id: string, newId: string, now: Date): Op[] {
  return ops.map((o) => {
    if (o.id !== id || o.change.kind !== "edit" || !o.clashes) return o;
    const was = { ...o.change.was, ...Object.fromEntries(Object.entries(o.clashes).map(([k, c]) => [k, c.now])) };
    return { id: newId, change: { ...o.change, was }, at: now.toISOString(), state: "waiting" };
  });
}
