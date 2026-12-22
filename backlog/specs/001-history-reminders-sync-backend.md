# 001 — History Filtering, Reminder Mute/Snooze, Encrypted Bundle Download & PlaceView Metadata

- **Status:** `done` (`d0f1a1f`, merged `358b80e`)
- **Track:** Track 1 (Backend) — branch `feat/backlog-backend`
- **Backlog IDs:** **B-001**, **B-002**, **B-003**, **B-004 (backend)**
- **Owner files:**
  - `backend/lastseen/store.py`
  - `backend/lastseen/history.py`
  - `backend/lastseen/reminders.py`
  - `backend/lastseen/inventory.py`
  - `backend/lastseen/sync.py`
  - `backend/lastseen/placeview.py`
  - `backend/lastseen/api.py`
  - `backend/tests/test_backlog_backend.py` (new test module)

---

## 1. Problem / Motivation

Four backend gaps block Track 2/3 usability fixes and create real correctness/safety issues:

1. **B-001 — History `via` / `by` filtering & `snapshot()` parity**
   - `Store.commits()` (`backend/lastseen/store.py:674-675`) filters `via` using `AND via LIKE ?` with `f"{via} %"`, which misses any exact `via = ?` match and has no `"any"` option to list all assistant-attributed commits across `journal`, `mcp`, and `agent`.
   - `HistoryMixin.commits()` (`backend/lastseen/history.py:279-300`) rejects `via="any"` at line 289 (`if via and via not in ("journal", "mcp", "agent"):`) and does not accept a `by` actor filter at all, even though `commits.by_actor` already exists in the SQLite schema (`backend/lastseen/store.py:64`, added in schema v10) and `Store._commit_row()` already returns `"by": r["by_actor"]` (`backend/lastseen/store.py:652`).
   - `GET /api/commits` (`backend/lastseen/api.py:785-790`) has no `by` query parameter and calls `world.commits(...)` with 11 positional arguments.
   - `Store.snapshot()` (`backend/lastseen/store.py:738-741`) omits `c["by"]` from its `commits` tuple, so `World.rebuild()` reproducing `By:` trailers is not verified by `SC-003-05` (`rebuild() == snapshot()`).

2. **B-002 — Reminder mute/snooze & `checkup_due` location metadata**
   - `backend/lastseen/reminders.py:113-122` (`default_config()`) has no `muted_kinds` or `snoozed` fields, no `REMINDER_KINDS` constant, no pure-read snooze pruning in `public_config()` (`backend/lastseen/reminders.py:99-106`), and no snooze setter.
   - `InventoryMixin.reminders()` (`backend/lastseen/inventory.py:207-336`) always returns every reminder kind with no opt-out or snooze filtering, no `hidden_count`, and no `location_id` / `location_phrase` on `checkup_due` rows (lines 274-289) even though `loc = views[d["id"]].get("location")` is already computed on line 275. Track 2's 1-click "Still there" action needs those fields.
   - `GET /api/reminders` (`backend/lastseen/api.py:572-574`) accepts no query parameters, and there is no `POST /api/reminders/snooze` endpoint.
   - `ReminderConfigPatch` (`backend/lastseen/api.py:409-413`) does not accept `muted_kinds`.
   - `build_digest()` (`backend/lastseen/reminders.py:174-194`) calls `world.reminders(at=at)` on line 176, so filtering in `world.reminders()` automatically keeps digests, `context.py:447`, and `integrations.py:196` consistent.

3. **B-003 — Zero-write encrypted bundle download endpoint**
   - `export_encrypted_bundle()` (`backend/lastseen/sync.py:187-202`) writes to a server-side filesystem path (`out_path`), which is fine for CLI but unsuitable for browser downloads.
   - There is no in-memory helper returning encrypted bundle bytes (`build_encrypted_bundle_bytes(world, passphrase)`) and no `POST /api/storage/sync/encrypted-bundle` HTTP endpoint (`backend/lastseen/api.py:549-566`).
   - Also note `export_encrypted_bundle()` calls `encrypt_bytes()` (`backend/lastseen/sync.py:161-170`), which only rejects empty passphrases rather than enforcing the ≥ 8 character contract for the new download endpoint.

4. **B-004 (backend) — Container & inventory metadata on `PlaceView`**
   - `PlaceViewMixin.place_view()`'s inner `row(d)` (`backend/lastseen/placeview.py:80-84`) returns `self._lite(d)` plus `last_seen`, `p_here`, `importance`, and `garment`, omitting `is_container`, `contents_count`, `container`, and `inventory`. Track 3's `PlaceView.tsx` needs those fields to render container and stock/condition badges without N+1 requests.
   - Existing tests in `backend/tests/test_place_view.py` (lines 1-55) and `backend/tests/test_retired_photo_map.py` (lines 41-47) do **not** assert exact key equality on item rows, so adding these keys is backwards-compatible.

---

## 2. Exact Scope & File Ownership

### Files to Edit
- `backend/lastseen/store.py` — B-001 (`Store.commits()`, `Store.snapshot()`)
- `backend/lastseen/history.py` — B-001 (`HistoryMixin.commits()`, import `SAFE_BY`)
- `backend/lastseen/reminders.py` — B-002 (`REMINDER_KINDS`, `DEFAULT_SNOOZE_HOURS`, `MAX_SNOOZE_HOURS`, `active_snoozes()`, `default_config()`, `public_config()`, `save_config()`, `set_snooze()`)
- `backend/lastseen/inventory.py` — B-002 (`InventoryMixin.reminders(at=None, include_muted=False)`)
- `backend/lastseen/sync.py` — B-003 (`MIN_PASSPHRASE_LENGTH`, `MAX_PASSPHRASE_LENGTH`, `build_encrypted_bundle_bytes()`)
- `backend/lastseen/placeview.py` — B-004 (`PlaceViewMixin.place_view()` `row(d)`)
- `backend/lastseen/api.py` — B-001 (`GET /api/commits`), B-002 (`GET /api/reminders`, `ReminderConfigPatch`, `ReminderSnoozeIn`, `POST /api/reminders/snooze`), B-003 (`EncryptedBundleIn`, `POST /api/storage/sync/encrypted-bundle`)

### Files to Create
- `backend/tests/test_backlog_backend.py` — unit & API tests for B-001, B-002, B-003, B-004 (backend)

### Forbidden Files (DO NOT MODIFY)
- `backend/lastseen/locator.py` (`[HAND]` learner-owned, pure)
- `backend/lastseen/worldrepo.py` (`SAFE_VIA`, `SAFE_BY`, git plumbing — no changes needed)
- `backend/lastseen/bulk.py` (keep `EXPORT_COLUMNS` unchanged per `SC-035-08`)
- `backend/lastseen/backup.py` (keep whitelist archive rules untouched)
- `backend/lastseen/service.py`, `backend/lastseen/context.py`, `backend/lastseen/integrations.py`, `backend/lastseen/agent_tools.py`, `backend/lastseen/cli.py` (existing callers already compatible)
- Any file under `web/` (owned by Tracks 2 & 3; `web/src/types.ts` already carries the shared contract)
- `backend/lastseen/store.py` `SCHEMA_VERSION` — **do NOT bump**: `commits.by_actor` already exists since schema v10, and `backend/tests/test_storage_arch_fixes.py:248` asserts `SCHEMA_VERSION == "11"`.

---

## 3. Detailed Design

### 3.1 B-001 — History `via` matching, `by` actor filter, and `snapshot()` parity

#### `backend/lastseen/store.py`
1. **`Store.commits(...)`** (lines 667-696):
   ```python
   def commits(self, kinds=None, item=None, place=None, event=None, q=None, day=None, before=None,
               limit=50, places_any=None, weekday=None, routine=None, via=None, by=None) -> list[dict]:
   ```
   Replace lines 674-675 with:
   ```python
   if via == "any":
       sql += " AND via IS NOT NULL AND via != ''"
   elif via:
       sql += " AND (via = ? OR via LIKE ?)"; args += [via, f"{via} %"]
   if by:
       sql += " AND by_actor = ?"; args.append(by)
   ```
   - Exact/prefix matching ensures `via="mcp"` matches `"mcp"` and `"mcp claude 1234abcd"`, never `"mcp2"`.
   - `by` is an exact parameterized match against `by_actor`.
   - No SQL schema or index change; `SCHEMA_VERSION` stays `"11"`.

2. **`Store.snapshot()`** (lines 738-741):
   Append `c["by"]` to the `commits` tuple:
   ```python
   "commits": [(c["sha"], c["ord"], c["kind"], c["event"], tuple(c["items"]), tuple(c["places"]), c["undoes"],
                c["via"], c["happened_at"], c["weekday"], c["hour"], c["routine"], c["returns"],
                json.dumps(c["moves"], sort_keys=True), c["by"])
               for c in self.commits(limit=1_000_000)],
   ```
   Verified via repo search: no existing test unpacks `snapshot()["commits"]` to a fixed tuple length.

#### `backend/lastseen/history.py`
1. Update import on line 28:
   ```python
   from .worldrepo import KINDS, SAFE_BY, SAFE_REV, commit_verb, split_message
   ```
2. Update **`HistoryMixin.commits(...)`** (lines 279-300):
   ```python
   def commits(self, kind: str | None = None, item: str | None = None, place: str | None = None,
               event: str | None = None, q: str | None = None, day: str | None = None,
               before: int | None = None, limit: int = 50, weekday: str | None = None,
               routine: str | None = None, via: str | None = None, by: str | None = None) -> dict:
   ```
   - Update `via` validation (lines 289-290):
     ```python
     if via and via not in ("any", "journal", "mcp", "agent"):
         raise DomainError(422, "validation_error", "via is any, journal, mcp or agent.", field="via")
     ```
   - Add `by` normalization & validation right after `via`:
     ```python
     clean_by: str | None = None
     if by is not None:
         candidate = " ".join(str(by).split())
         if candidate:
             if len(candidate) > 64 or not SAFE_BY.fullmatch(candidate):
                 raise DomainError(
                     422, "validation_error",
                     "by must be 1–64 letters, digits, spaces, or .@+- characters.",
                     field="by",
                 )
             clean_by = candidate
     ```
     (`SAFE_BY` in `worldrepo.py:85` is `re.compile(r"[\w .@+-]{1,64}")`, blocking control chars/newlines/header injection.)
   - Pass `by=clean_by` to `self.store.commits(...)` (line 299-300):
     ```python
     rows = self.store.commits(kinds, item, None, event, q, day, before, limit + 1, places_any=within,
                               weekday=wd, routine=routine or None, via=via or None, by=clean_by)
     ```
   - `self._commit_view(r, ...)` (`history.py:352`) already preserves `row["by"]` from `Store._commit_row()`.
   - Leave `HistoryMixin.commit_log()` (`history.py:310-331`) untouched.

#### `backend/lastseen/api.py`
Update **`GET /api/commits`** (lines 785-790):
```python
@app.get("/api/commits")
def commits(kind: str | None = None, item: str | None = None, place: str | None = None,
            event: str | None = None, q: str | None = None, day: str | None = None,
            before: int | None = None, limit: int = 50, weekday: str | None = None,
            routine: str | None = None, via: str | None = None, by: str | None = None):
    return world.commits(kind, item, place, event, q, day, before, limit, weekday, routine, via, by)
```

---

### 3.2 B-002 — Reminder `muted_kinds`, per-item snoozing & `checkup_due` location

#### `backend/lastseen/reminders.py`
1. Add imports & constants (near lines 18, 27-28):
   ```python
   from datetime import datetime, timedelta

   REMINDER_KINDS = ("overdue_loan", "low_stock", "checkup_due", "out_of_place", "warranty_expiring")
   DEFAULT_SNOOZE_HOURS = 168
   MAX_SNOOZE_HOURS = 2160
   ```
2. Add pure helpers (no disk writes):
   ```python
   def active_snoozes(snoozed: Any, at: datetime | None = None) -> dict[str, str]:
       """Return only unexpired `<kind>:<item_id> -> ISO UTC expiry` entries relative to `at or now()`."""
       if not isinstance(snoozed, dict):
           return {}
       ref = at or now()
       active: dict[str, str] = {}
       for key, raw_until in snoozed.items():
           if not isinstance(key, str) or ":" not in key or not isinstance(raw_until, str):
               continue
           try:
               until_dt = parse_dt(raw_until)
           except (TypeError, ValueError):
               continue
           if until_dt > ref:
               active[key] = raw_until
       return active


   def _normalize_muted_kinds(raw: Any) -> list[str]:
       if not isinstance(raw, list):
           raise DomainError(422, "validation_error", "muted_kinds must be a list of reminder kinds.")
       out: list[str] = []
       for k in raw:
           if not isinstance(k, str) or k not in REMINDER_KINDS:
               raise DomainError(
                   422, "validation_error",
                   f"Each muted kind must be one of {', '.join(REMINDER_KINDS)}.",
               )
           if k not in out:
               out.append(k)
       return out
   ```
3. Update **`default_config()`** (lines 113-122):
   Add:
   ```python
   "muted_kinds": [],
   "snoozed": {},
   ```
4. Update **`public_config(data_dir_or_cfg, at: datetime | None = None) -> dict[str, Any]`** (lines 99-106):
   Pure read — **never** calls `_write_config`.
   ```python
   def public_config(data_dir_or_cfg: Path | str | dict[str, Any], at: datetime | None = None) -> dict[str, Any]:
       """Return reminders config with `webhook_url` masked, `webhook_configured` boolean,
       normalized `muted_kinds`, and only active (unexpired) `snoozed` entries. Pure read."""
       cfg = load_config(Path(data_dir_or_cfg)) if isinstance(data_dir_or_cfg, (Path, str)) else dict(data_dir_or_cfg)
       raw_url = (cfg.get("webhook_url") or "").strip() or None
       out = dict(cfg)
       out["webhook_url"] = mask_webhook_url(raw_url)
       out["webhook_configured"] = bool(raw_url)
       raw_muted = cfg.get("muted_kinds") if isinstance(cfg.get("muted_kinds"), list) else []
       out["muted_kinds"] = list(dict.fromkeys(k for k in raw_muted if isinstance(k, str) and k in REMINDER_KINDS))
       out["snoozed"] = active_snoozes(cfg.get("snoozed"), at=at)
       return out
   ```
5. Update **`save_config(data_dir: Path, patch: dict[str, Any]) -> dict[str, Any]`** (lines 139-163):
   - After handling `webhook_url`, add:
     ```python
     if "muted_kinds" in patch and patch["muted_kinds"] is not None:
         cfg["muted_kinds"] = _normalize_muted_kinds(patch["muted_kinds"])
     cfg["snoozed"] = active_snoozes(cfg.get("snoozed"))
     ```
   - Calls `_write_config(data_dir, cfg)` and returns `cfg`. (Note: `muted_kinds: []` clears all muted kinds; omitting `muted_kinds` preserves existing `muted_kinds`; passing `muted_kinds: None` leaves it unchanged, consistent with `enabled`/`interval_minutes`/`min_priority`.)
6. Add **`set_snooze(...)`**:
   ```python
   def set_snooze(
       data_dir: Path,
       kind: str,
       item_id: str,
       *,
       hours: int = DEFAULT_SNOOZE_HOURS,
       clear: bool = False,
       at: datetime | None = None,
   ) -> dict[str, Any]:
       """Set or clear a snooze for `<kind>:<item_id>` in `data/config/reminders.json`."""
       if kind not in REMINDER_KINDS:
           raise DomainError(422, "validation_error", f"kind must be one of {', '.join(REMINDER_KINDS)}.")
       clean_id = (item_id or "").strip()
       if not clean_id or len(clean_id) > 120:
           raise DomainError(422, "validation_error", "item_id must be a non-empty string (at most 120 characters).")
       ref = at or now()
       cfg = load_config(data_dir)
       snoozed = active_snoozes(cfg.get("snoozed"), at=ref)
       key = f"{kind}:{clean_id}"
       if clear:
           snoozed.pop(key, None)
       else:
           if isinstance(hours, bool) or not isinstance(hours, int) or not 1 <= hours <= MAX_SNOOZE_HOURS:
               raise DomainError(422, "validation_error", f"hours must be a whole number between 1 and {MAX_SNOOZE_HOURS}.")
           snoozed[key] = iso(ref + timedelta(hours=hours))
       cfg["snoozed"] = snoozed
       _write_config(data_dir, cfg)
       return cfg
   ```
7. **`build_digest(world, min_priority: int = 3, at: datetime | None = None)`** (lines 174-194):
   Already calls `world.reminders(at=at)` (with default `include_muted=False`), so muted kinds and active snoozes are automatically excluded from digests, `digest_hash`, and webhook deliveries without changing `build_digest()`'s signature.
   Note: `dispatch_reminders()` (`reminders.py:228-276`) calls `build_digest(world, min_priority=prio)`, so scheduled and manual dispatches obey `muted_kinds` and `snoozed`.

#### `backend/lastseen/inventory.py`
Update **`InventoryMixin.reminders(self, at: datetime | None = None, include_muted: bool = False) -> dict`** (lines 207-336):
1. Import helper inside `inventory.py` (no circular import — `reminders.py` does not import `inventory.py`):
   ```python
   from .reminders import active_snoozes, load_config
   ```
2. On **`checkup_due`** items (lines 274-289), add `location_id` and `location_phrase`:
   ```python
   loc = views[d["id"]].get("location")
   can_confirm = bool(loc and not loc.get("deleted") and loc.get("kind") != "person")
   reminders.append({
       "kind": "checkup_due",
       "priority": 3 if d.get("importance") == "critical" else 4,
       "item_id": d["id"],
       "item_name": d["name"],
       "title": f"Check on {d['name']}",
       "detail": (
           "Never placed or checked" if days_ago is None
           else f"Last checked {days_ago}d ago (every {days_limit}d)"
       ) + (f" · last at {loc['phrase']}" if loc else ""),
       "action": "confirm_location",
       "days_ago": days_ago,
       "check_every_days": days_limit,
       "location_id": loc["id"] if can_confirm else None,
       "location_phrase": loc["phrase"] if loc else None,
   })
   ```
   - Setting `location_id = None` when the place is deleted or is a `person` prevents Track 2's 1-click "Still there" from sending a `POST /api/sightings` that fails with `404` or `422 use_loans`.
3. Filter muted/snoozed items before sorting and counting (pure read — `load_config` never creates `data/config/`):
   ```python
   reminders.sort(key=lambda r: (r["priority"], r["item_name"].lower()))
   hidden_count = 0
   if not include_muted:
       cfg = load_config(self.data_dir)
       muted = set(cfg.get("muted_kinds") or [])
       snoozed = active_snoozes(cfg.get("snoozed"), at=t)
       if muted or snoozed:
           visible: list[dict] = []
           for r in reminders:
               key = f"{r['kind']}:{r['item_id']}"
               if r["kind"] in muted or key in snoozed:
                   hidden_count += 1
               else:
                   visible.append(r)
           reminders = visible
   counts: dict[str, int] = {}
   for r in reminders:
       counts[r["kind"]] = counts.get(r["kind"], 0) + 1
   return {
       "total": len(reminders),
       "hidden_count": hidden_count,
       "counts": counts,
       "items": reminders,
   }
   ```
   - When `include_muted=True`, all reminders are returned and `hidden_count` is `0`.
   - When `include_muted=False` (default), muted/snoozed items are filtered out, `counts` and `total` reflect only visible reminders, and `hidden_count` equals the exact number filtered out (`0` if none).

#### `backend/lastseen/api.py`
1. Update **`ReminderConfigPatch`** (lines 409-413):
   ```python
   class ReminderConfigPatch(BaseModel):
       enabled: StrictBool | None = None
       interval_minutes: StrictInt | None = Field(default=None, ge=5, le=10_080)
       webhook_url: str | None = Field(default=None, max_length=400)
       min_priority: StrictInt | None = Field(default=None, ge=1, le=6)
       muted_kinds: list[str] | None = Field(default=None, max_length=10)
   ```
2. Add **`ReminderSnoozeIn`** right after `ReminderConfigPatch`:
   ```python
   class ReminderSnoozeIn(BaseModel):
       kind: str = Field(min_length=1, max_length=40)
       item_id: str = Field(min_length=1, max_length=120)
       hours: StrictInt = Field(default=168, ge=1, le=2160)
       clear: StrictBool = False
   ```
3. Update **`GET /api/reminders`** (lines 572-574):
   ```python
   @app.get("/api/reminders")
   def reminders(include_hidden: bool = False):
       return world.reminders(include_muted=include_hidden)
   ```
   FastAPI parses `?include_hidden=0`, `1`, `false`, `true` automatically.
4. Add **`POST /api/reminders/snooze`** right after `PATCH /api/reminders/config` (line 582):
   ```python
   @app.post("/api/reminders/snooze")
   def snooze_reminder(body: ReminderSnoozeIn):
       cfg = reminders_module.set_snooze(
           world.data_dir,
           kind=body.kind,
           item_id=body.item_id,
           hours=body.hours,
           clear=body.clear,
       )
       return reminders_module.public_config(cfg)
   ```

---

### 3.3 B-003 — Passphrase-encrypted `.bundle.enc` download endpoint

#### `backend/lastseen/sync.py`
1. Add constants:
   ```python
   MIN_PASSPHRASE_LENGTH = 8
   MAX_PASSPHRASE_LENGTH = 256
   ```
2. Add **`build_encrypted_bundle_bytes(world, passphrase: str) -> bytes`**:
   ```python
   def build_encrypted_bundle_bytes(world, passphrase: str) -> bytes:
       """Bundle `data/world` into a temp dir, encrypt with `encrypt_bytes()`, and return raw bytes.
       Never writes anything into `data_dir` and never logs or stores `passphrase`."""
       if not isinstance(passphrase, str) or len(passphrase) < MIN_PASSPHRASE_LENGTH:
           raise DomainError(
               422, "validation_error",
               f"Passphrase must be at least {MIN_PASSPHRASE_LENGTH} characters.",
           )
       if len(passphrase) > MAX_PASSPHRASE_LENGTH:
           raise DomainError(
               422, "validation_error",
               f"Passphrase must be at most {MAX_PASSPHRASE_LENGTH} characters.",
           )
       with world._lock:
           if not world.repo.head():
               raise DomainError(409, "empty_world", "World repo has no commits to export.")
           with tempfile.TemporaryDirectory(prefix="lastseen-enc-") as tmp:
               raw_bundle = Path(tmp) / "world.bundle"
               world.repo.bundle(raw_bundle)
               return encrypt_bytes(raw_bundle.read_bytes(), passphrase)
   ```
   - Do **not** `.strip()` the passphrase; spaces are valid passphrase characters.
   - Reuses existing `encrypt_bytes()` (`sync.py:161-170`: PBKDF2-SHA256 200k iters + SHA256-CTR + Encrypt-then-MAC `HMAC-SHA256`, `LSE1` magic).
   - Output is directly decryptable by `decrypt_bytes()` / `decrypt_bundle_file()` (`sync.py:173-184, 205-213`).
   - Leaves `export_encrypted_bundle()` (`sync.py:187-202`) unchanged.

#### `backend/lastseen/api.py`
1. Add Pydantic model near `SyncPushIn` (line 405):
   ```python
   class EncryptedBundleIn(BaseModel):
       passphrase: str = Field(min_length=8, max_length=256)
   ```
2. Add endpoint right after `POST /api/storage/sync/push` (line 566):
   ```python
   @app.post("/api/storage/sync/encrypted-bundle")
   def download_encrypted_bundle(body: EncryptedBundleIn):
       blob = sync_module.build_encrypted_bundle_bytes(world, body.passphrase)
       stamp = now().strftime("%Y%m%d")
       return Response(
           blob,
           media_type="application/octet-stream",
           headers={
               "Content-Disposition": f'attachment; filename="lastseen-world-{stamp}.bundle.enc"',
               "Cache-Control": "no-store",
           },
       )
   ```
   - Inherits `LocalOnly` middleware (`X-Lastseen: 1` required on all POSTs; Bearer token required on non-loopback when `LASTSEEN_API_TOKEN` is set).
   - `api.py:493-499`'s `RequestValidationError` handler emits only `loc` and `msg` (never `input`), so even invalid passphrases are never echoed back.

---

### 3.4 B-004 (backend) — Container & inventory metadata in `place_view()`

#### `backend/lastseen/placeview.py`
Inside `PlaceViewMixin.place_view(self, lid: str)` (lines 69-120):
1. Fetch `contents_counts` once before `row(d)` using the existing head-keyed cached `_evidence()`:
   ```python
   contents_counts = self._evidence().get("contents_counts") or {}
   ```
2. Update `row(d)` (lines 80-84):
   ```python
   def row(d: dict) -> dict:
       lk = self.likely(d)
       here = sum(x["p"] for x in lk["likely"] if x["location"] in inside)
       is_c = bool(d.get("is_container"))
       return self._lite(d) | {
           "last_seen": d["last_seen"],
           "p_here": round(here, 3),
           "importance": d.get("importance"),
           "garment": self.is_garment(d["category"]),
           "is_container": is_c,
           "contents_count": int(contents_counts.get(d["id"], 0)) if is_c else 0,
           "container": d.get("container") or None,
           "inventory": d.get("inventory") or None,
       }
   ```
   - Applies to both `children[i]["items"]` and top-level `items` (both call `row(d)`).
   - Matches `PlaceItem` in `web/src/types.ts:742-750` exactly.
   - `contents_counts` is computed in `World._evidence()` (`backend/lastseen/service.py:1481-1486`) over live (non-archived) items only, so archived children are never double-counted.
   - `probably` rows (`placeview.py:101-109`) stay unchanged.

---

## 4. Edge Cases & Error Handling

| Area | Edge Case | Required Behavior |
|---|---|---|
| **B-001** | `via="any"` with no assistant commits | Returns `commits: []`, `next: None`, `counts` still full repo counts. |
| **B-001** | `via="mcp"` when a hypothetical `via="mcp2 ..."` exists | `via = ? OR via LIKE ?` with `("mcp", "mcp %")` excludes `"mcp2 ..."`. |
| **B-001** | `via="robot"` | Raises `422 validation_error` (`field="via"`). |
| **B-001** | `by=""` or `by="   "` | Trims to empty → treated as unfiltered (returns all commits). |
| **B-001** | `by` with newline/control char or > 64 chars | Rejected by `SAFE_BY.fullmatch()` / length check with `422 validation_error` (`field="by"`). |
| **B-001** | `by` combined with `via="any"` / `kind` / `item` / `place` / `q` | All SQL predicates `AND` together cleanly. |
| **B-001** | `World.rebuild()` with `By:` commits | `Store.snapshot()["commits"]` includes `c["by"]`, so `rebuild()` proves `By:` survives intact. |
| **B-002** | `GET /api/reminders` or `GET /api/reminders/config` when `reminders.json` is missing or holds expired snoozes | Pure read: **never** creates `data/config/` or writes `reminders.json` (`SC-035-09`). Expired snoozes are omitted from the response only. |
| **B-002** | Corrupted/non-ISO snooze timestamp in `reminders.json` | `active_snoozes()` skips the malformed entry without crashing `GET`. |
| **B-002** | `PATCH /api/reminders/config` with `muted_kinds: ["unknown"]` or string `"low_stock"` | `422 validation_error`; existing `reminders.json` unchanged. |
| **B-002** | `PATCH /api/reminders/config` omitting `muted_kinds` | Existing `muted_kinds` preserved; expired snoozes pruned on write. |
| **B-002** | `PATCH /api/reminders/config` with `muted_kinds: []` | Clears all muted kinds. |
| **B-002** | `POST /api/reminders/snooze` with `hours: 0`, `2161`, or `true` (`bool`) | `422 validation_error`. |
| **B-002** | `POST /api/reminders/snooze` with `clear: true` on non-existent key | Succeeds idempotently, prunes expired snoozes, returns `public_config(cfg)`. |
| **B-002** | `checkup_due` item whose `last_seen` is deleted or with a `person` | `location_id` is `None`; `location_phrase` still carries the phrase. |
| **B-002** | `build_digest(world, at=future)` after snooze expires | Snooze expired relative to `at`, so reminder reappears in digest. |
| **B-002** | Privacy / Undo | Reminder config lives in `data/config/reminders.json` (never in `data/world`, never in `export_archive`). `public_config()` continues masking `webhook_url` (`SC-040`). |
| **B-003** | Passphrase length < 8 or > 256 | `422 validation_error`; passphrase never echoed in response body or logs. |
| **B-003** | Empty world repo (0 commits, `repo.head() is None`) | `build_encrypted_bundle_bytes()` raises `409 empty_world`. |
| **B-003** | Zero writes into `data/` on export | Temp git bundle is created under `tempfile.TemporaryDirectory(prefix="lastseen-enc-")` and deleted automatically; `data/` directory tree and mtimes stay unchanged (`SC-035-09`). |
| **B-003** | Passphrase privacy | Never written to `sync.json`, never logged, `Cache-Control: no-store` on response. |
| **B-003** | Concurrent write/squash during bundle creation | Guarded by `with world._lock:` and `world.repo.head()` check. |
| **B-003** | Auth/local-only | POST requires `X-Lastseen: 1` (and Bearer token on non-loopback when `api_token` is set). |
| **B-004** | Non-container item holding no children | `is_container: False`, `contents_count: 0`, `container: <id or None>`, `inventory: <dict or None>`. |
| **B-004** | Container holding archived child item | Archived child is excluded from `contents_count` (matches `_evidence()`). |
| **B-004** | Nested item inside a container | `container` holds the parent container's item id; `inventory` carries stock/check-up metadata as-is (or `None`). |

---

## 5. Acceptance Criteria

- [ ] `GET /api/commits?via=any` returns all commits with non-null, non-empty `via` (`journal`, `mcp`, `agent`).
- [ ] `Store.commits()` matches `via` with `via = ? OR via LIKE ?` (`(via, f"{via} %")`) and rejects unknown `via` with `422`.
- [ ] `GET /api/commits?by=<actor>` filters by `by_actor = ?`, validates trimmed string ≤ 64 chars against `SAFE_BY`, returns `422` on invalid input, and treats empty/whitespace as unfiltered.
- [ ] `Store.snapshot()["commits"]` appends `c["by"]`, and `World.rebuild()` reproduces `Store.snapshot()` identically.
- [ ] `REMINDER_KINDS` is defined in `reminders.py` as `("overdue_loan", "low_stock", "checkup_due", "out_of_place", "warranty_expiring")`.
- [ ] `default_config()` includes `muted_kinds: []` and `snoozed: {}`.
- [ ] `public_config()` returns masked `webhook_url`, `webhook_configured`, normalized `muted_kinds`, and only active (unexpired) `snoozed` entries without writing to disk.
- [ ] `PATCH /api/reminders/config` accepts optional `muted_kinds`, validates subset of `REMINDER_KINDS`, preserves omitted fields, and prunes expired snoozes on write.
- [ ] `POST /api/reminders/snooze` validates `kind`, non-empty `item_id`, and `hours` (`1..2160`, default `168`), sets or clears `<kind>:<item_id>`, prunes expired snoozes, and returns `public_config(cfg)`.
- [ ] `world.reminders(at=None, include_muted=False)` includes `location_id` and `location_phrase` on `checkup_due`, filters muted/snoozed items when `include_muted=False`, reports `hidden_count`, and passes all items with `hidden_count=0` when `include_muted=True`.
- [ ] `GET /api/reminders?include_hidden=0` (default) filters muted/snoozed; `?include_hidden=1` returns all. Neither writes to `data/`.
- [ ] `build_digest()` excludes muted/snoozed reminders relative to `at`.
- [ ] `build_encrypted_bundle_bytes(world, passphrase)` enforces 8..256 char passphrase (`422`), checks empty repo (`409 empty_world`), uses `TemporaryDirectory`, encrypts with `encrypt_bytes()`, and performs zero writes inside `data/`.
- [ ] `POST /api/storage/sync/encrypted-bundle` returns `application/octet-stream` with `Content-Disposition: attachment; filename="lastseen-world-YYYYMMDD.bundle.enc"` and `Cache-Control: no-store`, never echoing/storing/logging the passphrase.
- [ ] `PlaceViewMixin.place_view()` `row(d)` adds `is_container: bool`, `contents_count: int`, `container: str | None`, and `inventory: dict | None`.
- [ ] `SCHEMA_VERSION` remains `"11"`; `locator.py`, `worldrepo.py`, `bulk.py`, and `web/` remain untouched.

---

## 6. Verification Test Plan

Create `backend/tests/test_backlog_backend.py` using real git repos and SQLite in `tmp_path` (no mocks of `WorldRepo`):

1. **B-001 tests:**
   - `test_commits_via_any_exact_and_prefix`: creates commits with `via=journal <hash>`, `via=mcp ...`, `via=agent ...`, plus an unattributed commit and an exact bare-prefix commit inserted into SQLite (or verifying `via="mcp"` does not match `"mcp2 foo"`). Asserts `via=any` returns all 3, each specific `via` matches only its own, `via=robot` returns `422`.
   - `test_commits_by_filter_and_validation`: writes via `X-Lastseen-Actor: Priya` and `Tailscale-User-Name: John`. Asserts `GET /api/commits?by=Priya` returns only Priya's commits, `?by=` returns all, `?by=bad\nheader` and `?by=` (65 chars) return `422`, and combining `?via=any&by=Priya` intersects both filters.
   - `test_snapshot_includes_by_and_survives_rebuild`: asserts `len(world.store.snapshot()["commits"][0]) == 15` and the last element matches `c["by"]`, then calls `world.rebuild()` and asserts `world.store.snapshot() == before`.

2. **B-002 tests:**
   - `test_reminders_muted_kinds_and_snooze_api`: creates items triggering `low_stock`, `checkup_due`, `out_of_place`, and `warranty_expiring`.
     - Verifies `checkup_due` includes `location_id` and `location_phrase`.
     - Verifies `checkup_due` for an item with a `person` location sets `location_id=None`.
     - `PATCH /api/reminders/config` with `muted_kinds=["out_of_place"]` hides `out_of_place`, sets `hidden_count == 1`, and preserves `muted_kinds` on unrelated `PATCH {"min_priority": 2}`.
     - Rejects invalid `muted_kinds=["nope"]` and `"low_stock"` with `422`.
     - `POST /api/reminders/snooze` snoozes `low_stock:<id>` for 24h; verifies it disappears from `GET /api/reminders` (`hidden_count` increments) and `build_digest()`, reappears on `GET /api/reminders?include_hidden=1` (`hidden_count == 0`), and reappears in `build_digest(at=now() + timedelta(hours=25))`.
     - `POST /api/reminders/snooze` with `clear=True` clears snooze; invalid `kind`/`item_id`/`hours` (`0`, `2161`, `True`) return `422`.
     - `GET /api/reminders` and `GET /api/reminders/config` never create `data/config/reminders.json` when missing and never rewrite it when containing expired snoozes (assert file absence / unchanged mtime+bytes).

3. **B-003 tests:**
   - `test_encrypted_bundle_download_roundtrip_and_zero_data_writes`: snapshots all `(rel_path, bytes)` under `data_dir` before calling `POST /api/storage/sync/encrypted-bundle` with `{"passphrase": "correct horse battery"}`. Asserts `200`, `Content-Type: application/octet-stream`, `Content-Disposition` matches `attachment; filename="lastseen-world-YYYYMMDD.bundle.enc"`, `Cache-Control: no-store`, bytes decrypt via `sync.decrypt_bytes()` to a valid `# v2 git bundle`, and `data_dir` file set + contents are identical before and after.
   - `test_encrypted_bundle_validation_and_empty_world`: asserts passphrase `< 8` chars and `> 256` chars return `422` without echoing the passphrase text; asserts `build_encrypted_bundle_bytes()` on a repo with no commits raises `DomainError(409, "empty_world", ...)`.

4. **B-004 (backend) tests:**
   - `test_place_view_exposes_container_and_inventory_metadata`: creates a room/desk, a container with 1 live child and 1 archived child, and a plain item with `inventory={"quantity": 2, "min_quantity": 4, "unit": "pcs", "check_every_days": 30, "condition": "fair"}`. Asserts `place_view(desk)` rows contain:
     - container: `is_container=True`, `contents_count=1`, `container=None`, `inventory=None`
     - live child: `is_container=False`, `contents_count=0`, `container=<box_id>`, `inventory=None`
     - consumable: `is_container=False`, `contents_count=0`, `container=None`, `inventory={"quantity": 2, "min_quantity": 4, "unit": "pcs", "check_every_days": 30, "condition": "fair"}`

### Commands to Run
```powershell
cd backend
uv run pytest tests/test_backlog_backend.py tests/test_commit_history.py tests/test_git_history.py tests/test_agent_mcp.py tests/test_place_view.py tests/test_inventory_features.py tests/test_todo_improvements.py tests/test_storage_arch_fixes.py -q
uv run pytest -q
```
