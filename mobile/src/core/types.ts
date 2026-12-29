/** What the computer says, as published in docs/api/phone-v1.json. Only the fields this app uses. */

export interface LastSeen { location: string; at: string; source: string; photo: string | null }

export interface Item {
  id: string; name: string; brand: string | null; model: string | null; category: string; color: string | null; notes: string | null;
  importance: "normal" | "critical"; photo: string | null; home: string | null; owner: string | null; container: string | null;
  tags: string[]; aliases: string[]; pinned: boolean; archived: boolean; is_container: boolean; last_seen: LastSeen | null;
}
export interface Place { id: string; name: string; kind: string; parent: string | null; phrase: string; path: string[] }
export interface Category { id: string; name: string; parent: string | null; icon: string | null }
export interface List { id: string; name: string; items: string[]; target: string | null; notes: string }
export interface Routine { id: string; name: string; kind: string; place: string | null; items: { item: string; to: string | null }[]; notes: string }

/** GET /api/changes. A list that is null hasn't changed. */
export interface Changes {
  since: string | null; head: string; full: boolean; items: Item[]; gone: string[];
  places: Place[] | null; categories: Category[] | null; lists: List[] | null; routines: Routine[] | null;
}

/** The phone's own copy of the home, as it was at the commit `head`. */
export interface Copy {
  head: string; syncedAt: string; items: Record<string, Item>;
  places: Place[]; categories: Category[]; lists: List[]; routines: Routine[];
}

/** A change made on this phone, as it's kept until the computer has it. */
export type Change =
  | { kind: "seen"; item: string; place: string }
  | { kind: "not-here"; item: string; place: string }
  | { kind: "add"; name: string; place: string | null }
  | { kind: "edit"; item: string; fields: Partial<Pick<Item, "name" | "notes">>; was: Partial<Pick<Item, "name" | "notes">> }
  | { kind: "undo"; of: string; commit?: string };

export interface Clash { now: unknown; yours: unknown }

export interface Op {
  /** Sent as X-Lastseen-Op, so the same change is saved once however often it's sent. */
  id: string;
  change: Change;
  /** When you did it, by this phone's clock. */
  at: string;
  /** The exact request. Set just before the first try and never changed after it: a retry has to be the same, byte for byte. */
  request?: { method: "POST" | "PATCH"; path: string; body: string };
  /** waiting: not saved yet. saved: the computer has it, and the copy doesn't show it yet. refused: it needs you. */
  state: "waiting" | "saved" | "refused";
  commit?: string;
  /** The id a new thing got. */
  item?: string;
  why?: string;
  /** Times the computer answered "something went wrong" to it. */
  crashes?: number;
  clashes?: Record<string, Clash>;
}
