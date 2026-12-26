"""One save gate (spec 055): every save, from any program, takes both locks before it reads anything.

The programs here are real, separate processes on one data folder. No mocks of git, SQLite or the locks."""
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from lastseen import worldrepo
from lastseen.service import World
from lastseen.worldrepo import WorldRepo, WorldWriteError

from .conftest import build_room, git

sc = pytest.mark.scenario
BACKEND = Path(__file__).resolve().parents[1]


def program(*args: str, **kwargs) -> subprocess.Popen:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [str(BACKEND), os.environ.get("PYTHONPATH")])),
           "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    return subprocess.Popen([sys.executable, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", env=env, cwd=BACKEND, **kwargs)


def worker(data: Path, steps: list, **plan) -> subprocess.Popen:
    """A separate program that has opened `data` and is about to do `steps` (see save_worker.py)."""
    p = program("-m", "tests.save_worker", str(data), json.dumps({"steps": steps, **plan}))
    first = p.stdout.readline()
    assert first.strip() == "READY", first + p.stderr.read()
    return p


def answers(p: subprocess.Popen, code: int = 0) -> list[dict]:
    out, err = p.communicate(timeout=120)
    assert p.returncode == code, err
    return json.loads(out) if code == 0 else []


def wait_for(path: Path) -> None:
    end = time.monotonic() + 30
    while not path.exists():
        assert time.monotonic() < end, f"{path.name} never came"
        time.sleep(0.01)


def sound(world: World) -> None:
    """What must hold after any mix of saves: a clean tree at HEAD, SQLite the same as a rebuild, no lock left."""
    world.sync_if_stale()
    assert git(world, "status", "--porcelain").strip() == ""
    assert world.store.head() == world.repo.head()
    before = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == before
    left = [p.name for p in (world.repo.root / ".git").rglob("*.lock") if p.name != "lastseen.lock"]
    assert left == [] and not (world.repo.root / ".git" / "lastseen.saving").exists()


@pytest.fixture
def home(world):
    """A small home in `world.data_dir`, which the other programs open too."""
    ids = build_room(world)
    world.create_item({"name": "Wallet", "category": "accessories", "location": ids["shelf"]})
    world.create_item({"name": "Keys", "category": "accessories", "location": ids["bag"]})
    yield world, ids
    world.store.close()


# ── nothing is lost ─────────────────────────────────────────────────────────

BOX = {"x": 0, "y": 0, "w": 4, "d": 3, "h": 2.5, "z": 0}
# (what the slow program does, where it is held after reading, what the other one saves meanwhile)
LOST = {
    "two new rooms": (["create_location", [{"name": "Attic", "kind": "room"}]], ["_unique", 1],
                      ["create_location", [{"name": "Cellar", "kind": "room"}]]),
    "several places, and a room": (["create_places", [[{"name": "Attic", "kind": "room"}]]], ["_unique", 1],
                                   ["create_location", [{"name": "Cellar", "kind": "room"}]]),
    "the plan, and a room": (["save_plan", [{"room-1": BOX}]], ["_validate_plan", 1],
                             ["create_location", [{"name": "Cellar", "kind": "room"}]]),
    "a note, and a move": (["update_item", ["wallet", {"notes": "brown"}]], ["_item", 1],
                           ["record_sighting", [{"item": "wallet", "location": "bag"}]]),
    "a home, and a note": (["set_homes", [["wallet"], "bag"]], ["_item", 1],
                           ["update_item", ["wallet", {"notes": "brown"}]]),
    "stock, and a note": (["adjust_stock", ["wallet", {"quantity": 3}]], ["_item", 1],
                          ["update_item", ["wallet", {"notes": "brown"}]]),
}


def facts(world: World) -> dict:
    wallet = world.store.item("wallet")
    return {"rooms": {l["name"] for l in world.locations.values() if l["kind"] == "room"},
            "drawn": bool(world.locations["room-1"].get("geometry")), "notes": wallet["notes"],
            "at": wallet["last_seen"]["location"], "home": wallet["home"],
            "stock": (wallet.get("inventory") or {}).get("quantity")}


@sc("SC-055-01")
@pytest.mark.parametrize("case", LOST)
def test_two_programs_saving_at_once_keep_both_changes(home, tmp_path, case):
    world, _ = home
    slow, held, quick = LOST[case]
    before = facts(world)
    one = worker(world.data_dir, [slow], pause=[*held, str(tmp_path)])
    two = worker(world.data_dir, [quick], start=str(tmp_path / "read"))   # it saves while the first is held
    second = answers(two)
    (tmp_path / "go").write_text("")
    first = answers(one)
    assert first[0]["ok"] and second[0]["ok"]
    world.sync_if_stale()
    after = facts(world)
    changed = {k for k in after if after[k] != before[k]}
    rooms = after["rooms"] - before["rooms"]
    assert (len(changed) if "rooms" not in changed else len(changed) - 1 + len(rooms)) == 2, (before, after)
    sound(world)
