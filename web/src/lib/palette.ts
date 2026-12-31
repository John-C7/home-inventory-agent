/** The command palette's rows (spec 027): what you typed as a quick log first, then the things that
 * match, then "add it", then pages and actions. Pure, so the order is tested without a DOM. */

export interface PaletteQuick {
  text: string;
  intent: string;
  summary: string;
  ready: boolean;
  /** "can't find my passport" (spec 033): the page to open instead of logging, "#/lost/passport" */
  navigate?: string | null;
}

export interface PaletteHit {
  item: { id: string; name: string; category_path: string[] };
  location: { id: string; phrase: string; deleted?: boolean } | null;
  last_seen: { at: string } | null;
}

export interface PaletteTarget {
  id: string;
  label: string;
  /** a page to open… */
  hash?: string;
  /** …or something to do */
  action?: "log" | "new" | "help" | "settings" | "many" | "export" | "backup";
  keywords?: string;
  kbd?: string[];
}

export type PaletteRow =
  | { kind: "quick"; id: string; label: string; text: string }
  | { kind: "lost"; id: string; label: string; hash: string }
  | { kind: "item"; id: string; label: string; hint: string; hit: PaletteHit }
  | { kind: "add"; id: string; label: string; name: string }
  | { kind: "nav"; id: string; label: string; target: PaletteTarget };

export const PALETTE_TARGETS: PaletteTarget[] = [
  { id: "find", label: "Find", hash: "#/", keywords: "search where home", kbd: ["G", "F"] },
  { id: "today", label: "Today", hash: "#/today", keywords: "use used quick log", kbd: ["G", "T"] },
  { id: "map", label: "Map", hash: "#/map", keywords: "floor plan rooms", kbd: ["G", "M"] },
  { id: "lists", label: "Lists", hash: "#/lists", keywords: "checklist pack bag" },
  { id: "events", label: "Events", hash: "#/events", keywords: "trip routine gym" },
  { id: "catalog", label: "Catalog", hash: "#/catalog", keywords: "closet pictures cabinet photos wardrobe shoes desk" },
  { id: "shoes", label: "Shoe rack", hash: "#/shoes", keywords: "sneakers boots pairs footwear" },
  { id: "desk", label: "Desk", hash: "#/desk", keywords: "keyboard mouse chargers stationery gadgets" },
  { id: "wardrobe", label: "Wardrobe", hash: "#/wardrobe", keywords: "clothes outfit laundry wear" },
  { id: "items", label: "Items", hash: "#/items", keywords: "catalogue things all", kbd: ["G", "I"] },
  { id: "places", label: "Places", hash: "#/places", keywords: "rooms furniture spots" },
  { id: "categories", label: "Categories", hash: "#/categories", keywords: "types" },
  { id: "organise", label: "Organise", hash: "#/organise", keywords: "tidy duplicates stale" },
  { id: "history", label: "History", hash: "#/history", keywords: "commits diary changes git" },
  { id: "labels", label: "Print QR labels", hash: "#/labels", keywords: "sticker box container code scan sheet avery" },
  { id: "report", label: "Contents report for insurance", hash: "#/report", keywords: "value price receipt serial warranty print pdf total worth" },
  { id: "phone", label: "Use lastseen on your phone", hash: "#/phone", keywords: "pair install app android tailscale mobile camera" },
  { id: "assistant", label: "Use with your AI assistant", hash: "#/assistant", keywords: "ai claude gemini chat phone export context journal patterns habits" },
  { id: "data-settings", label: "Settings: storage, backup, reminders & sync", hash: "#/settings", keywords: "storage cache compact prune archive backup sync tailscale remote actor webhook calendar timeline" },
  { id: "start", label: "Get started", hash: "#/start", keywords: "setup onboarding rooms sample begin" },
  { id: "log", label: "Log where something is", action: "log", keywords: "sighting seen moved", kbd: ["L"] },
  { id: "new", label: "Add a new item", action: "new", keywords: "create track", kbd: ["N"] },
  { id: "many", label: "Add many things at once", action: "many", keywords: "bulk list several import csv spreadsheet homebox" },
  { id: "export", label: "Export your things as CSV", action: "export", keywords: "download spreadsheet csv" },
  { id: "backup", label: "Back up or restore", action: "backup", keywords: "export archive restore usb copy" },
  { id: "settings", label: "Settings: theme and git details", action: "settings", keywords: "dark light mode" },
  { id: "help", label: "Keyboard shortcuts", action: "help", keywords: "keys help", kbd: ["?"] },
];

export const fold = (s: string) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();

/** Every word of the query appears in the target's label or keywords. */
export function targetMatches(t: PaletteTarget, query: string): boolean {
  const words = fold(query).split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const hay = fold(`${t.label} ${t.keywords ?? ""}`);
  return words.every((w) => hay.includes(w));
}

/** "Log: House keys → Key bowl of the entry table, Hall"; other intents already start with a verb. */
export function quickLabel(q: PaletteQuick): string {
  return q.intent === "seen" ? `Log: ${q.summary}` : q.summary;
}

export function buildPaletteRows({ query, quick, hits, targets = PALETTE_TARGETS }: {
  query: string;
  quick?: PaletteQuick | null;
  hits?: PaletteHit[];
  targets?: PaletteTarget[];
}): PaletteRow[] {
  const q = query.trim();
  const rows: PaletteRow[] = [];
  const fresh = !!q && !!quick?.ready && !!quick.summary && fold(quick.text) === fold(q);
  // "lost my passport" reads as lost mode (spec 033): it opens the search instead of logging anything.
  const lostFirst = fresh && quick!.intent === "search" && quick!.navigate ? quick!.navigate : null;
  if (lostFirst) rows.push({ kind: "lost", id: "lost:quick", label: quick!.summary, hash: lostFirst });
  else if (fresh) rows.push({ kind: "quick", id: "quick", label: quickLabel(quick!), text: q });
  for (const hit of q ? hits ?? [] : []) {
    rows.push({
      kind: "item", id: `item:${hit.item.id}`, label: hit.item.name, hit,
      hint: hit.location ? hit.location.phrase : "not placed yet",
    });
  }
  // "Help me find …" for the best match, once it has been seen somewhere (lost mode needs a place to start).
  const best = q ? hits?.[0] : undefined;
  const bestHash = best ? `#/lost/${encodeURIComponent(best.item.id)}` : null;
  if (best && best.last_seen && bestHash !== lostFirst) {
    rows.push({ kind: "lost", id: `lost:${best.item.id}`, label: `Help me find ${best.item.name}`, hash: bestHash! });
  }
  if (q && !(hits ?? []).some((h) => fold(h.item.name) === fold(q))) {
    rows.push({ kind: "add", id: "add", label: `Add “${q}” as a new item`, name: q });
  }
  for (const t of targets) {
    if (targetMatches(t, q)) rows.push({ kind: "nav", id: `nav:${t.id}`, label: t.label, target: t });
  }
  return rows;
}
