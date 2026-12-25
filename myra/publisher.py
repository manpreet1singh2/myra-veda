"""The publishing queue: one claim per post, saved progress at each step, and no blind retries.

In local mode this computer publishes each post at its time. In GitHub mode (cloud.py) it uploads Instagram posts ahead
and leaves the final step to GitHub Actions; YouTube uploads and overdue posts are still handled here."""
import datetime as dt
import sqlite3

import requests

from . import cloud, db, identity, igaudio, instagram, mediahost, pipeline, settings, video, youtube


def _now(): return dt.datetime.now().astimezone()
def platform(post): return "youtube" if post["kind"] in ("short", "weekly") else "instagram"


def needs_address(post) -> bool:
    """Photos and carousels are fetched by Instagram from a web address. Until one is set they wait."""
    return post["kind"] in ("photo", "carousel") and not mediahost.configured()


def due(now=None):
    now = now or _now()
    out = []
    for p in db.rows("SELECT * FROM posts WHERE status='approved' ORDER BY scheduled_at"):
        t = dt.datetime.fromisoformat(p["scheduled_at"])
        if t > now:
            continue
        pub = db.one("SELECT * FROM publications WHERE post_id=? AND platform=?", (p["id"], platform(p)))
        if pub and pub["next_try_at"] and dt.datetime.fromisoformat(pub["next_try_at"]) > now:
            continue
        waits = needs_address(p)        # a photo with nowhere public to be fetched from is held, not failed
        # a post that already has an upload in progress is finished, however late; a fresh one is not dumped hours late
        if not (pub and pub["container_id"]) and now - t > dt.timedelta(hours=settings.cfg()["grace_hours"]):
            why = "No public address for pictures is set, so it was not posted (docs/CONNECT_ACCOUNTS.md)." if waits else "Its time passed while the studio was off. Reschedule it to use it."
            db.set_post(p["id"], status="missed", error=why)
            db.log("warn", "publishing", f"Post {p['id']} missed its slot" + (": no public address for pictures" if waits else ""))
            continue
        if waits:
            continue
        out.append(p)
    return out


def tick(now=None) -> dict:
    """Publish what is due, one post per platform per call. Safe to run as often as you like."""
    now = now or _now()
    stop = pipeline.halted() or (None if db.get("publishing_enabled", False) else "Publishing is off")
    warn = cloud.sync() if cloud.enabled() else ""          # the stop flag must reach GitHub too, so this runs even while stopped
    if stop:
        return {"published": [], "note": stop + (". " + warn if warn else "")}
    _recover(now)
    done, seen = [], set()
    if cloud.enabled():
        done += cloud.reconcile(now)
        cloud.stage(now)
        warn = cloud.sync() or warn          # costs nothing when the queue is unchanged
    for p in due(now):
        if platform(p) in seen:
            continue
        seen.add(platform(p))
        if publish(p["id"], now):
            done.append(p["id"])
    return {"published": done, "note": warn or None}


def _recover(now):
    """A post stuck in 'publishing' (crash, power cut) goes back to approved; saved progress stops a second copy."""
    db.run("UPDATE posts SET status='approved' WHERE status='publishing' AND updated_at < datetime('now','-45 minutes')")


def publish(post_id, now=None, stage=False) -> bool:
    """stage=True (GitHub mode): upload and stop one step short of live. Returns True when the post reached its goal."""
    now = now or _now()
    if pipeline.halted() or not db.get("publishing_enabled", False):
        return False
    if db.run("UPDATE posts SET status='publishing', updated_at=datetime('now') WHERE id=? AND status='approved'", (post_id,)) != 1:
        return False
    post = db.one("SELECT * FROM posts WHERE id=?", (post_id,))
    plat = platform(post)
    bad = pipeline.blockers(post)
    if bad:
        db.set_post(post_id, status="review", error="; ".join(bad))
        db.log("error", "publishing", f"Post {post_id} held back: {'; '.join(bad)}")
        return False
    pub = db.one("SELECT * FROM publications WHERE post_id=? AND platform=?", (post_id, plat))
    if not pub:
        try:
            db.run("INSERT INTO publications(post_id,platform,media_sha256,state) VALUES(?,?,?,'started')", (post_id, plat, identity.sha256(pipeline.files_of(post)[0])))
        except sqlite3.IntegrityError:
            db.set_post(post_id, status="rejected", error="This exact file was already posted")
            db.log("error", "publishing", f"Post {post_id} is a duplicate of something already posted")
            return False
        pub = db.one("SELECT * FROM publications WHERE post_id=? AND platform=?", (post_id, plat))
    if pub["state"] == "published":
        db.set_post(post_id, status="published")
        return False
    db.run("UPDATE publications SET attempts=attempts+1 WHERE id=?", (pub["id"],))
    try:
        if plat == "youtube":
            rid, link = _youtube(post, pub)
        else:
            cid, live = _container(post, pub)
            if stage and not live:
                db.run("UPDATE publications SET state='staged', error=NULL, next_try_at=NULL WHERE id=?", (pub["id"],))
                db.set_post(post_id, status="staged", error=None)
                db.log("info", "publishing", f"Post {post_id} is uploaded to Instagram and waits for its time")
                return True
            rid, link = (cid, None) if live else _go_live(cid)
        db.run("UPDATE publications SET state='published', remote_id=?, permalink=?, error=NULL, published_at=? WHERE id=?", (rid, link, now.isoformat(), pub["id"]))
        db.set_post(post_id, status="published", error=None)
        db.log("info", "publishing", f"Post {post_id} is live on {plat}: {link or rid}")
        if post["kind"] == "reel":
            igaudio.confirm(post_id, rid)
        return True
    except (instagram.InstagramError, youtube.YouTubeError, requests.RequestException, RuntimeError, OSError) as e:
        msg = db.redact(e)
        retry = getattr(e, "retry", isinstance(e, requests.RequestException))
        n = pub["attempts"] + 1
        if retry and n < settings.cfg()["max_publish_retries"]:
            nxt = (now + dt.timedelta(minutes=5 * 3 ** (n - 1))).isoformat()
            db.run("UPDATE publications SET state='retrying', error=?, next_try_at=? WHERE id=?", (msg, nxt, pub["id"]))
            db.set_post(post_id, status="approved", error=msg[:900])
        else:
            db.run("UPDATE publications SET state='failed', error=? WHERE id=?", (msg, pub["id"]))
            db.set_post(post_id, status="failed", error=msg[:900])
        db.log("error", "publishing", f"Post {post_id} on {plat}: {msg}")
        return False


def _container(post, pub) -> tuple:
    """Make sure Instagram holds this post, processed and ready. Returns (container id, already live?)."""
    cid = pub["container_id"]
    if cid:
        # An earlier try got this far. Ask Instagram what happened before doing anything else.
        s = instagram.status(cid)["status_code"]
        if s == "PUBLISHED":
            return cid, True
        if s in ("ERROR", "EXPIRED"):
            cid = None
    if not cid:
        q = instagram.quota()
        if q["used"] >= min(settings.cfg()["ig_daily_cap"], q["total"] or 50):
            raise instagram.InstagramError("Daily posting cap reached", retry=True)
        files = pipeline.files_of(post)
        if post["kind"] == "carousel":
            cid = instagram.create_carousel(mediahost.urls(post, files), post["caption"], [post["alt_text"]] * len(files))
        elif post["kind"] == "photo":
            cid = instagram.create_image(mediahost.urls(post, files)[0], post["caption"], post["alt_text"])
        else:
            cid = _video(post, files[0])
        db.run("UPDATE publications SET container_id=?, state='uploaded' WHERE id=?", (cid, pub["id"]))
    try:
        return cid, instagram.wait(cid) == "PUBLISHED"
    except instagram.InstagramError as e:
        now = db.one("SELECT id, audio FROM posts WHERE id=?", (post["id"],))
        if e.retry or igaudio.of(now).get("state") != "attached":
            raise
        igaudio.refused(now, e)               # the film may be fine and the track the trouble: the next try carries its own sound
        db.run("UPDATE publications SET container_id=NULL WHERE id=?", (pub["id"],))
        raise instagram.InstagramError(f"Instagram could not process the Reel with the track attached ({e}). It is uploaded again with its own sound", retry=True)


def _video(post, file) -> str:
    """A Reel is created with a track from Instagram's audio library when it offers one; if Instagram will not take it, with its own sound."""
    track = None
    if post["kind"] == "reel":
        try:
            track = igaudio.pick(post, video.probe(file)["seconds"])
        except Exception as e:                  # music must never stop a post
            db.log("warn", "audio", f"Post {post['id']}: no track could be chosen ({db.redact(e)[:200]})")
    if not track:
        return instagram.create_video(file, post["kind"], post["caption"])
    igaudio.note(post["id"], track, "attached")           # recorded before the upload, so a retry sends the same track
    try:
        return instagram.create_video(file, post["kind"], post["caption"], audio=igaudio.mix(post, track))
    except instagram.InstagramError as e:
        if e.retry:
            raise
        try:
            cid = instagram.create_video(file, post["kind"], post["caption"])
        except instagram.InstagramError:
            igaudio.note(post["id"], track, "chosen")     # it failed without the track as well, so the track was not the reason
            raise
        igaudio.refused({"id": post["id"], "audio": db.one("SELECT audio FROM posts WHERE id=?", (post["id"],))["audio"]}, e)
        return cid


def _go_live(cid) -> tuple:
    if db.get("emergency_stop", False):
        raise instagram.InstagramError("Emergency stop is on", retry=True)
    try:
        mid = instagram.publish(cid)
    except (requests.RequestException, instagram.InstagramError):
        if instagram.status(cid)["status_code"] == "PUBLISHED":     # it went live but the answer was lost
            return cid, None
        raise
    try:
        link = instagram.permalink(mid)
    except (requests.RequestException, instagram.InstagramError):
        link = None
    return mid, link


def _youtube(post, pub):
    f = pipeline.files_of(post)[0]
    session = pub["container_id"]
    if not session:
        session = youtube.start(f, post)
        db.run("UPDATE publications SET container_id=?, state='uploaded' WHERE id=?", (session, pub["id"]))
    vid = youtube.send(session, f)
    return vid, f"https://youtube.com/shorts/{vid}" if post["kind"] == "short" else f"https://youtu.be/{vid}"
