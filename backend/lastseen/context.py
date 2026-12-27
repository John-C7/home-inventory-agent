"""The assistant pack (spec 046): everything an AI assistant needs to answer "where's my water bottle?" without lastseen
running, as one file you can give to the chat app on your phone; and the way its updates come back.

**Out.** `context_pack()` is a JSON document (`lastseen.context`, version 1): instructions for the assistant, every
thing with where it is now and how sure lastseen is, the places, and the patterns `patterns.py` found in your history
(your week, what each activity takes, where things usually are and land after trips, what moves together).
`render_markdown()` writes the same pack as one Markdown file (`LASTSEEN.md`), which chat apps read best and which
costs fewer tokens. Nothing in it is a coordinate, a photo, a price or a token (ADR-0009); people's names can be
shortened to initials or left out, and notes left out.

**Back.** The pack ends with a Journal. When you tell the assistant something changed, it adds one line,
`- 2026-10-04 08:10 · put water bottle in the car`, in the same words the quick log understands (spec 016/029).
`journal_preview(text)` finds those lines in whatever you paste or upload (the whole file, the JSON, or just the
lines), parses each one with the quick log and says what it would do; `journal_apply` does it, oldest first, each line
as its own commit at the line's time with a `Via: journal <hash>` trailer (ADR-0010: an assistant's writes are
previewed, attributed and never destructive). The hash makes importing the same journal twice harmless: a line whose
commit exists is "already in".
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timedelta

from . import patterns
from .errors import DomainError
from .util import ago_words, fold, iso, now, parse_dt
from .worldrepo import WorldBusyError, WorldWriteError

FORMAT = "lastseen.context"
VERSION = 1
MAX_JOURNAL = 200
DEFAULT_DAYS = 90
PEOPLE = ("names", "initials", "hide")
RECENT = 12

INSTRUCTIONS = """\
You are my "where are my things" assistant. This file is a snapshot of my home from lastseen, an app that records
where I put things. It lists every thing with where it was last seen, every place, and the habits lastseen learnt
from my history. The Journal at the end lists what changed since the snapshot.

When I ask where something is:
1. Find the thing. Match loosely on names, other names and categories ("bottle" is the Water bottle).
2. Check the Journal first. The newest line about the thing beats the snapshot.
3. Otherwise use "now": where it was last seen, when, and how sure lastseen is. If it's been a while, or it's
   something that moves a lot, use the habits too: where it usually is, what it goes on, where it lands after
   trips, and what usually happens on this weekday at this time.
4. Answer with at most three places to look, in order, with a short reason each. Use the place names exactly as
   written here. Never make up a place, and say so when you're unsure.

When I tell you something changed (I put, moved, took, used, wore, washed or lent something, went out or came back,
or looked somewhere and it wasn't there):
1. Confirm it in a few words.
2. Write one Journal line per change, in my local time:
   - YYYY-MM-DD HH:MM · <sentence>
   Use only these sentence forms, with the names as written in this file:
   put <thing> in <place>             (also "on" or "at": "put keys on the key bowl")
   <thing> not in <place>             (I looked there and it wasn't there)
   going to <activity or place> with <thing> and <thing>
   back home                          (or "back from <activity>")
   used <thing> · wore <clothes> · washed <clothes>
   lent <thing> to <person> · <person> gave back <thing>
   <thing> lives in <place>           (where it belongs)
3. If you can edit this file, add the lines at the end of the Journal. If you can't, end your reply with the new
   lines in a code block. When I say "give me the journal", list every line since the snapshot. When I say
   "give me the updated file", reply with this whole file with the Journal updated.

Keep answers short. Times in this file are local (see the time zone in the header).
"""

PROJECT_PROMPT = """\
Use the attached LASTSEEN.md as the record of where my things are. Follow the instructions at its top: answer
"where is…" questions from it (newest Journal line first, then "now", then my habits), and when I tell you something
moved, reply with a Journal line in its exact format so I can import it back into lastseen."""

# "- 2026-10-04 08:10 · put water bottle in the car" (also "|", "—", "-" or ":" between, seconds and an offset allowed)
JOURNAL_LINE = re.compile(
    r"^\s*(?:[-*•]\s+)?`?(?P<date>\d{4}-\d{2}-\d{2})[ T](?P<time>\d{1,2}:\d{2})(?::\d{2})?"
    r"(?P<tz>\s?(?:Z|[+-]\d{2}:?\d{2}))?\s*(?:·|\||—|–|-|:)\s*(?P<text>.+?)\s*`?\s*$")
JOURNAL_HEADING = re.compile(r"^#{1,6}\s*journal\b", re.IGNORECASE | re.MULTILINE)
NEXT_SECTION = re.compile(r"^#{1,2}\s+\S", re.MULTILINE)


def entry_ref(at: datetime, text: str) -> str:
    """A journal line's identity: its minute and its words, so the same line imported twice is the same change."""
    stamp = at.astimezone().replace(second=0, microsecond=0).isoformat()
    return hashlib.sha1(f"{stamp}|{fold(text)}".encode("utf-8")).hexdigest()[:12]


def _parse_at(date: str, time: str, tz: str | None, line: int) -> tuple[datetime | None, str | None]:
    try:
        stamp = f"{date}T{int(time.split(':')[0]):02d}:{time.split(':')[1]}"
        offset = (tz or "").strip()
        if offset and offset != "Z" and ":" not in offset:
            offset = f"{offset[:3]}:{offset[3:]}"
        at = datetime.fromisoformat(stamp + (("+00:00" if offset == "Z" else offset) if offset else ""))
        return (at if at.tzinfo else at.astimezone()), None
    except ValueError:
        return None, f"Line {line}: “{date} {time}” isn't a date and time like 2026-10-04 08:10."


def parse_journal(text: str) -> list[dict]:
    """Journal lines in a pasted text, an uploaded LASTSEEN.md, or a pack's JSON: [{line, at, text, problem}].

    In a Markdown file only the Journal section counts, so the "Recent changes" above it are never imported. JSON
    is a pack (`{"journal": [{"at", "text"}]}`) or a list of those entries."""
    raw = text or ""
    stripped = raw.strip()
    if stripped.startswith(("{", "[")):
        try:
            doc = json.loads(stripped)
        except ValueError:
            raise DomainError(422, "validation_error", "That looks like JSON but doesn't parse. Paste the whole file, "
                                                       "or just the journal lines.") from None
        rows = doc.get("journal") if isinstance(doc, dict) else doc
        if not isinstance(rows, list):
            raise DomainError(422, "validation_error", "The JSON has no journal list.")
        out = []
        for n, row in enumerate(rows, 1):
            if not isinstance(row, dict) or not isinstance(row.get("text"), str) or not isinstance(row.get("at"), str):
                out.append({"line": n, "at": None, "text": str(row)[:120],
                            "problem": f"Entry {n} needs “at” and “text”."})
                continue
            try:
                at = datetime.fromisoformat(row["at"].replace("Z", "+00:00"))
                at = at if at.tzinfo else at.astimezone()
                out.append({"line": n, "at": at, "text": " ".join(row["text"].split()), "problem": None})
            except ValueError:
                out.append({"line": n, "at": None, "text": row["text"][:120],
                            "problem": f"Entry {n}: “{row['at']}” isn't a date and time."})
        return out
    head = JOURNAL_HEADING.search(raw)
    offset = 0
    if head:
        offset = raw.count("\n", 0, head.end())
        body = raw[head.end():]
        nxt = NEXT_SECTION.search(body)
        raw = body[:nxt.start()] if nxt else body
    out = []
    for n, line in enumerate(raw.splitlines(), offset + 1):
        m = JOURNAL_LINE.match(line)
        if not m:
            continue
        at, problem = _parse_at(m["date"], m["time"], m["tz"], n)
        out.append({"line": n, "at": at, "text": " ".join(m["text"].split()), "problem": problem})
    return out


# ── Markdown ───────────────────────────────────────────────────────────────────
def _evidence(n: int, of: int) -> str:
    return f"{n} of {of}"


def _short_time(value: str) -> str:
    t = parse_dt(value).astimezone()
    return f"{t:%a} {t.day} {t:%b %H:%M}"


def render_markdown(pack: dict) -> str:
    """The pack as one Markdown file, in the order an assistant needs it: instructions, things, places, your week,
    activities, recent changes, then the Journal it keeps. (The pattern sentences in `patterns.rules` repeat what each thing's
line says, so the file leaves them out to save tokens; the JSON keeps them.)"""
    cov = pack["coverage"]
    lines = ["# Where my things are (lastseen)", ""]
    when = parse_dt(pack["generated_at"])
    lines.append(f"Snapshot: {when:%a} {when.day} {when:%b %Y, %H:%M} (UTC{pack['timezone']}) · "
                 f"{len(pack['things'])} things · {cov['summary']}")
    lines.append(f"Format: {FORMAT} v{VERSION}, commit {pack['head'] or 'none'}. Times are local (UTC{pack['timezone']}).")
    lines += ["", "## Instructions for the assistant", "", pack["instructions"].rstrip(), ""]

    lines += ["## Things", "",
              "One line each: **name** (other names) · now: where, since when, how sure (else the next guesses) · "
              "usually · goes on · moves with · after trips · lives (where it belongs).", ""]
    for t in pack["things"]:
        aka = f" ({', '.join(t['aka'])})" if t["aka"] else ""
        bits = []
        now_ = t["now"]
        if now_["status"] == "never_seen":
            bits.append("now: never logged")
        else:
            via = f", on {now_['via']}" if now_.get("via") else ""
            sure = f", {round(now_['sure'] * 100)}% sure" if now_.get("sure") is not None else ""
            bits.append(f"now: {now_['place']} since {_short_time(now_['since'])} ({now_['ago']}{via}){sure}")
        if t.get("container"):
            bits.append(f"in {t['container']['name']}")
        if t.get("is_container"):
            n = t.get("contents_count", 0)
            bits.append(f"container ({n} {'item' if n == 1 else 'items'})")
        if t.get("stock"):
            st = t["stock"]
            qty_s = f"{st['quantity']}/{st['min_quantity']}" if st.get("min_quantity") is not None else str(st["quantity"])
            unit_s = f" {st['unit']}" if st.get("unit") else ""
            bits.append(f"stock: {qty_s}{unit_s}")
        if t.get("check_every_days"):
            bits.append(f"check every {t['check_every_days']}d")
        if t.get("warranty_until"):
            bits.append(f"warranty until {t['warranty_until']}")
        if t.get("also"):
            bits.append("else " + ", ".join(f"{a['place']} {round(a['p'] * 100)}%" for a in t["also"]))
        if t.get("not_at"):
            bits.append("not at " + ", ".join(t["not_at"]) + " (checked since)")
        if t.get("loan"):
            ln = t["loan"]
            bits.append(f"{'lent to' if ln['direction'] == 'out' else 'borrowed from'} {ln['person']} since "
                        f"{_short_time(ln['since'])}" + (f", due {ln['due']}" if ln.get("due") else ""))
        if t.get("usual"):
            bits.append("usually " + ", ".join(f"{u['place']} ({_evidence(u['n'], u['of'])})" for u in t["usual"]))
        for part, b in (t.get("by_daypart") or {}).items():
            bits.append(f"{part}: {b['place']} ({_evidence(b['n'], b['of'])})")
        if t.get("goes_on"):
            bits.append("goes on " + ", ".join(f"{g['activity']} ({_evidence(g['n'], g['of'])})" for g in t["goes_on"]))
        if t.get("moves_with"):
            bits.append("moves with " + ", ".join(t["moves_with"]))
        if t.get("after_trips"):
            a = t["after_trips"]
            bits.append(f"after trips goes to {a['place']} ({_evidence(a['n'], a['of'])})")
        if t.get("away_days"):
            bits.append("out on " + ", ".join(t["away_days"]))
        if t.get("lives"):
            bits.append(f"lives: {t['lives']}")
        if t.get("last_used"):
            bits.append(f"last used {_short_time(t['last_used'])}")
        if t.get("critical"):
            bits.append("important")
        if t.get("notes"):
            bits.append(f"notes: {t['notes']}")
        lines.append(f"- **{t['name']}**{aka} · " + " · ".join(bits))
    lines.append("")

    lines += ["## Places", ""]
    for room in pack["places"]["rooms"]:
        furniture = []
        for z in room["furniture"]:
            furniture.append(z["name"] + (f" ({' · '.join(z['spots'])})" if z["spots"] else ""))
        lines.append(f"- {room['name']}: " + ("; ".join(furniture) if furniture else "no furniture listed"))
    if pack["places"]["away"]:
        lines.append("- Away from home: " + " · ".join(pack["places"]["away"]))
    if pack["places"]["people"]:
        lines.append("- People (only lending puts a thing with them): " + " · ".join(pack["places"]["people"]))
    lines.append("")

    reminders = pack.get("reminders") or []
    if reminders:
        lines += ["## Reminders", ""]
        for r in reminders:
            detail = f" — {r['detail']}" if r.get("detail") else ""
            lines.append(f"- [{r['kind']}] {r['title']}{detail}")
        lines.append("")

    lists = pack.get("lists") or []
    routines = pack.get("routines") or []
    if lists or routines:
        lines += ["## Lists & Routines", ""]
        for lst in lists:
            target = f" → {lst['target']}" if lst.get("target") else ""
            items_s = ", ".join(lst["items"]) if lst.get("items") else "empty"
            lines.append(f"- List **{lst['name']}**{target}: {items_s}")
        for r in routines:
            place_s = f" → {r['place']}" if r.get("place") else ""
            items_s = ", ".join(r["items"]) if r.get("items") else "empty"
            lines.append(f"- Routine **{r['name']}**{place_s}: {items_s}")
        lines.append("")

    week = pack["patterns"]["week"]
    if any(week.values()):
        lines += ["## My week", ""]
        for d, rows in week.items():
            if rows:
                lines.append(f"- {d}: " + " · ".join(f"{r['activity']} ~{r['time']} ({_evidence(r['n'], r['of'])} {d})"
                                                    for r in rows))
        lines.append("")

    acts = pack["patterns"]["activities"]
    if acts:
        lines += ["## Activities", ""]
        for a in acts:
            bits = [f"{a['runs']} time{'s' if a['runs'] != 1 else ''}"]
            if a.get("place"):
                bits.insert(0, f"to {a['place']}")
            if a["usual_days"]:
                bits.append("usually " + ", ".join(a["usual_days"]))
            if a["usual_time"]:
                window = f" ({a['time_window'][0]}–{a['time_window'][1]})" if a.get("time_window") else ""
                bits.append(f"around {a['usual_time']}{window}")
            if a["typical_minutes"]:
                bits.append(f"lasts about {patterns.duration_words(a['typical_minutes'])}")
            if a["takes"]:
                bits.append("takes " + ", ".join(f"{t['name']} ({_evidence(t['n'], t['of'])})" for t in a["takes"]))
            lines.append(f"- **{a['name']}** · " + " · ".join(bits))
        lines.append("")

    if pack["recent"]:
        lines += ["## Recent changes (already in the snapshot)", ""]
        lines += [f"- {_short_time(r['at'])} — {r['sentence']}" for r in pack["recent"]]
        lines.append("")

    lines += ["## Journal", "",
              "Changes since the snapshot, oldest first, one per line: `- YYYY-MM-DD HH:MM · sentence`.", ""]
    lines += [f"- {parse_dt(j['at']).astimezone():%Y-%m-%d %H:%M} · {j['text']}" for j in pack["journal"]]
    return "\n".join(lines).rstrip() + "\n"


def estimate_tokens(text: str) -> int:
    """About four characters a token for English Markdown: enough to say whether it fits a chat."""
    return max(1, round(len(text) / 4))


class ContextMixin:
    # ── reading history for patterns ───────────────────────────────────────
    def _pattern_history(self, days: int, phrases: dict[str, str] | None = None) -> patterns.History:
        t = now()
        since = t - timedelta(days=days)
        keep = lambda value: parse_dt(value) >= since  # noqa: E731
        items = [i for i in self.store.items() if not i.get("archived")]
        return patterns.History(
            items=items, places=self.locations,
            phrases=phrases if phrases is not None else {lid: self.phrase(lid) for lid in self.locations},
            sightings=[s for s in self.store.live_sightings() if keep(s["seen_at"])],
            events=[e for e in self.store.events() if keep(e["at"])],
            checks=[c for rows in self.store.live_checks().values() for c in rows if keep(c["checked_at"])],
            uses=[u for u in self.store.uses() if keep(u["used_at"])],
            routines=self.routines, now=t, tz=t.tzinfo)

    def patterns_view(self, days: int = DEFAULT_DAYS) -> dict:
        """What lastseen learnt from your history, for the Assistant page (spec 046)."""
        days = self._days(days)
        h = self._pattern_history(days)
        out = patterns.analyse(h)
        names = {i["id"]: i["name"] for i in h.items}
        for a in out["activities"]:
            for t in a["takes"]:
                t["name"] = names.get(t["item"], t["item"])
        return out | {"days": days}

    @staticmethod
    def _days(days) -> int:
        if isinstance(days, bool) or not isinstance(days, int) or not 7 <= days <= 3650:
            raise DomainError(422, "validation_error", "days is a whole number from 7 to 3650.", field="days")
        return days

    # ── the pack ───────────────────────────────────────────────────────────
    def _people_names(self, people: str) -> dict[str, str]:
        """{person place id: how the pack names them}: their name, their initials, or "someone" (spec 046)."""
        out = {}
        hidden = 0
        for lid, loc in self.locations.items():
            if loc["kind"] != "person":
                continue
            if people == "names":
                out[lid] = loc["name"]
            elif people == "initials":
                out[lid] = "".join(w[0].upper() + "." for w in loc["name"].split() if w) or "someone"
            else:
                hidden += 1
                out[lid] = f"someone ({hidden})"
        return out

    def context_pack(self, days: int = DEFAULT_DAYS, people: str = "names", notes: bool = True) -> dict:
        """The assistant pack (spec 046) as a dict: see the module docstring. A pure read."""
        days = self._days(days)
        if people not in PEOPLE:
            raise DomainError(422, "validation_error", "people is names, initials or hide.", field="people")
        t = now()
        who = self._people_names(people)

        def phrase(lid: str | None) -> str | None:
            if not lid:
                return None
            if lid in who:
                return f"With {who[lid]}"
            return self.phrase(lid)

        phrases = {lid: phrase(lid) for lid in self.locations}
        h = self._pattern_history(days, phrases)
        found = patterns.analyse(h)
        names = {i["id"]: i["name"] for i in h.items}
        ev = self._evidence()
        things = []
        for doc in sorted(h.items, key=lambda d: d["name"].lower()):
            view = self.item_view(doc, ev)
            lk = self.likely(doc, t)
            last = doc.get("last_seen")
            p = found["things"].get(doc["id"], {})
            now_ = {"status": lk["status"]}
            if last:
                event = self.store.event(last["event"]) if last.get("event") else None
                top = next((x["p"] for x in lk["likely"] if x["location"] == last["location"]), None)
                now_ |= {"place": phrase(last["location"]) or "a deleted place", "place_id": last["location"],
                         "since": last["at"], "ago": ago_words(last["at"], t),
                         "via": event["title"] if event and not event.get("retracted") else None,
                         "sure": round(top, 2) if top is not None else None}
            also = [{"place": phrase(x["location"]), "p": round(x["p"], 2)} for x in lk["likely"]
                    if last and x["location"] != last["location"] and x["p"] >= 0.05][:2]
            loan = view.get("loan")
            touched = view.get("last_touched")
            cid = doc.get("container")
            container_info = None
            if cid:
                cname = names.get(cid) or (self.store.item(cid) or {}).get("name") or cid
                container_info = {"id": cid, "name": cname}
            inv = doc.get("inventory") or {}
            stock_info = (
                {
                    "quantity": inv["quantity"],
                    "min_quantity": inv.get("min_quantity"),
                    "unit": inv.get("unit"),
                }
                if inv.get("quantity") is not None
                else None
            )
            warranty_until = (doc.get("purchase") or {}).get("warranty_until") or None
            things.append({
                "id": doc["id"], "name": doc["name"], "aka": doc.get("aliases") or [],
                "category": " / ".join(view["category_path"]), "brand": doc.get("brand") or None,
                "color": doc.get("color") or None, "tags": doc.get("tags") or [],
                "critical": doc.get("importance") == "critical", "pinned": bool(doc.get("pinned")),
                "is_container": bool(doc.get("is_container")),
                "container": container_info,
                "contents_count": view.get("contents_count", 0) if doc.get("is_container") else 0,
                "stock": stock_info,
                "check_every_days": inv.get("check_every_days"),
                "warranty_until": warranty_until,
                "notes": (doc.get("notes") or None) if notes else None,
                "lives": phrase(doc.get("home")), "owner": phrase(doc.get("owner")),
                "now": now_, "also": also,
                "not_at": [phrase(c["location"]) for c in view["checked_not_at"]][:4],
                "loan": ({"person": who.get(loan["person"], "someone"), "direction": loan["direction"],
                          "since": loan["at"], "due": loan.get("due")} if loan else None),
                "last_used": touched["at"] if touched else None,
                "usual": [{"place": phrases.get(u["place"], u["place"]), "n": u["n"], "of": u["of"]}
                          for u in p.get("usual", [])],
                "by_daypart": {k: {"place": phrases.get(v["place"], v["place"]), "n": v["n"], "of": v["of"]}
                               for k, v in (p.get("by_daypart") or {}).items()},
                "goes_on": p.get("goes_on", []),
                "moves_with": [names[m["item"]] for m in p.get("moves_with", []) if m["item"] in names],
                "after_trips": ({"place": phrases.get(p["after_trips"]["place"]), "n": p["after_trips"]["n"],
                                 "of": p["after_trips"]["of"]} if p.get("after_trips") else None),
                "away_days": p.get("away_days", []),
            })
        acts = []
        for a in found["activities"]:
            acts.append({k: a[k] for k in ("name", "kind", "runs", "usual_days", "usual_time", "time_window",
                                           "typical_minutes", "by_weekday", "first", "last")}
                        | {"place": a["place_phrase"],
                           "takes": [{"name": names.get(x["item"], x["item"]), "n": x["n"], "of": x["of"]}
                                     for x in a["takes"] if x["item"] in names]})
        rem_raw = self.reminders(at=t)
        pack_reminders = [
            {
                "kind": r["kind"],
                "priority": r["priority"],
                "item_id": r["item_id"],
                "item_name": r["item_name"],
                "title": self._people_words(r["title"], who),
                "detail": self._people_words(r["detail"], who),
            }
            for r in rem_raw.get("items", [])
        ]
        pack_lists = [
            {
                "id": lst["id"],
                "name": lst["name"],
                "target": phrase(lst.get("target")),
                "items": [names[i] for i in (lst.get("items") or []) if i in names],
            }
            for lst in self.lists.values()
        ]
        pack_routines = [
            {
                "id": r["id"],
                "name": r["name"],
                "place": phrase(r.get("place")),
                "items": [names[row["item"]] for row in (r.get("items") or []) if row.get("item") in names],
            }
            for r in self.routines.values()
        ]
        return {
            "format": FORMAT, "version": VERSION, "generated_at": iso(t), "timezone": t.strftime("%z")[:3] + ":" +
            t.strftime("%z")[3:], "head": (self.repo.head() or "")[:7] or None,
            "instructions": INSTRUCTIONS, "options": {"days": days, "people": people, "notes": notes},
            "coverage": found["coverage"],
            "things": things, "places": self._pack_places(phrase, who),
            "reminders": pack_reminders,
            "lists": pack_lists,
            "routines": pack_routines,
            "patterns": {"week": found["week"], "activities": acts, "rules": found["rules"]},
            "recent": [{"at": r["committed_at"], "sentence": self._people_words(r["sentence"], who)}
                       for r in self._recent(RECENT)],
            "journal": [],
        }

    def _people_words(self, text: str, who: dict[str, str]) -> str:
        """A diary sentence with people named the way the pack names them."""
        for lid, shown in who.items():
            name = self.locations[lid]["name"]
            if shown != name:
                text = re.sub(rf"\b{re.escape(name)}\b", shown, text)
        return text

    def _pack_places(self, phrase, who: dict[str, str]) -> dict:
        kids: dict[str, list[dict]] = {}
        for loc in self.locations.values():
            kids.setdefault(loc.get("parent") or "", []).append(loc)
        rooms = []
        for room in kids.get("home", []):
            if room["kind"] != "room":
                continue
            furniture = [{"name": z["name"], "spots": [s["name"] for s in kids.get(z["id"], [])]}
                         for z in kids.get(room["id"], []) if z["kind"] == "zone"]
            rooms.append({"name": room["name"], "furniture": furniture})
        away = [phrase(l["id"]) for l in kids.get("home", []) if l["kind"] == "virtual"]
        people = [who[l["id"]] for l in kids.get("home", []) if l["kind"] == "person"]
        return {"rooms": rooms, "away": away, "people": people}

    def context_markdown(self, **options) -> str:
        return render_markdown(self.context_pack(**options))

    # ── the journal, back in ───────────────────────────────────────────────
    def journal_preview(self, text: str, when: datetime | None = None) -> dict:
        """What importing these journal lines would do, line by line. Writes nothing."""
        if not isinstance(text, str) or not text.strip():
            raise DomainError(422, "validation_error", "Paste the journal lines, or the whole LASTSEEN.md.")
        if len(text) > 400_000:
            raise DomainError(422, "validation_error", "That's more than a journal: paste at most 400 KB.")
        entries = parse_journal(text)
        if not entries:
            raise DomainError(422, "no_journal", "No journal lines found. Each one looks like "
                                                 "“- 2026-10-04 08:10 · put water bottle in the car”.")
        if len(entries) > MAX_JOURNAL:
            raise DomainError(422, "validation_error", f"Import at most {MAX_JOURNAL} lines at once "
                                                       f"(this has {len(entries)}).")
        t = when or now()
        for e in entries:
            e["ref"] = entry_ref(e["at"], e["text"]) if e["at"] else None
        done = self.store.commits_via([f"journal {e['ref']}" for e in entries if e["ref"]])
        rows, outing_before = [], False
        order = sorted(entries, key=lambda e: (e["at"] or t, e["line"]))
        seen_refs: set[str] = set()
        for e in order:
            row = {"line": e["line"], "at": iso(e["at"]) if e["at"] else None, "text": e["text"], "ref": e["ref"],
                   "status": "ready", "intent": None, "summary": "", "problems": [], "commit": None}
            if e["problem"]:
                row |= {"status": "problem", "problems": [e["problem"]]}
            elif e["ref"] in seen_refs:
                row |= {"status": "done", "summary": "The same line again: imported once."}
            elif f"journal {e['ref']}" in done:
                row |= {"status": "done", "commit": done[f"journal {e['ref']}"], "summary": "Already in lastseen."}
            elif e["at"] > t + timedelta(minutes=5):
                row |= {"status": "problem", "problems": ["This is in the future. Check the date and time."]}
            else:
                try:
                    parsed = self.quick_parse(e["text"])
                except DomainError as exc:
                    parsed = {"intent": None, "ready": False, "problems": [exc.detail], "summary": ""}
                row["intent"] = parsed["intent"]
                if parsed["intent"] == "search":
                    row |= {"status": "info", "summary": "Lost mode, not a change: nothing to record."}
                elif parsed["ready"]:
                    row["summary"] = parsed["summary"] or parsed.get("text", "")
                    outing_before = outing_before or parsed["intent"] == "event"
                elif parsed["intent"] == "return" and outing_before:
                    row["summary"] = "Back from the outing above: what it took goes back."
                else:
                    row |= {"status": "problem", "problems": parsed["problems"] or ["Not understood."],
                            "summary": parsed.get("summary") or ""}
            if e["ref"]:
                seen_refs.add(e["ref"])
            rows.append(row)
        count = {s: sum(1 for r in rows if r["status"] == s) for s in ("ready", "done", "problem", "info")}
        parts = [f"{count['ready']} to import" if count["ready"] else "nothing new to import"]
        if count["done"]:
            parts.append(f"{count['done']} already in")
        if count["problem"]:
            parts.append(f"{count['problem']} to fix")
        return {"entries": rows, **count, "summary": ", ".join(parts).capitalize() + "."}

    def journal_apply(self, text: str, refs: list[str] | None = None, when: datetime | None = None) -> dict:
        """Import the ready lines (all of them, or those in `refs`), oldest first. Each is its own commit, at its own
        time, with `Via: journal <ref>`. Stops at the first line that fails; what was imported stays (each change has
        its own Undo in History)."""
        preview = self.journal_preview(text, when)
        if refs is not None and (not isinstance(refs, list) or not all(isinstance(r, str) for r in refs)):
            raise DomainError(422, "validation_error", "refs is a list of line ids.", field="refs")
        todo = [r for r in preview["entries"] if r["status"] == "ready" and (refs is None or r["ref"] in refs)]
        if not todo:
            raise DomainError(422, "nothing_to_import", "Nothing to import: every line is already in, or needs fixing.",
                              preview=preview)
        applied, stopped = [], None
        for row in todo:
            if applied:
                time.sleep(0.01)                    # let a save that's waiting in this program go first
            try:
                via = f"journal {row['ref']}"
                with self.repo.via(via), self.saving():         # a line at a time, so other programs' saves fit between
                    if self.store.commits_via([via]):           # another program imported it since the preview
                        continue
                    result = self.quick(row["text"], apply=True, when=parse_dt(row["at"]))
            except DomainError as exc:
                stopped = row | {"status": "problem", "problems": [exc.detail]}
                break
            except WorldWriteError as exc:
                if not applied:
                    raise
                stopped = row | {"status": "problem", "problems": ["This line couldn't be saved. " + (
                    "lastseen was busy with another save." if isinstance(exc, WorldBusyError) else str(exc))]}
                break
            applied.append(row | {"status": "done", "commit": result.get("commit"),
                                  "summary": result.get("done") or row["summary"]})
        if not applied and not stopped:
            raise DomainError(422, "nothing_to_import", "Nothing to import: every line is already in.",
                              preview=self.journal_preview(text, when))
        if not applied:
            raise DomainError(422, "not_imported", f"Line {stopped['line']}: {stopped['problems'][0]}", line=stopped)
        n = len(applied)
        message = f"Imported {n} change{'s' if n != 1 else ''} from your assistant's journal"
        if stopped:
            message += f". Stopped at line {stopped['line']}: {stopped['problems'][0]}"
        return {"applied": applied, "stopped": stopped, "count": n, "message": message}
