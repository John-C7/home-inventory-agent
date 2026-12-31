import { useEffect, useMemo, useState } from "react";
import { api, useApi } from "../api";
import { useApp } from "../app-context";
import { useLoanActions } from "../components/LoanLine";
import { QuickLog } from "../components/QuickLog";
import { RunSheet, type RunTarget } from "../components/RunSheet";
import { ThingPlate } from "../components/ThingPicture";
import { Async, Button, Chip, Count, EmptyState, ErrorState, HeatGrid, Pill, Skeleton, TabPanel, Tabs } from "../components/ui";
import { dayLong, dayShort, daysAgo, matchItem } from "../format";
import { runDone, usedDone, woreDone } from "../lib/copy";
import { isOverdue, loanRow } from "../lib/loans";
import { useLongPress } from "../lib/longPress";
import { setParam, useTitle } from "../lib/route";
import {
  byHabit, DISMISSED_TRIPS_KEY, loadIds, localDay, NUDGE_KEY, outCard, saveIds, usuallyNow, wearNudgeDue, weekdayOf,
} from "../lib/routines";
import { undoCommit, useGate } from "../lib/undo";
import type { EventSuggestions, Item, Lite, Loan, OpenEvent, Routine, Suggestions, Today, Usage } from "../types";

type View = "today" | "7d" | "30d";

const VIEWS: View[] = ["today", "7d", "30d"];

export function TodayPage({ params }: { params: URLSearchParams }) {
  useTitle("Today");
  const { changed, fail } = useApp();
  const [view, setViewState] = useState<View>(() => (VIEWS.includes(params.get("view") as View) ? params.get("view") as View : "today"));
  const setView = (v: View) => { setViewState(v); setParam("view", v === "today" ? null : v); };
  const today = useApi<Today>("/api/today", ["uses", "items"]);
  const all = useApi<Item[]>("/api/items", ["items"]);
  const usage = useApi<Usage>(view === "today" ? null : `/api/usage?period=${view}`, ["uses", "items"]);
  const routines = useApi<Routine[]>(view === "today" ? "/api/routines" : null, ["events", "items"]);
  const usual = useApi<EventSuggestions>(view === "today" ? "/api/events/suggest" : null, ["events"]);
  const trips = useApi<OpenEvent[]>(view === "today" ? "/api/events/open" : null, ["events", "items"]);
  const [runTarget, setRunTarget] = useState<RunTarget | null>(null);
  // "They stay there" hides a trip's card on this device (spec 032); trips that closed are forgotten.
  const [stays, setStays] = useState<string[]>(() => loadIds(DISMISSED_TRIPS_KEY));
  useEffect(() => {
    if (trips.data) setStays((ids) => saveIds(DISMISSED_TRIPS_KEY, ids, trips.data!.map((e) => e.id)));
  }, [trips.data]);
  const [nudgeHidden, setNudgeHidden] = useState<string[]>(() => loadIds(NUDGE_KEY));
  const [filter, setFilter] = useState("");
  const gate = useGate();
  // "Usually by now" as it was when you opened Today: a thing you use keeps its tile (with a ✓ badge)
  // instead of leaving the list, so the next tile doesn't slide under your finger (spec 028).
  const [habitIds, setHabitIds] = useState<string[]>([]);

  const t = today.data;
  const usedCount = useMemo(() => new Map(t?.used.map((u) => [u.item.id, u]) ?? []), [t]);
  useEffect(() => {
    if (!t) return;
    setHabitIds((ids) => [...ids, ...t.suggestions.map((x) => x.id).filter((id) => !ids.includes(id))]);
  }, [t]);

  function use(item: Lite | Item) {
    void gate.run(`use:${item.id}`, async () => {     // a double tap logs one use, not two
      try {
        const r = await api.post<{ commit: string | null }>("/api/uses", { items: [item.id], source: "click" });
        changed(usedDone([item.name]), { scopes: ["uses"], undo: undoCommit(r.commit, ["uses"]) });
      } catch (e) {
        fail(e, () => use(item));
      }
    });
  }

  function runRoutine(r: Routine) {
    void gate.run(`routine:${r.id}`, async () => {    // one run per tap
      try {
        const res = await api.post<{ commit: string | null; moved: number; already_there: number }>(`/api/routines/${r.id}/run`, {});
        changed(runDone(r.name, res.moved, res.already_there), { scopes: ["events", "items"], undo: undoCommit(res.commit, ["events", "items"]) });
      } catch (e) {
        fail(e, () => runRoutine(r));
      }
    });
  }

  function bringBack(e: OpenEvent) {
    void gate.run(`back:${e.id}`, async () => {
      try {
        const r = await api.post<{ commit: string | null; moves: unknown[] }>(`/api/events/${e.id}/return`, {});
        const n = r.moves?.length ?? e.away.length;
        changed(`Back home: ${n} ${n === 1 ? "thing" : "things"} from ${e.title} went back where they were`,
          { scopes: ["events", "items"], undo: undoCommit(r.commit, ["events", "items"]) });
      } catch (err) {
        fail(err, () => bringBack(e));
      }
    });
  }

  function staysThere(e: OpenEvent) {
    setStays((ids) => saveIds(DISMISSED_TRIPS_KEY, [...ids, e.id]));
  }

  function wear(s: Suggestions["suggestions"][number]) {
    void gate.run("nudge", async () => {
      try {
        const r = await (s.outfit ? api.post<{ commit: string | null }>(`/api/outfits/${s.outfit.id}/wear`, {})
          : api.post<{ commit: string | null }>("/api/wardrobe/wear", { items: s.items.map((x) => x.id) }));
        changed(s.outfit ? `Wore ${s.outfit.name} today` : woreDone(s.items.map((x) => x.name)),
          { scopes: ["uses", "items"], undo: undoCommit(r.commit, ["uses", "items"]) });
      } catch (err) {
        fail(err, () => wear(s));
      }
    });
  }

  function undo(useId: string, name: string) {
    void gate.run(`unuse:${useId}`, async () => {     // a double tap on × takes back one use, not an error
      try {
        await api.del(`/api/uses/${useId}`);
        changed(`Took back the last use of ${name}. The log keeps a note that you did.`, { scopes: ["uses"] });
      } catch (e) {
        fail(e);
      }
    });
  }

  // Habitual things first (what you usually use on this weekday), then everything else by name. Both
  // keep the tiles you've used today in place.
  const suggested = new Set(habitIds);
  const q = filter.trim().toLowerCase();
  const byId = new Map<string, Lite | Item>((all.data ?? []).map((i) => [i.id, i]));
  for (const x of t?.suggestions ?? []) byId.set(x.id, x);
  const habit = new Map((t?.suggestions ?? []).map((x) => [x.id, x.habit]));
  const rest = (all.data ?? []).filter((i) => !suggested.has(i.id)).filter((i) => matchItem(i, q));
  const habitual = habitIds.map((id) => byId.get(id)).filter((x): x is Lite | Item => !!x)
    .filter((s) => matchItem(s, q));
  const usedTimes = (id: string) => usedCount.get(id)?.count ?? 0;

  return (
    <div className="page today-page">
      <header className="page-head">
        <h1>Today</h1>
        <Tabs label="Period" value={view} onChange={setView} idBase="today"
          tabs={[{ id: "today", label: "Today" }, { id: "7d", label: "Last 7 days" }, { id: "30d", label: "Last 30 days" }]} />
      </header>

      {view === "today" && (
        <TabPanel idBase="today" id="today" className="page">
          {trips.error && !trips.data && (
            <ErrorState inline error={trips.error} onRetry={trips.reload} title="Couldn't check whether you're still out with things" />
          )}
          {(trips.data ?? []).filter((e) => !stays.includes(e.id)).map((e) => {
            const card = outCard(e, new Date());
            return (
              <section key={e.id} className={card.late ? "panel out-card late" : "panel out-card"} aria-label={card.title}>
                <div className="out-text">
                  <p className="eyebrow">{card.late ? "Still out" : "You're out"}</p>
                  <h2 className="panel-title">{card.title}</h2>
                  <p className="small">{card.detail}</p>
                </div>
                <div className="row out-actions">
                  <Button variant="primary" busy={gate.busy(`back:${e.id}`)} onClick={() => bringBack(e)}>Back home</Button>
                  <Button variant="ghost" onClick={() => staysThere(e)} title="Hide this card on this device; Events still offers Bring back">They stay there</Button>
                </div>
              </section>
            );
          })}

          <section className="panel">
            <QuickLog autoFocus />
            {!!routines.data?.length && (() => {
              const top = usuallyNow(usual.data?.routines, weekdayOf(new Date()));
              const ordered = byHabit(routines.data, usual.data?.routines).filter((r) => r.id !== top?.id);
              const topRoutine = top && routines.data.find((r) => r.id === top.id);
              return (
                <div className="routine-strip">
                  {top && topRoutine && (
                    <div className="usually-now card-well">
                      <div className="usually-text">
                        <span className="eyebrow">Usually now</span>
                        <b className="usually-name">{top.name}</b>
                        <span className="muted small">{top.line} · {topRoutine.rows.length} {topRoutine.rows.length === 1 ? "thing" : "things"}</span>
                      </div>
                      <Button variant="primary" onClick={() => setRunTarget(top)}>Go…</Button>
                    </div>
                  )}
                  {ordered.length > 0 && <span className="eyebrow">{top ? "Other routines" : "Heading out?"}</span>}
                  {ordered.map((r) => (
                    <RoutineChip key={r.id} r={r} busy={gate.busy(`routine:${r.id}`)} onOpen={() => setRunTarget(r)} onGo={() => runRoutine(r)} />
                  ))}
                  <a className="small" href="#/events">Events</a>
                </div>
              );
            })()}
          </section>

          <WearNudge used={t} hidden={nudgeHidden} busy={gate.busy("nudge")} onWear={wear}
            onHide={() => setNudgeHidden((d) => saveIds(NUDGE_KEY, [...d, localDay(new Date())].slice(-7)))} />

          <Loans />

          <RunSheet routine={runTarget} onClose={() => setRunTarget(null)} />

          <section className="panel">
            <h2 className="panel-title">Used today{t && <span className="muted small">{dayLong(t.date)} · {t.total} {t.total === 1 ? "use" : "uses"}</span>}</h2>
            <Async q={today} skeleton={<Skeleton variant="line" count={2} />} inline errorTitle="Today's uses didn't load">
              {(t) => t.used.length === 0
                ? <EmptyState inline title="Nothing logged yet. Tap what you use below, or type it above." />
                : (
                  <ul className="used-list">
                    {t.used.map((u) => (
                      <li key={u.item.id}>
                        <Chip tone="ok" onRemove={() => undo(u.uses[u.uses.length - 1].id, u.item.name)}
                          removeLabel={`Take back the last use of ${u.item.name}`}>
                          <a href={`#/item/${u.item.id}`}>{u.item.name}</a>
                          {u.count > 1 && <Count n={u.count} label={`${u.count} times`} />}
                          {u.uses.some((x) => x.outfit) && <Pill>outfit</Pill>}
                        </Chip>
                      </li>
                    ))}
                  </ul>
                )}
            </Async>
          </section>

          <section className="panel">
            <div className="panel-head">
              <h2 className="panel-title">Tap what you used</h2>
              <input className="input small tile-filter" type="search" placeholder="Filter…" value={filter}
                onChange={(e) => setFilter(e.target.value)} aria-label="Filter the things below" />
            </div>
            {habitual.length > 0 && (
              <>
                <p className="eyebrow">Usually by now</p>
                <div className="use-tiles">
                  {habitual.map((s) => <UseTile key={s.id} item={s} busy={gate.busy(`use:${s.id}`)} used={usedTimes(s.id)}
                    onUse={() => use(s)} hint={habit.get(s.id) ? `${habit.get(s.id)} in 4 weeks` : undefined} />)}
                </div>
              </>
            )}
            <p className="eyebrow">Everything else</p>
            {all.error && !all.data ? <Async q={all} inline>{() => null}</Async>
              : !all.data ? <Skeleton variant="list" count={3} />
              : rest.length === 0 ? <EmptyState inline title={q ? `Nothing else matches “${filter.trim()}”.` : "Everything you track is in “Usually by now”."} />
              : (
                <div className="use-tiles">
                  {rest.map((i) => <UseTile key={i.id} item={i} busy={gate.busy(`use:${i.id}`)} used={usedTimes(i.id)} onUse={() => use(i)} />)}
                </div>
              )}
          </section>
        </TabPanel>
      )}

      {view !== "today" && (
        <TabPanel idBase="today" id={view} className="page">
          <Async q={usage} skeleton={<Skeleton variant="page" />}>{(u) => <UsageReport u={u} />}</Async>
        </TabPanel>
      )}
    </div>
  );
}

/** Out on loan and Borrowed (spec 034): what others have of yours, overdue first and tinted, with Got it back and
 * Copy reminder; and what you have of theirs, with Gave it back. Neither shows while it's empty. */
function Loans() {
  const q = useApi<Loan[]>("/api/loans?open=1", ["items", "places"]);
  const { giveBack, copyReminder, busy } = useLoanActions();
  if (q.error && !q.data) return <ErrorState inline error={q.error} onRetry={q.reload} title="Couldn't load what's out on loan" />;
  const rows = q.data ?? [];
  const out = rows.filter((l) => l.direction === "out");
  const borrowed = rows.filter((l) => l.direction === "in");
  const now = new Date();
  const row = (l: Loan) => {
    const brief = { id: l.id, direction: l.direction, person_name: l.person.name, at: l.at, due: l.due };
    const late = l.direction === "out" && isOverdue(l, now);
    return (
      <li key={l.id} className={late ? "loan-row late" : "loan-row"}>
        <a className="loan-row-text" href={`#/item/${l.item.id}`}>{loanRow(l.item.name, brief, now)}</a>
        <span className="row loan-actions">
          <Button size="sm" variant={late ? "primary" : "secondary"} busy={busy(l.id)} onClick={() => giveBack(brief, l.item.name)}>
            {l.direction === "out" ? "Got it back" : "Gave it back"}</Button>
          {l.direction === "out" && (
            <Button size="sm" variant="quiet" icon="copy" onClick={() => void copyReminder(l.person.name, l.item.name)}
              aria-label={`Copy a reminder to ${l.person.name} about ${l.item.name}`}>Copy reminder</Button>
          )}
        </span>
      </li>
    );
  };
  return (
    <>
      {out.length > 0 && (
        <section className="panel loans-panel" aria-labelledby="loans-out">
          <h2 id="loans-out" className="panel-title">Out on loan <Count n={out.length} /></h2>
          <ul className="loan-rows">{out.map(row)}</ul>
        </section>
      )}
      {borrowed.length > 0 && (
        <section className="panel loans-panel" aria-labelledby="loans-in">
          <h2 id="loans-in" className="panel-title">Borrowed <Count n={borrowed.length} /></h2>
          <ul className="loan-rows">{borrowed.map(row)}</ul>
        </section>
      )}
    </>
  );
}

/** A routine chip (spec 032): a tap opens the run sheet, a press held for half a second goes without it. */
function RoutineChip({ r, busy, onOpen, onGo }: { r: Routine; busy: boolean; onOpen: () => void; onGo: () => void }) {
  const press = useLongPress(onGo);
  const { consumed, ...handlers } = press;
  return (
    <button type="button" className="chip routine-chip" disabled={busy} aria-busy={busy || undefined} {...handlers}
      aria-label={`${r.name}: ${r.rows.length} ${r.rows.length === 1 ? "thing" : "things"}. Opens a check before you go; press and hold to go straight away`}
      onClick={() => { if (!consumed()) onOpen(); }}>
      {r.name} <span className="muted">· {r.rows.length}</span>
    </button>
  );
}

/** "What are you wearing?" after 10:00 when nothing worn is logged today (spec 032), with the usual suggestion. */
function WearNudge({ used, hidden, busy, onWear, onHide }: {
  used: Today | undefined; hidden: string[]; busy: boolean; onWear: (s: Suggestions["suggestions"][number]) => void; onHide: () => void;
}) {
  const now = new Date();
  const due = !!used && wearNudgeDue(now, used.used.flatMap((u) => u.uses)) && !hidden.includes(localDay(now));
  const sug = useApi<Suggestions>(due ? "/api/wardrobe/suggest?n=1" : null, ["uses", "items"]);
  const s = sug.data?.suggestions[0];
  if (!due || !sug.data || !s) return null;
  const what = s.outfit?.name ?? s.items.map((x) => x.name).join(", ");
  return (
    <section className="panel wear-nudge" aria-labelledby="wear-nudge-title">
      <h2 id="wear-nudge-title" className="panel-title">What are you wearing?</h2>
      <p className="small muted">{s.reason}.</p>
      <div className="row">
        <Button variant="primary" busy={busy} onClick={() => onWear(s)}>Usual: {what}</Button>
        <a className="btn btn-ghost" href="#/wardrobe">Pick in Wardrobe</a>
        <Button variant="quiet" onClick={onHide}>Not today</Button>
      </div>
    </section>
  );
}

/** One tap logs a use. A thing used today stays put and shows "✓ ×2"; tapping again logs another use. */
function UseTile({ item, onUse, hint, busy, used = 0 }: { item: Lite | Item; onUse: () => void; hint?: string; busy?: boolean; used?: number }) {
  const label = used ? `Used ${item.name} again today (${used} so far)` : `Used ${item.name} today`;
  return (
    <button type="button" className={used ? "use-tile used" : "use-tile"} onClick={onUse} disabled={busy} aria-busy={busy || undefined}
      aria-label={label} title={used ? `Logged ${used} ${used === 1 ? "use" : "uses"} today. Tap to log another.` : `Log a use of ${item.name}`}>
      <ThingPlate item={item} size="s" />
      <span className="use-name">{item.name}</span>
      <span className="use-meta">{hint ?? item.category_path.at(-1)}</span>
      {used > 0 && <span className="use-badge" aria-hidden="true">✓{used > 1 ? ` ×${used}` : ""}</span>}
    </button>
  );
}

function UsageReport({ u }: { u: Usage }) {
  const top = u.items.slice(0, 18);
  const max = Math.max(1, ...u.per_day);
  const catMax = Math.max(1, ...u.by_category.map((c) => c.count));
  if (!u.total) return <EmptyState icon="today" title="No uses in this period"><p>Log uses on the Today tab: tap a thing or type “used watch”.</p></EmptyState>;
  return (
    <>
      <section className="tiles" aria-label="Usage summary">
        <div className="tile"><b>{u.total}</b><span>uses logged</span></div>
        <div className="tile"><b>{u.active_days}/{u.days.length}</b><span>days with a use</span></div>
        <div className="tile"><b>{u.items.length}</b><span>different things used</span></div>
        <div className="tile"><b>{u.idle.length}</b><span>idle for {u.idle_days}+ days</span></div>
      </section>

      <section className="panel">
        <h2 className="panel-title">Uses per day <span className="muted small">{dayLong(u.from)} – {dayLong(u.to)}</span></h2>
        <div className="daybars" role="img" aria-label={`Uses per day, most ${max}`}>
          {u.per_day.map((n, i) => (
            <div key={u.days[i]} className="daybar" title={`${dayShort(u.days[i])}: ${n}`}>
              <span className="daybar-fill" style={{ height: `${(n / max) * 100}%` }} />
              {u.days.length <= 7 && <span className="daybar-label">{dayShort(u.days[i])}</span>}
            </div>
          ))}
        </div>
      </section>

      <section className="panel">
        <h2 className="panel-title">What you used, day by day <span className="muted small">top {top.length}</span></h2>
        <HeatGrid days={u.days} labelFor={(d) => (u.days.length <= 7 ? dayShort(d) : d.slice(8))}
          rows={top.map((r) => ({
            key: r.item.id,
            label: <a href={`#/item/${r.item.id}`}>{r.item.name} <span className="muted small">{r.count}</span></a>,
            values: r.per_day,
          }))} />
      </section>

      <div className="two-col">
        <section className="panel">
          <h2 className="panel-title">By category</h2>
          <ul className="cat-bars">
            {u.by_category.map((c) => (
              <li key={c.id}><span>{c.name}</span>
                <span className="bar-track"><span className="bar-fill" style={{ width: `${(c.count / catMax) * 100}%` }} /></span>
                <span className="bar-value">{c.count}</span></li>
            ))}
          </ul>
        </section>
        <section className="panel">
          <h2 className="panel-title">Idle for {u.idle_days}+ days <Count n={u.idle.length} /></h2>
          <ul className="plain">
            {u.idle.slice(0, 12).map((i) => (
              <li key={i.id}><a href={`#/item/${i.id}`}>{i.name}</a>{" "}
                <span className="muted small">{i.last_used ? `last used ${daysAgo(i.last_used)}` : "never used"}</span></li>
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}
