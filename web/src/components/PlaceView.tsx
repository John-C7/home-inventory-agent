import { useEffect, useId, useMemo, useRef, useState } from "react";
import { api, useApi } from "../api";
import { useApp } from "../app-context";
import { ago, findPlace, pct, when } from "../format";
import { checkDone, confirmDone, placeWords, sightingDone } from "../lib/copy";
import type { ComboOption } from "../lib/combobox";
import { itselfHeading, moveOptions, searchCostWords } from "../lib/placeWords";
import { useTitle } from "../lib/route";
import { undoCommit, useGate } from "../lib/undo";
import type { Confirmed, PlaceItem, PlaceViewData } from "../types";
import { ItemPicker } from "./ItemPicker";
import { Button, Combobox, ErrorState, Icon, InlineText, Mono, Pill, Skeleton } from "./ui";

const KIND: Record<string, string> = { room: "Room", zone: "Furniture", spot: "Spot", virtual: "Away", person: "Person" };
type Group = { id: string; heading: string; self: boolean; items: PlaceItem[]; phrase: string };

/** One place up close (spec 023, made one-handed in 031): click the Desk on the map and see the desk. One
group per spot, top to bottom, each thing on one line with ✓ Still here (a sighting), ✕ Not here (a check:
the guess moves elsewhere) and ⋯ Move to…, each one commit with Undo. All still here and Confirm all record
a whole shelf, or the whole place, as one commit. The page view also draws the front view (a room shows its
furniture). */
export function PlaceView({ id, onOpen, compact, headingLevel = 2, setsTitle, hideTitle }: {
  id: string; onOpen?: (id: string) => void; compact?: boolean; headingLevel?: 1 | 2; setsTitle?: boolean;
  /** the sheet around it already shows the name */
  hideTitle?: boolean;
}) {
  const { changed, fail, places, gitDetails } = useApp();
  const view = useApi<PlaceViewData>(`/api/places/${id}/view`, ["items", "places"]);
  const { data, error } = view;
  useTitle(setsTitle ? data?.name ?? (error ? "Place not found" : "Place") : undefined, !setsTitle);
  const [adding, setAdding] = useState({ item: "", name: "", spot: "" });
  const open = (to: string) => (onOpen ? onOpen(to) : (location.hash = `#/place/${to}`));

  const gate = useGate();
  /** One write per row at a time (a double tap makes one change), each with Undo (spec 028). */
  function run(key: string, fn: () => Promise<{ commit?: string | null }>, message: string): Promise<unknown> {
    return gate.run(key, async () => {
      try {
        const r = await fn();
        changed(message, { scopes: ["items"], undo: undoCommit(r?.commit, ["items"]) });
      } catch (e) {
        fail(e, () => run(key, fn, message));
      }
    });
  }
  const placeOf = (lid: string, fallback: string) => {
    const p = findPlace(places, lid);
    return p ? { kind: p.kind, name: p.name, phrase: p.phrase } : { phrase: fallback };
  };
  const seen = (item: { id: string; name: string }, at: string, phrase: string) =>
    run(item.id, () => api.post("/api/sightings", { item: item.id, location: at }), sightingDone(item.name, placeOf(at, phrase).phrase));
  const notHere = (item: PlaceItem, at: string, phrase: string) =>
    run(item.id, () => api.post("/api/checks", { item: item.id, location: at }), checkDone(item.name, placeOf(at, phrase)));
  const moveTo = (item: PlaceItem, to: string) =>
    run(item.id, () => api.post("/api/sightings", { item: item.id, location: to, source: "placed" }), sightingDone(item.name, placeOf(to, to).phrase));
  /** "All still here": every thing in a spot, or the whole place, as one commit. */
  const root = useRef<HTMLDivElement>(null);
  const confirm = (key: string, body: { spot?: string; items?: string[] }, items: PlaceItem[], where: { id: string; phrase: string }) =>
    run(key, () => api.post<Confirmed>(`/api/places/${encodeURIComponent(id)}/confirm`, body),
      confirmDone(items.map((i) => i.name), placeOf(where.id, where.phrase), items.length))
      .then(() => requestAnimationFrame(() => {
        // the button was disabled while it saved, which drops the focus: put it back
        const active = document.activeElement;
        if (active && active !== document.body) return;
        root.current?.querySelector<HTMLElement>(`[data-confirm="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
      }));

  const roomId = data?.room?.id ?? null;
  const options = useMemo(() => (data ? moveOptions(places, data.id, roomId, data.room?.name ?? null, null) : []), [places, data, roomId]);

  const H = headingLevel === 1 ? "h1" : "h2";
  const H3 = headingLevel === 1 ? "h2" : "h3";
  if (!data && error) {
    return (
      <>
        {headingLevel === 1 && <h1 className="sr-only">{error.status === 404 ? "Place not found" : "This place didn't load"}</h1>}
        <ErrorState error={error} onRetry={error.status === 404 ? undefined : view.reload}
          title={error.status === 404 ? "There's no place here" : undefined} />
      </>
    );
  }
  if (!data) return <Skeleton variant="item" label="Opening the place" />;
  const g = data.geometry;
  const crumbs = (data.crumbs ?? []).filter((c) => c.id !== "home");
  const prep = data.preposition ?? "on";

  const groups: Group[] = data.kind === "spot"
    ? [{ id: data.id, heading: itselfHeading(prep, "spot"), self: true, items: data.items, phrase: data.phrase }]
    : [...(data.items.length ? [{ id: data.id, heading: itselfHeading(prep, data.kind), self: true, items: data.items, phrase: data.phrase }] : []),
      ...data.children.map((c) => ({ id: c.id, heading: c.name, self: false, items: c.items, phrase: c.phrase }))];
  const shownGroups = compact ? groups : groups.filter((gr) => gr.items.length);

  return (
    <div className={compact ? "place-view compact" : "place-view"} ref={root}>
      <header className="pv-head">
        <span className="eyebrow">{KIND[data.kind] ?? data.kind}</span>
        <H className={hideTitle ? "pv-title sr-only" : "pv-title"} tabIndex={headingLevel === 1 ? -1 : undefined}>{data.name}</H>
        {crumbs.length > 1 && (
          <nav className="pv-crumbs small" aria-label="Where this is">
            <ol>
              {crumbs.map((c, i) => (
                <li key={c.id}>
                  {i < crumbs.length - 1
                    ? <button type="button" className="link-btn" onClick={() => open(c.id)}>{c.name}</button>
                    : <span aria-current="location">{c.name}</span>}
                </li>
              ))}
            </ol>
          </nav>
        )}
        <NoteLine id={data.id} name={data.name} notes={data.notes} />
        <p className="small muted">
          {data.count} {data.count === 1 ? "thing" : "things"} last seen here
          {g && <> · {g.w.toFixed(2)} × {g.d.toFixed(2)} m{data.kind !== "room" ? `, ${g.h.toFixed(2)} m tall` : ""}{data.proposed ? " (suggested size)" : ""}</>}
          {" · "}{searchCostWords(data.search_cost_s)}
        </p>
        {data.kind === "person" && (
          <p className="small muted">What {data.name} has of yours, and what you borrowed from {data.name}. Got it back is on each thing's page
            and on Today.</p>
        )}
        {data.count > 1 && data.kind !== "person" && (
          <div className="pv-head-actions">
            <Button size="sm" icon="check" busy={gate.busy("all")} data-confirm="all" title={`Record that everything ${prep} ${data.name} is still there, as one change`}
              onClick={() => confirm("all", {}, groups.flatMap((gr) => gr.items), { id: data.id, phrase: data.phrase })}>
              Confirm all {data.count}
            </Button>
          </div>
        )}
      </header>

      <div className="pv-grid">
        {(!compact || data.kind === "room") && (
          <section className="pv-visual" aria-label={`A view of ${data.name}`}>
            {!compact && data.kind !== "room" && (
              <div className="pv-front" role="list" aria-label={`${data.name}, top to bottom`}>
                {(data.children.length ? data.children : [{ id: data.id, name: itselfHeading(prep, data.kind), phrase: data.phrase, items: data.items, kind: "spot", geometry: null }]).map((b) => (
                  <div key={b.id} className="pv-band" role="listitem">
                    {b.id !== data.id
                      ? <button type="button" className="pv-band-name link-btn" onClick={() => open(b.id)}>{b.name}</button>
                      : <span className="pv-band-name">{b.name}</span>}
                    <div className="pv-chips">
                      {b.items.length ? b.items.map((i) => <a key={i.id} className="chip" href={`#/item/${i.id}`}>{i.name}</a>)
                        : <span className="muted small">empty</span>}
                    </div>
                  </div>
                ))}
              </div>
            )}
            {!compact && data.kind === "room" && (
              <div className="pv-zones">
                {data.children.map((z) => (
                  <button type="button" key={z.id} className="pv-zone card-action" onClick={() => open(z.id)}>
                    <b>{z.name}</b><span className="muted small">{z.items.length} {z.items.length === 1 ? "thing" : "things"}</span>
                  </button>
                ))}
              </div>
            )}
          </section>
        )}

        <section className="pv-lists" aria-label={`What's ${prep} ${data.name}`}>
          {shownGroups.map((gr) => (
            <div key={gr.id} className={gr.items.length ? "pv-group" : "pv-group empty"}>
              <div className="pv-group-head">
                <H3 className="pv-group-title">
                  {gr.self || gr.id === data.id ? gr.heading
                    : <button type="button" className="link-btn" onClick={() => open(gr.id)}>{gr.heading}</button>}
                  {gr.items.length > 0 && <span className="muted small"> · {gr.items.length}</span>}
                </H3>
                {gr.items.length > 1 && groups.length > 1 && data.kind !== "person" && (
                  <Button size="sm" variant="ghost" icon="check" busy={gate.busy(`group:${gr.id}`)} data-confirm={`group:${gr.id}`}
                    onClick={() => confirm(`group:${gr.id}`, gr.self ? { items: gr.items.map((i) => i.id) } : { spot: gr.id }, gr.items, gr)}>
                    All still here
                  </Button>
                )}
              </div>
              {gr.items.length ? (
                <ul className="pv-items">
                  {gr.items.map((it) => (
                    <ItemRow key={it.id} it={it} busy={gate.busy(it.id)} options={options} withPerson={data.kind === "person"}
                      onSeen={() => seen(it, it.last_seen?.location ?? gr.id, gr.phrase)}
                      onNotHere={() => notHere(it, it.last_seen?.location ?? gr.id, gr.phrase)}
                      onMove={(to) => moveTo(it, to)} />
                  ))}
                </ul>
              ) : <p className="muted small">Nothing here</p>}
            </div>
          ))}
          {data.count === 0 && <p className="muted small">Nothing was last seen here.</p>}

          {data.probably.length > 0 && (
            <div className="pv-group">
              <H3 className="pv-group-title">Probably here too</H3>
              <ul className="pv-items">
                {data.probably.map((it) => (
                  <li key={it.id} className="pv-item">
                    <span className="pv-item-main"><a href={`#/item/${it.id}`}>{it.name}</a>
                      <span className="muted small">{pct(it.p_here)} · {it.location ? `last seen ${placeWords(it.location)}` : "never seen"}</span></span>
                    <span className="pv-actions">
                      <Button size="sm" busy={gate.busy(it.id)} onClick={() => seen(it, data.id, data.phrase)}>Found it here</Button>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <form className="pv-add row" onSubmit={(e) => {
            e.preventDefault();
            const at = adding.spot || data.id;
            if (adding.item) {
              const phrase = at === data.id ? data.phrase : data.children.find((c) => c.id === at)?.phrase ?? data.phrase;
              seen({ id: adding.item, name: adding.name }, at, phrase).then(() => setAdding({ item: "", name: "", spot: "" }));
            }
          }}>
            <div className="pv-add-item">
              <ItemPicker id={`pv-add-${data.id}`} value={adding.item} label="Something to put here" placeholder="Put something here…"
                onChange={(item, name) => setAdding({ ...adding, item, name })} />
            </div>
            {data.children.length > 0 && (
              <select className="select" value={adding.spot} onChange={(e) => setAdding({ ...adding, spot: e.target.value })} aria-label="Where on it">
                <option value="">{data.name} itself</option>
                {data.children.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            )}
            <Button type="submit" size="sm" variant="primary" disabled={!adding.item} hint="Pick a thing first">Put it here</Button>
          </form>

          {data.recent.length > 0 && (
            <div className="pv-group">
              <H3 className="pv-group-title">Recent changes here</H3>
              <ul className="pv-recent small">
                {data.recent.map((c) => (
                  <li key={c.sha} className={c.undone_by ? "undone" : undefined}>
                    {gitDetails
                      ? <><a href={`#/history?commit=${c.sha}`}><Mono>{c.short}</Mono></a> {c.subject}</>
                      : <a href={`#/history?commit=${c.sha}`}>{c.sentence}</a>}
                    {c.undone_by && <span className="muted"> · undone</span>}
                    <span className="muted"> · {ago(c.at)}</span></li>
                ))}
              </ul>
              <a className="small" href={`#/history?place=${data.id}`} title={when(data.recent[0].at)}>All of its history →</a>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

/** One thing on one line: its name and when it was seen, ✓ Still here, ✕ Not here and ⋯ (Move to…). A
 * component of its own, so a refresh keeps the focus on the button you pressed. */
function ItemRow({ it, busy, options, onSeen, onNotHere, onMove, withPerson }: {
  it: PlaceItem; busy: boolean; options: ComboOption[]; onSeen: () => void; onNotHere: () => void; onMove: (to: string) => void;
  /** a person's page (spec 034): a thing with them comes back through Got it back, not Still here or Move */
  withPerson?: boolean;
}) {
  const [moving, setMoving] = useState(false);
  const pickId = useId();
  const more = useRef<HTMLButtonElement>(null);
  const row = useRef<HTMLLIElement>(null);
  /** the button you pressed: a busy button is disabled, which drops the focus, so it's put back after */
  const pressed = useRef<string | null>(null);
  const choices = useMemo(() => options.filter((o) => o.id !== it.last_seen?.location), [options, it.last_seen?.location]);
  const close = () => { setMoving(false); more.current?.focus(); };
  useEffect(() => { if (moving) document.getElementById(pickId)?.focus(); }, [moving, pickId]);
  useEffect(() => {
    if (busy || !pressed.current) return;
    const act = pressed.current;
    pressed.current = null;
    const active = document.activeElement;
    if (active && active !== document.body && !row.current?.contains(active)) return;     // you've moved on
    row.current?.querySelector<HTMLElement>(`[data-act="${act}"]`)?.focus({ preventScroll: true });
  }, [busy]);
  const press = (act: string, fn: () => void) => () => { pressed.current = act; fn(); };
  const qty = it.inventory?.quantity;
  const minQty = it.inventory?.min_quantity;
  const lowStock = qty != null && minQty != null && qty <= minQty;
  const unit = it.inventory?.unit ? ` ${it.inventory.unit}` : "";
  return (
    <li ref={row} className={moving ? "pv-item moving" : "pv-item"}>
      <div className="pv-item-line">
        <span className="pv-item-main">
          <a href={`#/item/${it.id}`}>{it.name}</a>
          {it.importance === "critical" && <Pill tone="crit">critical</Pill>}
          {it.is_container && (
            <Pill tone="accent" title={`${it.contents_count ?? 0} ${it.contents_count === 1 ? "item" : "items"} packed inside`}>
              {it.contents_count ?? 0} inside
            </Pill>
          )}
          {qty != null && (
            <Pill
              tone={lowStock ? "crit" : "ink"}
              title={minQty != null ? `Stock: ${qty}${unit} (minimum ${minQty}${unit})` : `Stock: ${qty}${unit}`}
            >
              qty {qty}{unit}
            </Pill>
          )}
          <span className="muted small">{it.last_seen ? ago(it.last_seen.at) : "never seen"}{it.p_here < 0.5 ? ` · ${pct(it.p_here)} likely still here` : ""}</span>
        </span>
        {withPerson ? <a className="btn btn-small" href={`#/item/${it.id}`} aria-label={`Open ${it.name}`}>Open</a> : <span className="pv-actions">
          <Button size="sm" icon="check" busy={busy} data-act="seen" onClick={press("seen", onSeen)} title={`Record that ${it.name} is still here, now`} aria-label={`${it.name} is still here`}>
            <span className="btn-label">Still here</span>
          </Button>
          <Button size="sm" variant="ghost" icon="close" disabled={busy} data-act="not" onClick={press("not", onNotHere)} title={`${it.name} isn't here: the guess moves elsewhere`}
            aria-label={`${it.name} isn't here`}>
            <span className="btn-label">Not here</span>
          </Button>
          <button ref={more} type="button" className="icon-btn" aria-label={`Move ${it.name} to…`} title="Move to…" aria-expanded={moving}
            aria-controls={moving ? pickId : undefined} disabled={busy} onClick={() => setMoving((m) => !m)}>
            <Icon name="more" />
          </button>
        </span>}
      </div>
      {moving && (
        <div className="pv-move" onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); } }}>
          <label className="sr-only" htmlFor={pickId}>Move {it.name} to</label>
          <Combobox id={pickId} options={choices} value="" autoFocus label={`Move ${it.name} to`}
            placeholder="Move to… type a place" onChange={(to) => { setMoving(false); onMove(to); }} />
          <Button size="sm" variant="ghost" onClick={close}>Cancel</Button>
        </div>
      )}
    </li>
  );
}

/** The place's note under its name, or "Add a note" (spec 031). Saved on Enter, as a place edit. */
function NoteLine({ id, name, notes }: { id: string; name: string; notes: string }) {
  const { changed, fail } = useApp();
  const [adding, setAdding] = useState(false);
  async function save(text: string) {
    try {
      await api.patch(`/api/locations/${encodeURIComponent(id)}`, { notes: text });
      changed(text ? `Saved the note on ${name}` : `Removed the note on ${name}`, { scopes: ["places"] });
      return true;
    } catch (e) {
      fail(e);
      return false;
    }
  }
  if (!notes && !adding) {
    return <button type="button" className="link-btn small pv-add-note" onClick={() => setAdding(true)}>Add a note</button>;
  }
  return (
    <InlineText value={notes} onSave={save} label={notes ? `Change the note on ${name}` : `A note on ${name}`} maxLength={200}
      startOpen={adding && !notes} onDone={() => setAdding(false)} placeholder="e.g. the spare keys are in the blue tin" className="pv-notes">
      <p className="small">{notes}</p>
    </InlineText>
  );
}
