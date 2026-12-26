"""The digital closet (spec 053): photos in, clean pictures and suggested words out, garments saved in one commit.

- `digitise(bytes)` keeps the photo and its cut-out in `data/blobs` (never in git) and answers what it thinks it sees. It
  writes nothing to the world: you check every row first.
- `add_garments({items, location})` checks the rows again and writes one `item: add` commit, which Undo takes back.
- A garment's file in the world repo is a git blob like any other thing's; `wardrobe.picture` in it names the cut-out by
  its sha256. `closet.garment_tag` gives each garment a short id to find it by.
"""
from __future__ import annotations

from datetime import datetime

import numpy as np
from PIL import Image

from . import closet
from .errors import DomainError
from .photos import PhotoError, find_blob, open_upload, store_image
from .util import iso, now, slugify
from .vision import Vision

MAX_GARMENTS = 60


class DigitiseMixin:
    @property
    def vision(self) -> Vision:
        if getattr(self, "_vision", None) is None:
            self._vision = Vision(self.data_dir / "models")
        return self._vision

    def closet_status(self) -> dict:
        return self.vision.status()

    # ── one photo ───────────────────────────────────────────────────────────
    def digitise(self, data: bytes) -> dict:
        try:
            img = open_upload(data)
        except PhotoError as exc:
            raise DomainError(exc.status, exc.code, exc.detail) from exc
        ai = self.vision if self.vision.ready else None
        mask, how = closet.own_alpha(img), "own"
        flat = Image.new("RGB", img.size, (255, 255, 255))
        rgba = img.convert("RGBA")
        flat.paste(rgba, (0, 0), rgba)
        if mask is None and ai:
            mask, how = closet.tidy(ai.outline(flat)), "ai"
            if not 0.02 <= float((mask > 0.5).mean()) <= 0.98:
                mask = None
        if mask is None:
            mask, how = closet.plain_mask(flat), "plain"
        picture = None
        if mask is not None:
            try:
                picture = closet.cut(flat, mask)
            except ValueError:
                picture = None
        # A picture that came already cut out is the whole story; a photo is kept beside its cut-out.
        photo = None if picture is not None and how == "own" else store_image(self.blobs, flat)["sha"]
        cut_sha = store_image(self.blobs, picture)["sha"] if picture is not None else None
        words = {"type": None, "category": None, "pattern": None, "sure": False, "garment": True, "colours": None}
        vector = None
        if ai:
            vector = ai.embed(picture if picture is not None else flat)
            words = ai.describe(vector)
        colour = closet.colour_of(picture, words["colours"]) if picture is not None else ""
        name = " ".join(w for w in (colour, words["pattern"], (words["type"] or "").lower()) if w) if words["type"] else ""
        return {"photo": photo, "picture": cut_sha, "how": how if cut_sha else "none",
                "suggestion": {"name": name[:1].upper() + name[1:], "category": words["category"] or "clothing",
                               "color": colour, "tags": [words["pattern"]] if words["pattern"] else [],
                               "sure": words["sure"]},
                "garment": words["garment"], "ai": bool(ai),
                "same": self._same_garment(photo, cut_sha, picture, vector, colour)}

    # ── is it in the closet already? ────────────────────────────────────────
    def _look(self, sha: str) -> dict | None:
        """What a stored cut-out looks like, worked out once and remembered while lastseen runs."""
        looks = self.__dict__.setdefault("_looks", {})
        key = (sha, self.vision.ready)
        if key not in looks:
            path = find_blob(self.blobs, sha)
            if not path:
                return None
            with Image.open(path) as im:
                pic = im.convert("RGBA")
            vector = self.vision.embed(pic) if self.vision.ready else None
            seen = self.vision.describe(vector)["colours"] if vector is not None else None
            looks[key] = {"print": closet.fingerprint(pic), "colour": closet.colour_of(pic, seen), "vector": vector}
        return looks[key]

    def _same_garment(self, photo: str | None, cut_sha: str | None, picture, vector, colour: str) -> dict | None:
        """The garment this most likely already is: the same file, the same picture, or (with the AI) the same look."""
        def view(doc: dict, why: str) -> dict:
            return {"id": doc["id"], "name": doc["name"], "tag": closet.garment_tag(doc["id"]), "why": why}

        rows = [(g, (g.get("wardrobe") or {}).get("picture")) for g in self.garments()]
        for g, pic in rows:
            if (photo and g.get("photo") == photo) or (cut_sha and pic == cut_sha):
                return view(g, "same photo")
        if picture is None:
            return None
        mine = closet.fingerprint(picture)
        best, score = None, 0.0
        for g, pic in rows:
            look = self._look(pic) if pic else None
            if not look:
                continue
            if closet.looks_same(mine, look["print"]):
                return view(g, "same picture")
            if vector is not None and look["vector"] is not None and look["colour"] == colour:
                s = float(np.dot(vector, look["vector"]))
                if s > max(score, self.vision.SAME_LOOK):
                    best, score = g, s
        return view(best, "looks the same") if best else None

    # ── saving ──────────────────────────────────────────────────────────────
    def add_garments(self, data: dict, when: datetime | None = None) -> dict:
        from .service import _clean, _norm_list, item_doc
        rows = list(data.get("items") or [])
        if not rows:
            raise DomainError(422, "validation_error", "Nothing to add: there are no clothes in the list.")
        if len(rows) > MAX_GARMENTS:
            raise DomainError(422, "validation_error", f"Add at most {MAX_GARMENTS} garments at once (this list has {len(rows)}).")
        recorded = when or now()
        with self._lock:
            sighting = self._sighting_fields({"location": data["location"]}, when) if data.get("location") else None
            taken, new_items, pairs, body = set(self.store.item_ids()), {}, [], []
            for n, row in enumerate(rows, 1):
                name = _clean(row.get("name"))
                if not 1 <= len(name) <= 80:
                    raise DomainError(422, "validation_error", f"Garment {n} needs a name of 1–80 characters.", index=n - 1)
                category = row.get("category") or "clothing"
                if category not in self.categories or not self.is_garment(category):
                    raise DomainError(422, "unknown_category", f"{name}: choose a category inside Clothing.", index=n - 1)
                self._check_photo(row.get("photo"))
                self._check_photo(row.get("picture"))
                iid = self._unique(slugify(name, "item"), taken)
                taken.add(iid)
                doc = item_doc({
                    "id": iid, "name": name, "brand": "", "model": "", "category": category, "category_source": "manual",
                    "tags": _norm_list(row.get("tags"))[:30], "aliases": [], "color": _clean(row.get("color"))[:40],
                    "importance": "normal", "notes": "", "photo": row.get("photo") or None,
                    "wardrobe": ({"size": "", "material": "", "seasons": [], "occasions": [], "picture": row["picture"]}
                                 if row.get("picture") else None),
                    "created_at": iso(recorded), "archived": False, "last_seen": None})
                new_items[iid] = doc
                if sighting:
                    from .util import new_id, parse_dt
                    pairs.append(({**sighting, "id": new_id("s", parse_dt(sighting["seen_at"])), "item": iid}, doc))
                else:
                    body.append(f"- {name}: added, not placed yet")
            names = [d["name"] for d in new_items.values()]
            message = f"item: add {names[0] if len(names) == 1 else f'{len(names)} items'}" + (
                f" @ {self.short_path(sighting['location'])}" if sighting else "")
            sha = self._write_sightings(pairs, message, when, new_items=new_items, force_body=True,
                                        extra=lambda tx: tx.body.extend(body))
        return {"commit": sha, "added": len(names),
                "items": [{"id": i, "name": d["name"], "tag": closet.garment_tag(i)} for i, d in new_items.items()]}

    def garment_by_tag(self, tag: str) -> dict:
        """A garment from its tag, or from the start of it, the way git reads short ids."""
        want = str(tag or "").strip().lower().lstrip("#")
        if len(want) < 4:
            raise DomainError(422, "validation_error", "Type at least 4 characters of the tag.")
        hits = [g for g in self.garments() if closet.garment_tag(g["id"]).startswith(want)]
        if not hits:
            raise DomainError(404, "not_found", f"No garment has the tag {want}.")
        if len(hits) > 1:
            raise DomainError(409, "ambiguous_tag", f"{want} fits {len(hits)} garments: type more of the tag.",
                              items=[{"id": g["id"], "name": g["name"], "tag": closet.garment_tag(g["id"])} for g in hits])
        return self._lite(hits[0]) | {"tag": closet.garment_tag(hits[0]["id"])}
