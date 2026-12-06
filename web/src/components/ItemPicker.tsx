import { useEffect, useMemo, useState } from "react";
import { useApi } from "../api";
import { optionMatches, type ComboOption } from "../lib/combobox";
import type { Item, SearchResponse } from "../types";
import { Combobox, ErrorState } from "./ui";

const dedupe = (options: ComboOption[]) => options.filter((o, i) => options.findIndex((x) => x.id === o.id) === i);

/** Pick one of your things (spec 029). It filters your things as you type, then shows what search
 * (`/api/search?limit=8`) found for the text once it answers, so other names and typos find it too. */
export function ItemPicker({ id, value, onChange, exclude, label, placeholder, required, autoFocus, emptyText, items: given }: {
  id: string; value: string; onChange: (id: string, name: string) => void; exclude?: string[]; label?: string;
  placeholder?: string; required?: boolean; autoFocus?: boolean; emptyText?: string;
  /** your things, when the screen loads them (one request for many pickers); null while they load */
  items?: Item[] | null;
}) {
  const shared = given !== undefined;
  const fetched = useApi<Item[]>(shared ? null : "/api/items", ["items"]);
  const items = shared ? { data: given ?? undefined, error: null, reload: () => undefined } : fetched;
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setDebounced(query.trim()), 150);
    return () => clearTimeout(t);
  }, [query]);
  const search = useApi<SearchResponse>(debounced ? `/api/search?q=${encodeURIComponent(debounced)}&limit=8` : null, ["items"]);

  const skip = useMemo(() => new Set(exclude ?? []), [exclude]);
  const all = useMemo<ComboOption[]>(() => (items.data ?? []).filter((i) => !skip.has(i.id)).map((i) => ({
    id: i.id, label: i.name, group: i.category_path[0] ?? "Other",
    hint: i.location ? i.location.phrase : "not placed yet",
    keywords: [i.brand, i.model, i.color, ...i.aliases, ...i.tags, ...i.category_path].filter(Boolean).join(" "),
  })), [items.data, skip]);
  const q = query.trim();
  const answered = search.data && search.data.query === q ? search.data : null;
  // A place ("desk", "things in the bag") answers with what's there (spec 030), after the things it names.
  const found = answered ? dedupe([
    ...answered.results.map((r) => ({ id: r.item.id, label: r.item.name, group: "Best matches", hint: r.location ? r.location.phrase : "not placed yet" })),
    ...(answered.place?.items ?? []).map((i) => ({ id: i.id, label: i.name, group: answered.place!.phrase, hint: i.where ?? answered.place!.phrase })),
  ]).filter((o) => !skip.has(o.id)) : null;
  // When search finds nothing, your own filter (every word in the name, brand, place…) still answers.
  const options = !q ? all : found?.length ? found : all.filter((o) => optionMatches(o, q));
  const nameOf = (v: string) => [...(found ?? []), ...all].find((o) => o.id === v)?.label ?? v;

  return (
    <>
      <Combobox id={id} options={options} value={value} filter={false} onQuery={setQuery} busy={!!q && !found && search.loading}
        onChange={(v) => onChange(v, nameOf(v))} label={label} required={required} autoFocus={autoFocus}
        placeholder={items.data ? placeholder ?? "Type a name: keys, charger…" : "Loading your things…"}
        emptyText={emptyText ?? "Nothing by that name. Add it from Items first."} />
      {items.error && !items.data && <ErrorState inline error={items.error} onRetry={items.reload} title="Your things didn't load" />}
    </>
  );
}
