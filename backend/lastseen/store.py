"""SQLite projection of the world repo (spec 003).

Nothing here is authoritative: the whole database can be deleted and rebuilt from git at any
time. It exists so queries (lists, counts, sighting history) don't have to walk the repo.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS categories (id TEXT PRIMARY KEY, ord INTEGER, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS locations (id TEXT PRIMARY KEY, ord INTEGER, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS items (
  id TEXT PRIMARY KEY,
  doc TEXT NOT NULL,
  category TEXT,
  last_location TEXT,
  last_at TEXT,
  archived INTEGER NOT NULL DEFAULT 0,
  version_commit TEXT,
  version_blob TEXT
);
CREATE TABLE IF NOT EXISTS sightings (
  id TEXT PRIMARY KEY, item TEXT NOT NULL, location TEXT NOT NULL, seen_at TEXT NOT NULL,
  doc TEXT NOT NULL, commit_sha TEXT
);
CREATE INDEX IF NOT EXISTS sightings_item ON sightings(item, seen_at);
CREATE INDEX IF NOT EXISTS sightings_commit ON sightings(commit_sha);
CREATE INDEX IF NOT EXISTS sightings_location ON sightings(location);
CREATE INDEX IF NOT EXISTS items_active_loc ON items(archived, last_location);
CREATE TABLE IF NOT EXISTS checks (
  id TEXT PRIMARY KEY, item TEXT NOT NULL, location TEXT NOT NULL, checked_at TEXT NOT NULL,
  doc TEXT NOT NULL, commit_sha TEXT
);
CREATE INDEX IF NOT EXISTS checks_item ON checks(item, checked_at);
CREATE INDEX IF NOT EXISTS checks_commit ON checks(commit_sha);
CREATE TABLE IF NOT EXISTS uses (
  id TEXT PRIMARY KEY, item TEXT NOT NULL, used_at TEXT NOT NULL, day TEXT NOT NULL,
  retracted INTEGER NOT NULL DEFAULT 0, doc TEXT NOT NULL, commit_sha TEXT
);
CREATE INDEX IF NOT EXISTS uses_item ON uses(item, used_at);
CREATE INDEX IF NOT EXISTS uses_day ON uses(day);
CREATE INDEX IF NOT EXISTS uses_commit ON uses(commit_sha);
CREATE TABLE IF NOT EXISTS laundry (
  id TEXT PRIMARY KEY, item TEXT NOT NULL, washed_at TEXT NOT NULL, doc TEXT NOT NULL, commit_sha TEXT
);
CREATE INDEX IF NOT EXISTS laundry_item ON laundry(item, washed_at);
CREATE INDEX IF NOT EXISTS laundry_commit ON laundry(commit_sha);
CREATE TABLE IF NOT EXISTS outfits (id TEXT PRIMARY KEY, ord INTEGER, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lists (id TEXT PRIMARY KEY, ord INTEGER, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS routines (id TEXT PRIMARY KEY, ord INTEGER, doc TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY, at TEXT NOT NULL, returns TEXT, doc TEXT NOT NULL, commit_sha TEXT
);
CREATE INDEX IF NOT EXISTS events_at ON events(at);
CREATE INDEX IF NOT EXISTS events_commit ON events(commit_sha);
CREATE TABLE IF NOT EXISTS commits (
  sha TEXT PRIMARY KEY, ord INTEGER NOT NULL, at TEXT NOT NULL, day TEXT NOT NULL, kind TEXT NOT NULL,
  subject TEXT NOT NULL, body TEXT NOT NULL, event TEXT, items TEXT NOT NULL, places TEXT NOT NULL,
  files TEXT NOT NULL, undoes TEXT, via TEXT, by_actor TEXT,
  happened_at TEXT, weekday INTEGER, hour INTEGER, routine TEXT, returns TEXT, moves TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS commits_via ON commits(via);
CREATE INDEX IF NOT EXISTS commits_when ON commits(weekday, hour);
CREATE INDEX IF NOT EXISTS commits_routine ON commits(routine);
CREATE INDEX IF NOT EXISTS commits_ord ON commits(ord);
CREATE INDEX IF NOT EXISTS commits_undoes ON commits(undoes);
CREATE TABLE IF NOT EXISTS retractions (
  id TEXT PRIMARY KEY, retracts TEXT NOT NULL, log TEXT NOT NULL, item TEXT, recorded_at TEXT, commit_sha TEXT
);
CREATE INDEX IF NOT EXISTS retractions_retracts ON retractions(retracts);
CREATE TABLE IF NOT EXISTS searches (
  id TEXT PRIMARY KEY, item TEXT NOT NULL, session TEXT NOT NULL, started_at TEXT NOT NULL, ended_at TEXT NOT NULL,
  result TEXT NOT NULL, doc TEXT NOT NULL, commit_sha TEXT
);
CREATE INDEX IF NOT EXISTS searches_item ON searches(item, ended_at);
CREATE INDEX IF NOT EXISTS searches_session ON searches(session);
CREATE INDEX IF NOT EXISTS searches_commit ON searches(commit_sha);
CREATE TABLE IF NOT EXISTS loans (
  id TEXT PRIMARY KEY, item TEXT NOT NULL, person TEXT, direction TEXT, at TEXT NOT NULL, due TEXT, closes TEXT,
  doc TEXT NOT NULL, commit_sha TEXT
);
CREATE INDEX IF NOT EXISTS loans_item ON loans(item, at);
CREATE INDEX IF NOT EXISTS loans_closes ON loans(closes);
CREATE INDEX IF NOT EXISTS loans_commit ON loans(commit_sha);
CREATE TABLE IF NOT EXISTS ops (id TEXT PRIMARY KEY, what TEXT, commit_sha TEXT, items TEXT);
"""

# A record is live unless a retraction names it (spec 028). Reads of sightings, checks, washes and
# events add this to their WHERE; the raw rows stay, so "what did this commit add" still works.
def _live(table: str) -> str:
    return f"NOT EXISTS (SELECT 1 FROM retractions r WHERE r.retracts = {table}.id)"


LIST_TABLES = ("categories", "locations", "outfits", "lists", "routines")
# Bump when a table or a column is added (or an index changes): an older database is dropped and
# rebuilt from git once, on start (spec 040, SC-040-01).
# 4: retractions, commits.undoes (spec 028); 5: items gain `pinned` (spec 030); 6: searches (spec 033);
# 7: loans, items gain `home` and `owner` (spec 034); 8: the `scans` table goes with the photo map (spec 048), and
# commits gain `via` (spec 046: a change your assistant's journal made, "journal <entry hash>")
# 9: commits gain happened_at, weekday, hour, routine, returns and moves (spec 049: history you can mine)
# 10: commits gain by_actor (spec 013: household `By:` trailer)
# 11: commit_sha indexes on all 7 log tables, sightings_location, and items_active_loc
# 12: the same tables. Homes whose git makes SHA-256 repositories had commits missing from the index: rebuild once (SC-040-29)
# 13: ops, the ids of changes that must not be saved twice (spec 060)
# 14: ops know their items (spec 061)
# 15: items know their `picture` and `collection` (spec 062)
SCHEMA_VERSION = "15"


class Store:
    """One SQLite connection per thread (FastAPI runs sync endpoints in a thread pool, and a shared
    connection's cursors interfere under concurrent reads). WAL lets readers run during a write;
    writes are still serialised by `_lock`."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._conns_lock = threading.Lock()     # its own lock: a new reader never waits for a save
        self._local = threading.local()
        self._conns: list[sqlite3.Connection] = []
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._drop_if_outdated()
        self.conn.executescript(SCHEMA)

    def _drop_if_outdated(self) -> None:
        """`CREATE TABLE IF NOT EXISTS` never adds a column to an existing table, so a database from
        an older schema is emptied here: every projection table (everything but `meta`) is dropped,
        `schema` is cleared, and `World` sees the mismatch and rebuilds from git."""
        tables = [r["name"] for r in self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()]
        if not tables:
            return
        version = None
        if "meta" in tables:
            row = self.conn.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
            version = row["value"] if row else None
        if version == SCHEMA_VERSION:
            return
        with self.writing():
            for name in tables:
                if name != "meta":
                    self.conn.execute(f'DROP TABLE IF EXISTS "{name}"')
            if "meta" in tables:
                self.conn.execute("DELETE FROM meta WHERE key IN ('schema', 'head')")

    @property
    def conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.path, timeout=10)
            conn.row_factory = sqlite3.Row
            self._local.conn = conn
            with self._conns_lock:
                self._conns.append(conn)
        return conn

    @contextmanager
    def writing(self) -> Iterator[None]:
        """One SQLite transaction: all of it, or none of it. Nested uses join the outer one, so a whole save
        (`World.saving`) reaches SQLite in one step, and a program that dies halfway leaves SQLite at the commit before,
        to be caught up from git (SC-055-04)."""
        with self._lock:
            if getattr(self._local, "writing", False):
                yield
                return
            self._local.writing = True
            try:
                with self.conn:
                    yield
            finally:
                self._local.writing = False

    @contextmanager
    def reading(self) -> Iterator[None]:
        """Several reads of one moment, whatever another program or thread saves in between."""
        if self.conn.in_transaction:
            yield
            return
        self.conn.execute("BEGIN")
        try:
            yield
        finally:
            self.conn.rollback()

    def close(self) -> None:
        """Close all thread-local SQLite connections (needed on Windows before moving/deleting data_dir)."""
        with self._conns_lock:
            for c in self._conns:
                try:
                    c.close()
                except Exception:  # noqa: BLE001
                    pass
            self._conns.clear()
            if hasattr(self._local, "conn"):
                delattr(self._local, "conn")

    # ── meta ────────────────────────────────────────────────────────────────
    def get_meta(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def head(self) -> str | None:
        return self.get_meta("head")

    def set_meta(self, key: str, value: str | None) -> None:
        with self.writing():
            self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, value))

    def apply_incremental(
        self,
        *,
        lists: dict[str, list[dict]],
        items: list[tuple[dict, str | None, str | None]],
        logs: list[tuple[str, dict, str | None]],
        retractions: list[tuple[str, dict, str | None]],
        commits: list[dict],
        head: str,
        ops: list[tuple[dict, str]] = (),
    ) -> None:
        """Apply incremental git commits to SQLite atomically and advance `meta.head`."""
        put = {
            "sightings": self._put_sighting,
            "checks": self._put_check,
            "uses": self._put_use,
            "laundry": self._put_wash,
            "events": self._put_event,
            "searches": self._put_search,
            "loans": self._put_loan,
        }
        with self.writing():
            for table, docs in lists.items():
                self._put_list(table, docs)
            for doc, commit, blob in items:
                self._put_item(doc, commit, blob)
            for log_name, rec, commit in logs:
                fn = put.get(log_name)
                if fn:
                    fn(rec, commit)
            for log_name, rec, commit in retractions:
                self._put_retraction(log_name, rec, commit)
            for row in commits:
                if not self.conn.execute("SELECT 1 FROM commits WHERE sha=?", (row["sha"],)).fetchone():
                    self._put_commit(row)
            for rec, commit in ops:
                self._put_op(rec, commit)
            self._set_head(head)

    # ── bulk replace (rebuild) ──────────────────────────────────────────────
    def replace_all(self, lists: dict[str, list[dict]], items, logs: dict[str, list],
                    head, commits: list[dict] = (), ops: list[tuple[dict, str]] = ()) -> None:
        """Replace everything. `lists`: {table: docs}; `logs`: {"sightings"|"checks"|"uses"|"laundry"|"events"|"searches"|"loans":
        [(record, commit)]}. A record carrying "retracts" is a retraction (spec 016 for uses, 028 for the
        rest): it goes to the retractions table, and a retracted use keeps its `retracted` flag too."""
        put = {"sightings": self._put_sighting, "checks": self._put_check, "uses": self._put_use,
               "laundry": self._put_wash, "events": self._put_event, "searches": self._put_search,
               "loans": self._put_loan}
        with self.writing():
            for table in (*LIST_TABLES, "items", "sightings", "checks", "uses", "laundry", "events",
                          "searches", "loans", "commits", "retractions", "ops"):
                self.conn.execute(f"DELETE FROM {table}")
            for table in LIST_TABLES:
                self._put_list(table, lists.get(table, []))
            for doc, commit, blob in items:
                self._put_item(doc, commit, blob)
            for log, fn in put.items():
                for rec, commit in logs.get(log, []):
                    if "retracts" not in rec:
                        fn(rec, commit)
            for log in put:
                for rec, commit in logs.get(log, []):
                    if "retracts" in rec:
                        self._put_retraction(log, rec, commit)
            for row in commits:
                self._put_commit(row)
            for rec, commit in ops:
                self._put_op(rec, commit)
            self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('head', ?)", (head,))
            self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('schema', ?)", (SCHEMA_VERSION,))

    # ── categories / locations (small lists, stored whole) ──────────────────
    def _put_list(self, table: str, docs: list[dict]) -> None:
        self.conn.execute(f"DELETE FROM {table}")
        self.conn.executemany(f"INSERT INTO {table}(id, ord, doc) VALUES (?, ?, ?)",
                              [(d["id"], i, json.dumps(d)) for i, d in enumerate(docs)])

    def put_list(self, table: str, docs: list[dict], head: str | None) -> None:
        with self.writing():
            self._put_list(table, docs)
            self._set_head(head)

    def get_list(self, table: str) -> list[dict]:
        rows = self.conn.execute(f"SELECT doc FROM {table} ORDER BY ord").fetchall()
        return [json.loads(r["doc"]) for r in rows]

    # ── items ───────────────────────────────────────────────────────────────
    def _put_item(self, doc: dict, commit: str | None, blob: str | None) -> None:
        last = doc.get("last_seen") or {}
        self.conn.execute(
            "INSERT OR REPLACE INTO items(id, doc, category, last_location, last_at, archived,"
            " version_commit, version_blob) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (doc["id"], json.dumps(doc), doc.get("category"), last.get("location"), last.get("at"),
             1 if doc.get("archived") else 0, commit, blob),
        )

    def put_items(self, items: list[tuple[dict, str | None, str | None]], head: str | None) -> None:
        with self.writing():
            for doc, commit, blob in items:
                self._put_item(doc, commit, blob)
            self._set_head(head)

    def _item_row(self, row) -> dict:
        doc = json.loads(row["doc"])
        doc["_version"] = {"commit": row["version_commit"], "blob": row["version_blob"]}
        return doc

    def item(self, item_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        return self._item_row(row) if row else None

    def items(self, include_archived: bool = False) -> list[dict]:
        sql = "SELECT * FROM items" + ("" if include_archived else " WHERE archived=0")
        return [self._item_row(r) for r in self.conn.execute(sql + " ORDER BY id").fetchall()]

    def items_seen_in(self, location_ids) -> list[dict]:
        """Live items with at least one sighting in any of `location_ids`, by id (B-15)."""
        ids = sorted(set(location_ids))
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        sql = (f"SELECT * FROM items WHERE archived=0 AND id IN "
               f"(SELECT DISTINCT item FROM sightings WHERE location IN ({marks}) AND {_live('sightings')})"
               f" ORDER BY id")
        return [self._item_row(r) for r in self.conn.execute(sql, ids).fetchall()]

    def items_last_seen_in(self, location_ids) -> list[dict]:
        """Live items whose last sighting is in any of `location_ids`, by id (spec 030, like B-15)."""
        ids = sorted(set(location_ids))
        if not ids:
            return []
        sql = f"SELECT * FROM items WHERE archived=0 AND last_location IN ({','.join('?' * len(ids))}) ORDER BY id"
        return [self._item_row(r) for r in self.conn.execute(sql, ids).fetchall()]

    def last_locations(self) -> list[str]:
        """The last place of every live item that has one (one row per item)."""
        return [r["last_location"] for r in self.conn.execute(
            "SELECT last_location FROM items WHERE archived=0 AND last_location IS NOT NULL").fetchall()]

    def item_ids(self) -> set[str]:
        return {r["id"] for r in self.conn.execute("SELECT id FROM items").fetchall()}

    # ── sightings / checks ──────────────────────────────────────────────────
    def _put_sighting(self, rec: dict, commit: str | None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO sightings(id, item, location, seen_at, doc, commit_sha)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (rec["id"], rec["item"], rec["location"], rec["seen_at"], json.dumps(rec), commit))

    def _put_check(self, rec: dict, commit: str | None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO checks(id, item, location, checked_at, doc, commit_sha)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (rec["id"], rec["item"], rec["location"], rec["checked_at"], json.dumps(rec), commit))

    def add_sightings(self, recs: list[dict], commit: str | None, items, head: str | None) -> None:
        with self.writing():
            for rec in recs:
                self._put_sighting(rec, commit)
            for doc, c, blob in items:
                self._put_item(doc, c, blob)
            self._set_head(head)

    def add_checks(self, recs: list[dict], commit: str | None, head: str | None) -> None:
        with self.writing():
            for rec in recs:
                self._put_check(rec, commit)
            self._set_head(head)

    def _with_commit(self, rows) -> list[dict]:
        out = []
        for r in rows:
            doc = json.loads(r["doc"])
            doc["commit"] = r["commit_sha"]
            out.append(doc)
        return out

    def sightings_for(self, item_id: str) -> list[dict]:
        """Live sightings, in the order they were recorded. seen_at strings share one offset per
        machine, but callers sort in Python anyway."""
        rows = self.conn.execute(f"SELECT * FROM sightings WHERE item=? AND {_live('sightings')} ORDER BY rowid",
                                 (item_id,)).fetchall()
        return self._with_commit(rows)

    def live_sightings_up_to(self, item_id: str, ord_: int) -> list[dict]:
        """Live sightings of an item added by a commit up to index position `ord_` (time travel)."""
        rows = self.conn.execute(
            "SELECT sightings.* FROM sightings JOIN commits c ON c.sha = sightings.commit_sha"
            f" WHERE sightings.item=? AND c.ord<=? AND {_live('sightings')} ORDER BY sightings.rowid",
            (item_id, int(ord_))).fetchall()
        return self._with_commit(rows)

    def checks_for(self, item_id: str) -> list[dict]:
        rows = self.conn.execute(f"SELECT * FROM checks WHERE item=? AND {_live('checks')} ORDER BY rowid",
                                 (item_id,)).fetchall()       # in the order recorded (spec 033's stops)
        return self._with_commit(rows)

    def live_checks(self) -> dict[str, list[dict]]:
        """Every live check, by item (spec 030: "not there" facts for many things in one query)."""
        out: dict[str, list[dict]] = {}
        for rec in self._with_commit(self.conn.execute(f"SELECT * FROM checks WHERE {_live('checks')}").fetchall()):
            out.setdefault(rec["item"], []).append(rec)
        return out

    def recent_locations(self) -> list[tuple[str, str]]:
        """(place, when last recorded) for every place a live sighting names, newest first (spec 029).
        Ordered by when the sighting was logged, not when it was seen; ties by the order written."""
        rows = self.conn.execute(
            "SELECT location, MAX(COALESCE(json_extract(doc, '$.recorded_at'), seen_at)) AS at, MAX(rowid) AS n"
            f" FROM sightings WHERE {_live('sightings')} GROUP BY location ORDER BY at DESC, n DESC").fetchall()
        return [(r["location"], r["at"]) for r in rows]

    def live_sightings(self) -> list[dict]:
        """Every live sighting, oldest first (spec 046's patterns read them all at once)."""
        return self._with_commit(self.conn.execute(
            f"SELECT * FROM sightings WHERE {_live('sightings')} ORDER BY seen_at, rowid").fetchall())

    def all_sightings(self) -> list[dict]:
        """Every sighting row, retracted ones included (the snapshot compares raw rows)."""
        return self._with_commit(self.conn.execute("SELECT * FROM sightings").fetchall())

    # ── uses (spec 016) and laundry (spec 017) ──────────────────────────────
    def _put_use(self, rec: dict, commit: str | None) -> None:
        from .util import local_day
        self.conn.execute(
            "INSERT OR REPLACE INTO uses(id, item, used_at, day, retracted, doc, commit_sha)"
            " VALUES (?, ?, ?, ?, 0, ?, ?)",
            (rec["id"], rec["item"], rec["used_at"], local_day(rec["used_at"]), json.dumps(rec), commit))

    def add_uses(self, recs: list[dict], commit: str | None) -> None:
        with self.writing():
            for rec in recs:
                self._put_use(rec, commit)
            self._set_head(commit)

    def _use_rows(self, rows) -> list[dict]:
        out = []
        for r in rows:
            doc = json.loads(r["doc"])
            doc.update(commit=r["commit_sha"], day=r["day"], retracted=bool(r["retracted"]))
            out.append(doc)
        return out

    def use(self, use_id: str) -> dict | None:
        rows = self.conn.execute("SELECT * FROM uses WHERE id=?", (use_id,)).fetchall()
        return self._use_rows(rows)[0] if rows else None

    def uses(self, item: str | None = None, day_from: str | None = None, day_to: str | None = None,
             include_retracted: bool = False) -> list[dict]:
        sql, args = "SELECT * FROM uses WHERE 1=1", []
        if item:
            sql += " AND item=?"; args.append(item)
        if day_from:
            sql += " AND day>=?"; args.append(day_from)
        if day_to:
            sql += " AND day<=?"; args.append(day_to)
        if not include_retracted:
            sql += " AND retracted=0"
        return self._use_rows(self.conn.execute(sql + " ORDER BY used_at", args).fetchall())

    def _put_wash(self, rec: dict, commit: str | None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO laundry(id, item, washed_at, doc, commit_sha) VALUES (?, ?, ?, ?, ?)",
            (rec["id"], rec["item"], rec["washed_at"], json.dumps(rec), commit))

    def add_washes(self, recs: list[dict], commit: str | None) -> None:
        with self.writing():
            for rec in recs:
                self._put_wash(rec, commit)
            self._set_head(commit)

    def washes(self, item: str | None = None, include_retracted: bool = False) -> list[dict]:
        sql, args = "SELECT * FROM laundry WHERE 1=1", []
        if item:
            sql += " AND item=?"; args.append(item)
        if not include_retracted:
            sql += f" AND {_live('laundry')}"
        return self._with_commit(self.conn.execute(sql + " ORDER BY washed_at", args).fetchall())

    # ── events (spec 021) ───────────────────────────────────────────────────
    def _put_event(self, rec: dict, commit: str | None) -> None:
        self.conn.execute("INSERT OR REPLACE INTO events(id, at, returns, doc, commit_sha) VALUES (?, ?, ?, ?, ?)",
                          (rec["id"], rec["at"], rec.get("returns"), json.dumps(rec), commit))

    def add_event(self, rec: dict, commit: str | None) -> None:
        with self.writing():
            self._put_event(rec, commit)
            self._set_head(commit)

    def event(self, event_id: str) -> dict | None:
        """The event, undone or not: History still shows an undone event's title. `retracted` says
        whether it was undone."""
        rows = self.conn.execute(
            f"SELECT *, NOT {_live('events')} AS gone FROM events WHERE id=?", (event_id,)).fetchall()
        if not rows:
            return None
        return self._with_commit(rows)[0] | {"retracted": bool(rows[0]["gone"])}

    def events(self, limit: int | None = None, include_retracted: bool = False) -> list[dict]:
        where = "" if include_retracted else f" WHERE {_live('events')}"
        sql = f"SELECT * FROM events{where} ORDER BY at DESC, id DESC" + (f" LIMIT {int(limit)}" if limit else "")
        return self._with_commit(self.conn.execute(sql).fetchall())

    def returned_by(self, event_id: str) -> str | None:
        """The live way back from this event, if there is one."""
        row = self.conn.execute(f"SELECT id FROM events WHERE returns=? AND {_live('events')}",
                                (event_id,)).fetchone()
        return row["id"] if row else None

    # ── searches (spec 033): one record per finished lost-mode search ──────
    def _put_search(self, rec: dict, commit: str | None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO searches(id, item, session, started_at, ended_at, result, doc, commit_sha)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (rec["id"], rec["item"], rec["session"], rec["started_at"], rec["ended_at"], rec["result"], json.dumps(rec),
             commit))

    def add_search(self, rec: dict, commit: str | None) -> None:
        with self.writing():
            self._put_search(rec, commit)
            self._set_head(commit)

    def searches(self, item: str | None = None, include_retracted: bool = False) -> list[dict]:
        """Finished searches, oldest first; undone ones only with `include_retracted`."""
        sql, args = "SELECT * FROM searches WHERE 1=1", []
        if item:
            sql += " AND item=?"; args.append(item)
        if not include_retracted:
            sql += f" AND {_live('searches')}"
        return self._with_commit(self.conn.execute(sql + " ORDER BY ended_at, id", args).fetchall())

    def search_for_session(self, session: str) -> dict | None:
        """The live record that finished this session, if any."""
        rows = self.conn.execute(f"SELECT * FROM searches WHERE session=? AND {_live('searches')} ORDER BY ended_at DESC",
                                 (session,)).fetchall()
        return self._with_commit(rows)[0] if rows else None

    # ── loans (spec 034): a loan record, and a close record when it comes back ──
    def _put_loan(self, rec: dict, commit: str | None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO loans(id, item, person, direction, at, due, closes, doc, commit_sha)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (rec["id"], rec["item"], rec.get("person"), rec.get("direction"), rec["at"], rec.get("due"),
             rec.get("closes"), json.dumps(rec), commit))

    def add_loans(self, recs: list[dict], commit: str | None) -> None:
        """Loan and close records of a commit whose sightings and item files are already projected."""
        with self.writing():
            for rec in recs:
                self._put_loan(rec, commit)
            self._set_head(commit)

    _LOAN_SQL = (
        "SELECT l.*, (SELECT c.at FROM loans c WHERE c.closes = l.id AND NOT EXISTS"
        " (SELECT 1 FROM retractions r WHERE r.retracts = c.id) ORDER BY c.at LIMIT 1) AS closed_at,"
        " (SELECT c.commit_sha FROM loans c WHERE c.closes = l.id AND NOT EXISTS"
        " (SELECT 1 FROM retractions r WHERE r.retracts = c.id) ORDER BY c.at LIMIT 1) AS closed_by"
        f" FROM loans l WHERE l.closes IS NULL AND {_live('l')}")

    def _loan_rows(self, rows) -> list[dict]:
        out = []
        for r in rows:
            doc = json.loads(r["doc"])
            doc.update(commit=r["commit_sha"], closed_at=r["closed_at"], closed_by=r["closed_by"])
            out.append(doc)
        return out

    def loans(self, item: str | None = None, open_only: bool = False) -> list[dict]:
        """Live loans (not close records), oldest first, each with `closed_at` (null while open) and the commit
        that closed it. A close record that was undone doesn't count, so the loan is open again."""
        sql, args = self._LOAN_SQL, []
        if item:
            sql += " AND l.item=?"; args.append(item)
        rows = self._loan_rows(self.conn.execute(sql + " ORDER BY l.at, l.id", args).fetchall())
        return [r for r in rows if not r["closed_at"]] if open_only else rows

    def loan(self, loan_id: str) -> dict | None:
        rows = self._loan_rows(self.conn.execute(self._LOAN_SQL + " AND l.id=?", (loan_id,)).fetchall())
        return rows[0] if rows else None

    def open_loans_by_item(self) -> dict[str, dict]:
        """{item: its open loan} for every thing on loan (one query, for lists of things)."""
        return {r["item"]: r for r in self.loans(open_only=True)}

    def all_loans(self) -> list[dict]:
        """Every loan and close record, retracted ones included (the snapshot compares raw rows)."""
        return self._with_commit(self.conn.execute("SELECT * FROM loans").fetchall())

    # ── retractions (spec 028) ──────────────────────────────────────────────
    def _put_retraction(self, log: str, rec: dict, commit: str | None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO retractions(id, retracts, log, item, recorded_at, commit_sha)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (rec["id"], rec["retracts"], log, rec.get("item"), rec.get("recorded_at"), commit))
        if log == "uses":
            self.conn.execute("UPDATE uses SET retracted=1 WHERE id=?", (rec["retracts"],))

    def add_retractions(self, recs: list[tuple[str, dict]], commit: str | None, items, head: str | None) -> None:
        """`recs`: (log, retraction record); `items`: rewritten item rows, as for `put_items`."""
        with self.writing():
            for log, rec in recs:
                self._put_retraction(log, rec, commit)
            for doc, c, blob in items:
                self._put_item(doc, c, blob)
            self._set_head(head)

    LOG_TABLES = {"sightings": "sightings", "checks": "checks", "uses": "uses", "laundry": "laundry",
                  "events": "events", "searches": "searches", "loans": "loans"}

    def records_of(self, commit: str) -> list[dict]:
        """Every record a commit added to the logs, each with `log` and `retracted`."""
        out = []
        for log, table in self.LOG_TABLES.items():
            rows = self.conn.execute(
                f"SELECT *, NOT {_live(table)} AS gone FROM {table} WHERE commit_sha=? ORDER BY rowid",
                (commit,)).fetchall()
            for r in rows:
                doc = json.loads(r["doc"])
                out.append(doc | {"log": log, "retracted": bool(r["gone"])})
        return out

    def undo_state(self, shas: list[str]) -> dict[str, dict]:
        """{sha: {"records": records it added to the logs, "live": how many of them aren't retracted,
        "undone_by": the undo's sha}} for a page of commits, in two queries."""
        if not shas:
            return {}
        shas = list(dict.fromkeys(shas))
        out = {s: {"records": 0, "live": 0, "undone_by": None} for s in shas}
        marks = ",".join("?" * len(shas))
        parts = " UNION ALL ".join(
            f"SELECT commit_sha, {_live(t)} AS live FROM {t} WHERE commit_sha IN ({marks})"
            for t in self.LOG_TABLES.values())
        for r in self.conn.execute(
                f"SELECT commit_sha, COUNT(*) AS n, SUM(live) AS live FROM ({parts}) GROUP BY commit_sha",
                shas * len(self.LOG_TABLES)).fetchall():
            out[r["commit_sha"]].update(records=r["n"], live=r["live"])
        for r in self.conn.execute(f"SELECT sha, undoes FROM commits WHERE undoes IN ({marks})", list(shas)).fetchall():
            out[r["undoes"]]["undone_by"] = r["sha"]
        return out

    def record(self, log: str, rid: str) -> dict | None:
        """One log record by id, retracted or not."""
        table = self.LOG_TABLES.get(log)
        if not table:
            return None
        row = self.conn.execute(f"SELECT doc FROM {table} WHERE id=?", (rid,)).fetchone()
        return json.loads(row["doc"]) if row else None

    def retractions(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM retractions ORDER BY id").fetchall()]

    # ── op ids: a change sent twice is saved once (spec 060) ─────────────────
    def _put_op(self, rec: dict, commit: str | None) -> None:
        self.conn.execute("INSERT OR IGNORE INTO ops(id, what, commit_sha, items) VALUES (?, ?, ?, ?)",
                          (rec["id"], rec.get("what"), commit, json.dumps(rec.get("items") or [])))

    def add_op(self, op_id: str, what: str, commit: str, items: list[str]) -> None:
        with self.writing():
            self._put_op({"id": op_id, "what": what, "items": items}, commit)

    def op(self, op_id: str) -> dict | None:
        row = self.conn.execute("SELECT what, commit_sha, items FROM ops WHERE id=?", (op_id,)).fetchone()
        return {"what": row["what"], "commit": row["commit_sha"], "items": json.loads(row["items"] or "[]")} if row else None

    def commits_since(self, sha: str) -> list[dict] | None:
        """The files each commit after `sha` changed, oldest first. None: that commit isn't known (any more)."""
        row = self.conn.execute("SELECT ord FROM commits WHERE sha=?", (sha,)).fetchone()
        if row is None:
            return None
        return [{"sha": r["sha"], "files": json.loads(r["files"])} for r in self.conn.execute(
            "SELECT sha, files FROM commits WHERE ord > ? ORDER BY ord", (row["ord"],)).fetchall()]

    # ── the commit index (spec 020) ─────────────────────────────────────────
    def _put_commit(self, row: dict, ord_: int | None = None) -> None:
        from .util import local_day
        from .util import parse_dt
        if ord_ is None:
            ord_ = self.conn.execute("SELECT COALESCE(MAX(ord), -1) + 1 AS n FROM commits").fetchone()["n"]
        happened = row.get("happened_at") or row["at"]
        local = parse_dt(happened).astimezone()
        self.conn.execute(
            "INSERT OR REPLACE INTO commits(sha, ord, at, day, kind, subject, body, event, items, places, files,"
            " undoes, via, by_actor, happened_at, weekday, hour, routine, returns, moves)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (row["sha"], ord_, row["at"], local_day(row["at"]), row["kind"], row["subject"], row["body"],
             row["event"], json.dumps(row["items"]), json.dumps(row["places"]), json.dumps(row["files"]),
             row.get("undoes"), row.get("via"), row.get("by"), happened, local.weekday(), local.hour,
             row.get("routine"), row.get("returns"), json.dumps(row.get("moves") or [])))

    def add_commit(self, row: dict) -> None:
        with self.writing():
            if not self.conn.execute("SELECT 1 FROM commits WHERE sha=?", (row["sha"],)).fetchone():
                self._put_commit(row)

    @staticmethod
    def _commit_row(r) -> dict:
        return {"sha": r["sha"], "ord": r["ord"], "at": r["at"], "day": r["day"], "kind": r["kind"],
                "subject": r["subject"], "body": r["body"], "event": r["event"], "items": json.loads(r["items"]),
                "places": json.loads(r["places"]), "files": json.loads(r["files"]), "undoes": r["undoes"],
                "via": r["via"], "by": r["by_actor"], "happened_at": r["happened_at"], "weekday": r["weekday"], "hour": r["hour"],
                "routine": r["routine"], "returns": r["returns"], "moves": json.loads(r["moves"] or "[]")}

    def commits_via(self, refs: list[str]) -> dict[str, str]:
        """{via: sha} for the commits whose `Via:` trailer is one of `refs` (spec 046: journal lines already in)."""
        if not refs:
            return {}
        rows = self.conn.execute(f"SELECT via, sha FROM commits WHERE via IN ({','.join('?' * len(refs))})",
                                 list(refs)).fetchall()
        return {r["via"]: r["sha"] for r in rows}

    def commit(self, sha: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM commits WHERE sha=? OR sha LIKE ?", (sha, f"{sha}%")).fetchone()
        return self._commit_row(row) if row else None

    def commits(self, kinds=None, item=None, place=None, event=None, q=None, day=None, before=None,
                limit=50, places_any=None, weekday=None, routine=None, via=None, by=None) -> list[dict]:
        sql, args = "SELECT * FROM commits WHERE 1=1", []
        if weekday is not None:
            sql += " AND weekday=?"; args.append(int(weekday))
        if routine:
            sql += " AND routine=?"; args.append(routine)
        if via == "any":
            sql += " AND via IS NOT NULL AND via != ''"
        elif via:
            sql += " AND (via = ? OR via LIKE ?)"; args += [via, f"{via} %"]
        if by:
            sql += " AND by_actor = ?"; args.append(by)
        if places_any:
            sql += (" AND EXISTS (SELECT 1 FROM json_each(commits.places) WHERE value IN"
                    f" ({','.join('?' * len(places_any))}))")
            args += list(places_any)
        if kinds:
            sql += f" AND kind IN ({','.join('?' * len(kinds))})"; args += list(kinds)
        if item:
            sql += " AND EXISTS (SELECT 1 FROM json_each(commits.items) WHERE value=?)"; args.append(item)
        if place:
            sql += " AND EXISTS (SELECT 1 FROM json_each(commits.places) WHERE value=?)"; args.append(place)
        if event:
            sql += " AND event=?"; args.append(event)
        if q:
            sql += " AND (subject LIKE ? OR body LIKE ?)"; args += [f"%{q}%", f"%{q}%"]
        if day:
            sql += " AND day=?"; args.append(day)
        if before is not None:
            sql += " AND ord<?"; args.append(int(before))
        sql += " ORDER BY ord DESC LIMIT ?"
        args.append(int(limit))
        return [self._commit_row(r) for r in self.conn.execute(sql, args).fetchall()]

    def first_day(self) -> str | None:
        """The local day of the earliest change (a backdated history can start before the repo's first commit)."""
        row = self.conn.execute("SELECT MIN(day) AS d FROM commits").fetchone()
        return row["d"] if row else None

    def all_commits(self) -> list[dict]:
        """Every commit in the index, oldest first (spec 049's mining log)."""
        return [self._commit_row(r) for r in self.conn.execute("SELECT * FROM commits ORDER BY ord").fetchall()]

    def commit_counts(self, day_from: str | None = None) -> list[dict]:
        sql, args = "SELECT day, kind, COUNT(*) AS n FROM commits", []
        if day_from:
            sql += " WHERE day>=?"; args.append(day_from)
        return [dict(r) for r in self.conn.execute(sql + " GROUP BY day, kind ORDER BY day", args).fetchall()]

    def count(self, table: str) -> int:
        return self.conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]

    def snapshot(self) -> dict:
        """Everything that must survive a rebuild unchanged (used by SC-003-05)."""
        return {
            "categories": self.get_list("categories"),
            "locations": self.get_list("locations"),
            "items": {i["id"]: i for i in self.items(include_archived=True)},
            "sightings": sorted((s["id"], s["commit"]) for s in self.all_sightings()),
            "checks": sorted((r["id"], r["commit_sha"], json.loads(r["doc"]).get("session")) for r in
                             self.conn.execute("SELECT id, commit_sha, doc FROM checks").fetchall()),
            "uses": sorted((u["id"], u["commit"], u["retracted"]) for u in
                           self.uses(include_retracted=True)),
            "laundry": sorted((w["id"], w["commit"]) for w in self.washes(include_retracted=True)),
            "outfits": self.get_list("outfits"),
            "lists": self.get_list("lists"),
            "routines": self.get_list("routines"),
            "events": sorted((e["id"], e["commit"]) for e in self.events(include_retracted=True)),
            # the whole record (spec 033): its stops and times feed the learnt search costs
            "searches": sorted((x["id"], x["commit"], json.dumps(x, sort_keys=True))
                               for x in self.searches(include_retracted=True)),
            # spec 034: loan and close records, whole (who, which way, when it's due, where it came from)
            "loans": sorted((x["id"], x["commit"], json.dumps(x, sort_keys=True)) for x in self.all_loans()),
            "retractions": [(r["id"], r["retracts"], r["log"], r["item"], r["commit_sha"]) for r in self.retractions()],
            "commits": [(c["sha"], c["ord"], c["kind"], c["event"], tuple(c["items"]), tuple(c["places"]), c["undoes"],
                         c["via"], c["happened_at"], c["weekday"], c["hour"], c["routine"], c["returns"],
                         json.dumps(c["moves"], sort_keys=True), c["by"])
                        for c in self.commits(limit=1_000_000)],
            "ops": [tuple(r) for r in self.conn.execute("SELECT id, what, commit_sha FROM ops ORDER BY id").fetchall()],
        }

    def forget_head(self) -> None:
        """SQLite misses something: whoever looks next catches it up from git."""
        with self.writing():
            self.conn.execute("DELETE FROM meta WHERE key='head'")

    def _set_head(self, head: str | None) -> None:
        if head:
            self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('head', ?)", (head,))
