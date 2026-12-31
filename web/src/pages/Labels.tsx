import { hosted } from "../lib/host";
import { useId, useMemo, useState } from "react";
import { api, useApi } from "../api";
import { useApp } from "../app-context";
import { Button, EmptyState, ErrorState, Skeleton } from "../components/ui";
import { labelCode, labelLink, labelPlaces, ownBase, pages, perSheet, sheetOf, SHEETS, type LabelThing, type Sheet, type Slot } from "../lib/labels";
import { setParam, useTitle } from "../lib/route";
import type { Item, Place } from "../types";

interface Base { base: string | null; reach: "ok" | "loopback" | "not_allowed" | null }

/** QR stickers for boxes and places: pick, print, and a phone's camera opens the page (spec 037). */
export function LabelsPage({ params }: { params: URLSearchParams }) {
  useTitle("Labels");
  const items = useApi<Item[]>("/api/items", ["items"]);
  const tree = useApi<Place[]>("/api/locations", ["places"]);
  const setting = useApi<Base>("/api/labels/base");
  const [picked, setPicked] = useState<Set<string>>(() => new Set([
    ...params.getAll("place").map((id) => `place:${id}`), ...params.getAll("item").map((id) => `item:${id}`)]));
  const [sheet, setSheetState] = useState<Sheet>(() => sheetOf(params.get("size")));
  const [start, setStart] = useState(1);
  const setSheet = (id: string) => { const s = sheetOf(id); setSheetState(s); setParam("size", id === "medium" ? null : id); setStart((n) => Math.min(n, perSheet(s))); };

  const boxes = useMemo<LabelThing[]>(() => (items.data ?? []).filter((i) => i.is_container && !i.archived)
    .map((i) => ({ key: `item:${i.id}`, kind: "item", id: i.id, name: i.name, under: [i.brand, i.model].filter(Boolean).join(" ") })), [items.data]);
  const places = useMemo(() => labelPlaces(tree.data ?? []), [tree.data]);
  const all = useMemo(() => [...boxes, ...places], [boxes, places]);
  const chosen = all.filter((t) => picked.has(t.key));
  const toggle = (keys: string[], on: boolean) => setPicked((p) => {
    const n = new Set(p);
    keys.forEach((k) => (on ? n.add(k) : n.delete(k)));
    return n;
  });

  const error = items.error ?? tree.error ?? setting.error;
  const head = <h1>Labels</h1>;
  if (error && !(items.data && tree.data && setting.data)) {
    return <div className="page"><header className="page-head">{head}</header><ErrorState error={error} onRetry={() => { items.reload(); tree.reload(); setting.reload(); }} /></div>;
  }
  if (!items.data || !tree.data || !setting.data) return <div className="page"><header className="page-head">{head}</header><Skeleton variant="page" label="Loading your boxes and places" /></div>;

  const base = setting.data.base ?? ownBase(location.origin);
  const sheets = pages(chosen, sheet, start);
  const n = perSheet(sheet);
  return (
    <div className="page labels-page">
      <header className="page-head no-print">
        {head}
        <Button variant="primary" disabled={!chosen.length || !base} onClick={() => window.print()}
          hint={!base ? "Set the address for your phone first" : "Pick a box or a place first"}>Print {chosen.length || ""} {chosen.length === 1 ? "label" : "labels"}</Button>
      </header>
      <p className="page-lead no-print">Stick one on a box or a shelf. Your phone's camera opens its page: what's in it, and where things go.</p>
      <BaseForm setting={setting.data} base={base} onSaved={setting.reload} />
      <div className="labels-grid">
        <section className="panel no-print" aria-label="What to label">
          {all.length === 0 ? (
            <EmptyState icon="box" title="Nothing to label yet"><p>Add a room, or mark a thing as a container on its page.</p></EmptyState>
          ) : (
            <>
              <Picker title="Boxes and containers" things={boxes} picked={picked} onToggle={toggle}
                empty="None yet. Tick Container on a thing's page, and it shows up here." />
              <Picker title="Places" things={places} picked={picked} onToggle={toggle} />
            </>
          )}
        </section>
        <section className="labels-out" aria-label="The sheet">
          <div className="labels-controls no-print">
            <label className="field"><span>Sticker sheet (A4)</span>
              <select className="select" value={sheet.id} onChange={(e) => setSheet(e.target.value)}>
                {SHEETS.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
              </select></label>
            <label className="field"><span>Start at label</span>
              <input className="input" type="number" min={1} max={n} value={start} inputMode="numeric"
                onChange={(e) => setStart(Math.min(n, Math.max(1, Number(e.target.value) || 1)))} /></label>
          </div>
          <p className="small muted no-print">Print at 100%, not “fit to page”. Half-used sheet? Start at the first label that's left.</p>
          {(sheets.length ? sheets : [[]]).map((slots, i) => <SheetView key={i} sheet={sheet} slots={slots} base={base ?? "http://127.0.0.1"} first={i === 0 ? start : 1} />)}
        </section>
      </div>
    </div>
  );
}

/** The address the codes start with. A phone can't open 127.0.0.1, so a label with it would be waste paper. */
function BaseForm({ setting, base, onSaved }: { setting: Base; base: string | null; onSaved: () => void }) {
  const { changed, fail } = useApp();
  const id = useId();
  const [open, setOpen] = useState(!base);
  const [value, setValue] = useState(base ?? "");
  const [busy, setBusy] = useState(false);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const r = await api.put<Base>("/api/labels/base", { base: value });
      changed(r.base ? `Labels will open ${r.base}` : "Labels have no address now");
      setValue(r.base ?? "");
      setOpen(!r.base);
      onSaved();
    } catch (err) { fail(err); } finally { setBusy(false); }
  };
  const warning = setting.reach === "loopback" ? "Only this computer can open that address, so a phone's camera won't find it."
    : setting.reach === "not_allowed" ? "lastseen turns that name away until you add it to LASTSEEN_ALLOWED_HOSTS and restart it." : "";
  return (
    <section className="panel label-base no-print" aria-label="The address on the labels">
      {open ? (
        <form className="label-base-form" onSubmit={(e) => void save(e)}>
          <div className="field">
            <label htmlFor={id}>The address your phone opens lastseen at</label>
            <input id={id} className="input" type="url" placeholder="https://my-mac.tail1234.ts.net" value={value} onChange={(e) => setValue(e.target.value)} />
          </div>
          <Button type="submit" variant="primary" busy={busy} disabled={!value.trim()}>Use this address</Button>
          {base && <Button variant="ghost" onClick={() => { setOpen(false); setValue(base); }}>Cancel</Button>}
          <p className="small muted">Every code starts with it, so it has to work on your phone. <a href="#/settings">Phone access in Settings</a> shows how to get one.</p>
        </form>
      ) : (
        <p>Codes open <strong>{base}</strong> {!hosted && <Button size="sm" variant="quiet" onClick={() => setOpen(true)}>Change</Button>}</p>
      )}
      {warning && <p className="small label-warning" role="status">{warning}</p>}
    </section>
  );
}

function Picker({ title, things, picked, onToggle, empty }: {
  title: string; things: LabelThing[]; picked: Set<string>; onToggle: (keys: string[], on: boolean) => void; empty?: string;
}) {
  const on = things.filter((t) => picked.has(t.key)).length;
  return (
    <fieldset className="label-picker">
      <legend>{title}</legend>
      {things.length === 0 ? <p className="small muted">{empty}</p> : (
        <>
          <Button size="sm" variant="ghost" onClick={() => onToggle(things.map((t) => t.key), on < things.length)}>{on < things.length ? `Select all ${things.length}` : "Select none"}</Button>
          <ul>
            {things.map((t) => (
              <li key={t.key}>
                <label className="check"><input type="checkbox" checked={picked.has(t.key)} onChange={(e) => onToggle([t.key], e.target.checked)} />
                  <span>{t.name}{t.under && <span className="muted small"> {t.under}</span>}</span></label>
              </li>
            ))}
          </ul>
        </>
      )}
    </fieldset>
  );
}

const mm = (v: number) => `calc(var(--mm) * ${+v.toFixed(2)})`;

/** One A4 sheet: on screen as wide as there's room, on paper in real millimetres. */
function SheetView({ sheet, slots, base, first }: { sheet: Sheet; slots: Slot[]; base: string; first: number }) {
  const cells = Array.from({ length: perSheet(sheet) }, (_, i) => ({ x: sheet.left + (i % sheet.cols) * sheet.px, y: sheet.top + Math.floor(i / sheet.cols) * sheet.py }));
  return (
    <div className="sheet-room">
      <div className="label-sheet" data-size={sheet.id}>
        {cells.map((c, i) => <span key={i} className={i + 1 < first ? "label-cell used no-print" : "label-cell no-print"} style={{ left: mm(c.x), top: mm(c.y), width: mm(sheet.w), height: mm(sheet.h) }} />)}
        {slots.map((s) => <Label key={s.key} slot={s} sheet={sheet} base={base} />)}
      </div>
    </div>
  );
}

function Label({ slot, sheet, base }: { slot: Slot; sheet: Sheet; base: string }) {
  const { d, box } = useMemo(() => labelCode(labelLink(base, slot)), [base, slot]);
  return (
    <div className="qr-label" style={{ left: mm(slot.x), top: mm(slot.y), width: mm(sheet.w), height: mm(sheet.h) }}>
      <svg viewBox={`-4 -4 ${box} ${box}`} shapeRendering="crispEdges" role="img" aria-label={`QR code for ${slot.name}`}><path d={d} /></svg>
      <div className="qr-words"><b>{slot.name}</b>{slot.under && <span>{slot.under}</span>}</div>
    </div>
  );
}
