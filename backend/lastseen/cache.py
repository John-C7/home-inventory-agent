"""In-memory HEAD-keyed hot state, query LRU, and LFU item-access cache (spec 050, ADR-0020).

Purely in-memory: never writes files into `data/` during reads so backups and read-only checks
(`SC-035-09`) remain untouched. State entries automatically invalidate whenever `HEAD` changes.
"""
from __future__ import annotations

import copy
import threading
from collections import Counter, OrderedDict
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
    ) -> dict[str, Any]:
        key = (head, bucket, query_norm, limit)
        with self._lock:
            self._sync_head(head)
            if query_norm:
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
            }
