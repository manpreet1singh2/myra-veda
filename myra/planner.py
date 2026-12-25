"""Turns each day's schedule into posts: 5 Reels, 5 Stories, 1 carousel, 1 Short, and a weekly film on Sundays.

Feed trends steer the coming week: they tilt the schedule, pick the Reel that carries the theme and add one line to its caption."""
import datetime as dt
import json
import re
from zoneinfo import ZoneInfo

from . import captions, db, products, rss, settings, world

SLOTS = [  # preferred activities -> formats, in slot order
    (["skincare", "stretch", "journal", "breakfast", "wake"], {"skincare": "skincare", "stretch": "wellness"}, "morning-diary"),
    (["dress", "transit"], {"transit": "in-transit"}, "ootd"),
    (["tutor", "case", "familybiz", "strategy", "sketch", "arrive", "reading"], {"familybiz": "business-diary", "strategy": "business-diary", "arrive": "hotel-concept"}, "study-diary"),
    (["explore", "gallery", "browse", "golden", "walk"], {"gallery": "interiors", "browse": "shopping-diary"}, "destination-diary"),
    (["dinner", "family", "culture", "packing", "pages", "night"], {"dinner": "fine-dining", "family": "fine-dining", "culture": "transition", "packing": "packing", "pages": "reflection"}, "evening-diary"),
]
STORY_ACTS = [["breakfast", "wake", "journal"], ["lunch", "transit"], ["reading", "familybiz", "strategy", "arrive"], ["golden", "walk", "pilates"], ["night", "pages"]]
STORY_FORMATS = {"golden": "destination-diary", "walk": "destination-diary", "pilates": "wellness", "lunch": "fine-dining", "transit": "in-transit", "reading": "study-diary", "familybiz": "business-diary",
                 "strategy": "business-diary", "arrive": "hotel-concept", "night": "evening-diary", "pages": "reflection", "packing": "packing"}
SHOT_VARIANTS = ["wide establishing frame, full figure, 35mm lens", "medium portrait from the waist up, 50mm lens, natural expression",
                 "close portrait, 85mm lens, shallow depth of field, soft eye contact", "candid three-quarter view, slight movement, 50mm lens",
                 "seated or leaning full-length composition, 35mm lens"]
LIGHT = {"morning": "soft early window light", "midday": "clear diffused daylight", "golden": "low warm golden-hour side light", "evening": "warm practical lamps and soft shadows"}
STUDY = ("reading", "case", "tutor", "sketch")
LEAD = 5       # minutes between a moment and the earliest post about it
FORMAT_FOR = {"wake": "morning-diary", "journal": "morning-diary", "breakfast": "morning-diary", "skincare": "skincare", "stretch": "wellness", "pilates": "wellness",
              "tutor": "study-diary", "case": "study-diary", "sketch": "study-diary", "reading": "study-diary", "familybiz": "business-diary", "strategy": "business-diary",
              "dress": "ootd", "transit": "in-transit", "depart": "in-transit", "inflight": "in-transit", "packing": "packing", "lunch": "fine-dining", "dinner": "fine-dining", "family": "fine-dining", "explore": "destination-diary",
              "golden": "destination-diary", "walk": "destination-diary", "gallery": "interiors", "browse": "shopping-diary", "arrive": "hotel-concept", "culture": "transition",
              "pages": "reflection", "night": "evening-diary"}


def _light(at):
    h = int(at[:2])
    return LIGHT["morning" if h < 11 else "midday" if h < 17 else "golden" if h < 19 else "evening"]


def photo_times() -> list:
    """The hourly photo slots, e.g. 08:00, 09:00 ... 23:00."""
    p = settings.cfg().get("photos") or {}
    if not p.get("hourly"):
        return []
    first, last = p.get("first", "08:00"), p.get("last", "23:00")
    return [f"{h:02d}:{first[3:5]}" for h in range(int(first[:2]), int(last[:2]) + 1)]


def shots(entry, day, n, key, skip=()):
    r = world.rng("shots", day, key)
    wd = settings.load("fashion/wardrobe.yaml")
    o = world.outfits()[entry["outfit"]]
    indian = any(w in o["description"] for w in ("sari", "kurta", "lehenga", "anarkali", "bandhgala"))
    jew = r.choice([j for j in wd["jewellery"] if indian or "jhumka" not in j])
    hair = world.rng("hair", day, entry["outfit"]).choice(wd["hair"])
    order = ([v for v in r.sample(SHOT_VARIANTS, len(SHOT_VARIANTS)) if v not in skip] or SHOT_VARIANTS)[:n]      # `skip`: angles this moment was already shown from
    return [{"scene": world.scene(entry), "outfit": o["description"], "hair": hair, "jewellery": jew, "camera": v, "light": _light(entry["at"])} for v in order]


def _local(day, hhmm):
    return dt.datetime.combine(day, dt.time.fromisoformat(hhmm), ZoneInfo(settings.cfg()["timezone"])).isoformat()


def _shift(hhmm, minutes):
    m = max(0, min(23 * 60 + 55, int(hhmm[:2]) * 60 + int(hhmm[3:5]) + minutes))      # stays inside the day
    return f"{m // 60:02d}:{m % 60:02d}"


def _not_before(moment, hhmm):
    """A post never goes out before the moment it shows. If the slot is too early, it waits until just after."""
    if moment <= _shift(hhmm, -LEAD):
        return hhmm
    late = _shift(moment, 10)
    return _shift(late, -int(late[3:]) % 5)          # on the next five-minute mark


def _choose(sched, prefs, r, avoid, prefer=frozenset(), at=None):
    """The moment a post shows: one this slot likes that has already happened when the post goes out.
    Returns the entry and whether it is one of the slot's own kind (if not, the format follows the moment)."""
    past = [e for e in sched if at is None or e["at"] <= _shift(at, -LEAD)]
    have = [e for e in past if e["activity"] in prefs and e["activity"] not in avoid]
    liked = [e for e in have if e["activity"] in prefer]
    if liked:
        return liked[0], True
    if have:
        return r.choice(have[:3]), True
    fresh = [e for e in past if e["activity"] not in avoid]
    if fresh:
        return fresh[-1], False                 # nothing new that this slot likes has happened: the latest moment not shown yet
    again = [e for e in past if e["activity"] in prefs]
    if again:
        return r.choice(again[:3]), True        # everything so far has been shown: one of its own, a second time
    return (past[-1] if past else sched[0]), False


def current_themes() -> list:
    """Up to three themes that at least three of the last week's headlines were about. Empty when feeds are off or unread.
    The bar is there because a theme can end up in a public caption as "this week's" story."""
    t = settings.cfg().get("trends", {})
    return [x["theme"] for x in rss.trends(7) if x["count"] >= t.get("min_headlines", 3)][:3] if t.get("enabled", True) else []


def day_lines(sched) -> list:
    """Six lines for the schedule Story."""
    pick = [0, 3, 6, 8, 10, 11] if len(sched) >= 12 else sorted({round(i * (len(sched) - 1) / 5) for i in range(6)})
    return [f"{sched[i]['at']}  {sched[i]['title']}" for i in pick]


def plan_day(day: dt.date, themes=()) -> int:
    """Idempotent: planning the same day twice never creates a second set of posts."""
    c, n = settings.cfg(), 0
    prefer = frozenset(captions.THEME_ACTIVITY[t] for t in themes if t in captions.THEME_ACTIVITY)
    sched = world.build_schedule(day, prefer)
    r = world.rng("plan", day)
    used, memo = set(), {}          # memo: the recent captions, kept in hand while the day is written

    def add(slot, kind, fmt, entry, at, nshots, parent=None, trend=None, product=None, extra=None, skip=()):
        nonlocal n
        if db.one("SELECT id FROM posts WHERE day=? AND slot=?", (day.isoformat(), slot)):
            return None
        if parent:      # a Short is its Reel, word for word: the film already carries that Reel's on-screen line
            w = db.one("SELECT hook,caption,hashtags,alt_text,location_label,voiceover,format,trend FROM posts WHERE id=?", (parent,))
            fmt, trend = w.pop("format"), w.pop("trend")
        else:
            w = captions.write(fmt, entry, day, salt=slot, trend=trend, product=product, extra=extra, photo=kind == "photo", memory=memo)
            trend = w["trend"]
        pid = db.run("""INSERT OR IGNORE INTO posts(day,slot,kind,format,title,dest,outfit,activity,scheduled_at,hook,caption,hashtags,alt_text,location_label,voiceover,shots,parent_id,seed,trend,product_id,extra)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (day.isoformat(), slot, kind, fmt, entry["title"], entry["dest"], entry["outfit"], entry["activity"], _local(day, _not_before(entry["at"], at)), w["hook"], w["caption"], w["hashtags"],
             w["alt_text"], w["location_label"], w["voiceover"], json.dumps(shots(entry, day, nshots, slot, skip)), parent, world.rng("seed", day, slot).randrange(1, 2**31),
             trend, product and product["id"], json.dumps(extra, default=str) if extra else None))
        n += 1
        return pid

    # ---- Reels: decide all five first, so a trend or a product can claim the one it fits ----
    specs = []
    for i in range(c["daily"]["reels"]):
        prefs, special, default = SLOTS[i % len(SLOTS)]
        when = c["reel_times"][i % len(c["reel_times"])]
        e, own = _choose(sched, prefs, r, used, prefer, when)
        used.add(e["activity"])
        fmt = special.get(e["activity"], default) if own else FORMAT_FOR.get(e["activity"], default)
        if fmt == "destination-diary" and day.toordinal() % 3 == 0:
            fmt = "travel-guide"
        specs.append({"entry": e, "format": fmt, "trend": None, "product": None, "at": when})
    recent = {x["product_id"] for x in db.rows("SELECT product_id FROM posts WHERE product_id IS NOT NULL AND day>=? AND day<=?", ((day - dt.timedelta(21)).isoformat(), (day + dt.timedelta(21)).isoformat()))}
    fresh = sorted((p for p in products.listing() if not p["stale"] and p["id"] not in recent), key=lambda p: p["id"])
    if fresh and day.toordinal() % 4 == 1 and len(specs) >= 3:      # a verified product becomes a study piece, each one at most once in three weeks
        e = next((x for x in sched if x["activity"] in STUDY and x["at"] <= _shift(specs[2]["at"], -LEAD)), specs[2]["entry"])
        specs[2] = {"entry": e, "format": "product-feature", "trend": None, "product": fresh[0], "at": specs[2]["at"]}
    yesterday = {x["trend"] for x in db.rows("SELECT trend FROM posts WHERE day=? AND trend IS NOT NULL", ((day - dt.timedelta(1)).isoformat(),))}
    turn = day.toordinal() % len(themes) if themes else 0
    for t in [x for x in list(themes[turn:]) + list(themes[:turn]) if x not in yesterday]:      # themes take turns, and never two days running
        look = captions.THEME_OUTFIT.get(t)
        hit = next((s for s in specs if s["format"] in captions.THEME_FORMATS.get(t, []) and s["format"] != "product-feature"
                    and not (look and s["format"] in ("ootd", "transition", "fine-dining") and not re.search(look, world.outfits()[s["entry"]["outfit"]]["description"]))), None)
        if hit:
            hit["trend"] = t
            break
    short_parent = None
    for i, s in enumerate(specs):
        slot = f"reel-{i + 1}"
        pid = add(slot, "reel", s["format"], s["entry"], s["at"], c["video"]["shots_per_reel"], trend=s["trend"], product=s["product"])
        if i == 3 % len(specs):
            short_parent = pid or db.one("SELECT id FROM posts WHERE day=? AND slot=?", (day.isoformat(), slot))["id"]

    # ---- Stories: the first one is the day's schedule ----
    told = set()
    for i in range(c["daily"]["stories"]):
        when = c["story_times"][i % len(c["story_times"])]
        e, own = _choose(sched, STORY_ACTS[i % 5], r, told, at=when)
        told.add(e["activity"])
        if i == 0:
            w = world.where(day)
            add("story-1", "story", "schedule-story", e, when, 1,
                extra={"lines": day_lines(sched), "n": len(sched), **({"to": world.dest(w["dest"])["name"]} if w["travel_from"] else {})})
        else:
            add(f"story-{i + 1}", "story", STORY_FORMATS.get(e["activity"]) or FORMAT_FOR.get(e["activity"], "morning-diary"), e, when, 1)
    if c["daily"]["carousels"]:
        e, own = _choose(sched, ["golden", "explore", "dress"], r, set(), at=c["carousel_time"])
        add("carousel-1", "carousel", "ootd" if e["activity"] == "dress" else "travel-guide" if own else FORMAT_FOR.get(e["activity"], "travel-guide"), e, c["carousel_time"], 4)
    if c["daily"]["shorts"] and short_parent:
        parent = db.one("SELECT activity,scheduled_at FROM posts WHERE id=?", (short_parent,))
        e = next(x for x in sched if x["activity"] == parent["activity"])
        add("short-1", "short", "", e, max(c.get("short_time", "19:00"), _shift(parent["scheduled_at"][11:16], 5)), 0, parent=short_parent)

    # ---- A photo on the hour: the latest moment that is over and has not been shown, else a second look at one ----
    cap, shown, angles = (c.get("photos") or {}).get("max_per_moment", 2), {}, {}
    for t in photo_times():
        slot = f"photo-{t[:2]}"
        had = db.one("SELECT activity,shots FROM posts WHERE day=? AND slot=?", (day.isoformat(), slot))
        if had:                                     # planned on an earlier run: count it, so a re-plan stays idempotent
            shown[had["activity"]] = shown.get(had["activity"], 0) + 1
            angles.setdefault(had["activity"], []).extend(x["camera"] for x in json.loads(had["shots"] or "[]"))
            continue
        past = [e for e in sched if e["at"] <= _shift(t, -LEAD)]
        fresh = lambda es: [e for e in es if shown.get(e["activity"], 0) < cap]
        pool = fresh([e for e in past if e["at"] >= _shift(t, -240)]) or fresh(past)
        if not pool:
            continue                                # nothing left to show (a morning spent in the air): no photo this hour
        least = min(shown.get(e["activity"], 0) for e in pool)
        e = [x for x in pool if shown.get(x["activity"], 0) == least][-1]
        add(slot, "photo", FORMAT_FOR.get(e["activity"], "morning-diary"), e, t, 1, skip=tuple(angles.get(e["activity"], ())))
        shown[e["activity"]] = shown.get(e["activity"], 0) + 1
        made = db.one("SELECT shots FROM posts WHERE day=? AND slot=?", (day.isoformat(), slot))
        angles.setdefault(e["activity"], []).extend(x["camera"] for x in json.loads(made["shots"]))

    # ---- Sunday: one long film of the week before ----
    first = max(day - dt.timedelta(7), world.universe()["epoch"])
    if c["daily"].get("weekly") and day.weekday() == 6 and first < day:
        places = []
        for i in range((day - first).days):
            name = world.dest(world.where(first + dt.timedelta(i))["dest"])["name"]
            if name not in places:
                places.append(name)
        add("weekly-1", "weekly", "weekly", sched[0], "11:00", 0, extra={"places": places, "start": first})
    return n


def plan(start: dt.date, days: int, today=None) -> int:
    today = today or dt.datetime.now().astimezone().date()
    world.ensure_itinerary(start + dt.timedelta(days + 10))
    themes, reach = current_themes(), settings.cfg().get("trends", {}).get("days_ahead", 7)
    total = 0
    for i in range(days):
        day = start + dt.timedelta(i)
        total += plan_day(day, themes if 0 <= (day - today).days <= reach else ())     # "this week" is only said about this week
    db.log("info", "planner", f"Planned {total} new posts from {start} for {days} days" + (f", steered by: {', '.join(themes)}" if themes else ""))
    return total


def export_csv(target, start, days):
    import csv
    end = (start + dt.timedelta(days)).isoformat()
    rows = db.rows("SELECT day,slot,kind,format,title,dest,outfit,scheduled_at,hook,caption,hashtags,alt_text,location_label,trend FROM posts WHERE day>=? AND day<? ORDER BY scheduled_at", (start.isoformat(), end))
    with open(target, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def repetition_report(start, days):
    end = (start + dt.timedelta(days)).isoformat()
    p = db.rows("SELECT * FROM posts WHERE day>=? AND day<? AND kind='reel' ORDER BY scheduled_at", (start.isoformat(), end))
    hooks = [x["hook"] for x in p]
    bodies = [re.sub(r"#\w+", "", x["caption"]) for x in p]
    dup = len(bodies) - len(set(bodies))
    return {"reels": len(p), "destinations": len({x["dest"] for x in p}), "outfits": len({x["outfit"] for x in p}), "formats": len({x["format"] for x in p}),
            "unique_hooks": len(set(hooks)), "identical_captions": dup}
