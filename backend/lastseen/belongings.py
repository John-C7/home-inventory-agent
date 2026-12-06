"""Homes and loans (spec 034): where a thing belongs, and who has it.

    PATCH /api/items/scissors {home}        → `item: home Scissors → Kitchen / Counter / Drawer 1` (catalogue)
    GET   /api/organise                     → out_of_place: things away from home for more than an hour
    POST  /api/put-back {items?}            → one commit, a sighting at each thing's home: `put back: 3 items`
    POST  /api/loans {item, person, …}      → `lent: Drill → Sam` (a sighting at the person + the loan record),
                                              or `borrowed: Tent ← Priya` (the tent's `owner`, + the record)
    POST  /api/loans/{id}/return {to?}      → `returned: Drill ← Sam` / `gave back: Tent → Priya` (+ a close record)
    GET   /api/loans?open=1                 → what's out on loan and what you borrowed, overdue first

A person is a place of kind `person` under Home ("With Sam"), named as you typed it, with no contact details. A loan
is a sighting at the person (so every answer is right at once) plus an append-only record in
`loans/YYYY/MM/DD.jsonl` that says who, which way, when it's due and where it came from (ADR-0015). Getting it back
appends a close record `{id: "lc_…", closes: <loan id>}`; a loan is open while no live close record names it, so
undoing a return (ADR-0013) opens the loan again.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from .errors import DomainError
from .util import iso, new_id, now, parse_dt, parse_when, slugify

DIRECTIONS = ("out", "in")
PERSON_MAX = 40
OUT_OF_PLACE_HOURS = 1        # a thing put down a minute ago isn't out of place yet
MAX_LOAN_ITEMS = 20
MAX_PUT_BACK = 200            # MAX_BULK
# A display name only: an email address, a phone number or a link is contact data lastseen doesn't keep.
CONTACT = re.compile(r"@|https?://|www\.|\.(?:com|org|net)\b|\d[\d\s().+/-]{5,}\d", re.IGNORECASE)
NAME_LEAD = re.compile(r"^(?:(?:my|the|our)\s+)+", re.IGNORECASE)
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december")
_DAY_MONTH = re.compile(r"^(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([a-z]+)$")
_MONTH_DAY = re.compile(r"^([a-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?$")


# ── pure helpers ────────────────────────────────────────────────────────────
def _month(word: str) -> int | None:
    if len(word) < 3:
        return None
    return next((i + 1 for i, m in enumerate(MONTHS) if m.startswith(word)), None)


def _weekday(word: str) -> int | None:
    if len(word) < 3:
        return None
    return next((i for i, d in enumerate(WEEKDAYS) if d.startswith(word)), None)


def _this_or_next_year(today: date, month: int, day: int) -> date | None:
    for year in (today.year, today.year + 1):
        try:
            d = date(year, month, day)
        except ValueError:
            return None
        if d >= today:
            return d
    return None


def parse_due(text: str, today: date) -> date | None:
    """A due date from words: a weekday is the coming one (on a Friday, "friday" is next week's), "tomorrow",
    "next week", "2026-10-09", "9 oct", "oct 9", "9th October"; a day and month already past is next year's.
    None for anything else. Pure."""
    t = " ".join(str(text or "").lower().replace(",", " ").split()).strip(" .!")
    t = re.sub(r"^(?:(?:on|by|the|this|until|till|til)\s+)+", "", t)
    if not t:
        return None
    if t == "today":
        return today
    if t == "tomorrow":
        return today + timedelta(days=1)
    if t in ("next week", "a week", "in a week", "one week"):
        return today + timedelta(days=7)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
        try:
            return date.fromisoformat(t)
        except ValueError:
            return None
    word = t[5:] if t.startswith("next ") else t        # "next friday" is the coming Friday too
    wd = _weekday(word) if " " not in word else None
    if wd is not None:
        return today + timedelta(days=(wd - today.weekday() - 1) % 7 + 1)
    m = _DAY_MONTH.match(t)
    if m and _month(m.group(2)):
        return _this_or_next_year(today, _month(m.group(2)), int(m.group(1)))
    m = _MONTH_DAY.match(t)
    if m and _month(m.group(1)):
        return _this_or_next_year(today, _month(m.group(1)), int(m.group(2)))
    return None


def person_name(text: str) -> str:
    """How a typed name is kept: "my mum" → "Mum", "aunt jo" → "Aunt Jo"; a name with capitals stays as typed."""
    name = NAME_LEAD.sub("", " ".join(str(text or "").split())).strip(" .,!?")
    if name and name == name.lower():
        name = " ".join(w[:1].upper() + w[1:] for w in name.split(" "))
    return name


def check_person_name(name: str) -> str:
    if not 1 <= len(name) <= PERSON_MAX:
        raise DomainError(422, "validation_error", f"A person's name is 1–{PERSON_MAX} characters.", field="person")
    if CONTACT.search(name):
        raise DomainError(422, "validation_error",
                          "Just a name, please: lastseen doesn't keep email addresses, phone numbers or links.",
                          field="person")
    return name


def due_words(due: str | None) -> str:
    """"Fri 9 Oct" for a commit body and a diary line."""
    if not due:
        return ""
    d = date.fromisoformat(due)
    return f"{d:%a} {d.day} {d:%b}" + (f" {d.year}" if d.year != date.today().year else "")


def local_date(value: str | datetime) -> date:
    return parse_dt(value).astimezone().date()


class BelongingsMixin:
    # ══ homes ═══════════════════════════════════════════════════════════════
    def _home_value(self, value) -> str | None:
        """A thing's home, checked: a place in your home or away, not Home, Somewhere else or a person."""
        if value is None or value == "":
            return None
        if not isinstance(value, str) or value not in self.locations:
            raise DomainError(422, "unknown_place", f"No place called '{value}'.", field="home")
        kind = self.locations[value]["kind"]
        if kind == "home":
            raise DomainError(422, "too_vague", "Pick the room or the spot where it lives, not the whole home.",
                              field="home")
        if value == "elsewhere":
            raise DomainError(422, "validation_error", "Somewhere else can't be a home. Pick a place you know.",
                              field="home")
        if kind == "person":
            raise DomainError(422, "use_loans", "A person isn't a home for a thing. To lend it, use Lend….",
                              field="home")
        return value

    def _owner_value(self, value) -> str | None:
        if value is None or value == "":
            return None
        if not isinstance(value, str) or self.locations.get(value, {}).get("kind") != "person":
            raise DomainError(422, "not_a_person", f"'{value}' isn't a person you lent to or borrowed from.",
                              field="owner")
        return value

    def home_words(self, lid: str | None) -> str:
        return self.short_path(lid) if lid else ""

    def _within(self, lid: str | None, place: str) -> bool:
        return bool(lid) and lid in self.locations and place in self.ancestors(lid)

    def is_person(self, lid: str | None) -> bool:
        return bool(lid) and self.locations.get(lid, {}).get("kind") == "person"

    def away_from_home(self, doc: dict) -> bool:
        """It has a home, it was seen, and not in its home or with someone."""
        home, last = doc.get("home"), doc.get("last_seen")
        if not home or not last or home not in self.locations:
            return False
        return not self._within(last["location"], home) and not self.is_person(last["location"])

    def _on_open_trip(self, last: dict) -> bool:
        """Its last sighting is a trip's that hasn't come back yet (the Out card asks about those)."""
        eid = last.get("event")
        if not eid:
            return False
        ev = self.store.event(eid)
        return bool(ev and not ev.get("retracted") and not ev.get("returns") and not self.store.returned_by(eid))

    def out_of_place(self, items: list[dict], views: dict[str, dict], t: datetime | None = None) -> list[dict]:
        """Things away from home for more than an hour, not with someone and not on an open trip; by home, then the
        longest away first."""
        t = t or now()
        cutoff = t - timedelta(hours=OUT_OF_PLACE_HOURS)
        rows = []
        for d in items:
            last = d.get("last_seen")
            if not self.away_from_home(d) or parse_dt(last["at"]) > cutoff or self._on_open_trip(last):
                continue
            rows.append(views[d["id"]] | {"since": last["at"]})
        rows.sort(key=lambda r: (self.home_words(r["home"]).lower(), r["since"], r["name"].lower()))
        return rows

    def put_back(self, data: dict, when: datetime | None = None) -> dict:
        """One commit with a sighting at each thing's home. Without `items`, everything out of place."""
        ids = data.get("items")
        with self._lock:
            skipped: list[dict] = []
            if ids is None:
                items = self.store.items()
                views = {d["id"]: {"id": d["id"], "name": d["name"], "home": d.get("home")} for d in items}
                docs = [self._item(r["id"]) for r in self.out_of_place(items, views, when)]
                if not docs:
                    raise DomainError(409, "nothing_to_put_back", "Everything that has a home is at home.")
            else:
                if not isinstance(ids, list) or not ids:
                    raise DomainError(422, "validation_error", "Choose at least one thing to put back.", field="items")
                ids = list(dict.fromkeys(ids))
                if len(ids) > MAX_PUT_BACK:
                    raise DomainError(422, "validation_error", f"Put back at most {MAX_PUT_BACK} things at once.")
                docs = []
                for iid in ids:
                    doc = self._item(iid)
                    if not doc.get("home") or doc["home"] not in self.locations:
                        raise DomainError(422, "no_home", f"{doc['name']} has no home yet. Set Lives at on its page first.",
                                          item=iid)
                    last = doc.get("last_seen") or {}
                    if self.is_person(last.get("location")):
                        raise DomainError(409, "on_loan", f"{doc['name']} is {self.phrase(last['location']).lower()}. "
                                          "Use Got it back when you have it.", item=iid)
                    if self._within(last.get("location"), doc["home"]):
                        skipped.append({"id": iid, "name": doc["name"]})
                        continue
                    docs.append(doc)
                if not docs:
                    names = " and ".join(s["name"] for s in skipped)
                    raise DomainError(409, "nothing_to_put_back",
                                      f"{names} {'is' if len(skipped) == 1 else 'are'} already where "
                                      f"{'it lives' if len(skipped) == 1 else 'they live'}.")
            pairs = [self._sighting_record({"item": d["id"], "location": d["home"], "source": "placed",
                                            "note": "put back"}, when) for d in docs]
            moved = [{"id": d["id"], "name": d["name"], "from": (d.get("last_seen") or {}).get("location"),
                      "to": d["home"], "phrase": self.phrase(d["home"])} for d in docs]
            message = (f"put back: {docs[0]['name']} → {self.short_path(docs[0]['home'])}" if len(docs) == 1
                       else f"put back: {len(docs)} items")
            sha = self._write_sightings(pairs, message, when, force_body=True)
        return {"count": len(docs), "commit": sha, "items": moved, "skipped": skipped}

    def set_homes(self, ids: list[str], home, when: datetime | None = None) -> dict:
        """One catalogue commit giving every thing in `ids` the same home (the quick log's "scissors and tape live in
        the drawer"). Things that already live there are left alone."""
        home = self._home_value(home)
        with self._lock:
            docs = [self._item(i) for i in dict.fromkeys(ids)]
            changed = [d | {"home": home} for d in docs if d.get("home") != home]
            if not changed:
                return {"commit": None, "items": [d["id"] for d in docs]}
            n = [d["name"] for d in changed]
            names = (n[0] if len(n) == 1 else ", ".join(n[:-1]) + " and " + n[-1]) if len(n) <= 3 else f"{len(n)} items"
            message = (f"item: home {names} → {self.short_path(home)}" if home
                       else f"item: no home for {names}")
            sha = self._write_items(changed, message, when)
        return {"commit": sha, "items": [d["id"] for d in docs]}

    # ══ people ══════════════════════════════════════════════════════════════
    def resolve_person(self, value) -> tuple[str | None, str, bool]:
        """(person id or None when new, name, new) for a person's id or a typed name. Names match people you
        know whatever their case; another kind of place is refused."""
        if not isinstance(value, str) or not value.strip():
            raise DomainError(422, "validation_error", "Say who has it.", field="person")
        raw = value.strip()
        loc = self.locations.get(raw)
        if loc:
            if loc["kind"] == "person":
                return raw, loc["name"], False
            raise DomainError(422, "not_a_person", f"{loc['name']} is a place, not a person. Type who has it.",
                              field="person")
        name = check_person_name(person_name(raw))
        for lid, l in self.locations.items():
            if l["kind"] == "person" and l["name"].casefold() == name.casefold():
                return lid, l["name"], False
        return None, name, True

    def people(self) -> list[dict]:
        return sorted((l for l in self.locations.values() if l["kind"] == "person"), key=lambda l: l["name"].lower())

    # ══ loans ═══════════════════════════════════════════════════════════════
    def _loan_sighting(self, iid: str, person: str, at: datetime, recorded: datetime, note: str) -> dict:
        """The sighting at a person: only a loan writes one (`_sighting_fields` refuses a person)."""
        return {"id": new_id("s", at), "item": iid, "location": person, "seen_at": iso(at), "recorded_at": iso(recorded),
                "source": "placed", "confidence": 1.0, "note": note, "photo": None}

    def _due_value(self, value, at: datetime) -> str | None:
        if value in (None, ""):
            return None
        try:
            due = date.fromisoformat(str(value)[:10]) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)) else None
        except ValueError:
            due = None
        if due is None:
            raise DomainError(422, "validation_error", "due is a date like 2026-10-09.", field="due")
        if due < at.astimezone().date():
            raise DomainError(422, "validation_error", "The date you want it back can't be before the loan.", field="due")
        return due.isoformat()

    def lend(self, data: dict, when: datetime | None = None) -> dict:
        """Lend (`direction: out`) or borrow (`in`) one or more things, in one commit. A new name creates the person
        in the same commit."""
        direction = data.get("direction") or "out"
        if direction not in DIRECTIONS:
            raise DomainError(422, "validation_error", "direction is out (you lent it) or in (you borrowed it).",
                              field="direction")
        ids = data.get("items") if data.get("items") is not None else [data.get("item")]
        ids = [i for i in dict.fromkeys(ids or []) if i]
        if not ids:
            raise DomainError(422, "validation_error", "Choose the thing you lent or borrowed.", field="item")
        if len(ids) > MAX_LOAN_ITEMS:
            raise DomainError(422, "validation_error", f"Lend at most {MAX_LOAN_ITEMS} things at once.")
        recorded = when or now()
        at = parse_when(data["at"], "at") if data.get("at") else recorded
        if at > recorded + timedelta(minutes=5):
            raise DomainError(422, "validation_error", "A loan can't start in the future.", field="at")
        due = self._due_value(data.get("due"), at)
        note = " ".join(str(data.get("note") or "").split())[:200]
        where = data.get("location") or None
        if where and direction == "out":
            raise DomainError(422, "validation_error", "A thing you lent is with the person: leave out location.",
                              field="location")
        with self._lock:
            pid, name, new = self.resolve_person(data.get("person"))
            docs = [self._item(i) for i in ids]
            open_loans = self.store.open_loans_by_item()
            for d in docs:
                owner = d.get("owner")
                if owner and (direction == "out" or owner != pid):
                    whose = self.locations.get(owner, {}).get("name", "someone else")
                    raise DomainError(409, "not_yours", f"{d['name']} is {whose}'s. Give it back to {whose} instead."
                                      if direction == "out" else f"{d['name']} is already {whose}'s.", item=d["id"])
                loan = open_loans.get(d["id"])
                if loan:
                    who = self.locations.get(loan["person"], {}).get("name", "someone")
                    raise DomainError(409, "already_on_loan",
                                      f"{d['name']} is already {'with ' + who if loan['direction'] == 'out' else 'borrowed from ' + who}."
                                      f" {'Use Got it back' if loan['direction'] == 'out' else 'Give it back'} first.",
                                      loan=loan["id"], item=d["id"])
                last = d.get("last_seen")
                if direction == "out" and last and parse_dt(last["at"]) > at:
                    raise DomainError(422, "validation_error",
                                      f"{d['name']} was seen {self.phrase(last['location']).lower()} after that. "
                                      "Lend it from now, or pick a later time.", field="at", item=d["id"])
                if d.get("is_container"):
                    for kid in self._contained_descendants(d["id"]):
                        if kid.get("owner") and direction == "out":
                            whose = self.locations.get(kid["owner"], {}).get("name", "someone else")
                            raise DomainError(409, "not_yours",
                                              f"{d['name']} holds {kid['name']} ({whose}'s). Take it out first.",
                                              item=d["id"])
            new_locs = None
            if new:
                pid = self._unique(slugify(name, "person"), set(self.locations))
                person = {"id": pid, "name": name, "kind": "person", "parent": "home", "phrase": None,
                          "search_cost_s": None, "notes": ""}
                new_locs = [*self.store.get_list("locations"), person]
                self.locations[pid] = person            # so the commit's body can name them; reloaded below
            try:
                recs, pairs, patches = [], [], {}
                for d in docs:
                    rec = {"id": new_id("l", at), "item": d["id"], "person": pid, "direction": direction, "at": iso(at),
                           "due": due, "from": self._place_at(d["id"], at) if direction == "out" else None,
                           "note": note, "recorded_at": iso(recorded)}
                    recs.append(rec)
                    if direction == "out":
                        pairs.append((self._loan_sighting(d["id"], pid, at, recorded, f"lent to {name}"), d))
                    else:
                        patches[d["id"]] = {"owner": pid}
                        if where:
                            pairs.append(self._sighting_record({"item": d["id"], "location": where, "seen_at": iso(at),
                                                                "note": f"borrowed from {name}"}, when))
                what = docs[0]["name"] if len(docs) == 1 else f"{len(docs)} items"
                message = f"lent: {what} → {name}" if direction == "out" else f"borrowed: {what} ← {name}"

                def extra(tx):
                    if direction == "in" and not where:
                        tx.body.extend(f"- {d['name']}: borrowed from {name}" for d in docs)
                    if due:
                        tx.body.append(f"- due {due_words(due)}")
                    if new:
                        tx.body.append(f"- new person: {name}")
                        tx.write_yaml("locations.yaml", new_locs)
                    tx.append_jsonl(f"loans/{at.astimezone():%Y/%m/%d}.jsonl", recs)

                sha = self._write_sightings(pairs, message, when, extra=extra, patches=patches, force_body=True)
            except Exception:
                self._reload()
                raise
            self.store.add_loans(recs, sha)
            if new:
                self.store.put_list("locations", new_locs, sha)
                self._reload()
        t = now()
        views = [self.loan_view(self.store.loan(r["id"]), t) for r in recs]
        return {"loan": views[0], "loans": views, "commit": sha, "created_person": new,
                "person": {"id": pid, "name": name, "phrase": self.phrase(pid)}}

    def return_loan(self, loan_id: str, data: dict | None = None, when: datetime | None = None) -> dict:
        """Got it back (a loan out: to `to`, else its home, else where it was before) or gave it back (a loan in: to
        its owner). One commit: the sighting and the close record."""
        data = data or {}
        with self._lock:
            loan = self.store.loan(loan_id) if isinstance(loan_id, str) else None
            if not loan:
                raise DomainError(404, "not_found", f"No loan called '{loan_id}'.")
            # An archived thing can still come back: otherwise its loan would stay open for good.
            doc = self._item(loan["item"], allow_archived=True)
            who = self.locations.get(loan["person"], {}).get("name", "them")
            if loan["closed_at"]:
                raise DomainError(409, "already_returned",
                                  f"{'You got ' + doc['name'] + ' back' if loan['direction'] == 'out' else 'You gave ' + doc['name'] + ' back'}"
                                  f" on {local_date(loan['closed_at']):%a} {local_date(loan['closed_at']).day} "
                                  f"{local_date(loan['closed_at']):%b}.", closed_by=loan["closed_by"])
            recorded = when or now()
            at = parse_when(data["at"], "at") if data.get("at") else recorded
            if at > recorded + timedelta(minutes=5):
                raise DomainError(422, "validation_error", "That can't be in the future.", field="at")
            if at < parse_dt(loan["at"]):
                raise DomainError(422, "validation_error", "That's before the loan started.", field="at")
            if loan["direction"] == "out":
                to = data.get("to") or next((p for p in (doc.get("home"), loan.get("from"))
                                             if p and p in self.locations and not self.is_person(p)), None)
                if not to:
                    raise DomainError(422, "validation_error", f"Say where {doc['name']} is now.", field="to")
                rec = {**self._sighting_fields({"location": to, "seen_at": iso(at), "source": "placed",
                                                "note": f"back from {who}"}, when), "item": doc["id"]}
                message = f"returned: {doc['name']} ← {who}"
            else:
                to = loan["person"]
                if to not in self.locations:
                    raise DomainError(409, "person_gone", f"The person {doc['name']} came from was deleted.")
                rec = self._loan_sighting(doc["id"], to, at, recorded, f"given back to {who}")
                message = f"gave back: {doc['name']} → {who}"
            close = {"id": new_id("lc", at), "closes": loan["id"], "item": doc["id"], "person": loan["person"],
                     "at": iso(at), "recorded_at": iso(recorded)}

            def extra(tx):
                tx.append_jsonl(f"loans/{at.astimezone():%Y/%m/%d}.jsonl", [close])

            sha = self._write_sightings([(rec, doc)], message, when, extra=extra, force_body=True)
            self.store.add_loans([close], sha)
        return {"loan": self.loan_view(self.store.loan(loan["id"])), "commit": sha, "to": to, "phrase": self.phrase(to)}

    # ══ reading ═════════════════════════════════════════════════════════════
    def loan_brief(self, loan: dict | None, t: datetime | None = None) -> dict | None:
        """What an item view says about its open loan."""
        if not loan:
            return None
        today = (t or now()).astimezone().date()
        person = self.locations.get(loan["person"]) or {}
        due = loan.get("due")
        return {"id": loan["id"], "person": loan["person"], "person_name": person.get("name", "someone"),
                "direction": loan["direction"], "at": loan["at"], "due": due,
                "days": max(0, (today - local_date(loan["at"])).days),
                "overdue_days": max(0, (today - date.fromisoformat(due)).days) if due else None}

    def loan_view(self, loan: dict, t: datetime | None = None) -> dict:
        doc = self.store.item(loan["item"]) or {"id": loan["item"], "name": loan["item"], "category": "other"}
        person = self.locations.get(loan["person"])
        brief = self.loan_brief(loan, t) or {}
        if loan.get("closed_at"):
            brief["overdue_days"] = None if not loan.get("due") else 0
        return {k: v for k, v in loan.items() if k not in ("commit", "closed_by")} | {
            "commit": loan.get("commit"), "closed_at": loan.get("closed_at"), "closed_by": loan.get("closed_by"),
            "item": self._lite(doc) | {"archived": bool(doc.get("archived")), "home": doc.get("home")},
            "person": {"id": loan["person"], "name": person["name"] if person else "a deleted person",
                       "phrase": self.phrase(loan["person"])},
            "days": brief.get("days"), "overdue_days": brief.get("overdue_days")}

    def loan_views(self, open_only: bool = False) -> list[dict]:
        """Open loans first: overdue ones first (the most overdue first), then the longest out; then the closed ones,
        newest first."""
        t = now()
        rows = [self.loan_view(l, t) for l in self.store.loans(open_only=open_only)]
        open_rows = sorted((r for r in rows if not r["closed_at"]),
                           key=lambda r: (-(r["overdue_days"] or 0), r["at"], r["id"]))
        closed = sorted((r for r in rows if r["closed_at"]), key=lambda r: r["closed_at"], reverse=True)
        return open_rows + closed

    def open_loans_for(self, person: str) -> int:
        return sum(1 for l in self.store.loans(open_only=True) if l["person"] == person)
