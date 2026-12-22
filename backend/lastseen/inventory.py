"""Home inventory extensions (spec 051, ADR-0021): containers, stock, warranties, and proactive reminders."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from .errors import DomainError
from .util import iso, now, parse_dt

CONDITIONS = ("new", "good", "fair", "needs_repair")
MAX_CONTAINER_DEPTH = 5


def validate_inventory(value) -> dict | None:
    """Validate optional `inventory` metadata: quantity, min_quantity, unit, check_every_days, condition."""
    if not value:
        return None
    if not isinstance(value, dict):
        raise DomainError(422, "validation_error", "inventory must be an object.")
    out: dict = {}
    for key in ("quantity", "min_quantity"):
        raw = value.get(key)
        if raw is None or raw == "":
            continue
        if isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw <= 100_000:
            raise DomainError(422, "validation_error", f"inventory.{key} must be a whole number from 0 to 100,000.")
        out[key] = raw
    unit = " ".join(str(value.get("unit") or "").split())[:20]
    if unit:
        out["unit"] = unit
    check = value.get("check_every_days")
    if check not in (None, ""):
        if isinstance(check, bool) or not isinstance(check, int) or not 1 <= check <= 3650:
            raise DomainError(422, "validation_error", "inventory.check_every_days must be 1 to 3650 days.")
        out["check_every_days"] = check
    cond = value.get("condition")
    if cond not in (None, ""):
        if cond not in CONDITIONS:
            raise DomainError(422, "validation_error", f"inventory.condition must be one of {', '.join(CONDITIONS)}.")
        out["condition"] = cond
    return out or None


class InventoryMixin:
    # ══ containers (spec 051, ADR-0021) ════════════════════════════════════
    def _container_value(self, cid, item_id: str | None = None) -> str | None:
        if cid is None or cid == "":
            return None
        if not isinstance(cid, str):
            raise DomainError(422, "validation_error", "container must be an item id.", field="container")
        target = self.store.item(cid)
        if not target or target.get("archived"):
            raise DomainError(422, "unknown_container", f"No container called '{cid}'.", field="container")
        if not target.get("is_container"):
            raise DomainError(422, "not_a_container",
                              f"'{target['name']}' is not marked as a container.", field="container")
        if item_id and cid == item_id:
            raise DomainError(422, "cycle", "An item cannot be placed inside itself.", field="container")
        # Walk up container chain to block cycles and excessive nesting
        cur: str | None = cid
        seen: set[str] = set()
        depth = 0
        while cur:
            if item_id and cur == item_id:
                raise DomainError(422, "cycle", "That would create a container loop.", field="container")
            if cur in seen:
                raise DomainError(422, "cycle", "Container nesting loop detected.", field="container")
            seen.add(cur)
            depth += 1
            if depth > MAX_CONTAINER_DEPTH:
                raise DomainError(422, "too_deep", f"Containers can be nested at most {MAX_CONTAINER_DEPTH} levels deep.",
                                  field="container")
            parent_doc = self.store.item(cur)
            cur = parent_doc.get("container") if parent_doc else None
        return cid

    def _direct_contents(self, container_id: str) -> list[dict]:
        return sorted(
            [d for d in self.store.items() if d.get("container") == container_id],
            key=lambda d: (d["name"].lower(), d["id"]),
        )

    def _contained_descendants(self, container_id: str) -> list[dict]:
        """All live items nested inside `container_id` (excluding items independently out on loan)."""
        all_items = self.store.items()
        by_parent: dict[str, list[dict]] = {}
        for d in all_items:
            cid = d.get("container")
            if cid:
                by_parent.setdefault(cid, []).append(d)
        open_loans = self.store.open_loans_by_item()
        found: list[dict] = []
        seen: set[str] = {container_id}
        stack = list(by_parent.get(container_id, []))
        while stack:
            cur = stack.pop(0)
            if cur["id"] in seen:
                continue
            seen.add(cur["id"])
            if cur["id"] in open_loans:
                continue
            found.append(cur)
            stack.extend(by_parent.get(cur["id"], []))
        return found

    def _ensure_container_empty(self, iid: str, action: str = "change") -> None:
        kids = self._direct_contents(iid)
        if kids:
            names = ", ".join(k["name"] for k in kids[:3]) + (f" and {len(kids) - 3} more" if len(kids) > 3 else "")
            raise DomainError(
                409, "container_not_empty",
                f"Cannot {action}: this container still holds {names}. Take them out first.",
                contents=len(kids),
            )

    def container_items(self, cid: str, data: dict, when: datetime | None = None) -> dict:
        """Pack items into or remove items from a container in one atomic commit."""
        action = data.get("action") or "put"
        if action not in ("put", "remove"):
            raise DomainError(422, "validation_error", "action must be 'put' or 'remove'.")
        ids = list(dict.fromkeys(data.get("items") or []))
        if not ids:
            raise DomainError(422, "validation_error", "Choose at least one item.", field="items")
        with self._lock:
            box = self._item(cid)
            if not box.get("is_container"):
                raise DomainError(422, "not_a_container", f"'{box['name']}' is not a container.")
            docs = [self._item(iid) for iid in ids]
            if action == "put":
                for d in docs:
                    self._container_value(cid, d["id"])
                box_loc = (box.get("last_seen") or {}).get("location")
                valid_loc = box_loc and box_loc in self.locations and not self.is_person(box_loc)
                patches = {d["id"]: {"container": cid} for d in docs}
                # Include nested descendants of any sub-containers being packed
                all_to_move = list(docs)
                seen_ids = {d["id"] for d in all_to_move}
                for d in docs:
                    if d.get("is_container"):
                        for sub in self._contained_descendants(d["id"]):
                            if sub["id"] not in seen_ids:
                                seen_ids.add(sub["id"])
                                all_to_move.append(sub)
                label = docs[0]["name"] if len(docs) == 1 else f"{len(docs)} items"
                msg = f"packed into: {label} → {box['name']}"
                if valid_loc:
                    pairs = [self._sighting_record({"item": d["id"], "location": box_loc, "source": "placed",
                                                    "note": f"in {box['name']}"}, when) for d in all_to_move]
                    sha = self._write_sightings(pairs, msg, when, patches=patches, force_body=True)
                else:
                    changed = [d | {"container": cid} for d in docs if d.get("container") != cid]
                    sha = self._write_items(changed, msg, when) if changed else None
                return {"container": cid, "action": "put", "count": len(docs), "commit": sha}

            # action == "remove"
            to_loc = data.get("to") or None
            if to_loc:
                self._location(to_loc)
                if to_loc == "home" or self.is_person(to_loc):
                    raise DomainError(422, "validation_error", "Pick a room, zone, spot, or away place.", field="to")
            patches = {d["id"]: {"container": None} for d in docs}
            label = docs[0]["name"] if len(docs) == 1 else f"{len(docs)} items"
            msg = f"took out of: {label} ← {box['name']}"
            if to_loc:
                all_to_move = list(docs)
                seen_ids = {d["id"] for d in all_to_move}
                for d in docs:
                    if d.get("is_container"):
                        for sub in self._contained_descendants(d["id"]):
                            if sub["id"] not in seen_ids:
                                seen_ids.add(sub["id"])
                                all_to_move.append(sub)
                pairs = [self._sighting_record({"item": d["id"], "location": to_loc, "source": "placed",
                                                "note": f"took out of {box['name']}"}, when) for d in all_to_move]
                sha = self._write_sightings(pairs, msg, when, patches=patches, force_body=True)
            else:
                changed = [d | {"container": None} for d in docs if d.get("container") is not None]
                sha = self._write_items(changed, msg, when) if changed else None
            return {"container": cid, "action": "remove", "count": len(docs), "commit": sha}

    # ══ stock & consumables (spec 051) ═════════════════════════════════════
    def adjust_stock(self, iid: str, data: dict) -> dict:
        """Adjust `inventory.quantity` via delta or explicit quantity in one commit."""
        delta = data.get("delta")
        qty = data.get("quantity")
        if delta is None and qty is None:
            raise DomainError(422, "validation_error", "Provide either delta or quantity.")
        with self._lock:
            doc = self._item(iid)
            inv = dict(doc.get("inventory") or {})
            cur = int(inv.get("quantity") or 0)
            if qty is not None:
                if isinstance(qty, bool) or not isinstance(qty, int) or not 0 <= qty <= 100_000:
                    raise DomainError(422, "validation_error", "quantity must be a whole number from 0 to 100,000.")
                new_qty = qty
            else:
                if isinstance(delta, bool) or not isinstance(delta, int):
                    raise DomainError(422, "validation_error", "delta must be a whole number.")
                new_qty = max(0, min(100_000, cur + delta))
            inv["quantity"] = new_qty
            updated = {**doc, "inventory": inv}
            if inv == (doc.get("inventory") or {}):
                return self.item_detail(iid) | {"commit": None}
            sha = self._write_items([updated], f"item: edit {doc['name']} (inventory)")
            return self.item_detail(iid) | {"commit": sha}

    # ══ proactive reminders & reorganisation (spec 051) ════════════════════
    def reminders(self, at: datetime | None = None, include_muted: bool = False) -> dict:
        """Prioritised reminders for personal AI agents & Organise: overdue loans, low stock,
        periodic check-ups due, out-of-place items, and expiring warranties."""
        from .reminders import active_snoozes, load_config
        t = at or now()
        today = t.astimezone().date()
        items = self.store.items()
        ev = self._evidence()
        views = {d["id"]: self.item_view(d, ev) for d in items}
        used = self._last_used()
        reminders: list[dict] = []

        # 1. Overdue loans
        for loan in self.store.loans(open_only=True):
            if loan.get("direction") != "out" or not loan.get("due"):
                continue
            due_date = date.fromisoformat(loan["due"])
            overdue = (today - due_date).days
            if overdue > 0:
                doc = self.store.item(loan["item"]) or {"id": loan["item"], "name": loan["item"]}
                person = (self.locations.get(loan["person"]) or {}).get("name", "someone")
                reminders.append({
                    "kind": "overdue_loan",
                    "priority": 1,
                    "item_id": doc["id"],
                    "item_name": doc["name"],
                    "title": f"{doc['name']} overdue from {person}",
                    "detail": f"Due {loan['due']} ({overdue}d overdue)",
                    "action": "return_loan",
                    "loan_id": loan["id"],
                })

        # 2. Low stock consumables
        for d in items:
            inv = d.get("inventory") or {}
            qty = inv.get("quantity")
            min_qty = inv.get("min_quantity")
            if qty is not None and min_qty is not None and qty <= min_qty:
                unit = f" {inv['unit']}" if inv.get("unit") else ""
                loc = views[d["id"]].get("location")
                reminders.append({
                    "kind": "low_stock",
                    "priority": 2 if qty == 0 else 3,
                    "item_id": d["id"],
                    "item_name": d["name"],
                    "title": f"{d['name']} is {'out of stock' if qty == 0 else 'running low'} ({qty}{unit})",
                    "detail": f"Threshold {min_qty}{unit}" + (f" · at {loc['phrase']}" if loc else ""),
                    "action": "restock",
                    "quantity": qty,
                    "min_quantity": min_qty,
                })

        # 3. Check-up reminders due (custom check_every_days or critical stale items)
        for d in items:
            inv = d.get("inventory") or {}
            interval = inv.get("check_every_days")
            if not interval and d.get("importance") != "critical":
                continue
            days_limit = int(interval or 14)
            last_seen = (d.get("last_seen") or {}).get("at")
            last_use = used.get(d["id"])
            latest = max([x for x in (last_seen, last_use) if x], key=parse_dt, default=None)
            if latest is None:
                days_ago = None
                due = True
            else:
                days_ago = max(0, int((t - parse_dt(latest)).total_seconds() // 86400))
                due = days_ago >= days_limit
            if due:
                loc = views[d["id"]].get("location")
                can_confirm = bool(loc and not loc.get("deleted") and loc.get("kind") != "person")
                reminders.append({
                    "kind": "checkup_due",
                    "priority": 3 if d.get("importance") == "critical" else 4,
                    "item_id": d["id"],
                    "item_name": d["name"],
                    "title": f"Check on {d['name']}",
                    "detail": (
                        "Never placed or checked" if days_ago is None
                        else f"Last checked {days_ago}d ago (every {days_limit}d)"
                    ) + (f" · last at {loc['phrase']}" if loc else ""),
                    "action": "confirm_location",
                    "days_ago": days_ago,
                    "check_every_days": days_limit,
                    "location_id": loc["id"] if can_confirm else None,
                    "location_phrase": loc["phrase"] if loc else None,
                })

        # 4. Out of place items
        for oop in self.out_of_place(items, views, t):
            home_phrase = (oop.get("home_place") or {}).get("phrase") or "its home"
            cur_phrase = (oop.get("location") or {}).get("phrase") or "somewhere else"
            reminders.append({
                "kind": "out_of_place",
                "priority": 5,
                "item_id": oop["id"],
                "item_name": oop["name"],
                "title": f"Reorganise {oop['name']} back to {home_phrase}",
                "detail": f"Currently at {cur_phrase}",
                "action": "put_back",
                "home": oop.get("home"),
            })

        # 5. Expiring warranties (next 30 days or expired in the past 7 days)
        for d in items:
            w = (d.get("purchase") or {}).get("warranty_until")
            if not w:
                continue
            try:
                wd = date.fromisoformat(w)
            except ValueError:
                continue
            delta_days = (wd - today).days
            if -7 <= delta_days <= 30:
                reminders.append({
                    "kind": "warranty_expiring",
                    "priority": 6,
                    "item_id": d["id"],
                    "item_name": d["name"],
                    "title": f"Warranty {'expired' if delta_days < 0 else 'expiring'} for {d['name']}",
                    "detail": f"Warranty until {w}" + (f" (in {delta_days}d)" if delta_days >= 0 else f" ({-delta_days}d ago)"),
                    "action": "review_item",
                    "warranty_until": w,
                })

        reminders.sort(key=lambda r: (r["priority"], r["item_name"].lower()))
        hidden_count = 0
        if not include_muted:
            cfg = load_config(self.data_dir)
            muted = set(cfg.get("muted_kinds") or [])
            snoozed = active_snoozes(cfg.get("snoozed"), at=t)
            if muted or snoozed:
                visible: list[dict] = []
                for r in reminders:
                    key = f"{r['kind']}:{r['item_id']}"
                    if r["kind"] in muted or key in snoozed:
                        hidden_count += 1
                    else:
                        visible.append(r)
                reminders = visible
        counts: dict[str, int] = {}
        for r in reminders:
            counts[r["kind"]] = counts.get(r["kind"], 0) + 1
        return {
            "total": len(reminders),
            "hidden_count": hidden_count,
            "counts": counts,
            "items": reminders,
        }
