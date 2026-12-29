import type { Client } from "./client";
import { corrected, NEW, names } from "./copy";
import type { Before, Box, Change, Clash, Op } from "./types";

/** Changes wait here until the computer has them. Pure functions: `Phone` writes the result down before it does anything else. */

export function add(ops: Op[], id: string, change: Change, at: Date, before?: Before): Op[] {
  const more = (kept: Op[], c: Change): Op[] => [...kept, { id, change: c, at: at.toISOString(), state: "waiting", before }];
  if (change.kind !== "undo") return more(ops, change);
  const target = ops.find((o) => o.id === change.of), { what, before: old } = change;
  // Never tried: it's as if it never happened. Otherwise the computer may have it, and has to take it back.
  if (target && (target.state === "waiting" ? !target.request : target.state === "refused" && !target.unsure)) return drop(ops, target.id);
  const kept = target?.unsure ? retry(ops, target.id) : ops;       // ask what became of it, then take that back
  if (what?.kind !== "edit") return more(kept, change);
  // An edit is taken back by editing it back: the computer's own undo is for sightings and new things (ADR-0013).
  const fields = Object.fromEntries(Object.keys(what.fields).map((k) => [k, old?.[k as "name" | "notes"] ?? ""]));
  return more(kept, { kind: "edit", item: what.item, fields, was: what.fields });
}

/** `o` is about the thing that `id` added. */
const needs = (o: Op, id: string) => "item" in o.change && o.change.item === NEW + id;

export function drop(ops: Op[], id: string): Op[] {
  return ops.filter((o) => o.id !== id && !needs(o, id));
}

/** Once more, and everything that was refused only because of it. The request stays the same, so it's still saved once. */
export function retry(ops: Op[], id: string): Op[] {
  return ops.map((o) => (o.state === "refused" && (o.id === id || (needs(o, id) && !o.request))
    ? { ...o, state: "waiting", crashes: 0, unsure: undefined, why: undefined } : o));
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
    case "seen": return post("/api/sightings", { item: real(c.item), location: c.place, seen_at: at });
    case "not-here": return post("/api/checks", { item: real(c.item), location: c.place, checked_at: at });
    case "add": return post("/api/items", { name: c.name, ...(c.place && { location: c.place, seen_at: at }) });
    case "edit": return { ...op, at, request: { method: "PATCH", path: `/api/items/${encodeURIComponent(real(c.item))}`, body: JSON.stringify({ ...c.fields, was: c.was }) } };
    case "undo": return post(`/api/commits/${toUndo(ops, c)}/undo`, {});
  }
}

const toUndo = (ops: Op[], c: { of: string; commit?: string }) => c.commit ?? ops.find((o) => o.id === c.of)?.commit;

/** A change that can't be sent any more, because what it's about never came to be. */
export function hopeless({ ops, ids }: Box, op: Op): string | null {
  const c = op.change;
  if (op.request) return null;                                // it was sent before, so it can be again
  if ("item" in c && c.item.startsWith(NEW) && names(ids)(c.item) === c.item) {
    return ops.some((o) => NEW + o.id === c.item && o.unsure) ? "First see whether the thing it's about was added." : "The thing it's about wasn't added.";
  }
  if (c.kind === "undo" && !toUndo(ops, c)) return "There was nothing to undo.";
  return null;
}

const CRASHES = 5;

export type Outcome = "sent" | "refused" | "later" | "not paired";

/** Send one change. The caller has already kept `op.request`. */
export async function send(client: Client, op: Op): Promise<{ op: Op; outcome: Outcome; why?: string; item?: string }> {
  const { method, path, body } = op.request!;
  const r = await client.call(method, path, body, op.id);
  if (r.type === "nothing") {
    const crashes = (op.crashes ?? 0) + Number(!!r.crashed);
    // One change that always goes wrong mustn't hold up all the others for good.
    if (crashes >= CRASHES) return { op: { ...op, crashes, state: "refused", unsure: true, why: r.why }, outcome: "refused" };
    return { op: { ...op, crashes }, outcome: "later", why: r.why };
  }
  if (r.type === "ok") {
    const item = op.change.kind !== "add" ? undefined : r.body.already_saved ? r.body.items?.[0] : r.body.id;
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
