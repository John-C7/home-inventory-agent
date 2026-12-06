"""Spec 005: locator v1. Mostly pure-function tests, so the maths is easy to change safely."""
from datetime import datetime, timedelta

import pytest

from lastseen import locator
from lastseen.locator import Observation as Obs

from .conftest import build_room

sc = pytest.mark.scenario

T0 = datetime(2026, 10, 1, 8, 0).astimezone()
FLAT = {"desk-top": ["desk-top", "desk", "room"], "desk": ["desk", "room"],
        "bowl": ["bowl", "hall"], "bag": ["bag"], "sofa": ["sofa", "living"],
        "elsewhere": ["elsewhere"]}


def run(last, sightings, checks=(), stick=24.0, recall=0.85, at=T0):
    return locator.likely(last=last, sightings=sightings, checks=list(checks), stickiness_hours=stick,
                          search_recall=recall, ancestors=lambda z: FLAT.get(z, [z]), now=at)


@sc("SC-005-01")
def test_just_seen_means_probably_still_there():
    last = Obs("desk-top", T0 - timedelta(minutes=5))
    history = [Obs("bag", T0 - timedelta(days=3)), Obs("sofa", T0 - timedelta(days=2)), last]
    assert run(last, history)["desk-top"] >= 0.9


@sc("SC-005-02")
def test_confidence_decays_toward_habits():
    # keys: usually on the desk (mornings), last seen at the key bowl this morning
    history = [Obs("desk", T0 - timedelta(days=d)) for d in range(1, 8)]
    last = Obs("bowl", T0)
    history.append(last)
    p = [run(last, history, stick=12, at=T0 + timedelta(hours=h)) for h in (1, 12, 72)]
    assert p[0]["bowl"] > p[1]["bowl"] > p[2]["bowl"]
    assert p[0]["desk"] < p[1]["desk"] < p[2]["desk"]
    assert p[2]["desk"] > p[2]["bowl"]


@sc("SC-005-03")
def test_checked_not_there_lowers_that_place():
    last = Obs("bag", T0 - timedelta(hours=2))
    history = [Obs("sofa", T0 - timedelta(days=2)), Obs("desk-top", T0 - timedelta(days=1)), last]
    before = run(last, history)
    after = run(last, history, checks=[Obs("bag", T0 - timedelta(hours=1))], recall=0.85)
    b = before["bag"]
    assert after["bag"] == pytest.approx(b * 0.15 / (b * 0.15 + (1 - b)))
    assert all(after[z] > before[z] for z in before if z != "bag")


def test_checks_before_the_last_sighting_are_ignored():
    last = Obs("bag", T0 - timedelta(hours=2))
    history = [Obs("sofa", T0 - timedelta(days=2)), last]
    stale_check = [Obs("bag", T0 - timedelta(hours=3))]
    assert run(last, history, checks=stale_check) == run(last, history)


@sc("SC-005-04")
def test_checking_a_zone_covers_its_spots():
    last = Obs("desk-top", T0 - timedelta(hours=3))
    history = [Obs("sofa", T0 - timedelta(days=1)), last]
    before = run(last, history)
    after = run(last, history, checks=[Obs("desk", T0 - timedelta(hours=1))])
    assert after["desk-top"] < before["desk-top"]


@sc("SC-005-05")
def test_there_is_always_an_elsewhere():
    last = Obs("desk-top", T0)
    assert run(last, [last])["elsewhere"] > 0


@sc("SC-005-06")
def test_search_order_uses_cost():
    ranked = [("far", 0.4), ("near", 0.3)]
    assert locator.search_order(ranked, {"far": 120, "near": 10}.get) == ["near", "far"]


@sc("SC-005-07")
def test_never_seen(world):
    build_room(world)
    world.create_item({"name": "Gym card"})
    detail = world.item_detail("gym-card")
    assert (detail["status"], detail["likely"], detail["search_order"]) == ("never_seen", [], [])


def test_probabilities_sum_to_one_through_the_service(sample):
    detail = sample.item_detail("airpods-pro")
    belief = locator.likely(
        last=Obs(detail["last_seen"]["location"], datetime.fromisoformat(detail["last_seen"]["at"])),
        sightings=locator.observations(sample.store.sightings_for("airpods-pro"), "seen_at"),
        checks=locator.observations(sample.store.checks_for("airpods-pro"), "checked_at"),
        stickiness_hours=24, search_recall=0.75, ancestors=sample.ancestors,
        now=datetime.now().astimezone())
    assert sum(belief.values()) == pytest.approx(1.0)
