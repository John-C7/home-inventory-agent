"""Photo packs for your own AI app, and its pictures back on the right things (spec 066, ADR-0035).

lastseen never talks to an AI app: a pack is files and words that you carry over, and the results are files you bring back.

- `studio_pack({items, together, whole})` remembers what went out (`data/config/studio.json`, no pictures in it) and answers
  the files' addresses and the words to paste. Files are made when they're asked for.
- `studio_results(bytes, name, pack)` keeps each picture that came back with its cut-out, and says which thing it looks like
  and what seems altered. It writes nothing to the world.
- `studio_drawings(code, pack)` does the first half for Claude, which answers in SVG code: clean drawings, one per thing. The
  page turns each into a picture and brings it to `studio_results`, marked as drawn, so there's one way back for everything.
- `studio_accept({rows})` adds the pictures you said yes to, in one commit. The original always stays.
"""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
import zlib
from datetime import timedelta

import numpy as np
from PIL import Image

from . import closet, drawings, products, studio
from .catalog import KINDS, MAX_VERSIONS, SHOWN
from .errors import DomainError
from .photos import MAX_BYTES, PhotoError, find_blob, open_upload, store_image
from .savegate import saves
from .safefile import read_text, read_to_change, settings_lock, write_atomic
from .util import iso, new_id, now, parse_dt, slugify

MAX_PACK = 10                  # what the Gemini app takes in one message; people choose fewer
MAX_DRAWN = 4                  # drawings in one answer from Claude: more, and the code gets cut off
KEEP_PACKS, KEEP_DAYS = 500, 60
MAX_ZIP = 120 * 1024 * 1024
MAX_IN_ZIP = 24
LIKELY = 12                    # how many garments a result is compared with in the answer
PICTURE_NAMES = (".jpg", ".jpeg", ".png", ".webp")


IMPROVED, DRAWN = KINDS[1:]
NEW = (IMPROVED, DRAWN)


class StudioMixin:
    def _original(self, doc: dict) -> tuple[str | None, str | None]:
        """The photo a thing was added with and its cut-out: what goes out, and what's compared, however often it was improved."""
        photo = doc.get("photo")
        cutout = (doc.get("wardrobe") or {}).get("picture") or next((v["sha"] for v in self._keep_first(doc) if v.get("first")), None)
        return photo, cutout

    def studio_home(self) -> dict:
        self.sync_if_stale()
        things = []
        for cid in SHOWN:
            for doc in sorted(self.in_collection(cid), key=lambda d: d["name"].lower()):
                photo, picture = self._original(doc)
                if photo or picture:
                    things.append(self._lite(doc) | {
                        "about": bool(products.about(doc)),
                        "improved": any(v["kind"] in NEW and v.get("of") in (None, photo) for v in doc.get("pictures") or []),
                        "original": {"name": doc["name"], "category": doc["category"], "color": doc.get("color") or "",
                                     "photo": photo, "picture": picture}})
        return {"things": things}

    @property
    def _studio_file(self):
        return self.data_dir / "config" / "studio.json"

    def _packs(self) -> list[dict]:
        try:
            raw = json.loads(read_text(self._studio_file))
        except (FileNotFoundError, ValueError):
            return []
        return _good_packs(raw)

    def _pack(self, pid: str) -> dict:
        pack = next((p for p in self._packs() if p["id"] == pid), None)
        if not pack:
            raise DomainError(404, "not_found", "That pack isn't here any more. Make a new one.")
        return pack

    # ── going out ───────────────────────────────────────────────────────────
    def studio_pack(self, data: dict) -> dict:
        ids = list(dict.fromkeys(data.get("items") or []))
        app = data.get("app") or "photos"
        together = bool(data.get("together")) and app != "claude"
        most = MAX_DRAWN if app == "claude" else 4 if together else MAX_PACK
        if not 1 <= len(ids) <= most:
            raise DomainError(422, "validation_error", f"A pack holds 1–{most} things.", field="items")
        docs, looks = [], []
        for iid in ids:
            doc = self._item(iid)
            photo, picture = self._original(doc)
            if not photo and not picture:
                raise DomainError(422, "no_photo", f"{doc['name']} has no photo yet.", item=iid)
            if not photo and not picture or not find_blob(self.blobs, photo or picture):
                raise DomainError(422, "no_photo", f"The photo of {doc['name']} is missing.", item=iid)
            docs.append((doc, photo, picture))
            looks.append(self._studio_look(picture)[0] if picture else None)
        shared = studio.backdrop(looks) if together else None
        items = [{"id": d["id"], "photo": photo, "picture": picture, "background": shared or studio.backdrop([look]),
                  "file": f"{n}-{slugify(d['name'], 'item')[:40]}-ls{closet.garment_tag(d['id'])}.jpg"}
                 for n, ((d, photo, picture), look) in enumerate(zip(docs, looks), 1)]
        pack = {"id": new_id("pk", now()), "made_at": iso(now()), "together": together, "whole": bool(data.get("whole")), "items": items}
        if app == "claude":
            pack["app"] = app
        if data.get("details"):
            pack["details"] = True
        if data.get("run"):
            pack["run"] = data["run"]
        with settings_lock(self.data_dir):
            kept = _good_packs(read_to_change(self._studio_file))
            self._write_packs([*kept[-(KEEP_PACKS - 1):], pack])
        return self._pack_view(pack)

    def studio_run(self, run: str) -> dict:
        """The packs made with one press, to go on with them after the page was closed."""
        return {"packs": [self._pack_view(p) for p in self._packs() if p.get("run") == run]}

    def _pack_view(self, pack: dict) -> dict:
        docs = [self.store.item(i["id"]) or {"id": i["id"], "name": i["id"]} for i in pack["items"]]
        rows = [{"name": d["name"], "color": d.get("color"), "about": products.about(d) if pack.get("details") else "", **i}
                for d, i in zip(docs, pack["items"])]
        claude = pack.get("app") == "claude"
        return {"id": pack["id"], "app": "claude" if claude else "photos", "together": pack["together"], "whole": pack["whole"], "details": bool(pack.get("details")),
                "instructions": drawings.ask([r | self._measured(r["picture"]) | {"tag": closet.garment_tag(r["id"])} for r in rows]) if claude
                else studio.instructions(rows, pack["together"]),
                "files": [{"name": name, "url": f"/api/studio/packs/{pack['id']}/files/{n}"} for n, name in enumerate(self._pack_names(pack), 1)],
                "zip": f"/api/studio/packs/{pack['id']}/zip",
                "items": [{"id": i["id"], "tag": closet.garment_tag(i["id"]), "name": d["name"], "whole": bool(i["photo"] and (pack["whole"] or not i["picture"]))}
                          for d, i in zip(docs, pack["items"])]}

    def _measured(self, sha: str | None) -> dict:
        """The colours and proportions that Claude is told, from the cut-out."""
        known = self.__dict__.setdefault("_studio_measured", {})
        path = find_blob(self.blobs, sha) if sha else None
        if not path:
            return {}
        if sha not in known:
            with Image.open(path) as im:
                pic = im.convert("RGBA")
            known[sha] = {"palette": drawings.palette(pic), "proportions": drawings.proportions(pic)}
        return known[sha]

    def _pack_names(self, pack: dict) -> list[str]:
        return ["sheet-of-" + str(len(pack["items"])) + ".jpg"] if pack["together"] else [i["file"] for i in pack["items"]]

    def studio_file(self, pid: str, n: int) -> tuple[str, bytes]:
        """One picture of a pack, as JPEG: no metadata, and no room behind the garment unless the whole photo was asked for."""
        pack = self._pack(pid)
        names = self._pack_names(pack)
        if not 1 <= n <= len(names):
            raise DomainError(404, "not_found", "There's no such picture in this pack.")
        if pack["together"]:
            img = studio.sheet([self._to_send(i, pack["whole"]) for i in pack["items"]], pack["items"][0]["background"])
        else:
            img = self._to_send(pack["items"][n - 1], pack["whole"])
        out = io.BytesIO()
        img.info = {}                                                      # no comment, no metadata
        img.save(out, format="JPEG", quality=studio.QUALITY, optimize=True)
        self._remember_made(pack, n, out.getvalue())
        return names[n - 1], out.getvalue()

    def _remember_made(self, pack: dict, n: int, made: bytes) -> None:
        """So that a pack's own picture, picked from the same folder by mistake, isn't taken for the AI app's."""
        sha = hashlib.sha256(made).hexdigest()
        if sha in pack.get("made", {}).values():
            return
        with settings_lock(self.data_dir):
            packs = _good_packs(read_to_change(self._studio_file))
            for p in packs:
                if p["id"] == pack["id"]:
                    p["made"] = {**p.get("made", {}), str(n): sha}
            self._write_packs(packs)

    def _write_packs(self, packs: list[dict]) -> None:
        """Call with `settings_lock` held."""
        write_atomic(self._studio_file, (json.dumps({"packs": packs}, indent=1) + "\n").encode(), 0o600)

    def studio_zip(self, pid: str) -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:          # JPEGs don't get smaller
            for n in range(1, len(self._pack_names(self._pack(pid))) + 1):
                z.writestr(*self.studio_file(pid, n))
        return out.getvalue()

    def _to_send(self, item: dict, whole: bool) -> Image.Image:
        photo = find_blob(self.blobs, item["photo"]) if item["photo"] else None
        if photo:
            with Image.open(photo) as im:
                flat = im.convert("RGB")
            mask = None if whole or not item["picture"] else self._outline(flat)[0]
            if whole or not item["picture"] or mask is not None:
                return studio.sendable(flat, mask, item["background"])
            # The model that cut it out is gone, say. The kept cut-out is smaller, but the room must not go out unasked.
        kept = find_blob(self.blobs, item["picture"])
        if not kept:
            raise DomainError(404, "not_found", "The photo of one of these things is missing.")
        with Image.open(kept) as im:                                       # or it came already cut out
            return studio.sendable(im.convert("RGB"), np.asarray(im.convert("RGBA").getchannel("A"), dtype=np.float32) / 255,
                                   item["background"], 1024)

    # ── coming back ─────────────────────────────────────────────────────────
    def studio_drawings(self, code: str, pid: str) -> dict:
        """The drawings in Claude's code, each clean and by itself: {drawings: [{file, svg}]}. The file name carries the thing's tag."""
        tags = [closet.garment_tag(i["id"]) for i in self._pack(pid)["items"]]
        try:
            found = drawings.read(code, tags)
        except drawings.Unreadable as exc:
            raise DomainError(422, "unreadable_drawing", str(exc)) from exc
        return {"drawings": [{"file": f"drawing-ls{d.tag}.png" if d.tag else f"drawing-{n}.png", "svg": d.svg} for n, d in enumerate(found, 1)]}

    def studio_results(self, data: bytes, filename: str = "", pid: str | None = None, drawn: bool = False) -> list[dict]:
        pack = self._pack(pid) if pid else None
        packs = [pack] if pack else self._packs()
        sent = {i["id"]: i for p in packs for i in p["items"]}                # the newest pack's say, for a thing in several
        sent = {k: v for k, v in sent.items() if (doc := self.store.item(k)) and not doc.get("archived")}
        if not sent:
            raise DomainError(409, "nothing_sent", "Make a pack first, so lastseen knows what these pictures are of.")
        drawn = drawn or bool(pack and pack.get("app") == "claude")            # Claude can hand over a drawing as a PNG too
        out, made = [], {sha for p in self._packs() for sha in p.get("made", {}).values()}
        single = data[:4] != b"PK\x03\x04"
        for name, raw in _pictures_in(data, filename):
            try:
                if raw is None:
                    raise PhotoError(415, "unsupported_photo", "This one is damaged.")
                img = open_upload(raw)
            except PhotoError as exc:
                if single:
                    raise DomainError(exc.status, exc.code, exc.detail) from exc
                out.append({"file": name, "problem": exc.detail})
                continue
            if hashlib.sha256(raw).hexdigest() in made:
                out.append({"file": name, "problem": "This is the picture that went out, not the one your AI app made."})
                continue
            tag = studio.code_in(name)
            named = next((i for i in sent if tag and closet.garment_tag(i) == tag), None)
            if tag and not named and (other := self._tagged(tag)):
                out.append({"file": name, "problem": f"This is {other}, which isn't in this pack. Open the pack it's in."})
                continue
            if pack and pack["together"] and not named and not self._one_thing(img, pack):
                for n, piece in enumerate(studio.split(img, len(pack["items"]))):
                    label = f"{name}, {studio.QUARTERS[n]}"
                    if studio.is_blank(piece):
                        out.append({"file": label, "problem": f"{self.store.item(pack['items'][n]['id'])['name']} didn't come back: this quarter is empty."})
                    elif pack["items"][n]["id"] in sent:
                        out.append(self._result(piece, label, sent, pack["items"][n]["id"], "place"))
            else:
                out.append(self._result(img, name, sent, named, "name" if named else None) | ({"drawn": True} if drawn else {}))
        return out

    def _tagged(self, tag: str) -> str | None:
        return next((d["name"] for d in self.store.items() if closet.garment_tag(d["id"]) == tag), None)

    def _cut_out(self, img: Image.Image) -> tuple[Image.Image, Image.Image | None]:
        """(the picture on white, its cut-out) for a picture that came back."""
        own, flat = closet.own_alpha(img), _on_white(img)
        mask = own
        if mask is None:
            mask = closet.plain_mask(flat)                    # we asked for a plain background: nothing finds an edge better
        if mask is None:
            mask = self._outline(flat)[0]
        try:
            return flat, closet.cut(flat, mask if own is not None else studio.drawn_in(mask)) if mask is not None else None
        except ValueError:
            return flat, None

    def _one_thing(self, img: Image.Image, pack: dict) -> bool:
        """A sheet went out, but this is one thing by itself: an app that answered with separate pictures, or a second try."""
        if studio.has_gutters(_on_white(img)):
            return False
        cut = self._cut_out(img)[1]
        whole = studio.look(cut) if cut is not None else None
        mine = [self._studio_look(i["picture"])[0] if i["picture"] else None for i in pack["items"]]
        return whole is not None and any(m is not None and studio.distance(m, whole) <= 0.3 for m in mine)

    def _result(self, img: Image.Image, name: str, sent: dict[str, dict], hint: str | None, how: str | None) -> dict:
        flat, picture = self._cut_out(img)
        photo = store_image(self.blobs, flat)["sha"]
        cut_sha = store_image(self.blobs, picture)["sha"] if picture is not None else None
        for iid, item in sent.items():
            if photo == item["photo"] or (cut_sha or photo) == item["picture"]:
                return {"file": name, "problem": f"This is your own photo of {self.store.item(iid)['name']}, not a new one."}
        theirs, vector = self._studio_look(cut_sha) if cut_sha else (None, None)
        rows = []
        for iid, item in sent.items():
            mine, their_vector = self._studio_look(item["picture"]) if item["picture"] else (None, None)
            alike = float(np.dot(vector, their_vector)) if vector is not None and their_vector is not None else None
            compared = mine is not None and theirs is not None
            rows.append({"id": iid, "name": self.store.item(iid)["name"], "distance": round(studio.distance(mine, theirs, alike), 3) if compared else 1.0,
                         "changes": studio.changes(mine, theirs) if compared else [], "compared": compared})
        rows.sort(key=lambda r: (r["id"] != hint, r["distance"]))
        return {"file": name, "photo": photo, "picture": cut_sha, "hint": hint, "how": how, "likely": rows[:LIKELY]}

    # ── keeping ─────────────────────────────────────────────────────────────
    @saves
    def studio_accept(self, data: dict, when=None) -> dict:
        """The pictures you said yes to, as versions that show from now on: one commit, whatever the number."""
        docs, before = {}, []
        for n, row in enumerate(data.get("rows") or []):
            iid, photo, picture = row.get("item"), row.get("photo"), row.get("picture")
            if iid in docs:
                raise DomainError(422, "validation_error", "Keep one picture per thing.", index=n)
            if not photo:
                raise DomainError(422, "validation_error", "Say which picture: its sha.", index=n)
            doc = self._item(iid)
            self._check_photo(photo)
            self._check_photo(picture)
            sha = picture or photo
            if {sha, photo} & {doc.get("photo"), self._original(doc)[1]}:
                raise DomainError(422, "own_photo", f"That's your own photo of {doc['name']}, not a new one.", index=n)
            of = {"of": doc["photo"]} if doc.get("photo") else {}
            before.append({"item": iid, "show": closet.picture_of(doc) or doc.get("photo")})
            kept = [v for v in self._keep_first(doc) if v["sha"] != sha]
            if sum(not v.get("first") for v in kept) >= MAX_VERSIONS:      # make room: the oldest improved one that isn't what shows now
                old = next((v for v in kept if v["kind"] in NEW and v["sha"] != doc.get("picture")), None)
                if not old:
                    raise DomainError(409, "too_many_versions", f"{doc['name']} has {MAX_VERSIONS} versions of its picture. Remove one first.")
                kept.remove(old)
            doc["pictures"] = [*kept, {"sha": sha, "kind": DRAWN if row.get("drawn") else IMPROVED, **({"full": photo} if picture else {}), **of, "at": iso(when or now())}]
            doc["picture"] = sha
            docs[iid] = doc
        if not docs:
            raise DomainError(422, "validation_error", "Nothing to keep: the list is empty.")
        rows = list(docs.values())
        what = rows[0]["name"] if len(rows) == 1 else f"{len(rows)} things"
        return {"commit": self._write_items(rows, f"item: picture {what} (improved)", when), "before": before}

    @saves
    def studio_show(self, data: dict) -> dict:
        """Choose which picture shows, for several things at once: what Undo does after keeping."""
        docs = {}
        for row in data.get("rows") or []:
            doc = self._item(row.get("item"))
            if row.get("show") and not any(v["sha"] == row["show"] for v in closet.versions_of(doc)):
                raise DomainError(404, "not_found", f"{doc['name']} has no such picture.", item=doc["id"])
            # What shows by itself needs no word: the first cut-out, or a photo that was never cut out.
            by_itself = (doc.get("wardrobe") or {}).get("picture") or doc.get("photo")
            shown = None if row.get("show") == by_itself else row.get("show")
            if shown != doc.get("picture"):
                docs[doc["id"]] = doc | {"picture": shown, "pictures": self._keep_first(doc) or None}
        rows = list(docs.values())
        what = rows[0]["name"] if len(rows) == 1 else f"{len(rows)} things"
        return {"commit": self._write_items(rows, f"item: picture {what} (chose an earlier one)") if rows else None, "shown": list(docs)}

    def _studio_look(self, sha: str) -> tuple:
        """(what a stored cut-out looks like, its vector), worked out once while lastseen runs."""
        looks = self.__dict__.setdefault("_studio_looks", {})
        key = (sha, self.vision.ready)
        if key not in looks:
            path = find_blob(self.blobs, sha)
            if not path:
                return None, None
            with Image.open(path) as im:
                pic = im.convert("RGBA")
            looks[key] = (studio.look(pic), self.vision.embed(pic) if self.vision.ready else None)
        return looks[key]


def _on_white(img: Image.Image) -> Image.Image:
    rgba = img.convert("RGBA")
    flat = Image.new("RGB", img.size, (255, 255, 255))
    flat.paste(rgba, (0, 0), rgba)
    return flat


_DAMAGED = (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, OSError, ValueError, zlib.error)


def _good_packs(raw) -> list[dict]:
    """The packs in the file that still make sense: it's a file someone could edit, and old ones go."""
    since, good = now() - timedelta(days=KEEP_DAYS), []
    for p in (raw.get("packs") if isinstance(raw, dict) and isinstance(raw.get("packs"), list) else []):
        try:
            if parse_dt(p["made_at"]) > since and p["id"] and p["items"] and isinstance(p["whole"], bool) and isinstance(p["together"], bool) \
                    and p.get("app") in (None, "claude") \
                    and isinstance(p.get("made", {}), dict) \
                    and all(i["id"] and i["file"] and i["background"] in studio.BACKDROPS and "photo" in i and "picture" in i for i in p["items"]):
                good.append(p)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return good


def _pictures_in(data: bytes, filename: str):
    """(name, bytes) for each picture in an upload: itself, or what a zip holds, None for a damaged one. Nothing is ever unpacked to disk."""
    if data[:4] != b"PK\x03\x04":
        yield filename, data
        return
    if len(data) > MAX_ZIP:
        raise DomainError(413, "photo_too_large", "That zip is too big. Bring the pictures back a few at a time.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            members = [m for m in z.infolist() if m.filename.lower().endswith(PICTURE_NAMES) and not m.is_dir()
                       and "__MACOSX" not in m.filename]
            if not members:
                raise DomainError(422, "no_pictures", "There are no pictures in that zip.")
            if len(members) > MAX_IN_ZIP:
                raise DomainError(422, "too_many", f"That zip holds {len(members)} pictures. lastseen takes {MAX_IN_ZIP} at a time.")
            for m in members:
                try:
                    with z.open(m) as f:
                        raw = f.read(MAX_BYTES + 1)            # never more than this, whatever it claims
                except _DAMAGED:
                    raw = None
                yield m.filename.rsplit("/", 1)[-1], raw
    except _DAMAGED as exc:
        raise DomainError(415, "unsupported_photo", "That zip couldn't be opened.") from exc
