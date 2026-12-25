"""ComfyUI as the studio's image and motion maker, and Instagram's own audio library on Reels, against stand-ins.

tests/test_comfyui_live.py runs the same client against a real ComfyUI. Nothing here has met the real Instagram."""
import datetime as dt
import hashlib
import json
import os
import socket
import subprocess
import sys

import pytest
import yaml

from myra import audit, comfy, db, igaudio, pipeline, publisher, settings
from test_studio import at, face, needs_models, pid, ready, status_of, studio  # noqa: F401  (fixtures and helpers shared with the main tests)


def events(area):
    return [e["message"] for e in db.rows("SELECT message FROM events WHERE area=? ORDER BY id", (area,))]


def audio_of(post):
    return json.loads(db.one("SELECT audio FROM posts WHERE id=?", (post,))["audio"] or "{}")


# ---- ComfyUI ---------------------------------------------------------------------------------
@needs_models
def test_comfyui_makes_the_photos_and_the_moving_shots(studio, fake):
    settings.cfg()["comfyui"].update(url=fake.url)
    settings.cfg()["image"]["backend"] = "comfyui"
    settings.cfg()["video"].update(backend="wan", wan_shots_per_reel=1)
    p = pid("reel-1")
    pipeline.generate(p)
    post = db.one("SELECT * FROM posts WHERE id=?", (p,))
    assert post["status"] == "review" and post["backend"] == "comfyui"
    graphs = list(fake.comfy["prompts"].values())
    photo = next(g for g in graphs if "guider" in g)
    motion = next(g for g in graphs if g.get("latent", {}).get("class_type") == "Wan22ImageToVideoLatent")
    assert photo["guider"]["inputs"]["positive"][0].endswith("_pos") and photo["ref0"]["inputs"]["image"] in fake.comfy["files"]      # the face references ride along
    assert motion["image"]["inputs"]["image"] in fake.comfy["files"] and motion["latent"]["inputs"]["length"] == 49                       # 2 seconds at 24 fps
    kinds = {(a["kind"], a["backend"], a["verdict"]) for a in db.rows("SELECT kind, backend, verdict FROM assets WHERE post_id=?", (p,))}
    assert ("motion", "wan", "pass") in kinds and ("video", "comfyui", "pass") in kinds          # the moving shot and the finished film both passed the face check
    assert db.get("motion")["minutes"] >= 0 and "/free" not in fake.comfy["posts"]                # ComfyUI makes the photos too, so its models stay loaded
    pipeline.approve(p, confirmed_face=True)
    assert status_of(p) == "approved"


@needs_models
def test_real_motion_never_holds_a_reel_up(studio, fake):
    settings.cfg()["comfyui"].update(url=fake.url)
    settings.cfg()["video"].update(backend="wan", wan_shots_per_reel=1, wan_max_minutes=0.001)
    # 1. ComfyUI is too slow: the job is cancelled and the Reel is made from its photos
    fake.comfy["mode"] = "slow"
    pipeline.generate(pid("reel-1"))
    assert status_of(pid("reel-1")) == "review" and {"/interrupt", "/queue", "/free"} <= set(fake.comfy["posts"])
    assert "cancelled" in events("motion")[-1] and db.get("motion")["rest_until"]
    # 2. after that, motion rests: the next Reel does not even ask
    fake.comfy.update(mode="ok", posts=[])
    pipeline.generate(pid("reel-2"))
    assert status_of(pid("reel-2")) == "review" and "/prompt" not in fake.comfy["posts"] and "resting" in events("motion")[-1]
    # 3. rested, but ComfyUI fails inside the job (out of memory): still a finished Reel, and a plain reason in the log
    db.put("motion", {})
    settings.cfg()["video"]["wan_max_minutes"] = 5
    fake.comfy["mode"] = "error"
    pipeline.generate(pid("reel-3"))
    assert status_of(pid("reel-3")) == "review" and "KSampler: MPS backend out of memory" in events("motion")[-1]
    # 4. a Reel whose time is close is made from photos without trying
    db.put("motion", {})
    fake.comfy.update(mode="ok", posts=[])
    soon = (dt.datetime.now().astimezone() + dt.timedelta(minutes=12)).isoformat()
    db.run("UPDATE posts SET scheduled_at=? WHERE id=?", (soon, pid("reel-4")))
    pipeline.generate(pid("reel-4"))
    assert status_of(pid("reel-4")) == "review" and "/prompt" not in fake.comfy["posts"] and "too close" in events("motion")[-1]
    # 5. a missing model file is named, with what to run
    db.put("motion", {})
    fake.comfy["mode"] = "refuse"
    pipeline.generate(pid("reel-5"))
    assert status_of(pid("reel-5")) == "review" and "wan2.2_ti2v_5B_fp16.safetensors' is not in ComfyUI's models folder" in events("motion")[-1]


STUB = '''import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        b = json.dumps({"system": {"comfyui_version": "9.9.9"}}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), H).serve_forever()
'''


def _quiet_port():
    """An address where nothing is listening, so a ComfyUI that happens to run on this computer cannot answer for the test."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    settings.cfg()["comfyui"].update(url=f"http://127.0.0.1:{port}", start_seconds=40)
    return port


def _installed(home, main=STUB):
    (home / "comfyui").mkdir()
    (home / "comfyui/main.py").write_text(main, encoding="utf-8")
    (home / ".venv-comfy/bin").mkdir(parents=True)
    os.symlink(sys.executable, home / ".venv-comfy/bin/python")
    return _quiet_port()


def test_the_studio_starts_and_stops_its_own_comfyui(home):
    _quiet_port()
    assert not comfy.installed()
    with pytest.raises(comfy.BackendError, match="setup_comfyui.sh"):
        comfy.start()
    port = _installed(home)
    cmd = comfy.command()
    assert cmd[cmd.index("--listen") + 1] == "127.0.0.1" and cmd[cmd.index("--port") + 1] == str(port)
    assert {"--offline", "--disable-all-custom-nodes"} <= set(cmd)             # this computer only, paid partner nodes off, nobody else's code
    assert comfy.version() is None
    try:
        assert comfy.start() == "9.9.9"
        first = int((home / "var/comfyui.pid").read_text())
        assert comfy.start() == "9.9.9" and int((home / "var/comfyui.pid").read_text()) == first        # already running: no second copy
        assert comfy.stop() is True and comfy.version() is None and not (home / "var/comfyui.pid").exists()
    finally:
        comfy.stop()
    assert comfy.stop() is False
    # a process that is not the studio's ComfyUI is never touched, whatever the pid file says
    other = subprocess.Popen(["sleep", "30"])
    try:
        (home / "var/comfyui.pid").write_text(str(other.pid))
        assert comfy.stop() is False and other.poll() is None
    finally:
        other.kill()


def test_a_comfyui_that_cannot_start_says_why(home):
    _installed(home, main="import sys\nprint('Torch not compiled with CUDA enabled')\nsys.exit(1)\n")
    with pytest.raises(comfy.BackendError, match="Torch not compiled with CUDA enabled"):
        comfy.start()
    settings.cfg()["comfyui"]["url"] = "http://192.168.1.20:8188"
    assert not comfy.local()


def _small_models(home):
    """The real list, shrunk: same names and folders, a few bytes each, with matching sizes and checksums."""
    real = yaml.safe_load((home / "generation/comfyui_models.yaml").read_text(encoding="utf-8"))
    for s in real.values():
        for f in s["files"]:
            body = (f["repo"] + "/" + f["path"]).encode() * 50
            f.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    (home / "generation/comfyui_models.yaml").write_text(yaml.safe_dump(real), encoding="utf-8")
    settings.load.cache_clear()
    hf = home / ".venv-comfy/bin/hf"
    hf.write_text(f"""#!{sys.executable}
import pathlib, sys
repo, path = sys.argv[2], sys.argv[3]
out = pathlib.Path(sys.argv[sys.argv.index("--local-dir") + 1]) / path
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes((repo + "/" + path).encode() * 50)
""", encoding="utf-8")
    hf.chmod(0o755)


def test_model_files_are_only_fetched_for_a_computer_that_can_use_them_and_are_checked(home, monkeypatch, capsys):
    with pytest.raises(comfy.BackendError, match="Install ComfyUI first"):
        comfy.fetch("motion")
    _installed(home)
    _small_models(home)
    _quiet_port()
    mac = {"mac": True, "apple": True, "gpu": "", "vram_gb": 0}
    monkeypatch.setattr(audit, "hardware", lambda: {**mac, "memory_gb": 16.0})
    with pytest.raises(comfy.BackendError, match="needs 24 GB of memory or more; this Mac has 16 GB"):
        comfy.fetch("motion", ask=lambda q: "y")
    monkeypatch.setattr(audit, "hardware", lambda: {**mac, "memory_gb": 36.0})
    assert comfy.fetch("motion", ask=lambda q: "n")["downloaded"] == [] and not comfy.state("motion")["ready"]          # asked, and "no" means no
    shown = capsys.readouterr().out
    assert "Licence: Apache 2.0" in shown and "wan2.2_ti2v_5B_fp16.safetensors" in shown and "huggingface.co" in shown
    r = comfy.fetch("motion", ask=lambda q: "y")
    assert len(r["downloaded"]) == 3 and r["ready"] and (home / "comfyui/models/vae/wan2.2_vae.safetensors").exists()
    assert not (home / "comfyui/models/.incoming").exists()
    assert comfy.fetch("motion", ask=lambda q: pytest.fail("nothing left to ask about"))["downloaded"] == []
    assert db.one("SELECT COUNT(*) n FROM calls WHERE host='huggingface.co'")["n"] == 3                               # the downloads show in the cost report
    # a file that is not the one on record is reported, by size or by checksum
    f = home / "comfyui/models/vae/wan2.2_vae.safetensors"
    f.write_bytes(f.read_bytes()[:-1] + b"!")
    assert "checksum" in comfy.state("motion", deep=True)["problems"]["wan2.2_vae.safetensors"]
    f.write_bytes(b"cut short")
    assert "unfinished download" in comfy.state("motion")["problems"]["wan2.2_vae.safetensors"]
    # no room, no download
    monkeypatch.setattr(comfy.shutil, "disk_usage", lambda p: type("D", (), {"free": 1e9})())
    with pytest.raises(comfy.BackendError, match="this disk has 1.0 GB free"):
        comfy.fetch("photos", force=True)


def test_switching_to_comfyui_is_refused_until_it_is_ready(home, fake):
    settings.set_local({"comfyui": {"url": fake.url}})
    fake.comfy["models"] = {"wan2.2_vae.safetensors"}
    with pytest.raises(comfy.BackendError, match="wan2.2_ti2v_5B_fp16.safetensors missing.*comfy fetch motion"):
        comfy.use("motion")
    fake.comfy.update(models=None, lacks={"Wan22ImageToVideoLatent"})
    with pytest.raises(comfy.BackendError, match="this ComfyUI lacks: Wan22ImageToVideoLatent"):
        comfy.use("motion")
    assert settings.cfg()["video"]["backend"] == "stills" and settings.cfg()["image"]["backend"] == "mflux"
    fake.comfy.update(lacks=set(), version="0.61.0")
    assert comfy.use("both") == {"photos": "comfyui", "motion": "wan", "saved_in": "config/local.yaml"}
    assert "validated with 0.50.0" in comfy.check(deep=False)["note"]
    saved = yaml.safe_load((home / "config/local.yaml").read_text(encoding="utf-8"))
    assert saved["image"] == {"backend": "comfyui"} and saved["video"] == {"backend": "wan"}
    assert settings.shared()["image"]["backend"] == "mflux"                    # the shared settings file is untouched
    assert audit.run()["film_motion"].startswith("real motion")
    comfy.use("none")
    assert settings.cfg()["video"]["backend"] == "stills" and settings.cfg()["image"]["backend"] == "mflux"


# ---- trending audio on Reels -------------------------------------------------------------------
@needs_models
def test_reels_get_a_trending_punjabi_track_from_instagrams_own_library(studio, fake):
    p1 = ready("reel-1")
    film = settings.path(db.one("SELECT media_path FROM posts WHERE id=?", (p1,))["media_path"])
    assert publisher.tick(at("reel-1"))["published"] == [p1]
    made = fake.creates[0]
    assert json.loads(made["audio_configuration"]) == {"audio_id": "901", "audio_volume": 100, "video_volume": 0}
    assert fake.audio["calls"][0] == {"audio_type": "music", "user_id": "17", "search_query": "punjabi"}
    assert fake.containers["c1"]["bytes"] == film.stat().st_size                       # the film itself is uploaded unchanged: Instagram adds the track
    assert audio_of(p1) == {"id": "901", "title": "Pind Di Hawa", "artist": "Studio Beats", "seconds": 42, "kind": "music", "query": "punjabi", "state": "confirmed"}
    # the next Reels do not repeat it; when the Punjabi searches run dry, whatever is trending is used
    p2, p3 = ready("reel-2"), ready("reel-3")
    assert publisher.tick(at("reel-2"))["published"] == [p2] and publisher.tick(at("reel-3"))["published"] == [p3]
    assert [audio_of(p)["id"] for p in (p2, p3)] == ["902", "950"] and audio_of(p3)["query"] == "trending"
    assert sum(c.get("search_query") == "punjabi" for c in fake.audio["calls"]) == 1          # the library is asked once, then remembered for a few hours
    # Stories carry their own sound
    s = ready("story-1")
    assert publisher.tick(at("story-1"))["published"] == [s] and "audio_configuration" not in fake.creates[-1]
    r = igaudio.report()
    assert r["on_offer"] == 3 and r["next_reel_gets"]["id"] == "901" and r["searches"] == ["punjabi", "bhangra", "punjabi beat"]      # all three used: the oldest comes round again
    assert igaudio.report("bhangra") == {"search": "bhangra", "tracks": []}


@needs_models
def test_a_reel_never_fails_over_its_music(studio, fake):
    # Instagram refuses the track when the Reel is created: it goes out with its own sound, and says so
    fake.audio["mode"] = "refuse"
    p1 = ready("reel-1")
    assert publisher.tick(at("reel-1"))["published"] == [p1] and "audio_configuration" not in fake.creates[0]
    assert audio_of(p1)["state"] == "refused" and "This audio cannot be used" in audio_of(p1)["why"] and "did not accept the track Pind Di Hawa" in events("audio")[-1]
    # Instagram accepts it but cannot process the Reel with it: uploaded again without, a few minutes later
    fake.audio["mode"] = "breaks"
    p2 = ready("reel-2")
    assert publisher.tick(at("reel-2"))["published"] == [] and status_of(p2) == "approved" and audio_of(p2)["state"] == "refused"
    assert publisher.tick(at("reel-2") + dt.timedelta(minutes=6))["published"] == [p2] and "audio_configuration" not in fake.creates[-1]
    # the audio library cannot be read at all: one warning, one question to Instagram, and Reels keep going out
    db.put("ig_audio", {})
    fake.audio.update(mode="down", calls=[])
    p3 = ready("reel-3")
    assert publisher.tick(at("reel-3"))["published"] == [p3] and audio_of(p3) == {}
    assert sum("could not be read" in m for m in events("audio")) == 1 and len(fake.audio["calls"]) == 1
    assert igaudio.candidates() == [] and len(fake.audio["calls"]) == 1                     # not asked again for an hour
    # published, but Instagram shows other audio: recorded, not hidden
    db.put("ig_audio_retry", None)
    fake.audio["mode"] = "dropped"
    p4 = ready("reel-4")
    assert publisher.tick(at("reel-4"))["published"] == [p4] and audio_of(p4)["state"] == "not attached" and "ORIGINAL_SOUND" in events("audio")[-1]
    assert len(fake.live) == 4


@needs_models
def test_reel_audio_settings(studio, fake):
    c = settings.cfg()["audio"]["instagram"]
    p = ready("reel-1")
    post = db.one("SELECT * FROM posts WHERE id=?", (p,))
    track = igaudio.pick(post, 4)
    assert track["id"] == "901" and igaudio.mix(post, track) == {"audio_id": "901", "audio_volume": 100, "video_volume": 0}
    settings.path(post["media_path"]).with_name("voice.wav").write_bytes(b"RIFF")
    assert igaudio.mix(post, track) == {"audio_id": "901", "audio_volume": 30, "video_volume": 100}        # a voice-over stays in front
    c["skip_words"] = ["hawa"]
    assert igaudio.pick(post, 4)["id"] == "902"
    assert igaudio.pick(post, 35)["id"] == "950"                           # 902 is too short for a 35-second film, so the next one that fits
    c.update(skip_words=[], search=[], trending=False)
    assert igaudio.pick(post, 4) is None
    c.update(search=["punjabi"], enabled=False)
    assert igaudio.pick(post, 4) is None and publisher.tick(at("reel-1"))["published"] == [p] and "audio_configuration" not in fake.creates[0]
    # making a post again forgets its old track
    p2 = ready("reel-2")
    igaudio.note(p2, {"id": "1"}, "refused")
    pipeline.queue_regenerate(p2)
    assert audio_of(p2) == {}


# ---- the Groq key ------------------------------------------------------------------------------
def test_the_groq_key_is_typed_once_hidden_and_kept_in_env_only(home, fake, monkeypatch):
    from myra import writer
    monkeypatch.setattr(writer, "GROQ", fake.url + "/openai/v1")
    secret = "gsk_" + "k9" * 20
    r = writer.set_key(read=lambda prompt: f"  {secret}\n")
    assert r["works"] is True and r["models_on_offer"] == 2 and secret not in json.dumps(r)
    env = home / ".env"
    assert f"GROQ_API_KEY={secret}" in env.read_text(encoding="utf-8") and oct(env.stat().st_mode)[-3:] == "600"
    assert fake.groq["calls"][-1][1] == f"Bearer {secret}" and writer.groq_state()["key"] and not writer.groq_state()["refused"]
    assert not any(secret in e["message"] for e in db.rows("SELECT message FROM events"))
    fake.groq["mode"] = "refuse"                                             # a key Groq does not accept is saved, and you are told
    assert writer.set_key(read=lambda prompt: secret)["works"] is False and writer.groq_state()["refused"]
    with pytest.raises(ValueError, match="not one key"):                     # two keys pasted together are refused before anything is saved
        writer.set_key(read=lambda prompt: secret + " gsk_other")
    assert "gsk_other" not in env.read_text(encoding="utf-8")


def test_the_instagram_token_is_typed_hidden_and_the_account_is_found_from_it(home, fake, monkeypatch):
    from myra import instagram
    for name in ("IG_USER_ID", "IG_ACCESS_TOKEN"):
        monkeypatch.delenv(name)                    # start as a new install: nothing connected
    assert instagram.key_note() == "not connected"
    token = "EAAB" + "x7" * 40
    r = instagram.set_key(read=lambda prompt: token + "\n")
    assert r["account"] == "@myraveda_" and r["IG_USER_ID"] == "17" and r["through_page"] == "Myra Veda" and token not in json.dumps(r)
    env = (home / ".env").read_text(encoding="utf-8")
    assert "IG_USER_ID=17" in env and f"IG_ACCESS_TOKEN={token}" in env and oct((home / ".env").stat().st_mode)[-3:] == "600"
    carried = [path for _, path, _ in fake.calls if token in path]                  # the token travels in a header, never in an address...
    assert len(carried) == 1 and "/debug_token?" in carried[0]                      # ...but for the one question Meta defines that way: when does it expire?
    import datetime as dt, re
    assert dt.date.fromisoformat(r["expires"]) > dt.date.today() and db.get("ig_key")["expires"] == r["expires"]
    assert re.search(r"connected; the key expires on \d{4}-\d\d-\d\d, in (59|60) days$", instagram.key_note())
    assert "make a new one now" in instagram.key_note(today=dt.date.fromisoformat(r["expires"]) - dt.timedelta(days=9))
    assert instagram.key_note(today=dt.date.fromisoformat(r["expires"]) + dt.timedelta(days=1)).startswith("the key expired on")
    fake.token_life = 3600                          # the one-hour token from the Explorer: saved, and said plainly
    assert "short-lived kind" in instagram.set_key(read=lambda prompt: token)["note"]
    fake.token_life = "refuse"                      # Meta tells only some tokens
    assert instagram.set_key(read=lambda prompt: token)["expires"] == "Meta did not say" and "Meta did not say" in instagram.key_note()
    fake.token_life = 0
    assert instagram.set_key(read=lambda prompt: token)["expires"] == "never" and "does not expire" in instagram.key_note()
    fake.token_life = 59 * 86400 + 3600
    assert not any(token in e["message"] for e in db.rows("SELECT message FROM events"))
    fake.token_kind = "user"                        # a user token: the Page with an Instagram account is found among its Pages
    assert instagram.set_key(read=lambda prompt: token)["IG_USER_ID"] == "17"
    fake.token_kind = "two"                         # two accounts behind one token: asked which, and a wrong answer saves nothing
    assert instagram.set_key(read=lambda prompt: token, choose=lambda q: "@MyraVeda_")["account"] == "@myraveda_"
    with pytest.raises(ValueError, match="Nothing was saved"):
        instagram.set_key(read=lambda prompt: "EAABother", choose=lambda q: "nobody")
    fake.token_kind = "none"
    with pytest.raises(instagram.InstagramError, match="sees the Facebook Page but no Instagram professional account"):
        instagram.set_key(read=lambda prompt: "EAABother", choose=lambda q: "")
    fake.token_kind = "empty"                       # Meta lists no Page at all, as it did for the first real token on 24 December 2026
    with pytest.raises(instagram.InstagramError, match="business_management"):
        instagram.set_key(read=lambda prompt: "EAABother", choose=lambda q: "")
    with pytest.raises(instagram.InstagramError, match="cannot publish to the account with that number"):
        instagram.set_key(read=lambda prompt: "EAABother", choose=lambda q: "404")
    assert "EAABother" not in (home / ".env").read_text(encoding="utf-8")
    asked = []
    r = instagram.set_key(read=lambda prompt: "EAABlistsnopage", choose=lambda q: asked.append(q) or " 17 ")      # ...and that token still reached the account by its number
    assert r["account"] == "@myraveda_" and r["IG_USER_ID"] == "17" and r["through_page"] == "" and "Access Token Debugger" in asked[0]
    assert "IG_ACCESS_TOKEN=EAABlistsnopage" in (home / ".env").read_text(encoding="utf-8")
    fake.token_kind = "bad"
    with pytest.raises(instagram.InstagramError, match="Invalid OAuth access token"):
        instagram.set_key(read=lambda prompt: "EAABother")
    assert "EAABother" not in (home / ".env").read_text(encoding="utf-8")


def test_kaggle_script_is_private_checksum_pinned_and_never_holds_the_token(home, monkeypatch, tmp_path):
    import base64, json, os
    from myra import kaggle
    monkeypatch.setenv("KAGGLE_USERNAME", "someone")
    monkeypatch.setenv("KAGGLE_API_TOKEN", "KGAT_secret_value_for_test")
    ref = tmp_path / "face.png"
    ref.write_bytes(b"png-bytes")
    d = kaggle.build(kaggle.jobs_from(["a cafe in Dubai"], motion=3), [ref])
    meta = json.loads((d / "kernel-metadata.json").read_text())
    assert meta["is_private"] and meta["enable_gpu"] and meta["id"] == "someone/myra-veda-generate"
    code = (d / "run_myra.py").read_text()
    assert "KGAT_secret_value_for_test" not in code and "KAGGLE" not in code
    import re
    payload = json.loads(base64.b64decode(re.search(r'b64decode\("([^"]+)"\)', code).group(1)))
    assert [j["kind"] for j in payload["jobs"]] == ["image", "motion"]
    assert all(f["sha256"] and f["bytes"] for s in payload["models"].values() for f in s["files"])
    assert payload["comfy"]["commit"].startswith("908b255d")
    compile(code, "run_myra.py", "exec")


def test_kaggle_check_says_what_is_missing(home, monkeypatch):
    from myra import kaggle
    monkeypatch.setattr(kaggle, "tool", lambda: None)
    monkeypatch.setattr(kaggle, "token_present", lambda: False)
    c = kaggle.check()
    assert not c["ready"] and len(c["problems"]) == 2


def test_kaggle_cast_makes_twelve_faces_without_references(home, monkeypatch):
    import json, base64, re
    from myra import kaggle
    monkeypatch.setenv("KAGGLE_USERNAME", "someone")
    monkeypatch.setenv("KAGGLE_API_TOKEN", "x")
    monkeypatch.setattr(kaggle, "tool", lambda: "/bin/true")
    seen = {}
    monkeypatch.setattr(kaggle, "_run", lambda args, timeout=300: seen.setdefault("args", args) and "ok")
    r = kaggle.cast()
    assert r["started"] and seen["args"][:2] == ["kernels", "push"]
    code = (kaggle.workdir() / "run_myra.py").read_text()
    payload = json.loads(base64.b64decode(re.search(r'b64decode\("([^"]+)"\)', code).group(1)))
    assert [j["id"] for j in payload["jobs"]][:2] == ["candidate_2101", "candidate_2102"] and len(payload["jobs"]) == 12
    assert payload["refs"] == {} and not any(k.startswith("ref") for g in payload["jobs"] for k in g["graph"])
