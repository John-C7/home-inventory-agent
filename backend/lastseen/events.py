"""Events (spec 021): one real-world moment, one commit, one blob per object.

"Going to the office by car" moves a wallet, keys and a charger. That is one event, and it is
recorded as exactly **one commit** that:
- appends the event record to `events/YYYY/MM/DD.jsonl` (title, kind, when, every move from → to),
- appends one sighting per object (each carries `event: <id>`),
- rewrites each moved item's `items/<id>.yaml` (each gets its own new blob, whose `last_seen`
  names the event),
and whose message lists every move and ends with `Kind: event`, `Event: <id>` and `Items:`
trailers. So `git show <commit>` is the whole trip, and `git log --grep "Event: e_…"` finds it.

Ways in:
- **Manual**: pick the items and where they went.
- **Routines** (`routines.yaml`): saved events like "Gym" or "Office by car", run in one tap.
- **From a photo**: the photo's capture time (EXIF DateTimeOriginal, read before the photo is
  stripped) becomes the event time, and the photo is kept as evidence on every sighting.
  lastseen can't recognise objects in photos yet (spec 009), so you tick what's in it.
- **Typed**: "going to the gym with water bottle and gym card", "off to tennis", "back home".
- **The way back**: `return_event` moves everything that is still where the event put it back
  to where it was before, as a second event.

Before you go (spec 032): a routine's dry run says what moves from where, and the leaving guard
(`leaving_check`) what you'd probably miss: a critical thing that has gone out before, a thing that came on
most recent runs, or a thing on a list that packs into where you're going. `open_events` are the trips
that still have things away, and `routine_rhythm` counts runs per local ISO week.
"""
from __future__ import annotations

import io
from collections import Counter
from datetime import date, datetime, timedelta

from PIL import ExifTags, Image

from .errors import DomainError
from .photos import PhotoError, normalise_upload, store_photo
from .util import ago_words, iso, new_id, now, parse_dt, parse_when, slugify

EVENT_KINDS = ("trip", "sport", "errand", "tidy", "other")
EVENT_SOURCES = {"manual", "photo", "routine", "typed", "return"}
MAX_MOVES = 60
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
OPEN_HOURS = 72             # a trip still counts as "you're out" for three days (spec 032)
SUGGEST_RUNS = 5            # "suggested additions": on at least 3 of the last 5 runs
SUGGEST_MIN = 3


def usual_companions(past_runs: list[dict], taken_ids, n: int = 5, share: float = 0.6,
                     min_runs: int = 2) -> list[dict]:
    """Things that came on at least `share` of the last `n` runs (newest first) and aren't in `taken_ids`:
    "you usually also take the gym card". Fewer than `min_runs` runs aren't a habit yet. Pure."""
    runs = past_runs[:n]
    if len(runs) < min_runs:
        return []
    counts = Counter(i for run in runs for i in {m["item"] for m in run.get("moves") or []})
    taken = set(taken_ids)
    out = [{"item": i, "share": round(c / len(runs), 2), "count": c, "of": len(runs)}
           for i, c in counts.items() if i not in taken and c / len(runs) >= share - 1e-9]
    return sorted(out, key=lambda r: (-r["count"], r["item"]))


def routine_rhythm(run_times: list[datetime], today: date) -> dict:
    """Runs per local ISO week (spec 032): `last_8_weeks` (oldest first, this week last), `streak_weeks`
    (weeks in a row with a run, ending this week, or last week when this one has none yet), `per_week` (runs
    in the last 28 days ÷ 4) and `usual_days` (weekdays with at least 2 runs in those 8 weeks). Pure."""
    days = [t.astimezone().date() for t in run_times]
    monday = today - timedelta(days=today.weekday())
    weeks = Counter((d - timedelta(days=d.weekday())) for d in days)
    last_8 = [weeks.get(monday - timedelta(weeks=7 - i), 0) for i in range(8)]
    start = monday if weeks.get(monday) else monday - timedelta(weeks=1)
    streak = 0
    while weeks.get(start - timedelta(weeks=streak)):
        streak += 1
    recent = sum(1 for d in days if today - timedelta(days=27) <= d <= today)
    since = monday - timedelta(weeks=7)
    by_day = Counter(d.weekday() for d in days if since <= d <= today)
    return {"per_week": round(recent / 4, 2), "streak_weeks": streak, "last_8_weeks": last_8,
            "usual_days": [WEEKDAYS[w] for w in range(7) if by_day.get(w, 0) >= 2]}


def exif_taken_at(data: bytes) -> datetime | None:
    """DateTimeOriginal (+ OffsetTimeOriginal), read before the photo is re-encoded without EXIF.
    Without an offset the camera's clock is taken as this machine's local time."""
    try:
        exif = Image.open(io.BytesIO(data)).getexif().get_ifd(ExifTags.IFD.Exif)
        raw = exif.get(36867) or exif.get(36868)
        if not raw:
            return None
        dt = datetime.strptime(str(raw).strip(), "%Y:%m:%d %H:%M:%S")
        offset = exif.get(36881)
        if offset:
            dt = datetime.fromisoformat(dt.isoformat() + str(offset).strip())
        return parse_dt(dt)
    except Exception:  # noqa: BLE001 — EXIF is best effort
        return None


class EventsMixin:
    # ══ writing ═════════════════════════════════════════════════════════════
    def create_event(self, data: dict, when: datetime | None = None, save_routine: bool = False) -> dict:
        """With `save_routine`, the routine is checked first and `routines.yaml` is written in the
        event's own commit, so a refused routine never leaves an event behind (B-07, SC-040-10)."""
        title = " ".join(str(data.get("title") or "").split())
        if not 1 <= len(title) <= 80:
            raise DomainError(422, "validation_error", "Give the event a title of 1–80 characters.")
        kind = data.get("kind") or "other"
        if kind not in EVENT_KINDS:
            raise DomainError(422, "validation_error", f"kind is one of {', '.join(EVENT_KINDS)}.")
        source = data.get("source") or ("photo" if data.get("photo") else "manual")
        if source not in EVENT_SOURCES:
            raise DomainError(422, "validation_error", f"source is one of {', '.join(sorted(EVENT_SOURCES))}.")
        recorded = when or now()
        at = parse_when(data["at"], "at") if data.get("at") else recorded
        if at > recorded + timedelta(minutes=5):
            raise DomainError(422, "validation_error", "An event can't be in the future.")
        place = data.get("place") or None
        if place:
            self._event_place(place)
        moves_in = data.get("moves")
        if moves_in is None:
            moves_in = [{"item": i} for i in data.get("items") or []]
        if not moves_in:
            raise DomainError(422, "validation_error", "Choose at least one thing that moved.")
        if len(moves_in) > MAX_MOVES:
            raise DomainError(422, "validation_error", f"An event moves at most {MAX_MOVES} things.")
        self._check_photo(data.get("photo"))
        eid = new_id("e", at)
        note = " ".join(str(data.get("note") or "").split())[:200]
        pairs, moves, seen, already = [], [], set(), 0
        for m in moves_in:
            iid = (m or {}).get("item") or ""
            if iid in seen:
                continue
            seen.add(iid)
            item = self._item(iid)
            to = m.get("to") or place
            if not to:
                raise DomainError(422, "validation_error", f"Say where {item['name']} went.", item=iid)
            self._event_place(to)
            rec, _ = self._sighting_record({"item": iid, "location": to, "seen_at": iso(at),
                                            "source": "photo" if data.get("photo") else "placed",
                                            "photo": data.get("photo"), "note": title}, when)
            rec["event"] = eid
            was = self._place_at(iid, at)
            if was and (was == to or to in self.ancestors(was)):
                already += 1
            moves.append({"item": iid, "from": was, "to": to, "sighting": rec["id"]})
            pairs.append((rec, item))
        doc = {"id": eid, "title": title, "kind": kind, "at": iso(at), "recorded_at": iso(recorded),
               "place": place, "moves": moves, "photo": data.get("photo") or None, "note": note,
               "source": source, "routine": data.get("routine") or None, "returns": data.get("returns") or None}
        noun = "item" if len(moves) == 1 else "items"
        routine = None
        if save_routine:
            # A routine name is at most 60 characters and an event title 80: keep the first 60.
            routine = self._routine_fields(
                {"name": title[:60], "kind": kind, "place": place,
                 "items": [{"item": m["item"], "to": m["to"] if m["to"] != place else None} for m in moves]},
                {"id": "", "name": "", "kind": "other", "place": None, "items": [], "notes": "",
                 "created_at": iso(recorded)})
        routines: list[dict] = []

        def extra(tx):
            if routine:                         # under the world lock: the id sees every routine
                routine["id"] = self._unique(slugify(routine["name"], "routine"), set(self.routines))
                routines.extend([*self.store.get_list("routines"), routine])
                tx.write_yaml("routines.yaml", routines)
                doc["routine"] = doc["routine"] or routine["id"]      # this event is its first run
            tx.append_jsonl(f"events/{at.astimezone():%Y/%m/%d}.jsonl", [doc])

        with self._lock:
            sha = self._write_sightings(pairs, f"event: {title} ({len(moves)} {noun})", when, event=eid, extra=extra)
            self.store.add_event(doc, sha)
            if routine:
                self.store.put_list("routines", routines, sha)
                self._reload()
        # The message after a run says "Gym: 2 moved, 1 already there" (spec 028).
        out = self.event_view(self.store.event(eid)) | {"commit": sha, "moved": len(moves) - already,
                                                         "already_there": already}
        return out | {"routine_created": routine["id"]} if routine else out

    def _place_at(self, iid: str, at: datetime) -> str | None:
        """Where the item was last seen at or before `at`: an event typed in later, or taken
        from an old photo, moves things from where they were then, not from where they are now."""
        rows = self.store.sightings_for(iid)                       # in the order they were recorded
        before = [(parse_dt(r["seen_at"]), i, r) for i, r in enumerate(rows) if parse_dt(r["seen_at"]) <= at]
        return max(before, key=lambda t: t[:2])[2]["location"] if before else None   # ties: the later record

    def _event_place(self, lid: str) -> dict:
        loc = self._location(lid)
        if loc["kind"] == "home":
            raise DomainError(422, "too_vague", "Pick a room, a place in it, or somewhere away like the car.")
        if loc["kind"] == "person":            # spec 034: only a loan puts a thing with someone
            raise DomainError(422, "use_loans", f"To say {loc['name']} has something, use Lend… on its page.")
        return loc

    def return_event(self, eid: str, data: dict | None = None, when: datetime | None = None) -> dict:
        """Everything still where this event put it goes back to where it was before. Checked and
        written under the world lock, so a double tap on "Bring back" records one way back."""
        with self._lock:
            return self._return_event(eid, data, when)

    def _return_event(self, eid: str, data: dict | None = None, when: datetime | None = None) -> dict:
        ev = self._event(eid)
        if ev.get("returns"):
            raise DomainError(409, "is_a_return", "That event was already the way back.")
        if self.store.returned_by(eid):
            raise DomainError(409, "already_returned", "Those things were already brought back.")
        data = data or {}
        if data.get("at") and parse_when(data["at"], "at") < parse_dt(ev["at"]):
            raise DomainError(422, "validation_error", "The way back can't be before the trip.", field="at")
        back, skipped = [], []
        for m in ev["moves"]:
            if self._returnable(m, eid):
                back.append({"item": m["item"], "to": m["from"]})
            else:
                skipped.append(m["item"])
        if not back:
            raise DomainError(409, "nothing_to_return",
                              "Everything from that event has moved since, was archived, or had no earlier place.")
        title = f"Back from {ev['title']}"[:80]
        out = self.create_event({"title": title, "kind": ev["kind"], "moves": back, "source": "return",
                                 "returns": eid, "at": data.get("at"), "note": data.get("note")},
                                when)
        return out | {"skipped": self._names(skipped)}

    def _returnable(self, move: dict, eid: str) -> bool:
        """A move goes back when the thing is still where the event put it, isn't archived, and had
        an earlier place that still exists (SC-040-11). The preview and "Bring back" share this."""
        it = self.store.item(move["item"]) or {}
        cur = it.get("last_seen") or {}
        return bool(it and not it.get("archived") and move["from"] and move["from"] != move["to"]
                    and move["from"] in self.locations and cur.get("event") == eid)

    # ══ routines ════════════════════════════════════════════════════════════
    def _routine(self, rid: str) -> dict:
        if rid not in self.routines:
            raise DomainError(404, "not_found", f"No routine called '{rid}'.")
        return self.routines[rid]

    def _routine_fields(self, data: dict, base: dict) -> dict:
        out = dict(base)
        if "name" in data:
            out["name"] = " ".join(str(data["name"] or "").split())
        if not 1 <= len(out.get("name") or "") <= 60:
            raise DomainError(422, "validation_error", "Routine names are 1–60 characters.")
        if "kind" in data:
            if (data["kind"] or "other") not in EVENT_KINDS:
                raise DomainError(422, "validation_error", f"kind is one of {', '.join(EVENT_KINDS)}.")
            out["kind"] = data["kind"] or "other"
        if "place" in data:
            out["place"] = data["place"] or None
            if out["place"]:
                self._event_place(out["place"])
        if "items" in data:
            rows, seen = [], set()
            kept = {r["item"] for r in base.get("items") or []}
            for r in data["items"] or []:
                r = r if isinstance(r, dict) else {"item": r}
                if r.get("item") in seen:
                    continue
                # A thing archived while on the routine may stay (runs skip it), so Edit and "Suggested additions"
                # can send the routine back as it is (spec 032). A new one has to be live.
                self._item(r.get("item") or "", allow_archived=r.get("item") in kept)
                if r.get("to"):
                    self._event_place(r["to"])
                seen.add(r["item"])
                rows.append({"item": r["item"], "to": r.get("to") or None})
            if len(rows) > MAX_MOVES:
                raise DomainError(422, "validation_error", f"A routine moves at most {MAX_MOVES} things.")
            out["items"] = rows
        if not out.get("items"):
            raise DomainError(422, "validation_error", "A routine needs at least one item.")
        if any(not (r["to"] or out.get("place")) for r in out["items"]):
            raise DomainError(422, "validation_error", "Give the routine a place, or each item its own.")
        if "notes" in data:
            out["notes"] = " ".join(str(data["notes"] or "").split())[:200]
        return out

    def create_routine(self, data: dict, when: datetime | None = None) -> dict:
        base = {"id": "", "name": "", "kind": "other", "place": None, "items": [], "notes": "",
                "created_at": iso(when or now())}
        doc = self._routine_fields(data, base)

        def change(docs):                       # under the world lock (B-02)
            doc["id"] = self._unique(slugify(doc["name"], "routine"), {d["id"] for d in docs})
            return docs + [doc], doc

        commit, _ = self._mutate_list("routines", change,
                                      f"routine: add {doc['name']} ({len(doc['items'])} items)", when)
        return self.routine_view(doc["id"]) | {"commit": commit}

    def update_routine(self, rid: str, patch: dict) -> dict:
        def change(docs):
            doc = self._routine_fields(patch, self._routine(rid))
            return [doc if r["id"] == rid else r for r in docs], doc

        commit, _ = self._mutate_list("routines", change, lambda d: f"routine: edit {d['name']}")
        return self.routine_view(rid) | {"commit": commit}

    def delete_routine(self, rid: str) -> None:
        def change(docs):
            doc = self._routine(rid)
            return [r for r in docs if r["id"] != rid], doc

        self._mutate_list("routines", change, lambda d: f"routine: delete {d['name']}")

    def routine_view(self, rid: str, events: list[dict] | None = None) -> dict:
        """The routine, each thing with where it is now (spec 032), its rhythm, and what to add: things on at
        least 3 of the last 5 runs that it doesn't have. `events`: every live event, when listing them all."""
        doc = self._routine(rid)
        runs = [e for e in (self.store.events() if events is None else events) if e.get("routine") == rid]
        t = now()
        rows = []
        for r in doc["items"]:
            it = self.store.item(r["item"])
            if not it or it.get("archived"):
                continue
            to = r["to"] or doc["place"]
            last = it.get("last_seen") or {}
            here = last.get("location")
            rows.append({"item": self._lite(it), "to": to, "to_phrase": self._phrase_at(to),
                         "already_there": bool(here in ({to} | set(self._descendants(to)))),
                         "now": here, "now_phrase": self.phrase(here) if here in self.locations else None,
                         "last_seen_ago": ago_words(last["at"], t) if last else None})
        saved = {r["item"] for r in doc["items"]}
        recent = runs[:SUGGEST_RUNS]
        counts = Counter(i for e in recent for i in {m["item"] for m in e["moves"]})
        additions = []
        for iid, c in counts.items():
            it = self.store.item(iid)
            if c >= SUGGEST_MIN and iid not in saved and it and not it.get("archived"):
                additions.append({"item": self._lite(it), "count": c, "of": len(recent)})
        additions.sort(key=lambda a: (-a["count"], a["item"]["name"].lower()))
        rhythm = routine_rhythm([parse_dt(e["at"]) for e in runs], t.astimezone().date())
        return doc | {"rows": rows, "place_phrase": self._phrase_at(doc["place"]),
                      "runs": len(runs), "last_run": runs[0]["at"] if runs else None,
                      "suggested_additions": additions} | rhythm

    def _descendants(self, lid: str) -> list[str]:
        return [l for l in self.locations if lid in self.ancestors(l) and l != lid]

    def all_routines(self) -> list[dict]:
        events = self.store.events()
        return [self.routine_view(rid, events) for rid in self.routines]

    def run_routine(self, rid: str, data: dict | None = None, when: datetime | None = None,
                    dry: bool = False) -> dict:
        """Run a routine as one event. `skip`: things that stay where they are; `add`: things that come on this
        run only (to the routine's place). `dry` answers what would happen and writes nothing (spec 032)."""
        data = data or {}
        doc = self._routine(rid)
        skip = set(data.get("skip") or [])
        add = [i for i in dict.fromkeys(data.get("add") or []) if isinstance(i, str)]
        live = [r for r in doc["items"] if not (self.store.item(r["item"]) or {}).get("archived")]
        # Lent out (spec 034): it's with someone, so a run can't take it; it's listed as skipped.
        lent = {r["item"] for r in live if self.is_person(((self.store.item(r["item"]) or {}).get("last_seen") or {}).get("location"))}
        moves = [{"item": r["item"], "to": r["to"] or doc["place"]} for r in live
                 if (r["item"] not in skip or r["item"] in add) and r["item"] not in lent]
        skipped = [r["item"] for r in live if (r["item"] in skip and r["item"] not in add) or r["item"] in lent]
        default_to = doc["place"] or next((r["to"] for r in doc["items"] if r["to"]), None)
        have = {m["item"] for m in moves}
        for iid in add:
            if iid not in have:
                self._item(iid)
                moves.append({"item": iid, "to": default_to})
                have.add(iid)
        if len(moves) > MAX_MOVES:
            raise DomainError(422, "validation_error", f"A run moves at most {MAX_MOVES} things.")
        if not moves:
            raise DomainError(409, "nothing_to_move", "Every item of this routine was skipped.")
        title = data.get("title") or doc["name"]
        if dry:
            return self._run_preview(doc, moves, skipped, title, data)
        out = self.create_event({"title": title, "kind": doc["kind"],
                                 "place": doc["place"], "moves": moves, "at": data.get("at"),
                                 "photo": data.get("photo"), "note": data.get("note"),
                                 "source": data.get("source") or ("photo" if data.get("photo") else "routine"),
                                 "routine": rid}, when)
        return out | {"skipped": self._names(skipped)}

    def _run_preview(self, doc: dict, moves: list[dict], skipped: list[str], title: str, data: dict) -> dict:
        """What a run would move, from where, and what you'd probably miss. Nothing is written."""
        at = parse_when(data["at"], "at") if data.get("at") else now()
        rows = []
        for m in moves:
            it = self.store.item(m["item"]) or {"name": m["item"]}
            to = m["to"]
            if not to:                  # as the real run says it: a routine without a place, and an added thing
                raise DomainError(422, "validation_error", f"Say where {it['name']} went.", item=m["item"])
            self._event_place(to)
            was = self._place_at(m["item"], at)
            last = it.get("last_seen")
            rows.append({"item": m["item"], "name": it["name"], "from": was,
                         "from_phrase": self.phrase(was) if was in self.locations else None,
                         "to": to, "to_phrase": self.phrase(to),
                         "already_there": bool(was and (was == to or to in self.ancestors(was))),
                         "critical": it.get("importance") == "critical",   # unticked, it stays at home (SC-032-18)
                         "last_seen_ago": ago_words(last["at"]) if last else None})
        return {"routine": doc["id"], "title": title, "kind": doc["kind"], "place": doc["place"],
                "place_phrase": self.phrase(doc["place"]) if doc["place"] else None, "moves": rows,
                "missing": self.leaving_check(moves, doc["place"], doc["id"]),
                "skipped": self._names(skipped)}

    # ══ the leaving guard (spec 032) ════════════════════════════════════════
    def leaving_check(self, moves: list[dict], place: str | None = None, routine: str | None = None) -> list[dict]:
        """What you'd probably miss on this trip: things not in `moves` that are critical and have gone out in
        an event before, that came on most recent runs of `routine`, or that are on a list packing into the
        trip's `place` (or a place in it). A thing is left out when its likeliest place is already under a destination or away (a
        virtual place: the bag, the car), when it was never seen, or when it's archived. Reads only."""
        taken = {m["item"] for m in moves}
        dests = {m["to"] for m in moves if m.get("to")} | ({place} if place else set())

        def under_dest(lid: str | None) -> bool:
            return bool(lid) and any(d in self.ancestors(lid) for d in dests)

        def away(lid: str) -> bool:
            # an away place, or someone who has it (spec 034): not something you're leaving behind
            return any(self.locations[a]["kind"] in ("virtual", "person") for a in self.ancestors(lid))

        past = self.store.events()
        reasons: dict[str, dict] = {}
        travelled = {m["item"] for e in past if not e.get("returns") for m in e["moves"]}
        for doc in self.store.items():
            if doc.get("importance") == "critical" and doc["id"] in travelled:
                reasons.setdefault(doc["id"], {"reason": "critical"})
        if routine:
            runs = [e for e in past if e.get("routine") == routine]
            for c in usual_companions(runs, taken):
                reasons.setdefault(c["item"], {"reason": "usually comes", "share": c["share"],
                                               "count": c["count"], "of": c["of"]})
        # A list counts when it packs into where you're going (the trip's place), not into a bag on the way:
        # "Office by car" puts the wallet in the bag, which doesn't make the Travel list's passport missing.
        going = {place} if place else dests
        for lst in self.lists.values():
            target = lst.get("target")
            if target and target in self.locations and any(g in self.ancestors(target) for g in going):
                for iid in lst["items"]:
                    reasons.setdefault(iid, {"reason": f"on list {lst['name']}",
                                             "list": {"id": lst["id"], "name": lst["name"]}})
        out = []
        for iid, why in reasons.items():
            doc = self.store.item(iid)
            if iid in taken or not doc or doc.get("archived") or not doc.get("last_seen"):
                continue
            last = doc["last_seen"]["location"]
            if last not in self.locations or under_dest(last):
                continue
            guess = self.likely(doc)["likely"]
            top = guess[0] if guess else None
            if not top or top["location"] not in self.locations or under_dest(top["location"]) or away(top["location"]):
                continue
            out.append({"item": iid, "name": doc["name"], "likely_place": top["location"], "phrase": top["phrase"],
                        "p": top["p"], **why})
        rank = {"critical": 0, "usually comes": 1}
        return sorted(out, key=lambda r: (rank.get(r["reason"], 2), r["name"].lower()))

    def open_events(self, hours: float = OPEN_HOURS) -> list[dict]:
        """Trips from the last `hours` that still have things away (spec 032): "Out: Gym since 18:05". Undone
        events, ways back and trips already brought back aren't open."""
        t = now()
        out = []
        for ev in self.store.events(200):
            at = parse_dt(ev["at"])
            if at < t - timedelta(hours=hours):
                break                                           # newest first
            if ev.get("returns"):
                continue
            view = self.event_view(ev)
            if not view["can_return"]:
                continue
            away = [{"item": m["item"], "name": m["name"],
                     "phrase": self.phrase(m["to"]) if m["to"] in self.locations else m["to_phrase"]}
                    for m in view["moves"] if m["returnable"]]
            out.append({"id": ev["id"], "title": ev["title"], "kind": ev["kind"], "at": ev["at"],
                        "hours": round(max(0.0, (t - at).total_seconds() / 3600), 2),
                        "routine": ev.get("routine"), "routine_name": view["routine_name"],
                        "place": ev.get("place"),
                        "place_phrase": self.phrase(ev["place"]) if ev.get("place") in self.locations else None,
                        "away": away})
        return out

    # ══ from a photo ════════════════════════════════════════════════════════
    def event_photo(self, data: bytes) -> dict:
        """Store the photo (EXIF stripped) and return a draft: when it was taken, and suggestions."""
        try:
            data = normalise_upload(data)                 # HEIC → JPEG first, so the capture time can be read
            taken = exif_taken_at(data)
            info = store_photo(self.blobs, data)
        except PhotoError as exc:
            raise DomainError(exc.status, exc.code, exc.detail) from exc
        if taken and taken > now() + timedelta(minutes=5):
            taken = None                                  # a camera clock in the future: ignore it
        return {"photo": info["sha"], "taken_at": iso(taken) if taken else None,
                "suggestions": self.event_suggestions(iso(taken) if taken else None)}

    def event_suggestions(self, at: str | None = None) -> dict:
        """Routines you usually run around this time (same weekday, within 2 hours), and things that
        often move in events. Plain counting: no model looks at the photo (that's spec 009)."""
        t = parse_when(at, "at") if at else now()
        past = self.store.events()
        def near(e) -> bool:
            # a run on an earlier day: one you ran today isn't a habit to offer again (SC-032-19)
            et = parse_dt(e["at"]).astimezone()
            lt = t.astimezone()
            return (et.date() < lt.date() and et.weekday() == lt.weekday()
                    and abs((et.hour * 60 + et.minute) - (lt.hour * 60 + lt.minute)) <= 120)
        by_routine = Counter(e["routine"] for e in past if e.get("routine") and near(e))
        minutes: dict[str, list[int]] = {}
        for e in past:
            if e.get("routine") and near(e):
                lt = parse_dt(e["at"]).astimezone()
                minutes.setdefault(e["routine"], []).append(lt.hour * 60 + lt.minute)

        def around(rid: str) -> str | None:
            """The median local time of the runs near now ("18:15"); None without any."""
            ms = sorted(minutes.get(rid) or [])
            if not ms:
                return None
            m = ms[(len(ms) - 1) // 2]
            return f"{m // 60:02d}:{m % 60:02d}"
        routines = sorted(self.routines.values(), key=lambda r: (-by_routine.get(r["id"], 0), r["name"]))
        items = Counter(m["item"] for e in past if not e.get("returns") for m in e["moves"])
        top = [self._lite(self.store.item(i)) for i, _ in items.most_common(12)
               if self.store.item(i) and not self.store.item(i).get("archived")]
        return {"routines": [{"id": r["id"], "name": r["name"], "usual": by_routine.get(r["id"], 0),
                              "around": around(r["id"])} for r in routines], "items": top}

    # ══ reading ═════════════════════════════════════════════════════════════
    def _event(self, eid: str) -> dict:
        ev = self.store.event(eid)
        if not ev:
            raise DomainError(404, "not_found", f"No event called '{eid}'.")
        if ev.get("retracted"):
            raise DomainError(404, "undone", f"“{ev['title']}” was undone, so it's no longer on the timeline.")
        return ev

    def event_view(self, ev: dict) -> dict:
        moves = []
        for m in ev["moves"]:
            it = self.store.item(m["item"])
            cur = (it or {}).get("last_seen") or {}
            moves.append(m | {"name": it["name"] if it else m["item"], "from_phrase": self._phrase_at(m["from"]),
                              "to_phrase": self._phrase_at(m["to"]), "still_there": cur.get("event") == ev["id"],
                              "archived": bool(it and it.get("archived")),
                              "returnable": self._returnable(m, ev["id"])})
        returned_by = self.store.returned_by(ev["id"])
        can_return = (not returned_by and not ev.get("returns") and not ev.get("retracted")
                      and any(m["returnable"] for m in moves))
        return ev | {"moves": moves, "place_phrase": self._phrase_at(ev.get("place")),
                     "returned_by": returned_by, "can_return": can_return,
                     "routine_name": self.routines.get(ev.get("routine") or "", {}).get("name")}

    def events(self, limit: int = 50) -> list[dict]:
        return [self.event_view(e) for e in self.store.events(max(1, min(int(limit), 500)))]

    def event_detail(self, eid: str) -> dict:
        """The event, its commit, and the blob each moved item got in that commit."""
        view = self.event_view(self._event(eid))
        sha = view["commit"]
        blobs = self.repo.rev_parse_many([f"{sha}:items/{m['item']}.yaml" for m in view["moves"]]) if sha else []
        view["moves"] = [m | {"blob": b} for m, b in zip(view["moves"], blobs)] if sha else view["moves"]
        return view | {"commit_view": self._commit_view(self.store.commit(sha)) if sha and self.store.commit(sha) else None}
