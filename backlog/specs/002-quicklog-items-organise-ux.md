# Spec 002 — QuickLog, Items, Organise & ItemPage Core UX

- **Status:** `done` (`fe097e8`, merged `5e6c25e`)
- **Track:** 2 (Core UX) — worktree branch `feat/backlog-core-ux`
- **Backlog IDs:** `B-005`, `B-006`, `B-007`, `B-008`
- **Owner files:**
  - `web/src/pages/Organise.tsx` (edit)
  - `web/src/components/QuickLog.tsx` (edit)
  - `web/src/components/Dialogs.tsx` (edit)
  - `web/src/pages/Items.tsx` (edit)
  - `web/src/pages/ItemPage.tsx` (edit)
  - `web/src/lib/undo.ts` (edit)
  - `web/src/lib/itemsFilter.ts` (create)
  - `web/src/lib/itemsFilter.test.ts` (create)
- **Shared contract:** [backlog/README.md](../README.md) § Shared API & Type Contract (`web/src/types.ts` already contains all required optional fields on `main`)

---

## 1. Problem / Motivation

Four P0/P1 usability and correctness bugs remain in the core everyday flows:

1. **B-005 (`Organise.tsx`):**
   - `total()` at `web/src/pages/Organise.tsx:337-340` adds `d.stale.length` instead of `dedupedStale.length`. When a critical item appears in both `reminders` (`kind === "checkup_due"`) and `organise.stale`, `dedupeOrganiseQueues()` (`web/src/lib/settings.ts:42-52`) removes it from the Stale panel, but the page header (`Organise.tsx:44`) still counts it twice. `Organise.tsx:39` and `:47` also call `dedupeOrganiseQueues()` redundantly.
   - `RemindersPanel` (`Organise.tsx:290-335`) has no 1-click **"Still there"** confirmation button on `checkup_due` rows (users must open a dialog via `Check / Log…` even when the item has a known `location_id`), and no **"Snooze 7d"** button to snooze noisy reminders via the new `POST /api/reminders/snooze` endpoint.
   - All reminder/check-up mutations must refresh `["items", "uses", "places"]` so both `/api/organise` (`Organise.tsx:22`) and `/api/reminders` (`Organise.tsx:23`) stay consistent (e.g., snoozing a `checkup_due` reminder removes it from Reminders and lets it appear in Stale if stale).

2. **B-006 (`QuickLog.tsx`, `Dialogs.tsx`):**
   - The backend quick-log parser (`backend/lastseen/quick.py:426-444, 481-482`) already detects target containers and returns `container: { id, name, score }` with `place: null` for `intent: "seen"`. However, `QuickLog.tsx:165` only renders `preview.place` and shows no chip for `preview.container`.
   - When `QuickLog.tsx:93-100` applies a container move (`quick.py:655-661`), it calls `undoCommit(r.commit)`. This is unsafe: `World.undo_commit()` (`backend/lastseen/undo.py:1-10, 74-76`) only retracts JSONL log records and rewrites `last_seen`; it **never** reverts the `container` YAML field, and if the container has no valid location (`backend/lastseen/inventory.py:149-152`), `container_items()` writes zero log records so `undo_commit()` fails with `422 not_undoable`.
   - `LogSightingDialog` in `web/src/components/Dialogs.tsx:51-88, 131-136` has the same two gaps in its `"Or type it"` line: no `reading.container` chip/hint handling in preview (nor clearing `location` when a container matches), and `applyTyped()` at `Dialogs.tsx:79` uses `undoCommit(r.commit)` instead of container reversal Undo.

3. **B-007 (`Items.tsx`):**
   - `GET /api/items/hot?limit=50` (`backend/lastseen/service.py:1897-1950`) returns the top 50 active items globally and ignores `category`, `location`, and `include_archived`. `Items.tsx:128` swaps the data source directly to `hot.data`, bypassing sidebar category, place, and archived filters.
   - While `hot` is fetching for the first time (`!hot.data`), `Items.tsx:128` falls back to `items.data` and `<Async q={items}>` (`Items.tsx:338`) ignores `hot`'s loading/error state, causing an alphabetical-list flash before replacing rows with hot-ranked order (and silently swallowing `hot` errors).
   - The count line at `Items.tsx:319` renders `<b>{shown.length}</b> of {items.data.length}`, which can display impossible totals like `50 of 3 things` when `hot.data` bypasses `category`/`place` filters.
   - `selected` (`Items.tsx:116`) is never pruned when filters, search text, archive toggle, or refreshed data hide or archive previously checked items, so bulk actions can silently operate on hidden items.
   - The header select-all checkbox (`Items.tsx:363-365`) evaluates `[].every(...) === true` when all shown rows are archived (`selectable.length === 0`).
   - `bulkbar` (`Items.tsx:330-337`) only supports moving items to a place; it lacks a bulk **"Pack into container"** action using `POST /api/containers/<cid>/items` with cycle-safe target filtering and safe reversal Undo.

4. **B-008 (`ItemPage.tsx`):**
   - When `it.archived` is `true`, the `"Inventory, containers & check-ups"` panel (`web/src/pages/ItemPage.tsx:218-386`) disables `is_container` (`:223`), `container` (`:228`), `"Take out"` (`:244`), and stock `−`/`+` (`:295`, `:319`), but leaves all five inventory inputs editable: Quantity (`:310`), Low-stock alert at (`:337`), Unit (`:349`), Condition (`:359`), and Check-up reminder (`:369`).
   - The `"Stored inside container"` dropdown (`ItemPage.tsx:231`) only filters `x.is_container && x.id !== it.id`, allowing the user to select a **descendant** container of `it.id`. Selecting one triggers a backend `422 cycle` error (`backend/lastseen/inventory.py:59-64`).

---

## 2. Exact Scope & File Ownership

### Files to Edit
| File | Backlog ID(s) | Purpose |
|---|---|---|
| `web/src/pages/Organise.tsx` | B-005 | Fix `total()` double-counting, deduplicate computation once, add 1-click "Still there" on `checkup_due`, add "Snooze 7d" with Undo on every `RemindersPanel` row, refresh `["items", "uses", "places"]` |
| `web/src/lib/undo.ts` | B-006, B-007 | Add shared `undoContainerPut(containerId, containerName, itemIds, scopes?)` helper |
| `web/src/components/QuickLog.tsx` | B-006 | Render `preview.container` chip (`→ inside <name>`), use `undoContainerPut` when `r.container` is returned on apply |
| `web/src/components/Dialogs.tsx` | B-006 | Handle `reading.container` in `LogSightingDialog` typed-line preview (chip + clear `location`), use `undoContainerPut` on `applyTyped` when `r.container` is set |
| `web/src/pages/Items.tsx` | B-007 | Join/filter `hot` via `itemsFilter.ts`, eliminate loading flash & handle `hot` error via `<Async>`, fix count display & select-all bug, auto-prune hidden `selected` IDs, add bulk "Pack into container" in `bulkbar` with cycle-safe options & `undoContainerPut` |
| `web/src/pages/ItemPage.tsx` | B-008 | Keep stock `−`/`+` disabled when `it.archived` and disable `quantity`, `min_quantity`, `unit`, `condition`, `check_every_days` inputs; filter "Stored inside container" dropdown via `eligibleTargetContainers` |

### Files to Create
| File | Backlog ID(s) | Purpose |
|---|---|---|
| `web/src/lib/itemsFilter.ts` | B-007, B-008 | Pure helpers: `filterAndSortItems`, `pruneSelected`, `descendantContainerIds`, `eligibleTargetContainers` |
| `web/src/lib/itemsFilter.test.ts` | B-007, B-008 | Vitest unit tests covering all pure helpers and edge cases (cycles, Hot joining, status filters, pruning, sorting) |

### Forbidden Files (MUST NOT touch in Track 2)
- `web/src/types.ts` (shared contract pre-landed on `main`)
- `web/src/pages/Settings.tsx` (Track 3)
- `web/src/pages/History.tsx` (Track 3)
- `web/src/pages/Assistant.tsx` (Track 3)
- `web/src/pages/PlacePage.tsx` / `PlaceView.tsx` (Track 3)
- `web/src/components/Shell/SettingsPopover.tsx` (Track 3)
- `web/src/styles/pages.css` (and no raw colors outside `tokens.css`; Track 3/shared CSS stays untouched)
- Any file under `backend/` (Track 1; especially **never modify `backend/lastseen/locator.py`**)
- `data/`, `LASTSEEN.md`, `web/node_modules/`, `web/dist/`

---

## 3. Detailed Design

### 3.1 Shared API Contract Adherence

No backend changes or `web/src/types.ts` edits are required. Track 2 consumes these existing/Track-1 endpoints and pre-added TypeScript fields:

| Endpoint / Type | Used By | Contract |
|---|---|---|
| `POST /api/sightings` | B-005 (`Organise.tsx`) | Body `{ item: string, location: string }`, response `{ commit: string | null }` |
| `POST /api/reminders/snooze` | B-005 (`Organise.tsx`) | Body `{ kind: ReminderItem["kind"], item_id: string, hours: 168 }` to snooze 7d; Undo body `{ kind: ReminderItem["kind"], item_id: string, clear: true }`; returns `ReminderConfig` |
| `ReminderItem.location_id?: string | null` | B-005 (`Organise.tsx`) | Present on `checkup_due` when item has a valid last-seen location; gates 1-click `"Still there"` |
| `RemindersResponse.hidden_count?: number` | B-005 (`Organise.tsx`) | Optional muted link/count hint (e.g., `N hidden · Settings`) |
| `QuickResult.container?: { id: string; name: string; score?: number } | null` | B-006 (`QuickLog.tsx`, `Dialogs.tsx`) | Mutually exclusive with `place` for `intent === "seen"` |
| `POST /api/containers/{cid}/items` | B-006, B-007 | Body `{ action: "put" | "remove", items: string[] }`, response `{ container: string, action: string, count: number, commit: string | null }` |
| `GET /api/items/hot?limit=50` | B-007 (`Items.tsx`) | Returns `HotItem[]` (active items only, ranked by `hot_score` desc, capped at 50) |

---

### 3.2 Shared Undo Helper (`web/src/lib/undo.ts`)

Add one exported helper alongside `undoCommit`, `undoPatch`, and `undoArchive`:

```ts
/** Safe Undo for packing items into a container (`POST /api/containers/{cid}/items` with action "put").
 * `World.undo_commit` only retracts log entries and cannot revert the `container` YAML field. */
export function undoContainerPut(
  containerId: string,
  containerName: string,
  itemIds: readonly string[],
  scopes: Scope[] = ["items", "places"],
): UndoSpec | undefined {
  if (!containerId || itemIds.length === 0) return undefined;
  const ids = [...itemIds];
  return {
    run: () =>
      api.post(`/api/containers/${encodeURIComponent(containerId)}/items`, {
        action: "remove",
        items: ids,
      }),
    done:
      ids.length === 1
        ? `Took it back out of ${containerName}`
        : `Took ${ids.length} things back out of ${containerName}`,
    scopes,
  };
}
```

- Always encode `containerId` with `encodeURIComponent`.
- Default `scopes` to `["items", "places"]` because `container_items` can materialize sightings when the container has a location, affecting both item and place counts.
- Callers only attach `undoContainerPut(...)` when `r.commit` is truthy (so a no-op pack where nothing changed offers no Undo button).

---

### 3.3 B-005 — `web/src/pages/Organise.tsx`

1. **Compute deduplicated queues once and fix `total()`:**
   - Replace the separate `activeReminderCount` calculation at line 39 and the second `dedupeOrganiseQueues()` call at line 47 with a single memoized/local calculation:
     ```ts
     const queues = q.data ? dedupeOrganiseQueues(rem.data?.items, q.data.stale) : null;
     const headerTotal = q.data && queues ? total(q.data, kept, queues.activeReminders.length, queues.dedupedStale.length) : 0;
     ```
   - Update `total()` signature and body (`Organise.tsx:337-340`):
     ```ts
     function total(
       d: Organise,
       kept: Record<string, number> = {},
       activeReminders = 0,
       dedupedStaleCount = d.stale.length,
     ): number {
       return (
         activeReminders +
         (d.out_of_place?.length ?? 0) +
         d.never_placed.length +
         dedupedStaleCount +
         d.uncategorised.length +
         d.duplicates.length +
         d.unused.length +
         costRows(d, kept).length
       );
     }
     ```
   - Page header (`Organise.tsx:44`) uses `headerTotal`. (When `rem.data` has not loaded yet, `dedupeOrganiseQueues(undefined, d.stale)` returns `{ activeReminders: [], dedupedStale: d.stale }`, matching `d.stale.length` with zero double-counting.)

2. **Add 1-click "Still there" on `checkup_due` rows:**
   - Extend `RemindersPanel` props with:
     ```ts
     onConfirm: (r: ReminderItem) => void;
     onSnooze: (r: ReminderItem) => void;
     hiddenCount?: number;
     ```
   - In `OrganisePage`, pass:
     ```tsx
     onConfirm={(r) =>
       r.location_id &&
       run(
         `confirm:${r.kind}:${r.item_id}`,
         () => api.post<{ commit: string | null }>("/api/sightings", { item: r.item_id, location: r.location_id }),
         sightingDone(r.item_name, r.location_phrase ?? "the same place"),
         ["items", "uses", "places"],
         byCommit(["items", "uses", "places"]),
       )
     }
     ```
   - Inside `RemindersPanel` for `r.kind === "checkup_due"`:
     ```tsx
     {r.kind === "checkup_due" && (
       <>
         {r.location_id && (
           <Button
             size="sm"
             busy={busy(`confirm:${r.kind}:${r.item_id}`)}
             onClick={() => onConfirm(r)}
             aria-label={`Confirm ${r.item_name} is still at ${r.location_phrase ?? "its place"}`}
           >
             Still there
           </Button>
         )}
         <Button size="sm" variant={r.location_id ? "ghost" : undefined} onClick={() => onMove(r)}>
           Check / Log…
         </Button>
       </>
     )}
     ```

3. **Add "Snooze 7d" button on every `RemindersPanel` row:**
   - In `OrganisePage`, pass:
     ```tsx
     onSnooze={(r) =>
       run(
         `snooze:${r.kind}:${r.item_id}`,
         () => api.post("/api/reminders/snooze", { kind: r.kind, item_id: r.item_id, hours: 168 }),
         `Snoozed ${r.item_name} for 7 days`,
         ["items", "uses", "places"],
         () => ({
           run: () => api.post("/api/reminders/snooze", { kind: r.kind, item_id: r.item_id, clear: true }),
           done: `Unsnoozed ${r.item_name}`,
           scopes: ["items", "uses", "places"],
         }),
       )
     }
     ```
   - Render `"Snooze 7d"` inside `<span className="row wrap">` after the kind-specific action buttons on **every** reminder row:
     ```tsx
     <Button
       size="sm"
       variant="ghost"
       busy={busy(`snooze:${r.kind}:${r.item_id}`)}
       onClick={() => onSnooze(r)}
       aria-label={`Snooze ${r.item_name} reminder for 7 days`}
     >
       Snooze 7d
     </Button>
     ```
   - Refresh scopes: ensure `onRestock`, `onReturn`, `onConfirm`, and `onSnooze` all pass `["items", "uses", "places"]` (matching both `q` and `rem`'s subscribed scopes on lines 22–23 so both reminders and stale queues always re-fetch together).
   - Optional read-only indicator: if `(rem.data?.hidden_count ?? 0) > 0` and `activeReminders.length > 0`, show `<a className="small muted" href="#/settings">{hiddenCount} hidden · Settings</a>` in `RemindersPanel`'s `.panel-head`. (No CSS changes needed; uses existing `.panel-head` and `.small.muted` classes.)

---

### 3.4 B-006 — `web/src/components/QuickLog.tsx` & `web/src/components/Dialogs.tsx`

#### `QuickLog.tsx`
1. **Preview chip (`QuickLog.tsx:165`):**
   - Replace the single `preview.place` chip line with:
     ```tsx
     {preview.container && (
       <Chip tone="pin" title={`lastseen will pack into container “${preview.container.name}”`}>
         → inside {preview.container.name}
       </Chip>
     )}
     {!preview.container && preview.place && (
       <Chip tone="pin">
         {preview.intent === "home" ? "lives at" : preview.intent === "check" ? "not at" : "→"} {preview.place.phrase}
       </Chip>
     )}
     ```
   - Only uses existing `Chip` tone `"pin"` from `web/src/components/ui.tsx`.

2. **Safe container reversal Undo on `apply` (`QuickLog.tsx:99`):**
   - Import `undoContainerPut` from `../lib/undo`.
   - Replace line 99 with:
     ```ts
     const undo =
       r.intent === "home"
         ? undoHomes(r)
         : r.container && r.commit && r.item_ids.length > 0
           ? undoContainerPut(r.container.id, r.container.name, r.item_ids)
           : undoCommit(r.commit);
     changed(r.done ?? r.summary, { undo });
     ```
   - Because `changed` omits `scopes` here, `RefreshCtx` bumps all scopes (matching existing `QuickLog.tsx` behavior).

#### `Dialogs.tsx` (`LogSightingDialog`)
1. **Typed-line preview effect (`Dialogs.tsx:59`):**
   - Keep `if (r.intent === "seen" && r.place) setLocation(r.place.id);`.
   - Add `else if (r.intent === "seen" && r.container) setLocation("");` so a previously chosen place is not left dangling in the form when the typed line resolves to a container.
   - Keep existing single-item sync (`Dialogs.tsx:60-61`), which already sets `item` and `name` when `r.intent === "seen" && r.item_ids.length === 1`.

2. **Typed-line preview hint (`Dialogs.tsx:131-136`):**
   - When `reading.intent === "seen"` and `reading.container` is set, display a `<Chip tone="pin">→ inside {reading.container.name}</Chip>` in `#log-typed-reads` both when `reading.ready` is true and when `reading.problems.length > 0` (so cycle/validation errors clearly name the matched container):
     ```tsx
     <p id="log-typed-reads" className={reading && !fresh ? "field-hint stale" : "field-hint"} aria-live="polite">
       {!reading ? "Type a thing and a place, or pick them below."
         : reading.intent !== "seen" ? "This line logs where things are: say a thing and a place, e.g. “glasses on the sofa”."
         : reading.ready ? (
             <>
               Reads as: <b>{reading.summary}</b>
               {reading.container && <> <Chip tone="pin">→ inside {reading.container.name}</Chip></>}
             </>
           )
         : (
             <>
               {reading.container && <><Chip tone="pin">→ inside {reading.container.name}</Chip>{" "}</>}
               {reading.problems.join(" ")}
             </>
           )}
     </p>
     ```
   - Note: `Chip` renders a `<span>` when `onClick`/`href` are omitted (`web/src/components/ui/Chip.tsx:30`), so it is valid phrasing content inside `<p>`.

3. **Safe container reversal Undo on `applyTyped` (`Dialogs.tsx:78-80`):**
   - Import `undoContainerPut` from `../lib/undo`.
   - Inspect the **apply response `r`** (not `reading`, which could be stale on rapid Enter):
     ```ts
     const r = await api.post<QuickResult>("/api/quick", { text, apply: true });
     const undo =
       r.container && r.commit && r.item_ids.length > 0
         ? undoContainerPut(r.container.id, r.container.name, r.item_ids)
         : undoCommit(r.commit);
     changed(r.done ?? r.summary, { undo });
     onClose();
     ```

---

### 3.5 B-007 & B-008 Pure Helpers — `web/src/lib/itemsFilter.ts`

Create `web/src/lib/itemsFilter.ts` with zero DOM/React/network dependencies:

```ts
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
```

Note on `filterAndSortItems` when `invFilter === "hot"` and `archived === true`:
- `hot_items()` (`backend/lastseen/service.py:1901`) only reads `self.store.items()` (active items). Joining against `baseItems` therefore returns active frequent items matching `category` and `location`, never leaking archived items or out-of-category items.
- Because `source` is strictly a subset of `baseItems`, `shown.length <= baseItems.length` always holds.

---

### 3.6 B-007 — `web/src/pages/Items.tsx`

1. **Use `filterAndSortItems` and avoid `hot` loading flash:**
   - Replace local `Sort`, `InvFilter`, and `sortItems` with imports from `../lib/itemsFilter`.
   - Compute `shown`:
     ```ts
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
     ```
   - Build a combined `ApiState<Item[]>` for `<Async>` so first load of `hot` shows `<Skeleton variant="list" count={8} label="Loading your things" />` instead of flashing `items.data`, and errors from `hot` render `<ErrorState>` with retry:
     ```ts
     const listState: ApiState<Item[]> =
       invFilter === "hot"
         ? {
             data: items.data !== undefined && hot.data !== undefined ? items.data : undefined,
             error: items.error ?? hot.error,
             loading: items.loading || hot.loading,
             reload: () => { items.reload(); hot.reload(); },
           }
         : items;
     ```
   - Pass `listState` to `<Async q={listState} skeleton={...}>`.

2. **Fix count display (`Items.tsx:317-320`):**
   - While `listState.data` is undefined (initial load or waiting on `hot`), render `"\u00a0"` (matching existing layout stability).
   - Once loaded, render:
     ```tsx
     {listState.data ? (
       <>
         <b>{shown.length}</b> of {listState.data.length}{" "}
         {listState.data.length === 1 ? "thing" : "things"}
         {invFilter === "hot" && hot.data && hot.data.length >= 50 && listState.data.length > 50 && (
           <> · top 50 frequent</>
         )}
       </>
     ) : "\u00a0"}
     ```
   - Because `shown` is always a subset of `listState.data`, `shown.length <= listState.data.length` is guaranteed.

3. **Auto-prune hidden `selected` IDs & fix select-all checkbox:**
   - Add `useEffect` (import `useEffect` from `react`):
     ```ts
     useEffect(() => {
       if (!listState.data) return;
       setSelected((prev) => pruneSelected(prev, shown));
     }, [listState.data, shown]);
     ```
     (Waiting for `listState.data` avoids prematurely wiping `selected` while `hot` is still fetching.)
   - Compute `const selectable = shown.filter((i) => !i.archived);` and update the header checkbox (`Items.tsx:363-365`):
     ```tsx
     <input
       type="checkbox"
       aria-label="Select every thing shown"
       disabled={selectable.length === 0}
       checked={selectable.length > 0 && selectable.every((i) => selected.has(i.id))}
       onChange={(e) => setSelected(e.target.checked ? new Set(selectable.map((i) => i.id)) : new Set())}
     />
     ```

4. **Bulk "Pack into container" in `bulkbar` (`Items.tsx:330-337`):**
   - Add state:
     ```ts
     const [packTarget, setPackTarget] = useState("");
     const [packing, setPacking] = useState(false);
     ```
   - Fetch unfiltered active items lazily only when the user has selected items while a `category` or `place` filter is active (zero extra requests in default view or when nothing is selected):
     ```ts
     const allContainers = useApi<Item[]>(
       selected.size > 0 && (category || place) ? "/api/items" : null,
       ["items"],
     );
     const packOptions = useMemo(
       () => eligibleTargetContainers(allContainers.data ?? items.data ?? [], selected),
       [allContainers.data, items.data, selected],
     );
     const validPackTarget = packOptions.some((c) => c.id === packTarget) ? packTarget : "";
     ```
   - Keep `packTarget` safe: if the user adds the chosen container (or an ancestor of it) to `selected`, `validPackTarget` immediately becomes `""` and the `"Pack"` button disables.
   - Add `packSelected()`:
     ```ts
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
     ```
   - Render inside `.bulkbar` (reusing existing `.bulkbar`, `.select`, and `Button` from `ui.tsx` — zero `pages.css` edits):
     ```tsx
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
     ```
   - Also disable the `"Move"` button while `packing` (`disabled={!target || packing}`) and clear `packTarget` when `"Clear"` is clicked.

---

### 3.7 B-008 — `web/src/pages/ItemPage.tsx`

1. **Disable all stock/inventory/check-up inputs when `it.archived` is true:**
   - Keep existing `disabled={it.archived || ...}` on `is_container` (`:223`), `container` (`:228`), `"Take out"` (`:244`), stock `−` (`:295`), and stock `+` (`:319`).
   - Add `disabled={it.archived}` to:
     - Quantity `<input id={`qty-${it.id}`}>` (`:310`)
     - Low-stock alert at (`min_quantity`) `<input>` (`:337`)
     - Unit `<input>` (`:349`)
     - Condition `<select>` (`:359`)
     - Check-up reminder (`check_every_days`) `<select>` (`:369`)
   - Note: `patch()` is unchanged; disabling the controls prevents accidental edits and blur saves while keeping values readable.

2. **Exclude `it.id` and ALL descendant containers from `"Stored inside container"` dropdown (`ItemPage.tsx:231`):**
   - Import `eligibleTargetContainers` from `../lib/itemsFilter`.
   - Replace `(allItems.data ?? []).filter((x) => x.is_container && x.id !== it.id)` with:
     ```tsx
     {eligibleTargetContainers(allItems.data ?? [], [it.id]).map((c) => (
       <option key={c.id} value={c.id}>
         {c.name}{c.location ? ` (${c.location.phrase})` : ""}
       </option>
     ))}
     ```
   - Because `allItems` fetches `/api/items` (without `include_archived=true`), if `it.archived` is `false`, every live descendant container is present in `allItems.data` and excluded transitively at any nesting depth (up to `MAX_CONTAINER_DEPTH = 5` and beyond, cycle-safely).

---

## 4. Edge Cases & Error Handling

- **Undo safety:**
  - `QuickLog.tsx`, `Dialogs.tsx` (`LogSightingDialog`), and `Items.tsx` bulk `"Pack"` **never** pass a container put commit to `undoCommit()`. They always use `undoContainerPut()`, sending `POST /api/containers/<cid>/items` `{ action: "remove", items }`.
  - Known limitation (documented, out of scope for Track 2): `action: "remove"` clears `container` to `null` rather than restoring a previous container or prior sighting; callers should not claim otherwise in toast copy (copy says `"Took it back out of <name>"` / `"Took N things back out of <name>"`).
  - If `r.commit` is `null` (item was already inside a locationless container, so nothing changed), no Undo action is attached.
  - `Organise.tsx` `"Snooze 7d"` Undo sends `POST /api/reminders/snooze` `{ kind, item_id, clear: true }`, restoring visibility immediately across both `rem` and `q` (`scopes: ["items", "uses", "places"]`).
  - `Organise.tsx` `"Still there"` on `checkup_due` only renders when `r.location_id` is non-empty and uses `undoCommit` via `byCommit(["items", "uses", "places"])`.
- **Container cycles & deep nesting:**
  - `descendantContainerIds()` tracks a `visited`/`excluded` set seeded with all root IDs, so even malformed cyclic test fixtures (`A → B → A`) terminate in O(V + E) without infinite recursion.
  - Bulk pack recomputes `packOptions` from `selected` on every change; if the user checks the currently selected target container (or one of its ancestors), `validPackTarget` collapses to `""` and `"Pack"` disables immediately.
  - If the backend still returns `422 cycle` or `422 too_deep` (e.g., concurrent tab edit), `fail(e, ...)` surfaces the backend's `detail` message cleanly; in `QuickLog.tsx` and `Dialogs.tsx`, `422 not_understood` with `parsed` keeps the preview and shows `problems` inline with the container chip.
- **Hot filter race & error handling:**
  - On first switch to `Hot / Frequent`, `listState.data` stays `undefined` until both `items.data` and `hot.data` resolve, showing `<Skeleton>` with zero alphabetical flash.
  - If `hot` fails with no cached data, `<Async>` renders `<ErrorState>` and clicking `"Try again"` retries both `items` and `hot`.
  - While `listState.data` is `undefined`, `selected` is not pruned prematurely.
- **Double-tap guards & concurrent bulk ops:**
  - `Organise.tsx` uses per-row gate keys: `confirm:${r.kind}:${r.item_id}` and `snooze:${r.kind}:${r.item_id}`.
  - `Items.tsx` disables `"Move"` while `packing` and `"Pack"` while `moving`, preventing conflicting concurrent mutations on the same selection.
- **Privacy & validation:**
  - No new raw inputs, no `localStorage` persistence of inventory items, no `window.prompt`/`window.confirm`.
  - All IDs in URL paths go through `encodeURIComponent`.
  - `ItemPage.tsx` still displays existing archived item metadata read-only; no PATCH or stock POST can fire from disabled controls.
- **Accessibility:**
  - All new controls use shared `Button`, `Chip`, and native `<select>` with explicit `aria-label` attributes (`Confirm <name> is still at <place>`, `Snooze <name> reminder for 7 days`, `Pack the selected things into container`).
  - `QuickLog.tsx` and `Dialogs.tsx` live regions (`aria-live="polite"`) announce `→ inside <name>` updates cleanly.
  - `Items.tsx` count line keeps `aria-live="polite"`; header select-all checkbox disables cleanly when no selectable rows exist.
  - Touch targets inherit `min-height: var(--control-h)` / `44px` rules under `(pointer: coarse)` from `components.css` (no custom buttons or CSS overrides).

---

## 5. Acceptance Criteria

- [ ] **B-005:** In `Organise.tsx`, header `"N things to tidy"` equals the sum of all displayed panel counts (`activeReminders + out_of_place + never_placed + dedupedStale + uncategorised + duplicates + unused + costRows`); critical items deduplicated between Reminders and Stale are counted **once**, not twice.
- [ ] **B-005:** `checkup_due` rows with `r.location_id` show a 1-click **"Still there"** button that calls `POST /api/sightings` `{ item, location }`, shows toast with Undo (`undoCommit`), and refreshes `["items", "uses", "places"]`. Rows without `location_id` show only `"Check / Log…"` + `"Snooze 7d"`.
- [ ] **B-005:** Every row in `RemindersPanel` has a **"Snooze 7d"** button calling `POST /api/reminders/snooze` `{ kind, item_id, hours: 168 }` with Undo sending `{ kind, item_id, clear: true }`, refreshing `["items", "uses", "places"]`.
- [ ] **B-006:** Typing a container move in `QuickLog.tsx` (e.g., `"put passport in travel pouch"`) displays a `→ inside Travel pouch` chip (tone `"pin"`) and omits any conflicting place chip.
- [ ] **B-006:** Applying a container move in `QuickLog.tsx` attaches safe container reversal Undo (`POST /api/containers/<cid>/items` `{ action: "remove", items: r.item_ids }`), never `undoCommit`.
- [ ] **B-006:** Typing a container move in `LogSightingDialog` (`Dialogs.tsx`) clears any previously selected `location`, displays the `→ inside <name>` chip in `#log-typed-reads` (including on validation errors), and on Enter apply uses `undoContainerPut` instead of `undoCommit`.
- [ ] **B-007:** Selecting `Hot / Frequent` in `Items.tsx` respects active `category`, `location`, and `include_archived` filters by joining `hot.data` against `items.data` while preserving hot ranking order.
- [ ] **B-007:** Switching to `Hot / Frequent` for the first time shows the list skeleton (no flash of alphabetically sorted `items.data`), and surfaces errors with a working retry button if `/api/items/hot` fails.
- [ ] **B-007:** Item count line always satisfies `shown.length <= total` (no `50 of 3 things`).
- [ ] **B-007:** Changing filters, search text, archive toggle, or item data automatically prunes hidden/archived IDs from `selected`; header select-all checkbox is unchecked and disabled when all visible rows are archived.
- [ ] **B-007:** `bulkbar` includes a **"Pack into container"** dropdown (using cycle-safe `eligibleTargetContainers` and lazily loading `/api/items` when a category/place filter is active) and a **"Pack"** button calling `POST /api/containers/<cid>/items` `{ action: "put", items }` with `undoContainerPut` and `scopes: ["items", "places"]`.
- [ ] **B-008:** When `it.archived` is `true` on `ItemPage.tsx`, stock `−`/`+`, `quantity`, `min_quantity`, `unit`, `condition`, and `check_every_days` controls are all `disabled`.
- [ ] **B-008:** The `"Stored inside container"` dropdown on `ItemPage.tsx` excludes `it.id` and **all** direct and nested descendant containers of `it.id` using `eligibleTargetContainers` from `web/src/lib/itemsFilter.ts`.
- [ ] **Scope:** Zero edits to `web/src/types.ts`, `Settings.tsx`, `History.tsx`, `Assistant.tsx`, `PlaceView.tsx`, `pages.css`, or any file under `backend/`.

---

## 6. Verification Test Plan

### Unit Tests to Create (`web/src/lib/itemsFilter.test.ts`)
1. `filterAndSortItems` with `invFilter: "hot"`:
   - Preserves `hotItems` score ordering (does not re-sort alphabetically).
   - Excludes hot items missing from `baseItems` (simulating active `category`, `location`, and `include_archived=false` filters).
   - Returns `[]` when `hotItems` is `undefined` or `null`.
   - Applies `text` query filtering on top of joined hot items.
   - Uses `baseItems` object fields (e.g., updated location phrase) rather than stale fields on `hotItems`.
2. `filterAndSortItems` with non-hot filters:
   - `"containers"`, `"out_of_place"`, `"low_stock"` (including `quantity === 0` and `quantity === min_quantity`), `"on_loan"`, `"all"`.
   - Sorting: `"name"`, `"-name"`, `"seen"`, `"-seen"` (never-seen sorts last either way).
3. `pruneSelected`:
   - Keeps visible non-archived selected IDs.
   - Drops IDs missing from `visibleItems`.
   - Drops IDs marked `archived: true` in `visibleItems`.
   - Returns the exact same `Set` reference when nothing changed (no unnecessary re-renders).
4. `descendantContainerIds` & `eligibleTargetContainers`:
   - Excludes self (`it.id`), direct child containers, and multi-level nested descendant containers (`A -> B -> C`).
   - Keeps sibling, parent, and unrelated active containers.
   - Excludes non-container items and archived containers.
   - Handles multiple seed IDs for bulk packing (excluding union of all seeds + their descendants).
   - Terminates cleanly on cyclic input (`A -> B -> A`).

### Commands to Run
Run from the repo root (or `web/`):
```powershell
cd web
npm test
npm run typecheck
npm run build
```

### Manual / Integration Smoke Checks (against a temp `LASTSEEN_DATA` seeded with `make seed` / sample home)
1. **B-005 (Organise):** Mark a critical item stale so it appears as `checkup_due`. Confirm header total counts it once (matching panel sum). Click `"Still there"` → verify sighting logged and Undo retracts it. Click `"Snooze 7d"` → verify reminder disappears (and stale item reappears in Stale if stale), click Undo → verify reminder returns.
2. **B-006 (QuickLog & LogSightingDialog):** Create container `"Travel pouch"` with a location and one without. Type `"put passport in travel pouch"` in `QuickLog` and in `LogSightingDialog` → confirm `→ inside Travel pouch` chip renders, apply moves `passport` into `Travel pouch`, and clicking Undo removes `passport` from `Travel pouch` (`container === null`) even for the locationless container.
3. **B-007 (Items):** Select a narrow category, switch to `Hot / Frequent` → confirm skeleton shows on first fetch, no out-of-category items appear, count is `<= category count`. Check items, change filter → confirm hidden items are pruned from selection count. Select items in a filtered view, pick a container outside the filter, click `"Pack"` → verify packed + Undo removes them. Check selecting a parent container excludes its descendant containers from the `"Pack into container"` dropdown.
4. **B-008 (ItemPage):** Archive an item → confirm `−`, `+`, quantity, min_quantity, unit, condition, check_every_days are all disabled. Create container chain `Box A -> Box B -> Box C` → open `Box A` and confirm `"Stored inside container"` excludes `Box A`, `Box B`, and `Box C`.
