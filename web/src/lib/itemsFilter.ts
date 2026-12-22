import { matchItem } from "../format";
import { touchedAt } from "./answer";
import type { HotItem, Item } from "../types";

export type ItemsSort = "name" | "-name" | "seen" | "-seen";
export type InvFilter = "all" | "hot" | "containers" | "out_of_place" | "low_stock" | "on_loan";

export function sortItems(list: readonly Item[], sort: ItemsSort): Item[] {
  const byName = (a: Item, b: Item) => a.name.localeCompare(b.name, undefined, { sensitivity: "base" });
  const out = [...list];
  if (sort === "name") out.sort(byName);
  else if (sort === "-name") out.sort((a, b) => byName(b, a));
  else {
    const dir = sort === "seen" ? -1 : 1;
    out.sort((a, b) => {
      const x = touchedAt(a), y = touchedAt(b);
      if (x === null || y === null) return x === y ? byName(a, b) : x === null ? 1 : -1;
      return x === y ? byName(a, b) : (x - y) * dir;
    });
  }
  return out;
}

/**
 * Compute visible items for ItemsPage.
 * - When `invFilter === "hot"`, joins `hotItems` against `baseItems` (which already carries the
 *   server-side `category`, `location`, and `include_archived` filters), preserving `hotItems` rank
 *   order and returning [] if `hotItems` has not loaded yet (caller handles skeleton/error).
 * - Uses `baseItems` rows so displayed fields stay aligned with the active `/api/items` response.
 */
export function filterAndSortItems(opts: {
  baseItems: readonly Item[];
  hotItems?: readonly HotItem[] | null;
  invFilter: InvFilter;
  text: string;
  sort: ItemsSort;
}): Item[] {
  const { baseItems, hotItems, invFilter, text, sort } = opts;
  let source: Item[];
  if (invFilter === "hot") {
    if (!hotItems) return [];
    const byId = new Map(baseItems.map((i) => [i.id, i]));
    source = hotItems.map((h) => byId.get(h.id)).filter((i): i is Item => i !== undefined);
  } else {
    source = [...baseItems];
  }

  const byStatus = source.filter((i) => {
    if (invFilter === "containers") return !!i.is_container;
    if (invFilter === "out_of_place") return !!i.away_from_home;
    if (invFilter === "low_stock") {
      return i.inventory?.quantity != null && i.inventory?.min_quantity != null && i.inventory.quantity <= i.inventory.min_quantity;
    }
    if (invFilter === "on_loan") return !!i.loan;
    return true;
  }).filter((i) => matchItem(i, text));

  return invFilter === "hot" ? byStatus : sortItems(byStatus, sort);
}

/** Remove selected IDs that are no longer visible or have become archived.
 * Returns the same Set reference when nothing changed. */
export function pruneSelected<T extends ReadonlySet<string>>(
  selected: T,
  visibleItems: readonly Pick<Item, "id" | "archived">[],
): Set<string> | T {
  if (selected.size === 0) return selected;
  const selectable = new Set<string>();
  for (const item of visibleItems) {
    if (!item.archived) selectable.add(item.id);
  }
  let changed = false;
  for (const id of selected) {
    if (!selectable.has(id)) {
      changed = true;
      break;
    }
  }
  if (!changed) return selected;
  const next = new Set<string>();
  for (const id of selected) {
    if (selectable.has(id)) next.add(id);
  }
  return next;
}

/** Cycle-safe BFS collecting every seed ID and all items transitively contained inside them. */
export function descendantContainerIds(
  items: readonly Pick<Item, "id" | "container">[],
  seedIds: Iterable<string>,
): Set<string> {
  const childrenByParent = new Map<string, string[]>();
  for (const item of items) {
    if (!item.container) continue;
    const list = childrenByParent.get(item.container);
    if (list) list.push(item.id);
    else childrenByParent.set(item.container, [item.id]);
  }
  const excluded = new Set<string>();
  const queue: string[] = [];
  for (const id of seedIds) {
    if (id && !excluded.has(id)) {
      excluded.add(id);
      queue.push(id);
    }
  }
  let head = 0;
  while (head < queue.length) {
    const cur = queue[head++];
    const kids = childrenByParent.get(cur);
    if (!kids) continue;
    for (const kid of kids) {
      if (!excluded.has(kid)) {
        excluded.add(kid);
        queue.push(kid);
      }
    }
  }
  return excluded;
}

/** Active containers eligible to hold all `excludeRoots` without creating a self-loop or cycle. */
export function eligibleTargetContainers<T extends Pick<Item, "id" | "name" | "archived" | "is_container" | "container">>(
  items: readonly T[],
  excludeRoots: Iterable<string>,
): T[] {
  const excluded = descendantContainerIds(items, excludeRoots);
  return items.filter((x) => !x.archived && !!x.is_container && !excluded.has(x.id));
}
