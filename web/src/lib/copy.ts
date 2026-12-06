/** The words for everyday writes (spec 028): one wording per kind of change, used by every screen, so
 * "Seen it here" on Find and on a place say the same thing. Pure, so the copy is tested. */

export interface PlaceWords { kind?: string | null; name?: string; phrase: string }

const PREPS = ["in ", "at ", "on ", "under ", "inside ", "by ", "behind ", "near ", "somewhere "];
const TO: Record<string, string> = { "in ": "into ", "at ": "to ", "on ": "onto ", "inside ": "into " };

const lowerFirst = (s: string) => s.slice(0, 1).toLowerCase() + s.slice(1);

/** "Key bowl of the entry table, Hall" → "the key bowl of the entry table, Hall"; "Room 1" stays. */
function the(text: string): string {
  const first = text.split(" ")[0] ?? "";
  if (/\d/.test(text.split(",")[0]) || /[A-Z]/.test(first.slice(1))) return text;
  return `the ${lowerFirst(text)}`;
}

/** How a sentence says a place, as the API's diary does: "in your bag", "at the key bowl of the entry
 * table, Hall", "in the kitchen"; with `to`: "into your bag", "to the office". */
export function placeWords(place: PlaceWords | null | undefined, direction: "at" | "to" = "at"): string {
  if (!place) return direction === "to" ? "somewhere" : "somewhere";
  const low = lowerFirst(place.phrase || place.name || "");
  const prep = PREPS.find((p) => low.startsWith(p));
  if (prep === "somewhere ") return low;
  if (prep) return direction === "to" ? (TO[prep] ?? prep) + low.slice(prep.length) : low;
  if (place.kind === "room") return `${direction === "to" ? "to" : "in"} ${the(place.name || place.phrase)}`;
  return `${direction === "to" ? "to" : "at"} ${the(place.phrase)}`;
}

/** "Passport", "Passport and Wallet", "Passport, Wallet, Keys and 2 more". */
export function namesLine(names: string[], limit = 3): string {
  const n = names.filter(Boolean);
  if (n.length === 0) return "nothing";
  if (n.length > limit + 1) return `${n.slice(0, limit).join(", ")} and ${n.length - limit} more`;
  return n.length === 1 ? n[0] : `${n.slice(0, -1).join(", ")} and ${n[n.length - 1]}`;
}

/** A sighting or a move: "House keys → Key bowl of the entry table, Hall". */
export const sightingDone = (name: string, phrase: string) => `${name} → ${phrase}`;

/** "All still here" on a place (spec 031): "13 things still at the wardrobe, Room 1", "Passport still at …". */
export const confirmDone = (names: string[], place: PlaceWords | null | undefined, count = names.length) =>
  `${count === 1 && names[0] ? names[0] : `${count} things`} still ${placeWords(place)}`;

/** Several things moved at once: "Moved Passport and Wallet → In your bag". `count` when not every name is known. */
export const bulkDone = (names: string[], phrase: string, count = names.length) =>
  count > 4 || names.length < count ? `Moved ${count} things → ${phrase}` : `Moved ${namesLine(names)} → ${phrase}`;

/** A "not there" check: "AirPods Pro isn't in your bag. The guess moves elsewhere." */
export const checkDone = (name: string, place: PlaceWords | null | undefined) =>
  `${name} isn't ${placeWords(place)}. The guess moves elsewhere.`;

/** A pack: "Packed Passport, Power bank into your bag". */
export const packDone = (names: string[], place: PlaceWords | null | undefined) =>
  `Packed ${names.length > 6 ? `${names.length} things` : names.join(", ")} ${placeWords(place, "to")}`;

/** A routine run or an event: "Gym: 2 moved, 1 already there". */
export function runDone(title: string, moved: number, already: number): string {
  const parts = [moved > 0 || already === 0 ? `${moved} moved` : null, already > 0 ? `${already} already there` : null];
  return `${title}: ${parts.filter(Boolean).join(", ")}`;
}

/** A use, a wear or a wash. */
export const usedDone = (names: string[]) => `Used today: ${namesLine(names)}`;
export const woreDone = (names: string[], day: "today" | "yesterday" = "today") => `Wore ${day}: ${namesLine(names)}`;
export const washedDone = (names: string[], day?: "today" | "yesterday") => `Washed ${namesLine(names)}${day === "yesterday" ? " yesterday" : ""}`;

/** Archiving never asks first; the message has Undo. */
export const archivedDone = (name: string) => `Archived ${name}`;

/** A new thing (spec 029): "Added Bike lock → Counter, Kitchen" when it's already somewhere, else
 * "Added Bike lock to Tools › Hand tools". */
export const addedDone = (name: string, categoryPath: string[], phrase?: string | null) =>
  phrase ? `Added ${name} → ${phrase}` : `Added ${name} to ${categoryPath.join(" › ") || "Other"}`;
