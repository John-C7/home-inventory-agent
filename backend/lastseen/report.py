"""The contents and value report (spec 039, ADR-0023): what you own, where, what it cost, now or as of a past day.

Read only. A past day is the world repo's tree at the last commit made by the end of that day, so names, prices, rooms and
places all agree with each other. Money is summed per currency and never converted.
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, time

import yaml

from .bulk import csv_cell
from .errors import DomainError
from .photos import photo_exists
from .undo import newest_sighting
from .util import iso, now, parse_dt

BY = ("room", "category")
AWAY, LENT, NOWHERE = "Away from home", "Lent out", "No place yet"
MAX_GAPS = 12
CSV_COLUMNS = ("room", "place", "name", "brand", "model", "category", "quantity", "price", "currency", "purchase_date",
               "serial", "retailer", "warranty_until", "receipt", "id")


def add_up(rows: list[dict]) -> dict[str, float]:
    """{currency: total paid} over the rows that have a price. Pure."""
    out: dict[str, float] = {}
    for r in rows:
        if r["price"] is not None:
            out[r["currency"]] = round(out.get(r["currency"], 0.0) + r["price"], 2)
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def group_rows(rows: list[dict], by: str) -> list[dict]:
    """The rows in groups by room or top category, each with its count and totals: rooms by name, then things away,
    lent and unplaced. Pure."""
    last = {LENT: 2, AWAY: 1, NOWHERE: 3}
    key = (lambda r: r["room"]) if by == "room" else (lambda r: r["category"].split(" › ")[0])
    groups: dict[str, list[dict]] = {}
    for r in sorted(rows, key=lambda r: (r["name"].lower(), r["id"])):
        groups.setdefault(key(r), []).append(r)
    order = sorted(groups, key=lambda k: (last.get(k, 0) if by == "room" else 0, k.lower()))
    return [{"key": k.lower().replace(" ", "-"), "name": k, "count": len(groups[k]),
             "priced": sum(r["price"] is not None for r in groups[k]), "totals": add_up(groups[k]), "rows": groups[k]}
            for k in order]


def gaps(rows: list[dict], garments: set[str]) -> list[dict]:
    """Priced things an insurer would ask more about: no serial or no receipt, dearest first within a currency. Clothes
    don't have serials, so they're left out. Pure."""
    out = [{"id": r["id"], "name": r["name"], "price": r["price"], "currency": r["currency"],
            "missing": [w for w, v in (("serial", r["serial"]), ("receipt", r["receipt_ref"])) if not v]}
           for r in rows if r["price"] is not None and r["id"] not in garments and not (r["serial"] and r["receipt_ref"])]
    return sorted(out, key=lambda g: (g["currency"], -g["price"], g["name"].lower()))[:MAX_GAPS]


class ReportMixin:
    def _commit_by(self, day: date) -> dict:
        """The last commit made by the end of `day`, local time."""
        end = datetime.combine(day, time.max).astimezone()
        commits = self.store.all_commits()
        found = next((c for c in reversed(commits) if parse_dt(c["at"]) <= end), None)
        if not found:
            first = min((parse_dt(c["at"]) for c in commits), default=now()).astimezone().date().isoformat()
            raise DomainError(404, "nothing_recorded", f"Nothing was recorded by {day.isoformat()}. The first day there is "
                                                       f"is {first}.", first_day=first)
        return found

    def _world_on(self, row: dict) -> tuple[list[dict], dict[str, dict], dict[str, dict]]:
        """(items, locations, categories) as the repo had them at a commit; undone sightings count as never made (028)."""
        sha = row["sha"]
        files = self.repo.tree_files(sha, "items")
        texts = [t for _, t in self.repo.cat_many([f"{sha}:{f}" for f in files]
                                                  + [f"{sha}:locations.yaml", f"{sha}:categories.yaml"])]
        locs, cats = ({d["id"]: d for d in yaml.safe_load(t or "[]") or []} for t in texts[-2:])
        retracted = {r["retracts"] for r in self.store.retractions() if r["log"] == "sightings"}
        items = []
        for doc in (yaml.safe_load(t) for t in texts[:-2] if t):
            last = doc.get("last_seen")
            if last and last.get("sighting") in retracted:
                best = newest_sighting(self.store.live_sightings_up_to(doc["id"], row["ord"]))
                doc["last_seen"] = {"location": best["location"], "at": best["seen_at"]} if best else None
            items.append(doc)
        return items, locs, cats

    def contents_report(self, as_of: str | None = None, by: str = "room") -> dict:
        if by not in BY:
            raise DomainError(422, "validation_error", "by is room or category.", field="by")
        today = now().astimezone().date()
        day = today
        if as_of:
            try:
                day = date.fromisoformat(as_of)
            except (TypeError, ValueError):
                raise DomainError(422, "validation_error", "as_of is a day like 2026-11-30.", field="as_of") from None
            if day > today:
                raise DomainError(422, "validation_error", "as_of can't be in the future.", field="as_of")
        with self._lock:
            commit = self._commit_by(day)
            if day == today:
                items, locs, cats = self.store.items(include_archived=True), self.locations, self.categories
            else:
                items, locs, cats = self._world_on(commit)
        rows, garments, borrowed = [], set(), 0
        for doc in items:
            if doc.get("archived"):
                continue
            if doc.get("owner"):
                borrowed += 1
                continue
            path = self._names_up(cats, doc.get("category"))
            row = self._report_row(doc, locs, path, day)
            if any((cats.get(c) or {}).get("garment") for c in self._ids_up(cats, doc.get("category"))) \
                    or doc.get("wardrobe") or (doc.get("category") in self.categories and self.is_garment(doc["category"])):
                garments.add(doc["id"])
            rows.append(row)
        priced = sum(r["price"] is not None for r in rows)
        return {"as_of": day.isoformat(), "today": day == today, "commit": commit["sha"], "at": commit["at"], "by": by,
                "made_at": iso(now()), "currency_totals": add_up(rows), "count": len(rows), "priced": priced,
                "unpriced": len(rows) - priced, "groups": group_rows(rows, by), "gaps": gaps(rows, garments),
                "left_out": {"borrowed": borrowed}}

    @staticmethod
    def _ids_up(docs: dict[str, dict], cur: str | None) -> list[str]:
        out: list[str] = []
        while cur and cur in docs and cur not in out:
            out.append(cur)
            cur = docs[cur].get("parent")
        return out

    def _names_up(self, docs: dict[str, dict], cur: str | None) -> list[str]:
        return [docs[i]["name"] for i in reversed(self._ids_up(docs, cur)) if i != "home"]

    def _report_row(self, doc: dict, locs: dict[str, dict], category: list[str], day: date) -> dict:
        p = doc.get("purchase") or {}
        lid = (doc.get("last_seen") or {}).get("location")
        chain = self._ids_up(locs, lid)
        kinds = {locs[i]["kind"]: locs[i]["name"] for i in chain}
        if "person" in kinds:
            room, place = LENT, ""
        elif "virtual" in kinds:
            room, place = AWAY, kinds["virtual"]
        elif "room" in kinds:
            room = kinds["room"]
            place = " › ".join(self._names_up(locs, lid)[1:])
        else:
            room, place = NOWHERE, ""
        receipt = p.get("receipt_ref")
        until = p.get("warranty_until")
        return {"id": doc["id"], "name": doc["name"], "brand": doc.get("brand") or "", "model": doc.get("model") or "",
                "category": " › ".join(category) or "Other", "room": room, "place": place,
                "price": p.get("price"), "currency": p.get("currency") if p.get("price") is not None else None,
                "date": p.get("date"), "serial": p.get("serial"), "retailer": p.get("retailer"),
                "warranty_until": until, "warranty_active": bool(until and until >= day.isoformat()),
                "receipt_ref": receipt if receipt and photo_exists(self.blobs, receipt) else None,
                "quantity": (doc.get("inventory") or {}).get("quantity")}

    def contents_csv(self, as_of: str | None = None) -> str:
        """The report's rows, by room, with 035's rules for cells (no spreadsheet formulas)."""
        buf = io.StringIO()
        out = csv.writer(buf, lineterminator="\r\n")
        out.writerow(CSV_COLUMNS)
        for g in self.contents_report(as_of)["groups"]:
            for r in g["rows"]:
                out.writerow([csv_cell(v) for v in (
                    r["room"], r["place"], r["name"], r["brand"], r["model"], r["category"],
                    "" if r["quantity"] is None else r["quantity"], "" if r["price"] is None else f"{r['price']:.2f}",
                    r["currency"] or "", r["date"] or "", r["serial"] or "", r["retailer"] or "", r["warranty_until"] or "",
                    "yes" if r["receipt_ref"] else "", r["id"])])
        return buf.getvalue()


def money(totals: dict[str, float]) -> str:
    return " + ".join(f"{v:,.2f} {c}" for c, v in totals.items()) or "no prices"


def report_text(rep: dict) -> str:
    """The report for a terminal."""
    lines = [f"Contents and value, {rep['as_of']} (commit {rep['commit'][:7]})",
             f"{rep['count']} things, {money(rep['currency_totals'])}. {rep['unpriced']} without a price aren't in the totals.", ""]
    for g in rep["groups"]:
        lines.append(f"{g['name']}  ({g['count']}, {money(g['totals'])})")
        for r in g["rows"]:
            price = f"{r['price']:,.2f} {r['currency']}" if r["price"] is not None else "-"
            more = " · ".join(x for x in (r["place"], r["serial"] and f"S/N {r['serial']}",
                                          r["warranty_until"] and f"warranty to {r['warranty_until']}",
                                          r["receipt_ref"] and "receipt") if x)
            lines.append(f"  {r['name'][:38]:<38} {price:>16}  {more}".rstrip())
        lines.append("")
    if rep["left_out"]["borrowed"]:
        lines.append(f"Left out: {rep['left_out']['borrowed']} borrowed.")
    return "\n".join(lines).rstrip() + "\n"
