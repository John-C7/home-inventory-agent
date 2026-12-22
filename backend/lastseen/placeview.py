"""Place view (spec 023): click the Desk on the map and see the desk.

One call gathers everything about one place (a room, a piece of furniture, or a spot on it):
- **What's there**, grouped by spot, ordered top to bottom, with when each thing was last seen.
- **What's probably there**: items last seen elsewhere that the locator still gives at least
  15% here (you moved the keys but they "usually" live in the bowl).
- **Recent changes**: commits that moved things in or out of it (the commit index, spec 020).
"""
from __future__ import annotations

import re

from . import locator
from .errors import DomainError
from .util import ago_words, now, parse_dt

LIKELY_MIN = 0.15
PLACE_CARD_ITEMS = 12          # things listed on Find's place card (spec 030)
MAX_CONFIRM = 200              # things confirmed in one go, like moving (SC-040-20)
# Spots without geometry are ordered by their names: "Top shelf" first, "Drawer 2" after "Drawer 1",
# "Bottom" last.
_RANK = [(re.compile(r"desk top|surface|counter|worktop"), 2),      # checked first: "desk top" isn't "top"
         (re.compile(r"\btop\b|\bupper\b"), 0), (re.compile(r"\bshelf\b|\brail\b|\bhooks?\b"), 1),
         (re.compile(r"\bdrawer\b"), 3), (re.compile(r"\bbottom\b|\blower\b|\bfloor\b|\bunder\b"), 5)]


# Things go *in* these, and *on* everything else (a desk, a shelf, the hooks). "case" only as its own word:
# a bookcase is shelves.
_INSIDE = re.compile(r"(bag|box|drawer|wardrobe|cupboard|cabinet|basket|closet|chest|pocket|locker|bin)s?\b|\bcases?\b")


def preposition(kind: str, name: str) -> str:
    """"in" or "on", for "In it" / "On it" over the things a place holds (spec 031). Rooms and away places
    are "in"; furniture and spots by their name. Pure."""
    if kind == "person":                    # "With Sam" (spec 034)
        return "with"
    if kind in ("room", "virtual", "home"):
        return "in"
    return "in" if _INSIDE.search(name.lower()) else "on"


def spot_rank(name: str, geometry: dict | None) -> tuple:
    if geometry:
        return (0, -(geometry["z"] + geometry["h"]), name)
    low = name.lower()
    rank = next((r for pattern, r in _RANK if pattern.search(low)), 4)
    number = re.search(r"(\d+)", low)
    return (1, rank, int(number.group(1)) if number else 0, name)


class PlaceViewMixin:
    def _descendants_of(self, lid: str) -> list[str]:
        return [l for l in self.locations if l != lid and lid in self.ancestors(l)]

    def _plan_node(self, lid: str) -> tuple[dict | None, dict | None]:
        """(node, its room node) from the plan, which includes suggested geometry for undrawn places."""
        for room in self.plan()["rooms"]:
            if room["id"] == lid:
                return room, room
            for zone in room["zones"]:
                if zone["id"] == lid:
                    return zone, room
                for spot in zone["spots"]:
                    if spot["id"] == lid:
                        return spot | {"geometry": spot.get("geometry") or zone["geometry"],
                                       "zone_geometry": zone["geometry"]}, room
        return None, None

    def place_view(self, lid: str) -> dict:
        loc = self._location(lid)
        if loc["kind"] == "home":
            raise DomainError(422, "too_vague", "Pick a room, a piece of furniture or a spot.")
        node, room = self._plan_node(lid)
        inside = {lid, *self._descendants_of(lid)}
        items = self.store.items_last_seen_in(inside)
        groups: dict[str, list[dict]] = {}
        for d in items:
            groups.setdefault(d["last_seen"]["location"], []).append(d)

        contents_counts = self._evidence().get("contents_counts") or {}

        def row(d: dict) -> dict:
            lk = self.likely(d)
            here = sum(x["p"] for x in lk["likely"] if x["location"] in inside)
            is_c = bool(d.get("is_container"))
            return self._lite(d) | {
                "last_seen": d["last_seen"],
                "p_here": round(here, 3),
                "importance": d.get("importance"),
                "garment": self.is_garment(d["category"]),
                "is_container": is_c,
                "contents_count": int(contents_counts.get(d["id"], 0)) if is_c else 0,
                "container": d.get("container") or None,
                "inventory": d.get("inventory") or None,
            }

        kids = [l for l in self.locations.values() if l.get("parent") == lid]
        node_geo = {n["id"]: n.get("geometry") for n in self._plan_children(node)} if node else {}
        children = []
        for k in sorted(kids, key=lambda k: spot_rank(k["name"], node_geo.get(k["id"]) or k.get("geometry"))):
            sub = {k["id"], *self._descendants_of(k["id"])}
            rows = [row(d) for l in sub for d in groups.get(l, [])]
            rows.sort(key=lambda r: parse_dt(r["last_seen"]["at"]), reverse=True)
            children.append({"id": k["id"], "name": k["name"], "kind": k["kind"], "phrase": self.phrase(k["id"]),
                             "geometry": node_geo.get(k["id"]), "items": rows})
        direct = sorted((row(d) for d in groups.get(lid, [])),
                        key=lambda r: parse_dt(r["last_seen"]["at"]), reverse=True)

        # The locator only gives a share to places with a sighting, plus Elsewhere (always), so only
        # things ever seen in this place can be "probably here" (B-15). For Elsewhere, every thing.
        candidates = (self.store.items() if locator.ELSEWHERE in inside else self.store.items_seen_in(inside))
        probably = []
        for d in candidates:
            if (d.get("last_seen") or {}).get("location") in inside:
                continue
            lk = self.likely(d)
            here = sum(x["p"] for x in lk["likely"] if x["location"] in inside)
            if here >= LIKELY_MIN:
                probably.append(self._lite(d) | {"p_here": round(here, 3), "last_seen": d.get("last_seen")})
        probably.sort(key=lambda r: -r["p_here"])

        return {"id": lid, "name": loc["name"], "kind": loc["kind"], "phrase": self.phrase(lid),
                "path": [n for n in self.location_path(lid) if n != self.locations["home"]["name"]],
                "crumbs": [{"id": l, "name": self.locations[l]["name"]} for l in reversed(self.ancestors(lid))],
                "preposition": preposition(loc["kind"], loc["name"]),
                "parent": loc.get("parent"), "notes": loc.get("notes") or "",
                "search_cost_s": self.search_cost(lid),
                "geometry": node.get("geometry") if node else None, "proposed": bool(node and node.get("proposed")),
                "room": {"id": room["id"], "name": room["name"], "geometry": room["geometry"]} if room else None,
                "children": children, "items": direct, "count": len(items), "probably": probably[:12],
                "recent": [self._commit_view(c) for c in self.store.commits(places_any=sorted(inside), limit=8)]}

    def confirm_place(self, lid: str, data: dict, when=None) -> dict:
        """"Everything here is still here" (spec 031): one commit with a sighting for each thing at the spot it
        was last seen in, so the Wardrobe's top shelf stays the top shelf. `items` picks some of them, `spot` one
        spot inside the place; a thing last seen anywhere else is refused, so a tap never moves anything."""
        loc = self._location(lid)
        if loc["kind"] == "home":
            raise DomainError(422, "too_vague", "Pick a room, a piece of furniture or a spot, not the whole home.")
        scope_id = data.get("spot") or lid
        if scope_id != lid:
            spot = self._location(scope_id)
            if scope_id not in self._descendants_of(lid):
                raise DomainError(422, "validation_error", f"{spot['name']} isn't part of {loc['name']}.", field="spot")
        scope = {scope_id, *self._descendants_of(scope_id)}
        where = self.locations[scope_id]
        here = f"{preposition(where['kind'], where['name'])} {where['name']}"
        ids = data.get("items")
        with self._lock:            # read where things are and write the sightings as one step
            if ids is not None:
                ids = list(dict.fromkeys(ids))
                if not ids:
                    raise DomainError(422, "validation_error",
                                      "Choose at least one thing, or leave items out to confirm everything here.",
                                      field="items")
                docs = [self._item(i) for i in ids]
                away = [d for d in docs if (d.get("last_seen") or {}).get("location") not in scope]
                if away:
                    names = ", ".join(d["name"] for d in away)
                    was = "was" if len(away) == 1 else "were"
                    raise DomainError(422, "not_here",
                                      f"{names} {was} last seen somewhere else, not {here}. "
                                      f"Use Moved it… to say where {'it is' if len(away) == 1 else 'they are'} now.",
                                      items=[d["id"] for d in away])
            else:
                docs = self.store.items_last_seen_in(scope)
                if not docs:
                    raise DomainError(422, "nothing_here",
                                      f"Nothing was last seen {here}, so there's nothing to confirm.")
            if len(docs) > MAX_CONFIRM:
                raise DomainError(422, "validation_error", f"Confirm at most {MAX_CONFIRM} things at once.")
            pairs = [self._sighting_record({"item": d["id"], "location": d["last_seen"]["location"]}, when)
                     for d in docs]
            message = (f"seen: {len(docs)} items @ {where['name']}" if len(docs) > 1
                       else f"seen: {docs[0]['name']} @ {self.short_path(docs[0]['last_seen']['location'])}")
            sha = self._write_sightings(pairs, message, when)
        return {"count": len(docs), "commit": sha, "items": [d["id"] for d in docs]}

    def place_answer(self, lid: str) -> dict | None:
        """Find's place card (spec 030): "In your bag · 4 things", what was last seen in it or inside it,
        newest first, each with how likely it's still there and whether you checked and didn't find it."""
        loc = self.locations.get(lid)
        if not loc or loc["kind"] == "home":
            return None
        inside = {lid, *self._descendants_of(lid)}
        docs = sorted(self.store.items_last_seen_in(inside), key=lambda d: parse_dt(d["last_seen"]["at"]),
                      reverse=True)
        t = now()
        rows = []
        for d in docs[:PLACE_CARD_ITEMS]:
            last = d["last_seen"]
            here = sum(x["p"] for x in self.likely(d, t)["likely"] if x["location"] in inside)
            # a check here that covers where it was last seen (not a check of a different shelf)
            covered = set(self.ancestors(last["location"])) & inside
            missed = [c for c in self.checked_not_at(d, self.store.checks_for(d["id"])) if c["location"] in covered]
            rows.append({"id": d["id"], "name": d["name"], "importance": d.get("importance"),
                         "garment": self.is_garment(d["category"]), "location": last["location"],
                         "where": self.phrase(last["location"]) if last["location"] != lid else None,
                         "at": last["at"], "ago": ago_words(last["at"], t), "p_here": round(here, 3),
                         "checked_not_here_at": missed[0]["at"] if missed else None})
        return {"id": lid, "kind": loc["kind"], "name": loc["name"], "phrase": self.phrase(lid),
                "href": f"#/place/{lid}", "count": len(docs), "items": rows, "more": max(0, len(docs) - len(rows))}

    @staticmethod
    def _plan_children(node: dict) -> list[dict]:
        return (node.get("zones") or []) + (node.get("spots") or [])
