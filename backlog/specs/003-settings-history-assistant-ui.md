# 003 — Settings, History, Assistant & PlaceView UI

**Status:** `done` (`5b327af`, merged `6bf373d`)
**Track:** 3 (Settings, History, Assistant & PlaceView UI)
**Backlog IDs:** B-009, B-010, B-011, B-004 (frontend)
**Branch:** `feat/backlog-settings-history-ui`
**Owner files:**
- `web/src/pages/Settings.tsx`
- `web/src/lib/settings.ts`
- `web/src/lib/settings.test.ts`
- `web/src/pages/History.tsx`
- `web/src/lib/gitlog.ts`
- `web/src/lib/gitlog.test.ts`
- `web/src/components/CommitDetail.tsx`
- `web/src/pages/Assistant.tsx`
- `web/src/components/PlaceView.tsx`
- `web/src/components/Shell/SettingsPopover.tsx`
- `web/src/styles/pages.css`

---

## 1. Problem & Motivation

Several bugs, safety gaps, missing UI controls, and usability limitations exist across Settings, History, Assistant, SettingsPopover, and PlaceView:

1. **B-009 — Webhook "Send now" safety, destructive confirmations & unguarded clipboard writes**
   - `web/src/pages/Settings.tsx:466`: `"Send now"` uses `disabled={!hook.configured && !webhookDirty}`.
     - When no webhook is configured and the user types into the input (`webhookDirty === true`, even whitespace), `"Send now"` becomes enabled even though `POST /api/reminders/dispatch` delivers to the **saved** server configuration, not the unsaved draft URL.
     - When a webhook *is* configured and the user edits or clears the input (`webhookDirty === true`), `"Send now"` stays enabled and sends to the *old* saved URL while the user expects it to use the draft.
   - `web/src/pages/Settings.tsx:161-165`: `"Delete N orphan blobs"` immediately calls `runPrune(true)` with no confirmation modal, even though deleting blobs from `data/blobs/` is irreversible.
   - `web/src/pages/Settings.tsx:198-200`: `"Bundle & squash history"` immediately calls `runArchive()` with `squash: true` with no confirmation modal, even though squashing replaces live git commit history in `data/world` with a single snapshot commit.
   - `web/src/pages/Settings.tsx:678-685` and `web/src/pages/Assistant.tsx:77-84`: `copyText()` calls `await navigator.clipboard.writeText(val)` without checking `navigator.clipboard?.writeText`. In insecure HTTP origins (e.g., Tailscale HTTP, older browsers, or restricted contexts) this throws an unhandled `TypeError` instead of a clean fallback message. (By contrast, `web/src/pages/Assistant.tsx:168`, `web/src/pages/Assistant.tsx:218`, and `web/src/components/CommitDetail.tsx:97` already guard it.)

2. **B-010 — Missing Settings UI for Track 1 backend features & suggestion actions**
   - `RemindersSection` (`web/src/pages/Settings.tsx:336-518`) has no controls for `muted_kinds` opt-out or viewing/clearing active `snoozed` entries exposed by the Shared Contract (`PATCH /api/reminders/config`, `POST /api/reminders/snooze`).
   - `BackupSyncSection` (`web/src/pages/Settings.tsx:213-325`) has no form to download a passphrase-encrypted `.bundle.enc` backup (`POST /api/storage/sync/encrypted-bundle`). Because `api.ts:67-77` always parses responses as JSON, this binary download must call `fetch()` directly with `APP_HEADER`.
   - `RemoteAccessSection` (`web/src/pages/Settings.tsx:664-748`) forces users to manually type a household actor name instead of offering quick-pick chips from `Places → People` (`kind === "person"`), and `SettingsPopover.tsx:10-43` does not show the active actor badge.
   - `IntegrationsSection` (`web/src/pages/Settings.tsx:520-662`) renders matched Calendar routines as generic `<a href="#/events">` links (line 620) and Timeline matched places/routines as plain links (lines 652-653) instead of read-only, user-confirmed 1-click actions (`RunSheet` preview for routines, `openLog` with suggested place for Timeline visits).

3. **B-011 — History source/actor filtering, trailer labels & origin-aware Agent URL**
   - `web/src/pages/History.tsx:28,143` and `web/src/lib/gitlog.ts:33,41` only offer a binary `"From your assistant"` chip hardcoded to `via=journal`, hiding `mcp` and `agent` commits and offering no `"Any assistant"` (`via=any`) option.
   - `web/src/lib/gitlog.ts:18-30` renders every `Via:` trailer identically as `"from your assistant"` (line 24) and omits `c.by` (`By: <actor>`) completely.
   - `web/src/pages/History.tsx` has no actor (`by`) filter input, and `web/src/components/CommitDetail.tsx:113-119` keys trailer rows solely on `k` (risking key collisions) with no link to filter by `By:` actor and no attribution display in Diary view.
   - `web/src/pages/Assistant.tsx:75` hardcodes `curl -s http://127.0.0.1:8000/api/agent/briefing` instead of using `window.location.origin` (with fallback to `http://127.0.0.1:8000`).

4. **B-004 (frontend) — Missing container & stock badges in PlaceView**
   - `web/src/components/PlaceView.tsx:279-283` (`ItemRow`) does not display `is_container` / `contents_count` or `inventory.quantity` badges even though `PlaceItem` in `web/src/types.ts:742-750` already carries those optional fields (and `web/src/pages/Items.tsx:244,249` already renders them).

---

## 2. Exact Scope & File Ownership

### Files to Edit
| File | Backlog IDs | Summary of Changes |
|---|---|---|
| `web/src/lib/settings.ts` | B-009, B-010, B-011 | Add `REMINDER_KIND_META`, `toggleMutedKind`, `parseSnoozedEntries`, `validateBundlePassphrase`, `parseDownloadFilename`, `householdPeople`, `copyToClipboard`, `agentBriefingCommand`; extend `buildReminderPatch` with optional `muted_kinds`. |
| `web/src/lib/settings.test.ts` | B-009, B-010, B-011 | Add Vitest unit tests for every new/updated helper in `settings.ts`. |
| `web/src/pages/Settings.tsx` | B-009, B-010 | Fix `"Send now"` disabled state + hint; wrap orphan blob deletion and history squash in `ConfirmDialog`; use `copyToClipboard`; add `muted_kinds` checkboxes + active snoozes list/clear; add `.bundle.enc` encrypted download form; add `Places → People` quick-pick actor chips; wire `RunSheet` and `openLog` suggestion actions. |
| `web/src/components/Shell/SettingsPopover.tsx` | B-010 | Read active actor via `readActor()` when popover opens and render `By: <actor>` badge (or `"No household actor set"` link to `#/settings`). |
| `web/src/lib/gitlog.ts` | B-011 | Add `ViaFilter`, `VIA_OPTIONS`, `readViaFilter`, `viaChipLabel`; extend `trailerChips()` with differentiated `Via:` labels and `By: <actor>` chip; update `commitQuery()` to accept `via: ViaFilter` and `by: string`. |
| `web/src/lib/gitlog.test.ts` | B-011 | Update and expand tests for `viaChipLabel`, `By:` chip, `readViaFilter`, and `commitQuery` (preserving `const SCENARIO = "SC-049-06"`). |
| `web/src/pages/History.tsx` | B-011 | Replace binary `"From your assistant"` chip with source `<select>` (`VIA_OPTIONS`); add debounced actor (`by`) filter input; read `via`/`by` from URL params; clear both in `clear()`. |
| `web/src/components/CommitDetail.tsx` | B-011 | Use composite trailer row key `${k}-${idx}`; link `By` trailer value to `#/history?by=<encoded>` and add `viaChipLabel(v)` tooltip on `Via`; show `via`/`by` chips in Diary view `.commit-foot`. |
| `web/src/pages/Assistant.tsx` | B-009, B-011 | Replace unguarded `navigator.clipboard.writeText` with `copyToClipboard` across `AgentBridgePanel`, `PackPanel`, and `PhoneSteps`; build `httpCmd` via `agentBriefingCommand(origin)`. |
| `web/src/components/PlaceView.tsx` | B-004 | Render `<contents_count> inside` accent pill when `it.is_container` and `qty <n>[ <unit>]` pill (critical tone when `qty <= min_quantity`) when `it.inventory?.quantity != null` in `ItemRow`. |
| `web/src/styles/pages.css` | B-010, B-011, B-004 | Add token-only layout styles inside `@layer pages` for reminder kinds grid, snooze list, encrypted bundle error, popover actor row, history actor input, and `.pv-item-main` badge wrapping gap. |

### Forbidden Files (MUST NOT Modify)
- `web/src/types.ts` (shared contract types are already pre-added on `main`)
- `web/src/pages/Organise.tsx` (Track 2)
- `web/src/pages/Items.tsx` (Track 2)
- `web/src/pages/ItemPage.tsx` (Track 2)
- `web/src/lib/quicklog.ts` and any `QuickLog` component (Track 2)
- `web/src/components/Dialogs.tsx` (Track 2)
- `web/src/components/ui/Dialog.tsx` and all other `web/src/components/ui/*` files
- `web/src/api.ts`, `web/src/App.tsx`, `web/src/app-context.tsx`, `web/src/components/Shell/TopBar.tsx`, `web/src/lib/assistant.ts`
- `backend/**` (especially `backend/lastseen/locator.py`)
- Any generated, local, or private directory/file (`data/`, `LASTSEEN.md`, `web/dist/`, `web/node_modules/`, `backend/.venv/`)

---

## 3. Detailed Design

### 3.1 Pure Helpers — `web/src/lib/settings.ts`

```ts
import type { Item, Place, ReminderConfig, ReminderItem } from "../types";

export type ReminderKind = ReminderItem["kind"];

export const REMINDER_KIND_META: readonly { id: ReminderKind; label: string }[] = [
  { id: "overdue_loan", label: "Overdue loans" },
  { id: "low_stock", label: "Low stock" },
  { id: "checkup_due", label: "Critical check-ups due" },
  { id: "out_of_place", label: "Out of place" },
  { id: "warranty_expiring", label: "Expiring warranties" },
] as const;

export interface SnoozedEntry {
  key: string;
  kind: ReminderKind | string;
  kindLabel: string;
  item_id: string;
  until: string;
}
```

Required helper functions and exact signatures:

1. **`buildReminderPatch(opts)`** (extended, backward-compatible):
   ```ts
   export function buildReminderPatch(opts: {
     enabled: boolean;
     interval_minutes: number;
     min_priority: number;
     webhookDirty: boolean;
     webhookDraft: string;
     muted_kinds?: readonly string[];
   }): Record<string, unknown>
   ```
   - Keeps existing keys (`enabled`, `interval_minutes`, `min_priority`, and `webhook_url` **only** when `opts.webhookDirty` is `true`).
   - When `opts.muted_kinds !== undefined`, includes `muted_kinds: [...new Set(opts.muted_kinds)]`.

2. **`toggleMutedKind(muted: readonly string[], kind: ReminderKind): ReminderKind[]`**:
   - If `muted` includes `kind`, returns a new array without `kind`.
   - Otherwise returns a new array with `kind` appended.
   - Filters output to valid `REMINDER_KIND_META` ids, deduplicated.

3. **`parseSnoozedEntries(snoozed: Record<string, string> | undefined, nowMs = Date.now()): SnoozedEntry[]`**:
   - For each `[key, until]` in `Object.entries(snoozed ?? {})`:
     - Splits at the **first** `:` (`const sep = key.indexOf(":")`). Skips if `sep <= 0` or `sep === key.length - 1`.
     - Parses `Date.parse(until)`. Skips if `Number.isNaN(exp)` or `exp <= nowMs`.
     - Maps `kind` to label from `REMINDER_KIND_META` (fallback: `kind.replace(/_/g, " ")`).
   - Sorts ascending by `Date.parse(a.until) - Date.parse(b.until)` (soonest expiry first).

4. **`validateBundlePassphrase(passphrase: string, confirm: string): string | null`**:
   - **Never trims** passphrases (leading/trailing spaces are valid passphrase characters).
   - `passphrase.length === 0` → `"Enter a passphrase."`
   - `passphrase.length < 8` → `"Use at least 8 characters."`
   - `passphrase.length > 256` → `"Use 256 characters or fewer."`
   - `confirm !== passphrase` → `"Passphrases do not match."`
   - Otherwise returns `null`.

5. **`parseDownloadFilename(disposition: string | null, fallback: string): string`**:
   - Parses `Content-Disposition` for `filename*=UTF-8''<encoded>` or `filename="<quoted>"` or `filename=<unquoted>`.
   - Strips directory separators (`/`, `\`) and control characters; if empty or unsafe, returns `fallback`.

6. **`defaultEncryptedBundleFilename(date = new Date()): string`**:
   - Formats `lastseen-world-YYYYMMDD.bundle.enc` using local calendar year/month/day padded to 2 digits (matching the Shared Contract filename template).

7. **`householdPeople(places: readonly Place[] | undefined): { id: string; name: string }[]`**:
   - Recursively walks `places` and each node's `children`.
   - Collects unique nodes (by `id`) where `node.kind === "person"` and `node.name.trim()` is non-empty.
   - Returns `{ id, name: node.name.trim() }[]` sorted with `a.name.localeCompare(b.name)`.

8. **`copyToClipboard(text: string, fallbackMessage = "This browser won't copy from here. Select and copy the text manually."): Promise<void>`**:
   - Checks `const write = globalThis.navigator?.clipboard?.writeText;`.
   - If `typeof write !== "function"`, throws `new Error(fallbackMessage)`.
   - Otherwise calls `await write.call(globalThis.navigator.clipboard, text)`. (Using `.call(clipboard, ...)` avoids illegal-invocation errors in Chromium when detached.)

9. **`agentBriefingCommand(origin?: string): string`**:
   - Treats `undefined`, `""`, and `"null"` (sandboxed/file origin) as missing and falls back to `"http://127.0.0.1:8000"`.
   - Strips trailing slashes from `origin`.
   - Returns `` `curl -s ${base}/api/agent/briefing` ``.

---

### 3.2 Shared Contract Adherence (API Calls)

| Action | Method & Path | Headers | Request Body / Query | Response / Handling |
|---|---|---|---|---|
| Save reminder config + muted kinds | `PATCH /api/reminders/config` | `X-Lastseen: 1`, `X-Lastseen-Actor` (via `api.patch`) | `{ enabled, interval_minutes, min_priority, muted_kinds, webhook_url? }` | `ReminderConfig`; reloads config |
| Clear snooze | `POST /api/reminders/snooze` | `X-Lastseen: 1`, `X-Lastseen-Actor` (via `api.post`) | `{ kind, item_id, clear: true }` | `ReminderConfig`; reloads config |
| Download encrypted bundle | `POST /api/storage/sync/encrypted-bundle` | `X-Lastseen: 1`, `Content-Type: application/json`, optional `X-Lastseen-Actor` (**direct `fetch`**) | `{ passphrase }` (len 8..256) | `200 application/octet-stream` → Blob download; non-2xx → parse JSON `{ error, detail }` into `ApiError` |
| Load people for actor chips | `GET /api/locations` | `X-Lastseen: 1` (via `useApi(..., ["places"])`) | — | `Place[]`; flattened via `householdPeople()` |
| Filter commits | `GET /api/commits?...` | `X-Lastseen: 1` (via `useApi(..., "all")`) | `via` ∈ `{any, journal, mcp, agent}`, optional `by` (trimmed, ≤ 64 chars) | `CommitPage` (`CommitRow.by?`) |
| Preview routine from Calendar/Timeline | `POST /api/routines/{id}/run?dry=1` | via existing `<RunSheet>` | handled by `RunSheet` | Read-only preview; writes only on user clicking Go |

---

### 3.3 `web/src/pages/Settings.tsx`

#### A. `StorageAndCacheSection` (B-009)
- Add state:
  - `const [confirmPrune, setConfirmPrune] = useState(false);`
  - `const [confirmSquash, setConfirmSquash] = useState(false);`
- Import `ConfirmDialog` from `../components/ui`. (Do **not** modify `Dialog.tsx`; its built-in `"Keep it"` cancel button fits both dialogs well.)
- **Delete orphan blobs**:
  - Change the danger button `onClick` (line 162) from `() => void runPrune(true)` to `() => setConfirmPrune(true)`.
  - Render `<ConfirmDialog>` gated by `open={confirmPrune && Boolean(pruneResult?.dry_run && pruneResult.orphan_count > 0)}`:
    - `danger`
    - `title="Delete orphan photo blobs?"`
    - `body`: `<p>This permanently deletes <b>{pruneResult.orphan_count}</b> unreferenced {pruneResult.orphan_count === 1 ? "file" : "files"} ({formatBytes(pruneResult.reclaimed_bytes)}) from <code>data/blobs/</code>. Referenced photos are not touched. This cannot be undone.</p>`
    - `confirmLabel`: `` `Delete ${pruneResult.orphan_count} ${pruneResult.orphan_count === 1 ? "blob" : "blobs"}` ``
    - `onConfirm`: `() => runPrune(true)`
    - `onClose`: `() => setConfirmPrune(false)`
- **Bundle & squash history**:
  - When `squash === false` (`"Create history bundle"`), clicking runs `void runArchive()` directly (lossless, non-destructive).
  - When `squash === true` (`"Bundle & squash history"`), clicking calls `setConfirmSquash(true)`.
  - Render `<ConfirmDialog>` with `open={confirmSquash}`:
    - `danger`
    - `title="Bundle and squash live git history?"`
    - `body`: `<p>lastseen will first write a lossless git bundle to {archiveOut.trim() ? <Mono>{archiveOut.trim()}</Mono> : <code>data/archives/</code>}, then replace the live commit history in <code>data/world</code> with a single snapshot commit and rebuild SQLite. Commit-level undo for older changes will no longer be available in the live repo.</p>`
    - `confirmLabel="Bundle & squash history"`
    - `onConfirm`: `() => runArchive()` (inside `runArchive()`, when `r.squashed` is true, reset `setSquash(false)` so an accidental repeat click cannot immediately re-squash)
    - `onClose`: `() => setConfirmSquash(false)`

#### B. `BackupSyncSection` (B-010)
- Add encrypted backup bundle state:
  - `const [passphrase, setPassphrase] = useState("");`
  - `const [confirmPassphrase, setConfirmPassphrase] = useState("");`
  - `const [bundleError, setBundleError] = useState<string | null>(null);`
- Compute:
  - `const pwValidation = validateBundlePassphrase(passphrase, confirmPassphrase);`
  - Show inline validation message once either field is non-empty (`(passphrase || confirmPassphrase) && pwValidation`).
- Handler `downloadEncryptedBundle(e: React.FormEvent)`:
  - `e.preventDefault();`
  - Run `const err = validateBundlePassphrase(passphrase, confirmPassphrase); if (err) { setBundleError(err); return; }`
  - Capture `const secret = passphrase;`
  - Clear `setPassphrase("")`, `setConfirmPassphrase("")`, `setBundleError(null)` immediately (and ensure clearing again in `finally` — never retain secret in React state longer than the click, never log it, never persist it, never put it in toast text).
  - Inside `gate.run("enc-bundle", async () => { ... })`:
    ```ts
    const headers: Record<string, string> = {
      ...APP_HEADER,
      "Content-Type": "application/json",
    };
    const actor = readActor();
    if (actor) headers["X-Lastseen-Actor"] = actor;

    let res: Response;
    try {
      res = await fetch("/api/storage/sync/encrypted-bundle", {
        method: "POST",
        headers,
        body: JSON.stringify({ passphrase: secret }),
      });
    } catch {
      if (typeof window !== "undefined") window.dispatchEvent(new Event(UNREACHABLE_EVENT));
      throw new ApiError(0, "api_unreachable", UNREACHABLE, null);
    }
    if (!res.ok) {
      const body = (await res.json().catch(() => null)) as { error?: string; detail?: string } | null;
      throw new ApiError(
        res.status,
        body?.error ?? "error",
        body?.detail ?? (res.statusText || `The server answered ${res.status}.`),
        body,
      );
    }
    const blob = await res.blob();
    const filename = parseDownloadFilename(res.headers.get("Content-Disposition"), defaultEncryptedBundleFilename());
    const url = URL.createObjectURL(blob);
    try {
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } finally {
      URL.revokeObjectURL(url);
    }
    toast(`Downloaded ${filename} (${formatBytes(blob.size)}).`);
    ```
  - Import `APP_HEADER`, `readActor`, `UNREACHABLE`, `UNREACHABLE_EVENT` from `../api`.
  - On catch: call `fail(err)` (**without** attaching a retry callback holding `secret`, so the passphrase is never captured in a toast closure!).
- Render `.settings-subgroup` `"Encrypted backup bundle (.bundle.enc)"` after the existing remote sync form:
  - Explanatory copy: `"Download a passphrase-encrypted git bundle for cloud drives (Drive, Dropbox, iCloud). Encrypted on the fly without writing to data/, and your passphrase is never saved or logged."`
  - Two password inputs (`type="password"`, `autoComplete="new-password"`, `minLength={8}`, `maxLength={256}`, `required`): `"Passphrase (min 8 characters)"` and `"Confirm passphrase"`.
  - Inline error `<p className="small enc-bundle-error" role="alert">` when `(passphrase || confirmPassphrase) && pwValidation` or `bundleError`.
  - Submit `<Button type="submit" size="sm" variant="primary" icon="download" busy={gate.busy("enc-bundle")} disabled={Boolean(pwValidation)} hint={pwValidation ?? undefined}>Download encrypted bundle</Button>`.

#### C. `RemindersSection` (B-009, B-010)
- Add state: `const [mutedKinds, setMutedKinds] = useState<string[]>([]);`
- Load item names for snoozed list resolution: `const itemsQ = useApi<Item[]>("/api/items", ["items"]);` (builds `Map<string, string>` of `id → name`, falling back to `item_id`).
- Sync in `useEffect` on `q.data`: `setMutedKinds(Array.isArray(q.data.muted_kinds) ? q.data.muted_kinds : []);`
- Pass `muted_kinds: mutedKinds` into `buildReminderPatch(...)` inside `save()`.
- **Per-kind opt-out checkboxes** (inside the `<form>` above the submit buttons):
  - `<fieldset className="reminder-kinds">`
    - `<legend className="sub-title">Included reminder kinds</legend>`
    - `<p className="small muted">Uncheck a kind to mute it in Organise, digest previews, and webhook deliveries.</p>`
    - `<div className="reminder-kinds-grid">` mapping `REMINDER_KIND_META`:
      - `<label className="check-field"><input type="checkbox" checked={!mutedKinds.includes(k.id)} onChange={() => setMutedKinds((cur) => toggleMutedKind(cur, k.id))} /><span>{k.label}</span></label>`
- **Fix `"Send now"` disabled state (B-009)**:
  - Compute:
    ```ts
    const sendDisabled = !hook.configured || webhookDirty;
    const sendHint = webhookDirty
      ? "Save your webhook changes first"
      : !hook.configured
        ? "Save a webhook URL first"
        : undefined;
    ```
  - Note: this guarantees `"Send now"` cannot fire when:
    - no webhook is configured (whether draft is empty, whitespace, or unsaved URL), OR
    - `webhookDirty === true` (user has edited or cleared the webhook draft without saving).
  - Pass `disabled={sendDisabled}` and `hint={sendHint}` to the `"Send now"` `<Button>`.
  - When `webhookDirty` is true and `hook.configured` is true, also offer a quiet `"Discard draft"` link button (`onClick={() => { setWebhookDraft(""); setWebhookDirty(false); }}`) beside the field helper text so users can quickly revert an accidental edit.
- **Active snoozed reminders list** (new `.settings-subgroup` between `dispatchResult` and Delivery history):
  - `const snoozedEntries = parseSnoozedEntries(cfg.snoozed);`
  - Heading: `<h3 className="sub-title">Snoozed reminders <Count n={snoozedEntries.length} /></h3>`
  - If empty: `<EmptyState inline icon="check" title="No snoozed reminders." />`
  - Else render `<ul className="snooze-list">`:
    - Each `<li key={entry.key} className="snooze-row">` displays:
      - `<span className="snooze-row-main"><a href={`#/item/${entry.item_id}`}>{itemName}</a> <Pill>{entry.kindLabel}</Pill> <span className="small muted">until {when(entry.until)}</span></span>`
      - `<Button size="sm" variant="ghost" busy={gate.busy(`unsnooze:${entry.key}`)} aria-label={`Clear snooze for ${itemName} (${entry.kindLabel})`} onClick={() => void clearSnooze(entry)}>Clear</Button>`
  - `clearSnooze(entry: SnoozedEntry)` calls:
    ```ts
    await api.post<ReminderConfig>("/api/reminders/snooze", {
      kind: entry.kind,
      item_id: entry.item_id,
      clear: true,
    });
    toast(`Cleared snooze for ${itemNames.get(entry.item_id) ?? entry.item_id}.`);
    q.reload();
    ```

#### D. `IntegrationsSection` (B-010)
- Import `useApp` from `../app-context` and `RunSheet, type RunTarget` from `../components/RunSheet`.
- Add `const { openLog } = useApp();` and `const [runTarget, setRunTarget] = useState<RunTarget | null>(null);`.
- Render `<RunSheet routine={runTarget} onClose={() => setRunTarget(null)} />` at the bottom of the section.
- **Calendar packing suggestions (`calResult.suggestions`)**:
  - `s.matched_lists`: `<Chip key={l.id} href="#/lists" title={`Open packing list ${l.name}`}>List: {l.name} ({l.item_count})</Chip>`
  - `s.matched_routines`: `<Chip key={r.id} onClick={() => setRunTarget({ id: r.id, name: r.name })} title={`Preview ${r.name} routine before running`}>Run: {r.name}</Chip>`
  - Opening `RunSheet` calls `POST /api/routines/{id}/run?dry=1` (strictly read-only); nothing is written unless the user confirms with Go.
- **Timeline visit suggestions (`tlResult.suggestions`)**:
  - `s.matched_place`:
    - Place navigation link: `<a href={`#/place/${s.matched_place.id}`}>{s.matched_place.phrase}</a>`
    - 1-click sighting action:
      ```tsx
      <Button size="sm" variant="ghost" icon="plus"
        onClick={() => openLog(undefined, undefined, "seen", {
          places: [{ id: s.matched_place!.id, phrase: s.matched_place!.phrase }],
        })}>
        Log sighting…
      </Button>
      ```
      Using `opts.places` (`Near[]`) pre-surfaces the matched place as a 1-tap suggested chip in `PlacePicker` inside `LogSightingDialog` (`web/src/components/Dialogs.tsx:147`), leaving item selection and Save confirmation entirely to the user. (Do **not** pass `opts.text` with only a place name, because `/api/quick` cannot parse a place without an item.)
  - `s.matched_routine`: `<Chip onClick={() => setRunTarget({ id: s.matched_routine!.id, name: s.matched_routine!.name })} title={`Preview ${s.matched_routine!.name} routine before running`}>Run: {s.matched_routine!.name}</Chip>`
- Note on privacy/safety: all three suggestion actions are strictly read-only until confirmed inside `RunSheet`, `LogSightingDialog`, or `#/lists`.

#### E. `RemoteAccessSection` (B-009, B-010)
- Load places: `const placesQ = useApi<Place[]>("/api/locations", ["places"]);`
- Compute: `const people = householdPeople(placesQ.data);`
- Under the household actor form, when `people.length > 0`, render:
  ```tsx
  <div className="chip-cloud" role="group" aria-label="Quick-pick from People in Places">
    <span className="small muted">People:</span>
    {people.map((p) => (
      <Chip key={p.id} pressed={savedActor === p.name} onClick={() => persistActor(p.name)}
        title={`Set household actor to ${p.name}`}>
        {p.name}
      </Chip>
    ))}
  </div>
  ```
  - Clicking a chip calls `persistActor(p.name)` (saves to `localStorage` via `saveActor`, updates `actor` & `savedActor`, shows toast). The explicit `"Clear"` button removes the actor.
- Update `copyText(val: string, msg: string)` (lines 678-685) to use `copyToClipboard(val, "This browser won't copy from here. Select the command instead.")` inside `try / catch (e) { fail(e); }`.

---

### 3.4 `web/src/components/Shell/SettingsPopover.tsx` (B-010)

- Import `readActor` from `../../api` and `Pill` from `../ui/Chip`.
- Inside `SettingsPopover`, when `open` is `true`, read `const actor = readActor();`.
  - This stays always up to date every time the popover opens, with **zero** edits to `App.tsx`, `TopBar.tsx`, or `api.ts`.
- Render right below `"Saved in this browser only."` (above `.popover-actions`):
  ```tsx
  <div className="popover-actor">
    {actor ? (
      <>
        <Pill tone="ok">By: {actor}</Pill>
        <a className="small" href="#/settings" onClick={() => setOpen(false)}>Change</a>
      </>
    ) : (
      <span className="small muted">
        No actor set · <a href="#/settings" onClick={() => setOpen(false)}>Set in Settings</a>
      </span>
    )}
  </div>
  ```

---

### 3.5 `web/src/lib/gitlog.ts` & `web/src/lib/gitlog.test.ts` (B-011)

```ts
export type ViaFilter = "" | "any" | "journal" | "mcp" | "agent";

export const VIA_OPTIONS: readonly { value: ViaFilter; label: string }[] = [
  { value: "", label: "Any source" },
  { value: "any", label: "Any assistant" },
  { value: "journal", label: "Journal" },
  { value: "mcp", label: "MCP" },
  { value: "agent", label: "HTTP Agent" },
] as const;

export function readViaFilter(value: string | null): ViaFilter {
  return value === "any" || value === "journal" || value === "mcp" || value === "agent" ? value : "";
}

export function viaChipLabel(via: string): string {
  const v = via.trim();
  if (v === "mcp" || v.startsWith("mcp ")) return "from MCP";
  if (v === "agent" || v.startsWith("agent ")) return "from AI agent";
  if (v === "journal" || v.startsWith("journal ")) return "from journal";
  return v;
}
```

- Extend `trailerChips`:
  ```ts
  export function trailerChips(
    c: Pick<CommitRow, "event" | "event_title" | "routine" | "returns" | "via" | "by" | "undoes" | "at" | "happened_at">,
    routineName?: (id: string) => string | undefined,
  ): TrailerChip[]
  ```
  - Replace `if (c.via) out.push({ key: "via", label: "from your assistant", ... })` with:
    `if (c.via) out.push({ key: "via", label: viaChipLabel(c.via), title: `Via: ${c.via}` });`
  - Add:
    `if (c.by) out.push({ key: "by", label: `By: ${c.by}`, title: `By: ${c.by}`, href: `#/history?by=${encodeURIComponent(c.by)}` });`
- Update `commitQuery`:
  ```ts
  export function commitQuery(f: {
    kinds: string[]; item: string; q: string; day: string; place: string; weekday: string; via: ViaFilter; by: string;
  }): string {
    const p = new URLSearchParams({ limit: "60" });
    if (f.kinds.length) p.set("kind", f.kinds.join(","));
    if (f.item) p.set("item", f.item);
    if (f.q) p.set("q", f.q);
    if (f.day) p.set("day", f.day);
    if (f.place) p.set("place", f.place);
    if (f.weekday) p.set("weekday", f.weekday);
    if (f.via) p.set("via", f.via);
    if (f.by.trim()) p.set("by", f.by.trim());
    return p.toString();
  }
  ```

---

### 3.6 `web/src/pages/History.tsx` (B-011)

- Replace `viaOnly` state (`line 28`) with:
  - `const [via, setVia] = useState<ViaFilter>(() => readViaFilter(params.get("via")));`
  - `const [by, setBy] = useState(() => (params.get("by") ?? "").trim());`
  - `const [debouncedBy, setDebouncedBy] = useState(by);`
  - Debounce `by` into `debouncedBy` with `250 ms` `setTimeout` (matching `q` at line 44).
- Pass `{ kinds: [...kinds], item, q: debounced, day, place, weekday, via, by: debouncedBy }` to `commitQuery(...)`.
- In `.history-filters .row`:
  - Replace `<Chip pressed={viaOnly} ...>From your assistant</Chip>` (line 143) with:
    ```tsx
    <select className="select" value={via} onChange={(e) => setVia(readViaFilter(e.target.value))}
      aria-label="Filter by source">
      {VIA_OPTIONS.map((o) => <option key={o.value || "all"} value={o.value}>{o.label}</option>)}
    </select>
    <input className="input history-actor" type="search" placeholder="Actor (By: e.g. Alex)" maxLength={64}
      value={by} onChange={(e) => setBy(e.target.value)} aria-label="Only changes by this household actor" />
    ```
- Update `filtered`:
  `const filtered = kinds.size > 0 || !!item || !!debounced || !!day || !!place || !!weekday || !!via || !!debouncedBy;`
- Update `clear()`:
  Reset `setVia("")`, `setBy("")`, `setDebouncedBy("")`, `setParam("via", null)`, `setParam("by", null)` alongside the existing resets.
- **Accessibility note:** Keep trailer chips inside `<button className="commit-row">` (line 173) rendered as non-interactive `<span>` elements — never nest `<a href={t.href}>` inside `<button>`. Clicking to filter by `By:` actor is placed in `CommitDetail.tsx` (`GitShowHead` and Diary `.commit-foot`).
- Update the doc comment at line 17 to mention `from journal`, `from MCP`, `from AI agent`, and `By: <actor>`.

---

### 3.7 `web/src/components/CommitDetail.tsx` (B-011)

- Import `viaChipLabel` from `../lib/gitlog`.
- In `GitShowHead` (lines 113-119):
  - Key each row by `` `${k}-${idx}` `` instead of `k`.
  - When `k === "By"`, render `<a href={`#/history?by=${encodeURIComponent(v)}`} title={`Show changes by ${v}`}><Mono>{v}</Mono></a>`.
  - When `k === "Via"`, add `title={viaChipLabel(v)}` on `<dd>`.
- In `CommitBody` `.commit-foot` (lines 69-84):
  - When `!gitDetails` (Diary view):
    - If `data.via`: render `<span className="trailer-chip small" title={`Via: ${data.via}`}>{viaChipLabel(data.via)}</span>`.
    - If `data.by`: render `<a className="trailer-chip small" href={`#/history?by=${encodeURIComponent(data.by)}`} title={`Show changes by ${data.by}`}>By: {data.by}</a>`.

---

### 3.8 `web/src/pages/Assistant.tsx` (B-009, B-011)

- Import `agentBriefingCommand` and `copyToClipboard` from `../lib/settings`.
- In `AgentBridgePanel`:
  - Replace line 75 with:
    ```ts
    const httpCmd = agentBriefingCommand(typeof window !== "undefined" ? window.location.origin : undefined);
    ```
  - Replace `copyText` (lines 77-84) with:
    ```ts
    async function copyText(val: string, msg: string) {
      try {
        await copyToClipboard(val, "This browser won't copy from here. Select the command instead.");
        toast(msg);
      } catch (e) {
        fail(e);
      }
    }
    ```
- Also update `PackPanel.copy` (line 168-169) and `PhoneSteps.copyPrompt` (line 218-219) to call `copyToClipboard(...)` so every copy control in `Assistant.tsx` shares the exact same guard.

---

### 3.9 `web/src/components/PlaceView.tsx` (B-004 frontend)

In `ItemRow` (`web/src/components/PlaceView.tsx:279-283`), compute stock display flags and render pills matching `Items.tsx:244,249`:

```tsx
const qty = it.inventory?.quantity;
const minQty = it.inventory?.min_quantity;
const lowStock = qty != null && minQty != null && qty <= minQty;
const unit = it.inventory?.unit ? ` ${it.inventory.unit}` : "";
```

Inside `<span className="pv-item-main">`, right after the `critical` pill:

```tsx
{it.is_container && (
  <Pill tone="accent" title={`${it.contents_count ?? 0} ${it.contents_count === 1 ? "item" : "items"} packed inside`}>
    {it.contents_count ?? 0} inside
  </Pill>
)}
{qty != null && (
  <Pill tone={lowStock ? "crit" : "ink"}
    title={minQty != null ? `Stock: ${qty}${unit} (minimum ${minQty}${unit})` : `Stock: ${qty}${unit}`}>
    qty {qty}{unit}
  </Pill>
)}
```

Note: `qty === 0` is handled accurately because we check `qty != null` (not truthiness). When `minQty` is `null`/`undefined`, the pill uses neutral `"ink"` tone.

---

### 3.10 `web/src/styles/pages.css`

All additions go inside `@layer pages { ... }` and **strictly** use design tokens from `tokens.css` (zero raw hex/rgb/hsl colors):

- `.reminder-kinds`: `border: 0; padding: 0; margin: 0; display: grid; gap: var(--space-1);`
- `.reminder-kinds legend`: `padding: 0; font: 600 var(--text-sm) / 1.3 var(--font-ui); color: var(--ink-2); letter-spacing: 0.02em;`
- `.reminder-kinds-grid`: `display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr)); gap: var(--space-1) var(--space-3);`
- `.snooze-list`: `list-style: none; margin: 0; padding: 0; display: grid; gap: var(--space-1);`
- `.snooze-row`: `display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-2); padding: var(--space-2) var(--space-3); border: 1px solid var(--line); border-radius: var(--r-md); background: var(--surface-2);`
- `.snooze-row-main`: `display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-1) var(--space-2); min-width: 0; overflow-wrap: anywhere;`
- `.enc-bundle-error`: `color: var(--crit-ink); font-weight: 500;`
- `.popover-actor`: `display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2); padding-top: var(--space-2); border-top: 1px solid var(--line);`
- `.history-actor`: `width: min(14rem, 100%);`
- Update `.pv-item-main` (line 408): change `gap: 0 var(--space-2); align-items: baseline;` → `gap: var(--space-1) var(--space-2); align-items: center;` so wrapped container/qty badges stay visually separated.

---

## 4. Edge Cases & Error Handling

### Undo & Destructive Safety
- **Orphan blob deletion** and **history squash** cannot be undone; both require explicit `ConfirmDialog` confirmation (`danger`, focus defaults to `"Keep it"` via `Dialog.tsx:122`). Non-destructive `"Create history bundle"` (`squash === false`) does **not** prompt.
- `runPrune(true)` and `runArchive()` catch errors via `fail(e, retry)` so the user gets a clear error toast with a retry action. After a successful squash, `squash` checkbox resets to `false`.
- **Calendar & Timeline suggestion actions** never write on click: routines open `RunSheet` (`?dry=1`), lists navigate to `#/lists`, and Timeline places open `LogSightingDialog` pre-seeded with `opts.places`.

### Privacy & Security
- **Encrypted bundle passphrase**: never trimmed, never logged, never persisted to `localStorage`/`sessionStorage`, cleared from React state on submit and again in `finally`, and **never** captured inside a `fail(err, retry)` closure.
- **Webhook masking**: `buildReminderPatch` omits `webhook_url` unless `webhookDirty` is `true`, so toggling `muted_kinds`, `enabled`, `interval_minutes`, or `min_priority` never overwrites a masked server webhook.
- **`X-Lastseen: 1` header**: direct `fetch` in `BackupSyncSection` sends `APP_HEADER` (and `X-Lastseen-Actor` when set).
- **Download filename sanitization**: `parseDownloadFilename` strips `/` and `\` and control characters before assigning `a.download`.
- **Clipboard fallback**: `copyToClipboard` checks `globalThis.navigator?.clipboard?.writeText` and calls it with proper `this` binding, failing cleanly with a user-actionable error toast when unavailable.

### Validation & Boundary Conditions
- **Webhook `"Send now"`**: disabled whenever `!hook.configured || webhookDirty` (covers unsaved new URL, whitespace draft, modified existing URL, and cleared draft).
- **Passphrase length**: enforced client-side (`8..256` chars, matching server) and exact mismatch message; server `409 empty_world` and `422 validation_error` JSON bodies parsed into `ApiError` and shown via `fail()`.
- **Snoozed reminders**: expired or malformed keys (`"no-colon"`, `":item"`, `"kind:"`, invalid ISO timestamp) are filtered out defensively by `parseSnoozedEntries`.
- **History filters**: `readViaFilter` coerces invalid `?via=` URL params to `""`. Empty/whitespace `by` filter is omitted from query string.
- **Assistant origin**: `"null"` origin (sandboxed iframe / `file://`) falls back to `http://127.0.0.1:8000`.
- **PlaceView badges**: `qty === 0` renders `qty 0` (critical if `min_quantity != null && 0 <= min_quantity`). `is_container` with `contents_count === undefined` renders `0 inside`.

### Accessibility
- No nested interactive elements (`<span>`, never `<a>`, inside `<button className="commit-row">` in `History.tsx`).
- Every new `<input>`, `<select>`, and icon/action button has an explicit `<label>` or `aria-label`.
- Reminder kind checkboxes sit inside a `<fieldset>` with `<legend>`.
- Inline passphrase validation and API errors use `role="alert"`.
- Confirm dialogs inherit native `<dialog>` focus trapping, `Esc` close, and `data-autofocus` on `"Keep it"` from `Dialog.tsx`.
- All controls meet `44px` touch targets under `@media (pointer: coarse)` via shared `Button`/`Chip`/`.check-field` tokens.
- Zero raw colors outside `tokens.css`.

---

## 5. Acceptance Criteria

- [ ] **B-009:** `"Send now"` in `RemindersSection` is disabled whenever `!hook.configured || webhookDirty`, with an explanatory `hint`.
- [ ] **B-009:** Clicking `"Delete N orphan blobs"` opens a `danger` `ConfirmDialog`; cancelling leaves blobs untouched; confirming executes prune.
- [ ] **B-009:** Clicking `"Bundle & squash history"` (`squash === true`) opens a `danger` `ConfirmDialog`; cancelling does nothing; confirming executes bundle + squash and resets `squash` to `false`. `"Create history bundle"` (`squash === false`) runs without a confirmation modal.
- [ ] **B-009:** All copy buttons in `Settings.tsx` and `Assistant.tsx` use `copyToClipboard` and show a clean error toast instead of throwing `TypeError` when `navigator.clipboard?.writeText` is missing.
- [ ] **B-010:** `RemindersSection` renders checked-by-default opt-out checkboxes for all 5 reminder kinds (`REMINDER_KIND_META`), saves `muted_kinds` via `PATCH /api/reminders/config`, and never sends `webhook_url` unless `webhookDirty`.
- [ ] **B-010:** `RemindersSection` displays active (non-expired) snoozed reminders with item link, kind pill, expiry time, and `"Clear"` button calling `POST /api/reminders/snooze` with `{ kind, item_id, clear: true }`.
- [ ] **B-010:** `BackupSyncSection` provides a passphrase + confirm passphrase form calling `fetch("POST /api/storage/sync/encrypted-bundle")` with `X-Lastseen: 1` (and `X-Lastseen-Actor` if set), triggers `.bundle.enc` download, parses JSON error bodies on non-OK responses, and immediately clears passphrases from state without logging/persisting/retrying with secret.
- [ ] **B-010:** `RemoteAccessSection` renders quick-pick actor `<Chip>`s sourced from `useApi<Place[]>("/api/locations", ["places"])` filtered to `kind === "person"`.
- [ ] **B-010:** `SettingsPopover.tsx` displays the active actor badge (`By: <actor>`) or a link to set one when opened.
- [ ] **B-010:** Calendar/Timeline suggestions offer read-only 1-click actions: matched routines open `RunSheet`, matched lists link to `#/lists`, matched Timeline places open `openLog(undefined, undefined, "seen", { places: [{ id, phrase }] })`.
- [ ] **B-011:** `History.tsx` replaces the binary chip with a source `<select>` (`Any source`, `Any assistant` = `any`, `Journal` = `journal`, `MCP` = `mcp`, `HTTP Agent` = `agent`).
- [ ] **B-011:** `History.tsx` includes a debounced actor (`by`) filter input initialized from `?by=` and passed through `commitQuery()`.
- [ ] **B-011:** `trailerChips()` differentiates `Via:` (`"from MCP"`, `"from AI agent"`, `"from journal"`, fallback `via`) and emits `By: <actor>` chip for `c.by`.
- [ ] **B-011:** `CommitDetail.tsx` uses safe trailer keys, links `By` to `#/history?by=<encoded>`, adds `viaChipLabel` tooltip on `Via`, and renders `via`/`by` attribution in Diary `.commit-foot`.
- [ ] **B-011:** `Assistant.tsx` HTTP Agent Bridge endpoint uses `window.location.origin` with fallback `http://127.0.0.1:8000`.
- [ ] **B-004 (frontend):** `PlaceView.tsx` `ItemRow` renders `<contents_count> inside` accent pill when `it.is_container` and `qty <n>[ <unit>]` pill (`crit` tone when `qty <= min_quantity`) when `it.inventory?.quantity != null`.
- [ ] Styling in `web/src/styles/pages.css` uses tokens only (no raw hex/rgb/hsl values).
- [ ] No forbidden files were touched; `git diff --stat` contains only files listed in §2.

---

## 6. Verification Test Plan

### Unit Tests — `web/src/lib/settings.test.ts`
1. `buildReminderPatch`: includes `muted_kinds` when provided, deduplicates values, omits `muted_kinds` when `undefined`, still omits `webhook_url` when `!webhookDirty`.
2. `toggleMutedKind`: adds an unmuted kind, removes an already-muted kind, drops unknown kind strings.
3. `parseSnoozedEntries`: keeps active future entries sorted soonest-first, drops expired entries (`<= nowMs`), drops malformed keys (`"bad"`, `":id"`, `"low_stock:"`) and invalid timestamps, maps known and unknown kind labels.
4. `validateBundlePassphrase`: rejects empty, `< 8`, `> 256`, mismatch; accepts exact match including leading/trailing whitespace (`"  pass1234  "`).
5. `parseDownloadFilename`: extracts quoted, unquoted, and RFC 5987 `filename*=` values; strips path traversal characters; falls back when header missing/malformed.
6. `defaultEncryptedBundleFilename`: returns `lastseen-world-YYYYMMDD.bundle.enc`.
7. `householdPeople`: recursively extracts `kind === "person"` nodes from nested `Place` trees, ignores rooms/zones/spots/virtual, deduplicates by `id`, sorts alphabetically, handles `undefined`.
8. `copyToClipboard`: calls `navigator.clipboard.writeText` with proper `this` binding when present; throws descriptive `Error` when `navigator.clipboard` is `undefined`.
9. `agentBriefingCommand`: uses provided origin, strips trailing slash, falls back to `http://127.0.0.1:8000` for `undefined`, `""`, and `"null"`.

### Unit Tests — `web/src/lib/gitlog.test.ts`
*(Keep `const SCENARIO = "SC-049-06"` intact.)*
1. `readViaFilter`: accepts `"any"`, `"journal"`, `"mcp"`, `"agent"`; returns `""` for `null`, `""`, or unknown values.
2. `viaChipLabel`: `"mcp"` and `"mcp session-1"` → `"from MCP"`; `"agent"` and `"agent bot"` → `"from AI agent"`; `"journal"` and `"journal 0123456789ab"` → `"from journal"`; `"custom-tool"` → `"custom-tool"`.
3. `trailerChips`: verifies differentiated `via` chips, `By: Alex` chip with `href: "#/history?by=Alex"` (and URL-encoding for names with spaces), and existing `routine`/`event`/`returns`/`undoes`/`when` chips.
4. `commitQuery`: includes `via=any|journal|mcp|agent` and trimmed `by=...` only when non-empty; omits both when default.

### Commands to Run
From `web/`:
```powershell
npm test
npm run typecheck
npm run build
```
From repo root (confirm no scenario regressions and no forbidden files touched):
```powershell
git status
git diff --stat
```
Manual / Playwright smoke checks against a temp `LASTSEEN_DATA`:
1. Settings → Reminders: edit webhook draft and verify `"Send now"` is disabled with hint; toggle a kind checkbox, save, reload, confirm persistence; clear a snoozed reminder (seeded via `POST /api/reminders/snooze`).
2. Settings → Storage & Cache: verify `ConfirmDialog` opens for both orphan blob deletion and history squash; cancelling makes no write.
3. Settings → Backup Sync: enter mismatched / short passphrases (blocked client-side), then valid matching passphrases and verify `.bundle.enc` downloads and fields immediately clear.
4. Settings → Remote Access & `SettingsPopover`: click a person chip from `Places → People`, open gear popover, verify `By: <name>` badge appears.
5. Settings → Integrations: load sample `.ics` / Timeline JSON; click matched routine (`RunSheet` opens without writing), matched list (`#/lists`), and matched place (`LogSightingDialog` opens with place suggested).
6. History: filter by each source option and actor name; open a commit in both Git log and Diary views and verify `Via:`/`By:` attribution and link.
7. Assistant: verify HTTP Agent Bridge displays current origin URL.
8. PlaceView: open a place containing a container item and a low-stock item; verify `<n> inside` and `qty <n>` badges render cleanly on desktop and mobile widths.
