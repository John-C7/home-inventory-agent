import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  between, clampView, fitView, HANDLES, handlePoint, moveBoxes, panBy, pinchView, planProblems, pxPerMetre,
  resizeBox, toMetres as viewToMetres, viewBoxOf, withAspect, zoomAt, type Handle, type View,
} from "../lib/planEdit";
import { rubberBand, sizeText, snapLines, snapPoint, type DrawKind, type Rect, type Snapped } from "../lib/planDraw";
import type { Box, Plan, PlanRoom } from "../types";
import { Button, heatStep } from "./ui";

/** The 2D floor plan (spec 014, made usable on a phone in 031). One SVG unit is one metre: x right, y down.

Modes:
- view: rooms and furniture shaded by the selected item's probability, with item counts. Tap a room to zoom
  to it and open it, tap furniture to open it. Pinch, Ctrl/⌘ + scroll or +/− zoom; a drag pans once zoomed.
- edit: tap a box to select it, drag it to move it (a room carries its furniture), drag one of its 8 handles
  to resize. 5 cm snap. A box over another one, or sticking out of its room, is outlined red.
- draw (spec 041): drag anywhere to draw a room or a piece of furniture. Corners snap to walls and furniture within
  a finger's width, else to 5 cm. Two fingers still zoom and pan.

Text, handles and hit areas are sized in screen pixels, so they stay readable and tappable at any zoom.
*/
export type Drafts = Record<string, Box>;

const PAD = 0.45;
/** room to draw a new room beside the ones there are */
const DRAW_PAD = 2.5;
const SNAP_PX = 10;
const ROOM_PX = 14, ZONE_PX = 12, COUNT_PX = 11, HIT_PX = 44, HANDLE_PX = 12, TAP_SLOP = 6;
const reducedMotion = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
type Zone = PlanRoom["zones"][number];
type Drag = { id: string; kind: "move" | "resize"; handle?: Handle; start: { x: number; y: number }; boxes: Drafts };
type Gesture =
  | { kind: "draw"; a: Snapped; sx: number; sy: number; moved: boolean; pointer: number }
  | { kind: "pan"; start: View; sx: number; sy: number; moved: boolean; pointer: number }
  | { kind: "pinch"; start: View; ids: [number, number]; a0: { x: number; y: number }; b0: { x: number; y: number } };

const CURSOR: Record<Handle, string> = { nw: "nwse-resize", se: "nwse-resize", ne: "nesw-resize", sw: "nesw-resize",
  n: "ns-resize", s: "ns-resize", e: "ew-resize", w: "ew-resize" };

export function PlanSvg({ plan, mode = "view", drafts = {}, onDraft, onDragStart, onDragEnd, focusRoom,
  onSelect, selected, flash, searchOrder, current, drawKind = "room", onDrawn, drawn, fresh }: {
  plan: Plan;
  mode?: "view" | "edit" | "draw";
  drafts?: Drafts;
  onDraft?: (changes: Drafts) => void;
  /** a drag of a box or a handle is about to change drafts / has finished (the editor's undo, spec 031) */
  onDragStart?: () => void;
  onDragEnd?: () => void;
  focusRoom?: string;
  /** view mode: open a place; edit mode: select a box for the inspector */
  onSelect?: (id: string) => void;
  selected?: string | null;
  /** a place to draw attention to, e.g. the one a refused save names (spec 040, B-19); the plan zooms to it */
  flash?: string | null;
  /** spec 033: the places to look, numbered, as pins on their furniture. With it, `current` (not the locator's top
   * guess, which may be a place you just ruled out) gets the outline. */
  searchOrder?: { location: string; n: number }[];
  current?: string | null;
  /** draw mode: what's being drawn, and what to do with the finished box (metres, snapped) */
  drawKind?: DrawKind;
  onDrawn?: (rect: Rect) => void;
  /** a finished box that's still being named: it stays on the plan */
  drawn?: Rect | null;
  /** places that were just added, outlined for a moment */
  fresh?: ReadonlySet<string>;
}) {
  const svg = useRef<SVGSVGElement>(null);
  const drag = useRef<Drag | null>(null);
  const zoomable = !focusRoom;

  const box = useCallback((id: string, g: Box) => drafts[id] ?? g, [drafts]);
  const suggested = (r: PlanRoom) => r.proposed && !drafts[r.id];
  // Suggested rooms are drawn first, so a room you drew is always on top of one (spec 040, B-17).
  const rooms = (focusRoom ? plan.rooms.filter((r) => r.id === focusRoom) : plan.rooms)
    .map((r, i) => ({ r, i })).sort((a, b) => Number(suggested(b.r)) - Number(suggested(a.r)) || a.i - b.i).map((x) => x.r);
  const frame = focusRoom && rooms[0] ? box(rooms[0].id, rooms[0].geometry)
    : { x: plan.bounds.x0, y: plan.bounds.y0, w: plan.bounds.x1 - plan.bounds.x0, d: plan.bounds.y1 - plan.bounds.y0 };

  // ── the view: a viewBox in metres at the element's aspect ─────────────────
  const [size, setSize] = useState({ w: 0, h: 0 });
  useLayoutEffect(() => {
    const el = svg.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const measure = () => {
      const r = el.getBoundingClientRect();
      setSize((s) => (Math.abs(s.w - r.width) < 0.5 && Math.abs(s.h - r.height) < 0.5 ? s : { w: r.width, h: r.height }));
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const aspect = zoomable && size.w > 0 && size.h > 0 ? size.w / size.h : NaN;
  const pad = mode === "draw" && drawKind === "room" ? DRAW_PAD : PAD;
  const home = useMemo(() => fitView({ x: frame.x, y: frame.y, w: frame.w, d: frame.d }, pad, aspect),
    [frame.x, frame.y, frame.w, frame.d, pad, aspect]);
  const [view, setView] = useState<View | null>(null);
  const shown = view && zoomable ? (Number.isFinite(aspect) && Math.abs(view.w / view.h - aspect) > 1e-3 ? withAspect(view, aspect) : view) : home;
  const zoomed = !!view && shown.w < home.w - 1e-6;
  // pixels per metre; before the first measurement, the old size rule (a label about 1/40 of the home)
  const k = size.w > 0 ? pxPerMetre(shown, size.w, size.h) : ROOM_PX / Math.min(0.24, Math.max(0.11, frame.w / 40));
  const m = (px: number) => px / k;

  const live = useRef({ shown, home, size, k });
  live.current = { shown, home, size, k };
  const anim = useRef(0);
  const stopGlide = () => { cancelAnimationFrame(anim.current); anim.current = 0; };
  const settle = useCallback((v: View | null) => {
    const { home: h } = live.current;
    if (!v) return null;
    const c = clampView(v, h);
    return c.w >= h.w - 1e-6 ? null : c;
  }, []);
  const glideTo = useCallback((target: View | null) => {
    stopGlide();
    const from = live.current.shown;
    const to = target ?? live.current.home;
    if (reducedMotion()) { setView(settle(target)); return; }
    const t0 = performance.now();
    const step = (t: number) => {
      const f = Math.min(1, (t - t0) / 260);
      if (f >= 1) { setView(settle(target)); anim.current = 0; return; }
      setView(between(from, to, f));
      anim.current = requestAnimationFrame(step);
    };
    anim.current = requestAnimationFrame(step);
  }, [settle]);
  useEffect(() => stopGlide, []);

  const roomOf = useCallback((id: string): PlanRoom | undefined => plan.rooms.find((r) => r.id === id
    || r.zones.some((z) => z.id === id || z.spots.some((s) => s.id === id))), [plan.rooms]);
  const zoomToPlace = useCallback((id: string) => {
    const room = roomOf(id);
    if (!room || !zoomable) return;
    const g = box(room.id, room.geometry);
    glideTo(clampView(fitView(g, 0.6, Number.isFinite(aspect) ? aspect : g.w / g.d), live.current.home));
  }, [roomOf, zoomable, box, glideTo, aspect]);

  // A refused save, or a warning's "Show", zooms to the place it names. A link with ?place= does too, once
  // the plan knows its size.
  useEffect(() => { if (flash) zoomToPlace(flash); }, [flash]); // eslint-disable-line react-hooks/exhaustive-deps
  const zoomedFirst = useRef(false);
  useEffect(() => {
    if (zoomedFirst.current || !size.w) return;
    zoomedFirst.current = true;
    if (selected && mode === "view") zoomToPlace(selected);
  }, [size.w]); // eslint-disable-line react-hooks/exhaustive-deps

  // Ctrl/⌘ + scroll, and a trackpad pinch (which arrives as Ctrl + wheel), zoom about the pointer. A plain
  // scroll still scrolls the page.
  useEffect(() => {
    const el = svg.current;
    if (!el || !zoomable) return;
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      stopGlide();
      const r = el.getBoundingClientRect();
      const { shown: v } = live.current;
      const p = viewToMetres(v, r.width, r.height, e.clientX - r.left, e.clientY - r.top);
      const delta = Math.max(-60, Math.min(60, e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY));
      setView(settle(zoomAt(v, Math.exp(-delta * 0.01), p)));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [zoomable, settle]);

  const zoomBy = (factor: number) => {
    const v = live.current.shown;
    glideTo(settle(zoomAt(v, factor, { x: v.x + v.w / 2, y: v.y + v.h / 2 })));
  };

  // ── pointers: pinch, pan, box drags, poses ────────────────────────────────
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const gesture = useRef<Gesture | null>(null);
  const swallowClick = useRef(false);
  const [band, setBand] = useState<{ rect: Rect; lines: Snapped["lines"] } | null>(null);
  const targets = useMemo(() => (mode === "draw" ? snapLines(plan, drawKind) : []), [mode, plan, drawKind]);
  useEffect(() => { if (mode !== "draw") { setBand(null); gesture.current = null; } }, [mode]);
  // Esc drops the box you're drawing (a second Esc leaves draw mode, on the map).
  useEffect(() => {
    if (!band) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      e.stopImmediatePropagation();
      gesture.current = null;
      setBand(null);
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [band]);

  function rel(e: React.PointerEvent): { x: number; y: number } {
    const r = svg.current!.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  function toMetres(e: React.PointerEvent): { x: number; y: number } {
    const el = svg.current!;
    const pt = el.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const p = pt.matrixTransform(el.getScreenCTM()!.inverse());
    return { x: p.x, y: p.y };
  }

  function endDrag() {
    if (drag.current) {
      drag.current = null;
      onDragEnd?.();
    }
  }

  function startDrag(e: React.PointerEvent, room: PlanRoom, id: string, kind: "move" | "resize", handle?: Handle) {
    if (mode !== "edit" || e.button > 0) return;
    e.stopPropagation();
    if (pointers.current.size > 1) return;                // the second finger of a pinch
    onSelect?.(id);
    (e.target as Element).setPointerCapture?.(e.pointerId);
    const boxes: Drafts = {};
    const withSpots = (z: Zone) => {
      boxes[z.id] = box(z.id, z.geometry);
      for (const s of z.spots) if (s.geometry || drafts[s.id]) boxes[s.id] = box(s.id, s.geometry!);
    };
    if (id === room.id) {
      boxes[room.id] = box(room.id, room.geometry);
      if (kind === "move") room.zones.forEach(withSpots);
    } else {
      const z = room.zones.find((zz) => zz.id === id)!;
      if (kind === "move") withSpots(z);
      else boxes[id] = box(id, z.geometry);
    }
    drag.current = { id, kind, handle, start: toMetres(e), boxes };
    onDragStart?.();
  }

  function onDownCapture(e: React.PointerEvent) {
    swallowClick.current = false;
    pointers.current.set(e.pointerId, rel(e));
    if (zoomable && pointers.current.size === 2) {
      const [[ia, a0], [ib, b0]] = [...pointers.current.entries()];
      stopGlide();
      endDrag();
      setBand(null);
      gesture.current = { kind: "pinch", start: live.current.shown, ids: [ia, ib], a0, b0 };
      swallowClick.current = true;
    }
  }

  function onDown(e: React.PointerEvent) {
    if (mode === "draw") {
      if (pointers.current.size !== 1 || e.button > 0) return;
      stopGlide();
      const p = rel(e);
      svg.current?.setPointerCapture?.(e.pointerId);
      gesture.current = { kind: "draw", a: snapPoint(toMetres(e), targets, m(SNAP_PX)), sx: p.x, sy: p.y, moved: false, pointer: e.pointerId };
      return;
    }
    // Reached only when no box took the pointer (in edit mode boxes do): a drag pans the plan.
    if (zoomable && pointers.current.size === 1 && e.button <= 0) {
      stopGlide();
      const p = rel(e);
      gesture.current = { kind: "pan", start: live.current.shown, sx: p.x, sy: p.y, moved: false, pointer: e.pointerId };
    }
  }

  function onMove(e: React.PointerEvent) {
    if (pointers.current.has(e.pointerId)) pointers.current.set(e.pointerId, rel(e));
    const g = gesture.current;
    const { size: sz } = live.current;
    if (g?.kind === "pinch") {
      const a1 = pointers.current.get(g.ids[0]), b1 = pointers.current.get(g.ids[1]);
      if (a1 && b1) setView(settle(pinchView(g.start, sz.w, sz.h, g.a0, g.b0, a1, b1)));
      return;
    }
    if (g?.kind === "draw" && g.pointer === e.pointerId) {
      const p = rel(e);
      if (!g.moved && Math.hypot(p.x - g.sx, p.y - g.sy) <= TAP_SLOP) return;
      g.moved = true;
      const b = snapPoint(toMetres(e), targets, m(SNAP_PX));
      setBand({ rect: rubberBand(g.a, b), lines: [...g.a.lines, ...b.lines] });
      return;
    }
    if (g?.kind === "pan" && g.pointer === e.pointerId) {
      const p = rel(e);
      const dx = p.x - g.sx, dy = p.y - g.sy;
      if (!g.moved && Math.hypot(dx, dy) > TAP_SLOP) {
        g.moved = true;
        swallowClick.current = true;
        svg.current?.setPointerCapture?.(e.pointerId);
      }
      if (g.moved) {
        const kk = pxPerMetre(g.start, sz.w, sz.h);
        setView(settle(panBy(g.start, -dx / kk, -dy / kk)));
      }
      return;
    }
    const d = drag.current;
    if (!d || !onDraft) return;
    const p = toMetres(e);
    const dx = p.x - d.start.x, dy = p.y - d.start.y;
    if (d.kind === "move") onDraft(moveBoxes(d.boxes, dx, dy));
    else onDraft({ [d.id]: resizeBox(d.boxes[d.id], d.handle ?? "se", dx, dy) });
  }

  function onUp(e: React.PointerEvent) {
    pointers.current.delete(e.pointerId);
    const g = gesture.current;
    if (g?.kind === "pinch" && pointers.current.size < 2) gesture.current = null;
    if (g?.kind === "pan" && g.pointer === e.pointerId) gesture.current = null;
    if (g?.kind === "draw" && g.pointer === e.pointerId) {
      gesture.current = null;
      if (band && e.type === "pointerup") onDrawn?.(band.rect);
      setBand(null);
    }
    endDrag();
  }

  function onClickCapture(e: React.MouseEvent) {
    if (swallowClick.current) {                          // the end of a pan or a pinch isn't a tap
      e.stopPropagation();
      e.preventDefault();
      swallowClick.current = false;
    }
  }

  // ── what to draw ──────────────────────────────────────────────────────────
  const problems = useMemo(() => (mode === "edit" ? planProblems(plan, drafts) : []), [mode, plan, drafts]);
  const flagged = new Set(problems.map((p) => p.id));
  const maxHeat = Math.max(1e-6, ...plan.rooms.flatMap((r) => r.zones.map((z) => z.heat)));
  // The outlined place: where lost mode says to look now, else the locator's first guess.
  const top = searchOrder ? current ?? undefined : plan.item?.search_order?.[0];
  const orderOf = new Map((searchOrder ?? []).map((o) => [o.location, o.n]));
  const roomFont = m(ROOM_PX), zoneFont = m(ZONE_PX);
  const textW = (text: string, font: number) => text.length * font * 0.56;
  // A zone's name goes inside it when it fits, below it when there's room to spare on screen, else only its
  // accessible name and tooltip carry it (a phone's whole-home view).
  const zoneLabel = (z: Zone, g: Box, text: string): "inside" | "below" | null => {
    if (g.d >= zoneFont * 1.3 && g.w >= textW(text, zoneFont) + m(6)) return "inside";
    return k >= 60 || zoomed || selected === z.id || focusRoom ? "below" : null;
  };
  const pct = (h: number) => `${Math.round(h * 100)}%`;
  const zoneText = (z: Zone) => `${z.name}${plan.item && z.heat > 0.005 ? ` ${pct(z.heat)}` : ""}`;
  // A name under its box that would run into another one's is left to the accessible name and tooltip, so
  // small furniture side by side ("Entry table 36%", "Shoe rack") doesn't print one word over the other. The
  // place to look now and the selected box keep theirs.
  const labelAt = new Map<string, "inside" | "below" | null>();
  {
    const all = rooms.flatMap((r) => r.zones);
    const first = (z: Zone) => (z.id === top || z.spots.some((sp) => sp.id === top) || z.id === selected ? 0 : 1);
    const below: { x: number; y: number; w: number; d: number }[] = [];
    for (const z of [...all].sort((a, b) => first(a) - first(b))) {
      const g = box(z.id, z.geometry);
      const text = zoneText(z);
      let at = zoneLabel(z, g, text);
      if (at === "below") {
        const w = textW(text, zoneFont);
        const r = { x: g.x + g.w / 2 - w / 2, y: g.y + g.d + zoneFont * 0.2, w, d: zoneFont * 1.1 };
        const hits = (o: { x: number; y: number; w: number; d: number }) =>
          Math.min(o.x + o.w, r.x + r.w) > Math.max(o.x, r.x) && Math.min(o.y + o.d, r.y + r.d) > Math.max(o.y, r.y);
        if (below.some(hits) || all.some((o) => o.id !== z.id && hits(box(o.id, o.geometry)))) at = null;
        else below.push(r);
      }
      labelAt.set(z.id, at);
    }
  }
  // A room's name sits above its top wall, or inside along the bottom wall when another room is right above.
  const labelInside = (id: string, g: Box) => !focusRoom && (rooms.some((r) => {
    if (r.id === id) return false;
    const o = box(r.id, r.geometry);
    const bottom = o.y + o.d;
    return bottom <= g.y + 0.01 && bottom > g.y - roomFont * 1.8 && o.x < g.x + g.w && o.x + o.w > g.x;
  }) || g.y - roomFont * 1.5 < home.y);
  const count = (z: Zone) => z.items.length + z.spots.reduce((n, s) => n + s.items.length, 0);
  const roomCount = (r: PlanRoom) => r.items.length + r.zones.reduce((n, z) => n + count(z), 0);
  const things = (n: number) => (n === 1 ? "1 thing" : `${n} things`);

  function activate(id: string, isRoom: boolean) {
    if (mode === "draw") return;
    // A room on a whole home shown small (a phone) only comes close: the sheet would cover the plan before you
    // could tap its furniture. Tapped again, once close, it opens (spec 031).
    if (isRoom && mode === "view" && zoomable && !zoomed && k < 45) { zoomToPlace(id); return; }
    onSelect?.(id);
    if (mode !== "view" || !zoomable) return;
    if (isRoom) zoomToPlace(id);
    else if (!zoomed && k < 45) zoomToPlace(id);       // a tiny box on a phone: bring its room close
  }
  const keyActivate = (id: string, isRoom: boolean) => (e: React.KeyboardEvent) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      activate(id, isRoom);
    }
  };
  // Tabbing to a box that's off screen brings it into view.
  const reveal = (g: Box, id: string) => {
    if (!zoomed) return;
    const v = live.current.shown;
    if (g.x < v.x || g.y < v.y || g.x + g.w > v.x + v.w || g.y + g.d > v.y + v.h) zoomToPlace(id);
  };

  const selRoom = selected ? plan.rooms.find((r) => r.id === selected) : undefined;
  const selZone = selected ? plan.rooms.flatMap((r) => r.zones.map((z) => ({ r, z }))).find((x) => x.z.id === selected) : undefined;
  const selBox = mode === "edit" ? (selRoom ? box(selRoom.id, selRoom.geometry) : selZone ? box(selZone.z.id, selZone.z.geometry) : null) : null;
  const touch = zoomable && mode === "view" && !zoomed ? "pan-y" : mode === "view" && !zoomable ? "pan-y" : "none";
  const shownBand = band ?? (drawn && mode === "draw" ? { rect: drawn, lines: [] } : null);
  const tab = mode === "draw" ? -1 : 0;                    // nothing on the plan opens while drawing
  const label = plan.item ? `Floor plan shaded by where ${plan.item.name} probably is` : "Floor plan";

  return (
    <div className={zoomable ? "plan-stage zoomable" : "plan-stage"}>
      <svg ref={svg} className={`plan-svg mode-${mode}${zoomed ? " zoomed" : ""}`} viewBox={viewBoxOf(shown)}
        role="group" aria-label={mode === "edit" ? `${label}, editing` : mode === "draw" ? `${label}, drawing` : label}
        style={{ touchAction: touch }}
        onPointerDownCapture={onDownCapture} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp}
        onPointerCancel={onUp} onClickCapture={onClickCapture}>
        <defs>
          <pattern id="grid" width="0.5" height="0.5" patternUnits="userSpaceOnUse">
            <path d="M 0.5 0 L 0 0 0 0.5" className="plan-grid" />
          </pattern>
        </defs>
        <rect x={home.x} y={home.y} width={home.w} height={home.h} fill="url(#grid)" className="plan-bg" />

        {/* rooms: the floor, then the names */}
        {rooms.map((room) => {
          const rg = box(room.id, room.geometry);
          const n = roomCount(room);
          return (
            <g key={room.id} role="button" tabIndex={tab}
              aria-label={`${room.name}${room.proposed ? ", suggested spot" : ""}${plan.item && room.heat > 0.005 ? `, ${pct(room.heat)}` : n ? `, ${things(n)}` : ""}`}
              aria-pressed={mode === "edit" ? selected === room.id : undefined}
              className={`plan-room${suggested(room) ? " proposed" : ""}${selected === room.id ? " selected" : ""}${flash === room.id ? " flash" : ""}${fresh?.has(room.id) ? " fresh" : ""}${flagged.has(room.id) ? " overlap" : ""}`}
              onKeyDown={keyActivate(room.id, true)} onFocus={() => reveal(rg, room.id)}
              onClick={() => mode !== "edit" && activate(room.id, true)}>
              <rect x={rg.x} y={rg.y} width={rg.w} height={rg.d} className="plan-room-rect"
                onPointerDown={(e) => startDrag(e, room, room.id, "move")} />
            </g>
          );
        })}
        <g className="plan-room-labels" aria-hidden="true">
          {rooms.map((room) => {
            const rg = box(room.id, room.geometry);
            const inside = labelInside(room.id, rg);
            return (
              <text key={room.id} x={rg.x + (inside ? m(8) : m(2))} y={inside ? rg.y + rg.d - m(8) : rg.y - m(6)}
                className="plan-room-label" fontSize={roomFont}>
                {room.name}{plan.item && room.heat > 0.005 ? ` · ${pct(room.heat)}` : ""}
              </text>
            );
          })}
        </g>

        {/* furniture: generous invisible hit areas first, then the boxes. Not on a whole home shown small (a
            phone): there they'd cover the rooms, and a tap on a room should bring it close first (spec 031). */}
        {(mode === "edit" || zoomed || !zoomable || k >= 45) && (
          <g className="plan-hits" aria-hidden="true">
            {rooms.flatMap((room) => room.zones.map((z) => {
              const zg = box(z.id, z.geometry);
              const hw = Math.max(zg.w, m(HIT_PX)), hd = Math.max(zg.d, m(HIT_PX));
              if (hw === zg.w && hd === zg.d) return null;
              return (
                <rect key={z.id} x={zg.x - (hw - zg.w) / 2} y={zg.y - (hd - zg.d) / 2} width={hw} height={hd} className="plan-hit"
                  onPointerDown={(e) => startDrag(e, room, z.id, "move")}
                  onClick={(e) => { e.stopPropagation(); if (mode !== "edit") activate(z.id, false); }} />
              );
            }))}
          </g>
        )}
        {rooms.map((room) => room.zones.map((z) => {
          const zg = box(z.id, z.geometry);
          const isTop = !!top && (top === z.id || z.spots.some((s) => s.id === top));
          const n = count(z);
          const stops = [z.id, ...z.spots.map((s) => s.id)].map((id) => orderOf.get(id)).filter((x): x is number => x !== undefined);
          const stopWords = searchOrder ? (isTop ? ", look here now" : stops.length ? `, stop ${stops.join(" and ")}` : "") : "";
          const step = plan.item ? heatStep(z.heat, maxHeat) : 0;
          const text = zoneText(z);
          const where = labelAt.get(z.id) ?? null;
          return (
            <g key={z.id} role="button" tabIndex={tab} data-heat={plan.item ? step : undefined}
              aria-label={`${z.name}, ${room.name}${plan.item ? `, ${pct(z.heat)}${searchOrder ? stopWords : isTop ? ", check first" : ""}` : n ? `, ${things(n)}` : ", nothing here"}`}
              aria-pressed={mode === "edit" ? selected === z.id : undefined}
              className={`plan-zone${isTop ? " top" : ""}${selected === z.id ? " selected" : ""}${z.proposed && !drafts[z.id] ? " proposed" : ""}${flash === z.id ? " flash" : ""}${fresh?.has(z.id) ? " fresh" : ""}${flagged.has(z.id) ? " overlap" : ""}`}
              onKeyDown={keyActivate(z.id, false)} onFocus={() => reveal(zg, z.id)}
              onClick={(e) => { e.stopPropagation(); if (mode !== "edit") activate(z.id, false); }}>
              <rect x={zg.x} y={zg.y} width={zg.w} height={zg.d} className="plan-zone-rect"
                onPointerDown={(e) => startDrag(e, room, z.id, "move")}>
                <title>{`${z.phrase}${plan.item ? ` · ${pct(z.heat)}` : ""}${n ? ` · ${things(n)}` : ""}`}</title>
              </rect>
              {where && (
                <text x={zg.x + zg.w / 2} y={where === "inside" ? zg.y + zg.d / 2 : zg.y + zg.d + zoneFont * 0.75}
                  className="plan-zone-label" fontSize={zoneFont} textAnchor="middle" dominantBaseline="middle">{text}</text>
              )}
              {!plan.item && mode === "view" && n > 0 && (
                <g className="plan-count" aria-hidden="true">
                  <circle cx={zg.x + zg.w} cy={zg.y} r={m(9)} />
                  <text x={zg.x + zg.w} y={zg.y} fontSize={m(COUNT_PX)} textAnchor="middle" dominantBaseline="central">{n}</text>
                </g>
              )}
            </g>
          );
        }))}

        {/* lost mode's order (spec 033): a numbered pin on each piece of furniture to look in, the current one ringed */}
        {mode === "view" && searchOrder && <SearchPins rooms={rooms} order={searchOrder} current={current ?? null} box={box} r={m(10)} font={m(11)} />}

        {/* the selected box in the editor: its size under it and 8 handles, each with a 44 px hit area */}
        {selBox && (selRoom || selZone) && (
          <g className="plan-edit-overlay">
            <text x={selBox.x + selBox.w / 2} y={selBox.y + selBox.d + m(16)} className="plan-dims" fontSize={m(12)} textAnchor="middle">
              {selBox.w.toFixed(2)} × {selBox.d.toFixed(2)} m
            </text>
            {HANDLES.map((h) => {
              const p = handlePoint(selBox, h);
              const room = selRoom ?? selZone!.r;
              const id = selRoom ? selRoom.id : selZone!.z.id;
              return (
                <g key={h} className="plan-handle-g" style={{ cursor: CURSOR[h] }}
                  onPointerDown={(e) => startDrag(e, room, id, "resize", h)}>
                  <rect x={p.x - m(HIT_PX / 2)} y={p.y - m(HIT_PX / 2)} width={m(HIT_PX)} height={m(HIT_PX)} className="plan-hit" />
                  <rect x={p.x - m(HANDLE_PX / 2)} y={p.y - m(HANDLE_PX / 2)} width={m(HANDLE_PX)} height={m(HANDLE_PX)} className="plan-handle" />
                </g>
              );
            })}
          </g>
        )}

        {shownBand && <Band band={shownBand} view={shown} m={m} />}

        <ScaleBar x={shown.x + m(14)} y={shown.y + shown.h - m(12)} font={m(11)} />
      </svg>
      {zoomable && (
        <div className="plan-tools">
          <Button icon="plus" aria-label="Zoom in" title="Zoom in" onClick={() => zoomBy(1.6)} />
          <Button icon="minus" aria-label="Zoom out" title="Zoom out" disabled={!zoomed} onClick={() => zoomBy(1 / 1.6)} />
          <Button icon="fit" aria-label="Fit the whole home" title="Fit the whole home" onClick={() => glideTo(null)}>Fit</Button>
        </div>
      )}
    </div>
  );
}

/** Numbered pins at the top edge of each piece of furniture (or room) in the search order; two stops on one piece of
 * furniture (two of its drawers) sit side by side. */
function SearchPins({ rooms, order, current, box, r, font }: {
  rooms: PlanRoom[]; order: { location: string; n: number }[]; current: string | null; box: (id: string, g: Box) => Box;
  r: number; font: number;
}) {
  const anchor = (lid: string): { id: string; x: number; y: number } | null => {
    for (const room of rooms) {
      if (room.id === lid) { const g = box(room.id, room.geometry); return { id: room.id, x: g.x + r * 1.6, y: g.y + r * 1.6 }; }
      for (const z of room.zones) {
        // on the box's top-right corner, where the counts sit: the middle of a thin box is where its name is
        if (z.id === lid || z.spots.some((s) => s.id === lid)) { const g = box(z.id, z.geometry); return { id: z.id, x: g.x + g.w, y: g.y }; }
      }
    }
    return null;
  };
  const placed = order.map((o) => ({ ...o, at: anchor(o.location) })).filter((o) => o.at);
  const perBox = new Map<string, number>();
  const seen = new Map<string, number>();
  for (const o of placed) perBox.set(o.at!.id, (perBox.get(o.at!.id) ?? 0) + 1);
  return (
    <g className="plan-pins" aria-hidden="true">
      {placed.map((o) => {
        const k = seen.get(o.at!.id) ?? 0;
        seen.set(o.at!.id, k + 1);
        const corner = !rooms.some((room) => room.id === o.at!.id);
        const x = corner ? o.at!.x - k * r * 2.3 : o.at!.x + (k - ((perBox.get(o.at!.id) ?? 1) - 1) / 2) * r * 2.3;
        return (
          <g key={o.location} className={o.location === current ? "plan-pin current" : "plan-pin"}>
            <circle cx={x} cy={o.at!.y} r={o.location === current ? r * 1.2 : r} />
            <text x={x} y={o.at!.y} fontSize={font} textAnchor="middle" dominantBaseline="central">{o.n}</text>
          </g>
        );
      })}
    </g>
  );
}


/** The box being drawn, the edges it snapped to, and its size in a badge above it (a finger covers what's below).
 * Near the top of the view the badge goes inside. */
function Band({ band, view, m }: { band: { rect: Rect; lines: Snapped["lines"] }; view: View; m: (px: number) => number }) {
  const { rect: r, lines } = band;
  const text = sizeText(r);
  const w = m(text.length * 7.2 + 16), h = m(24);
  const above = r.y - h - m(8);
  const x = Math.min(Math.max(r.x + r.w / 2 - w / 2, view.x + m(4)), view.x + view.w - w - m(4));
  const y = above > view.y + m(4) ? above : r.y + m(8);
  return (
    <g className="plan-band" pointerEvents="none" aria-hidden="true">
      <rect x={r.x} y={r.y} width={r.w} height={r.d} className="plan-band-rect" />
      {lines.map((l, i) => (l.axis === "x"
        ? <line key={i} x1={l.at} x2={l.at} y1={Math.min(l.from, r.y)} y2={Math.max(l.to, r.y + r.d)} className="plan-snap" />
        : <line key={i} y1={l.at} y2={l.at} x1={Math.min(l.from, r.x)} x2={Math.max(l.to, r.x + r.w)} className="plan-snap" />))}
      <rect x={x} y={y} width={w} height={h} rx={h / 2} className="plan-badge" />
      <text x={x + w / 2} y={y + h / 2} fontSize={m(13)} textAnchor="middle" dominantBaseline="central" className="plan-badge-text">{text}</text>
    </g>
  );
}

/** One metre, drawn in the plan's own units, so a screenshot still says how big things are. */
function ScaleBar({ x, y, font }: { x: number; y: number; font: number }) {
  return (
    <g className="plan-scale" pointerEvents="none" aria-hidden="true">
      <path d={`M ${x} ${y - font * 0.5} V ${y} H ${x + 1} V ${y - font * 0.5}`} />
      <text x={x + 0.5} y={y - font * 0.7} fontSize={font} textAnchor="middle">1 m</text>
    </g>
  );
}
