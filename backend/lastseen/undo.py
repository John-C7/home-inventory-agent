"""Undo (spec 028, ADR-0013): take back an everyday change without deleting anything from git.

Undoing a commit is a new commit that:
- appends a retraction `{"id": "x_…", "retracts": "<record id>", "item": …, "recorded_at": …}` next to
  every record the commit added to the logs (sightings, checks, uses, laundry, events), in the same day
  file, found from the commit's own patch;
- rewrites each item whose `last_seen` came from a retracted sighting, with the newest sighting that is
  left (ties: the one recorded later), exactly as `_write_sightings` would have built it;
- says what it did: `undo seen: House keys @ Kitchen / Counter`, a body line per object and the trailer
  `Undoes: <sha>`. Its kind is the kind of the change it takes back.

What can be undone is decided in one place, `_undo_problem`, for both `POST /api/commits/{sha}/undo` and
the `undoable` flag on History's rows.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import yaml

from .errors import DomainError
from .usage import names_line
from .util import human_time, iso, new_id, now, parse_dt
from .worldrepo import SAFE_REV, UNDOABLE_KINDS, commit_verb

UNDO_HOURS = 24


def is_add(row: dict) -> bool:
    """An `item: add` commit (one thing, or a bulk add, spec 035): undoing it archives what it created."""
    return row.get("kind") == "catalogue" and str(row.get("subject") or "").startswith("item: add ")


def is_place_add(row: dict) -> bool:
    """A `place: add` commit (one place, something drawn, or a template; spec 041): undoing it removes what it made."""
    return row.get("kind") == "plan" and str(row.get("subject") or "").startswith("place: add ")


def undo_subject(subject: str) -> str:
    """`seen: Wallet @ Bag` → `undo seen: Wallet @ Bag`; `moved 3 items → Bag` → `undo moved: 3 items → Bag`."""
    if ":" in subject:
        verb, rest = subject.split(":", 1)
        return f"undo {verb.strip()}:{rest}"
    verb, _, rest = subject.partition(" ")
    return f"undo {verb}: {rest}".rstrip(": ")


def last_seen_block(rec: dict) -> dict:
    """An item's `last_seen`, built from one sighting record (shared with `_write_sightings`)."""
    block = {"location": rec["location"], "at": rec["seen_at"], "source": rec["source"],
             "confidence": rec["confidence"], "sighting": rec["id"], "photo": rec.get("photo")}
    if rec.get("event"):
        block["event"] = rec["event"]
    return block


def newest_sighting(rows: list[dict]) -> dict | None:
    """The sighting `last_seen` names: the latest `seen_at`; of two at the same second, the one recorded
    later (rows come in the order they were recorded)."""
    if not rows:
        return None
    return max(enumerate(rows), key=lambda t: (parse_dt(t[1]["seen_at"]), t[0]))[1]


class UndoMixin:
    def _undo_problem(self, row: dict, state: dict | None = None, at: datetime | None = None) -> DomainError | None:
        """Why this commit can't be undone, or None when it can."""
        if row.get("undoes") or commit_verb(row["subject"]).startswith("undo"):
            return DomainError(422, "not_undoable", "An undo can't be undone. Make the change again instead.",
                               kind=row["kind"])
        add = is_add(row) or is_place_add(row)
        if row["kind"] not in UNDOABLE_KINDS and not add:
            return DomainError(422, "not_undoable",
                               "Catalogue and plan changes are undone by editing them back.", kind=row["kind"])
        state = state or self.store.undo_state([row["sha"]])[row["sha"]]
        if state["undone_by"] or (state["records"] and not state["live"]):
            return DomainError(409, "already_undone", "That change was already undone.",
                               undone_by=state["undone_by"])
        if not state["records"] and not add:
            return DomainError(422, "not_undoable", "That change didn't log anything that can be taken back.",
                               kind=row["kind"])
        if (at or now()) - parse_dt(row["at"]) > timedelta(hours=UNDO_HOURS):
            return DomainError(409, "too_old",
                               f"Changes can be undone for {UNDO_HOURS} hours, and this one is from "
                               f"{human_time(parse_dt(row['at']))}. Log where things are now instead.")
        loans = [r for r in self.store.records_of(row["sha"]) if r["log"] == "loans" and "closes" not in r
                 and not r["retracted"]]
        returned = [l for l in (self.store.loan(r["id"]) for r in loans) if l and l.get("closed_at")]
        if returned:                          # spec 034: the loan came back since; take that back first
            name = (self.store.item(returned[0]["item"]) or {}).get("name", "it")
            words = "Got it back" if returned[0]["direction"] == "out" else "Gave it back"
            return DomainError(409, "undo_return_first",
                               f"Undo “{words}” for {name} first: the loan was closed after this.",
                               return_commit=returned[0].get("closed_by"))
        if row.get("event"):
            back = self.store.returned_by(row["event"])
            if back:
                ret = self.store.event(back) or {}
                return DomainError(409, "undo_return_first",
                                   f"Undo “{ret.get('title', 'the way back')}” first: it brought these things back.",
                                   return_event=back, return_commit=ret.get("commit"))
        return None

    def undo_commit(self, sha: str, when: datetime | None = None) -> dict:
        if not SAFE_REV.fullmatch(sha or ""):
            raise DomainError(422, "validation_error",
                              "A change is named by its commit id: 7 to 40 characters, 0–9 and a–f.", field="sha")
        from .service import item_doc, item_yaml       # service imports this module
        recorded = when or now()
        with self._lock:                       # checked and written under the lock: a double tap undoes once
            row = self._commit(sha)
            problem = self._undo_problem(row, at=recorded)
            if problem:
                raise problem
            if is_place_add(row):
                return self._undo_places(row, when)
            done_ids = {r["id"] for r in self.store.records_of(row["sha"]) if r["retracted"]}
            targets = [(path, rec) for path, rec in self.repo.added_records(row["sha"])
                       if isinstance(rec.get("id"), str) and "retracts" not in rec and rec["id"] not in done_ids]
            add = is_add(row)
            created, edited = self.repo.added_and_changed(row["sha"], "items") if add else ([], [])
            if not targets and not created and not edited:
                raise DomainError(409, "already_undone", "That change was already undone.")
            gone = {rec["id"] for _, rec in targets}
            by_path: dict[str, list[dict]] = {}
            projected: list[tuple[str, dict]] = []
            for path, rec in targets:
                rx = {"id": new_id("x", recorded), "retracts": rec["id"], "recorded_at": iso(recorded)}
                if isinstance(rec.get("item"), str):
                    rx["item"] = rec["item"]
                by_path.setdefault(path, []).append(rx)
                projected.append((path.split("/", 1)[0], rx))

            # Items whose place came from a retracted sighting go back to the newest one left.
            sighted = list(dict.fromkeys(rec["item"] for path, rec in targets if path.startswith("sightings/")))
            changed: list[dict] = []
            body: list[str] = []
            restored: dict[str, dict | None] = {}
            for iid in sighted:
                doc = self.store.item(iid)
                if not doc:
                    continue
                doc = self._item(iid, allow_archived=True)
                last = doc.get("last_seen")
                if not last or last.get("sighting") not in gone:
                    body.append(f"- {doc['name']}: a sighting taken back, still {self.short_path(last['location'])}"
                                if last else f"- {doc['name']}: a sighting taken back")
                    continue
                left = [s for s in self.store.sightings_for(iid) if s["id"] not in gone]
                newest = newest_sighting(left)
                block = last_seen_block(newest) if newest else None
                changed.append({**doc, "last_seen": block})
                restored[iid] = block
                to = f"{self.short_path(block['location'])} (restored)" if block else "never seen (restored)"
                if iid not in created:                 # an added thing gets one line below: it's archived
                    body.append(f"- {doc['name']}: {self.short_path(last['location'])} → {to}")
            for path, rec in targets:
                log = path.split("/", 1)[0]
                name = (self.store.item(rec.get("item") or "") or {}).get("name", rec.get("item"))
                if log == "checks":
                    body.append(f"- {name}: not at {self.short_path(rec['location'])} (taken back)")
                elif log == "uses":
                    body.append(f"- {name}: {'wear' if row['kind'] == 'wear' else 'use'} taken back")
                elif log == "laundry":
                    body.append(f"- {name}: wash taken back")
                elif log == "searches":
                    body.append(f"- {name}: the search taken back")
                elif log == "loans":
                    who = self.locations.get(rec.get("person") or "", {}).get("name", "someone")
                    if rec.get("closes"):
                        body.append(f"- {name}: back from {who} (taken back, the loan is open again)")
                    else:
                        body.append(f"- {name}: {'lent to' if rec.get('direction') == 'out' else 'borrowed from'} "
                                    f"{who} (taken back)")

            # A borrowed thing's owner came with the loan (spec 034): put back what its file said before.
            borrowed = [rec["item"] for path, rec in targets if path.startswith("loans/") and rec.get("direction") == "in"
                        and isinstance(rec.get("item"), str)]
            parent = self.repo.parent(row["sha"])
            for iid in dict.fromkeys(borrowed):
                if not self.store.item(iid):
                    continue
                before = self.repo.cat_many([f"{parent}:items/{iid}.yaml"])[0][1] if parent else None
                owner = ((yaml.safe_load(before) or {}).get("owner") if before else None)
                current = next((d for d in changed if d["id"] == iid), None) or self._item(iid, allow_archived=True)
                if current.get("owner") != owner:
                    changed = [d for d in changed if d["id"] != iid] + [{**current, "owner": owner}]

            if add:
                changed, _archived = self._undo_add(row["sha"], created, edited, changed, body)
                if not by_path and not changed:
                    raise DomainError(409, "already_undone", "That change was already undone: those things are archived.")

            with self.repo.transaction(undo_subject(row["subject"]), when) as tx:
                tx.undoes = row["sha"]
                tx.event = row.get("event")
                tx.body.extend(body)
                for path, recs in by_path.items():
                    tx.append_jsonl(path, recs)
                for doc in changed:
                    tx.write_yaml(f"items/{doc['id']}.yaml", item_yaml(doc))
            rows = []
            if changed:
                blobs = self.repo.rev_parse_many([f"{tx.sha}:items/{d['id']}.yaml" for d in changed])
                rows = [(item_doc(d), tx.sha, b) for d, b in zip(changed, blobs)]
            self.store.add_retractions(projected, tx.sha, rows, tx.sha)
            self._search_index = None

        items = []
        touched = [rec.get("item") for _, rec in targets if isinstance(rec.get("item"), str)]
        for iid in dict.fromkeys(touched + created + edited):
            doc = self.store.item(iid) or {"id": iid, "name": iid}
            last = doc.get("last_seen")
            items.append({"id": iid, "name": doc["name"],
                          "location_phrase": self.phrase(last["location"]) if last else None})
        return {"commit": tx.sha, "undoes": row["sha"], "kind": row["kind"],
                "done": self._undo_done(row, items, restored, created), "items": items}

    def _undo_places(self, row: dict, when: datetime | None) -> dict:
        """Undoing a `place: add` (spec 041, ADR-0022): `locations.yaml` without the places that commit made. Refused
        while anything needs one of them, like deleting a place. Runs under the lock."""
        parent = self.repo.parent(row["sha"])
        before, after = ({l["id"]: l for l in yaml.safe_load(text or "[]") or []} for _, text in
                         self.repo.cat_many([f"{parent}:locations.yaml", f"{row['sha']}:locations.yaml"]))
        made = [lid for lid in after if lid not in before and lid in self.locations]
        if not made:
            raise DomainError(409, "already_undone", "Those places are gone already.")
        gone = set(made)
        tops = [self.locations[lid] for lid in made if self.locations[lid].get("parent") not in gone]
        reasons = [f"{l['name']} was added inside since" for l in self.locations.values()
                   if l.get("parent") in gone and l["id"] not in gone]
        for top in tops:
            uses = self.location_uses(top["id"])
            for n, one, many in ((uses["items"] + len(uses["archived_items"]), "thing was last seen", "things were last seen"),
                                 (uses["homes"], "thing lives", "things live"), (len(uses["routines"]), "routine goes", "routines go"),
                                 (len(uses["lists"]), "list packs", "lists pack"), (uses["loans"], "loan is", "loans are")):
                if n:
                    reasons.append(f"{n} {one if n == 1 else many} there ({top['name']})")
        if reasons:
            raise DomainError(409, "location_in_use", f"That can't be undone now: {'; '.join(reasons)}. "
                                                      "Move or change those first.")
        locs = {lid: dict(l) for lid, l in self.locations.items() if lid not in gone}
        for lid, loc in locs.items():                      # a suggested room's box, saved along the way
            was, then = before.get(lid) or {}, after.get(lid) or {}
            if then.get("geometry") and not was.get("geometry") and loc.get("geometry") == then["geometry"] and not any(
                    c.get("parent") == lid and c.get("geometry") for c in locs.values()):
                loc.pop("geometry")
        body = [f"- {self.short_path(top['id'])}: taken back" for top in tops]
        with self.repo.transaction(undo_subject(row["subject"]), when) as tx:
            tx.undoes = row["sha"]
            tx.body.extend(body)
            tx.write_yaml("locations.yaml", list(locs.values()))
        spots = sum(self.locations[lid]["kind"] == "spot" for lid in made) if len(made) > 1 else 0
        one = len(tops) == 1
        done = (f"Undone: {names_line([t['name'] for t in tops])} {'is' if one else 'are'} off the plan"
                + (f", with {'its' if one else 'their'} {spots} spot{'s' if spots != 1 else ''}" if spots else ""))
        self.store.put_list("locations", list(locs.values()), tx.sha)
        self._reload()
        return {"commit": tx.sha, "undoes": row["sha"], "kind": row["kind"], "done": done, "items": []}

    def _undo_add(self, sha: str, created: list[str], edited: list[str], changed: list[dict],
                  body: list[str]) -> tuple[list[dict], list[str]]:
        """Undoing an `item: add` (spec 035): archive each thing it created (nothing is deleted: Show archived brings it
        back) and take back the other names and tags it gave things you already had, leaving anything added since."""
        by_id = {d["id"]: d for d in changed}
        archived = []
        for iid in created:
            if not self.store.item(iid):
                continue
            doc = by_id.get(iid) or self._item(iid, allow_archived=True)
            if doc.get("archived") and iid not in by_id:
                continue
            by_id[iid] = {**doc, "archived": True}
            archived.append(iid)
            body.append(f"- {doc['name']}: archived (the add taken back)")
        parent = self.repo.parent(sha)
        specs = [s for iid in edited for s in ((f"{parent}:items/{iid}.yaml" if parent else ""), f"{sha}:items/{iid}.yaml")]
        objs = self.repo.cat_many([s for s in specs if s]) if parent else []
        for n, iid in enumerate(edited if parent else []):
            before = yaml.safe_load(objs[2 * n][1] or "") or {}
            after = yaml.safe_load(objs[2 * n + 1][1] or "") or {}
            if not self.store.item(iid):
                continue
            doc = by_id.get(iid) or self._item(iid, allow_archived=True)
            gone = {k: [v for v in after.get(k) or [] if v not in (before.get(k) or [])] for k in ("aliases", "tags")}
            new = {k: [v for v in doc.get(k) or [] if v not in gone[k]] for k in gone}
            if any(new[k] != (doc.get(k) or []) for k in new):
                by_id[iid] = {**doc, **new}
                body.append(f"- {doc['name']}: {', '.join(gone['aliases'] + gone['tags'])} taken back off it")
        return list(by_id.values()), archived

    def _undo_done(self, row: dict, items: list[dict], restored: dict[str, dict | None],
                   created: list[str] | None = None) -> str:
        """The message after an undo, in the user's words."""
        names = names_line([i["name"] for i in items])
        if is_add(row):                                            # spec 035
            made = [i["name"] for i in items if i["id"] in (created or [])]
            if not made:
                return f"Undone: the other names and tags added to {names}"
            one = len(made) == 1
            what = names_line(made) if len(made) <= 3 else f"the {len(made)} things you added"
            return (f"Undone: {what} {'is' if one else 'are'} archived. Items › Show archived brings "
                    f"{'it' if one else 'them'} back.")
        back = [i for i in items if i["id"] in restored]
        verb = commit_verb(row["subject"])
        if verb in ("lent", "borrowed", "returned", "gave back"):         # spec 034
            if verb == "lent":
                where = "; ".join(f"{b['name']} → {b['location_phrase'] or 'no place yet'}" for b in back)
                return f"Undone: the loan of {names}" + (f". {where}" if where else "")
            if verb == "borrowed":
                return f"Undone: borrowed {names}"
            if verb == "returned":
                who = next((b["location_phrase"] for b in back if b["location_phrase"]), None)
                return f"Undone: {names} {'is' if len(items) == 1 else 'are'} {who[:1].lower() + who[1:] if who else 'on loan'} again"
            return f"Undone: you have {names} again"
        if row["kind"] in ("move", "event"):
            title = ""
            if row.get("event"):
                ev = self.store.event(row["event"]) or {}
                title = f"{ev.get('title')}. " if ev.get("title") else ""
            if len(back) == 1:
                b = back[0]
                where = b["location_phrase"] or "no place yet"
                return f"Undone: {title}{b['name']} → {where}"
            if back:
                return f"Undone: {title}{len(back)} things are back where they were"
            return f"Undone: {title}the sighting of {names}" if not title else f"Undone: {title.rstrip('. ')}"
        if row["kind"] == "check" and commit_verb(row["subject"]) == "searched":
            return f"Undone: the search for {names}. It's open again."
        if row["kind"] == "check":
            return f"Undone: the “not there” check for {names}"
        if row["kind"] == "wear":
            return f"Undone: wore {names}"
        if row["kind"] == "laundry":
            return f"Undone: washed {names}"
        return f"Undone: used {names}"
