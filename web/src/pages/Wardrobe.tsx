import { useState } from "react";
import { api, useApi } from "../api";
import { useApp, type UndoSpec } from "../app-context";
import { Async, Button, ConfirmDialog, Count, EmptyState, ErrorState, Pill, Segmented, Skeleton, TabPanel, Tabs, type Tone } from "../components/ui";
import { daysAgo, LAUNDRY_LABEL, money } from "../format";
import { archivedDone, washedDone, woreDone } from "../lib/copy";
import { setParam, useTitle } from "../lib/route";
import { undoArchive, undoCommit, useGate } from "../lib/undo";
import type { Garment, Outfit, Suggestions, Wardrobe } from "../types";

type TabId = "clothes" | "outfits" | "laundry" | "stats";
const TABS: TabId[] = ["clothes", "outfits", "laundry", "stats"];
const OCCASIONS = ["", "work", "casual", "sport", "formal"];
const LAUNDRY_TONE: Record<string, Tone | undefined> = { clean: "ok", worn: undefined, needs_wash: "warn" };

/** Undo for a wear or a wash: the server retracts what that commit logged (spec 028). */
const byCommit = (r: unknown): UndoSpec | undefined =>
  undoCommit((r as { commit?: string | null } | undefined)?.commit, ["uses", "items"]);

export function WardrobePage({ params }: { params: URLSearchParams }) {
  useTitle("Wardrobe");
  const { changed, fail, openAddItem } = useApp();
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
  if (!w) {
    return (
      <div className="page wardrobe-page">
        <header className="page-head"><h1>Wardrobe</h1></header>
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

  const toggle = (id: string) => setPicked((p) => {
    const n = new Set(p);
    if (n.has(id)) n.delete(id); else n.add(id);
    return n;
  });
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

  const byCat = new Map<string, Garment[]>();
  const SLOT_ORDER = ["top", "bottom", "outer", "shoes", "extra"];
  const ordered = [...w.garments].sort((a, b) => (SLOT_ORDER.indexOf(a.slot ?? "extra") - SLOT_ORDER.indexOf(b.slot ?? "extra"))
    || a.item.name.localeCompare(b.item.name));
  for (const g of ordered) {
    const key = g.item.category_path.slice(1).join(" › ") || "Clothing";
    byCat.set(key, [...(byCat.get(key) ?? []), g]);
  }
  const value = Object.entries(w.totals.value).map(([c, v]) => money(v, c)).join(" + ") || "–";

  return (
    <div className="page wardrobe-page">
      <header className="page-head">
        <h1>Wardrobe</h1>
        <Tabs label="Wardrobe" value={tab} onChange={setTab} idBase="wardrobe" tabs={[
          { id: "clothes", label: "Clothes", count: w.totals.garments },
          { id: "outfits", label: "Outfits", count: w.outfits.length },
          { id: "laundry", label: "Laundry", count: w.laundry.needs_wash.length },
          { id: "stats", label: "Stats" },
        ]} />
      </header>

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

      <ConfirmDialog open={!!archiving} onClose={() => setArchiving(null)} title={`Archive the outfit “${archiving?.name ?? ""}”?`}
        confirmLabel="Archive it" body="Its clothes stay, and the days you wore it stay in the history. Archived outfits can't be brought back from here yet."
        onConfirm={() => archiving && run(() => api.del(`/api/outfits/${archiving.id}`), `Archived ${archiving.name}`)} />

      {tab === "clothes" && (
        <TabPanel idBase="wardrobe" id="clothes">
        <div className="two-col wide-left">
          <div className="stack">
            {w.garments.length === 0 && (
              <EmptyState icon="shirt" title="No clothes yet" actions={<Button onClick={() => openAddItem()}>Add a garment</Button>}>
                <p>Anything in the Clothing category shows up here.</p>
              </EmptyState>
            )}
            {[...byCat.entries()].map(([cat, gs]) => (
              <section key={cat} className="panel">
                <h2 className="panel-title">{cat} <Count n={gs.length} /></h2>
                <div className="garments">
                  {gs.map((g) => <GarmentCard key={g.item.id} g={g} picked={picked.has(g.item.id)} onToggle={() => toggle(g.item.id)} />)}
                </div>
              </section>
            ))}
          </div>
          <section className="panel sticky what-to-wear">
            <h2 className="panel-title">What to wear <span className="muted small">{w.season}</span></h2>
            <label className="field"><span>Occasion</span>
              <select className="select" value={occasion} onChange={(e) => setOccasion(e.target.value)}>
                {OCCASIONS.map((o) => <option key={o} value={o}>{o || "Any"}</option>)}
              </select>
            </label>
            <Async q={sug} inline skeleton={<Skeleton variant="list" count={3} />}>{(sd) => sd.suggestions.length === 0
              ? <EmptyState inline title="Nothing clean fits. Time for laundry?" />
              : (
                <ol className="suggestions">
                  {sd.suggestions.map((s, i) => {
                    const what = s.outfit?.name ?? s.items.map((x) => x.name).join(", ");
                    return (
                      <li key={i} className="card-well">
                        <p className="suggestion-title">{s.outfit ? s.outfit.name : "New combination"} <Pill>{s.kind}</Pill></p>
                        <p className="small">{s.items.map((it) => it.name).join(" · ")}</p>
                        <p className="muted small">{s.reason}</p>
                        <Button size="sm" busy={busy(`suggestion:${i}`)} onClick={() => go(`suggestion:${i}`,
                          () => s.outfit ? api.post(`/api/outfits/${s.outfit.id}/wear`, {}) : api.post("/api/wardrobe/wear", { items: s.items.map((x) => x.id) }),
                          `Wore today: ${what}`)}>Wear this today</Button>
                      </li>
                    );
                  })}
                </ol>
              )}</Async>
          </section>
        </div>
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
              <ul className="plain small">{o.items_detail?.map((i) => <li key={i.id}><a href={`#/item/${i.id}`}>{i.name}</a> <span className="muted">{i.category_path.at(-1)}</span></li>)}</ul>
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
              <Button size="sm" variant="ghost" onClick={() => setPicked(new Set())}>Clear</Button>
            </>
          )}
        </div>
      )}
    </div>
  );
}

function GarmentCard({ g, picked, onToggle }: { g: Garment; picked: boolean; onToggle: () => void }) {
  const state = g.laundry.state;
  return (
    <label className={picked ? "garment picked" : "garment"}>
      <input type="checkbox" checked={picked} onChange={onToggle} aria-label={`Select ${g.item.name}`} />
      <span className="swatch" style={{ background: cssColour(g.item.color) }} aria-hidden="true" />
      <span className="garment-body">
        <a href={`#/item/${g.item.id}`} className="garment-name" onClick={(e) => e.stopPropagation()}>{g.item.name}</a>
        <span className="garment-meta">
          {g.wears_period}× in 30 d · {g.last_worn ? daysAgo(g.last_worn) : "never worn"}
          {g.cost_per_wear !== null && ` · ${money(g.cost_per_wear, g.purchase?.currency)}/wear`}
        </span>
      </span>
      {state !== "n/a" && <Pill tone={LAUNDRY_TONE[state]}>{LAUNDRY_LABEL[state]}</Pill>}
    </label>
  );
}

const COLOURS: Record<string, string> = {
  white: "#f4f4f2", black: "#1c1c1e", navy: "#1f2d4d", grey: "#8a8f98", charcoal: "#3b3f45", blue: "#3563a8",
  "light blue": "#9cc0e8", beige: "#d9c7a7", olive: "#6b6b3a", brown: "#6e4a2f", green: "#3f7d4e", gold: "#c9a54b",
};
function cssColour(c: string): string {
  return COLOURS[c?.toLowerCase()] ?? "var(--surface-2)";
}
