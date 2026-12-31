import { lazy, Suspense, useState } from "react";
import { useApi } from "../api";
import { CatalogNav } from "../components/CatalogNav";
import { ThingPicture } from "../components/ThingPicture";
import { Async, Button, Skeleton } from "../components/ui";
import { collectionLine, COLLECTIONS } from "../lib/catalog";
import { useTitle } from "../lib/route";
import type { CollectionId, CollectionsAnswer } from "../types";

const ClosetAdd = lazy(() => import("../components/ClosetAdd"));

/** The catalog's front page (spec 062): one cabinet with a rail, a rack and a desk, and what you used last on each. */
export function CatalogPage() {
  useTitle("Catalog");
  const q = useApi<CollectionsAnswer>("/api/collections", ["items", "uses", "categories"]);
  const [adding, setAdding] = useState<CollectionId | null>(null);
  return (
    <div className="page catalog-page">
      <header className="page-head"><h1>Catalog</h1><CatalogNav at="#/catalog" /></header>
      {adding && <Suspense fallback={null}><ClosetAdd collection={adding} onClose={() => setAdding(null)} /></Suspense>}
      <Async q={q} skeleton={<Skeleton variant="page" label="Opening the cabinet" />}>{(d) => (
        <div className="cabinet">
          {COLLECTIONS.map((words) => {
            const c = d.collections.find((x) => x.id === words.id)!;
            return (
              <section key={c.id} className="cabinet-part" data-kind={c.id} aria-labelledby={`part-${c.id}`}>
                <header className="cabinet-label">
                  <h2 id={`part-${c.id}`}><a href={words.hash}>{words.name}</a></h2>
                  <p className="small">{collectionLine(c.count, c.pictured, words)}</p>
                  <Button size="sm" icon="camera" onClick={() => setAdding(c.id)} aria-label={`Add to ${words.name.toLowerCase()} from photos`}>Add from photos</Button>
                </header>
                {c.items.length ? (
                  <ul className="cabinet-things">
                    {c.items.map((i) => (
                      <li key={i.id}><a href={`#/item/${i.id}`} title={i.name}><ThingPicture item={i} /><span className="sr-only">{i.name}</span></a></li>
                    ))}
                  </ul>
                ) : <p className="cabinet-empty muted">{words.empty}</p>}
              </section>
            );
          })}
        </div>
      )}</Async>
      <p className="muted small">Everything you track, with or without a picture, is under <a href="#/items">All things</a>.</p>
    </div>
  );
}
