import type { Change, Item, Place } from "./types";

/** The dashboard's wording for how long ago (web/src/format.ts). */
export function ago(iso: string, now = Date.now()): string {
  const mins = Math.max(0, Math.round((now - Date.parse(iso)) / 60_000));
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 36) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days < 60 ? `${days} d ago` : `${Math.round(days / 30)} mo ago`;
}

export const phrase = (places: Place[], id: string) => places.find((p) => p.id === id)?.phrase ?? "a deleted place";
/** "Hall › Entry table › Key bowl", without the home itself. */
export const path = (p: Place) => p.path.slice(1).join(" › ") || p.phrase;

/** A change as you'd say it: "Wallet: At the office". */
export function said(change: Change, items: Record<string, Item>, places: Place[], real: (id: string) => string = (id) => id): string {
  const name = (id: string) => items[real(id)]?.name ?? "Something you added";
  switch (change.kind) {
    case "seen": return `${name(change.item)}: ${phrase(places, change.place)}`;
    case "not-here": return `${name(change.item)}: you looked, it's not there (${phrase(places, change.place)})`;
    case "add": return `New: ${change.name}`;
    case "place": return `New place: ${change.name}`;
    case "photo": return `${name(change.item)}: a new photo`;
    case "edit": return `${name(change.item)}: ${"archived" in change.fields ? (change.fields.archived ? "removed" : "back") : `${[...new Set(Object.keys(change.fields).map((k) => (["brand", "model", "product"].includes(k) ? "product details" : k)))].join(" and ")} changed`}`;
    case "undo": return change.what ? `Undo “${said(change.what, items, places, real)}”` : "Undo";
  }
}
