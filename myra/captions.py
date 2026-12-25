"""Hooks, captions, hashtags, alt text and voiceover. Offline by default; local Ollama can polish the wording."""
import datetime as dt
import re
from zoneinfo import ZoneInfo

from . import db, prompts, settings, world


def disclosure() -> str:
    return f"{prompts.persona()['name']} is a fictional, AI-generated character. Scenes are imagined."


B = {  # format: (hooks, bodies)
 "morning-diary": (["Before the phone, the curtains.", "The first hour belongs to nobody else.", "A morning that asks for nothing.", "Slow is a decision I make at seven.", "The quietest luxury is an unhurried morning.", "Seven a.m., and nowhere to rush to.", "My mornings got better when I made them smaller."],
   ["Light first, then water, then ten minutes of saying nothing at all.", "I used to fill mornings. Now I edit them: one cup, one page, one open window.", "Three things only: skin, breath, breakfast. The list has never needed a fourth.", "Dadi says a day copies its first hour. I am starting to believe her."]),
 "ootd": (["One good coat does the talking.", "Getting dressed is an edit, not an addition.", "Take one thing off. Then leave.", "The outfit is quiet. The fit is not.", "Three neutrals, one decision.", "Dress for the light you'll be standing in.", "Today's rule: texture before colour."],
   ["Today: {outfit}. The shape does the work, so everything else can stay simple.", "{Outfit}. My mother checks the shoulders first, always the shoulders.", "Wearing {outfit}. If the fabric is right, the photograph takes care of itself.", "{Outfit}. I kept the jewellery small and let the cut be the point."]),
 "study-diary": (["No campus. Plenty of homework.", "My classroom has a reading lamp and very high standards.", "Today I was wrong about something. Good.", "The most expensive thing on this desk is attention.", "Private lessons are not easier. There's nowhere to hide.", "Notes from a desk, not a runway."],
   ["{Title}. The question that stayed with me: what would still be true in ten years?", "{Title}. Two hours, four pages of notes, one idea I'll actually keep.", "{Title}. My tutor's favourite word is 'why'. By the third one, I usually have to think.", "{Title}. I write the summary by hand. If it doesn't fit on one page, I haven't understood it."]),
 "business-diary": (["Learning the family business, one awkward question at a time.", "I asked the simplest question in the room.", "Taste is not a strategy. I learned that today.", "The spreadsheet was the most stylish thing in the meeting.", "What I'm learning before I'm allowed to decide."],
   ["{Title}. Today's lesson: know what you would refuse to sell.", "{Title}. We spent an hour on one material sample. It was the right hour.", "{Title}. Kabir talks fast. The numbers talk slower, and I've learned who to listen to.", "{Title}. One page, no adjectives. That was the brief, and it was harder than it sounds."]),
 "destination-diary": (["{Dest}, but make it unhurried.", "Save this mood for {dest}.", "If {dest} were a feeling, it would be this.", "A postcard from an imagined {dest}.", "What I'd notice first in {dest}.", "{Dest}, in one long exhale."],
   ["{Concept}. The kind of afternoon you plan nothing around.", "{Concept}. I like places that let you arrive slowly.", "{Concept}. Look at the light on the walls first, then everything else.", "{Concept}. My rule for any city: one plan, then follow the shade."]),
 "travel-guide": (["A soft-luxury day in {dest}: save this.", "Going to {dest}? Start with the season.", "Three moods for {dest}, no checklist.", "How I'd plan one good day in {dest}."],
   ["Best months: {months}. Dress note: {dress}. Start with this mood: {concept_l}.", "Go in {months} if you can. Pack for it: {dress}. Then leave one afternoon empty.", "{Dest} rewards a short list. Aim for {months}, and give the best light to this: {concept_l}."]),
 "in-transit": (["Between two places, on purpose.", "The quiet part of travelling.", "Window seat. Book. Nothing that needs charging.", "Somewhere in between."],
                ["I don't work on travel days. I read, and I let the last place settle.",
                 "Travel days are the only days nobody expects an answer from me. I keep them that way.",
                 "Wearing {outfit}, because a long journey is no place for anything stiff.",
                 "One book, one notebook, and the same seat by the window if I can get it."]),
 "packing": (["One case. Five days. No panic.", "Pack the outfit, not the maybe.", "If it needs a different shoe, it stays home.", "The suitcase edit, in order."],
   ["Fabric first, colour second, and nothing I haven't worn before. The hero piece: {outfit}.", "Everything has to work twice. {Outfit} earns its place because it does.", "Roll the knits, fold the tailoring, wear the coat. That's the whole system."]),
 "wellness": (["Strong is quiet, too.", "Forty minutes that fix the other ten hours.", "Not a transformation. A habit.", "I move so I can sit still later."],
   ["Slow control beats intensity most days. I leave wanting one more round, and that's the point.", "Form first. I'd rather do six well than twenty for the mirror.", "I don't count much here. I just notice how I walk afterwards."]),
 "skincare": (["Skin that looks like skin.", "My routine is boring. That's why it works.", "Texture is not a flaw.", "Less product, more patience."],
   ["Cleanse, moisturise, sunscreen, and the discipline to stop there.", "I like a face that still looks like one: pores, freckles, the lot.", "The nicest step is the thirty seconds I spend not rushing it."]),
 "interiors": (["A room should lower your voice.", "Stone, teak, linen. Then stop.", "The best rooms have one empty corner.", "Study the light before you buy the lamp."],
   ["I keep looking at how the light lands here. Everything else in the room is just agreeing with it.", "Warm materials, low lamps, nothing shiny. The room does the hosting.", "If I could keep one idea: leave space around the thing you love."]),
 "fine-dining": (["The table was set for a long conversation.", "Dinner is my favourite kind of architecture.", "Order less. Stay longer.", "Low light, good bread, no phones."],
   ["{Title}. Somewhere between the first course and the last, everybody forgot the time.", "{Title}. Wearing {outfit}, and in no hurry at all.", "{Title}. I judge a kitchen by the simplest thing on the menu."]),
 "evening-diary": (["The day, folded neatly.", "One honest sentence, then lights out.", "Night routine: remove the day.", "Nothing good happens to my skin after midnight.", "I end the day the way I start it: quietly."],
   ["Tonight's sentence: I was calmer than I expected to be.", "Hair brushed, lamp low, twenty pages. The world can wait eight hours.", "What went well, what didn't, what I'd wear again. In that order.", "I write one line about the day. Some nights it's only about the food."]),
 "transition": (["Day to evening, one zip.", "Same woman. Different light.", "From desk to dinner in one cut.", "Blink and it's eight p.m."],
   ["The trick is one constant. Tonight it's the earrings; everything else moved to {outfit}.", "Morning was notes and coffee. Evening is {outfit}.", "Two looks, one mood. Which one feels more like you?"]),
 "hotel-concept": (["If I drew the suite in {dest}.", "Checking in, in my head.", "A hotel that doesn't exist yet.", "The room I'd build in {dest}."],
   ["An imagined suite for {dest}: local stone, linen, one good chair by a tall window.", "No lobby music, no logo on the towels. Just {dest} through the glass.",
    "I judge a hotel by its reading lamp. This imaginary one passes.", "This suite is a sketch, not a booking. The view is the only thing I'd keep exactly as it is."]),
 "shopping-diary": (["I tried it on. I left it there.", "Window-shopping is research.", "Touch the fabric first. Read the label second.", "The best thing I found today wasn't for sale."],
   ["Three shops, one notebook, no bags. I look at seams before I look at names.", "My rule: sleep on it. If I still remember the cut tomorrow, it was the cut and not the mood.",
    "The tailor let me turn a jacket inside out. That's where the truth is.", "I came for ideas and left with four pages of them."]),
 "product-feature": (["On my study list: {brand}.", "One object, studied properly.", "Why this one lasts."],
   ["{product}, by {brand}. I read about it on {brand}'s own site on {checked}. No partnership and no purchase: I'm studying why it works.",
    "Today's case study is {product} from {brand}, as listed on the brand's site on {checked}. The notes are the only part that's mine."]),
 "reflection": (["A note to myself, written tonight.", "Things I'm unlearning.", "What today taught me, in one line.", "Something I believed last year."],
   ["I don't need to be the most interesting person at the table. I need to be the most interested.", "Ambition is quieter than I expected. Mostly it is the same desk, again.",
    "Luxury, for me, is unhurried time and people who tell me the truth.", "I used to think taste was knowing what to add. It is mostly knowing when to stop."]),
 "schedule-story": (["The day, roughly.", "Today, on one page.", "Today's page."],
   ["{n} things on the list in {dest}, and one hour kept empty on purpose.", "The plan for {dest}. The gaps are deliberate."]),
 "weekly": (["A week, folded into a few minutes.", "Seven days, one film.", "The week, in order."],
   ["{places}. Mornings, lessons, long lunches and the light I liked best.", "This week: {places}. Nothing happened quickly, which was the point."]),
}
# One original line per theme the feeds can surface. They comment on the mood of the week and name no publication.
TREND_LINES = {
 "tailoring": ["The fashion pages are full of tailoring this week. My view: the shoulder decides everything.", "Tailoring is having a moment again. It never left my wardrobe."],
 "quiet luxury": ["Everyone is writing about quiet luxury again. I think it is mostly good fabric and no announcement.", "This week's word in fashion is 'understated'. I have always preferred it to loud."],
 "craft and handloom": ["Craft is in the headlines this week. Good: a handloom takes days, and that should be news.", "The industry is talking about artisans again. I hope it keeps listening."],
 "sari and Indian fashion": ["Indian dress is all over the fashion press this week. At home we just call it getting dressed."],
 "handbags": ["Bags are the story of the week in fashion. I still think the best one is the one you stop noticing."],
 "watches": ["Watch news everywhere this week. I like the ones that need no explaining."],
 "jewellery": ["Jewellery is having a loud week in the press. I'm keeping mine small."],
 "hotels": ["Hotel news keeps landing on my desk this week. I notice the lighting first, every time."],
 "interiors": ["Interiors are leading my reading this week. The rooms I save always have one empty corner."],
 "architecture": ["Architecture is in the news this week. A good building teaches you how to walk through it."],
 "beauty": ["Beauty news everywhere this week. My routine stays three steps long."],
 "resort and travel": ["The travel pages are full this week. I plan around light and seasons, not lists."],
 "technology": ["The tech pages caught my eye this week. I want tools that give time back, not take it."],
 "sustainability": ["Sustainability is the word of the week. Wearing things for ten years is still the simplest version."],
 "runway": ["New collections are landing this week. I read the reviews for the fabrics, not the front row."],
}
THEME_FORMATS = {
 "tailoring": ["ootd", "transition", "shopping-diary", "business-diary"], "quiet luxury": ["ootd", "shopping-diary", "morning-diary"], "craft and handloom": ["study-diary", "shopping-diary", "ootd"],
 "sari and Indian fashion": ["ootd", "fine-dining"], "handbags": ["shopping-diary", "ootd"], "watches": ["shopping-diary", "ootd"], "jewellery": ["shopping-diary", "ootd"],
 "hotels": ["hotel-concept", "interiors"], "interiors": ["interiors", "hotel-concept"], "architecture": ["destination-diary", "travel-guide", "interiors"], "beauty": ["skincare", "morning-diary"],
 "resort and travel": ["packing", "travel-guide", "destination-diary"], "technology": ["business-diary", "study-diary"], "sustainability": ["study-diary", "shopping-diary"], "runway": ["study-diary", "ootd"],
}
THEME_OUTFIT = {"tailoring": r"tailor|blazer|suit|trouser|coat|bandhgala|waistcoat|jumpsuit", "sari and Indian fashion": r"sari|kurta|lehenga|anarkali|bandhgala",
                "craft and handloom": r"handloom|chanderi|chikankari|bandhani|pashmina|hand-woven"}     # a look must show the theme before a caption mentions it
THEME_ACTIVITY = {"craft and handloom": "sketch", "architecture": "gallery", "interiors": "gallery", "tailoring": "browse", "handbags": "browse", "jewellery": "browse", "watches": "browse",
                  "quiet luxury": "browse", "technology": "strategy", "runway": "reading", "sustainability": "reading", "beauty": "skincare"}
CLOSERS = ["Would you do the same?", "Tell me yours.", "What would you change?", "Save it for later.", "Your turn: one word for today?", "Which part would you keep?", ""]
TAGS = {"base": ["#{Hash}", "#AIcreator"], "hotel-concept": ["#HotelDesign", "#{Tag}"], "shopping-diary": ["#WindowShopping", "#SlowFashion"], "product-feature": ["#DesignStudy", "#QuietLuxury"],
        "reflection": ["#NightNotes", "#SlowLiving"], "schedule-story": ["#DayInMyLife", "#{Tag}"], "weekly": ["#WeekInMyLife", "#SlowLiving"], "morning-diary": ["#MorningRoutine", "#SlowLiving"], "ootd": ["#OOTD", "#QuietLuxury"], "study-diary": ["#StudyDiary", "#LearnEveryDay"],
        "business-diary": ["#BusinessDiary", "#FutureFounder"], "destination-diary": ["#TravelMood", "#{Tag}"], "travel-guide": ["#TravelGuide", "#{Tag}"], "in-transit": ["#TravelDay", "#TravelStyle"], "packing": ["#PackingTips", "#TravelStyle"],
        "wellness": ["#Pilates", "#WellnessRoutine"], "skincare": ["#SkincareRoutine", "#RealSkin"], "interiors": ["#InteriorInspiration", "#WarmMinimalism"], "fine-dining": ["#FineDining", "#DinnerDiaries"],
        "evening-diary": ["#EveningRoutine", "#NightDiary"], "transition": ["#OutfitTransition", "#DayToNight"]}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _cap(s): return s[:1].upper() + s[1:]
def _date(d): return f"{d.day} {d:%B %Y}"


def _months(ms):
    """Compress [10,11,12,1,2,3] to 'Oct to Mar'; fall back to a list."""
    s = set(ms)
    runs = []
    for start in [m for m in ms if ((m - 2) % 12) + 1 not in s]:
        end = start
        while (end % 12) + 1 in s and (end % 12) + 1 != start:
            end = (end % 12) + 1
        runs.append(MONTHS[start - 1] if start == end else f"{MONTHS[start - 1]} to {MONTHS[end - 1]}")
    return " or ".join(runs) if runs else "any month"


# Hourly photos are captioned differently from films: the moment's own title leads, and one line from its family follows.
# Sixteen photos a day would wear the film captions out in a week; titles and looks change every day.
FAMILY = {"wake": "morning", "journal": "morning", "skincare": "morning", "stretch": "morning", "breakfast": "morning", "tutor": "study", "case": "study", "sketch": "study",
          "reading": "study", "familybiz": "business", "strategy": "business", "dress": "dress", "lunch": "meal", "dinner": "meal", "family": "meal", "explore": "city",
          "gallery": "city", "browse": "city", "golden": "city", "walk": "city", "culture": "city", "pilates": "wellness", "pages": "evening", "packing": "evening",
          "night": "evening", "transit": "travel", "depart": "travel", "inflight": "travel", "arrive": "arrival"}
PHOTO_LINES = {
 "morning": ["The first hour belongs to me. Everything after is negotiable.", "Nothing urgent has happened yet, and I intend to keep it that way until nine.",
             "A slow start is not a late start.", "Tea first, opinions later.", "I am practising doing one thing at a time. Mornings are the easy part.",
             "Quiet is a habit, and this is where I keep it.", "The day gets a soft opening.", "Some mornings the only plan is good light and an open window."],
 "study": ["Still a student of this, and happy about it.", "Today's notes will look obvious in a year. That is the point.", "One good question is worth a page of answers.",
           "I read slowly on purpose. It is the only way anything stays.", "Margins full, phone face down.", "The lesson was mostly about what to leave out.",
           "Pencil, paper, and a subject bigger than I expected.", "Learning the long way round, with better notes."],
 "business": ["I am the youngest person at the table, so I mostly listen.", "One page, no adjectives. Harder than it sounds.",
              "Before I am allowed an opinion, I have to understand the numbers behind it.", "The family rule: questions first, ideas second.",
              "Today I learned how much patience a good decision takes.", "Notes from a meeting where I spoke twice. Both times were questions.",
              "The work behind the nice things is mostly spreadsheets and listening.", "Still earning my seat."],
 "dress": ["Today's look: {outfit}.", "One strong piece, everything else quiet: {outfit}.", "{Outfit}. Nothing new, just worn properly.",
           "Texture before colour. Today that means {outfit}.", "The mirror check takes ten seconds when the outfit is this simple: {outfit}.",
           "{Outfit}, and no second guessing.", "Getting dressed is editing. Today's edit: {outfit}.", "If I had to wear one thing all week, it might be this: {outfit}."],
 "meal": ["Order less, stay longer.", "The best table is the one where nobody checks the time.", "Slow food, slower conversation.", "I judge a kitchen by its simplest dish.",
          "Phones in bags. That is the whole dress code.", "A long meal is my favourite kind of meeting.", "Good bread, low light, no hurry.", "Dressed for it: {outfit}."],
 "city": ["{Dest}, at walking pace.", "No checklist today. One street, then whatever the light suggests.", "I like a place best when I stop trying to see all of it.",
          "Looking first, photographs second.", "A mood for {dest}: unhurried.", "Notebook out, itinerary away.", "The light did most of the work here.",
          "One slow hour in {dest} is worth three busy ones."],
 "wellness": ["Form first. Six done well beat twenty done for the mirror.", "Forty minutes that make the other hours easier.", "Strong is quieter than I expected.",
              "Slow movements, honest effort.", "The only competition in the room is yesterday.", "Breathing counts as progress.", "Consistency over intensity, again.",
              "It never gets easier. I just get calmer about it."],
 "evening": ["Twenty pages, then lights out.", "The day, folded neatly.", "One honest sentence in the notebook, and that is enough.", "Lamp on, phone away.",
             "Tomorrow is planned. Tonight is not.", "What went well, what did not, what I would wear again. In that order.", "The quiet end of a full day.",
             "A slow evening is a luxury I protect."],
 "travel": ["Between two places, on purpose.", "Travel days are for reading and looking out of windows.", "One case, one book, no rush.", "The quiet part of travelling.",
            "Dressed for a long day: {outfit}.", "Somewhere in between.", "I let the last place settle before the next one begins.", "A window seat and nothing that needs charging."],
 "arrival": ["New room, same routine: unpack first, then look out of the window.", "I judge a room by its reading lamp.", "The suitcase can wait ten minutes.",
             "A first look at an imagined {dest}. The plan is to have very little plan.", "Bags down, shoes off, window open.",
             "An imagined suite in {dest}: stone, linen, one good chair.", "The first hour somewhere new is my favourite.", "Here now. Slowly."],
}

TRAVEL_DAY = ["A travel day: {dest} this morning, {to} by the evening. {n} things on the list, and one hour kept empty on purpose.",
              "Leaving {dest} today for {to}. The gaps in the plan are deliberate."]
AIR_DAY = ["Still in the air this morning, and {to} by lunchtime. {n} things on the list once I land.",
           "Landing in {to} before noon. The gaps in the plan are deliberate."]


def similarity(a: str, b: str) -> float:
    def grams(t):
        w = re.findall(r"[a-z']+", t.lower().replace(disclosure().lower(), ""))
        return {tuple(w[i:i + 3]) for i in range(max(1, len(w) - 2))}
    x, y = grams(a), grams(b)
    return len(x & y) / max(1, min(len(x), len(y)))


def write(fmt: str, entry: dict, day, salt=0, trend=None, product=None, extra=None, photo=False, memory=None) -> dict:
    """extra: {"n": items on today's list} for schedule stories, {"places": [...], "start": date} for the weekly film.
    photo: an hourly photo. Its first line is the moment's own title, and it asks the reader for nothing."""
    d, who, extra = world.dest(entry["dest"]), prompts.persona(), extra or {}
    o = world.outfits().get(entry.get("outfit") or "", {"description": "a simple tailored look"})["description"]
    concept = entry["title"] if entry["activity"] in ("explore", "golden") else world.concept(d, day, "day")
    places = extra.get("places") or [d["name"]]
    ctx = {"dest": d["name"], "Dest": _cap(d["name"]), "outfit": o, "Outfit": _cap(o), "Title": _cap(entry["title"]), "Concept": concept,
           "concept_l": concept.lower(), "months": _months(d["best_months"]), "dress": d["dress_note"], "Tag": re.sub(r"[^A-Za-z]", "", d["name"]), "Hash": who["hashtag"],
           "n": extra.get("n", 6), "places": " and ".join([", ".join(places[:-1]), places[-1]]) if len(places) > 1 else places[0],
           "brand": (product or {}).get("brand", ""), "product": (product or {}).get("name", ""),
           "checked": _date(dt.date.fromisoformat(product["verified_at"][:10])) if product else ""}
    hooks, bodies = B[fmt]
    if photo:
        hooks, bodies = [entry["title"] + "."], PHOTO_LINES[FAMILY.get(entry["activity"], "morning")]
    if fmt == "schedule-story" and extra.get("to"):      # a travel day's page says so, and is tagged with where she is going
        ctx["to"], ctx["Tag"] = extra["to"], re.sub(r"[^A-Za-z]", "", extra["to"])
        bodies = AIR_DAY if entry["place"] == "air" else TRAVEL_DAY
    if memory is not None and "past" in memory:          # the planner writes a whole day at once and keeps the recent captions in hand
        past = memory["past"]
    else:
        past = [r["caption"] or "" for r in db.rows("SELECT caption FROM posts WHERE caption IS NOT NULL ORDER BY scheduled_at DESC LIMIT 400")]
        if memory is not None:
            memory["past"] = past
    used = [p.split("\n", 1)[0] for p in past]
    r = world.rng("cap", day, fmt, entry["activity"], salt)
    ranked = []
    for h in hooks:
        for b in bodies:
            hook, body = h.format(**ctx), b.format(**ctx)
            # prefer lines not used recently: distance since last use, for hook and body separately
            hu = used.index(hook) if hook in used else 999
            bu = next((i for i, p in enumerate(past) if body in p), 999)
            ranked.append((min(hu, 150) + min(bu, 400 if photo else 150) + r.random() * 8, hook, body))
    ranked.sort(key=lambda x: -x[0])
    closer = "" if photo or fmt in ("product-feature", "weekly", "schedule-story") else r.choice(CLOSERS)
    extra_line = ""
    if trend in TREND_LINES:      # each line runs once in any three weeks, so a theme never becomes a refrain
        near = " ".join(x["caption"] for x in db.rows("SELECT caption FROM posts WHERE trend IS NOT NULL AND day>=? AND day<=?", ((day - dt.timedelta(10)).isoformat(), (day + dt.timedelta(10)).isoformat())))
        unused = [line for line in TREND_LINES[trend] if line not in near]
        trend = trend if unused else None
        if unused:
            extra_line = " " + r.choice(unused)
    else:
        trend = None
    tags = [t.format(**ctx) for t in TAGS["base"] + TAGS[fmt]][:5]
    hh, mm = int(entry["at"][:2]), entry["at"][3:]
    if fmt == "weekly":
        start = extra.get("start") or day - dt.timedelta(7)
        dateline = f"{start.day} {start:%B} to {_date(day - dt.timedelta(1))}."
    else:
        dateline = f"{day:%A}, {hh % 12 or 12}:{mm} {'a.m.' if hh < 12 else 'p.m.'}, {'in the air' if entry['place'] == 'air' else d['name']}."
    for _, hook, body in ranked:          # the best-scoring wording that no other post already carries, word for word
        body += extra_line
        caption = "\n\n".join(x for x in [hook, f"{dateline} {body} {closer}".strip(), disclosure(), " ".join(tags)] if x)
        if not db.one("SELECT 1 x FROM posts WHERE caption=? LIMIT 1", (caption,)):
            break
    else:
        _, hook, body = ranked[0]
        body += extra_line
        caption = "\n\n".join(x for x in [hook, f"{dateline} {body} {closer}".strip(), disclosure(), " ".join(tags)] if x)
    if memory is not None:
        memory["past"].insert(0, caption)
        del memory["past"][400:]
    u = world.universe()
    if fmt == "weekly":
        label = "A week in pictures (AI concept)"
    elif entry["place"] == "air":
        label = "In transit (AI concept)"
    elif d["id"] == u["home"] and entry["place"] not in ("city", "transit"):
        label = f"{u['residence']['name']}, {d['name']} (fictional)"
    else:
        label = f"{d['name']}, {d['country']} (AI concept)" if d["name"] != d["country"] else f"{d['name']} (AI concept)"
    doing = "in a compilation of the week's scenes" if fmt == "weekly" else world.ACTIVITIES[entry["activity"]][4]
    return {"hook": hook, "caption": caption, "hashtags": " ".join(tags), "location_label": label, "trend": trend,
            "alt_text": f"AI-generated image of the fictional character {who['name']}, a young Indian woman, {doing}. She wears {o}."[:1000],
            "voiceover": f"{hook} {body}"}


def _faithful(text: str, hook: str, body: str, post) -> list:
    """What a writer's rewording may not do. Returns the reasons it is refused; an empty list means it may be used."""
    bad = list(violations(text))
    if not 10 < len(text) < 320:
        bad.append("too short or too long")
    if re.search(r"[#@]|https?://|www\.", text) or any(ord(ch) > 0x2BFF for ch in text):
        bad.append("has a hashtag, a link, a mention or an emoji")
    if not set(re.findall(r"\d+", text)) <= set(re.findall(r"\d+", body)):
        bad.append("adds a number")
    known = (hook + " " + body + " " + world.dest(post["dest"])["name"] + " " + prompts.persona()["name"]).lower()
    inner = " ".join(" ".join(part.split()[1:]) for part in re.split(r"(?<=[.!?:])\s+", text))      # every sentence without its first word
    for w in re.findall(r"\b[A-Z][a-z]{2,}\b", inner):                                              # a capital inside a sentence is a name
        if w.lower() not in known:
            bad.append(f"adds a name ({w})")
    return bad


def polish_due(now=None, limit=8) -> int:
    """Hand the captions of the next posts to the optional writers, a few at a time. Only posts that are still just planned
    are touched, and a rewording is kept only if it passes every check. Returns how many captions were reworded."""
    from . import writer
    if not writer.available():
        return 0
    tz = ZoneInfo(settings.cfg()["timezone"])
    now = (now or dt.datetime.now(tz)).astimezone(tz)
    ahead = (settings.cfg().get("writer") or {}).get("hours_ahead", 36)
    rows = db.rows("""SELECT * FROM posts WHERE status='planned' AND writer IS NULL AND kind NOT IN ('short','weekly') AND scheduled_at>? AND scheduled_at<=?
                      ORDER BY scheduled_at LIMIT ?""", (now.isoformat(), (now + dt.timedelta(hours=ahead)).isoformat(), limit))
    done = 0
    for p in rows:
        body = (p["voiceover"] or "")[len(p["hook"]) + 1:]
        if not body or body not in p["caption"] or p["trend"] or p["format"] in ("schedule-story", "product-feature"):
            db.run("UPDATE posts SET writer='library' WHERE id=?", (p["id"],))          # lines that state facts stay as written
            continue
        got = writer.reword(p["hook"], body)
        if not got:
            if not writer.available():
                break                                                                   # resting: these posts are tried again later
            db.run("UPDATE posts SET writer='library' WHERE id=?", (p["id"],))
            continue
        text, who = got
        caption = p["caption"].replace(body, text, 1)
        bad = _faithful(text, p["hook"], body, p) or check({**p, "caption": caption})
        if bad or db.one("SELECT 1 x FROM posts WHERE caption=? LIMIT 1", (caption,)):
            db.log("info", "captions", f"Post {p['id']}: {who}'s wording was not used ({'; '.join(bad) or 'same as another post'})")
            db.run("UPDATE posts SET writer='library' WHERE id=?", (p["id"],))
            continue
        if db.run("UPDATE posts SET caption=?, voiceover=?, writer=?, updated_at=datetime('now') WHERE id=? AND status='planned'", (caption, f"{p['hook']} {text}", who, p["id"])) == 1:
            db.run("UPDATE posts SET caption=?, voiceover=?, writer=? WHERE parent_id=? AND status='planned'", (caption, f"{p['hook']} {text}", who, p["id"]))   # its Short says the same
            done += 1
    return done


CLAIM = [(r"\b(sponsored|gifted|paid partnership|in partnership with|brand ambassador|collab(oration)? with|affiliate|use (my )?code)\b", "implies a brand deal"),
         (r"\b(i|we) (bought|own|purchased)\b", "claims a real purchase"),
         (r"(₹|\$|€|£|AED|INR|USD|Rs\.?)\s?\d", "states a price"),
         (r"\b\d+\s?% off\b|\bdiscount\b", "states a discount"),
         (r"\b(real person|not ai|100% real|no ai)\b", "denies being AI")]


def violations(text: str, product_ok=False) -> list:
    out = [why for pat, why in CLAIM if re.search(pat, text, re.I) and not (product_ok and why == "states a price")]
    low = text.lower()
    out += [f"uses a banned phrase: {p}" for p in world.universe()["never_say"] if p in low]
    return out


def check(post: dict) -> list:
    """Publishing gate for words. Empty list means OK."""
    c = post.get("caption") or ""
    bad = violations(c)
    if "fictional" not in c.lower() or "ai-generated" not in c.lower():
        bad.append("AI and fictional disclosure is missing")
    if len(c) > 2200:
        bad.append("longer than Instagram's 2,200 characters")
    if len(re.findall(r"#\w+", c)) > 5:
        bad.append("more than 5 hashtags")
    brands = [b for b in settings.load("fashion/brands.yaml")["brands"] if re.search(rf"\b{re.escape(b)}\b", c, re.I)]
    if brands:
        from . import products
        for b in brands:
            if not products.fresh(b):
                bad.append(f"mentions {b} without a verified product record")
    if not post.get("alt_text"):
        bad.append("alt text is missing")
    return bad
