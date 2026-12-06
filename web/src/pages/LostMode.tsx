import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, useApi } from "../api";
import { useApp } from "../app-context";
import { PlacePicker } from "../components/PlacePicker";
import { PlanSvg } from "../components/PlanSvg";
import { Button, Chip, Count, EmptyState, ErrorState, Icon, Pill, Skeleton } from "../components/ui";
import { ago, findPlace, pct } from "../format";
import {
  durationWords, foundLine, foundToast, gaveUpToast, nextStop, notHereToast, stillToTry, stopMeta, stopsWords, timerLabel,
  timerText, type Target,
} from "../lib/lost";
import { placeWords } from "../lib/copy";
import { cameFromApp, setParam, useTitle } from "../lib/route";
import { undoCommit, useGate } from "../lib/undo";
import type { LostView, Plan, PlanRoom } from "../types";

const SESSION = /^qs_\d{8}T\d{6}_[0-9a-f]{6}$/;

/** The room a place is in, on the plan: the room itself, or the room of its furniture or spot. */
function roomOf(plan: Plan, lid: string): PlanRoom | undefined {
  return plan.rooms.find((r) => r.id === lid || r.zones.some((z) => z.id === lid || z.spots.some((s) => s.id === lid)));
}

/** How long you've been looking. It ticks on its own, so the page (and its plan) doesn't redraw every second. A
 * screen reader hears it in minutes, when asked, not every second. */
function LostTimer({ startedAt }: { startedAt: string }) {
  const [t, setT] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setT(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);
  const elapsed = t - new Date(startedAt).getTime();
  return (
    <span className="lost-timer" role="timer" aria-label={timerLabel(elapsed)}>
      <Icon name="history" size="sm" /><span aria-hidden="true">{timerText(elapsed)}</span>
    </span>
  );
}

/** Lost mode (spec 033): where to look first, then next. Every "Not here" is a check commit and re-ranks the rest;
 * "Found it here" logs where it was and ends the search in one commit; both have Undo. The search's id is in the
 * address (`?s=`), so a reload carries on with the same search. */
export function LostModePage({ id, params }: { id: string; params: URLSearchParams }) {
  const { changed, fail, places, navigate } = useApp();
  const [session, setSession] = useState<string | null>(() => {
    const s = params.get("s");
    return s && SESSION.test(s) ? s : null;
  });
  const path = `/api/lost/${encodeURIComponent(id)}${session ? `?session=${encodeURIComponent(session)}` : ""}`;
  const q = useApi<LostView>(path, ["items", "places"]);
  const plan = useApi<Plan>(`/api/plan?item=${encodeURIComponent(id)}`, ["items", "places"]);
  // What's on screen: the newest of what the page loaded and what the last tap answered.
  const [view, setView] = useState<LostView | null>(null);
  const [picked, setPicked] = useState<Target | null>(null);
  const [other, setOther] = useState("");
  const gate = useGate();
  const whereRef = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);

  // "Look again" drops the old search; its answer may still be the last one loaded, so it's never taken back up.
  const dropped = useRef<string | null>(null);
  useEffect(() => { if (q.data && q.data.session !== dropped.current) setView(q.data); }, [q.data]);
  useEffect(() => {
    if (q.data && !session && q.data.session !== dropped.current) {
      setSession(q.data.session);
      setParam("s", q.data.session);
    }
  }, [q.data, session]);

  useTitle(view ? `Finding ${view.item.name}` : "Lost mode");
  const current = useMemo(() => (view ? nextStop(view, picked) : null), [view, picked]);
  const rest = useMemo(() => (view ? stillToTry(view, current) : []), [view, current]);

  // After Not here or a pick, the new place to look gets the focus, so a screen reader says it and the
  // next tap lands on the same buttons.
  useEffect(() => {
    if (moved.current && current) {
      moved.current = false;
      whereRef.current?.focus({ preventScroll: true });
      whereRef.current?.scrollIntoView({ block: "nearest" });
    }
  }, [current?.location]); // eslint-disable-line react-hooks/exhaustive-deps

  function pick(t: Target) {
    moved.current = true;
    setPicked(t);
  }

  function restart() {
    dropped.current = view?.session ?? session;
    setView(null);
    setPicked(null);
    setSession(null);
    setParam("s", null);
  }

  /** A stale screen (another tab finished the search, or ruled the place out): load it again. */
  function failed(e: unknown, retry: () => void) {
    if (e instanceof ApiError && e.status === 409) {
      q.reload();
      fail(e);
    } else fail(e, retry);
  }

  function notHere() {
    const at = current;
    if (!view || !at) return;
    void gate.run("stop", async () => {
      try {
        const r = await api.post<LostView>(`/api/lost/${encodeURIComponent(id)}/stop`, { session: view.session, location: at.location, result: "not_here" });
        moved.current = true;
        setPicked(null);
        setView(r);
        changed(notHereToast(at.phrase, at.kind, nextStop(r, null)), { scopes: ["items"], undo: undoCommit(r.commit, ["items"]) });
      } catch (e) {
        failed(e, notHere);
      }
    });
  }

  function found() {
    const at = current;
    if (!view || !at) return;
    void gate.run("stop", async () => {
      try {
        const r = await api.post<LostView>(`/api/lost/${encodeURIComponent(id)}/stop`, { session: view.session, location: at.location, result: "found" });
        setPicked(null);
        setView(r);
        changed(foundToast(r.item.name, r.ended?.stops ?? 1), { scopes: ["items", "places"], undo: undoCommit(r.commit, ["items", "places"]) });
      } catch (e) {
        failed(e, found);
      }
    });
  }

  function giveUp() {
    if (!view) return;
    if (!view.stops.length) {                     // nothing ruled out yet: nothing to keep, just leave
      if (cameFromApp()) history.back();
      else navigate(`#/item/${encodeURIComponent(id)}`);
      return;
    }
    void gate.run("end", async () => {
      try {
        const r = await api.post<LostView>(`/api/lost/${encodeURIComponent(id)}/end`, { session: view.session });
        setView(r);
        changed(gaveUpToast(r.item.name, r.ended?.stops ?? view.stops.length), { scopes: ["items"], undo: undoCommit(r.commit, ["items"]) });
      } catch (e) {
        failed(e, giveUp);
      }
    });
  }

  const back = (
    <nav className="back" aria-label="Back">
      {cameFromApp()
        ? <button type="button" className="back-btn" onClick={() => history.back()}><Icon name="back" size="sm" />Back</button>
        : <a href={`#/item/${encodeURIComponent(id)}`}><Icon name="back" size="sm" />{view?.item.name ?? "The thing"}</a>}
    </nav>
  );

  if (!view) {
    if (q.error) {
      const badSession = q.error.status === 422 && !!session;
      return (
        <div className="page lost-page">
          {back}
          <h1 className="sr-only">Lost mode</h1>
          {badSession
            ? <EmptyState icon="alert" title="That search can't continue" headingLevel={2}
                actions={<Button variant="primary" icon="search" onClick={restart}>Start a new search</Button>}>
                <p>{q.error.detail}</p>
              </EmptyState>
            : <ErrorState error={q.error} onRetry={q.reload} title={q.error.status === 404 ? "There's no such thing to look for" : undefined} />}
        </div>
      );
    }
    return (
      <div className="page lost-page">
        {back}
        <h1 className="sr-only">Lost mode</h1>
        <Skeleton variant="answer" count={2} label="Working out where to look" />
      </div>
    );
  }

  const last = view.last_seen && view.location;
  const lead = last
    ? `Last seen ${ago(view.last_seen!.at)} ${view.location!.phrase ? placeWords(view.location!) : ""}`.trim()
    : "lastseen hasn't seen it yet, so it can only suggest places where things like it are.";
  const earlier = view.order.filter((r) => r.checked_at && !view.stops.some((s) => s.location === r.location));
  const similar = view.similar.filter((s) => s.location !== current?.location);
  const hints = view.elsewhere_hints;
  const room = current && plan.data ? roomOf(plan.data, current.location) : undefined;
  const pins = current ? [current, ...rest].map((t, i) => ({ location: t.location, n: view.stops.length + 1 + i })) : [];
  const busy = gate.busy("stop");

  if (view.ended) {
    const e = view.ended;
    const took = durationWords(new Date(e.ended_at).getTime() - new Date(e.started_at).getTime());
    const kind = e.found_at ? findPlace(places, e.found_at)?.kind : null;
    return (
      <div className="page lost-page">
        {back}
        {e.result === "found" ? (
          <EmptyState icon="check" headingLevel={1} title={foundLine(view.item.name, e.found_phrase, kind)}
            actions={<>
              <a className="btn btn-primary" href={`#/item/${encodeURIComponent(id)}`}>Open {view.item.name}</a>
              <a className="btn btn-ghost" href="#/">Find something else</a>
            </>}>
            <p>{e.stops <= 1 ? "The first place you looked" : stopsWords(e.stops)} · {took}. lastseen saved where it was and
              how long each place took to search.</p>
          </EmptyState>
        ) : (
          <EmptyState icon="search" headingLevel={1} title={`You stopped looking for ${view.item.name}`}
            actions={<>
              <Button variant="primary" icon="search" onClick={restart}>Look again</Button>
              <a className="btn btn-ghost" href={`#/item/${encodeURIComponent(id)}`}>Open {view.item.name}</a>
            </>}>
            <p>{stopsWords(e.stops)} · {took}. The places you ruled out stay ruled out for a day, so the answer card won't send
              you back to them.</p>
          </EmptyState>
        )}
      </div>
    );
  }

  return (
    <div className="page lost-page">
      {back}
      <header className="lost-head">
        <div className="lost-title">
          <h1>Finding {view.item.name}</h1>
          {view.item.importance === "critical" && <Pill tone="crit">critical</Pill>}
        </div>
        <LostTimer startedAt={view.started_at} />
        <p className="lost-lead">{lead}</p>
      </header>

      {current ? (
        <section className="answer primary lost-card" aria-labelledby="lost-where" aria-describedby="lost-meta">
          <span className="tag-hole" aria-hidden="true" />
          <p className="eyebrow">
            {current.source === "similar" ? "Try a place like it" : current.source === "hint" ? "Try where it went lately"
              : current.source === "picked" ? "Look here" : view.stops.length ? "Look here next" : "Look here first"} · stop {view.stops.length + 1}
          </p>
          <h2 id="lost-where" className="where lost-where" tabIndex={-1} ref={whereRef}>{current.phrase}</h2>
          <p id="lost-meta" className="lost-meta">{stopMeta(current)}</p>
          <div className="lost-actions">
            <Button variant="primary" className="lost-btn" icon="check" busy={busy} onClick={found}>Found it here</Button>
            <Button className="lost-btn" icon="close" busy={busy} onClick={notHere}>Not here</Button>
          </div>
        </section>
      ) : (
        <section className="answer lost-card" aria-labelledby="lost-none">
          <span className="tag-hole" aria-hidden="true" />
          {view.order.length || view.stops.length ? (
            <>
              <h2 id="lost-none" className="where-none">You've looked everywhere lastseen knows</h2>
              <p className="small muted">Pick another place below, or give up for now. The places you ruled out stay ruled out for a day.</p>
            </>
          ) : (
            <>
              <h2 id="lost-none" className="where-none">lastseen has nowhere to suggest yet</h2>
              <p className="small muted">It hasn't seen {view.item.name} anywhere. Pick a place below to look in, and tap Found it here when it turns up.</p>
            </>
          )}
        </section>
      )}

      {current && plan.error && !plan.data && (
        <ErrorState inline error={plan.error} onRetry={plan.reload} title="The plan of the room didn't load" />
      )}
      {current && room && plan.data && (
        <section className="panel lost-plan" aria-label={`${room.name} from above, with the places to look numbered`}>
          <div className="plan-wrap">
            <PlanSvg plan={plan.data} focusRoom={room.id} searchOrder={pins} current={current.location}
              onSelect={(zid) => {
                const row = rest.find((r) => r.location === zid || roomOfZone(room, r.location) === zid);
                if (row) pick({ location: row.location, phrase: row.phrase, kind: row.kind, p: row.p, cost_s: row.cost_s, source: "order", seen_at: row.seen_at });
              }} />
          </div>
          <p className="small muted">{room.name} from above: the ringed number is where to look now, the others come next.</p>
        </section>
      )}

      <section className="panel lost-strip" aria-labelledby="lost-strip-title">
        <h2 className="panel-title" id="lost-strip-title">Your search <Count n={view.stops.length} label={`${stopsWords(view.stops.length)} so far`} /></h2>
        <ol className="lost-stops">
          {view.stops.map((s) => (
            <li key={s.location} className="lost-stop done">
              <span className="lost-num" aria-hidden="true"><Icon name="close" size="sm" /></span>
              <span className="lost-stop-name"><span className="sr-only">Not here: </span><s>{s.phrase}</s></span>
              <span className="lost-stop-meta">{ago(s.at)}</span>
            </li>
          ))}
          {current && (
            <li className="lost-stop now" aria-current="step">
              <span className="lost-num">{view.stops.length + 1}</span>
              <span className="lost-stop-name">{current.phrase}</span>
              <Pill tone="pin">now</Pill>
            </li>
          )}
          {rest.map((r, i) => (
            <li key={r.location} className="lost-stop">
              <button type="button" className="lost-stop-btn" title={`Look in ${r.phrase} next`}
                onClick={() => pick({ location: r.location, phrase: r.phrase, kind: r.kind, p: r.p, cost_s: r.cost_s, source: "order", seen_at: r.seen_at })}>
                <span className="lost-num">{view.stops.length + 2 + i}</span>
                <span className="lost-stop-name">{r.phrase}</span>
                <span className="lost-stop-meta">{r.why === "likely" && r.p >= 0.01 ? pct(r.p) : r.seen_at ? `here ${ago(r.seen_at)}` : ""}</span>
              </button>
            </li>
          ))}
        </ol>
        {!view.stops.length && !rest.length && current && <p className="small muted">This is the only place lastseen has for it so far.</p>}
        {earlier.length > 0 && (
          <p className="small muted">Ruled out lately: {earlier.map((r) => `${r.phrase} (${ago(r.checked_at!)})`).join(", ")}.</p>
        )}
      </section>

      {similar.length > 0 && (!rest.length || current?.source === "similar") && (
        <section className="panel" aria-labelledby="lost-like-title">
          <h2 className="panel-title" id="lost-like-title">Places like it</h2>
          <p className="small muted">{similarLead(view.item.category_path.at(-1), similar)}</p>
          <div className="chips lost-chips">
            {similar.map((s) => (
              <Chip key={s.location} onClick={() => pick({ location: s.location, phrase: s.phrase, kind: s.kind, cost_s: s.cost_s, source: "similar", reason: s.reason })}
                title={s.reason}>{s.phrase}</Chip>
            ))}
          </div>
        </section>
      )}

      {hints.length > 0 && (
        <section className="panel lost-hints" aria-labelledby="lost-hints-title">
          <h2 className="panel-title" id="lost-hints-title">Somewhere else?</h2>
          <p className="small muted">
            lastseen gives {pct(view.elsewhere_p)} to a place it doesn't track. Lately {view.item.name} went to:
          </p>
          <ul className="lost-hint-list">
            {hints.map((h) => (
              <li key={h.location}>
                {h.checked_at ? (
                  <span className="lost-hint ruled"><s>{h.phrase}</s> <span className="muted small">· {h.reason} · you ruled it out</span></span>
                ) : (
                  <button type="button" className="lost-hint" onClick={() => pick({ location: h.location, phrase: h.phrase, source: "hint", reason: h.reason })}>
                    <b>{h.phrase}</b> <span className="muted small">· {h.reason}</span>
                  </button>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="panel lost-other" aria-labelledby="lost-other-title">
        <h2 className="panel-title" id="lost-other-title">Look somewhere else</h2>
        <div className="field">
          <label htmlFor="lost-other-place" className="sr-only">Another place to look</label>
          <PlacePicker id="lost-other-place" value={other} placeholder="Type a place: sofa, car, coat pocket…"
            onChange={(pid) => {
              setOther("");
              const p = findPlace(places, pid);
              if (p) pick({ location: pid, phrase: p.phrase, kind: p.kind, cost_s: p.effective_search_cost_s, source: "picked" });
            }} />
        </div>
      </section>

      <footer className="lost-foot">
        <Button variant="ghost" busy={gate.busy("end")} onClick={giveUp}>Give up for now</Button>
        <a className="link" href={`#/item/${encodeURIComponent(id)}`}>{view.item.name}'s page →</a>
      </footer>
    </div>
  );
}

/** The furniture a spot belongs to in `room`, for a tap on the plan. */
function roomOfZone(room: PlanRoom, lid: string): string | undefined {
  return room.zones.find((z) => z.id === lid || z.spots.some((s) => s.id === lid))?.id;
}

/** The line over "Places like it": the places come from where its kind of thing is and from near where it was
 * last seen (`_similar_places`); "Other" isn't a kind of thing, so it never says "your other other". */
function similarLead(leaf: string | undefined, similar: { reason: string }[]): string {
  const kind = leaf && leaf.toLowerCase() !== "other" && similar.some((s) => / (is|are) here$/.test(s.reason))
    ? leaf.toLowerCase() : null;
  const near = similar.some((s) => s.reason.startsWith("near "));
  if (kind && near) return `Where your other ${kind} are, and places near where it was last seen.`;
  if (kind) return `Where your other ${kind} are.`;
  return "Places near where it was last seen.";
}
