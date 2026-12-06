"""Default category taxonomy and the keyword-based category suggester (spec 001)."""
from __future__ import annotations

from rapidfuzz import fuzz

from .util import stem, tokens

ROOT_STICKINESS_HOURS = 48.0
ROOT_SEARCH_RECALL = 0.85

# id, name, parent, icon, keywords, stickiness_hours, search_recall
_DEFAULTS = [
    ("electronics", "Electronics", None, "chip", [], None, None),
    ("chargers-cables", "Chargers & cables", "electronics", "plug",
     ["charger", "cable", "usb", "usb-c", "adapter", "power bank", "powerbank", "magsafe",
      "lightning", "hdmi", "plug", "dongle"], 24, 0.8),
    ("audio", "Audio", "electronics", "headphones",
     ["earbuds", "airpods", "headphones", "headset", "speaker", "buds", "earphones"], 24, 0.75),
    ("computing", "Computing", "electronics", "laptop",
     ["laptop", "macbook", "mouse", "keyboard", "ssd", "hard drive", "usb stick", "tablet",
      "ipad", "kindle", "e-reader", "trackpad"], 72, 0.9),
    ("wearables", "Wearables", "electronics", "band",
     ["smartwatch", "apple watch", "fitbit", "garmin", "galaxy watch", "fitness band",
      "smart ring"], 24, 0.75),
    ("accessories", "Accessories", None, "tag", [], None, None),
    ("watches", "Watches", "accessories", "watch", ["watch", "wristwatch", "chronograph"], 24, 0.75),
    ("jewellery", "Jewellery", "accessories", "ring",
     ["ring", "necklace", "bracelet", "earring", "chain", "pendant"], 72, 0.6),
    ("eyewear", "Eyewear", "accessories", "glasses",
     ["glasses", "sunglasses", "spectacles", "shades", "contact lenses", "lens case"], 12, 0.8),
    ("wallets-cards", "Wallets & cards", "accessories", "wallet",
     ["wallet", "card holder", "purse", "credit card", "debit card", "gym card", "travel card"], 12, 0.85),
    ("bags", "Bags", "accessories", "bag",
     ["bag", "backpack", "tote", "pouch", "laptop bag", "suitcase", "duffel"], 48, 0.95),
    ("keys-access", "Keys & access", None, "key",
     ["key", "keys", "key fob", "fob", "car key", "badge", "access card"], 12, 0.8),
    ("documents", "Documents", None, "file",
     ["passport", "certificate", "visa", "id card", "licence", "license", "transcript", "folder",
      "documents"], 720, 0.9),
    ("clothing", "Clothing", None, "shirt", ["clothes", "garment"], 72, 0.9),
    ("tops", "Tops", "clothing", "shirt",
     ["shirt", "t-shirt", "tshirt", "tee", "polo", "blouse", "sweater", "jumper", "hoodie",
      "sweatshirt", "cardigan", "top", "kurta"], None, None),
    ("bottoms", "Bottoms", "clothing", "trousers",
     ["jeans", "trousers", "chinos", "shorts", "skirt", "joggers", "leggings", "pants"], None, None),
    ("outerwear", "Outerwear", "clothing", "coat",
     ["jacket", "coat", "blazer", "parka", "raincoat", "gilet", "windbreaker", "fleece"], None, None),
    ("footwear", "Footwear", "clothing", "shoe",
     ["shoes", "sneakers", "trainers", "boots", "sandals", "loafers", "heels", "slippers"], None, None),
    ("hats-scarves", "Hats, scarves & gloves", "clothing", "hat",
     ["scarf", "cap", "hat", "gloves", "beanie", "mittens"], None, None),
    ("personal-care", "Personal care", None, "bottle",
     ["medicine", "tablets", "inhaler", "perfume", "razor", "trimmer", "toothbrush", "lip balm"], 72, 0.85),
    ("tools", "Tools", None, "wrench",
     ["screwdriver", "hammer", "tape", "measuring tape", "scissors", "drill", "allen key", "pliers",
      "torch", "flashlight"], 168, 0.85),
    ("stationery", "Stationery", None, "pen",
     ["pen", "pencil", "notebook", "stapler", "marker", "highlighter", "diary", "planner"], 48, 0.8),
    ("kitchen", "Kitchen & bottles", None, "cup",
     ["bottle", "water bottle", "flask", "lunchbox", "mug", "tumbler", "thermos"], 24, 0.9),
    ("sports", "Sports", None, "ball",
     ["racket", "ball", "yoga mat", "dumbbell", "skipping rope", "goggles", "gym bag"], 168, 0.9),
    ("other", "Other", None, "box", [], None, None),
]


# Wardrobe behaviour (spec 017): which outfit slot a category fills, and how many wears before a wash.
# Both inherit down the tree like stickiness; 0 means "never needs washing" (shoes, watches).
_WARDROBE = {
    "tops": ("top", 1), "bottoms": ("bottom", 4), "outerwear": ("outer", 12),
    "footwear": ("shoes", 0), "hats-scarves": ("extra", 8), "clothing": (None, 3),
    "accessories": ("extra", 0),
}


def default_categories() -> list[dict]:
    out = []
    for cid, name, parent, icon, kw, stick, recall in _DEFAULTS:
        cat = {"id": cid, "name": name, "parent": parent, "icon": icon, "keywords": list(kw),
               "stickiness_hours": stick, "search_recall": recall}
        if cid in _WARDROBE:
            cat["slot"], cat["wash_after_wears"] = _WARDROBE[cid]
        out.append(cat)
    return out


def _contains_phrase(stems: list[str], target: list[str]) -> bool:
    """Is the stemmed phrase `target` a run of the stemmed words `stems`?"""
    n = len(target)
    return any(stems[i:i + n] == target for i in range(len(stems) - n + 1))


def prepare(categories: list[dict], paths: dict[str, list[str]] | None = None) -> list[tuple]:
    """Tokenise every category's keywords and name once, for suggesting many items in a row (B-14):
    [(category, path, [(keyword, its tokens, their stems)], name stems)]."""
    out = []
    for cat in categories:
        kws = [(kw, t, [stem(w) for w in t]) for kw in cat.get("keywords") or [] if (t := tokens(kw))]
        out.append((cat, (paths or {}).get(cat["id"], [cat["name"]]), kws,
                    {stem(t) for t in tokens(cat["name"])} - {"and"}))
    return out


def suggest(categories: list[dict], name: str, brand: str = "", tags: list[str] | None = None,
            paths: dict[str, list[str]] | None = None, limit: int = 3, prepared: list[tuple] | None = None
            ) -> list[dict]:
    """Score each category against the item's words.

    A matching keyword phrase scores 0.6 for one word, 0.8 for two, 1.0 for three or more, so
    'apple watch' (wearables) beats 'watch' (watches). A near-miss single word (typo) scores 0.5,
    a match on the category's own name 0.55, and each extra distinct keyword hit adds 0.05.
    `prepared` (from `prepare()`) replaces `categories` and `paths`.
    """
    text = tokens(" ".join([name or "", brand or "", " ".join(tags or [])]))
    if not text:
        return []
    stems = [stem(t) for t in text]
    text_stems = set(stems)
    out = []
    for cat, path, keywords, name_words in prepared if prepared is not None else prepare(categories, paths):
        hits: list[tuple[float, str]] = []
        for kw, kw_tokens, kw_stems in keywords:
            if _contains_phrase(stems, kw_stems):
                hits.append((min(1.0, 0.6 + 0.2 * (len(kw_tokens) - 1)), kw))
            elif len(kw_tokens) == 1 and len(kw_tokens[0]) >= 4:
                best = max(fuzz.ratio(kw_tokens[0], t) for t in text)
                if best >= 88:
                    hits.append((0.5, kw))
        if name_words & text_stems:
            hits.append((0.55, cat["name"].lower()))
        if not hits:
            continue
        hits.sort(reverse=True)
        score = min(1.0, hits[0][0] + 0.05 * (len({kw for _, kw in hits}) - 1))
        out.append({
            "category": cat["id"],
            "path": path,
            "score": round(score, 3),
            "reason": f'matched "{hits[0][1]}"',
        })
    out.sort(key=lambda s: (-s["score"], s["category"]))
    return out[:limit]
