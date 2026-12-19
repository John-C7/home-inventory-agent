"""In-memory HEAD-keyed hot state, query LRU, and LFU item-access cache (spec 050, ADR-0020).

Purely in-memory: never writes files into `data/` during reads so backups and read-only checks
(`SC-035-09`) remain untouched. State entries automatically invalidate whenever `HEAD` changes.
"""
from __future__ import annotations

import copy
import json
import threading
from collections import Counter, OrderedDict
from pathlib import Path
from typing import Any, Callable


class WorldCache:
    """Thread-safe multi-tier cache keyed by the world repo's `HEAD` commit sha."""

    def __init__(self, max_queries: int = 256) -> None:
        self._lock = threading.RLock()
        self.max_queries = max_queries
        self.head: str | None = None
        self._state: dict[str, Any] = {}
        self._queries: OrderedDict[tuple[str | None, int, str, int], dict[str, Any]] = OrderedDict()
        self.hits: int = 0
        self.misses: int = 0
        self.query_freq: Counter[str] = Counter()
        self.item_freq: Counter[str] = Counter()

    def _sync_head(self, head: str | None) -> None:
        if head != self.head:
            self._state.clear()
            self._queries.clear()
            self.head = head

    def invalidate(self, head: str | None = None) -> None:
        with self._lock:
            self._state.clear()
            self._queries.clear()
            self.head = head

    def get_state(self, head: str | None, key: str, loader: Callable[[], Any]) -> Any:
        with self._lock:
            self._sync_head(head)
            if key in self._state:
                self.hits += 1
                return self._state[key]
            self.misses += 1
        value = loader()
        with self._lock:
            self._sync_head(head)
            self._state[key] = value
            return value

    def get_query(
        self,
        head: str | None,
        bucket: int,
        query_norm: str,
        limit: int,
        loader: Callable[[], dict[str, Any]],
        record_freq: bool = True,
    ) -> dict[str, Any]:
        key = (head, bucket, query_norm, limit)
        with self._lock:
            self._sync_head(head)
            if record_freq and query_norm:
                self.query_freq[query_norm] += 1
            if key in self._queries:
                self._queries.move_to_end(key)
                self.hits += 1
                return copy.deepcopy(self._queries[key])
            self.misses += 1
        result = loader()
        with self._lock:
            self._sync_head(head)
            self._queries[key] = copy.deepcopy(result)
            self._queries.move_to_end(key)
            while len(self._queries) > self.max_queries:
                self._queries.popitem(last=False)
            return result

    def record_item_access(self, item_id: str, weight: int = 1) -> None:
        if not item_id:
            return
        with self._lock:
            self.item_freq[item_id] += weight

    def top_accessed_items(self, limit: int = 20) -> list[tuple[str, int]]:
        with self._lock:
            return self.item_freq.most_common(limit)

    def top_queries(self, limit: int = 8) -> list[tuple[str, int]]:
        with self._lock:
            return self.query_freq.most_common(limit)

    def export_frequencies(self, max_entries: int = 250) -> dict[str, Any]:
        """Snapshot LFU counters for optional persistence across restarts."""
        with self._lock:
            return {
                "version": 1,
                "query_freq": dict(self.query_freq.most_common(max_entries)),
                "item_freq": dict(self.item_freq.most_common(max_entries)),
            }

    def load_frequencies(self, payload: dict[str, Any]) -> None:
        """Restore LFU counters from a persisted snapshot (additive/idempotent)."""
        if not isinstance(payload, dict):
            return
        with self._lock:
            for q, n in (payload.get("query_freq") or {}).items():
                if isinstance(q, str) and q and isinstance(n, int) and n > 0:
                    self.query_freq[q] = max(self.query_freq[q], n)
            for iid, n in (payload.get("item_freq") or {}).items():
                if isinstance(iid, str) and iid and isinstance(n, int) and n > 0:
                    self.item_freq[iid] = max(self.item_freq[iid], n)

    def save_to_file(self, path: Path, max_entries: int = 250) -> dict[str, Any]:
        """Atomically persist LFU counters to `path` (called explicitly, never during GET reads)."""
        path = Path(path)
        data = self.export_frequencies(max_entries=max_entries)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        tmp.replace(path)
        return data

    def load_from_file(self, path: Path) -> bool:
        """Read-only load of persisted LFU counters on boot. Returns True if loaded."""
        path = Path(path)
        if not path.is_file():
            return False
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        self.load_frequencies(payload)
        return True

    def stats(self, head: str | None) -> dict[str, Any]:
        with self._lock:
            self._sync_head(head)
            total = self.hits + self.misses
            return {
                "head": head,
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate": round(self.hits / total, 3) if total else 0.0,
                "cached_states": sorted(self._state.keys()),
                "cached_queries": len(self._queries),
                "max_queries": self.max_queries,
                "top_queries": [{"query": q, "count": n} for q, n in self.query_freq.most_common(8)],
                "tracked_items": len(self.item_freq),
            }
