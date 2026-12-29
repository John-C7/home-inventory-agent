"""What a phone app needs to work while the computer sleeps (spec 060, ADR-0032): what changed since a commit, whether an edit
clashes with one made in the meantime, and the answer to a change that was sent twice."""
from __future__ import annotations

import yaml

from .errors import DomainError
from .worldrepo import SAFE_REV

LISTS = {"categories.yaml": "categories", "locations.yaml": "places", "lists.yaml": "lists", "routines.yaml": "routines"}


class ChangesMixin:
    def changes_since(self, since: str | None = None) -> dict:
        """Everything that is different from how it was at the commit `since`, as it is now: whole things and whole lists, so
        applying it twice does no harm. Without `since`, or when that commit isn't known (another home, or its history was
        squashed), it's everything, and `full` says to start over.

        `head` is read first. A save that lands while this reads may show already, and comes again next time."""
        head = self.store.head()
        rows = self.store.commits_since(since) if since and SAFE_REV.fullmatch(since) else None
        full = rows is None
        touched = set() if full else {f for r in rows for f in r["files"]}
        ids = {f[len("items/"):-len(".yaml")] for f in touched if f.startswith("items/")}
        out: dict = {"since": None if full else since, "head": head, "full": full}
        docs = self.store.items(include_archived=True) if full else [d for d in map(self.store.item, sorted(ids)) if d]
        out["items"] = [self._phone_item(d) for d in docs]
        out["gone"] = sorted(ids - {d["id"] for d in docs})
        for file, key in LISTS.items():
            out[key] = getattr(self, f"_phone_{key}")() if full or file in touched else None
        return out

    def _phone_item(self, doc: dict) -> dict:
        """What a phone shows and edits. What a thing cost, and its receipt, stay on the computer."""
        last = doc.get("last_seen")
        return {**{k: doc.get(k) for k in ("id", "name", "brand", "model", "category", "color", "notes", "importance", "photo",
                                           "home", "owner", "container")},
                "tags": doc.get("tags") or [], "aliases": doc.get("aliases") or [],
                **{k: bool(doc.get(k)) for k in ("pinned", "archived", "is_container")},
                "last_seen": {k: last.get(k) for k in ("location", "at", "source", "photo")} if last else None}

    def _phone_places(self) -> list[dict]:
        return [{"id": p["id"], "name": p["name"], "kind": p["kind"], "parent": p.get("parent"), "phrase": self.phrase(p["id"]),
                 "path": self.location_path(p["id"])} for p in self.store.get_list("locations") if p["id"] in self.locations]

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

    def _check_base(self, iid: str, now_: dict, patch: dict, base: str) -> None:
        """An edit made on an older copy, `base`, may only change what nobody else has changed since. Otherwise nothing is saved
        and the answer holds both versions, so you can choose."""
        text = None
        if SAFE_REV.fullmatch(base) and self.repo.is_ancestor(base, self.repo.head() or ""):
            text = self.repo.cat_many([f"{base}:items/{iid}.yaml"])[0][1]
        before = yaml.safe_load(text) if text else None         # None: that history is gone, so nothing says who was first
        clashes = {k: {"now": now_.get(k), "yours": v} for k, v in patch.items()
                   if (before is None or (before.get(k) or None) != (now_.get(k) or None)) and (now_.get(k) or None) != (v or None)}
        if clashes:
            raise DomainError(409, "changed_since", f"{now_['name']} was changed on another device since. Choose which to keep.",
                              fields=clashes, head=self.repo.head())

    def saved_before(self, commit: str) -> dict:
        """The answer to a change that was sent again after it had been saved. The commit says what it was, unless the history was
        squashed since: then only that it's saved."""
        row = self.store.commit(commit) or {}
        squashed = row.get("kind") == "system"
        return {"already_saved": True, "commit": commit, "items": [] if squashed else row.get("items") or [],
                "event": row.get("event"), "message": None if squashed else row.get("subject")}
