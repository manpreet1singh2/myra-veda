"""Where Myra is, and what her day looks like. Deterministic, continuous and season-aware."""
import datetime as dt
import random
import re
from functools import lru_cache

from . import db, settings

D = dt.date
ACTIVITIES = {
    # id: (title, [earliest, latest] start minutes, place, occasion, scene)
    "wake":      ("Slow wake-up", (390, 440), "bedroom", "morning", "just awake, sitting at the edge of the bed opening the curtains, soft early light"),
    "skincare":  ("Skincare and ten quiet minutes", (445, 475), "bedroom", "morning", "gently pressing cream into her cheek at a small mirror, bare natural skin"),
    "stretch":   ("Mobility and breathwork", (445, 475), "gym", "fitness", "seated on a mat in an easy stretch, eyes calm"),
    "journal":   ("Journal before the phone", (445, 475), "courtyard", "morning", "writing in a linen notebook with a cup of tea"),
    "breakfast": ("Breakfast with a view", (480, 515), "dining", "morning", "at a breakfast table with fruit, eggs and coffee, looking to the side"),
    "tutor":     ("Private lesson: {subject}", (540, 570), "library", "study", "at a desk with open books and handwritten notes, listening closely"),
    "case":      ("Case study: {subject}", (540, 570), "library", "study", "reading a printed case with a pencil in her hand"),
    "reading":   ("Fashion and business reading", (630, 655), "library", "study", "turning the page of a plain-covered magazine by a window"),
    "sketch":    ("Textile sketchbook", (630, 655), "library", "study", "arranging fabric swatches beside a sketchbook"),
    "dress":     ("Getting dressed", (690, 715), "dressing", "day", "adjusting a cuff in front of a tall mirror, full outfit visible"),
    "lunch":     ("Long lunch", (755, 790), "dining", "day", "at a quiet lunch table, laughing at something out of frame"),
    "familybiz": ("Family-business session with {relative}", (840, 870), "library", "business", "at a meeting table with material samples and floor plans"),
    "strategy":  ("Writing a one-page strategy note", (840, 870), "library", "business", "typing on an unbranded laptop, papers neatly around her"),
    "explore":   ("{concept}", (925, 960), "city", "day", "walking unhurried through the scene"),
    "gallery":   ("Design and gallery afternoon", (925, 960), "city", "day", "standing in a pale gallery space looking at a large abstract form"),
    "browse":    ("Window-shopping with a notebook", (925, 960), "city", "day", "looking closely at fabric and tailoring on a quiet street of unbranded ateliers, a small notebook in her hand"),
    "pilates":   ("Pilates", (1020, 1045), "gym", "fitness", "mid-exercise with precise natural form"),
    "walk":      ("Long walk, no headphones", (1020, 1045), "city", "day", "walking toward the camera in soft side light"),
    "golden":    ("{concept}", (1100, 1125), "city", "day", "pausing in golden-hour light"),
    "dinner":    ("Dinner, dressed for it", (1200, 1230), "dining", "dinner", "at a candlelit table, chin lightly resting on her hand"),
    "family":    ("Dinner at home with {relative}", (1200, 1230), "dining", "dinner", "at a family table passing a ceramic bowl, warm smile"),
    "culture":   ("An evening out", (1200, 1230), "city", "evening", "arriving at an evening venue, city lights behind her"),
    "pages":     ("Twenty pages and one honest sentence", (1290, 1310), "bedroom", "night", "reading in a low armchair by a lamp"),
    "packing":   ("Packing for {next}", (1290, 1310), "dressing", "travel", "folding knitwear into an open plain suitcase"),
    "night":     ("Evening routine", (1345, 1365), "bedroom", "night", "brushing her hair by a lamp, room dim and calm"),
    "transit":   ("In transit to {dest}", (600, 690), "transit", "travel", "seated by a large terminal window with a book and an unbranded cabin case"),
    "arrive":    ("Checking in to {dest}", (930, 970), "courtyard", "travel", "arriving with a cabin case, looking up at the building"),
    "depart":    ("Night flight to {next}", (1350, 1375), "transit", "travel", "seated by a large terminal window at night with a book and an unbranded cabin case, runway lights soft in the distance"),
    "inflight":  ("In the air to {dest}", (450, 480), "air", "travel", "seated by an aircraft window with a book on her lap, soft daylight on her face"),
}
NORMAL = [["wake"], ["skincare", "stretch", "journal"], ["breakfast"], ["tutor", "case"], ["reading", "sketch"], ["dress"], ["lunch"],
          ["familybiz", "strategy"], ["explore", "gallery", "browse"], ["pilates", "walk"], ["golden"], ["dinner", "family", "culture"], ["pages"], ["night"]]
TRAVEL = [["wake"], ["skincare", "journal"], ["breakfast"], ["transit"], ["arrive"], ["walk"], ["golden"], ["dinner"], ["pages"], ["night"]]
# A long journey is a night flight: she leaves late the evening before, is in the air at breakfast and checks in before lunch.
TRAVEL_LONG = [["inflight"], ["arrive"], ["lunch"], ["explore", "gallery", "browse"], ["walk"], ["golden"], ["dinner"], ["pages"], ["night"]]
LONG_TIMES = {"arrive": (680, 715)}
LONG_KM = 4000
INDIA = {"IN"}
OUTERWEAR = {"camel-coat", "trench", "shearling", "charcoal-overcoat"}   # never worn at a desk or a dinner table
INDOOR = {"library", "dining", "dressing", "bedroom", "gym"}


def rng(*key) -> random.Random:
    return random.Random("|".join(map(str, key)))


@lru_cache(maxsize=None)
def _dests():
    return {d["id"]: d for d in settings.load("destinations/destinations.yaml")}


def dest(i): return _dests()[i]
def dests(): return list(_dests().values())


def universe() -> dict:
    """The story world, with the character's name filled in from her profile."""
    from . import prompts
    p = prompts.persona()
    return _universe(p["name"], p["first"], p["surname"])


@lru_cache(maxsize=4)
def _universe(name, first, surname):
    def fill(x):
        if isinstance(x, str):
            return x.replace("{name}", name).replace("{first}", first).replace("{surname}", surname)
        if isinstance(x, list):
            return [fill(i) for i in x]
        if isinstance(x, dict):
            return {k: fill(v) for k, v in x.items()}
        return x
    return fill(settings.load("content/universe.yaml"))



MORNING_WORDS = re.compile(r"sunrise|dawn|morning|breakfast|first light|coffee|espresso|market", re.I)
SUNSET_WORDS = re.compile(r"sunset|dusk|golden|blue hour", re.I)
NIGHT_WORDS = re.compile(r"dinner|supper|neon|night|gown|lantern|stargaz|aperitivo|tasting|fireplace|fireside|city lights", re.I)


MIDDAY_WORDS = re.compile(r"lunch|brunch", re.I)
AFTERNOON_WORDS = re.compile(r"afternoon", re.I)
SNOW_WORDS = re.compile(r"snow|shearling|\bski\b", re.I)                                                           # only in a cold season
COAT_WORDS = re.compile(r"winter|coat|wool|knitwear|cashmere|fireside|fireplace|camel|trench|velvet|shawl", re.I)  # cold or cool
AUTUMN_WORDS = re.compile(r"autumn|ginkgo", re.I)
SPRING_WORDS = re.compile(r"tulip|blossom", re.I)


def in_season(c: str, d: dict, day: D) -> bool:
    """No winter coat in June: an idea that names a season only comes up in that season."""
    feel, quarter = band(d, day), (day.month % 12) // 3
    if SNOW_WORDS.search(c):
        return feel == "cold"
    if COAT_WORDS.search(c):
        return feel in ("cold", "cool")
    if AUTUMN_WORDS.search(c):
        return quarter == 3
    if SPRING_WORDS.search(c):
        return quarter == 1
    return True


def concept(d: dict, day: D, when: str, skip=None):
    """A photo idea that fits the hour and the season: no sunrise walks at four in the afternoon.
    when: "day" (mid-afternoon), "golden" (early evening) or "lunch" (None if the place has no lunch idea)."""
    ok = [c for c in d["concepts"] if in_season(c, d, day)]
    any_time = [c for c in ok if not (MORNING_WORDS.search(c) or SUNSET_WORDS.search(c) or NIGHT_WORDS.search(c) or MIDDAY_WORDS.search(c))]
    if when == "lunch":
        pool = [c for c in ok if MIDDAY_WORDS.search(c)]
        if not pool:
            return None
    elif when == "golden":
        pool = [c for c in ok if SUNSET_WORDS.search(c)] + [c for c in any_time if not AFTERNOON_WORDS.search(c)]
    else:
        pool = any_time
    pool = [c for c in pool if c.lower() != (skip or "").lower()] or pool or ["a slow walk with no plan"]      # `skip` arrives capitalised
    c = pool[day.toordinal() % len(pool)]
    return c[0].upper() + c[1:]


def km(a: str, b: str) -> float:
    """Great-circle distance between two places in the library."""
    import math
    x, y = dest(a), dest(b)
    p1, p2, dl = math.radians(x["lat"]), math.radians(y["lat"]), math.radians(y["lon"] - x["lon"])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def long_haul(a: str, b: str) -> bool:
    return km(a, b) > LONG_KM


def band(d: dict, day: D) -> str:
    return d["bands"][((day.month % 12) // 3)]


def outfits():
    base = {o["id"]: o for o in settings.load("fashion/wardrobe.yaml")["outfits"]}
    try: # extra looks the owner saved on Pinterest (text only), see myra/looks.py
        from . import looks
        base.update({o["id"]: o for o in looks.outfits()})
    except Exception:
        pass
    return base


# ---- itinerary -------------------------------------------------------------------------------
def _next_stint(day: D, history: list, n: int) -> tuple:
    u, r = universe(), rng("stint", day, n)
    home, second = u["home"], u["second_home"]
    last = history[-1] if history else None
    if not last:
        return home, 5
    if last != home and r.random() < 0.5:
        return home, r.randint(3, 5)
    uae = [d["id"] for d in dests() if d["region"] == "uae"]
    pool = []
    for memory in (10, 6, 3, 1):          # shorten the no-repeat window before ever breaking the season rule
        recent = set(history[-memory:])
        pool = [d for d in dests() if d["id"] not in recent and d["id"] != home and day.month in d["best_months"]]
        if len(pool) >= 3:
            break
    if not pool:
        return home, 3
    here = dest(last)["region"]
    w = [(3 if d["region"] == here else 1) * (1.6 if d["id"] in uae else 1) for d in pool]
    pick = r.choices(pool, w)[0]
    return pick["id"], r.randint(3, 5)


def ensure_itinerary(until: D):
    """Extend the stored itinerary forward. Days already stored never change."""
    with db.tx() as con:
        rows = con.execute("SELECT * FROM itinerary ORDER BY day").fetchall()
        history = []
        for r in rows:
            if r["day_in_stint"] == 1:
                history.append(r["dest"])
        if rows:
            day, stint, prev = D.fromisoformat(rows[-1]["day"]) + dt.timedelta(1), rows[-1]["stint"] + 1, rows[-1]["dest"]
        else:
            day, stint, prev = min(universe()["epoch"], until), 1, None
        while day <= until:
            where, nights = _next_stint(day, history, stint)
            for k in range(nights):
                con.execute("INSERT INTO itinerary VALUES(?,?,?,?,?)", (day.isoformat(), where, stint, k + 1, prev if k == 0 and prev else None))
                day += dt.timedelta(1)
            history.append(where)
            prev, stint = where, stint + 1


def where(day: D) -> dict:
    r = db.one("SELECT * FROM itinerary WHERE day=?", (day.isoformat(),))
    if not r:
        ensure_itinerary(day + dt.timedelta(14))
        r = db.one("SELECT * FROM itinerary WHERE day=?", (day.isoformat(),))
    if not r:
        raise ValueError(f"{day} is before the story begins; start from {universe()['epoch']}")
    return r


# ---- daily schedule --------------------------------------------------------------------------
def pick_outfit(d, day, occasion, used, r, indoor=False):
    b = band(d, day)
    indian = {"ivory-sari", "sage-chanderi", "white-chikankari", "bandhgala", "bandhani-sari", "gold-tissue-lehenga", "peach-anarkali", "beige-kurta-knit"}
    recent = {x["outfit"] for x in db.rows("SELECT DISTINCT outfit FROM schedule WHERE day>=? AND day<? AND outfit IS NOT NULL", ((day - dt.timedelta(5)).isoformat(), day.isoformat()))}
    basics = occasion in ("morning", "night", "fitness")
    pool = [o for o in outfits().values() if occasion in o["occasions"] and not (indoor and o["id"] in OUTERWEAR)]
    fit = [o for o in pool if b in o["bands"]] or pool
    fresh = [o for o in fit if o["id"] not in used and (basics or o["id"] not in recent)] or [o for o in fit if o["id"] not in used] or fit
    w = [2 if (o["id"] in indian and d["country_code"] in INDIA) else 1 for o in fresh]
    return r.choices(fresh, w)[0]["id"]


def build_schedule(day: D, prefer=frozenset()) -> list:
    """Create (once) and return the schedule for one day. `prefer` is a set of activities this week's trends favour."""
    have = db.rows("SELECT * FROM schedule WHERE day=? ORDER BY pos", (day.isoformat(),))
    if have:
        return have
    w = where(day)
    d, u, r = dest(w["dest"]), universe(), rng("day", day)
    prev = {x["activity"] for x in db.rows("SELECT activity FROM schedule WHERE day=?", ((day - dt.timedelta(1)).isoformat(),))}
    ensure_itinerary(day + dt.timedelta(8))
    tomorrow = where(day + dt.timedelta(1))
    home = d["id"] == u["home"]
    afternoon = concept(d, day, "day")
    golden = concept(d, day, "golden", skip=afternoon)
    ctx = {"subject": r.choice(u["education"]["subjects"]), "relative": r.choice(["my father", "Ira", "Kabir", "Dadi"]),
           "dest": d["name"], "next": dest(tomorrow["dest"])["name"]}
    out, used, main = [], set(), {}
    here = w["travel_from"] or d["id"]       # on a travel day she wakes up where she slept; the place changes when she arrives
    far = bool(w["travel_from"]) and long_haul(w["travel_from"], w["dest"])
    night_flight = bool(tomorrow["travel_from"]) and long_haul(tomorrow["travel_from"], tomorrow["dest"])
    for options in (TRAVEL_LONG if far else TRAVEL if w["travel_from"] else NORMAL):
        opts = [o for o in options if not (o == "family" and not home)]
        if options == ["pages"] and tomorrow["travel_from"]:
            opts = ["packing"]
        if options == ["night"] and night_flight:
            opts = ["depart"]
        fresh = [o for o in opts if o not in prev] or opts
        a = r.choice(fresh)
        liked = sorted(o for o in opts if o in prefer and o not in prev)
        if liked and r.random() < .6:                       # a trend can win the slot, but never two days running
            a = liked[0] if len(liked) == 1 else r.choice(liked)
        title, (lo, hi), place, occ, _ = ACTIVITIES[a]
        if far and a in LONG_TIMES:
            lo, hi = LONG_TIMES[a]
        if a == "familybiz" and not home:
            title = "Video call with {relative}: family-business session"
        if a == "lunch":
            title = concept(d, day, "lunch") or title          # "Slow seafood lunch" where the place has one
        ctx["concept"] = golden if a == "golden" else afternoon
        # one main look carries the day; sport, nightwear and evening change it, and a coat comes off indoors
        indoor = place in INDOOR
        if occ in ("day", "study", "business", "travel"):
            keep = main.get("any")
            if not keep or (indoor and keep in OUTERWEAR):
                key = "indoor" if keep else "any"
                if key not in main:
                    main[key] = pick_outfit(d, day, "travel" if w["travel_from"] else "day", used, r, indoor=bool(keep))
                    used.add(main[key])
                keep = main[key]
            if indoor and keep in OUTERWEAR:
                main["indoor"] = main.get("indoor") or pick_outfit(d, day, "day", used, r, indoor=True)
                used.add(main["indoor"])
                keep = main["indoor"]
            outfit = keep
        else:
            outfit = pick_outfit(d, day, occ, used, r, indoor)
            used.add(outfit)
        m = r.randrange(lo, hi + 1, 5)
        if a == "arrive":
            here = d["id"]
        out.append({"day": day.isoformat(), "pos": len(out), "at": f"{m // 60:02d}:{m % 60:02d}", "activity": a,
                    "title": title.format(**ctx), "place": place, "dest": here, "outfit": outfit})
    with db.tx() as con:
        con.executemany("INSERT OR IGNORE INTO schedule(day,pos,at,activity,title,place,dest,outfit) VALUES(:day,:pos,:at,:activity,:title,:place,:dest,:outfit)", out)
    return out


def scene(entry: dict) -> str:
    """Setting text for the image prompt."""
    d, u = dest(entry["dest"]), universe()
    act = ACTIVITIES[entry["activity"]][4]
    if entry["place"] == "transit":
        return f"{act}. Setting: a calm modern airport lounge, no signage"
    if entry["place"] == "air":
        return f"{act}. Setting: a quiet, plain aircraft cabin by the window, no logos and no signage"
    if entry["place"] == "city":
        return f"{act}. Setting: {d['name']}, {d['country']}: {d['visual']}. Moment: {entry['title'].lower()}"
    base = u["residence"] if d["id"] == u["home"] else u["stay"]
    return f"{act}. Setting: {base['rooms'][entry['place']]}, {d['name']}"


def continuity_problems(start: D, days: int) -> list:
    """Independent check used by tests and the dashboard. She wakes up where she went to sleep; the place changes only
    on arrival, after a travel entry; times run in order; every post is set where she is at that moment, and none goes
    out before the moment it shows."""
    bad = []
    prev = last = None
    for i in range(days):
        day = start + dt.timedelta(i)
        s = db.rows("SELECT * FROM schedule WHERE day=? ORDER BY pos", (day.isoformat(),))
        if not s:
            prev = last = None
            continue
        acts = [x["activity"] for x in s]
        moves = [k for k in range(1, len(s)) if s[k]["dest"] != s[k - 1]["dest"]]
        if len(moves) > 1:
            bad.append(f"{day}: more than one change of place")
        elif moves and (acts[moves[0]] != "arrive" or not {"transit", "inflight"} & set(acts[:moves[0]])):
            bad.append(f"{day}: the place changes from {s[moves[0] - 1]['dest']} to {s[moves[0]]['dest']} without a journey and an arrival")
        elif moves:
            night = long_haul(s[0]["dest"], s[-1]["dest"])
            if night != (acts[0] == "inflight"):
                bad.append(f"{day}: {s[0]['dest']} to {s[-1]['dest']} is {'a long' if night else 'a short'} journey, but the day is not built that way")
        if last is not None and (acts[0] == "inflight") != (last == "depart"):
            bad.append(f"{day}: a night flight needs a departure the evening before and a morning in the air")
        if [x["at"] for x in s] != sorted(x["at"] for x in s):
            bad.append(f"{day}: times out of order")
        if prev and s[0]["dest"] != prev:
            bad.append(f"{day}: wakes up in {s[0]['dest']} after going to sleep in {prev}")
        if s[-1]["dest"] != where(day)["dest"]:
            bad.append(f"{day}: ends the day in {s[-1]['dest']}, but the itinerary says {where(day)['dest']}")
        at = {x["activity"]: x for x in s}
        for p in db.rows("SELECT id,dest,slot,kind,activity,scheduled_at FROM posts WHERE day=?", (day.isoformat(),)):
            e = at.get(p["activity"])
            if not e:
                continue
            if p["dest"] != e["dest"]:
                bad.append(f"{day}: {p['slot']} is set in {p['dest']}, but at {e['at']} she is in {e['dest']}")
            if p["kind"] != "weekly" and p["scheduled_at"][:10] == day.isoformat() and p["scheduled_at"][11:16] < e["at"]:
                bad.append(f"{day}: {p['slot']} goes out at {p['scheduled_at'][11:16]}, before the moment it shows ({e['at']})")
        prev, last = s[-1]["dest"], acts[-1]
    return bad
