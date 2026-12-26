"""Wardrobe (spec 017): garments, outfits, wear counts, laundry and outfit suggestions.

A garment is any item in the Clothing category tree. Wearing is a use (spec 016) with source
"worn" or "outfit", so the wardrobe and the usage tracker share one log. Outfits live in
`outfits.yaml`, and washes in `laundry/YYYY/MM/DD.jsonl`.

Each category can say which outfit slot it fills (top, bottom, outer, shoes, extra) and how many
wears it takes before a wash (`wash_after_wears`, 0 = never), inherited down the tree.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from .closet import garment_tag
from .errors import DomainError
from .savegate import saves
from .usage import _day, names_line, streak, window
from .util import iso, new_id, now, parse_dt, parse_when, slugify

NOT_WORN_DAYS = 60
MAX_OUTFIT_ITEMS = 12


def season_of(d: date) -> str:
    """Meteorological seasons, northern hemisphere."""
    return {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
            6: "summer", 7: "summer", 8: "summer"}.get(d.month, "autumn")


def laundry_state(wears_since_wash: int, limit: int | None) -> str:
    if not limit:
        return "n/a"
    if wears_since_wash == 0:
        return "clean"
    return "needs_wash" if wears_since_wash >= limit else "worn"


class WardrobeMixin:
    # ══ outfits ═════════════════════════════════════════════════════════════
    def _outfit(self, oid: str) -> dict:
        if oid not in self.outfits or self.outfits[oid].get("archived"):
            raise DomainError(404, "not_found", f"No outfit called '{oid}'.")
        return self.outfits[oid]

    def _outfit_fields(self, data: dict, base: dict) -> dict:
        out = dict(base)
        if "name" in data:
            out["name"] = " ".join(str(data["name"] or "").split())
        if not 1 <= len(out.get("name") or "") <= 60:
            raise DomainError(422, "validation_error", "Outfit names are 1–60 characters.")
        if "items" in data:
            if not isinstance(data["items"] or [], list):
                raise DomainError(422, "validation_error", "items is a list of item ids.", field="items")
            ids = list(dict.fromkeys(data["items"] or []))
            if not 1 <= len(ids) <= MAX_OUTFIT_ITEMS:
                raise DomainError(422, "validation_error", f"An outfit has 1–{MAX_OUTFIT_ITEMS} items.")
            for iid in ids:
                self._item(iid)
            out["items"] = ids
        for key in ("occasion", "notes"):
            if key in data:
                out[key] = " ".join(str(data[key] or "").split())[:80]
        if "seasons" in data:
            if not isinstance(data["seasons"] or [], list):
                raise DomainError(422, "validation_error", "seasons is a list like [\"summer\"].", field="seasons")
            seasons = [s for s in ("spring", "summer", "autumn", "winter") if s in (data["seasons"] or [])]
            out["seasons"] = seasons
        return out

    @saves
    def create_outfit(self, data: dict, when: datetime | None = None) -> dict:
        base = {"id": "", "name": "", "items": [], "occasion": "", "seasons": [], "notes": "",
                "created_at": iso(when or now()), "archived": False}
        if "items" not in data:
            raise DomainError(422, "validation_error", "An outfit needs items.")
        doc = self._outfit_fields(data, base)

        def change(docs):                       # inside the save gate (B-02)
            doc["id"] = self._unique(slugify(doc["name"], "outfit"), {d["id"] for d in docs})
            return docs + [doc], doc

        commit, _ = self._mutate_list("outfits", change,
                                      f"outfit: add {doc['name']} ({len(doc['items'])} items)", when)
        return self.outfit_view(doc["id"]) | {"commit": commit}

    @saves
    def update_outfit(self, oid: str, patch: dict) -> dict:
        def change(docs):
            doc = self._outfit_fields(patch, self._outfit(oid))
            return [doc if o["id"] == oid else o for o in docs], doc

        commit, _ = self._mutate_list("outfits", change, lambda d: f"outfit: edit {d['name']}")
        return self.outfit_view(oid) | {"commit": commit}

    @saves
    def archive_outfit(self, oid: str) -> None:
        def change(docs):
            doc = self._outfit(oid) | {"archived": True}
            return [doc if o["id"] == oid else o for o in docs], doc

        self._mutate_list("outfits", change, lambda d: f"outfit: archive {d['name']}")

    @saves
    def wear_outfit(self, oid: str, data: dict, when: datetime | None = None) -> dict:
        doc = self._outfit(oid)
        live = [i for i in doc["items"] if (self.store.item(i) or {}).get("archived") is False]
        if not live:
            raise DomainError(409, "outfit_empty", "Every item in this outfit is archived.")
        return self.record_uses({"items": live, "used_at": data.get("worn_at"), "source": "outfit",
                                 "outfit": oid, "note": data.get("note"),
                                 "message": f"wore: {doc['name']} ({len(live)} items)"}, when)

    @saves
    def wear_items(self, data: dict, when: datetime | None = None) -> dict:
        return self.record_uses({"items": data.get("items"), "used_at": data.get("worn_at"),
                                 "source": "worn", "note": data.get("note")}, when, verb="wore")

    def outfit_view(self, oid: str) -> dict:
        doc = self.outfits[oid]
        wears = [u for u in self.store.uses() if u.get("outfit") == oid]
        days = sorted({u["day"] for u in wears})
        items = [self._lite(d) for d in (self.store.item(i) for i in doc["items"]) if d]
        return doc | {"items_detail": items, "wears": len(days),
                      "last_worn": days[-1] if days else None}

    def list_outfits(self) -> list[dict]:
        out = [self.outfit_view(o) for o, doc in self.outfits.items() if not doc.get("archived")]
        return sorted(out, key=lambda o: (o["last_worn"] or "", o["name"]), reverse=True)

    # ══ laundry ═════════════════════════════════════════════════════════════
    @saves
    def record_washes(self, data: dict, when: datetime | None = None) -> dict:
        ids = list(dict.fromkeys(data.get("items") or []))
        if not ids:
            raise DomainError(422, "validation_error", "Choose at least one item.")
        items = [self._item(i) for i in ids]
        recorded = when or now()
        washed_at = parse_when(data["washed_at"], "washed_at") if data.get("washed_at") else recorded
        if washed_at > recorded + timedelta(minutes=5):
            raise DomainError(422, "validation_error", "washed_at can't be in the future.")
        recs = [{"id": new_id("w", washed_at), "item": it["id"], "washed_at": iso(washed_at),
                 "recorded_at": iso(recorded)} for it in items]
        with self.repo.transaction(f"washed: {names_line([i['name'] for i in items])}", when) as tx:
            tx.append_jsonl(f"laundry/{washed_at.astimezone():%Y/%m/%d}.jsonl", recs)
        self.store.add_washes(recs, tx.sha)
        return {"count": len(recs), "commit": tx.sha}

    # ══ read model ══════════════════════════════════════════════════════════
    def garments(self) -> list[dict]:
        return [i for i in self.store.items() if self.is_garment(i["category"])]

    def wardrobe(self, period: str = "30d", day: str | None = None) -> dict:
        anchor = _day(day)
        start, end = window(period, anchor)
        garments = self.garments()
        uses: dict[str, list[dict]] = defaultdict(list)
        for u in self.store.uses():
            uses[u["item"]].append(u)
        last_wash: dict[str, str] = {}
        for w in self.store.washes():
            last_wash[w["item"]] = w["washed_at"]

        rows = []
        for g in garments:
            us = uses.get(g["id"], [])
            worn_days = sorted({u["day"] for u in us})
            in_period = sum(1 for u in us if start.isoformat() <= u["day"] <= end.isoformat())
            since = last_wash.get(g["id"])
            since_wash = sum(1 for u in us if not since or parse_dt(u["used_at"]) > parse_dt(since))
            eff = self.effective(g["category"])
            limit = eff["wash_after_wears"]
            price = (g.get("purchase") or {}).get("price")
            last = worn_days[-1] if worn_days else None
            rows.append({
                "item": self._lite(g), "tag": garment_tag(g["id"]), "slot": eff["slot"], "wardrobe": g.get("wardrobe"),
                "purchase": g.get("purchase"), "wears_period": in_period, "wears_total": len(us),
                "last_worn": last,
                "days_since_worn": (anchor - date.fromisoformat(last)).days if last else None,
                "cost_per_wear": round(price / len(us), 2) if price and us else None,
                "laundry": {"state": laundry_state(since_wash, limit), "wears_since_wash": since_wash,
                            "limit": limit or None, "last_washed": since},
            })
        rows.sort(key=lambda r: (r["item"]["category_path"], r["item"]["name"].lower()))

        worn = [r for r in rows if r["wears_period"]]
        by_cat: dict[str, dict] = {}
        for r in rows:
            cid = r["item"]["category"]
            entry = by_cat.setdefault(cid, {"id": cid, "name": self.categories[cid]["name"],
                                            "garments": 0, "wears_period": 0})
            entry["garments"] += 1
            entry["wears_period"] += r["wears_period"]
        value: Counter[str] = Counter()
        for r in rows:
            if (r["purchase"] or {}).get("price"):
                value[r["purchase"]["currency"]] += r["purchase"]["price"]
        # Days in a row with a wear or an outfit logged (spec 032), ending today, or yesterday before today's.
        worn_days = {u["day"] for us in uses.values() for u in us if u.get("source") in ("worn", "outfit")}
        return {
            "period": period, "from": start.isoformat(), "to": end.isoformat(),
            "season": season_of(anchor), "garments": rows, "wear_streak": streak(worn_days, anchor),
            "totals": {"garments": len(rows), "worn_in_period": len(worn),
                       "rotation": round(len(worn) / len(rows), 3) if rows else 0.0,
                       "wears_period": sum(r["wears_period"] for r in rows),
                       "value": {c: round(v, 2) for c, v in value.items()}},
            "by_category": sorted(by_cat.values(), key=lambda c: -c["garments"]),
            "most_worn": sorted(worn, key=lambda r: -r["wears_period"])[:5],
            "not_worn": sorted((r for r in rows if r["days_since_worn"] is None
                                or r["days_since_worn"] >= NOT_WORN_DAYS),
                               key=lambda r: -(r["days_since_worn"] if r["days_since_worn"] is not None
                                               else 10_000))[:20],
            "not_worn_days": NOT_WORN_DAYS,
            "laundry": {"needs_wash": [r for r in rows if r["laundry"]["state"] == "needs_wash"],
                        "worn": [r for r in rows if r["laundry"]["state"] == "worn"]},
            "outfits": self.list_outfits(),
        }

    def suggest_outfits(self, occasion: str | None = None, day: str | None = None, n: int = 3) -> dict:
        """Deterministic suggestions: saved outfits that are clean and in season first, then new
        combinations of the least recently worn clean pieces, one per slot (SC-017-09)."""
        anchor = _day(day)
        season = season_of(anchor)
        occasion = (occasion or "").strip().lower() or None
        view = {r["item"]["id"]: r for r in self.wardrobe("30d", anchor.isoformat())["garments"]}

        def fits(r: dict) -> bool:
            wd = r["wardrobe"] or {}
            if r["laundry"]["state"] == "needs_wash":
                return False
            if wd.get("seasons") and season not in wd["seasons"]:
                return False
            return not (occasion and wd.get("occasions") and occasion not in wd["occasions"])

        out = []
        for o in self.list_outfits():
            rows = [view.get(i) for i in o["items"]]
            if all(r and fits(r) for r in rows) and (not o.get("seasons") or season in o["seasons"]) \
                    and (not occasion or not o.get("occasion") or o["occasion"].lower() == occasion):
                ago = (anchor - date.fromisoformat(o["last_worn"])).days if o["last_worn"] else None
                when_txt = ("not worn yet" if ago is None else "last worn today" if ago <= 0
                            else "last worn yesterday" if ago == 1 else f"last worn {ago} days ago")
                out.append({"kind": "saved", "outfit": {"id": o["id"], "name": o["name"]},
                            "items": [r["item"] for r in rows], "reason": f"Clean and in season, {when_txt}"})
            if len(out) >= max(1, n - 1):
                break

        slots: dict[str, list[dict]] = defaultdict(list)
        for r in view.values():
            if r["slot"] and fits(r):
                slots[r["slot"]].append(r)
        for rows in slots.values():
            rows.sort(key=lambda r: (r["last_worn"] or "", r["item"]["name"]))

        def occasions(r: dict) -> set[str]:
            return set((r["wardrobe"] or {}).get("occasions") or [])

        def compatible(r: dict, chosen: list[dict]) -> bool:
            mine = occasions(r)
            return all(not mine or not occasions(c) or mine & occasions(c) for c in chosen)

        extra = ["shoes"] + (["outer"] if season in ("autumn", "winter") else [])
        used: set[str] = set()
        for top in slots["top"]:
            if len(out) >= n:
                break
            if top["item"]["id"] in used:
                continue
            picks = [top]
            for slot in ["bottom", *extra]:
                choice = next((r for r in slots[slot] if r["item"]["id"] not in used
                               and compatible(r, picks)), None)
                if choice:
                    picks.append(choice)
                elif slot == "bottom":
                    break
            if len(picks) < 2 or picks[1]["slot"] != "bottom":
                continue
            used |= {p["item"]["id"] for p in picks}
            out.append({"kind": "new", "outfit": None, "items": [p["item"] for p in picks],
                        "reason": f"Least recently worn clean pieces for {season}"})
        return {"season": season, "occasion": occasion, "suggestions": out[:n]}
