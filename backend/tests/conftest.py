import os
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lastseen.api import create_app
from lastseen.seed import seed
from lastseen.service import World

# The test client talks to the app as "testserver". lastseen only answers loopback names plus
# LASTSEEN_ALLOWED_HOSTS (SC-040-19), so the tests allow that one name the same way an owner would
# allow their tailnet name. Writes need the app's header (SC-040-18), which the clients send.
os.environ["LASTSEEN_ALLOWED_HOSTS"] = ",".join(
    filter(None, [os.environ.get("LASTSEEN_ALLOWED_HOSTS"), "testserver"]))
APP_HEADERS = {"X-Lastseen": "1"}
# Seeding the sample home makes enough loose objects for `git gc --auto`, which by default detaches and repacks in the
# background: copying the template while it runs fails with missing pack files. In tests it runs in the foreground.
_n = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
os.environ.update({"GIT_CONFIG_COUNT": str(_n + 1), f"GIT_CONFIG_KEY_{_n}": "gc.autoDetach",
                   f"GIT_CONFIG_VALUE_{_n}": "false"})


def app_client(app, **kwargs) -> TestClient:
    """A client on this computer that sends what the dashboard sends. Another name would have to be paired (spec 054)."""
    return TestClient(app, base_url="http://127.0.0.1", headers=APP_HEADERS, **kwargs)


@pytest.fixture(scope="session")
def sample_template(tmp_path_factory) -> Path:
    """Seed the sample home once (it's ~90 commits), then copy it for each test."""
    root = tmp_path_factory.mktemp("sample-template")
    world = World(root)
    seed(world)
    world.store.conn.close()
    return root


@pytest.fixture
def world(tmp_path) -> World:
    """A fresh, empty world: default taxonomy, Home and Elsewhere only."""
    return World(tmp_path / "data")


@pytest.fixture
def sample(tmp_path, sample_template) -> World:
    dst = tmp_path / "sample"
    shutil.copytree(sample_template, dst)
    return World(dst)


@pytest.fixture
def client(tmp_path, sample_template) -> TestClient:
    dst = tmp_path / "api"
    shutil.copytree(sample_template, dst)
    return app_client(create_app(dst, web_dist=tmp_path / "no-dist"))


@pytest.fixture
def empty_client(tmp_path) -> TestClient:
    return app_client(create_app(tmp_path / "empty", web_dist=tmp_path / "no-dist"))


def build_room(world: World) -> dict:
    """Room 1 → Desk (Top shelf) + Nightstand (Top), plus a Bag. Returns ids by short name."""
    room = world.create_location({"name": "Room 1", "kind": "room", "parent": "home"})["id"]
    desk = world.create_location({"name": "Desk", "kind": "zone", "parent": room})["id"]
    shelf = world.create_location({"name": "Top shelf", "kind": "spot", "parent": desk})["id"]
    night = world.create_location({"name": "Nightstand", "kind": "zone", "parent": room})["id"]
    ntop = world.create_location({"name": "Top", "kind": "spot", "parent": night})["id"]
    bag = world.create_location({"name": "Bag", "kind": "virtual", "parent": "home",
                                 "phrase": "In your bag"})["id"]
    return {"room": room, "desk": desk, "shelf": shelf, "night": night, "ntop": ntop, "bag": bag}


def git(world: World, *args: str) -> str:
    return world.repo.git(*args)
