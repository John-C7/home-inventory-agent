import { useEffect, useId, useRef, useState } from "react";
import { api } from "../api";
import { useApp } from "../app-context";
import { fitsInside, moveBoxes, rotateGroup, type PlanProblem } from "../lib/planEdit";
import type { Box, Plan, PlanRoom } from "../types";
import { DeletePlaceDialog } from "./PlaceDialogs";
import type { Drafts } from "./PlanSvg";
import { Button, InlineText } from "./ui";

type Zone = PlanRoom["zones"][number];
type Field = "x" | "y" | "w" | "d" | "h" | "z";

const LIMITS: Record<Field, [number, number]> = { x: [-100, 200], y: [-100, 200], w: [0.05, 100], d: [0.05, 100], h: [0.02, 10], z: [0, 10] };
const LABEL: Record<Field, string> = { x: "x (from the left)", y: "y (from the top)", w: "Width", d: "Depth", h: "Height", z: "Off the floor" };

export interface Selection { room: PlanRoom; zone?: Zone }

export function findSelection(plan: Plan, id: string | null): Selection | null {
  if (!id) return null;
  for (const room of plan.rooms) {
    if (room.id === id) return { room };
    const zone = room.zones.find((z) => z.id === id);
    if (zone) return { room, zone };
  }
  return null;
}

/** The boxes that move with a place: a room's furniture and their spots, a piece of furniture's spots. */
export function groupOf(sel: Selection, drafts: Drafts): Drafts {
  const box = (id: string, g: Box | null) => drafts[id] ?? g;
  const out: Drafts = {};
  const add = (id: string, g: Box | null) => { const b = box(id, g); if (b) out[id] = b; };
  const zones = sel.zone ? [sel.zone] : sel.room.zones;
  if (!sel.zone) add(sel.room.id, sel.room.geometry);
  for (const z of zones) {
    add(z.id, z.geometry);
    for (const s of z.spots) add(s.id, s.geometry);
  }
  return out;
}

function nextName(name: string, taken: string[]): string {
  const base = name.replace(/\s+\d+$/, "");
  for (let i = 2; i < 100; i++) if (!taken.includes(`${base} ${i}`)) return `${base} ${i}`;
  return `${base} copy`;
}

/** Beside the plan in Edit layout (spec 031): the selected box's name and numbers, turn, duplicate, delete,
 * and the editor's Undo/Redo. Numbers change the unsaved layout (Save writes it as one commit); the name,
 * Duplicate and Delete are written straight away. */
export function PlanInspector({ plan, selected, drafts, problems, onEdit, onEndSession, onSelect, onDeleted, onDuplicated,
  canUndo, canRedo, onUndo, onRedo }: {
  plan: Plan; selected: string | null; drafts: Drafts; problems: PlanProblem[];
  /** change drafts; edits with the same `session` (one field while it has the cursor) undo as one step */
  onEdit: (changes: Drafts, session?: string) => void;
  onEndSession: () => void;
  onSelect: (id: string | null) => void;
  onDeleted: (id: string) => void;
  onDuplicated: (id: string, box: Box) => void;
  canUndo: boolean; canRedo: boolean; onUndo: () => void; onRedo: () => void;
}) {
  const { changed, fail } = useApp();
  const sel = findSelection(plan, selected);
  const [deleting, setDeleting] = useState<{ id: string; name: string; kind: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const node = sel?.zone ?? sel?.room;
  const b = node ? drafts[node.id] ?? node.geometry : null;
  const mine = problems.filter((p) => p.id === node?.id || p.other === node?.id);

  function setField(f: Field, v: number) {
    if (!sel || !node || !b) return;
    if (f === "x" || f === "y") {
      const moved = moveBoxes(groupOf(sel, drafts), f === "x" ? v - b.x : 0, f === "y" ? v - b.y : 0, false);
      onEdit(moved, `${node.id}:${f}`);
    } else {
      onEdit({ [node.id]: { ...b, [f]: v } }, `${node.id}:${f}`);
    }
  }

  function rotate() {
    if (!sel || !node) return;
    onEdit(rotateGroup(groupOf(sel, drafts), node.id));
  }

  async function rename(name: string) {
    if (!node) return false;
    try {
      await api.patch(`/api/locations/${encodeURIComponent(node.id)}`, { name });
      changed(`Renamed ${node.name} to ${name}`, { scopes: ["places", "items"] });
      return true;
    } catch (e) {
      fail(e);
      return false;
    }
  }

  async function duplicate() {
    if (!sel || !node || !b) return;
    const siblings = sel.zone ? sel.room.zones.map((z) => z.name) : plan.rooms.map((r) => r.name);
    const name = nextName(node.name, siblings);
    setBusy(true);
    try {
      const made = await api.post<{ id: string }>("/api/locations", {
        name, kind: sel.zone ? "zone" : "room", parent: sel.zone ? sel.room.id : "home",
      });
      let at: Box;
      if (sel.zone) {
        const room = drafts[sel.room.id] ?? sel.room.geometry;
        at = { ...b, x: b.x + 0.2, y: b.y + 0.2 };
        if (!fitsInside(at, room)) at = { ...b };
      } else {
        at = { ...b, x: b.x + b.w + 0.4 };
      }
      onDuplicated(made.id, at);
      changed(`Added ${name} next to ${node.name}${sel.zone ? "" : " (empty, the same size)"}. Save the layout to keep where it is.`,
        { scopes: ["places"] });
    } catch (e) {
      fail(e, duplicate);
    } finally {
      setBusy(false);
    }
  }

  const undoBar = (
    <div className="row inspector-undo">
      <Button size="sm" variant="ghost" icon="undo" disabled={!canUndo} onClick={onUndo} title="Undo (⌘/Ctrl Z)">Undo</Button>
      <Button size="sm" variant="ghost" icon="redo" disabled={!canRedo} onClick={onRedo} title="Redo (Shift ⌘/Ctrl Z)">Redo</Button>
    </div>
  );

  if (!sel || !node || !b) {
    return (
      <aside className="panel inspector" aria-label="The selected box">
        <h2 className="panel-title">Change a box</h2>
        <p className="muted small">Tap a room or a piece of furniture to change it. Drag its handles to resize it, or type its size here.</p>
        <p className="muted small hide-touch">Arrow keys nudge the selected box 5 cm (with Shift, 50 cm). ⌘/Ctrl+Z undoes, Shift+⌘/Ctrl+Z redoes.</p>
        {undoBar}
      </aside>
    );
  }

  const fields: Field[] = sel.zone ? ["x", "y", "w", "d", "h", "z"] : ["x", "y", "w", "d", "h"];
  return (
    <aside className="panel inspector" aria-label={`${node.name}: size and place`}>
      <div className="inspector-head">
        <span className="eyebrow">{sel.zone ? `Furniture in ${sel.room.name}` : "Room"}</span>
        <InlineText key={node.id} value={node.name} onSave={rename} label={`Rename ${node.name}`} maxLength={60} required className="inspector-name">
          <h2 className="panel-title">{node.name}</h2>
        </InlineText>
        {node.proposed && !drafts[node.id] && <p className="small muted">A suggested box. Save the layout to keep it, or change it first.</p>}
      </div>
      <div className="inspector-fields">
        {fields.map((f) => (
          <NumField key={`${node.id}-${f}`} label={LABEL[f]} value={b[f]} limits={LIMITS[f]} onValue={(v) => setField(f, v)} onBlur={onEndSession} />
        ))}
      </div>
      {mine.length > 0 && (
        <ul className="inspector-problems small" role="status">
          {mine.map((p) => <li key={`${p.id}-${p.kind}-${p.other}`}>{p.text}</li>)}
        </ul>
      )}
      <div className="row inspector-actions">
        <Button size="sm" icon="rotate" onClick={rotate} title={sel.zone ? "Turn it a quarter turn about its centre" : "Turn the room and its furniture a quarter turn"}>⟳ 90°</Button>
        <Button size="sm" icon="copy" busy={busy} onClick={duplicate}>Duplicate</Button>
        <Button size="sm" variant="ghost" icon="trash" onClick={() => setDeleting({ id: node.id, name: node.name, kind: sel.zone ? "zone" : "room" })}>Delete</Button>
        <Button size="sm" variant="quiet" onClick={() => onSelect(null)}>Done</Button>
      </div>
      {undoBar}
      <DeletePlaceDialog place={deleting} onClose={() => setDeleting(null)} onDeleted={onDeleted} />
    </aside>
  );
}

/** A metres field that keeps what you type until it's a number in range, then changes the box at once. */
function NumField({ label, value, limits, onValue, onBlur }: {
  label: string; value: number; limits: [number, number]; onValue: (v: number) => void; onBlur: () => void;
}) {
  const id = useId();
  const fmt = (v: number) => v.toFixed(2);
  const [text, setText] = useState(fmt(value));
  const focused = useRef(false);
  useEffect(() => {
    setText((t) => (focused.current && Number(t) === value ? t : fmt(value)));
  }, [value]);
  const n = Number(text.replace(",", "."));
  const valid = text.trim() !== "" && Number.isFinite(n) && n >= limits[0] && n <= limits[1];
  return (
    <label className="field" htmlFor={id}>
      <span>{label} <span className="muted">m</span></span>
      <input id={id} className="input" type="number" inputMode="decimal" step={0.05} min={limits[0]} max={limits[1]} value={text}
        data-plan-field="" aria-invalid={!valid || undefined}
        onFocus={() => { focused.current = true; }}
        onBlur={() => { focused.current = false; setText(fmt(value)); onBlur(); }}
        onChange={(e) => {
          setText(e.target.value);
          const v = Number(e.target.value.replace(",", "."));
          if (e.target.value.trim() !== "" && Number.isFinite(v) && v >= limits[0] && v <= limits[1]) onValue(Math.round(v * 1000) / 1000);
        }} />
    </label>
  );
}
