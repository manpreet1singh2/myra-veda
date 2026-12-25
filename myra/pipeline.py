"""Moves a post through its life:
planned -> generating -> review -> approved -> publishing -> published
with rejected, failed, missed and paused as side roads. Only one door leads to 'approved'."""
import datetime as dt
import json
import shutil
from pathlib import Path

from . import backends, captions, comfy, db, identity, prompts, settings, video, voice, world


class PipelineError(RuntimeError):
    pass


def halted():
    if db.get("emergency_stop", False):
        return "Emergency stop is on"
    if db.get("paused", False):
        return "Paused"
    return None


def rel(p) -> str:
    return str(Path(p).resolve().relative_to(settings.ROOT.resolve()))


def _asset(post, shot, kind, path, seed, prompt, report, backend):
    return db.run("INSERT INTO assets(post_id,shot,kind,path,sha256,backend,seed,prompt,verdict,similarity,geometry,report) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (post["id"], shot, kind, rel(path), identity.sha256(path), backend, seed, prompt, report["verdict"], report.get("similarity"), report.get("geometry"), json.dumps(report)))


def _references():
    """Master first, then two more verified angles. Three references hold the face better than one."""
    refs = list(prompts.profile()["references"])
    first = [r for r in ("master_face.png", "three_quarter.png", "front_reference.png") if r in refs]
    return [settings.path("identity", r) for r in (first or refs[:3])]


def _photo(post, i, shot, folder):
    test = backends.current() == "placeholder"
    text = prompts.shot(shot)
    tries = 1 if test else settings.cfg()["max_attempts_image"]
    for a in range(tries):
        if db.get("emergency_stop", False):
            raise PipelineError("Emergency stop is on")
        seed = (post["seed"] + i * 1000 + a * 37) % 2**31
        f = folder / f"shot{i + 1}_{a + 1}.png"
        backends.make(text, f, seed, refs=[] if test else _references())
        r = {"verdict": "placeholder", "reasons": ["test image"]} if test else identity.check(identity.read(f))
        _asset(post, i, "image", f, seed, text, r, backends.current())
        if r["verdict"] != "fail":
            return f, seed
        db.log("warn", "identity", f"Post {post['id']} shot {i + 1} try {a + 1} rejected: {'; '.join(r['reasons'])}")
    raise PipelineError(f"Shot {i + 1}: none of {tries} tries matched {prompts.persona()['first']} closely enough")


def generate(post_id):
    stop = halted()
    if stop:
        raise PipelineError(stop)
    if backends.current() != "placeholder":
        bad = identity.verify_lock()
        if bad:
            raise PipelineError("Identity check: " + "; ".join(bad))
    if db.run("UPDATE posts SET status='generating', error=NULL, updated_at=datetime('now') WHERE id=? AND status IN ('planned','rejected','failed')", (post_id,)) != 1:
        raise PipelineError("This post is not waiting to be made")
    post = db.one("SELECT * FROM posts WHERE id=?", (post_id,))
    try:
        {"short": _short, "weekly": _weekly}.get(post["kind"], _make)(post)
        db.log("info", "generation", f"Post {post_id} ({post['kind']}: {post['title']}) is ready to review")
    except Exception as e:
        db.set_post(post_id, status="failed", error=db.redact(e)[:900])
        db.log("error", "generation", f"Post {post_id}: {e}")
        raise
    if settings.cfg()["approval_mode"] == "auto" and db.get("publishing_enabled", False):
        try:
            approve(post_id, by="auto")
        except PipelineError as e:
            db.log("warn", "approval", f"Post {post_id} needs a person: {e}")
    return db.one("SELECT * FROM posts WHERE id=?", (post_id,))


def _make(post):
    folder = settings.path("var/media", post["day"], f"{post['id']}_{post['slot']}_{dt.datetime.now():%H%M%S%f}")
    folder.mkdir(parents=True)
    shots, pics = json.loads(post["shots"]), []
    for i, s in enumerate(shots):
        pics.append(_photo(post, i, s, folder))
    c, backend = settings.cfg()["video"], backends.current()
    if post["kind"] in ("carousel", "photo"):       # still pictures for the feed: 4:5, each with the small AI mark
        from PIL import Image
        mark = "AI-generated character" if settings.cfg()["image"].get("ai_tag", True) else None
        for i, (f, _) in enumerate(pics):
            with Image.open(f) as im:
                im = im.convert("RGB")
                h = min(im.height, int(im.width * 5 / 4))
                top = int((im.height - h) * .28)
                im = im.crop((0, top, im.width, top + h)).resize((1080, 1350), Image.LANCZOS)
                (video.mark_still(im, mark) if mark else im).save(folder / f"slide{i + 1}.jpg", quality=93)
        db.set_post(post["id"], status="review", media_path=rel(folder), cover_path=rel(folder / "slide1.jpg"), backend=backend)
        return
    src = [f for f, _ in pics]
    if c["backend"] == "wan" and backend != "placeholder" and post["kind"] == "reel":
        _motion(post, shots, pics, src, folder)
    vo = None
    if post["kind"] == "reel" and voice.ready():
        vo = folder / "voice.wav"
        voice.say(post["voiceover"], vo)
    out = folder / f"{post['slot']}.mp4"
    lines = json.loads(post["extra"] or "{}").get("lines") if post["format"] == "schedule-story" else None
    video.film(src, out, post["hook"], post["location_label"], post["seed"], seconds=6 if post["kind"] == "story" else None, voice=vo,
               lines=lines, tag="AI-generated character" if c.get("ai_tag", True) else None)
    bad = video.technical_problems(out)
    if bad:
        raise PipelineError("; ".join(bad))
    r = {"verdict": "placeholder", "reasons": []} if backend == "placeholder" else identity.check_video(out)
    _asset(post, None, "video", out, post["seed"], None, r, backend)
    if r["verdict"] == "fail":
        raise PipelineError("Finished film failed the face check: " + "; ".join(r["reasons"]))
    shutil.copyfile(pics[0][0], folder / "cover.png")
    db.set_post(post["id"], status="review", media_path=rel(out), cover_path=rel(folder / "cover.png"), backend=backend)


def motion_wait(post, shots: int) -> str:
    """Why real motion is skipped for this Reel right now, or ''. Motion is a bonus: a Reel never waits for it or fails over it."""
    c, st = settings.cfg()["video"], db.get("motion") or {}
    now = dt.datetime.now().astimezone()
    if st.get("rest_until") and now < dt.datetime.fromisoformat(st["rest_until"]):
        return f"real motion is resting until {st['rest_until'][11:16]} ({st.get('why', 'the last try did not work')})"
    each = st.get("minutes") or c.get("wan_max_minutes", 45)          # measured on this computer once a shot has succeeded
    left = (dt.datetime.fromisoformat(post["scheduled_at"]) - now).total_seconds() / 60
    if left < each * shots + 15:
        return f"its time is too close for real motion (a moving shot takes about {each:.0f} minutes here)"
    return ""


def _motion(post, shots, pics, src, folder):
    """Replace the first photos of a Reel with moving shots made from them. Each must pass the same face check as the film."""
    c = settings.cfg()["video"]
    n = min(c["wan_shots_per_reel"], len(src))
    why = motion_wait(post, n)
    if why:
        db.log("info", "motion", f"Post {post['id']}: {why}. It is made from photos")
        return
    try:
        for i in range(n):
            m = folder / f"motion{i + 1}.mp4"
            took = backends.comfy_motion(src[i], f"{shots[i]['scene']}. Natural subtle movement, slow camera, the woman's face stays identical", m, pics[i][1],
                                         c["shot_seconds"], c.get("wan_max_minutes", 45))
            st = db.get("motion") or {}
            db.put("motion", {"minutes": round(took if not st.get("minutes") else .6 * st["minutes"] + .4 * took, 1)})
            r = identity.check_video(m)
            _asset(post, i, "motion", m, pics[i][1], None, r, "wan")
            if r["verdict"] == "pass":
                src[i] = m
            else:
                db.log("warn", "identity", f"Post {post['id']} motion shot {i + 1} dropped ({'; '.join(r['reasons']) or 'face not clear enough to verify'}); the photo is used")
    except Exception as e:           # whatever went wrong, the Reel is still made, from its photos
        hours = c.get("wan_rest_hours", 6)
        until = (dt.datetime.now().astimezone() + dt.timedelta(hours=hours)).isoformat(timespec="minutes")
        db.put("motion", {**(db.get("motion") or {}), "rest_until": until, "why": db.redact(e)[:160]})
        db.log("warn", "motion", f"Post {post['id']}: real motion did not work ({db.redact(e)[:300]}). This Reel and the next {hours} hours of Reels are made from photos")
    finally:
        if backends.current() != "comfyui":
            comfy.free()            # hand the memory back before the photo maker needs it again


def _weekly(post):
    """Sunday's long film: last week's approved Reels, in order, on a 16:9 canvas."""
    day = dt.date.fromisoformat(post["day"])
    rows = [r for r in db.rows("SELECT * FROM posts WHERE kind='reel' AND day>=? AND day<? AND media_path IS NOT NULL AND status IN ('approved','publishing','published') ORDER BY scheduled_at",
                               ((day - dt.timedelta(7)).isoformat(), day.isoformat())) if settings.path(r["media_path"]).exists()]
    if len(rows) < 3:
        raise PipelineError(f"Only {len(rows)} approved Reels from the week before; the weekly film needs at least 3")
    backend = "placeholder" if any(r["backend"] == "placeholder" for r in rows) else rows[0]["backend"]
    folder = settings.path("var/media", post["day"], f"{post['id']}_{post['slot']}_{dt.datetime.now():%H%M%S%f}")
    folder.mkdir(parents=True)
    out = folder / "weekly.mp4"
    video.weekly([settings.path(r["media_path"]) for r in rows], out)
    bad = video.technical_problems(out, size=(1920, 1080), max_seconds=1800)
    if bad:
        raise PipelineError("; ".join(bad))
    r = {"verdict": "placeholder", "reasons": []} if backend == "placeholder" else identity.check_video(out, samples=24)
    _asset(post, None, "video", out, post["seed"], None, r, backend)
    if r["verdict"] == "fail":
        raise PipelineError("The weekly film failed the face check: " + "; ".join(r["reasons"]))
    db.set_post(post["id"], status="review", media_path=rel(out), cover_path=rel(video.still(out, folder / "cover.jpg")), backend=backend)


def _short(post):
    p = db.one("SELECT * FROM posts WHERE id=?", (post["parent_id"],))
    if not p or p["status"] not in ("review", "approved", "publishing", "published"):
        raise PipelineError("The Reel this Short comes from is not ready yet")
    db.set_post(post["id"], status="review", media_path=p["media_path"], cover_path=p["cover_path"], backend=p["backend"])


# ---- approval --------------------------------------------------------------------------------
def files_of(post) -> list:
    m = settings.path(post["media_path"] or "missing")
    return sorted(m.glob("slide*.jpg")) if m.is_dir() else [m]


def blockers(post) -> list:
    """Everything that stops a post from going public. Checked at approval and again right before publishing."""
    bad = list(captions.check(post))
    if not post["media_path"] or not all(f.exists() for f in files_of(post)) or not files_of(post):
        return bad + ["the finished file is missing"]
    if post["backend"] == "placeholder":
        bad.append("made with test placeholders")
    else:
        bad += identity.verify_lock()
        owner = post["parent_id"] if post["kind"] == "short" else post["id"]
        folder = post["media_path"] if post["kind"] in ("carousel", "photo") else str(Path(post["media_path"]).parent)
        best = {}
        for a in db.rows("SELECT * FROM assets WHERE post_id=? AND path LIKE ? ORDER BY id", (owner, folder.replace("\\", "/") + "/%")):
            best[(a["shot"], a["kind"])] = a
        best = {k: a for k, a in best.items() if a["kind"] != "motion"}
        if not best:
            bad.append("no face check on record")
        for a in best.values():
            if a["verdict"] == "fail":
                bad.append("a shot failed the face check")
            elif a["verdict"] == "review" and not a["human_ok"]:
                bad.append("a shot needs a person to confirm the face")
            if a["kind"] == "video" and identity.sha256(settings.path(a["path"])) != a["sha256"]:
                bad.append("the film changed after it was checked")
    return sorted(set(bad))


def approve(post_id, by="person", confirmed_face=False):
    post = db.one("SELECT * FROM posts WHERE id=?", (post_id,))
    if not post or post["status"] != "review":
        raise PipelineError("Only a post in review can be approved")
    if by == "person" and confirmed_face:
        db.run("UPDATE assets SET human_ok=1 WHERE post_id=? AND verdict IN ('pass','review')", (post["parent_id"] if post["kind"] == "short" else post_id,))
    bad = blockers(post)
    if bad:
        raise PipelineError("Cannot approve: " + "; ".join(bad))
    if db.run("UPDATE posts SET status='approved', error=NULL, updated_at=datetime('now') WHERE id=? AND status='review'", (post_id,)) != 1:
        raise PipelineError("The post changed while you were approving it")
    db.log("info", "approval", f"Post {post_id} approved by {by}")


def _unstage(post_id):
    """A post already uploaded for GitHub to publish goes back to 'approved' before it is changed. Raises if GitHub cannot be told."""
    if db.one("SELECT 1 x FROM posts WHERE id=? AND status='staged'", (post_id,)):
        from . import cloud
        cloud.withdraw(post_id)


def reject(post_id, reason=""):
    _unstage(post_id)
    if db.run("UPDATE posts SET status='rejected', error=?, updated_at=datetime('now') WHERE id=? AND status IN ('planned','review','approved','failed','missed')", (reason or "Rejected by you", post_id)) != 1:
        raise PipelineError("This post can no longer be rejected")
    db.log("info", "approval", f"Post {post_id} rejected. {reason}")


def queue_regenerate(post_id):
    """New seeds, same story. The queue picks it up."""
    _unstage(post_id)
    if db.run("UPDATE posts SET status='planned', seed=(seed+7919)%2147483647, media_path=NULL, cover_path=NULL, audio=NULL, error=NULL, updated_at=datetime('now') WHERE id=? AND status IN ('review','approved','rejected','failed','missed')", (post_id,)) != 1:
        raise PipelineError("This post cannot be made again now")
    db.run("DELETE FROM publications WHERE post_id=? AND state!='published'", (post_id,))    # the old upload belongs to the old file


def edit_caption(post_id, text):
    post = db.one("SELECT * FROM posts WHERE id=?", (post_id,))
    if not post or post["status"] in ("publishing", "published"):
        raise PipelineError("This caption can no longer be changed")
    bad = captions.check({**post, "caption": text})
    if bad:
        raise PipelineError("Caption not saved: " + "; ".join(bad))
    if text != post["caption"]:
        _unstage(post_id)          # the uploaded copy carries the old words, so it is taken back and uploaded again
    db.set_post(post_id, caption=text)


def reschedule(post_id, when):
    from zoneinfo import ZoneInfo
    t = dt.datetime.fromisoformat(when)
    t = t if t.tzinfo else t.replace(tzinfo=ZoneInfo(settings.cfg()["timezone"]))
    if t < dt.datetime.now(t.tzinfo):
        raise PipelineError("Choose a time in the future")
    _unstage(post_id)
    if db.run("UPDATE posts SET scheduled_at=?, status=CASE WHEN status='missed' OR (status='failed' AND media_path IS NOT NULL) THEN 'review' ELSE status END, updated_at=datetime('now') WHERE id=? AND status NOT IN ('publishing','published')", (t.isoformat(), post_id)) != 1:
        raise PipelineError("This post can no longer be moved")


def next_job():
    """The soonest unmade post. Shorts wait for their Reel; the weekly film waits for its Sunday."""
    today = dt.datetime.now().astimezone().date().isoformat()
    return db.one("""SELECT p.* FROM posts p LEFT JOIN posts q ON q.id=p.parent_id WHERE p.status='planned'
        AND (p.kind!='short' OR q.status IN ('review','approved','published')) AND (p.kind!='weekly' OR p.day<=?) AND p.scheduled_at>? ORDER BY p.scheduled_at LIMIT 1""", (today, today))


def recover():
    """After a crash or a power cut: jobs left half-made go back in the queue."""
    n = db.run("UPDATE posts SET status='planned' WHERE status='generating' AND updated_at < datetime('now','-6 hours')")
    if n:
        db.log("warn", "generation", f"{n} interrupted jobs put back in the queue")
    return n


# ---- going live ------------------------------------------------------------------------------
def variety() -> dict:
    """How much ground the approved sample photos cover: looks, light and kinds of place."""
    looks, lights, places = set(), set(), set()
    for r in db.rows("SELECT a.shot, p.shots, p.activity FROM assets a JOIN posts p ON p.id=a.post_id WHERE a.kind='image' AND a.human_ok=1 AND a.backend!='placeholder'"):
        shots = json.loads(r["shots"] or "[]")
        if r["shot"] is not None and r["shot"] < len(shots):
            looks.add(shots[r["shot"]]["outfit"])
            lights.add(shots[r["shot"]]["light"])
        places.add(world.ACTIVITIES[r["activity"]][2])
    return {"outfits": len(looks), "lights": len(lights), "settings": len(places)}


def golive_status() -> dict:
    g, v = settings.cfg()["golive"], variety()
    imgs = db.one("SELECT COUNT(*) n FROM assets WHERE kind='image' AND human_ok=1 AND backend!='placeholder'")["n"]
    vids = db.one("SELECT COUNT(DISTINCT a.post_id) n FROM assets a JOIN posts p ON p.id=a.post_id WHERE a.kind='video' AND a.human_ok=1 AND a.backend!='placeholder' AND p.status IN ('approved','published')")["n"]
    return {"identity_locked": not identity.verify_lock(), "images": imgs, "images_needed": g["images"], "videos": vids, "videos_needed": g["videos"],
            "variety": v, "variety_needed": {k: g.get(k, 1) for k in v}, "variety_ok": all(v[k] >= g.get(k, 1) for k in v),
            "instagram_connected": bool(settings.secret("IG_USER_ID") and settings.secret("IG_ACCESS_TOKEN")), "youtube_connected": bool(settings.secret("YT_REFRESH_TOKEN")),
            "enabled": db.get("publishing_enabled", False)}


def enable_publishing():
    s = golive_status()
    miss = []
    if not s["identity_locked"]:
        miss.append("choose the master face")
    if s["images"] < s["images_needed"]:
        miss.append(f"approve {s['images_needed'] - s['images']} more photos")
    if s["videos"] < s["videos_needed"]:
        miss.append(f"approve {s['videos_needed'] - s['videos']} more films")
    if s["images"] >= s["images_needed"] and not s["variety_ok"]:
        need, have = s["variety_needed"], s["variety"]
        miss.append(f"approve samples with more variety (so far {have['outfits']} of {need['outfits']} looks, {have['lights']} of {need['lights']} kinds of light, {have['settings']} of {need['settings']} kinds of place)")
    if not (s["instagram_connected"] or s["youtube_connected"]):
        miss.append("connect Instagram or YouTube")
    if miss:
        raise PipelineError("Not ready to go live. Still to do: " + "; ".join(miss))
    db.put("publishing_enabled", True)
    db.log("info", "publishing", "Publishing switched on")
