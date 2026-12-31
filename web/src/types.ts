import type { QuickRow } from "./lib/quicklog";
import type { Product } from "./lib/product";
// Shapes returned by the lastseen API (see specs 001–006).

export interface LastSeen {
  location: string;
  at: string;
  source: string;
  confidence: number;
  sighting: string;
  photo: string | null;
}

export interface LocationView {
  id: string;
  phrase: string;
  path: string[];
  kind: string | null;
  /** The place was deleted after the thing was last seen there (spec 040). */
  deleted?: boolean;
}

export interface Version {
  commit: string | null;
  short: string | null;
  blob: string | null;
}

export interface Likely {
  location: string;
  phrase: string;
  p: number;
}

export interface Previous {
  location: string;
  phrase: string;
  from: string;
  to: string;
  commit: string | null;
  count: number;
}

/** A place you looked and didn't find it, since you last saw it (spec 030). */
export interface CheckedNotAt {
  location: string;
  phrase: string;
  at: string;
}

/** The newest use or wear, when it's newer than the last sighting (spec 030): "worn yesterday". */
export interface LastTouched {
  at: string;
  kind: "used" | "worn";
  ago: string;
}

/** The open loan of a thing (spec 034): lent to someone (`out`) or borrowed from them (`in`). */
export interface LoanBrief {
  id: string;
  person: string;
  person_name: string;
  direction: "out" | "in";
  at: string;
  /** the day you'd like it back, "2026-10-09" */
  due: string | null;
  days: number;
  /** days past `due` (0 when not yet); null without a due date */
  overdue_days: number | null;
}

export interface Item {
  id: string;
  name: string;
  brand: string;
  model: string;
  category: string;
  category_source: string;
  category_path: string[];
  /** a short id, for what's in the catalog (specs 053, 062) */
  tag?: string | null;
  /** spec 062: what you said (`desk`, `none`), where that puts it, the picture shown, and every version of it */
  collection?: "desk" | "none" | null;
  in_collection?: CollectionId | null;
  picture?: string | null;
  cutout?: string | null;
  versions?: { sha: string; kind: "photo" | "cutout" | "improved" | "drawn"; at: string | null; shown: boolean; full?: string }[];
  tags: string[];
  aliases: string[];
  color: string;
  importance: "normal" | "critical";
  /** pinned to Find's landing page (spec 030): true, or null when not */
  pinned: true | null;
  notes: string;
  photo: string | null;
  purchase: Purchase | null;
  /** which product it is: its code and shop links (spec 067) */
  product?: Product | null;
  wardrobe: WardrobeInfo | null;
  garment: boolean;
  created_at: string;
  archived: boolean;
  last_seen: LastSeen | null;
  location: LocationView | null;
  version: Version;
  checked_not_at: CheckedNotAt[];
  last_touched: LastTouched | null;
  /** spec 034: where it lives (a place id), and whose it is (a person's id; null = yours) */
  home: string | null;
  owner: string | null;
  home_place: LocationView | null;
  owner_place: LocationView | null;
  /** it has a home, and was last seen somewhere else (not with someone) */
  away_from_home: boolean;
  loan: LoanBrief | null;
  /** spec 051: containers, stock & check-up intervals */
  is_container?: true | null;
  container?: string | null;
  inventory?: InventoryInfo | null;
  container_item?: { id: string; name: string } | null;
  contents_count?: number;
}

export type Status = "seen" | "never_seen" | "place_deleted" | "with_person";

export interface ItemDetail extends Item {
  status: Status;
  likely: Likely[];
  search_order: string[];
  previous: Previous[];
  locator: { model: string; stickiness_hours: number; search_recall: number; hours_since_seen: number | null };
  contents?: Item[];
}

export interface SearchResult {
  item: Pick<Item, "id" | "name" | "brand" | "model" | "category" | "category_path" | "importance" | "photo" | "picture" | "color" | "tags" | "garment" | "pinned">;
  score: number;
  matched: string[];
  /** it matched only some of the words (spec 030): shown as a near miss, not the answer */
  partial?: boolean;
  status: Status;
  location: LocationView | null;
  last_seen: LastSeen | null;
  version: Version;
  previous: Previous[];
  likely: Likely[];
  search_order: string[];
  checked_not_at: CheckedNotAt[];
  last_touched: LastTouched | null;
  /** spec 034 */
  home_place: LocationView | null;
  away_from_home: boolean;
  loan: LoanBrief | null;
  answer: string;
}

/** Find's place card (spec 030): "things in the bag". */
export interface PlaceAnswer {
  id: string;
  kind: "room" | "zone" | "spot" | "virtual" | "person";
  name: string;
  phrase: string;
  href: string;
  count: number;
  items: {
    id: string; name: string; importance: string | null; garment: boolean; location: string;
    /** the spot inside the place, when it's deeper than the place itself */
    where: string | null;
    at: string; ago: string; p_here: number;
    /** you looked here and didn't find it, since it was last seen */
    checked_not_here_at: string | null;
  }[];
  /** how many more were last seen there */
  more: number;
}

export interface SearchResponse {
  query: string;
  tokens: string[];
  results: SearchResult[];
  suggestions: string[];
  place: PlaceAnswer | null;
}

export interface Category {
  id: string;
  name: string;
  parent: string | null;
  icon: string | null;
  keywords: string[];
  stickiness_hours: number | null;
  search_recall: number | null;
  path: string[];
  effective: { stickiness_hours: number; search_recall: number; slot: string | null; wash_after_wears: number | null };
  slot?: string | null;
  wash_after_wears?: number | null;
  item_count: number;
  children: Category[];
}

export interface Place {
  id: string;
  name: string;
  kind: "home" | "room" | "zone" | "spot" | "virtual" | "person";
  parent: string | null;
  phrase: string;
  path: string[];
  search_cost_s: number | null;
  effective_search_cost_s: number;
  notes: string;
  item_count: number;
  children: Place[];
  /** a person's open loans, both ways (spec 034) */
  /** A person (spec 034): how many of your things they have, and how many of theirs you borrowed. */
  open_loans?: number;
  borrowed_from?: number;
}

export interface Commit {
  commit: string;
  short: string;
  committed_at: string;
  message: string;
  files: string[];
  /** spec 028: the same commit as a sentence, and the items it touched */
  sha?: string;
  sentence?: string;
  items?: string[];
  kind?: CommitKind | null;
  /** spec 030: where a tap goes: the thing (#/item/…) or the change in History */
  href?: string;
}

export interface ItemVersion {
  commit: string;
  short: string;
  blob: string | null;
  committed_at: string;
  message: string;
  change: "created" | "moved" | "seen_again" | "edited";
  last_seen: LastSeen | null;
  location: string | null;
  phrase: string | null;
  kind?: CommitKind | null;
  event?: { id: string; title: string } | null;
}

export interface Sighting {
  id: string;
  item: string;
  location: string;
  phrase: string;
  seen_at: string;
  recorded_at: string;
  source: string;
  confidence: number;
  note: string;
  photo: string | null;
  commit: string | null;
}

export interface Summary {
  items: number;
  seen_24h: number;
  stale: number;
  never_placed: number;
  places: number;
  commits: number;
  by_category: { id: string; name: string; icon: string | null; item_count: number }[];
  attention: Item[];
  /** spec 030 */
  pinned: Item[];
  recent_items: RecentItem[];
  recent: Commit[];
  /** spec 047: this folder holds the sample home (Get started can set it aside) */
  sample?: boolean;
}

/** One of the last things you saw or used (spec 030). */
export interface RecentItem extends Lite {
  at: string;
  ago: string;
  touched: "seen" | "used" | "worn";
  importance: string | null;
  pinned: true | null;
}

export interface Suggestion {
  category: string;
  path: string[];
  score: number;
  reason: string;
}

export interface Organise {
  /** spec 034: away from home for more than an hour, by home */
  out_of_place: (Item & { since: string })[];
  never_placed: Item[];
  stale: Item[];
  uncategorised: { item: Item; suggestions: Suggestion[] }[];
  duplicates: { a: Item; b: Item; similarity: number }[];
  unused: (Item & { last_used: string | null })[];
  stale_days: number;
  unused_days: number;
  /** spec 033: what finished searches say a place takes to search, where it differs from the time set */
  search_cost_suggestions: SearchCostSuggestion[];
}

/** A loan with its thing and person (spec 034, `GET /api/loans`). */
export interface Loan {
  id: string;
  direction: "out" | "in";
  at: string;
  due: string | null;
  from: string | null;
  note: string;
  commit: string | null;
  closed_at: string | null;
  closed_by: string | null;
  item: Lite & { archived: boolean; home: string | null };
  person: { id: string; name: string; phrase: string };
  days: number;
  overdue_days: number | null;
}

/** What `POST /api/loans` answers. */
export interface LendResult {
  loan: Loan;
  loans: Loan[];
  commit: string | null;
  created_person: boolean;
  person: { id: string; name: string; phrase: string };
}

/** What `POST /api/put-back` answers. */
export interface PutBackResult {
  count: number;
  commit: string | null;
  items: { id: string; name: string; from: string | null; to: string; phrase: string }[];
  skipped: { id: string; name: string }[];
}

export interface SearchCostSuggestion {
  location: string;
  phrase: string;
  /** the time lastseen uses now (the place's own, or inherited) */
  current_s: number;
  /** the place's own `search_cost_s`; null when it inherits */
  own_s: number | null;
  observed_s: number;
  samples: number;
}

// ── iteration 2: plan (014), photo map (015), usage (016), wardrobe (017), lists (018) ──

export interface Box { x: number; y: number; w: number; d: number; h: number; z: number }

export interface PlanNode {
  id: string;
  name: string;
  kind: "room" | "zone" | "spot" | "virtual" | "person";
  phrase: string;
  geometry: Box | null;
  proposed: boolean;
  heat: number;
  items: string[];
  /** the same things with their ids, to drag them (spec 043) */
  things: PlanThing[];
}

export interface PlanThing { id: string; name: string }

/** `GET /api/plan/lost` (spec 043): finds and misses of finished searches, per place. */
export interface LostPlace {
  id: string; name: string; kind: PlanNode["kind"]; phrase: string; room: string | null; found: number; missed: number;
  items: { id: string; name: string; found: number; missed: number }[];
}
export interface LostPlaces {
  days: number | null; searches: number; found: number; gave_up: number;
  /** false while there are too few searches to read much into */
  enough: boolean;
  places: LostPlace[];
  /** stops at places deleted since */
  unplaced: number;
}

export interface PlanRoom extends PlanNode {
  geometry: Box;
  zones: (PlanNode & { geometry: Box; spots: PlanNode[] })[];
}

export interface Plan {
  rooms: PlanRoom[];
  away: PlanNode[];
  bounds: { x0: number; y0: number; x1: number; y1: number };
  item: {
    id: string; name: string; status: string; likely: Likely[]; search_order: string[]; last_seen: LastSeen | null;
    /** places ruled out since it was last seen (spec 033: the map's "Check: 1 … → 2 …" skips them) */
    checked_not_at?: CheckedNotAt[];
  } | null;
  unsaved: number;
}

/** A room saved over another one (spec 040, B-18): saved anyway, for L-shaped layouts. */
export interface PlanWarning { place: string; overlaps: string; area_m2: number; detail: string }

/** `POST /api/plan/places` (spec 041): what one drawing or template made. */
export interface PlanPlacesAdded {
  commit: string;
  label: string;
  created: { key: string; id: string; name: string; kind: "room" | "zone" | "spot" }[];
  ids: Record<string, string>;
  spots: number;
  warnings: PlanWarning[];
}

export interface PlanSaved {
  changed: number;
  commit: string | null;
  warnings: PlanWarning[];
}

export interface Lite {
  id: string;
  name: string;
  brand: string;
  category: string;
  category_path: string[];
  color: string;
  photo: string | null;
  /** the picture shown: its cut-out, or the version you chose (specs 053, 062) */
  picture: string | null;
  garment: boolean;
  /** which part of the catalog it's in, if any (spec 062) */
  collection?: CollectionId | null;
  /** what you said yourself: `desk`, `none`, or null */
  said?: "desk" | "none" | null;
  location: LocationView | null;
}

export interface Today {
  date: string;
  used: { item: Lite; count: number; uses: { id: string; used_at: string; source: string; outfit: string | null }[] }[];
  suggestions: (Lite & { habit: number })[];
  outfits: Outfit[];
  total: number;
}

export interface Usage {
  period: string;
  from: string;
  to: string;
  days: string[];
  per_day: number[];
  total: number;
  active_days: number;
  items: { item: Lite; per_day: number[]; count: number; days_used: number; last_used: string | null }[];
  by_category: { id: string; name: string; count: number }[];
  idle: (Lite & { last_used: string | null })[];
  idle_days: number;
}

export interface ItemUsage {
  total: number;
  days_used: number;
  window_days: number;
  in_window: number;
  per_week: number;
  last_used: string | null;
  streak: number;
  calendar: { date: string; count: number }[];
  cost_per_use: number | null;
  currency: string | null;
  recent: { id: string; used_at: string; source: string; outfit: string | null }[];
}

export interface Purchase {
  price: number | null;
  currency: string;
  date: string | null;
  serial?: string | null;
  warranty_until?: string | null;
  retailer?: string | null;
  /** a photo's sha (spec 039) */
  receipt_ref?: string | null;
}
export interface InventoryInfo {
  quantity?: number | null;
  min_quantity?: number | null;
  unit?: string | null;
  check_every_days?: number | null;
  condition?: "new" | "good" | "fair" | "needs_repair" | null;
}
export interface WardrobeInfo { size: string; material: string; seasons: string[]; occasions: string[]; picture?: string }

export interface Outfit {
  id: string;
  name: string;
  items: string[];
  occasion: string;
  seasons: string[];
  notes: string;
  items_detail?: Lite[];
  wears?: number;
  last_worn?: string | null;
}

/** What lastseen made of one photo (spec 053): nothing is saved until you say so. */
export interface Digitised {
  photo: string | null;
  picture: string | null;
  how: "own" | "ai" | "plain" | "none";
  suggestion: { name: string; category: string; color: string; tags: string[]; sure: boolean };
  garment: boolean;
  ai: boolean;
  same: { id: string; name: string; tag: string; why: string } | null;
}
export type CollectionId = "wardrobe" | "shoes" | "desk";
/** GET /api/collections (spec 062) */
export interface CollectionsAnswer { collections: { id: CollectionId; name: string; one: string; many: string; count: number; pictured: number; items: Lite[] }[] }
/** GET /api/collections/{id}: the same rows the wardrobe has */
export interface CollectionAnswer { id: CollectionId; name: string; one: string; many: string; period: string; from: string; to: string; things: Garment[] }
/** Shop-style pictures (spec 066). */
export type { Product };
/** What an AI app's answer says about a thing (spec 067). `brand`, `model` and `code` only when yours is empty. */
export interface ProductFind {
  item: string; name: string; similar: boolean; have: boolean; link: { url: string; title: string | null };
  brand: string | null; model: string | null; code: string | null;
}

export interface StudioThing extends Lite {
  /** there are product details to send along (spec 067) */
  about: boolean;
  improved: boolean;
  /** the photo and cut-out it was added with, to compare with */
  original: { name: string; category: string; color: string; photo: string | null; picture: string | null };
}
export interface StudioHome { things: StudioThing[] }
export type StudioApp = "photos" | "claude";
export interface StudioPack { id: string; app: StudioApp; together: boolean; details: boolean; instructions: string; files: { name: string; url: string }[]; zip: string; items: { id: string; tag: string; name: string; whole: boolean }[]; whole: boolean }

export interface ClosetStatus { ready: boolean; why: string; download_bytes: number }

export interface Garment {
  item: Lite;
  /** a short id for the garment, made from its item id: it never changes */
  tag: string;
  slot: string | null;
  wardrobe: WardrobeInfo | null;
  purchase: Purchase | null;
  wears_period: number;
  wears_total: number;
  last_worn: string | null;
  days_since_worn: number | null;
  cost_per_wear: number | null;
  laundry: { state: "clean" | "worn" | "needs_wash" | "n/a"; wears_since_wash: number; limit: number | null; last_washed: string | null };
}

export interface Wardrobe {
  period: string;
  from: string;
  to: string;
  season: string;
  garments: Garment[];
  totals: { garments: number; worn_in_period: number; rotation: number; wears_period: number; value: Record<string, number> };
  by_category: { id: string; name: string; garments: number; wears_period: number }[];
  most_worn: Garment[];
  not_worn: Garment[];
  not_worn_days: number;
  laundry: { needs_wash: Garment[]; worn: Garment[] };
  outfits: Outfit[];
  /** spec 032: days in a row with a wear or an outfit logged (ending today, or yesterday before today's) */
  wear_streak: number;
}

export interface Suggestions {
  season: string;
  occasion: string | null;
  suggestions: { kind: "saved" | "new"; outfit: { id: string; name: string } | null; items: Lite[]; reason: string }[];
}

export interface Checklist {
  id: string;
  name: string;
  items: string[];
  target: string | null;
  notes: string;
  target_view: LocationView | null;
  ready: number;
  total: number;
  rows: { item: Lite; last_seen: LastSeen | null; at_target: boolean; likely: Likely[]; importance: string;
    /** you checked the target since it was last seen there (spec 030) */
    not_found_at_target: { at: string } | null;
    /** spec 032: where Unpack puts it back by default (where it was before the bag) */
    unpack_to: { id: string; phrase: string } | null }[];
}

export interface QuickResult {
  text: string;
  intent: "used" | "wore" | "washed" | "seen" | "event" | "return" | "search" | "lend" | "borrow" | "loan_return" | "home" | "check";
  /** spec 034: who (new when lastseen doesn't know them yet), when it's due, and the loan that comes back */
  person?: { id: string | null; name: string; new: boolean } | null;
  due?: string | null;
  loan?: { id: string; direction: "out" | "in"; person: string; person_name: string | null } | null;
  /** intent "home": where each thing lived before ({id: place id or null}), for Undo */
  was?: Record<string, string | null>;
  /** "can't find my passport" (spec 033): where to go instead of logging anything, "#/lost/passport" */
  navigate?: string | null;
  /** one row per chunk; `also` when it was picked as several ("+ both"), `used_today` for a use or a wear (spec 029) */
  items: QuickRow[];
  item_ids: string[];
  outfit: { id: string; name: string } | null;
  place: { id: string; phrase: string; score: number } | null;
  container?: { id: string; name: string; score?: number } | null;
  summary: string;
  problems: string[];
  ready: boolean;
  applied: boolean;
  commit?: string | null;
  routine?: { id: string; name: string } | null;
  event?: { id: string; title: string } | null;
  title?: string;
  /** after apply: what happened, in the past tense ("Used today: Steve Madden watch, AirPods Pro") */
  done?: string;
  /** spec 032, for an event: what it moves where, and what you'd probably miss */
  moves?: { item: string; to: string | null }[];
  forgot?: Missing[];
}

// ── iteration 3: commit history (020), events and routines (021) ──

export type CommitKind = "move" | "event" | "use" | "wear" | "laundry" | "check" | "catalogue" | "plan" | "scan" | "system";

export interface CommitRow {
  sha: string;
  short: string;
  ord: number;
  at: string;
  day: string;
  kind: CommitKind;
  label: string;
  subject: string;
  body: string;
  event: string | null;
  event_title: string | null;
  items: string[];
  item_names: { id: string; name: string; exists: boolean }[];
  places: string[];
  place_names: { id: string; phrase: string }[];
  files: string[];
  /** spec 028: "You saw Water bottle in your bag" */
  sentence: string;
  /** spec 049: who asked for it ("journal <hash>"), when it happened (local weekday 0 = Monday, hour), its routine,
   * the outing a way back returns from, and each sighting's move */
  via: string | null;
  by?: string | null;
  happened_at: string;
  weekday: number;
  hour: number;
  routine: string | null;
  returns: string | null;
  moves: { item: string; to: string }[];
  /** it can still be taken back (an everyday change under 24 h old, not undone yet) */
  undoable: boolean;
  /** the undo that took it back */
  undone_by: string | null;
  /** for an undo: the change it took back */
  undoes: string | null;
  /** why an everyday change can't be undone any more ("too_old", "undo_return_first", "already_undone") */
  undo_blocked: string | null;
}

export interface CommitPage {
  commits: CommitRow[];
  next: number | null;
  counts: Record<CommitKind, number>;
  kinds: { id: CommitKind; label: string }[];
  /** the day (YYYY-MM-DD) of the earliest change */
  since: string | null;
}

export interface Activity { days: string[]; total: number[]; by_kind: Partial<Record<CommitKind, number[]>> }

export type Change =
  | { object: "item"; path: string; id: string; name: string; change: "created" | "deleted" | "archived" | "moved" | "seen_again" | "edited";
      fields: string[]; from: { id: string; phrase: string } | null; to: { id: string; phrase: string } | null;
      /** spec 028: what changed, in words ("Where: Key bowl … → In the car") */
      field_changes: { field: string; before: string | null; after: string | null }[];
      event: string | null; blob_before: string | null; blob_after: string | null }
  | { object: "log"; path: string; log: string; added: number; lines: string[]; blob_before: string | null; blob_after: string | null }
  | { object: "list"; path: string; noun: string; added: { id: string; name: string }[]; removed: { id: string; name: string }[];
      changed: { id: string; name: string; fields: string[] }[]; blob_before: string | null; blob_after: string | null }
  | { object: "scan"; path: string; room: string; name: string; added: number; removed: number; placed: number;
      blob_before: string | null; blob_after: string | null }
  | { object: "file"; path: string; blob_before: string | null; blob_after: string | null };

export interface CommitDetail extends CommitRow {
  parent: string | null; changes: Change[]; event_detail: EventView | null;
  /** spec 049: the message as git prints it, its trailers in order, and the command to see it yourself */
  message: string; trailers: [string, string][]; git_show: string;
  /** the outing a way back returns from, and an outing's way back */
  returns_commit: string | null; way_back_commit: string | null;
}

export interface WorldAt {
  commit: CommitRow;
  items: { item: { id: string; name: string; exists: boolean }; then: { location: string; phrase: string; at: string } | null;
    now: { location: string; phrase: string; at: string } | null; moved_since: boolean; blob: string | null }[];
  moved_since: number;
  total: number;
}

export type EventKind = "trip" | "sport" | "errand" | "tidy" | "other";

export interface EventMove {
  item: string; name: string; from: string | null; from_phrase: string | null; to: string; to_phrase: string;
  sighting: string; still_there: boolean; blob?: string | null;
  /** Archived since the event: "Bring back" leaves it alone. */
  archived: boolean;
  /** "Bring back" would move it: still where the event put it, not archived, and it had an earlier place. */
  returnable: boolean;
}

export interface EventView {
  id: string;
  title: string;
  kind: EventKind;
  at: string;
  recorded_at: string;
  place: string | null;
  place_phrase: string | null;
  moves: EventMove[];
  photo: string | null;
  note: string;
  source: "manual" | "photo" | "routine" | "typed" | "return";
  routine: string | null;
  routine_name: string | null;
  returns: string | null;
  returned_by: string | null;
  can_return: boolean;
  commit: string | null;
}

export interface Routine {
  id: string;
  name: string;
  kind: EventKind;
  place: string | null;
  place_phrase: string | null;
  items: { item: string; to: string | null }[];
  /** spec 032: where each thing is now ("In your bag", "9 h ago") */
  rows: { item: Lite; to: string; to_phrase: string; already_there: boolean; now: string | null; now_phrase: string | null;
    last_seen_ago: string | null }[];
  notes: string;
  runs: number;
  last_run: string | null;
  /** spec 032: runs in the last 28 days ÷ 4 */
  per_week: number;
  /** ISO weeks in a row with a run, ending this week or last */
  streak_weeks: number;
  /** runs per week, oldest first, this week last */
  last_8_weeks: number[];
  /** "Tue", "Thu": weekdays with at least 2 runs in those 8 weeks */
  usual_days: string[];
  /** things on at least 3 of the last 5 runs that the routine doesn't have */
  suggested_additions: { item: Lite; count: number; of: number }[];
}

/** One line of the leaving guard (spec 032): something you'd probably miss on this trip. */
export interface Missing {
  item: string;
  name: string;
  likely_place: string;
  phrase: string;
  p: number;
  /** "critical", "usually comes" or "on list <name>" */
  reason: string;
  share?: number;
  count?: number;
  of?: number;
  list?: { id: string; name: string };
}

/** `POST /api/routines/{id}/run?dry=1` (spec 032): what the run would move. Nothing is written. */
export interface RunPreview {
  routine: string;
  title: string;
  kind: EventKind;
  place: string | null;
  place_phrase: string | null;
  moves: { item: string; name: string; from: string | null; from_phrase: string | null; to: string; to_phrase: string;
    already_there: boolean; last_seen_ago: string | null; critical?: boolean }[];
  missing: Missing[];
  skipped: { id: string; name: string }[];
}

/** `GET /api/events/open` (spec 032): a trip that still has things away. */
export interface OpenEvent {
  id: string;
  title: string;
  kind: EventKind;
  at: string;
  hours: number;
  routine: string | null;
  routine_name: string | null;
  place: string | null;
  place_phrase: string | null;
  away: { item: string; name: string; phrase: string }[];
}

/** `GET /api/events/suggest`: routines you usually run around now. */
export interface EventSuggestions {
  routines: { id: string; name: string; usual: number; around: string | null }[];
  items: Lite[];
}

export interface PhotoDraft {
  photo: string;
  taken_at: string | null;
  suggestions: EventSuggestions;
}

// ── iteration 4: map structure (022) and place view (023) ──



export interface PlaceItem extends Lite {
  last_seen: LastSeen | null;
  p_here: number;
  importance?: string;
  is_container?: boolean;
  contents_count?: number;
  container?: string | null;
  inventory?: InventoryInfo | null;
}

export interface PlaceViewData {
  id: string;
  name: string;
  kind: "room" | "zone" | "spot" | "virtual" | "person";
  phrase: string;
  path: string[];
  /** Home → … → this place (spec 031) */
  crumbs: { id: string; name: string }[];
  /** "In it" for a bag, "On it" for a desk (spec 031) */
  preposition: "in" | "on";
  parent: string | null;
  notes: string;
  search_cost_s: number;
  geometry: Box | null;
  proposed: boolean;
  room: { id: string; name: string; geometry: Box } | null;
  children: { id: string; name: string; kind: string; phrase: string; geometry: Box | null; items: PlaceItem[] }[];
  items: PlaceItem[];
  count: number;
  probably: PlaceItem[];
  recent: CommitRow[];
}

/** A place you logged something at lately (`GET /api/locations/recent`, spec 029). */
export interface RecentPlace extends LocationView {
  at: string;
}

// ── iteration 5: map and places (031) ──

/** What `PATCH /api/locations/{id}` answers. A move that couldn't keep a box on the plan says so. */
export interface PlaceUpdated {
  id: string;
  name: string;
  parent: string | null;
  commit: string | null;
  warnings: { place: string; reason: "geometry_cleared"; detail: string }[];
}

/** What `POST /api/places/{id}/confirm` answers: "everything here is still here". */
export interface Confirmed {
  count: number;
  commit: string | null;
  items: string[];
}

// ── iteration 5: lost mode (033) ──

/** A place to look, in lost mode's order. */
export interface LostStop {
  location: string;
  phrase: string;
  kind: "room" | "zone" | "spot" | "virtual" | "person";
  p: number;
  cost_s: number;
  /** "likely": the locator's order; "before": a place it has been, under 1% now; "picked": you chose it */
  why: "likely" | "before" | "picked";
  /** for "before": when it was last seen there */
  seen_at: string | null;
  /** ruled out in this search or in the last day */
  checked_at: string | null;
}

export interface LostHint {
  location: string;
  phrase: string;
  /** "taken there with “Office by car” on Wed", "you had it there on Mon" */
  reason: string;
  event: { id: string; title: string } | null;
  at: string;
  checked_at: string | null;
}

export interface LostSimilar {
  location: string;
  phrase: string;
  kind: LostStop["kind"];
  cost_s: number;
  /** "MacBook charger is here" */
  reason: string;
  checked_at: null;
}

export interface LostView {
  item: { id: string; name: string; importance: string | null; category_path: string[]; garment: boolean };
  last_seen: LastSeen | null;
  location: LocationView | null;
  session: string;
  started_at: string;
  status: "seen" | "never_seen" | "place_deleted";
  order: LostStop[];
  stops: { location: string; phrase: string; at: string; result: "not_here"; commit: string | null }[];
  elsewhere_p: number;
  elsewhere_hints: LostHint[];
  similar: LostSimilar[];
  ended: {
    id: string; result: "found" | "gave_up"; found_at: string | null; found_phrase: string | null; stops: number;
    started_at: string; ended_at: string; commit: string | null;
  } | null;
  /** after a stop or an end: the commit it wrote (null: nothing written) */
  commit?: string | null;
}

/** Spec 035: one previewed row of Add many (a typed list or a CSV file). */
export interface BulkRow {
  /** the chunk's number in a typed list, or the spreadsheet's row number in a file (the header is row 1) */
  line: number;
  name: string;
  brand: string;
  model: string;
  color: string;
  category: string | null;
  /** lastseen guessed the category; false once you pick one */
  category_suggested: boolean;
  score: number;
  location: string | null;
  location_text: string | null;
  home: string | null;
  qty: number;
  copy: number;
  tags: string[];
  aliases: string[];
  price: number | string | null;
  currency: string | null;
  purchase_date: string | null;
  notes: string;
  seen_at: string | null;
  /** a thing you already have that this row looks like */
  duplicate_of: string | null;
  duplicate_name: string | null;
  action: "new" | "skip" | "merge";
  /** why it can't be added as it is (blocks Add) */
  problem: string | null;
  /** something lastseen couldn't match, said for you to check (doesn't block) */
  note: string | null;
}

export interface BulkPreview {
  rows: BulkRow[];
  warnings: string[];
  source: "text" | "csv";
  total: number;
  location: { id: string; phrase: string; path: string[] } | null;
}

export interface BulkApplyResult {
  commit: string | null;
  added: number;
  merged: number;
  skipped: number;
  items: { id: string; name: string }[];
  place: { id: string; phrase: string; path: string[] } | null;
  places: number;
  unplaced: number;
  done: string;
}

// ── spec 046: the assistant pack ─────────────────────────────────────────────────
export interface Coverage {
  first: string | null; last: string | null; span_days: number; active_days: number; sightings: number; outings: number;
  checks: number; uses: number; ready: boolean; days_to_go: number; summary: string;
}

export interface Activity {
  key: string; name: string; routine: string | null; kind: string; place: string | null; place_phrase: string | null;
  runs: number; first: string; last: string; by_weekday: Record<string, number>; usual_days: string[];
  usual_time: string | null; time_window: [string, string] | null; typical_minutes: number | null;
  takes: { item: string; name?: string; n: number; of: number; share: number }[];
}

export interface WeekSlot { activity: string; key: string; n: number; of: number; p: number; time: string }

export interface PatternRule { kind: string; n: number; of: number; confidence: number; text: string }

export interface Patterns {
  coverage: Coverage;
  activities: Activity[];
  week: Record<string, WeekSlot[]>;
  rules: PatternRule[];
  days: number;
}

export interface ContextSetup { project_prompt: string; instructions: string; format: string; version: number }

export type JournalStatus = "ready" | "done" | "problem" | "info";

export interface JournalRow {
  line: number; at: string | null; text: string; ref: string | null; status: JournalStatus; intent: string | null;
  summary: string; problems: string[]; commit: string | null;
}

export interface JournalPreview { entries: JournalRow[]; ready: number; done: number; problem: number; info: number; summary: string }

export interface JournalApplied { applied: JournalRow[]; stopped: JournalRow | null; count: number; message: string }

// ── spec 047: Get started ──────────────────────────────────────────────────────
export interface SetupPlacesResult {
  created: { key: string; id: string; name: string; kind: string }[];
  existing: { key: string; id: string; name: string }[];
  ids: Record<string, string>;
  commit: string | null;
}

// ── specs 050–052: storage/cache, hot items, reminders & agent bridge ────────
export interface HotItem extends Item {
  hot_score: number;
  activity: { uses: number; sightings: number; searches: number; queries: number };
  reasons: string[];
}

export interface ReminderItem {
  kind: "overdue_loan" | "low_stock" | "checkup_due" | "out_of_place" | "warranty_expiring";
  priority: number;
  item_id: string;
  item_name: string;
  title: string;
  detail: string;
  action: string;
  loan_id?: string;
  quantity?: number;
  min_quantity?: number;
  days_ago?: number | null;
  check_every_days?: number;
  home?: string | null;
  warranty_until?: string;
  /** where to buy it again (spec 067) */
  link?: string | null;
  location_id?: string | null;
  location_phrase?: string | null;
}

export interface RemindersResponse {
  total: number;
  hidden_count?: number;
  counts: Record<string, number>;
  items: ReminderItem[];
}

export interface StorageStats {
  git: {
    loose_objects: number;
    loose_bytes: number;
    packed_objects: number;
    total_objects: number;
    packs: number;
    pack_bytes: number;
    git_bytes: number;
    working_bytes: number;
    commit_graph: boolean;
  };
  db_bytes: number;
  blob_count: number;
  blob_bytes: number;
  commits: number;
  items: number;
  cache: {
    head: string | null;
    hits: number;
    misses: number;
    hit_rate: number;
    cached_states: string[];
    cached_queries: number;
    max_queries: number;
    top_queries: { query: string; count: number }[];
  };
}

// ── Settings, backup sync, reminders & integrations ─────────────────────────
export interface StorageCompactResult {
  head: string;
  saved_bytes: number;
  before: StorageStats["git"];
  after: StorageStats["git"];
  storage?: StorageStats;
}

export interface CacheSaveResult {
  saved: boolean;
  path: string;
  counters: Record<string, unknown>;
}

export interface CacheWarmResult {
  head: string | null;
  warmed_queries: string[];
  cache: StorageStats["cache"];
}

export interface BlobPruneResult {
  dry_run: boolean;
  referenced_count: number;
  orphan_count: number;
  recent_count: number;
  reclaimed_bytes: number;
  orphans: { sha: string; bytes: number }[];
}

export interface ArchiveResult {
  bundle: string;
  bundle_bytes: number;
  squashed: boolean;
  head_before: string;
  head_after: string;
  saved_bytes: number;
  storage?: StorageStats;
}

export interface SyncStatus {
  configured: boolean;
  remote_url: string | null;
  branch: string;
  auto_push_on_compact: boolean;
  last_synced_at: string | null;
  last_synced_head: string | null;
  head?: string | null;
  up_to_date?: boolean;
  dry_run?: boolean;
  pushed_branch?: string | null;
}

/** The nightly encrypted backup (spec 058). `recovery_key` is in the answer that made it, and never again. */
export interface BackupStatus {
  on: boolean;
  place: string | null;
  folder: string | null;
  same_disk: boolean | null;
  made_at: string | null;
  last_ok_at: string | null;
  tested_at: string | null;
  key_checked_at: string | null;
  /** Photos that are lost or damaged on this computer, so the backup doesn't have them. */
  missing: number;
  check_key: boolean;
  problem: string | null;
  recovery_key?: string | null;
}

/** Slow work that's still going: it was asked for and goes on by itself (spec 057). */
export interface StillRunning { job: Job }

export interface Job {
  id: string;
  kind: string;
  label: string;
  by: "you" | "clock";
  asked_at: string;
  started_at: string | null;
  not_before: string | null;
  tries: number;
}

export interface JobKind {
  kind: string;
  label: string;
  last: { ok: boolean; detail: string; started_at: string | null; finished_at: string; last_ok_at: string | null; failures: number | null } | null;
}

export interface JobList { worker: boolean; running: Job | null; waiting: Job[]; kinds: JobKind[] }

export interface ReminderDelivery {
  sent_at: string;
  count: number;
  digest_hash: string;
  status_code: number;
}

export interface ReminderConfig {
  enabled: boolean;
  interval_minutes: number;
  webhook_url: string | null;
  /** Returned by the storage/auth branch when webhook_url is masked. */
  webhook_configured?: boolean;
  min_priority: number;
  last_sent_at: string | null;
  last_digest_hash: string | null;
  muted_kinds?: string[];
  snoozed?: Record<string, string>;
  history: ReminderDelivery[];
}

export interface ReminderDispatchResult {
  generated_at: string;
  min_priority: number;
  count: number;
  digest_hash: string;
  summary: string;
  markdown: string;
  reminders: ReminderItem[];
  delivered: boolean;
  skipped_reason?: string;
  status_code?: number;
  sent_at?: string;
  webhook_url: string | null;
  webhook_configured?: boolean;
}

export interface CalendarSuggestResponse {
  events_scanned: number;
  suggestions: {
    source: string;
    event: string;
    start: string | null;
    location: string | null;
    matched_lists: { id: string; name: string; item_count: number }[];
    matched_routines: { id: string; name: string }[];
    requires_confirmation: boolean;
  }[];
  auto_applied: boolean;
}

export interface TimelineSuggestResponse {
  total_visits: number;
  suggestions: {
    source: string;
    visited: string;
    start: string | null;
    end: string | null;
    matched_place: { id: string; name: string; phrase: string } | null;
    matched_routine: { id: string; name: string } | null;
    suggested_action: string;
    requires_confirmation: boolean;
  }[];
  unmatched_count: number;
  unmatched_sample: { visited: string; start: string | null; end: string | null }[];
  auto_applied: boolean;
}

export interface AccessStatus {
  loopback: string[];
  allowed_hosts: string[];
  remote_enabled: boolean;
  api_token_configured: boolean;
  pwa_manifest: string;
  tailscale_commands: {
    serve: string;
    env_unix: string;
    env_powershell: string;
  };
  household_actor_headers: string[];
}

/** GET /api/report/contents (spec 039) */
export interface ReportRow {
  id: string; name: string; brand: string; model: string; category: string; room: string; place: string;
  price: number | null; currency: string | null; date: string | null; serial: string | null; retailer: string | null;
  warranty_until: string | null; warranty_active: boolean; receipt_ref: string | null; quantity: number | null;
}
export interface ReportGroup { key: string; name: string; count: number; priced: number; totals: Record<string, number>; rows: ReportRow[] }
export interface ContentsReport {
  as_of: string; today: boolean; commit: string; at: string; made_at: string; by: "room" | "category";
  currency_totals: Record<string, number>; count: number; priced: number; unpriced: number; groups: ReportGroup[];
  gaps: { id: string; name: string; price: number; currency: string; missing: string[] }[];
  left_out: { borrowed: number };
}
