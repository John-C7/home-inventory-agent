"""The domain service: every read and write of the world goes through here.

Write path (spec 003): validate → write files + commit in one git transaction → update the SQLite
projection. If git fails, the projection is never touched.
"""
from __future__ import annotations

import json
import logging
import shutil
import threading
from datetime import datetime, timedelta
from pathlib import Path

import yaml
from rapidfuzz import fuzz, process

from . import locator, search, taxonomy
from .belongings import BelongingsMixin, check_person_name
from .bulk import BulkMixin
from .cache import WorldCache
from .closet import garment_tag
from .context import ContextMixin
from .digitise import DigitiseMixin
from .errors import DomainError
from .events import EventsMixin
from .history import HistoryMixin
from .inventory import InventoryMixin, validate_inventory
from .lists import ListsMixin
from .lostmode import LostModeMixin, check_session
from .photos import blob_files, photo_exists
from .placeview import PlaceViewMixin
from .plan import PlanMixin, carry_box
from .quick import QuickMixin
from .report import ReportMixin
from .store import SCHEMA_VERSION, Store
from .undo import UndoMixin, last_seen_block
from .usage import UsageMixin
from .util import ago_words, human_time, iso, new_id, now, parse_dt, parse_when, slugify
from .wardrobe import WardrobeMixin
from .worldrepo import LOG_DIRS, SAFE_REV, WorldRepo, WorldWriteError

PARENT_KIND = {"room": "home", "zone": "room", "spot": "zone", "virtual": "home", "person": "home"}
SOURCES = {"manual", "placed", "photo", "detector"}
IMPORTANCE = {"normal", "critical"}
DEFAULT_SEARCH_COST = 20
MAX_SEARCH_COST = 3600            # seconds: an hour to search one place is already "somewhere else"
MAX_STICKINESS_HOURS = 8760       # a year
STALE_DAYS = 14
MAX_BULK = 200                 # things moved in one go (SC-040-20)
MAX_SETUP_PLACES = 300         # places made in one Get started commit (spec 047)
UNUSED_DAYS = 60
PROTECTED_LOCATIONS = {"home", locator.ELSEWHERE}
BEHAVIOUR_KEYS = ("stickiness_hours", "search_recall", "slot", "wash_after_wears")
ITEM_KEYS = ["id", "name", "brand", "model", "category", "category_source", "home", "owner", "tags", "aliases",
             "color", "importance", "pinned", "notes", "purchase", "wardrobe",
             "is_container", "container", "inventory", "photo", "created_at", "archived", "last_seen"]
# Left out of the YAML file while empty, so files written before the key existed don't change. `pinned`
# (spec 030) is `true` or left out; in the projection it's `true` or `null`. `home` (a place id) and `owner` (a
# person's id; none means it's yours) are spec 034's. `is_container`, `container`, `inventory` are spec 051's.
OPTIONAL_ITEM_KEYS = {"purchase", "wardrobe", "pinned", "home", "owner", "is_container", "container", "inventory"}
RECENT_ITEMS = 8
# A bare place name ("bag") keeps only things it names itself, not things that are there (the place card
# lists those) or whose category merely lists the word as a keyword (Sports: "bag") (spec 030).
OWN_WORDS = {"name", "brand", "aliases", "model", "tags", "category", "color"}
SEASONS = ("spring", "summer", "autumn", "winter")
log = logging.getLogger("lastseen")

WORLD_README = """# lastseen world repo

This private repository is lastseen's source of truth. Every change is one commit:

- `categories.yaml`, `locations.yaml`: the taxonomy and the place hierarchy
- `items/<id>.yaml`: one file per item, including its `last_seen` block
- `sightings/YYYY/MM/DD.jsonl`, `checks/YYYY/MM/DD.jsonl`: append-only logs
- `uses/YYYY/MM/DD.jsonl`, `laundry/YYYY/MM/DD.jsonl`: what you used or wore, and what you washed
- `outfits.yaml`, `lists.yaml`, `routines.yaml`: saved outfits, packing lists and routines
- `events/YYYY/MM/DD.jsonl`: events ("Office by car"): each is one commit that moves many things
- `searches/YYYY/MM/DD.jsonl`: finished lost-mode searches: where you looked, in order, and where you found it
- `loans/YYYY/MM/DD.jsonl`: what you lent and borrowed, to and from whom, and when it came back. People are places
  of kind `person` in `locations.yaml`, by the name you gave them (no contact details)

Try `git log -p items/<id>.yaml` to see where an item has been, `git log --format='%h %(trailers:key=Kind,valueonly) %s'`
for the kind of every change, and `git show <commit>` on an event to see everything it moved.
Don't push this repo anywhere public: it describes your home.
"""


def _norm_list(values) -> list[str]:
    out: list[str] = []
    for v in values or []:
        v = " ".join(str(v).lower().split())
        if v and v not in out:
            out.append(v)
    return out


def _clean(text) -> str:
    return " ".join(str(text or "").split())


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def item_doc(d: dict) -> dict:
    """The canonical projection shape of an item: every key, in ITEM_KEYS order."""
    return {k: d.get(k) for k in ITEM_KEYS}


def item_yaml(d: dict) -> dict:
    return {k: d.get(k) for k in ITEM_KEYS if not (k in OPTIONAL_ITEM_KEYS and d.get(k) in (None, False))}


def _purchase(value) -> dict | None:
    if not value:
        return None
    try:
        price = round(float(value.get("price")), 2) if value.get("price") not in (None, "") else None
    except (TypeError, ValueError):
        raise DomainError(422, "validation_error", "purchase.price must be a number.") from None
    if price is not None and not 0 <= price <= 1_000_000:
        raise DomainError(422, "validation_error", "purchase.price must be between 0 and 1,000,000.")
    currency = _clean(value.get("currency")).upper() or "EUR"
    if not (len(currency) == 3 and currency.isalpha()):
        raise DomainError(422, "validation_error", "purchase.currency is a 3-letter code like EUR or INR.")
    date = _clean(value.get("date")) or None
    if date:
        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            raise DomainError(422, "validation_error", "purchase.date is YYYY-MM-DD.") from None
    serial = _clean(value.get("serial"))[:100] or None
    retailer = _clean(value.get("retailer"))[:80] or None
    warranty_until = _clean(value.get("warranty_until")) or None
    if warranty_until:
        try:
            datetime.strptime(warranty_until, "%Y-%m-%d")
        except ValueError:
            raise DomainError(422, "validation_error", "purchase.warranty_until is YYYY-MM-DD.") from None
    receipt = _clean(value.get("receipt_ref")) or None          # a photo's sha (spec 039); the caller checks it exists
    if price is None and not date and not serial and not retailer and not warranty_until and not receipt:
        return None
    out: dict = {}
    if price is not None or date is not None:
        out = {"price": price, "currency": currency, "date": date}
    if serial:
        out["serial"] = serial
    if warranty_until:
        out["warranty_until"] = warranty_until
    if retailer:
        out["retailer"] = retailer
    if receipt:
        out["receipt_ref"] = receipt
    return out


def _wardrobe(value) -> dict | None:
    if not value:
        return None
    seasons = _norm_list(value.get("seasons"))
    bad = [x for x in seasons if x not in SEASONS]
    if bad:
        raise DomainError(422, "validation_error", f"Seasons are {', '.join(SEASONS)} (got {bad[0]}).")
    out = {"size": _clean(value.get("size"))[:20], "material": _clean(value.get("material"))[:40],
           "seasons": [x for x in SEASONS if x in seasons],
           "occasions": _norm_list(value.get("occasions"))[:6]}
    picture = _clean(value.get("picture"))                      # a cut-out's sha (spec 053); the caller checks it exists
    if picture:
        out["picture"] = picture
    return out if any(out.values()) else None


class World(PlanMixin, UsageMixin, WardrobeMixin, ListsMixin, QuickMixin, HistoryMixin, EventsMixin,
            PlaceViewMixin, UndoMixin, LostModeMixin, BelongingsMixin, BulkMixin, ContextMixin, InventoryMixin, ReportMixin,
            DigitiseMixin):
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.blobs = self.data_dir / "blobs"
        self.repo = WorldRepo(self.data_dir / "world")
        self.store = Store(self.data_dir / "lastseen.db")
        self._lock = threading.RLock()
        self.cache = WorldCache()
        self._search_index: list[search.Entry] | None = None
        self._loaded_head: str | None = None
        self.categories: dict[str, dict] = {}
        self.locations: dict[str, dict] = {}
        self.repo.init()
        self.repo.on_commit = self._index_commit
        if self.repo.head() is None:
            self._bootstrap()
        self._recover_dirty_tree()
        if self.store.get_meta("head") != self.repo.head() or self.store.get_meta("schema") != SCHEMA_VERSION:
            self.rebuild()
        self._reload()
        if self.cache.load_from_file(self.cache_stats_path):
            self.warm_cache()

    # ══ bootstrap / rebuild ═════════════════════════════════════════════════
    def _bootstrap(self) -> None:
        locations = [
            {"id": "home", "name": "Home", "kind": "home", "parent": None, "phrase": None,
             "search_cost_s": DEFAULT_SEARCH_COST, "notes": ""},
            {"id": locator.ELSEWHERE, "name": "Elsewhere", "kind": "virtual", "parent": "home",
             "phrase": "Somewhere else", "search_cost_s": 600, "notes": "Anywhere lastseen doesn't track"},
        ]
        with self.repo.transaction("world: init") as tx:
            tx.write_text("README.md", WORLD_README)
            tx.write_yaml("categories.yaml", taxonomy.default_categories())
            tx.write_yaml("locations.yaml", locations)

    # ══ the sample home (spec 047) ═══════════════════════════════════════
    @property
    def sample_marker(self) -> Path:
        """Written by `seed()` when it loads the sample home, outside the world repo (it describes this folder)."""
        return self.data_dir / "config" / "sample.json"

    def is_sample(self) -> bool:
        return self.sample_marker.exists()

    def leave_sample(self) -> dict:
        """Start your own home after exploring the sample (spec 047): the sample's world repo is set aside, never
        deleted, to data/set-aside/sample-<time>/, and an empty world starts in its place. Refused unless this folder
        holds the sample home, so your own history can never be set aside this way."""
        with self._lock:
            if not self.is_sample():
                raise DomainError(409, "not_sample", "This isn't the sample home, so nothing was set aside. lastseen "
                                                     "never removes your own history.")
            dest = self.data_dir / "set-aside" / f"sample-{now():%Y%m%dT%H%M%S}"
            dest.mkdir(parents=True, exist_ok=False)
            shutil.move(str(self.repo.root), str(dest / "world"))
            self.sample_marker.unlink()
            self.repo = WorldRepo(self.data_dir / "world")
            self.repo.init()
            self.repo.on_commit = self._index_commit
            self._bootstrap()
            self.rebuild()
            return {"set_aside": str(dest), "head": self.repo.head()}

    def _recover_dirty_tree(self) -> None:
        """A crash between writing files and committing leaves them in the working tree, and the next
        commit of the same file would quietly take them along (B-06). Copy them out of the world repo
        to data/recovered/<time>/ and reset the tree to HEAD (SC-040-09)."""
        dest = self.data_dir / "recovered" / now().strftime("%Y%m%dT%H%M%S")
        saved = self.repo.recover_dirty(dest)
        if saved:
            log.warning("lastseen: %d uncommitted file(s) in the world repo were moved to %s and the "
                        "tree was reset to its last commit", len(saved), dest)

    def rebuild(self) -> dict:
        """Recreate the whole projection from the world repo (SC-003-05)."""
        with self._lock:
            head = self.repo.head()
            cats = self.repo.read_yaml("categories.yaml", []) or []
            locs = self.repo.read_yaml("locations.yaml", []) or []
            docs = [item_doc(yaml.safe_load(p.read_text(encoding="utf-8")))
                    for p in self.repo.item_files()]
            latest = self.repo.latest_commit_per_file("items")
            specs = [f"{latest.get(f'items/{d['id']}.yaml', 'HEAD')}:items/{d['id']}.yaml" for d in docs]
            blobs = self.repo.rev_parse_many(specs)
            items = [(d, latest.get(f"items/{d['id']}.yaml"), b) for d, b in zip(docs, blobs)]
            commits = self.repo.record_commits(*LOG_DIRS)
            logs = {d: [(r, commits.get(r["id"])) for r in self.repo.read_jsonl_dir(d)] for d in LOG_DIRS}
            lists = {"categories": cats, "locations": locs,
                     "outfits": self.repo.read_yaml("outfits.yaml", []) or [],
                     "lists": self.repo.read_yaml("lists.yaml", []) or [],
                     "routines": self.repo.read_yaml("routines.yaml", []) or []}
            # `scans/` (the retired photo map, spec 048) stays in older repos' history, but nothing reads it.
            self.store.replace_all(lists, items, logs, head, self.repo.describe())
            self._reload()
            return {"items": len(items), **{k: len(v) for k, v in logs.items()}, "head": head}

    def _sync_incremental(self, store_head: str, repo_head: str) -> bool:
        """Incrementally index commits in `store_head..repo_head`. Returns False if a full rebuild is safer."""
        if not (SAFE_REV.fullmatch(store_head) and self.repo.is_ancestor(store_head, repo_head)):
            return False
        diff_status = self.repo.git(
            "diff-tree", "--no-commit-id", "-r", "--no-renames", "--name-status", store_head, repo_head,
            check=False,
        )
        for line in diff_status.splitlines():
            status, _, path = line.partition("\t")
            if status.startswith("D") and (path.startswith("items/") or path.endswith(".yaml")
                                           or path.split("/", 1)[0] in LOG_DIRS):
                return False
        new_shas = [s.strip() for s in self.repo.git(
            "rev-list", "--reverse", f"{store_head}..{repo_head}", check=False
        ).splitlines() if s.strip()]
        if not new_shas:
            return False
        list_files = {
            "categories.yaml": "categories",
            "locations.yaml": "locations",
            "outfits.yaml": "outfits",
            "lists.yaml": "lists",
            "routines.yaml": "routines",
        }
        touched_lists: set[str] = set()
        item_latest: dict[str, str] = {}
        logs: list[tuple[str, dict, str]] = []
        retractions: list[tuple[str, dict, str]] = []
        commit_rows: list[dict] = []
        for sha in new_shas:
            rows = self.repo.describe(sha)
            if not rows:
                return False
            row = rows[0]
            commit_rows.append(row)
            for rel in row["files"]:
                if rel in list_files:
                    touched_lists.add(list_files[rel])
                elif rel.startswith("items/") and rel.endswith(".yaml"):
                    item_latest[rel] = sha
            patch = self.repo.git(
                "show", "-p", "--unified=0", "--no-color", "--no-renames", "--format=", sha, "--", *LOG_DIRS,
                check=False,
            )
            current = ""
            for line in patch.splitlines():
                if line.startswith("diff --git a/"):
                    current = line.split(" b/", 1)[1]
                elif line.startswith("-{") and current.endswith(".jsonl"):
                    return False
                elif line.startswith("+{") and current.endswith(".jsonl"):
                    log_name = current.split("/", 1)[0]
                    if log_name not in LOG_DIRS:
                        continue
                    try:
                        rec = json.loads(line[1:])
                    except ValueError:
                        return False
                    if "retracts" in rec:
                        retractions.append((log_name, rec, sha))
                    else:
                        logs.append((log_name, rec, sha))
        lists_data: dict[str, list[dict]] = {}
        if touched_lists:
            ordered_tables = sorted(touched_lists)
            specs = [f"{repo_head}:{t}.yaml" for t in ordered_tables]
            for table, (_, content) in zip(ordered_tables, self.repo.cat_many(specs)):
                lists_data[table] = (yaml.safe_load(content) if content else []) or []
        items_data: list[tuple[dict, str | None, str | None]] = []
        if item_latest:
            ordered_items = sorted(item_latest.items())
            specs = [f"{sha}:{rel}" for rel, sha in ordered_items]
            for (rel, sha), (blob, content) in zip(ordered_items, self.repo.cat_many(specs)):
                if content is None:
                    return False
                parsed = yaml.safe_load(content)
                if not isinstance(parsed, dict) or "id" not in parsed:
                    return False
                items_data.append((item_doc(parsed), sha, blob))
        self.store.apply_incremental(
            lists=lists_data,
            items=items_data,
            logs=logs,
            retractions=retractions,
            commits=commit_rows,
            head=repo_head,
        )
        self._reload()
        return True

    def sync_if_stale(self) -> bool:
        """Detect external git commits (or another process updating SQLite) and refresh projection/memory.

        Fast path is read-only (no lock, no write, no git subprocess) when repo HEAD, SQLite projection
        head, and in-memory `_loaded_head` all match.
        """
        repo_head = self.repo.fast_head()
        store_head = self.store.head()
        if repo_head is None:
            return False
        if repo_head == store_head == self._loaded_head:
            return False
        with self._lock:
            repo_head = self.repo.fast_head()
            store_head = self.store.head()
            if repo_head is None:
                return False
            if repo_head == store_head:
                if store_head == self._loaded_head:
                    return False
                self._reload()
                return True
            with self.repo.file_lock():
                repo_head = self.repo.fast_head()
                store_head = self.store.head()
                if repo_head is None:
                    return False
                if repo_head == store_head:
                    if store_head == self._loaded_head:
                        return False
                    self._reload()
                    return True
                try:
                    synced = bool(store_head) and self._sync_incremental(store_head, repo_head)
                except Exception:  # noqa: BLE001
                    synced = False
                if not synced:
                    self.rebuild()
                return True

    def _index_commit(self, sha: str) -> None:
        """Add a new commit to the commit index (spec 020). Never fails a write: the index is a
        projection, and `rebuild()` recreates it from git. Does not advance cache head before SQLite commits."""
        try:
            for row in self.repo.describe(sha):
                self.store.add_commit(row)
        except Exception:  # noqa: BLE001
            pass

    def _reload(self) -> None:
        self.categories = {c["id"]: c for c in self.store.get_list("categories")}
        self.locations = {l["id"]: l for l in self.store.get_list("locations")}
        self.outfits = {o["id"]: o for o in self.store.get_list("outfits")}
        self.lists = {x["id"]: x for x in self.store.get_list("lists")}
        self.routines = {x["id"]: x for x in self.store.get_list("routines")}
        self._search_index = None
        self._loaded_head = self.store.head()
        self.cache.invalidate(self._loaded_head)

    # ══ categories (spec 001) ═══════════════════════════════════════════════
    def category_path(self, cid: str) -> list[str]:
        names, seen = [], set()
        while cid and cid in self.categories and cid not in seen:
            seen.add(cid)
            names.append(self.categories[cid]["name"])
            cid = self.categories[cid].get("parent")
        return list(reversed(names))

    def category_ancestors(self, cid: str) -> list[str]:
        out = []
        while cid and cid in self.categories and cid not in out:
            out.append(cid)
            cid = self.categories[cid].get("parent")
        return out

    def effective(self, cid: str) -> dict:
        """Behaviour inherited down the tree: the nearest ancestor that sets a value wins."""
        found: dict = {}
        for c in self.category_ancestors(cid):
            for key in ("stickiness_hours", "search_recall", "slot", "wash_after_wears"):
                if key not in found and self.categories[c].get(key) is not None:
                    found[key] = self.categories[c][key]
        return {"stickiness_hours": float(found.get("stickiness_hours") or taxonomy.ROOT_STICKINESS_HOURS),
                "search_recall": float(found.get("search_recall", taxonomy.ROOT_SEARCH_RECALL)),
                "slot": found.get("slot"), "wash_after_wears": found.get("wash_after_wears")}

    def is_garment(self, cid: str) -> bool:
        return "clothing" in self.category_ancestors(cid)

    def category_tree(self) -> list[dict]:
        self.sync_if_stale()
        def load():
            direct: dict[str, int] = {}
            for item in self.store.items():
                direct[item["category"]] = direct.get(item["category"], 0) + 1

            def build(parent):
                nodes = []
                for c in self.categories.values():
                    if c.get("parent") != parent:
                        continue
                    children = build(c["id"])
                    nodes.append({**c, "path": self.category_path(c["id"]),
                                  "effective": self.effective(c["id"]),
                                  "item_count": direct.get(c["id"], 0) + sum(ch["item_count"] for ch in children),
                                  "children": children})
                return nodes
            return build(None)

        return self.cache.get_state(self.store.head(), "category_tree", load)

    def suggest_category(self, name: str, brand: str = "", tags=None, prepared=None) -> list[dict]:
        """`prepared`: `self._prepared_categories()`, when suggesting for many items at once (B-14)."""
        return taxonomy.suggest(list(self.categories.values()), name, brand, tags,
                                prepared=prepared or self._prepared_categories())

    def _prepared_categories(self) -> list:
        paths = {cid: self.category_path(cid) for cid in self.categories}
        return taxonomy.prepare(list(self.categories.values()), paths)

    def _depth(self, cid: str | None) -> int:
        return len(self.category_ancestors(cid)) if cid else 0

    def create_category(self, data: dict, when: datetime | None = None) -> dict:
        name = _clean(data.get("name"))
        if not 1 <= len(name) <= 60:
            raise DomainError(422, "validation_error", "Category names are 1–60 characters.")
        parent = data.get("parent") or None
        behaviour = {k: self._category_behaviour(k, data.get(k)) for k in BEHAVIOUR_KEYS}

        def change(cats):
            if parent and parent not in self.categories:
                raise DomainError(422, "invalid_parent", f"No category called '{parent}'.")
            if self._depth(parent) >= 3:
                raise DomainError(422, "too_deep", "Categories can be at most three levels deep.")
            cid = self._unique(slugify(name, "cat"), {c["id"] for c in cats})
            cat = {"id": cid, "name": name, "parent": parent, "icon": data.get("icon") or None,
                   "keywords": _norm_list(data.get("keywords")),
                   "stickiness_hours": behaviour["stickiness_hours"], "search_recall": behaviour["search_recall"]}
            for key in ("slot", "wash_after_wears"):
                if behaviour[key] is not None:
                    cat[key] = behaviour[key]
            return cats + [cat], cat

        commit, cat = self._mutate_list("categories", change, f"category: add {name}", when)
        return {**cat, "commit": commit}

    def update_category(self, cid: str, patch: dict) -> dict:
        behaviour = {k: self._category_behaviour(k, patch[k]) for k in BEHAVIOUR_KEYS if k in patch}

        def change(cats):
            updated = dict(self._category(cid))
            if "name" in patch:
                updated["name"] = _clean(patch["name"])
            if "icon" in patch:
                updated["icon"] = patch["icon"] or None
            updated.update(behaviour)
            if "keywords" in patch:
                updated["keywords"] = _norm_list(patch["keywords"])
            if "parent" in patch:
                parent = patch["parent"] or None
                if parent and parent not in self.categories:
                    raise DomainError(422, "invalid_parent", f"No category called '{parent}'.")
                probe = parent
                while probe:
                    if probe == cid:
                        raise DomainError(422, "cycle", "A category can't be inside itself.")
                    probe = self.categories[probe].get("parent")
                if self._depth(parent) >= 3:
                    raise DomainError(422, "too_deep", "Categories can be at most three levels deep.")
                updated["parent"] = parent
            if not 1 <= len(updated["name"]) <= 60:
                raise DomainError(422, "validation_error", "Category names are 1–60 characters.")
            return [updated if c["id"] == cid else c for c in cats], updated

        commit, updated = self._mutate_list("categories", change, lambda u: f"category: edit {u['name']}")
        return {**updated, "commit": commit}

    def delete_category(self, cid: str) -> None:
        def change(cats):
            cat = self._category(cid)
            if cid == "other":
                raise DomainError(409, "protected", "'Other' is the fallback category and can't be deleted.")
            items = sum(1 for i in self.store.items(include_archived=True) if i["category"] == cid)
            children = sum(1 for c in cats if c.get("parent") == cid)
            if items or children:
                what = " and ".join(w for w in (_count(items, "thing", "things") if items else "",
                                                 _count(children, "subcategory", "subcategories") if children else "") if w)
                raise DomainError(409, "category_not_empty", f"{cat['name']} isn't empty: move its {what} first.",
                                  items=items, children=children)
            return [c for c in cats if c["id"] != cid], cat

        self._mutate_list("categories", change, lambda c: f"category: delete {c['name']}")

    @staticmethod
    def _category_behaviour(key: str, value):
        """Checks every behaviour value, for the API and the CLI alike (SC-040-04). `None` or "" means
        "inherit from the parent"."""
        if value is None or value == "":
            return None
        if key == "slot":
            if value not in ("top", "bottom", "outer", "shoes", "extra"):
                raise DomainError(422, "validation_error", "slot is top, bottom, outer, shoes or extra.")
            return value
        if key == "wash_after_wears":
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
                raise DomainError(422, "validation_error", "wash_after_wears is a whole number from 0 to 100.")
            return value
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
            raise DomainError(422, "validation_error", f"{key} must be a number.", field=key)
        if key == "stickiness_hours":
            if not 0 < value <= MAX_STICKINESS_HOURS:
                raise DomainError(422, "validation_error",
                                  f"stickiness_hours is more than 0 and at most {MAX_STICKINESS_HOURS:,} (a year).",
                                  field=key)
            return value
        if not 0 <= value <= 1:
            raise DomainError(422, "validation_error", "search_recall is between 0 and 1 (0% to 100%).", field=key)
        return value

    def _mutate_list(self, table: str, fn, message, when=None):
        """Read-modify-write of a whole-list file (`categories.yaml`, `locations.yaml`, …) under the
        world lock, so two creates at the same moment both land (B-02, SC-040-03). `fn(docs)` gets the
        current docs and returns `(new_docs, result)`; it runs under the lock, so ids chosen and checks
        made inside it see the latest state. `message` is a string or `message(result)`. Returns
        `(commit, result)`."""
        with self._lock:
            self.sync_if_stale()
            docs = [dict(d) for d in self.store.get_list(table)]
            new_docs, result = fn(docs)
            text = message(result) if callable(message) else message
            with self.repo.transaction(text, when) as tx:
                tx.write_yaml(f"{table}.yaml", new_docs)
            self.store.put_list(table, new_docs, tx.sha)
            self._reload()
        return tx.sha, result

    def _write_categories(self, cats: list[dict], message: str, when=None) -> str | None:
        with self._lock:
            with self.repo.transaction(message, when) as tx:
                tx.write_yaml("categories.yaml", cats)
            self.store.put_list("categories", cats, tx.sha)
            self._reload()
            return tx.sha

    def _category(self, cid: str) -> dict:
        if cid not in self.categories:
            raise DomainError(404, "not_found", f"No category called '{cid}'.")
        return self.categories[cid]

    # ══ locations (spec 002) ════════════════════════════════════════════════
    def ancestors(self, lid: str) -> list[str]:
        out = []
        while lid and lid in self.locations and lid not in out:
            out.append(lid)
            lid = self.locations[lid].get("parent")
        return out

    def location_path(self, lid: str) -> list[str]:
        return [self.locations[l]["name"] for l in reversed(self.ancestors(lid))]

    def phrase(self, lid: str) -> str:
        loc = self.locations.get(lid)
        if not loc:
            return "a deleted place" if lid else lid       # data from before B-09 (SC-040-14)
        if loc.get("phrase"):
            return loc["phrase"]
        parent = self.locations.get(loc.get("parent") or "")
        if loc["kind"] == "spot" and parent:
            room = self.locations.get(parent.get("parent") or "")
            zone = parent["name"]
            if not any(ch.isupper() for ch in zone[1:]):
                zone = zone[:1].lower() + zone[1:]
            return f"{loc['name']} of the {zone}" + (f", {room['name']}" if room else "")
        if loc["kind"] == "zone" and parent:
            return f"{loc['name']}, {parent['name']}"
        if loc["kind"] == "virtual":
            return f"{loc['name']} (away)"
        if loc["kind"] == "person":
            return f"With {loc['name']}"
        return loc["name"]

    def short_path(self, lid: str) -> str:
        return " / ".join(self.location_path(lid)[1:]) or self.phrase(lid)

    def search_cost(self, lid: str) -> int:
        for l in self.ancestors(lid):
            if self.locations[l].get("search_cost_s") is not None:
                return int(self.locations[l]["search_cost_s"])
        return DEFAULT_SEARCH_COST

    def location_view(self, lid: str) -> dict:
        if lid not in self.locations:
            return {"id": lid, "phrase": "a deleted place", "path": [], "kind": None, "deleted": True}
        return {"id": lid, "phrase": self.phrase(lid), "path": self.location_path(lid),
                "kind": self.locations[lid]["kind"]}

    def location_tree(self) -> list[dict]:
        self.sync_if_stale()
        def load():
            direct: dict[str, int] = {}
            for item in self.store.items():
                loc = (item.get("last_seen") or {}).get("location")
                if loc:
                    direct[loc] = direct.get(loc, 0) + 1
            # spec 034: how many of your things a person has (`open_loans`), and how many of theirs you have
            lent: dict[tuple[str, str], int] = {}
            for loan in self.store.loans(open_only=True):
                key = (loan["person"], loan["direction"])
                lent[key] = lent.get(key, 0) + 1

            def build(parent):
                nodes = []
                for l in self.locations.values():
                    if l.get("parent") != parent:
                        continue
                    children = build(l["id"])
                    nodes.append({**l, "path": self.location_path(l["id"]), "phrase": self.phrase(l["id"]),
                                  "effective_search_cost_s": self.search_cost(l["id"]),
                                  "item_count": direct.get(l["id"], 0) + sum(c["item_count"] for c in children),
                                  "children": children}
                                 | ({"open_loans": lent.get((l["id"], "out"), 0), "borrowed_from": lent.get((l["id"], "in"), 0)}
                                    if l["kind"] == "person" else {}))
                return nodes
            return build(None)

        return self.cache.get_state(self.store.head(), "location_tree", load)

    def create_location(self, data: dict, when: datetime | None = None) -> dict:
        name = _clean(data.get("name"))
        kind = data.get("kind")
        parent = data.get("parent") or "home"
        if not 1 <= len(name) <= 60:
            raise DomainError(422, "validation_error", "Place names are 1–60 characters.")
        if kind not in PARENT_KIND:
            raise DomainError(422, "validation_error", "kind must be room, zone, spot, virtual or person.")
        cost = self._search_cost_value(data.get("search_cost_s"))
        notes = _clean(data.get("notes"))[:200]
        phrase = _clean(data.get("phrase"))[:80] or None
        if kind == "person":
            check_person_name(name)
            if phrase:
                check_person_name(phrase)

        def change(locs):
            if parent not in self.locations or self.locations[parent]["kind"] != PARENT_KIND[kind]:
                raise DomainError(422, "invalid_parent",
                                  f"A {kind} must be inside a {PARENT_KIND[kind]}.")
            slug = slugify(name, "place")
            base = slug if parent == "home" else f"{parent}-{slug}"
            loc = {"id": self._unique(base, {l["id"] for l in locs}), "name": name, "kind": kind,
                   "parent": parent, "phrase": phrase, "search_cost_s": cost, "notes": notes}
            return locs + [loc], loc

        where = " / ".join(self.location_path(parent)[1:]) if parent in self.locations else ""
        commit, loc = self._mutate_list("locations", change,
                                        f"place: add {name}" + (f" ({where})" if where else ""), when)
        lid = loc["id"]
        return {**loc, "phrase": self.phrase(lid), "path": self.location_path(lid), "commit": commit}

    def _place_rows(self, batch) -> list[dict]:
        """The rows of a batch of places, checked one by one (shared by Get started, 047, and the plan, 041)."""
        if not isinstance(batch, list) or not batch:
            raise DomainError(422, "validation_error", "Send at least one place.")
        if len(batch) > MAX_SETUP_PLACES:
            raise DomainError(422, "validation_error", f"Set up at most {MAX_SETUP_PLACES} places at once.")
        rows = []
        for n, row in enumerate(batch, 1):
            if not isinstance(row, dict):
                raise DomainError(422, "validation_error", f"Row {n} isn't a place.")
            name = _clean(row.get("name"))
            kind = row.get("kind")
            key = row.get("key") if isinstance(row.get("key"), str) and row.get("key") else f"row-{n}"
            if not 1 <= len(name) <= 60:
                raise DomainError(422, "validation_error", f"Row {n}: place names are 1–60 characters.", row=n)
            if kind not in ("room", "zone", "spot", "virtual"):
                raise DomainError(422, "validation_error", f"Row {n}: kind is room, zone, spot or virtual.", row=n)
            parent = row.get("parent") or "home"
            if not isinstance(parent, str):
                raise DomainError(422, "validation_error", f"Row {n}: parent is a place id or a row's key.", row=n)
            phrase = _clean(row.get("phrase"))[:80] or None
            rows.append({"n": n, "key": key, "name": name, "kind": kind, "parent": parent, "phrase": phrase,
                         "cost": self._search_cost_value(row.get("search_cost_s")), "geometry": row.get("geometry")})
        if len({r["key"] for r in rows}) != len(rows):
            raise DomainError(422, "validation_error", "Each row needs its own key.")
        return rows

    def create_places(self, batch: list[dict], when: datetime | None = None) -> dict:
        """Many places in one commit (spec 047, Get started): rooms, furniture in them, spots on the furniture and places
        you go. Each row is {key, name, kind, parent, phrase?}; `parent` is an existing place's id or an earlier row's
        `key`. A row naming a place that already exists under the same parent (any case) reuses it instead, so running
        Get started again never makes a second Kitchen. People aren't made here: lending makes them (spec 034)."""
        rows = self._place_rows(batch)
        out: dict = {"created": [], "existing": [], "ids": {}}

        def change(locs):
            by_id = {l["id"]: l for l in locs}
            ids: dict[str, str] = {}
            new = []
            for r in rows:
                parent = ids.get(r["parent"]) or (r["parent"] if r["parent"] in by_id else None)
                if parent is None:
                    raise DomainError(422, "invalid_parent", f"Row {r['n']}: no place or earlier row called "
                                                             f"“{r['parent']}”.", row=r["n"])
                if by_id[parent]["kind"] != PARENT_KIND[r["kind"]]:
                    raise DomainError(422, "invalid_parent", f"Row {r['n']}: a {r['kind']} goes inside a "
                                                             f"{PARENT_KIND[r['kind']]}, and {by_id[parent]['name']} "
                                                             "isn't one.", row=r["n"])
                same = next((l for l in by_id.values() if l.get("parent") == parent and l["kind"] == r["kind"]
                             and l["name"].lower() == r["name"].lower()), None)
                if same:
                    ids[r["key"]] = same["id"]
                    out["existing"].append({"key": r["key"], "id": same["id"], "name": same["name"]})
                    continue
                base = slugify(r["name"], "place")
                base = base if parent == "home" else f"{parent}-{base}"
                loc = {"id": self._unique(base, set(by_id)), "name": r["name"], "kind": r["kind"], "parent": parent,
                       "phrase": r["phrase"], "search_cost_s": r["cost"], "notes": ""}
                by_id[loc["id"]] = loc
                ids[r["key"]] = loc["id"]
                new.append(loc)
                out["created"].append({"key": r["key"], "id": loc["id"], "name": loc["name"], "kind": loc["kind"]})
            out["ids"] = ids
            if not new:
                return None, None
            return locs + new, len(new)

        with self._lock:
            docs = [dict(d) for d in self.store.get_list("locations")]
            new_docs, count = change(docs)
            commit = None
            if new_docs is not None:
                commit, _ = self._mutate_list("locations", lambda _docs: (new_docs, count),
                                              f"place: set up {count} place{'s' if count != 1 else ''}", when)
        return out | {"commit": commit}

    @staticmethod
    def _search_cost_value(value):
        """Seconds to search a place: a whole number from 1 to an hour, or None to inherit (SC-040-04)."""
        if value is None or value == "":
            return None
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_SEARCH_COST:
            raise DomainError(422, "validation_error",
                              f"search_cost_s is a whole number of seconds from 1 to {MAX_SEARCH_COST}.",
                              field="search_cost_s")
        return value

    def update_location(self, lid: str, patch: dict) -> dict:
        if "search_cost_s" in patch:
            cost = self._search_cost_value(patch["search_cost_s"])
        warnings: list[dict] = []

        def change(locs):
            loc = self._location(lid)
            updated = dict(loc)
            moved_to = None
            if "parent" in patch:
                moved_to = self._check_move(loc, patch["parent"])
                if moved_to:
                    updated["parent"] = moved_to
                    locs = self._carry_geometry(locs, updated, loc.get("parent"), moved_to, warnings)
                    updated = next(l for l in locs if l["id"] == lid)
            if "name" in patch:
                updated["name"] = _clean(patch["name"])
                if not 1 <= len(updated["name"]) <= 60:
                    raise DomainError(422, "validation_error", "Place names are 1–60 characters.")
                if loc["kind"] == "person":          # spec 034: just a name, no contact details
                    check_person_name(updated["name"])
            if "phrase" in patch:
                updated["phrase"] = _clean(patch["phrase"])[:80] or None
                if loc["kind"] == "person" and updated["phrase"]:
                    check_person_name(updated["phrase"])
            if "search_cost_s" in patch:
                updated["search_cost_s"] = cost
            if "notes" in patch:
                updated["notes"] = _clean(patch["notes"])[:200]
            message = (f"place: move {loc['name']} → {self.locations[moved_to]['name']}" if moved_to
                       else f"place: rename {loc['name']} → {updated['name']}"
                       if updated["name"] != loc["name"] else f"place: edit {loc['name']}")
            new_locs = [updated if l["id"] == lid else l for l in locs]
            if moved_to:
                self._validate_plan({l["id"]: l for l in new_locs})
            return new_locs, (updated, message)

        commit, (updated, _) = self._mutate_list("locations", change, lambda r: r[1])
        return {**updated, "phrase": self.phrase(lid), "path": self.location_path(lid), "commit": commit,
                "warnings": warnings}

    def _check_move(self, loc: dict, target) -> str | None:
        """The new parent of `loc`, checked (spec 031), or None when it isn't moving. Only furniture (into
        another room) and spots (onto another piece of furniture) move: rooms and away places live at Home."""
        if loc["id"] in PROTECTED_LOCATIONS:
            raise DomainError(409, "protected", f"'{loc['name']}' is built in and stays where it is.")
        where = {"zone": "in a room", "spot": "on a piece of furniture", "room": "at Home", "virtual": "at Home",
                 "person": "at Home"}
        noun = {"zone": "a piece of furniture", "spot": "a spot", "room": "a room", "virtual": "an away place",
                "person": "a person"}
        if not target or not isinstance(target, str):
            raise DomainError(422, "invalid_parent",
                              f"Say where {loc['name']} goes: {noun[loc['kind']]} goes {where[loc['kind']]}.",
                              field="parent")
        if target == loc.get("parent"):
            return None
        dest = self._location(target)
        if target == loc["id"] or target in self._descendants(loc["id"]):
            raise DomainError(422, "invalid_parent", f"{loc['name']} can't go inside itself.", field="parent")
        if dest["kind"] != PARENT_KIND[loc["kind"]] or loc["kind"] in ("room", "virtual", "person"):
            raise DomainError(422, "invalid_parent",
                              f"{loc['name']} is {noun[loc['kind']]}, so it goes {where[loc['kind']]}, "
                              f"and {dest['name']} isn't one.", field="parent")
        return target

    def _carry_geometry(self, locs: list[dict], moving: dict, old_parent: str | None, new_parent: str,
                        warnings: list[dict]) -> list[dict]:
        """`locs` with `moving` in it and its box (and its spots' boxes) carried into the new parent
        (`plan.carry_box`). When it can't fit, or the new parent isn't drawn, every box inside it is cleared,
        so nothing points into the old room, and `warnings` says so (spec 031)."""
        by_id = {l["id"]: dict(l) for l in locs}
        by_id[moving["id"]] = dict(moving)
        inside = [moving["id"], *self._descendants(moving["id"])]
        box = moving.get("geometry")
        if box:
            old_g = (by_id.get(old_parent or "") or {}).get("geometry")
            new_g = by_id[new_parent].get("geometry")
            moved = carry_box(box, old_g, new_g, vertical=moving["kind"] == "spot")
            if moved:
                dx, dy, dz = moved["x"] - box["x"], moved["y"] - box["y"], moved["z"] - box["z"]
                by_id[moving["id"]]["geometry"] = moved
                for cid in inside[1:]:
                    g = by_id[cid].get("geometry")
                    if g:
                        by_id[cid]["geometry"] = g | {"x": round(g["x"] + dx, 3), "y": round(g["y"] + dy, 3),
                                                      "z": round(g["z"] + dz, 3)}
            else:
                for cid in inside:
                    by_id[cid].pop("geometry", None)
                dest = by_id[new_parent]["name"]
                warnings.append({"place": moving["id"], "reason": "geometry_cleared", "detail": (
                    f"{dest} isn't drawn on the plan yet, so {moving['name']} is off the plan for now. "
                    f"Draw {dest} on the Map, then {moving['name']}." if not new_g else
                    # drawn on a parent that wasn't: there's no offset to keep
                    f"{moving['name']} is off the plan for now. Draw it again on {dest} on the Map." if not old_g else
                    f"{moving['name']} is bigger than {dest}, so it's off the plan for now. "
                    f"Draw it again in {dest} on the Map.")})
        else:
            for cid in inside[1:]:              # spots drawn on furniture that isn't: they'd point at the old room
                by_id[cid].pop("geometry", None)
        return [by_id[l["id"]] for l in locs]

    def location_uses(self, lid: str) -> dict:
        """Everything that still points at a place or anything inside it (B-09)."""
        within = {lid, *self._descendants(lid)}
        children = sum(1 for l in self.locations.values() if l.get("parent") == lid)
        items, archived_ids = 0, []
        for i in self.store.items(include_archived=True):
            if (i.get("last_seen") or {}).get("location") in within:
                if i.get("archived"):
                    archived_ids.append(i["id"])
                else:
                    items += 1
        routines = [r["id"] for r in self.routines.values()
                    if r.get("place") in within or any(x.get("to") in within for x in r.get("items") or [])]
        lists = [x["id"] for x in self.lists.values() if x.get("target") in within]
        # spec 034: things that live here, and what a person has of yours (or you of theirs)
        homes = [i["name"] for i in self.store.items(include_archived=True) if i.get("home") in within]
        open_loans = [l for l in self.store.loans(open_only=True) if l["person"] in within]
        owned = [i["name"] for i in self.store.items(include_archived=True) if i.get("owner") in within]
        return {"items": items, "children": children, "routines": routines,
                "lists": lists, "archived_items": archived_ids, "homes": len(homes), "home_of": homes[:5],
                "loans": len(open_loans), "loans_out": sum(1 for l in open_loans if l["direction"] == "out"),
                "owns": len(owned), "owner_of": owned[:5]}

    def delete_location(self, lid: str) -> None:
        def change(locs):
            loc = self._location(lid)
            if lid in PROTECTED_LOCATIONS:
                raise DomainError(409, "protected", f"'{loc['name']}' is built in and can't be deleted.")
            uses = self.location_uses(lid)
            n_archived = len(uses["archived_items"])
            reasons = []
            if loc["kind"] == "person":
                # spec 034: what they have of yours, what you have of theirs, and what you gave back to them
                out_, in_ = uses["loans_out"], uses["loans"] - uses["loans_out"]
                if out_:
                    reasons.append(f"{loc['name']} has {_count(out_, 'of your things', 'of your things')}")
                if in_:
                    reasons.append(f"you have {_count(in_, 'thing', 'things')} of {loc['name']}'s")
                if uses["owns"] > in_:
                    names = ", ".join(uses["owner_of"]) + (" and more" if uses["owns"] > len(uses["owner_of"]) else "")
                    reasons.append(f"{names} {'is' if uses['owns'] == 1 else 'are'} {loc['name']}'s")
                if uses["items"] > out_:
                    reasons.append(f"{_count(uses['items'] - out_, 'thing is', 'things are')} with them (archive "
                                   f"{'it' if uses['items'] - out_ == 1 else 'them'} or log where now)")
            elif uses["items"]:
                reasons.append(_count(uses["items"], "thing was", "things were") + " last seen here")
            if uses["children"]:
                reasons.append(f"it has {_count(uses['children'], 'place', 'places')} inside")
            if uses["routines"]:
                names = ", ".join(self.routines[r]["name"] for r in uses["routines"])
                reasons.append(f"the {'routine' if len(uses['routines']) == 1 else 'routines'} {names} "
                               f"{'moves' if len(uses['routines']) == 1 else 'move'} things here")
            if uses["lists"]:
                names = ", ".join(self.lists[x]["name"] for x in uses["lists"])
                reasons.append(f"the {'list' if len(uses['lists']) == 1 else 'lists'} {names} "
                               f"{'packs' if len(uses['lists']) == 1 else 'pack'} into it")
            if n_archived:
                reasons.append(f"{_count(n_archived, 'archived thing was', 'archived things were')} last seen here")
            if uses["homes"]:
                names = ", ".join(uses["home_of"]) + (" and more" if uses["homes"] > len(uses["home_of"]) else "")
                reasons.append(f"{names} {'lives' if uses['homes'] == 1 else 'live'} here")
            if reasons:
                raise DomainError(409, "location_in_use",
                                  f"{loc['name']} is still in use: {'; '.join(reasons)}. Move or change those first.",
                                  **uses)
            return [l for l in locs if l["id"] != lid], loc

        self._mutate_list("locations", change, lambda loc: f"place: delete {loc['name']}")

    def _write_locations(self, locs: list[dict], message: str, when=None) -> str | None:
        with self._lock:
            with self.repo.transaction(message, when) as tx:
                tx.write_yaml("locations.yaml", locs)
            self.store.put_list("locations", locs, tx.sha)
            self._reload()
            return tx.sha

    def _write_list(self, table: str, docs: list[dict], message: str, when=None) -> str | None:
        """outfits.yaml, lists.yaml: small lists stored whole, like categories."""
        with self._lock:
            with self.repo.transaction(message, when) as tx:
                tx.write_yaml(f"{table}.yaml", docs)
            self.store.put_list(table, docs, tx.sha)
            self._reload()
            return tx.sha

    def _location(self, lid: str) -> dict:
        if lid not in self.locations:
            raise DomainError(404, "not_found", f"No place called '{lid}'.")
        return self.locations[lid]

    # ══ items (spec 001) ════════════════════════════════════════════════════
    def create_item(self, data: dict, when: datetime | None = None) -> dict:
        name = _clean(data.get("name"))
        if not 1 <= len(name) <= 80:
            raise DomainError(422, "validation_error", "Item names are 1–80 characters.")
        category, source = data.get("category"), "manual"
        if category and category not in self.categories:
            raise DomainError(422, "unknown_category", f"No category called '{category}'.")
        if not category:
            best = self.suggest_category(name, data.get("brand") or "", data.get("tags"))
            category = best[0]["category"] if best and best[0]["score"] >= 0.5 else "other"
            source = "suggested"
        importance = data.get("importance") or "normal"
        if importance not in IMPORTANCE:
            raise DomainError(422, "validation_error", "importance must be normal or critical.")
        home = self._home_value(data.get("home"))          # where it lives (spec 034)
        is_container = True if data.get("is_container") else None
        container_id = self._container_value(data.get("container"))
        inventory_doc = validate_inventory(data.get("inventory"))
        loc_arg = data.get("location")
        if not loc_arg and container_id:
            box_loc = ((self.store.item(container_id) or {}).get("last_seen") or {}).get("location")
            if box_loc and box_loc in self.locations and not self.is_person(box_loc):
                loc_arg = box_loc
        # "Where is it now?" (spec 029): checked like any sighting before anything is written.
        first = (self._sighting_fields({"location": loc_arg, "seen_at": data.get("seen_at")}, when)
                 if loc_arg else None)
        with self._lock:
            iid = self._unique(slugify(name, "item"), self.store.item_ids())
            doc = {
                "id": iid, "name": name, "brand": _clean(data.get("brand")),
                "model": _clean(data.get("model")), "category": category, "category_source": source,
                "home": home, "owner": None, "tags": _norm_list(data.get("tags")), "aliases": _norm_list(data.get("aliases")),
                "color": _clean(data.get("color")), "importance": importance, "pinned": None,
                "notes": _clean(data.get("notes")), "purchase": _purchase(data.get("purchase")),
                "wardrobe": _wardrobe(data.get("wardrobe")), "is_container": is_container,
                "container": container_id, "inventory": inventory_doc,
                "photo": data.get("photo") or None,
                "created_at": iso(when or now()), "archived": False, "last_seen": None,
            }
            self._check_photo(doc["photo"])
            self._check_photo((doc["purchase"] or {}).get("receipt_ref"))
            self._check_photo((doc["wardrobe"] or {}).get("picture"))
            if first:
                # The item and its first sighting are one commit, the ADR-0007 way: the item file is
                # written once, with its last_seen, next to the sightings line.
                rec = {**first, "item": iid}
                commit = self._write_sightings([(rec, doc)], f"item: add {name} @ {self.short_path(rec['location'])}",
                                               when, new_items={iid: doc})
            else:
                commit = self._write_items([doc], f"item: add {name}", when)
            return self.item_detail(iid) | {"commit": commit}

    def update_item(self, iid: str, patch: dict) -> dict:
        """Reads and writes under the world lock, so an edit and a sighting at the same moment can't
        overwrite each other (B-01, SC-040-02)."""
        with self._lock:
            return self._update_item(iid, patch)

    def _update_item(self, iid: str, patch: dict) -> dict:
        doc = self._item(iid, allow_archived=True)
        changed = []
        for key in ("name", "brand", "model", "color", "notes"):
            if key in patch and _clean(patch[key]) != doc.get(key):
                doc[key] = _clean(patch[key])
                changed.append(key)
        for key in ("tags", "aliases"):
            if key in patch and _norm_list(patch[key]) != doc.get(key):
                doc[key] = _norm_list(patch[key])
                changed.append(key)
        if "category" in patch and patch["category"] != doc["category"]:
            if patch["category"] not in self.categories:
                raise DomainError(422, "unknown_category", f"No category called '{patch['category']}'.")
            doc["category"], doc["category_source"] = patch["category"], "manual"
            changed.append("category")
        if "importance" in patch and patch["importance"] != doc["importance"]:
            if patch["importance"] not in IMPORTANCE:
                raise DomainError(422, "validation_error", "importance must be normal or critical.")
            doc["importance"] = patch["importance"]
            changed.append("importance")
        for key, parse in (("purchase", _purchase), ("wardrobe", _wardrobe), ("inventory", validate_inventory)):
            if key in patch and parse(patch[key]) != doc.get(key):
                if key == "purchase":
                    receipt = (parse(patch[key]) or {}).get("receipt_ref")
                    if receipt != (doc.get("purchase") or {}).get("receipt_ref"):
                        self._check_photo(receipt)
                if key == "wardrobe":
                    self._check_photo((parse(patch[key]) or {}).get("picture"))
                doc[key] = parse(patch[key])
                changed.append(key)
        if "is_container" in patch:
            if patch["is_container"] is not None and not isinstance(patch["is_container"], bool):
                raise DomainError(422, "validation_error", "is_container is true or false.", field="is_container")
            val = True if patch["is_container"] else None
            if val != (True if doc.get("is_container") else None):
                if not val:
                    self._ensure_container_empty(iid, "turn off container mode")
                doc["is_container"] = val
                changed.append("is_container")
        container_sync_loc = None
        if "container" in patch:
            cid = self._container_value(patch["container"], iid)
            if cid != doc.get("container"):
                doc["container"] = cid
                changed.append("container")
                if cid:
                    box_loc = ((self.store.item(cid) or {}).get("last_seen") or {}).get("location")
                    if box_loc and box_loc in self.locations and not self.is_person(box_loc):
                        container_sync_loc = box_loc
        if "photo" in patch and patch["photo"] != doc.get("photo"):
            self._check_photo(patch["photo"])
            doc["photo"] = patch["photo"] or None
            changed.append("photo")
        for key, check in (("home", self._home_value), ("owner", self._owner_value)):     # spec 034
            if key in patch:
                value = check(patch[key])
                if value != doc.get(key):
                    doc[key] = value
                    changed.append(key)
        if patch.get("archived") is not None and bool(patch["archived"]) != bool(doc.get("archived")):
            if patch["archived"]:
                self._ensure_container_empty(iid, "archive")
            doc["archived"] = bool(patch["archived"])
            changed.append("archived")
        if "pinned" in patch:
            if patch["pinned"] is not None and not isinstance(patch["pinned"], bool):
                raise DomainError(422, "validation_error", "pinned is true or false.", field="pinned")
            pinned = True if patch["pinned"] else None
            if pinned != (True if doc.get("pinned") else None):
                doc["pinned"] = pinned
                changed.append("pinned")
        if not 1 <= len(doc["name"]) <= 80:
            raise DomainError(422, "validation_error", "Item names are 1–80 characters.")
        commit = None
        if changed == ["pinned"]:
            commit = self._write_items([doc], f"item: {'pin' if doc['pinned'] else 'unpin'} {doc['name']}")
        elif changed == ["home"]:
            commit = self._write_items([doc], f"item: home {doc['name']} → {self.short_path(doc['home'])}"
                                       if doc["home"] else f"item: no home for {doc['name']}")
        elif container_sync_loc and changed == ["container"]:
            box = self.store.item(doc["container"]) or {"name": doc["container"]}
            rec = self._sighting_record({"item": iid, "location": container_sync_loc, "source": "placed",
                                         "note": f"in {box['name']}"}, None)[0]
            commit = self._write_sightings(
                [(rec, doc)], f"packed into: {doc['name']} → {box['name']}",
                patches={iid: {"container": doc["container"]}}, force_body=True,
            )
        elif changed:
            commit = self._write_items([doc], f"item: edit {doc['name']} ({', '.join(changed)})")
        return self.item_detail(iid) | {"commit": commit}

    def archive_item(self, iid: str) -> dict:
        with self._lock:
            doc = self._item(iid)
            self._ensure_container_empty(iid, "archive")
            doc["archived"] = True
            commit = self._write_items([doc], f"item: archive {doc['name']}")
            return self.item_detail(iid) | {"commit": commit}

    def _item(self, iid: str, allow_archived: bool = False) -> dict:
        doc = self.store.item(iid)
        if not doc or (doc.get("archived") and not allow_archived):
            raise DomainError(404, "not_found", f"No item called '{iid}'.")
        doc.pop("_version", None)
        return item_doc(doc)

    def _write_items(self, docs: list[dict], message: str, when=None) -> str | None:
        with self._lock:
            self.sync_if_stale()
            with self.repo.transaction(message, when) as tx:
                for d in docs:
                    tx.write_yaml(f"items/{d['id']}.yaml", item_yaml(d))
            self._project_items(docs, tx.sha)
            return tx.sha

    def _project_items(self, docs: list[dict], sha: str | None) -> list[tuple]:
        if sha:
            blobs = self.repo.rev_parse_many([f"{sha}:items/{d['id']}.yaml" for d in docs])
        else:
            blobs = [None] * len(docs)
        rows = []
        for d, b in zip(docs, blobs):
            prev = self.store.item(d["id"]) or {}
            version = prev.get("_version") or {}
            rows.append((item_doc(d), sha or version.get("commit"), b or version.get("blob")))
        self.store.put_items(rows, sha)
        self._search_index = None
        self._loaded_head = self.store.head()
        self.cache.invalidate(self._loaded_head)
        return rows

    def _check_photo(self, sha: str | None) -> None:
        if sha and not photo_exists(self.blobs, sha):
            raise DomainError(422, "unknown_photo", "Upload the photo first (POST /api/photos).")

    # ══ sightings and checks (spec 003) ═════════════════════════════════════
    def record_sighting(self, data: dict, when: datetime | None = None) -> dict:
        rec, item = self._sighting_record(data, when)
        verb = {"placed": "placed", "photo": "seen (photo)", "detector": "detected"}.get(
            rec["source"], "seen")
        pairs = [(rec, item)]
        children = self._contained_descendants(item["id"]) if item.get("is_container") else []
        for child in children:
            c_rec = self._sighting_record({
                "item": child["id"],
                "location": rec["location"],
                "seen_at": rec["seen_at"],
                "source": rec["source"],
                "note": f"in {item['name']}",
            }, when)[0]
            pairs.append((c_rec, child))
        suffix = f" (+{len(children)} inside)" if children else ""
        message = f"{verb}: {item['name']} @ {self.short_path(rec['location'])}{suffix}"
        blobs: dict[str, str] = {}
        sha = self._write_sightings(pairs, message, when, blobs=blobs, force_body=bool(children))
        # The commit already resolved the rewritten file's blob; an older sighting doesn't rewrite
        # the file, so its blob is the one the projection holds (B-16, SC-040-23).
        blob = blobs.get(item["id"]) or ((self.store.item(item["id"]) or {}).get("_version") or {}).get("blob")
        return {"sighting": rec | {"commit": sha}, "commit": sha, "blob": blob, "moved_contents": len(children)}

    def record_bulk(self, data: dict, when: datetime | None = None) -> dict:
        ids = list(dict.fromkeys(data.get("items") or []))
        if not ids:
            raise DomainError(422, "validation_error", "Choose at least one item.")
        if len(ids) > MAX_BULK:
            raise DomainError(422, "validation_error", f"Move at most {MAX_BULK} things at once.")
        expanded = list(ids)
        seen = set(expanded)
        for iid in ids:
            doc = self._item(iid)
            if doc.get("is_container"):
                for child in self._contained_descendants(iid):
                    if child["id"] not in seen:
                        seen.add(child["id"])
                        expanded.append(child["id"])
        if len(expanded) > MAX_BULK:
            raise DomainError(422, "validation_error", f"Move at most {MAX_BULK} things at once.")
        pairs = [self._sighting_record({**data, "item": iid, "source": data.get("source") or "placed"},
                                       when) for iid in expanded]
        loc = self.locations[pairs[0][0]["location"]]
        noun = "item" if len(pairs) == 1 else "items"
        sha = self._write_sightings(pairs, f"moved {len(pairs)} {noun} → {loc['name']}", when)
        return {"count": len(pairs), "commit": sha}

    def _sighting_record(self, data: dict, when: datetime | None) -> tuple[dict, dict]:
        item = self._item(data.get("item") or "")
        return {**self._sighting_fields(data, when), "item": item["id"]}, item

    def _sighting_fields(self, data: dict, when: datetime | None) -> dict:
        """A sighting record without its item: the place, the source and the times, all checked. Shared by
        a sighting and a new item's first sighting (spec 029), so both refuse the same things."""
        lid = data.get("location") or ""
        self._location(lid)
        if lid == "home":
            raise DomainError(422, "too_vague", "Pick a room or a place inside it, not the whole home.")
        if self.locations[lid]["kind"] == "person":
            # Only a loan puts a thing with someone (spec 034), so lastseen knows when and can remind you.
            raise DomainError(422, "use_loans", f"To say {self.locations[lid]['name']} has it, use Lend… on the thing's "
                              "page, so lastseen can remind you to get it back.", field="location")
        source = data.get("source") or "manual"
        if source not in SOURCES:
            raise DomainError(422, "validation_error", f"source must be one of {sorted(SOURCES)}.")
        confidence = float(data.get("confidence", 1.0 if source != "detector" else 0.5))
        if not 0 <= confidence <= 1:
            raise DomainError(422, "validation_error", "confidence must be between 0 and 1.")
        recorded = when or now()
        seen_at = parse_when(data["seen_at"], "seen_at") if data.get("seen_at") else recorded
        if seen_at > recorded + timedelta(minutes=5):
            raise DomainError(422, "validation_error", "seen_at can't be in the future.")
        self._check_photo(data.get("photo"))
        return {"id": new_id("s", seen_at), "item": None, "location": lid,
                "seen_at": iso(seen_at), "recorded_at": iso(recorded), "source": source,
                "confidence": round(confidence, 3), "note": _clean(data.get("note")),
                "photo": data.get("photo") or None}

    def _write_sightings(self, pairs: list[tuple[dict, dict]], message: str, when=None, *,
                         event: str | None = None, extra=None, blobs: dict | None = None,
                         new_items: dict[str, dict] | None = None, patches: dict[str, dict] | None = None,
                         force_body: bool = False) -> str | None:
        """One commit: append the sightings, rewrite each moved item's file (one blob per object),
        and, for events, whatever `extra(tx)` writes. The body lists each object's move (always with
        `force_body`). `blobs`, if given, is filled with {item id: blob} for every item file the commit rewrote.
        `new_items`: documents of items this commit creates (not in the projection yet, spec 029), each written whether
        or not it has a sighting (spec 035). `patches`:
        {item id: fields} set on those item files in the same commit (spec 034: a borrowed thing's owner)."""
        with self._lock:
            self.sync_if_stale()
            changed: dict[str, dict] = {}
            with self.repo.transaction(message, when) as tx:
                tx.event = event
                by_day: dict[str, list[dict]] = {}
                for rec, _ in pairs:
                    day = parse_dt(rec["seen_at"]).astimezone()
                    by_day.setdefault(f"sightings/{day:%Y/%m/%d}.jsonl", []).append(rec)
                for rel, recs in by_day.items():
                    tx.append_jsonl(rel, recs)
                for rec, item in pairs:
                    # Re-read inside the lock: `item` was read before it, and another write (a note
                    # edit, an archive) may have landed since (B-01, SC-040-02).
                    doc = (changed.get(item["id"]) or (new_items or {}).get(item["id"])
                           or self._item(item["id"], allow_archived=True))
                    last = doc.get("last_seen")
                    if len(pairs) > 1 or event or force_body:
                        was = ("never seen" if not last else self.short_path(last["location"])
                               if last["location"] in self.locations else "a deleted place")
                        tx.body.append(f"- {doc['name']}: {was} → {self.short_path(rec['location'])}")
                    # ">=": of two sightings in the same second, the one recorded later wins
                    if last is None or parse_dt(rec["seen_at"]) >= parse_dt(last["at"]):
                        doc = {**doc, "last_seen": last_seen_block(rec)}
                        changed[item["id"]] = doc
                for iid, doc in (new_items or {}).items():
                    # A new item without a sighting (spec 035: a bulk add's unplaced rows) is written all the same.
                    changed.setdefault(iid, doc)
                for iid, fields in (patches or {}).items():
                    doc = changed.get(iid) or (new_items or {}).get(iid) or self._item(iid, allow_archived=True)
                    # Only a real change rewrites the file: an unchanged file isn't in the commit, so its version
                    # must stay the commit that last changed it, as rebuild() finds it (SC-034-10).
                    if iid in changed or any(doc.get(k) != v for k, v in fields.items()):
                        changed[iid] = {**doc, **fields}
                for doc in changed.values():
                    tx.write_yaml(f"items/{doc['id']}.yaml", item_yaml(doc))
                if extra:
                    extra(tx)
            sha = tx.sha
            rows = []
            if changed:
                docs = list(changed.values())
                resolved = self.repo.rev_parse_many([f"{sha}:items/{d['id']}.yaml" for d in docs])
                rows = [(item_doc(d), sha, b) for d, b in zip(docs, resolved)]
                if blobs is not None:
                    blobs.update({d["id"]: b for d, b in zip(docs, resolved)})
            self.store.add_sightings([r for r, _ in pairs], sha, rows, sha)
            self._search_index = None
            self._loaded_head = self.store.head()
            self.cache.invalidate(self._loaded_head)
            return sha

    def record_check(self, data: dict, when: datetime | None = None) -> dict:
        item = self._item(data.get("item") or "")
        lid = data.get("location") or ""
        self._location(lid)
        if lid == "home":
            raise DomainError(422, "too_vague", "Pick a room or a place inside it, not the whole home.")
        recorded = when or now()
        checked_at = parse_when(data["checked_at"], "checked_at") if data.get("checked_at") else recorded
        if checked_at > recorded + timedelta(minutes=5):
            raise DomainError(422, "validation_error", "checked_at can't be in the future.")
        rec = {"id": new_id("c", checked_at), "item": item["id"], "location": lid,
               "checked_at": iso(checked_at), "recorded_at": iso(recorded)}
        if data.get("session") is not None:
            # A "not here" during a lost-mode search (spec 033) says which search it belongs to.
            check_session(data["session"], recorded)
            rec["session"] = data["session"]
        with self._lock:
            self.sync_if_stale()
            with self.repo.transaction(f"checked: {item['name']} not at {self.locations[lid]['name']}",
                                       when) as tx:
                tx.append_jsonl(f"checks/{checked_at.astimezone():%Y/%m/%d}.jsonl", [rec])
            self.store.add_check(rec, tx.sha, tx.sha)
            self._loaded_head = self.store.head()
            self.cache.invalidate(self._loaded_head)
            return {"check": rec | {"commit": tx.sha}, "commit": tx.sha}

    def recent_locations(self, limit: int = 6) -> list[dict]:
        """Places you logged something at lately, newest first (spec 029): one row per place, from live
        sightings by when they were recorded, without deleted places, the whole home and people (spec 034)."""
        out = []
        for lid, at in self.store.recent_locations():
            if lid in self.locations and lid != "home" and self.locations[lid]["kind"] != "person":
                out.append(self.location_view(lid) | {"at": at})
            if len(out) == limit:
                break
        return out

    def sightings(self, iid: str) -> list[dict]:
        self._item(iid, allow_archived=True)
        rows = sorted(self.store.sightings_for(iid), key=lambda s: parse_dt(s["seen_at"]), reverse=True)
        return [r | {"phrase": self.phrase(r["location"])} for r in rows]

    def previous(self, iid: str) -> list[dict]:
        """Earlier places, newest first, with repeated consecutive sightings collapsed (SC-003-10)."""
        rows = sorted(self.store.sightings_for(iid), key=lambda s: parse_dt(s["seen_at"]))
        runs: list[dict] = []
        for s in rows:
            if runs and runs[-1]["location"] == s["location"]:
                runs[-1]["to"], runs[-1]["commit"] = s["seen_at"], s["commit"]
                runs[-1]["count"] += 1
            else:
                runs.append({"location": s["location"], "from": s["seen_at"], "to": s["seen_at"],
                             "commit": s["commit"], "count": 1})
        return [r | {"phrase": self.phrase(r["location"])} for r in reversed(runs[:-1])]

    # ══ versions and history (spec 003) ═════════════════════════════════════
    def versions(self, iid: str) -> list[dict]:
        self._item(iid, allow_archived=True)
        rel = f"items/{iid}.yaml"
        log = self.repo.log_file(rel)
        objs = self.repo.cat_many([f"{c['commit']}:{rel}" for c in log])
        docs = [yaml.safe_load(content) if content else None for _, content in objs]
        out = []
        for i, (entry, (blob, _)) in enumerate(zip(log, objs)):
            doc = docs[i] or {}
            prev = docs[i + 1] if i + 1 < len(docs) else None
            last = doc.get("last_seen")
            prev_last = (prev or {}).get("last_seen")
            if prev is None:
                change = "created"
            elif last and (not prev_last or last["location"] != prev_last["location"]):
                change = "moved"
            elif last and prev_last and last["at"] != prev_last["at"]:
                change = "seen_again"
            else:
                change = "edited"
            row = self.store.commit(entry["commit"]) or {}
            ev = self.store.event(row["event"]) if row.get("event") else None
            out.append({**entry, "short": entry["commit"][:7], "blob": blob, "change": change,
                        "last_seen": last, "location": (last or {}).get("location"),
                        "phrase": self.phrase(last["location"]) if last and last["location"] in self.locations else None,
                        "kind": row.get("kind"), "event": {"id": ev["id"], "title": ev["title"]} if ev else None})
        return out

    def diff(self, commit: str, path: str) -> dict:
        text = self.repo.diff(commit, path)
        if text is None:
            raise DomainError(404, "not_found", "No such commit or file in the world repo.")
        return {"commit": commit, "path": path, "diff": text}

    def history(self, limit: int = 50) -> list[dict]:
        return self.repo.history(max(1, min(limit, 500)))

    # ══ locator (spec 005) ══════════════════════════════════════════════════
    def likely(self, doc: dict, at: datetime | None = None) -> dict:
        last = doc.get("last_seen")
        eff = self.effective(doc["category"])
        if not last:
            return {"status": "never_seen", "likely": [], "search_order": [],
                    "locator": {"model": "v1", **eff, "hours_since_seen": None}}
        if last["location"] not in self.locations:
            # The place was deleted (before B-09 stopped that): say so instead of failing.
            elsewhere = locator.ELSEWHERE
            return {"status": "place_deleted",
                    "likely": [{"location": elsewhere, "phrase": self.phrase(elsewhere), "p": 1.0}],
                    "search_order": [elsewhere],
                    "locator": {"model": "v1", **eff, "hours_since_seen": None}}
        when = at or now()
        if self.locations[last["location"]]["kind"] == "person":
            # With someone (spec 034): sure until a check says they haven't got it. Not locator maths: a loan is
            # a fact you recorded, not a habit to decay towards.
            lid = last["location"]
            asked = any(c["location"] == lid and parse_dt(c["checked_at"]) > parse_dt(last["at"])
                        for c in self.store.checks_for(doc["id"]))
            if not asked:
                return {"status": "with_person", "likely": [{"location": lid, "phrase": self.phrase(lid), "p": 1.0}],
                        "search_order": [lid],
                        "locator": {"model": "v1", **eff, "hours_since_seen": round(
                            max(0.0, (when - parse_dt(last["at"])).total_seconds() / 3600), 2)}}
        known = lambda obs: [o for o in obs if o.location in self.locations]  # noqa: E731
        sightings = known(locator.observations(self.store.sightings_for(doc["id"]), "seen_at"))
        checks = known(locator.observations(self.store.checks_for(doc["id"]), "checked_at"))
        last_obs = locator.Observation(last["location"], parse_dt(last["at"]))
        belief = locator.likely(last=last_obs, sightings=sightings, checks=checks,
                                stickiness_hours=eff["stickiness_hours"],
                                search_recall=eff["search_recall"],
                                ancestors=self.ancestors, now=when)
        ranked = locator.top(belief)
        return {
            "status": "seen",
            "likely": [{"location": z, "phrase": self.phrase(z), "p": round(p, 4)} for z, p in ranked],
            "search_order": locator.search_order(ranked, self.search_cost),
            "locator": {"model": "v1", **eff,
                        "hours_since_seen": round(max(0.0, (when - last_obs.at).total_seconds() / 3600), 2)},
        }

    # ══ read models ═════════════════════════════════════════════════════════
    def _evidence(self, iid: str | None = None) -> dict:
        """What else says where a thing is (spec 030): its live checks and its newest live use. For one
        thing, or (`iid` None) for every thing in two queries, so lists of items don't query per row."""
        if iid:
            uses = self.store.uses(item=iid)
            loans = self.store.loans(item=iid, open_only=True)
            all_items = self.store.items()
            by_id = {d["id"]: d for d in all_items}
            counts: dict[str, int] = {}
            for d in all_items:
                if d.get("container"):
                    counts[d["container"]] = counts.get(d["container"], 0) + 1
            return {"checks": {iid: self.store.checks_for(iid)},
                    "uses": {iid: max(uses, key=lambda u: parse_dt(u["used_at"]))} if uses else {},
                    "loans": {iid: loans[-1]} if loans else {},
                    "by_id": by_id, "contents_counts": counts}

        def load():
            newest: dict[str, dict] = {}
            for u in self.store.uses():
                cur = newest.get(u["item"])
                if cur is None or parse_dt(u["used_at"]) >= parse_dt(cur["used_at"]):
                    newest[u["item"]] = u
            all_items = self.store.items()
            by_id = {d["id"]: d for d in all_items}
            counts: dict[str, int] = {}
            for d in all_items:
                if d.get("container"):
                    counts[d["container"]] = counts.get(d["container"], 0) + 1
            return {"checks": self.store.live_checks(), "uses": newest, "loans": self.store.open_loans_by_item(),
                    "by_id": by_id, "contents_counts": counts}

        return self.cache.get_state(self.store.head(), "evidence", load)

    def checked_not_at(self, doc: dict, checks: list[dict]) -> list[dict]:
        """Places you looked for it since you last saw it, one per place, newest first (spec 030)."""
        last = doc.get("last_seen")
        since = parse_dt(last["at"]) if last else None
        newest: dict[str, tuple] = {}
        for c in checks:
            at = parse_dt(c["checked_at"])
            if c["location"] not in self.locations or (since is not None and at <= since):
                continue
            if c["location"] not in newest or at > newest[c["location"]][0]:
                newest[c["location"]] = (at, c["checked_at"])
        rows = sorted(newest.items(), key=lambda kv: kv[1][0], reverse=True)
        return [{"location": lid, "phrase": self.phrase(lid), "at": at} for lid, (_, at) in rows]

    def last_touched(self, doc: dict, use: dict | None, t: datetime | None = None) -> dict | None:
        """The newest use or wear when it's newer than the last sighting (spec 030): "worn yesterday". A use
        is evidence you still have it, not a sighting, so `last_seen` doesn't move."""
        if not use:
            return None
        last = doc.get("last_seen")
        if last and parse_dt(use["used_at"]) <= parse_dt(last["at"]):
            return None
        worn = use.get("source") in ("worn", "outfit") or self.is_garment(doc["category"])
        return {"at": use["used_at"], "kind": "worn" if worn else "used", "ago": ago_words(use["used_at"], t)}

    def item_view(self, doc: dict, evidence: dict | None = None) -> dict:
        version = doc.get("_version") or {}
        last = doc.get("last_seen")
        ev = evidence or self._evidence(doc["id"])
        cid = doc.get("container")
        c_doc = (ev.get("by_id") or {}).get(cid) if cid else None
        if cid and c_doc is None:
            c_doc = self.store.item(cid)
        contents_count = (ev.get("contents_counts") or {}).get(doc["id"], 0) if doc.get("is_container") else 0
        return {
            **item_doc(doc),
            "tag": garment_tag(doc["id"]) if self.is_garment(doc["category"]) else None,
            "category_path": self.category_path(doc["category"]),
            "garment": self.is_garment(doc["category"]),
            "location": self.location_view(last["location"]) if last else None,
            "version": {"commit": version.get("commit"),
                        "short": (version.get("commit") or "")[:7] or None,
                        "blob": version.get("blob")},
            "checked_not_at": self.checked_not_at(doc, ev["checks"].get(doc["id"], [])),
            "last_touched": self.last_touched(doc, ev["uses"].get(doc["id"])),
            # spec 034: where it lives, whose it is, and who has it
            "home_place": self.location_view(doc["home"]) if doc.get("home") else None,
            "owner_place": self.location_view(doc["owner"]) if doc.get("owner") else None,
            "away_from_home": self.away_from_home(doc),
            "loan": self.loan_brief(ev.get("loans", {}).get(doc["id"])),
            # spec 051: container parent & child count
            "container_item": {"id": c_doc["id"], "name": c_doc["name"]} if c_doc and not c_doc.get("archived") else None,
            "contents_count": contents_count,
        }

    def item_detail(self, iid: str) -> dict:
        self.sync_if_stale()
        doc = self.store.item(iid)
        if not doc:
            raise DomainError(404, "not_found", f"No item called '{iid}'.")
        self.cache.record_item_access(iid, 1)
        contents = [self.item_view(c) for c in self._direct_contents(iid)] if doc.get("is_container") else []
        return self.item_view(doc) | self.likely(doc) | {"previous": self.previous(iid), "contents": contents}

    def list_items(self, category: str | None = None, location: str | None = None,
                   stale_days: int | None = None, include_archived: bool = False) -> list[dict]:
        self.sync_if_stale()
        cutoff = now() - timedelta(days=stale_days) if stale_days else None
        ev = self._evidence()
        out = []
        for doc in self.store.items(include_archived=include_archived):
            if category and category not in self.category_ancestors(doc["category"]):
                continue
            last = doc.get("last_seen")
            if location and (not last or location not in self.ancestors(last["location"])):
                continue
            if cutoff and last and parse_dt(last["at"]) >= cutoff:
                continue
            out.append(self.item_view(doc, ev))
        out.sort(key=lambda i: (i["name"].lower(), i["id"]))
        return out

    def answer(self, view: dict) -> str:
        last = view.get("last_seen")
        if not last:
            return "Not seen yet: log where it is to start tracking it."
        loc = self.location_view(last['location'])['phrase']
        if view.get("container_item"):
            loc = f"{loc} (inside {view['container_item']['name']})"
        return (f"Location: {loc} · Last seen: "
                f"{human_time(parse_dt(last['at']))} · Version {view['version']['short']}")

    # ══ search (spec 004) ═══════════════════════════════════════════════════
    def _index(self) -> list[search.Entry]:
        if self._search_index is None:
            entries = []
            for doc in self.store.items():
                cat_words, keywords = [], []
                for c in self.category_ancestors(doc["category"]):
                    cat_words.append(self.categories[c]["name"])
                    keywords += self.categories[c].get("keywords", [])
                last = doc.get("last_seen")
                loc_words = self.location_path(last["location"])[1:] if last else []
                serial = (doc.get("purchase") or {}).get("serial") or ""
                model_str = " ".join(x for x in (doc.get("model"), serial) if x)
                entries.append(search.make_entry(
                    doc["id"], doc["name"], (last or {}).get("at"),
                    name=doc["name"], brand=doc.get("brand"), aliases=doc.get("aliases"),
                    model=model_str, category=cat_words, keywords=keywords, tags=doc.get("tags"),
                    color=doc.get("color"), location=loc_words, notes=doc.get("notes")))
            self._search_index = entries
        return self._search_index

    def _place_entries(self) -> list[dict]:
        """Every place as `search.place_query` reads it: name, kind, phrase, its parent's name, and how many
        things were last seen in it or inside it (a tie between two "Top shelf"s goes to the fuller one)."""
        def load():
            direct: dict[str, int] = {}
            for lid in self.store.last_locations():
                for a in self.ancestors(lid):
                    direct[a] = direct.get(a, 0) + 1
            out = []
            for l in self.locations.values():
                parent = self.locations.get(l.get("parent") or "")
                out.append({"id": l["id"], "name": l["name"], "kind": l["kind"], "phrase": self.phrase(l["id"]),
                            "parent": parent["name"] if parent and parent["kind"] != "home" else None,
                            "count": direct.get(l["id"], 0)})
            return out

        return self.cache.get_state(self.store.head(), "place_entries", load)

    def _search_cached(self, q: str, limit: int = 8, *, record_freq: bool = True) -> dict:
        q_raw = (q or "").strip()
        if not q_raw:
            return {"query": q_raw, "tokens": [], "results": [], "suggestions": [], "place": None}
        q_norm = " ".join(q_raw.lower().split())
        bucket = int(now().timestamp() // 60)
        res = self.cache.get_query(
            self.store.head(), bucket, q_norm, limit,
            lambda: self._search_uncached(q_raw, limit),
            record_freq=record_freq,
        )
        if record_freq and res.get("results"):
            self.cache.record_item_access(res["results"][0]["item"]["id"], 1)
        return res

    def search(self, q: str, limit: int = 8) -> dict:
        """Spec 004, with spec 030's place questions, relative cutoff, and HEAD-keyed query LRU cache (spec 050)."""
        self.sync_if_stale()
        return self._search_cached(q, limit, record_freq=True)

    def _search_uncached(self, q: str, limit: int = 8) -> dict:
        """Spec 004, with spec 030's place questions ("things in the bag" → a place card first, and items
        scored on the words that aren't the place), the relative cutoff (in `search.score`) and evidence."""
        q = (q or "").strip()
        if not q:
            return {"query": q, "tokens": [], "results": [], "suggestions": [], "place": None}
        pq = search.place_query(q, self._place_entries())
        place = self.place_answer(pq.place) if pq else None
        if pq and not pq.bare:
            rest = " ".join(pq.residual)
            toks, hits = search.score(self._index(), rest, limit) if rest else (search.query_tokens(q), [])
        else:
            toks, hits = search.score(self._index(), q, max(limit, 50) if pq else limit)
            if pq:      # "bag": the place card lists what's there; keep things whose own words match,
                # and things at other places that share the words ("shelf": the TV unit's Shelf is the card,
                # the things on the top shelves are still results)
                inside = {pq.place, *self._descendants_of(pq.place)}

                def elsewhere(iid: str) -> bool:
                    last = (self.store.item(iid) or {}).get("last_seen")
                    return bool(last) and last["location"] not in inside

                hits = [h for h in hits if OWN_WORDS & set(h.matched)
                        or ("location" in h.matched and elsewhere(h.item_id))][:limit]
        results = []
        for n, hit in enumerate(hits):
            doc = self.store.item(hit.item_id)
            view = self.item_view(doc)
            loc = self.likely(doc)
            results.append({
                "item": {k: view[k] for k in ("id", "name", "brand", "model", "category",
                                              "category_path", "importance", "photo", "tags", "garment", "pinned")},
                "score": hit.score, "matched": hit.matched, "partial": hit.coverage < 1, "status": loc["status"],
                "location": view["location"], "last_seen": view["last_seen"],
                "version": view["version"],
                # "Before" is shown on the best answer only (spec 030)
                "previous": self.previous(hit.item_id)[:5] if n == 0 else [],
                "likely": loc["likely"], "search_order": loc["search_order"],
                "checked_not_at": view["checked_not_at"], "last_touched": view["last_touched"],
                "home_place": view["home_place"], "away_from_home": view["away_from_home"], "loan": view["loan"],
                "answer": self.answer(view),
            })
        suggestions = []
        if not results and not place:
            names = {e.item_id: e.name for e in self._index()}
            suggestions = [names[k] for _, s, k in
                           process.extract(q, names, scorer=fuzz.token_set_ratio, limit=3) if s >= 50]
        return {"query": q, "tokens": toks, "results": results, "suggestions": suggestions, "place": place}

    # ══ dashboard read models (spec 006) ════════════════════════════════════
    def _stale(self, items: list[dict], t: datetime) -> list[dict]:
        """Not seen for STALE_DAYS, and not used either: a use is evidence you still have it (016)."""
        cutoff = t - timedelta(days=STALE_DAYS)
        used = self._last_used()
        # With someone (spec 034) isn't lost: Today's loans panel asks for it back instead.
        return [i for i in items if i.get("last_seen") and parse_dt(i["last_seen"]["at"]) < cutoff
                and not (i["id"] in used and parse_dt(used[i["id"]]) >= cutoff)
                and not self.is_person(i["last_seen"]["location"])]

    def summary(self) -> dict:
        self.sync_if_stale()
        t = now()
        items = self.store.items()
        ev = self._evidence()
        seen = [i for i in items if i.get("last_seen")]
        stale = self._stale(items, t)
        never = [i for i in items if not i.get("last_seen")]
        seen_24h = [i for i in seen if parse_dt(i["last_seen"]["at"]) >= t - timedelta(hours=24)]
        attention = [self.item_view(i, ev) for i in stale + never if i.get("importance") == "critical"]
        tree = self.category_tree()
        return {
            "items": len(items), "seen_24h": len(seen_24h), "stale": len(stale),
            "never_placed": len(never), "places": sum(1 for l in self.locations.values()
                                                      if l["kind"] in ("room", "zone", "spot")),
            "commits": self.store.count("commits"),             # the commit index, not a git walk (B-16)
            "by_category": [{"id": c["id"], "name": c["name"], "icon": c.get("icon"),
                             "item_count": c["item_count"]} for c in tree if c["item_count"]],
            "attention": attention,
            "pinned": sorted((self.item_view(i, ev) for i in items if i.get("pinned")), key=lambda v: v["name"].lower()),
            "recent_items": self._recent_items(items, ev, t),
            "recent": self._recent(8),
        }

    def _recent_items(self, items: list[dict], ev: dict, t: datetime) -> list[dict]:
        """The last RECENT_ITEMS distinct live things you saw or used, newest first (spec 030)."""
        rows = []
        for d in items:
            last, use = d.get("last_seen"), ev["uses"].get(d["id"])
            seen_at = parse_dt(last["at"]) if last else None
            used_at = parse_dt(use["used_at"]) if use else None
            if seen_at is None and used_at is None:
                continue
            if used_at is not None and (seen_at is None or used_at > seen_at):
                touched = self.last_touched(d, use, t) or {}
                at, how = use["used_at"], touched.get("kind", "used")
            else:
                at, how = last["at"], "seen"
            rows.append((parse_dt(at), self._lite(d) | {"at": at, "ago": ago_words(at, t), "touched": how,
                                                         "importance": d.get("importance"), "pinned": d.get("pinned")}))
        rows.sort(key=lambda r: (r[0], r[1]["id"]), reverse=True)
        return [r for _, r in rows[:RECENT_ITEMS]]

    def _recent(self, n: int) -> list[dict]:
        """The latest commits, each with its sentence, the items it touched, and where a tap goes (specs 028
        and 030): the thing, when it touched one (not an event), else the change in History."""
        out = []
        for h in self.history(n):
            row = self.store.commit(h["commit"])
            items, kind = (row["items"], row["kind"]) if row else ([], None)
            href = (f"#/item/{items[0]}" if len(items) == 1 and kind != "event"
                    else f"#/history?commit={h['commit']}")
            out.append(h | {"sha": h["commit"], "sentence": self.sentence(row) if row else h["message"],
                            "items": items, "kind": kind, "href": href})
        return out

    def organise(self) -> dict:
        self.sync_if_stale()
        t = now()
        items = self.store.items()
        ev = self._evidence()
        views = {i["id"]: self.item_view(i, ev) for i in items}
        never = [views[i["id"]] for i in items if not i.get("last_seen")]
        stale = sorted((views[i["id"]] for i in self._stale(items, t)),
                       key=lambda v: (v["importance"] != "critical", v["last_seen"]["at"]))
        # Things you track usage for (used at least once, or clothes) that sat unused for 60 days.
        used = self._last_used()
        unused_cut = (t - timedelta(days=UNUSED_DAYS)).isoformat()
        unused = sorted(({**views[i["id"]], "last_used": used.get(i["id"])} for i in items
                         if (i["id"] in used or self.is_garment(i["category"]))
                         and (used.get(i["id"]) or "") < unused_cut),
                        key=lambda v: (v["last_used"] or "", v["name"].lower()))
        prepared = self._prepared_categories()             # once per call, not once per item (B-14)
        uncategorised = [{"item": views[i["id"]],
                          "suggestions": self.suggest_category(i["name"], i.get("brand") or "", i.get("tags"),
                                                               prepared)}
                         for i in items if i["category"] == "other"]
        dupes = [{"a": views[items[a]["id"]], "b": views[items[b]["id"]], "similarity": s}
                 for a, b, s in search.near_duplicates([i["name"] for i in items])]
        return {"out_of_place": self.out_of_place(items, views, t),
                "never_placed": never, "stale": stale, "uncategorised": uncategorised,
                "duplicates": dupes, "unused": unused, "stale_days": STALE_DAYS, "unused_days": UNUSED_DAYS,
                "search_cost_suggestions": self.search_cost_suggestions()}

    # ══ storage & hot items (spec 050, ADR-0020) ═════════════════════════════
    def storage_stats(self) -> dict:
        """Git repo compactness, SQLite projection size, photo blobs, and live cache telemetry."""
        self.sync_if_stale()
        db_path = self.data_dir / "lastseen.db"
        db_bytes = db_path.stat().st_size if db_path.exists() else 0
        blobs = blob_files(self.blobs)
        blob_bytes = sum(p.stat().st_size for p in blobs if p.is_file())
        git_stats = self.repo.storage_stats()
        return {
            "git": git_stats,
            "db_bytes": db_bytes,
            "blob_count": len(blobs),
            "blob_bytes": blob_bytes,
            "commits": self.store.count("commits"),
            "items": len(self.store.items()),
            "cache": self.cache.stats(self.store.head()),
        }

    @property
    def cache_stats_path(self) -> Path:
        """Persisted LFU hot-item & query frequency counters (outside the world repo and exports)."""
        return self.data_dir / "config" / "cache-stats.json"

    def save_cache_stats(self) -> dict:
        """Persist WorldCache LFU counters to `data/config/cache-stats.json` (explicit write only)."""
        return self.cache.save_to_file(self.cache_stats_path)

    def warm_cache(self, top_queries: int = 8) -> dict:
        """Pre-warm core state caches and top persisted queries in memory (read-only on disk)."""
        self.category_tree()
        self.location_tree()
        self.summary()
        self.hot_items(12)
        warmed_queries: list[str] = []
        for q, _ in self.cache.top_queries(max(0, int(top_queries))):
            try:
                self._search_cached(q, limit=10, record_freq=False)
                warmed_queries.append(q)
            except Exception:  # noqa: BLE001
                continue
        head = self.store.head()
        return {
            "head": head,
            "warmed_queries": warmed_queries,
            "cache": self.cache.stats(head),
        }

    def compact_storage(self) -> dict:
        """Compact git objects into a single delta-packed packfile + commit-graph (ADR-0020)."""
        with self._lock:
            result = self.repo.compact()
            self.cache.invalidate(self.store.head())
            if self.cache.query_freq or self.cache.item_freq:
                try:
                    self.save_cache_stats()
                except OSError:
                    pass
            sync_result = None
            from . import sync as sync_module
            if sync_module.load_sync_config(self.data_dir).get("auto_push_on_compact"):
                try:
                    sync_result = sync_module.sync_push(self)
                except DomainError as exc:
                    sync_result = {"error": exc.code, "detail": exc.detail}
            out = result | {"storage": self.storage_stats()}
            if sync_result is not None:
                out["sync"] = sync_result
            return out

    def archive_history(self, out_path: Path | None = None, squash: bool = False) -> dict:
        """Create a lossless git bundle of full history, and optionally squash `data/world` to a single
        snapshot commit while keeping every working-tree file verbatim and rebuilding SQLite."""
        with self._lock:
            head = self.repo.head()
            if not head:
                raise DomainError(409, "empty_world", "World repo has no commits yet.")
            if out_path is None:
                stamp = now().strftime("%Y%m%dT%H%M%S")
                out_path = self.data_dir / "archives" / f"world-{stamp}-{head[:7]}.bundle"
            try:
                res = self.repo.archive_history(Path(out_path), squash=squash)
            except WorldWriteError as exc:
                raise DomainError(422, "archive_failed", str(exc)) from None
            if squash:
                self.rebuild()
            return res | {"storage": self.storage_stats()}

    def prune_orphan_blobs(self, dry_run: bool = True) -> dict:
        """Find (and optionally delete) photo blobs in `data/blobs/` no longer referenced by `data/world`."""
        from .backup import referenced_blobs
        with self._lock:
            referenced = referenced_blobs(self.repo.root)
            orphans: list[dict] = []
            reclaimed = 0
            for path in blob_files(self.blobs):
                sha = path.stem
                if sha not in referenced:
                    size = path.stat().st_size
                    orphans.append({"sha": sha, "bytes": size})
                    reclaimed += size
                    if not dry_run:
                        path.unlink(missing_ok=True)
            return {
                "dry_run": dry_run,
                "referenced_count": len(referenced),
                "orphan_count": len(orphans),
                "reclaimed_bytes": reclaimed,
                "orphans": orphans,
            }

    def hot_items(self, limit: int = 12) -> list[dict]:
        """Most commonly used, moved, pinned, and queried items with their current state."""
        self.sync_if_stale()
        limit = max(1, min(int(limit), 50))
        items = self.store.items()
        ev = self._evidence()

        def base_counts():
            sight_n: dict[str, int] = {}
            for s in self.store.live_sightings():
                sight_n[s["item"]] = sight_n.get(s["item"], 0) + 1
            use_n: dict[str, int] = {}
            for u in self.store.uses():
                use_n[u["item"]] = use_n.get(u["item"], 0) + 1
            search_n: dict[str, int] = {}
            for q in self.store.searches():
                search_n[q["item"]] = search_n.get(q["item"], 0) + 1
            return sight_n, use_n, search_n

        sight_n, use_n, search_n = self.cache.get_state(self.store.head(), "activity_counts", base_counts)
        query_freq = dict(self.cache.top_accessed_items(200))
        scored = []
        for doc in items:
            iid = doc["id"]
            s_cnt = sight_n.get(iid, 0)
            u_cnt = use_n.get(iid, 0)
            q_cnt = query_freq.get(iid, 0)
            lost_cnt = search_n.get(iid, 0)
            pinned = bool(doc.get("pinned"))
            score = u_cnt * 3 + s_cnt * 2 + lost_cnt * 2 + q_cnt * 4 + (15 if pinned else 0) + (
                5 if doc.get("importance") == "critical" else 0
            )
            reasons = []
            if pinned:
                reasons.append("pinned")
            if u_cnt:
                reasons.append(f"used {u_cnt}x")
            if s_cnt:
                reasons.append(f"moved/seen {s_cnt}x")
            if q_cnt:
                reasons.append(f"queried {q_cnt}x")
            if lost_cnt:
                reasons.append(f"searched {lost_cnt}x")
            scored.append((
                -score,
                doc["name"].lower(),
                self.item_view(doc, ev) | {
                    "hot_score": score,
                    "activity": {"uses": u_cnt, "sightings": s_cnt, "searches": lost_cnt, "queries": q_cnt},
                    "reasons": reasons,
                },
            ))
        scored.sort(key=lambda r: (r[0], r[1]))
        return [row for _, _, row in scored[:limit]]

    # ══ helpers ═════════════════════════════════════════════════════════════
    @staticmethod
    def _unique(base: str, taken: set[str]) -> str:
        if base not in taken:
            return base
        n = 2
        while f"{base}-{n}" in taken:
            n += 1
        return f"{base}-{n}"


__all__ = ["World", "DomainError", "WorldWriteError"]
