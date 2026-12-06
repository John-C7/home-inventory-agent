import { useMemo } from "react";
import { useApi } from "../api";
import { useApp } from "../app-context";
import { placeComboOptions } from "../format";
import { suggestPlaces, type Near } from "../lib/suggest";
import type { ItemDetail, RecentPlace } from "../types";
import { Chip, Combobox } from "./ui";

/** A place picker with suggestions (spec 029): type to filter every place, and find first the places on
 * this screen (`here`), the thing's likeliest three and where you logged things lately. `chips` shows the
 * same suggestions as one-tap chips under the field. `moving` leaves out where the thing is now. */
export function PlacePicker({ id, value, onChange, itemId, here, moving, chips, label, placeholder, required, autoFocus }: {
  id: string; value: string; onChange: (id: string) => void; itemId?: string; here?: Near[]; moving?: boolean;
  chips?: boolean; label?: string; placeholder?: string; required?: boolean; autoFocus?: boolean;
}) {
  const { places } = useApp();
  const options = useMemo(() => placeComboOptions(places), [places]);
  const recent = useApi<RecentPlace[]>("/api/locations/recent?limit=6", ["items", "places"]);
  const item = useApi<ItemDetail>(itemId ? `/api/items/${encodeURIComponent(itemId)}` : null, ["items"]);
  const detail = item.data && item.data.id === itemId ? item.data : undefined;   // not the last item's guess
  // only places you can pick: not a person (spec 034: "With Sam" is a loan, not a place to put things)
  const known = useMemo(() => new Set(options.map((o) => o.id)), [options]);
  const suggestions = useMemo(() => suggestPlaces({
    here, likely: detail?.likely, recent: recent.data,
    exclude: moving ? detail?.last_seen?.location : undefined,
  }).filter((s) => known.has(s.id)), [here, detail, recent.data, moving, known]);

  return (
    <>
      <Combobox id={id} options={options} value={value} onChange={onChange} leading={suggestions} leadingLabel="Suggested"
        label={label} required={required} autoFocus={autoFocus} placeholder={placeholder ?? "Type a place: desk, bag, hall…"} />
      {chips && suggestions.length > 0 && (
        <div className="chips place-chips" role="group" aria-label="Suggested places">
          {suggestions.map((s) => (
            <Chip key={s.id} pressed={value === s.id} onClick={() => onChange(s.id)} title={s.hint}>
              {s.label}{s.hint?.endsWith("likely") && <span className="muted"> · {s.hint.split(" ")[0]}</span>}
            </Chip>
          ))}
        </div>
      )}
    </>
  );
}
