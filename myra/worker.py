"""The always-on loop: plan ahead, read feeds, make the next post, publish what is due, collect numbers."""
import datetime as dt
import threading
import time

from . import analytics, captions, db, identity, pipeline, planner, publisher, rss, world

_busy = threading.Lock()


def plan_ahead(days=7):
    return planner.plan(max(dt.date.today(), world.universe()["epoch"]), days)


def generate_next():
    """One heavy job at a time, across threads: first the reference set, then posts in time order."""
    if not _busy.acquire(blocking=False):
        return {"note": "Already making something"}
    try:
        if pipeline.halted():
            return {"note": pipeline.halted()}
        if identity.verify_lock():
            return {"note": "Waiting for you to choose the face"}
        if db.get("identity_bootstrap") not in ("done", "failed"):
            try:
                identity.bootstrap()
                return {"note": "Reference set built"}
            except Exception as e:
                db.log("error", "identity", f"Reference set: {e}")
                return {"note": db.redact(e)}
        pipeline.recover()
        try:
            captions.polish_due(limit=3)          # the optional writers reword the next few captions before those posts are made
        except Exception as e:
            db.log("warn", "captions", e)
        job = pipeline.next_job()
        if not job:
            return {"note": "Nothing to make"}
        try:
            p = pipeline.generate(job["id"])
            return {"post": p["id"], "status": p["status"]}
        except Exception as e:
            return {"post": job["id"], "status": "failed", "note": db.redact(e)}
    finally:
        _busy.release()


def refresh_and_plan():
    """Feeds first, so the week being planned can follow what the headlines are about."""
    try:
        rss.refresh()
    except Exception as e:
        db.log("warn", "rss", e)
    return plan_ahead()


def _every(seconds, fn, name):
    while True:
        try:
            fn()
        except Exception as e:
            db.log("error", name, e)
        time.sleep(seconds)


def start():
    for s, fn, name in ((6 * 3600, refresh_and_plan, "planner"), (60, publisher.tick, "publishing"), (60, generate_next, "generation"), (12 * 3600, analytics.refresh, "analytics")):
        threading.Thread(target=_every, args=(s, fn, name), daemon=True, name=name).start()
