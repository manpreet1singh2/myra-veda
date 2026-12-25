"""Each test gets its own copy of the repo's data, its own database and no real network."""
import json
import re
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def home(tmp_path, monkeypatch):
    for d in ("config", "content", "destinations", "fashion", "rss", "database", "generation", "brand", "dashboard"):
        shutil.copytree(REPO / d, tmp_path / d)
    (tmp_path / "identity/candidates").mkdir(parents=True)
    (tmp_path / "identity/identity_test_results").mkdir()
    prof = json.loads((REPO / "identity/identity_profile.json").read_text(encoding="utf-8"))
    prof.update(status="unlocked", references={}, thresholds={}, lora=None)      # tests start before Myra exists
    (tmp_path / "identity/identity_profile.json").write_text(json.dumps(prof), encoding="utf-8")
    (tmp_path / "models").mkdir()
    for f in (REPO / "models").glob("*"):
        (tmp_path / "models" / f.name).symlink_to(f)
    (tmp_path / "config/local.yaml").unlink(missing_ok=True)          # this computer's own choices must not steer the tests
    shutil.copy(REPO / ".env.example", tmp_path / ".env.example")
    from myra import db, settings
    monkeypatch.setattr(settings, "ROOT", tmp_path)
    for k in ("IG_USER_ID", "IG_ACCESS_TOKEN", "YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN", "DASHBOARD_TOKEN", "PUBLIC_MEDIA_BASE_URL", "PUBLIC_MEDIA_REPO", "GROQ_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    from myra import identity, world
    for cache in (settings.load, world._universe, world._dests, identity._gallery):
        cache.cache_clear()
    db.init()
    yield tmp_path
    for cache in (settings.load, world._universe, world._dests, identity._gallery):
        cache.cache_clear()


class Fake:
    """A stand-in for Meta and Google that can lose connections on purpose."""

    def __init__(self):
        self.containers, self.live, self.yt, self.calls, self.fail_publish, self.drop_after_publish, self.creates = {}, [], {}, [], 0, 0, []
        self.groq = {"mode": "ok", "answer": '{"text": "A quiet line."}', "calls": []}      # also stands in for Groq and a local Ollama
        self.token_kind = "page"            # what a pasted Instagram token turns out to be: page | user | two | none | empty | bad
        self.token_life = 59 * 86400 + 3600  # what Meta says about the token's end: seconds from now | 0 (it never expires) | "refuse" (Meta will not say)
        # Instagram's audio library: tracks by search words ("" = trending). mode: ok | down | refuse (at creation) | breaks (in processing) | dropped (published without it)
        self.audio = {"mode": "ok", "calls": [], "tracks": {
            "punjabi": [{"audio_id": "901", "title": "Pind Di Hawa", "display_artist": "Studio Beats", "duration_in_ms": 42000, "audio_type": "music"},
                        {"audio_id": "902", "title": "Dhol Nights", "display_artist": "North Sound", "duration_in_ms": 30000, "audio_type": "music"}],
            "": [{"audio_id": "950", "title": "Morning Light", "display_artist": "Open Road", "duration_in_ms": 60000, "audio_type": "music"}]}}
        # a ComfyUI. mode: ok | error (the job fails inside ComfyUI) | slow (never finishes) | refuse (a model file is missing)
        self.comfy = {"mode": "ok", "files": {}, "prompts": {}, "out": {}, "posts": [], "version": "0.50.0", "lacks": set(), "models": None}
        fake = self

        class H(BaseHTTPRequestHandler):
            def reply(self, code, obj, **hd):
                b = json.dumps(obj).encode()
                self.send_response(code)
                for k, v in hd.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def go(self):
                from urllib.parse import parse_qsl, urlparse
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                u = urlparse(self.path)
                fake.calls.append((self.command, self.path, dict(self.headers)))
                p = u.path
                if p.startswith("/openai/v1/"):
                    fake.groq["calls"].append((p, self.headers.get("Authorization"), body.decode()))
                    if fake.groq["mode"] == "limit":
                        return self.reply(429, {"error": {"message": "Rate limit reached"}}, **{"retry-after": "1800"})
                    if fake.groq["mode"] == "refuse":
                        return self.reply(401, {"error": {"message": "Invalid API Key"}})
                    if p.endswith("/models"):
                        return self.reply(200, {"data": [{"id": "whisper-large-v3", "active": True}, {"id": "openai/gpt-oss-20b", "active": True}]})
                    return self.reply(200, {"choices": [{"message": {"content": fake.groq["answer"]}}]})
                if p == "/api/generate":
                    return self.reply(200, {"response": '{"text": "The local model keeps it short."}'})
                if p.startswith("/api/"):
                    return fake.comfyui(self, p[4:], u, body)
                if p.endswith("/debug_token"):
                    if fake.token_life == "refuse":
                        return self.reply(400, {"error": {"code": 100, "message": "You must provide an app access token, or a user access token that is an owner or developer of the app"}})
                    import time as _time
                    return self.reply(200, {"data": {"is_valid": True, "type": "USER", "expires_at": int(_time.time()) + fake.token_life if fake.token_life else 0}})
                if p.endswith("/17") and "username" in u.query:
                    if fake.token_kind == "bad":
                        return self.reply(400, {"error": {"code": 190, "message": "Invalid OAuth access token"}})
                    return self.reply(200, {"id": "17", "username": "myraveda_", "name": "Myra Veda", "media_count": 0})
                if p.endswith("/me") or p.endswith("/me/accounts"):
                    page = {"name": "Myra Veda", "instagram_business_account": {"id": "17", "username": "myraveda_"}}
                    kind = fake.token_kind
                    if kind == "bad":
                        return self.reply(400, {"error": {"code": 190, "message": "Invalid OAuth access token"}})
                    if p.endswith("/me"):
                        return self.reply(200, page) if kind == "page" else self.reply(400, {"error": {"code": 100, "message": "Tried accessing nonexisting field (instagram_business_account) on node type (User)"}})
                    return self.reply(200, {"data": {"user": [page, {"name": "A page with no Instagram"}], "two": [page, {"name": "Other", "instagram_business_account": {"id": "99", "username": "someone_else"}}],
                                                     "none": [{"name": "A page with no Instagram"}], "empty": []}[kind]})
                if p.endswith("/ig_audio"):
                    q = dict(parse_qsl(u.query))
                    fake.audio["calls"].append(q)
                    if fake.audio["mode"] == "down":
                        return self.reply(400, {"error": {"code": 10, "message": "Application does not have permission for this action"}})
                    return self.reply(200, {"audio": fake.audio["tracks"].get(q.get("search_query", ""), [])})
                if "media_audio_type" in u.query:
                    c = fake.containers.get(p.rsplit("/", 1)[1][1:], {})
                    return self.reply(200, {"media_audio_type": "MUSIC" if c.get("audio_configuration") and fake.audio["mode"] != "dropped" else "ORIGINAL_SOUND"})
                if p.startswith("/gone/"):
                    return self.reply(404, {})
                if "/ig-api-upload/" in p:
                    c = p.rsplit("/", 1)[1]
                    fake.containers[c].update(bytes=len(body), status="ERROR" if fake.audio["mode"] == "breaks" and fake.containers[c].get("audio_configuration") else "FINISHED")
                    return self.reply(200, {"success": True})
                if p.endswith("/content_publishing_limit"):
                    return self.reply(200, {"data": [{"quota_usage": len(fake.live), "config": {"quota_total": 100}}]})
                if p.endswith("/media") and self.command == "GET":
                    return self.reply(200, {"data": [{"id": "m" + c, "caption": fake.containers[c].get("caption"), "permalink": f"https://www.instagram.com/reel/{c}/"} for c in fake.live]})
                if p.endswith("/media") and self.command == "POST":
                    d = dict(parse_qsl(body.decode()))
                    if d.get("audio_configuration") and fake.audio["mode"] == "refuse":
                        return self.reply(400, {"error": {"code": 100, "message": "Invalid parameter", "error_user_msg": "This audio cannot be used"}})
                    c = f"c{len(fake.containers) + 1}"
                    fake.creates.append(d)
                    fake.containers[c] = {"status": "IN_PROGRESS" if d.get("upload_type") else "FINISHED", **d}
                    return self.reply(200, {"id": c})
                if p.endswith("/media_publish"):
                    c = dict(parse_qsl(body.decode()))["creation_id"]
                    if fake.fail_publish:
                        fake.fail_publish -= 1
                        return self.reply(500, {"error": {"code": 2, "message": "temporary", "is_transient": True}})
                    if fake.containers[c]["status"] == "PUBLISHED":
                        return self.reply(400, {"error": {"code": 9007, "message": "already published"}})
                    fake.containers[c]["status"] = "PUBLISHED"
                    fake.live.append(c)
                    if fake.drop_after_publish:
                        fake.drop_after_publish -= 1
                        self.close_connection = True
                        self.connection.close()
                        return
                    return self.reply(200, {"id": "m" + c})
                if p == "/token":
                    return self.reply(200, {"access_token": "yt-access"})
                if p == "/upload" and self.command == "POST":
                    fake.yt = {"meta": json.loads(body), "size": int(self.headers["X-Upload-Content-Length"]), "got": b"", "done": 0}
                    return self.reply(200, {}, Location=f"http://127.0.0.1:{self.server.server_port}/session/1")
                if p == "/session/1":
                    if self.headers["Content-Range"].startswith("bytes */"):
                        if fake.yt["done"]:
                            return self.reply(200, {"id": "vid1"})
                        return self.reply(308, {}, **({"Range": f"bytes=0-{len(fake.yt['got']) - 1}"} if fake.yt["got"] else {}))
                    fake.yt["got"] += body
                    if len(fake.yt["got"]) == fake.yt["size"]:
                        fake.yt["done"] += 1
                        return self.reply(200, {"id": "vid1"})
                    return self.reply(500, {"error": {"message": "short"}})
                m = re.search(r"/(c\d+)$", p)
                if m:
                    return self.reply(200, {"status_code": fake.containers[m[1]]["status"]})
                return self.reply(200, {"permalink": "https://www.instagram.com/reel/test/"})

            do_GET = do_POST = do_PUT = go

            def log_message(self, *a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


def _comfyui(self, h, p, u, body):
    """Just enough of ComfyUI's API: files go in, a graph is queued, and a picture or a short film comes back."""
    import subprocess
    import tempfile
    from urllib.parse import parse_qsl
    c = self.comfy
    c["posts"].append(p)
    if p == "/system_stats":
        return h.reply(200, {"system": {"comfyui_version": c["version"]}})
    if p == "/object_info":
        from myra import comfy
        return h.reply(200, {n: {} for n in (comfy.needed_nodes("photos") | comfy.needed_nodes("motion")) - c["lacks"]})
    if p.startswith("/models/"):
        from myra import comfy
        every = [f["name"] for s in comfy.models().values() for f in s["files"] if f["folder"] == p.rsplit("/", 1)[1]]
        return h.reply(200, every if c["models"] is None else [n for n in every if n in c["models"]])
    if p == "/upload/image":
        edge = b"--" + h.headers["Content-Type"].split("boundary=")[1].encode()
        for part in body.split(edge):
            head, _, data = part.partition(b"\r\n\r\n")
            found = re.search(rb'filename="([^"]+)"', head)
            if found:
                name = found[1].decode()
                c["files"][name] = data[:-2]
        return h.reply(200, {"name": name, "subfolder": "", "type": "input"})
    if p == "/prompt":
        g = json.loads(body)["prompt"]
        if c["mode"] == "refuse":
            return h.reply(400, {"error": {"type": "prompt_outputs_failed_validation", "message": "Prompt outputs failed validation"},
                                 "node_errors": {"unet": {"class_type": "UNETLoader", "errors": [{"type": "value_not_in_list", "message": "Value not in list", "details": "unet_name: 'wan2.2_ti2v_5B_fp16.safetensors' not in []"}]}}})
        pid = f"p{len(c['prompts']) + 1}"
        c["prompts"][pid] = g
        pics = [c["files"][n["inputs"]["image"]] for n in g.values() if n["class_type"] == "LoadImage"]
        if any(n["class_type"] == "SaveVideo" for n in g.values()):
            with tempfile.TemporaryDirectory() as d:
                Path(d, "in.png").write_bytes(pics[0])
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", f"{d}/in.png", "-t", "1", "-r", "24", "-vf", "scale=704:1280:force_original_aspect_ratio=increase,crop=704:1280",
                                "-pix_fmt", "yuv420p", f"{d}/out.mp4"], check=True)
                c["out"][pid] = ("mp4", Path(d, "out.mp4").read_bytes())
        else:
            c["out"][pid] = ("png", pics[0] if pics else c.get("blank") or b"")
        return h.reply(200, {"prompt_id": pid, "number": len(c["prompts"]), "node_errors": {}})
    if p.startswith("/history/"):
        pid = p.rsplit("/", 1)[1]
        if c["mode"] == "slow":
            return h.reply(200, {})
        if c["mode"] == "error":
            return h.reply(200, {pid: {"status": {"status_str": "error", "completed": False, "messages": [["execution_error", {"node_type": "KSampler", "exception_message": "MPS backend out of memory"}]]}, "outputs": {}}})
        kind = c["out"][pid][0]
        out = {"images": [{"filename": f"{pid}.{kind}", "subfolder": "myra", "type": "output"}], **({"animated": [True]} if kind == "mp4" else {})}
        return h.reply(200, {pid: {"status": {"status_str": "success", "completed": True, "messages": []}, "outputs": {"save": out}}})
    if p == "/view":
        b = c["out"][dict(parse_qsl(u.query))["filename"].split(".")[0]][1]
        h.send_response(200)
        h.send_header("Content-Length", str(len(b)))
        h.end_headers()
        return h.wfile.write(b)
    return h.reply(200, {})          # /interrupt, /queue, /free


Fake.comfyui = _comfyui


@pytest.fixture
def fake(monkeypatch):
    f = Fake()
    from myra import instagram, youtube
    monkeypatch.setattr(instagram, "GRAPH", f.url)
    monkeypatch.setattr(instagram, "RUPLOAD", f.url)
    monkeypatch.setattr(youtube, "TOKEN", f.url + "/token")
    monkeypatch.setattr(youtube, "UPLOAD", f.url + "/upload")
    monkeypatch.setenv("IG_USER_ID", "17")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "secret-ig-token")
    monkeypatch.setenv("YT_REFRESH_TOKEN", "secret-yt-token")
    yield f
    f.srv.shutdown()
