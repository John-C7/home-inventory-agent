"""The real product behind a thing (spec 067, ADR-0038): its code and shop links, the words that ask your own AI app to find them, and its
answer read back. lastseen opens no address and asks no service: a link is checked by its form alone, and an answer is only a proposal.

`product` on an item is `{code, links: [{url, title, similar}]}`. The rules for an address (`clean_url`) are copied in
`web/src/lib/product.ts` and `mobile/src/core/product.ts`; `backend/tests/fixtures/links.json` holds the three to the same answers."""
from __future__ import annotations

import json
import re
from urllib.parse import quote, urlsplit

from . import closet
from .errors import DomainError
from .savegate import saves

MAX_LINKS, MAX_URL, MAX_TITLE, MAX_CODE = 6, 800, 120, 40
MAX_THINGS = 10                 # in one message: more, and an AI app starts to skip some
MAX_ANSWER = 200_000

_TRACKING = re.compile(r"^(utm_\w+|gclid|gbraid|wbraid|dclid|fbclid|msclkid|srsltid|ttclid|yclid|igshid|mc_cid|mc_eid|_ga|_gl)$", re.I)
_HOST = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+([a-z]{2,63}|xn--[a-z0-9-]{2,59})$")
_AT_HOME = (".local", ".localhost", ".internal", ".lan", ".home", ".home.arpa", ".ts.net", ".test", ".invalid")
_URL = re.compile(r"^(https?)://([^/?#@:]+)(/[^?#]*)?(?:\?([^#]*))?(?:#.*)?$", re.I)
_BAD = re.compile(r"[\s\x00-\x1f\x7f<>\"'`\\{}|^]")


def _clean(text) -> str:
    return " ".join(str(text or "").split())


def clean_url(text) -> str | None:
    """An ordinary public web address without what shops add to follow you, or None."""
    text = str(text or "").strip()
    if not text or _BAD.search(text):
        return None
    if "://" not in text[:12]:
        text = "https://" + text
    m = _URL.match(text)
    if not m:
        return None
    scheme, host = m.group(1).lower(), m.group(2).lower()
    if not _HOST.match(host) or host.endswith(_AT_HOME):
        return None
    kept = [q for q in (m.group(4) or "").split("&") if q and not _TRACKING.match(q.split("=")[0])]
    # Letters of other languages become what a browser would send. What's encoded already stays.
    rest = re.sub(r"[^\x00-\x7f]+", lambda x: quote(x.group(0), errors="replace"), (m.group(3) or "/") + ("?" + "&".join(kept) if kept else ""))
    out = f"{scheme}://{host}{rest}"
    return out if len(out) <= MAX_URL else None


def shop_of(url: str) -> str:
    return re.sub(r"^(www\d?|m|shop|store)\.(?=.+\.)", "", urlsplit(url).hostname or "")


def product(value) -> dict | None:
    """`product` as it's kept, or a DomainError that says what's wrong. None: nothing in it."""
    if not value:
        return None
    links: list[dict] = []
    for n, row in enumerate(value.get("links") or []):
        url = clean_url(row.get("url"))
        if not url:
            raise DomainError(422, "bad_link", "That isn't a web address of a shop. It looks like https://shop.com/the-thing.", field="product", index=n)
        if any(k["url"] == url for k in links):
            continue
        links.append({"url": url, "title": _clean(row.get("title"))[:MAX_TITLE] or None, "similar": True if row.get("similar") else None})
    if len(links) > MAX_LINKS:
        raise DomainError(422, "too_many_links", f"A thing holds up to {MAX_LINKS} links. Remove one first.", field="product")
    code = _clean(value.get("code"))[:MAX_CODE] or None
    if not code and not links:
        return None
    return {k: v for k, v in (("code", code), ("links", [{k: v for k, v in l.items() if v} for l in links])) if v}


def link_of(doc: dict) -> str | None:
    """The page to buy this very thing again. A similar one doesn't count."""
    return next((l["url"] for l in (doc.get("product") or {}).get("links") or [] if not l.get("similar")), None)


def about(doc: dict, link: bool = True) -> str:
    """What the product is, for an AI app: nothing about you, your home or what you paid. Empty when nothing is known."""
    p = doc.get("product") or {}
    make = " ".join(x for x in (_clean(doc.get("brand")), _clean(doc.get("model"))) if x)
    said = [make and f"it's {make}", (m := _clean((doc.get("wardrobe") or {}).get("material"))) and f"made of {m}",
            p.get("code") and f"product code {p['code']}", link and (url := link_of(doc)) and f"sold at {url}"]
    return ", ".join(s for s in said if s)


# ── asking an AI app ──────────────────────────────────────────────────────────
_FORM = ('{"id": "ls0000000", "match": "same", "title": "name on the page", "brand": "", "model": "", "code": "", "url": "https://…"}')


def words(rows: list[dict]) -> str:
    """The words that ask an AI app to find these things in shops. `rows` are {name, color, tag, about}."""
    one = len(rows) == 1
    lines = []
    for n, r in enumerate(rows, 1):
        colour = r.get("color") or ""
        what = r["name"] + (f" ({colour})" if colour and colour.lower() not in r["name"].lower() else "")
        lines.append(f"{n}. id ls{r['tag']}: {what}" + (f"; {r['about']}" if r.get("about") else ""))
    return (f"Search the web for {'this thing' if one else f'these {len(rows)} things'} I own, so I can buy {'it' if one else 'them'} again or show a friend. "
            f"{'Its photo is' if one else 'Their photos are, in this order,'} in this chat.\n\n" + "\n".join(lines) + "\n\n"
            "How to look\n"
            "- Start from the photo: logo, label, lettering, stitching, sole, buttons, shape. Then search by brand, model or code, and by what you see.\n"
            "- Prefer the brand's own product page, then a shop that has it now.\n"
            '- "same" only if you can see that it is this very product in this colour. "similar" if you\'re not sure, or it isn\'t sold any more and this is the '
            'closest. "none" if you find nothing good: that\'s better than a guess.\n'
            "- Give only an address that you opened in this search. Never write one from memory.\n\n"
            "What to give me\n"
            f"One code block with one line for each thing, up to three lines if there are good choices, exactly in this form, and leave empty what you don't know:\n{_FORM}\n"
            "After it, one short sentence for each thing: what made you sure.")


def _objects(text: str) -> list[dict]:
    """Every JSON object with an id in a text. An AI app puts them in a list, one per line, or among sentences."""
    decoder, out, at, misses = json.JSONDecoder(), [], 0, 0
    while (at := text.find("{", at)) >= 0 and misses < 2000:
        try:
            value, end = decoder.raw_decode(text, at)
        except (ValueError, RecursionError):
            value = None
        if isinstance(value, dict) and "id" in value:
            out.append(value)
            at = end
        else:
            misses, at = misses + 1, at + 1
    return out


def read(text: str, tags: list[str]) -> tuple[list[dict], set[str], int]:
    """(the finds, tags it says it found nothing for, how many it gave that can't be used)."""
    found, none, refused, seen = [], set(), 0, set()
    # Some apps turn the quotes of code into curly ones.
    for row in _objects(text) or _objects(re.sub("[“”„]", '"', text).replace("\u00a0", " ")):
        m = re.fullmatch(r"\s*(?:ls)?-?([0-9a-f]{7})\s*", str(row.get("id") or ""), re.I)
        tag = m.group(1).lower() if m else None
        match = str(row.get("match") or "").strip().lower()
        if tag not in tags:
            refused += tag != "0000000"
            continue
        if match == "none" or not row.get("url"):
            none.add(tag)
            continue
        # [the page](https://…) and <https://…> are how a chat writes an address
        url = clean_url(re.sub(r"^\[[^\]]*\]\((.*)\)$|^<(.*)>$", lambda x: x.group(1) or x.group(2) or "", str(row["url"]).strip()))
        if not url:
            refused += 1
            continue
        if (tag, url) in seen:
            continue
        seen.add((tag, url))
        said = {k: _clean(row.get(k) if isinstance(row.get(k), (str, int)) else "") for k in ("title", "brand", "model", "code")}
        found.append({"tag": tag, "url": url, "similar": match != "same", "title": said["title"][:MAX_TITLE], "brand": said["brand"][:80],
                      "model": said["model"][:80], "code": said["code"][:MAX_CODE]})
    return found, none - {f["tag"] for f in found}, refused


class ProductsMixin:
    def _things_to_find(self, ids: list[str]) -> list[dict]:
        ids = list(dict.fromkeys(ids or []))
        if not 1 <= len(ids) <= MAX_THINGS:
            raise DomainError(422, "validation_error", f"Look for 1–{MAX_THINGS} things at a time.", field="items")
        return [self._item(i) for i in ids]

    def product_words(self, data: dict) -> dict:
        self.sync_if_stale()
        docs = self._things_to_find(data.get("items"))
        return {"words": words([{"name": d["name"], "color": d.get("color"), "tag": closet.garment_tag(d["id"]),
                                 "about": about(d, link=False) if data.get("details") else ""} for d in docs])}

    def product_read(self, data: dict) -> dict:
        """What an AI app's answer says about these things. Writes nothing."""
        self.sync_if_stale()
        docs = {closet.garment_tag(d["id"]): d for d in self._things_to_find(data.get("items"))}
        found, none, refused = read(data.get("text") or "", list(docs))
        if not found and not none:
            raise DomainError(422, "no_finds", "There are no products in that. Copy the whole answer, with the block of lines that start with {\"id\"."
                              if not refused else "Nothing in that can be used: it's about other things, or its addresses aren't web pages.")
        out = []
        for f in found:
            doc = docs[f["tag"]]
            have = {l["url"] for l in (doc.get("product") or {}).get("links") or []}
            out.append({"item": doc["id"], "name": doc["name"], "similar": f["similar"], "link": {"url": f["url"], "title": f["title"] or None},
                        "have": f["url"] in have,
                        # only what's empty, and only from the very product
                        **{k: f[k] if f[k] and not f["similar"] and not now else None
                           for k, now in (("brand", doc.get("brand")), ("model", doc.get("model")), ("code", (doc.get("product") or {}).get("code")))}})
        return {"found": out, "missing": [docs[t]["name"] for t in docs if t in none], "refused": refused}

    @saves
    def product_accept(self, data: dict, when=None) -> dict:
        """The finds you said yes to, in one commit. Yours stays: a brand, model or code is only filled in when there's none."""
        docs, before = {}, []
        for n, row in enumerate(data.get("rows") or []):
            iid = row.get("item")
            if iid not in docs:
                doc = docs[iid] = self._item(iid)
                before.append({"item": iid, "brand": doc.get("brand") or "", "model": doc.get("model") or "", "product": doc.get("product")})
            doc, p = docs[iid], docs[iid].get("product") or {}
            link = {"url": row.get("url"), "title": row.get("title"), "similar": row.get("similar")}
            links = [l for l in p.get("links") or [] if l["url"] != clean_url(row.get("url"))]
            # The very product goes before the similar ones: it's what Buy again opens.
            links = [*links, link] if row.get("similar") else [l for l in links if not l.get("similar")] + [link] + [l for l in links if l.get("similar")]
            try:
                doc["product"] = product({"code": p.get("code") or row.get("code"), "links": links})
            except DomainError as exc:
                exc.extra["index"] = n
                raise
            for key in ("brand", "model"):
                doc[key] = doc.get(key) or _clean(row.get(key))[:80]
        if not docs:
            raise DomainError(422, "validation_error", "Nothing to keep: the list is empty.")
        rows = list(docs.values())
        what = rows[0]["name"] if len(rows) == 1 else f"{len(rows)} things"
        return {"commit": self._write_items(rows, f"item: product {what}", when), "before": before}
