import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { api, useApi } from "../api";
import { useApp } from "../app-context";
import { CommitBody, CommitView, type UndoFn } from "../components/CommitDetail";
import { Async, Button, Chip, EmptyState, ErrorState, IconButton, Mono, Pill, Segmented, Skeleton } from "../components/ui";
import { dayLong, dayMonth, findPlace, when } from "../format";
import {
  commitQuery,
  HISTORY_VIEW_KEY,
  readViaFilter,
  readView,
  trailerChips,
  VIA_OPTIONS,
  WEEKDAY_PLURAL,
  WEEKDAYS,
  type HistoryView,
  type ViaFilter,
} from "../lib/gitlog";
import { useMedia } from "../lib/media";
import { setParam, useTitle } from "../lib/route";
import { readPref, writePref } from "../lib/theme";
import { undoPath, useGate, type UndoResult } from "../lib/undo";
import type { Activity, CommitDetail, CommitKind, CommitPage, CommitRow, Item, Routine } from "../types";

const PHONE = "(max-width: 559.98px)";

/** History (specs 020, 028 and 049): every change is a commit in the world repo. It opens as a git log: hash, subject,
the facts its trailers carry (routine, way back, from journal / from MCP / from AI agent, By: <actor>, when it happened),
and opened, `git show` with every file's blobs and diff. **Diary** reads the same commits as sentences ("You saw Water
bottle in your bag"). Either way you can take a change back within a day or see where everything was then.
`#/history?commit=<sha>` opens that change at the top, however old it is. */
export function HistoryPage({ params }: { params: URLSearchParams }) {
  useTitle("History");
  const { fail, changed, places } = useApp();
  const [view, setViewState] = useState<HistoryView>(() => readView(readPref(HISTORY_VIEW_KEY)));
  const setView = (v: HistoryView) => { setViewState(v); writePref(HISTORY_VIEW_KEY, v); };
  const gitDetails = view === "git";
  const [weekday, setWeekday] = useState(params.get("weekday") ?? "");
  const [via, setVia] = useState<ViaFilter>(() => readViaFilter(params.get("via")));
  const [by, setBy] = useState(() => (params.get("by") ?? "").trim());
  const [debouncedBy, setDebouncedBy] = useState(by);
  const routines = useApi<Routine[]>("/api/routines", ["events"]);
  const routineName = (id: string) => routines.data?.find((r) => r.id === id)?.name;
  const [kinds, setKinds] = useState<Set<CommitKind>>(() => new Set((params.get("kind")?.split(",") ?? []).filter(Boolean) as CommitKind[]));
  const [item, setItem] = useState(params.get("item") ?? "");
  const [q, setQ] = useState("");
  const [day, setDay] = useState(params.get("day") ?? "");
  const [place, setPlace] = useState(params.get("place") ?? "");      // from a place's "All of its history"
  // A linked change opens in a panel at the top; a change opened from the list opens in place.
  const [pinned, setPinned] = useState<string | null>(params.get("commit"));
  const [open, setOpen] = useState<string | null>(null);
  const [older, setOlder] = useState<CommitRow[]>([]);
  const [next, setNext] = useState<number | null>(null);
  const [debounced, setDebounced] = useState("");
  const phone = useMedia(PHONE);
  const gate = useGate();
  useEffect(() => { const t = setTimeout(() => setDebounced(q.trim()), 250); return () => clearTimeout(t); }, [q]);
  useEffect(() => { const t = setTimeout(() => setDebouncedBy(by.trim()), 250); return () => clearTimeout(t); }, [by]);

  const query = useMemo(() => commitQuery({ kinds: [...kinds], item, q: debounced, day, place, weekday, via, by: debouncedBy }),
    [kinds, item, debounced, day, place, weekday, via, debouncedBy]);
  const page = useApi<CommitPage>(`/api/commits?${query}`, "all");
  const activity = useApi<Activity>("/api/commits/activity?days=30", "all");
  const items = useApi<Item[]>("/api/items", ["items"]);
  const [loadingOlder, setLoadingOlder] = useState(false);
  useEffect(() => { setOlder([]); setNext(page.data?.next ?? null); }, [page.data]);

  const rows = [...(page.data?.commits ?? []), ...older];
  const groups = useMemo(() => {
    const out: { day: string; rows: CommitRow[] }[] = [];
    for (const r of rows) {
      if (out[out.length - 1]?.day !== r.day) out.push({ day: r.day, rows: [] });
      out[out.length - 1].rows.push(r);
    }
    return out;
  }, [rows]);

  async function loadOlder() {
    if (next == null || loadingOlder) return;
    setLoadingOlder(true);
    try {
      const res = await api.get<CommitPage>(`/api/commits?${query}&before=${next}`);
      setOlder((o) => [...o, ...res.commits]);
      setNext(res.next);
    } catch (e) {
      fail(e, loadOlder);
    } finally {
      setLoadingOlder(false);
    }
  }

  /** Open or close a change in the list; the address follows, so a reload or a shared link opens it again. */
  function toggle(sha: string) {
    const nextOpen = open === sha ? null : sha;
    setOpen(nextOpen);
    if (nextOpen) setPinned(null);
    setParam("commit", nextOpen ?? pinned);
  }
  function closePinned() {
    setPinned(null);
    setParam("commit", open);
  }

  /** Take a change back (spec 028). The undo is a new change; nothing is deleted. */
  const undo: UndoFn = (c) => {
    void gate.run(c.sha, async () => {
      try {
        const r = await api.post<UndoResult>(undoPath(c.sha));
        changed(r.done);
      } catch (e) {
        fail(e, () => undo(c));
      }
    });
  };

  const toggleKind = (k: CommitKind) => setKinds((s) => { const n = new Set(s); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const filtered = kinds.size > 0 || !!item || !!debounced || !!day || !!place || !!weekday || !!via || !!debouncedBy;
  const clear = () => {
    setKinds(new Set());
    setItem("");
    setQ("");
    setDay("");
    setPlace("");
    setWeekday("");
    setVia("");
    setBy("");
    setDebouncedBy("");
    setParam("place", null);
    setParam("via", null);
    setParam("by", null);
  };
  const total = page.data ? Object.values(page.data.counts).reduce((a, b) => a + b, 0) : 0;
  const since = page.data?.since;

  return (
    <div className="page history-page">
      <header className="page-head"><h1>History</h1>
        <Segmented label="Show history as" value={view} onChange={setView}
          options={[{ id: "git", label: "Git log" }, { id: "diary", label: "Diary" }]} />
        {page.data && (gitDetails
          ? <span className="muted small">{total.toLocaleString()} commits in your private world repo (<Mono>data/world</Mono>), newest first. Open one for <Mono>git show</Mono>: its message, trailers, files and blobs. <a href="/api/commits/log.jsonl" download>Download the log as JSON lines</a> for pattern mining.</span>
          : <span className="muted small">Your diary · {total.toLocaleString()} {total === 1 ? "change" : "changes"}{since ? ` since ${dayMonth(since)}` : ""}. Open one to see what changed, or take it back within a day.</span>)}
      </header>

      {pinned && <PinnedChange sha={pinned} onClose={closePinned} onUndo={undo} undoing={gate.busy(pinned)} git={gitDetails} />}

      {activity.data && <ActivityStrip a={activity.data} days={phone ? 14 : 30} git={gitDetails} day={day} onDay={(d) => setDay(d === day ? "" : d)} />}

      <section className="panel history-filters" aria-label="Filter the history">
        <div className="chips" role="group" aria-label="Kinds of change">
          {page.data?.kinds.filter((k) => page.data!.counts[k.id] > 0).map((k) => (
            <button key={k.id} type="button" className="chip" data-kind={k.id} aria-pressed={kinds.has(k.id)}
              onClick={() => toggleKind(k.id)}><i className="k-dot" aria-hidden="true" />{k.label} <span className="muted tabular">{page.data!.counts[k.id]}</span></button>
          ))}
        </div>
        <div className="row">
          <select className="select" value={item} onChange={(e) => setItem(e.target.value)} aria-label="Only changes to this thing">
            <option value="">Any thing</option>
            {items.data?.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
          </select>
          <input className="input history-search" type="search" placeholder="Search: gym, charger, bag…" value={q}
            onChange={(e) => setQ(e.target.value)} aria-label={gitDetails ? "Search commit messages" : "Search the changes"} />
          {day && <Chip tone="pin" onRemove={() => setDay("")} removeLabel="Show every day">{dayLong(day)}</Chip>}
          {place && <Chip tone="pin" onRemove={() => { setPlace(""); setParam("place", null); }} removeLabel="Show every place">
            {findPlace(places, place)?.phrase ?? "One place"}</Chip>}
          <select className="select" value={weekday} onChange={(e) => setWeekday(e.target.value)} aria-label="Only changes that happened on this weekday">
            <option value="">Any weekday</option>
            {WEEKDAYS.map((d, i) => <option key={d} value={d}>{WEEKDAY_PLURAL[i]}</option>)}
          </select>
          <select className="select" value={via} onChange={(e) => setVia(readViaFilter(e.target.value))} aria-label="Filter by source">
            {VIA_OPTIONS.map((o) => <option key={o.value || "all"} value={o.value}>{o.label}</option>)}
          </select>
          <input className="input history-actor" type="search" placeholder="Actor (By: e.g. Alex)" maxLength={64}
            value={by} onChange={(e) => setBy(e.target.value)} aria-label="Only changes by this household actor" />
          {filtered && <Button size="sm" variant="ghost" onClick={clear}>Clear filters</Button>}
        </div>
      </section>

      {!page.data && <Async q={page} skeleton={<Skeleton variant="list" count={8} label="Loading the history" />}>{() => null}</Async>}
      {page.data && rows.length === 0 && (
        <EmptyState icon="history" title={filtered ? "No changes match" : "No changes yet"}
          actions={filtered && <Button onClick={clear}>Clear filters</Button>}>
          <p>{filtered ? "Try fewer filters." : "Everything you log shows up here."}</p>
        </EmptyState>
      )}
      {groups.map((g) => (
        <section key={g.day} className="commit-day">
          <h2 className="eyebrow">{dayLong(g.day)} <span className="muted">· {g.rows.length}</span></h2>
          <ol className="commits">
            {g.rows.map((c) => {
              const isOpen = open === c.sha;
              const undone = !!c.undone_by;
              return (
                <li key={c.sha} className={["commit", isOpen && "open", pinned === c.sha && "pinned", undone && "undone"].filter(Boolean).join(" ")}>
                  <div className="commit-head">
                    <button type="button" className={gitDetails ? "commit-row git" : "commit-row"} onClick={() => toggle(c.sha)} aria-expanded={isOpen}>
                      {gitDetails && <span className="graph" aria-hidden="true"><i className="graph-dot" data-kind={c.kind} data-event={c.event ? "1" : undefined} /></span>}
                      {gitDetails ? <Mono title={c.sha}>{c.short}</Mono> : <Pill kind={c.kind}>{c.label}</Pill>}
                      <span className="commit-main">
                        <span className="commit-msg">{gitDetails ? c.subject : c.sentence}</span>
                        {gitDetails && (
                          <span className="commit-trailers">
                            <Pill kind={c.kind}>{c.kind}</Pill>
                            {trailerChips(c, routineName).map((t) => <span key={t.key} className="trailer-chip small" title={t.title}>{t.label}</span>)}
                            <span className="small muted">{c.files.length} {c.files.length === 1 ? "file" : "files"}</span>
                          </span>
                        )}
                        {gitDetails && <span className="commit-sentence small muted">{c.sentence}</span>}
                        {undone && <span className="sr-only">(undone)</span>}
                        {c.item_names.length > 1 && (
                          <span className="commit-objects small muted">
                            {c.item_names.slice(0, 5).map((n) => n.name).join(" · ")}{c.item_names.length > 5 ? ` +${c.item_names.length - 5}` : ""}
                          </span>
                        )}
                      </span>
                      <span className="commit-side small muted">
                        {undone && <Pill tone="warn">undone</Pill>}
                        <span className="nowrap" title={when(c.at)}>{new Date(c.at).toTimeString().slice(0, 5)}</span>
                      </span>
                    </button>
                    {c.undoable && (
                      <Button size="sm" variant="quiet" className="commit-undo" icon="undo" busy={gate.busy(c.sha)}
                        aria-label={`Undo: ${c.sentence}`} title="Take this change back" onClick={() => undo(c)}>Undo</Button>
                    )}
                  </div>
                  {isOpen && <CommitView sha={c.sha} onUndo={undo} undoing={gate.busy(c.sha)} git={gitDetails} />}
                </li>
              );
            })}
          </ol>
        </section>
      ))}
      {next != null && <Button busy={loadingOlder} onClick={loadOlder}>Show older changes</Button>}
    </div>
  );
}

/** The change a link pointed at, at the top of the page, however far back it is (SC-028-14). */
function PinnedChange({ sha, onClose, onUndo, undoing, git }: { sha: string; onClose: () => void; onUndo: UndoFn; undoing: boolean; git: boolean }) {
  const gitDetails = git;
  const q = useApi<CommitDetail>(`/api/commits/${encodeURIComponent(sha)}`, "all");
  const c = q.data;
  return (
    <section className="panel pinned-change" aria-label="The change you opened">
      <header className="pinned-head">
        <div className="pinned-title">
          <span className="eyebrow">{c ? `${dayLong(c.day)} · ${new Date(c.at).toTimeString().slice(0, 5)}` : "A change"}</span>
          <h2 className="panel-title">
            {c ? <>{c.undone_by ? <s>{gitDetails ? c.subject : c.sentence}</s> : gitDetails ? c.subject : c.sentence}
              {c.undone_by && <> <Pill tone="warn">undone</Pill></>}</> : q.error ? "That change didn't open" : "Opening the change…"}
          </h2>
        </div>
        <IconButton icon="close" label="Close this change" onClick={onClose} />
      </header>
      {!c && q.error && (
        <ErrorState inline error={q.error} onRetry={q.error.status === 404 ? undefined : q.reload}
          title={q.error.status === 404 ? "There's no such change in your history" : undefined} />
      )}
      {!c && !q.error && <Skeleton variant="list" count={3} label="Opening the change" />}
      {c && <CommitBody data={c} onUndo={onUndo} undoing={undoing} git={gitDetails} />}
    </section>
  );
}

const KIND_ORDER: CommitKind[] = ["event", "move", "use", "wear", "laundry", "check", "catalogue", "plan", "scan", "system"];

function ActivityStrip({ a, days, git, day, onDay }: { a: Activity; days: number; git: boolean; day: string; onDay: (d: string) => void }) {
  // The last `days` days: 14 on a phone, so each bar stays wide enough to tap.
  const from = Math.max(0, a.days.length - days);
  const shown = a.days.slice(from);
  const total = a.total.slice(from);
  const byKind = (k: CommitKind) => a.by_kind[k]?.slice(from);
  // Square-root heights: one busy day (setting the home up) shouldn't flatten every ordinary day.
  const max = Math.sqrt(Math.max(1, ...total));
  const events = byKind("event") ?? [];
  const noun = git ? "commits" : "changes";
  const outing = git ? "event" : "outing";
  return (
    <section className="panel activity" aria-label={`${noun[0].toUpperCase()}${noun.slice(1)} per day, last ${shown.length} days`}>
      <div className="row between">
        <h2 className="panel-title">Last {shown.length} days <span className="muted small">{total.reduce((x, y) => x + y, 0)} {noun}</span></h2>
        <span className="small muted legend"><i className="k-dot" data-kind="event" aria-hidden="true" /> a day with an {outing} · taller bars are busier days</span>
      </div>
      <div className="act-bars" style={{ "--days": shown.length } as CSSProperties}>
        {shown.map((d, i) => (
          <button key={d} type="button" className={`act-bar${day === d ? " on" : ""}${total[i] === 0 ? " empty" : ""}`}
            aria-pressed={day === d}
            aria-label={`${dayLong(d)}: ${total[i]} ${noun}${events[i] ? `, ${events[i]} ${outing}${events[i] > 1 ? "s" : ""}` : ""}`}
            title={`${dayLong(d)} · ${total[i]}`} disabled={total[i] === 0} onClick={() => onDay(d)}>
            <span className="act-fill" style={{ height: `${(Math.sqrt(total[i]) / max) * 100}%` }}>
              {KIND_ORDER.filter((k) => byKind(k)?.[i]).map((k) => (
                <span key={k} className="act-seg" data-kind={k} style={{ flexGrow: byKind(k)![i] }} />
              ))}
            </span>
            {events[i] > 0 && <i className="k-dot" data-kind="event" />}
          </button>
        ))}
      </div>
      <div className="act-axis small muted"><span>{shown[0] ? dayLong(shown[0]) : ""}</span><span>today</span></div>
    </section>
  );
}
