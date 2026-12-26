"""What `test_save_gate.py` runs as separate programs: `python -m tests.save_worker DATA PLAN`.

PLAN is JSON: `steps`, each `[method, [arguments]]` called on a `World`, and optionally
- `pause`: `[method, n, folder]`: the nth time that method returns, write `folder/read` and wait for `folder/go`, for at
  most `PAUSE_S`. It holds the program between reading and committing, where a change used to get lost.
- `die`: where to stop as if the power went: "files" (written, not committed), "half-line" (a log line cut off), "index"
  (git killed while it held its index lock), "commit" (committed, SQLite not written) or "copy" (SQLite half written).
- `start`: a file to wait for, so several programs start at the same moment.
Prints one JSON line with each step's answer, or the error's code.
"""
from __future__ import annotations

import inspect
import json
import os
import sys
import time
from pathlib import Path

from lastseen.errors import DomainError
from lastseen.service import World
from lastseen.store import Store
from lastseen.worldrepo import Transaction, WorldRepo

PAUSE_S = 1.5
KILLED = 9


def wait_for(path: Path, seconds: float) -> None:
    end = time.monotonic() + seconds
    while not path.exists() and time.monotonic() < end:
        time.sleep(0.01)


def pause_after(method: str, nth: int, folder: Path) -> None:
    real, calls = getattr(World, method), [0]

    def paused(*args, **kwargs):
        out = real(*args, **kwargs)
        calls[0] += 1
        if calls[0] == nth:
            (folder / "read").write_text("")
            wait_for(folder / "go", PAUSE_S)
        return out
    static = isinstance(inspect.getattr_static(World, method), staticmethod)
    setattr(World, method, staticmethod(paused) if static else paused)


def die_at(world: World, where: str) -> None:
    git = WorldRepo.git

    def stop_in_git(self, *args, **kwargs):
        if args[0] == "add" and where in ("files", "half-line", "index"):
            if where == "half-line":
                log = max((self.root / "sightings").rglob("*.jsonl"), key=lambda p: p.stat().st_mtime_ns)
                log.write_bytes(log.read_bytes()[:-20])
            if where == "index":
                (self.root / ".git" / "index.lock").write_text("")
            os._exit(KILLED)
        return git(self, *args, **kwargs)

    WorldRepo.git = stop_in_git
    if where == "commit":
        world.repo.on_commit = lambda *_: os._exit(KILLED)
    if where == "copy":
        Store.add_loans = lambda self, *a, **k: os._exit(KILLED)


def main() -> None:
    data, plan = Path(sys.argv[1]), json.loads(sys.argv[2])
    world = World(data)
    if plan.get("pause"):
        method, nth, folder = plan["pause"]
        pause_after(method, nth, Path(folder))
    if plan.get("die"):
        die_at(world, plan["die"])
    print("READY", flush=True)
    if plan.get("start"):
        wait_for(Path(plan["start"]), 30)
    out = []
    for method, args in plan["steps"]:
        try:
            result = getattr(world, method)(*args)
            out.append({"ok": True, "id": (result or {}).get("id"), "commit": (result or {}).get("commit")})
        except DomainError as exc:
            out.append({"ok": False, "error": exc.code})
    print(json.dumps(out), flush=True)
    world.store.close()


if __name__ == "__main__":
    main()
