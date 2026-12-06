"""Search scoring (spec 004): typed words → ranked items.

Each item is a set of weighted token fields. Every query token is matched once against the whole
vocabulary (exact / prefix / fuzzy), then each item takes its best field per token. At household
scale this is fast enough without an index.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from rapidfuzz import fuzz, process

from .util import fold, parse_dt, stem, tokens

STOP_WORDS = {"where", "is", "my", "the", "a", "an", "did", "i", "leave", "put", "find", "lost",
              "have", "has", "at", "in", "on", "of", "it", "whats", "what", "s",
              "are", "was", "were", "do", "does"}                     # spec 030: "where are my keys"

# Spec 030: a category's own name ("chargers") is a strong hint; a keyword it lists ("allen key" under
# Tools) is a weak one, so the two are separate fields.
WEIGHTS = {
    "name": 3.0, "brand": 2.5, "aliases": 2.5, "model": 2.0, "category": 2.0, "keywords": 1.5,
    "tags": 1.5, "color": 1.0, "location": 0.8, "notes": 0.5,
}
MAX_WEIGHT = max(WEIGHTS.values())
MIN_COVERAGE = 0.5
MIN_SCORE = 0.25
FUZZY_CUTOFF = 80
# A result needs at least this share of the best result's score (spec 030): "keys" finds House keys and
# Car key fob (1.0) but not the screwdriver set (0.5, its category lists "allen key").
SEARCH_RELATIVE_CUTOFF = 0.6


@dataclass
class Entry:
    item_id: str
    fields: dict[str, set[str]]
    last_at: str | None = None
    name: str = ""


@dataclass
class Hit:
    item_id: str
    score: float
    matched: list[str] = field(default_factory=list)
    # the share of the query's words it matched: below 1 it's a partial match (spec 030), not the answer
    coverage: float = 1.0


def query_tokens(q: str) -> list[str]:
    raw = tokens(q)
    kept = [t for t in raw if t not in STOP_WORDS and (len(t) >= 2 or t.isdigit())]
    return kept or raw


def token_match(q: str, t: str) -> float:
    if q == t or stem(q) == stem(t):
        return 1.0
    if len(q) >= 3 and t.startswith(q):
        return 0.9
    r = fuzz.ratio(q, t)
    return r / 100 * 0.85 if r >= FUZZY_CUTOFF else 0.0


def make_entry(item_id: str, display_name: str, last_at: str | None, **fields: list[str] | str) -> Entry:
    toks: dict[str, set[str]] = {}
    for key, value in fields.items():
        text = " ".join(value) if isinstance(value, (list, tuple, set)) else (value or "")
        toks[key] = set(fold(text).split())
    return Entry(item_id, toks, last_at, display_name)


def score(entries: list[Entry], q: str, limit: int = 20) -> tuple[list[str], list[Hit]]:
    qt = query_tokens(q)
    if not qt:
        return qt, []
    vocab = set().union(*(f for e in entries for f in e.fields.values())) if entries else set()
    match = {q_: {t: m for t in vocab if (m := token_match(q_, t)) > 0} for q_ in qt}

    hits: list[Hit] = []
    for e in entries:
        total, matched_tokens, fields_hit = 0.0, 0, []
        for q_ in qt:
            best, best_field = 0.0, None
            for fname, ftoks in e.fields.items():
                w = WEIGHTS.get(fname, 0.5)
                m = max((match[q_].get(t, 0.0) for t in ftoks), default=0.0)
                if w * m > best:
                    best, best_field = w * m, fname
            if best_field:
                matched_tokens += 1
                total += best
                if best_field not in fields_hit:
                    fields_hit.append(best_field)
        coverage = matched_tokens / len(qt)
        s = min(1.0, total / (MAX_WEIGHT * len(qt)))
        if coverage >= MIN_COVERAGE and s >= MIN_SCORE:
            hits.append(Hit(e.item_id, round(s, 3), fields_hit, round(coverage, 3)))

    order = {e.item_id: e for e in entries}
    hits.sort(key=lambda h: (-h.score, _neg_time(order[h.item_id].last_at), order[h.item_id].name))
    if hits:
        floor = hits[0].score * SEARCH_RELATIVE_CUTOFF
        hits = [h for h in hits if h.score >= floor - 1e-9]
    return qt, hits[:limit]


def _neg_time(at: str | None) -> float:
    return -parse_dt(at).timestamp() if at else float("inf")


# ── place questions (spec 030): "things in the bag", "what's on the desk", "wardrobe" ──────────────
PLACE_PREPS = ("in", "on", "inside", "at", "under", "within")
# Words before the preposition that only make it a question: "what's", "things", "show me everything".
PLACE_LEAD = {"what", "whats", "s", "is", "are", "was", "were", "things", "thing", "stuff", "everything",
              "anything", "all", "show", "me", "list", "there", "which", "do", "i", "have", "got", "my",
              "the", "of", "else", "items", "tell"}
ARTICLES = {"the", "my", "your", "our", "a", "an", "of"}
NEVER_PLACES = {"home", "elsewhere"}                  # the whole home and "Somewhere else" aren't answers
NEVER_NAMES = {"home", "elsewhere", "somewhere else"}
PLACE_CUTOFF = 85                                     # a place named in a question
BARE_CUTOFF = 90                                      # a query that is only a place's name
KIND_RANK = {"room": 0, "zone": 1, "virtual": 1, "spot": 2}


@dataclass
class PlaceQuery:
    place: str
    residual: list[str]
    bare: bool
    score: float = 100.0


def _plain(text: str) -> str:
    return " ".join(t for t in tokens(text) if t not in ARTICLES)


def place_names(place: dict) -> list[str]:
    """How a place can be said: its name, its phrase without the preposition ("In your bag" → "bag"),
    and "<name> <parent>" ("top shelf desk", "counter kitchen"). Folded, without articles."""
    out = [place.get("name") or ""]
    phrase = fold(place.get("phrase") or "")
    first = phrase.split(" ", 1)
    if len(first) == 2 and first[0] in PLACE_PREPS:
        phrase = first[1]
    out.append(phrase)
    if place.get("parent"):
        out.append(f"{place.get('name') or ''} {place['parent']}")
    names = []
    for n in out:
        plain = _plain(n)
        if plain and plain not in names:
            names.append(plain)
    return names


def _best_place(text: str, places: list[dict], bare: bool) -> tuple[str, float] | None:
    best, best_key = None, None
    for p in places:
        if p["id"] in NEVER_PLACES or p.get("kind") == "home" or fold(p.get("name") or "") in NEVER_NAMES:
            continue
        for name in place_names(p):
            sort = fuzz.token_sort_ratio(text, name)
            if bare:
                if sort < BARE_CUTOFF:
                    continue
                full = sort
            else:
                full = max(sort, fuzz.token_set_ratio(text, name))
                if full < PLACE_CUTOFF:
                    continue
            # The fuller match wins ("kitchen counter" is the Counter, not the Kitchen), then the place with
            # more things in it, then the bigger place.
            key = (sort, full, p.get("count") or 0, -KIND_RANK.get(p.get("kind"), 3), p["id"])
            if best_key is None or key > best_key:
                best, best_key = (p["id"], float(full)), key
    return best


def place_query(q: str, places: list[dict]) -> PlaceQuery | None:
    """A question about a place, or None. `places`: `{id, name, kind, phrase, parent (its parent's name),
    count}` each. "things in the bag" → Bag with nothing left; "chargers in the bag" → Bag with ["chargers"];
    "desk" (a query that is a place's name) → Desk, `bare`. "where are my keys", "plug in adapter" and
    "what's at home" are not place questions. Pure."""
    toks = tokens(q)
    if not toks:
        return None
    text = " ".join(t for t in toks if t not in ARTICLES)
    if text and not any(t in PLACE_PREPS for t in toks[:1]):
        hit = _best_place(text, places, bare=True)
        if hit:
            return PlaceQuery(hit[0], [], True, hit[1])
    for i, t in enumerate(toks):
        if t not in PLACE_PREPS:
            continue
        rest = " ".join(x for x in toks[i + 1:] if x not in ARTICLES)
        if not rest:
            continue
        hit = _best_place(rest, places, bare=False)
        if hit:
            residual = [x for x in toks[:i] if x not in PLACE_LEAD and x not in STOP_WORDS
                        and (len(x) >= 2 or x.isdigit())]
            return PlaceQuery(hit[0], residual, False, hit[1])
    return None


DUPLICATE_CUTOFF = 90
DUPLICATE_BLOCK = 500


def near_duplicates(names: list[str], cutoff: float = DUPLICATE_CUTOFF) -> list[tuple[int, int, float]]:
    """Pairs (a, b, similarity) with a < b whose lower-cased names score `token_sort_ratio ≥ cutoff`,
    in the order a pair-by-pair loop would find them (Organise, B-14). One vectorised `cdist` call
    instead of n²/2 Python calls: 2,000 names take well under a second. Rows go in blocks of
    `DUPLICATE_BLOCK`, so memory stays at block × n scores (about 40 MB for 10,000 things) instead of n²."""
    if len(names) < 2:
        return []
    low = [n.lower() for n in names]
    out: list[tuple[int, int, float]] = []
    for start in range(0, len(low), DUPLICATE_BLOCK):
        scores = process.cdist(low[start:start + DUPLICATE_BLOCK], low, scorer=fuzz.token_sort_ratio,
                               score_cutoff=cutoff, dtype=np.float64, workers=-1)
        # Only pairs with b > a; row-major order is the loop's order.
        a_idx, b_idx = np.nonzero(np.triu(scores >= cutoff, k=start + 1))
        out += [(start + int(a), int(b), float(scores[a, b])) for a, b in zip(a_idx, b_idx)]
    return out
