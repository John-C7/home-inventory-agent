"""Locator v1: "where is it likely to be now?" (spec 005).

Pure functions with no I/O, so the model is easy to test and easy to replace. This is the file
the learner is meant to rewrite (spec 010 adds photo coverage as negative evidence).

    b(z) = a·1[z = last] + (1 − a)·h(z)          a = exp(−Δt / κ)
    b    ← (1 − ε)·b + ε·1[z = elsewhere]         residual for "not anywhere I track"
    b(z) ← b(z)·(1 − r)  for each later check at z or an ancestor of z
    normalise; search order = argsort p(z) / cost(z)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Iterable

from .util import hours_between, parse_dt

HALF_LIFE_DAYS = 14.0
SAME_BUCKET_BOOST = 1.5
BETA = 0.1
EPSILON = 0.03
MIN_P = 0.01
MAX_PLACES = 6
ELSEWHERE = "elsewhere"


@dataclass(frozen=True)
class Observation:
    location: str
    at: datetime


def bucket(dt: datetime) -> int:
    """0 night (00–06), 1 morning (06–12), 2 afternoon (12–18), 3 evening (18–24)."""
    return dt.astimezone().hour // 6


def likely(
    *,
    last: Observation | None,
    sightings: Iterable[Observation],
    checks: Iterable[Observation],
    stickiness_hours: float,
    search_recall: float,
    ancestors: Callable[[str], list[str]],
    now: datetime,
) -> dict[str, float]:
    """Return {location: probability}, summing to 1. Empty if the item was never seen."""
    if last is None:
        return {}
    sightings = list(sightings)
    places: list[str] = []
    for s in sightings:
        if s.location not in places:
            places.append(s.location)
    if last.location not in places:
        places.append(last.location)
    if ELSEWHERE not in places:
        places.append(ELSEWHERE)

    # 1–2. how much to trust the last sighting
    dt = max(0.0, hours_between(last.at, now))
    a = math.exp(-dt / max(stickiness_hours, 0.1))

    # 3. habit prior: recency-weighted, time-of-day aware sighting counts
    now_bucket = bucket(now)
    weights = dict.fromkeys(places, 0.0)
    for s in sightings:
        age_days = max(0.0, hours_between(s.at, now)) / 24
        w = 0.5 ** (age_days / HALF_LIFE_DAYS)
        if bucket(s.at) == now_bucket:
            w *= SAME_BUCKET_BOOST
        weights[s.location] += w
    total = sum(weights.values())
    habit = {z: (weights[z] + BETA) / (total + BETA * len(places)) for z in places}

    # 4–5. blend, plus a residual for "somewhere untracked"
    belief = {z: a * (1.0 if z == last.location else 0.0) + (1 - a) * habit[z] for z in places}
    belief = {z: (1 - EPSILON) * p + (EPSILON if z == ELSEWHERE else 0.0) for z, p in belief.items()}

    # 6. negative evidence from "checked, not there" after the last sighting
    for c in checks:
        if c.at <= last.at:
            continue
        for z in places:
            if c.location in ancestors(z):
                belief[z] *= 1 - search_recall

    # 7. normalise
    s = sum(belief.values())
    if s <= 0:
        return {ELSEWHERE: 1.0}
    return {z: p / s for z, p in belief.items()}


def top(belief: dict[str, float]) -> list[tuple[str, float]]:
    ranked = sorted(belief.items(), key=lambda kv: (-kv[1], kv[0]))
    return [(z, p) for z, p in ranked if p >= MIN_P][:MAX_PLACES]


def search_order(ranked: list[tuple[str, float]], cost: Callable[[str], float]) -> list[str]:
    """Best places to look first: highest probability per second of searching."""
    return [z for z, p in sorted(ranked, key=lambda kv: -kv[1] / max(cost(kv[0]), 1.0))]


def observations(records: Iterable[dict], key: str) -> list[Observation]:
    return [Observation(r["location"], parse_dt(r[key])) for r in records]
