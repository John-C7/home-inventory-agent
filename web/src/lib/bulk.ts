/** Add many (spec 035): the words after an add, the preview's summary, the body Apply sends, and an apply error's rows
 * put back on the preview. Pure, so it's tested without a DOM. */
import type { BulkRow } from "../types";
import { namesLine } from "./copy";

/** "Added Drill, Spirit level and Allen keys → Shelf 2, Garage", "Added 5 things in 3 places", "…; Spirit level was
 * already there". The server's `done` says the same (bulk.py). */
export function bulkAddedDone({ names, place, places, merged = [] }: {
  names: string[]; place?: { phrase: string } | null; places: number; merged?: string[];
}): string {
  const n = names.length;
  if (n === 0) return merged.length ? `Updated ${namesLine(merged)}` : "Nothing added";
  let out = `Added ${n <= 3 ? namesLine(names) : `${n} things`}`;
  if (place && places === 1) out += ` → ${place.phrase}`;
  else if (places > 1) out += ` in ${places} places`;
  if (merged.length) out += `; ${namesLine(merged)} ${merged.length === 1 ? "was" : "were"} already there`;
  return out;
}

export interface BulkSummary {
  /** new things */
  add: number;
  /** rows that are a thing you have */
  same: number;
  skip: number;
  /** rows that can't be added as they are */
  problems: number;
}

export function bulkSummary(rows: BulkRow[]): BulkSummary {
  const out = { add: 0, same: 0, skip: 0, problems: 0 };
  for (const r of rows) {
    if (r.action === "skip") out.skip += 1;
    else if (r.action === "merge") out.same += 1;
    else out.add += 1;
    if (r.problem && r.action !== "skip") out.problems += 1;
  }
  return out;
}

const things = (n: number) => (n === 1 ? "1 thing" : `${n} things`);

/** "5 new · 1 you have · 1 left out" */
export function summaryWords(s: BulkSummary): string {
  const parts = [`${things(s.add)} to add`];
  if (s.same) parts.push(`${s.same} you have`);
  if (s.skip) parts.push(`${s.skip} left out`);
  return parts.join(" · ");
}

/** The Add button's words: "Add 5 things", "Add 1 thing and update 1", "Update 2 things". */
export function applyLabel(s: BulkSummary): string {
  if (s.add && s.same) return `Add ${things(s.add)} and update ${s.same}`;
  if (s.add) return `Add ${things(s.add)}`;
  if (s.same) return `Update ${things(s.same)}`;
  return "Add";
}

/** What `POST /api/items/bulk/apply` takes: the rows without the preview's own notes. A row you edited carries what
 * you changed; the server checks every field again. */
export function applyBody(rows: BulkRow[]) {
  return {
    rows: rows.map((r) => ({
      line: r.line, name: r.name.trim(), brand: r.brand || null, model: r.model || null, color: r.color || null,
      category: r.category, category_suggested: r.category_suggested, location: r.location, home: r.home,
      seen_at: r.seen_at, tags: r.tags, aliases: r.aliases, price: r.price, currency: r.currency,
      purchase_date: r.purchase_date, notes: r.notes || null, action: r.action, duplicate_of: r.duplicate_of,
    })),
  };
}

/** An apply error's `rows` ({line, index, problem}) put on the preview rows they name, by position, so two copies of
 * "two extension leads" (one line) each get their own. Rows the error doesn't name lose an old problem. */
export function withProblems(rows: BulkRow[], errors: { line: number; index?: number; problem: string }[]): BulkRow[] {
  const byIndex = new Map<number, string>();
  for (const e of errors) {
    if (typeof e.index === "number") byIndex.set(e.index, e.problem);
    else rows.forEach((r, i) => { if (r.line === e.line && !byIndex.has(i)) byIndex.set(i, e.problem); });
  }
  return rows.map((r, i) => ({ ...r, problem: byIndex.get(i) ?? null }));
}

/** Which field a row's problem is about, so editing that field clears it (Add checks every row again anyway). A
 * problem in a column the preview doesn't show (a price, a date) stays: fix the file, or leave the row out. */
const PROBLEM_FIELD: [keyof BulkRow, RegExp][] = [
  ["name", /\bname/i], ["category", /categor/i], ["location", /place|home|person|lend/i], ["action", /same as|New thing/i]];

/** A row after you edit it: a picked category is yours (not suggested), and fixing what a problem was about clears it. */
export function editRow(row: BulkRow, patch: Partial<BulkRow>): BulkRow {
  const next = { ...row, ...patch };
  if ("category" in patch) next.category_suggested = false;
  if (row.problem && PROBLEM_FIELD.some(([field, rx]) => field in patch && rx.test(row.problem!))) {
    next.problem = "name" in patch && (!next.name.trim() || next.name.trim().length > 80) ? row.problem : null;
  }
  return next;
}

/** "Row 7" for a file, "Line 2" for a typed list. */
export const rowLabel = (source: "text" | "csv", line: number) => (source === "csv" ? `Row ${line}` : `Item ${line}`);
