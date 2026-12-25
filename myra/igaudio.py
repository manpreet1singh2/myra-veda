"""A trending track on every Reel, through Instagram's own Audio API (Instagram API with Facebook Login).

Instagram attaches the track itself when the Reel is created, so no music file ever passes through this computer and
nothing copyrighted is baked into the film. The film on disk keeps its own soft sound; that is what Stories and YouTube
get. What the API offers is Meta's catalogue for third-party tools and sounds from other people's Reels; it can differ
from what the Instagram app shows. A Reel never fails over its music: no track, or a refused one, means its own sound."""
import datetime as dt
import json

import requests

from . import db, instagram, settings

CACHE_HOURS, RETRY_HOURS = 6, 1


def conf() -> dict:
    return (settings.cfg().get("audio") or {}).get("instagram") or {}


def enabled() -> bool:
    return bool(conf().get("enabled")) and bool(settings.secret("IG_USER_ID") and settings.secret("IG_ACCESS_TOKEN"))


def search(query=None, kind=None) -> list:
    """What Instagram offers right now. With no query it returns what is trending. Answers are kept for a few hours."""
    kind = kind or conf().get("kind", "music")
    key, now = f"{kind}|{query or ''}", dt.datetime.now(dt.timezone.utc)
    cache = db.get("ig_audio") or {}
    hit = cache.get(key)
    if hit and now - dt.datetime.fromisoformat(hit["at"]) < dt.timedelta(hours=CACHE_HOURS):
        return hit["tracks"]
    q = {"audio_type": kind, "user_id": settings.secret("IG_USER_ID")}
    if query:
        q["search_query"] = query
    j = instagram.call("GET", "ig_audio", **q)
    tracks = [{"id": str(t.get("audio_id") or t["id"]), "title": t.get("title") or "", "artist": t.get("display_artist") or t.get("ig_username") or "", "seconds": round((t.get("duration_in_ms") or 0) / 1000),
               "kind": kind, "query": query or "trending", "listen": t.get("on_platform_audio_preview_link")} for t in (j.get("audio") or j.get("data") or []) if t.get("audio_id") or t.get("id")]
    cache[key] = {"at": now.isoformat(), "tracks": tracks}
    db.put("ig_audio", {k: v for k, v in cache.items() if now - dt.datetime.fromisoformat(v["at"]) < dt.timedelta(hours=24)})
    return tracks


def recent(n) -> set:
    return {json.loads(r["audio"]).get("id") for r in db.rows("SELECT audio FROM posts WHERE audio IS NOT NULL AND kind='reel' ORDER BY updated_at DESC LIMIT ?", (n,))} if n else set()


def candidates() -> list:
    """Every track the settings allow, best first: the searches in order, then what is trending."""
    c = conf()
    skip = [w.lower() for w in c.get("skip_words") or []]
    seen, out, now = set(), [], dt.datetime.now(dt.timezone.utc)
    wait = db.get("ig_audio_retry")
    if wait and now < dt.datetime.fromisoformat(wait):
        return []                               # it could not be read a moment ago: asked again in an hour, not for every Reel
    for q in list(c.get("search") or []) + ([None] if c.get("trending", True) else []):
        try:
            found = search(q)
        except (instagram.InstagramError, requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as e:
            db.put("ig_audio_retry", (now + dt.timedelta(hours=RETRY_HOURS)).isoformat())
            _warn(f"Instagram's audio library could not be read ({db.redact(e)[:200]})")
            return []
        for t in found:
            words = f"{t['title']} {t['artist']}".lower()
            if t["id"] not in seen and not any(w in words for w in skip):
                seen.add(t["id"])
                out.append(t)
    return out


def _warn(msg):
    """Once a day is enough for the same trouble."""
    today = dt.date.today().isoformat()
    if db.get("ig_audio_warned") != [today, msg]:
        db.put("ig_audio_warned", [today, msg])
        db.log("warn", "audio", msg + ". Reels go out with their own sound meanwhile")


def of(post) -> dict:
    return json.loads(post.get("audio") or "{}")


def pick(post, seconds=0):
    """The track for this Reel, or None. A post keeps the track it was given, so a retry uploads the same thing."""
    if post["kind"] != "reel" or not enabled():
        return None
    have = of(post)
    if have.get("state") == "refused":
        return None
    if have.get("id"):
        return have
    pool = candidates()
    if not pool:
        return None
    used = recent(conf().get("avoid_last", 12))
    fresh = [t for t in pool if t["id"] not in used] or pool
    long_enough = [t for t in fresh if not t["seconds"] or t["seconds"] >= seconds]
    return {**(long_enough or fresh)[0], "state": "chosen"}


def mix(post, track) -> dict:
    """What Instagram is told: which track, how loud, and how loud the film's own sound stays under it."""
    c = conf()
    voiced = bool(post.get("media_path")) and settings.path(post["media_path"]).with_name("voice.wav").exists()
    v = c.get("with_voice", {}) if voiced else {}
    return {"audio_id": track["id"], "audio_volume": int(v.get("volume", c.get("volume", 100))), "video_volume": int(v.get("own_volume", c.get("own_volume", 0)))}


def note(post_id, track, state, why=None):
    db.set_post(post_id, audio=json.dumps({k: v for k, v in {**track, "state": state, "why": why}.items() if v is not None}, ensure_ascii=False))


def refused(post, why):
    """Instagram would not take the track for this Reel. Remembered, so the next upload of this post carries its own sound."""
    t = of(post)
    note(post["id"], t, "refused", db.redact(why)[:200])
    db.log("warn", "audio", f"Post {post['id']}: Instagram did not accept the track {t.get('title') or ''} ({db.redact(why)[:200]}). The Reel goes out with its own sound")


def confirm(post_id, media_id):
    """After publishing: ask Instagram which kind of audio the Reel really carries, and say so if it is not the track."""
    post = db.one("SELECT * FROM posts WHERE id=?", (post_id,))
    t = of(post or {})
    if not t.get("id") or t.get("state") not in ("attached", "chosen"):
        return
    try:
        got = instagram.call("GET", media_id, fields="media_audio_type").get("media_audio_type")
    except (instagram.InstagramError, requests.RequestException, ValueError):
        return
    want = "MUSIC" if t.get("kind") == "music" else "ORIGINAL_SOUND"
    if got == want:
        note(post_id, t, "confirmed")
    elif got:
        note(post_id, t, "not attached", f"Instagram reports {got}")
        db.log("warn", "audio", f"Post {post_id} is live, but Instagram reports its audio as {got}, not the track that was sent")


def report(query=None) -> dict:
    """For `python -m myra audio [words]`: what is on offer, and what the next Reel would get."""
    if not settings.secret("IG_USER_ID") or not settings.secret("IG_ACCESS_TOKEN"):
        return {"ready": False, "note": "Connect Instagram first (docs/CONNECT_ACCOUNTS.md). The audio library is read with the same token"}
    if query:
        return {"search": query, "tracks": search(query)}
    pool, used = candidates(), recent(conf().get("avoid_last", 12))
    nxt = next((t for t in pool if t["id"] not in used), pool[0] if pool else None)
    return {"ready": bool(conf().get("enabled")), "kind": conf().get("kind", "music"), "searches": conf().get("search"), "on_offer": len(pool), "next_reel_gets": nxt, "tracks": pool[:25]}
