import { useEffect, useId, useState } from "react";
import { api } from "../api";
import { useApp } from "../app-context";
import { findPlace } from "../format";
import { useMedia } from "../lib/media";
import type { EventKind, Item, Routine } from "../types";
import { ItemPicker } from "./ItemPicker";
import { PlacePicker } from "./PlacePicker";
import { Button, IconButton, Segmented, Sheet } from "./ui";

export const EVENT_KINDS: { id: EventKind; label: string }[] = [
  { id: "trip", label: "Trip" }, { id: "sport", label: "Sport" }, { id: "errand", label: "Errand" },
  { id: "tidy", label: "Tidy-up" }, { id: "other", label: "Other" },
];

/** Edit a routine in a sheet (spec 032): its name, kind, where things go, and the things (add with the picker,
 * × to remove). Saving is one `PATCH /api/routines/{id}` (a catalogue change: edit it back to undo it). */
export function RoutineEditor({ routine, items, onClose }: { routine: Routine | null; items: Item[] | null; onClose: () => void }) {
  const { changed, fail, places } = useApp();
  const wide = useMedia("(min-width: 860px)");
  const nameId = useId();
  const [name, setName] = useState("");
  const [kind, setKind] = useState<EventKind>("other");
  const [place, setPlace] = useState("");
  const [rows, setRows] = useState<Routine["items"]>([]);
  const [adding, setAdding] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!routine) return;
    setName(routine.name); setKind(routine.kind); setPlace(routine.place ?? ""); setRows(routine.items); setAdding("");
  }, [routine]);

  if (!routine) return <Sheet open={false} title="" onClose={onClose}>{null}</Sheet>;
  const names = new Map<string, string>([...(items ?? []).map((i) => [i.id, i.name] as const), ...routine.rows.map((r) => [r.item.id, r.item.name] as const)]);
  const phrase = (id: string | null) => (id ? findPlace(places, id)?.phrase ?? id : null);
  const shown = rows.filter((r) => names.has(r.item));
  const noPlace = !place && rows.some((r) => !r.to);
  const problem = !name.trim() ? "Give it a name" : !shown.length ? "Add at least one thing" : noPlace ? "Say where things go" : undefined;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (problem || !routine) return;
    setBusy(true);
    try {
      await api.patch(`/api/routines/${encodeURIComponent(routine.id)}`, { name: name.trim(), kind, place: place || null, items: rows });
      changed(`Saved the routine ${name.trim()}`, { scopes: ["events"] });
      onClose();
    } catch (err) {
      fail(err);                       // the sheet keeps what you typed
    } finally {
      setBusy(false);
    }
  }

  return (
    <Sheet open title={`Edit “${routine.name}”`} onClose={onClose} side={wide ? "right" : "bottom"}>
      <form className="form routine-editor" onSubmit={save}>
        <label className="field" htmlFor={nameId}><span>Name</span>
          <input id={nameId} className="input" data-autofocus required maxLength={60} value={name} onChange={(e) => setName(e.target.value)} /></label>
        <Segmented label="Kind of routine" value={kind} onChange={setKind} options={EVENT_KINDS} />
        <div className="field"><label htmlFor={`${nameId}-place`}>Things go to</label>
          <PlacePicker id={`${nameId}-place`} value={place} onChange={setPlace} placeholder="Type a place: gym, office, bag…" /></div>
        <fieldset className="field">
          <legend>Things <span className="muted small">· {shown.length}</span></legend>
          <ul className="editor-rows">
            {shown.map((r) => (
              <li key={r.item}>
                <span className="run-text">
                  <span className="run-name">{names.get(r.item)}</span>
                  <span className="run-where">{r.to ? `goes ${phrase(r.to)?.replace(/^./, (c) => c.toLowerCase())}` : place ? "goes with the routine" : "say where it goes"}</span>
                </span>
                <IconButton icon="close" label={`Remove ${names.get(r.item)} from ${routine.name}`} onClick={() => setRows((rs) => rs.filter((x) => x.item !== r.item))} />
              </li>
            ))}
          </ul>
          <ItemPicker id={`${nameId}-add`} value={adding} items={items} exclude={rows.map((r) => r.item)} label={`Add a thing to ${routine.name}`}
            placeholder="+ Add a thing…" onChange={(id) => { setAdding(""); if (id) setRows((rs) => [...rs, { item: id, to: null }]); }} />
        </fieldset>
        <div className="form-actions">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={busy} disabled={!!problem} hint={problem}>Save routine</Button>
        </div>
      </form>
    </Sheet>
  );
}
