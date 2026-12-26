"""The floor plan (spec 014): optional box geometry on rooms, zones and spots.

Geometry is metres in one home frame: x to the right, y down the page (as drawn in the 2D plan),
z up from the floor. A box is {x, y, w, d, h, z}: its top-left floor corner, its width (along x),
depth (along y), height, and the height of its bottom above the floor (a wall shelf has z > 0).

Geometry lives on the location records in `locations.yaml`, so a layout change is an ordinary
commit and renaming a place never touches the plan. Rooms and zones that haven't been drawn yet get
a proposed layout, flagged `proposed: true`, so the plan is never empty. (The 3D view and the photo map
that once sat on top of the plan were retired in spec 048.)
"""
from __future__ import annotations

import math
from collections import defaultdict

from .errors import DomainError
from .util import slugify

GEOMETRY_KEYS = ("x", "y", "w", "d", "h", "z")
DEFAULT_H = {"room": 2.5, "zone": 0.8, "spot": 0.12}
TOLERANCE_M = 0.05
ROOM_GAP_M = 0.4
ROW_WIDTH_M = 13.0


def parse_geometry(kind: str, g: dict) -> dict:
    if kind not in DEFAULT_H:
        raise DomainError(422, "not_on_plan", "Only rooms, zones and spots have a place on the plan.")
    if not isinstance(g, dict):
        raise DomainError(422, "validation_error", "geometry is an object {x, y, w, d, h, z}.")
    out: dict[str, float] = {}
    for key in GEOMETRY_KEYS:
        if g.get(key) is None:
            continue
        try:
            value = float(g[key])
        except (TypeError, ValueError):
            raise DomainError(422, "validation_error", f"geometry.{key} must be a number.") from None
        if not math.isfinite(value):
            raise DomainError(422, "validation_error", f"geometry.{key} must be a finite number.")
        out[key] = round(value, 3)
    missing = [k for k in ("x", "y", "w", "d") if k not in out]
    if missing:
        raise DomainError(422, "validation_error", f"geometry needs {', '.join(missing)}.")
    out.setdefault("h", DEFAULT_H[kind])
    out.setdefault("z", 0.0)
    if not (0.05 <= out["w"] <= 100 and 0.05 <= out["d"] <= 100):
        raise DomainError(422, "validation_error", "Width and depth are between 5 cm and 100 m.")
    if not 0.02 <= out["h"] <= 10:
        raise DomainError(422, "validation_error", "Height is between 2 cm and 10 m.")
    if not 0 <= out["z"] <= 10:
        raise DomainError(422, "validation_error", "Elevation (z) is between 0 and 10 m.")
    return {k: out[k] for k in GEOMETRY_KEYS}


def inside(child: dict, parent: dict, tol: float = TOLERANCE_M) -> bool:
    return (child["x"] >= parent["x"] - tol and child["y"] >= parent["y"] - tol
            and child["x"] + child["w"] <= parent["x"] + parent["w"] + tol
            and child["y"] + child["d"] <= parent["y"] + parent["d"] + tol)


def carry_box(box: dict | None, old: dict | None, new: dict | None, vertical: bool = False) -> dict | None:
    """A box moved along with its parent (spec 031): the same size at the same offset from the new parent's
    top-left corner, pulled back inside when it pokes out. `vertical` (a spot on another piece of furniture)
    keeps its height above the parent's bottom too. None when either parent isn't drawn or the box is bigger
    than the new parent: the caller takes it off the plan. Pure."""
    if not box or not old or not new:
        return None
    if box["w"] > new["w"] + TOLERANCE_M or box["d"] > new["d"] + TOLERANCE_M:
        return None
    x = new["x"] + (box["x"] - old["x"])
    y = new["y"] + (box["y"] - old["y"])
    x = min(max(x, new["x"]), new["x"] + new["w"] - box["w"])
    y = min(max(y, new["y"]), new["y"] + new["d"] - box["d"])
    out = {**box, "x": round(x, 3), "y": round(y, 3)}
    if vertical:
        z = new["z"] + (box["z"] - old["z"])
        out["z"] = round(min(max(z, new["z"]), new["z"] + new["h"]), 3)
    return out


def _box(x: float, y: float, w: float, d: float, h: float, z: float = 0.0) -> dict:
    return {"x": round(x, 3), "y": round(y, 3), "w": round(w, 3), "d": round(d, 3),
            "h": round(h, 3), "z": round(z, 3)}


def layout_zones(room: dict, zones: list[dict]) -> list[dict]:
    """Proposed boxes for zones: a grid inside the room, each box pushed against the cell's wall."""
    n = len(zones)
    if not n:
        return []
    cols = math.ceil(math.sqrt(n))
    rows = math.ceil(n / cols)
    cw, cd = room["w"] / cols, room["d"] / rows
    out = []
    for i in range(n):
        r, c = divmod(i, cols)
        w, d = cw * 0.62, min(cd * 0.45, 0.7)
        x = room["x"] + c * cw + (cw - w) / 2
        y = room["y"] + r * cd + (0.08 if r == 0 else cd - d - 0.08)
        out.append(_box(x, y, w, d, DEFAULT_H["zone"]))
    return out


def room_layout(locs: dict[str, dict]) -> dict[str, tuple[dict, bool]]:
    """{room id: (box, proposed)} for every room. A drawn room keeps its box; the others get a
    suggested box in rows *below* the drawn rooms, starting at their left edge, so a suggestion
    never covers a room you drew (B-17, SC-040-24). Pure: the same places give the same boxes."""
    rooms = [l for l in locs.values() if l.get("parent") == "home" and l["kind"] == "room"]
    zones = defaultdict(int)
    for l in locs.values():
        if l["kind"] == "zone":
            zones[l.get("parent")] += 1
    placed = [r["geometry"] for r in rooms if r.get("geometry")]
    x0 = min((g["x"] for g in placed), default=0.0)
    cursor_x = x0
    cursor_y = max((g["y"] + g["d"] for g in placed), default=-ROOM_GAP_M) + ROOM_GAP_M
    row_d = 0.0
    out: dict[str, tuple[dict, bool]] = {}
    for room in rooms:
        if room.get("geometry"):
            out[room["id"]] = (room["geometry"], False)
            continue
        w, d = min(6.0, 3.6 + 0.4 * max(0, zones[room["id"]] - 3)), 3.2
        if cursor_x + w > x0 + ROW_WIDTH_M and cursor_x > x0:
            cursor_x, cursor_y, row_d = x0, cursor_y + row_d + ROOM_GAP_M, 0.0
        out[room["id"]] = (_box(cursor_x, cursor_y, w, d, DEFAULT_H["room"]), True)
        cursor_x += w + ROOM_GAP_M
        row_d = max(row_d, d)
    return out


def room_overlaps(locs: dict[str, dict], sent) -> list[dict]:
    """Drawn rooms that overlap by more than TOLERANCE_M both ways, for pairs where at least one
    room is in `sent` (B-18, SC-040-25). A warning, not an error: an L-shaped flat is two boxes."""
    rooms = [l for l in locs.values() if l["kind"] == "room" and l.get("geometry")]
    out = []
    for i, a in enumerate(rooms):
        for b in rooms[i + 1:]:
            if a["id"] not in sent and b["id"] not in sent:
                continue
            ga, gb = a["geometry"], b["geometry"]
            ix = min(ga["x"] + ga["w"], gb["x"] + gb["w"]) - max(ga["x"], gb["x"])
            iy = min(ga["y"] + ga["d"], gb["y"] + gb["d"]) - max(ga["y"], gb["y"])
            if ix > TOLERANCE_M + 1e-9 and iy > TOLERANCE_M + 1e-9:
                first, other = (a, b) if a["id"] in sent else (b, a)
                area = round(ix * iy, 2)
                out.append({"place": first["id"], "overlaps": other["id"], "area_m2": area,
                            "detail": f"{first['name']} overlaps {other['name']} by {area:.1f} m²."})
    return out


class PlanMixin:
    # ══ reading ═════════════════════════════════════════════════════════════
    def _children(self) -> dict[str | None, list[dict]]:
        kids: dict[str | None, list[dict]] = defaultdict(list)
        for loc in self.locations.values():
            kids[loc.get("parent")].append(loc)
        return kids

    def plan(self, item: str | None = None) -> dict:
        kids = self._children()
        rooms = [l for l in kids.get("home", []) if l["kind"] == "room"]
        layout = room_layout(self.locations)

        heat: dict[str, float] = defaultdict(float)
        answer = None
        if item:
            doc = self.store.item(item)
            if not doc:
                raise DomainError(404, "not_found", f"No item called '{item}'.")
            likely = self.likely(doc)
            for entry in likely["likely"]:
                for lid in self.ancestors(entry["location"]):
                    heat[lid] += entry["p"]
            answer = {"id": doc["id"], "name": doc["name"], "status": likely["status"],
                      "likely": likely["likely"], "search_order": likely["search_order"],
                      "last_seen": doc.get("last_seen"),
                      # the map's "Check: 1 … → 2 …" leaves out places you ruled out lately (spec 033)
                      "checked_not_at": self.checked_not_at(doc, self.store.checks_for(doc["id"]))}
        pins: dict[str, list[dict]] = defaultdict(list)
        for it in self.store.items():
            if it.get("last_seen"):
                pins[it["last_seen"]["location"]].append({"id": it["id"], "name": it["name"]})

        def node(loc: dict, geometry: dict | None, proposed: bool) -> dict:
            here = sorted(pins.get(loc["id"], []), key=lambda t: (t["name"], t["id"]))
            return {"id": loc["id"], "name": loc["name"], "kind": loc["kind"], "phrase": self.phrase(loc["id"]),
                    "geometry": geometry, "proposed": proposed, "heat": round(heat.get(loc["id"], 0.0), 4),
                    "items": [t["name"] for t in here], "things": here}

        out_rooms = []
        for room in rooms:
            zones = [z for z in kids.get(room["id"], []) if z["kind"] == "zone"]
            rg, proposed = layout[room["id"]]
            missing = [z for z in zones if not z.get("geometry")]
            proposals = dict(zip((z["id"] for z in missing), layout_zones(rg, missing)))
            zone_nodes = []
            for zone in zones:
                zg = zone.get("geometry") or proposals[zone["id"]]
                spots = [node(s, s.get("geometry"), False) for s in kids.get(zone["id"], [])]
                zone_nodes.append(node(zone, zg, not zone.get("geometry")) | {"spots": spots})
            out_rooms.append(node(room, rg, proposed) | {"zones": zone_nodes})

        away = [node(l, None, False) for l in kids.get("home", []) if l["kind"] == "virtual"]
        boxes = [r["geometry"] for r in out_rooms]
        bounds = {"x0": min((b["x"] for b in boxes), default=0.0),
                  "y0": min((b["y"] for b in boxes), default=0.0),
                  "x1": max((b["x"] + b["w"] for b in boxes), default=4.0),
                  "y1": max((b["y"] + b["d"] for b in boxes), default=3.0)}
        return {"rooms": out_rooms, "away": away, "bounds": bounds, "item": answer,
                "unsaved": sum(r["proposed"] + sum(z["proposed"] for z in r["zones"]) for r in out_rooms)}

    # ══ writing ═════════════════════════════════════════════════════════════
    def save_plan(self, places: dict[str, dict | None], when=None) -> dict:
        """Set or clear geometry on many places in one commit (SC-014-02)."""
        if not places:
            raise DomainError(422, "validation_error", "Send at least one place.")
        with self._lock:                         # read, check and write as one step (B-02)
            sha, changed, warnings = self._save_plan_locked(places, when)
        return {"changed": len(changed), "commit": sha, "warnings": warnings}

    def _save_plan_locked(self, places: dict[str, dict | None], when=None):
        locs = {lid: dict(loc) for lid, loc in self.locations.items()}
        changed = []
        for lid, g in places.items():
            if lid not in locs:
                raise DomainError(404, "not_found", f"No place called '{lid}'.")
            if g is None:
                locs[lid].pop("geometry", None)
            else:
                locs[lid]["geometry"] = parse_geometry(locs[lid]["kind"], g)
            if locs[lid].get("geometry") != self.locations[lid].get("geometry"):
                changed.append(locs[lid]["name"])
        self._validate_plan(locs)
        warnings = room_overlaps(locs, places)
        if not changed:
            return None, changed, warnings
        more = f" +{len(changed) - 3} more" if len(changed) > 3 else ""
        message = f"plan: {', '.join(changed[:3])}{more}"
        docs = list(locs.values())
        with self.repo.transaction(message, when) as tx:
            tx.write_yaml("locations.yaml", docs)
        self.store.put_list("locations", docs, tx.sha)
        self._reload()
        return tx.sha, changed, warnings

    def add_places(self, label: str, batch: list[dict], when=None) -> dict:
        """Rooms, furniture and their spots with their boxes, in one commit (spec 041): something you drew, or a
        template. Rows are `create_places`' plus `geometry`. A name already used beside it gets a number, because a
        second desk is a second desk. All or nothing."""
        from .service import PARENT_KIND
        label = " ".join(str(label or "").split())
        if not 1 <= len(label) <= 60:
            raise DomainError(422, "validation_error", "Say what you're adding, in 1–60 characters.", field="label")
        rows = self._place_rows(batch)
        for r in rows:
            if r["kind"] == "virtual":
                raise DomainError(422, "validation_error", f"Row {r['n']}: places you go aren't on the plan.", row=r["n"])
            if r["geometry"] is not None:
                r["geometry"] = parse_geometry(r["kind"], r["geometry"])
            elif r["kind"] != "spot":
                raise DomainError(422, "validation_error", f"Row {r['n']}: {r['name']} needs a box on the plan.", row=r["n"])
        spots = sum(r["kind"] == "spot" for r in rows)
        with self._lock:
            self.sync_if_stale()
            layout = room_layout(self.locations)
            locs = {lid: dict(loc) for lid, loc in self.locations.items()}
            ids: dict[str, str] = {}
            created = []
            for r in rows:
                parent = ids.get(r["parent"]) or (r["parent"] if r["parent"] in locs else None)
                if parent is None or locs[parent]["kind"] != PARENT_KIND[r["kind"]]:
                    raise DomainError(422, "invalid_parent",
                                      f"Row {r['n']}: a {r['kind']} goes inside a {PARENT_KIND[r['kind']]}.", row=r["n"])
                if r["kind"] == "zone" and not locs[parent].get("geometry"):
                    locs[parent]["geometry"] = layout[parent][0]        # it was only suggested: keep it where it's shown
                beside = {l["name"].casefold() for l in locs.values() if l.get("parent") == parent}
                name, n = r["name"], 2
                while name.casefold() in beside:
                    name, n = f"{r['name'][:56]} {n}", n + 1
                base = slugify(name, "place")
                loc = {"id": self._unique(base if parent == "home" else f"{parent}-{base}", set(locs)), "name": name,
                       "kind": r["kind"], "parent": parent, "phrase": r["phrase"], "search_cost_s": r["cost"], "notes": ""}
                if r["geometry"]:
                    loc["geometry"] = r["geometry"]
                locs[loc["id"]] = loc
                ids[r["key"]] = loc["id"]
                created.append({"key": r["key"], "id": loc["id"], "name": name, "kind": r["kind"]})
            self._validate_plan(locs)
            made = [c["id"] for c in created]
            sha = self._write_locations(list(locs.values()), f"place: add {label}" + (
                f" with {spots} spot{'s' if spots != 1 else ''}" if spots else ""), when)
        return {"commit": sha, "label": label, "created": created, "ids": ids, "spots": spots,
                "warnings": room_overlaps(locs, made)}

    @staticmethod
    def _validate_plan(locs: dict[str, dict]) -> None:
        for loc in locs.values():
            g = loc.get("geometry")
            parent = locs.get(loc.get("parent") or "")
            if not g or loc["kind"] == "room" or not parent:
                continue
            pg = parent.get("geometry")
            if pg is None:
                if loc["kind"] == "zone":
                    raise DomainError(422, "parent_not_on_plan",
                                      f"Draw {parent['name']} on the plan before the places inside it.",
                                      place=loc["id"])
                continue
            if not inside(g, pg):
                raise DomainError(422, "outside_parent",
                                  f"{loc['name']} has to fit inside {parent['name']}.", place=loc["id"])
            if loc["kind"] == "spot" and not (pg["z"] - TOLERANCE_M <= g["z"] <= pg["z"] + pg["h"] + 0.3):
                raise DomainError(422, "outside_parent",
                                  f"{loc['name']} has to be at a height within {parent['name']}.",
                                  place=loc["id"])
