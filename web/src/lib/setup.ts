/** Get started (spec 047): the ready-made rooms, furniture, places you go, things and routines the journey offers,
 * and the pure steps that turn what you picked into API requests. No DOM, so it is tested with vitest. */

export interface FurnitureTemplate { name: string; spots: string[] }
export interface RoomTemplate { name: string; furniture: FurnitureTemplate[] }
export interface AwayTemplate { name: string; phrase: string; cost?: number }
export interface ThingTemplate { name: string; room?: string; furniture?: string; spot?: string; away?: string }
export interface ThingGroup { group: string; things: ThingTemplate[] }

export const ROOMS: RoomTemplate[] = [
  { name: "Bedroom", furniture: [
    { name: "Wardrobe", spots: ["Top shelf", "Hanging rail", "Drawer"] },
    { name: "Bedside table", spots: ["Top", "Drawer"] },
    { name: "Dresser", spots: ["Top", "Drawer 1", "Drawer 2"] }] },
  { name: "Living room", furniture: [
    { name: "Sofa", spots: ["Side table", "Cushions"] },
    { name: "TV unit", spots: ["Shelf", "Drawer"] },
    { name: "Bookshelf", spots: ["Top shelf", "Bottom shelf"] }] },
  { name: "Kitchen", furniture: [
    { name: "Counter", spots: ["By the kettle", "Corner"] },
    { name: "Cupboard", spots: ["Top shelf", "Bottom shelf"] },
    { name: "Drawers", spots: ["Top drawer", "Junk drawer"] },
    { name: "Fridge", spots: ["Door", "Top"] }] },
  { name: "Hall", furniture: [
    { name: "Entry table", spots: ["Key bowl", "Drawer"] },
    { name: "Shoe rack", spots: [] },
    { name: "Coat hooks", spots: [] }] },
  { name: "Bathroom", furniture: [
    { name: "Cabinet", spots: ["Top shelf", "Middle shelf"] },
    { name: "Sink", spots: ["Counter"] }] },
  { name: "Study", furniture: [
    { name: "Desk", spots: ["Desk top", "Drawer 1", "Drawer 2"] },
    { name: "Shelf", spots: ["Top", "Bottom"] }] },
  { name: "Garage", furniture: [
    { name: "Workbench", spots: ["Top", "Pegboard"] },
    { name: "Storage shelves", spots: ["Top shelf", "Bottom shelf"] }] },
  { name: "Utility room", furniture: [
    { name: "Washing machine", spots: ["Top"] },
    { name: "Storage cupboard", spots: ["Top shelf", "Floor"] }] },
];

export const AWAY: AwayTemplate[] = [
  { name: "Bag", phrase: "In your bag", cost: 30 },
  { name: "Car", phrase: "In the car", cost: 120 },
  { name: "Office", phrase: "At the office", cost: 3600 },
  { name: "Gym", phrase: "At the gym", cost: 3600 },
  { name: "School", phrase: "At school", cost: 3600 },
  { name: "Parents' place", phrase: "At my parents'", cost: 3600 },
  { name: "Locker", phrase: "In my locker", cost: 300 },
];

/** Where each common thing usually starts: a room + furniture (+ spot) from ROOMS, or a place you go. */
export const THINGS: ThingGroup[] = [
  { group: "Every day", things: [
    { name: "House keys", room: "Hall", furniture: "Entry table", spot: "Key bowl" },
    { name: "Wallet", room: "Hall", furniture: "Entry table" },
    { name: "Phone charger", room: "Bedroom", furniture: "Bedside table" },
    { name: "Headphones", room: "Living room", furniture: "Sofa", spot: "Side table" },
    { name: "Glasses", room: "Bedroom", furniture: "Bedside table", spot: "Top" },
    { name: "Water bottle", room: "Kitchen", furniture: "Counter", spot: "By the kettle" },
    { name: "Watch", room: "Bedroom", furniture: "Bedside table", spot: "Top" },
    { name: "Laptop", room: "Study", furniture: "Desk", spot: "Desk top" },
    { name: "Laptop charger", room: "Study", furniture: "Desk" },
    { name: "ID card", away: "Bag" }] },
  { group: "Documents", things: [
    { name: "Passport", room: "Bedroom", furniture: "Wardrobe", spot: "Top shelf" },
    { name: "Driving licence", away: "Bag" },
    { name: "Birth certificate", room: "Bedroom", furniture: "Wardrobe", spot: "Top shelf" },
    { name: "Insurance papers", room: "Study", furniture: "Desk", spot: "Drawer 2" },
    { name: "Warranty cards", room: "Kitchen", furniture: "Drawers", spot: "Junk drawer" }] },
  { group: "Tech", things: [
    { name: "Power bank", away: "Bag" },
    { name: "USB-C cable", room: "Study", furniture: "Desk", spot: "Drawer 1" },
    { name: "HDMI cable", room: "Living room", furniture: "TV unit", spot: "Drawer" },
    { name: "Spare batteries", room: "Kitchen", furniture: "Drawers", spot: "Junk drawer" },
    { name: "TV remote", room: "Living room", furniture: "Sofa", spot: "Cushions" }] },
  { group: "Home and tools", things: [
    { name: "Screwdriver set", room: "Garage", furniture: "Workbench" },
    { name: "Tape measure", room: "Garage", furniture: "Workbench", spot: "Pegboard" },
    { name: "Torch", room: "Kitchen", furniture: "Drawers", spot: "Junk drawer" },
    { name: "First aid kit", room: "Bathroom", furniture: "Cabinet", spot: "Top shelf" },
    { name: "Umbrella", room: "Hall", furniture: "Coat hooks" },
    { name: "Spare keys", room: "Kitchen", furniture: "Drawers", spot: "Top drawer" },
    { name: "Scissors", room: "Kitchen", furniture: "Drawers", spot: "Top drawer" }] },
  { group: "Sport and travel", things: [
    { name: "Gym bag", room: "Hall", furniture: "Coat hooks" },
    { name: "Running shoes", room: "Hall", furniture: "Shoe rack" },
    { name: "Yoga mat", room: "Living room", furniture: "Sofa" },
    { name: "Suitcase", room: "Bedroom", furniture: "Wardrobe" },
    { name: "Travel adapter", room: "Bedroom", furniture: "Dresser", spot: "Drawer 1" },
    { name: "Sunglasses", away: "Car" }] },
];

/** Routines offered for the places you go: what you'd usually take there. Only things you picked are used. */
export const ROUTINES: { away: string; name: string; kind: "trip" | "sport" | "errand"; things: string[] }[] = [
  { away: "Office", name: "Office", kind: "trip", things: ["Laptop", "Laptop charger", "Wallet", "House keys", "ID card", "Headphones"] },
  { away: "Gym", name: "Gym", kind: "sport", things: ["Water bottle", "Headphones", "Running shoes", "Gym bag"] },
  { away: "School", name: "School", kind: "trip", things: ["Laptop", "Water bottle", "ID card", "Wallet"] },
  { away: "Parents' place", name: "Visit parents", kind: "trip", things: ["Phone charger", "House keys", "Wallet"] },
];

// ── choices → requests ──────────────────────────────────────────────────────────
export interface Choice {
  /** room name → the furniture names chosen in it (each brings its template spots) */
  rooms: Record<string, string[]>;
  /** names of places you go */
  away: string[];
}

export interface SetupPlace { key: string; name: string; kind: "room" | "zone" | "spot" | "virtual"; parent?: string; phrase?: string; search_cost_s?: number }

export const roomKey = (room: string) => `r:${room.toLowerCase()}`;
export const furnitureKey = (room: string, f: string) => `z:${room.toLowerCase()}/${f.toLowerCase()}`;
export const spotKey = (room: string, f: string, s: string) => `s:${room.toLowerCase()}/${f.toLowerCase()}/${s.toLowerCase()}`;
export const awayKey = (name: string) => `v:${name.toLowerCase()}`;

export function templateFor(room: string): RoomTemplate | undefined {
  return ROOMS.find((r) => r.name.toLowerCase() === room.toLowerCase());
}

function spotsOf(room: string, furniture: string): string[] {
  return templateFor(room)?.furniture.find((f) => f.name.toLowerCase() === furniture.toLowerCase())?.spots ?? [];
}

/** The rows for `POST /api/setup/places`: rooms, then each room's furniture and its template spots, then places you
 * go. Keys are stable, so the server's `ids` map answers "which id did Kitchen get". Names are trimmed and a name
 * chosen twice (any case) is sent once. */
export function placeRows(choice: Choice): SetupPlace[] {
  const out: SetupPlace[] = [];
  const seen = new Set<string>();
  const add = (row: SetupPlace) => {
    if (!row.name.trim() || seen.has(row.key)) return;
    seen.add(row.key);
    out.push({ ...row, name: row.name.trim() });
  };
  for (const [room, furniture] of Object.entries(choice.rooms)) {
    add({ key: roomKey(room.trim()), name: room, kind: "room" });
    for (const f of furniture) {
      add({ key: furnitureKey(room.trim(), f.trim()), name: f, kind: "zone", parent: roomKey(room.trim()) });
      for (const s of spotsOf(room.trim(), f.trim()))
        add({ key: spotKey(room.trim(), f.trim(), s), name: s, kind: "spot", parent: furnitureKey(room.trim(), f.trim()) });
    }
  }
  for (const name of choice.away) {
    const t = AWAY.find((a) => a.name.toLowerCase() === name.trim().toLowerCase());
    add({ key: awayKey(name.trim()), name, kind: "virtual",
      phrase: t?.phrase ?? `At ${name.trim()}`, ...(t?.cost ? { search_cost_s: t.cost } : {}) });
  }
  return out;
}

/** Where a picked thing probably starts, as a place id: its template's spot, else its furniture, else its room, else
 * the place you go it names. Null when none of those were set up (you choose it on the Things step). */
export function suggestPlace(thing: string, ids: Record<string, string>): string | null {
  const t = THINGS.flatMap((g) => g.things).find((x) => x.name.toLowerCase() === thing.toLowerCase());
  if (!t) return null;
  if (t.away) return ids[awayKey(t.away)] ?? null;
  if (t.room && t.furniture && t.spot) {
    const id = ids[spotKey(t.room, t.furniture, t.spot)];
    if (id) return id;
  }
  if (t.room && t.furniture) {
    const id = ids[furnitureKey(t.room, t.furniture)];
    if (id) return id;
  }
  return t.room ? ids[roomKey(t.room)] ?? null : null;
}

/** Bulk-add rows (spec 035's `POST /api/items/bulk/apply`) for the things you picked: each one new, placed where you
 * said it is now, and living there too (its home, spec 034), so Out of place works from day one. */
export function thingRows(things: { name: string; place: string | null }[]) {
  return things.filter((t) => t.name.trim()).map((t, i) => ({
    line: i + 1, action: "new" as const, name: t.name.trim(), location: t.place, home: t.place,
  }));
}

/** The routines on offer: one per place you go that has a template, with the things you picked that it takes. */
export function routineOffers(away: string[], picked: string[]): { name: string; kind: string; away: string; things: string[] }[] {
  const have = new Set(picked.map((p) => p.toLowerCase()));
  return ROUTINES.filter((r) => away.some((a) => a.toLowerCase() === r.away.toLowerCase()))
    .map((r) => ({ name: r.name, kind: r.kind, away: r.away, things: r.things.filter((t) => have.has(t.toLowerCase())) }))
    .filter((r) => r.things.length > 0);
}

/** Splits "drill, tape measure and two cables" into names, like the quick log does (counts stay in the name). */
export function splitNames(text: string): string[] {
  return text.split(/\s*(?:,|;|\n|\band\b)\s*/i).map((s) => s.trim()).filter(Boolean);
}

/** Get started was skipped: Find stops sending you there. */
export const SKIPPED_PREF = "lastseen.start.skipped";
