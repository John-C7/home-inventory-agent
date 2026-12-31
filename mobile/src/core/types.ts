import type { Product } from "./product";

/** What the computer says, as published in docs/api/phone-v1.json. Only the fields this app uses. */

export interface LastSeen { location: string; at: string; source: string; photo: string | null }

export interface Item {
  id: string; name: string; brand: string | null; model: string | null; category: string; color: string | null; notes: string | null;
  importance: "normal" | "critical"; photo: string | null; home: string | null; owner: string | null; container: string | null;
  /** Spec 062: what you said about the desk, and the picture to show. An older computer doesn't send them. */
  collection?: "desk" | "none" | null; picture?: string | null;
  /** Spec 067: which product it is. */
  product?: Product | null;
  tags: string[]; aliases: string[]; pinned: boolean; archived: boolean; is_container: boolean; last_seen: LastSeen | null;
}
export interface Place { id: string; name: string; kind: string; parent: string | null; phrase: string; path: string[] }
export interface Category { id: string; name: string; parent: string | null; icon: string | null }
export interface List { id: string; name: string; items: string[]; target: string | null; notes: string }
export interface Routine { id: string; name: string; kind: string; place: string | null; items: { item: string; to: string | null }[]; notes: string }

/** GET /api/changes. A list that is null hasn't changed. */
export interface Changes {
  /** An older computer doesn't send `shape`. */
  since: string | null; head: string; shape?: number; full: boolean; items: Item[]; gone: string[];
  places: Place[] | null; categories: Category[] | null; lists: List[] | null; routines: Routine[] | null;
}

/** The phone's own copy of the home, as it was at the commit `head`. Empty: the home began on this phone, and no computer has it yet. */
export interface Copy {
  /** It began on this phone (spec 064), and no computer has sent its own yet. */
  here?: boolean;
  head: string; shape?: number; syncedAt: string; items: Record<string, Item>;
  places: Place[]; categories: Category[]; lists: List[]; routines: Routine[];
}

/** A change made on this phone, as it's kept until the computer has it. */
export type Change =
  | { kind: "seen"; item: string; place: string }
  | { kind: "not-here"; item: string; place: string }
  | { kind: "add"; name: string; place: string | null; category?: string; collection?: "desk"; color?: string; brand?: string; model?: string; product?: Product }
  | { kind: "edit"; item: string; fields: Partial<Editable>; was: Partial<Editable> }
  /** A picture taken here: `file` is its name in the app's own folder. It's uploaded first, and becomes the thing's photo then. */
  | { kind: "photo"; item: string; file: string }
  /** A place that began on this phone. */
  | { kind: "place"; name: string; is: "room" | "zone" | "spot" | "virtual"; parent: string }
  | { kind: "undo"; of: string; commit?: string; what?: Change; before?: Before };

/** How a thing looked before you changed it, so that Undo shows it again at once. */
export type Before = Partial<Editable & Pick<Item, "last_seen">>;
export type Editable = Pick<Item, "name" | "notes" | "archived" | "photo" | "picture" | "brand" | "model" | "product">;

export interface Clash { now: unknown; yours: unknown }

export interface Op {
  /** Sent as X-Lastseen-Op, so the same change is saved once however often it's sent. */
  id: string;
  change: Change;
  /** When you did it: by this phone's clock, and by the computer's once there's a request. */
  at: string;
  before?: Before;
  /** The exact request. Set just before the first try and never changed after it: a retry has to be the same, byte for byte. */
  /** What a picture was called on the computer once it was uploaded. */
  uploaded?: { photo: string; picture: string | null };
  request?: { method: "POST" | "PATCH"; path: string; body: string };
  /** waiting: not saved yet. saved: the computer has it, and the copy doesn't show it yet. refused: it needs you. */
  state: "waiting" | "saved" | "refused";
  commit?: string;
  why?: string;
  /** Times the computer answered "something went wrong" to it. */
  crashes?: number;
  /** Refused only because it went wrong too often: the computer may have saved it. */
  unsure?: boolean;
  clashes?: Record<string, Clash>;
}

/** Everything about your own changes. Written as one piece, so its parts always fit together. */
export interface Box {
  ops: Op[];
  /** What things and places added here are called on the computer: op id to thing or place. Kept after the op has gone, for a screen that's still open. */
  ids: Record<string, string>;
  /** How far this phone's clock was behind the computer's when they last spoke, in ms. */
  behind: number;
}
