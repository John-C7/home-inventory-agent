import { useState, type ReactNode } from "react";
import { placeOptions, pct } from "../format";
import type { Likely, Place } from "../types";
import { Button } from "./ui/Button";
import { Pill } from "./ui/Chip";

// The design system (spec 027): import every building block from here.
export { Async } from "./ui/Async";
export { Button, IconButton, type ButtonVariant } from "./ui/Button";
export { Card, Kbd } from "./ui/Card";
export { CategorySelect, flatCategories } from "./ui/CategorySelect";
export { Chip, Count, Pill, type Tone } from "./ui/Chip";
export { Combobox } from "./ui/Combobox";
export { ConfirmDialog, Dialog, PromptDialog, Sheet, focusFirstField } from "./ui/Dialog";
export { EmptyState, ErrorState } from "./ui/EmptyState";
export { Icon, type IconName } from "./ui/Icon";
export { InlineText, Saved } from "./ui/InlineEdit";
export { MenuButton, type MenuAction } from "./ui/Menu";
export { Skeleton } from "./ui/Skeleton";
export { Segmented, TabPanel, Tabs } from "./ui/Tabs";

/** A compact native place picker for toolbars and filters ("All places"); forms use <PlacePicker>. */
export function PlaceSelect({ places, value, onChange, id, required, label, placeholder = "Choose a place…", small }: {
  places: Place[]; value: string; onChange: (id: string) => void; id?: string; required?: boolean; label?: string;
  /** the empty option's words */
  placeholder?: string; small?: boolean;
}) {
  return (
    <select id={id} className={small ? "select small-select" : "select"} value={value} required={required} aria-label={label}
      onChange={(e) => onChange(e.target.value)}>
      <option value="">{placeholder}</option>
      {placeOptions(places).map((g) => (
        <optgroup key={g.group} label={g.group}>
          {g.options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </optgroup>
      ))}
    </select>
  );
}

/** The locator's guess as bars. "check first" goes to the first place in the search order you haven't
 * checked in the last 24 hours (spec 030), and a place you checked says so, so the badge never sits on a
 * place you just ruled out. `checked`: place id → when, from `answerPlan(…).ruledOut`. */
export function LikelyBars({ likely, order, checked }: { likely: Likely[]; order?: string[]; checked?: Map<string, string> }) {
  if (!likely.length) return <p className="muted small">No history yet.</p>;
  const max = Math.max(...likely.map((l) => l.p));
  const first = order?.find((id) => id !== "elsewhere" && !checked?.has(id));
  return (
    <ol className="bars">
      {likely.map((l) => (
        <li key={l.location} className={checked?.has(l.location) ? "ruled-out" : undefined}>
          <span className="bar-label">{l.phrase}</span>
          <span className="bar-track" aria-hidden="true">
            <span className="bar-fill" style={{ width: `${(l.p / max) * 100}%` }} />
          </span>
          <span className="bar-value">{pct(l.p)}</span>
          <span className="bar-flag">
            {checked?.has(l.location)
              ? <Pill tone="ink" title={`You checked ${l.phrase} and it wasn't there`}>checked</Pill>
              : first === l.location && <Pill tone="pin">check first</Pill>}
          </span>
        </li>
      ))}
    </ol>
  );
}

/** "+ spot" that turns into a field: Enter adds, Esc cancels. */
export function InlineAdd({ label, placeholder, onAdd }: {
  label: string; placeholder: string; onAdd: (name: string) => Promise<unknown>;
}) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  if (!editing) {
    return <Button variant="quiet" size="sm" icon="plus" onClick={() => setEditing(true)}>{label}</Button>;
  }
  return (
    <form className="inline-add" onSubmit={async (e) => {
      e.preventDefault();
      if (!value.trim()) return;
      setBusy(true);
      try {
        await onAdd(value.trim());
        setValue("");
        setEditing(false);
      } catch {
        /* the toast says what went wrong; keep what was typed */
      } finally {
        setBusy(false);
      }
    }}>
      <input autoFocus className="input small" value={value} placeholder={placeholder} aria-label={`New ${label}`}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setEditing(false); } }} />
      <Button type="submit" size="sm" busy={busy} disabled={!value.trim()}>Add</Button>
      <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>Cancel</Button>
    </form>
  );
}

export function Mono({ children, title }: { children: ReactNode; title?: string }) {
  return <code className="mono" title={title}>{children}</code>;
}

/** 0 → no step; otherwise 1–4, so low values stay visible (four colours instead of opacity). */
export function heatStep(v: number, max: number): number {
  return v <= 0 || max <= 0 ? 0 : Math.min(4, Math.max(1, Math.ceil((v / max) * 4)));
}

/** Items × days, each cell shaded by how often it was used that day. */
export function HeatGrid({ days, rows, labelFor }: {
  days: string[]; rows: { key: string; label: ReactNode; values: number[] }[]; labelFor: (day: string) => string;
}) {
  const max = Math.max(1, ...rows.flatMap((r) => r.values));
  return (
    <div className="heatgrid-wrap">
      <table className="heatgrid">
        <thead>
          <tr><th scope="col" className="hg-name">Item</th>
            {days.map((d) => <th key={d} scope="col" className="hg-day">{labelFor(d)}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key}>
              <th scope="row" className="hg-name">{r.label}</th>
              {r.values.map((v, i) => (
                <td key={days[i]} className="hg-cell" title={`${v} on ${days[i]}`}>
                  <span data-heat={heatStep(v, max) || undefined} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
