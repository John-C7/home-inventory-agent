/** Number fields that keep inside what the server accepts (specs 040 and 032). Pure, so they're tested. */

/** An out-of-range value is saved as the nearest allowed one; blank means "inherit" (null); text that isn't a
 * number is `undefined` (put the saved value back). */
export function clampNumber(raw: string, min: number, max: number): number | null | undefined {
  if (raw.trim() === "") return null;
  const n = Number(raw);
  if (!Number.isFinite(n)) return undefined;
  return Math.min(max, Math.max(min, n));
}

/** The sentence a field shows while what's typed can't be saved as it is ("" when it can). */
export function rangeProblem(raw: string, min: number, max: number, unit = ""): string {
  if (raw.trim() === "") return "";
  const n = Number(raw);
  if (!Number.isFinite(n)) return "Type a number, or leave it blank to use the parent's.";
  if (n < min || n > max) return `From ${min} to ${max}${unit}: it will be saved as ${Math.min(max, Math.max(min, n))}${unit}.`;
  return "";
}
