"""Lost mode (spec 033): a guided search for one thing.

    GET  /api/lost/passport                     → where to look first, then next (nothing is written)
    POST /api/lost/passport/stop  not_here      → the ordinary "not there" check, with the search's `session`
    POST /api/lost/passport/stop  found         → one commit: the sighting, the item file and the search record
    POST /api/lost/passport/end                 → one commit: the search record, "gave up after 4 stops"

A search in progress is stored nowhere but in its checks (ADR-0014). Its id, `qs_<start>_<hex>`, carries the time
it started, so the client sends only the id and a reload carries on. A finished search is one append-only record in
`searches/YYYY/MM/DD.jsonl`: where you looked, in order, and when. From those, `observed_costs` learns how long each
place takes to search, and Organise suggests a new `search_cost_s` after 3 searches (nothing applies itself).

The order is the locator's (`likely` and `search_order`, probability per second of searching); locator.py is the
owner's and isn't changed here. Lost mode only moves places you ruled out to the end.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import mean
from typing import Callable

from .errors import DomainError
from .usage import names_line
from .util import iso, new_id, now, parse_dt

SESSION_RE = re.compile(r"qs_(\d{8}T\d{6})_[0-9a-f]{6}")
RESULTS = ("not_here", "found")
ELSEWHERE = "elsewhere"
HINT_P = 0.3                 # "Somewhere else?" once lastseen gives it this much
HINT_DAYS = 30               # trips and away places from the last month
MAX_HINTS = 4
MAX_SIMILAR = 4
RULED_OUT_HOURS = 24         # a "not there" from the last day counts as ruled out (030's RULED_OUT_MS)
ENOUGH_SEARCHES = 5          # fewer finished searches than this and the map's layer says it's early days (043)
COST_MIN_SAMPLES = 3
COST_CHANGE = 0.5            # suggest when the searches took 50% longer or shorter than the set time
MAX_GAP_S = 3600             # a longer gap is a break, not a search
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


# ── pure helpers ────────────────────────────────────────────────────────────
def new_session(at: datetime) -> str:
    return new_id("qs", at)


def session_start(session) -> datetime | None:
    """When a search started, from its id (local time, as `new_id` wrote it); None for anything else."""
    m = SESSION_RE.fullmatch(session) if isinstance(session, str) else None
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y%m%dT%H%M%S").astimezone()
    except ValueError:
        return None


def check_session(session, at: datetime) -> datetime:
    """The search's start, or a 422 for an id that isn't one or starts in the future."""
    start = session_start(session)
    if start is None:
        raise DomainError(422, "validation_error",
                          "session is a lost-mode search id like qs_20261002T081500_3fa2c1.", field="session")
    if start > at + timedelta(minutes=5):
        raise DomainError(422, "validation_error", "That search can't start in the future.", field="session")
    return start


def stops_words(n: int) -> str:
    return "1 stop" if n == 1 else f"{n} stops"


def duration_words(seconds: float) -> str:
    """"under a minute", "6 min", "1 h 5 min"."""
    s = max(0, int(round(seconds)))
    if s < 60:
        return "under a minute"
    minutes = int(round(s / 60))
    if minutes < 60:
        return f"{minutes} min"
    h, m = divmod(minutes, 60)
    return f"{h} h {m} min" if m else f"{h} h"


def found_words(n: int) -> str:
    """How a find is said in the commit body and the diary: "after 3 stops", "in the first place you looked"."""
    return "in the first place you looked" if n == 1 else f"after {stops_words(n)}"


def day_words(value: str, t: datetime) -> str:
    """"today", "yesterday", "on Wed", "on 12 Sep"."""
    d = parse_dt(value).astimezone().date()
    days = (t.astimezone().date() - d).days
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 7:
        return f"on {WEEKDAYS[d.weekday()]}"
    return f"on {d.day} {d:%b}"


def round_cost(seconds: float) -> int:
    """Seconds to search a place, as a suggestion: to the nearest 5 s, from 1 s to an hour."""
    value = 5 * round(seconds / 5) if seconds >= 5 else round(seconds)
    return int(max(1, min(MAX_GAP_S, value)))


def observed_costs(searches: list[dict]) -> dict[str, list[float]]:
    """{place: [seconds]}: for every "not here" in finished searches, the time since the previous stop (or the
    search's start). That's walking there and looking, what `search_cost_s` stands for. A find isn't a full
    search, and a gap of more than an hour is a break, so neither counts. Pure."""
    out: dict[str, list[float]] = defaultdict(list)
    for s in searches:
        prev = parse_dt(s["started_at"])
        for stop in sorted(s.get("stops") or [], key=lambda x: parse_dt(x["at"])):
            at = parse_dt(stop["at"])
            gap = (at - prev).total_seconds()
            if stop.get("result") == "not_here" and 1 <= gap <= MAX_GAP_S:
                out[stop["location"]].append(gap)
            prev = at
    return dict(out)


def cost_suggestions(observed: dict[str, list[float]], current: Callable[[str], int],
                     min_samples: int = COST_MIN_SAMPLES, change: float = COST_CHANGE) -> list[dict]:
    """Places whose searches took more than `change` longer or shorter than the time set, after `min_samples`
    of them: `{location, current_s, observed_s, samples}`, the most searched first. Pure."""
    rows = []
    for lid, gaps in observed.items():
        if len(gaps) < min_samples:
            continue
        seen, cur = mean(gaps), current(lid)
        if cur <= 0 or abs(seen - cur) / cur <= change:
            continue
        observed_s = round_cost(seen)
        if observed_s == cur:
            continue
        rows.append({"location": lid, "current_s": cur, "observed_s": observed_s, "samples": len(gaps)})
    return sorted(rows, key=lambda r: (-r["samples"], -abs(r["observed_s"] - r["current_s"]) / r["current_s"],
                                       r["location"]))


def tally(searches: list[dict]) -> dict[str, dict[str, dict[str, int]]]:
    """{place: {item: {"found": n, "missed": n}}} over finished searches: a find counts for where it ended, every "not
    here" for where you looked (spec 043). Pure."""
    out: dict[str, dict[str, dict[str, int]]] = {}
    for s in searches:
        for stop in s.get("stops") or []:
            per = out.setdefault(stop["location"], {}).setdefault(s["item"], {"found": 0, "missed": 0})
            per["found" if stop.get("result") == "found" else "missed"] += 1
    return out


class LostModeMixin:
    # ══ reading ═════════════════════════════════════════════════════════════
    def _session_checks(self, iid: str, session: str) -> list[dict]:
        """This search's live "not here" checks, oldest first."""
        rows = [c for c in self.store.checks_for(iid) if c.get("session") == session]
        # two taps in the same second keep the order they were made in (rows come in the order recorded)
        return [c for _, c in sorted(enumerate(rows), key=lambda t: (parse_dt(t[1]["checked_at"]), t[0]))]

    def _finished(self, iid: str, session: str) -> dict | None:
        rec = self.store.search_for_session(session)
        if rec and rec["item"] != iid:
            raise DomainError(422, "validation_error", "That search is for another thing. Start a new one.",
                              field="session")
        return rec

    def _ended_view(self, rec: dict | None) -> dict | None:
        if not rec:
            return None
        found = rec.get("found_at")
        return {"id": rec["id"], "result": rec["result"], "found_at": found,
                "found_phrase": self.phrase(found) if found else None, "stops": len(rec.get("stops") or []),
                "started_at": rec["started_at"], "ended_at": rec["ended_at"], "commit": rec.get("commit")}

    def lost_view(self, iid: str, session: str | None = None) -> dict:
        """Where to look, in order, for one search (spec 033). Writes nothing."""
        t = now()
        doc = self._item(iid)
        session = session if session is not None else new_session(t)
        started = check_session(session, t)
        ended = self._finished(iid, session)
        checks = self._session_checks(iid, session)
        lk = self.likely(doc, t)
        likely = {l["location"]: l for l in lk["likely"]}

        # Ruled out: this search's checks, and any "not there" since it was last seen in the last day.
        checked: dict[str, str] = {}
        for c in checks:
            checked[c["location"]] = c["checked_at"]
        cutoff = t - timedelta(hours=RULED_OUT_HOURS)
        for c in self.checked_not_at(doc, self.store.checks_for(iid)):
            if parse_dt(c["at"]) >= cutoff and (c["location"] not in checked
                                                 or parse_dt(c["at"]) > parse_dt(checked[c["location"]])):
                checked[c["location"]] = c["at"]
        checked = {z: at for z, at in checked.items() if z in self.locations}

        real = lambda z: z in self.locations and z not in ("home", ELSEWHERE)  # noqa: E731
        seq = [z for z in lk["search_order"] if real(z)]
        # Then every other place it has been, newest first: the locator leaves out places under 1%, but where
        # you had it last week is still a better next look than nothing (spec 033).
        before: dict[str, str] = {}
        for s in sorted(self.store.sightings_for(iid), key=lambda s: parse_dt(s["seen_at"]), reverse=True):
            if real(s["location"]) and s["location"] not in seq and s["location"] not in before:
                before[s["location"]] = s["seen_at"]
        seq += list(before)
        open_ = [z for z in seq if z not in checked]
        done = sorted(checked, key=lambda z: parse_dt(checked[z]))

        def row(z: str) -> dict:
            return {"location": z, "phrase": self.phrase(z), "kind": self.locations[z]["kind"],
                    "p": (likely.get(z) or {}).get("p", 0.0), "cost_s": self.search_cost(z),
                    "why": "likely" if z in likely else "before" if z in before else "picked",
                    "seen_at": before.get(z), "checked_at": checked.get(z)}

        elsewhere_p = 1.0 if lk["status"] == "place_deleted" else (likely.get(ELSEWHERE) or {}).get("p", 0.0)
        hints = self._elsewhere_hints(doc, checked, t) if elsewhere_p >= HINT_P or not open_ else []
        last = doc.get("last_seen")
        return {
            "item": {"id": doc["id"], "name": doc["name"], "importance": doc.get("importance"),
                     "category_path": self.category_path(doc["category"]), "garment": self.is_garment(doc["category"])},
            "last_seen": last, "location": self.location_view(last["location"]) if last else None,
            "session": session, "started_at": iso(started), "status": lk["status"],
            "order": [row(z) for z in open_ + done],
            "stops": [{"location": c["location"], "phrase": self.phrase(c["location"]), "at": c["checked_at"],
                       "result": "not_here", "commit": c.get("commit")} for c in checks],
            "elsewhere_p": round(elsewhere_p, 4), "elsewhere_hints": hints,
            "similar": self._similar_places(doc, set(seq) | set(checked)),
            "ended": self._ended_view(ended),
        }

    def _elsewhere_hints(self, doc: dict, checked: dict[str, str], t: datetime) -> list[dict]:
        """Where it went lately, outside the order's top: trips that took it somewhere (newest first), then away
        places it was seen at, in the last HINT_DAYS. A place you ruled out keeps its `checked_at`."""
        since = t - timedelta(days=HINT_DAYS)
        hints: dict[str, dict] = {}
        for ev in self.store.events():                          # newest first
            if parse_dt(ev["at"]) < since:
                break
            if ev.get("returns"):
                continue
            for m in ev["moves"]:
                to = m.get("to")
                if m["item"] != doc["id"] or not to or to in hints or to not in self.locations or to in ("home", ELSEWHERE):
                    continue
                hints[to] = {"location": to, "phrase": self.phrase(to),
                             "reason": f"taken there with “{ev['title']}” {day_words(ev['at'], t)}",
                             "event": {"id": ev["id"], "title": ev["title"]}, "at": ev["at"], "checked_at": checked.get(to)}
        seen = sorted(self.store.sightings_for(doc["id"]), key=lambda s: parse_dt(s["seen_at"]), reverse=True)
        for s in seen:
            loc = s["location"]
            if parse_dt(s["seen_at"]) < since:
                break
            if loc in hints or loc not in self.locations or loc == ELSEWHERE or self.locations[loc]["kind"] != "virtual":
                continue
            hints[loc] = {"location": loc, "phrase": self.phrase(loc),
                          "reason": f"you had it there {day_words(s['seen_at'], t)}", "event": None,
                          "at": s["seen_at"], "checked_at": checked.get(loc)}
        rows = sorted(hints.values(), key=lambda h: (h["checked_at"] is not None, -parse_dt(h["at"]).timestamp()))
        return rows[:MAX_HINTS]

    def _similar_places(self, doc: dict, skip: set[str]) -> list[dict]:
        """Places like it (the audit's "Search similar spots"): first where your other things of its category are now
        (or of the category above, when none are; not for "Other", which isn't a kind of thing), then the other places
        in the room where it was last seen. Never a place already in the order or ruled out."""
        rows: list[dict] = []

        def add(loc: str, reason: str) -> None:
            rows.append({"location": loc, "phrase": self.phrase(loc), "kind": self.locations[loc]["kind"],
                         "cost_s": self.search_cost(loc), "checked_at": None, "reason": reason})

        usable = lambda loc: loc in self.locations and loc not in skip and loc not in ("home", ELSEWHERE)  # noqa: E731
        if doc["category"] != "other":
            others = [i for i in self.store.items() if i["id"] != doc["id"] and i.get("last_seen")]
            for cid in self.category_ancestors(doc["category"]):
                names: dict[str, list[str]] = defaultdict(list)
                for i in others:
                    loc = i["last_seen"]["location"]
                    if cid in self.category_ancestors(i["category"]) and usable(loc):
                        names[loc].append(i["name"])
                if names:
                    count = Counter({loc: len(n) for loc, n in names.items()})
                    for loc in sorted(count, key=lambda x: (-count[x], self.search_cost(x), self.phrase(x)))[:MAX_SIMILAR]:
                        add(loc, f"{names_line(sorted(names[loc]))} {'is' if len(names[loc]) == 1 else 'are'} here")
                    break
        last = (doc.get("last_seen") or {}).get("location")
        room = next((a for a in self.ancestors(last) if self.locations[a]["kind"] == "room"), None) if last in self.locations else None
        if room and len(rows) < MAX_SIMILAR:
            taken = {r["location"] for r in rows}
            # leaves only (a spot, or furniture without spots), so a piece of furniture and its drawer aren't both offered
            leaves = [l for l in self._descendants(room) if usable(l) and l not in taken
                      and not any(c.get("parent") == l for c in self.locations.values())]
            near = self.locations[last]["name"] if last != room else self.locations[room]["name"]
            for loc in sorted(leaves, key=lambda x: (self.search_cost(x), self.phrase(x)))[:MAX_SIMILAR - len(rows)]:
                add(loc, f"near {near}, where it was last seen" if last != room else f"in {near}, where it was last seen")
        return rows

    # ══ writing ═════════════════════════════════════════════════════════════
    def _lost_place(self, lid: str) -> dict:
        loc = self._location(lid)
        if lid == "home":
            raise DomainError(422, "too_vague", "Pick the place you looked in, not the whole home.")
        if lid == ELSEWHERE:
            raise DomainError(422, "too_vague", "Somewhere else isn't a place you can look in. Pick one.")
        return loc

    def lost_stop(self, iid: str, data: dict, when: datetime | None = None) -> dict:
        """One stop of a search: `not_here` is a check with the session; `found` ends the search in one commit
        (the sighting, the item file and the search record). Checked and written under the world lock, so a
        double tap writes once."""
        recorded = when or now()
        session = data.get("session")
        check_session(session, recorded)
        result = data.get("result")
        if result not in RESULTS:
            raise DomainError(422, "validation_error", "result is not_here or found.", field="result")
        lid = data.get("location") or ""
        with self._lock:
            doc = self._item(iid)
            self._lost_place(lid)
            if self._finished(iid, session):
                raise DomainError(409, "search_ended", "You already finished this search. Start a new one to look again.")
            checks = self._session_checks(iid, session)
            if result == "not_here":
                if any(c["location"] == lid for c in checks):
                    raise DomainError(409, "already_checked", f"You already looked in {self.phrase(lid)} in this search.",
                                      location=lid)
                sha = self.record_check({"item": iid, "location": lid, "session": session}, when)["commit"]
            else:
                sha = self._write_found(doc, session, checks, lid, when, recorded)
        return self.lost_view(iid, session) | {"commit": sha}

    def _stops(self, checks: list[dict]) -> list[dict]:
        return [{"location": c["location"], "at": c["checked_at"], "result": "not_here"} for c in checks]

    def _write_found(self, doc: dict, session: str, checks: list[dict], lid: str, when, recorded: datetime) -> str | None:
        stops = self._stops(checks) + [{"location": lid, "at": iso(recorded), "result": "found"}]
        started = min(session_start(session), parse_dt(stops[0]["at"]))
        n = len(stops)
        rec, item = self._sighting_record({"item": doc["id"], "location": lid, "source": "manual",
                                           "note": "found at the first place you looked" if n == 1
                                           else f"found after {stops_words(n)}"}, when)
        search = {"id": new_id("q", recorded), "item": doc["id"], "session": session, "started_at": iso(started),
                  "ended_at": iso(recorded), "result": "found", "found_at": lid, "stops": stops}

        def extra(tx):
            tx.body.append(f"- {found_words(n)}, {duration_words((recorded - started).total_seconds())}")
            tx.append_jsonl(f"searches/{recorded.astimezone():%Y/%m/%d}.jsonl", [search])

        sha = self._write_sightings([(rec, item)], f"found: {item['name']} @ {self.short_path(lid)}", when, extra=extra)
        self.store.add_search(search, sha)
        return sha

    def lost_end(self, iid: str, data: dict, when: datetime | None = None) -> dict:
        """Give up for now: one `searched:` commit with the search record. The places you ruled out stay ruled
        out. A search with no stops has nothing to keep, so nothing is written (`commit: null`)."""
        recorded = when or now()
        session = data.get("session")
        started = check_session(session, recorded)
        with self._lock:
            doc = self._item(iid)
            if self._finished(iid, session):
                raise DomainError(409, "search_ended", "You already finished this search.")
            checks = self._session_checks(iid, session)
            if not checks:
                return self.lost_view(iid, session) | {"commit": None}
            stops = self._stops(checks)
            started = min(started, parse_dt(stops[0]["at"]))
            search = {"id": new_id("q", recorded), "item": doc["id"], "session": session, "started_at": iso(started),
                      "ended_at": iso(recorded), "result": "gave_up", "found_at": None, "stops": stops}
            n = len(stops)
            where = names_line([self.short_path(s["location"]) for s in stops])
            with self.repo.transaction(f"searched: {doc['name']} (gave up after {stops_words(n)})", when) as tx:
                tx.body.append(f"- looked in {where}, {duration_words((recorded - started).total_seconds())}")
                tx.append_jsonl(f"searches/{recorded.astimezone():%Y/%m/%d}.jsonl", [search])
            self.store.add_search(search, tx.sha)
        return self.lost_view(iid, session) | {"commit": tx.sha}

    # ══ the map's layer (spec 043) ══════════════════════════════════════════
    def lost_places(self, days: int | None = None) -> dict:
        """Where things turned up and where you looked in vain, from finished searches in the last `days`. Reads only."""
        if days is not None and not 1 <= days <= 3650:
            raise DomainError(422, "validation_error", "days is 1 to 3650, or left out for everything.", field="days")
        since = now() - timedelta(days=days) if days else None
        searches = [s for s in self.store.searches() if since is None or parse_dt(s["ended_at"]) >= since]
        rows, unplaced = [], 0
        for lid, items in tally(searches).items():
            found, missed = (sum(c[k] for c in items.values()) for k in ("found", "missed"))
            if lid not in self.locations:
                unplaced += found + missed
                continue
            loc = self.locations[lid]
            names = [{"id": iid, "name": (self.store.item(iid) or {}).get("name", iid), **c} for iid, c in items.items()]
            rows.append({"id": lid, "name": loc["name"], "kind": loc["kind"], "phrase": self.phrase(lid),
                         "room": next((a for a in self.ancestors(lid) if self.locations[a]["kind"] == "room"), None),
                         "found": found, "missed": missed,
                         "items": sorted(names, key=lambda i: (-i["found"], -i["missed"], i["name"].lower()))})
        rows.sort(key=lambda r: (-r["found"], -r["missed"], r["phrase"].lower()))
        ended = sum(s["result"] == "found" for s in searches)
        return {"days": days, "searches": len(searches), "found": ended, "gave_up": len(searches) - ended,
                "enough": len(searches) >= ENOUGH_SEARCHES, "places": rows, "unplaced": unplaced}

    # ══ learning ════════════════════════════════════════════════════════════
    def search_cost_suggestions(self) -> list[dict]:
        """Organise's "Search times" (spec 033): what finished searches say a place takes, where it differs."""
        observed = {lid: gaps for lid, gaps in observed_costs(self.store.searches()).items()
                    if lid in self.locations and lid not in ("home", ELSEWHERE)}
        return [r | {"phrase": self.phrase(r["location"]), "own_s": self.locations[r["location"]].get("search_cost_s")}
                for r in cost_suggestions(observed, self.search_cost)]
