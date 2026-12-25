"""ComfyUI as the studio's local engine.

./setup_comfyui.sh installs it from https://github.com/Comfy-Org/ComfyUI into ./comfyui with its own Python environment.
The studio starts it when a job needs it. It listens on this computer only, with its paid partner nodes switched off
(--offline) and no custom nodes loaded, so it cannot spend money and runs nothing but ComfyUI's own code."""
import atexit
import hashlib
import json
import os
import shutil
import signal
import subprocess
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

import requests

from . import db, guard, settings

TESTED = "0.50.0"            # the release the graphs in generation/ were validated against (docs/TEST_RESULTS.md)
FLAGS = ["--offline", "--disable-all-custom-nodes", "--disable-product-tips"]
GRAPHS = {"photos": "flux2_klein_image.api.json", "motion": "wan22_ti2v_5b.api.json"}
EXTRA_NODES = {"photos": ["LoadImage", "ImageScaleToTotalPixels", "VAEEncode", "ReferenceLatent"], "motion": []}
_child = None


class BackendError(RuntimeError):
    pass


def conf() -> dict: return settings.cfg()["comfyui"]
def url() -> str: return conf()["url"].rstrip("/")
def home() -> Path: return settings.path(conf().get("dir", "comfyui"))
def python() -> Path: return settings.path(".venv-comfy/bin/python")
def installed() -> bool: return (home() / "main.py").exists() and python().exists()
def local() -> bool: return urlparse(url()).hostname in ("127.0.0.1", "localhost")


def _explain(r) -> str:
    """ComfyUI's refusals, in a sentence a person can act on."""
    try:
        j = r.json()
    except ValueError:
        return f"ComfyUI answered {r.status_code}: {r.text[:300]}"
    why = []
    for node in (j.get("node_errors") or {}).values():
        for e in node.get("errors", []):
            d = e.get("details", "")
            if e.get("type") == "value_not_in_list" and "_name:" in d:
                why.append(f"the model file {d.split(':', 1)[1].split(' not in ')[0].strip()} is not in ComfyUI's models folder. Run: python -m myra comfy check")
            else:
                why.append(f"{node.get('class_type')}: {e.get('message')} ({d})"[:240])
    msg = (j.get("error") or {}).get("message") if isinstance(j.get("error"), dict) else j.get("error")
    return "ComfyUI refused the job: " + ("; ".join(dict.fromkeys(why)) or str(msg or r.text[:300]))


def api(path, method="GET", **kw):
    try:
        r = guard.request(method, f"{url()}/api{path}", **kw)
    except requests.ConnectionError:
        raise BackendError(f"ComfyUI is not answering at {url()}. " + ("./start.sh starts it; its log is var/comfyui.log" if installed() else "Install it with ./setup_comfyui.sh"))
    if r.status_code >= 400:
        raise BackendError(_explain(r))
    return r


def version(timeout=4):
    """The running server's version, or None when nothing answers."""
    try:
        r = guard.request("GET", url() + "/api/system_stats", timeout=timeout, quiet=True)
        return r.json()["system"].get("comfyui_version") or "unknown" if r.status_code == 200 else None
    except (requests.RequestException, ValueError, KeyError, guard.CostGuardError):
        return None


# ---- starting and stopping -------------------------------------------------------------------
def command() -> list:
    port = urlparse(url()).port or 8188
    return [str(python()), "main.py", "--listen", "127.0.0.1", "--port", str(port), *FLAGS, *map(str, conf().get("extra_args") or [])]


def _tail(n=6) -> str:
    f = settings.var("comfyui.log")
    return " | ".join(f.read_text(encoding="utf-8", errors="replace").splitlines()[-n:]) if f.exists() else "no log"


def start(wait=None):
    """Make sure ComfyUI answers. Starts the installed copy if nothing does. Returns its version."""
    global _child
    v = version()
    if v:
        return v
    if not local():
        guard.check(url() + "/api/system_stats", quiet=True)          # says so plainly if that address is not on the approved list
        raise BackendError(f"ComfyUI at {url()} is not answering. It is not on this computer, so the studio cannot start it")
    if not installed():
        raise BackendError("ComfyUI is not installed here. Run ./setup_comfyui.sh")
    if not conf().get("autostart", True):
        raise BackendError(f"ComfyUI is not running at {url()} and comfyui.autostart is off")
    quiet = {**os.environ, "HF_HUB_DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1", "COMFYUI_DISABLE_PRODUCT_TIPS": "1"}
    with open(settings.var("comfyui.log"), "ab") as log:
        _child = subprocess.Popen(command(), cwd=home(), stdout=log, stderr=subprocess.STDOUT, env=quiet, start_new_session=True)
    settings.var("comfyui.pid").write_text(str(_child.pid), encoding="utf-8")
    end = time.time() + (wait or conf().get("start_seconds", 300))
    while time.time() < end:
        if _child.poll() is not None:
            raise BackendError("ComfyUI stopped while starting. var/comfyui.log ends: " + _tail())
        v = version(2)
        if v:
            db.log("info", "comfyui", f"ComfyUI {v} started. This computer only, paid nodes off, no custom nodes")
            return v
        time.sleep(1.5)
    stop()
    raise BackendError("ComfyUI did not answer in time. var/comfyui.log ends: " + _tail())


def _ours(pid) -> bool:
    try:
        cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "main.py" in cmd and FLAGS[1] in cmd


def stop_with_studio():
    """The dashboard calls this once: when the studio stops, the ComfyUI it started stops too."""
    atexit.register(stop)


def stop() -> bool:
    """Stop the ComfyUI this studio started. One you started yourself in another window is left alone."""
    global _child
    f = settings.var("comfyui.pid")
    pid = _child.pid if _child and _child.poll() is None else None
    if pid is None and f.exists():
        try:
            old = int(f.read_text(encoding="utf-8").strip())
            pid = old if _ours(old) else None
        except ValueError:
            pass
    f.unlink(missing_ok=True)
    if not pid:
        return False
    try:
        os.kill(pid, signal.SIGTERM)
        for _ in range(40):
            if (_child.poll() is not None) if _child and _child.pid == pid else not _ours(pid):
                break
            time.sleep(.5)
        else:
            os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    _child = None
    return True


# ---- jobs ------------------------------------------------------------------------------------
def upload(file) -> str:
    start()
    with open(file, "rb") as f:
        j = api("/upload/image", "POST", files={"image": (f"myra_{uuid.uuid4().hex[:10]}{Path(file).suffix}", f)}, data={"overwrite": "true"}).json()
    return f"{j['subfolder']}/{j['name']}" if j.get("subfolder") else j["name"]


def _why(h) -> str:
    for kind, m in h.get("status", {}).get("messages", []):
        if kind == "execution_error":
            return f"{m.get('node_type')}: {str(m.get('exception_message', '')).strip()[:400]}"
        if kind == "execution_interrupted":
            return "the job was interrupted"
    return json.dumps(h.get("status"))[-400:]


def cancel(pid):
    for path, body in (("/interrupt", {"prompt_id": pid}), ("/queue", {"delete": [pid]})):
        try:
            api(path, "POST", json=body, timeout=15)
        except (BackendError, requests.RequestException):
            pass


def run(graph: dict, out, minutes=None):
    """Queue a graph, wait for it, and save its first output file to `out`. A job that overruns is cancelled, not left running."""
    start()
    pid = api("/prompt", "POST", json={"prompt": graph, "client_id": uuid.uuid4().hex}).json()["prompt_id"]
    minutes = minutes or conf().get("timeout_minutes", 120)
    t0 = time.time()
    while time.time() - t0 < minutes * 60:
        h = api(f"/history/{pid}", quiet=True).json().get(pid)
        if h:
            if h.get("status", {}).get("status_str") == "error":
                raise BackendError("ComfyUI could not finish the job. " + _why(h))
            for node in h.get("outputs", {}).values():
                for group in node.values():
                    for f in group if isinstance(group, list) else []:
                        if isinstance(f, dict) and f.get("filename") and f.get("type") == "output":
                            q = {"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": "output"}
                            Path(out).write_bytes(api("/view", params=q, timeout=600).content)
                            return round((time.time() - t0) / 60, 2)
            if h.get("status", {}).get("completed"):
                raise BackendError("ComfyUI finished without an output file")
        time.sleep(1 if time.time() - t0 < 20 else 3)
    cancel(pid)
    raise BackendError(f"ComfyUI did not finish within {minutes:g} minutes, so the job was cancelled")


def free():
    """Ask ComfyUI to let go of its models, so another program can use the memory."""
    try:
        api("/free", "POST", json={"unload_models": True, "free_memory": True}, timeout=15)
    except (BackendError, requests.RequestException):
        pass


# ---- model files -----------------------------------------------------------------------------
def models() -> dict:
    return settings.load("generation/comfyui_models.yaml")


def _place(f) -> Path:
    return home() / "models" / f["folder"] / f["name"]


def _sha256(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for block in iter(lambda: fh.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def problem(f, deep=True) -> str:
    """'' when the file is in place and is the one on record. The slow checksum runs once per file and is remembered."""
    p = _place(f)
    if not p.exists():
        return "missing"
    st = p.stat()
    if st.st_size != f["bytes"]:
        return f"is {st.st_size:,} bytes, not {f['bytes']:,}: an unfinished download or a different file"
    if not deep:
        return ""
    seen = db.get("comfy_sums") or {}
    key, stamp = str(p), [st.st_size, st.st_mtime_ns]
    if seen.get(key, {}).get("stamp") != stamp:
        seen[key] = {"stamp": stamp, "sha256": _sha256(p)}
        db.put("comfy_sums", seen)
    return "" if seen[key]["sha256"] == f["sha256"] else "does not match the checksum on record (compare it with the SHA256 on its Hugging Face page)"


def listed(folder) -> set:
    """What a running ComfyUI sees in one models folder. Used when it was not installed by ./setup_comfyui.sh."""
    try:
        return set(api(f"/models/{folder}", timeout=20).json())
    except (BackendError, requests.RequestException, ValueError):
        return set()


def state(which, deep=False) -> dict:
    s = models()[which]
    if installed() or not version():
        bad = {f["name"]: problem(f, deep) for f in s["files"]}
    else:
        bad = {f["name"]: "" if f["name"] in listed(f["folder"]) else "missing" for f in s["files"]}       # someone else's ComfyUI: seen by name only
    bad = {k: v for k, v in bad.items() if v}
    return {"what": s["what"], "licence": s["licence"], "gb": round(sum(f["bytes"] for f in s["files"]) / 1e9, 1), "ready": not bad, "problems": bad}


def suits(which) -> str:
    """'' when this computer can reasonably run the set; otherwise why not."""
    from . import audit
    hw = audit.hardware()
    if hw["vram_gb"] >= 8:
        return ""
    if hw["apple"]:
        if which == "photos":
            return "" if hw["memory_gb"] >= 23 else "needs about 24 GB of memory with ComfyUI on a Mac; mflux makes the same photos in 16 GB"
        return "" if hw["memory_gb"] >= 23 else f"needs 24 GB of memory or more; this Mac has {hw['memory_gb']:.0f} GB"
    return "needs an NVIDIA GPU with 8 GB or more, or an Apple Silicon Mac"


def fetch(which, force=False, ask=input) -> dict:
    """Download one model set with Hugging Face's own tool, after showing its licence and size and checking this computer."""
    if not installed():
        raise BackendError("Install ComfyUI first: ./setup_comfyui.sh")
    s = models()[which]
    todo = [f for f in s["files"] if problem(f, deep=False)]
    if not todo:
        return {"set": which, "downloaded": [], **state(which, deep=True)}
    why = suits(which)
    if why and not force:
        raise BackendError(f"Not downloading the {which} models: {why}. Add --force to download them anyway")
    need, free_b = sum(f["bytes"] for f in todo), shutil.disk_usage(home()).free
    if need + 5e9 > free_b:
        raise BackendError(f"The {which} models need {need / 1e9:.1f} GB and 5 GB to spare; this disk has {free_b / 1e9:.1f} GB free")
    print(f"\n{s['what']}\nLicence: {s['licence']}. Needs: {s['needs']}.\nTo download: {need / 1e9:.1f} GB in {len(todo)} files, from huggingface.co (free, no account):")
    for f in todo:
        print(f"  {f['name']}  {f['bytes'] / 1e9:.2f} GB  from {f['repo']}")
    if not force and ask("Download now? [y/N] ").strip().lower() not in ("y", "yes"):
        return {"set": which, "downloaded": [], "note": "Nothing downloaded"}
    hf = python().parent / "hf"
    if not hf.exists():
        raise BackendError("The download tool is missing from .venv-comfy. Run ./setup_comfyui.sh again")
    quiet = {**os.environ, "HF_HUB_DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1"}
    tmp, done = home() / "models" / ".incoming", []
    for f in todo:
        db.run("INSERT INTO calls(host,method,allowed) VALUES('huggingface.co','DOWNLOAD',1)")
        if subprocess.run([str(hf), "download", f["repo"], f["path"], "--local-dir", str(tmp)], env=quiet).returncode:
            raise BackendError(f"The download of {f['name']} stopped. Run the same command again; it continues where it left off")
        _place(f).parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(tmp / f["path"]), str(_place(f)))
        print(f"  checking {f['name']} against its checksum ...")
        bad = problem(f)
        if bad:
            raise BackendError(f"{f['name']} {bad}. It was left in place but is not trusted; delete it to download it again")
        done.append(f["name"])
    shutil.rmtree(tmp, ignore_errors=True)
    db.log("info", "comfyui", f"Downloaded and verified the {which} models: {', '.join(done)}")
    return {"set": which, "downloaded": done, **state(which)}


# ---- checks and switching --------------------------------------------------------------------
def needed_nodes(which) -> set:
    g = json.loads(settings.path("generation", GRAPHS[which]).read_text(encoding="utf-8"))
    return {n["class_type"] for n in g.values()} | set(EXTRA_NODES[which])


def check(deep=True) -> dict:
    """Everything `python -m myra comfy check` reports. Read-only, apart from remembering checksums."""
    v = version()
    out = {"installed_here": installed(), "folder": str(home()) if installed() else None, "running": bool(v), "version": v, "validated_with": TESTED,
           "this_computer_only": local(), "paid_nodes": "off (--offline)" if installed() else "not controlled by the studio: you started this server yourself",
           "photos": state("photos", deep), "motion": state("motion", deep),
           "in_use": {"photos": settings.cfg()["image"]["backend"] == "comfyui", "motion": settings.cfg()["video"]["backend"] == "wan"}}
    if v:
        have = set(api("/object_info", timeout=120).json())
        for which in GRAPHS:
            lost = sorted(needed_nodes(which) - have)
            if lost:
                out[which]["ready"] = False
                out[which]["problems"]["nodes"] = "this ComfyUI lacks: " + ", ".join(lost)
        if v != TESTED:
            out["note"] = f"This is ComfyUI {v}; the graphs were validated with {TESTED}. They usually keep working, but run one test post first."
    return out


def use(what: str) -> dict:
    """photos | motion | both | none. Switches only what is ready, and says why not otherwise."""
    want = {"photos": ["photos"], "motion": ["motion"], "both": ["photos", "motion"], "none": []}[what]
    if not want:
        base = settings.shared()
        settings.set_local({"image": {"backend": base["image"]["backend"]}, "video": {"backend": base["video"]["backend"]}})
        return {"photos": settings.cfg()["image"]["backend"], "motion": settings.cfg()["video"]["backend"], "note": "Back to the choices in config/settings.yaml"}
    def ready(which, st):
        if not st["ready"]:
            raise BackendError(f"ComfyUI is not ready for {which}: " + "; ".join(f"{k} {v}" for k, v in st["problems"].items()) + f". Run: python -m myra comfy fetch {which}")
    for which in want:
        ready(which, state(which))          # the files first: no need to start ComfyUI to learn that one is missing
    start()
    c = check()
    for which in want:
        ready(which, c[which])
    if "photos" in want:
        settings.set_local({"image": {"backend": "comfyui"}})
    if "motion" in want:
        settings.set_local({"video": {"backend": "wan"}})
    db.log("info", "comfyui", f"ComfyUI now makes: {' and '.join(want)}")
    return {"photos": settings.cfg()["image"]["backend"], "motion": settings.cfg()["video"]["backend"], "saved_in": settings.LOCAL}
