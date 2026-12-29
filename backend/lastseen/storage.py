"""Looking after the data folder: packing, archiving, cleaning up photos, and what it all takes (specs 050, 056, 057).

Everything slow here runs as a job (`jobs.py`), one at a time, so none of these can pull files away from another.
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

from .errors import DomainError
from .photos import blob_files, is_recent, remove_if_old, remove_leftovers
from .proc import time_limit
from .util import now
from .worldrepo import WorldBusyError, WorldWriteError, size_of

AFTER_SQUASH_S = 600


class StorageMixin:
    def storage_stats(self) -> dict:
        """Git repo compactness, SQLite projection size, photo blobs, and live cache telemetry."""
        self.sync_if_stale()
        db_path = self.data_dir / "lastseen.db"
        blobs = blob_files(self.blobs)
        return {
            "git": self.repo.storage_stats(),
            "db_bytes": db_path.stat().st_size if db_path.exists() else 0,
            "blob_count": len(blobs),
            "blob_bytes": sum(map(size_of, blobs)),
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
        return {"head": head, "warmed_queries": warmed_queries, "cache": self.cache.stats(head)}

    def compact_storage(self) -> dict:
        """Pack git's loose objects and build its commit-graph (ADR-0020). Saves go on meanwhile (ADR-0029)."""
        result = self.repo.compact()
        if self.cache.query_freq or self.cache.item_freq:
            try:
                self.save_cache_stats()
            except OSError:
                pass
        return result | {"storage": self.storage_stats()}

    def archive_history(self, out_path: Path | None = None, squash: bool = False) -> dict:
        """Create a lossless git bundle of full history, and optionally squash `data/world` to a single
        snapshot commit while keeping every file verbatim and rebuilding SQLite. Saves go on while the bundle is written.
        Only the squash itself holds the save gate."""
        self.sync_if_stale()
        head = self.repo.head()
        if not head:
            raise DomainError(409, "empty_world", "World repo has no commits yet.")
        if out_path is None:
            stamp = now().strftime("%Y%m%dT%H%M%S")
            out_path = self.data_dir / "archives" / f"world-{stamp}-{head[:7]}.bundle"

        @contextmanager
        def gate():
            with self.saving():
                yield
                with time_limit(AFTER_SQUASH_S):        # the history is squashed, so this has to follow, however late it is
                    self.rebuild()
        try:
            res = self.repo.archive_history(Path(out_path), squash=squash, gate=gate)
        except WorldWriteError as exc:
            if isinstance(exc, WorldBusyError):
                raise
            raise DomainError(422, "archive_failed", str(exc)) from None
        with time_limit(AFTER_SQUASH_S):
            return res | {"storage": self.storage_stats()}

    def prune_orphan_blobs(self, dry_run: bool = True) -> dict:
        """Find (and optionally delete) photo blobs in `data/blobs/` no longer referenced by `data/world`.
        One uploaded in the last day is left alone: it may be waiting to be saved (spec 056). Looking holds nobody up. Only
        when there is something to delete does it look again inside the save gate, so no photo goes that a save just used."""
        found = self._orphans(delete=False)
        if not dry_run:
            if found["orphan_count"]:
                with self.saving():
                    found = self._orphans(delete=True)
            remove_leftovers(self.blobs)
            remove_leftovers(self.data_dir / "config")
        return {"dry_run": dry_run} | found

    def _orphans(self, delete: bool) -> dict:
        from .backup import referenced_blobs
        referenced = referenced_blobs(self.repo.root)
        orphans: list[dict] = []
        recent = 0
        for path in blob_files(self.blobs):
            if path.stem in referenced:
                continue
            try:
                size = path.stat().st_size
                if is_recent(path) or (delete and not remove_if_old(self.blobs, path)):
                    recent += 1
                    continue
            except OSError:
                continue                            # gone, or open in another program: the next clean-up gets it
            orphans.append({"sha": path.stem, "bytes": size})
        return {"referenced_count": len(referenced), "orphan_count": len(orphans), "recent_count": recent,
                "reclaimed_bytes": sum(o["bytes"] for o in orphans), "orphans": orphans}
