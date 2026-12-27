"""The one path every save takes (spec 055, ADR-0027).

The API server, the MCP server and the command line are separate programs on one data folder. A save by any of them:

1. takes this program's lock, then the lock all programs share, always in that order;
2. sets aside what a save that died halfway left behind, and catches up with the commits made since;
3. reads, checks and commits;
4. copies to SQLite, all of it or none of it.

Everything a save reads is read after step 2, so what it checked is still true when it commits. A method that saves is marked
`@saves`. One that forgets is refused by `WorldRepo.transaction`, so it can't lose anything quietly.

Nothing slow belongs inside: no network, no picture work.
"""
from __future__ import annotations

import logging
import threading
import time
from contextlib import contextmanager
from functools import wraps
from typing import Iterator

from . import worldrepo
from .util import now
from .worldrepo import WorldBusyError

log = logging.getLogger("lastseen")


def saves(method):
    """This method of `World` saves something, so all of it runs inside the gate, its reads and checks too."""
    @wraps(method)
    def gated(self, *args, **kwargs):
        with self.saving():
            return method(self, *args, **kwargs)
    return gated


class SaveGateMixin:
    _gate_owner: int | None = None      # the thread that is saving
    _behind = False                     # git has a commit that the SQLite copy didn't get

    @contextmanager
    def saving(self) -> Iterator[None]:
        """The gate. A save that calls another save is already inside it."""
        limit = worldrepo._FILE_LOCK_TIMEOUT_S          # one limit for both locks, however many saves queue here
        deadline = time.monotonic() + limit
        if not self._lock.acquire(timeout=limit):
            raise WorldBusyError()
        try:
            if self._gate_owner is not None:            # `_lock` is held, so it's this thread
                yield
                return
            with self.repo.file_lock(max(0.0, deadline - time.monotonic())):
                self._set_aside_interrupted()
                self.sync_if_stale()
                self._gate_owner, self._behind = threading.get_ident(), False
                try:
                    with self.store.writing():
                        yield
                        if self._behind:                # until the rebuild is done, SQLite mustn't say it's up to date
                            self.store.forget_head()
                finally:
                    self._gate_owner = None
                if self._behind:
                    self.rebuild()
        finally:
            self._lock.release()

    def _in_gate(self) -> bool:
        return self._gate_owner == threading.get_ident()

    def _set_aside_interrupted(self, starting: bool = False) -> None:
        """A program that stops between writing files and committing them leaves them in the working tree, and the next
        commit of the same file would quietly take them along (B-06). Copy them out of the world repo to
        data/recovered/<time>/ and reset the tree to HEAD (SC-040-09, SC-055-04). Both locks are held, so no program is
        in the middle of a save. Costs one look at a file, unless a save was cut off."""
        if not starting and not self.repo.interrupted():
            return
        dest = self.data_dir / "recovered" / now().strftime("%Y%m%dT%H%M%S")
        saved = self.repo.recover_dirty(dest)
        if saved:
            log.warning("lastseen: %d uncommitted file(s) in the world repo were moved to %s and the "
                        "tree was reset to its last commit", len(saved), dest)

    def _index_commit(self, sha: str, parent: str | None = None) -> None:
        """Add a new commit to the commit index (spec 020). Never fails a write: the index is a projection. If this
        commit can't be indexed, or doesn't follow the one SQLite is at (someone ran git by hand in between), SQLite
        isn't marked up to date over the gap: it's rebuilt from git when the save ends (SC-055-03)."""
        try:
            if self._in_gate() and parent != self.store.head():
                self._behind = True
            for row in self.repo.describe(sha):
                self.store.add_commit(row)
        except Exception:  # noqa: BLE001
            self._behind = True
