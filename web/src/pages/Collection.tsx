import { lazy, memo, Suspense, useCallback, useDeferredValue, useMemo, useState } from "react";
import { api, useApi } from "../api";
import { useApp, type UndoSpec } from "../app-context";
import { CatalogNav } from "../components/CatalogNav";
import { PlacePicker } from "../components/PlacePicker";
import { ThingPicture } from "../components/ThingPicture";
import { Button, Chip, Count, Dialog, EmptyState, ErrorState, Segmented, Skeleton } from "../components/ui";
import { daysAgo } from "../format";
import { collectionWords, countOf } from "../lib/catalog";
import { ALL, filterClothes, groupClothes } from "../lib/closet";
import { usedDone, woreDone } from "../lib/copy";
import { useTitle } from "../lib/route";
import { studioFor } from "../lib/studio";
import { undoCommit, useGate } from "../lib/undo";
import type { CollectionAnswer, Garment } from "../types";

const ClosetAdd = lazy(() => import("../components/ClosetAdd"));
const SEARCH_FROM = 9;
const NONE: Garment[] = [];

/** The shoe rack and the desk (spec 062): every pair or thing as a picture, where it is, and when you last used it.
 * The wardrobe has a page of its own, with outfits and laundry. */
export function CollectionPage({ id }: { id: "shoes" | "desk" }) {
  const words = collectionWords(id);
  useTitle(words.name);
  const { changed, fail, openAddItem } = useApp();
  const q = useApi<CollectionAnswer>(`/api/collections/${id}?period=30d`, ["items", "uses", "categories", "places"]);
  const [adding, setAdding] = useState(false);
  const [show, setShow] = useState(ALL);
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [day, setDay] = useState<"today" | "yesterday">("today");
  const [moving, setMoving] = useState(false);
  const [place, setPlace] = useState("");
  const gate = useGate();
  const looking = useDeferredValue(query);
  const things = q.data?.things ?? NONE;
  const kinds = useMemo(() => groupClothes(things), [things]);
  const groups = useMemo(() => groupClothes(filterClothes(things, show, looking)), [things, show, looking]);
  const toggle = useCallback((x: string) => setPicked((p) => { const n = new Set(p); if (n.has(x)) n.delete(x); else n.add(x); return n; }), []);

  if (!q.data) {
    return (
      <div className="page catalog-page"><header className="page-head"><h1>{words.name}</h1><CatalogNav at={words.hash} /></header>
        {q.error ? <ErrorState error={q.error} onRetry={q.reload} /> : <Skeleton variant="page" label={`Loading the ${words.name.toLowerCase()}`} />}</div>
    );
  }
  const chosen = things.filter((t) => picked.has(t.item.id));
  const names = chosen.map((t) => t.item.name), ids = chosen.map((t) => t.item.id);
  const idle = things.filter((t) => t.days_since_worn === null || t.days_since_worn >= 60).length;

  const go = (key: string, message: string, fn: () => Promise<unknown>, scopes: ("items" | "uses" | "places")[], undo?: (r: unknown) => UndoSpec | undefined) =>
    void gate.run(key, async () => {
      try {
        const r = await fn();
        setPicked(new Set());
        setMoving(false);
        changed(message, { scopes, undo: undo ? undo(r) : undoCommit((r as { commit?: string | null })?.commit, scopes) });
      } catch (e) { fail(e); }
    });
  const use = () => go("use", id === "shoes" ? woreDone(names, day) : usedDone(names), () => api.post(id === "shoes" ? "/api/wardrobe/wear" : "/api/uses", { items: ids, ...(id === "shoes" && day === "yesterday" ? { worn_at: new Date(Date.now() - 24 * 3600 * 1000).toISOString() } : {}) }), ["uses", "items"]);
  const move = () => go("move", `Moved ${names.length === 1 ? names[0] : countOf(names.length, words)}`,
    () => api.post("/api/sightings/bulk", { items: ids, location: place, source: "placed" }), ["items", "places"]);
  const takeOff = () => go("off", `Took ${names.length === 1 ? names[0] : countOf(names.length, words)} off the desk`,
    () => api.post<{ was: Record<string, string | null> }>("/api/collections", { items: Object.fromEntries(ids.map((x) => [x, "none"])) }), ["items"],
    (r) => ({ run: () => api.post("/api/collections", { items: (r as { was: object }).was }), done: "Back on the desk.", scopes: ["items"] }));

  return (
    <div className="page catalog-page">
      <header className="page-head">
        <div className="closet-title">
          <h1>{words.name}</h1>
          <p className="muted">{things.length ? countOf(things.length, words) : "Nothing here yet"}{idle > 0 && things.length > 0 && `, ${idle} not ${id === "shoes" ? "worn" : "used"} for 60 days`}</p>
        </div>
        <CatalogNav at={words.hash} />
        <a className="btn" href="#/studio">Improve pictures</a>
        <Button variant="primary" icon="camera" onClick={() => setAdding(true)}>Add from photos</Button>
      </header>
      {adding && <Suspense fallback={null}><ClosetAdd collection={id} onClose={() => setAdding(false)} /></Suspense>}

      {things.length === 0 ? (
        <EmptyState icon={id === "shoes" ? "shoe" : "desk"} title={`The ${words.name.toLowerCase()} is empty`} actions={<>
          <Button variant="primary" onClick={() => setAdding(true)}>Add from photos</Button><Button onClick={() => openAddItem()}>Type one in</Button></>}>
          <p>{words.empty}</p>
        </EmptyState>
      ) : (
        <div className="closet">
          {(kinds.length > 1 || things.length >= SEARCH_FROM) && (
            <div className="closet-filter" role="group" aria-label="Show">
              {kinds.length > 1 && <Chip pressed={show === ALL} onClick={() => setShow(ALL)}>All</Chip>}
              {kinds.length > 1 && kinds.map((k) => <Chip key={k.id} pressed={show === k.id} onClick={() => setShow(k.id)}>{k.name} <Count n={k.garments.length} /></Chip>)}
              {things.length >= SEARCH_FROM && <input className="input closet-search" type="search" value={query} onChange={(e) => setQuery(e.target.value)}
                placeholder="Name, colour or tag" aria-label={`Find in the ${words.name.toLowerCase()} by name, colour or tag`} />}
            </div>
          )}
          {groups.length === 0 && <EmptyState inline title="Nothing matches." actions={<Button size="sm" onClick={() => { setShow(ALL); setQuery(""); }}>Show everything</Button>} />}
          {groups.map((g) => (
            <section key={g.id} className="closet-group" aria-label={g.name} style={{ "--n": g.garments.length } as React.CSSProperties}>
              {kinds.length > 1 && <h2 className="closet-kind">{g.name} <Count n={g.garments.length} /></h2>}
              <ul className={`closet-shelf shelf-${id}`}>{g.garments.map((t) => <Plate key={t.item.id} t={t} shoes={id === "shoes"} picked={picked.has(t.item.id)} onToggle={toggle} />)}</ul>
            </section>
          ))}
        </div>
      )}

      {picked.size > 0 && (
        <div className="bulkbar wardrobe-bar" role="region" aria-label={`Selected ${words.many}`}>
          <strong className="bar-count">{picked.size} selected</strong>
          {id === "shoes" && <Segmented label="When" value={day} onChange={setDay} options={[{ id: "today", label: "Today" }, { id: "yesterday", label: "Yesterday" }]} />}
          <Button size="sm" variant="primary" busy={gate.busy("use")} onClick={use}>{id === "shoes" && day === "yesterday" ? "Wore yesterday" : words.verb}</Button>
          <Button size="sm" onClick={() => { setPlace(""); setMoving(true); }}>Move to…</Button>
          {id === "desk" && <Button size="sm" busy={gate.busy("off")} onClick={takeOff}>Take off the desk</Button>}
          <a className="btn btn-small bar-wide" href={studioFor(ids)}>Improve pictures</a>
          <Button size="sm" variant="ghost" onClick={() => setPicked(new Set())}>Clear</Button>
        </div>
      )}
      <Dialog open={moving} onClose={() => setMoving(false)} title={`Where ${names.length === 1 ? `is ${names[0]}` : "are they"} now?`}>
        <form onSubmit={(e) => { e.preventDefault(); if (place) move(); }}>
          <div className="field"><label htmlFor="collection-place">Place</label>
            <PlacePicker id="collection-place" value={place} onChange={setPlace} autoFocus placeholder="Type a place: rack, desk, drawer…" /></div>
          <div className="form-actions"><Button variant="ghost" onClick={() => setMoving(false)}>Cancel</Button>
            <Button type="submit" variant="primary" disabled={!place} hint="Choose a place" busy={gate.busy("move")}>Save</Button></div>
        </form>
      </Dialog>
    </div>
  );
}

/** One pair or thing: its picture (press to pick it), its name (press to open it), where it is, and how long since you used it. */
const Plate = memo(function Plate({ t, shoes, picked, onToggle }: { t: Garment; shoes: boolean; picked: boolean; onToggle: (id: string) => void }) {
  const last = t.last_worn ? daysAgo(t.last_worn) : shoes ? "never worn" : "not used yet";
  return (
    <li className={picked ? "plate picked" : "plate"}>
      <label className="plate-pic">
        <input type="checkbox" checked={picked} onChange={() => onToggle(t.item.id)} aria-label={`Select ${t.item.name}`} />
        <ThingPicture item={t.item} />
      </label>
      <a className="plate-name" href={`#/item/${t.item.id}`}>{t.item.name}</a>
      <span className="plate-where">{t.item.location?.phrase ?? "Not placed yet"}</span>
      <span className="plate-meta"><span>{last}</span>{shoes && t.wears_total > 0 && <span>worn {t.wears_total}×</span>}</span>
    </li>
  );
});
