import type { Category } from "../../types";

/** Every category as "Electronics › Chargers & cables" (spec 029). <option> text loses leading spaces, so
 * an indented tree reads flat; the full path never does. */
export function flatCategories(tree: Category[]): { id: string; label: string; path: string[] }[] {
  const out: { id: string; label: string; path: string[] }[] = [];
  const walk = (nodes: Category[]) => nodes.forEach((c) => {
    out.push({ id: c.id, label: c.path.join(" › "), path: c.path });
    walk(c.children);
  });
  walk(tree);
  return out;
}

export function CategorySelect({ categories, value, onChange, id, label, emptyLabel, autoFocus }: {
  categories: Category[]; value: string; onChange: (id: string) => void; id?: string; label?: string;
  /** an option for "none chosen yet", e.g. "Pick a category" */
  emptyLabel?: string; autoFocus?: boolean;
}) {
  return (
    <select id={id} className="select" value={value} aria-label={label} autoFocus={autoFocus}
      onChange={(e) => onChange(e.target.value)}>
      {emptyLabel !== undefined && <option value="">{emptyLabel}</option>}
      {flatCategories(categories).map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
    </select>
  );
}
