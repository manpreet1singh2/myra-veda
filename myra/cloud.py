"""GitHub mode: this computer uploads each Instagram post ahead of time, and a small GitHub Actions job presses "publish" at its minute.

Instagram keeps an uploaded post ready for 24 hours. So the computer only has to be awake once a day, and the cloud job needs
no media, no database and no memory of its own: it asks Instagram whether each due post is still waiting, and publishes it if so.
While a post is staged, only the cloud job may publish it. That single rule is what rules out a double post."""
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
from zoneinfo import ZoneInfo

import requests

from . import db, igaudio, instagram, settings

BRANCH = "publish-queue"
REMOTE_HOSTS = ("github.com",)


class CloudError(RuntimeError):
    pass


def enabled() -> bool:
    return settings.cfg()["publishing"].get("mode", "local") == "github"


def _stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _git(*args, input=None):
    try:
        r = subprocess.run(["git", "-C", str(settings.ROOT), *args], input=input, capture_output=True, text=True, timeout=120, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.TimeoutExpired) as e:
        raise CloudError(f"git did not finish: {type(e).__name__}")
    if r.returncode:
        raise CloudError(db.redact((r.stderr.strip() or r.stdout.strip())[-300:]) or "git failed")
    return r.stdout.strip()


def _remote_ok(url) -> bool:
    m = re.match(r"(?:https://(?:[^@/]+@)?|ssh://git@|git@)([^/:]+)[:/]", url)
    return bool(m) and m[1].lower() in REMOTE_HOSTS


def queue(exclude=()) -> dict:
    from . import pipeline
    rows = db.rows("""SELECT u.post_id, u.container_id, p.kind, p.scheduled_at FROM publications u JOIN posts p ON p.id=u.post_id
                      WHERE u.state='staged' AND p.status='staged' ORDER BY p.scheduled_at""")
    items = [{"post": r["post_id"], "kind": r["kind"], "container": r["container_id"],
              "due": dt.datetime.fromisoformat(r["scheduled_at"]).astimezone(dt.timezone.utc).isoformat(timespec="seconds")} for r in rows if r["container_id"] not in exclude]
    return {"version": 1, "stopped": bool(pipeline.halted()) or not db.get("publishing_enabled", False), "grace_hours": settings.cfg()["grace_hours"], "items": items}


def push(exclude=(), force=False) -> bool:
    """Replace the queue on GitHub. The branch always holds exactly one small commit, so it never grows."""
    payload = queue(exclude)
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    last = db.get("cloud_queue") or {}
    if not force and last.get("ok") and last.get("digest") == digest:
        return False
    try:
        remote = _git("remote", "get-url", "origin")
        if not _remote_ok(remote):
            raise CloudError("The 'origin' remote is not on github.com, so the queue was not sent")
        db.run("INSERT INTO calls(host,method,allowed) VALUES('github.com','PUSH',1)")
        blob = _git("hash-object", "-w", "--stdin", input=json.dumps({**payload, "updated": _stamp()}, indent=1) + "\n")
        tree = _git("mktree", input=f"100644 blob {blob}\tqueue.json\n")
        commit = _git("-c", "user.name=studio", "-c", "user.email=studio@localhost", "commit-tree", tree, "-m", "publish queue")
        _git("push", "--force", "--quiet", "origin", f"{commit}:refs/heads/{BRANCH}")
    except CloudError as e:
        if last.get("error") != str(e):
            db.log("error", "cloud", f"The queue on GitHub could not be updated: {e}")
        db.put("cloud_queue", {"ok": False, "error": str(e), "at": _stamp()})
        raise
    db.put("cloud_queue", {"ok": True, "digest": digest, "items": len(payload["items"]), "stopped": payload["stopped"], "at": _stamp()})
    return True


def sync() -> str:
    """Bring GitHub's copy in line, including the stop flag. Returns a warning for the person, or ''."""
    try:
        push()
        return ""
    except CloudError as e:
        return f"GitHub still has the old queue ({e}). Until it updates, staged posts can go out at their times; to be sure, disable the 'publish' workflow on GitHub."


def stage(now) -> list:
    """Upload every approved Instagram post that is due within the staging window."""
    from . import publisher
    until, out = now + dt.timedelta(hours=settings.cfg()["publishing"].get("stage_hours", 20)), []
    for p in db.rows("SELECT * FROM posts WHERE status='approved' ORDER BY scheduled_at"):
        if publisher.platform(p) == "instagram" and not publisher.needs_address(p) and now < dt.datetime.fromisoformat(p["scheduled_at"]) <= until:
            pub = db.one("SELECT next_try_at FROM publications WHERE post_id=? AND platform='instagram'", (p["id"],))
            if pub and pub["next_try_at"] and dt.datetime.fromisoformat(pub["next_try_at"]) > now:
                continue
            if publisher.publish(p["id"], now, stage=True):
                out.append(p["id"])
    return out


def _media_for(post) -> tuple:
    """Find the live post that came from a staged upload, by its caption. Stories carry none, so they stay unmatched."""
    if post["kind"] == "story":
        return None, None
    try:
        for m in instagram.recent():
            if (m.get("caption") or "").strip() == (post["caption"] or "").strip():
                return m["id"], m.get("permalink")
    except (requests.RequestException, instagram.InstagramError):
        pass
    return None, None


def reconcile(now) -> list:
    """Ask Instagram what became of staged uploads whose time has come, and of uploads that were withdrawn."""
    done = []
    for pub in db.rows("SELECT u.id AS pub_id, u.container_id, p.* FROM publications u JOIN posts p ON p.id=u.post_id WHERE u.state='staged' AND p.status='staged'"):
        if dt.datetime.fromisoformat(pub["scheduled_at"]) > now:
            continue
        try:
            state = instagram.status(pub["container_id"])["status_code"]
        except (requests.RequestException, instagram.InstagramError):
            continue
        pub_id = pub["pub_id"]
        if state == "PUBLISHED":
            mid, link = _media_for(pub)
            db.run("UPDATE publications SET state='published', remote_id=?, permalink=?, error=NULL, published_at=? WHERE id=?", (mid or pub["container_id"], link, now.isoformat(), pub_id))
            db.set_post(pub["id"], status="published", error=None)
            db.log("info", "publishing", f"Post {pub['id']} is live on instagram (published from GitHub): {link or 'no link for this kind of post'}")
            if mid and pub["kind"] == "reel":
                igaudio.confirm(pub["id"], mid)
            done.append(pub["id"])
        elif state in ("EXPIRED", "ERROR"):
            db.run("UPDATE publications SET state='failed', error=? WHERE id=?", (f"Upload {state.lower()} before it was published", pub_id))
            db.set_post(pub["id"], status="missed", error="GitHub did not publish this before the upload expired. Check the 'publish' workflow and its secrets, then reschedule the post.")
            db.log("error", "publishing", f"Post {pub['id']} was staged but never went out ({state})")
        elif now - dt.datetime.fromisoformat(pub["scheduled_at"]) > dt.timedelta(hours=1) and not db.get(f"late_{pub['id']}"):
            db.put(f"late_{pub['id']}", True)
            db.log("warn", "publishing", f"Post {pub['id']} is over an hour late on GitHub. Check that the 'publish' workflow is enabled and ran.")
    for w in db.rows("SELECT * FROM withdrawn WHERE at > datetime('now','-26 hours')"):
        try:
            if instagram.status(w["container_id"])["status_code"] == "PUBLISHED":
                db.run("DELETE FROM withdrawn WHERE container_id=?", (w["container_id"],))
                db.run("UPDATE posts SET status='published', error='Went live before it could be withdrawn' WHERE id=? AND status='rejected'", (w["post_id"],))
                db.log("error", "publishing", f"Post {w['post_id']} went live before it could be withdrawn. Delete it on Instagram if it should not be there.")
        except (requests.RequestException, instagram.InstagramError):
            pass
    return done


def withdraw(post_id):
    """Take a staged post back. GitHub's queue is changed first; if that fails, nothing changes here either."""
    pub = db.one("SELECT * FROM publications WHERE post_id=? AND platform='instagram' AND state='staged'", (post_id,))
    if not pub:
        return
    try:
        push(exclude=(pub["container_id"],), force=True)
    except CloudError as e:
        raise CloudError(f"This post is already uploaded and GitHub could not be told to drop it ({e}). It is unchanged. Try again when you are online.")
    with db.tx() as con:
        con.execute("INSERT OR REPLACE INTO withdrawn(container_id, post_id) VALUES(?,?)", (pub["container_id"], post_id))
        con.execute("DELETE FROM publications WHERE id=?", (pub["id"],))
        con.execute("UPDATE posts SET status='approved', updated_at=datetime('now') WHERE id=? AND status='staged'", (post_id,))
    db.log("info", "publishing", f"Post {post_id} withdrawn from the GitHub queue")


# ---- one-time setup --------------------------------------------------------------------------
def cron_lines() -> list:
    """Two runs for each posting time: three minutes after it, and a second try a quarter of an hour later.
    The hourly photos get one run each; a photo that misses it goes out with the next hour's run."""
    from . import planner
    c, tz = settings.cfg(), ZoneInfo(settings.cfg()["timezone"])
    out = set()
    for hhmm, tries in [(t, (3, 18)) for t in c["reel_times"] + c["story_times"] + [c["carousel_time"]]] + [(t, (3,)) for t in planner.photo_times()]:
        local = dt.datetime.combine(dt.date.today(), dt.time.fromisoformat(hhmm), tz)
        for extra in tries:
            u = (local + dt.timedelta(minutes=extra)).astimezone(dt.timezone.utc)
            out.add((u.hour, u.minute))
    return [f'    - cron: "{m} {h} * * *"' for h, m in sorted(out)]


def workflow_text() -> str:
    """The publish workflow for the posting times in the settings."""
    text = settings.path("automation/github/publish.workflow.yml").read_text(encoding="utf-8")
    return text.replace("__CRONS__", "\n".join(cron_lines())).replace("__GRAPH_VERSION__", settings.cfg()["publishing"]["graph_version"])


def setup() -> dict:
    """Create the queue branch and bring the workflow file up to date. Secrets and the final push stay with the person."""
    if not _remote_ok(_git("remote", "get-url", "origin")):
        raise CloudError("Push this folder to a GitHub repository first; its 'origin' remote must be on github.com")
    push(force=True)
    target = settings.path(".github/workflows/publish.yml")
    changed = not target.exists() or target.read_text(encoding="utf-8") != workflow_text()
    target.write_text(workflow_text(), encoding="utf-8")
    return {"queue_branch": BRANCH, "workflow": str(target.relative_to(settings.ROOT)), "runs_per_day": len(cron_lines()),
            "next": ["On GitHub: Settings, Secrets and variables, Actions. Add IG_USER_ID and IG_ACCESS_TOKEN."]
                    + (["git add .github/workflows/publish.yml && git commit -m 'Publish from GitHub' && git push"] if changed else [])
                    + ["In config/settings.yaml set publishing.mode to github, then restart ./start.sh"]}
