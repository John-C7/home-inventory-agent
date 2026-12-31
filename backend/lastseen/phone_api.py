"""The part of the API a phone app builds on, as a published description (spec 060): `docs/api/phone-v1.json`, in OpenAPI's format.

Rules for a phone that queues changes: give each one an id and the time it happened, send them in order, and send an edit with `was`, the
value each field had in your copy. Take a new `head` only from `/api/changes`. A typed sentence (`/api/quick`) carries no time, so send it
only while the computer answers.

A phone isn't updated together with the computer, so what's described here only grows: a field may be added, never removed, renamed
or given another meaning. Anything else needs a new `VERSION`. A test compares the file with the code, and real answers with the file.

Write the file again with `uv run python -m lastseen.phone_api` (from `backend/`)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from pydantic.json_schema import models_json_schema

from .taxonomy import default_categories

VERSION = 1
FILE = Path(__file__).resolve().parents[2] / "docs" / "api" / f"phone-v{VERSION}.json"


class _Answer(BaseModel):
    model_config = ConfigDict(extra="allow")          # an answer may hold more than a phone is promised


class _Exact(BaseModel):
    model_config = ConfigDict(extra="forbid")         # what a phone keeps a copy of is described to the last field


class Health(_Answer):
    ok: bool
    api: int
    shape: int = 0                                    # what a copy holds (`changes.PHONE_SHAPE`); an older computer doesn't say


class Paired(_Answer):
    id: str
    name: str
    key: str


class LastSeen(_Exact):
    location: str
    at: str
    source: str
    photo: str | None


class LinkCopy(_Exact):
    url: str
    title: str | None = None
    similar: bool | None = None


class ProductCopy(_Exact):
    code: str | None = None
    links: list[LinkCopy] = []


class ItemCopy(_Exact):
    id: str
    name: str
    brand: str | None
    model: str | None
    category: str
    color: str | None
    notes: str | None
    importance: Literal["normal", "critical"]
    photo: str | None
    home: str | None
    owner: str | None
    container: str | None
    collection: Literal["desk", "none"] | None
    picture: str | None
    product: ProductCopy | None
    tags: list[str]
    aliases: list[str]
    pinned: bool
    archived: bool
    is_container: bool
    last_seen: LastSeen | None


class PlaceCopy(_Exact):
    id: str
    name: str
    kind: str
    parent: str | None
    phrase: str
    path: list[str]


class CategoryCopy(_Exact):
    id: str
    name: str
    parent: str | None
    icon: str | None


class ListCopy(_Exact):
    id: str
    name: str
    items: list[str]
    target: str | None
    notes: str


class RoutineMove(_Exact):
    item: str
    to: str | None


class RoutineCopy(_Exact):
    id: str
    name: str
    kind: str
    place: str | None
    items: list[RoutineMove]
    notes: str


class Changes(_Exact):
    """`full`: throw the old copy away first. A list that is null hasn't changed. `shape`: when it isn't your copy's, ask again without
    `since`, because things may have gained a field."""
    since: str | None
    head: str
    shape: int
    full: bool
    items: list[ItemCopy]
    gone: list[str]
    categories: list[CategoryCopy] | None
    places: list[PlaceCopy] | None
    lists: list[ListCopy] | None
    routines: list[RoutineCopy] | None


class Saved(_Answer):
    """`commit` is null when nothing was different."""
    commit: str | None


class AlreadySaved(_Exact):
    """The same change arrived before, and was saved then."""
    already_saved: Literal[True]
    commit: str
    items: list[str]
    event: str | None
    message: str | None


class ItemSaved(Saved):
    id: str
    name: str


class PlacesSaved(_Answer):
    """`ids`: each row's `key` to the place's id. A place that was there already keeps its id, so sending this twice is harmless."""
    ids: dict[str, str]


class Digitised(_Answer):
    """`picture` is the cut-out, null when nothing could be cut out. `photo` is null for a picture that came already cut out."""
    photo: str | None
    picture: str | None


class Match(_Answer):
    id: str
    name: str


class Seen(_Answer):
    location: str
    at: str


class PlaceNow(_Answer):
    id: str
    phrase: str
    path: list[str]


class Guess(_Answer):
    location: str
    phrase: str
    p: float


class SearchHit(_Answer):
    item: Match
    location: PlaceNow | None
    last_seen: Seen | None
    likely: list[Guess]
    answer: str


class SearchAnswer(_Answer):
    results: list[SearchHit]


class QuickPlace(_Answer):
    id: str
    phrase: str


class QuickAnswer(_Answer):
    intent: str
    summary: str
    problems: list[str]
    ready: bool
    applied: bool
    item_ids: list[str]
    place: QuickPlace | None
    commit: str | None = None


class PhotoSaved(_Answer):
    sha: str
    url: str


class Failed(_Answer):
    error: str
    detail: str


class Clash(_Exact):
    now: Any
    yours: Any


class ChangedSince(_Answer):
    """The fields that no longer held what `was` says."""
    error: Literal["changed_since"]
    detail: str
    fields: dict[str, Clash]


# What a phone calls: {(path, method): (the answer when it worked, whether it takes an op id)}.
CALLS: dict[tuple[str, str], tuple[type[BaseModel] | None, bool]] = {
    ("/api/health", "get"): (Health, False),
    ("/api/devices/pair", "post"): (Paired, False),
    ("/api/changes", "get"): (Changes, False),
    ("/api/search", "get"): (SearchAnswer, False),
    ("/api/quick", "post"): (QuickAnswer, True),
    ("/api/items", "post"): (ItemSaved, True),
    ("/api/items/{iid}", "get"): (Match, False),
    ("/api/items/{iid}", "patch"): (ItemSaved, True),
    ("/api/sightings", "post"): (Saved, True),
    ("/api/sightings/bulk", "post"): (Saved, True),
    ("/api/checks", "post"): (Saved, True),
    ("/api/commits/{sha}/undo", "post"): (Saved, True),
    ("/api/lists/{lid}/pack", "post"): (Saved, True),
    ("/api/routines/{rid}/run", "post"): (Saved, True),
    ("/api/setup/places", "post"): (PlacesSaved, False),
    ("/api/closet/digitise", "post"): (Digitised, False),
    ("/api/photos", "post"): (PhotoSaved, False),
    ("/api/photos/{sha}", "get"): (None, False),
}
OP = {"name": "X-Lastseen-Op", "in": "header", "required": False,
      "description": "Your own id for this change. Sent again, byte for byte the same and with the same id, it's saved once, and the "
                     "answer is AlreadySaved.",
      "schema": {"type": "string", "pattern": "^[A-Za-z0-9_-]{16,64}$"}}
HEADER = {"name": "X-Lastseen", "in": "header", "required": True, "schema": {"type": "string", "const": "1"}}
START = Path(__file__).resolve().parents[2] / "mobile" / "src" / "core" / "start.json"
REF = "#/components/schemas/"


def _json(name: str) -> dict:
    return {"content": {"application/json": {"schema": {"$ref": REF + name}}}}


def describe(app) -> dict:
    """The phone's part of what FastAPI says about the app, with the answers filled in."""
    whole = app.openapi()
    models = {m for m, _ in CALLS.values() if m} | {AlreadySaved, Failed, ChangedSince}
    ordered = sorted(models, key=lambda m: m.__name__)
    schemas = dict(whole.get("components", {}).get("schemas", {}))
    schemas |= models_json_schema([(m, "serialization") for m in ordered], ref_template=REF + "{model}")[1].get("$defs", {})
    paths: dict[str, dict] = {}
    for (path, method), (answer, takes_op) in CALLS.items():
        call = json.loads(json.dumps(whole["paths"][path][method]))
        ok = next(code for code in call["responses"] if code.startswith("2"))
        responses = {ok: {"description": "A picture"} if answer is None else {"description": "It worked"} | _json(answer.__name__),
                     "default": {"description": "It didn't. Below 500 nothing was changed. From 500 on it may have been: send it again with the same id"} | _json("Failed")}
        params = [p for p in call.get("parameters", []) if p["name"] != "dry"]      # a preview for the dashboard, with another answer
        if method != "get":
            params = [*params, HEADER]
        if takes_op:
            params = [*params, OP]
            both = {"anyOf": [{"$ref": REF + "AlreadySaved"}, {"$ref": REF + answer.__name__}]}
            responses["200"] = {"description": "It worked, or it was saved before", "content": {"application/json": {"schema": both}}}
        if (path, method) == ("/api/items/{iid}", "patch"):
            responses["409"] = {"description": "Someone else changed the same field since, or it can't be done now", "content": {
                "application/json": {"schema": {"anyOf": [{"$ref": REF + "ChangedSince"}, {"$ref": REF + "Failed"}]}}}}
        call["responses"] = dict(sorted(responses.items()))
        if params:
            call["parameters"] = params
        if path in ("/api/health", "/api/devices/pair"):
            call["security"] = []
        paths.setdefault(path, {})[method] = call
    return {"openapi": whole["openapi"],
            "info": {"title": "lastseen for a phone", "version": str(VERSION), "description": " ".join(" ".join(__doc__.split("\n\n")[1:3]).split())},
            "security": [{"key": []}], "paths": paths,
            "components": {"securitySchemes": {"key": {"type": "http", "scheme": "bearer", "description": "The key the phone got when it was paired"}},
                           "schemas": _used(paths, schemas)}}


def _used(paths: dict, schemas: dict) -> dict:
    """Only the shapes these calls mention, and the ones those mention."""
    found: set[str] = set()
    todo: list[Any] = [paths]
    while todo:
        x = todo.pop()
        if isinstance(x, dict):
            ref = x.get("$ref")
            if isinstance(ref, str) and (name := ref.removeprefix(REF)) not in found:
                found.add(name)
                todo.append(schemas[name])
            todo.extend(x.values())
        elif isinstance(x, list):
            todo.extend(x)
    return {name: schemas[name] for name in sorted(found)}


def start() -> str:
    """What a home begins with, for a phone that begins without a computer (spec 064)."""
    keep = ("id", "name", "parent", "icon", "keywords")
    return json.dumps({"categories": [{k: c[k] for k in keep} for c in default_categories()]}, indent=1, ensure_ascii=False) + "\n"


def text(app) -> str:
    return json.dumps(describe(app), indent=1, ensure_ascii=False, sort_keys=True) + "\n"


if __name__ == "__main__":
    import tempfile

    from .api import create_app

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        app = create_app(Path(tmp) / "data")
        FILE.parent.mkdir(parents=True, exist_ok=True)
        FILE.write_text(text(app), encoding="utf-8", newline="\n")
        START.write_text(start(), encoding="utf-8", newline="\n")
        app.state.world.store.close()
    print(f"Wrote {FILE} and {START}")
