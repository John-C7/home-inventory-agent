"""Usage tracker (spec 016): what you used or wore, and when.

Uses are an append-only log in the world repo, `uses/YYYY/MM/DD.jsonl`, one commit per action
("used: Steve Madden watch, AirPods Pro"). Undo never rewrites history: it appends a retraction
record `{"id": "x_…", "retracts": "u_…"}` to the same day's file, and the projection nets it out.
Days are the machine's local calendar days.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from .errors import DomainError
from .util import iso, local_day, new_id, now, parse_dt, parse_when

USE_SOURCES = {"click", "typed", "worn", "outfit"}
IDLE_DAYS = 30
HABIT_DAYS = 28


def _day(value: str | None) -> date:
    if not value:
        return now().date()
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise DomainError(422, "validation_error", "Dates are YYYY-MM-DD.") from None


def window(period: str, anchor: date) -> tuple[date, date]:
    """Monday–Sunday for a week, the calendar month for a month, a single day, or the rolling
    7 or 30 days ending on the anchor."""
    if period == "day":
        return anchor, anchor
    if period in ("7d", "30d"):
        return anchor - timedelta(days=int(period[:-1]) - 1), anchor
    if period == "week":
        start = anchor - timedelta(days=anchor.weekday())
        return start, start + timedelta(days=6)
    if period == "month":
        start = anchor.replace(day=1)
        nxt = (start.replace(year=start.year + 1, month=1) if start.month == 12
               else start.replace(month=start.month + 1))
        return start, nxt - timedelta(days=1)
    raise DomainError(422, "validation_error", "period is day, week, month, 7d or 30d.")


def streak(days_used: set[str], today: date) -> int:
    """Consecutive days with a use, ending today (or yesterday, if today has none yet)."""
    d = today if today.isoformat() in days_used else today - timedelta(days=1)
    n = 0
    while d.isoformat() in days_used:
        n += 1
        d -= timedelta(days=1)
    return n


def names_line(names: list[str], limit: int = 3) -> str:
    more = f" +{len(names) - limit} more" if len(names) > limit else ""
    return ", ".join(names[:limit]) + more


class UsageMixin:
    # ══ writing ═════════════════════════════════════════════════════════════
    def record_uses(self, data: dict, when: datetime | None = None, verb: str = "used") -> dict:
        ids = list(dict.fromkeys(data.get("items") or []))
        if not ids:
            raise DomainError(422, "validation_error", "Choose at least one item.")
        if len(ids) > 50:
            raise DomainError(422, "validation_error", "Log at most 50 items at once.")
        items = [self._item(i) for i in ids]
        source = data.get("source") or "click"
        if source not in USE_SOURCES:
            raise DomainError(422, "validation_error", f"source must be one of {sorted(USE_SOURCES)}.")
        recorded = when or now()
        used_at = parse_when(data["used_at"], "used_at") if data.get("used_at") else recorded
        if used_at > recorded + timedelta(minutes=5):
            raise DomainError(422, "validation_error", "used_at can't be in the future.")
        outfit = data.get("outfit") or None
        recs = [{"id": new_id("u", used_at), "item": it["id"], "used_at": iso(used_at),
                 "recorded_at": iso(recorded), "source": source, "outfit": outfit,
                 "note": " ".join(str(data.get("note") or "").split())} for it in items]
        message = data.get("message") or f"{verb}: {names_line([it['name'] for it in items])}"
        with self._lock:
            with self.repo.transaction(message, when) as tx:
                tx.append_jsonl(f"uses/{used_at.astimezone():%Y/%m/%d}.jsonl", recs)
            self.store.add_uses(recs, tx.sha)
        return {"count": len(recs), "uses": [r | {"commit": tx.sha} for r in recs], "commit": tx.sha}

    def retract_use(self, use_id: str, when: datetime | None = None) -> dict:
        with self._lock:                        # checked under the lock: two undos can't both land (B-01)
            rec = self.store.use(use_id)
            if not rec:
                raise DomainError(404, "not_found", f"No use called '{use_id}'.")
            if rec["retracted"]:
                raise DomainError(409, "already_undone", "That use was already undone.")
            recorded = when or now()
            rx = {"id": new_id("x", recorded), "retracts": use_id, "recorded_at": iso(recorded)}
            item = self.store.item(rec["item"]) or {"name": rec["item"]}
            with self.repo.transaction(f"undo use: {item['name']}", when) as tx:
                tx.append_jsonl(f"uses/{parse_dt(rec['used_at']).astimezone():%Y/%m/%d}.jsonl", [rx])
            self.store.add_retractions([("uses", rx)], tx.sha, [], tx.sha)
        return {"retracted": use_id, "commit": tx.sha}

    # ══ reading ═════════════════════════════════════════════════════════════
    def _lite(self, doc: dict) -> dict:
        last = doc.get("last_seen")
        return {"id": doc["id"], "name": doc["name"], "brand": doc.get("brand") or "",
                "category": doc["category"], "category_path": self.category_path(doc["category"]),
                "color": doc.get("color") or "", "photo": doc.get("photo"),
                "picture": (doc.get("wardrobe") or {}).get("picture"),
                "garment": self.is_garment(doc["category"]),
                "location": self.location_view(last["location"]) if last else None}

    def today(self, day: str | None = None) -> dict:
        d = _day(day)
        uses = self.store.uses(day_from=d.isoformat(), day_to=d.isoformat())
        by_item: dict[str, list[dict]] = defaultdict(list)
        for u in uses:
            by_item[u["item"]].append(u)
        items = {i["id"]: i for i in self.store.items()}
        used = [{"item": self._lite(items[i]), "count": len(us),
                 "uses": [{"id": u["id"], "used_at": u["used_at"], "source": u["source"],
                           "outfit": u.get("outfit")} for u in us]}
                for i, us in by_item.items() if i in items]
        used.sort(key=lambda row: row["uses"][-1]["used_at"], reverse=True)

        # Habit: uses in the last four weeks, same weekday counts double.
        since = (d - timedelta(days=HABIT_DAYS)).isoformat()
        habit: Counter[str] = Counter()
        for u in self.store.uses(day_from=since, day_to=(d - timedelta(days=1)).isoformat()):
            habit[u["item"]] += 2 if date.fromisoformat(u["day"]).weekday() == d.weekday() else 1
        suggestions = [self._lite(items[i]) | {"habit": n} for i, n in habit.most_common()
                       if i in items and i not in by_item][:12]
        worn = sorted({u["outfit"] for u in uses if u.get("outfit")})
        return {"date": d.isoformat(), "used": used, "suggestions": suggestions,
                "outfits": [self.outfits[o] | {"id": o} for o in worn if o in self.outfits],
                "total": len(uses)}

    def usage(self, period: str = "week", day: str | None = None, category: str | None = None) -> dict:
        start, end = window(period, _day(day))
        days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
        index = {dd: i for i, dd in enumerate(days)}
        items = {i["id"]: i for i in self.store.items()
                 if not category or category in self.category_ancestors(i["category"])}
        per_item: dict[str, list[int]] = defaultdict(lambda: [0] * len(days))
        for u in self.store.uses(day_from=days[0], day_to=days[-1]):
            if u["item"] in items:
                per_item[u["item"]][index[u["day"]]] += 1
        last_used = self._last_used()
        rows = [{"item": self._lite(items[i]), "per_day": counts, "count": sum(counts),
                 "days_used": sum(1 for c in counts if c), "last_used": last_used.get(i)}
                for i, counts in per_item.items()]
        rows.sort(key=lambda r: (-r["count"], r["item"]["name"].lower()))

        by_cat: Counter[str] = Counter()
        for r in rows:
            top = self.category_ancestors(r["item"]["category"])[-1]
            by_cat[top] += r["count"]
        totals = [sum(r["per_day"][k] for r in rows) for k in range(len(days))]

        cutoff = (_day(day) - timedelta(days=IDLE_DAYS)).isoformat()
        idle = [self._lite(doc) | {"last_used": last_used.get(i)} for i, doc in items.items()
                if (last_used.get(i) or "")[:10] < cutoff]
        idle.sort(key=lambda x: (x["last_used"] or "", x["name"].lower()))
        return {"period": period, "from": days[0], "to": days[-1], "days": days, "per_day": totals,
                "total": sum(totals), "active_days": sum(1 for t in totals if t), "items": rows,
                "by_category": [{"id": c, "name": self.categories[c]["name"], "count": n}
                                for c, n in by_cat.most_common()],
                "idle": idle[:30], "idle_days": IDLE_DAYS}

    def item_usage(self, iid: str, days: int = 91) -> dict:
        doc = self._item(iid, allow_archived=True)
        days = max(7, min(days, 366))
        today = now().date()
        start = today - timedelta(days=days - 1)
        all_uses = self.store.uses(item=iid)
        counts = Counter(u["day"] for u in all_uses)
        calendar = [{"date": (start + timedelta(days=i)).isoformat(),
                     "count": counts.get((start + timedelta(days=i)).isoformat(), 0)} for i in range(days)]
        in_window = sum(c["count"] for c in calendar)
        price = (doc.get("purchase") or {}).get("price")
        return {
            "item": iid, "total": len(all_uses), "days_used": len(counts), "window_days": days,
            "in_window": in_window, "per_week": round(in_window / (days / 7), 2),
            "last_used": all_uses[-1]["used_at"] if all_uses else None,
            "streak": streak(set(counts), today), "calendar": calendar,
            "cost_per_use": round(price / len(all_uses), 2) if price and all_uses else None,
            "currency": (doc.get("purchase") or {}).get("currency"),
            "recent": [{"id": u["id"], "used_at": u["used_at"], "source": u["source"],
                        "outfit": u.get("outfit"), "commit": u["commit"]} for u in reversed(all_uses[-10:])],
        }

    def _last_used(self) -> dict[str, str]:
        last: dict[str, str] = {}
        for u in self.store.uses():
            last[u["item"]] = u["used_at"]
        return last

    def uses_by_day(self, iid: str) -> Counter:
        return Counter(u["day"] for u in self.store.uses(item=iid))


__all__ = ["UsageMixin", "window", "streak", "local_day"]
