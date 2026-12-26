import { dayLong, money } from "../format";
import type { ContentsReport, ReportRow } from "../types";

/** The words of the contents report (spec 039). Pure. */

export const totalsLine = (t: Record<string, number>): string =>
  Object.entries(t).map(([c, v]) => money(v, c)).join(" + ") || "no prices yet";

export const things = (n: number): string => `${n} ${n === 1 ? "thing" : "things"}`;

/** What the totals leave out, in words; empty when they leave out nothing. */
export function leftOut(r: Pick<ContentsReport, "unpriced" | "left_out">): string {
  const parts: string[] = [];
  if (r.unpriced) parts.push(`${things(r.unpriced)} ${r.unpriced === 1 ? "has" : "have"} no price, so the total is higher than this.`);
  if (r.left_out.borrowed) parts.push(`${things(r.left_out.borrowed)} you borrowed ${r.left_out.borrowed === 1 ? "isn't" : "aren't"} listed.`);
  return parts.join(" ");
}

/** "Bought 3 May 2025 at Fnac", or as much of it as there is. */
export function bought(r: Pick<ReportRow, "date" | "retailer">): string {
  const day = r.date ? dayLong(r.date).replace(/^\S+ /, "") : "";
  return [day, r.retailer ?? ""].filter(Boolean).join(", ");
}

export const missingLine = (missing: string[]): string =>
  `no ${missing.map((m) => (m === "serial" ? "serial number" : m)).join(" or ")}`;

/** A day typed in the address bar: only a real one, today or before. */
export function reportDay(value: string | null, today: string): string | null {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value) || Number.isNaN(Date.parse(value))) return null;
  return value < today ? value : null;
}

/** The address of the CSV for what's on screen. */
export const csvHref = (day: string | null): string => `/api/report/contents.csv${day ? `?as_of=${day}` : ""}`;
