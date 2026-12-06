/** The quick log's choices and its Enter (spec 029). Pure, so it's tested without a DOM. */

export interface QuickMatch { id: string; name: string; category?: string | null; score?: number; chosen?: boolean }
export interface QuickRow {
  text: string;
  match: QuickMatch | null;
  alternatives: QuickMatch[];
  also?: QuickMatch[];
  used_today?: number;
}
export interface QuickPreview { text: string; items: QuickRow[] }

/** {chunk text: item id, or ids for "+ both"}: what `POST /api/quick` takes as `choices`. */
export type Choices = Record<string, string | string[]>;

/** The text the server parses: whitespace collapsed. */
export const normalise = (text: string) => text.trim().split(/\s+/).filter(Boolean).join(" ");

/** The preview answers for different text than what's in the box now: show it faded, don't trust it. */
export const isStale = (preview: QuickPreview | null, text: string) => !preview || preview.text !== normalise(text);

/** Pick an alternative for a chunk: it replaces the match. */
export function pick(choices: Choices, row: QuickRow, id: string): Choices {
  return { ...choices, [row.text]: id };
}

/** "+ both": the match and the alternative, for things of the same kind ("House keys + Car key fob"). */
export function both(choices: Choices, row: QuickRow, id: string): Choices {
  if (!row.match) return pick(choices, row, id);
  return { ...choices, [row.text]: [row.match.id, ...(row.also ?? []).map((a) => a.id), id] };
}

/** "+ both" is offered when the alternative is the same kind of thing as the match. */
export function canBoth(row: QuickRow, alt: QuickMatch): boolean {
  return !!row.match && !!row.match.category && row.match.category === alt.category && !(row.also ?? []).some((a) => a.id === alt.id);
}

/** Choices for chunks that are no longer in the text are dropped, so an old pick can't log something else. */
export function prune(choices: Choices, preview: QuickPreview | null): Choices {
  if (!preview) return {};
  const texts = new Set(preview.items.map((r) => r.text));
  return Object.fromEntries(Object.entries(choices).filter(([k]) => texts.has(k)));
}

/** Rows of things already logged today. */
export const repeats = (preview: QuickPreview | null) => (preview?.items ?? []).filter((r) => r.match && (r.used_today ?? 0) > 0);

/** Enter on a fresh preview with a repeat use asks once more ("already logged today ×1"); `confirmed` is
 * the text that was already confirmed with a first Enter. */
export function needsConfirm(preview: QuickPreview | null, text: string, confirmed: string | null): boolean {
  if (!preview || isStale(preview, text)) return false;
  return repeats(preview).length > 0 && confirmed !== preview.text;
}

/** "+ Gym card" under a trip's preview (spec 032): "going to the gym" → "going to the gym with gym card";
 * "going to the gym with water bottle" → "going to the gym with water bottle and gym card". */
export function addTaken(text: string, name: string): string {
  const t = text.trim().replace(/[.,;]+$/, "");
  const thing = name.slice(0, 1).toLowerCase() + name.slice(1);
  return /\s(?:with|carrying|taking|and took)\s/i.test(t) ? `${t} and ${thing}` : `${t} with ${thing}`;
}
