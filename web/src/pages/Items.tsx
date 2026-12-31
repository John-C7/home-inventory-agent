import { useEffect, useMemo, useState } from "react";
import { api, useApi, type ApiState } from "../api";
import { useApp } from "../app-context";
import { PhotoPick } from "../components/PhotoPick";
import { PlacePicker } from "../components/PlacePicker";
import { ThingPlate } from "../components/ThingPicture";
import { Async, Button, Chip, Count, EmptyState, IconButton, MenuButton, PlaceSelect, Pill, Skeleton } from "../components/ui";
import { ago, findPlace } from "../format";
import { touchedWords } from "../lib/answer";
import { archivedDone, bulkDone, sightingDone } from "../lib/copy";
import { eligibleTargetContainers, filterAndSortItems, pruneSelected, type InvFilter, type ItemsSort } from "../lib/itemsFilter";
import { useMedia } from "../lib/media";
import { setParam, useTitle } from "../lib/route";
import { buildRestockList } from "../lib/settings";
import { useGate, undoCommit, undoContainerPut } from "../lib/undo";
import type { Category, HotItem, Item } from "../types";

const SORTS: ItemsSort[] = ["name", "-name", "seen", "-seen"];
const SORT_LABEL: Record<ItemsSort, string> = { name: "Name, A to Z", "-name": "Name, Z to A", seen: "Last seen or used, newest first", "-seen": "Last seen or used, oldest first" };

function CategoryTree({ nodes, active, onPick }: { nodes: Category[]; active: string; onPick: (id: string) => void }) {
  return (
    <ul className="tree">
      {nodes.map((c) => (
        <li key={c.id}>
          <button type="button" className="tree-btn" aria-pressed={active === c.id} onClick={() => onPick(c.id)}>
            <span>{c.name}</span><Count n={c.item_count} />
          </button>
          {c.children.length > 0 && <CategoryTree nodes={c.children} active={active} onPick={onPick} />}
        </li>
      ))}
    </ul>
  );
}

/** On a phone the tree is a row of chips: the top level, then the chosen category's own children. */
function CategoryChips({ tree, active, onPick }: { tree: Category[]; active: string; onPick: (id: string) => void }) {
  const path: Category[] = [];
  const find = (nodes: Category[]): boolean => nodes.some((c) => {
    path.push(c);
    if (c.id === active || find(c.children)) return true;
    path.pop();
    return false;
  });
  if (active) find(tree);
  const rows = [tree, ...path.filter((c) => c.children.length).map((c) => c.children)];
  return (
    <nav className="cat-chips" aria-label="Filter by category">
      {rows.map((nodes, depth) => (
        <div key={depth} className="chip-scroll">
          {depth === 0 && <Chip pressed={active === ""} onClick={() => onPick("")}>All</Chip>}
          {nodes.filter((c) => c.item_count > 0 || c.id === active || path.includes(c)).map((c) => (
            <Chip key={c.id} pressed={active === c.id || (depth < rows.length - 1 && path[depth]?.id === c.id)}
              onClick={() => onPick(active === c.id ? (c.parent ?? "") : c.id)}>
              {c.name} <span className="muted">{c.item_count}</span>
            </Chip>
          ))}
        </div>
      ))}
    </nav>
  );
}

/** "21 d ago · worn yesterday" */
function SeenWhen({ i, empty }: { i: Item; empty: string }) {
  if (!i.last_seen && !i.last_touched) return <>{empty}</>;
  return (
    <>
      <span className="nowrap">{i.last_seen ? ago(i.last_seen.at) : "not seen"}</span>
      {i.last_touched && <> · <span className="touched nowrap">{touchedWords(i.last_touched)}</span></>}
    </>
  );
}

export function ItemsPage({ params }: { params: URLSearchParams }) {
  useTitle("All things");
  const { categories, places, changed, fail, toast, openAddItem, openAddMany, openLog } = useApp();
  const phone = useMedia("(max-width: 559.98px)");          // rows become cards
  const narrow = useMedia("(max-width: 1039.98px)");         // the category tree becomes chips
  // Every filter is in the address (spec 029), so opening a thing and coming Back finds the same list.
  const [category, setCategoryState] = useState(params.get("category") ?? "");
  const [place, setPlaceState] = useState(params.get("location") ?? "");
  const [text, setTextState] = useState(params.get("q") ?? "");
  const [sort, setSortState] = useState<ItemsSort>(() => (SORTS.includes(params.get("sort") as ItemsSort) ? params.get("sort") as ItemsSort : "name"));
  const [archived, setArchivedState] = useState(params.get("archived") === "1");
  const [invFilter, setInvFilter] = useState<InvFilter>(() => {
    const f = params.get("filter") as InvFilter | null;
    return f && ["all", "hot", "containers", "out_of_place", "low_stock", "on_loan"].includes(f) ? f : "all";
  });
  const setCategory = (c: string) => { setCategoryState(c); setParam("category", c || null); };
  const setPlace = (p: string) => { setPlaceState(p); setParam("location", p || null); };
  const setText = (t: string) => { setTextState(t); setParam("q", t.trim() ? t : null); };
  const setSort = (s: ItemsSort) => { setSortState(s); setParam("sort", s === "name" ? null : s); };
  const setArchived = (a: boolean) => { setArchivedState(a); setParam("archived", a ? "1" : null); };
  const changeInvFilter = (f: InvFilter) => { setInvFilter(f); setParam("filter", f === "all" ? null : f); };

  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [target, setTarget] = useState("");
  const [packTarget, setPackTarget] = useState("");
  const [packing, setPacking] = useState(false);
  const query = new URLSearchParams();
  if (category) query.set("category", category);
  if (place) query.set("location", place);
  if (archived) query.set("include_archived", "true");
  const items = useApi<Item[]>(`/api/items?${query}`, ["items"]);
  const hot = useApi<HotItem[]>(invFilter === "hot" ? "/api/items/hot?limit=50" : null, ["items", "uses"]);
  const allContainers = useApi<Item[]>(
    selected.size > 0 && (category || place) ? "/api/items" : null,
    ["items"],
  );
  const [moving, setMoving] = useState(false);
  const gate = useGate();

  const shown = useMemo(
    () =>
      filterAndSortItems({
        baseItems: items.data ?? [],
        hotItems: hot.data,
        invFilter,
        text,
        sort,
      }),
    [items.data, hot.data, invFilter, text, sort],
  );
  const listState: ApiState<Item[]> =
    invFilter === "hot"
      ? {
          data: items.data !== undefined && hot.data !== undefined ? items.data : undefined,
          error: items.error ?? hot.error,
          loading: items.loading || hot.loading,
          reload: () => { items.reload(); hot.reload(); },
        }
      : items;
  useEffect(() => {
    if (!listState.data) return;
    setSelected((prev) => pruneSelected(prev, shown));
  }, [listState.data, shown]);
  const selectable = shown.filter((i) => !i.archived);
  const packOptions = useMemo(
    () => eligibleTargetContainers(allContainers.data ?? items.data ?? [], selected),
    [allContainers.data, items.data, selected],
  );
  const validPackTarget = packOptions.some((c) => c.id === packTarget) ? packTarget : "";
  const filtered = !!(category || place || text.trim() || invFilter !== "all");

  const toggle = (id: string) => setSelected((prev) => {
    const next = new Set(prev);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });

  async function moveSelected() {
    if (moving || packing) return;
    setMoving(true);
    try {
      const res = await api.post<{ count: number; commit: string | null }>("/api/sightings/bulk",
        { items: [...selected], location: target });
      const names = (items.data ?? []).filter((i) => selected.has(i.id)).map((i) => i.name);
      changed(bulkDone(names, findPlace(places, target)?.phrase ?? "the new place", res.count),
        { scopes: ["items"], undo: undoCommit(res.commit, ["items"]) });
      setSelected(new Set());
      setTarget("");
    } catch (e) {
      fail(e, moveSelected);
    } finally {
      setMoving(false);
    }
  }

  async function packSelected() {
    if (packing || !validPackTarget || selected.size === 0) return;
    const cid = validPackTarget;
    const ids = [...selected];
    const box = packOptions.find((c) => c.id === cid);
    const boxName = box?.name ?? "container";
    setPacking(true);
    try {
      const res = await api.post<{ container: string; action: string; count: number; commit: string | null }>(
        `/api/containers/${encodeURIComponent(cid)}/items`,
        { action: "put", items: ids },
      );
      const msg = ids.length === 1
        ? `Packed ${items.data?.find((i) => i.id === ids[0])?.name ?? "item"} inside ${boxName}`
        : `Packed ${res.count} things inside ${boxName}`;
      changed(msg, {
        scopes: ["items", "places"],
        undo: res.commit ? undoContainerPut(cid, boxName, ids, ["items", "places"]) : undefined,
      });
      setSelected(new Set());
      setPackTarget("");
    } catch (e) {
      fail(e, packSelected);
    } finally {
      setPacking(false);
    }
  }

  function restore(i: Item) {
    void gate.run(`restore:${i.id}`, async () => {
      try {
        await api.patch(`/api/items/${encodeURIComponent(i.id)}`, { archived: false });
        changed(`${i.name} is back.`, {
          scopes: ["items", "categories"],
          undo: { run: () => api.del(`/api/items/${encodeURIComponent(i.id)}`), done: archivedDone(i.name), scopes: ["items", "categories"] },
        });
      } catch (e) {
        fail(e, () => restore(i));
      }
    });
  }

  function confirmHere(i: Item) {
    if (!i.last_seen) return;
    void gate.run(`confirm:${i.id}`, async () => {
      try {
        const r = await api.post<{ commit: string | null }>("/api/sightings", { item: i.id, location: i.last_seen!.location });
        changed(sightingDone(i.name, i.location?.phrase ?? "there"), { scopes: ["items"], undo: undoCommit(r.commit, ["items"]) });
      } catch (e) {
        fail(e, () => confirmHere(i));
      }
    });
  }

  function stepStock(i: Item, delta: number) {
    const prevQty = i.inventory?.quantity ?? 0;
    void gate.run(`stock:${i.id}`, async () => {
      try {
        const r = await api.post<Item & { commit: string | null }>(`/api/items/${encodeURIComponent(i.id)}/stock`, { delta });
        const q = r.inventory?.quantity ?? 0;
        const unit = r.inventory?.unit ? ` ${r.inventory.unit}` : "";
        changed(`${i.name}: stock is now ${q}${unit}`, {
          scopes: ["items"],
          undo: {
            run: () => api.post(`/api/items/${encodeURIComponent(i.id)}/stock`, { quantity: prevQty }),
            done: `Put ${i.name} stock back to ${prevQty}${unit}`,
            scopes: ["items"],
          },
        });
      } catch (e) {
        fail(e, () => stepStock(i, delta));
      }
    });
  }

  const restockText = useMemo(() => buildRestockList(items.data ?? []), [items.data]);

  async function copyRestockList() {
    if (!restockText) return;
    try {
      if (!navigator.clipboard?.writeText) throw new Error("no clipboard");
      await navigator.clipboard.writeText(restockText);
      toast("Copied restock list to clipboard.");
    } catch {
      toast({ text: `Restock list:\n${restockText}`, duration: null });
    }
  }

  const confirmButton = (i: Item) => !i.archived && i.last_seen && !i.loan && (
    <IconButton icon="check" label={`Confirm ${i.name} is still at ${i.location?.phrase ?? "its place"}`}
      onClick={() => confirmHere(i)} />
  );
  const moveButton = (i: Item) => !i.archived && (
    <IconButton icon="pin" label={i.last_seen ? `Moved ${i.name}…` : `Log where ${i.name} is…`}
      onClick={() => openLog(i.id, i.name, "moved")} className="row-move" />
  );
  const restoreButton = (i: Item) => i.archived && (
    <Button size="sm" busy={gate.busy(`restore:${i.id}`)} onClick={() => restore(i)}>Restore</Button>
  );
  const itemBadges = (i: Item) => {
    const qty = i.inventory?.quantity;
    const min = i.inventory?.min_quantity;
    const low = qty != null && min != null && qty <= min;
    return (
      <>
        {i.importance === "critical" && <> <Pill tone="crit">critical</Pill></>}
        {i.is_container && <> <Pill tone="accent">{i.contents_count ?? 0} inside</Pill></>}
        {i.container_item && <> <Pill>in {i.container_item.name}</Pill></>}
        {i.away_from_home && <> <Pill tone="warn">out of place</Pill></>}
        {qty != null && (
          <span className="stock-inline">
            <Pill tone={low ? "crit" : "ink"}>qty {qty}{i.inventory?.unit ? ` ${i.inventory.unit}` : ""}</Pill>
            {!i.archived && (
              <>
                <button type="button" className="stock-step" aria-label={`Decrease ${i.name} stock`}
                  disabled={gate.busy(`stock:${i.id}`) || qty <= 0} onClick={() => stepStock(i, -1)}>−</button>
                <button type="button" className="stock-step" aria-label={`Increase ${i.name} stock`}
                  disabled={gate.busy(`stock:${i.id}`)} onClick={() => stepStock(i, 1)}>+</button>
              </>
            )}
          </span>
        )}
        {i.archived && <> <Pill tone="warn">archived</Pill></>}
      </>
    );
  };
  const ariaSort = (col: "name" | "seen") => (sort.replace("-", "") !== col ? "none"
    : col === "name" ? (sort === "name" ? "ascending" : "descending") : (sort === "seen" ? "descending" : "ascending"));
  const sortButton = (col: "name" | "seen", label: string) => (
    <button type="button" className="sort-btn" onClick={() => setSort(col === "name" ? (sort === "name" ? "-name" : "name") : (sort === "seen" ? "-seen" : "seen"))}>
      {label}<span className="sort-mark" aria-hidden="true">{ariaSort(col) === "ascending" ? "▲" : ariaSort(col) === "descending" ? "▼" : ""}</span>
    </button>
  );

  return (
    <div className="page items-page">
      <header className="page-head">
        <h1>All things</h1>
        <div className="page-actions items-actions">
          <PhotoPick cameraOnly="Photograph" label="" onPick={(f) => openAddItem({ photo: f[0] })} />
          <Button icon="list" onClick={() => openAddMany()}>Add many</Button>
          <Button variant="primary" icon="plus" onClick={() => openAddItem()}>Add item</Button>
          <MenuButton label="Import and export" actions={[
            { label: "Import a CSV…", icon: "upload", onSelect: () => openAddMany({ file: true }) },
            { label: "Export CSV", icon: "download", href: "/api/export/items.csv", download: true, onSelect: () => {} },
          ]} />
        </div>
      </header>
      <div className="with-sidebar">
        {narrow ? <CategoryChips tree={categories} active={category} onPick={setCategory} /> : (
          <aside className="sidebar-filter" aria-label="Filter by category">
            <button type="button" className="tree-btn" aria-pressed={category === ""} onClick={() => setCategory("")}>
              <span>All categories</span>
            </button>
            <CategoryTree nodes={categories} active={category} onPick={setCategory} />
          </aside>
        )}
        <section aria-label="Your things">
          <div className="toolbar items-toolbar">
            <input className="input" type="search" placeholder="Filter by name, brand, tag, place…" value={text}
              aria-label="Filter items" onChange={(e) => setText(e.target.value)} />
            <PlaceSelect places={places} value={place} onChange={setPlace} label="Only things last seen at" placeholder="All places" />
          </div>
          <div className="chip-scroll inv-filters" role="group" aria-label="Inventory quick filters">
            {([
              ["all", "All"],
              ["hot", "Hot / Frequent"],
              ["containers", "Containers"],
              ["out_of_place", "Out of place"],
              ["low_stock", "Low stock"],
              ["on_loan", "On loan"],
            ] as [InvFilter, string][]).map(([id, label]) => (
              <Chip key={id} pressed={invFilter === id} onClick={() => changeInvFilter(id)}>{label}</Chip>
            ))}
            {restockText && (
              <Button size="sm" variant="quiet" icon="copy" onClick={() => void copyRestockList()}>
                Restock list
              </Button>
            )}
          </div>
          <div className="list-meta">
            <span className="small muted" aria-live="polite">
              {listState.data ? (
                <>
                  <b>{shown.length}</b> of {listState.data.length}{" "}
                  {listState.data.length === 1 ? "thing" : "things"}
                  {invFilter === "hot" && hot.data && hot.data.length >= 50 && listState.data.length > 50 && (
                    <> · top 50 frequent</>
                  )}
                </>
              ) : "\u00a0"}
            </span>
            {phone && (
              <select className="select small-select" value={sort} aria-label="Sort" onChange={(e) => setSort(e.target.value as ItemsSort)}>
                {SORTS.map((s) => <option key={s} value={s}>{SORT_LABEL[s]}</option>)}
              </select>
            )}
            <label className="check small">
              <input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} /> Show archived
            </label>
          </div>
          {selected.size > 0 && (
            <div className="bulkbar" role="region" aria-label="Move the selected things">
              <span><b>{selected.size}</b> selected. Move to</span>
              <div className="bulk-place"><PlacePicker id="bulk-target" value={target} onChange={setTarget} label="Move the selected things to" /></div>
              <Button variant="primary" busy={moving} disabled={!target || packing} onClick={moveSelected}>Move</Button>
              {packOptions.length > 0 && (
                <>
                  <select
                    className="select small-select"
                    value={validPackTarget}
                    aria-label="Pack the selected things into container"
                    onChange={(e) => setPackTarget(e.target.value)}
                  >
                    <option value="">Pack into container…</option>
                    {packOptions.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}{c.location ? ` (${c.location.phrase})` : ""}
                      </option>
                    ))}
                  </select>
                  <Button busy={packing} disabled={!validPackTarget || moving} onClick={() => void packSelected()}>
                    Pack
                  </Button>
                </>
              )}
              <Button variant="ghost" onClick={() => { setSelected(new Set()); setPackTarget(""); }}>Clear</Button>
            </div>
          )}
          <Async q={listState} skeleton={<Skeleton variant="list" count={8} label="Loading your things" />}>{() => (
            <>
              {shown.length > 0 && (phone ? (
                <ul className="item-cards">
                  {shown.map((i) => (
                    <li key={i.id} className={[selected.has(i.id) && "sel", i.archived && "archived"].filter(Boolean).join(" ") || undefined}>
                      <label className="cb"><input type="checkbox" aria-label={`Select ${i.name}`} disabled={i.archived}
                        checked={selected.has(i.id)} onChange={() => toggle(i.id)} /></label>
                      <ThingPlate item={i} size="s" />
                      <div className="item-card-main">
                        <span className="item-card-name">
                          <a href={`#/item/${i.id}`}>{i.name}</a>
                          {itemBadges(i)}
                        </span>
                        <span className="item-card-where">{i.location?.phrase ?? <span className="muted">never placed</span>}</span>
                        <span className="muted small"><SeenWhen i={i} empty="not seen yet" /></span>
                      </div>
                      {confirmButton(i)}{moveButton(i)}{restoreButton(i)}
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="table-wrap">
                  <table className="table items-table">
                    <thead>
                      <tr>
                        <th className="cb"><label><input type="checkbox" aria-label="Select every thing shown"
                          disabled={selectable.length === 0}
                          checked={selectable.length > 0 && selectable.every((i) => selected.has(i.id))}
                          onChange={(e) => setSelected(e.target.checked ? new Set(selectable.map((i) => i.id)) : new Set())} /></label></th>
                        <th aria-sort={ariaSort("name")}>{sortButton("name", "Item")}</th>
                        <th>Category</th><th>Where</th>
                        <th aria-sort={ariaSort("seen")}>{sortButton("seen", "Last seen")}</th>
                        <th><span className="sr-only">Actions</span></th>
                      </tr>
                    </thead>
                    <tbody>
                      {shown.map((i) => (
                        <tr key={i.id} className={[selected.has(i.id) && "sel", i.archived && "archived"].filter(Boolean).join(" ") || undefined}>
                          <td className="cb"><label><input type="checkbox" aria-label={`Select ${i.name}`} disabled={i.archived}
                            checked={selected.has(i.id)} onChange={() => toggle(i.id)} /></label></td>
                          <td><div className="thing-cell">
                            <ThingPlate item={i} size="s" />
                            <div>
                              <a href={`#/item/${i.id}`}>{i.name}</a>
                              {itemBadges(i)}
                              <div className="muted small">{[i.brand, i.model].filter(Boolean).join(" · ")}</div>
                            </div>
                          </div></td>
                          <td className="muted">{i.category_path.join(" › ")}</td>
                          <td>{i.location?.phrase ?? <span className="muted">never placed</span>}</td>
                          <td className="muted"><SeenWhen i={i} empty="—" /></td>
                          <td className="row-actions">{confirmButton(i)}{moveButton(i)}{restoreButton(i)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
              {shown.length === 0 && (
                <EmptyState inline title={filtered ? "Nothing matches these filters." : "No things here yet."}
                  actions={<>
                    {text.trim() && <Button size="sm" variant="primary" icon="plus" onClick={() => openAddItem({ name: text.trim() })}>Add “{text.trim()}”</Button>}
                    {filtered
                      ? <Button size="sm" variant="ghost" onClick={() => { setText(""); setPlace(""); setCategory(""); changeInvFilter("all"); }}>Clear the filters</Button>
                      : <>
                        <Button size="sm" variant="primary" icon="list" onClick={() => openAddMany()}>Add many things at once</Button>
                        <Button size="sm" icon="plus" onClick={() => openAddItem()}>Add one item</Button>
                      </>}
                  </>} />
              )}
            </>
          )}</Async>
        </section>
      </div>
    </div>
  );
}
