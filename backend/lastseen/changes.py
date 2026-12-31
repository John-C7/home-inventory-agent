"""What a phone app needs to work while the computer sleeps (spec 060, ADR-0032): what changed since a commit, whether an edit
clashes with one made in the meantime, and the answer to a change that was sent twice."""
from __future__ import annotations

from .closet import picture_of
from .errors import DomainError
from .worldrepo import SAFE_REV, WorldBusyError

PHONE_SHAPE = 3      # raise it when a copy gains a field: a phone that has an older shape then asks for everything once (spec 064)
LISTS = {"categories.yaml": "categories", "locations.yaml": "places", "lists.yaml": "lists", "routines.yaml": "routines"}


def _same(key: str, value):
    """A field as it would be saved, so that "Black" and "black " are the same tag, and nothing is the same as empty."""
    if key in ("tags", "aliases"):
        value = [" ".join(str(v).split()).casefold() for v in value or []]
    elif isinstance(value, str):
        value = value.strip()
    elif isinstance(value, dict):
        value = {k: s for k, v in value.items() if (s := _same("", v)) is not None}
    return value or None


class ChangesMixin:
    def changes_since(self, since: str | None = None) -> dict:
        """Everything that is different from how it was at the commit `since`, as it is now: whole things and whole lists, so
        applying it twice does no harm. Without `since`, or when that commit isn't known (another home, or its history was
        squashed), it's everything, and `full` says to start over.

        All of it is read from SQLite at one moment, not from what this program remembers: another program may just have added a
        place, and a phone that took the new `head` without it would never ask again."""
        self.sync_if_stale()
        with self.store.reading():
            head = self.store.head()
            if not head:
                raise WorldBusyError()              # SQLite is being caught up with git right now
            rows = self.store.commits_since(since) if since and SAFE_REV.fullmatch(since) else None
            full = rows is None
            touched = set() if full else {f for r in rows for f in r["files"]}
            ids = {f[len("items/"):-len(".yaml")] for f in touched if f.startswith("items/")}
            docs = self.store.items(include_archived=True) if full else [d for d in map(self.store.item, sorted(ids)) if d]
            out: dict = {"since": None if full else since, "head": head, "shape": PHONE_SHAPE, "full": full, "items": [self._phone_item(d) for d in docs],
                         "gone": sorted(ids - {d["id"] for d in docs})}
            for file, key in LISTS.items():
                out[key] = getattr(self, f"_phone_{key}")() if full or file in touched else None
            return out

    def _phone_item(self, doc: dict) -> dict:
        """What a phone shows and edits. What a thing cost, and its receipt, stay on the computer."""
        last = doc.get("last_seen")
        return {**{k: doc.get(k) for k in ("id", "name", "brand", "model", "category", "color", "notes", "importance", "photo",
                                           "home", "owner", "container", "collection", "product")},
                "picture": picture_of(doc),
                "tags": doc.get("tags") or [], "aliases": doc.get("aliases") or [],
                **{k: bool(doc.get(k)) for k in ("pinned", "archived", "is_container")},
                "last_seen": {k: last.get(k) for k in ("location", "at", "source", "photo")} if last else None}

    def _phone_places(self) -> list[dict]:
        locs = {p["id"]: p for p in self.store.get_list("locations")}
        return [{"id": p["id"], "name": p["name"], "kind": p["kind"], "parent": p.get("parent"), "phrase": self.phrase(p["id"], locs),
                 "path": self.location_path(p["id"], locs)} for p in locs.values()]

    def _phone_categories(self) -> list[dict]:
        return [{"id": c["id"], "name": c["name"], "parent": c.get("parent"), "icon": c.get("icon")}
                for c in self.store.get_list("categories")]

    def _phone_lists(self) -> list[dict]:
        return [{"id": x["id"], "name": x["name"], "items": x.get("items") or [], "target": x.get("target"),
                 "notes": x.get("notes") or ""} for x in self.store.get_list("lists")]

    def _phone_routines(self) -> list[dict]:
        return [{"id": x["id"], "name": x["name"], "kind": x["kind"], "place": x.get("place"),
                 "items": [{"item": m["item"], "to": m.get("to")} for m in x.get("items") or []], "notes": x.get("notes") or ""}
                for x in self.store.get_list("routines")]

    def _check_clash(self, doc: dict, patch: dict, was: dict) -> None:
        """An edit made on an older copy may only change what is still as it `was` there. Otherwise nothing is saved and the answer
        holds both versions, so you can choose. Two edits by the same phone follow each other: the second one's `was` is the
        first one's value."""
        doc = doc | {"picture": picture_of(doc)}                   # what the phone was told (spec 062)
        clashes = {k: {"now": doc.get(k), "yours": v} for k, v in patch.items()
                   if k in was and _same(k, doc.get(k)) not in (_same(k, was[k]), _same(k, v))}
        if clashes:
            raise DomainError(409, "changed_since", f"{doc['name']} was changed on another device since. Choose which to keep.",
                              fields=clashes)

    def saved_before(self, commit: str, items: list[str]) -> dict:
        """The answer to a change that was sent again after it had been saved. The commit says what it was, unless the history was
        squashed since: then only that it's saved, and which things it was about."""
        row = self.store.commit(commit) or {}
        squashed = row.get("kind") == "system"
        return {"already_saved": True, "commit": commit, "items": items or ([] if squashed else row.get("items") or []),
                "event": row.get("event"), "message": None if squashed else row.get("subject")}
