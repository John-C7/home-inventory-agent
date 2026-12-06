"""Patterns (spec 046): what a few weeks of history say about your habits. Pure: records in, plain dicts out.

lastseen already records every move as a sighting, every outing as an event (`events/`, one commit each) and every
"not there" as a check. Read together over a few weeks, they answer the questions an assistant gets asked:

- **Your week**: which activity happens on which weekday, how often and around when ("Gym on Mon, Wed, Fri ~18:15").
- **Activities → things**: what each activity (a routine, or events with the same title) takes, and how reliably
  ("Gym takes the water bottle 6 of 6 times").
- **Things → places**: where each thing usually is, where it tends to be at each part of the day, and where it lands
  when it comes back from being out ("after trips the bottle goes by the kettle").
- **Things → things**: what moves together in the same change ("wallet and keys, 4 of 5 times").

Every pattern carries its evidence (`n` of `of`) so a reader can judge it, and nothing is said on fewer than
`MIN_SUPPORT` cases. Times are local to `tz`. Place names come in as a {place id: phrase} map, so this module never
reads the world itself (like `locator.py`).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from statistics import median

from .util import parse_dt

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_NAMES = ("Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays")
# (name, first hour, last hour + 1). Night wraps around midnight.
DAYPARTS = (("night", 0, 5), ("morning", 5, 12), ("afternoon", 12, 17), ("evening", 17, 22), ("night", 22, 24))
MIN_SUPPORT = 2               # never call two-in-a-row of anything less a habit
USUAL_SHARE = 0.5             # "usually": at least half the time
WEEKDAY_SHARE = 0.4           # an activity is "usual" on a weekday it happened on at least 40% of those weekdays
READY_DAYS = 7                # a week of history before patterns are worth exporting
READY_ACTIVE_DAYS = 4
READY_OUTINGS = 6             # fewer than this and "your week" can't show yet: the summary says so
CO_MOVE_WINDOW = timedelta(minutes=2)


@dataclass
class History:
    """Live records only (retracted ones already left out), as the store returns them."""
    items: list[dict]                      # id, name, last_seen
    places: dict[str, dict]                # id → {name, kind, parent}
    phrases: dict[str, str]                # id → "Drawer 1 of the desk, Room 1"
    sightings: list[dict]                  # item, location, seen_at, event?, commit?
    events: list[dict]                     # id, at, title, kind, place, routine?, moves[{item, from, to}], returns?
    checks: list[dict] = field(default_factory=list)
    uses: list[dict] = field(default_factory=list)
    routines: dict[str, dict] = field(default_factory=dict)    # id → {name, kind, place}
    now: datetime | None = None
    tz: tzinfo | None = None


def _local(h: History, value) -> datetime:
    t = parse_dt(value)
    return t.astimezone(h.tz) if h.tz else t.astimezone()


def daypart(t: datetime) -> str:
    return next(name for name, a, b in DAYPARTS if a <= t.hour < b)


def hhmm(minutes: float) -> str:
    m = int(round(minutes)) % (24 * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


def _round5(minutes: float) -> float:
    return 5 * round(minutes / 5)


def _minutes(t: datetime) -> int:
    return t.hour * 60 + t.minute


def _quantile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def _window(mins: list[int]) -> list[str] | None:
    """The middle half of the times, rounded to 5 minutes: ["18:10", "18:25"]; None for fewer than 3, or no spread."""
    if len(mins) < 3:
        return None
    lo, hi = hhmm(_round5(_quantile(mins, 0.25))), hhmm(_round5(_quantile(mins, 0.75)))
    return None if lo == hi else [lo, hi]


def duration_words(minutes: float) -> str:
    m = int(round(minutes))
    if m < 60:
        return f"{m} min"
    h, r = divmod(m, 60)
    if h >= 24:
        d, h = divmod(h, 24)
        return f"{d} d {h} h" if h else f"{d} d"
    return f"{h} h {r:02d} min" if r else f"{h} h"


def _is_away(h: History, lid: str | None) -> bool:
    """Out of the house: a virtual place (bag, car, office) other than "Somewhere else", or with a person."""
    loc = h.places.get(lid or "")
    return bool(loc) and loc["kind"] in ("virtual", "person") and lid != "elsewhere"


def _is_carried(h: History, lid: str | None) -> bool:
    """A bag or a car goes with you: it isn't somewhere you go. Known from its phrase ("In your bag")."""
    loc = h.places.get(lid or "")
    return bool(loc) and loc["kind"] == "virtual" and (loc.get("phrase") or "").lower().startswith("in ")


# ── coverage ───────────────────────────────────────────────────────────────────
def coverage(h: History) -> dict:
    """How much history there is, and whether it is enough for patterns (a week, on at least 4 days)."""
    stamps = ([s["seen_at"] for s in h.sightings] + [e["at"] for e in h.events]
              + [c["checked_at"] for c in h.checks] + [u["used_at"] for u in h.uses])
    if not stamps:
        return {"first": None, "last": None, "span_days": 0, "active_days": 0, "sightings": 0, "outings": 0,
                "checks": 0, "uses": 0, "ready": False, "days_to_go": READY_DAYS,
                "summary": "No history yet: log where things are for about a week, then export."}
    times = sorted(_local(h, s) for s in stamps)
    now = (h.now or times[-1]).astimezone(times[0].tzinfo)
    span = max(1, (now.date() - times[0].date()).days + 1)
    active = len({t.date() for t in times})
    outings = sum(1 for e in h.events if not e.get("returns"))
    ready = span >= READY_DAYS and active >= READY_ACTIVE_DAYS
    to_go = 0 if ready else max(READY_DAYS - span, READY_ACTIVE_DAYS - active, 1)
    summary = (f"{span} days of history ({active} with changes), {len(h.sightings)} sightings and {outings} outings."
               + (" Enough for patterns." if ready else
                  f" Patterns get useful after about {to_go} more day{'s' if to_go != 1 else ''} of use."))
    if ready and outings < READY_OUTINGS:
        summary += (" Your week needs more outings: log or run one each time you go out (the gym, the office) "
                    "and lastseen learns which days and what you take.")
    return {"first": times[0].isoformat(), "last": times[-1].isoformat(), "span_days": span, "active_days": active,
            "sightings": len(h.sightings), "outings": outings, "checks": len(h.checks), "uses": len(h.uses),
            "ready": ready, "days_to_go": to_go, "summary": summary}


def _weekday_counts(first: date, last: date) -> Counter:
    """How many Mondays, Tuesdays, … the history covers, from its first day to its last, both included."""
    out: Counter = Counter()
    d = first
    while d <= last:
        out[d.weekday()] += 1
        d += timedelta(days=1)
    return out


# ── activities ─────────────────────────────────────────────────────────────────
def _activity_key(h: History, ev: dict) -> tuple[str, str]:
    """(key, display name): a routine's runs are one activity whatever their titles; other events group by title."""
    rid = ev.get("routine")
    if rid and rid in h.routines:
        return f"routine:{rid}", h.routines[rid]["name"]
    title = " ".join(str(ev.get("title") or "Outing").split())
    return f"title:{title.lower()}", title


def activities(h: History) -> list[dict]:
    """One row per activity seen at least once: how often, on which weekdays, around when, for how long, and what it
    takes. Ways back ("Back from Gym") are not activities; they give each outing its length."""
    outings = [e for e in h.events if not e.get("returns")]
    back_at = {e["returns"]: _local(h, e["at"]) for e in h.events if e.get("returns")}
    cov = coverage(h)
    first = _local(h, cov["first"]).date() if cov["first"] else None
    last = (h.now.astimezone(h.tz) if h.now else _local(h, cov["last"])).date() if cov["last"] else None
    weekdays_seen = _weekday_counts(first, last) if first and last else Counter()
    groups: dict[str, list[dict]] = defaultdict(list)
    names: dict[str, str] = {}
    for ev in outings:
        key, name = _activity_key(h, ev)
        groups[key].append(ev)
        names.setdefault(key, name)
    out = []
    for key, runs in groups.items():
        runs.sort(key=lambda e: _local(h, e["at"]))
        times = [_local(h, e["at"]) for e in runs]
        mins = sorted(_minutes(t) for t in times)
        by_day = Counter(t.weekday() for t in times)
        usual_days = [WEEKDAYS[w] for w in range(7)
                      if by_day[w] >= MIN_SUPPORT and by_day[w] / max(1, weekdays_seen[w]) >= WEEKDAY_SHARE]
        lengths = [(back_at[e["id"]] - _local(h, e["at"])).total_seconds() / 60 for e in runs
                   if e["id"] in back_at and back_at[e["id"]] > _local(h, e["at"])]
        places = Counter(e.get("place") for e in runs if e.get("place"))
        place = places.most_common(1)[0][0] if places else None
        taken = Counter(i for e in runs for i in {m["item"] for m in e.get("moves") or []})
        takes = [{"item": i, "n": n, "of": len(runs), "share": round(n / len(runs), 2)}
                 for i, n in sorted(taken.items(), key=lambda kv: (-kv[1], kv[0]))
                 if n >= min(MIN_SUPPORT, len(runs)) and n / len(runs) >= USUAL_SHARE]
        kinds = Counter(e.get("kind") or "other" for e in runs)
        out.append({
            "key": key, "name": names[key], "routine": key.split(":", 1)[1] if key.startswith("routine:") else None,
            "kind": kinds.most_common(1)[0][0], "place": place, "place_phrase": h.phrases.get(place or "", None),
            "runs": len(runs), "first": times[0].isoformat(), "last": times[-1].isoformat(),
            "by_weekday": {WEEKDAYS[w]: by_day[w] for w in range(7) if by_day[w]},
            "usual_days": usual_days,
            "usual_time": hhmm(_round5(median(mins))) if mins else None,
            "time_window": _window(mins),
            "typical_minutes": round(median(lengths)) if lengths else None,
            "takes": takes,
        })
    out.sort(key=lambda a: (-a["runs"], a["name"].lower()))
    return out


def week(h: History, acts: list[dict]) -> dict[str, list[dict]]:
    """For each weekday, the activities that happen on it often enough to expect (see `WEEKDAY_SHARE`), likeliest
    first: {"Mon": [{"activity", "n", "of", "p", "time"}]}. `of` is how many Mondays the history covers."""
    cov = coverage(h)
    if not cov["first"]:
        return {d: [] for d in WEEKDAYS}
    first = _local(h, cov["first"]).date()
    last = (h.now.astimezone(h.tz) if h.now else _local(h, cov["last"])).date()
    seen = _weekday_counts(first, last)
    outings = [e for e in h.events if not e.get("returns")]
    out: dict[str, list[dict]] = {d: [] for d in WEEKDAYS}
    by_key = {a["key"]: a for a in acts}
    per: dict[tuple[str, int], list[datetime]] = defaultdict(list)
    for ev in outings:
        key, _ = _activity_key(h, ev)
        t = _local(h, ev["at"])
        per[(key, t.weekday())].append(t)
    for (key, w), times in per.items():
        days = len({t.date() for t in times})
        p = days / max(1, seen[w])
        if days >= MIN_SUPPORT and p >= WEEKDAY_SHARE:
            mins = sorted(_minutes(t) for t in times)
            out[WEEKDAYS[w]].append({"activity": by_key[key]["name"], "key": key, "n": days, "of": seen[w],
                                     "p": round(min(1.0, p), 2), "time": hhmm(_round5(median(mins)))})
    for d in out:
        out[d].sort(key=lambda r: (-r["p"], r["time"]))
    return out


# ── things ─────────────────────────────────────────────────────────────────────
def _co_moves(h: History) -> dict[str, Counter]:
    """{item: Counter(other item: times they moved together)}: two sightings move together when they land in the same
    place within `CO_MOVE_WINDOW` of each other, in the same change (an event, a bulk move) or not."""
    together: dict[str, Counter] = defaultdict(Counter)
    batches: dict[tuple, set[str]] = defaultdict(set)
    for s in h.sightings:
        key = (s.get("commit") or s.get("event") or s["seen_at"], s["location"])
        batches[key].add(s["item"])
    # also group commit-less records by time (tests and older data)
    by_place: dict[str, list[tuple[datetime, str]]] = defaultdict(list)
    for s in h.sightings:
        if not s.get("commit") and not s.get("event"):
            by_place[s["location"]].append((_local(h, s["seen_at"]), s["item"]))
    for lid, rows in by_place.items():
        rows.sort()
        for i, (t, item) in enumerate(rows):
            group = {item}
            for t2, other in rows[i + 1:]:
                if t2 - t > CO_MOVE_WINDOW:
                    break
                group.add(other)
            if len(group) > 1:
                batches[(t.isoformat(), lid, "t")] |= group
    for members in batches.values():
        if len(members) < 2:
            continue
        for a in members:
            for b in members:
                if a != b:
                    together[a][b] += 1
    return together


def item_patterns(h: History, acts: list[dict]) -> dict[str, dict]:
    """Per thing: `usual` places (share of its sightings), `by_daypart` where that differs from the usual place,
    `goes_on` (activities that take it), `moves_with`, `after_trips` (where it lands when it comes back from being
    out), `away_days` (weekdays it's usually out) and `trail` (its last three places, newest first)."""
    by_item: dict[str, list[dict]] = defaultdict(list)
    for s in h.sightings:
        by_item[s["item"]].append(s)
    together = _co_moves(h)
    goes: dict[str, list[dict]] = defaultdict(list)
    for a in acts:
        for t in a["takes"]:
            goes[t["item"]].append({"activity": a["name"], "n": t["n"], "of": t["of"], "share": t["share"]})
    out: dict[str, dict] = {}
    for it in h.items:
        rows = sorted(by_item.get(it["id"], []), key=lambda s: _local(h, s["seen_at"]))
        n = len(rows)
        counts = Counter(s["location"] for s in rows)
        usual = [{"place": lid, "n": c, "of": n, "share": round(c / n, 2)}
                 for lid, c in counts.most_common(3) if c >= MIN_SUPPORT]
        # where it is at each part of the day, at home: "at the office in the morning" is the week's job
        parts: dict[str, Counter] = defaultdict(Counter)
        for s in rows:
            if not _is_away(h, s["location"]) and s["location"] != "elsewhere":
                parts[daypart(_local(h, s["seen_at"]))][s["location"]] += 1
        top = usual[0]["place"] if usual else None
        by_part = {}
        for part in ("morning", "afternoon", "evening", "night"):
            c = parts.get(part)
            if not c:
                continue
            lid, k = c.most_common(1)[0]
            total = sum(c.values())
            if k >= MIN_SUPPORT and k / total >= USUAL_SHARE and lid != top:
                by_part[part] = {"place": lid, "n": k, "of": total}
        moves = len(rows)
        mates = [{"item": other, "n": k, "of": moves, "share": round(k / moves, 2)}
                 for other, k in together.get(it["id"], Counter()).most_common()
                 if k >= MIN_SUPPORT and moves and k / moves >= USUAL_SHARE][:3]
        # coming back: the first sighting at home after one out of the house
        landed: Counter = Counter()
        for prev, cur in zip(rows, rows[1:]):
            if _is_away(h, prev["location"]) and not _is_away(h, cur["location"]) and cur["location"] != "elsewhere":
                landed[cur["location"]] += 1
        trips_back = sum(landed.values())
        after = [{"place": lid, "n": k, "of": trips_back} for lid, k in landed.most_common(1)
                 if k >= MIN_SUPPORT and k / trips_back >= USUAL_SHARE]
        away = Counter(_local(h, s["seen_at"]).weekday() for s in rows
                       if _is_away(h, s["location"]) and not _is_carried(h, s["location"]))
        trail: list[dict] = []
        for s in reversed(rows):
            if not trail or trail[-1]["place"] != s["location"]:
                trail.append({"place": s["location"], "at": _local(h, s["seen_at"]).isoformat()})
            if len(trail) == 3:
                break
        out[it["id"]] = {"sightings": n, "usual": usual, "by_daypart": by_part,
                         "goes_on": sorted(goes.get(it["id"], []), key=lambda g: (-g["share"], -g["n"])),
                         "moves_with": mates, "after_trips": after[0] if after else None,
                         "away_days": [WEEKDAYS[w] for w in range(7) if away[w] >= MIN_SUPPORT], "trail": trail}
    return out


# ── rules: the same facts as sentences ────────────────────────────────────────
def rules(h: History, acts: list[dict], weekly: dict[str, list[dict]], things: dict[str, dict],
          limit: int = 40) -> list[dict]:
    """The strongest patterns as sentences an assistant (or you) can read, each with its evidence. Sorted by how
    sure they are, then how often they happened."""
    name = {i["id"]: i["name"] for i in h.items}
    ph = lambda lid: h.phrases.get(lid, lid)  # noqa: E731
    out: list[dict] = []
    for d, rows in weekly.items():
        full = WEEKDAY_NAMES[WEEKDAYS.index(d)]
        for r in rows:
            out.append({"kind": "weekday_activity", "n": r["n"], "of": r["of"], "confidence": r["p"],
                        "text": f"On {full} you usually do {r['activity']} ({r['n']} of {r['of']} {full}), "
                                f"around {r['time']}."})
    for a in acts:
        groups: dict[tuple[int, int], list[str]] = defaultdict(list)
        for t in a["takes"]:
            if t["item"] in name:
                groups[(t["n"], t["of"])].append(name[t["item"]])
        for (n, of), names in sorted(groups.items(), key=lambda kv: (-kv[0][0] / kv[0][1], -kv[0][0])):
            listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
            each = " each" if len(names) > 1 else ""
            out.append({"kind": "activity_item", "n": n, "of": of, "confidence": round(n / of, 2),
                        "text": f"For {a['name']} you take {listed} ({n} of {of} times{each})."})
        if a["typical_minutes"] and a["runs"] >= MIN_SUPPORT:
            where = f" at {a['place_phrase']}" if a["place_phrase"] else ""
            out.append({"kind": "activity_length", "n": a["runs"], "of": a["runs"], "confidence": 0.5,
                        "text": f"{a['name']}{where} usually lasts about {duration_words(a['typical_minutes'])}."})
    pairs = set()
    for iid, p in things.items():
        if iid not in name:
            continue
        for m in p["moves_with"]:
            key = tuple(sorted((iid, m["item"])))
            if key in pairs or m["item"] not in name:
                continue
            pairs.add(key)
            out.append({"kind": "item_item", "n": m["n"], "of": m["of"], "confidence": m["share"],
                        "text": f"{name[iid]} and {name[m['item']]} usually move together "
                                f"({m['n']} of {m['of']} moves of the {name[iid]})."})
        if p["after_trips"]:
            a = p["after_trips"]
            out.append({"kind": "after_trips", "n": a["n"], "of": a["of"], "confidence": round(a["n"] / a["of"], 2),
                        "text": f"Back from being out: {name[iid]} → {ph(a['place'])} "
                                f"({a['n']} of {a['of']} times)."})
        for part, b in p["by_daypart"].items():
            out.append({"kind": "item_daypart", "n": b["n"], "of": b["of"], "confidence": round(b["n"] / b["of"], 2),
                        "text": f"In the {part}: {name[iid]} → usually {ph(b['place'])} ({b['n']} of {b['of']})."})
    out.sort(key=lambda r: (-r["confidence"], -r["n"], r["text"]))
    return out[:limit]


def analyse(h: History) -> dict:
    """Everything above in one call."""
    acts = activities(h)
    weekly = week(h, acts)
    things = item_patterns(h, acts)
    return {"coverage": coverage(h), "activities": acts, "week": weekly, "things": things,
            "rules": rules(h, acts, weekly, things)}
