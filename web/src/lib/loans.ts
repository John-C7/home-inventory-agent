import type { ComboOption } from "./combobox";

/** Homes and loans in words (spec 034). Pure, so they're tested (loans.test.ts). Dates are local calendar days:
 * a loan due "2026-10-09" is due all of that Friday, wherever you are. */

const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MS_DAY = 86400000;

/** Local midnight of a calendar day ("2026-10-09") or of a moment (an ISO date-time). */
function midnight(value: string | Date): number {
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
    const [y, m, d] = value.split("-").map(Number);
    return new Date(y, m - 1, d).getTime();
  }
  const t = new Date(value);
  return new Date(t.getFullYear(), t.getMonth(), t.getDate()).getTime();
}

/** Whole calendar days from `a` to `b` (daylight saving can't make it 6.96). */
export function daysBetween(a: string | Date, b: string | Date): number {
  return Math.round((midnight(b) - midnight(a)) / MS_DAY);
}

/** "2026-10-09" for a local day `n` days after `now` (the date field's value, the "In a week" chip). */
export function inDays(n: number, now = new Date()): string {
  const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** "9 Oct", with the year when it isn't this year's. */
export function dayWords(value: string, now = new Date()): string {
  const d = new Date(midnight(value));
  return `${d.getDate()} ${MONTHS[d.getMonth()]}${d.getFullYear() !== now.getFullYear() ? ` ${d.getFullYear()}` : ""}`;
}

/** "due today", "due tomorrow", "due Fri" (this week), "due 9 Oct", "1 day overdue", "3 days overdue". */
export function dueWords(due: string | null | undefined, now = new Date()): string | null {
  if (!due) return null;
  const n = daysBetween(now, due);
  if (n < 0) return `${-n} ${n === -1 ? "day" : "days"} overdue`;
  if (n === 0) return "due today";
  if (n === 1) return "due tomorrow";
  if (n <= 6) return `due ${DAYS[new Date(midnight(due)).getDay()]}`;
  return `due ${dayWords(due, now)}`;
}

/** "today", "yesterday", "8 Sep". */
export function sinceWords(at: string, now = new Date()): string {
  const n = daysBetween(at, now);
  if (n <= 0) return "today";
  if (n === 1) return "yesterday";
  return dayWords(at, now);
}

/** "since today", "for 1 day", "for 23 days". */
export function forDays(days: number): string {
  if (days <= 0) return "since today";
  return `for ${days} ${days === 1 ? "day" : "days"}`;
}

export interface LoanLike {
  direction: "out" | "in";
  person_name: string;
  at: string;
  due: string | null;
}

export const isOverdue = (loan: { due: string | null }, now = new Date()) => !!loan.due && daysBetween(now, loan.due) < 0;

/** The answer card and the thing's page: "With Sam since 8 Sep (lent) · due Fri"; "Priya's · borrowed 3 Sep · due Fri". */
export function loanLine(loan: LoanLike, now = new Date()): string {
  const due = dueWords(loan.due, now);
  const head = loan.direction === "out"
    ? `With ${loan.person_name} since ${sinceWords(loan.at, now)} (lent)`
    : `${loan.person_name}'s · borrowed ${sinceWords(loan.at, now)}`;
  return due ? `${head} · ${due}` : head;
}

/** Today's rows: "Drill — with Sam for 23 days (due Fri)", "(3 days overdue)"; "Tent — Priya's, borrowed 3 Sep". */
export function loanRow(name: string, loan: LoanLike, now = new Date()): string {
  const due = dueWords(loan.due, now);
  const head = loan.direction === "out"
    ? `${name} — with ${loan.person_name} ${forDays(daysBetween(loan.at, now))}`
    : `${name} — ${loan.person_name}'s, borrowed ${sinceWords(loan.at, now)}`;
  return due ? `${head} (${due})` : head;
}

/** "the drill", "the AirPods Pro": a thing's name inside a sentence. */
export function theThing(name: string): string {
  const keep = /[A-Z0-9]/.test(name.slice(1)) || /^\d/.test(name);
  return `the ${keep ? name : name.slice(0, 1).toLowerCase() + name.slice(1)}`;
}

/** What Copy reminder copies: "Hi Sam, could I have the drill back?" */
export const reminderText = (person: string, item: string) => `Hi ${person}, could I have ${theThing(item)} back?`;

/** Messages after a write. */
export const lentDone = (item: string, person: string, due?: string | null, now = new Date()) =>
  `Lent ${item} to ${person}${due ? ` · ${dueWords(due, now)}` : ""}`;
export const borrowedDone = (item: string, person: string) => `Borrowed ${item} from ${person}`;
export const gotBackDone = (item: string, phrase: string) => `Got ${item} back → ${phrase}`;
export const gaveBackDone = (item: string, person: string) => `Gave ${item} back to ${person}`;
export function putBackDone(items: { name: string; phrase: string }[]): string {
  if (items.length === 1) return `Put ${items[0].name} back → ${items[0].phrase}`;
  return `Put ${items.length} things back where they live`;
}

/** The person field's options: people you know (with what they have), then "New person: …" for a name that's new. */
export const NEW_PERSON = "new:";
export function personOptions(people: { id: string; name: string; open_loans?: number }[], query: string): ComboOption[] {
  const out: ComboOption[] = people.map((p) => ({
    id: p.id, label: p.name, group: "People",
    hint: p.open_loans ? `has ${p.open_loans} ${p.open_loans === 1 ? "thing" : "things"}` : undefined,
  }));
  const typed = query.trim().replace(/\s+/g, " ");
  if (typed && !people.some((p) => p.name.toLowerCase() === typed.toLowerCase())) {
    out.push({ id: `${NEW_PERSON}${typed}`, label: `New person: ${typed}`, group: "New", keywords: typed });
  }
  return out;
}

/** What the person field sends: a known person's id, or the new name. */
export const personValue = (value: string) => (value.startsWith(NEW_PERSON) ? value.slice(NEW_PERSON.length) : value);
