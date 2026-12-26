import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, useApi } from "../api";
import { useApp } from "../app-context";
import { ItemPicker } from "../components/ItemPicker";
import { NameDrawing, TemplatePicker, type Drawing } from "../components/PlanAdd";
import { LostBar, LostList, MoveThingDialog } from "../components/PlanMove";
import { PlaceSheet } from "../components/PlaceSheet";
import { findSelection, groupOf, PlanInspector } from "../components/PlanInspector";
import { PlanSvg, type Drafts } from "../components/PlanSvg";
import { Async, Button, Chip, IconButton, Segmented, Skeleton } from "../components/ui";
import { pct } from "../format";
import { mapOrder } from "../lib/lost";
import { sightingDone } from "../lib/copy";
import { lostCounts, placeLabel, thingsAt, type CarriedThing, type LostMetric } from "../lib/planMove";
import { bigEnough, roomFor, type DrawKind, type Rect } from "../lib/planDraw";
import { emptyStack, moveBoxes, planProblems, record, redoStep, undoStep, type EditStack } from "../lib/planEdit";
import { parseHash, pushedHere, pushParam, replaceParam, setParam, useTitle } from "../lib/route";
import { isTypingTarget } from "../lib/shortcuts";
import { undoCommit } from "../lib/undo";
import type { Box, Item, LostPlaces, Plan, PlanPlacesAdded, PlanSaved, PlanWarning } from "../types";

/** The map is the 2D floor plan (spec 048 retired the 3D view and the photo map). Old links with
 * `?tab=3d` or `?tab=photos` open the plan. */
export function MapPage({ params }: { params: URLSearchParams }) {
  useTitle("Map");
  const [item, setItemState] = useState(params.get("item") ?? "");
  const setItem = (i: string) => { setItemState(i); setParam("item", i || null); };
  const plan = useApi<Plan>(`/api/plan${item ? `?item=${encodeURIComponent(item)}` : ""}`, ["places", "items"]);
  const items = useApi<Item[]>("/api/items", ["items"]);
  // The open place is in the address (?place=), so Back closes the sheet and a link opens it (spec 031).
  const place = params.get("place");
  const openPlace = useCallback((id: string | null) => {
    if (!id) {
      if (pushedHere()) history.back();
      else replaceParam("place", null);
    } else if (!parseHash(location.hash).params.get("place")) pushParam("place", id);
    else replaceParam("place", id);
  }, []);

  return (
    <div className="page map-page">
      <header className="page-head">
        <h1>Map</h1>
      </header>
      <div className="map-toolbar">
        {/* Where's… (spec 033): a search box over your things, then the order to look in as numbered chips */}
        <div className="map-where">
          <div className="map-where-pick">
            <label htmlFor="map-where" className="field-label">Where's…</label>
            <ItemPicker id="map-where" value={item} onChange={(i) => setItem(i)} items={items.data ?? null}
              label="Show where this thing probably is" placeholder="Type a thing: keys, charger…" />
            {item && <IconButton icon="close" label="Clear: show how many things each place holds" onClick={() => setItem("")} />}
          </div>
          {plan.data?.item && plan.data.item.id === item && <MapCheck item={plan.data.item} onPlace={openPlace} />}
        </div>
      </div>
      <Async q={plan} skeleton={<Skeleton variant="answer" count={1} label="Loading the plan" />}>{(p) => (
        <PlanTab plan={p} place={place} onPlace={openPlace} startLost={params.get("layer") === "lost"} />
      )}</Async>
    </div>
  );
}

/** "Check: 1 Drawer 1 of the desk 62% → 2 Side table of the sofa 18% → …" under Where's… (spec 033): each chip opens
 * that place's sheet, and Help me find it opens lost mode. Places ruled out in the last day are left out. */
function MapCheck({ item, onPlace }: { item: NonNullable<Plan["item"]>; onPlace: (id: string) => void }) {
  const order = mapOrder(item, 4);
  const lost = <a className="btn btn-small btn-primary" href={`#/lost/${encodeURIComponent(item.id)}`}>Help me find it</a>;
  if (item.status === "never_seen") return <p className="small muted">{item.name} hasn't been seen yet, so there's nothing to show.</p>;
  if (!order.length) return <p className="map-check"><span className="muted">You ruled out every place it could be lately.</span> {lost}</p>;
  return (
    <div className="map-check" role="group" aria-label={`Where to look for ${item.name}, in order`}>
      <span className="muted">Check:</span>
      {order.map((o, i) => (
        <span key={o.location} className="map-check-step">
          {i > 0 && <span className="arrow" aria-hidden="true">→ </span>}
          <Chip onClick={() => onPlace(o.location)} title={`Open ${o.phrase}`}>
            <span className="map-check-n" aria-hidden="true">{o.n}</span>
            <span className="sr-only">{o.n}. </span>{o.phrase} <span className="muted">{pct(o.p)}</span>
          </Chip>
        </span>
      ))}
      {lost}
    </div>
  );
}

/** The sheet's heading before the place view loads: its name and how many things are in it, from the plan. */
function placeSummary(plan: Plan, id: string): { name: string; count: number | null } {
  for (const r of plan.rooms) {
    const zoneCount = (z: Plan["rooms"][number]["zones"][number]) => z.items.length + z.spots.reduce((n, s) => n + s.items.length, 0);
    if (r.id === id) return { name: r.name, count: r.items.length + r.zones.reduce((n, z) => n + zoneCount(z), 0) };
    for (const z of r.zones) {
      if (z.id === id) return { name: z.name, count: zoneCount(z) };
      const s = z.spots.find((x) => x.id === id);
      if (s) return { name: `${s.name}, ${z.name}`, count: s.items.length };
    }
  }
  const a = plan.away.find((x) => x.id === id);
  return a ? { name: a.name, count: a.items.length } : { name: "This place", count: null };
}


/** The place a refused plan save names (`parent_not_on_plan`, `outside_parent`), if any. */
function refusedPlace(e: unknown): string | null {
  const body = e instanceof ApiError ? (e.body as { place?: unknown } | null) : null;
  return typeof body?.place === "string" ? body.place : null;
}


function PlanTab({ plan, place, onPlace, startLost }: {
  plan: Plan; place: string | null; onPlace: (id: string | null) => void; startLost: boolean;
}) {
  const { changed, fail } = useApp();
  const [editing, setEditing] = useState(false);
  const [drafts, setDrafts] = useState<Drafts>({});
  const [stack, setStack] = useState<EditStack<Drafts>>(emptyStack);
  const [editSel, setEditSel] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<PlanWarning[]>([]);
  const [flash, setFlash] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  // Add to plan (spec 041): what you're drawing, the box waiting for its name, and what was just added
  const [adding, setAdding] = useState<DrawKind | null>(null);
  const [drawing, setDrawing] = useState<Drawing | null>(null);
  const [picking, setPicking] = useState(false);
  const [slip, setSlip] = useState<string | null>(null);
  const [fresh, setFresh] = useState<ReadonlySet<string>>(new Set());
  // Move things (spec 043): the open furniture, what's being carried over what, and the thing whose place you're picking
  const [moving, setMoving] = useState(false);
  const [openAt, setOpenAt] = useState<string | null>(null);
  const [carry, setCarry] = useState<{ thing: CarriedThing; over: string | null } | null>(null);
  const [picked, setPicked] = useState<CarriedThing | null>(null);
  // Lost and found (spec 043): off, or what it counts and over how many days
  const [lost, setLost] = useState(startLost);
  const [metric, setMetric] = useState<LostMetric>("found");
  const [days, setDays] = useState("90");
  const layered = lost && !plan.item && !adding && !editing && !moving;
  const found = useApi<LostPlaces>(layered ? `/api/plan/lost${days ? `?days=${days}` : ""}` : null, ["items", "places"]);
  const layer = useMemo(() => (layered && found.data ? lostCounts(plan, found.data, metric) : null), [layered, found.data, plan, metric]);
  const editor = useRef<HTMLDivElement>(null);
  const nameOf = (id: string) => plan.rooms.find((r) => r.id === id)?.name ?? id;
  const summary = place ? placeSummary(plan, place) : null;
  // Where's… (spec 033): numbered pins in the order to look, without places ruled out lately
  const pins = useMemo(() => (plan.item ? mapOrder(plan.item, 6).map((o) => ({ location: o.location, n: o.n })) : undefined), [plan.item]);

  // Every id the plan still knows: a draft for a place deleted meanwhile is dropped, not sent.
  const known = useMemo(() => new Set(plan.rooms.flatMap((r) => [r.id, ...r.zones.flatMap((z) => [z.id, ...z.spots.map((s) => s.id)])])), [plan]);
  const live = useMemo(() => Object.fromEntries(Object.entries(drafts).filter(([id]) => known.has(id))), [drafts, known]);
  const dirty = Object.keys(live).length;
  const problems = useMemo(() => (editing ? planProblems(plan, live) : []), [editing, plan, live]);
  const blocking = problems.filter((p) => p.kind === "outside");

  // The editor's undo (spec 031): a snapshot before each drag, each field session, each nudge or turn.
  const state = useRef({ drafts, stack, session: null as string | null, dragBefore: null as Drafts | null, dragRecorded: false });
  state.current.drafts = drafts;
  state.current.stack = stack;
  const remember = useCallback((before: Drafts) => setStack((st) => record(st, before)), []);
  const edit = useCallback((changes: Drafts, session?: string) => {
    const s = state.current;
    if (!session || session !== s.session) remember(s.drafts);
    s.session = session ?? null;
    setDrafts((d) => ({ ...d, ...changes }));
  }, [remember]);
  const undo = useCallback(() => {
    const s = state.current;
    const r = undoStep(s.stack, s.drafts);
    if (!r) return;
    s.session = null;
    setStack(r.stack);
    setDrafts(r.value);
  }, []);
  const redo = useCallback(() => {
    const s = state.current;
    const r = redoStep(s.stack, s.drafts);
    if (!r) return;
    s.session = null;
    setStack(r.stack);
    setDrafts(r.value);
  }, []);

  useEffect(() => {
    if (!flash) return;
    const t = window.setTimeout(() => setFlash(null), 2600);
    return () => window.clearTimeout(t);
  }, [flash]);

  useEffect(() => {
    if (!fresh.size) return;
    const t = window.setTimeout(() => setFresh(new Set()), 3000);
    return () => window.clearTimeout(t);
  }, [fresh]);

  useEffect(() => {
    if (!adding && !moving) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !document.querySelector("dialog[open]") && !isTypingTarget(e.target as HTMLElement | null)) { setAdding(null); setMoving(false); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [adding, moving]);

  function startAdding() {
    onPlace(null);
    setSlip(null);
    setAdding(plan.rooms.length ? adding ?? "zone" : "room");
  }

  function startMoving() {
    setOpenAt(place ?? null);
    onPlace(null);
    setMoving(true);
  }

  function showLost(on: boolean) {
    setLost(on);
    setParam("layer", on ? "lost" : null);
  }

  /** A drop, or a place picked from the list: one ordinary sighting, like Log's "Where is it now?". */
  async function move(thing: CarriedThing, to: string): Promise<boolean> {
    try {
      const r = await api.post<{ commit: string | null }>("/api/sightings", { item: thing.id, location: to, source: "placed" });
      changed(sightingDone(thing.name, placeLabel(plan, to)), { scopes: ["items", "places"], undo: undoCommit(r.commit, ["items", "places"]) });
      return true;
    } catch (e) {
      fail(e, () => move(thing, to));
      return false;
    }
  }

  function onDrawn(rect: Rect) {
    if (!adding) return;
    const hit = adding === "zone" ? roomFor(plan, rect) : null;
    if (adding === "zone" && !hit) { setSlip("Draw furniture inside a room."); return; }
    const box = hit?.rect ?? rect;
    if (!bigEnough(box, adding)) { setSlip(adding === "room" ? "That's too small for a room. Drag from corner to corner." : "That's too small. Drag from corner to corner."); return; }
    setSlip(null);
    setDrawing({ kind: adding, rect: box, room: hit?.room ?? null });
  }

  function added(res: PlanPlacesAdded) {
    setDrawing(null);
    setPicking(false);
    setWarnings(res.warnings);
    setFresh(new Set(res.created.map((c) => c.id)));
    const first = res.created[0];
    const name = res.created.filter((c) => c.kind === first.kind).length === 1 ? first.name : res.label;
    changed(`Added ${name}${res.spots ? ` with ${res.spots} ${res.spots === 1 ? "spot" : "spots"}` : ""}`,
      { scopes: ["places"], undo: undoCommit(res.commit, ["places"]) });
  }

  // Keys while editing: ⌘/Ctrl+Z and Shift+⌘/Ctrl+Z (or Ctrl+Y) step through unsaved edits, before the app's own
  // Undo (which takes back the last saved change) hears them; arrows nudge the selected box.
  useEffect(() => {
    if (!editing) return;
    const onKey = (e: KeyboardEvent) => {
      if (document.querySelector("dialog[open]")) return;
      const t = e.target as HTMLElement | null;
      const typing = isTypingTarget(t);
      const planField = !!t?.hasAttribute?.("data-plan-field");
      const key = e.key.toLowerCase();
      if ((e.metaKey || e.ctrlKey) && !e.altKey && (key === "z" || key === "y")) {
        if (typing && !planField) return;                         // the name field keeps the browser's undo
        e.preventDefault();
        e.stopImmediatePropagation();
        if (key === "y" || e.shiftKey) redo(); else undo();
        return;
      }
      if (typing || e.metaKey || e.ctrlKey || e.altKey || !e.key.startsWith("Arrow")) return;
      if (!editSel || !(t === document.body || editor.current?.contains(t))) return;
      const sel = findSelection(plan, editSel);
      if (!sel) return;
      e.preventDefault();
      const step = e.shiftKey ? 0.5 : 0.05;
      const dx = e.key === "ArrowLeft" ? -step : e.key === "ArrowRight" ? step : 0;
      const dy = e.key === "ArrowUp" ? -step : e.key === "ArrowDown" ? step : 0;
      const s = state.current;
      if (!e.repeat) remember(s.drafts);
      s.session = null;
      setDrafts((d) => ({ ...d, ...moveBoxes(groupOf(sel, d), dx, dy, false) }));
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [editing, editSel, plan, undo, redo, remember]);

  function show(id: string) {
    if (!editing) onPlace(id);
    else setEditSel(id);
    setFlash(id);
  }

  function stopEditing() {
    setDrafts({});
    setStack(emptyStack());
    setEditSel(null);
    setEditing(false);
  }

  async function save(all: boolean) {
    const places: Record<string, Box> = { ...live };
    for (const r of plan.rooms) {
      // Furniture moved inside a room that is still only suggested: save the room's suggested box
      // too, or the server can't place the furniture (spec 040, B-19).
      const touched = r.zones.some((z) => live[z.id] || z.spots.some((s) => live[s.id]));
      if (r.proposed && !places[r.id] && (all || touched)) places[r.id] = r.geometry;
      if (all) for (const z of r.zones) if (z.proposed && !places[z.id]) places[z.id] = z.geometry;
    }
    setSaving(true);
    try {
      const res = await api.put<PlanSaved>("/api/plan", { places });
      stopEditing();
      setWarnings(res.warnings ?? []);
      changed(res.changed ? `Saved the plan (${res.changed} place${res.changed > 1 ? "s" : ""}) as one change` : "Nothing changed on the plan", { scopes: ["places"] });
    } catch (e) {
      const id = refusedPlace(e);
      if (id) show(id);
      fail(e);
    } finally {
      setSaving(false);
    }
  }

  const hint = moving ? "Tap furniture to see what's on it, then drag a thing to its new place. Or tap the thing and pick from a list."
    : adding ? slip ?? (adding === "room"
    ? "Drag from one corner of the room to the other. It snaps to the walls you've drawn."
    : "Drag inside a room, from one corner of the furniture to the other. It snaps to walls and other furniture.")
    : plan.rooms.length === 0 ? "Nothing's on the plan yet. Draw your first room, or start from a template."
    : editing
    ? "Tap a box to select it. Drag it to move it, drag its handles to resize it. Snaps to 5 cm."
    : plan.unsaved ? `${plan.unsaved} places aren't drawn yet, so they're shown in a suggested spot (dashed).`
    : "Tap a room to zoom in, then a piece of furniture to open it.";

  return (
    <div className={place && !editing ? "map-with-place has-place" : "map-with-place"}>
    <section className="panel plan-panel">
      <div className="row between">
        <p className={`plan-hint small ${slip && adding ? "" : "muted"} ${lost && !moving && !adding && !editing ? "spare" : ""}`} role={adding ? "status" : undefined}>{hint}</p>
        <div className={editing || adding || moving ? "row" : "plan-actions"}>
          {!editing && !adding && !moving && !plan.item && plan.rooms.length > 0 && (
            <Chip pressed={lost} onClick={() => showLost(!lost)}>Lost and found</Chip>
          )}
          {!editing && !adding && !moving && plan.unsaved > 0 && <Button size="sm" onClick={() => save(true)}>Keep suggested layout</Button>}
          {editing ? (
            <>
              <Button size="sm" variant="ghost" onClick={stopEditing}>Discard</Button>
              <Button size="sm" variant="primary" busy={saving} disabled={!dirty || blocking.length > 0}
                hint={blocking.length ? "Move it back inside its room first" : undefined}
                onClick={() => save(false)}>{dirty ? `Save ${dirty} ${dirty === 1 ? "change" : "changes"}` : "Save"}</Button>
            </>
          ) : moving ? <Button size="sm" variant="primary" onClick={() => setMoving(false)}>Done</Button> : !adding && (
            <>
              {plan.rooms.length > 0 && <Button size="sm" icon="arrow" onClick={startMoving}>Move things</Button>}
              <Button size="sm" icon="plus" onClick={startAdding}>Add to plan</Button>
              {plan.rooms.length > 0 && <Button size="sm" icon="edit" onClick={() => { setEditing(true); onPlace(null); }}>Edit layout</Button>}
            </>
          )}
        </div>
      </div>
      {layered && <LostBar metric={metric} onMetric={setMetric} days={days} onDays={setDays} />}
      {adding && (
        <div className="plan-bar" role="group" aria-label="Add to the plan">
          <Segmented options={[{ id: "room", label: "Room" }, { id: "zone", label: "Furniture" }]} value={adding} label="What to draw"
            onChange={(k) => { setAdding(k); setSlip(null); }} />
          <Button size="sm" icon="box" onClick={() => setPicking(true)}>Templates</Button>
          <Button size="sm" variant="primary" className="push" onClick={() => setAdding(null)}>Done</Button>
        </div>
      )}
      <div className={editing ? "plan-editor editing" : "plan-editor"} ref={editor}>
        <div className="plan-wrap">
          <PlanSvg plan={plan} mode={editing ? "edit" : adding ? "draw" : moving ? "move" : "view"} drafts={live}
            layer={layer} onDrop={(t, to) => void move(t, to)} onPickPlace={setPicked} onCarry={setCarry}
            drawKind={adding ?? undefined} onDrawn={onDrawn} drawn={drawing?.rect ?? null} fresh={fresh}
            selected={editing ? editSel : moving ? openAt : place} flash={flash} searchOrder={adding || moving ? undefined : pins} current={pins?.[0]?.location ?? null}
            onSelect={editing ? setEditSel : moving ? (id) => setOpenAt((o) => (o === id ? null : id)) : (id) => onPlace(id === place ? null : id)}
            onDragStart={() => { state.current.dragBefore = state.current.drafts; state.current.dragRecorded = false; }}
            onDragEnd={() => { state.current.dragBefore = null; }}
            onDraft={(d) => {
              const s = state.current;
              if (s.dragBefore && !s.dragRecorded) { remember(s.dragBefore); s.dragRecorded = true; s.session = null; }
              setDrafts((prev) => ({ ...prev, ...d }));
            }} />
          {moving && (
            <p className={carry ? "plan-status" : "sr-only"} role="status">
              {carry ? `${carry.thing.name} → ${carry.over ? placeLabel(plan, carry.over) : "nowhere: let go to leave it"}` : ""}
            </p>
          )}
        </div>
        {editing && (
          <PlanInspector plan={plan} selected={editSel} drafts={live} problems={problems}
            onEdit={edit} onEndSession={() => { state.current.session = null; }} onSelect={setEditSel}
            onDeleted={(id) => { setDrafts(({ [id]: _gone, ...rest }) => rest); setEditSel(null); }}
            onDuplicated={(id, b) => { edit({ [id]: b }); setEditSel(id); }}
            canUndo={stack.past.length > 0} canRedo={stack.future.length > 0} onUndo={undo} onRedo={redo} />
        )}
      </div>
      {editing && problems.length > 0 && (
        <div className="callout warn plan-notes" role="status">
          <ul>{problems.map((p) => <li key={`${p.id}-${p.kind}-${p.other}`}>{p.text}</li>)}</ul>
        </div>
      )}
      {!editing && warnings.length > 0 && (
        <div className="callout warn plan-notes" role="status">
          <ul>{warnings.map((w) => <li key={`${w.place}-${w.overlaps}`}>{w.detail}</li>)}</ul>
          <p className="small">If that's one L-shaped room, leave it. Otherwise press Edit layout and drag them apart.</p>
          <div className="row">
            {warnings.map((w) => (
              <Button key={`${w.place}-${w.overlaps}`} size="sm" onClick={() => show(w.place)}>Show {nameOf(w.place)}</Button>
            ))}
            <Button size="sm" variant="ghost" onClick={() => setWarnings([])}>Dismiss</Button>
          </div>
        </div>
      )}
      {layered && found.data && <LostList lost={found.data} metric={metric} onPlace={onPlace} />}
      {layered && found.error && <p className="callout warn" role="alert">The searches didn't load. {found.error.detail}</p>}
      <MoveThingDialog thing={picked} onClose={() => setPicked(null)} onMove={move} />
      <NameDrawing drawing={drawing} onClose={() => setDrawing(null)} onSaved={added} />
      <TemplatePicker open={picking} plan={plan} near={place} onClose={() => setPicking(false)} onSaved={added} />
      {plan.away.length > 0 && (
        <div className="away-strip">
          <span className="eyebrow">Away from home</span>
          {plan.away.map((a) => (
            <span key={a.id} data-drop={moving && a.id !== "elsewhere" ? a.id : undefined} className={carry?.over === a.id ? "over" : undefined}>
              <Chip dashed tone={plan.item && a.heat >= 0.15 ? "pin" : undefined} pressed={(moving ? openAt : place) === a.id}
                onClick={editing ? undefined : moving ? () => setOpenAt((o) => (o === a.id ? null : a.id)) : () => onPlace(a.id === place ? null : a.id)}>
                {a.name}{plan.item ? ` ${Math.round(a.heat * 100)}%` : layer ? (layer.get(a.id) ? ` · ${layer.get(a.id)}` : "") : a.items.length ? ` · ${a.items.length}` : ""}
              </Chip>
            </span>
          ))}
        </div>
      )}
      {moving && openAt && plan.away.some((a) => a.id === openAt) && (
        <div className="chips" role="group" aria-label={`In ${placeLabel(plan, openAt)}`}>
          {thingsAt(plan, openAt).map((t) => <Chip key={t.id} onClick={() => setPicked(t)} title={`Move ${t.name}`}>{t.name}</Chip>)}
          {!thingsAt(plan, openAt).length && <span className="muted small">Nothing in {placeLabel(plan, openAt)}.</span>}
        </div>
      )}
    </section>
    {place && !editing && summary && <PlaceSheet id={place} name={summary.name} count={summary.count} onOpen={onPlace} onClose={() => onPlace(null)} />}
    </div>
  );
}
