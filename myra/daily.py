"""Stage 5: one fully automatic Reel a day, with no person in the loop.

    python -m myra.daily plan DIR       read the feeds, let the AI brain pick a trending theme and write the brief (DIR/brief.json)
    python -m myra.daily make DIR       start the photo and the moving shot on Kaggle's free GPU
    python -m myra.daily wait           wait for Kaggle
    python -m myra.daily finish DIR     fetch, check the face, make the Reel file and (if the gate is open) post it

The gate: nothing is posted until a person has approved the first batch once (identity/first_batch_approved.json is on main).
After that no per-post choice is asked of anyone. The brain only ever reacts to a THEME that is trending (for example a festival,
a travel season, a food or fashion mood), never to a named real person, a tragedy, politics, religion, a brand or a product claim,
and every caption carries the AI disclosure. The character is never said to have visited a real place.
"""
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import feedparser

from . import db, facebook, guard, identity, igaudio, instagram, kaggle, pipeline, prompts, rss, settings, writer

LANE = ("luxury lifestyle, travel and hotels, fashion and jewellery, food and dining, wellness, festivals and seasons, Punjabi and Indian culture and heritage, "
        "design and interiors, everyday technology")
AVOID = re.compile(r"\b(kill\w*|dead|dies|died|death|murder|rape|assault|attack|blast|bomb|terror\w*|war|army|police|arrest\w*|court|verdict|election|vote|poll|minister|bjp|congress|"
                   r"modi|trump|protest|riot|religio\w*|temple|mosque|church|caste|covid|cancer|disease|hospital|suicide|scam|fraud|lawsuit|betting|casino|crypto|bitcoin|"
                   r"stock|share price|sensex|nifty|ipl|cricket|match|score|vs|odds|lottery|nude|sex\w*|porn\w*|leak\w*|mms)\b", re.I)
STATE_FILE = "daily.json"
APPROVAL = "identity/first_batch_approved.json"
SECONDS = 3.0


# ---- reading the feeds -------------------------------------------------------------------------------
def gather() -> list:
    """Headlines and search trends only: title, publisher, traffic. No article text and no pictures are kept."""
    out = []
    for f in settings.load("rss/trending.yaml")["feeds"]:
        try:
            if not rss.allowed_by_robots(f["url"]):
                continue
            r = guard.request("GET", f["url"], timeout=30)
            r.raise_for_status()
            for e in feedparser.parse(r.content).entries[:40]:
                t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", e.get("title", ""))).strip()[:160]
                if t and not AVOID.search(t):
                    out.append({"feed": f["id"], "title": t, "traffic": str(e.get("ht_approx_traffic", "")), "weight": f.get("weight", 1)})
        except Exception as e:                       # one feed down never stops the day
            print(f"feed {f['id']} skipped: {type(e).__name__}", file=sys.stderr)
    seen, uniq = set(), []
    for x in out:
        k = x["title"].lower()
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    return uniq


# ---- the brain ---------------------------------------------------------------------------------------
BRAIN = """You are the creative director of an Instagram Reels account for Myra Veda, a fictional AI-generated Indian luxury lifestyle and travel character (age 21).
Her lane: {lane}.
Below are headlines and search trends from India right now. Pick the ONE that Myra can react to as a THEME in a beautiful, aspirational, positive way.
Rules: never use a named real person, a brand, politics, religion, sport results, crime, tragedy, health or money advice; if nothing fits, set "pick" to null and invent a timeless
seasonal idea in her lane for today ({today}). Do not claim she visited, owns or was invited anywhere real. Do not invent prices, offers or facts.
Make it built to perform on Reels: the first 3 seconds must hold attention (a clear visual hook and an on-screen idea that creates curiosity); the shot should loop smoothly; the caption should be worth saving or sharing (a small useful or relatable idea, a gentle reason to save it for later); keep it short, warm and original.
Already used recently (do not repeat): {used}
Candidates:
{items}
Answer with JSON only:
{{"pick": <number or null>, "theme": "<3-6 words>", "scene": "<what a camera sees: Myra in ONE elegant, realistic setting doing ONE simple thing; no text, no brands, no other identifiable people>",
"outfit": "<one unbranded outfit>", "motion": "<one gentle camera or body movement, 12 words>", "hook": "<on-screen idea in 5-8 words, plain>",
"caption": "<2-3 short sentences in first person, calm, warm, a little dry, ending with a gentle line that makes it worth saving; no emojis, no hashtags>", "hashtags": ["<6 to 8 lowercase tags without #>"]}}"""


def _json(raw):
    m = re.search(r"\{.*\}", raw or "", re.S)
    return json.loads(m[0]) if m else {}


def think(cands, used) -> dict:
    """Asks the writer (Groq, Free plan) to choose and to write. Returns a checked brief, or the built-in fallback."""
    items = "\n".join(f"{i + 1}. {c['title']}" + (f" ({c['traffic']} searches)" if c["traffic"] else "") for i, c in enumerate(cands[:40])) or "(none today)"
    today = dt.date.today().strftime("%d %B")
    prompt = BRAIN.format(lane=LANE, today=today, used=", ".join(used[-15:]) or "nothing yet", items=items)
    brief = None
    for name in writer.order():
        try:
            brief = _json(writer.WRITERS[name](prompt))
            if brief:
                brief["writer"] = name
                break
        except Exception as e:
            print(f"writer {name} could not answer: {type(e).__name__}", file=sys.stderr)
    problems = check(brief or {})
    if brief and not problems:
        n = brief.get("pick")
        brief["source"] = cands[n - 1]["title"] if isinstance(n, int) and 1 <= n <= len(cands) else None
        return brief
    if brief:
        print("brain brief rejected: " + "; ".join(problems), file=sys.stderr)
    return fallback(used)


def check(b) -> list:
    bad = []
    for k in ("theme", "scene", "outfit", "motion", "hook", "caption"):
        if not isinstance(b.get(k), str) or not b[k].strip():
            bad.append(f"no {k}")
    text = " ".join(str(b.get(k, "")) for k in ("theme", "scene", "outfit", "motion", "hook", "caption"))
    if AVOID.search(text):
        bad.append("touches a topic that is never used")
    if re.search(r"https?://|@\w|#\w|\u20b9|\$|\d+\s?%|\bfree\b|\bdiscount|\bsale\b|\boffer\b|\bgiveaway|\bvisited\b|\bi went\b|\bi flew\b|\bsponsor|\bpartner", text, re.I):
        bad.append("contains a link, price, offer or a claim it must not make")
    if len(str(b.get("caption", "")).split()) > 70:
        bad.append("caption too long")
    tags = b.get("hashtags")
    if not isinstance(tags, list) or not 3 <= len(tags) <= 10 or not all(isinstance(t, str) and re.fullmatch(r"[a-z0-9]{2,30}", t) for t in tags):
        bad.append("hashtags not usable")
    return bad


FALLBACKS = [
    ("winter morning calm", "standing at a sunlit window with a cup of tea, soft winter light on her face", "a soft cream wool wrap and ivory knit", "a slow gentle push-in as she turns her head toward the light", "A slow winter morning", "Some mornings ask for nothing but warm tea and good light. I am keeping this one simple."),
    ("heritage courtyard evening", "walking slowly through a quiet stone courtyard garden at golden hour", "an ivory silk kurta set with a fine tonal border", "a gentle tracking shot beside her as the breeze moves her dupatta", "Golden hour, unhurried", "I like the hour when everything slows down and the stone turns gold. It is the best light of the day."),
    ("travel day elegance", "waiting in a bright airport lounge with a small leather travel bag, reading a paperback", "a camel coat over a cream knit and straight trousers", "a slow drift closer as she looks up and smiles softly", "Travel day, softly", "Packing light and travelling slowly is its own kind of luxury. I am learning that."),
    ("quiet dinner glow", "at a candle-lit restaurant table, one hand around a glass of water, soft smile", "a deep emerald satin dress", "a subtle push-in as the candle flame moves", "An evening worth dressing for", "Dinner by candlelight, no phone in sight. This is the version of the evening I like best."),
]


def fallback(used) -> dict:
    """Without a brain the day still runs: a timeless idea in her lane, rotated so it does not repeat soon."""
    i = len(used) % len(FALLBACKS)
    theme, scene, outfit, motion, hook, caption = FALLBACKS[i]
    return {"pick": None, "theme": theme, "scene": scene, "outfit": outfit, "motion": motion, "hook": hook, "caption": caption,
            "hashtags": ["luxurylifestyle", "indianluxury", "traveldiaries", "quietluxury", "fictionalcharacter", "aicreator"], "writer": "built-in", "source": None}


def caption_text(b) -> str:
    tags = " ".join("#" + t for t in b["hashtags"][:8])
    topic = f"Inspired by what is trending: {b['theme']}." if b.get("source") else ""
    return f"{b['caption'].strip()}\n\n{topic}\n{prompts.disclosure()}\n\n{tags}".replace("\n\n\n", "\n\n").strip()


def plan(folder) -> dict:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    st = state()
    cands = gather()
    used = [p["theme"] for p in st["posted"]]
    b = think([c for c in cands if c["title"] not in st.get("used_sources", [])], used)
    b["day"] = dt.date.today().isoformat()
    b["candidates_seen"] = len(cands)
    (folder / "brief.json").write_text(json.dumps(b, indent=2, ensure_ascii=False), encoding="utf-8")
    return {k: b[k] for k in ("theme", "writer", "source", "hook")} | {"candidates_seen": len(cands)}


# ---- making the film ---------------------------------------------------------------------------------
def jobs(b, attempt=0) -> list:
    cfg = settings.cfg()["image"]
    seed = 51000 + (dt.date.today().toordinal() % 9000) * 10 + attempt
    shot = {"scene": b["scene"], "outfit": b["outfit"], "hair": "long hair in soft natural waves", "jewellery": "small gold earrings",
            "camera": "medium portrait from the waist up, 50mm lens, natural expression", "light": "soft natural light that suits the setting"}
    text = prompts.shot(shot)
    motion = ("A gentle, natural, realistic moving shot: " + b["motion"] + ". Same woman, same face, same outfit and place throughout, no sudden changes")
    return [{"id": "photo1", "kind": "image", "seed": seed, "prompt": text, "width": cfg["width"], "height": cfg["height"]},
            {"id": "video1", "kind": "motion", "from": "photo1", "seed": seed, "prompt": motion, "seconds": SECONDS, "size": [480, 832], "steps": 12}]


def make(folder, attempt=0) -> dict:
    b = json.loads((Path(folder) / "brief.json").read_text(encoding="utf-8"))
    c = kaggle.check()
    if not c["ready"]:
        raise kaggle.KaggleError("; ".join(c["problems"]))
    bad = identity.verify_lock()
    if bad or not identity.locked():
        raise kaggle.KaggleError("The face is not locked" + (": " + "; ".join(bad) if bad else ""))
    refs = [r for r in pipeline._references() if Path(r).exists()]
    if not refs:
        raise kaggle.KaggleError("No face references found")
    d = kaggle.build(jobs(b, attempt), refs)
    out = kaggle._run(["kernels", "push", "-p", str(d)], timeout=900)
    return {"started": True, "attempt": attempt, "kaggle_said": out.strip()[-200:]}


def _reel_file(src, dst):
    """Instagram wants H.264, yuv420p, AAC. The generated clip has no sound, so an original, licence-free music pad (made by video.pad_audio) is added.
    If Instagram's own trending track is attached afterwards, that is laid over it by Instagram's audio settings."""
    import time
    from . import video
    pad = Path(str(dst) + ".pad.wav")
    video.pad_audio(pad, 40, int(time.time()) % 100000)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-i", str(pad), "-map", "0:v:0", "-map", "1:a:0", "-shortest",
           "-vf", "scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", str(dst)]
    subprocess.run(cmd, check=True)


# ---- state and the gate ------------------------------------------------------------------------------
def _state_path() -> Path:
    return Path(settings.ROOT) / "state_repo" / STATE_FILE


def state() -> dict:
    p = _state_path()
    st = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    st.setdefault("posted", [])
    st.setdefault("used_sources", [])
    st.setdefault("used_tracks", [])
    return st


def save_state(st):
    p = _state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    st["posted"] = st["posted"][-120:]
    st["used_sources"] = st["used_sources"][-300:]
    st["used_tracks"] = st["used_tracks"][-30:]
    p.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")


def gate() -> list:
    """Why posting must wait, or an empty list. Honest rules that no setting turns off."""
    why = []
    if not settings.path(APPROVAL).exists():
        why.append("the first batch (10 photos and 3 moving shots) has not been approved by a person yet")
    if not identity.locked() or identity.verify_lock():
        why.append("the face is not locked, or it changed after locking")
    if not (settings.secret("IG_USER_ID") and settings.secret("IG_ACCESS_TOKEN")):
        why.append("Instagram is not connected")
    return why


def finish(folder, src) -> dict:
    """Fetches nothing itself: src is where the Kaggle files were pulled. Checks the face, builds the Reel, posts it if the gate is open."""
    folder, src = Path(folder), Path(src)
    b = json.loads((folder / "brief.json").read_text(encoding="utf-8"))
    photo, clip = src / "photo1.png", src / "video1.mp4"
    if not photo.exists() or not clip.exists():
        raise RuntimeError("Kaggle did not return both the photo and the moving shot")
    p = identity.check(identity.read(photo))
    v = identity.check_video(clip)
    report = {"photo": p["verdict"], "photo_reasons": p.get("reasons"), "video": v["verdict"], "video_reasons": v.get("reasons")}
    (folder / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if "fail" in (p["verdict"], v["verdict"]):
        raise RuntimeError("The face check refused today's film (" + "; ".join((p.get("reasons") or []) + (v.get("reasons") or [])) + "). Nothing was posted")
    reel = folder / "reel.mp4"
    _reel_file(clip, reel)
    wait = gate()
    if wait:
        return {"posted": False, "waiting_because": wait, "file": str(reel)}
    st = state()
    track = None
    try:
        post = {"kind": "reel", "audio": None, "id": 0}
        pool = [t for t in igaudio.candidates() if t["id"] not in st["used_tracks"]]
        track = pool[0] if pool else None
    except Exception as e:
        print(f"no trending track ({type(e).__name__}); the Reel carries its own sound", file=sys.stderr)
    cap = caption_text(b)
    cid = None
    if track:
        try:
            cid = instagram.create_video(reel, "reel", cap, audio=igaudio.mix({"media_path": None}, track))
            instagram.wait(cid)
        except instagram.InstagramError as e:
            print(f"Instagram did not take the track ({e}); uploading with its own sound", file=sys.stderr)
            cid, track = None, None
    if not cid:
        cid = instagram.create_video(reel, "reel", cap)
        instagram.wait(cid)
    media = instagram.publish(cid)
    try:
        link = instagram.permalink(media)
    except Exception:
        link = None
    fb = None
    if facebook.connected():
        try:
            fb = facebook.post_reel(reel, cap)["link"]
        except Exception as e:       # Instagram already went out; a Facebook problem must not undo it or fail the run
            print(f"Facebook did not take the Reel: {e}", file=sys.stderr)
    st["posted"].append({"day": b["day"], "theme": b["theme"], "writer": b.get("writer"), "source": b.get("source"), "track": track and track.get("title"), "link": link, "facebook": fb})
    if b.get("source"):
        st["used_sources"].append(b["source"])
    if track:
        st["used_tracks"].append(track["id"])
    save_state(st)
    return {"posted": True, "link": link, "facebook": fb, "theme": b["theme"], "track": track and f"{track.get('title')} - {track.get('artist')}"}


def main(argv):
    db.init()
    cmd = argv[0] if argv else ""
    if cmd == "plan" and len(argv) == 2:
        r = plan(argv[1])
    elif cmd == "make" and len(argv) >= 2:
        r = make(argv[1], int(argv[2]) if len(argv) > 2 else 0)
    elif cmd == "gate":
        why = gate()
        print(json.dumps({"open": not why, "waiting_because": why}))
        sys.exit(1 if why else 0)
    elif cmd == "wait":
        time.sleep(90)             # Kaggle may still show the previous run as complete for a moment after a push
        r = kaggle.wait(int(argv[1]) if len(argv) > 1 else 90)
    elif cmd == "finish" and len(argv) == 3:
        r = finish(argv[1], argv[2])
    else:
        raise ValueError("Use: gate | plan DIR | make DIR [attempt] | wait [minutes] | finish DIR PULLED_DIR")
    print(json.dumps(r, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (RuntimeError, ValueError) as e:
        sys.exit(f"Stopped: {e}")
