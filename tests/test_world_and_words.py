import datetime as dt
import json
import re

import pytest

from myra import captions, db, guard, planner, products, prompts, rss, settings, world

START = dt.date(2027, 1, 1)


def test_plan_counts_and_idempotence(home):
    made = planner.plan(START, 30)
    assert planner.plan(START, 30) == 0
    kinds = {r["kind"]: r["n"] for r in db.rows("SELECT kind,COUNT(*) n FROM posts GROUP BY 1")}
    photos = kinds.pop("photo")
    assert kinds == {"reel": 150, "story": 150, "carousel": 30, "short": 30, "weekly": 4}          # four Sundays, four weekly films
    assert made == 364 + photos and 30 * 16 - 4 <= photos <= 30 * 16                                 # a photo every hour, bar a travel hour or two
    assert {r["day"] for r in db.rows("SELECT day FROM posts WHERE kind='weekly'")} == {"2027-01-03", "2027-01-10", "2027-01-17", "2027-01-24"}
    for r in db.rows("SELECT s.caption a, p.caption b, s.hook c, p.hook d FROM posts s JOIN posts p ON p.id=s.parent_id WHERE s.kind='short'"):
        assert r["a"] == r["b"] and r["c"] == r["d"]       # a Short says exactly what its Reel says
    first = db.one("SELECT format,extra FROM posts WHERE day='2027-01-01' AND slot='story-1'")
    assert first["format"] == "schedule-story" and len(json.loads(first["extra"])["lines"]) == 6


def test_a_year_has_no_continuity_break_and_respects_season(home):
    planner.plan(START, 365)
    assert world.continuity_problems(START, 365) == []
    for r in db.rows("SELECT * FROM itinerary WHERE day_in_stint=1 AND day<'2028-01-01'"):
        d = world.dest(r["dest"])
        if d["id"] != "chandigarh":
            assert dt.date.fromisoformat(r["day"]).month in d["best_months"], r
    # two consecutive days never share the same schedule
    s = {}
    for r in db.rows("SELECT day,at,activity FROM schedule ORDER BY day,pos"):
        s.setdefault(r["day"], []).append((r["at"], r["activity"]))
    days = list(s.values())
    assert all(a != b for a, b in zip(days, days[1:]))


def test_nothing_is_posted_before_it_happens(home):
    """A caption names its moment ("Friday, 11:45 a.m."), so the post must not go out before that moment."""
    planner.plan(START, 60, today=START)
    assert world.continuity_problems(START, 60) == []
    for p in db.rows("SELECT day,slot,kind,activity,scheduled_at FROM posts WHERE kind!='weekly'"):
        moment = db.one("SELECT at FROM schedule WHERE day=? AND activity=?", (p["day"], p["activity"]))["at"]
        assert moment <= p["scheduled_at"][11:16], p
    # the check itself notices a post that is moved too early
    p = db.one("SELECT id,day,scheduled_at FROM posts WHERE slot='reel-2' ORDER BY day LIMIT 1")
    db.run("UPDATE posts SET scheduled_at=? WHERE id=?", (p["scheduled_at"][:11] + "06:00" + p["scheduled_at"][16:], p["id"]))
    assert any("before the moment" in x for x in world.continuity_problems(START, 60))


def test_a_travel_day_starts_where_she_slept(home):
    planner.plan(START, 40, today=START)
    move = db.one("SELECT * FROM itinerary WHERE travel_from IS NOT NULL ORDER BY day LIMIT 1")
    day, origin, there = move["day"], move["travel_from"], move["dest"]
    s = db.rows("SELECT * FROM schedule WHERE day=? ORDER BY pos", (day,))
    arrive = next(i for i, e in enumerate(s) if e["activity"] == "arrive")
    assert {e["dest"] for e in s[:arrive]} == {origin} and {e["dest"] for e in s[arrive:]} == {there}
    assert "transit" in [e["activity"] for e in s[:arrive]]
    morning = db.one("SELECT caption,dest FROM posts WHERE day=? AND slot='reel-1'", (day,))
    assert morning["dest"] == origin and f", {world.dest(origin)['name']}." in morning["caption"]          # the dateline names where she woke up
    page = db.one("SELECT caption FROM posts WHERE day=? AND slot='story-1'", (day,))["caption"]
    assert world.dest(there)["name"] in page and world.dest(origin)["name"] in page                       # the day's page says it is a travel day
    evening = db.one("SELECT dest FROM posts WHERE day=? AND slot='reel-5'", (day,))
    assert evening["dest"] == there
    # the checker notices a morning that is set in the wrong place
    db.run("UPDATE schedule SET dest=? WHERE day=? AND pos=0", (there, day))
    assert any("wakes up in" in x or "change of place" in x for x in world.continuity_problems(START, 40))


def test_a_long_journey_is_a_night_flight(home):
    planner.plan(START, 50, today=START)
    move = next(m for m in db.rows("SELECT * FROM itinerary WHERE travel_from IS NOT NULL ORDER BY day") if world.long_haul(m["travel_from"], m["dest"]))
    day = dt.date.fromisoformat(move["day"])
    eve = db.rows("SELECT * FROM schedule WHERE day=? ORDER BY pos", ((day - dt.timedelta(1)).isoformat(),))
    s = db.rows("SELECT * FROM schedule WHERE day=? ORDER BY pos", (day.isoformat(),))
    there = world.dest(move["dest"])["name"]
    assert eve[-1]["activity"] == "depart" and eve[-1]["title"] == f"Night flight to {there}" and eve[-1]["dest"] == move["travel_from"]
    assert [e["activity"] for e in s[:2]] == ["inflight", "arrive"] and s[1]["at"] < "12:00" and "wake" not in [e["activity"] for e in s]
    assert s[0]["dest"] == move["travel_from"] and {e["dest"] for e in s[1:]} == {move["dest"]}
    first = db.one("SELECT format,caption,location_label,dest FROM posts WHERE day=? AND slot='reel-1'", (day.isoformat(),))
    assert first["format"] == "in-transit" and ", in the air." in first["caption"] and first["location_label"] == "In transit (AI concept)"
    page = db.one("SELECT caption,hashtags FROM posts WHERE day=? AND slot='story-1'", (day.isoformat(),))
    assert there in page["caption"] and "#" + re.sub(r"[^A-Za-z]", "", there) in page["hashtags"]
    for kind in ("reel", "story"):                                    # the day still fills every slot, and shows no moment twice
        acts = [p["activity"] for p in db.rows("SELECT activity FROM posts WHERE day=? AND kind=?", (day.isoformat(), kind))]
        assert len(acts) == 5 and len(set(acts)) == 5, acts
    hours = [p["scheduled_at"][11:13] for p in db.rows("SELECT scheduled_at FROM posts WHERE day=? AND kind='photo'", (day.isoformat(),))]
    assert "08" in hours and "10" not in hours and "12" in hours      # two photos from the plane, then none until she has landed
    assert world.continuity_problems(START, 50) == []
    db.run("UPDATE schedule SET activity='night' WHERE day=? AND activity='depart'", ((day - dt.timedelta(1)).isoformat(),))
    assert any("night flight" in x for x in world.continuity_problems(START, 50))
    assert not world.long_haul("chandigarh", "kerala") and world.long_haul("goa", "milan") and 6000 < world.km("goa", "milan") < 7500


def test_a_photo_every_hour_of_her_day(home):
    assert planner.photo_times() == [f"{h:02d}:00" for h in range(8, 24)]
    planner.plan(START, 45, today=START)
    assert planner.plan(START, 45, today=START) == 0                                               # planning again adds nothing
    assert world.continuity_problems(START, 45) == []
    for day in [r["day"] for r in db.rows("SELECT DISTINCT day FROM posts")]:
        photos = db.rows("SELECT * FROM posts WHERE day=? AND kind='photo' ORDER BY scheduled_at", (day,))
        moment = {e["activity"]: e["at"] for e in db.rows("SELECT activity,at FROM schedule WHERE day=?", (day,))}
        assert 13 <= len(photos) <= 16, (day, len(photos))
        angles = {}
        for p in photos:
            assert p["scheduled_at"][14:16] == "00" and moment[p["activity"]] < p["scheduled_at"][11:16], p     # on the hour, after its moment
            assert p["hook"] == p["title"] + "." and p["caption"].startswith(p["hook"]) and captions.check(p) == []
            angles.setdefault(p["activity"], []).append(json.loads(p["shots"])[0]["camera"])
        for cams in angles.values():                                                                # a moment at most twice, never from the same angle
            assert len(cams) <= 2 and len(set(cams)) == len(cams), (day, angles)
    all_photos = [p["caption"] for p in db.rows("SELECT caption FROM posts WHERE kind='photo'")]
    assert len(set(all_photos)) == len(all_photos)                                                  # no two photo captions are the same
    settings.cfg()["photos"]["hourly"] = False
    assert planner.photo_times() == [] and planner.plan(START + dt.timedelta(60), 1, today=START) == 12


IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


@pytest.fixture
def groq(home, fake, monkeypatch):
    """A Groq key in .env, with the stand-in server answering for Groq."""
    from myra import writer
    monkeypatch.setattr(writer, "GROQ", fake.url + "/openai/v1")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_" + "testkey0" * 5)
    planner.plan(START, 2, today=START)
    return fake.groq


def test_a_writer_rewords_the_next_captions_and_every_check_still_applies(groq):
    from myra import writer
    dawn = dt.datetime(2027, 1, 1, 6, 0, tzinfo=IST)
    before = {p["id"]: p for p in db.rows("SELECT * FROM posts")}
    groq["answer"] = '{"text": "I keep the first hour quiet and let the rest of the day argue with me."}'
    assert captions.polish_due(dawn, limit=4) >= 2
    done = db.rows("SELECT * FROM posts WHERE writer='groq'")
    for p in done:
        old = before[p["id"]]
        assert "first hour quiet" in p["caption"] and p["hook"] == old["hook"] and p["caption"].startswith(old["hook"]) and captions.check(p) == []
        assert captions.disclosure() in p["caption"] and p["hashtags"] in p["caption"] and p["caption"] != old["caption"] and p["status"] == "planned"
    assert {p["slot"] for p in done} <= {"photo-08", "reel-1", "photo-09", "story-1"} and "story-1" not in {p["slot"] for p in done}      # the day's page is left as written
    assert db.one("SELECT writer FROM posts WHERE slot='story-1' AND day='2027-01-01'")["writer"] == "library"
    assert all(auth == "Bearer gsk_" + "testkey0" * 5 for _, auth, _ in groq["calls"]) and groq["calls"][0][0].endswith("/models")
    assert json.loads(groq["calls"][1][2])["model"] == "openai/gpt-oss-20b"                              # the text model, not the speech one
    stored = json.dumps(db.rows("SELECT * FROM events")) + json.dumps(db.rows("SELECT * FROM settings")) + json.dumps(writer.groq_state())
    assert "gsk_" not in stored and "testkey0" not in stored
    # a rewording that invents things is thrown away, and the post keeps the library's line
    for bad in ('{"text": "Picked this up at Harrods yesterday, worth every rupee."}', '{"text": "Only $900 this week, so I bought two."}',
                '{"text": "Sponsored by a friend of the family, naturally."}', '{"text": "Love this #blessed morning"}', '{"text": "ok"}'):
        groq["answer"] = bad
        n = len(db.rows("SELECT 1 FROM posts WHERE writer='groq'"))
        assert captions.polish_due(dawn, limit=2) == 0 and len(db.rows("SELECT 1 FROM posts WHERE writer='groq'")) == n
    assert any("was not used" in e["message"] for e in db.rows("SELECT message FROM events"))
    # a post that is already being made, or made, is never reworded; a Short always says what its Reel says
    groq["answer"] = '{"text": "The light did the talking, so I let it."}'
    db.run("UPDATE posts SET status='review' WHERE slot='reel-5' AND day='2027-01-01'")
    captions.polish_due(dt.datetime(2027, 1, 1, 15, 0, tzinfo=IST), limit=40)
    late = db.one("SELECT caption,writer FROM posts WHERE slot='reel-5' AND day='2027-01-01'")
    assert late["writer"] is None and late["caption"] == next(p["caption"] for p in before.values() if p["slot"] == "reel-5" and p["day"] == "2027-01-01")
    reel, short = (db.one("SELECT caption,writer FROM posts WHERE slot=? AND day='2027-01-01'", (s,)) for s in ("reel-4", "short-1"))
    assert reel["writer"] == "groq" and short["caption"] == reel["caption"]
    assert len({p["caption"] for p in db.rows("SELECT caption FROM posts WHERE kind!='short'")}) == len(db.rows("SELECT 1 FROM posts WHERE kind!='short'"))


def test_when_groq_says_stop_the_studio_waits_and_the_library_carries_on(groq, monkeypatch):
    from myra import writer
    dawn = dt.datetime(2027, 1, 1, 6, 0, tzinfo=IST)
    groq["mode"] = "limit"
    assert captions.polish_due(dawn) == 0
    wait = writer.groq_state()["waiting_until"]
    assert wait and 1700 < (dt.datetime.fromisoformat(wait) - dt.datetime.now(dt.timezone.utc)).total_seconds() <= 1800       # Groq said half an hour
    calls = len(groq["calls"])
    groq["mode"] = "ok"
    assert captions.polish_due(dawn) == 0 and len(groq["calls"]) == calls and writer.available() == []      # not asked again until then, by any route
    assert db.rows("SELECT 1 FROM posts WHERE writer IS NOT NULL") == []                                    # the posts keep their written captions, to be tried later
    assert all(captions.check(p) == [] for p in db.rows("SELECT * FROM posts"))
    db.put("groq_wait_until", None)
    settings.cfg()["groq"]["max_per_day"] = writer.groq_state()["today"] + 1
    assert captions.polish_due(dawn, limit=8) == 1 and writer.available() == []                             # the studio's own daily cap
    settings.cfg()["groq"]["max_per_day"] = 80
    groq["mode"] = "refuse"
    assert captions.polish_due(dawn) == 0 and writer.groq_state()["refused"] and writer.available() == []
    calls = len(groq["calls"])
    assert captions.polish_due(dawn) == 0 and len(groq["calls"]) == calls                                   # a refused key is not tried again
    monkeypatch.setenv("GROQ_API_KEY", "gsk_" + "another1" * 5)
    assert not writer.groq_state()["refused"]                                                               # a new key gets a fresh start
    calls = len(groq["calls"])
    monkeypatch.setenv("GROQ_API_KEY", "gsk_" + "another1" * 5 + ", gsk_" + "another2" * 5)                  # two accounts' keys in one line
    assert writer.available() == [] and captions.polish_due(dawn) == 0 and len(groq["calls"]) == calls       # neither is used
    assert any("more than one key" in e["message"] for e in db.rows("SELECT message FROM events")) and "another" not in json.dumps(db.rows("SELECT * FROM events"))
    # the next writer in the order takes over when the first cannot answer
    monkeypatch.delenv("GROQ_API_KEY")
    settings.cfg()["ollama"].update(enabled=True, url=groq_url(monkeypatch))
    assert writer.available() == ["ollama"] and captions.polish_due(dawn, limit=2) >= 1
    assert db.one("SELECT caption FROM posts WHERE writer='ollama'")["caption"].count("The local model keeps it short.") == 1


def groq_url(monkeypatch):
    from myra import writer
    return writer.GROQ.replace("/openai/v1", "")


def test_slots_set_too_early_wait_for_their_moment(home):
    settings.cfg().update(reel_times=["05:00", "09:00", "11:00", "12:00", "13:00"], story_times=["05:30", "06:00", "10:00", "15:00", "18:00"], carousel_time="07:00")
    planner.plan(START, 14, today=START)
    assert world.continuity_problems(START, 14) == []
    first = db.one("SELECT scheduled_at,activity FROM posts WHERE day=? AND slot='reel-1'", (START.isoformat(),))
    assert first["activity"] == "wake" and first["scheduled_at"][11:16] > "06:30"          # nothing has happened at 05:00, so it waits for the wake-up


def test_no_coat_indoors(home):
    planner.plan(START, 120)
    assert not db.rows(f"SELECT * FROM schedule WHERE place IN ({','.join('?' * len(world.INDOOR))}) AND outfit IN ({','.join('?' * len(world.OUTERWEAR))})", (*world.INDOOR, *world.OUTERWEAR))


def test_ideas_fit_the_hour_and_the_season(home):
    planner.plan(START, 365)
    for r in db.rows("SELECT day,at,title,dest,activity FROM schedule WHERE activity IN ('explore','golden')"):
        assert not world.MORNING_WORDS.search(r["title"]) and not world.NIGHT_WORDS.search(r["title"]) and not world.MIDDAY_WORDS.search(r["title"]), r
        assert r["at"] >= "18" or not world.SUNSET_WORDS.search(r["title"]), r
        assert r["activity"] != "golden" or not world.AFTERNOON_WORDS.search(r["title"]), r
        assert world.in_season(r["title"], world.dest(r["dest"]), dt.date.fromisoformat(r["day"])), r          # no winter coat in June
    for day in {r["day"] for r in db.rows("SELECT day FROM schedule")}:                                         # never the same idea twice in one day
        t = [r["title"] for r in db.rows("SELECT title FROM schedule WHERE day=? AND activity IN ('explore','golden')", (day,))]
        assert len(t) == len(set(t)), (day, t)
    summer = dt.date(2027, 6, 15)
    home_ideas = {world.concept(world.dest("chandigarh"), summer + dt.timedelta(i), w) for i in range(30) for w in ("day", "golden")}
    assert len(home_ideas) >= 7 and not any("coat" in c.lower() or "winter" in c.lower() for c in home_ideas)
    assert world.concept(world.dest("goa"), START, "lunch") == "Slow seafood lunch" and world.concept(world.dest("chandigarh"), START, "lunch") is None


def test_captions_disclose_and_vary(home):
    planner.plan(START, 30)
    posts = db.rows("SELECT * FROM posts ORDER BY scheduled_at")
    assert all(captions.check(p) == [] for p in posts)
    reels = [p["caption"] for p in posts if p["kind"] == "reel"]
    assert len(set(reels)) == len(reels)
    hooks = [p["hook"] for p in posts if p["kind"] == "reel"]
    assert all(a != b for a, b in zip(hooks, hooks[1:]))


@pytest.mark.parametrize("text,why", [("Sponsored by a friend", "brand deal"), ("I bought this", "purchase"), ("Only $4,000", "price"), ("Get 20% off", "discount"), ("I am a real person", "denies")])
def test_false_claims_are_caught(home, text, why):
    assert any(why in v for v in captions.violations(text))


def test_caption_gate(home):
    ok = {"caption": f"Hello.\n\n{captions.disclosure()}", "alt_text": "x"}
    assert captions.check(ok) == []
    assert captions.check({**ok, "caption": "Hello."})
    assert captions.check({**ok, "caption": ok["caption"] + " #a #b #c #d #e #f"})
    assert any("Dior" in b for b in captions.check({**ok, "caption": "A Dior jacket. " + captions.disclosure()}))
    products.save("https://www.dior.com/x", "Dior", "official", {"name": "Bag", "category": None, "price": None, "currency": None, "availability": None})
    assert captions.check({**ok, "caption": "A Dior jacket. " + captions.disclosure()}) == []


def _headlines(*titles):
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    for i, t in enumerate(titles):
        db.run("INSERT INTO feed_items(feed,title,link,published,topics,score) VALUES('x',?,?,?,'fashion',1)", (t, f"https://example.org/{i}", now))


def test_headlines_steer_the_coming_week_only(home):
    _headlines("Tailoring returns to the runway", "A new era for bespoke suit makers", "Blazer season: tailoring notes", "Hotel openings to watch", "A hotel in the hills", "Why hotel design went quiet",
               "Handloom weavers get their due", "Artisan textile co-ops find new buyers", "Embroidery ateliers are hiring again", "One piece about watches")
    assert planner.current_themes() == ["tailoring", "hotels", "craft and handloom"]       # watches: one headline is not a trend
    today = dt.date(2027, 3, 1)
    planner.plan(today, 21, today=today)
    led = db.rows("SELECT day,format,trend,caption,outfit FROM posts WHERE trend IS NOT NULL AND kind='reel' ORDER BY day")
    assert 2 <= len(led) <= 7 and {r["trend"] for r in led} <= set(planner.current_themes())
    assert all(r["day"] <= "2027-03-08" for r in led)                       # nothing three weeks out says "this week"
    assert all(r["format"] in captions.THEME_FORMATS[r["trend"]] for r in led)
    assert all(any(line in r["caption"] for line in captions.TREND_LINES[r["trend"]]) for r in led)
    days = [r["day"] for r in led]
    assert len(set(days)) == len(days)                                      # one trend post a day at most
    lines = [line for r in led for line in captions.TREND_LINES[r["trend"]] if line in r["caption"]]
    assert len(set(lines)) == len(lines)                                    # and no line twice
    for r in led:
        look = captions.THEME_OUTFIT.get(r["trend"])
        if look and r["format"] == "ootd":
            assert re.search(look, world.outfits()[r["outfit"]]["description"])
    assert all(captions.check(p) == [] for p in db.rows("SELECT * FROM posts"))
    assert not db.rows("SELECT 1 x FROM posts WHERE trend IS NOT NULL AND day>'2027-03-08'")


def test_headline_themes_are_not_fooled_by_lookalike_words(home):
    plain = ["Ten shows to watch this season", "The fashion house reports record sales", "Resort wear lands early", "A lawsuit over a logo", "Minimal impact from tariffs, analysts say",
             "Indian retailer posts quarterly results", "A suite of new tools for buyers"]
    assert [t for t in plain if rss.score(t)] == ["Resort wear lands early"]              # only as travel, never as a hotel story
    hits = {"Swiss watches slow down": "watches", "A hotel for readers": "hotels", "New resorts open in the hills": "hotels", "The return of the suit": "tailoring",
            "Indian couture week opens": "sari and Indian fashion", "A villa in white stone": "interiors"}
    for title, theme in hits.items():
        assert re.search(rss.THEMES[theme], title, re.I), title


def test_no_headlines_no_trend_claims(home):
    planner.plan(START, 14, today=START)
    assert not db.rows("SELECT 1 x FROM posts WHERE trend IS NOT NULL")
    assert not [p for p in db.rows("SELECT caption FROM posts") if "this week" in p["caption"].lower() and "headlines" in p["caption"].lower()]


def test_verified_product_becomes_a_study_post(home):
    planner.plan_day(dt.date(2027, 3, 1))
    assert not db.rows("SELECT 1 x FROM posts WHERE format='product-feature'")       # nothing verified, nothing featured
    products.save("https://www.rimowa.com/x", "Rimowa", "official", {"name": "Original Cabin", "category": "luggage", "price": 1.0, "currency": "EUR", "availability": None})
    planner.plan(dt.date(2027, 3, 2), 20, today=dt.date(2027, 3, 2))
    f = db.rows("SELECT * FROM posts WHERE format='product-feature' AND kind='reel'")
    assert len(f) == 1                                                                 # once in three weeks per product
    c = f[0]["caption"]
    assert "Original Cabin" in c and "Rimowa" in c and "EUR" not in c and captions.check(f[0]) == []
    assert "Rimowa" not in json.loads(f[0]["shots"])[0]["scene"]                       # the photo never shows the product
    db.run("UPDATE products SET verified_at='2026-01-01T00:00:00+00:00'")
    assert any("Rimowa" in b for b in captions.check(f[0]))                            # a stale record blocks it again


def test_rename_changes_every_word(home):
    from myra import identity, prompts
    planner.plan(START, 3, today=START)
    r = identity.rename("Mira Vaani")
    assert r["planned_posts_cleared"] == 37 + 3 * 16 and prompts.persona()["hashtag"] == "MiraVaani"
    planner.plan(START, 3, today=START)
    posts = db.rows("SELECT * FROM posts")
    text = json.dumps(posts)
    assert "Veda" not in text and "Myra" not in text and "#MiraVaani" in text and "The Vaani residence" in text
    assert "Mira Vaani is a fictional, AI-generated character" in posts[0]["caption"] and all(captions.check(p) == [] for p in posts)
    assert "Mira Vaani" in (home / "brand/instagram_bio.txt").read_text(encoding="utf-8")
    db.run("UPDATE posts SET status='review' WHERE id=?", (posts[0]["id"],))
    with pytest.raises(identity.IdentityError, match="already made"):
        identity.rename("Someone Else")
    with pytest.raises(identity.IdentityError):
        identity.rename("Single")


def test_story_world_files_are_complete(home):
    ds = world.dests()
    assert len(ds) == 41 and len({d["id"] for d in ds}) == 41
    for d in ds:
        assert len(d["bands"]) == 4 and set(d["bands"]) <= {"cold", "cool", "mild", "warm", "hot"} and len(d["concepts"]) >= 8 and len(set(d["concepts"])) == len(d["concepts"]) and d["best_months"]
        for b in set(d["bands"]):
            assert [o for o in world.outfits().values() if b in o["bands"] and "day" in o["occasions"]]


def test_character_is_an_adult_everywhere():
    p = prompts.profile()
    assert p["age"] == 21 and p["adult"] and p["fictional"] and p["ai_generated"]
    assert "21-year-old adult" in prompts.identity_text() and "adult woman" in prompts.with_reference("x")


def test_bio_fits_instagram():
    bio = (settings.path("brand/instagram_bio.txt")).read_text(encoding="utf-8").strip()
    assert len(bio) <= 150 and "Fictional AI" in bio


RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>T</title>
<item><title>Quiet luxury tailoring returns &lt;b&gt;now&lt;/b&gt;</title><link>https://fashionunited.info/a</link><pubDate>Thu, 24 Dec 2026 06:00:00 +0000</pubDate><description>Long article body</description></item>
<item><title>Bad link</title><link>javascript:alert(1)</link></item>
<item><title>Designer dies aged 90</title><link>https://fashionunited.info/b</link></item></channel></rss>"""


def test_rss_parse_keeps_headlines_only(home):
    items = rss.parse(RSS, {"id": "x", "topics": ["fashion"]})
    assert [i["title"] for i in items] == ["Quiet luxury tailoring returns now"]
    assert "Long article" not in json.dumps(items) and items[0]["published"].startswith("2026-12-24T06:00")
    db.run("INSERT INTO feed_items(feed,title,link,published) VALUES(:feed,:title,:link,:published)", {**items[0], "published": dt.datetime.now(dt.timezone.utc).isoformat()})
    assert {t["theme"] for t in rss.trends()} == {"tailoring", "quiet luxury"}


def test_product_extraction_never_guesses(home):
    page = '<script type="application/ld+json">{"@graph":[{"@type":"Product","name":"Silk Scarf","offers":{"@type":"Offer","price":"520","priceCurrency":"EUR","availability":"https://schema.org/InStock"}}]}</script>'
    assert products.extract(page) == {"name": "Silk Scarf", "category": None, "price": 520.0, "currency": "EUR", "availability": "InStock"}
    two = page.replace('{"@type":"Offer","price":"520","priceCurrency":"EUR","availability":"https://schema.org/InStock"}', '[{"price":"1","priceCurrency":"EUR"},{"price":"2","priceCurrency":"EUR"}]')
    assert products.extract(two)["price"] is None          # two prices: say nothing instead of choosing
    with pytest.raises(products.ProductError):
        products.extract("<p>Silk scarf, 520 euros</p>")
    for bad in ("https://dior.com.evil.example/x", "https://notdior.com/x"):
        with pytest.raises(products.ProductError):
            products.brand_for(bad)


def test_cost_guard(home, monkeypatch):
    import requests
    monkeypatch.setattr(requests, "request", lambda *a, **k: pytest.fail("a blocked request left the computer"))
    for u in ("https://api.openai.com/v1/images", "https://api.replicate.com/x", "http://graph.facebook.com/x", "https://graph.facebook.com.evil.example/", "file:///etc/passwd"):
        with pytest.raises(guard.CostGuardError):
            guard.request("GET", u)
    r = guard.report()
    assert r["total_inr"] == 0 and sum(h["blocked"] for h in r["hosts"]) == 5


def test_cost_guard_checks_redirects(home, monkeypatch):
    import requests
    r = requests.Response()
    r.status_code, r.headers["location"] = 302, "https://api.openai.com/x"
    monkeypatch.setattr(requests, "request", lambda *a, **k: r)
    with pytest.raises(guard.CostGuardError):
        guard.request("GET", "https://github.com/x")


def test_every_network_call_goes_through_the_guard():
    import re
    for f in settings.path("myra").glob("*.py"):
        if f.name != "guard.py":
            assert not re.search(r"requests\.(get|post|put|request)\(|urlopen|httpx", f.read_text(encoding="utf-8")), f


def test_secrets_are_redacted(home, monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", "supersecretvalue")
    db.log("error", "x", "failed with supersecretvalue and access_token=abc123&x=1")
    m = db.one("SELECT message FROM events")["message"]
    assert "supersecret" not in m and "abc123" not in m


def test_env_file_is_private(home):
    import os
    settings.write_secret("IG_USER_ID", "5")
    assert settings.secret("IG_USER_ID") == "5" and os.stat(home / ".env").st_mode & 0o077 == 0


def test_models_come_from_the_official_source_or_a_pinned_mirror(home, monkeypatch):
    import hashlib
    import io
    import tarfile

    import requests

    from myra import identity
    for f in (home / "models").iterdir():
        f.unlink()
    A, B, B2 = b"a" * 1_100_000, b"b" * 1_100_000, b"c" * 1_100_000
    sha = lambda x: hashlib.sha256(x).hexdigest()
    monkeypatch.setattr(identity, "MODELS", {"sface.onnx": ("https://github.com/o/a", sha(A), True), "face_landmarker.task": ("https://storage.googleapis.com/o/b", sha(B), False)})

    def tarball(**files):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as t:
            for name, data in files.items():
                info = tarfile.TarInfo(f"package/weights/{name}")
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
        return buf.getvalue()

    def reply(content):
        r = requests.Response()
        r.status_code, r._content = 200, content
        return r
    served = {"https://github.com/o/a": b"x" * 1_100_000,               # official, but not the file we expect: refused
              "https://storage.googleapis.com/o/b": B2,                  # Google's own copy, different bytes: accepted, and said so
              identity.MIRROR: tarball(**{"sface.onnx": A})}
    monkeypatch.setattr(identity.guard, "request", lambda method, url, **k: reply(served[url]))
    out = identity.fetch_models()
    assert "mirror" in out["sface.onnx"] and (home / "models/sface.onnx").read_bytes() == A
    assert "official" in out["face_landmarker.task"] and "differs" in out["face_landmarker.task"] and (home / "models/face_landmarker.task").read_bytes() == B2
    assert set(identity.fetch_models().values()) == {"ready, identical to the tested copy", "ready (the official file; it differs from the tested copy)"}

    (home / "models/sface.onnx").unlink()
    served[identity.MIRROR] = tarball(**{"sface.onnx": b"tampered" * 200_000})
    with pytest.raises(identity.IdentityError, match="checksum"):
        identity.fetch_models()
    assert not (home / "models/sface.onnx").exists()                    # a copy that fails its checksum is never written

    def offline(method, url, **k):
        raise requests.ConnectionError()
    monkeypatch.setattr(identity.guard, "request", offline)
    with pytest.raises(identity.IdentityError, match="Check the connection"):
        identity.fetch_models()
    (home / "models/sface.onnx").write_bytes(A)
    again = identity.fetch_models(official=True)                        # offline, but nothing is missing: keep what is here
    assert "kept the copy" in again["face_landmarker.task"] and (home / "models/face_landmarker.task").read_bytes() == B2
