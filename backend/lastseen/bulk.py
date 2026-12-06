"""Add many things at once (spec 035): a typed or dictated list, or a CSV file, previewed and then written as one commit,
and the CSV export.

- `bulk_preview({text | csv, location?})` reads the list into rows: names (counts like "two extension leads" make two
  rows), suggested categories, places, and the things you already have that a row looks like. It writes nothing.
- `bulk_apply({rows})` checks every row (the browser's rows are untrusted), then writes ONE `item: add` commit: every
  new item file, a sighting per placed row, and the other names and tags of "Same thing" rows, with a body line per object.
- `export_csv()` is the spreadsheet of everything you have, one row per thing. A pure read.

The text and CSV parsing below is pure; the mixin resolves names against the world.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timedelta

from rapidfuzz import fuzz, process

from . import search
from .errors import DomainError
from .quick import ITEM_SPLIT, PLACE_SPLIT
from .util import fold, iso, now, parse_when, slugify

MAX_ROWS = 200                 # the same limit as moving things in one go (B-13, SC-040-20)
MAX_QTY = 50
DUPLICATE_CUTOFF = search.DUPLICATE_CUTOFF        # token_sort_ratio, as Organise's duplicates (B-14)
PLACE_CUTOFF = 90
ACTIONS = ("new", "skip", "merge")

# ── typed lists ─────────────────────────────────────────────────────────────
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
                "ten": 10, "eleven": 11, "twelve": 12, "a couple of": 2}
# "2x cable", "2 x cable", "3 cables"; not "2x4 timber" (a size)
_LEAD_COUNT = re.compile(r"^(\d{1,3})(?:\s*[x×]\s+|[x×](?!\d)|(\s+))(.+)$", re.IGNORECASE)
# a number then one of these and more words is a size, not a count: "12 inch ruler", "5 litre watering can"
UNITS = {"mm", "cm", "m", "km", "in", "inch", "inches", "ft", "foot", "feet", "metre", "metres", "meter", "meters",
         "litre", "litres", "liter", "liters", "l", "ml", "g", "kg", "lb", "lbs", "oz", "v", "volt", "volts", "w",
         "watt", "watts", "mah", "mb", "gb", "tb", "hz", "pin", "amp", "amps", "piece", "pc", "pcs", "port", "way",
         "tier", "drawer", "seater", "speed", "mp"}
_PAIR = re.compile(r"^(?:an?\s+)?pairs?\s+of\s+(?=\S)", re.IGNORECASE)      # "a pair of scissors" is one thing
_TAIL_COUNT = re.compile(r"^(.+?)\s(?:[x×]\s?)(\d{1,2})$")                           # "boxes x2", "boxes × 2"
_WORD_COUNT = re.compile(r"^(" + "|".join(sorted(NUMBER_WORDS, key=len, reverse=True)) + r")\s+(?:of\s+)?(.+)$",
                         re.IGNORECASE)
_ARTICLE = re.compile(r"^(?:an?|the|my|our|some)\s+(?=\S)", re.IGNORECASE)
_IRREGULAR = {"knives": "knife", "scarves": "scarf", "shelves": "shelf", "leaves": "leaf", "halves": "half",
              "wives": "wife", "loaves": "loaf", "mice": "mouse", "feet": "foot", "teeth": "tooth", "children": "child"}


def parse_count(chunk: str) -> tuple[int, str, bool]:
    """(how many, the rest, whether a count was said): "2x HDMI cables" → (2, "HDMI cables", True). A size isn't a
    count: "12 inch ruler" and "2x4 timber" are (1, the text, False). The count isn't capped here (parse_typed does)."""
    text = " ".join(chunk.split())
    m = _LEAD_COUNT.match(text)
    if m:
        rest = m.group(3).strip()
        words = rest.split()
        if not (m.group(2) and len(words) > 1 and words[0].lower().strip(".") in UNITS):
            return max(1, int(m.group(1))), rest, True
    m = _TAIL_COUNT.match(text)
    if m:
        return max(1, int(m.group(2))), m.group(1).strip(), True
    m = _WORD_COUNT.match(text)
    if m:
        return NUMBER_WORDS[m.group(1).lower()], m.group(2).strip(), True
    return 1, text, False


def singular(name: str) -> str:
    """The last word made singular: "extension leads" → "extension lead", "batteries" → "battery", "torches" →
    "torch". Only for counted names: "allen keys" without a count is the name of one thing."""
    head, _, last = name.rpartition(" ")
    low = last.lower()

    if low in _IRREGULAR:
        word = _IRREGULAR[low] if last[:1].islower() else _IRREGULAR[low].capitalize()
    elif len(low) > 4 and low.endswith("ies"):
        word = last[:-3] + ("Y" if last.isupper() else "y")
    elif low.endswith(("ches", "shes", "sses", "xes", "zzes")):
        word = last[:-2]
    elif low.endswith(("ss", "us", "is")) or len(low) <= 3 or not low.endswith("s"):
        word = last
    else:
        word = last[:-1]
    return f"{head} {word}" if head else word


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:] if text[:1].islower() else text


def clean_name(text: str) -> str:
    text = " ".join(text.split()).strip(" .")
    while _ARTICLE.match(text):
        text = _ARTICLE.sub("", text, count=1)
    return _capital(text)


def parse_typed(text: str) -> list[dict]:
    """A typed or dictated list → rows `{line, name, qty, text}`, one per thing. Lines split like commas; `line` is the
    chunk's number, so the copies of "two extension leads" share it."""
    rows: list[dict] = []
    chunks = [c for part in (text or "").splitlines() for c in ITEM_SPLIT.split(part)]
    n = 0
    for chunk in chunks:
        if not chunk or not chunk.strip(" .,;"):
            continue
        n += 1
        said, rest, counted = parse_count(chunk.strip())
        qty = min(MAX_QTY, said)
        if counted and qty == 1:          # "a drill", "one drill": just the name
            counted = False
        rest = re.sub(r"^(?:an?|the|my|our|some)\s+", "", rest, flags=re.IGNORECASE)
        pair = _PAIR.match(rest)          # "two pairs of socks": Socks and Socks 2, not "Pairs of sock"
        if pair:
            rest = rest[pair.end():]
        name = clean_name(singular(rest) if counted and not pair else rest)
        if not name:
            continue
        note = f"“{chunk.strip()}” is {said}: lastseen adds at most {MAX_QTY} from one line" if said > MAX_QTY else None
        for k in range(qty):
            rows.append({"line": n, "name": name if k == 0 else f"{name} {k + 1}", "qty": qty, "copy": k + 1,
                         "text": chunk.strip(), "qty_note": note})
    return rows


# ── CSV files ───────────────────────────────────────────────────────────────
HEADER_ALIASES = {
    "name": "name", "item": "name", "item name": "name", "thing": "name", "title": "name",
    "brand": "brand", "manufacturer": "brand", "make": "brand",
    "model": "model", "model number": "model",
    "category": "category", "category path": "category", "type": "category",
    "location": "location", "place": "location", "where": "location", "last seen place": "location",
    "tags": "tags", "labels": "tags", "label": "tags",
    "aliases": "aliases", "other names": "aliases",
    "price": "price", "purchase price": "price", "cost": "price",
    "currency": "currency",
    "purchase date": "purchase_date", "purchase time": "purchase_date", "purchased": "purchase_date",
    "bought": "purchase_date",
    "notes": "notes", "description": "notes",
    "home": "home", "lives at": "home",
    "seen at": "seen_at", "last seen at": "seen_at", "last seen": "seen_at",
    "quantity": "qty", "qty": "qty", "count": "qty",
    "color": "color", "colour": "color",
}
# columns of lastseen's own export that are worked out, not read back
EXPORT_ONLY = {"id", "likely place", "likely p", "commit"}
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def header_key(header: str) -> str:
    """"HB.purchase_price", "Purchase Price", "purchase-price" → "purchase price"."""
    h = (header or "").strip().lstrip("﻿").lower()
    h = re.sub(r"^hb\.", "", h)
    return " ".join(re.sub(r"[_\-.]+", " ", h).split())


def csv_cell(value) -> str:
    """A cell for the export: a text that a spreadsheet would run as a formula gets a leading ' (CSV injection)."""
    if value is None:
        return ""
    text = str(value)
    return "'" + text if text.startswith(FORMULA_START) else text


def _uncell(text: str) -> str:
    return text[1:] if text.startswith("'") and text[1:2] in ("=", "+", "-", "@") else text


def read_csv(text: str) -> dict:
    """{rows: [{line, name, …}], ignored: [headers], headers: [...]}: `line` is the row number a spreadsheet shows
    (the header is row 1). Headers are matched without case, spaces or underscores; commas, semicolons or tabs."""
    text = (text or "").lstrip("﻿")
    first = next((l for l in text.splitlines() if l.strip()), "")
    delimiter = max((",", ";", "\t"), key=first.count) if first else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    headers: list[str] | None = None
    keys: list[str | None] = []
    ignored: list[str] = []
    rows: list[dict] = []
    for record in reader:
        if headers is None:
            if not any(c.strip() for c in record):
                continue
            headers = [c.strip().lstrip("﻿") for c in record]
            for h in headers:
                k = header_key(h)
                keys.append(HEADER_ALIASES.get(k))
                if k not in HEADER_ALIASES and k not in EXPORT_ONLY and h:
                    ignored.append(h)
            continue
        if not any(c.strip() for c in record):
            continue
        row: dict = {"line": reader.line_num}
        for key, cell in zip(keys, record):
            value = _uncell(cell.strip())
            if not key or not value:
                continue
            row[key] = f"{row[key]} · {value}" if key == "notes" and row.get(key) else value
        rows.append(row)
    return {"rows": rows, "ignored": ignored, "headers": headers or []}


def split_list(value) -> list[str]:
    """Tags or other names from a cell ("power; diy") or a list."""
    if value is None:
        return []
    if isinstance(value, str):
        value = re.split(r"\s*[;,|]\s*", value)
    return [" ".join(str(v).lower().split()) for v in value if str(v).strip()]


def _merge_list(old: list[str], new: list[str]) -> list[str]:
    out = list(old or [])
    for v in new:
        if v and v not in out:
            out.append(v)
    return out


class BulkMixin:
    # ── resolving words to ids ──────────────────────────────────────────────
    def _resolve_category(self, text: str) -> tuple[str | None, str | None]:
        """A category by id, path ("Electronics › Audio") or name. (id or None, a note when it can't)."""
        t = " ".join(str(text or "").split())
        if not t:
            return None, None
        if t in self.categories:
            return t, None
        parts = [p.strip().casefold() for p in re.split(r"\s*(?:›|>|/)\s*", t) if p.strip()]
        by_path = [c for c in self.categories if [x.casefold() for x in self.category_path(c)] == parts]
        if len(by_path) == 1:
            return by_path[0], None
        by_name = [c for c in self.categories if self.categories[c]["name"].casefold() == (parts[-1] if parts else "")]
        if len(by_name) == 1:
            return by_name[0], None
        names = {c: fold(self.categories[c]["name"]) for c in self.categories}
        best = process.extractOne(fold(t), names, scorer=fuzz.token_sort_ratio, score_cutoff=PLACE_CUTOFF)
        if best:
            return best[2], None
        return None, f"There's no category “{t}”"

    def _bulk_places(self) -> list[tuple[str, list[str]]]:
        """Every place a thing can be put, with the words a file may call it by (computed once per preview)."""
        out = []
        for lid, loc in self.locations.items():
            if loc["kind"] in ("home", "person"):
                continue
            path = self.location_path(lid)[1:]
            words = {fold(loc["name"]), fold(self.phrase(lid)), fold(" ".join(path))}
            if len(path) > 1:
                words.add(fold(f"{path[-1]} {path[-2]}"))
            out.append((lid, sorted(w for w in words if w)))
        return out

    def _resolve_place(self, text: str, places: list | None = None, field: str = "place") -> tuple[str | None, str | None]:
        """A place by id, by its path ("Garage / Shelf 2"), or by its name or phrase when that is a ≥ 90% match and
        no other place matches as well. (id or None, a note when it can't)."""
        t = " ".join(str(text or "").split())
        if not t:
            return None, None
        if t in self.locations:
            loc = self.locations[t]
            if loc["kind"] == "person":
                return None, f"{loc['name']} is a person: to say they have it, use Lend… on the thing's page"
            return (None, "Pick a room or a place inside it, not the whole home") if loc["kind"] == "home" else (t, None)
        parts = [p.strip().casefold() for p in re.split(r"\s*(?:/|›|>|\\)\s*", t) if p.strip()]
        if parts and parts[0] == "home":
            parts = parts[1:]
        exact = [lid for lid, l in self.locations.items() if l["kind"] not in ("home", "person")
                 and [x.casefold() for x in self.location_path(lid)[1:]] == parts]
        if len(exact) == 1:
            return exact[0], None
        people = [l for l in self.locations.values() if l["kind"] == "person" and l["name"].casefold() == t.casefold()]
        if people:
            return None, f"{people[0]['name']} is a person: to say they have it, use Lend… on the thing's page"
        q = fold(t)
        scored = []
        for lid, words in places if places is not None else self._bulk_places():
            s = max(fuzz.token_sort_ratio(q, w) for w in words)
            if s >= PLACE_CUTOFF:
                scored.append((s, lid))
        scored.sort(reverse=True)
        if not scored:
            return None, f"“{t}” isn't one of your places, so it's added without a {field}"
        top = [lid for s, lid in scored if s >= scored[0][0] - 0.5]
        if len(top) > 1:
            names = " or ".join(self.phrase(l) for l in top[:2])
            return None, f"“{t}” could be {names}: pick one"
        return top[0], None

    def _check_bulk_place(self, lid: str | None) -> str | None:
        """The batch's "They're all in…" place, checked like a sighting's (404 unknown, 422 the whole home or a person)."""
        if not lid:
            return None
        self._location(lid)
        if self.locations[lid]["kind"] == "home":
            raise DomainError(422, "too_vague", "Pick a room or a place inside it, not the whole home.", field="location")
        if self.locations[lid]["kind"] == "person":
            raise DomainError(422, "use_loans", "A person isn't a place to put things: lend each thing from its page.",
                              field="location")
        return lid

    # ── checking one row (preview and apply) ────────────────────────────────
    def _row_fields(self, row: dict, when: datetime) -> tuple[dict, str | None]:
        """The plain fields of a row, cleaned, and the first problem (in your words) or None."""
        from .service import _clean, _norm_list
        problem = None

        def bad(text: str) -> None:
            nonlocal problem
            problem = problem or text
        name = _clean(row.get("name"))
        if not name:
            bad("Give it a name.")
        elif len(name) > 80:
            bad(f"Names are at most 80 characters, and this one is {len(name)}.")
        out: dict = {"name": name, "brand": _clean(row.get("brand"))[:80], "model": _clean(row.get("model"))[:80],
                     "color": _clean(row.get("color"))[:40], "notes": _clean(row.get("notes"))[:1000],
                     "tags": _norm_list(split_list(row.get("tags")))[:30],
                     "aliases": _norm_list(split_list(row.get("aliases")))[:30]}
        price = row.get("price")
        if isinstance(price, str):
            raw = price.strip().replace(" ", "").replace(" ", "")
            raw = re.sub(r"^[€$£₹]|[€$£₹]$", "", raw)
            if raw.count(",") == 1 and "." not in raw:
                raw = raw.replace(",", ".")
            price = raw or None
        if isinstance(price, bool) or (price is not None and not isinstance(price, (int, float, str))):
            bad(f"price “{price}” isn't a number.")
        elif price is not None:
            try:
                price = round(float(price), 2)
                if price != price or not 0 <= price <= 1_000_000:
                    bad("price is between 0 and 1,000,000.")
            except (TypeError, ValueError):
                bad(f"price “{row.get('price')}” isn't a number.")
                price = row.get("price")
        out["price"] = price
        currency = _clean(row.get("currency")).upper() or None
        if currency and not (len(currency) == 3 and currency.isalpha()):
            bad(f"currency is a 3-letter code like EUR or INR, not “{row.get('currency')}”.")
        out["currency"] = currency
        date = _clean(row.get("purchase_date")) or None
        if date:
            m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:[T ].*)?$", date)
            try:
                datetime.strptime(m.group(1) if m else "", "%Y-%m-%d")
                date = m.group(1)
            except ValueError:
                bad(f"purchase_date “{date}” isn't a date like 2026-05-03.")
        out["purchase_date"] = date
        seen = row.get("seen_at") or None
        if seen:
            try:
                t = parse_when(seen, "seen_at")
                if t > when + timedelta(minutes=5):
                    bad("seen_at can't be in the future.")
                seen = iso(t)
            except DomainError:
                bad(f"seen_at “{seen}” isn't a date and time like 2026-10-01T08:15.")
        out["seen_at"] = seen
        return out, problem

    def _purchase_of(self, f: dict) -> dict | None:
        from .service import _purchase
        if f["price"] is None and not f["purchase_date"]:
            return None
        return _purchase({"price": f["price"], "currency": f["currency"] or "EUR", "date": f["purchase_date"]})

    # ── preview ─────────────────────────────────────────────────────────────
    def bulk_preview(self, data: dict, when: datetime | None = None) -> dict:
        when = when or now()
        text, csv_text = data.get("text") or "", data.get("csv") or ""
        if not text.strip() and not csv_text.strip():
            raise DomainError(422, "validation_error", "Type a few things, or choose a CSV file.", field="text")
        batch_place = self._check_bulk_place(data.get("location") or None)
        warnings: list[str] = []
        places = self._bulk_places()
        if csv_text.strip():
            source = "csv"
            parsed = read_csv(csv_text)
            if not parsed["headers"]:
                raise DomainError(422, "validation_error", "That file is empty.", field="csv")
            if not any(HEADER_ALIASES.get(header_key(h)) == "name" for h in parsed["headers"]):
                raise DomainError(422, "validation_error",
                                  "That file has no name column. The first row should be headers like name, category, "
                                  "location.", field="csv")
            if not parsed["rows"]:
                raise DomainError(422, "validation_error", "That file has headers but no things under them.",
                                  field="csv")
            if parsed["ignored"]:
                warnings.append("Not used: " + ", ".join(parsed["ignored"]) + ".")
            raws = []
            for r in parsed["rows"]:
                qty, note = 1, None
                if r.get("qty"):
                    try:
                        qty = int(float(str(r["qty"]).replace(",", ".")))
                    except ValueError:
                        note = f"Quantity “{r['qty']}” isn't a number, so it's one"
                    if qty > MAX_QTY:
                        note, qty = f"Quantity {qty} is a lot: lastseen adds {MAX_QTY}", MAX_QTY
                    qty = max(1, qty)
                name = " ".join(str(r.get("name") or "").split())
                for k in range(qty):
                    raws.append(r | {"name": name if k == 0 or not name else f"{name} {k + 1}", "qty": qty,
                                     "copy": k + 1, "qty_note": note})
        else:
            source = "text"
            if not batch_place:
                text, found = self._typed_place(text)
                if found:
                    batch_place = found
            raws = parse_typed(text)
            if not raws:
                raise DomainError(422, "validation_error", "Type a few things, separated by commas.", field="text")
        total = len(raws)
        if total > MAX_ROWS:
            warnings.append(f"That's {total} things. lastseen adds up to {MAX_ROWS} at a time, so the first {MAX_ROWS} "
                            "are here: add them, then the rest.")
            raws = raws[:MAX_ROWS]

        prepared = self._prepared_categories()
        rows = []
        for r in raws:
            fields, problem = self._row_fields(r, when)
            notes = [r["qty_note"]] if r.get("qty_note") and r.get("copy") == 1 else []
            category, cat_note = self._resolve_category(r.get("category") or "")
            suggested, score = False, 1.0
            if not category and fields["name"]:
                best = self.suggest_category(fields["name"], fields["brand"], fields["tags"], prepared)
                category, suggested = (best[0]["category"], True) if best and best[0]["score"] >= 0.5 else ("other", True)
                score = best[0]["score"] if best and best[0]["score"] >= 0.5 else 0.0
                if cat_note:
                    notes.append(f"{cat_note}, so it's {' › '.join(self.category_path(category))} for now")
            location, place_note = (self._resolve_place(r["location"], places) if r.get("location")
                                    else (batch_place, None))
            if place_note:
                notes.append(place_note)
            home, home_note = self._resolve_place(r.get("home") or "", places, field="home")
            if home == "elsewhere":
                home, home_note = None, "Somewhere else can't be a home"
            if home_note:
                notes.append(home_note)
            rows.append({"line": r["line"], **{k: fields[k] for k in ("name", "brand", "model", "tags", "aliases",
                                                                       "price", "currency", "purchase_date", "notes",
                                                                       "seen_at", "color")},
                         "category": category, "category_suggested": suggested, "score": round(score, 3),
                         "location": location, "location_text": r.get("location") or None, "home": home,
                         "qty": r.get("qty", 1), "copy": r.get("copy", 1),
                         "duplicate_of": None, "duplicate_name": None, "action": "new",
                         "problem": problem, "note": "; ".join(notes) + "." if notes else None})
        self._mark_duplicates(rows, warnings)
        return {"rows": rows, "warnings": warnings, "source": source, "total": total,
                "location": self.location_view(batch_place) if batch_place else None}

    def _typed_place(self, text: str) -> tuple[str, str | None]:
        """"drill and spirit level on shelf 2": the place at the end of the last line, read like the quick log."""
        lines = text.rstrip().splitlines()
        if not lines:
            return text, None
        last = lines[-1]
        splits = list(PLACE_SPLIT.finditer(last))
        if not splits:
            return text, None
        m = splits[-1]
        place = self.match_place(last[m.end():])
        if not place or self.locations[place["id"]]["kind"] in ("home", "person"):
            return text, None
        return "\n".join([*lines[:-1], last[:m.start()]]), place["id"]

    def _mark_duplicates(self, rows: list[dict], warnings: list[str]) -> None:
        """Rows that look like a thing you have (≥ 90 token_sort_ratio, one `cdist` call, B-14) default to Same thing.
        The copies of a counted row ("Extension lead 2") are new by design."""
        live = [i for i in self.store.items() if not i.get("archived")]
        probe = [n for n, r in enumerate(rows) if r["name"] and r.get("copy", 1) == 1]
        if live and probe:
            names = [i["name"].lower() for i in live]
            scores = process.cdist([rows[n]["name"].lower() for n in probe], names, scorer=fuzz.token_sort_ratio,
                                   score_cutoff=DUPLICATE_CUTOFF, workers=-1)
            for k, n in enumerate(probe):
                best = int(scores[k].argmax())
                if scores[k][best] >= DUPLICATE_CUTOFF:
                    rows[n].update(duplicate_of=live[best]["id"], duplicate_name=live[best]["name"], action="merge")
        seen: dict[str, int] = {}
        for r in rows:
            key = r["name"].casefold()
            seen[key] = seen.get(key, 0) + 1
        twice = [r["name"] for r in rows if seen.get(r["name"].casefold(), 0) > 1 and r.get("copy", 1) == 1]
        for name in dict.fromkeys(twice):
            warnings.append(f"“{name}” is in the list more than once: each one is a separate thing unless you leave it out.")

    # ── apply ───────────────────────────────────────────────────────────────
    def bulk_apply(self, data: dict, when: datetime | None = None) -> dict:
        from .service import _count, item_doc
        rows = list(data.get("rows") or [])
        if not rows:
            raise DomainError(422, "validation_error", "Nothing to add: the list is empty.")
        if len(rows) > MAX_ROWS:
            raise DomainError(422, "validation_error",
                              f"Add at most {MAX_ROWS} things at once (this list has {len(rows)}).")
        recorded = when or now()
        with self._lock:
            checked = []
            problems = []
            for n, row in enumerate(rows):
                if not isinstance(row, dict):
                    problems.append({"line": n + 1, "index": n, "problem": "this row isn't a thing to add."})
                    checked.append((n + 1, {"action": "skip"}))
                    continue
                line = row.get("line") if isinstance(row.get("line"), int) else n + 1
                plan, problem = self._check_row(row, recorded)
                if problem:
                    problems.append({"line": line, "index": n, "problem": problem})
                checked.append((line, plan))
            if problems:
                more = len(problems) - 1
                raise DomainError(422, "validation_error",
                                  f"Row {problems[0]['line']}: {problems[0]['problem']}"
                                  + (f" (and {more} more {'row' if more == 1 else 'rows'})" if more else ""),
                                  rows=problems)
            if all(p["action"] == "skip" for _, p in checked):
                raise DomainError(422, "validation_error", "Nothing to add: every row is left out.")

            taken = set(self.store.item_ids())
            pairs: list[tuple[dict, dict]] = []
            new_items: dict[str, dict] = {}
            patches: dict[str, dict] = {}
            merged: list[str] = []
            unplaced: list[str] = []
            body: list[str] = []
            for _, p in checked:
                if p["action"] == "skip":
                    continue
                f = p["fields"]
                if p["action"] == "merge":
                    target = self._item(p["duplicate_of"])
                    cur = patches.get(target["id"], {"aliases": target["aliases"], "tags": target["tags"]})
                    alias = [f["name"].lower()] if fold(f["name"]) != fold(target["name"]) else []
                    patches[target["id"]] = {
                        "aliases": _merge_list(cur["aliases"], [a for a in alias + f["aliases"]
                                                                if fold(a) != fold(target["name"])]),
                        "tags": _merge_list(cur["tags"], f["tags"])}
                    if p["sighting"]:
                        pairs.append(({**p["sighting"], "item": target["id"]}, target))
                    merged.append(target["id"])
                    continue
                iid = self._unique(slugify(f["name"], "item"), taken)
                taken.add(iid)
                doc = item_doc({
                    "id": iid, "name": f["name"], "brand": f["brand"], "model": f["model"],
                    "category": p["category"], "category_source": p["category_source"], "home": p["home"],
                    "owner": None, "tags": f["tags"], "aliases": f["aliases"], "color": f["color"],
                    "importance": "normal", "pinned": None, "notes": f["notes"], "purchase": self._purchase_of(f),
                    "wardrobe": None, "photo": None, "created_at": iso(recorded), "archived": False, "last_seen": None})
                new_items[iid] = doc
                if p["sighting"]:
                    pairs.append(({**p["sighting"], "item": iid}, doc))
                else:
                    unplaced.append(iid)
                    body.append(f"- {f['name']}: added, not placed yet")
            for tid in list(patches):
                target = self._item(tid)
                added = [x for x in patches[tid]["aliases"] if x not in target["aliases"]] + \
                    [x for x in patches[tid]["tags"] if x not in target["tags"]]
                if not added:
                    del patches[tid]
                    continue
                body.append(f"- {target['name']}: the same thing, with {', '.join(added)} added to its other names "
                            "and tags")
            if not new_items and not patches and not pairs:
                raise DomainError(422, "validation_error",
                                  "Nothing to add: every row is left out or already there.")

            spots = list(dict.fromkeys(rec["location"] for rec, _ in pairs))
            n_new = len(new_items)
            if n_new == 1 and not merged:
                doc = next(iter(new_items.values()))
                message = f"item: add {doc['name']}" + (f" @ {self.short_path(spots[0])}" if spots else "")
            elif n_new:
                message = f"item: add {_count(n_new, 'item', 'items')}" + (
                    f" @ {self.short_path(spots[0])}" if len(spots) == 1 else " (several places)" if spots else "")
            else:
                names = [self._item(i)["name"] for i in dict.fromkeys(merged)]
                what = names[0] if len(names) == 1 else _count(len(names), "item", "items")
                fields = [k for k in ("aliases", "tags") if any(patches[t][k] != self._item(t)[k] for t in patches)]
                message = f"item: edit {what} ({', '.join(fields + (['place'] if pairs else []))})"

            def extra(tx) -> None:
                tx.body.extend(body)
            sha = self._write_sightings(pairs, message, when, new_items=new_items, patches=patches, extra=extra,
                                        force_body=True)

        items = [{"id": iid, "name": d["name"]} for iid, d in new_items.items()]
        place = self.location_view(spots[0]) if len(spots) == 1 else None
        skipped = sum(1 for _, p in checked if p["action"] == "skip")
        return {"commit": sha, "added": n_new, "merged": len(dict.fromkeys(merged)), "skipped": skipped,
                "items": items, "place": place, "places": len(spots), "unplaced": len(unplaced),
                "done": self._bulk_done(n_new, [d["name"] for d in new_items.values()], place, len(spots),
                                        [self.store.item(i)["name"] for i in dict.fromkeys(merged)])}

    def _check_row(self, row: dict, when: datetime) -> tuple[dict, str | None]:
        """One row from the browser, checked in full: (what to do, the first problem)."""
        action = row.get("action") or "new"
        odd = [k for k in ("name", "category", "location", "home", "duplicate_of", "seen_at") if row.get(k) is not None
               and not isinstance(row[k], str)]
        if not isinstance(action, str) or odd:
            return {"action": "skip"}, f"{(odd or ['action'])[0]} has to be text."
        if action not in ACTIONS:
            return {"action": "skip"}, f"action is new, merge or skip, not “{action}”."
        if action == "skip":
            return {"action": "skip"}, None
        fields, problem = self._row_fields(row, when)
        plan = {"action": action, "fields": fields, "sighting": None, "category": None, "category_source": "manual",
                "home": None, "duplicate_of": None}
        if problem:
            return plan, problem
        if action == "merge":
            target = self.store.item(row.get("duplicate_of") or "") if isinstance(row.get("duplicate_of"), str) else None
            if not target or target.get("archived"):
                return plan, (f"“{fields['name']}” was to be the same as a thing you don't have any more. "
                              "Choose New thing or Leave out.")
            plan["duplicate_of"] = target["id"]
        else:
            category = row.get("category") or None
            if category and category not in self.categories:
                return plan, f"There's no category called “{category}”."
            if category:
                plan["category"] = category
                plan["category_source"] = "suggested" if row.get("category_suggested") else "manual"
            else:
                best = self.suggest_category(fields["name"], fields["brand"], fields["tags"])
                plan["category"] = best[0]["category"] if best and best[0]["score"] >= 0.5 else "other"
                plan["category_source"] = "suggested"
            try:
                plan["home"] = self._home_value(row.get("home") or None)
            except DomainError as exc:
                return plan, exc.detail
        if row.get("location"):
            try:
                rec = self._sighting_fields({"location": row["location"], "seen_at": fields["seen_at"]}, when)
            except DomainError as exc:
                detail = f"There's no place called “{row['location']}”." if exc.status == 404 else exc.detail
                return plan, detail
            plan["sighting"] = rec
        return plan, None

    @staticmethod
    def _bulk_done(n: int, names: list[str], place: dict | None, n_places: int, merged: list[str]) -> str:
        """"Added 5 things → Shelf 2, Garage" (the web says the same, lib/bulk.ts)."""
        from .usage import names_line
        what = names_line(names) if 0 < n <= 3 else f"{n} things"
        if n == 0:
            out = f"Updated {names_line(merged)}" if merged else "Nothing added"
            return out
        out = f"Added {what}"
        if place and n_places == 1:
            out += f" → {place['phrase']}"
        elif n_places > 1:
            out += f" in {n_places} places"
        if merged:
            out += f"; {names_line(merged)} {'was' if len(merged) == 1 else 'were'} already there"
        return out

    # ── export ──────────────────────────────────────────────────────────────
    EXPORT_COLUMNS = ("id", "name", "brand", "model", "category_path", "home", "last_seen_place", "last_seen_at",
                      "likely_place", "likely_p", "price", "currency", "purchase_date", "tags", "commit")

    def export_csv(self) -> str:
        """Everything you have (archived things left out), one row per thing, sorted by name. A pure read."""
        buf = io.StringIO()
        out = csv.writer(buf, lineterminator="\r\n")
        out.writerow(self.EXPORT_COLUMNS)
        with self._lock:
            docs = sorted(self.store.items(), key=lambda d: (d["name"].lower(), d["id"]))
            for doc in docs:
                last = doc.get("last_seen")
                top = (self.likely(doc)["likely"] or [None])[0]
                purchase = doc.get("purchase") or {}
                price = purchase.get("price")
                version = (doc.get("_version") or {}).get("commit") or ""
                out.writerow([csv_cell(v) for v in (
                    doc["id"], doc["name"], doc.get("brand") or "", doc.get("model") or "",
                    " › ".join(self.category_path(doc["category"])),
                    self.short_path(doc["home"]) if doc.get("home") else "",
                    self.short_path(last["location"]) if last else "", last["at"] if last else "",
                    self.short_path(top["location"]) if top else "", f"{top['p']:.2f}" if top else "",
                    f"{price:.2f}" if price is not None else "", purchase.get("currency") or "" if purchase else "",
                    purchase.get("date") or "", "; ".join(doc.get("tags") or []), version[:7])])
        return buf.getvalue()
