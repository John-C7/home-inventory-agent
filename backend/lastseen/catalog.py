"""The digital catalog (spec 062): the wardrobe, the shoe rack and the desk, as pictures.

A collection isn't stored: what's in it follows from a thing's category, so nothing has to be kept in step. The one thing you
can say yourself is `collection` on a thing that isn't clothing: `desk` puts it on the desk, `none` keeps it off.
`mobile/src/core/collections.ts` has the same rule, because a phone works it out from its own copy (SC-062-03 keeps them alike).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime

from .closet import garment_tag, picture_of, versions_of
from .errors import DomainError
from .savegate import saves
from .usage import _day, window
from .util import iso, now, parse_dt


@dataclass(frozen=True)
class Collection:
    id: str
    name: str
    one: str                        # what a single thing in it is called
    many: str
    roots: tuple[str, ...]          # categories whose whole branch belongs here
    default: str                    # the category of something nobody has named yet


# The first match wins, so shoes are taken out of the clothes before the wardrobe takes the rest.
COLLECTIONS: tuple[Collection, ...] = (
    Collection("shoes", "Shoe rack", "pair", "pairs", ("footwear",), "footwear"),
    Collection("wardrobe", "Wardrobe", "piece", "pieces", ("clothing",), "clothing"),
    Collection("desk", "Desk", "thing", "things", ("computing", "chargers-cables", "audio", "stationery"), "other"),
)
SHOWN = ("wardrobe", "shoes", "desk")           # the order they're shown in
BY_ID = {c.id: c for c in COLLECTIONS}
KINDS = ("cutout", "improved")                  # versions of a picture you can add; the photo is a field of its own
MAX_VERSIONS = 8
CHOICES = ("desk", "none")                      # what `collection` on a thing may say


def collection_for(ancestors: list[str], said: str | None) -> str | None:
    """Which collection a thing is in, from its category and the ones above it, and what you said."""
    found = next((c.id for c in COLLECTIONS if any(a in c.roots for a in ancestors)), None)
    if found in ("shoes", "wardrobe"):
        return found
    return {"desk": "desk", "none": None}.get(said or "", found)


class CatalogMixin:
    def collection_of(self, doc: dict) -> str | None:
        return collection_for(self.category_ancestors(doc.get("category") or ""), doc.get("collection"))

    @staticmethod
    def _collection_value(value) -> str | None:
        if not value:
            return None
        if value not in CHOICES:
            raise DomainError(422, "validation_error", "collection is desk or none.", field="collection")
        return value

    def in_collection(self, cid: str) -> list[dict]:
        if cid not in BY_ID:
            raise DomainError(404, "not_found", f"No collection called '{cid}'.")
        return [i for i in self.store.items() if self.collection_of(i) == cid]

    def collections(self) -> dict:
        """Each collection with how many things it holds and the few you used last, for the catalog's front page."""
        self.sync_if_stale()
        things: dict[str, list[dict]] = defaultdict(list)
        for doc in self.store.items():
            if cid := self.collection_of(doc):
                things[cid].append(doc)
        last: dict[str, str] = {}
        for u in self.store.uses():
            last[u["item"]] = max(last.get(u["item"], ""), u["used_at"])
        out = []
        for cid in SHOWN:
            rows = sorted(things[cid], key=lambda d: d["name"].lower())
            rows.sort(key=lambda d: (bool(picture_of(d) or d.get("photo")), last.get(d["id"], "")), reverse=True)
            c = BY_ID[cid]
            out.append({"id": cid, "name": c.name, "one": c.one, "many": c.many, "count": len(rows),
                        "pictured": sum(bool(picture_of(d) or d.get("photo")) for d in rows),
                        "items": [self._lite(d) for d in rows[:8]]})
        return {"collections": out}

    def collection(self, cid: str, period: str = "30d", day: str | None = None) -> dict:
        """Everything in one collection: its picture, where it is, and how often it's used."""
        self.sync_if_stale()
        docs, c = self.in_collection(cid), BY_ID[cid]
        anchor = _day(day)
        start, end = window(period, anchor)
        rows = self.thing_rows(docs, anchor, start, end)
        return {"id": cid, "name": c.name, "one": c.one, "many": c.many, "period": period, "from": start.isoformat(),
                "to": end.isoformat(), "things": rows}

    @saves
    def set_collections(self, said: dict[str, str | None]) -> dict:
        """What you say about where things belong, for many at once and in one commit. `was` in the answer undoes it."""
        docs, was = [], {}
        for iid, value in said.items():
            doc = self._item(iid)
            value = self._collection_value(value)
            if value != doc.get("collection"):
                was[iid] = doc.get("collection")
                docs.append(doc | {"collection": value})
        commit = None
        if docs:
            names = docs[0]["name"] if len(docs) == 1 else f"{len(docs)} items"
            commit = self._write_items(docs, f"item: catalog {names}")
        return {"commit": commit, "was": was}

    # ── versions of a picture ───────────────────────────────────────────────
    @staticmethod
    def _keep_first(doc: dict) -> list[dict]:
        """The versions of `doc`, with the picture shown among them. A desk thing's first cut-out is named only by `picture`, so it
        has to be written down before something else is shown."""
        kept = list(doc.get("pictures") or [])
        if doc.get("picture") and not any(v["sha"] == doc["picture"] for v in versions_of(doc | {"picture": None})):
            kept.insert(0, {"sha": doc["picture"], "kind": "cutout", "first": True})
        return kept

    @saves
    def add_version(self, iid: str, data: dict, when: datetime | None = None) -> dict:
        """Another version of a thing's picture, already uploaded: a cleaner cut-out, or one improved elsewhere. It's shown from
        now on, unless `show` is false. The versions before it stay, and any of them can be chosen again."""
        doc = self._item(iid)
        sha, kind = data.get("sha"), data.get("kind")
        if kind not in KINDS:
            raise DomainError(422, "validation_error", f"kind is {' or '.join(KINDS)}.", field="kind")
        if not sha:
            raise DomainError(422, "validation_error", "Say which picture: its sha.", field="sha")
        self._check_photo(sha)
        kept = self._keep_first(doc)
        own = {doc.get("photo"), (doc.get("wardrobe") or {}).get("picture"), *(v["sha"] for v in kept if v.get("first"))}
        if sha not in own:
            kept = [v for v in kept if v["sha"] != sha]
            if sum(not v.get("first") for v in kept) >= MAX_VERSIONS:
                raise DomainError(409, "too_many_versions",
                                  f"{doc['name']} has {MAX_VERSIONS} versions of its picture. Remove one first.")
            kept.append({"sha": sha, "kind": kind, "at": iso(when or now())})
        doc["pictures"] = kept or None
        if data.get("show", True):
            doc["picture"] = sha
        commit = self._write_items([doc], f"item: picture {doc['name']} ({kind})", when)
        return self.item_detail(iid) | {"commit": commit}

    @saves
    def show_version(self, iid: str, sha: str) -> dict:
        doc = self._item(iid)
        found = next((v for v in versions_of(doc) if v["sha"] == sha), None)
        if not found:
            raise DomainError(404, "not_found", f"{doc['name']} has no such picture.")
        commit = None
        if not found["shown"]:
            doc["pictures"] = self._keep_first(doc) or None
            doc["picture"] = None if sha == (doc.get("wardrobe") or {}).get("picture") else sha
            commit = self._write_items([doc], f"item: picture {doc['name']} (chose the {found['kind']})")
        return self.item_detail(iid) | {"commit": commit}

    @saves
    def remove_version(self, iid: str, sha: str) -> dict:
        """Forget a version that was added. The photo and the first cut-out aren't versions you add, so they stay."""
        doc = self._item(iid)
        all_ = doc.get("pictures") or []
        kept = [v for v in all_ if v["sha"] != sha or v.get("first")]
        if len(kept) == len(all_):
            raise DomainError(404, "not_found", f"{doc['name']} has no such version to remove.")
        doc["pictures"] = kept or None
        if doc.get("picture") == sha:
            doc["picture"] = next((v["sha"] for v in reversed(kept)), None) if not (doc.get("wardrobe") or {}).get("picture") else None
        commit = self._write_items([doc], f"item: picture {doc['name']} (removed one)")
        return self.item_detail(iid) | {"commit": commit}

    def thing_rows(self, docs: list[dict], anchor: date, start: date, end: date) -> list[dict]:
        """What the wardrobe and the other collections show about each thing: uses, washes, cost per use."""
        from .wardrobe import laundry_state
        uses: dict[str, list[dict]] = defaultdict(list)
        for u in self.store.uses():
            uses[u["item"]].append(u)
        last_wash = {w["item"]: w["washed_at"] for w in self.store.washes()}
        rows = []
        for g in docs:
            us = uses.get(g["id"], [])
            days = sorted({u["day"] for u in us})
            since = last_wash.get(g["id"])
            since_wash = sum(1 for u in us if not since or parse_dt(u["used_at"]) > parse_dt(since))
            eff = self.effective(g["category"])
            limit = eff["wash_after_wears"]
            price = (g.get("purchase") or {}).get("price")
            last = days[-1] if days else None
            rows.append({
                "item": self._lite(g), "tag": garment_tag(g["id"]), "slot": eff["slot"], "wardrobe": g.get("wardrobe"),
                "purchase": g.get("purchase"),
                "wears_period": sum(1 for u in us if start.isoformat() <= u["day"] <= end.isoformat()), "wears_total": len(us),
                "last_worn": last, "days_since_worn": (anchor - date.fromisoformat(last)).days if last else None,
                "cost_per_wear": round(price / len(us), 2) if price and us else None,
                "laundry": {"state": laundry_state(since_wash, limit), "wears_since_wash": since_wash,
                            "limit": limit or None, "last_washed": since},
            })
        rows.sort(key=lambda r: (r["item"]["category_path"], r["item"]["name"].lower()))
        return rows
