"""SC-040-29: git can be set up to make SHA-256 repositories, whose commit ids are 64 characters long."""
import pytest

from .conftest import app_client, build_room, git
from lastseen.api import create_app
from lastseen.service import World

sc = pytest.mark.scenario


@pytest.fixture
def sha256(monkeypatch):
    monkeypatch.setenv("GIT_DEFAULT_HASH", "sha256")


@sc("SC-040-29")
def test_history_and_undo_work_with_long_commit_ids(sha256, tmp_path):
    app = create_app(tmp_path / "d", web_dist=tmp_path / "none")
    world, c = app.state.world, app_client(app)
    ids = build_room(world)
    c.post("/api/items", json={"name": "Keys", "location": ids["shelf"]})
    moved = c.post("/api/sightings", json={"item": "keys", "location": ids["bag"]}).json()["commit"]
    assert len(moved) == 64 and world.store.count("commits") == int(git(world, "rev-list", "--count", "HEAD"))
    assert c.get(f"/api/commits/{moved}").json()["items"]
    assert c.get(f"/api/versions/{moved}/diff", params={"path": "items/keys.yaml"}).status_code == 200
    assert c.post(f"/api/commits/{moved}/undo").status_code == 201
    assert world.store.item("keys")["last_seen"]["location"] == ids["shelf"]
    before = world.store.snapshot()
    world.rebuild()
    assert world.store.snapshot() == before
    world.store.close()


@sc("SC-040-29")
def test_another_programs_commit_is_caught_up_without_a_rebuild(sha256, tmp_path, monkeypatch):
    one, two = World(tmp_path / "d"), World(tmp_path / "d")
    before = one.repo.head()
    build_room(one)
    one.store.set_meta("head", before)                      # these commits reached git and not SQLite
    monkeypatch.setattr(two, "rebuild", lambda: pytest.fail("it had to rebuild"))
    assert two.sync_if_stale()
    assert "Room 1" in {x["name"] for x in two.locations.values()}
    for w in (one, two):
        w.store.close()


@sc("SC-040-29")
def test_an_index_that_missed_commits_is_rebuilt_once(sha256, tmp_path):
    w = World(tmp_path / "d")
    build_room(w)
    with w.store.writing():                                 # as the last version left it
        w.store.conn.execute("DELETE FROM commits WHERE ord > 1")
        w.store.conn.execute("UPDATE meta SET value='11' WHERE key='schema'")
    w.store.close()
    again = World(tmp_path / "d")
    assert again.store.count("commits") == int(git(again, "rev-list", "--count", "HEAD"))
    again.store.close()
