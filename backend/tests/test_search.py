"""Spec 004: search."""
import random
import time

import pytest

from lastseen import search
from lastseen.util import human_time, parse_dt

from .conftest import git

sc = pytest.mark.scenario


def ids(result) -> list[str]:
    return [r["item"]["id"] for r in result["results"]]


@sc("SC-004-01")
def test_brand_and_kind_answer_in_one_line(sample):
    res = sample.search("Steve madden watch")
    top = res["results"][0]
    assert top["item"]["id"] == "steve-madden-watch"
    assert top["answer"].startswith("Location: Top shelf of the desk, Room 1 · Last seen: ")
    assert human_time(parse_dt(top["last_seen"]["at"])) in top["answer"]
    latest = git(sample, "log", "-1", "--format=%H", "--", "items/steve-madden-watch.yaml").strip()
    assert top["version"]["commit"] == latest
    assert top["answer"].endswith(f"Version {latest[:7]}")


@sc("SC-004-02")
def test_typos_still_work(sample):
    assert ids(sample.search("steve maddn wach"))[0] == "steve-madden-watch"


@sc("SC-004-03")
def test_sentences_work(sample):
    assert ids(sample.search("where is my passport"))[0] == "passport"


@sc("SC-004-04")
def test_category_query_finds_everything_in_it(sample):
    res = sample.search("chargers")
    assert res["results"]
    assert {r["item"]["category"] for r in res["results"]} == {"chargers-cables"}
    in_category = {i["id"] for i in sample.list_items(category="chargers-cables")}
    assert set(ids(res)) == in_category


@sc("SC-004-05")
def test_place_query_finds_what_is_there(sample):
    # Since spec 030 a place name answers with a place card (SC-030-01): what's there, newest first.
    res = sample.search("desk")
    assert res["place"]["id"] == "room-1-desk" and res["place"]["items"]
    for row in res["place"]["items"]:
        assert "Desk" in sample.location_path(row["location"])
    # Results are things whose own words match "desk", not every thing that's merely on it.
    assert all(r["matched"] != ["location"] for r in res["results"])


@sc("SC-004-06")
def test_no_match_is_empty_not_an_error(sample):
    res = sample.search("zzzz qqqq")
    assert res["results"] == []
    assert isinstance(res["suggestions"], list)


@sc("SC-004-07")
def test_previous_and_likely_are_included(sample):
    top = sample.search("steve madden watch")["results"][0]
    assert [p["phrase"] for p in top["previous"][:3]] == [
        "Top of the nightstand, Room 1", "Middle shelf of the cabinet, Bathroom",
        "Top of the nightstand, Room 1"]
    assert sum(l["p"] for l in top["likely"]) == pytest.approx(1.0, abs=0.02)  # ≥1% cut-off


@sc("SC-004-08")
def test_aliases_match(sample):
    top = sample.search("my wristwatch")["results"][0]
    assert top["item"]["id"] == "steve-madden-watch"
    assert "aliases" in top["matched"]


@sc("SC-004-09")
def test_fast_enough_without_an_index():
    rng = random.Random(7)
    words = [f"w{n}" for n in range(3000)] + ["watch", "charger", "steve", "madden", "desk"]
    entries = [
        search.make_entry(f"item-{i}", f"item {i}", None,
                          name=" ".join(rng.sample(words, 3)), brand=rng.choice(words),
                          category=rng.sample(words, 4), location=rng.sample(words, 3),
                          tags=rng.sample(words, 2))
        for i in range(2000)
    ]
    start = time.perf_counter()
    search.score(entries, "steve madden watch")
    assert time.perf_counter() - start < 0.15


def test_query_tokens_drop_stop_words():
    assert search.query_tokens("Where is my Steve-Madden watch?") == ["steve", "madden", "watch"]
    assert search.query_tokens("where is it") == ["where", "is", "it"]  # nothing left → raw tokens
