import argparse
import datetime as dt
import json
import sys


def main():
    a = argparse.ArgumentParser(prog="myra", description="Studio for a fictional, AI-generated lifestyle creator")
    s = a.add_subparsers(dest="cmd", required=True)
    s.add_parser("audit", help="what this computer can do")
    p = s.add_parser("plan", help="plan posts")
    p.add_argument("--start", type=dt.date.fromisoformat)
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--csv")
    p = s.add_parser("identity")
    p.add_argument("do", choices=["cast", "approve", "references", "calibrate", "bootstrap", "check", "verify", "lora"])
    p.add_argument("file", nargs="?")
    p.add_argument("-n", type=int, default=12)
    p.add_argument("--pool", help="references: check pictures already made in this folder instead of generating")
    p = s.add_parser("models")
    p.add_argument("do", choices=["fetch"])
    p.add_argument("--voice", action="store_true")
    p.add_argument("--official", action="store_true", help="fetch Google's own copy of the face-landmark model again")
    p = s.add_parser("rename", help='change the character\'s name everywhere, e.g. rename "Mira Vaani"')
    p.add_argument("name")
    p.add_argument("--force", action="store_true")
    p = s.add_parser("feeds")
    p.add_argument("do", choices=["refresh", "check", "trends"])
    p = s.add_parser("product")
    p.add_argument("url")
    p = s.add_parser("make", help="make the next post, or one by number")
    p.add_argument("id", nargs="?", type=int)
    s.add_parser("publish", help="publish what is due")
    s.add_parser("golive", help="switch publishing on, if everything is ready")
    s.add_parser("weekly", help="build this week's compilation")
    s.add_parser("cost", help="every host contacted and what it cost")
    p = s.add_parser("github", help="set up publishing from GitHub Actions")
    p.add_argument("do", choices=["setup", "push"])
    p = s.add_parser("media", help="check the public address that photos and carousels are fetched from")
    p.add_argument("do", choices=["check"])
    p = s.add_parser("comfy", help="ComfyUI: check | start | stop | fetch photos|motion | use photos|motion|both|none")
    p.add_argument("do", choices=["check", "start", "stop", "fetch", "use"])
    p.add_argument("what", nargs="?", choices=["photos", "motion", "both", "none"])
    p.add_argument("--force", action="store_true", help="fetch: download without asking, even if this computer looks too small")
    p = s.add_parser("kaggle", help="make photos and moving shots on Kaggle's free GPU: check | push | status | pull")
    p.add_argument("do", choices=["check", "push", "cast", "refs", "wait", "status", "pull"])
    p.add_argument("--to", help="pull: put the files in this folder")
    p.add_argument("--minutes", type=int, default=120, help="wait: give up after this long")
    p.add_argument("--prompt", action="append", default=[], help="push: one photo per --prompt")
    p.add_argument("--motion", type=float, default=0.0, help="push: also make this many seconds of motion from each photo")
    p = s.add_parser("audio", help="what Instagram's audio library offers for Reels now; add words to search it")
    p.add_argument("query", nargs="*")
    p = s.add_parser("key", help="store a key in .env without showing it or pasting it anywhere else")
    p.add_argument("service", choices=["groq", "instagram"])
    p = s.add_parser("connect")
    p.add_argument("service", choices=["youtube", "instagram"])
    p = s.add_parser("studio", help="dashboard; add --worker to run the automation too")
    p.add_argument("--worker", action="store_true")
    p.add_argument("--port", type=int, default=8787)
    x = a.parse_args()

    from . import analytics, audit, cloud, db, guard, identity, instagram, pipeline, planner, products, publisher, rss, settings, video, voice, worker, world, youtube
    db.init()
    if x.cmd == "audit":
        r = audit.run()
    elif x.cmd == "plan":
        start = x.start or max(dt.date.today(), world.universe()["epoch"])
        r = {"new_posts": planner.plan(start, x.days), **planner.repetition_report(start, x.days), "continuity_problems": world.continuity_problems(start, x.days)}
        if x.csv:
            r["rows"] = planner.export_csv(x.csv, start, x.days)
    elif x.cmd == "identity":
        r = {"cast": lambda: identity.cast(x.n), "approve": lambda: identity.approve(x.file), "references": lambda: identity.build_references(pool=x.pool), "calibrate": identity.calibrate, "bootstrap": identity.bootstrap,
             "check": lambda: identity.check(identity.read(x.file)), "verify": lambda: identity.verify_lock() or "locked and unchanged", "lora": lambda: str(identity.lora_prepare())}[x.do]()
    elif x.cmd == "models":
        r = identity.fetch_models(official=x.official)
        if x.voice:
            r["voice"] = voice.fetch()
    elif x.cmd == "rename":
        r = identity.rename(x.name, x.force)
    elif x.cmd == "feeds":
        r = {"refresh": rss.refresh, "check": rss.check_all, "trends": rss.trends}[x.do]()
    elif x.cmd == "product":
        r = products.add(x.url)
    elif x.cmd == "make":
        r = pipeline.generate(x.id) if x.id else worker.generate_next()
    elif x.cmd == "publish":
        r = publisher.tick()
    elif x.cmd == "golive":
        pipeline.enable_publishing()
        r = pipeline.golive_status()
    elif x.cmd == "weekly":
        since = (dt.date.today() - dt.timedelta(7)).isoformat()
        f = [settings.path(p["media_path"]) for p in db.rows("SELECT media_path FROM posts WHERE kind='reel' AND media_path IS NOT NULL AND status IN ('approved','published') AND day>=? ORDER BY scheduled_at", (since,))]
        r = str(video.weekly(f, settings.var("weekly", f"{dt.date.today()}.mp4"))) if f else "No approved Reels this week"
    elif x.cmd == "cost":
        r = guard.report()
    elif x.cmd == "github":
        r = cloud.setup() if x.do == "setup" else {"pushed": cloud.push(force=True), "queue": cloud.queue()}
    elif x.cmd == "media":
        from . import mediahost
        r = mediahost.check()
    elif x.cmd == "comfy":
        from . import comfy
        if x.do in ("fetch", "use") and (not x.what or (x.do == "fetch" and x.what in ("both", "none"))):
            raise ValueError("Say which: 'comfy fetch photos', 'comfy fetch motion', or 'comfy use photos|motion|both|none'")
        r = {"check": comfy.check, "start": lambda: {"running": comfy.start(), "address": comfy.url(), "log": "var/comfyui.log"}, "stop": lambda: {"stopped": comfy.stop()},
             "fetch": lambda: comfy.fetch(x.what, x.force), "use": lambda: comfy.use(x.what)}[x.do]()
    elif x.cmd == "audio":
        from . import igaudio
        r = igaudio.report(" ".join(x.query) or None)
    elif x.cmd == "kaggle":
        from . import kaggle
        r = {"check": kaggle.check, "push": lambda: kaggle.push(x.prompt, x.motion), "cast": kaggle.cast, "refs": kaggle.refs, "wait": lambda: kaggle.wait(x.minutes), "status": kaggle.status, "pull": lambda: kaggle.pull(x.to)}[x.do]()
    elif x.cmd == "key":
        from . import writer
        r = writer.set_key() if x.service == "groq" else instagram.set_key()
    elif x.cmd == "connect":
        r = youtube.authorize() if x.service == "youtube" else instagram.verify()
    else:
        from . import web
        return web.serve(x.port, x.worker)
    print(json.dumps(r, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError) as e:
        sys.exit(f"Stopped: {e}")
