import { useEffect, useState } from "react";
import { api, useApi } from "../api";
import { useApp } from "../app-context";
import { AnswerCard } from "../components/AnswerCard";
import { PlaceAnswerCard } from "../components/PlaceAnswerCard";
import { QuickLog } from "../components/QuickLog";
import { Button, Chip, EmptyState, ErrorState, Icon, Kbd, Mono, Skeleton } from "../components/ui";
import { ago } from "../format";
import { clearRecent, loadRecent, saveRecent } from "../lib/recentSearches";
import { setParam, useTitle } from "../lib/route";
import { readPref } from "../lib/theme";
import { SKIPPED_PREF } from "./GetStarted";
import type { HotItem, RemindersResponse, SearchResponse, Summary } from "../types";

/** Shown only while you track nothing yet (spec 030): afterwards the chips are your own things. */
const EXAMPLES = ["where are my keys", "charger", "things in the bag", "passport", "watch"];
const MAX_RECENT_CHIPS = 6;

export function FindPage({ searchRef, params }: { searchRef: React.RefObject<HTMLInputElement | null>; params: URLSearchParams }) {
  useTitle("Find");
  const { navigate, openAddItem, openAddMany, openLog, changed, fail, gitDetails } = useApp();
  const [q, setQ] = useState(() => params.get("q") ?? "");
  const [debounced, setDebounced] = useState(q);
  const [seeding, setSeeding] = useState(false);
  const [opening, setOpening] = useState(false);
  const [focused, setFocused] = useState(false);
  const [recentSearches, setRecentSearches] = useState<string[]>(() => loadRecent());
  const summary = useApi<Summary>("/api/summary", "all");
  const hot = useApi<HotItem[]>("/api/items/hot?limit=6", ["items", "uses"]);
  const reminders = useApi<RemindersResponse>("/api/reminders", ["items", "uses", "places"]);
  const query = debounced.trim();
  const results = useApi<SearchResponse>(query ? `/api/search?q=${encodeURIComponent(query)}` : null, "all");

  useEffect(() => {
    const t = setTimeout(() => { setDebounced(q); setParam("q", q.trim() || null); }, 150);
    return () => clearTimeout(t);
  }, [q]);

  const remember = (text: string) => { if (text.trim()) setRecentSearches(saveRecent(text)); };

  /** Enter opens the best answer for exactly what's typed. While the results still answer an older query
   * (or are on their way), it asks once more (spec 030). */
  async function openBest() {
    const text = q.trim();
    if (!text || opening) return;
    remember(text);
    const current = results.data && !results.loading && results.data.query === text ? results.data : null;
    let answer = current;
    if (!answer) {
      setOpening(true);
      try {
        answer = await api.get<SearchResponse>(`/api/search?q=${encodeURIComponent(text)}&limit=1`);
      } catch (e) {
        fail(e, openBest);
        return;
      } finally {
        setOpening(false);
      }
    }
    if (q.trim() !== text) return;                       // typed on while it was asking
    const top = answer.results[0];
    if (top) navigate(`#/item/${top.item.id}`);
    else if (answer.place) navigate(answer.place.href);
    else { setDebounced(q); setParam("q", text); }      // show "Nothing matches" now
  }

  async function seed() {
    setSeeding(true);
    try {
      await api.post("/api/admin/seed");
      changed("Loaded the sample home with four weeks of history");
    } catch (e) {
      fail(e, seed);
    } finally {
      setSeeding(false);
    }
  }

  const s = summary.data;
  // A brand-new lastseen opens Get started once (spec 047); Skip there, or any thing or place, stops it.
  useEffect(() => {
    if (s && s.items === 0 && s.places === 0 && !q && !readPref(SKIPPED_PREF)) location.replace("#/start");
  }, [s, q]);
  const hits = query ? results.data : undefined;
  const stale = !!query && (results.loading || debounced !== q || opening);
  const pinned = s?.pinned ?? [];
  const recent = (s?.recent_items ?? []).filter((r) => !r.pinned).slice(0, MAX_RECENT_CHIPS);
  const recentIds = new Set(recent.map((r) => r.id));
  const hotChips = (hot.data ?? []).filter((h) => !h.pinned && h.hot_score > 0 && !recentIds.has(h.id)).slice(0, 5);
  const own = [...pinned.map((p) => p.name), ...recent.map((r) => r.name)];
  const placeholder = own.length ? `${own.slice(0, 2).map((n) => n.toLowerCase()).join(", ")}, or “the bag”…` : "a thing, or a place like “the bag”";
  const showRecentSearches = focused && !q && recentSearches.length > 0;

  return (
    <div className="page find">
      <h1 className="sr-only">Find</h1>
      <section className="hero">
        <label htmlFor="q" className="hero-label">Where's my…</label>
        <div className="search-wrap"
          onFocus={() => setFocused(true)}
          onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setFocused(false); }}>
          <div className="search">
            <input id="q" ref={searchRef} className="search-input" type="search" autoFocus value={q} autoComplete="off"
              placeholder={placeholder} spellCheck={false} enterKeyHint="search"
              aria-describedby="q-hint" aria-busy={opening || undefined}
              aria-controls={showRecentSearches ? "recent-searches" : undefined}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") { e.preventDefault(); void openBest(); }
                if (e.key === "Escape" && q) { e.preventDefault(); setQ(""); }
              }} />
            {opening ? <span className="spin search-spin" aria-hidden="true" /> : <Kbd keys={["/"]} />}
          </div>
          <p id="q-hint" className="sr-only">Type a thing or a place. Enter opens the best match.</p>
          {showRecentSearches && (
            // mousedown keeps the cursor in the box (Safari doesn't focus a pressed button, so a blur would close this first)
            <div id="recent-searches" className="recent-searches" role="group" aria-label="Your recent searches"
              onMouseDown={(e) => e.preventDefault()}>
              <div className="recent-searches-head">
                <span className="small muted">Recent searches</span>
                <button type="button" className="link-btn small" onClick={() => { clearRecent(); setRecentSearches([]); searchRef.current?.focus(); }}>Clear</button>
              </div>
              <ul className="plain">
                {recentSearches.map((r) => (
                  <li key={r}>
                    <button type="button" className="recent-search" onClick={() => { setQ(r); searchRef.current?.focus(); }}>
                      <Icon name="history" size="sm" />{r}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>

        {s && s.items === 0 ? (
          <div className="chips" aria-label="Try">
            {EXAMPLES.map((ex) => <Chip key={ex} onClick={() => setQ(ex)}>{ex}</Chip>)}
          </div>
        ) : (pinned.length > 0 || recent.length > 0 || hotChips.length > 0) && (
          <div className={query ? "find-chips has-query" : "find-chips"}>
            {pinned.length > 0 && (
              <div className="chip-row" role="group" aria-labelledby="pinned-label">
                <span id="pinned-label" className="chip-row-label"><Icon name="star" size="sm" />Pinned</span>
                {pinned.map((p) => (
                  <Chip key={p.id} onClick={() => setQ(p.name)} title={p.location ? `${p.name}: ${p.location.phrase}` : `${p.name}: not placed yet`}>
                    <span className="chip-label">{p.name}{p.location && <span className="muted"> · {p.location.phrase}</span>}</span>
                  </Chip>
                ))}
              </div>
            )}
            {recent.length > 0 && (
              <div className="chip-row recent-row" role="group" aria-labelledby="recent-label">
                <span id="recent-label" className="chip-row-label"><Icon name="history" size="sm" />Recent</span>
                {recent.map((r) => (
                  <Chip key={r.id} onClick={() => setQ(r.name)}
                    title={`${r.touched === "seen" ? "Seen" : r.touched === "worn" ? "Worn" : "Used"} ${r.ago}${r.location ? ` · ${r.location.phrase}` : ""}`}>
                    <span className="chip-label">{r.name}<span className="muted"> · {r.ago}</span></span>
                  </Chip>
                ))}
              </div>
            )}
            {hotChips.length > 0 && (
              <div className="chip-row" role="group" aria-labelledby="hot-label">
                <span id="hot-label" className="chip-row-label"><Icon name="sparkle" size="sm" />Frequent</span>
                {hotChips.map((h) => (
                  <Chip key={h.id} onClick={() => setQ(h.name)}
                    title={h.reasons.join(" · ") || (h.location?.phrase ?? "Not placed")}>
                    <span className="chip-label">{h.name}{h.location && <span className="muted"> · {h.location.phrase}</span>}</span>
                  </Chip>
                ))}
              </div>
            )}
          </div>
        )}
        <div className="hero-log">
          <QuickLog compact label="Or log something" />
        </div>
      </section>

      {s?.sample && (
        <p className="callout sample-note" role="status">You're exploring the sample home, an invented flat.{" "}
          <a href="#/start">Start your own home</a> when you're ready: the sample is kept in a folder, not deleted.</p>
      )}
      {reminders.data && reminders.data.total > 0 && !query && (
        <p className="callout reminder-note" role="status">
          <b>{reminders.data.total}</b> inventory {reminders.data.total === 1 ? "reminder" : "reminders"} due:{" "}
          {reminders.data.items.slice(0, 3).map((r) => r.title).join(" · ")}.{" "}
          <a href="#/organise">Review in Organise →</a>
        </p>
      )}

      {s && s.items === 0 && !q && (
        <EmptyState title="Nothing tracked yet" headingLevel={2}
          actions={<>
            <a className="btn btn-primary" href="#/start"><Icon name="flag" />Get started</a>
            <Button icon="list" onClick={() => openAddMany()}>Add many things at once</Button>
            <Button icon="upload" onClick={() => openAddMany({ file: true })}>Import a CSV</Button>
            <Button onClick={() => openAddItem()}>Add one item</Button>
            <Button variant="ghost" busy={seeding} onClick={seed}>{seeding ? "Building four weeks of history…" : "Load the sample home"}</Button>
          </>}>
          <p>Get started walks you through your rooms, the places you go, your things and your routines. Or stand in a room
            and list what's there (“drill, spirit level, two extension leads”), bring in a spreadsheet, or load a sample home.</p>
        </EmptyState>
      )}

      {query && (
        <section className="results" aria-live="polite" aria-busy={stale} aria-label={`Results for ${query}`}
          onClickCapture={(e) => {
            // Opening an answer remembers what you searched for.
            if ((e.target as HTMLElement).closest("a[href^='#/item/'], a[href^='#/place/']")) remember(query);
          }}>
          {results.error && !hits ? <ErrorState error={results.error} onRetry={results.reload} title="Search didn't finish" />
            : !hits ? <Skeleton variant="answer" count={2} label="Searching" />
            : !hits.place && hits.results.every((r) => r.partial) ? (<>
              <EmptyState icon="search" title={`Nothing matches “${hits.query}”`} headingLevel={2}
                actions={<>
                  <Button variant="primary" icon="plus" onClick={() => openAddItem({ name: hits.query })}>Add “{hits.query}” as a new item</Button>
                  <Button icon="pin" onClick={() => openLog(undefined, undefined, undefined, { text: hits.query })}>Log where it is now</Button>
                </>}>
                {hits.suggestions.length > 0
                  ? (
                    <p>Did you mean {hits.suggestions.map((n, i) => (
                      <span key={n}>{i > 0 && (i === hits.suggestions.length - 1 ? " or " : ", ")}<button type="button" className="link-btn" onClick={() => setQ(n)}>{n}</button></span>
                    ))}?</p>
                  )
                  : <p>Try another word for it, a brand, or a place (“things in the bag”).</p>}
              </EmptyState>
              {hits.results.length > 0 && (
                <section className="stack near-misses" aria-labelledby="near-misses">
                  <h2 id="near-misses" className="eyebrow">Matches some of your words</h2>
                  {hits.results.map((r) => <AnswerCard key={r.item.id} result={r} primary={false} />)}
                </section>
              )}
            </>) : (
              <>
                {hits.place && <PlaceAnswerCard place={hits.place} />}
                {hits.results.map((r, i) => <AnswerCard key={r.item.id} result={r} primary={i === 0 && !hits.place} />)}
              </>
            )}
        </section>
      )}

      {!query && summary.error && !s && <ErrorState error={summary.error} onRetry={summary.reload} />}
      {!query && !s && !summary.error && <Skeleton variant="tiles" label="Loading your home" />}

      {s && s.items > 0 && !query && (
        <>
          <section className="tiles" aria-label="Summary">
            <a className="tile" href="#/items"><b>{s.items}</b><span>tracked items</span></a>
            <a className="tile" href="#/history"><b>{s.seen_24h}</b><span>seen in the last 24 h</span></a>
            <a className={s.stale ? "tile warn" : "tile"} href="#/organise"><b>{s.stale}</b><span>not seen or used for 14+ days</span></a>
            <a className={s.never_placed ? "tile warn" : "tile"} href="#/organise"><b>{s.never_placed}</b><span>never placed</span></a>
          </section>

          <div className="two-col">
            <section className="panel">
              <h2 className="panel-title">Latest changes <a className="link" href="#/history">All history →</a></h2>
              {s.recent.length === 0 ? <EmptyState inline icon="history" title="No changes yet." /> : (
                <ol className="feed">
                  {s.recent.map((c) => (
                    <li key={c.commit}>
                      <a className="feed-row" href={c.href ?? `#/history?commit=${c.commit}`}>
                        <span className="feed-msg">{gitDetails ? c.message : c.sentence ?? c.message}</span>
                        <span className="feed-meta">
                          {ago(c.committed_at)}
                          {gitDetails && <Mono title={c.commit}>{c.short}</Mono>}
                        </span>
                      </a>
                    </li>
                  ))}
                </ol>
              )}
            </section>
            <div className="stack">
              <section className="panel">
                <h2 className="panel-title">Needs attention</h2>
                {s.attention.length === 0 ? <EmptyState inline icon="check" title="All critical items were seen recently." /> : (
                  <ul className="plain">
                    {s.attention.map((i) => (
                      <li key={i.id}>
                        <a href={`#/item/${i.id}`}>{i.name}</a>{" "}
                        <span className="muted small">
                          {i.last_seen ? `last seen ${ago(i.last_seen.at)} · ${i.location?.phrase}` : "never placed"}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
              <section className="panel">
                <h2 className="panel-title">By category <a className="link" href="#/categories">Manage →</a></h2>
                <ul className="cat-bars">
                  {s.by_category.map((c) => (
                    <li key={c.id}>
                      <a href={`#/items?category=${c.id}`}>{c.name}</a>
                      <span className="bar-track"><span className="bar-fill"
                        style={{ width: `${(c.item_count / Math.max(1, ...s.by_category.map((x) => x.item_count))) * 100}%` }} /></span>
                      <span className="bar-value">{c.item_count}</span>
                    </li>
                  ))}
                </ul>
              </section>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
