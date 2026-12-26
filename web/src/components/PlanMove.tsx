import { useEffect, useId, useState, type FormEvent } from "react";
import { LOST_STEPS, lostRows, type CarriedThing, type LostMetric } from "../lib/planMove";
import type { LostPlaces } from "../types";
import { PlacePicker } from "./PlacePicker";
import { Button, Dialog, Segmented } from "./ui";

/** "Move House keys to…": the way to move a thing on the plan without dragging it (spec 043). */
export function MoveThingDialog({ thing, onClose, onMove }: {
  thing: CarriedThing | null; onClose: () => void; onMove: (thing: CarriedThing, to: string) => Promise<boolean>;
}) {
  const [to, setTo] = useState("");
  const [busy, setBusy] = useState(false);
  const field = useId();
  useEffect(() => setTo(""), [thing]);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!thing || !to) return;
    setBusy(true);
    const ok = await onMove(thing, to);
    setBusy(false);
    if (ok) onClose();
  }
  return (
    <Dialog open={!!thing} title={thing ? `Move ${thing.name}` : ""} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        <div className="field">
          <label htmlFor={field}>Where is it now?</label>
          <PlacePicker id={field} value={to} onChange={setTo} itemId={thing?.id} moving chips required autoFocus />
        </div>
        <div className="form-actions">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" busy={busy} disabled={!to} hint="Pick a place">Move it</Button>
        </div>
      </form>
    </Dialog>
  );
}

export const LOST_DAYS = [{ id: "30", label: "Last 30 days" }, { id: "90", label: "Last 90 days" }, { id: "365", label: "Last year" }, { id: "", label: "Everything" }];

/** What the lost-and-found layer counts, over which days, and what its colours mean. */
export function LostBar({ metric, onMetric, days, onDays }: {
  metric: LostMetric; onMetric: (m: LostMetric) => void; days: string; onDays: (d: string) => void;
}) {
  const field = useId();
  return (
    <div className="plan-bar" role="group" aria-label="Lost and found">
      <Segmented options={[{ id: "found", label: "Turned up here" }, { id: "missed", label: "Looked, not there" }]} value={metric} onChange={onMetric} label="What to count" />
      <label className="sr-only" htmlFor={field}>Searches from</label>
      <select id={field} className="select small-select" value={days} onChange={(e) => onDays(e.target.value)}>
        {LOST_DAYS.map((d) => <option key={d.id} value={d.id}>{d.label}</option>)}
      </select>
      <ul className="lost-legend" aria-label="Colours: how many times">
        {LOST_STEPS.map((s, i) => <li key={s}><span className="lost-swatch" data-step={i + 1} aria-hidden="true" />{s}</li>)}
      </ul>
    </div>
  );
}

/** The same layer in words, busiest place first; each opens on the plan. */
export function LostList({ lost, metric, onPlace }: { lost: LostPlaces; metric: LostMetric; onPlace: (id: string) => void }) {
  const rows = lostRows(lost, metric);
  const n = lost.searches;
  return (
    <section className="form" aria-label={metric === "found" ? "Where things turned up" : "Where you looked in vain"}>
      {n === 0 ? (
        <p className="muted small">No finished searches in this time. When you use “Help me find it”, the places it goes through show up here.</p>
      ) : (
        <p className="muted small">
          From {n} finished {n === 1 ? "search" : "searches"}, {lost.found} of them a find.
          {!lost.enough && " That's early days: it says more after a few."}
          {lost.unplaced > 0 && ` ${lost.unplaced} ${lost.unplaced === 1 ? "stop was" : "stops were"} at places you've deleted since.`}
        </p>
      )}
      {rows.length > 0 && (
        <ol className="lost-list">
          {rows.map(({ place, text }) => (
            <li key={place.id}><Button size="sm" variant="quiet" onClick={() => onPlace(place.id)}>{place.phrase}</Button><span className="small">{text}</span></li>
          ))}
        </ol>
      )}
    </section>
  );
}
