"""Commit history (spec 020): a browsable, filterable view of the world repo.

Every write is one commit with a structured message (subject, one body line per object, and
`Kind:` / `Event:` / `Items:` trailers; see worldrepo.py). The commit index in the projection
(`commits` table) records each commit's kind, the items and places it touched, and its files, so
the History page can filter by item, place, kind, event, day or text without walking git.

Three ways to look back:
- `commits()`: the timeline, newest first, paged by `before` (the index's running number).
- `commit_detail()`: what one commit did, per object: "Wallet moved Key bowl → Car, blob 3f2a1c9 →
  8e01d2b", plus records appended to the logs and entries changed in the YAML lists.
- `world_at()`: time travel. Where every item was right after a commit, and what has moved since.

Since spec 028 every commit also reads as a sentence ("You saw Water bottle in your bag", from the pure
`describe()`), says whether it can still be undone, and an item change lists its `field_changes` in words.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

import yaml

from .errors import DomainError
from .products import shop_of
from .undo import newest_sighting
from .util import now, parse_dt
from .worldrepo import KINDS, SAFE_BY, SAFE_REV, commit_verb, split_message

KIND_LABEL = {"move": "Seen / moved", "event": "Outing", "use": "Used", "wear": "Wore", "laundry": "Washed",
              "check": "Looked", "catalogue": "Things", "plan": "Plan", "scan": "Photos", "system": "System"}
LIST_FILES = {"categories.yaml": "category", "locations.yaml": "place", "outfits.yaml": "outfit",
              "lists.yaml": "list", "routines.yaml": "routine"}
MAX_PAGE = 200
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# ── sentences (spec 028): pure, so they're easy to test ──────────────────────
_PREPS = ("in ", "at ", "on ", "under ", "inside ", "by ", "behind ", "near ", "somewhere ")
_TO = {"in ": "into ", "at ": "to ", "on ": "onto ", "inside ": "into ", "under ": "under ", "by ": "by ",
       "behind ": "behind ", "near ": "near "}
_FROM = {"in ": "from ", "at ": "from ", "on ": "from ", "inside ": "from inside ", "under ": "from under ",
         "by ": "from by ", "behind ": "from behind ", "near ": "from near "}
_COUNT = re.compile(r"\((\d+) items?\)")
FIELD_WORDS = {"name": "name", "brand": "brand", "model": "model", "color": "colour", "notes": "notes",
               "tags": "tags", "aliases": "other names", "category": "category", "importance": "importance",
               "purchase": "purchase", "product": "product details", "wardrobe": "wardrobe details", "picture": "picture", "pictures": "versions of the picture", "collection": "place in the catalog", "photo": "photo", "archived": "archived",
               "pinned": "pin", "home": "where it lives", "owner": "whose it is",
               "is_container": "container", "container": "inside container", "inventory": "stock & check-up"}


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def _the(text: str) -> str:
    """"Key bowl of the entry table, Hall" → "the key bowl of the entry table, Hall"; names with a digit or
    an inner capital ("Room 1", "IKEA shelf") keep their own spelling."""
    first = text.split(" ", 1)[0]
    if any(ch.isdigit() for ch in text.split(",", 1)[0]) or any(ch.isupper() for ch in first[1:]):
        return text
    return "the " + _lower_first(text)


def where_words(place: dict | None, direction: str = "at") -> str:
    """How a sentence says a place: "in your bag", "at the key bowl of the entry table, Hall", "in the
    kitchen". `direction` "to" ("into your bag", "to the office") or "from" ("from the gym")."""
    if not place:
        return {"at": "somewhere", "to": "somewhere", "from": "from somewhere"}[direction]
    phrase = place.get("phrase") or place.get("name") or ""
    low = _lower_first(phrase)
    prep = next((p for p in _PREPS if low.startswith(p)), None)
    if prep == "somewhere ":
        return low if direction != "from" else "from " + low
    if prep:
        rest = low[len(prep):]
        if direction == "to":
            return _TO[prep] + rest
        if direction == "from":
            return _FROM[prep] + rest
        return low
    target = _the(place.get("name") or phrase) if place.get("kind") == "room" else _the(phrase)
    word = {"at": "in " if place.get("kind") == "room" else "at ", "to": "to ", "from": "from "}[direction]
    return word + target


def names_words(names: list[str], limit: int = 3) -> str:
    """"Black t-shirt and Black chinos"; "A, B, C and 2 more"."""
    names = [n for n in names if n]
    if not names:
        return "something"
    if len(names) > limit + 1:
        return ", ".join(names[:limit]) + f" and {len(names) - limit} more"
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def things(n: int) -> str:
    return "1 thing" if n == 1 else f"{n} things"


def describe(subject: str, kind: str, names: list[str], places: list[dict], event: dict | None = None,
             body: str = "") -> str:
    """One commit as a sentence from the user's side. `names`: the items it touched; `places`: the places it
    touched (`{kind, name, phrase}`); `event`: `{title, place, returns_place, returns}` for an event; `body`: the
    commit's body (a find says how many stops it took there)."""
    verb = commit_verb(subject)
    rest = subject.split(":", 1)[1].strip() if ":" in subject else subject.split(" ", 1)[-1]
    place = places[0] if len(places) == 1 else None
    m = _COUNT.search(subject)
    count = int(m.group(1)) if m else len(names)
    who = names_words(names)
    if verb.startswith("undo"):
        done = verb[5:].strip() or "use"
        done = {"use": "used"}.get(done, done)
        what = who
        if done == "event":
            what = re.sub(r" \(\d+ items?\)$", "", rest)
        elif done == "packed":
            what = re.sub(r" \(\d+ items?\).*$", "", rest)
        elif done == "unpacked":
            what = rest
        elif done == "searched":                # spec 033
            return f"You undid: the search for {who}"
        elif done == "item":                    # spec 035: an add, taken back (its things archived)
            return f"You undid: added {who}" if rest.startswith("add ") else f"You undid: edited {who}"
        elif done == "place":                   # spec 041: places taken back
            return f"You undid: added {rest.removeprefix('add ')}"
        return f"You undid: {done} {what}"
    confirmed = re.match(r"^\d+ items @ (.+)$", rest) if verb == "seen" else None
    if confirmed:                           # "All still here" on a place (spec 031)
        where = where_words(place) if place else f"at {_the(confirmed.group(1))}"
        return f"You saw {who if count <= 3 else things(count)} still {where}"
    if verb in ("seen", "seen (photo)"):
        return f"You saw {who} {where_words(place)}" + (" in a photo" if verb == "seen (photo)" else "")
    if verb == "detected":
        return f"lastseen spotted {who} {where_words(place)}"
    if verb == "placed":
        return f"You put {who} {where_words(place, 'to')}"
    if verb == "moved":
        return f"You moved {who if count <= 3 else things(count)} {where_words(place, 'to')}"
    if verb == "packed into":
        target = rest.rsplit(" → ", 1)[1] if " → " in rest else "a container"
        return f"You put {who} into {target}"
    if verb == "took out of":
        source = rest.rsplit(" ← ", 1)[1] if " ← " in rest else "the container"
        return f"You took {who} out of {source}"
    if verb == "packed":
        name = re.sub(r" \(\d+ items?\).*$", "", rest)
        return f"You packed {who if count <= 2 else things(count)} for {name} {where_words(place, 'to')}"
    if verb == "unpacked":                  # "unpacked: Passport ← Bag" (spec 032)
        source = rest.rsplit(" ← ", 1)[1] if " ← " in rest else ""
        back = f"put {'it' if count == 1 else 'them'} back {where_words(place)}" if place else "put them back"
        return f"You took {who if count <= 3 else things(count)} out of {_the(source) if source else 'the list'} and {back}"
    if verb == "checked":
        return f"You looked for {who} – not {where_words(place)}"
    # homes and loans (spec 034): "lent: Drill → Sam", "returned: Drill ← Sam", "borrowed: Tent ← Priya",
    # "gave back: Tent → Priya", "put back: 3 items"
    if verb in ("lent", "gave back"):
        person = rest.rsplit(" → ", 1)[1] if " → " in rest else "someone"
        return f"You lent {who} to {person}" if verb == "lent" else f"You gave {who} back to {person}"
    if verb in ("returned", "borrowed"):
        person = rest.rsplit(" ← ", 1)[1] if " ← " in rest else "someone"
        return f"You got {who} back from {person}" if verb == "returned" else f"You borrowed {who} from {person}"
    if verb == "put back":
        them = "it lives" if count == 1 else "they live"
        return f"You put {who if count <= 3 else things(count)} back where {them}"
    if verb == "found":                         # lost mode (spec 033): "- after 3 stops, 6 min" in the body
        stops = re.search(r"^- (after \d+ stops?|in the first place you looked)", body or "", re.MULTILINE)
        how = stops.group(1) if stops else ""
        how = ", the first place you looked" if how.startswith("in the first") else f" {how}" if how else ""
        return f"You found {who} {where_words(place)}{how}"
    if verb == "searched":
        m = re.search(r"\(gave up after (\d+) stops?\)", rest)
        n = int(m.group(1)) if m else 0
        return f"You looked for {who} in {n} {'place' if n == 1 else 'places'} and stopped for now" if n else \
            f"You looked for {who} and stopped for now"
    if verb == "event":
        title = re.sub(r" \(\d+ items?\)$", "", rest)
        ev = event or {}
        if ev.get("returns") or title.startswith("Back from "):
            back = where_words(ev["returns_place"], "from") if ev.get("returns_place") else \
                "from " + title[len("Back from "):]
            return f"You came back {back} with {things(count)}"
        if ev.get("place"):
            out = f"You went {where_words(ev['place'], 'to')} with {things(count)}"
            if title.casefold() != (ev["place"].get("name") or "").casefold():
                out += f" ({title})"
            return out
        return f"You recorded {title}: {things(count)} moved"
    if verb in ("used", "use"):
        return f"You used {who}"
    if verb == "wore":
        outfit = re.match(r"^(.+) \(\d+ items?\)$", rest)
        return f"You wore your {outfit.group(1)} outfit" if outfit else f"You wore {who}"
    if verb == "washed":
        return f"You washed {who}"
    if verb == "item":
        pin = re.match(r"^(pin|unpin) (.+)$", rest)              # spec 030: the whole rest is the name
        if pin:
            return f"You {pin.group(1)}ned {pin.group(2)}"
        home = re.match(r"^home (.+) → (.+)$", rest)              # spec 034
        if home:
            lives = "lives" if not re.search(r" and |^\d+ items$", home.group(1)) else "live"
            return f"You said {home.group(1)} {lives} {where_words(place) if place else 'at ' + home.group(2)}"
        nohome = re.match(r"^no home for (.+)$", rest)
        if nohome:
            return f"You cleared where {nohome.group(1)} lives"
        m = re.match(r"^(add|edit|archive) (.+?)(?: \(([^)]*)\))?$", rest)
        if m:
            action, name, fields = m.groups()
            many = re.match(r"^(\d+) items?(?: @ .+)?$", name) if action in ("add", "edit") else None
            if many:                            # a bulk add (spec 035): "add 5 items @ Garage / Shelf 2"
                n = int(many.group(1))
                if action == "edit":
                    words = [FIELD_WORDS.get(f.strip(), f.strip()) for f in (fields or "").split(",") if f.strip()]
                    return f"You updated {things(n)}" + (f": {names_words(words, 4)}" if words else "")
                if fields == "several places":
                    return f"You added {things(n)} in several places"
                return f"You added {things(n)} {where_words(place)}" if " @ " in name and place else f"You added {things(n)}"
            if action == "add":
                # added already placed (spec 029): the item and its first sighting. The place is the last
                # " @ ", and only a commit that touched a place has one ("Cable @ desk" is just a name).
                if " @ " in name and place:
                    return f"You added {name.rsplit(' @ ', 1)[0]} {where_words(place)}"
                return f"You added {name}"
            if action == "archive":
                return f"You archived {name}"
            words = [FIELD_WORDS.get(f.strip(), f.strip()) for f in (fields or "").split(",") if f.strip()]
            if words == ["archived"]:
                return f"You archived or brought back {name}"
            return f"You edited {name}" + (f": {names_words(words, 4)}" if words else "")
    if verb in ("category", "place", "outfit", "list", "routine"):
        noun = verb
        setup = re.match(r"^set up (\d+) places?$", rest) if noun == "place" else None
        if setup:                                           # spec 047: Get started, one commit
            n = int(setup.group(1))
            return f"You set up {n} place{'s' if n != 1 else ''}"
        batch = re.match(r"^add (.+ with \d+ spots?)$", rest) if noun == "place" else None
        if batch:                                           # spec 041: a template, or something drawn with spots
            return f"You added {batch.group(1)} to the plan"
        m = re.match(r"^(add|edit|delete|archive|rename|move) (.+)$", rest)
        if m:
            action, what = m.groups()
            if action == "rename" and " → " in what:
                old, new = what.split(" → ", 1)
                return f"You renamed the {noun} {old} to {new}"
            if action == "move" and " → " in what:          # spec 031: furniture to another room
                old, new = what.split(" → ", 1)
                return f"You moved the {noun} {old} to {new}"
            n = _COUNT.search(what)
            what = _COUNT.sub("", what).strip()
            if action == "add" and noun == "place":
                inside = re.match(r"^(.+?) \((.+)\)$", what)
                return f"You added the place {inside.group(1)} in {inside.group(2)}" if inside else \
                    f"You added the place {what}"
            verbs = {"add": "added", "edit": "changed", "delete": "deleted", "archive": "archived"}
            return f"You {verbs[action]} the {noun} {what}" + (f" ({things(int(n.group(1)))})" if n else "")
    if verb == "plan":
        return f"You changed the floor plan: {rest}"
    if verb == "scan":
        m = re.match(r"^(add|place|remove) (.+)$", rest)
        if m:
            action, what = m.groups()
            return {"add": f"You added {what}", "place": f"You placed {what} on the plan",
                    "remove": f"You removed {what}"}[action]
    if verb == "world":
        return "lastseen started your diary" if rest == "init" else f"lastseen: {rest}"
    return f"Change: {subject}"


def when_words(value: str | None) -> str | None:
    """"Thu 1 Oct, 07:50" in local time (with the year when it isn't this year)."""
    if not value:
        return None
    try:
        local = parse_dt(value).astimezone()
    except (TypeError, ValueError):
        return value
    year = f" {local.year}" if local.year != datetime.now().year else ""
    return f"{local:%a} {local.day} {local:%b}{year}, {local:%H:%M}"


class HistoryMixin:
    # ── the timeline ────────────────────────────────────────────────────────
    def commits(self, kind: str | None = None, item: str | None = None, place: str | None = None,
                event: str | None = None, q: str | None = None, day: str | None = None,
                before: int | None = None, limit: int = 50, weekday: str | None = None,
                routine: str | None = None, via: str | None = None, by: str | None = None) -> dict:
        kinds = [k for k in (kind or "").split(",") if k]
        wd = None
        if weekday:                                     # spec 049: "every Monday" (when it happened, local time)
            if weekday not in WEEKDAYS:
                raise DomainError(422, "validation_error", f"weekday is one of {', '.join(WEEKDAYS)}.", field="weekday")
            wd = WEEKDAYS.index(weekday)
        if via and via not in ("any", "journal", "mcp", "agent"):
            raise DomainError(422, "validation_error", "via is any, journal, mcp or agent.", field="via")
        clean_by: str | None = None
        if by is not None:
            raw_by = str(by)
            if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_by):
                raise DomainError(
                    422, "validation_error",
                    "by must be 1–64 letters, digits, spaces, or .@+- characters.",
                    field="by",
                )
            candidate = " ".join(raw_by.split())
            if candidate:
                if len(candidate) > 64 or not SAFE_BY.fullmatch(candidate):
                    raise DomainError(
                        422, "validation_error",
                        "by must be 1–64 letters, digits, spaces, or .@+- characters.",
                        field="by",
                    )
                clean_by = candidate
        if routine and routine not in self.routines and not self.store.commits(routine=routine, limit=1):
            raise DomainError(404, "not_found", f"No routine called '{routine}'.")
        bad = [k for k in kinds if k not in KINDS]
        if bad:
            raise DomainError(422, "validation_error", f"kind is one of {', '.join(KINDS)}.")
        limit = max(1, min(int(limit), MAX_PAGE))
        q = " ".join(str(q or "").split())[:80] or None
        within = sorted({place, *self._descendants_of(place)}) if place else None   # the desk and its shelves
        rows = self.store.commits(kinds, item, None, event, q, day, before, limit + 1, places_any=within,
                                  weekday=wd, routine=routine or None, via=via or None, by=clean_by)
        more = len(rows) > limit
        rows = rows[:limit]
        states = self.store.undo_state([r["sha"] for r in rows])
        return {"commits": [self._commit_view(r, states.get(r["sha"])) for r in rows],
                "next": rows[-1]["ord"] if more and rows else None,
                "counts": self._kind_counts(), "kinds": [{"id": k, "label": KIND_LABEL[k]} for k in KINDS],
                "since": self.store.first_day()}

    # ── spec 049: the whole history as data ─────────────────────────────────
    def commit_log(self):
        """One dict per commit, oldest first, for pattern mining (spec 049): when it was committed and when it happened
        (weekday, hour), its kind, verb, event, routine and the outing it returns from, who asked (`via`), whether it
        was undone, the things and places it touched, and every move with where the thing was before (replayed from
        the moves before it, the way `last_seen` is). A pure read of the commit index."""
        undone = {r["undoes"]: r["sha"] for r in self.store.all_commits() if r.get("undoes")}
        where: dict[str, str] = {}
        parent = None
        for r in self.store.all_commits():
            moves = []
            for m in r["moves"]:
                moves.append({"item": m["item"], "from": where.get(m["item"]), "to": m["to"]})
            if r["sha"] not in undone:
                for m in r["moves"]:
                    where[m["item"]] = m["to"]
            yield {"sha": r["sha"], "parent": parent, "committed_at": r["at"], "happened_at": r["happened_at"],
                   "weekday": WEEKDAYS[r["weekday"]] if r["weekday"] is not None else None, "hour": r["hour"],
                   "kind": r["kind"], "verb": commit_verb(r["subject"]), "subject": r["subject"], "event": r["event"],
                   "routine": r["routine"], "returns": r["returns"], "via": r["via"], "undoes": r["undoes"],
                   "undone_by": undone.get(r["sha"]), "items": r["items"], "places": r["places"], "files": r["files"],
                   "moves": moves}
            parent = r["sha"]

    def _kind_counts(self) -> dict[str, int]:
        out = {k: 0 for k in KINDS}
        for r in self.store.commit_counts():
            out[r["kind"]] = out.get(r["kind"], 0) + r["n"]
        return out

    def _names(self, ids: list[str]) -> list[dict]:
        out = []
        for iid in ids:
            doc = self.store.item(iid)
            out.append({"id": iid, "name": doc["name"] if doc else iid, "exists": bool(doc)})
        return out

    def _commit_view(self, row: dict, state: dict | None = None) -> dict:
        """A commit row for the UI: names, a sentence, and whether it can still be undone (spec 028)."""
        ev = self.store.event(row["event"]) if row.get("event") else None
        names = self._names(row["items"])
        state = state or self.store.undo_state([row["sha"]])[row["sha"]]
        problem = self._undo_problem(row, state)
        return row | {"short": row["sha"][:7], "label": KIND_LABEL.get(row["kind"], row["kind"]),
                      "item_names": names,
                      "place_names": [{"id": p, "phrase": self.short_path(p) if p in self.locations else p}
                                      for p in row["places"]],
                      "event_title": ev["title"] if ev else None,
                      "sentence": self.sentence(row, names, ev),
                      "undoable": problem is None, "undone_by": state["undone_by"],
                      "undo_blocked": problem.code if problem and problem.code != "not_undoable" else None}

    def _place_words(self, lid: str | None) -> dict | None:
        if not lid:
            return None
        loc = self.locations.get(lid)
        if not loc:
            return {"kind": None, "name": "a deleted place", "phrase": "a deleted place"}
        return {"kind": loc["kind"], "name": loc["name"], "phrase": self.phrase(lid)}

    def sentence(self, row: dict, names: list[dict] | None = None, ev: dict | None = None) -> str:
        names = names if names is not None else self._names(row["items"])
        if ev is None and row.get("event"):
            ev = self.store.event(row["event"])
        event = None
        if ev:
            back = self.store.event(ev["returns"]) if ev.get("returns") else None
            event = {"title": ev.get("title"), "returns": ev.get("returns"),
                     "place": self._place_words(ev.get("place")),
                     "returns_place": self._place_words((back or {}).get("place"))}
        places = [p for p in (self._place_words(x) for x in row["places"]) if p]
        confirmed = self._confirmed_place(row) or self._home_place(row)
        if confirmed:
            places = [self._place_words(confirmed)]
        return describe(row["subject"], row["kind"], [n["name"] for n in names], places, event, row.get("body") or "")

    def _home_place(self, row: dict) -> str | None:
        """For "item: home Scissors → Kitchen / Counter / Drawer 1" (spec 034): the place the path names, so the
        sentence can say "at Drawer 1 of the counter, Kitchen". A catalogue commit appends no record with a place."""
        m = re.match(r"^item: home .+ → (.+)$", row["subject"])
        if not m:
            return None
        return next((lid for lid in self.locations if self.locations[lid]["kind"] != "home"
                     and self.short_path(lid) == m.group(1)), None)

    def _confirmed_place(self, row: dict) -> str | None:
        """For "seen: 5 items @ Wardrobe" (spec 031): the place that was confirmed, which holds every spot the
        commit touched and has the subject's name; the deepest one, so two "Top shelf"s don't mix."""
        subject = row["subject"]
        if commit_verb(subject) != "seen" or not re.match(r"^seen: \d+ items @ ", subject) or len(row["places"]) < 2:
            return None
        name = subject.rsplit(" @ ", 1)[1]
        chains = [set(self.ancestors(p)) for p in row["places"] if p in self.locations]
        if not chains:
            return None
        common = [lid for lid in set.intersection(*chains) if self.locations[lid]["name"] == name]
        return max(common, key=lambda lid: len(self.ancestors(lid))) if common else None

    def activity(self, days: int = 30) -> dict:
        """Commits per day for the last `days` days, split by kind: the History page's strip."""
        days = max(7, min(int(days), 366))
        end = now().date()
        start = end - timedelta(days=days - 1)
        labels = [(start + timedelta(days=i)).isoformat() for i in range(days)]
        index = {d: i for i, d in enumerate(labels)}
        by_kind = {k: [0] * days for k in KINDS}
        for r in self.store.commit_counts(start.isoformat()):
            if r["day"] in index:
                by_kind[r["kind"]][index[r["day"]]] += r["n"]
        total = [sum(by_kind[k][i] for k in KINDS) for i in range(days)]
        return {"days": labels, "total": total, "by_kind": {k: v for k, v in by_kind.items() if any(v)}}

    # ── one commit, per object ──────────────────────────────────────────────
    def _commit(self, sha: str) -> dict:
        row = self.store.commit(sha) if SAFE_REV.fullmatch(sha or "") else None
        if not row:
            raise DomainError(404, "not_found", f"No commit '{sha}' in the world repo.")
        return row

    def commit_detail(self, sha: str) -> dict:
        row = self._commit(sha)
        sha = row["sha"]
        parent = self.repo.parent(sha)
        files = [f for f in row["files"] if f != "README.md"]
        specs = []
        for f in files:
            specs += [f"{parent}:{f}" if parent else f"{sha}^:{f}", f"{sha}:{f}"]
        objs = self.repo.cat_many(specs)
        changes = []
        for i, f in enumerate(files):
            (b_blob, b_text), (a_blob, a_text) = objs[2 * i], objs[2 * i + 1]
            if f.startswith("items/"):
                changes.append(self._item_change(f, b_blob, b_text, a_blob, a_text))
            elif f.endswith(".jsonl"):
                changes.append(self._log_change(f, a_blob, b_text, a_text) | {"blob_before": b_blob})
            elif f in LIST_FILES:
                changes.append(self._list_change(f, b_blob, b_text, a_blob, a_text))
            elif f.startswith("scans/"):
                changes.append(self._scan_change(f, b_blob, b_text, a_blob, a_text))
            else:
                changes.append({"object": "file", "path": f, "blob_before": b_blob, "blob_after": a_blob})
        order = {"item": 0, "log": 1, "list": 2, "scan": 3, "file": 4}
        changes.sort(key=lambda c: (order[c["object"]], c.get("name") or c["path"]))
        ev = self.event_view(self.store.event(row["event"])) if row.get("event") and self.store.event(row["event"]) else None
        # git's own words (spec 049): the message and its trailers exactly as `git show` prints them
        raw = self.repo.git("show", "-s", "--format=%B", sha, check=False)
        _, _, trailers = split_message(raw)
        back = self.store.event(row["returns"]) if row.get("returns") else None
        way_back = None
        if row.get("event") and not row.get("returns"):
            back_id = self.store.returned_by(row["event"])
            back_ev = self.store.event(back_id) if back_id else None
            way_back = back_ev.get("commit") if back_ev else None
        return self._commit_view(row) | {"parent": parent, "changes": changes, "event_detail": ev,
                                         "message": raw.rstrip("\n"), "trailers": [[k, v] for k, v in trailers.items()],
                                         "git_show": f"git -C data/world show {sha[:7]}",
                                         "returns_commit": back.get("commit") if back else None,
                                         "way_back_commit": way_back}

    def _phrase_at(self, lid: str | None, old_locations: dict[str, dict] | None = None) -> str | None:
        if not lid:
            return None
        if lid in self.locations:
            return self.short_path(lid)
        return (old_locations or {}).get(lid, {}).get("name", lid)

    def _item_change(self, path, b_blob, b_text, a_blob, a_text) -> dict:
        before = yaml.safe_load(b_text) if b_text else None
        after = yaml.safe_load(a_text) if a_text else None
        doc = after or before or {}
        lb, la = (before or {}).get("last_seen"), (after or {}).get("last_seen")
        if before is None:
            change = "created"
        elif after is None:
            change = "deleted"
        elif after.get("archived") and not before.get("archived"):
            change = "archived"
        elif la and (not lb or la["location"] != lb["location"]):
            change = "moved"
        elif la and lb and la.get("at") != lb.get("at"):
            change = "seen_again"
        else:
            change = "edited"
        fields = sorted(k for k in set(before or {}) | set(after or {})
                        if k != "last_seen" and (before or {}).get(k) != (after or {}).get(k)) if before and after else []
        return {"object": "item", "path": path, "id": doc.get("id") or path[6:-5], "name": doc.get("name"),
                "change": change, "fields": fields, "field_changes": self._field_changes(before, after),
                "from": {"id": lb["location"], "phrase": self._phrase_at(lb["location"])} if lb else None,
                "to": {"id": la["location"], "phrase": self._phrase_at(la["location"])} if la else None,
                "event": (la or {}).get("event"), "blob_before": b_blob, "blob_after": a_blob}

    FIELD_LABELS = (("name", "Name"), ("brand", "Brand"), ("model", "Model"), ("category", "Category"),
                    ("color", "Colour"), ("importance", "Importance"), ("tags", "Tags"), ("aliases", "Other names"),
                    ("notes", "Notes"), ("purchase", "Purchase"), ("product", "Product"), ("wardrobe", "Wardrobe"),
                    ("picture", "Picture"), ("pictures", "Versions"), ("collection", "Catalog"),
                    ("is_container", "Container"), ("container", "Inside"), ("inventory", "Stock & check-up"),
                    ("photo", "Photo"), ("archived", "Archived"), ("pinned", "Pinned"),
                    ("home", "Lives at"), ("owner", "Belongs to"))

    def _field_words(self, key: str, value):
        """A field's value as words, or None when it's empty."""
        if value in (None, "", [], {}):
            return None
        if key == "category":
            return " › ".join(self.category_path(value)) or value
        if key in ("tags", "aliases"):
            return ", ".join(value)
        if key in ("archived", "pinned", "is_container"):
            return "yes" if value else None
        if key == "container":
            return (self.store.item(value) or {}).get("name", value)
        if key == "inventory":
            parts = []
            if value.get("quantity") is not None:
                parts.append(f"qty {value['quantity']}" + (f" {value['unit']}" if value.get("unit") else ""))
            if value.get("min_quantity") is not None:
                parts.append(f"min {value['min_quantity']}")
            if value.get("check_every_days"):
                parts.append(f"check every {value['check_every_days']}d")
            if value.get("condition"):
                parts.append(value["condition"])
            return " · ".join(parts) or None
        if key in ("photo", "picture"):
            return f"a {key}"
        if key == "pictures":
            return f"{len(value)} version{'s' if len(value) != 1 else ''}"
        if key == "collection":
            return {"desk": "on the desk", "none": "kept off the desk"}.get(value, value)
        if key == "home":
            return self._phrase_at(value)
        if key == "owner":
            return (self.locations.get(value) or {}).get("name", value)
        if key == "importance":
            return "critical" if value == "critical" else "normal"
        if key == "purchase":
            parts = [f"{value.get('price'):.2f} {value.get('currency') or ''}".strip()
                     if value.get("price") is not None else None, value.get("date"),
                     value.get("serial") and f"S/N {value['serial']}",
                     value.get("warranty_until") and f"warranty {value['warranty_until']}",
                     "a receipt" if value.get("receipt_ref") else None]
            return " · ".join(p for p in parts if p) or None
        if key == "product":
            parts = [value.get("code") and f"code {value['code']}", *(shop_of(l["url"]) for l in value.get("links") or [])]
            return " · ".join(p for p in parts if p) or None
        if key == "wardrobe":
            parts = [value.get("size") and f"size {value['size']}", value.get("material"),
                     ", ".join(value.get("seasons") or []), ", ".join(value.get("occasions") or [])]
            return " · ".join(p for p in parts if p) or None
        return str(value)

    def _field_changes(self, before: dict | None, after: dict | None) -> list[dict]:
        """What changed, in words: Where, Seen, then each field that differs (spec 028)."""
        if after is None:
            return []
        b, a = before or {}, after
        out = []
        lb, la = b.get("last_seen") or {}, a.get("last_seen") or {}
        where_b = self.phrase(lb["location"]) if lb.get("location") else None
        where_a = self.phrase(la["location"]) if la.get("location") else None
        if where_b != where_a:
            out.append({"field": "Where", "before": where_b, "after": where_a})
        seen_b, seen_a = when_words(lb.get("at")), when_words(la.get("at"))
        if seen_b != seen_a:
            out.append({"field": "Seen", "before": seen_b, "after": seen_a})
        for key, label in self.FIELD_LABELS:
            vb, va = self._field_words(key, b.get(key)), self._field_words(key, a.get(key))
            if vb != va:
                out.append({"field": label, "before": vb, "after": va})
        return out

    def _log_change(self, path, a_blob, b_text, a_text) -> dict:
        old = set((b_text or "").splitlines())
        added = [json.loads(l) for l in (a_text or "").splitlines() if l.strip() and l not in old]
        log = path.split("/", 1)[0]
        name = lambda iid: (self.store.item(iid) or {"name": iid})["name"]  # noqa: E731
        lines = []
        for r in added:
            if "retracts" in r:
                lines.append(self._retraction_line(log, r))
            elif log == "sightings":
                lines.append(f"{name(r['item'])} → {self._phrase_at(r['location'])}")
            elif log == "uses":
                lines.append(f"{name(r['item'])}" + (f" (outfit {r['outfit']})" if r.get("outfit") else ""))
            elif log == "laundry":
                lines.append(name(r["item"]))
            elif log == "checks":
                lines.append(f"{name(r['item'])}: not at {self._phrase_at(r['location'])}")
            elif log == "events":
                lines.append(f"{r['title']} ({len(r.get('moves') or [])} items)")
            elif log == "searches":
                lines.append(self._search_line(r, name(r["item"])))
            elif log == "loans":
                lines.append(self._loan_line(r, name(r["item"])))
        return {"object": "log", "path": path, "log": log, "added": len(added), "lines": lines[:60],
                "blob_after": a_blob}

    def _retraction_line(self, log: str, r: dict) -> str:
        """"Took back: House keys → Kitchen / Counter" for a retraction (spec 028)."""
        rec = self.store.record(log, r["retracts"]) or {}
        name = (self.store.item(rec.get("item") or r.get("item") or "") or {}).get("name") \
            or rec.get("item") or r.get("item") or "something"
        if log == "sightings":
            return f"Took back: {name} → {self._phrase_at(rec.get('location'))}"
        if log == "checks":
            return f"Took back: {name} not at {self._phrase_at(rec.get('location'))}"
        if log == "laundry":
            return f"Took back: washed {name}"
        if log == "events":
            return f"Took back: {rec.get('title', 'an event')}"
        if log == "searches":
            return f"Took back: the search for {name}"
        if log == "loans":
            return f"Took back: {self._loan_line(rec, name)}" if rec else f"Took back: a loan of {name}"
        return f"Took back: used {name}"

    def _loan_line(self, rec: dict, name: str) -> str:
        """"Drill: lent to Sam, due Fri 9 Oct", "Tent: borrowed from Priya", "Drill: back from Sam" (spec 034)."""
        from .belongings import due_words
        who = (self.locations.get(rec.get("person") or "") or {}).get("name", "someone")
        if rec.get("closes"):
            loan = self.store.record("loans", rec["closes"]) or {}
            return f"{name}: back from {who}" if loan.get("direction") != "in" else f"{name}: given back to {who}"
        due = f", due {due_words(rec['due'])}" if rec.get("due") else ""
        return f"{name}: {'lent to' if rec.get('direction') == 'out' else 'borrowed from'} {who}{due}"

    def _search_line(self, rec: dict, name: str) -> str:
        """"Passport: found in your bag after 3 stops", "Passport: looked in 4 places, not found" (spec 033)."""
        n = len(rec.get("stops") or [])
        if rec.get("result") == "found":
            how = ", the first place you looked" if n == 1 else f" after {n} stops"
            return f"{name}: found {where_words(self._place_words(rec.get('found_at')))}{how}"
        return f"{name}: looked in {n} {'place' if n == 1 else 'places'}, not found"

    def _list_change(self, path, b_blob, b_text, a_blob, a_text) -> dict:
        before = {d["id"]: d for d in (yaml.safe_load(b_text) or [])} if b_text else {}
        after = {d["id"]: d for d in (yaml.safe_load(a_text) or [])} if a_text else {}
        label = lambda d: d.get("name") or d["id"]  # noqa: E731
        changed = []
        for i in after.keys() & before.keys():
            if after[i] != before[i]:
                keys = sorted(k for k in set(after[i]) | set(before[i]) if after[i].get(k) != before[i].get(k))
                changed.append({"id": i, "name": label(after[i]), "fields": keys})
        return {"object": "list", "path": path, "noun": LIST_FILES[path],
                "added": [{"id": i, "name": label(after[i])} for i in after if i not in before],
                "removed": [{"id": i, "name": label(before[i])} for i in before if i not in after],
                "changed": sorted(changed, key=lambda c: c["name"]), "blob_before": b_blob, "blob_after": a_blob}

    def _scan_change(self, path, b_blob, b_text, a_blob, a_text) -> dict:
        before = {s["id"]: s for s in (yaml.safe_load(b_text) or {}).get("shots", [])} if b_text else {}
        after = {s["id"]: s for s in (yaml.safe_load(a_text) or {}).get("shots", [])} if a_text else {}
        room = path[len("scans/"):-len(".yaml")]
        return {"object": "scan", "path": path, "room": room, "name": self._phrase_at(room),
                "added": sum(1 for i in after if i not in before), "removed": sum(1 for i in before if i not in after),
                "placed": sum(1 for i in after if i in before and after[i].get("pose") != before[i].get("pose")),
                "blob_before": b_blob, "blob_after": a_blob}

    # ── time travel ─────────────────────────────────────────────────────────
    def world_at(self, sha: str) -> dict:
        """Where every item was right after this commit, next to where it is now."""
        row = self._commit(sha)
        sha = row["sha"]
        files = self.repo.tree_files(sha, "items")
        objs = self.repo.cat_many([f"{sha}:{f}" for f in files] + [f"{sha}:locations.yaml"])
        old_locs = {l["id"]: l for l in (yaml.safe_load(objs[-1][1] or "[]") or [])}
        retracted = {r["retracts"] for r in self.store.retractions() if r["log"] == "sightings"}
        rows = []
        for (blob, text) in objs[:-1]:
            then = yaml.safe_load(text) if text else None
            if not then or then.get("archived"):
                continue
            cur = self.store.item(then["id"])
            lt, ln = then.get("last_seen"), (cur or {}).get("last_seen")
            if lt and lt.get("sighting") in retracted:
                # An undone sighting never happened (spec 028): the place then is the newest live
                # sighting from a commit up to this one.
                best = newest_sighting(self.store.live_sightings_up_to(then["id"], row["ord"]))
                lt = {"location": best["location"], "at": best["seen_at"]} if best else None
            rows.append({
                "item": {"id": then["id"], "name": then["name"], "exists": bool(cur)},
                "then": {"location": lt["location"], "phrase": self._phrase_at(lt["location"], old_locs),
                         "at": lt["at"]} if lt else None,
                "now": {"location": ln["location"], "phrase": self._phrase_at(ln["location"]), "at": ln["at"]}
                if ln else None,
                "moved_since": bool(lt and ln and lt["location"] != ln["location"]),
                "blob": blob})
        rows.sort(key=lambda r: (not r["moved_since"], r["item"]["name"].lower()))
        return {"commit": self._commit_view(row), "items": rows,
                "moved_since": sum(r["moved_since"] for r in rows), "total": len(rows)}
