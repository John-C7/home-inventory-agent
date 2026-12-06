"""Checklists (spec 018): "Leaving the house", "Travel", "Gym bag".

A list is a named set of items plus a target place (usually a virtual place such as "In your bag").
Each row shows where the item is now. Packing ticked rows records one bulk sighting at the
target ("packed: Travel (5 items) → Bag"), so the answer cards and history stay truthful. Packing
needs the rows you ticked, or `everything` (spec 032): a tap never claims the keys are in the bag
when you didn't touch them. Unpacking puts things back where they were before the bag
("unpacked: Passport ← Bag"). Lists live in `lists.yaml`.
"""
from __future__ import annotations

from datetime import datetime

from .errors import DomainError
from .usage import names_line
from .util import iso, now, parse_dt, slugify

MAX_LIST_ITEMS = 60


class ListsMixin:
    def _list(self, lid: str) -> dict:
        if lid not in self.lists:
            raise DomainError(404, "not_found", f"No list called '{lid}'.")
        return self.lists[lid]

    def _list_fields(self, data: dict, base: dict) -> dict:
        out = dict(base)
        if "name" in data:
            out["name"] = " ".join(str(data["name"] or "").split())
        if not 1 <= len(out.get("name") or "") <= 60:
            raise DomainError(422, "validation_error", "List names are 1–60 characters.")
        if "items" in data:
            if not isinstance(data["items"] or [], list):
                raise DomainError(422, "validation_error", "items is a list of item ids.", field="items")
            ids = list(dict.fromkeys(data["items"] or []))
            if len(ids) > MAX_LIST_ITEMS:
                raise DomainError(422, "validation_error", f"A list has at most {MAX_LIST_ITEMS} items.")
            kept = set(base.get("items") or [])
            for iid in ids:
                # A thing archived while on the list may stay on it (rows skip it): removing another thing with ×
                # sends the list back as it is (spec 032). A new one has to be live.
                self._item(iid, allow_archived=iid in kept)
            out["items"] = ids
        if "target" in data:
            target = data["target"] or None
            if target:
                loc = self._location(target)
                if loc["kind"] == "home":
                    raise DomainError(422, "too_vague", "Pack into a room, a place in it, or a bag.")
                if loc["kind"] == "person":    # spec 034
                    raise DomainError(422, "use_loans", f"A list packs into a place. To give things to "
                                      f"{loc['name']}, use Lend… on each thing's page.", field="target")
            out["target"] = target
        if "notes" in data:
            out["notes"] = " ".join(str(data["notes"] or "").split())[:200]
        return out

    def create_list(self, data: dict, when: datetime | None = None) -> dict:
        base = {"id": "", "name": "", "items": [], "target": None, "notes": "",
                "created_at": iso(when or now())}
        doc = self._list_fields(data, base)

        def change(docs):                       # under the world lock (B-02)
            doc["id"] = self._unique(slugify(doc["name"], "list"), {d["id"] for d in docs})
            return docs + [doc], doc

        commit, _ = self._mutate_list("lists", change, f"list: add {doc['name']} ({len(doc['items'])} items)", when)
        return self.list_view(doc["id"]) | {"commit": commit}

    def update_list(self, lid: str, patch: dict) -> dict:
        def change(docs):
            doc = self._list_fields(patch, self._list(lid))
            return [doc if x["id"] == lid else x for x in docs], doc

        commit, _ = self._mutate_list("lists", change, lambda d: f"list: edit {d['name']}")
        return self.list_view(lid) | {"commit": commit}

    def delete_list(self, lid: str) -> None:
        def change(docs):
            doc = self._list(lid)
            return [x for x in docs if x["id"] != lid], doc

        self._mutate_list("lists", change, lambda d: f"list: delete {d['name']}")

    def list_view(self, lid: str) -> dict:
        doc = self._list(lid)
        target = doc.get("target")
        rows = []
        for iid in doc["items"]:
            it = self.store.item(iid)
            if not it or it.get("archived"):
                continue
            last = it.get("last_seen")
            at_target = bool(target and last and target in self.ancestors(last["location"]))
            # A "not there" at the target (or a place inside it) since the last sighting wins (spec 030):
            # Lists, Find and the place agree that it isn't in the bag. The check has to cover where it was
            # last seen: looking in the bag's main pocket doesn't rule out the front pocket.
            covered = set(self.ancestors(last["location"])) if at_target else set()
            missed = [c for c in self.checked_not_at(it, self.store.checks_for(iid))
                      if c["location"] in covered and target in self.ancestors(c["location"])]
            if missed:
                at_target = False
            likely = self.likely(it)
            # Where Unpack puts it back by default (spec 032): the last place it was seen before the bag.
            back = self._before(iid, target) if at_target else None
            rows.append({"item": self._lite(it), "last_seen": last, "at_target": at_target,
                         "not_found_at_target": {"at": missed[0]["at"]} if missed else None,
                         "likely": likely["likely"][:3], "importance": it.get("importance"),
                         "unpack_to": {"id": back, "phrase": self.phrase(back)} if back else None})
        return doc | {"rows": rows, "target_view": self.location_view(target) if target else None,
                      "ready": sum(r["at_target"] for r in rows), "total": len(rows)}

    def all_lists(self) -> list[dict]:
        return [self.list_view(lid) for lid in self.lists]

    def pack(self, lid: str, data: dict, when: datetime | None = None, everything: bool = False) -> dict:
        """Pack the ticked `items`, or with `everything` every row that isn't there yet (spec 032)."""
        doc = self._list(lid)
        if not doc.get("target"):
            raise DomainError(409, "no_target", "Choose where this list packs into first.")
        asked = data.get("items") or []
        if not asked and not everything:
            raise DomainError(422, "validation_error", "Tick what you packed first, or pack everything on the list.",
                              field="items")
        view = self.list_view(lid)
        # Pack everything leaves out what someone has (spec 034): it isn't here to pack. A ticked one is packed.
        lent = [r for r in view["rows"] if not r["at_target"] and r["last_seen"] and self.is_person(r["last_seen"]["location"])]
        ids = asked or [r["item"]["id"] for r in view["rows"] if not r["at_target"] and r not in lent]
        ids = [i for i in dict.fromkeys(ids) if i in doc["items"]]
        if not ids:
            raise DomainError(409, "nothing_to_pack", "Everything on this list is already there." if not lent else
                              f"Everything else is there, and {names_line([r['item']['name'] for r in lent])} "
                              f"{'is' if len(lent) == 1 else 'are'} on loan.")
        pairs = [self._sighting_record({"item": i, "location": doc["target"], "source": "placed"}, when)
                 for i in ids]
        target = self.locations[doc["target"]]["name"]
        noun = "item" if len(ids) == 1 else "items"
        sha = self._write_sightings(pairs, f"packed: {doc['name']} ({len(ids)} {noun}) → {target}", when)
        return {"count": len(ids), "commit": sha, "list": self.list_view(lid)}

    def _before(self, iid: str, target: str) -> str | None:
        """Where the thing was last seen outside `target` (and the places in it): where it was before the bag.
        Deleted places are skipped."""
        rows = self.store.sightings_for(iid)                      # in the order they were recorded
        for _, _, r in sorted(((parse_dt(r["seen_at"]), i, r) for i, r in enumerate(rows)),
                              key=lambda t: t[:2], reverse=True):
            loc = r["location"]
            if loc in self.locations and target not in self.ancestors(loc):
                return loc
        return None

    def unpack(self, lid: str, data: dict, when: datetime | None = None) -> dict:
        """Take things out of the list's place (spec 032): each goes to `to`, or back to where it was before.
        One sighting commit, "unpacked: Passport ← Bag", so Undo and History need nothing new."""
        doc = self._list(lid)
        target = doc.get("target")
        if not target or target not in self.locations:
            raise DomainError(409, "no_target", "This list doesn't pack into anywhere, so there's nothing to unpack.")
        ids = [i for i in dict.fromkeys(data.get("items") or []) if isinstance(i, str)]
        if not ids:
            raise DomainError(422, "validation_error", "Choose what you took out.", field="items")
        to = data.get("to") or None
        where = self.phrase(target)
        if to:
            self._location(to)
            if to == "home":
                raise DomainError(422, "too_vague", "Pick a room or a place inside it, not the whole home.")
            if target in self.ancestors(to):
                raise DomainError(422, "validation_error", f"That's still {where[:1].lower() + where[1:]}. "
                                  "Pick where it went instead.", field="to")
        with self._lock:                         # checked and written under the lock: a double tap unpacks once
            pairs, moves = [], []
            for iid in ids:
                if iid not in doc["items"]:
                    raise DomainError(422, "not_on_list", f"'{iid}' isn't on {doc['name']}.", item=iid)
                item = self._item(iid)
                last = item.get("last_seen")
                if not last or last["location"] not in self.locations or target not in self.ancestors(last["location"]):
                    raise DomainError(422, "not_packed", f"{item['name']} isn't {where[:1].lower() + where[1:]}, "
                                      "so there's nothing to unpack.", item=iid)
                dest = to or self._before(iid, target)
                if not dest:
                    raise DomainError(422, "no_earlier_place", f"Say where {item['name']} went: it wasn't seen "
                                      "anywhere else before.", item=iid)
                pairs.append(self._sighting_record({"item": iid, "location": dest, "source": "placed"}, when))
                moves.append({"item": iid, "name": item["name"], "to": dest, "to_phrase": self.phrase(dest)})
            what = moves[0]["name"] if len(moves) == 1 else f"{len(moves)} items"
            sha = self._write_sightings(pairs, f"unpacked: {what} ← {self.locations[target]['name']}", when)
        return {"count": len(moves), "commit": sha, "moves": moves, "list": self.list_view(lid)}
