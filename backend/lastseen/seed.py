"""A sample home with about three weeks of backdated history (spec 006 SC-006-08).

Since iteration 2 it also has a floor plan (014), a small wardrobe with outfits, three weeks of
uses and wears with weekly laundry (016, 017), and two packing lists (018). Since 034 some things have a
home; there are no people or loans, so the sample's places and counts stay as they were.

Everything here is invented example data. It's committed with backdated git timestamps, so the
version history looks like a real few weeks of use. Times are relative to 'now', so the sample
never looks stale.
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta

from .lostmode import new_session
from .service import DomainError, World
from .util import now

ROOMS = {
    "Room 1": {"Desk": ["Top shelf", "Drawer 1", "Desk top"],
               "Nightstand": ["Top", "Drawer"],
               "Wardrobe": ["Top shelf", "Hanging rail"]},
    "Living room": {"Sofa": ["Side table", "Cushions"], "TV unit": ["Left drawer", "Shelf"]},
    "Kitchen": {"Counter": ["By the kettle"], "Cupboard": ["Top shelf"]},
    "Hall": {"Entry table": ["Key bowl"], "Shoe rack": [], "Coat hooks": []},
    "Bathroom": {"Cabinet": ["Middle shelf"], "Sink": ["Counter"]},
}
VIRTUAL = [("Bag", "In your bag", 30), ("Car", "In the car", 120), ("Office", "At the office", 3600),
           ("Gym", "At the gym", 3600), ("Tennis club", "At the tennis club", 3600)]
COSTS = {"Wardrobe": 60, "TV unit": 40, "Cupboard": 30}

# Floor plan in metres (x right, y down the page, z up): {name: (x, y, w, d, h, z)}
PLAN_ROOMS = {
    "Room 1": (0.0, 0.0, 3.8, 3.4, 2.5, 0), "Living room": (4.0, 0.0, 4.6, 3.8, 2.5, 0),
    "Kitchen": (8.8, 0.0, 2.8, 3.0, 2.5, 0), "Hall": (4.0, 4.0, 4.6, 1.6, 2.5, 0),
    "Bathroom": (0.0, 3.6, 2.4, 2.0, 2.5, 0),
}
PLAN_ZONES = {
    "Room 1/Desk": (0.1, 0.1, 1.4, 0.7, 0.75, 0), "Room 1/Nightstand": (3.2, 1.2, 0.5, 0.45, 0.55, 0),
    "Room 1/Wardrobe": (0.1, 2.7, 1.6, 0.6, 2.0, 0),
    "Living room/Sofa": (4.3, 2.7, 2.2, 0.9, 0.8, 0), "Living room/TV unit": (4.6, 0.1, 1.8, 0.45, 0.5, 0),
    "Kitchen/Counter": (8.9, 0.1, 2.6, 0.6, 0.9, 0), "Kitchen/Cupboard": (11.0, 1.0, 0.55, 1.2, 0.7, 1.3),
    "Hall/Entry table": (4.2, 4.1, 0.9, 0.35, 0.8, 0), "Hall/Shoe rack": (5.4, 4.1, 0.8, 0.3, 0.5, 0),
    "Hall/Coat hooks": (6.6, 4.05, 0.8, 0.12, 0.3, 1.6),
    "Bathroom/Cabinet": (0.1, 3.7, 0.6, 0.15, 0.7, 1.1), "Bathroom/Sink": (0.8, 3.7, 0.6, 0.45, 0.85, 0),
}

# The wardrobe (spec 017). Prices are invented.
GARMENTS = [
    {"name": "White tee", "category": "tops", "color": "white", "wardrobe": {"size": "M", "material": "cotton"},
     "purchase": {"price": 15, "currency": "EUR"}},
    {"name": "Black t-shirt", "category": "tops", "color": "black", "wardrobe": {"size": "M", "occasions": ["sport", "casual"]},
     "purchase": {"price": 12, "currency": "EUR"}},
    {"name": "Navy polo", "category": "tops", "color": "navy", "wardrobe": {"size": "M"},
     "purchase": {"price": 35, "currency": "EUR"}},
    {"name": "Grey hoodie", "category": "tops", "color": "grey", "wardrobe": {"size": "L", "seasons": ["autumn", "winter", "spring"]},
     "purchase": {"price": 45, "currency": "EUR"}},
    {"name": "Blue oxford shirt", "category": "tops", "color": "light blue",
     "wardrobe": {"size": "M", "occasions": ["work"]}, "purchase": {"price": 49, "currency": "EUR"}},
    {"name": "Linen shirt", "category": "tops", "color": "beige", "wardrobe": {"size": "M", "seasons": ["summer"]},
     "purchase": {"price": 39, "currency": "EUR"}},
    {"name": "Blue jeans", "category": "bottoms", "brand": "Levi's", "model": "511", "color": "blue",
     "wardrobe": {"size": "32/32", "material": "denim"}, "purchase": {"price": 89, "currency": "EUR"}},
    {"name": "Black chinos", "category": "bottoms", "color": "black", "wardrobe": {"size": "32", "occasions": ["work", "casual"]},
     "purchase": {"price": 55, "currency": "EUR"}},
    {"name": "Grey joggers", "category": "bottoms", "color": "grey", "wardrobe": {"size": "M", "occasions": ["sport", "casual"]},
     "purchase": {"price": 30, "currency": "EUR"}},
    {"name": "Rain jacket", "category": "outerwear", "color": "olive", "wardrobe": {"seasons": ["autumn", "winter", "spring"]},
     "purchase": {"price": 120, "currency": "EUR"}},
    {"name": "Navy blazer", "category": "outerwear", "color": "navy", "wardrobe": {"size": "50", "occasions": ["work", "formal"]},
     "purchase": {"price": 180, "currency": "EUR"}},
    {"name": "White sneakers", "category": "footwear", "brand": "Veja", "color": "white", "wardrobe": {"size": "43"},
     "purchase": {"price": 130, "currency": "EUR"}},
    {"name": "Brown boots", "category": "footwear", "color": "brown", "wardrobe": {"size": "43", "occasions": ["work", "casual"]},
     "purchase": {"price": 160, "currency": "EUR"}},
    {"name": "Running shoes", "category": "footwear", "brand": "Asics", "color": "blue", "wardrobe": {"size": "43.5", "occasions": ["sport"]},
     "purchase": {"price": 110, "currency": "EUR"}},
    {"name": "Wool beanie", "category": "hats-scarves", "color": "charcoal", "wardrobe": {"seasons": ["winter"]},
     "purchase": {"price": 20, "currency": "EUR"}},
]
# On the desk (spec 062). Only in the steady-week sample, so the small one keeps its counts.
DESK = [
    {"name": "Laptop", "category": "computing", "color": "light grey"}, {"name": "Monitor", "category": "computing", "color": "black"},
    {"name": "Keyboard", "category": "computing", "color": "charcoal"}, {"name": "Mouse", "category": "computing", "color": "white"},
    {"name": "Desk lamp", "category": "other", "color": "orange", "collection": "desk"},
    {"name": "Notebook", "category": "stationery", "color": "teal"}, {"name": "Fountain pen", "category": "stationery", "color": "navy"},
    {"name": "Coffee mug", "category": "kitchen", "color": "red", "collection": "desk"},
]
DESK_PLACES = {n: "Room 1/Desk/Desk top" for n in ("Laptop", "Monitor", "Keyboard", "Mouse", "Desk lamp", "Coffee mug")} | {
    "Notebook": "Room 1/Desk/Top shelf", "Fountain pen": "Room 1/Desk/Drawer 1"}
GARMENT_PLACES = {
    "White tee": "Room 1/Wardrobe/Top shelf", "Black t-shirt": "Room 1/Wardrobe/Top shelf",
    "Navy polo": "Room 1/Wardrobe/Hanging rail", "Grey hoodie": "Hall/Coat hooks",
    "Blue oxford shirt": "Room 1/Wardrobe/Hanging rail", "Linen shirt": "Room 1/Wardrobe/Hanging rail",
    "Blue jeans": "Room 1/Wardrobe/Top shelf", "Black chinos": "Room 1/Wardrobe/Hanging rail",
    "Grey joggers": "Room 1/Wardrobe/Top shelf", "Rain jacket": "Hall/Coat hooks",
    "Navy blazer": "Room 1/Wardrobe/Hanging rail", "White sneakers": "Hall/Shoe rack",
    "Brown boots": "Hall/Shoe rack", "Running shoes": "Hall/Shoe rack", "Wool beanie": "Room 1/Wardrobe/Top shelf",
}
PRICES = {"Steve Madden watch": 129, "Sony WH-1000XM5 headphones": 349, "AirPods Pro": 279,
          "Reading glasses": 95, "Sunglasses": 155, "Power bank": 35, "USB-C charger": 45}
# What a contents report shows beside a price: invented, and dated back from the day you make the sample.
BOUGHT = {"Sony WH-1000XM5 headphones": {"ago": 210, "serial": "SAMPLE-0001", "retailer": "Sample Audio", "warranty": 520},
          "AirPods Pro": {"ago": 400, "serial": "SAMPLE-0002", "retailer": "Sample Store", "warranty": 330},
          "Steve Madden watch": {"ago": 640, "retailer": "Sample Watches"},
          "Power bank": {"ago": 90, "retailer": "Sample Store", "warranty": 640}}
OUTFITS = [
    ("Office blue", ["Blue oxford shirt", "Black chinos", "Brown boots", "Navy blazer", "Steve Madden watch"], "work"),
    ("Weekend", ["White tee", "Blue jeans", "White sneakers"], "casual"),
    ("Gym", ["Black t-shirt", "Grey joggers", "Running shoes"], "sport"),
]
LISTS = [
    ("Leaving the house", ["House keys", "Wallet", "AirPods Pro", "Water bottle", "Umbrella"], "Bag"),
    ("Travel", ["Passport", "USB-C charger", "MacBook charger", "Power bank",
                "Sony WH-1000XM5 headphones", "Sunglasses"], "Bag"),
]
# Daily habits: (item, probability on a weekday, on a weekend)
HABITS = [("Steve Madden watch", 0.85, 0.5), ("Reading glasses", 0.7, 0.6), ("USB-C charger", 0.8, 0.6),
          ("AirPods Pro", 0.8, 0.5), ("Water bottle", 0.6, 0.3), ("MacBook charger", 0.5, 0.05),
          ("Sony WH-1000XM5 headphones", 0.25, 0.5), ("Power bank", 0.1, 0.2)]

ITEMS = [
    {"name": "Steve Madden watch", "brand": "Steve Madden", "model": "SM-2291 (example)",
     "category": "watches", "aliases": ["wristwatch", "gold watch"], "tags": ["gold", "leather strap"],
     "color": "gold"},
    {"name": "USB-C charger", "brand": "Anker", "model": "Nano 65W", "tags": ["65w"], "color": "white"},
    {"name": "MacBook charger", "brand": "Apple", "model": "70W USB-C", "color": "white"},
    {"name": "AirPods Pro", "brand": "Apple", "aliases": ["earbuds", "airpods"], "color": "white"},
    {"name": "House keys", "importance": "critical", "tags": ["front door", "blue keyring"]},
    {"name": "Car key fob", "brand": "Toyota", "importance": "critical"},
    {"name": "Passport", "importance": "critical", "tags": ["travel"]},
    {"name": "Wallet", "brand": "Bellroy", "color": "brown"},
    {"name": "Reading glasses", "brand": "Specsavers", "color": "black"},
    {"name": "Sunglasses", "brand": "Ray-Ban", "model": "Wayfarer"},
    {"name": "Power bank", "brand": "Anker", "model": "PowerCore 10000"},
    {"name": "Sony WH-1000XM5 headphones", "brand": "Sony", "aliases": ["noise cancelling"], "color": "black"},
    {"name": "Umbrella", "color": "navy"},
    {"name": "Water bottle", "brand": "Chilly's", "color": "green"},
    {"name": "Screwdriver set", "brand": "Wera"},
    {"name": "Gym card"},
    {"name": "Tennis racket", "brand": "Wilson", "category": "sports"},
    {"name": "Tennis balls", "brand": "Head", "category": "sports", "aliases": ["balls"]},
]

# Where some things live (spec 034): the headphones and the water bottle are away from home in the sample.
HOMES = {"Passport": "Room 1/Wardrobe/Top shelf", "House keys": "Hall/Entry table/Key bowl",
         "Car key fob": "Hall/Entry table/Key bowl", "Reading glasses": "Room 1/Nightstand/Top",
         "Screwdriver set": "Living room/TV unit/Left drawer", "Umbrella": "Hall/Coat hooks",
         "Power bank": "Room 1/Desk/Drawer 1", "Sony WH-1000XM5 headphones": "Room 1/Desk/Desk top",
         "Water bottle": "Kitchen/Counter/By the kettle"}

# Routines (spec 021): (name, kind, default place, [(item, its own place or None)])
ROUTINES = [
    ("Office by car", "trip", "Office", [("MacBook charger", None), ("AirPods Pro", None), ("Wallet", "Bag"),
                                         ("House keys", "Bag"), ("Car key fob", "Car")]),
    ("Gym", "sport", "Gym", [("Water bottle", None), ("Sony WH-1000XM5 headphones", None), ("Running shoes", None)]),
    ("Tennis", "sport", "Tennis club", [("Tennis racket", None), ("Tennis balls", None), ("Water bottle", None)]),
]
# Past runs of those routines, each followed by the way back: (routine, days ago, out, back)
ROUTINE_RUNS = [("Office by car", 9, "08:20", "18:45"), ("Gym", 8, "18:15", "19:50"),
                ("Tennis", 6, "10:00", "12:40"), ("Gym", 4, "18:20", "19:45"), ("Office by car", 2, "08:25", "18:30")]

# (item, days ago, hh:mm, place). Places are "Room/Zone/Spot", "Room/Zone" or a virtual name.
HISTORY = [
    ("Passport", 21, "10:05", "Room 1/Wardrobe/Top shelf"),
    ("Screwdriver set", 16, "18:20", "Living room/TV unit/Left drawer"),
    ("Steve Madden watch", 8, "22:10", "Room 1/Nightstand/Top"),
    ("Steve Madden watch", 7, "07:40", "Room 1/Nightstand/Top"),
    ("Steve Madden watch", 5, "07:55", "Bathroom/Cabinet/Middle shelf"),
    ("Steve Madden watch", 3, "22:30", "Room 1/Nightstand/Top"),
    ("Steve Madden watch", 1, "21:40", "Room 1/Desk/Top shelf"),
    ("USB-C charger", 6, "09:00", "Room 1/Desk/Desk top"),
    ("USB-C charger", 3, "20:15", "Living room/Sofa/Side table"),
    ("USB-C charger", 0, "08:30", "Room 1/Desk/Drawer 1"),
    ("MacBook charger", 4, "08:10", "Room 1/Desk/Desk top"),
    ("MacBook charger", 2, "08:05", "Bag"),
    ("AirPods Pro", 6, "23:00", "Room 1/Nightstand/Drawer"),
    ("AirPods Pro", 4, "18:40", "Bag"),
    ("AirPods Pro", 3, "21:10", "Living room/Sofa/Cushions"),
    ("AirPods Pro", 1, "08:15", "Bag"),
    ("House keys", 5, "18:30", "Hall/Entry table/Key bowl"),
    ("House keys", 3, "19:05", "Room 1/Desk/Desk top"),
    ("House keys", 2, "18:45", "Hall/Entry table/Key bowl"),
    ("House keys", 0, "07:50", "Hall/Entry table/Key bowl"),
    ("Car key fob", 4, "17:30", "Hall/Coat hooks"),
    ("Car key fob", 1, "19:20", "Hall/Entry table/Key bowl"),
    ("Wallet", 3, "18:50", "Hall/Entry table/Key bowl"),
    ("Wallet", 1, "08:10", "Bag"),
    ("Reading glasses", 5, "22:40", "Room 1/Nightstand/Top"),
    ("Reading glasses", 2, "21:00", "Living room/Sofa/Side table"),
    ("Reading glasses", 0, "07:30", "Room 1/Nightstand/Top"),
    ("Sunglasses", 9, "16:00", "Car"),
    ("Power bank", 7, "08:00", "Bag"),
    ("Power bank", 2, "20:30", "Room 1/Desk/Drawer 1"),
    ("Sony WH-1000XM5 headphones", 6, "10:30", "Room 1/Desk/Desk top"),
    ("Sony WH-1000XM5 headphones", 2, "19:45", "Living room/Sofa/Side table"),
    ("Umbrella", 10, "08:20", "Hall/Coat hooks"),
    ("Tennis racket", 20, "18:00", "Room 1/Wardrobe/Top shelf"),
    ("Tennis balls", 20, "18:00", "Room 1/Wardrobe/Top shelf"),
    ("Water bottle", 1, "13:00", "Kitchen/Counter/By the kettle"),
    ("Water bottle", 0, "09:15", "Bag"),
]
# (item, days ago, hh:mm, place): looked there, not found
CHECKS = [("AirPods Pro", 0, "09:30", "Bag")]
# Finished lost-mode searches (spec 043), for the map's lost-and-found layer: (item, days ago, hh:mm, looked in vain, found at).
# Only the steady-week sample has them. No find at the end means the search was given up.
SEARCHES = [
    ("House keys", 19, "07:50", ["Hall/Entry table/Key bowl", "Hall/Coat hooks"], "Living room/Sofa/Cushions"),
    ("AirPods Pro", 18, "21:10", ["Room 1/Desk/Drawer 1", "Bag"], "Living room/Sofa/Cushions"),
    ("USB-C charger", 16, "20:15", ["Room 1/Desk/Drawer 1", "Living room/TV unit/Left drawer"], "Room 1/Nightstand/Drawer"),
    ("House keys", 13, "18:55", ["Hall/Entry table/Key bowl"], "Kitchen/Counter"),
    ("Umbrella", 12, "08:05", ["Hall/Coat hooks", "Hall/Shoe rack"], None),
    ("AirPods Pro", 9, "22:05", ["Room 1/Nightstand/Top"], "Living room/Sofa/Cushions"),
    ("Power bank", 8, "07:35", ["Room 1/Desk/Drawer 1", "Bag"], "Living room/TV unit/Left drawer"),
    ("House keys", 5, "07:55", ["Hall/Entry table/Key bowl", "Kitchen/Counter"], "Living room/Sofa/Cushions"),
]


def _at(base: datetime, days: int, hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return (base - timedelta(days=days)).replace(hour=h, minute=m, second=0)


def rhythm_runs(today: datetime, days: int = 27) -> list[tuple[str, int, str, str]]:
    """A steady week for the sample (spec 047), so its patterns have something to find: the office by car on Mon, Tue
    and Thu mornings, the gym on Mon, Wed and Fri evenings, tennis on Saturday mornings. Minutes vary a little by day.
    Same shape as ROUTINE_RUNS: (routine, days ago, out, back)."""
    plan = {0: [("Office by car", 8, 20, 18, 40), ("Gym", 18, 15, 19, 45)], 1: [("Office by car", 8, 25, 18, 35)],
            2: [("Gym", 18, 10, 19, 50)], 3: [("Office by car", 8, 15, 18, 45)], 4: [("Gym", 18, 20, 19, 40)],
            5: [("Tennis", 10, 0, 12, 35)]}
    runs = []
    for d in range(days, 0, -1):
        day = today - timedelta(days=d)
        for name, oh, om, bh, bm in plan.get(day.weekday(), []):
            wiggle = (d * 7) % 11 - 5                       # −5 … +5 minutes, the same every time
            runs.append((name, d, f"{oh:02d}:{min(59, max(0, om + wiggle)):02d}",
                         f"{bh:02d}:{min(59, max(0, bm + wiggle)):02d}"))
    return runs


def seed(world: World, rhythm: bool = False) -> dict:
    """Load the sample home into an empty world. `rhythm` (the dashboard's and `make seed`'s sample) replaces the
    five scattered routine runs with four weeks of a steady week, which is what the assistant pack learns from."""
    if world.store.items(include_archived=True):
        raise DomainError(409, "not_empty", "The sample home can only be loaded into an empty world.")
    today = now()
    start = today - timedelta(days=23)
    tick = [start]

    def step(minutes: int = 3) -> datetime:
        tick[0] += timedelta(minutes=minutes)
        return tick[0]

    ids: dict[str, str] = {}
    for room, zones in ROOMS.items():
        rid = world.create_location({"name": room, "kind": "room", "parent": "home"}, step())["id"]
        ids[room] = rid
        for zone, spots in zones.items():
            zid = world.create_location({"name": zone, "kind": "zone", "parent": rid,
                                         "search_cost_s": COSTS.get(zone)}, step())["id"]
            ids[f"{room}/{zone}"] = zid
            for spot in spots:
                ids[f"{room}/{zone}/{spot}"] = world.create_location(
                    {"name": spot, "kind": "spot", "parent": zid}, step())["id"]
    for name, phrase, cost in VIRTUAL:
        ids[name] = world.create_location({"name": name, "kind": "virtual", "parent": "home",
                                           "phrase": phrase, "search_cost_s": cost}, step())["id"]

    geometry = {ids[k]: dict(zip("xywdhz", v)) for k, v in (PLAN_ROOMS | PLAN_ZONES).items()}
    world.save_plan(geometry, step())

    specs = [dict(spec) for spec in ITEMS]
    for spec in specs:
        if spec["name"] in PRICES:
            spec["purchase"] = {"price": PRICES[spec["name"]], "currency": "EUR"}
            more = BOUGHT.get(spec["name"])
            if more:
                made = now().astimezone().date()
                spec["purchase"] |= {"date": (made - timedelta(days=more["ago"])).isoformat(), "retailer": more["retailer"],
                                     "serial": more.get("serial"),
                                     "warranty_until": (made + timedelta(days=more["warranty"])).isoformat() if "warranty" in more else None}
        if spec["name"] in HOMES:
            spec["home"] = ids[HOMES[spec["name"]]]
    item_ids = {spec["name"]: world.create_item(spec, step())["id"] for spec in specs + GARMENTS + (DESK if rhythm else [])}
    outfit_ids = {name: world.create_outfit({"name": name, "items": [item_ids[i] for i in items],
                                             "occasion": occasion}, step())["id"]
                  for name, items, occasion in OUTFITS}
    for name, items, target in LISTS:
        world.create_list({"name": name, "items": [item_ids[i] for i in items], "target": ids[target]}, step())
    routine_ids = {name: world.create_routine(
        {"name": name, "kind": kind, "place": ids[place],
         "items": [{"item": item_ids[i], "to": ids[to] if to else None} for i, to in items]}, step())["id"]
        for name, kind, place, items in ROUTINES}
    last_run: dict[str, str] = {}

    events = [(_at(today, d, t), "seen", item, place) for item, d, t, place in HISTORY]
    events += [(_at(today, d, t), "check", item, place) for item, d, t, place in CHECKS]
    events += [(_at(today, 21, "09:00"), "seen", g, place) for g, place in (GARMENT_PLACES | (DESK_PLACES if rhythm else {})).items()]
    events += _usage_events(today)
    if rhythm:
        events += [(_at(today, d, t), "search", item, (looked, found)) for item, d, t, looked, found in SEARCHES]
    for name, d, out, back in (rhythm_runs(today) if rhythm else ROUTINE_RUNS):
        events += [(_at(today, d, out), "routine", name, None), (_at(today, d, back), "return", name, None)]
    events = [e for e in events if e[0] <= today]  # "today" entries later than now are skipped
    events.sort(key=lambda e: (e[0], e[1]))
    for when, kind, what, place in events:
        recorded = max(when + timedelta(minutes=1), step(1))
        if kind == "seen":
            world.record_sighting({"item": item_ids[what], "location": ids[place],
                                   "seen_at": when.isoformat()}, recorded)
        elif kind == "check":
            world.record_check({"item": item_ids[what], "location": ids[place],
                                "checked_at": when.isoformat()}, recorded)
        elif kind == "use":
            world.record_uses({"items": [item_ids[i] for i in what], "used_at": when.isoformat()}, recorded)
        elif kind == "outfit":
            world.wear_outfit(outfit_ids[what], {"worn_at": when.isoformat()}, recorded)
        elif kind == "wear":
            world.wear_items({"items": [item_ids[i] for i in what], "worn_at": when.isoformat()}, recorded)
        elif kind == "search":
            looked, found = place
            session = new_session(recorded)
            for lid in looked:
                recorded += timedelta(minutes=4)
                world.lost_stop(item_ids[what], {"session": session, "location": ids[lid], "result": "not_here"}, recorded)
            recorded += timedelta(minutes=2)
            if found:
                world.lost_stop(item_ids[what], {"session": session, "location": ids[found], "result": "found"}, recorded)
            else:
                world.lost_end(item_ids[what], {"session": session}, recorded)
        elif kind == "wash":
            world.record_washes({"items": [item_ids[i] for i in what], "washed_at": when.isoformat()}, recorded)
        elif kind == "routine":
            last_run[what] = world.run_routine(routine_ids[what], {"at": when.isoformat()}, recorded)["id"]
        elif kind == "return" and what in last_run:
            try:
                world.return_event(last_run.pop(what), {"at": when.isoformat()}, recorded)
            except DomainError:
                pass                                  # everything had moved on since
        tick[0] = recorded
    world.sample_marker.parent.mkdir(parents=True, exist_ok=True)
    world.sample_marker.write_text(json.dumps({"seeded_at": today.isoformat(), "rhythm": rhythm}) + "\n")
    return {"items": len(item_ids), "places": len(ids), "events": len(events),
            "outfits": len(outfit_ids), "lists": len(LISTS), "routines": len(routine_ids)}


def _usage_events(today: datetime) -> list[tuple]:
    """Three weeks of plausible habits, from a fixed random seed so the sample is reproducible."""
    rng = random.Random(7)
    events: list[tuple] = []
    worn_since_wash: set[str] = set()
    tops = ["White tee", "Navy polo", "Grey hoodie", "Black t-shirt"]
    for d in range(20, -1, -1):
        day = today - timedelta(days=d)
        weekend = day.weekday() >= 5
        used = [name for name, wk, we in HABITS if rng.random() < (we if weekend else wk)]
        if used:
            events.append((_at(today, d, "07:45"), "use", used, None))
        if not weekend and rng.random() < 0.45:
            events.append((_at(today, d, "08:05"), "outfit", "Office blue", None))
            worn_since_wash |= {"Blue oxford shirt", "Black chinos"}
        elif weekend and rng.random() < 0.7:
            events.append((_at(today, d, "10:30"), "outfit", "Weekend", None))
            worn_since_wash |= {"White tee", "Blue jeans"}
        else:
            top = rng.choice(tops)
            pieces = [top, rng.choice(["Blue jeans", "Black chinos"]), rng.choice(["White sneakers", "Brown boots"])]
            if rng.random() < 0.4:
                pieces.append("Rain jacket")
            events.append((_at(today, d, "08:10"), "wear", pieces, None))
            worn_since_wash |= set(pieces[:2])
        if day.weekday() in (0, 2, 4):
            events.append((_at(today, d, "18:30"), "outfit", "Gym", None))
            worn_since_wash |= {"Black t-shirt", "Grey joggers"}
        if d in (14, 7, 2) and worn_since_wash:
            events.append((_at(today, d, "20:00"), "wash", sorted(worn_since_wash), None))
            worn_since_wash = set()
    return events
