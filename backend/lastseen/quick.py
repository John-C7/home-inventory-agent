"""Quick log (spec 016 §typed input): one line of text → a proposed action → apply.

    used watch and airpods          → uses for 2 items
    wore office blue                → wear the saved outfit "Office blue"
    wore grey hoodie, black jeans   → wear 2 garments
    keys in the key bowl            → a sighting at Hall › Entry table › Key bowl
    put the passport in my bag      → a sighting at "In your bag"
    washed jeans and white tee      → laundry
    going to the gym                → run the "Gym" routine as an event (spec 021)
    going to the gym with gym card  → the Gym routine plus the gym card, and what you usually also take (032)
    off to the office by car with wallet and keys → an event moving 2 items to the Office
    back home / back from the gym   → bring back what the latest event moved
    can't find my passport          → open lost mode for the passport (spec 033); nothing is written
    lent the drill to sam till fri  → a loan to Sam, due the coming Friday (spec 034)
    sam gave back the drill         → got it back; "gave the tent back to priya" → gave it back
    borrowed priya's tent           → the tent is Priya's, borrowed
    scissors live in the drawer     → the scissors' home
    keys not in the bag             → a check: you looked and they weren't there (spec 046)

Parsing is deterministic: a leading verb picks the intent, a preposition splits off the place,
and each comma/"and" chunk is matched with the same scorer as search (spec 004). The response
always says what it understood, so the UI can show a preview before anything is written.
"""
from __future__ import annotations

import re
from datetime import datetime

from rapidfuzz import fuzz

from . import search
from .belongings import due_words, parse_due
from .errors import DomainError
from .usage import names_line
from .util import iso, local_day, now, stem, tokens

VERBS = {
    "used": "used", "use": "used", "using": "used", "took": "used", "charged": "used",
    "wore": "wore", "wear": "wore", "wearing": "wore", "worn": "wore",
    "washed": "washed", "wash": "washed", "washing": "washed", "laundered": "washed",
    "put": "seen", "left": "seen", "placed": "seen", "moved": "seen", "found": "seen",
    "saw": "seen", "seen": "seen", "pack": "seen", "packed": "seen", "dropped": "seen",
    "going": "event", "go": "event", "went": "event", "heading": "event", "off": "event",
    "leaving": "event", "drove": "event", "driving": "event", "cycled": "event", "walked": "event",
    "back": "return", "came": "return", "returned": "return", "home": "return",
}
EVENT_WITH = re.compile(r"\s+(?:with|carrying|taking|and took)\s+", re.IGNORECASE)
EVENT_PLACE = re.compile(r"\b(?:to|in|into|at|by|for)\b", re.IGNORECASE)
EVENT_FILLER = {"to", "the", "a", "my", "in", "by", "at", "for", "go", "play", "playing", "some", "from", "back", "home"}
ROUTINE_MIN = 80
PLACE_SPLIT = re.compile(r"\s+(?:is\s+|are\s+)?(?:on|in|into|inside|at|onto|under|by|near|next to|→|->)\s+",
                         re.IGNORECASE)
ITEM_SPLIT = re.compile(r"\s*(?:,|;|\+|&|\band\b|\bplus\b)\s*", re.IGNORECASE)
FILLER = {"my", "the", "a", "an", "our", "some", "today", "this", "morning", "evening", "just", "i",
          "it", "them", "back", "of", "to", "again"}
PLACE_FILLER = {"my", "the", "a", "an", "of", "our"}
# "I can't find my passport" (spec 033): the rest of the line names one thing to look for.
SEARCH_LEAD = re.compile(
    r"^(?:i\s+(?:have\s+)?lost|i've\s+lost|lost|(?:i\s+)?(?:can'?t|cannot|can\s+not)\s+find|where\s+did\s+i\s+(?:put|leave)"
    r"|(?:i'?m\s+|i\s+am\s+)?looking\s+for|help\s+me\s+find)(?=\s|$|[?.!,])", re.IGNORECASE)
SEARCH_FILLER = re.compile(r"\b(?:anywhere|at all|again|now)\b|[?!.]+", re.IGNORECASE)
# Homes and loans (spec 034). The thing and the person are matched like everything else; these only split the line.
_DUE = r"(?:\s+(?:till|until|til|by|for|due)\s+(?P<due>.+?))?"
GIVE_BACK = [re.compile(p + r"[.!]?$", re.IGNORECASE) for p in (
    r"^(?:i\s+)?(?:gave|give|took|take|brought|bring|handed)\s+back\s+(?P<item>.+?)\s+to\s+(?P<who>.+?)",
    r"^(?:i\s+)?(?:gave|give|took|take|brought|bring|handed)\s+(?P<item>.+?)\s+back\s+to\s+(?P<who>.+?)",
    r"^(?:i\s+)?returned\s+(?P<item>.+?)\s+to\s+(?P<who>.+?)")]
LEND_VERB = re.compile(r"^(?:i\s+)?(?:lent|lend|loaned|loan|gave|give)\b", re.IGNORECASE)
LEND = re.compile(r"^(?:i\s+)?(?:lent|lend|loaned|loan|gave|give)\s+(?P<item>.+?)\s+to\s+(?P<who>.+?)" + _DUE + r"[.!]?$",
                  re.IGNORECASE)
GOT_BACK = [re.compile(p + r"[.!]?$", re.IGNORECASE) for p in (
    r"^(?P<who>[\w' -]{1,40}?)\s+(?:gave|brought|handed)\s+(?:me\s+)?back\s+(?P<item>.+?)",
    r"^(?P<who>[\w' -]{1,40}?)\s+(?:gave|brought|handed)\s+(?:me\s+)?(?P<item>.+?)\s+back",
    r"^(?P<who>[\w' -]{1,40}?)\s+returned\s+(?P<item>.+?)",
    r"^(?:i\s+)?got\s+back\s+(?P<item>.+?)(?:\s+from\s+(?P<who>.+?))?",
    r"^(?:i\s+)?got\s+(?P<item>.+?)\s+back(?:\s+from\s+(?P<who>.+?))?")]
BORROW = [re.compile(p + _DUE + r"[.!]?$", re.IGNORECASE) for p in (
    r"^(?:i\s+)?borrowed\s+(?P<who>[\w -]{1,40}?)'s\s+(?P<item>.+?)",
    r"^(?:i\s+)?borrowed\s+(?P<item>.+?)\s+from\s+(?P<who>.+?)")]
# "keys not in the bag", "passport isn't in the wardrobe" (spec 046): a check, never a sighting at that place
NOT_THERE = re.compile(r"^(?:(?:looked|checked)\s+for\s+)?(?P<items>.+?),?\s+(?:(?:is|are|was|were)\s+not|isn'?t|aren'?t"
                       r"|wasn'?t|weren'?t|not)\s+(?:in|on|at|inside|under|by|near)\s+(?P<place>.+?)[.!]?$", re.IGNORECASE)
HOME = re.compile(r"^(?P<item>.+?)\s+(?:lives?|belongs?|goes|go|is kept|are kept)\s+(?:in|on|at|inside|under|by)\s+"
                  r"(?P<place>.+?)[.!]?$", re.IGNORECASE)
NOT_A_NAME = {"i", "you", "we", "they", "it", "he", "she"}
# "got back from the gym", "the kids returned from school": the way back from an event (021), not a loan
WAY_BACK = re.compile(r"^(?:from|home)\b", re.IGNORECASE)
PRONOUN = {"it", "them", "everything", "all", "that", "this"}
ITEM_MIN_SCORE = 0.5    # search score is 0–1; a name or alias hit scores ≥ 0.85
PLACE_MIN_COVER = 0.6


def _chunk_tokens(text: str, filler: set[str]) -> list[str]:
    return [t for t in tokens(text) if t not in filler]


class BelongingsQuick:
    """The quick log's homes and loans (spec 034), mixed into QuickMixin below."""

    def _person_guess(self, text: str) -> tuple[dict | None, str | None]:
        """({id, name, new}, None) for a typed name, or (None, the problem)."""
        try:
            pid, name, new = self.resolve_person(text)
        except DomainError as exc:
            return None, exc.detail
        return {"id": pid, "name": name, "new": new}, None

    def _quick_belongings(self, raw: str, choices: dict | None) -> dict | None:
        text = raw.replace("’", "'").strip()
        base = {"text": raw, "items": [], "item_ids": [], "outfit": None, "place": None, "person": None, "due": None,
                "loan": None, "summary": ""}
        for rx in GIVE_BACK:
            m = rx.match(text)
            if m:
                return self._quick_return(base, m.group("item"), m.group("who"), choices, "in")
        m = LEND.match(text)
        if m:
            return self._quick_lend(base, "lend", m.group("item"), m.group("who"), m.group("due"), choices)
        if LEND_VERB.match(text) and not re.search(r"\bback\b", text, re.IGNORECASE):
            return base | {"intent": "lend", "problems": ["Say who has it, e.g. “lent the drill to Sam”."], "ready": False}
        for rx in GOT_BACK:
            m = rx.match(text)
            if (m and (m.groupdict().get("who") or "").strip().lower() not in NOT_A_NAME
                    and not WAY_BACK.match(m.group("item").strip())):
                return self._quick_return(base, m.group("item"), m.groupdict().get("who"), choices, "out")
        for rx in BORROW:
            m = rx.match(text)
            if m:
                return self._quick_lend(base, "borrow", m.group("item"), m.group("who"), m.group("due"), choices)
        m = HOME.match(text)
        if m and m.group("item").strip().lower() not in NOT_A_NAME:      # "we go in the car" is a trip
            place = self.match_place(m.group("place"))
            if place and place["id"] != "elsewhere":
                return self._quick_home(base, m.group("item"), place, choices)
        return None

    def _rows(self, item_text: str, choices: dict | None) -> list[dict]:
        return [self._match_item(c, choices) for c in ITEM_SPLIT.split(item_text) if c and c.strip()]

    def _quick_lend(self, base: dict, intent: str, item_text: str, who: str, due_text: str | None,
                    choices: dict | None) -> dict:
        rows = self._rows(item_text, choices)
        ids = self._row_ids(rows)
        person, problem = self._person_guess(who)
        problems = [problem] if problem else []
        due = None
        if due_text:
            d = parse_due(due_text, now().astimezone().date())
            if d is None:
                problems.append(f"Didn't understand the date “{due_text.strip()}”. Try “till Friday” or “until 9 Oct”.")
            else:
                due = d.isoformat()
        unmatched = [r["text"] for r in rows if not r["match"]]
        if not ids:
            problems.append("No items matched. Try the name you gave it." if not unmatched else
                            f"Didn't recognise: {', '.join(unmatched)}. Add it first, then lend it.")
        elif unmatched:
            problems.append(f"Didn't recognise: {', '.join(unmatched)}.")
        open_loans = self.store.open_loans_by_item()
        for iid in ids:
            doc = self.store.item(iid) or {}
            loan = open_loans.get(iid)
            if loan:
                who_has = self.locations.get(loan["person"], {}).get("name", "someone")
                problems.append(f"{doc.get('name', iid)} is already {'with' if loan['direction'] == 'out' else 'borrowed from'} "
                                f"{who_has}.")
            owner = doc.get("owner")
            if owner and (intent == "lend" or (person and owner != person["id"])):
                problems.append(f"{doc.get('name', iid)} is {self.locations.get(owner, {}).get('name', 'someone')}'s.")
        names = names_line([(self.store.item(i) or {"name": i})["name"] for i in ids])
        parts = []
        if person:
            parts.append(f"Lend {names} to {person['name']}" if intent == "lend" else f"Borrowed {names} from {person['name']}")
            if person["new"]:
                parts.append(f"new person: {person['name']}")
        if due:
            parts.append(f"{'back by' if intent == 'lend' else 'give back by'} {due_words(due)}")
        return base | {"intent": intent, "items": rows, "item_ids": ids, "person": person, "due": due,
                       "summary": " · ".join(parts), "problems": problems, "ready": not problems}

    def _quick_return(self, base: dict, item_text: str, who: str | None, choices: dict | None, direction: str) -> dict:
        """"got the drill back (from sam)" (`direction` out: a thing you lent) or "gave the tent back to priya" (in: a
        thing you borrowed)."""
        words = [t for t in tokens(item_text) if t not in FILLER]
        person, problem = (self._person_guess(who) if who and who.strip() else (None, None))
        every = self.store.loans(open_only=True)
        open_loans = [l for l in every if l["direction"] == direction]
        rows, loan = [], None
        if not words or set(words) <= PRONOUN:
            mine = [l for l in open_loans if person and l["person"] == person["id"]]
            if len(mine) == 1:
                loan = mine[0]
                rows = [{"text": item_text.strip(), "match": self._quick_item(loan["item"], score=1.0), "alternatives": []}]
        else:
            rows = self._rows(item_text, choices)
            ids = self._row_ids(rows)
            loan = next((l for l in reversed(open_loans) if ids and l["item"] == ids[0]), None)
        ids = [loan["item"]] if loan else self._row_ids(rows)
        problems = []
        if problem and not loan:
            problems.append(problem)
        if not ids:
            problems.append("Say what came back, e.g. “got the drill back”.")
        elif not loan:
            name = (self.store.item(ids[0]) or {"name": ids[0]})["name"]
            other = next((l for l in every if l["item"] == ids[0]), None)
            who_ = self.locations.get(other["person"], {}).get("name", "them") if other else ""
            problems.append(f"{name} isn't on loan, so there's nothing to get back." if not other else
                            f"You lent {name} to {who_}: say “got the {name.lower()} back”." if direction == "in" else
                            f"{name} is {who_}'s: say “gave the {name.lower()} back to {who_}”.")
        elif person and person["id"] != loan["person"]:
            has = self.locations.get(loan["person"], {}).get("name", "someone")
            problems.append(f"{(self.store.item(loan['item']) or {}).get('name', 'It')} is "
                            f"{'with' if loan['direction'] == 'out' else 'from'} {has}, not {person['name']}.")
        summary = ""
        if loan:
            name = (self.store.item(loan["item"]) or {"name": loan["item"]})["name"]
            has = self.locations.get(loan["person"], {}).get("name", "someone")
            if loan["direction"] == "out":
                doc = self.store.item(loan["item"]) or {}
                to = next((p for p in (doc.get("home"), loan.get("from")) if p and p in self.locations), None)
                summary = f"Got {name} back from {has}" + (f" → {self.phrase(to)}" if to else "")
            else:
                summary = f"Gave {name} back to {has}"
        brief = ({"id": loan["id"], "direction": loan["direction"], "person": loan["person"],
                  "person_name": self.locations.get(loan["person"], {}).get("name")} if loan else None)
        return base | {"intent": "loan_return", "items": rows, "item_ids": ids, "person": person, "loan": brief,
                       "summary": summary, "problems": problems, "ready": not problems}

    def _quick_home(self, base: dict, item_text: str, place: dict, choices: dict | None) -> dict:
        rows = self._rows(item_text, choices)
        ids = self._row_ids(rows)
        unmatched = [r["text"] for r in rows if not r["match"]]
        problems = []
        if not ids:
            problems.append("No items matched. Try the name you gave it.")
        if unmatched:
            problems.append(f"Didn't recognise: {', '.join(unmatched)}.")
        names = [(self.store.item(i) or {"name": i})["name"] for i in ids]
        lives = "lives" if len(names) == 1 else "live"
        # where each one lived before, so the dashboard's Undo can put that back (a home is a catalogue edit)
        was = {i: (self.store.item(i) or {}).get("home") for i in ids}
        return base | {"intent": "home", "items": rows, "item_ids": ids, "place": place, "was": was,
                       "summary": f"{names_line(names)} {lives} at {place['phrase']}" if ids else "",
                       "problems": problems, "ready": not problems}

    def _apply_belongings(self, parsed: dict, when: datetime | None) -> dict:
        intent, ids = parsed["intent"], parsed["item_ids"]
        names = names_line([(self.store.item(i) or {"name": i})["name"] for i in ids])
        if intent == "home":
            result = self.set_homes(ids, parsed["place"]["id"], when)
            return {"applied": True, "commit": result["commit"],
                    "done": f"{names} {'lives' if len(ids) == 1 else 'live'} at {parsed['place']['phrase']}"}
        if intent == "loan_return":
            result = self.return_loan(parsed["loan"]["id"], {}, when)
            who = parsed["loan"]["person_name"] or "them"
            done = (f"Got {names} back → {result['phrase']}" if parsed["loan"]["direction"] == "out"
                    else f"Gave {names} back to {who}")
            return {"applied": True, "commit": result["commit"], "done": done}
        person = parsed["person"]
        result = self.lend({"items": ids, "person": person["id"] or person["name"],
                            "direction": "out" if intent == "lend" else "in", "due": parsed["due"]}, when)
        who = result["person"]["name"]
        done = (f"Lent {names} to {who}" if intent == "lend" else f"Borrowed {names} from {who}") + \
            (f" · back by {due_words(parsed['due'])}" if parsed["due"] else "")
        return {"applied": True, "commit": result["commit"], "done": done}


class QuickMixin(BelongingsQuick):
    # ── matching helpers ────────────────────────────────────────────────────
    def match_place(self, text: str) -> dict | None:
        """Best place for a phrase. Scores how much of the query a place's words cover, then how much
        of the place's words the query covers, so 'desk' → the Desk zone but 'desk top shelf' → the spot."""
        q = [t for t in tokens(text) if t not in PLACE_FILLER]
        if not q:
            return None
        best, best_key = None, (0.0, 0.0, 0)
        for lid, loc in self.locations.items():
            if loc["kind"] in ("home", "person"):      # a person is never where you put something (spec 034)
                continue
            words = set()
            for anc in self.ancestors(lid):
                if self.locations[anc]["kind"] != "home":
                    words |= set(tokens(self.locations[anc]["name"]))
            if loc.get("phrase"):
                words |= set(tokens(loc["phrase"])) - PLACE_FILLER
            words = {stem(w) for w in words}
            hits = sum(1 for t in q if stem(t) in words or any(
                len(t) > 3 and fuzz.ratio(stem(t), w) >= 85 for w in words))
            cover_q = hits / len(q)
            cover_p = hits / max(1, len(words))
            key = (round(cover_q, 3), round(cover_p, 3), len(self.ancestors(lid)))
            if cover_q >= PLACE_MIN_COVER and key > best_key:
                best, best_key = lid, key
        if not best:
            return None
        return {"id": best, "phrase": self.phrase(best), "score": best_key[0]}

    def match_container(self, text: str, *, exact_only: bool = False) -> dict | None:
        """Match an active container item (`is_container=True`) by exact id/name/alias, or fuzzy if allowed."""
        raw = " ".join(str(text or "").split()).strip(" .!,?")
        if not raw:
            return None
        stripped = " ".join(t for t in tokens(raw) if t not in PLACE_FILLER)
        keys = {k for k in (raw.casefold(), stripped.casefold()) if k}
        containers = [d for d in self.store.items() if not d.get("archived") and d.get("is_container")]
        if not containers:
            return None
        exact = []
        for d in containers:
            names = [d["id"], d["name"], *(d.get("aliases") or [])]
            cand_keys = set()
            for n in names:
                ns = " ".join(str(n).split()).strip()
                if ns:
                    cand_keys.add(ns.casefold())
                    s_n = " ".join(t for t in tokens(ns) if t not in PLACE_FILLER)
                    if s_n:
                        cand_keys.add(s_n.casefold())
            if keys & cand_keys:
                exact.append(d)
        if len(exact) == 1:
            d = exact[0]
            return {"id": d["id"], "name": d["name"], "phrase": f"Inside {d['name']}",
                    "is_container": True, "score": 1.0}
        if exact_only or not stripped:
            return None
        scored = []
        for d in containers:
            best_s = 0.0
            for n in [d["name"], *(d.get("aliases") or [])]:
                s = fuzz.token_set_ratio(stripped.casefold(), str(n).casefold()) / 100.0
                if s > best_s:
                    best_s = s
            if best_s >= 0.85:
                scored.append((best_s, d))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        if len(scored) == 1 or (len(scored) >= 2 and scored[0][0] - scored[1][0] >= 0.1):
            best_s, d = scored[0]
            return {"id": d["id"], "name": d["name"], "phrase": f"Inside {d['name']}",
                    "is_container": True, "score": round(best_s, 3)}
        return None

    def _quick_item(self, iid: str, **extra) -> dict:
        doc = self.store.item(iid) or {"name": iid, "category": None}
        return {"id": iid, "name": doc["name"], "category": doc.get("category"), **extra}

    def _match_item(self, chunk: str, choices: dict | None = None) -> dict:
        """The best thing for one chunk, and up to two close alternatives. A choice for this chunk's
        text (spec 029: the person picked an alternative, or "+ both") replaces the fuzzy match; the
        fuzzy top match then becomes an alternative, so it can be picked back."""
        words = _chunk_tokens(chunk, FILLER)
        text = " ".join(words)
        row = {"text": chunk.strip(), "match": None, "alternatives": []}
        picked = (choices or {}).get(row["text"])
        good = []
        if text:
            _, hits = search.score(self._index(), text, limit=4)
            good = [h for h in hits if h.score >= ITEM_MIN_SCORE]
        if picked:
            ids = list(dict.fromkeys([picked] if isinstance(picked, str) else picked))
            row["match"] = self._quick_item(ids[0], score=1.0, chosen=True)
            if ids[1:]:
                row["also"] = [self._quick_item(i) for i in ids[1:]]
            row["alternatives"] = [self._quick_item(h.item_id) for h in good[:3] if h.item_id not in ids][:2]
        elif good:
            top = good[0]
            row["match"] = self._quick_item(top.item_id, score=round(top.score, 2))
            row["alternatives"] = [self._quick_item(h.item_id) for h in good[1:3] if h.score >= top.score * 0.8]
        return row

    def _check_choices(self, choices: dict | None) -> dict:
        """Every chosen id must be a thing you track (not archived): 422 `unknown_item` otherwise."""
        for text, picked in (choices or {}).items():
            for iid in ([picked] if isinstance(picked, str) else picked):
                doc = self.store.item(iid) if isinstance(iid, str) else None
                if not doc or doc.get("archived"):
                    raise DomainError(422, "unknown_item", f"There's no thing called '{iid}' to log for “{text}”.",
                                      field="choices")
        return choices or {}

    @staticmethod
    def _row_ids(rows: list[dict]) -> list[str]:
        ids = []
        for r in rows:
            if r["match"]:
                ids += [r["match"]["id"], *(a["id"] for a in r.get("also") or [])]
        return list(dict.fromkeys(ids))

    def _match_outfit(self, text: str) -> dict | None:
        q = " ".join(_chunk_tokens(text, FILLER))
        best, best_score = None, 0
        for oid, o in self.outfits.items():
            if o.get("archived"):
                continue
            s = fuzz.token_sort_ratio(q, o["name"].lower())
            if s > best_score:
                best, best_score = o, s
        return {"id": best["id"], "name": best["name"]} if best and best_score >= 85 else None

    # ── the parser ──────────────────────────────────────────────────────────
    def quick_parse(self, text: str, choices: dict | None = None) -> dict:
        choices = self._check_choices(choices)
        raw = " ".join(str(text or "").split())
        if not raw:
            raise DomainError(422, "validation_error", "Type what you used, wore, washed or put somewhere.")
        if len(raw) > 300:
            raise DomainError(422, "validation_error", "Keep it under 300 characters.")
        lead = SEARCH_LEAD.match(raw.replace("’", "'"))
        if lead:
            return self._quick_search(raw, raw[lead.end():], choices)
        missing = NOT_THERE.match(raw.replace("’", "'"))
        if missing:
            return self._quick_not_there(raw, missing["items"], missing["place"], choices)
        belongs = self._quick_belongings(raw, choices)
        if belongs:
            return belongs
        words = raw.split(" ")
        verb = VERBS.get(words[0].lower().strip(":"))
        if verb in ("event", "return"):
            return self._quick_event(raw, verb, " ".join(words[1:]), choices)
        body = " ".join(words[1:]) if verb else raw
        # "put X in the bag", "keys in the key bowl", "put passport in travel pouch":
        # split off the place or container at the last preposition that matches.
        place, container, item_text = None, None, body
        if verb in (None, "seen"):
            splits = list(reversed(list(PLACE_SPLIT.finditer(body))))
            for m in splits:
                target_text = body[m.end():]
                exact_box = self.match_container(target_text, exact_only=True)
                if exact_box:
                    container, item_text = exact_box, body[:m.start()]
                    break
                candidate = self.match_place(target_text)
                if candidate:
                    place, item_text = candidate, body[:m.start()]
                    break
            if not place and not container:
                for m in splits:
                    fuzzy_box = self.match_container(body[m.end():], exact_only=False)
                    if fuzzy_box:
                        container, item_text = fuzzy_box, body[:m.start()]
                        break
        intent = verb or ("seen" if (place or container) else "used")
        outfit = self._match_outfit(item_text) if intent == "wore" else None
        chunks = [] if outfit else [c for c in ITEM_SPLIT.split(item_text) if c and c.strip()]
        rows = [self._match_item(c, choices) for c in chunks]
        matched = [r["match"] for r in rows if r["match"]]
        unmatched = [r["text"] for r in rows if not r["match"]]
        if intent in ("used", "wore"):
            # "already logged today ×1" (spec 029): live uses of the match on today's local day
            today = local_day(iso(now()))
            for r in rows:
                if r["match"]:
                    r["used_today"] = len(self.store.uses(item=r["match"]["id"], day_from=today, day_to=today))
        problems = []
        if intent == "seen" and not place and not container:
            problems.append("Say where, e.g. “keys in the key bowl”.")
        if not outfit and not matched:
            problems.append("No items matched. Try the name you gave it.")
        if unmatched:
            problems.append(f"Didn't recognise: {', '.join(unmatched)}.")
        ids = self._row_ids(rows)
        if container and ids:
            for iid in ids:
                try:
                    self._container_value(container["id"], iid)
                except DomainError as exc:
                    problems.append(exc.detail)
        names = [(self.store.item(i) or {"name": i})["name"] for i in ids]
        summary = {
            "used": f"Log a use today: {names_line(names)}",
            "wore": f"Wore {outfit['name']}" if outfit else f"Wore today: {names_line(names)}",
            "washed": f"Washed: {names_line(names)}",
            "seen": (
                f"{names_line(names)} → inside {container['name']}"
                if container
                else (f"{names_line(names)} → {place['phrase']}" if place else "")
            ),
        }[intent]
        return {"text": raw, "intent": intent, "items": rows, "item_ids": ids, "outfit": outfit,
                "place": place, "container": container, "summary": summary, "problems": problems, "ready": not problems}

    def _quick_search(self, raw: str, rest: str, choices: dict | None = None) -> dict:
        """"can't find my passport" → lost mode for it (spec 033). One thing at a time: the first one named."""
        base = {"text": raw, "intent": "search", "items": [], "item_ids": [], "outfit": None, "place": None,
                "navigate": None, "summary": ""}
        chunks = [c for c in ITEM_SPLIT.split(SEARCH_FILLER.sub(" ", rest)) if c and c.strip()]
        if not chunks:
            return base | {"problems": ["Say what you're looking for, e.g. “can't find my passport”."], "ready": False}
        row = self._match_item(chunks[0], choices)
        if not row["match"]:
            return base | {"items": [row], "problems": [f"Didn't recognise: {row['text']}."], "ready": False}
        iid = row["match"]["id"]
        return base | {"items": [row], "item_ids": [iid], "summary": f"Help me find {row['match']['name']}",
                       "navigate": f"#/lost/{iid}", "problems": [], "ready": True}

    def _quick_not_there(self, raw: str, item_text: str, place_text: str, choices: dict | None = None) -> dict:
        """"keys not in the bag" → a check for each thing (spec 046): it moves the guess away from there."""
        base = {"text": raw, "intent": "check", "outfit": None}
        words = item_text.split(" ")
        if words and VERBS.get(words[0].lower()) == "seen":         # "found keys not in…" reads as the keys
            item_text = " ".join(words[1:])
        rows = [self._match_item(c, choices) for c in ITEM_SPLIT.split(item_text) if c and c.strip()]
        place = self.match_place(place_text)
        ids = self._row_ids(rows)
        unmatched = [r["text"] for r in rows if not r["match"]]
        problems = []
        if not place:
            problems.append(f"Didn't recognise the place “{place_text}”.")
        elif place["id"] in ("home", "elsewhere"):
            problems.append("Say a room or a place inside it.")
        if not ids:
            problems.append("No items matched. Try the name you gave it.")
        if unmatched:
            problems.append(f"Didn't recognise: {', '.join(unmatched)}.")
        names = [(self.store.item(i) or {"name": i})["name"] for i in ids]
        summary = f"{names_line(names)}: not {not_there_words(place['phrase'])}" if place and ids else ""
        return base | {"items": rows, "item_ids": ids, "place": place, "summary": summary, "problems": problems,
                       "ready": not problems}

    def _match_routine(self, text: str) -> dict | None:
        q = " ".join(t for t in tokens(text) if t not in EVENT_FILLER)
        if not q:
            return None
        best, score = None, 0
        for r in self.routines.values():
            name = " ".join(t for t in tokens(r["name"]) if t not in EVENT_FILLER)
            s_ = max(fuzz.token_set_ratio(q, name), fuzz.ratio(q, name))
            if s_ > score:
                best, score = r, s_
        return {"id": best["id"], "name": best["name"]} if best and score >= ROUTINE_MIN else None

    def _quick_event(self, raw: str, verb: str, body: str, choices: dict | None = None) -> dict:
        """'going to the gym', 'off to the office by car with wallet and keys', 'back home'."""
        base = {"text": raw, "intent": verb, "items": [], "item_ids": [], "outfit": None, "place": None,
                "routine": None, "event": None, "moves": [], "forgot": []}
        if verb == "return":
            target = None
            topic = " ".join(t for t in tokens(body) if t not in EVENT_FILLER)
            for ev in self.store.events(200):
                view = self.event_view(ev)
                if not view["can_return"]:
                    continue
                if not topic or fuzz.token_set_ratio(topic, ev["title"].lower()) >= ROUTINE_MIN:
                    target = view
                    break
            if not target:
                return base | {"summary": "", "ready": False,
                               "problems": ["Nothing to bring back: no recent event left things away."]}
            back = [m for m in target["moves"] if m["returnable"]]       # exactly what return_event moves
            return base | {"event": {"id": target["id"], "title": target["title"]},
                           "item_ids": [m["item"] for m in back],
                           "summary": f"Back from {target['title']}: {names_line([m['name'] for m in back])} "
                                      "go back where they were", "problems": [], "ready": True}
        head, with_items = (EVENT_WITH.split(body, maxsplit=1) + [""])[:2]
        head = head.strip()
        routine = self._match_routine(head)
        place = None
        parts = [p.strip() for p in EVENT_PLACE.split(head) if p.strip()]
        for part in parts:
            place = self.match_place(part)
            if place and self.locations[place["id"]]["kind"] != "home":
                break
            place = None
        if not place and routine:
            rid = self.routines[routine["id"]].get("place")
            place = {"id": rid, "phrase": self.phrase(rid), "score": 1.0} if rid else None
        rows = [self._match_item(c, choices) for c in ITEM_SPLIT.split(with_items) if c and c.strip()] if with_items else []
        ids = self._row_ids(rows)
        unmatched = [r["text"] for r in rows if not r["match"]]
        moves: list[dict] = []
        if routine:
            # "going to the gym with water bottle" is the Gym routine plus the water bottle (spec 032): the routine's
            # things go where it sends them, the extra things to the place typed (else the routine's place).
            doc = self.routines[routine["id"]]
            moves = [{"item": r["item"], "to": r["to"] or doc["place"]} for r in doc["items"]
                     if not (self.store.item(r["item"]) or {}).get("archived")
                     and not self.is_person(((self.store.item(r["item"]) or {}).get("last_seen") or {}).get("location"))]
            extra_to = (place or {}).get("id") or doc["place"] or next((m["to"] for m in moves if m["to"]), None)
            have = {m["item"] for m in moves}
            moves += [{"item": i, "to": extra_to} for i in ids if i not in have]
            ids = [m["item"] for m in moves]
        elif place:
            moves = [{"item": i, "to": place["id"]} for i in ids]
        problems = []
        if not ids:
            problems.append("Say what you took, e.g. “going to the gym with water bottle and gym card”, "
                            "or save a routine first.")
        if ids and not place and not routine:
            problems.append("Say where you went, e.g. “to the office”.")
        if unmatched:
            problems.append(f"Didn't recognise: {', '.join(unmatched)}.")
        title = EVENT_WITH.split(raw, maxsplit=1)[0].strip().rstrip(".")
        title = title[:1].upper() + title[1:]
        names = [(self.store.item(i) or {"name": i})["name"] for i in ids]
        target = routine["name"] if routine else (place["phrase"] if place else "")
        # What you'd probably miss (spec 032): the same leaving guard as a routine's dry run.
        forgot = self.leaving_check(moves, (place or {}).get("id") or (self.routines[routine["id"]]["place"] if routine else None),
                                    routine["id"] if routine else None) if moves and not problems else []
        return base | {"routine": routine, "place": place, "item_ids": ids, "moves": moves, "forgot": forgot,
                       "items": rows, "title": title[:80],
                       "summary": f"Event “{title[:80]}”: {names_line(names)} → {target}" if ids else "",
                       "problems": problems, "ready": not problems}

    def quick(self, text: str, apply: bool = False, when: datetime | None = None, choices: dict | None = None) -> dict:
        if apply and not self._in_gate():           # what it understood is still so when it saves (spec 055)
            with self.saving():
                return self.quick(text, True, when, choices)
        parsed = self.quick_parse(text, choices)
        if not apply:
            return parsed | {"applied": False}
        if not parsed["ready"]:
            raise DomainError(422, "not_understood", " ".join(parsed["problems"]), parsed=parsed)
        intent, ids = parsed["intent"], parsed["item_ids"]
        if intent == "search":
            return parsed | {"applied": False, "commit": None}      # lost mode opens; nothing is written
        if intent == "check":
            commit = None
            for iid in ids:
                commit = self.record_check({"item": iid, "location": parsed["place"]["id"]}, when)["commit"]
            return parsed | {"applied": True, "commit": commit, "done": parsed["summary"]}
        if intent in ("lend", "borrow", "loan_return", "home"):
            return parsed | self._apply_belongings(parsed, when)
        names = names_line([(self.store.item(i) or {"name": i})["name"] for i in ids])
        if intent == "return":
            result = self.return_event(parsed["event"]["id"], {}, when)
            n = len(result.get("moves") or [])
            return parsed | {"applied": True, "commit": result.get("commit"),
                             "event": {"id": result["id"], "title": result["title"]},
                             "done": f"{result['title']}: {n} {'thing' if n == 1 else 'things'} went back"}
        if intent == "event":
            if parsed["routine"]:
                doc = self._routine(parsed["routine"]["id"])        # exactly what the preview listed, as one event
                result = self.create_event({"title": parsed["title"], "kind": doc["kind"], "place": doc["place"],
                                            "moves": parsed["moves"], "source": "typed", "routine": doc["id"]}, when)
            else:
                result = self.create_event({"title": parsed["title"], "kind": "trip", "place": parsed["place"]["id"],
                                            "items": ids, "source": "typed"}, when)
            title = parsed["routine"]["name"] if parsed["routine"] else result["title"]
            return parsed | {"applied": True, "commit": result.get("commit"),
                             "event": {"id": result["id"], "title": result["title"]},
                             "done": run_done(title, result.get("moved", len(ids)), result.get("already_there", 0))}
        done = {"used": f"Used today: {names}", "washed": f"Washed {names}",
                "wore": f"Wore {parsed['outfit']['name']}" if parsed["outfit"] else f"Wore today: {names}",
                "seen": (
                    f"{names} → inside {parsed['container']['name']}"
                    if parsed.get("container")
                    else (f"{names} → {parsed['place']['phrase']}" if parsed["place"] else names)
                )}[intent]
        if intent == "used":
            result = self.record_uses({"items": ids, "source": "typed"}, when)
        elif intent == "wore":
            result = (self.wear_outfit(parsed["outfit"]["id"], {}, when) if parsed["outfit"]
                      else self.wear_items({"items": ids}, when))
        elif intent == "washed":
            result = self.record_washes({"items": ids}, when)
        elif parsed.get("container"):
            result = self.container_items(parsed["container"]["id"], {"action": "put", "items": ids}, when)
        elif len(ids) == 1:
            result = self.record_sighting({"item": ids[0], "location": parsed["place"]["id"]}, when)
        else:
            result = self.record_bulk({"items": ids, "location": parsed["place"]["id"], "source": "manual"}, when)
        return parsed | {"applied": True, "commit": result.get("commit"), "done": done}


def not_there_words(phrase: str) -> str:
    """"in your bag" for "In your bag", "at Drawer 1 of the desk, Room 1" for a spot (spec 046's "not in")."""
    head = phrase.split(" ", 1)[0].lower()
    return phrase[:1].lower() + phrase[1:] if head in ("in", "at", "on", "with") else f"at {phrase}"


def run_done(title: str, moved: int, already: int) -> str:
    """"Gym: 2 moved, 1 already there", the words the dashboard uses for a run (web/src/lib/copy.ts)."""
    parts = [f"{moved} moved" if moved > 0 or already == 0 else None,
             f"{already} already there" if already > 0 else None]
    return f"{title}: {', '.join(p for p in parts if p)}"

