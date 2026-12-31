"""HTTP API (FastAPI). Thin: parse → World → JSON. Error bodies: {"error", "detail", ...}."""
from __future__ import annotations

import hashlib
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import agent_tools
from . import context as context_module
from . import devices as devices_module
from . import integrations as integrations_module
from . import jobs as jobs_module
from . import reminders as reminders_module
from . import seed as seed_module
from . import sync as sync_module
from . import labels as labels_module
from . import nightly
from . import phone_api
from .guard import HOME_SCOPE, HomeOnly, LocalOnly, access_status, allowed_from_env, bearer
from .studio_packs import MAX_ZIP
from .photos import MAX_BYTES, SUFFIXES, PhotoError, find_blob, store_photo
from .changes import PHONE_SHAPE
from .errors import AlreadySaved, DomainError
from .service import World
from .util import now
from .worldrepo import SAFE_BY, SAFE_OP, Op, WorldBusyError, WorldWriteError

log = logging.getLogger("lastseen")
OP_HEADER = "X-Lastseen-Op"
MANY_COMMITS = ("/api/context/journal/", "/api/admin/", "/api/agent/")      # an op id stands for one commit (spec 060)
Slot = Literal["top", "bottom", "outer", "shoes", "extra", ""]
Name60 = Annotated[str, Field(min_length=1, max_length=60)]


class Exact(BaseModel):
    """What a phone sends (spec 060). A field nobody reads is refused: a time that's ignored would put a thing in the wrong place."""
    model_config = ConfigDict(extra="forbid")


# ── request bodies ──────────────────────────────────────────────────────────
class CategoryIn(BaseModel):
    name: str
    parent: str | None = None
    icon: str | None = None
    keywords: list[str] = []
    stickiness_hours: float | None = Field(default=None, gt=0, le=8760)
    search_recall: float | None = Field(default=None, ge=0, le=1)
    slot: Slot | None = None
    wash_after_wears: StrictInt | None = Field(default=None, ge=0, le=100)


class LabelBaseIn(BaseModel):
    base: str | None = Field(default=None, max_length=300)


class CategoryPatch(BaseModel):
    """Every field optional; `null` clears a behaviour value so it's inherited again (SC-040-04)."""
    name: Name60 | None = None
    parent: str | None = None
    icon: str | None = Field(default=None, max_length=40)
    keywords: list[str] | None = Field(default=None, max_length=40)
    stickiness_hours: float | None = Field(default=None, gt=0, le=8760)
    search_recall: float | None = Field(default=None, ge=0, le=1)
    slot: Slot | None = None
    wash_after_wears: StrictInt | None = Field(default=None, ge=0, le=100)


class SuggestIn(BaseModel):
    name: str
    brand: str | None = None
    tags: list[str] = []


class LocationIn(BaseModel):
    name: str
    kind: str
    parent: str | None = None
    phrase: str | None = None
    search_cost_s: StrictInt | None = Field(default=None, ge=1, le=3600)
    notes: str | None = None


class LocationPatch(BaseModel):
    name: Name60 | None = None
    phrase: str | None = Field(default=None, max_length=80)
    search_cost_s: StrictInt | None = Field(default=None, ge=1, le=3600)
    notes: str | None = Field(default=None, max_length=200)
    parent: str | None = Field(default=None, max_length=120)      # move furniture or a spot (spec 031)


class ConfirmIn(BaseModel):
    """"Everything here is still here" (spec 031): every thing last seen in the place, or in `spot`, or `items`."""
    items: list[str] | None = Field(default=None, max_length=200)
    spot: str | None = None


class PurchaseIn(BaseModel):
    price: float | None = None
    currency: str | None = None
    date: str | None = None
    serial: str | None = Field(default=None, max_length=100)
    warranty_until: str | None = Field(default=None, max_length=10)
    retailer: str | None = Field(default=None, max_length=80)
    receipt_ref: str | None = Field(default=None, max_length=64)          # a photo's sha (spec 039)


class LinkIn(BaseModel):
    url: str = Field(max_length=2000)
    title: str | None = Field(default=None, max_length=400)
    similar: bool | None = None


class ProductIn(BaseModel):
    """The real product behind a thing (spec 067)."""
    code: str | None = Field(default=None, max_length=40)
    links: list[LinkIn] = Field(default=[], max_length=12)          # products.MAX_LINKS; the words there are better


class InventoryIn(BaseModel):
    quantity: StrictInt | None = Field(default=None, ge=0, le=100_000)
    min_quantity: StrictInt | None = Field(default=None, ge=0, le=100_000)
    unit: str | None = Field(default=None, max_length=20)
    check_every_days: StrictInt | None = Field(default=None, ge=1, le=3650)
    condition: Literal["new", "good", "fair", "needs_repair"] | None = None


class ContainerItemsIn(BaseModel):
    action: Literal["put", "remove"] = "put"
    items: list[str] = Field(min_length=1, max_length=100)
    to: str | None = Field(default=None, max_length=120)


class StockIn(BaseModel):
    delta: StrictInt | None = None
    quantity: StrictInt | None = Field(default=None, ge=0, le=100_000)


class PairIn(BaseModel):
    """A phone's answer to the code on the computer's screen (spec 054). `app`: it's the phone app, which keeps the key itself."""
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(default="Phone", max_length=80)
    app: StrictBool = False


class DeviceNameIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class AgentCallIn(BaseModel):
    tool: str = Field(min_length=1, max_length=60)
    arguments: dict[str, Any] = Field(default_factory=dict)
    client: str = Field(default="agent", max_length=32)


class WardrobeIn(BaseModel):
    size: str | None = None
    material: str | None = None
    seasons: list[str] = []
    occasions: list[str] = []
    picture: str | None = Field(default=None, max_length=64)              # a cut-out's sha (spec 053)


class GarmentIn(Exact):
    """One checked row of "Add from photos" (spec 053)."""
    name: str = Field(max_length=80)
    category: str | None = Field(default=None, max_length=120)
    color: str | None = Field(default=None, max_length=40)
    tags: list[str] = Field(default_factory=list, max_length=30)
    photo: str | None = Field(default=None, max_length=64)
    picture: str | None = Field(default=None, max_length=64)
    brand: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    product: ProductIn | None = None


class GarmentsIn(Exact):
    items: list[GarmentIn] = Field(min_length=1, max_length=60)          # digitise.MAX_GARMENTS
    location: str | None = Field(default=None, max_length=120)
    collection: Literal["wardrobe", "shoes", "desk"] | None = None          # where you're adding them (spec 062)


class CollectionsIn(Exact):
    """Which things you say are on the desk, or not; null goes by the category (spec 062)."""
    items: dict[str, Literal["desk", "none"] | None] = Field(min_length=1, max_length=200)


class VersionIn(Exact):
    """Another version of a thing's picture, uploaded before with POST /api/photos (spec 062)."""
    sha: str = Field(max_length=64)
    kind: Literal["cutout", "improved", "drawn"]
    show: StrictBool = True


class StudioPackIn(Exact):
    """Things to take to an AI app (spec 066)."""
    items: list[str] = Field(min_length=1, max_length=10)                # studio_packs.MAX_PACK
    together: StrictBool = False          # up to four on one sheet
    whole: StrictBool = False             # the whole photo, not only the thing
    app: Literal["photos", "claude"] = "photos"       # an app that makes photos, or Claude, which draws them in code
    details: StrictBool = False           # say what product each one is (spec 067)
    run: str | None = Field(default=None, pattern=r"^[0-9a-f]{8,32}$")    # packs made with one press, to find them again


class KeepRow(Exact):
    item: str = Field(max_length=120)
    photo: str = Field(max_length=64)
    picture: str | None = Field(default=None, max_length=64)
    drawn: StrictBool = False             # a drawing by Claude, not a photo


class ProductWordsIn(Exact):
    items: list[str] = Field(min_length=1, max_length=10)                # products.MAX_THINGS
    details: StrictBool = False
    sheet: StrictBool = False             # their photos went out as the quarters of one


class ProductAnswerIn(Exact):
    items: list[str] = Field(min_length=1, max_length=10)
    text: str = Field(max_length=200_000)                                # products.MAX_ANSWER


class ProductRow(LinkIn):
    item: str = Field(max_length=120)
    brand: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    code: str | None = Field(default=None, max_length=40)


class ProductRowsIn(Exact):
    rows: list[ProductRow] = Field(min_length=1, max_length=60)


class DrawingsIn(Exact):
    pack: str = Field(max_length=120)
    code: str = Field(max_length=2_100_000)          # drawings.MAX_CODE and a little: the words there are better


class KeepIn(Exact):
    rows: list[KeepRow] = Field(min_length=1, max_length=60)


class ShowRow(Exact):
    item: str = Field(max_length=120)
    show: str | None = Field(max_length=64)          # null: it had none


class ShowIn(Exact):
    rows: list[ShowRow] = Field(min_length=1, max_length=60)


class ItemIn(Exact):
    name: str
    brand: str | None = None
    model: str | None = None
    category: str | None = None
    tags: list[str] = []
    aliases: list[str] = []
    color: str | None = None
    notes: str | None = Field(default=None, max_length=20_000)
    importance: str | None = None
    photo: str | None = None
    purchase: PurchaseIn | None = None
    product: ProductIn | None = None
    wardrobe: WardrobeIn | None = None
    is_container: StrictBool | None = None
    container: str | None = Field(default=None, max_length=120)
    inventory: InventoryIn | None = None
    location: str | None = None          # where it is now: the item and its first sighting, one commit (029)
    seen_at: str | None = None
    home: str | None = Field(default=None, max_length=120)      # where it lives (spec 034)
    collection: Literal["desk", "none"] | None = None           # on the desk, or kept off it (spec 062)
    picture: str | None = Field(default=None, max_length=64)    # its cut-out, unless it's clothing


class ItemPatch(Exact):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    brand: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    category: str | None = None
    tags: list[str] | None = Field(default=None, max_length=30)
    aliases: list[str] | None = Field(default=None, max_length=30)
    color: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=1000)
    importance: Literal["normal", "critical"] | None = None
    photo: str | None = None
    purchase: PurchaseIn | None = None
    product: ProductIn | None = None
    wardrobe: WardrobeIn | None = None
    is_container: StrictBool | None = None
    container: str | None = Field(default=None, max_length=120)
    inventory: InventoryIn | None = None
    archived: bool | None = None
    pinned: StrictBool | None = None          # spec 030: true pins, false unpins
    home: str | None = Field(default=None, max_length=120)     # spec 034: where it lives; null clears it
    owner: str | None = Field(default=None, max_length=120)    # spec 034: whose it is (a person); null = yours
    collection: Literal["desk", "none"] | None = None          # spec 062; null: by its category
    picture: str | None = Field(default=None, max_length=64)   # spec 062: the cut-out of a thing that isn't clothing
    was: dict[str, Any] | None = None         # spec 060: what the fields you changed held in the copy you edited


class SightingIn(Exact):
    item: str
    location: str
    seen_at: str | None = None
    source: str | None = None
    confidence: float | None = None
    note: str | None = None
    photo: str | None = None


class BulkIn(Exact):
    items: list[str] = Field(min_length=1, max_length=200)          # MAX_BULK (SC-040-20)
    location: str
    seen_at: str | None = None
    note: str | None = None
    source: str | None = None


class BulkPreviewIn(BaseModel):
    """Spec 035: a typed or dictated list, or a CSV file's text, and where they all are."""
    text: str | None = Field(default=None, max_length=20_000)
    csv: str | None = Field(default=None, max_length=2_000_000)
    location: str | None = Field(default=None, max_length=120)


class BulkRowIn(BaseModel):
    """One previewed row as the dashboard sends it back; the service checks every field again (spec 035)."""
    line: StrictInt | None = None
    name: str = Field(default="", max_length=400)
    brand: str | None = Field(default=None, max_length=200)
    model: str | None = Field(default=None, max_length=200)
    color: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=120)
    category_suggested: bool | None = None
    location: str | None = Field(default=None, max_length=120)
    home: str | None = Field(default=None, max_length=120)
    seen_at: str | None = Field(default=None, max_length=60)
    tags: list[str] | str | None = None
    aliases: list[str] | str | None = None
    price: float | str | None = None
    currency: str | None = Field(default=None, max_length=20)
    purchase_date: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=2000)
    action: Literal["new", "skip", "merge"] = "new"
    duplicate_of: str | None = Field(default=None, max_length=120)


class BulkApplyIn(BaseModel):
    rows: list[BulkRowIn] = Field(min_length=1, max_length=200)        # bulk.MAX_ROWS


class CheckIn(Exact):
    item: str
    location: str
    checked_at: str | None = None


class PlanIn(BaseModel):
    places: dict[str, dict | None]


class UsesIn(BaseModel):
    items: list[str]
    used_at: str | None = None
    source: str | None = None
    note: str | None = None


class WearIn(BaseModel):
    items: list[str] = []
    worn_at: str | None = None
    note: str | None = None


class WashIn(BaseModel):
    items: list[str]
    washed_at: str | None = None


class OutfitIn(BaseModel):
    name: str
    items: list[str]
    occasion: str | None = None
    seasons: list[str] = []
    notes: str | None = None


class ListIn(BaseModel):
    name: str
    items: list[str] = []
    target: str | None = None
    notes: str | None = None


class ListPatch(BaseModel):
    name: Name60 | None = None
    items: list[str] | None = Field(default=None, max_length=60)
    target: str | None = None
    notes: str | None = Field(default=None, max_length=200)


class OutfitPatch(BaseModel):
    name: Name60 | None = None
    items: list[str] | None = Field(default=None, min_length=1, max_length=12)
    occasion: str | None = Field(default=None, max_length=80)
    seasons: list[Literal["spring", "summer", "autumn", "winter"]] | None = None
    notes: str | None = Field(default=None, max_length=80)


class PackIn(Exact):
    """The rows you ticked; packing everything needs `?all=1` (spec 032)."""
    items: list[str] = Field(default=[], max_length=60)
    at: str | None = None


class UnpackIn(BaseModel):
    """Take things out of the list's place (spec 032): back where they were, or to `to`."""
    items: list[str] = Field(min_length=1, max_length=60)
    to: str | None = None


class JournalIn(BaseModel):
    text: str = Field(max_length=400_000)
    # spec 046: import only these lines (their `ref`s from the preview); all ready lines when left out
    refs: list[Annotated[str, Field(pattern=r"^[0-9a-f]{12}$")]] | None = Field(default=None, max_length=200)


class SetupPlacesIn(BaseModel):
    # spec 047: rooms, their furniture and spots, and places you go, made in one commit
    places: list[dict[str, Any]] = Field(max_length=300)


class PlanPlacesIn(BaseModel):
    # spec 041: something drawn on the plan, or a template, made in one commit
    label: str = Field(max_length=200)
    places: list[dict[str, Any]] = Field(max_length=300)


class QuickIn(Exact):
    text: str
    apply: bool = False
    # {chunk text: item id, or a list of ids for "+ both"}: replaces the fuzzy match for that chunk (029)
    choices: dict[str, str | Annotated[list[str], Field(min_length=1, max_length=5)]] = Field(default={}, max_length=20)


class MoveIn(BaseModel):
    item: str
    to: str | None = None


class EventIn(BaseModel):
    title: str
    kind: str | None = None
    at: str | None = None
    place: str | None = None
    items: list[str] | None = None
    moves: list[MoveIn] | None = None
    photo: str | None = None
    note: str | None = None
    routine: str | None = None
    save_routine: bool = False


class ReturnIn(BaseModel):
    at: str | None = None
    note: str | None = None


class RoutineIn(BaseModel):
    name: str
    kind: str | None = None
    place: str | None = None
    items: list[MoveIn] = []
    notes: str | None = None


class RoutinePatch(BaseModel):
    name: str | None = None
    kind: str | None = None
    place: str | None = None
    items: list[MoveIn] | None = None
    notes: str | None = None


class RunIn(Exact):
    at: str | None = None
    note: str | None = None
    photo: str | None = None
    skip: list[str] = Field(default=[], max_length=60)
    add: list[str] = Field(default=[], max_length=60)        # things that come on this run only (spec 032)


class StopIn(BaseModel):
    """One stop of a lost-mode search (spec 033). The session id carries the search's start."""
    session: str = Field(max_length=40)
    location: str = Field(max_length=120)
    result: Literal["not_here", "found"]


class EndIn(BaseModel):
    session: str = Field(max_length=40)


class PutBackIn(BaseModel):
    """Put things back where they live (spec 034). Without `items`, everything out of place."""
    items: list[str] | None = Field(default=None, min_length=1, max_length=200)


class LoanIn(BaseModel):
    """A loan (spec 034): `person` is a person's id or a name; a new name creates the person in the same commit."""
    item: str | None = Field(default=None, max_length=120)
    items: list[str] | None = Field(default=None, min_length=1, max_length=20)
    person: str = Field(max_length=120)
    direction: Literal["out", "in"] = "out"
    due: str | None = Field(default=None, max_length=10)
    at: str | None = None
    note: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=120)    # borrowed: where it is now


class LoanReturnIn(BaseModel):
    to: str | None = Field(default=None, max_length=120)
    at: str | None = None


class ArchiveIn(BaseModel):
    out: str | None = Field(default=None, max_length=300)
    squash: StrictBool = False


class PruneBlobsIn(BaseModel):
    apply: StrictBool = False


class SyncConfigIn(BaseModel):
    remote_url: str = Field(min_length=1, max_length=300)
    branch: str = Field(default="main", min_length=1, max_length=80)
    auto_push_on_compact: StrictBool = False
    confirm_private: StrictBool = False


class SyncPushIn(BaseModel):
    dry_run: StrictBool = False


class EncryptedBundleIn(BaseModel):
    passphrase: str = Field(min_length=8, max_length=256)


class BackupSetupIn(BaseModel):
    place: str = Field(min_length=1, max_length=400)
    fresh_key: StrictBool = False


class RecoveryKeyIn(BaseModel):
    key: str = Field(min_length=1, max_length=120)


class ReminderConfigPatch(BaseModel):
    enabled: StrictBool | None = None
    interval_minutes: StrictInt | None = Field(default=None, ge=5, le=10_080)
    webhook_url: str | None = Field(default=None, max_length=400)
    min_priority: StrictInt | None = Field(default=None, ge=1, le=6)
    muted_kinds: list[str] | None = Field(default=None, max_length=10)


class ReminderSnoozeIn(BaseModel):
    kind: str = Field(min_length=1, max_length=40)
    item_id: str = Field(min_length=1, max_length=120)
    hours: StrictInt = Field(default=168, ge=1, le=2160)
    clear: StrictBool = False


class ReminderDispatchIn(BaseModel):
    webhook_url: str | None = Field(default=None, max_length=400)
    min_priority: StrictInt | None = Field(default=None, ge=1, le=6)
    dry_run: StrictBool = False
    force: StrictBool = False


class TimelineSuggestIn(BaseModel):
    payload: dict[str, Any]
    limit: StrictInt = Field(default=30, ge=1, le=200)


class CalendarSuggestIn(BaseModel):
    ics: str | None = Field(default=None, max_length=500_000)
    events: list[dict[str, Any]] | None = None


def _body(model: BaseModel) -> dict[str, Any]:
    return model.model_dump(exclude_none=True)


def _patch(model: BaseModel) -> dict[str, Any]:
    """Only the fields the request sent, so `null` still means "clear" and a missing field means
    "leave it"."""
    return model.model_dump(exclude_unset=True)


def create_app(data_dir: Path | None = None, web_dist: Path | None = None,
               allowed_hosts: list[str] | None = None, api_token: str | None = None, address: str | None = None) -> FastAPI:
    """`allowed_hosts`: names to answer besides 127.0.0.1, localhost and [::1] (default:
    LASTSEEN_ALLOWED_HOSTS). `address`: this is one home of several on a server (spec 065), reached there. Writes need the
    `X-Lastseen: 1` header (SC-040-18/19, ADR-0012)."""
    data_dir = Path(data_dir or os.environ.get("LASTSEEN_DATA")
                    or Path(__file__).resolve().parents[2] / "data")
    world = World(data_dir)
    world.hosted = bool(address)
    jobs = jobs_module.JobRunner(world)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        jobs.start()
        try:
            yield
        finally:
            jobs.stop()

    app = FastAPI(title="lastseen", version="0.1.0",
                  description="Where did I last see it? A git-versioned memory of your things.",
                  lifespan=lifespan)
    app.state.world = world
    app.state.jobs = jobs
    devices = devices_module.Devices(data_dir)
    app.state.devices = devices

    @app.middleware("http")
    async def household_actor(request: Request, call_next):
        """Sign a change with `By:`. Another device is known by its key, whatever it calls itself (spec 059). On this computer it's
        the name the dashboard was given (spec 013)."""
        if request.method.upper() not in ("GET", "HEAD", "OPTIONS"):
            raw_actor = request.scope.get("lastseen_by", request.headers.get("x-lastseen-actor") or "")      # never the header of another device
            clean = " ".join(raw_actor.split())
            if clean and SAFE_BY.fullmatch(clean):
                with world.repo.by(clean):
                    return await call_next(request)
        return await call_next(request)

    @app.middleware("http")
    async def once(request: Request, call_next):
        """A change that carries `X-Lastseen-Op` is saved once, however often it's sent (spec 060). The hash of the request is kept
        with it, so an id used for another change by mistake is refused instead of losing that change."""
        op_id = request.headers.get(OP_HEADER)
        if op_id is None or request.method.upper() in ("GET", "HEAD", "OPTIONS"):
            return await call_next(request)
        if not SAFE_OP.fullmatch(op_id):
            return JSONResponse({"error": "validation_error", "detail": f"{OP_HEADER} is 16 to 64 letters, digits, - or _."}, 422)
        if request.url.path.startswith(MANY_COMMITS):
            return JSONResponse({"error": "op_not_here", "detail": f"This can save more than one commit, so it can't take {OP_HEADER}."}, 422)
        what = hashlib.sha256(b"\0".join((request.method.encode(), request.url.path.encode(), request.url.query.encode(),
                                          await request.body()))).hexdigest()[:16]
        with world.repo.as_op(Op(op_id, what)):
            return await call_next(request)

    # Added after it, so it runs before it: `household_actor` signs with the name the guard found.
    if address:
        app.add_middleware(HomeOnly)
    else:
        app.add_middleware(LocalOnly, allowed_hosts=allowed_hosts, api_token=api_token, who=devices.who)

    @app.exception_handler(DomainError)
    async def _domain(_: Request, exc: DomainError):
        return JSONResponse({"error": exc.code, "detail": exc.detail, **exc.extra}, exc.status)

    @app.exception_handler(WorldWriteError)
    async def _world(_: Request, exc: WorldWriteError):
        if isinstance(exc, WorldBusyError):
            return JSONResponse({"error": "busy", "detail": str(exc)}, 503)
        body = {"error": "world_write_failed", "detail": "The change couldn't be saved to the world repo. Nothing was changed."}
        if address:                                   # git's own words name the server's folders
            log.error("lastseen: a change couldn't be saved: %s", exc)
            return JSONResponse(body, 503)
        return JSONResponse(body | {"git": str(exc)}, 503)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        fields = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        named = ", ".join(dict.fromkeys(f["field"] for f in fields if f["field"]))
        detail = f"Check {named}: {fields[0]['message'].lower()}." if named and len(fields) == 1 else \
            f"Check {named}." if named else "Some fields are invalid."
        return JSONResponse({"error": "validation_error", "detail": detail, "fields": fields}, 422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        """Unknown routes and wrong methods answer in the same shape as everything else (SC-040-07)."""
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        detail = {404: f"There's nothing at {request.url.path}.",
                  405: f"{request.url.path} doesn't accept {request.method}."}.get(exc.status_code, str(exc.detail))
        return JSONResponse({"error": code, "detail": detail}, exc.status_code, headers=getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    async def _crash(request: Request, exc: Exception):
        log.error("lastseen: %s %s failed", request.method, request.url.path, exc_info=exc)
        return JSONResponse({"error": "internal", "detail": "Something went wrong. Look whether it was saved before you try again."}, 500)

    @app.exception_handler(AlreadySaved)
    async def _already(_: Request, exc: AlreadySaved):
        return JSONResponse(world.saved_before(exc.commit, exc.items))

    # ── meta ────────────────────────────────────────────────────────────────
    @app.get("/api/health")
    def health(request: Request):
        if request.scope.get("lastseen_remote"):
            return {"ok": True, "api": phone_api.VERSION, "shape": PHONE_SHAPE}  # another device hears that it's up, not where things are kept
        return {"ok": True, "api": phone_api.VERSION, "shape": PHONE_SHAPE, "head": world.repo.head(), "data_dir": str(data_dir)}

    @app.get("/api/changes")
    def changes(since: str | None = None):
        return world.changes_since(since)

    @app.get("/api/summary")
    def summary():
        return world.summary() | {"sample": world.is_sample()}

    @app.get("/api/storage/stats")
    def storage_stats():
        return world.storage_stats()

    def job(response: Response, kind: str, **args) -> dict:
        """Slow work: its result, or 202 and `{"job": …}` while it's still going (spec 057)."""
        out = jobs.ask(kind, args)
        if set(out) == {"job"}:
            response.status_code = 202
        return out

    @app.get("/api/storage/jobs")
    def job_list():
        return jobs.status()

    @app.post("/api/storage/compact")
    def compact_storage(response: Response):
        out = job(response, "pack")
        if "job" not in out and sync_module.load_sync_config(world.data_dir)["auto_push_on_compact"]:
            jobs.add("push")
        return out

    @app.post("/api/storage/cache/save")
    def save_cache_stats():
        return {"saved": True, "path": str(world.cache_stats_path), "counters": world.save_cache_stats()}

    @app.post("/api/storage/cache/warm")
    def warm_cache(top_queries: int = 8):
        return world.warm_cache(top_queries=max(0, min(top_queries, 50)))

    @app.post("/api/storage/archive")
    def archive_history(response: Response, body: ArchiveIn | None = None):
        b = body or ArchiveIn()
        return job(response, "archive", out=b.out, squash=b.squash)

    @app.post("/api/storage/blobs/prune")
    def prune_blobs(response: Response, body: PruneBlobsIn | None = None):
        if not (body and body.apply):
            return world.prune_orphan_blobs(dry_run=True)       # only looks, so it needn't wait for a job
        return job(response, "clean", dry_run=False)

    @app.get("/api/storage/sync")
    def get_sync():
        return sync_module.masked(sync_module.sync_status(world))

    @app.post("/api/storage/sync/configure")
    def configure_sync(body: SyncConfigIn):
        return sync_module.masked(sync_module.configure_sync(
            world,
            remote_url=body.remote_url,
            branch=body.branch,
            auto_push_on_compact=body.auto_push_on_compact,
            confirm_private=body.confirm_private,
        ))

    @app.post("/api/storage/sync/push")
    def push_sync(response: Response, body: SyncPushIn | None = None):
        return sync_module.masked(job(response, "push", dry_run=bool(body and body.dry_run), ask=True))

    @app.post("/api/storage/sync/encrypted-bundle")
    def download_encrypted_bundle(body: EncryptedBundleIn):
        with jobs_module.one_at_a_time(world.data_dir):         # a squash would take away what it's reading
            blob = sync_module.build_encrypted_bundle_bytes(world, body.passphrase)
        stamp = now().strftime("%Y%m%d")
        return Response(
            blob,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="lastseen-world-{stamp}.bundle.enc"',
                "Cache-Control": "no-store",
            },
        )

    # ── the nightly backup (spec 058) ────────────────────────────────────────
    @app.get("/api/backup")
    def backup_status():
        return nightly.status(world.data_dir, jobs_module.load(world.data_dir)["last"])

    @app.put("/api/backup")
    def backup_setup(body: BackupSetupIn, response: Response):
        response.headers["Cache-Control"] = "no-store"          # the one answer that holds the recovery key
        out = nightly.setup(world.data_dir, body.place, body.fresh_key)
        jobs.add("backup")
        return out | backup_status()

    @app.delete("/api/backup")
    def backup_off():
        nightly.turn_off(world.data_dir)
        return backup_status()

    @app.post("/api/backup/run")
    def backup_run(response: Response):
        return job(response, "backup")

    @app.post("/api/backup/test")
    def backup_test(response: Response):
        return job(response, "test")

    @app.post("/api/backup/check-key")
    def backup_check_key(body: RecoveryKeyIn):
        return nightly.check_key(world.data_dir, body.key)

    @app.get("/api/organise")
    def organise():
        return world.organise()

    @app.get("/api/reminders")
    def reminders(include_hidden: bool = False):
        return world.reminders(include_muted=include_hidden)

    @app.get("/api/reminders/config")
    def reminders_config():
        return reminders_module.public_config(world.data_dir)

    @app.patch("/api/reminders/config")
    def update_reminders_config(body: ReminderConfigPatch):
        return reminders_module.public_config(reminders_module.save_config(world.data_dir, _patch(body)))

    @app.post("/api/reminders/snooze")
    def snooze_reminder(body: ReminderSnoozeIn):
        cfg = reminders_module.set_snooze(
            world.data_dir,
            kind=body.kind,
            item_id=body.item_id,
            hours=body.hours,
            clear=body.clear,
        )
        return reminders_module.public_config(cfg)

    @app.post("/api/reminders/dispatch")
    def dispatch_reminders_route(body: ReminderDispatchIn | None = None):
        b = body or ReminderDispatchIn()
        res = reminders_module.dispatch_reminders(
            world,
            webhook_url=b.webhook_url,
            min_priority=b.min_priority,
            dry_run=b.dry_run,
            force=b.force,
        )
        raw_url = res.get("webhook_url")
        return res | {
            "webhook_url": reminders_module.mask_webhook_url(raw_url),
            "webhook_configured": bool(raw_url),
        }

    # ── integrations: Timeline & Calendar (specs 024 / 025) ──────────────────
    @app.post("/api/integrations/timeline/suggest")
    def timeline_suggest(body: TimelineSuggestIn):
        return integrations_module.suggest_from_timeline(world, body.payload, limit=body.limit)

    @app.get("/api/integrations/calendar.ics")
    def calendar_ics():
        ics = integrations_module.export_calendar_ics(world)
        return Response(
            ics,
            media_type="text/calendar; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="lastseen-reminders.ics"',
                     "Cache-Control": "no-store"},
        )

    @app.post("/api/integrations/calendar/suggest")
    def calendar_suggest(body: CalendarSuggestIn):
        return integrations_module.suggest_from_calendar(world, ics_text=body.ics, events=body.events)

    # ── remote access & tailnet (spec 026) ───────────────────────────────────
    @app.get("/api/system/access")
    def system_access():
        return access_status(allowed_hosts=allowed_hosts)

    # ── QR labels (spec 037) ─────────────────────────────────────────────────
    label_hosts = allowed_from_env(None if allowed_hosts is None else ",".join(allowed_hosts))

    def reached_at() -> dict:
        return {"base": address, "reach": "ok"} if address else labels_module.load(world.data_dir, label_hosts)

    @app.get("/api/labels/base")
    def label_base():
        return reached_at()

    @app.put("/api/labels/base")
    def set_label_base(body: LabelBaseIn):
        return labels_module.save(world.data_dir, body.base, label_hosts)

    # ── phones (spec 054); guard.py keeps all but pairing to this computer ───
    @app.get("/api/devices")
    def device_list():
        base = reached_at()
        return {"devices": devices.list(), "address": base["base"], "reach": base["reach"]}

    @app.post("/api/devices/code", status_code=201)
    def device_code(request: Request):
        base = reached_at()
        code = devices.new_code((request.scope.get(HOME_SCOPE) or {}).get("account"))
        return {"code": code, "link": f"{base['base']}/#/pair/{code}" if base["base"] else None,
                "expires_in": devices_module.CODE_SECONDS}

    @app.post("/api/devices/pair", status_code=201)
    def device_pair(body: PairIn, request: Request, response: Response):
        device, key = devices.pair(body.code, body.name, bearer({k.lower(): v for k, v in request.scope["headers"]})
                                   or request.cookies.get(devices_module.COOKIE))
        response.headers["Cache-Control"] = "no-store"
        if body.app:
            return device | {"key": key}
        secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"
        response.set_cookie(devices_module.COOKIE, key, max_age=devices_module.COOKIE_AGE, path="/",
                            httponly=True, samesite="strict", secure=secure)
        return device

    @app.patch("/api/devices/{device_id}")
    def device_rename(device_id: str, body: DeviceNameIn):
        return devices.rename(device_id, body.name)

    @app.delete("/api/devices/{device_id}", status_code=204)
    def device_remove(device_id: str):
        devices.remove(device_id)

    # ── categories ──────────────────────────────────────────────────────────
    @app.get("/api/categories")
    def categories():
        return world.category_tree()

    @app.post("/api/categories", status_code=201)
    def create_category(body: CategoryIn):
        return world.create_category(_body(body))

    @app.patch("/api/categories/{cid}")
    def update_category(cid: str, body: CategoryPatch):
        return world.update_category(cid, _patch(body))

    @app.delete("/api/categories/{cid}", status_code=204)
    def delete_category(cid: str):
        world.delete_category(cid)
        return Response(status_code=204)

    @app.post("/api/categories/suggest")
    def suggest(body: SuggestIn):
        return world.suggest_category(body.name, body.brand or "", body.tags)

    # ── locations ───────────────────────────────────────────────────────────
    @app.get("/api/locations")
    def locations():
        return world.location_tree()

    @app.get("/api/locations/recent")
    def recent_locations(limit: int = 6):
        return world.recent_locations(max(1, min(limit, 20)))

    @app.post("/api/locations", status_code=201)
    def create_location(body: LocationIn):
        return world.create_location(_body(body))

    @app.patch("/api/locations/{lid}")
    def update_location(lid: str, body: LocationPatch):
        return world.update_location(lid, _patch(body))

    @app.delete("/api/locations/{lid}", status_code=204)
    def delete_location(lid: str):
        world.delete_location(lid)
        return Response(status_code=204)

    # ── items ───────────────────────────────────────────────────────────────
    @app.get("/api/items")
    def items(category: str | None = None, location: str | None = None,
              stale_days: int | None = None, include_archived: bool = False):
        return world.list_items(category, location, stale_days, include_archived)

    @app.get("/api/items/hot")
    def hot_items(limit: int = 12):
        return world.hot_items(limit)

    @app.post("/api/items", status_code=201)
    def create_item(body: ItemIn):
        return world.create_item(_body(body))

    @app.post("/api/items/bulk/preview")
    def bulk_preview(body: BulkPreviewIn):
        return world.bulk_preview(_body(body))

    @app.post("/api/items/bulk/apply", status_code=201)
    def bulk_apply(body: BulkApplyIn):
        return world.bulk_apply({"rows": [r.model_dump() for r in body.rows]})

    @app.get("/api/export/items.csv")
    def export_items_csv():
        # A byte-order mark, so Excel reads "›" and accents as UTF-8 (other spreadsheets ignore it).
        stamp = now().strftime("%Y%m%d")
        return Response("\ufeff" + world.export_csv(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="lastseen-items-{stamp}.csv"',
                                 "Cache-Control": "no-store"})

    # ── the assistant pack (spec 046) ───────────────────────────────────────
    @app.get("/api/patterns")
    def get_patterns(days: int = 90):
        return world.patterns_view(days)

    @app.get("/api/context")
    def get_context(format: Literal["json", "md"] = "json", days: int = 90,
                    people: Literal["names", "initials", "hide"] = "names", notes: bool = True, download: bool = False):
        pack = world.context_pack(days=days, people=people, notes=notes)
        stamp = now().strftime("%Y%m%d")
        headers = {"Cache-Control": "no-store"}
        if format == "md":
            if download:
                headers["Content-Disposition"] = 'attachment; filename="LASTSEEN.md"'
            return Response(context_module.render_markdown(pack), media_type="text/markdown; charset=utf-8",
                            headers=headers)
        if download:
            headers["Content-Disposition"] = f'attachment; filename="lastseen-context-{stamp}.json"'
        return JSONResponse(pack, headers=headers)

    @app.get("/api/context/setup")
    def context_setup():
        return {"project_prompt": context_module.PROJECT_PROMPT, "instructions": context_module.INSTRUCTIONS,
                "format": context_module.FORMAT, "version": context_module.VERSION}

    @app.post("/api/context/journal/preview")
    def journal_preview(body: JournalIn):
        return world.journal_preview(body.text)

    @app.post("/api/context/journal/apply", status_code=201)
    def journal_apply(body: JournalIn):
        return world.journal_apply(body.text, body.refs)

    # ── Get started (spec 047) ──────────────────────────────────────────────
    @app.post("/api/setup/places", status_code=201)
    def setup_places(body: SetupPlacesIn):
        return world.create_places(body.places)

    @app.post("/api/setup/leave-sample", status_code=201)
    def leave_sample():
        return world.leave_sample()

    @app.get("/api/items/{iid}")
    def item(iid: str):
        return world.item_detail(iid)

    @app.patch("/api/items/{iid}")
    def update_item(iid: str, body: ItemPatch):
        patch = _patch(body)
        return world.update_item(iid, patch, was=patch.pop("was", None))

    @app.delete("/api/items/{iid}")
    def archive_item(iid: str):
        return world.archive_item(iid)

    @app.post("/api/items/{iid}/stock")
    def adjust_stock(iid: str, body: StockIn):
        return world.adjust_stock(iid, _body(body))

    @app.post("/api/containers/{cid}/items")
    def container_items(cid: str, body: ContainerItemsIn):
        return world.container_items(cid, _body(body))

    @app.get("/api/items/{iid}/sightings")
    def item_sightings(iid: str):
        return world.sightings(iid)

    @app.get("/api/items/{iid}/versions")
    def item_versions(iid: str):
        return world.versions(iid)

    # ── sightings, checks, history ──────────────────────────────────────────
    @app.post("/api/sightings", status_code=201)
    def sighting(body: SightingIn):
        return world.record_sighting(_body(body))

    @app.post("/api/sightings/bulk", status_code=201)
    def bulk(body: BulkIn):
        return world.record_bulk(_body(body))

    @app.post("/api/checks", status_code=201)
    def check(body: CheckIn):
        return world.record_check(_body(body))

    @app.get("/api/versions/{commit}/diff")
    def diff(commit: str, path: str):
        return world.diff(commit, path)

    @app.get("/api/commits")
    def commits(kind: str | None = None, item: str | None = None, place: str | None = None,
                event: str | None = None, q: str | None = None, day: str | None = None,
                before: int | None = None, limit: int = 50, weekday: str | None = None,
                routine: str | None = None, via: str | None = None, by: str | None = None):
        return world.commits(kind, item, place, event, q, day, before, limit, weekday, routine, via, by)

    @app.get("/api/commits/log.jsonl")
    def commit_log():
        """Spec 049: the whole history as JSON lines, oldest first, for pattern mining."""
        stamp = now().strftime("%Y%m%d")
        body = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in world.commit_log())
        return Response(body, media_type="application/x-ndjson; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="lastseen-log-{stamp}.jsonl"',
                                 "Cache-Control": "no-store"})

    @app.get("/api/commits/activity")
    def commit_activity(days: int = 30):
        return world.activity(days)

    @app.get("/api/commits/{sha}")
    def commit_detail(sha: str):
        return world.commit_detail(sha)

    @app.post("/api/commits/{sha}/undo", status_code=201)
    def undo_commit(sha: str):
        return world.undo_commit(sha)

    @app.get("/api/commits/{sha}/world")
    def world_at(sha: str):
        return world.world_at(sha)

    # ── events and routines (spec 021) ──────────────────────────────────────
    @app.get("/api/events")
    def events(limit: int = 50):
        return world.events(limit)

    @app.post("/api/events", status_code=201)
    def create_event(body: EventIn):
        data = body.model_dump(exclude_none=True)
        save = data.pop("save_routine", False)
        return world.create_event(data, save_routine=save)       # one commit, routine included (SC-040-10)

    @app.post("/api/events/photo", status_code=201)
    def event_photo(file: UploadFile = File(...)):
        # A plain `def`, here and on /api/photos: shrinking a picture takes a moment (spec 056).
        return world.event_photo(file.file.read(MAX_BYTES + 1))

    @app.get("/api/events/suggest")
    def event_suggest(at: str | None = None):
        return world.event_suggestions(at)

    @app.get("/api/events/open")
    def open_events():
        return world.open_events()

    @app.get("/api/events/{eid}")
    def event_detail(eid: str):
        return world.event_detail(eid)

    @app.post("/api/events/{eid}/return", status_code=201)
    def return_event(eid: str, body: ReturnIn | None = None):
        return world.return_event(eid, body.model_dump(exclude_none=True) if body else {})

    @app.get("/api/routines")
    def routines():
        return world.all_routines()

    @app.post("/api/routines", status_code=201)
    def create_routine(body: RoutineIn):
        return world.create_routine(body.model_dump(exclude_none=True))

    @app.patch("/api/routines/{rid}")
    def update_routine(rid: str, body: RoutinePatch):
        return world.update_routine(rid, body.model_dump(exclude_none=True))

    @app.delete("/api/routines/{rid}", status_code=204)
    def delete_routine(rid: str):
        world.delete_routine(rid)
        return Response(status_code=204)

    @app.post("/api/routines/{rid}/run", status_code=201)
    def run_routine(rid: str, response: Response, body: RunIn | None = None, dry: bool = False):
        """`?dry=1`: what the run would move and what you'd probably miss; nothing is written (spec 032)."""
        data = body.model_dump(exclude_none=True) if body else {}
        if dry:
            response.status_code = 200
        return world.run_routine(rid, data, dry=dry)

    @app.get("/api/history")
    def history(limit: int = 50):
        return world.history(limit)

    # ── lost mode (spec 033) ────────────────────────────────────────────────
    @app.get("/api/lost/{iid}")
    def lost(iid: str, session: str | None = None):
        return world.lost_view(iid, session)

    @app.post("/api/lost/{iid}/stop", status_code=201)
    def lost_stop(iid: str, body: StopIn):
        return world.lost_stop(iid, _body(body))

    @app.post("/api/lost/{iid}/end", status_code=201)
    def lost_end(iid: str, body: EndIn, response: Response):
        out = world.lost_end(iid, _body(body))
        if not out["commit"]:
            response.status_code = 200                  # nothing to keep: no stops yet
        return out

    # ── homes and loans (spec 034) ──────────────────────────────────────────
    @app.post("/api/put-back", status_code=201)
    def put_back(body: PutBackIn | None = None):
        return world.put_back(_body(body) if body else {})

    @app.get("/api/loans")
    def loans(open: bool = False):       # noqa: A002 — the query flag's name
        return world.loan_views(open_only=open)

    @app.post("/api/loans", status_code=201)
    def lend(body: LoanIn):
        return world.lend(_body(body))

    @app.post("/api/loans/{loan_id}/return", status_code=201)
    def return_loan(loan_id: str, body: LoanReturnIn | None = None):
        return world.return_loan(loan_id, _body(body) if body else {})

    # ── search ──────────────────────────────────────────────────────────────
    @app.get("/api/search")
    def do_search(q: str = "", limit: int = 8):
        return world.search(q, max(1, min(limit, 50)))

    # ── contents and value report (spec 039) ────────────────────────────────
    @app.get("/api/report/contents")
    def contents_report(as_of: str | None = None, by: str = "room"):
        return world.contents_report(as_of, by)

    @app.get("/api/report/contents.csv")
    def contents_csv(as_of: str | None = None):
        text = world.contents_csv(as_of)
        name = f"lastseen-contents-{as_of or now().astimezone().date().isoformat()}.csv"
        return Response(text, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    # ── floor plan (spec 014) ───────────────────────────────────────────────
    @app.get("/api/plan")
    def get_plan(item: str | None = None):
        return world.plan(item)

    @app.get("/api/plan/lost")
    def lost_places(days: int | None = None):
        return world.lost_places(days)

    @app.put("/api/plan")
    def put_plan(body: PlanIn):
        return world.save_plan(body.places)

    @app.post("/api/plan/places", status_code=201)
    def add_plan_places(body: PlanPlacesIn):
        return world.add_places(body.label, body.places)

    # ── usage (spec 016) ────────────────────────────────────────────────────
    @app.post("/api/uses", status_code=201)
    def uses(body: UsesIn):
        return world.record_uses(_body(body))

    @app.delete("/api/uses/{uid}")
    def undo_use(uid: str):
        return world.retract_use(uid)

    @app.get("/api/today")
    def today(date: str | None = None):
        return world.today(date)

    @app.get("/api/usage")
    def usage(period: str = "week", date: str | None = None, category: str | None = None):
        return world.usage(period, date, category)

    @app.get("/api/items/{iid}/usage")
    def item_usage(iid: str, days: int = 91):
        return world.item_usage(iid, days)

    @app.post("/api/quick")
    def quick(body: QuickIn):
        return world.quick(body.text, body.apply, choices=body.choices)

    # ── wardrobe (spec 017) ─────────────────────────────────────────────────
    @app.get("/api/wardrobe")
    def wardrobe(period: str = "month", date: str | None = None):
        return world.wardrobe(period, date)

    @app.get("/api/wardrobe/suggest")
    def suggest_outfits(occasion: str | None = None, date: str | None = None, n: int = 3):
        return world.suggest_outfits(occasion, date, max(1, min(n, 6)))

    @app.post("/api/wardrobe/wear", status_code=201)
    def wear(body: WearIn):
        return world.wear_items(_body(body))

    @app.post("/api/laundry", status_code=201)
    def laundry(body: WashIn):
        return world.record_washes(_body(body))

    @app.get("/api/outfits")
    def outfits():
        return world.list_outfits()

    @app.post("/api/outfits", status_code=201)
    def create_outfit(body: OutfitIn):
        return world.create_outfit(_body(body))

    @app.patch("/api/outfits/{oid}")
    def update_outfit(oid: str, body: OutfitPatch):
        return world.update_outfit(oid, _patch(body))

    @app.delete("/api/outfits/{oid}", status_code=204)
    def archive_outfit(oid: str):
        world.archive_outfit(oid)
        return Response(status_code=204)

    @app.post("/api/outfits/{oid}/wear", status_code=201)
    def wear_outfit(oid: str, body: WearIn | None = None):
        return world.wear_outfit(oid, _body(body) if body else {})

    # ── checklists (spec 018) ───────────────────────────────────────────────
    @app.get("/api/lists")
    def lists():
        return world.all_lists()

    @app.post("/api/lists", status_code=201)
    def create_list(body: ListIn):
        return world.create_list(_body(body))

    @app.get("/api/lists/{lid}")
    def get_list(lid: str):
        return world.list_view(lid)

    @app.patch("/api/lists/{lid}")
    def update_list(lid: str, body: ListPatch):
        return world.update_list(lid, _patch(body))

    @app.delete("/api/lists/{lid}", status_code=204)
    def delete_list(lid: str):
        world.delete_list(lid)
        return Response(status_code=204)

    @app.post("/api/lists/{lid}/pack", status_code=201)
    def pack(lid: str, body: PackIn | None = None, all: bool = False):     # noqa: A002 — the query flag's name
        return world.pack(lid, _body(body) if body else {}, everything=all)

    @app.post("/api/lists/{lid}/unpack", status_code=201)
    def unpack(lid: str, body: UnpackIn):
        return world.unpack(lid, _body(body))

    # ── place view (spec 023) ────────────────────────────────────────────────
    @app.get("/api/places/{lid}/view")
    def place_view(lid: str):
        return world.place_view(lid)

    @app.post("/api/places/{lid}/confirm")
    def confirm_place(lid: str, body: ConfirmIn):
        return world.confirm_place(lid, _body(body))

    # ── the digital closet (spec 053) ────────────────────────────────────────
    @app.get("/api/closet/status")
    def closet_status():
        return world.closet_status()

    @app.post("/api/closet/digitise", status_code=201)
    def closet_digitise(file: UploadFile = File(...), collection: str | None = None):
        # A plain `def`: the models take a moment, and FastAPI runs this off the event loop.
        return world.digitise(file.file.read(MAX_BYTES + 1), collection)

    @app.post("/api/closet/items", status_code=201)
    def closet_add(body: GarmentsIn):
        return world.add_garments({"items": [i.model_dump() for i in body.items], "location": body.location,
                                   "collection": body.collection})

    @app.get("/api/collections")
    def collections():
        return world.collections()

    @app.get("/api/collections/{cid}")
    def collection(cid: str, period: str = "30d", date: str | None = None):
        return world.collection(cid, period, date)

    @app.post("/api/collections")
    def set_collections(body: CollectionsIn):
        return world.set_collections(body.items)

    @app.get("/api/closet/tag/{tag}")
    def closet_tag(tag: str):
        return world.garment_by_tag(tag)

    @app.post("/api/items/{iid}/pictures", status_code=201)
    def add_version(iid: str, body: VersionIn):
        return world.add_version(iid, body.model_dump())

    @app.post("/api/items/{iid}/pictures/{sha}/show")
    def show_version(iid: str, sha: str):
        return world.show_version(iid, sha)

    @app.delete("/api/items/{iid}/pictures/{sha}")
    def remove_version(iid: str, sha: str):
        return world.remove_version(iid, sha)

    # ── shop-style pictures, by way of your own AI app (spec 066) ────────────
    @app.get("/api/studio")
    def studio_home():
        return world.studio_home()

    @app.post("/api/studio/packs", status_code=201)
    def studio_pack(body: StudioPackIn):
        return world.studio_pack(body.model_dump())

    @app.get("/api/studio/packs")
    def studio_run(run: str):
        return world.studio_run(run)

    @app.get("/api/studio/packs/{pid}/files/{n}")
    def studio_file(pid: str, n: int):
        name, data = world.studio_file(pid, n)
        return Response(data, media_type="image/jpeg", headers={"Content-Disposition": f'inline; filename="{name}"', "Cache-Control": "no-store"})

    @app.get("/api/studio/packs/{pid}/zip")
    def studio_zip(pid: str):
        return Response(world.studio_zip(pid), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="lastseen-{pid}.zip"', "Cache-Control": "no-store"})

    @app.post("/api/studio/results", status_code=201)
    def studio_results(file: UploadFile = File(...), pack: str | None = None, drawn: bool = False):
        return world.studio_results(file.file.read(MAX_ZIP + 1), file.filename or "", pack, drawn)

    # ── the real product (spec 067) ─────────────────────────────────────────
    @app.post("/api/products/words")
    def product_words(body: ProductWordsIn):
        return world.product_words(body.model_dump())

    @app.post("/api/products/read")
    def product_read(body: ProductAnswerIn):
        return world.product_read(body.model_dump())

    @app.post("/api/products/accept", status_code=201)
    def product_accept(body: ProductRowsIn):
        return world.product_accept(body.model_dump())

    @app.post("/api/studio/drawings")
    def studio_drawings(body: DrawingsIn):
        return world.studio_drawings(body.code, body.pack)

    @app.post("/api/studio/accept", status_code=201)
    def studio_accept(body: KeepIn):
        return world.studio_accept(body.model_dump())

    @app.post("/api/studio/show")
    def studio_show(body: ShowIn):
        return world.studio_show(body.model_dump())

    # ── photos ──────────────────────────────────────────────────────────────
    @app.post("/api/photos", status_code=201)
    def upload_photo(file: UploadFile = File(...)):
        try:
            info = store_photo(world.blobs, file.file.read(MAX_BYTES + 1))
        except PhotoError as exc:
            raise DomainError(exc.status, exc.code, exc.detail) from exc
        return info | {"url": f"/api/photos/{info['sha']}"}

    @app.get("/api/photos/{sha}")
    def get_photo(sha: str):
        path = find_blob(world.blobs, sha)
        if not path:
            raise DomainError(404, "not_found", "No such photo.")
        return FileResponse(path, media_type=SUFFIXES[path.suffix],
                            headers={"Cache-Control": "private, max-age=31536000, immutable"})

    # ── admin ───────────────────────────────────────────────────────────────
    @app.post("/api/admin/rebuild")
    def rebuild():
        return world.rebuild()

    @app.post("/api/admin/seed", status_code=201)
    def seed():
        return seed_module.seed(world, rhythm=True)

    # ── personal AI agent bridge (spec 052) ─────────────────────────────────
    @app.get("/api/agent/tools")
    def agent_tools_list():
        return {"tools": agent_tools.AGENT_TOOLS}

    @app.get("/api/agent/briefing")
    def agent_briefing():
        return agent_tools.agent_briefing(world)

    @app.post("/api/agent/call")
    def agent_call(body: AgentCallIn):
        args = dict(body.arguments)
        if body.tool == "apply_inventory_action" and "client_name" not in args:
            args["client_name"] = body.client
        return agent_tools.execute_tool(world, body.tool, args, via_prefix="agent")

    # ── the built dashboard, if present ─────────────────────────────────────
    dist = Path(web_dist or Path(__file__).resolve().parents[2] / "web" / "dist")
    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")

        @app.middleware("http")
        async def revalidate_the_page(request: Request, call_next):
            """index.html names the hashed bundles, so it must never be cached, or a browser keeps
            running yesterday's dashboard. The hashed files under /assets can be cached forever."""
            response = await call_next(request)
            path = request.url.path
            if not path.startswith(("/api/", "/assets/")):
                response.headers["Cache-Control"] = "no-cache"
            elif path.startswith("/assets/"):
                response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return response

    return app
