"""Calendar & Google Maps Timeline integrations (Specs 024 / 025).

All suggestions are strictly read-only & user-confirmed — nothing is ever auto-committed to git.
- Spec 024 (Timeline): parse Google Takeout Semantic Location History / Timeline JSON and suggest
  events/moves matching known places & routines.
- Spec 025 (Calendar):
  1. Export a subscribable RFC 5545 `.ics` feed of due loans, expiring warranties, and item check-ups.
  2. Parse `.ics` or JSON calendar events and suggest packing lists / routines / check-up nudges.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

from .util import now, parse_dt


# ── Spec 024: Google Maps Timeline suggestions ──────────────────────────────

def _extract_timeline_visits(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Support both newer Google Timeline `semanticSegments` and classic Takeout `timelineObjects`."""
    visits: list[dict[str, Any]] = []
    # Classic Takeout format: {"timelineObjects": [{"placeVisit": {...}}, ...]}
    for obj in payload.get("timelineObjects") or []:
        pv = obj.get("placeVisit")
        if not isinstance(pv, dict):
            continue
        loc = pv.get("location") or {}
        dur = pv.get("duration") or {}
        name = (loc.get("name") or loc.get("address") or "").strip()
        if not name:
            continue
        visits.append({
            "place_name": name,
            "address": (loc.get("address") or "").strip() or None,
            "start": dur.get("startTimestamp") or dur.get("startTimestampMs"),
            "end": dur.get("endTimestamp") or dur.get("endTimestampMs"),
        })
    # Newer on-device Timeline export: {"semanticSegments": [{"startTime": ..., "endTime": ..., "visit": {...}}]}
    for seg in payload.get("semanticSegments") or []:
        if not isinstance(seg, dict):
            continue
        v = seg.get("visit")
        if not isinstance(v, dict):
            continue
        top = v.get("topCandidate") or {}
        pl = top.get("placeLocation") or {}
        name = (top.get("semanticType") or pl.get("name") or top.get("placeId") or "").strip()
        if not name or name.upper() in ("UNKNOWN", "INFERRED_HOME"):
            name = (pl.get("name") or name).strip()
        if not name:
            continue
        visits.append({
            "place_name": name,
            "address": None,
            "start": seg.get("startTime"),
            "end": seg.get("endTime"),
        })
    return visits


def suggest_from_timeline(world, payload: dict[str, Any], limit: int = 30) -> dict[str, Any]:
    """Match Google Maps Timeline visits against known places and routines; return user-confirmed suggestions."""
    visits = _extract_timeline_visits(payload)
    routines = list(world.routines.values())
    suggestions: list[dict[str, Any]] = []
    unmatched: list[dict[str, Any]] = []

    for v in visits[: max(1, min(limit, 200))]:
        pname = v["place_name"]
        matched_place = world.match_place(pname)
        matched_routine = None
        low = pname.lower()
        for r in routines:
            rname = (r.get("name") or "").lower()
            if rname and (rname in low or low in rname):
                matched_routine = r
                break
            if matched_place and r.get("place") == matched_place["id"]:
                matched_routine = r
                break
        if matched_place or matched_routine:
            loc_name = (
                (world.locations.get(matched_place["id"]) or {}).get("name")
                or matched_place.get("phrase")
                or matched_place["id"]
            ) if matched_place else None
            suggestions.append({
                "source": "google_timeline",
                "visited": pname,
                "start": v["start"],
                "end": v["end"],
                "matched_place": {
                    "id": matched_place["id"],
                    "name": loc_name,
                    "phrase": world.phrase(matched_place["id"]),
                } if matched_place else None,
                "matched_routine": {
                    "id": matched_routine["id"],
                    "name": matched_routine["name"],
                } if matched_routine else None,
                "suggested_action": (
                    f"Run routine '{matched_routine['name']}'"
                    if matched_routine
                    else f"Log visit to {loc_name}"
                ),
                "requires_confirmation": True,
            })
        else:
            unmatched.append({"visited": pname, "start": v["start"], "end": v["end"]})

    return {
        "total_visits": len(visits),
        "suggestions": suggestions,
        "unmatched_count": len(unmatched),
        "unmatched_sample": unmatched[:10],
        "auto_applied": False,
    }


# ── Spec 025: Calendar .ics export & packing/checkup suggestions ────────────

def _ics_escape(text: str) -> str:
    return (
        str(text or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def export_calendar_ics(world, at: datetime | None = None) -> str:
    """Generate a valid RFC 5545 iCalendar feed for due loans, warranty expirations, and check-ups."""
    t = at or now()
    today = t.astimezone().date()
    dtstamp = t.strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//lastseen//home-inventory-agent//EN",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:Home Inventory Reminders (lastseen)",
    ]

    def add_all_day(uid: str, day: date, summary: str, desc: str) -> None:
        end_day = day + timedelta(days=1)
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{uid}@lastseen.local",
            f"DTSTAMP:{dtstamp}",
            f"DTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{end_day.strftime('%Y%m%d')}",
            f"SUMMARY:{_ics_escape(summary)}",
            f"DESCRIPTION:{_ics_escape(desc)}",
            "END:VEVENT",
        ])

    # 1. Open loans with due dates
    for loan in world.store.loans(open_only=True):
        if loan.get("direction") != "out" or not loan.get("due"):
            continue
        doc = world.store.item(loan["item"]) or {"id": loan["item"], "name": loan["item"]}
        person = (world.locations.get(loan["person"]) or {}).get("name", "someone")
        try:
            due_d = date.fromisoformat(loan["due"])
        except ValueError:
            continue
        add_all_day(
            f"loan-{loan['id']}",
            due_d,
            f"Return due: {doc['name']} ({person})",
            f"Lent {doc['name']} to {person}. Due back on {loan['due']}.",
        )

    # 2. Warranties expiring in the future (or within last 7 days)
    for d in world.store.items():
        w = (d.get("purchase") or {}).get("warranty_until")
        if not w:
            continue
        try:
            wd = date.fromisoformat(w)
        except ValueError:
            continue
        if wd >= today - timedelta(days=7):
            add_all_day(
                f"warranty-{d['id']}",
                wd,
                f"Warranty expires: {d['name']}",
                f"Warranty for {d['name']} ends on {w}.",
            )

    # 3. Periodic check-ups and low stock reminders (scheduled for today)
    rem = world.reminders(at=t)
    for r in rem.get("items", []):
        if r["kind"] in ("low_stock", "checkup_due"):
            add_all_day(
                f"rem-{r['kind']}-{r['item_id']}-{today.isoformat()}",
                today,
                f"[Inventory] {r['title']}",
                r["detail"],
            )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def parse_ics_events(ics_text: str) -> list[dict[str, Any]]:
    """Lightweight RFC 5545 VEVENT parser (handles folded lines, SUMMARY, DTSTART, LOCATION)."""
    # Unfold RFC 5545 continuation lines
    unfolded = re.sub(r"\r?\n[ \t]", "", ics_text or "")
    events: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for raw_line in unfolded.splitlines():
        line = raw_line.strip()
        if line == "BEGIN:VEVENT":
            cur = {}
        elif line == "END:VEVENT":
            if cur and cur.get("summary"):
                events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            key_part, val = line.split(":", 1)
            key = key_part.split(";", 1)[0].upper()
            val = val.replace("\\n", " ").replace("\\,", ",").replace("\\;", ";").strip()
            if key == "SUMMARY":
                cur["summary"] = val
            elif key == "DTSTART":
                cur["start"] = val
            elif key == "LOCATION":
                cur["location"] = val
    return events


def suggest_from_calendar(world, *, ics_text: str | None = None, events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Match calendar events against packing lists & routines to suggest user-confirmed packing/checkup nudges."""
    parsed = list(events or [])
    if ics_text:
        parsed.extend(parse_ics_events(ics_text))

    lists = list(world.lists.values())
    routines = list(world.routines.values())
    suggestions: list[dict[str, Any]] = []

    for ev in parsed:
        summary = str(ev.get("summary") or ev.get("title") or "").strip()
        location = str(ev.get("location") or "").strip()
        if not summary:
            continue
        haystack = f"{summary} {location}".lower()
        tokens = {w for w in re.findall(r"[a-z0-9]{3,}", haystack)}

        matched_lists = []
        for lst in lists:
            lname = (lst.get("name") or "").lower()
            ltoks = {w for w in re.findall(r"[a-z0-9]{3,}", lname)}
            if (lname and lname in haystack) or (ltoks and ltoks & tokens):
                matched_lists.append({"id": lst["id"], "name": lst["name"], "item_count": len(lst.get("items") or [])})

        matched_routines = []
        for r in routines:
            rname = (r.get("name") or "").lower()
            rtoks = {w for w in re.findall(r"[a-z0-9]{3,}", rname)}
            if (rname and rname in haystack) or (rtoks and rtoks & tokens):
                matched_routines.append({"id": r["id"], "name": r["name"]})

        if matched_lists or matched_routines:
            suggestions.append({
                "source": "calendar",
                "event": summary,
                "start": ev.get("start"),
                "location": location or None,
                "matched_lists": matched_lists,
                "matched_routines": matched_routines,
                "requires_confirmation": True,
            })

    return {
        "events_scanned": len(parsed),
        "suggestions": suggestions,
        "auto_applied": False,
    }
