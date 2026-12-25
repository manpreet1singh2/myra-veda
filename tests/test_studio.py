"""The whole route from a chosen face to a published post, with a stand-in face and stand-in platforms.

The stand-in is NASA's public-domain portrait of astronaut Eileen Collins, which ships with scikit-image. It is used
only in a temporary folder to exercise the face checker with a real photograph. It is never Myra."""
import datetime as dt
import importlib.util
import json
import os
import subprocess
import sys
import threading

import cv2
import numpy as np
import pytest

from myra import audit, backends, captions, cloud, db, identity, instagram, mediahost, pipeline, planner, publisher, settings, video, web, worker, world

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
skdata = pytest.importorskip("skimage.data")
needs_models = pytest.mark.skipif(not identity.models_ready(), reason="run: python -m myra models fetch")


@pytest.fixture
def face():
    im = cv2.cvtColor(skdata.astronaut(), cv2.COLOR_RGB2BGR)[0:300, 100:350]
    return cv2.resize(im, (1000, 1200), interpolation=cv2.INTER_CUBIC)


def other(face):
    """A face with clearly different structure: narrowed, with a longer lower half."""
    h, w = face.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    k = 1 + .55 * np.exp(-((xx - w * .5) / (w * .22)) ** 2 - ((yy - h * .5) / (h * .3)) ** 2)
    return cv2.remap(face, (w * .5 + (xx - w * .5) * k).astype(np.float32), (h * .35 + (yy - h * .35) / k ** 1.4).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


@pytest.fixture
def studio(home, face, monkeypatch):
    """Identity locked, image maker replaced by one that returns the stand-in with small light changes."""
    identity._gallery.cache_clear()

    def maker(prompt, out, seed, refs, w, h):
        r = np.random.default_rng(seed)
        cv2.imwrite(str(out), cv2.convertScaleAbs(face, alpha=float(r.uniform(.85, 1.1)), beta=float(r.uniform(-8, 8))))
    monkeypatch.setitem(backends.BACKENDS, "mflux", maker)
    monkeypatch.setattr(instagram.time, "sleep", lambda s: None)
    c = home / "identity/candidates/candidate_1.png"
    cv2.imwrite(str(c), face)
    identity.approve(c)
    settings.cfg()["video"].update(shots_per_reel=2, shot_seconds=2.0)
    planner.plan_day(dt.date(2027, 1, 2))
    return home


def pid(slot): return db.one("SELECT id FROM posts WHERE slot=?", (slot,))["id"]
def status_of(post): return db.one("SELECT status FROM posts WHERE id=?", (post,))["status"]
def at(slot): return dt.datetime.fromisoformat(db.one("SELECT scheduled_at FROM posts WHERE slot=?", (slot,))["scheduled_at"]) + dt.timedelta(minutes=1)


def ready(slot="reel-1"):
    pipeline.generate(pid(slot))
    pipeline.approve(pid(slot), confirmed_face=True)
    db.put("publishing_enabled", True)
    return pid(slot)


@needs_models
def test_face_gate_accepts_same_rejects_other(studio, face):
    assert identity.check(face)["verdict"] == "pass"
    assert identity.check(cv2.convertScaleAbs(face, alpha=.7))["verdict"] == "pass"
    bad = identity.check(other(face))
    assert bad["verdict"] == "fail" and bad["similarity"] < .58
    assert identity.check(np.full((800, 600, 3), 200, np.uint8))["reasons"] == ["no face found"]


@needs_models
def test_master_is_locked_and_tamper_evident(studio, face):
    with pytest.raises(identity.IdentityError):
        identity.cast(1)
    with pytest.raises(identity.IdentityError):
        identity.approve(studio / "identity/candidates/candidate_1.png")
    m = identity.master_path()
    m.chmod(0o644)
    cv2.imwrite(str(m), other(face))
    assert identity.verify_lock()
    with pytest.raises(pipeline.PipelineError, match="changed"):
        pipeline.generate(pid("reel-1"))


@needs_models
def test_wrong_face_is_never_kept(studio, face, monkeypatch):
    monkeypatch.setitem(backends.BACKENDS, "mflux", lambda p, out, s, r, w, h: cv2.imwrite(str(out), other(face)))
    with pytest.raises(pipeline.PipelineError, match="none of 4 tries"):
        pipeline.generate(pid("reel-1"))
    assert db.one("SELECT status FROM posts WHERE slot='reel-1'")["status"] == "failed"
    assert db.one("SELECT COUNT(*) n FROM assets WHERE verdict='fail'")["n"] == 4


@needs_models
def test_drifting_video_fails(studio, face, tmp_path):
    f = tmp_path / "drift.mp4"
    w = cv2.VideoWriter(str(f), cv2.VideoWriter_fourcc(*"mp4v"), 24, (500, 600))
    a, b = cv2.resize(face, (500, 600)), cv2.resize(other(face), (500, 600))
    for i in range(48):
        w.write(a if i < 24 else b)
    w.release()
    assert identity.check_video(f)["verdict"] == "fail"


@needs_models
def test_reel_end_to_end(studio, fake):
    p = ready()
    f = settings.path(db.one("SELECT media_path FROM posts WHERE id=?", (p,))["media_path"])
    assert video.technical_problems(f) == []
    assert publisher.tick(at("reel-1"))["published"] == [p]
    c = fake.creates[0]
    assert c["media_type"] == "REELS" and c["is_ai_generated"] == "true" and captions.disclosure() in c["caption"]
    assert fake.containers["c1"]["bytes"] == f.stat().st_size
    assert publisher.tick(at("reel-1"))["published"] == [] and len(fake.live) == 1
    assert not any("secret-ig-token" in path for _, path, _ in fake.calls)


@needs_models
def test_lost_answer_does_not_post_twice(studio, fake):
    p = ready()
    fake.drop_after_publish = 1
    assert publisher.tick(at("reel-1"))["published"] == [p]
    assert len(fake.live) == 1 and db.one("SELECT status FROM posts WHERE id=?", (p,))["status"] == "published"


@needs_models
def test_temporary_error_retries_same_upload(studio, fake):
    p = ready()
    fake.fail_publish = 1
    t = at("reel-1")
    assert publisher.tick(t)["published"] == []
    assert publisher.tick(t + dt.timedelta(minutes=2))["published"] == []      # waits before trying again
    assert publisher.tick(t + dt.timedelta(minutes=6))["published"] == [p]
    assert len(fake.creates) == 1 and len(fake.live) == 1


@needs_models
def test_two_workers_cannot_post_the_same_thing(studio, fake):
    p, got = ready(), []
    ts = [threading.Thread(target=lambda: got.append(publisher.publish(p))) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sum(got) == 1 and len(fake.live) == 1


@needs_models
def test_stop_pause_and_late_posts(studio, fake):
    ready()
    db.put("emergency_stop", True)
    assert publisher.tick(at("reel-1"))["note"] == "Emergency stop is on"
    with pytest.raises(pipeline.PipelineError):
        pipeline.generate(pid("reel-2"))
    db.put("emergency_stop", False)
    db.put("paused", True)
    assert publisher.tick(at("reel-1"))["note"] == "Paused"
    db.put("paused", False)
    publisher.tick(at("reel-1") + dt.timedelta(hours=9))
    assert fake.live == [] and db.one("SELECT status FROM posts WHERE slot='reel-1'")["status"] == "missed"


@needs_models
def test_changed_film_is_held_back(studio, fake):
    p = ready()
    f = settings.path(db.one("SELECT media_path FROM posts WHERE id=?", (p,))["media_path"])
    f.write_bytes(f.read_bytes() + b"x")
    assert publisher.tick(at("reel-1"))["published"] == [] and fake.live == []
    assert "changed after" in db.one("SELECT error FROM posts WHERE id=?", (p,))["error"]


@needs_models
def test_story_and_carousel(studio, fake, monkeypatch):
    s = ready("story-1")
    publisher.publish(s)
    assert fake.creates[-1]["media_type"] == "STORIES" and "caption" not in fake.creates[-1]
    c = ready("carousel-1")
    assert not publisher.publish(c)                                            # no public address yet: refused, nothing sent
    assert "PUBLIC_MEDIA_BASE_URL" in db.one("SELECT error FROM posts WHERE id=?", (c,))["error"]
    monkeypatch.setenv("PUBLIC_MEDIA_BASE_URL", "https://media.example.org")
    db.run("UPDATE posts SET status='approved' WHERE id=?", (c,))
    assert publisher.publish(c)
    last = fake.creates[-1]
    assert last["media_type"] == "CAROUSEL" and last["is_ai_generated"] == "true" and len(last["children"].split(",")) == 4
    assert all("is_ai_generated" not in k for k in fake.creates if k.get("is_carousel_item"))


@needs_models
def test_hourly_photo_is_made_marked_and_waits_for_a_public_address(studio, fake, monkeypatch):
    from PIL import Image
    post = db.one("SELECT * FROM posts WHERE slot='photo-12'")
    assert post["kind"] == "photo" and post["scheduled_at"][11:16] == "12:00"
    p = ready("photo-12")
    made = db.one("SELECT * FROM posts WHERE id=?", (p,))
    files = pipeline.files_of(made)
    assert [f.name for f in files] == ["slide1.jpg"] and Image.open(files[0]).size == (1080, 1350)
    plain = Image.new("RGB", (1080, 1350), "white")
    marked = video.mark_still(plain, "AI-generated character")
    box = marked.crop((0, 1250, 500, 1350))
    assert box.getextrema()[0][0] < 140 and marked.crop((600, 0, 1080, 600)).getextrema() == ((255, 255),) * 3     # a dark label bottom left, nothing elsewhere
    when = at("photo-12")
    assert publisher.tick(when)["published"] == [] and status_of(p) == "approved" and fake.creates == []          # held, not failed: nowhere public to fetch it from
    assert publisher.tick(when + dt.timedelta(hours=7))["published"] == [] and status_of(p) == "missed"
    assert "public address" in db.one("SELECT error FROM posts WHERE id=?", (p,))["error"]
    monkeypatch.setenv("PUBLIC_MEDIA_BASE_URL", "https://media.example.org")
    db.run("UPDATE posts SET status='approved' WHERE id=?", (p,))
    assert publisher.publish(p)
    last = fake.creates[-1]
    assert last["image_url"] == f"https://media.example.org/{p}/slide1.jpg" and last["is_ai_generated"] == "true"
    assert last["caption"] == made["caption"] and last["alt_text"].startswith("AI-generated image") and "media_type" not in last and len(fake.live) == 1


@needs_models
def test_pictures_can_be_served_from_your_own_public_repository(studio, fake, monkeypatch, tmp_path_factory):
    import os
    remote = tmp_path_factory.mktemp("media") / "pictures.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", str(studio)], check=True)
    monkeypatch.setenv("PUBLIC_MEDIA_REPO", "https://github.com/someone/myra-pictures.git")
    assert mediahost.repo() == "someone/myra-pictures" and mediahost.configured() == "github"
    monkeypatch.setattr(mediahost, "_remote", lambda: str(remote))
    monkeypatch.setattr(cloud, "_remote_ok", lambda url: True)
    monkeypatch.setattr(mediahost, "RAW", fake.url + "/raw")
    p = ready("photo-12")
    assert publisher.publish(p)
    url = fake.creates[-1]["image_url"]
    name = url.rsplit("/", 1)[1]
    assert url == f"{fake.url}/raw/someone/myra-pictures/media/{name}" and name.startswith(f"{p}-") and name.endswith(".jpg")
    git = lambda *a: subprocess.run(["git", "-C", str(remote), *a], capture_output=True).stdout
    assert set(git("ls-tree", "--name-only", "media").decode().split()) == {"README.md", name}
    assert git("show", f"media:{name}") == pipeline.files_of(db.one("SELECT * FROM posts WHERE id=?", (p,)))[0].read_bytes()
    assert git("rev-list", "--count", "media").strip() == b"1"                                     # one commit, however many pushes
    old = dt.datetime.now().timestamp() - 40 * 3600
    os.utime(studio / "var/public/hosted" / name, (old, old))
    mediahost.push()
    assert git("ls-tree", "--name-only", "media").decode().split() == ["README.md"] and git("rev-list", "--count", "media").strip() == b"1"
    monkeypatch.setattr(mediahost.time, "sleep", lambda s: None)
    with pytest.raises(instagram.InstagramError, match="Is that repository public"):            # a private repository cannot serve pictures
        mediahost._wait([fake.url + "/gone/x.jpg"], seconds=0)
    monkeypatch.setenv("PUBLIC_MEDIA_REPO", "not a repo")
    assert mediahost.configured() == ""


@needs_models
def test_youtube_short(studio, fake):
    pipeline.generate(pid("reel-4"))
    pipeline.generate(pid("short-1"))
    pipeline.approve(pid("short-1"), confirmed_face=True)
    db.put("publishing_enabled", True)
    assert publisher.publish(pid("short-1"))
    st = fake.yt["meta"]["status"]
    assert st["containsSyntheticMedia"] is True and st["privacyStatus"] == "private" and len(fake.yt["meta"]["snippet"]["title"]) <= 100
    assert len(fake.yt["got"]) == fake.yt["size"]


@needs_models
def test_golive_needs_everything(studio, fake):
    with pytest.raises(pipeline.PipelineError, match="10 more photos"):
        pipeline.enable_publishing()


@needs_models
def test_golive_also_needs_variety(studio, fake):
    settings.cfg()["golive"].update(images=2, videos=1)
    ready("reel-1")                                            # one look, one light, one kind of place
    db.put("publishing_enabled", False)
    v = pipeline.variety()
    assert v == {"outfits": 1, "lights": 1, "settings": 1}
    with pytest.raises(pipeline.PipelineError, match="more variety"):
        pipeline.enable_publishing()
    for slot in ("reel-2", "reel-5"):
        pipeline.generate(pid(slot))
        pipeline.approve(pid(slot), confirmed_face=True)
    assert pipeline.golive_status()["variety_ok"]
    pipeline.enable_publishing()
    assert db.get("publishing_enabled") is True


@needs_models
def test_reference_set_is_built_before_any_post(studio):
    assert worker.generate_next() == {"note": "Reference set built"}
    refs = identity.prompts.profile()["references"]
    assert len(refs) >= 8 and db.get("identity_bootstrap") == "done" and identity.verify_lock() == []
    assert 0.5 <= identity.thresholds()["min_similarity"] <= 0.7           # calibrated, and still inside the safe range
    made = worker.generate_next()
    assert made["status"] == "review"
    used = db.one("SELECT prompt FROM assets WHERE kind='image' ORDER BY id DESC")["prompt"]
    assert "same adult woman" in used


@needs_models
def test_schedule_story_and_ai_mark(studio, tmp_path):
    p = pipeline.generate(pid("story-1"))
    assert p["format"] == "schedule-story" and video.technical_problems(settings.path(p["media_path"])) == []
    still = np.full((1600, 896, 3), 235, np.uint8)
    cv2.imwrite(str(tmp_path / "plain.png"), still)
    frames = {}
    for name, tag in (("marked", "AI-generated character"), ("bare", None)):
        f = video.film([tmp_path / "plain.png"], tmp_path / f"{name}.mp4", seed=3, seconds=3, tag=tag)
        cap = cv2.VideoCapture(str(f))
        cap.set(cv2.CAP_PROP_POS_FRAMES, 80)                               # late in the clip: the mark never fades
        frames[name] = cap.read()[1][243:297, 46:420].astype(int)
        cap.release()
    assert np.abs(frames["marked"] - frames["bare"]).mean() > 20


@needs_models
def test_weekly_film(studio, fake):
    planner.plan_day(dt.date(2027, 1, 3))                                  # a Sunday
    w = db.one("SELECT * FROM posts WHERE kind='weekly'")
    assert w["day"] == "2027-01-03" and captions.check(w) == []
    with pytest.raises(pipeline.PipelineError, match="at least 3"):
        pipeline.generate(w["id"])
    for slot in ("reel-1", "reel-2", "reel-3"):
        pipeline.generate(pid(slot))
        pipeline.approve(pid(slot), confirmed_face=True)
    db.run("UPDATE posts SET status='planned' WHERE id=?", (w["id"],))
    made = pipeline.generate(w["id"])
    f = settings.path(made["media_path"])
    info = video.probe(f)
    assert (info["width"], info["height"]) == (1920, 1080) and 11 < info["seconds"] < 14 and settings.path(made["cover_path"]).exists()
    assert db.one("SELECT verdict FROM assets WHERE post_id=? AND kind='video'", (w["id"],))["verdict"] in ("pass", "review")
    pipeline.approve(w["id"], confirmed_face=True)
    db.put("publishing_enabled", True)
    assert publisher.publish(w["id"])
    meta = fake.yt["meta"]
    assert "#Shorts" not in meta["snippet"]["title"] and "AI character" in meta["snippet"]["title"] and meta["status"]["containsSyntheticMedia"] is True
    assert db.one("SELECT permalink FROM publications WHERE post_id=?", (w["id"],))["permalink"] == "https://youtu.be/vid1"


def test_placeholders_can_never_be_approved(home):
    settings.cfg()["image"]["backend"] = "placeholder"
    planner.plan_day(dt.date(2027, 1, 2))
    p = pipeline.generate(pid("story-1"))
    assert p["status"] == "review"
    with pytest.raises(pipeline.PipelineError, match="placeholders"):
        pipeline.approve(p["id"], confirmed_face=True)


def test_nothing_is_made_before_a_face_is_approved(home):
    planner.plan_day(dt.date(2027, 1, 2))
    with pytest.raises(pipeline.PipelineError, match="not been approved"):
        pipeline.generate(pid("reel-1"))


def test_dashboard_is_guarded(home):
    planner.plan_day(dt.date(2027, 1, 2))
    c = web.app.test_client()
    b = "http://127.0.0.1:8787"
    assert c.get("/api/today", base_url="http://evil.example").status_code == 403
    assert c.post("/api/control/stop", base_url=b).status_code == 401
    k = {"X-Myra-Token": web.token()}
    assert c.post("/api/control/stop", base_url=b, headers=k).status_code == 200 and db.get("emergency_stop") is True
    assert c.post("/api/control/golive", base_url=b, headers=k).status_code == 409
    for u in ("today?day=2027-01-02", "queue", "calendar?start=2027-01-01", "identity", "world", "system"):
        assert c.get("/api/" + u, base_url=b).status_code == 200, u
    for bad in ("/media/.env", "/media/var/myra.db", "/media/var/media/../../.env", "/media/config/settings.yaml"):
        assert c.get(bad, base_url=b).status_code in (404, 400), bad
    p = pid("reel-1")
    r = c.post(f"/api/posts/{p}/caption", base_url=b, headers=k, json={"caption": "No disclosure here"})
    assert r.status_code == 409 and "disclosure" in r.json["error"]
    assert c.post(f"/api/posts/{p}/reschedule", base_url=b, headers=k, json={"at": "2027-01-03T10:00"}).status_code == 200
    assert db.one("SELECT scheduled_at FROM posts WHERE id=?", (p,))["scheduled_at"] == "2027-01-03T10:00:00+05:30"


def test_mflux_command_and_comfy_graph(home):
    cmd = backends.mflux_cmd("p", "o.png", 5, ["a.png", "b.png"], 896, 1600)
    assert cmd[0] == "mflux-generate-flux2-edit" and cmd[cmd.index("--image-paths") + 1:][:2] == ["a.png", "b.png"]
    g = backends.comfy_image_graph("hello", 9, ["x.png", "y.png"], 896, 1600)
    for n in (g, backends.workflow("wan22_ti2v_5b.api.json")):
        for node in n.values():                                                # every wire ends at a node that exists
            for v in node["inputs"].values():
                if isinstance(v, list):
                    assert v[0] in n
    assert g["guider"]["inputs"]["positive"] == ["ref1_pos", 0] and g["ref1_pos"]["inputs"]["conditioning"] == ["ref0_pos", 0]


def test_small_macs_get_the_low_memory_mode(home, monkeypatch):
    monkeypatch.setattr(backends, "memory_gb", lambda: 16.0)
    assert "--low-ram" in backends.mflux_cmd("p", "o.png", 5, [], 896, 1600)
    monkeypatch.setattr(backends, "memory_gb", lambda: 48.0)
    assert "--low-ram" not in backends.mflux_cmd("p", "o.png", 5, [], 896, 1600)
    monkeypatch.setitem(settings.cfg()["image"], "low_ram", True)
    assert "--low-ram" in backends.mflux_cmd("p", "o.png", 5, ["a.png"], 896, 1600)


def test_the_face_check_library_is_the_pinned_one_and_sends_nothing(home):
    """MediaPipe builds from 0.10.35 on report usage statistics to Google. The pinned one cannot."""
    import re
    lib = identity.face_library()
    pinned = re.search(r"^mediapipe==([\d.]+)$", (REPO / "requirements.txt").read_text(), re.M).group(1)
    assert lib["version"] == pinned and lib["reports_usage"] is False
    assert "face_library" in audit.run() and "sends nothing" in audit.run()["face_library"]


def test_n8n_workflows_call_real_addresses():
    fs = list(settings.path("automation/n8n").glob("*.json"))
    assert len(fs) >= 4
    rules = [r.rule for r in web.app.url_map.iter_rules()]
    assert "/api/run/<job>" in rules
    for f in fs:
        for n in json.loads(f.read_text(encoding="utf-8"))["nodes"]:
            if n["type"].endswith("httpRequest"):
                assert "/api/run/" in n["parameters"]["url"] or "/api/system" in n["parameters"]["url"]


def test_repo_holds_no_secrets():
    import re
    import subprocess
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=settings.ROOT, capture_output=True, text=True).stdout.split("\n")
    assert ".env" not in files
    for f in files:
        p = settings.path(f)
        if f and p.is_file() and p.suffix in (".py", ".yaml", ".yml", ".json", ".md", ".js", ".html", ".example"):
            assert not re.search(r"EAA[A-Za-z0-9]{40,}|ghp_[A-Za-z0-9]{30,}|github_pat_\w{30,}|AIza[\w-]{30,}|GOCSPX-[\w-]{20,}|gsk_[A-Za-z0-9]{20,}", p.read_text(encoding="utf-8")), f


# ---- GitHub mode: upload ahead here, publish from GitHub Actions ---------------------------------
UTC = dt.timezone.utc


@pytest.fixture
def github(studio, fake, monkeypatch, tmp_path_factory):
    """GitHub mode, with a bare repository on disk standing in for github.com. Returns a reader for the queue GitHub would see."""
    remote = tmp_path_factory.mktemp("github") / "myra-veda.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", str(studio)], check=True)
    subprocess.run(["git", "-C", str(studio), "remote", "add", "origin", str(remote)], check=True)
    monkeypatch.setattr(cloud, "_remote_ok", lambda url: True)
    settings.cfg()["publishing"]["mode"] = "github"

    def seen_by_github():
        r = subprocess.run(["git", "-C", str(remote), "show", "publish-queue:queue.json"], capture_output=True, text=True)
        return json.loads(r.stdout) if r.returncode == 0 else None
    return seen_by_github


@pytest.fixture
def cloudjob(fake, monkeypatch):
    """The exact script the GitHub workflow runs, pointed at the stand-in Instagram."""
    monkeypatch.setenv("GRAPH_URL", fake.url)
    spec = importlib.util.spec_from_file_location("publish_due", REPO / "automation/github/publish_due.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def status(post): return db.one("SELECT status FROM posts WHERE id=?", (post,))["status"]


@needs_models
def test_github_mode_uploads_ahead_and_the_cloud_publishes_once(studio, fake, github, cloudjob, capsys):
    p = ready("reel-1")
    due = at("reel-1")
    early = due - dt.timedelta(hours=5)
    assert publisher.tick(early)["published"] == [] and status(p) == "staged" and fake.live == []
    q = github()
    assert [i["post"] for i in q["items"]] == [p] and q["stopped"] is False and fake.containers[q["items"][0]["container"]]["status"] == "FINISHED"
    assert "secret-ig-token" not in json.dumps(q)
    publisher.tick(early)
    publisher.tick(due)                                       # this computer never presses publish on a staged post
    assert len(fake.creates) == 1 and fake.live == []
    assert cloudjob.run(q, now=early.astimezone(UTC)) == 0 and fake.live == []          # not due yet
    assert cloudjob.run(q, now=due.astimezone(UTC)) == 0 and len(fake.live) == 1
    assert cloudjob.run(q, now=due.astimezone(UTC)) == 0 and len(fake.live) == 1        # a second run is harmless
    assert "already live" in capsys.readouterr().out
    assert publisher.tick(due + dt.timedelta(minutes=5))["published"] == [p] and status(p) == "published"
    pub = db.one("SELECT * FROM publications WHERE post_id=?", (p,))
    assert pub["remote_id"] == "mc1" and pub["permalink"] == "https://www.instagram.com/reel/c1/"
    assert github()["items"] == []


@needs_models
def test_github_mode_overdue_posts_still_go_out_from_here(studio, fake, github):
    p = ready("reel-1")
    assert publisher.tick(at("reel-1"))["published"] == [p]     # approved too late to stage: published directly, once
    assert len(fake.live) == 1 and github()["items"] == []


@needs_models
def test_github_mode_stop_and_withdraw(studio, fake, github, cloudjob):
    p = ready("reel-1")
    due = at("reel-1")
    publisher.tick(due - dt.timedelta(hours=5))
    c, k = web.app.test_client(), {"X-Myra-Token": web.token()}
    r = c.post("/api/control/stop", base_url="http://127.0.0.1:8787", headers=k)
    assert r.json["warning"] == "" and github()["stopped"] is True
    assert cloudjob.run(github(), now=due.astimezone(UTC)) == 0 and fake.live == []      # the stop switch reaches the cloud
    db.put("emergency_stop", False)
    db.put("publishing_enabled", True)
    assert cloud.sync() == "" and github()["stopped"] is False
    pipeline.edit_caption(p, "New words.\n\n" + captions.disclosure())                 # the uploaded copy has the old words
    assert status(p) == "approved" and github()["items"] == []
    publisher.tick(due - dt.timedelta(hours=4))
    assert status(p) == "staged" and len(fake.creates) == 2 and fake.creates[1]["caption"].startswith("New words.")
    pipeline.reject(p)
    assert status(p) == "rejected" and github()["items"] == []
    assert cloudjob.run(github(), now=due.astimezone(UTC)) == 0 and fake.live == []


@needs_models
def test_github_mode_never_pretends_when_github_is_unreachable(studio, fake, github):
    p = ready("reel-1")
    publisher.tick(at("reel-1") - dt.timedelta(hours=5))
    subprocess.run(["git", "-C", str(studio), "remote", "set-url", "origin", str(studio / "gone.git")], check=True)
    with pytest.raises(cloud.CloudError, match="unchanged"):
        pipeline.reject(p)
    assert status(p) == "staged" and [i["post"] for i in github()["items"]] == [p]       # both sides still agree
    r = web.app.test_client().post("/api/control/stop", base_url="http://127.0.0.1:8787", headers={"X-Myra-Token": web.token()})
    assert "disable the 'publish' workflow" in r.json["warning"] and db.get("emergency_stop") is True


@needs_models
def test_github_mode_reports_an_upload_that_expired(studio, fake, github):
    p = ready("reel-1")
    publisher.tick(at("reel-1") - dt.timedelta(hours=5))
    fake.containers["c1"]["status"] = "EXPIRED"
    publisher.tick(at("reel-1") + dt.timedelta(hours=2))
    assert status(p) == "missed" and "workflow" in db.one("SELECT error FROM posts WHERE id=?", (p,))["error"]


def test_cloud_job_edge_cases(fake, cloudjob, monkeypatch, capsys):
    monkeypatch.setenv("IG_USER_ID", "17")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "secret-ig-token")
    now = dt.datetime(2027, 1, 2, 12, 0, tzinfo=UTC)
    for name, state in (("c11", "FINISHED"), ("c12", "IN_PROGRESS"), ("c13", "ERROR"), ("c14", "FINISHED"), ("c15", "FINISHED")):
        fake.containers[name] = {"status": state}
    q = {"grace_hours": 6, "items": [{"post": 1, "kind": "reel", "container": "c11", "due": "2027-01-02T11:58:00+00:00"}, {"post": 2, "kind": "story", "container": "c12", "due": "2027-01-02T11:00:00+00:00"},
                                     {"post": 3, "kind": "reel", "container": "c13", "due": "2027-01-02T11:00:00+00:00"}, {"post": 4, "kind": "reel", "container": "c14", "due": "2027-01-02T03:00:00+00:00"},
                                     {"post": 5, "kind": "reel", "container": "c15", "due": "2027-01-02T12:30:00+00:00"}]}
    fake.drop_after_publish = 1                                # Instagram accepts the post, then the connection dies
    assert cloudjob.run(q, now=now) == 1                       # one real problem (the broken upload) fails the run, which emails the owner
    out = capsys.readouterr().out
    assert fake.live == ["c11"] and "post 1 (reel): published" in out and "still processing" in out and "hours late" in out and "post 5" not in out
    assert "secret-ig-token" not in out
    assert cloudjob.run({"stopped": True, "items": q["items"]}, now=now) == 0 and fake.live == ["c11"]


def test_a_run_started_by_hand_checks_the_instagram_key_and_publishes_nothing(fake, cloudjob, monkeypatch, capsys):
    monkeypatch.setenv("IG_USER_ID", "17")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "secret-ig-token")
    fake.containers["c1"] = {"status": "FINISHED"}             # an upload is waiting; a check must leave it alone
    assert cloudjob.check() == 0
    out = capsys.readouterr().out
    assert "@myraveda_" in out and "0 of 100" in out and "Nothing was published" in out and "secret-ig-token" not in out
    assert "This key expires on" in out and "in 59 days" in out                     # how long Meta says the key lasts
    assert fake.live == [] and all(c[0] == "GET" for c in fake.calls)
    fake.token_life = 0
    assert cloudjob.check() == 0 and "does not expire" in capsys.readouterr().out
    fake.token_life = "refuse"                                 # Meta tells only some keys; silence is not a failure
    assert cloudjob.check() == 0 and "Meta did not say" in capsys.readouterr().out
    fake.token_life = 3600                                     # the one-hour key from the Explorer, pasted by mistake: red, with the way out
    assert cloudjob.check() == 1
    out = capsys.readouterr().out
    assert "@myraveda_" in out and "short-lived kind" in out and "secret-ig-token" not in out
    fake.token_life = 59 * 86400 + 3600
    script = [sys.executable, str(REPO / "automation/github/publish_due.py"), "--check"]         # the way the workflow starts it
    r = subprocess.run(script, env=dict(os.environ), capture_output=True, text=True)
    assert r.returncode == 0 and "@myraveda_" in r.stdout
    fake.token_kind = "bad"                                    # Meta refuses the key: the run goes red and says why, without the key
    assert cloudjob.check() == 1
    out = capsys.readouterr().out
    assert "does not work" in out and "190" in out and "secret-ig-token" not in out
    fake.token_kind = "page"
    monkeypatch.setenv("IG_ACCESS_TOKEN", "secret-ig-token\n")   # pasted with its line break: still the same key
    monkeypatch.setenv("IG_USER_ID", " 17 ")
    assert cloudjob.check() == 0 and "@myraveda_" in capsys.readouterr().out
    assert fake.calls[-1][2]["Authorization"] == "Bearer secret-ig-token"
    monkeypatch.setenv("IG_ACCESS_TOKEN", "secret-ig\ntoken")    # broken in the middle: refused before anything is sent, and never echoed
    sent = len(fake.calls)
    assert cloudjob.check() == 1
    out = capsys.readouterr().out
    assert "Paste it again" in out and "secret-ig" not in out and len(fake.calls) == sent
    assert cloudjob.run({"items": [{"post": 1, "kind": "reel", "container": "c1", "due": "2020-01-01T00:00:00+00:00"}], "grace_hours": 10 ** 6}) == 1
    assert "secret-ig" not in capsys.readouterr().out and fake.live == []
    monkeypatch.setenv("IG_ACCESS_TOKEN", "secret-ig-token")
    monkeypatch.setenv("IG_USER_ID", "myraveda_")              # the name where the number belongs
    assert cloudjob.check() == 1 and "digits only" in capsys.readouterr().out
    monkeypatch.setenv("IG_USER_ID", "17")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "")                  # a secret that was never added reaches the job as an empty value
    assert cloudjob.check() == 1 and "IG_ACCESS_TOKEN" in capsys.readouterr().out
    r = subprocess.run(script, env=dict(os.environ), capture_output=True, text=True)
    assert r.returncode == 1 and "Not set in this repository" in r.stdout


def test_publish_workflow_is_generated_from_the_posting_times(home, monkeypatch, tmp_path_factory):
    import yaml
    remote = tmp_path_factory.mktemp("github") / "r.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", str(home)], check=True)
    subprocess.run(["git", "-C", str(home), "remote", "add", "origin", str(remote)], check=True)
    with pytest.raises(cloud.CloudError, match="github.com"):
        cloud.setup()                                           # a remote anywhere else is refused
    monkeypatch.setattr(cloud, "_remote_ok", lambda url: True)
    (home / "automation/github").mkdir(parents=True)
    (home / ".github/workflows").mkdir(parents=True)
    (home / "automation/github/publish.workflow.yml").write_text((REPO / "automation/github/publish.workflow.yml").read_text(encoding="utf-8"), encoding="utf-8")
    r = cloud.setup()
    assert "git push" in " ".join(r["next"]) and "git push" not in " ".join(cloud.setup()["next"])      # written once; up to date the second time, so nothing to commit
    wf = yaml.safe_load((home / ".github/workflows/publish.yml").read_text(encoding="utf-8"))
    crons = [c["cron"] for c in wf[True]["schedule"]]           # YAML reads the key `on` as True
    assert len(crons) == r["runs_per_day"] == 36 and "43 2 * * *" in crons           # 08:10 IST is 02:40 UTC, plus three minutes
    assert "33 2 * * *" in crons and "33 17 * * *" in crons                           # the hourly photos: 08:00 and 23:00 IST, plus three
    settings.cfg()["photos"]["hourly"] = False
    assert len(cloud.cron_lines()) == 22
    assert wf["permissions"] == {"contents": "read"} and wf["concurrency"]["cancel-in-progress"] is False
    step = wf["jobs"]["publish"]["steps"][-1]
    assert step["env"]["IG_ACCESS_TOKEN"] == "${{ secrets.IG_ACCESS_TOKEN }}" and "publish_due.py" in step["run"]
    assert subprocess.run(["git", "-C", str(remote), "show", "publish-queue:queue.json"], capture_output=True).returncode == 0


def test_the_workflow_in_the_repo_is_current_and_quiet_before_the_first_hand_over(home, tmp_path):
    """.github/workflows/publish.yml ships with the project, so pushing the project is what activates it."""
    import yaml
    (home / "automation/github").mkdir(parents=True)
    (home / "automation/github/publish.workflow.yml").write_text((REPO / "automation/github/publish.workflow.yml").read_text(encoding="utf-8"), encoding="utf-8")
    shipped = (REPO / ".github/workflows/publish.yml").read_text(encoding="utf-8")
    assert shipped == cloud.workflow_text()                         # generated from the posting times in config/settings.yaml, not edited by hand
    steps = yaml.safe_load(shipped)["jobs"]["publish"]["steps"]
    check, look, fetch, publish = steps[1], steps[2], steps[3], steps[4]
    assert check["if"] == "github.event_name == 'workflow_dispatch'" and check["run"].endswith("publish_due.py --check") and check["env"] == publish["env"]
    assert look["id"] == "queue" and fetch["if"] == publish["if"] == "steps.queue.outputs.found == 'yes'"
    # the look-up step itself, run the way GitHub runs it, against a repository with and without the queue branch
    origin, work, out = tmp_path / "origin.git", tmp_path / "work", tmp_path / "out"
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True, capture_output=True)
    run = lambda: subprocess.run(["bash", "-e", "-c", look["run"]], cwd=work, env={**os.environ, "GITHUB_OUTPUT": str(out)}, capture_output=True, text=True)
    r = run()
    assert r.returncode == 0 and "Nothing to do" in r.stdout and not out.exists()
    git = ["git", "-C", str(work), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "queue"], check=True)
    subprocess.run(git + ["push", "-q", "origin", "HEAD:publish-queue"], check=True)
    r = run()
    assert r.returncode == 0 and out.read_text() == "found=yes\n"


def test_the_push_script_keeps_what_was_added_on_github_in_the_browser(tmp_path):
    """The workflow and its script were first put on GitHub in the browser, so the first push meets commits this folder has never seen."""
    import shutil
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "HOME": str(tmp_path)}      # a computer where git has no name set
    env = {k: v for k, v in env.items() if not k.startswith(("GIT_AUTHOR", "GIT_COMMITTER"))}
    remote, web, mine = tmp_path / "remote.git", tmp_path / "web", tmp_path / "mine"
    g = lambda where, *a: subprocess.run(["git", "-C", str(where), *a], check=True, capture_output=True, text=True, env=env).stdout.strip()
    as_web = ["-c", "user.name=web", "-c", "user.email=web@example.com"]
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True, env=env)

    def folder(where):
        subprocess.run(["git", "init", "-q", "-b", "main", str(where)], check=True, env=env)
        g(where, "remote", "add", "origin", str(remote))
        return where

    def commit(where, name, text, who=as_web):
        (where / name).parent.mkdir(parents=True, exist_ok=True)
        (where / name).write_text(text, encoding="utf-8")
        g(where, "add", "-A")
        g(where, *who, "commit", "-q", "-m", name)

    push = lambda: subprocess.run(["bash", str(mine / "push_to_github.sh")], capture_output=True, text=True, env=env)
    folder(mine)
    shutil.copy(REPO / "push_to_github.sh", mine / "push_to_github.sh")
    commit(mine, "automation/github/publish_due.py", "this folder's script\n", who=["-c", "user.name=Owner", "-c", "user.email=owner@example.com"])
    commit(mine, "README.md", "the whole project\n", who=["-c", "user.name=Owner", "-c", "user.email=owner@example.com"])
    # 1. the files were added on GitHub in the browser first: two commits with no history in common
    folder(web)
    commit(web, "automation/github/publish_due.py", "typed in the browser\n")
    commit(web, ".github/workflows/publish.yml", "name: publish\n")
    g(web, "push", "-q", "origin", "main")
    first = g(remote, "rev-parse", "main")
    plain = subprocess.run(["git", "-C", str(mine), "push", "origin", "main"], capture_output=True, text=True, env=env)
    assert plain.returncode != 0                                    # what a plain push does in this state
    r = push()
    assert r.returncode == 0 and "Keeping them as history" in r.stdout, r.stderr
    assert g(remote, "rev-parse", "main") == g(mine, "rev-parse", "HEAD") and g(remote, "merge-base", "--is-ancestor", first, "main") == ""
    assert g(remote, "show", "main:automation/github/publish_due.py") == "this folder's script" and "README.md" in g(remote, "ls-tree", "--name-only", "main")
    assert ".github" not in g(remote, "ls-tree", "--name-only", "main")           # this folder's files are the ones kept, exactly
    assert g(mine, "log", "-1", "--format=%an") == "Owner"          # no name on this computer: the last commit's is used
    # 2. again with nothing new: still fine
    head = g(remote, "rev-parse", "main")
    assert push().returncode == 0 and g(remote, "rev-parse", "main") == head
    # 3. later someone edits a file on GitHub: an ordinary merge, both changes survive
    g(web, "fetch", "-q", "origin", "main")
    g(web, "reset", "-q", "--hard", "FETCH_HEAD")
    commit(web, "NOTES.md", "edited on GitHub\n")
    g(web, "push", "-q", "origin", "main")
    commit(mine, "README.md", "changed here\n", who=["-c", "user.name=Owner", "-c", "user.email=owner@example.com"])
    r = push()
    assert r.returncode == 0 and "Merging them in" in r.stdout, r.stderr
    assert g(remote, "show", "main:NOTES.md") == "edited on GitHub" and g(remote, "show", "main:README.md") == "changed here"
    # 4. both sides change the same line: nothing is sent, and the message says how to go back
    g(web, "fetch", "-q", "origin", "main")
    g(web, "reset", "-q", "--hard", "FETCH_HEAD")
    commit(web, "README.md", "GitHub's version\n")
    g(web, "push", "-q", "origin", "main")
    commit(mine, "README.md", "this folder's version\n", who=["-c", "user.name=Owner", "-c", "user.email=owner@example.com"])
    head = g(remote, "rev-parse", "main")
    r = push()
    assert r.returncode == 1 and "git merge --abort" in r.stdout and g(remote, "rev-parse", "main") == head
    # 5. a repository with nothing in it yet, and a folder with no GitHub address
    empty = tmp_path / "empty.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(empty)], check=True, env=env)
    g(mine, "merge", "--abort")
    g(mine, "remote", "set-url", "origin", str(empty))
    assert push().returncode == 0 and g(empty, "rev-parse", "main") == g(mine, "rev-parse", "HEAD")
    g(mine, "remote", "remove", "origin")
    r = push()
    assert r.returncode == 1 and "no GitHub address" in r.stdout
