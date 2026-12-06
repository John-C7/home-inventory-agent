import { useMemo, useState } from "react";
import { api, useApi } from "../api";
import { useApp } from "../app-context";
import { CommitView } from "../components/CommitDetail";
import { PlacePicker } from "../components/PlacePicker";
import { EVENT_KINDS as KINDS, RoutineEditor } from "../components/RoutineEditor";
import { RunSheet, type RunTarget } from "../components/RunSheet";
import { Async, Button, Chip, ConfirmDialog, EmptyState, MenuButton, Mono, Pill, Segmented, Skeleton } from "../components/ui";
import { ago, dayLong, when } from "../format";
import { runDone } from "../lib/copy";
import { useTitle } from "../lib/route";
import { nowLine, rhythmLine, stripLabel } from "../lib/routines";
import { undoCommit, useGate } from "../lib/undo";
import type { EventKind, EventView, Item, PhotoDraft, Routine } from "../types";
const SOURCE: Record<EventView["source"], string> = {
  manual: "entered", photo: "from a photo", routine: "routine", typed: "typed", return: "way back",
};

type Written = { commit?: string | null; moved?: number; already_there?: number; moves?: unknown[] };
/** Runs one write (one at a time per `key`), says what happened, and offers Undo when it made a commit. */
type Run = (key: string, fn: () => Promise<unknown>, message: string | ((r: Written) => string), undoable?: boolean) => Promise<boolean>;

/** Events (spec 021): "going to the office by car" moves many things at once. Each event is one git
commit, with one new blob per object. Routines repeat an event in one tap; "Bring back" moves everything
still out back to where it was; every run, event and way back has Undo for a day (spec 028). */
export function EventsPage() {
  useTitle("Events");
  const { changed, fail, gitDetails } = useApp();
  const events = useApi<EventView[]>("/api/events?limit=60", ["events", "items"]);
  const routines = useApi<Routine[]>("/api/routines", ["events", "items"]);
  const [composing, setComposing] = useState(false);
  const [deleting, setDeleting] = useState<Routine | null>(null);
  const [running, setRunning] = useState<RunTarget | null>(null);
  const [editing, setEditing] = useState<Routine | null>(null);
  const items = useApi<Item[]>(editing ? "/api/items" : null, ["items"]);

  const gate = useGate();
  const run: Run = (key, fn, message, undoable = true) => gate.run(key, async () => {
    try {
      const r = ((await fn()) ?? {}) as Written;
      changed(typeof message === "function" ? message(r) : message,
        { scopes: ["events", "items"], undo: undoable ? undoCommit(r.commit, ["events", "items"]) : undefined });
      return true;
    } catch (e) {
      fail(e);
      return false;
    }
  }).then((ok) => ok ?? false);

  const groups = useMemo(() => {
    const out: { day: string; rows: EventView[] }[] = [];
    for (const e of events.data ?? []) {
      const d = e.at.slice(0, 10);
      if (out[out.length - 1]?.day !== d) out.push({ day: d, rows: [] });
      out[out.length - 1].rows.push(e);
    }
    return out;
  }, [events.data]);

  return (
    <div className="page events-page">
      <header className="page-head">
        <h1>Events</h1>
        <Button variant={composing ? "ghost" : "primary"} icon={composing ? undefined : "plus"} aria-expanded={composing}
          onClick={() => setComposing((c) => !c)}>{composing ? "Cancel" : "New event"}</Button>
      </header>
      <p className="page-lead">An event moves several things at once, like “Office by car”. Type “going to the gym” or “back home”
        on Today.{gitDetails && <> Each one is one commit: a line in <Mono>events/</Mono> and one sighting per thing.</>}</p>

      {composing && <Composer onDone={() => setComposing(false)} run={run} busy={gate.busy("compose")} routines={routines.data ?? []} />}

      <section className="stack">
        <h2 className="eyebrow">Routines</h2>
        <Async q={routines} inline skeleton={<Skeleton variant="list" count={2} />}>{(rs) => rs.length === 0
          ? <EmptyState inline title="Save an event as a routine to repeat it in one tap." />
          : (
        <div className="routines">
          {rs.map((r) => (
            <article key={r.id} className="panel routine">
              <header className="routine-head">
                <h3 className="panel-title">{r.name} <Pill kind={r.kind}>{KINDS.find((k) => k.id === r.kind)?.label}</Pill></h3>
                <MenuButton label={`More for ${r.name}`} actions={[
                  { label: "Go without checking", icon: "arrow", onSelect: () => void run(`run:${r.id}`, () => api.post(`/api/routines/${r.id}/run`, {}),
                    (res) => runDone(r.name, res.moved ?? r.rows.length, res.already_there ?? 0)) },
                  { label: "Delete", icon: "trash", danger: true, onSelect: () => setDeleting(r) },
                ]} />
              </header>
              <div className="rhythm">
                <WeekStrip weeks={r.last_8_weeks} />
                <span className="small muted">{rhythmLine(r)}{r.last_run && <> · <span className="nowrap">last {ago(r.last_run)}</span></>}</span>
              </div>
              <ul className="routine-rows small">
                {r.rows.map((row) => (
                  <li key={row.item.id} className={row.already_there ? "done" : ""}>
                    <span className="rr-name">{row.already_there && <span aria-label="already there">✓ </span>}{row.item.name}</span>
                    <span className="muted rr-where">{row.already_there ? `already there: ${row.to_phrase}` : <>
                      {nowLine(row.now_phrase, row.last_seen_ago)}{" "}
                      <span aria-hidden="true">→</span><span className="sr-only">, goes to</span> {row.to_phrase}</>}</span>
                  </li>
                ))}
              </ul>
              {r.suggested_additions.length > 0 && (
                <div className="suggested small" role="group" aria-label={`Suggested additions to ${r.name}`}>
                  <span className="eyebrow">Suggested additions</span>
                  {r.suggested_additions.map((a) => (
                    <span key={a.item.id} className="suggested-row">
                      <span><b>{a.item.name}</b> <span className="muted">came on {a.count} of the last {a.of} runs</span></span>
                      <Button size="sm" busy={gate.busy(`addto:${r.id}`)} onClick={() => void run(`addto:${r.id}`,
                        () => api.patch(`/api/routines/${r.id}`, { items: [...r.items, { item: a.item.id }] }),
                        `${r.name} now takes ${a.item.name} too`, false)}>Add</Button>
                    </span>
                  ))}
                </div>
              )}
              <div className="row">
                <Button variant="primary" size="sm" onClick={() => setRunning(r)}>Go…</Button>
                <Button size="sm" onClick={() => setEditing(r)}>Edit</Button>
              </div>
            </article>
          ))}
        </div>
          )}</Async>
        <RunSheet routine={running} onClose={() => setRunning(null)} />
        <RoutineEditor routine={editing} items={items.data ?? null} onClose={() => setEditing(null)} />
        <ConfirmDialog open={!!deleting} onClose={() => setDeleting(null)} danger title={`Delete the routine “${deleting?.name ?? ""}”?`}
          confirmLabel="Delete the routine" body="Past events stay in the history. You can't bring the routine back from here."
          onConfirm={async () => { if (deleting && !(await run(`del:${deleting.id}`, () => api.del(`/api/routines/${deleting.id}`), `Deleted the routine ${deleting.name}`, false))) throw new Error("not deleted"); }} />
      </section>

      <section className="stack">
        <h2 className="eyebrow">Timeline</h2>
        {events.data?.length === 0 && (
          <EmptyState icon="event" title="No events yet" actions={!composing && <Button variant="primary" icon="plus" onClick={() => setComposing(true)}>New event</Button>}>
            <p>Record your first trip: what you took, and where it went.</p>
          </EmptyState>
        )}
        {!events.data && <Async q={events} skeleton={<Skeleton variant="answer" count={2} label="Loading events" />}>{() => null}</Async>}
        {groups.map((g) => (
          <div key={g.day} className="event-day">
            <h3 className="small muted">{dayLong(g.day)}</h3>
            {g.rows.map((e) => <EventCard key={e.id} e={e} run={run} busy={gate.busy(`back:${e.id}`)} all={events.data ?? []} />)}
          </div>
        ))}
      </section>
    </div>
  );
}

/** Runs per week for the last 8 weeks, as 8 small cells (spec 032). A week without a run is just empty. */
function WeekStrip({ weeks }: { weeks: number[] }) {
  return (
    <span className="week-strip" role="img" aria-label={stripLabel(weeks)}>
      {weeks.map((n, i) => <span key={i} data-n={Math.min(n, 3) || undefined} />)}
    </span>
  );
}

function EventCard({ e, run, busy, all }: { e: EventView; run: Run; busy: boolean; all: EventView[] }) {
  const [git, setGit] = useState(false);
  const out = e.moves.filter((m) => m.returnable).length;
  const original = e.returns ? all.find((x) => x.id === e.returns) : null;
  return (
    <article className={`panel event-card${e.returns ? " is-return" : ""}`} data-kind={e.kind}>
      <header className="event-head">
        <span className="event-time tabular">{new Date(e.at).toTimeString().slice(0, 5)}</span>
        <h4 className="event-title">{e.title}</h4>
        <Pill kind={e.kind}>{KINDS.find((k) => k.id === e.kind)?.label}</Pill>
        <span className="small muted">{SOURCE[e.source]}{e.routine_name && e.source !== "routine" ? ` · ${e.routine_name}` : ""}</span>
      </header>
      <div className={e.photo ? "event-body with-photo" : "event-body"}>
        {e.photo && <img src={`/api/photos/${e.photo}`} alt={`Photo for ${e.title}`} loading="lazy" />}
        <ul className="moves">
          {e.moves.map((m) => (
            <li key={m.item}>
              <a href={`#/item/${m.item}`}>{m.name}</a>
              <span className="muted"> {m.from_phrase ?? "never seen"} → </span><b>{m.to_phrase}</b>
              {!e.returns && m.archived && <span className="small muted"> · archived</span>}
              {!e.returns && !m.archived && !m.still_there && <span className="small muted"> · moved since</span>}
            </li>
          ))}
        </ul>
      </div>
      <footer className="row between small">
        <span className="muted">
          {e.moves.length} {e.moves.length === 1 ? "thing" : "things"} · <span title={when(e.at)}>{new Date(e.at).toTimeString().slice(0, 5)}</span>
          {original && <> · way back from “{original.title}”</>}
          {e.commit && <> · commit <a href={`#/history?commit=${e.commit}`}><Mono title={e.commit}>{e.commit.slice(0, 7)}</Mono></a>
            {" "}<button type="button" className="link-btn" aria-expanded={git} onClick={() => setGit((g) => !g)}>
              {git ? "Hide git" : "What happened in git"}</button></>}
        </span>
        {e.can_return && (
          <Button size="sm" busy={busy} onClick={() => run(`back:${e.id}`, () => api.post(`/api/events/${e.id}/return`, {}),
            (res) => { const n = res.moves?.length ?? out; return `Brought back ${n} thing${n === 1 ? "" : "s"} from ${e.title}`; })}>Bring back {out}</Button>
        )}
        {e.returned_by && <Pill tone="ok">brought back</Pill>}
      </footer>
      {git && e.commit && <div className="event-git"><CommitView sha={e.commit} git /></div>}
    </article>
  );
}

function localInput(d: Date) {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

function Composer({ onDone, run, busy, routines }: { onDone: () => void; run: Run; busy: boolean; routines: Routine[] }) {
  const { places, fail } = useApp();
  const items = useApi<Item[]>("/api/items", ["items"]);
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState<EventKind>("trip");
  const [at, setAt] = useState(localInput(new Date()));
  const [place, setPlace] = useState("");
  const [picked, setPicked] = useState<Record<string, string>>({});   // item → its own place ("" = the event's place)
  const [filter, setFilter] = useState("");
  const [photo, setPhoto] = useState<PhotoDraft | null>(null);
  const [uploading, setUploading] = useState(false);
  const [saveRoutine, setSaveRoutine] = useState(false);

  const ids = Object.keys(picked);
  const missingPlace = ids.some((i) => !picked[i] && !place);
  const q = filter.trim().toLowerCase();
  const list = (items.data ?? []).filter((i) => !q || `${i.name} ${i.brand}`.toLowerCase().includes(q))
    .sort((a, b) => Number(b.id in picked) - Number(a.id in picked));        // what you picked stays in view

  function applyRoutine(r: Routine) {
    setTitle((t) => t || r.name);
    setKind(r.kind);
    setPlace(r.place ?? "");
    setPicked(Object.fromEntries(r.items.map((x) => [x.item, x.to && x.to !== r.place ? x.to : ""])));
  }

  async function upload(files: FileList | null) {
    if (!files?.[0]) return;
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", files[0]);
      const d = await api.post<PhotoDraft>("/api/events/photo", form);
      setPhoto(d);
      if (d.taken_at) setAt(localInput(new Date(d.taken_at)));
    } catch (e) {
      fail(e);
    } finally {
      setUploading(false);
    }
  }

  async function submit(ev: React.FormEvent) {
    ev.preventDefault();
    const body = {
      title, kind, at: new Date(at).toISOString(), place: place || undefined, photo: photo?.photo,
      moves: ids.map((i) => ({ item: i, to: picked[i] || undefined })), save_routine: saveRoutine,
    };
    const name = title.trim();
    const ok = await run("compose", () => api.post("/api/events", body),
      (r) => `${runDone(name, r.moved ?? ids.length, r.already_there ?? 0)}${saveRoutine ? ". Saved it as a routine too" : ""}`);
    if (ok) onDone();
  }

  const suggestions = photo?.suggestions.routines.filter((r) => r.usual > 0) ?? [];
  return (
    <form className="panel form composer" onSubmit={submit}>
      <div className="field-row">
        <label className="field grow"><span>What happened</span>
          <input className="input" required maxLength={80} value={title} placeholder="Going to the office by car" autoFocus onChange={(e) => setTitle(e.target.value)} /></label>
        <label className="field"><span>When</span>
          <input className="input" type="datetime-local" value={at} max={localInput(new Date())} onChange={(e) => setAt(e.target.value)} /></label>
      </div>
      <Segmented label="Kind of event" value={kind} onChange={setKind} options={KINDS} />
      <div className="field-row">
        <div className="field"><label htmlFor="event-place">Things went to</label>
          <PlacePicker id="event-place" value={place} onChange={setPlace} placeholder="Type a place, or pick one per thing below" /></div>
        <div className="field"><span>Start from</span>
          <div className="chips">
            {routines.map((r) => <Chip key={r.id} onClick={() => applyRoutine(r)}>{r.name}</Chip>)}
            <label className="chip file-btn">{uploading ? "Reading…" : photo ? "Another photo" : "A photo"}
              <input type="file" accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif" className="sr-only" onChange={(e) => upload(e.target.files)} /></label>
          </div>
        </div>
      </div>
      {photo && (
        <div className="photo-draft">
          <img src={`/api/photos/${photo.photo}`} alt="The photo for this event" />
          <div className="small stack">
            <p>{photo.taken_at ? <>Taken <b>{when(photo.taken_at)}</b>: the event uses that time.</> : "The photo has no capture time, so the event uses the time above."}
              {" "}Location and camera details were removed.</p>
            <p className="muted">lastseen can't recognise objects in photos yet, so tick what's in it below.</p>
            {suggestions.length > 0 && <div className="chips"><span className="muted">You usually do this now:</span>
              {suggestions.map((s) => {
                const r = routines.find((x) => x.id === s.id);
                return r ? <Chip key={s.id} onClick={() => applyRoutine(r)}>{s.name} ({s.usual}×)</Chip> : null;
              })}</div>}
          </div>
        </div>
      )}
      <fieldset className="pick">
        <legend className="small">What moved <span className="muted">· {ids.length} picked</span></legend>
        <input className="input" type="search" placeholder="Filter items…" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter items" />
        <ul className="pick-list">
          {list.map((i) => {
            const on = i.id in picked;
            return (
              <li key={i.id} className={on ? "on" : ""}>
                <label className="check">
                  <input type="checkbox" checked={on} onChange={() => setPicked((p) => {
                    const n = { ...p };
                    if (on) delete n[i.id]; else n[i.id] = "";
                    return n;
                  })} />
                  <span>{i.name} <span className="muted small">{i.location?.phrase ?? "never placed"}</span></span>
                </label>
                {on && (
                  <select className="select small-select" value={picked[i.id]} aria-label={`Where ${i.name} went`}
                    onChange={(e) => setPicked((p) => ({ ...p, [i.id]: e.target.value }))}>
                    <option value="">{place ? "same place" : "choose…"}</option>
                    {places[0]?.children.filter((c) => c.kind === "virtual").map((c) => <option key={c.id} value={c.id}>{c.phrase}</option>)}
                    {places[0]?.children.filter((c) => c.kind === "room").map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </select>
                )}
              </li>
            );
          })}
        </ul>
      </fieldset>
      <div className="form-actions row between">
        <label className="check small"><input type="checkbox" checked={saveRoutine} onChange={(e) => setSaveRoutine(e.target.checked)} /> Also save as a routine
          {saveRoutine && title.trim().length > 60 && <span className="muted"> (named “{title.trim().slice(0, 60).trim()}”: routine names are up to 60 characters)</span>}</label>
        <Button type="submit" variant="primary" busy={busy} disabled={!title.trim() || !ids.length || missingPlace}
          hint={!title.trim() ? "Say what happened" : !ids.length ? "Tick what moved" : missingPlace ? "Say where things went" : undefined}>
          {`Record event (${ids.length} ${ids.length === 1 ? "thing" : "things"})`}</Button>
      </div>
    </form>
  );
}
