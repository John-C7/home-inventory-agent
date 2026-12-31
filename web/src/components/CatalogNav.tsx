import { COLLECTIONS } from "../lib/catalog";

/** The catalog's own tabs: real pages, so each is a link. */
export function CatalogNav({ at }: { at: string }) {
  return (
    <nav className="catalog-nav" aria-label="Catalog">
      <a href="#/catalog" aria-current={at === "#/catalog" ? "page" : undefined}>Everything</a>
      {COLLECTIONS.map((c) => <a key={c.id} href={c.hash} aria-current={at === c.hash ? "page" : undefined}>{c.name}</a>)}
    </nav>
  );
}
