"""The studio dashboard and the small local API that n8n calls. Listens on this computer only."""
import datetime as dt
import hmac
import json
import secrets
import shutil
import threading

from flask import Flask, abort, jsonify, render_template, request, send_from_directory

from . import analytics, captions, cloud, comfy, db, guard, identity, igaudio, mediahost, pipeline, planner, products, prompts, publisher, rss, settings, worker, world, writer

app = Flask(__name__, template_folder=str(settings.path("dashboard/templates")), static_folder=str(settings.path("dashboard/static")))
HOSTS = {"127.0.0.1", "localhost", "host.docker.internal"}


def token():
    t = settings.secret("DASHBOARD_TOKEN")
    if not t:
        t = secrets.token_urlsafe(24)
        settings.write_secret("DASHBOARD_TOKEN", t)
    return t


@app.before_request
def guard_request():
    if request.host.rsplit(":", 1)[0] not in HOSTS:
        abort(403)
    if request.method != "GET" and not hmac.compare_digest(request.headers.get("X-Myra-Token", ""), token()):
        abort(401)


@app.after_request
def headers(r):
    r.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    if request.path.startswith("/api"):
        r.headers["Cache-Control"] = "no-store"
    return r


@app.errorhandler(pipeline.PipelineError)
@app.errorhandler(identity.IdentityError)
@app.errorhandler(products.ProductError)
@app.errorhandler(guard.CostGuardError)
@app.errorhandler(cloud.CloudError)
@app.errorhandler(comfy.BackendError)
@app.errorhandler(ValueError)
def told(e):
    return jsonify(error=db.redact(e)), 409


@app.get("/")
def home():
    return render_template("index.html", token=token(), who=prompts.persona())


@app.get("/media/<path:rel>")
def media(rel):
    if rel.split("/")[0] not in ("var", "identity", "brand") or (rel.startswith("var") and not rel.startswith("var/media/")) or not rel.lower().endswith((".png", ".jpg", ".mp4", ".woff2")):
        abort(404)
    return send_from_directory(settings.ROOT, rel, conditional=True)


def _post(p):
    p = dict(p)
    p.pop("shots", None)
    f = pipeline.files_of(p) if p["media_path"] else []
    p["files"] = [pipeline.rel(x) for x in f if x.exists()]
    owner = p["parent_id"] if p["kind"] == "short" else p["id"]
    a = db.rows("SELECT kind,shot,verdict,similarity,geometry,report,human_ok FROM assets WHERE post_id=? ORDER BY id DESC LIMIT 12", (owner,)) if p["media_path"] else []
    vid = next((x for x in a if x["kind"] == "video"), None) or (a[0] if a else None)
    p["face"] = {"verdict": vid["verdict"], "similarity": vid["similarity"], "geometry": vid["geometry"], "reasons": json.loads(vid["report"]).get("reasons", [])} if vid else None
    p["blockers"] = pipeline.blockers(p) if p["status"] == "review" else []
    p["dest_name"] = world.dest(p["dest"])["name"]
    prod = db.one("SELECT brand,name FROM products WHERE id=?", (p["product_id"],)) if p.get("product_id") else None
    p["product"] = prod and f"{prod['brand']} {prod['name']}"
    pub = db.one("SELECT state,permalink,error,attempts FROM publications WHERE post_id=?", (p["id"],))
    p["publication"] = pub
    return p


def story_today():
    return max(dt.datetime.now().astimezone().date(), world.universe()["epoch"])


@app.get("/api/today")
def today():
    day = dt.date.fromisoformat(request.args["day"]) if request.args.get("day") else story_today()
    if day < world.universe()["epoch"]:
        raise ValueError(f"The story begins on {world.universe()['epoch']}")
    w = world.where(day)
    d = world.dest(w["dest"])
    s = world.build_schedule(day)
    outfits = world.outfits()
    return jsonify(day=day.isoformat(), first=world.universe()["epoch"].isoformat(), destination=d, band=world.band(d, day), day_in_stint=w["day_in_stint"], travel_from=w["travel_from"] and world.dest(w["travel_from"])["name"],
                   schedule=[{**e, "outfit": outfits[e["outfit"]]["description"]} for e in s], posts=[_post(p) for p in db.rows("SELECT * FROM posts WHERE day=? ORDER BY scheduled_at", (day.isoformat(),))])


@app.get("/api/queue")
def queue():
    return jsonify(review=[_post(p) for p in db.rows("SELECT * FROM posts WHERE status='review' ORDER BY scheduled_at LIMIT 40")],
                   trouble=[_post(p) for p in db.rows("SELECT * FROM posts WHERE status IN ('failed','missed') ORDER BY updated_at DESC LIMIT 20")],
                   making=[_post(p) for p in db.rows("SELECT * FROM posts WHERE status='generating'")],
                   library=[_post(p) for p in db.rows("SELECT * FROM posts WHERE media_path IS NOT NULL AND status IN ('approved','staged','publishing','published') ORDER BY scheduled_at DESC LIMIT 36")])


@app.get("/api/calendar")
def calendar():
    start = dt.date.fromisoformat(request.args["start"]) if request.args.get("start") else story_today()
    end = start + dt.timedelta(30)
    days = {}
    for p in db.rows("SELECT id,day,slot,kind,format,title,dest,status,scheduled_at,hook FROM posts WHERE day>=? AND day<? ORDER BY scheduled_at", (start.isoformat(), end.isoformat())):
        days.setdefault(p["day"], []).append(p)
    return jsonify(start=start.isoformat(), days=[{"day": k, "dest": world.dest(world.where(dt.date.fromisoformat(k))["dest"])["name"], "posts": v} for k, v in sorted(days.items())], problems=world.continuity_problems(start, 30))


@app.get("/api/identity")
def ident():
    p = prompts.profile()
    d = settings.path("identity/candidates")
    refs = [{"name": r, "url": f"/media/identity/{r}", "verified": True} for r in p["references"]] + [{"name": r, "url": f"/media/identity/{r}", "verified": False} for r in p.get("unverified_references", {})]
    res = db.rows("""SELECT a.id,a.post_id,a.kind,a.verdict,a.similarity,a.geometry,a.path,a.report,a.created_at FROM assets a WHERE a.backend!='placeholder' ORDER BY a.id DESC LIMIT 60""")
    for r in res:
        r["reasons"] = json.loads(r.pop("report")).get("reasons", [])
    return jsonify(profile={**{k: p[k] for k in ("name", "age", "status", "face", "hair", "personality", "immutable", "mutable")}, "disclosure": prompts.disclosure()},
                   locked=identity.locked(), problems=identity.verify_lock(), thresholds=identity.thresholds(), bootstrap=db.get("identity_bootstrap"),
                   models=identity.models_ready(), references=refs, candidates=sorted(f"/media/identity/candidates/{f.name}" for f in d.glob("*.png")) if d.exists() and not identity.locked() else [], results=res)


@app.get("/api/world")
def world_api():
    return jsonify(destinations=world.dests(), outfits=list(world.outfits().values()), brands=list(settings.load("fashion/brands.yaml")["brands"]), products=products.listing(), trends=rss.trends(),
                   steering=planner.current_themes(),
                   feeds=settings.load("rss/feeds.yaml")["feeds"], rss_last=db.get("rss_last"), items=db.rows("SELECT feed,title,link,published FROM feed_items ORDER BY COALESCE(published,fetched_at) DESC LIMIT 40"))


def _size(p):
    return sum(f.stat().st_size for f in settings.path(p).rglob("*") if f.is_file()) if settings.path(p).exists() else 0


@app.get("/api/system")
def system():
    counts = {r["status"]: r["n"] for r in db.rows("SELECT status,COUNT(*) n FROM posts GROUP BY status")}
    return jsonify(paused=db.get("paused", False), stopped=db.get("emergency_stop", False), golive=pipeline.golive_status(), counts=counts, cost=guard.report(),
                   storage={"media": _size("var/media"), "models": _size("models"), "free": shutil.disk_usage(settings.ROOT).free}, analytics=analytics.summary(),
                   publications=db.rows("SELECT platform,state,COUNT(*) n FROM publications GROUP BY 1,2"), backend=settings.cfg()["image"]["backend"], approval=settings.cfg()["approval_mode"],
                   cloud={"on": cloud.enabled(), "queue": db.get("cloud_queue")}, bootstrap=db.get("identity_bootstrap"), face_library=identity.face_library(),
                   pictures={"way": mediahost.configured(), "repository": mediahost.repo(), "hourly": len(planner.photo_times())},
                   writers={"ready": writer.available(), "groq": writer.groq_state(), "reworded": db.one("SELECT COUNT(*) n FROM posts WHERE writer NOT IN ('library')")["n"]},
                   motion={"on": settings.cfg()["video"]["backend"] == "wan", "comfyui": comfy.installed(), **(db.get("motion") or {})},
                   reel_audio={"on": bool(igaudio.conf().get("enabled")), "connected": igaudio.enabled(), "kind": igaudio.conf().get("kind", "music"), "searches": igaudio.conf().get("search") or [],
                               "last": db.one("SELECT audio FROM posts WHERE audio IS NOT NULL ORDER BY updated_at DESC LIMIT 1")},
                   events=db.rows("SELECT at,level,area,message FROM events ORDER BY id DESC LIMIT 80"))


@app.post("/api/control/<action>")
def control(action):
    if action == "pause":
        db.put("paused", True)
    elif action == "resume":
        db.put("paused", False)
        db.put("emergency_stop", False)
    elif action == "stop":
        db.put("emergency_stop", True)
        db.put("publishing_enabled", False)
    elif action == "golive":
        pipeline.enable_publishing()
    elif action == "offline":
        db.put("publishing_enabled", False)
    else:
        abort(404)
    db.log("warn" if action == "stop" else "info", "control", {"pause": "Paused", "resume": "Resumed", "stop": "EMERGENCY STOP. Publishing is off and nothing new starts.", "golive": "Went live", "offline": "Publishing switched off"}[action])
    return jsonify(ok=True, warning=cloud.sync() if cloud.enabled() else "")      # in GitHub mode the cloud queue must hear about it too


@app.post("/api/posts/<int:pid>/<action>")
def post_action(pid, action):
    b = request.get_json(silent=True) or {}
    if action == "approve":
        pipeline.approve(pid, confirmed_face=bool(b.get("face_confirmed")))
    elif action == "reject":
        pipeline.reject(pid, str(b.get("reason", ""))[:300])
    elif action == "regenerate":
        pipeline.queue_regenerate(pid)
    elif action == "caption":
        pipeline.edit_caption(pid, str(b.get("caption", "")))
    elif action == "reschedule":
        pipeline.reschedule(pid, str(b.get("at", "")))
    else:
        abort(404)
    return jsonify(ok=True)


@app.post("/api/identity/approve")
def identity_approve():
    name = str((request.get_json(silent=True) or {}).get("name", ""))
    digest = identity.approve(settings.path("identity/candidates", name.rsplit("/", 1)[-1]))
    db.put("identity_bootstrap", "pending")
    _bg(worker.generate_next, "identity")          # builds the reference set and sets the pass marks, then posts follow
    return jsonify(sha256=digest)


@app.post("/api/products")
def product_add():
    return jsonify(products.add(str((request.get_json(silent=True) or {}).get("url", ""))))


def _bg(fn, name):
    def go():
        try:
            fn()
        except Exception as e:
            db.log("error", name, e)
    threading.Thread(target=go, daemon=True).start()


@app.post("/api/run/<job>")
def run_job(job):
    """The addresses n8n calls. Long jobs start in the background and report to the log."""
    if job == "plan":
        return jsonify(new_posts=worker.plan_ahead(int(request.args.get("days", 7))))
    if job == "publish" and not cloud.enabled():
        return jsonify(publisher.tick())
    slow = {"feeds": rss.refresh, "make": worker.generate_next, "analytics": analytics.refresh, "cast": identity.cast, "references": identity.bootstrap, "publish": publisher.tick}
    if job not in slow:
        abort(404)
    _bg(slow[job], job)
    return jsonify(started=job), 202


def serve(port=8787, with_worker=False):
    token()
    comfy.stop_with_studio()          # a ComfyUI the studio started is stopped when the studio stops
    if with_worker:
        worker.start()
    print(f"Myra Veda studio: http://127.0.0.1:{port}" + ("  (automation running)" if with_worker else ""))
    app.run("127.0.0.1", port, threaded=True)
