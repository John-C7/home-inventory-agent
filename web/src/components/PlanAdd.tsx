import { useEffect, useId, useState, type FormEvent } from "react";
import { api, ApiError, errorText } from "../api";
import { freeWall, besideHome, sizeText, type DrawKind, type Rect } from "../lib/planDraw";
import {
  drawnRows, FURNITURE, furnitureRows, HOMES, homeRows, ROOMS, roomRows, type PlaceRow,
} from "../lib/planTemplates";
import { splitNames } from "../lib/setup";
import type { Box, Plan, PlanPlacesAdded, PlanRoom } from "../types";
import { Button, Chip, Dialog, Segmented } from "./ui";

/** What was just drawn, waiting for a name. `room` is where a piece of furniture was drawn. */
export interface Drawing { kind: DrawKind; rect: Rect; room: PlanRoom | null }

export const savePlaces = (label: string, places: PlaceRow[]) => api.post<PlanPlacesAdded>("/api/plan/places", { label, places });

const NAMES: Record<DrawKind, string[]> = {
  room: ["Bedroom", "Living room", "Kitchen", "Bathroom", "Hall", "Study"],
  zone: ["Desk", "Wardrobe", "Shelf", "Table", "Cupboard", "Sofa"],
};
const SPOTS = [
  { label: "3 shelves", text: "Top shelf, Middle shelf, Bottom shelf" },
  { label: "2 drawers", text: "Drawer 1, Drawer 2" },
  { label: "3 drawers", text: "Drawer 1, Drawer 2, Drawer 3" },
];

/** "What is it?" after drawing a box (spec 041): a name, and for furniture the spots on it. Closing without saving
 * drops the drawing. */
export function NameDrawing({ drawing, onClose, onSaved }: {
  drawing: Drawing | null; onClose: () => void; onSaved: (res: PlanPlacesAdded) => void;
}) {
  const [name, setName] = useState("");
  const [spots, setSpots] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const nameId = useId(), spotsId = useId();
  useEffect(() => { setName(""); setSpots(""); setProblem(null); }, [drawing]);
  if (!drawing) return <Dialog open={false} title="" onClose={onClose}>{null}</Dialog>;
  const { kind, rect, room } = drawing;

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    setProblem(null);
    try {
      onSaved(await savePlaces(name.trim(), drawnRows(kind, name.trim(), rect, room?.id ?? null, kind === "zone" ? splitNames(spots) : [])));
    } catch (err) {
      setProblem(err instanceof ApiError ? err.detail : errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open title={kind === "room" ? "What room is it?" : "What is it?"} onClose={onClose}
      lead={`${sizeText(rect)}${room ? `, in ${room.name}` : ""}`}>
      <form className="form" onSubmit={save}>
        <label className="field" htmlFor={nameId}>
          <span>Name</span>
          <input id={nameId} className="input" data-autofocus maxLength={60} autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <div className="chips" role="group" aria-label="Usual names">
          {NAMES[kind].map((n) => <Chip key={n} pressed={name === n} onClick={() => setName(n)}>{n}</Chip>)}
        </div>
        {kind === "zone" && (
          <>
            <label className="field" htmlFor={spotsId}>
              <span>Shelves, drawers or spots on it <em>(optional)</em></span>
              <input id={spotsId} className="input" autoComplete="off" value={spots} placeholder="Top shelf, Drawer 1" onChange={(e) => setSpots(e.target.value)} />
            </label>
            <div className="chips" role="group" aria-label="Usual spots">
              {SPOTS.map((s) => <Chip key={s.label} pressed={spots === s.text} onClick={() => setSpots(spots === s.text ? "" : s.text)}>{s.label}</Chip>)}
            </div>
          </>
        )}
        {problem && <p className="callout warn" role="alert">{problem}</p>}
        <div className="form-actions">
          <Button variant="ghost" onClick={onClose}>Discard</Button>
          <Button type="submit" variant="primary" busy={busy} disabled={!name.trim()} hint="Type or pick a name">Add it</Button>
        </div>
      </form>
    </Dialog>
  );
}

type Tab = "zone" | "room" | "home";

/** Ready-made furniture, rooms and homes (spec 041). One press adds one, spots included, in the first free place: the
 * way to fill the plan without drawing. */
export function TemplatePicker({ open, plan, near, onClose, onSaved }: {
  open: boolean; plan: Plan;
  /** the room to start with (the one that's open on the map) */
  near?: string | null;
  onClose: () => void; onSaved: (res: PlanPlacesAdded) => void;
}) {
  const empty = plan.rooms.length === 0;
  const [tab, setTab] = useState<Tab>("zone");
  const [roomId, setRoomId] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const roomField = useId();
  useEffect(() => {
    if (!open) return;
    setTab(empty ? "home" : "zone");
    setRoomId((near && plan.rooms.some((r) => r.id === near) ? near : plan.rooms[0]?.id) ?? "");
    setProblem(null);
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const room = plan.rooms.find((r) => r.id === roomId);

  async function add(id: string, label: string, rows: PlaceRow[]) {
    if (busy) return;
    setBusy(id);
    setProblem(null);
    try {
      onSaved(await savePlaces(label, rows));
    } catch (e) {
      setProblem(e instanceof ApiError ? e.detail : errorText(e));
    } finally {
      setBusy(null);
    }
  }

  function addFurniture(id: string) {
    const t = FURNITURE.find((f) => f.id === id)!;
    if (!room) return;
    const at = freeWall(room.geometry, room.zones.map((z) => z.geometry), t.w, t.d);
    if (!at) {
      setProblem(`There's no free wall in ${room.name} for ${t.name} (${t.w.toFixed(2)} × ${t.d.toFixed(2)} m). Make the room bigger, or draw it smaller.`);
      return;
    }
    void add(id, t.name, furnitureRows(t, at, room.id));
  }

  const options: { id: Tab; label: string }[] = [{ id: "zone", label: "Furniture" }, { id: "room", label: "Rooms" }, ...(empty ? [{ id: "home" as const, label: "Homes" }] : [])];
  return (
    <Dialog open={open} wide title="Add from a template" onClose={onClose}
      lead="One press adds it with its spots. You can move, resize and rename everything afterwards.">
      <Segmented options={options} value={tab} onChange={setTab} label="What to add" />
      {tab === "zone" && (plan.rooms.length ? (
        <label className="field inline" htmlFor={roomField}>
          <span>In</span>
          <select id={roomField} className="select" value={roomId} onChange={(e) => { setRoomId(e.target.value); setProblem(null); }}>
            {plan.rooms.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </select>
        </label>
      ) : <p className="callout">Add a room first: furniture goes inside one.</p>)}
      {problem && <p className="callout warn" role="alert">{problem}</p>}
      <ul className="template-grid">
        {tab === "zone" && room && FURNITURE.map((t) => (
          <li key={t.id}><Card title={t.title} size={`${t.w.toFixed(2)} × ${t.d.toFixed(2)} m`} disabled={busy !== null} onClick={() => addFurniture(t.id)}
            art={<FrontArt rows={furnitureRows(t, { x: 0, y: 0 }, "room")} />} /></li>
        ))}
        {tab === "room" && ROOMS.map((t) => (
          <li key={t.id}><Card title={t.name} size={`${t.w.toFixed(1)} × ${t.d.toFixed(1)} m, ${t.furniture.length === 1 ? "1 piece" : `${t.furniture.length} pieces`} of furniture`}
            disabled={busy !== null} onClick={() => void add(t.id, t.name, roomRows(t, besideHome(plan)))} art={<TopArt rows={roomRows(t, { x: 0, y: 0 })} />} /></li>
        ))}
        {tab === "home" && HOMES.map((t) => (
          <li key={t.id}><Card title={t.name} size={`${t.rooms.length} rooms`} disabled={busy !== null}
            onClick={() => void add(t.id, t.name, homeRows(t, { x: 0, y: 0 }))} art={<TopArt rows={homeRows(t, { x: 0, y: 0 })} />} /></li>
        ))}
      </ul>
    </Dialog>
  );
}

function Card({ title, size, art, disabled, onClick }: { title: string; size: string; art: React.ReactNode; disabled: boolean; onClick: () => void }) {
  return (
    <button type="button" className="template-card" disabled={disabled} onClick={onClick}>
      {art}<span className="name">{title}</span><span className="size">{size}</span>
    </button>
  );
}

const frame = (x0: number, y0: number, w: number, h: number) => { const p = Math.max(w, h) * 0.04; return `${x0 - p} ${y0 - p} ${w + 2 * p} ${h + 2 * p}`; };
const boxesOf = (rows: PlaceRow[], kind: PlaceRow["kind"]) => rows.filter((r) => r.kind === kind && r.geometry).map((r) => r.geometry as Box);

/** Furniture seen from the front: its outline and its spots at their heights. */
function FrontArt({ rows }: { rows: PlaceRow[] }) {
  const [b] = boxesOf(rows, "zone");
  const top = b.z + b.h;
  return (
    <svg className="template-art" viewBox={frame(0, 0, b.w, b.h)} aria-hidden="true">
      <rect x={0} y={0} width={b.w} height={b.h} className="body" />
      {boxesOf(rows, "spot").map((s, i) => <rect key={i} x={s.x} y={top - s.z - s.h} width={s.w} height={s.h} className="part" />)}
    </svg>
  );
}

/** Rooms seen from above, with their furniture. */
function TopArt({ rows }: { rows: PlaceRow[] }) {
  const rooms = boxesOf(rows, "room");
  const w = Math.max(...rooms.map((r) => r.x + r.w)), d = Math.max(...rooms.map((r) => r.y + r.d));
  return (
    <svg className="template-art" viewBox={frame(0, 0, w, d)} aria-hidden="true">
      {rooms.map((r, i) => <rect key={i} x={r.x} y={r.y} width={r.w} height={r.d} className="floor" />)}
      {boxesOf(rows, "zone").map((z, i) => <rect key={i} x={z.x} y={z.y} width={z.w} height={z.d} className="part" />)}
    </svg>
  );
}
