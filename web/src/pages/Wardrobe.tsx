import { lazy, memo, Suspense, useCallback, useDeferredValue, useMemo, useState } from "react";
import { api, useApi } from "../api";
import { useApp, type UndoSpec } from "../app-context";
import { Async, Button, Chip, ConfirmDialog, Count, EmptyState, ErrorState, Pill, Segmented, Skeleton, TabPanel, Tabs } from "../components/ui";
import { CatalogNav } from "../components/CatalogNav";
import { ThingPicture } from "../components/ThingPicture";
import { daysAgo, money } from "../format";
import { ALL, closetLine, filterClothes, firstClothes, groupClothes, WASH } from "../lib/closet";
import { archivedDone, washedDone, woreDone } from "../lib/copy";
import { setParam, useTitle } from "../lib/route";
import { studioFor } from "../lib/studio";
import { undoArchive, undoCommit, useGate } from "../lib/undo";
import type { Garment, Outfit, Suggestions, Wardrobe } from "../types";

const ClosetAdd = lazy(() => import("../components/ClosetAdd"));

type TabId = "clothes" | "outfits" | "laundry" | "stats";
const TABS: TabId[] = ["clothes", "outfits", "laundry", "stats"];
const OCCASIONS = ["", "work", "casual", "sport", "formal"];
/** a search box earns its place once there's more than a screen of clothes */
const SEARCH_FROM = 9;
const NONE: Garment[] = [];
const SHOES = "shoes";
/** Plates drawn at first, and added each time the end comes near: a big closet opens as fast as a small one. */
const FIRST = 36, MORE = 72;

/** Undo for a wear or a wash: the server retracts what that commit logged (spec 028). */
const byCommit = (r: unknown): UndoSpec | undefined =>
  undoCommit((r as { commit?: string | null } | undefined)?.commit, ["uses", "items"]);

export function WardrobePage({ params }: { params: URLSearchParams }) {
  useTitle("Wardrobe");
  const { changed, fail, openAddItem } = useApp();
  const [adding, setAdding] = useState(false);
  const [show, setShow] = useState(ALL);
  const [query, setQuery] = useState("");
  const [turn, setTurn] = useState(0);
  const [room, setRoom] = useState(FIRST);
  const [tab, setTabState] = useState<TabId>(() => (TABS.includes(params.get("tab") as TabId) ? params.get("tab") as TabId : "clothes"));
  const [occasion, setOccasion] = useState("");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  // Ticks belong to the Clothes tab: switching tabs clears them, so a hidden selection can't be worn (spec 032).
  const setTab = (t: TabId) => { setTabState(t); setParam("tab", t === "clothes" ? null : t); setPicked(new Set()); setNaming(false); };
  const [naming, setNaming] = useState(false);
  const [outfitName, setOutfitName] = useState("");
  const [day, setDay] = useState<"today" | "yesterday">("today");
  const [archiving, setArchiving] = useState<Outfit | null>(null);
  const wd = useApi<Wardrobe>("/api/wardrobe?period=30d", ["uses", "items"]);
  const sug = useApi<Suggestions>(`/api/wardrobe/suggest${occasion ? `?occasion=${occasion}` : ""}`, ["uses", "items"]);
  const gate = useGate();
  const w = wd.data;
  // Shoes stand on their own rack (spec 062). They're still part of outfits, laundry and the numbers.
  const all = w?.garments ?? NONE;
  const garments = useMemo(() => all.filter((g) => g.item.collection !== "shoes"), [all]);
  const shoes = useMemo(() => all.filter((g) => g.item.collection === "shoes"), [all]);
  const looking = useDeferredValue(query);
  const kinds = useMemo(() => groupClothes(garments), [garments]);
  const groups = useMemo(() => groupClothes(show === SHOES ? filterClothes(shoes, ALL, looking) : filterClothes(garments, show, looking)), [garments, shoes, show, looking]);
  const end = useCallback((el: HTMLElement | null) => {
    if (!el) return;
    const io = new IntersectionObserver((seen) => { if (seen.some((s) => s.isIntersecting)) setRoom((n) => n + MORE); }, { rootMargin: "800px" });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  const toggle = useCallback((id: string) => setPicked((p) => {
    const n = new Set(p);
    if (n.has(id)) n.delete(id); else n.add(id);
    return n;
  }), []);
  if (!w) {
    return (
      <div className="page wardrobe-page">
        <header className="page-head"><h1>Wardrobe</h1><CatalogNav at="#/wardrobe" /></header>
        {wd.error ? <ErrorState error={wd.error} onRetry={wd.reload} /> : <Skeleton variant="page" label="Loading your wardrobe" />}
      </div>
    );
  }

  async function run(fn: () => Promise<unknown>, message: string, undo?: (result: unknown) => UndoSpec | undefined) {
    try {
      const result = await fn();
      setPicked(new Set());
      changed(message, { scopes: ["uses", "items"], undo: undo?.(result) });
    } catch (e) {
      fail(e);
      throw e;
    }
  }
  /** One write per button at a time (a double tap wears once), with Undo by default. */
  const go = (key: string, fn: () => Promise<unknown>, message: string,
    undo: (result: unknown) => UndoSpec | undefined = byCommit) =>
    void gate.run(key, () => run(fn, message, undo)).catch(() => undefined);
  const busy = gate.busy;

  const wash = garments.filter((g) => g.laundry.state === "needs_wash").length;
  const ids = [...picked];
  const names = w.garments.filter((g) => picked.has(g.item.id)).map((g) => g.item.name);

  /** "Yesterday" is this time yesterday, so a wear logged late at night lands on the right day. */
  const at = () => (day === "yesterday" ? new Date(Date.now() - 24 * 3600 * 1000).toISOString() : undefined);
  const saveOutfit = (e: React.FormEvent) => {
    e.preventDefault();
    const name = outfitName.trim();
    if (!name) return;
    void gate.run("outfit", () => run(() => api.post("/api/outfits", { name, items: ids, occasion: occasion || undefined }), `Saved the outfit “${name}”`)
      .then(() => { setNaming(false); setOutfitName(""); })).catch(() => undefined);   // a refused name stays typed
  };

  const { shelves, more } = firstClothes(groups, room);
  const value = Object.entries(w.totals.value).map(([c, v]) => money(v, c)).join(" + ") || "–";

  return (
    <div className="page wardrobe-page">
      <header className="page-head">
        <div className="closet-title">
          <h1>Wardrobe</h1>
          <p className="muted">{closetLine(garments.length, wash)}</p>
        </div>
        <CatalogNav at="#/wardrobe" />
        <a className="btn" href="#/studio">Improve pictures</a>
        <Button variant="primary" icon="camera" onClick={() => setAdding(true)}>Add from photos</Button>
        <Tabs label="Wardrobe" value={tab} onChange={setTab} idBase="wardrobe" tabs={[
          { id: "clothes", label: "Clothes", count: garments.length },
          { id: "outfits", label: "Outfits", count: w.outfits.length },
          { id: "laundry", label: "Laundry", count: w.laundry.needs_wash.length },
          { id: "stats", label: "Stats" },
        ]} />
      </header>

      {adding && <Suspense fallback={null}><ClosetAdd onClose={() => setAdding(false)} /></Suspense>}

      <ConfirmDialog open={!!archiving} onClose={() => setArchiving(null)} title={`Archive the outfit “${archiving?.name ?? ""}”?`}
        confirmLabel="Archive it" body="Its clothes stay, and the days you wore it stay in the history. Archived outfits can't be brought back from here yet."
        onConfirm={() => archiving && run(() => api.del(`/api/outfits/${archiving.id}`), `Archived ${archiving.name}`)} />

      {tab === "clothes" && (
        <TabPanel idBase="wardrobe" id="clothes">
          {garments.length === 0 ? (
            <EmptyState icon="shirt" title="No clothes yet" actions={<>
              <Button variant="primary" onClick={() => setAdding(true)}>Add from photos</Button>
              <Button onClick={() => openAddItem()}>Type one in</Button></>}>
              <p>Take a photo of each piece, or save the pictures Google Photos already made of them.</p>
            </EmptyState>
          ) : (
            <div className="closet">
              <WearToday sug={sug} season={w.season} occasion={occasion} onOccasion={(o) => { setOccasion(o); setTurn(0); }} turn={turn}
                onNext={() => setTurn((t) => t + 1)} busy={busy("suggestion")} onWear={(s) => go("suggestion",
                  () => s.outfit ? api.post(`/api/outfits/${s.outfit.id}/wear`, {}) : api.post("/api/wardrobe/wear", { items: s.items.map((x) => x.id) }),
                  `Wore today: ${s.outfit?.name ?? s.items.map((x) => x.name).join(", ")}`)} />

              <div className="closet-filter" role="group" aria-label="Show">
                <Chip pressed={show === ALL} onClick={() => setShow(ALL)}>All</Chip>
                {kinds.map((k) => <Chip key={k.id} pressed={show === k.id} onClick={() => setShow(k.id)}>{k.name} <Count n={k.garments.length} /></Chip>)}
                {wash > 0 && <Chip pressed={show === WASH} onClick={() => setShow(WASH)}>Needs a wash <Count n={wash} /></Chip>}
                {shoes.length > 0 && <Chip pressed={show === SHOES} onClick={() => setShow(SHOES)} title="They stand on the shoe rack. Tick a pair here to make it part of an outfit">Shoes <Count n={shoes.length} /></Chip>}
                {garments.length >= SEARCH_FROM && (
                  <input className="input closet-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)}
                    placeholder="Name, colour or tag" aria-label="Find in the wardrobe by name, colour or tag" />)}
              </div>

              {groups.length === 0 && (
                <EmptyState inline title="Nothing matches." actions={<Button size="sm" onClick={() => { setShow(ALL); setQuery(""); }}>Show everything</Button>} />)}
              {shelves.map((g) => (
                <section key={g.id} className="closet-group" aria-label={g.name}
                  style={{ "--n": g.garments.length } as React.CSSProperties}>
                  <h2 className="closet-kind">{g.name} <Count n={g.total} /></h2>
                  <ul className="closet-shelf">
                    {g.garments.map((x) => <GarmentPlate key={x.item.id} g={x} picked={picked.has(x.item.id)} onToggle={toggle} />)}
                  </ul>
                </section>
              ))}
              {more && <div key={room} ref={end} className="closet-end" role="status">Laying out the rest…</div>}
            </div>
          )}
        </TabPanel>
      )}

      {tab === "outfits" && (
        <TabPanel idBase="wardrobe" id="outfits">
        {w.outfits.length === 0 && (
          <EmptyState icon="shirt" title="No outfits yet" actions={<Button onClick={() => setTab("clothes")}>Go to Clothes</Button>}>
            <p>Tick clothes on the Clothes tab, then press “Save as outfit”.</p>
          </EmptyState>
        )}
        <section className="outfits">
          {w.outfits.map((o) => (
            <article key={o.id} className="panel outfit">
              <header className="outfit-head">
                <h2 className="panel-title">{o.name} {o.occasion && <Pill>{o.occasion}</Pill>}</h2>
                <span className="muted small">worn {o.wears}× · {o.last_worn ? `last ${daysAgo(o.last_worn)}` : "not worn yet"}</span>
              </header>
              <ul className="look">{o.items_detail?.map((i) => (
                <li key={i.id}><a href={`#/item/${i.id}`}><span className="plate-pic"><ThingPicture item={i} /></span>{i.name}</a></li>))}</ul>
              <div className="row">
                <Button size="sm" variant="primary" busy={busy(`outfit:${o.id}`)} onClick={() => go(`outfit:${o.id}`, () => api.post(`/api/outfits/${o.id}/wear`, {}), `Wore ${o.name} today`)}>Wear today</Button>
                <Button size="sm" variant="ghost" onClick={() => setArchiving(o)}>Archive</Button>
              </div>
            </article>
          ))}
        </section>
        </TabPanel>
      )}

      {tab === "laundry" && (
        <TabPanel idBase="wardrobe" id="laundry">
        <div className="two-col">
          <section className="panel">
            <h2 className="panel-title">Needs a wash <Count n={w.laundry.needs_wash.length} /></h2>
            {w.laundry.needs_wash.length === 0 ? <EmptyState inline icon="check" title="Everything is clean." /> : (
              <>
                <ul className="queue">{w.laundry.needs_wash.map((g) => (
                  <li key={g.item.id}><span><a href={`#/item/${g.item.id}`}>{g.item.name}</a> <span className="muted small">worn {g.laundry.wears_since_wash}× since washing</span></span></li>
                ))}</ul>
                <Button variant="primary" busy={busy("wash-all")} onClick={() => go("wash-all", () => api.post("/api/laundry", { items: w.laundry.needs_wash.map((g) => g.item.id) }),
                  washedDone(w.laundry.needs_wash.map((g) => g.item.name)))}>Washed all of these</Button>
              </>
            )}
          </section>
          <section className="panel">
            <h2 className="panel-title">Worn, still fine <Count n={w.laundry.worn.length} /></h2>
            {w.laundry.worn.length === 0 && <EmptyState inline title="Nothing worn and waiting." />}
            <ul className="queue">{w.laundry.worn.map((g) => (
              <li key={g.item.id}><span>{g.item.name} <span className="muted small">{g.laundry.wears_since_wash} of {g.laundry.limit} wears</span></span>
                <Button size="sm" variant="ghost" busy={busy(`wash:${g.item.id}`)} onClick={() => go(`wash:${g.item.id}`, () => api.post("/api/laundry", { items: [g.item.id] }), washedDone([g.item.name]))}>Washed</Button></li>
            ))}</ul>
          </section>
        </div>
        </TabPanel>
      )}

      {tab === "stats" && (
        <TabPanel idBase="wardrobe" id="stats">
      <section className="tiles five" aria-label="Wardrobe summary">
        <div className="tile streak-tile">
          {w.wear_streak > 0
            ? <><b>{w.wear_streak} {w.wear_streak === 1 ? "day" : "days"}</b><span>{w.wear_streak === 1 ? "of outfits logged so far" : "in a row with outfits logged"}</span></>
            : <><b>–</b><span>Log today's outfit to start a streak</span></>}
        </div>
        <div className="tile"><b>{Math.round(w.totals.rotation * 100)}%</b><span>of clothes worn in 30 days</span></div>
        <div className="tile"><b>{w.totals.wears_period}</b><span>wears in 30 days</span></div>
        <div className={w.laundry.needs_wash.length ? "tile warn" : "tile"}><b>{w.laundry.needs_wash.length}</b><span>need a wash</span></div>
        <div className="tile"><b>{value}</b><span>wardrobe value</span></div>
      </section>

        <div className="two-col">
          <section className="panel">
            <h2 className="panel-title">Most worn in 30 days</h2>
            <ol className="plain">{w.most_worn.map((g) => (
              <li key={g.item.id}><a href={`#/item/${g.item.id}`}>{g.item.name}</a> <span className="muted small">{g.wears_period}× · {money(g.cost_per_wear, g.purchase?.currency)} per wear</span></li>
            ))}</ol>
            <h2 className="panel-title">By category</h2>
            <ul className="cat-bars">{w.by_category.map((c) => (
              <li key={c.id}><span>{c.name}</span>
                <span className="bar-track"><span className="bar-fill" style={{ width: `${(c.wears_period / Math.max(1, ...w.by_category.map((x) => x.wears_period))) * 100}%` }} /></span>
                <span className="bar-value">{c.wears_period}</span></li>
            ))}</ul>
          </section>
          <section className="panel">
            <h2 className="panel-title">Not worn for {w.not_worn_days}+ days <Count n={w.not_worn.length} /></h2>
            <p className="muted small">Keep, lend, sell or donate? Archiving keeps the history in git.</p>
            <ul className="queue">{w.not_worn.map((g) => (
              <li key={g.item.id}><span><a href={`#/item/${g.item.id}`}>{g.item.name}</a> <span className="muted small">{g.last_worn ? `last worn ${daysAgo(g.last_worn)}` : "never worn"}{g.purchase?.price ? ` · ${money(g.purchase.price, g.purchase.currency)}` : ""}</span></span>
                <Button size="sm" variant="ghost" busy={busy(`archive:${g.item.id}`)} onClick={() => go(`archive:${g.item.id}`, () => api.del(`/api/items/${g.item.id}`), archivedDone(g.item.name),
                  () => undoArchive(g.item.id, g.item.name))}>Archive</Button></li>
            ))}</ul>
          </section>
        </div>
        </TabPanel>
      )}
      {tab === "clothes" && picked.size > 0 && (
        <div className="bulkbar wardrobe-bar" role="region" aria-label="Selected clothes">
          {naming ? (
            <form className="outfit-name" onSubmit={saveOutfit}>
              <label className="sr-only" htmlFor="outfit-name">Name the outfit ({names.join(", ")})</label>
              <input id="outfit-name" className="input" autoFocus maxLength={60} placeholder="Name it: Office blue" value={outfitName}
                onChange={(e) => setOutfitName(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setNaming(false); } }} />
              <Button type="submit" size="sm" variant="primary" busy={busy("outfit")} disabled={!outfitName.trim()} hint="Type a name">Save outfit</Button>
              <Button size="sm" variant="ghost" onClick={() => setNaming(false)}>Cancel</Button>
            </form>
          ) : (
            <>
              <strong className="bar-count">{picked.size} selected</strong>
              <Segmented label="When" value={day} onChange={setDay} options={[{ id: "today", label: "Today" }, { id: "yesterday", label: "Yesterday" }]} />
              <Button size="sm" variant="primary" busy={busy("wear")} onClick={() => go("wear", () => api.post("/api/wardrobe/wear", { items: ids, worn_at: at() }), woreDone(names, day))}>
                {day === "today" ? "Wore today" : "Wore yesterday"}</Button>
              <Button size="sm" busy={busy("wash")} onClick={() => go("wash", () => api.post("/api/laundry", { items: ids, washed_at: at() }), washedDone(names, day))}>Washed</Button>
              <Button size="sm" onClick={() => setNaming(true)}>Save as outfit</Button>
              <a className="btn btn-small bar-wide" href={studioFor(ids)}>Improve pictures</a>
              <Button size="sm" variant="ghost" onClick={() => setPicked(new Set())}>Clear</Button>
            </>
          )}
        </div>
      )}
    </div>
  );
}

type Suggestion = Suggestions["suggestions"][number];

/** One outfit at a time, as pictures: wear it, or see another. */
function WearToday({ sug, season, occasion, onOccasion, turn, onNext, onWear, busy }: {
  sug: ReturnType<typeof useApi<Suggestions>>; season: string; occasion: string; onOccasion: (o: string) => void;
  turn: number; onNext: () => void; onWear: (s: Suggestion) => void; busy: boolean;
}) {
  return (
    <section className="panel wear-today" aria-labelledby="wear-today">
      <header className="wear-head">
        <h2 id="wear-today" className="panel-title">What to wear <span className="muted small">{season}</span></h2>
        <select className="select" aria-label="Occasion" value={occasion} onChange={(e) => onOccasion(e.target.value)}>
          {OCCASIONS.map((o) => <option key={o} value={o}>{o ? o[0].toUpperCase() + o.slice(1) : "Any occasion"}</option>)}
        </select>
      </header>
      <Async q={sug} inline skeleton={<Skeleton variant="list" count={2} />}>{(sd) => {
        if (!sd.suggestions.length) return <EmptyState inline title="Nothing clean fits. Time for laundry?" />;
        const s = sd.suggestions[turn % sd.suggestions.length];
        return (
          <div className="wear-body">
            <ul className="look">{s.items.map((i) => (
              <li key={i.id}><a href={`#/item/${i.id}`}><span className="plate-pic"><ThingPicture item={i} /></span>{i.name}</a></li>))}</ul>
            <div className="wear-say" aria-live="polite">
              <p className="suggestion-title">{s.outfit?.name ?? "New combination"}</p>
              <p className="muted small">{s.reason}</p>
              <div className="row">
                <Button size="sm" variant="primary" busy={busy} onClick={() => onWear(s)}>Wear this today</Button>
                {sd.suggestions.length > 1 && <Button size="sm" variant="ghost" onClick={onNext}>Show another</Button>}
              </div>
            </div>
          </div>
        );
      }}</Async>
    </section>
  );
}

/** One garment on the shelf: its picture (press to pick it), its name (press to open it), its tag, and a word only when
 * there's something to do about it. */
const GarmentPlate = memo(function GarmentPlate({ g, picked, onToggle }: { g: Garment; picked: boolean; onToggle: (id: string) => void }) {
  return (
    <li className={picked ? "plate picked" : "plate"}>
      <label className="plate-pic">
        <input type="checkbox" checked={picked} onChange={() => onToggle(g.item.id)} aria-label={`Select ${g.item.name}`} />
        <ThingPicture item={g.item} />
      </label>
      <a className="plate-name" href={`#/item/${g.item.id}`}>{g.item.name}</a>
      <span className="plate-meta"><span className="plate-tag" title="This garment's tag: type it in the search box to find it">{g.tag}</span>
        {g.laundry.state === "needs_wash" && <span className="plate-wash">needs a wash</span>}</span>
    </li>
  );
});
