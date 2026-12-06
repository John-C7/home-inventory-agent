/** Filtering and keyboard movement for <Combobox> (spec 027). Pure, so it's tested without a DOM. */

export interface ComboOption {
  id: string;
  label: string;
  /** the heading it sits under, e.g. the room */
  group?: string;
  /** a second, quieter line: "Hall · 2 d ago" */
  hint?: string;
  /** extra words that should match, e.g. a brand or the room name */
  keywords?: string;
}

export interface ComboGroup {
  label: string;
  options: ComboOption[];
}

const fold = (s: string) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase();

/** Every word you typed appears in the label, the group, the hint or the keywords. */
export function optionMatches(o: ComboOption, query: string): boolean {
  const words = fold(query).split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const hay = fold(`${o.label} ${o.group ?? ""} ${o.keywords ?? ""}`);
  return words.every((w) => hay.includes(w));
}

/** Options under their groups, in their first-seen order. `leading` (suggestions) come first, under
 * `leadingLabel`, and aren't repeated below. Groups with nothing left are dropped. */
export function filterOptions(options: ComboOption[], query: string, leading: ComboOption[] = [],
  leadingLabel = "Suggested"): ComboGroup[] {
  const lead = leading.filter((o) => optionMatches(o, query));
  const leadIds = new Set(lead.map((o) => o.id));
  const groups: ComboGroup[] = lead.length ? [{ label: leadingLabel, options: lead }] : [];
  const byLabel = new Map<string, ComboGroup>();
  for (const o of options) {
    if (leadIds.has(o.id) || !optionMatches(o, query)) continue;
    const label = o.group ?? "";
    let g = byLabel.get(label);
    if (!g) {
      g = { label, options: [] };
      byLabel.set(label, g);
      groups.push(g);
    }
    g.options.push(o);
  }
  return groups;
}

export function flatten(groups: ComboGroup[]): ComboOption[] {
  return groups.flatMap((g) => g.options);
}

/** Arrow-key movement that wraps; from "nothing active" (-1) Down goes to the first and Up to the last. */
export function moveActive(count: number, current: number, delta: number): number {
  if (count <= 0) return -1;
  if (current < 0) return delta > 0 ? 0 : count - 1;
  return (((current + delta) % count) + count) % count;
}
