"""Make photos and moving shots on Kaggle's free GPU, from this computer.

`python -m myra kaggle push` builds a PRIVATE Kaggle script from the pinned ComfyUI, the checksum-pinned model files in
generation/comfyui_models.yaml and the prompts you give it, and starts it with Kaggle's own command line tool.
`python -m myra kaggle pull` brings the finished files into var/kaggle_in/. Nothing there is a post yet: look at it,
check the face with `python -m myra identity check <file>`, and only then use it.

Cost: Kaggle's free tier needs no card. GPU time is limited per week (Kaggle shows it on your account page); a job that
runs out of it simply stops. The token never leaves this computer: Kaggle's tool reads it from ~/.kaggle/access_token
or KAGGLE_API_TOKEN, and this module never reads or prints it.
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

from . import backends, comfy, db, settings

SLUG = "myra-veda-generate"
SIZE_LIMIT = 40 * 1024 * 1024        # the script file carries the face references; Kaggle accepts far more, this keeps it sane


class KaggleError(RuntimeError):
    pass


def tool():
    return shutil.which("kaggle") or (str(Path(sys.executable).parent / "kaggle") if (Path(sys.executable).parent / "kaggle").exists() else None)


def token_present() -> bool:
    return bool(os.environ.get("KAGGLE_API_TOKEN") or (Path.home() / ".kaggle/access_token").exists() or (Path.home() / ".kaggle/kaggle.json").exists())


def workdir() -> Path:
    return settings.var("kaggle")


def inbox() -> Path:
    return settings.var("kaggle_in")


def check() -> dict:
    problems = []
    if not tool():
        problems.append("Kaggle's tool is not installed: .venv/bin/pip install kaggle")
    if not token_present():
        problems.append("No Kaggle token on this computer: put it in ~/.kaggle/access_token (chmod 600) yourself; never paste it into a chat")
    return {"ready": not problems, "problems": problems, "kernel": SLUG, "cost": "free tier only, no card; weekly GPU time is limited by Kaggle"}


def _run(args, timeout=300) -> str:
    exe = tool()
    if not exe:
        raise KaggleError("Kaggle's tool is not installed: .venv/bin/pip install kaggle")
    r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout)
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode:
        raise KaggleError("Kaggle said: " + out.strip()[-500:])
    return out


def jobs_from(prompts, motion=0.0, seconds=3.0) -> list:
    """A photo job per prompt. With motion > 0 every photo is also turned into a moving shot of that many seconds."""
    if not prompts:
        raise KaggleError("Give at least one --prompt")
    cfg = settings.cfg()["image"]
    out = []
    for i, text in enumerate(prompts):
        seed = (abs(hash(text)) % 10**6 + i) % 2**31
        out.append({"id": f"photo{i + 1}", "kind": "image", "seed": seed, "prompt": text, "width": cfg["width"], "height": cfg["height"]})
        if motion:
            out.append({"id": f"video{i + 1}", "kind": "motion", "from": f"photo{i + 1}", "seed": seed, "prompt": text, "seconds": float(motion)})
    return out


def _small(i, path):
    """A reference picture as a high-quality JPEG: Kaggle refuses very large scripts, and the picture travels inside the script."""
    import io
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    im.thumbnail((1024, 1280))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=92)
    return f"ref{i}_{Path(path).stem}.jpg", buf.getvalue()


def face_closeup(master) -> Path:
    """A tight head-and-shoulders crop of the master, so the generator sees the face large (in a full-length picture the face is small and gets lost)."""
    import cv2
    from . import identity
    img = identity.read(Path(master))
    f = identity.faces(img)
    if len(f) != 1:
        raise KaggleError("Could not find exactly one face in the master picture to crop")
    x, y, w, h = f[0]["box"]
    cx, cy, side = x + w / 2, y + h / 2, max(w, h) * 2.4
    H, W = img.shape[:2]
    x0, y0 = int(max(0, cx - side / 2)), int(max(0, cy - side / 2))
    x1, y1 = int(min(W, cx + side / 2)), int(min(H, cy + side / 2))
    out = settings.path("var") / "master_closeup.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), img[y0:y1, x0:x1])
    return out


def build(jobs: list, refs: list) -> Path:
    """Writes var/kaggle/: the script and its metadata. Everything in it is private to the Kaggle account that pushes it."""
    d = workdir()
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    names, files = [], {}
    for i, r in enumerate(refs):
        n, data = _small(i, r)
        names.append(n)
        files[n] = base64.b64encode(data).decode()
    plan = []
    for j in jobs:
        j = dict(j)
        if j["kind"] == "image":
            j["graph"] = backends.comfy_image_graph(j["prompt"], j["seed"], names, j["width"], j["height"])
        else:
            j["graph"] = backends.comfy_motion_graph("@" + j["from"], j["prompt"], j["seed"], j["seconds"])
            if j.get("size"):                       # a smaller, quicker shot for Kaggle's 16 GB cards
                j["graph"]["latent"]["inputs"].update(width=j["size"][0], height=j["size"][1])
            if j.get("steps"):
                j["graph"]["sampler"]["inputs"]["steps"] = j["steps"]
        plan.append(j)
    models = comfy.models()
    need = {"photos": any(j["kind"] == "image" for j in plan), "motion": any(j["kind"] == "motion" for j in plan)}
    payload = {"jobs": plan, "refs": files, "models": {k: v for k, v in models.items() if need[k]},
               "comfy": {"repo": "https://github.com/Comfy-Org/ComfyUI.git", "tag": "v0.50.0", "commit": "908b255d84823bcd8449ce149bdd1ef3706a6490"}}
    text = json.dumps(payload)
    code = TEMPLATE.replace("__PAYLOAD__", base64.b64encode(zlib.compress(text.encode(), 9)).decode())
    if len(code) > SIZE_LIMIT:
        raise KaggleError("The face references make the script too large; use fewer or smaller reference images")
    (d / "run_myra.py").write_text(code, encoding="utf-8")
    (d / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{_user()}/{SLUG}", "title": SLUG, "code_file": "run_myra.py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": True, "enable_internet": True, "dataset_sources": [], "competition_sources": [], "kernel_sources": [],
    }, indent=2), encoding="utf-8")
    return d


def _user() -> str:
    u = settings.secret("KAGGLE_USERNAME")
    if u:
        return u
    try:
        out = _run(["kernels", "list", "--mine", "--page-size", "1", "--csv"])
        m = re.search(r"^([\w-]+)/", out.splitlines()[1]) if len(out.splitlines()) > 1 else None
        if m:
            return m.group(1)
    except KaggleError:
        pass
    raise KaggleError("Put your Kaggle user name in .env as KAGGLE_USERNAME=... (it is the part after kaggle.com/)")


def push(prompts, motion=0.0, seconds=3.0) -> dict:
    c = check()
    if not c["ready"]:
        raise KaggleError("; ".join(c["problems"]))
    from . import pipeline
    refs = pipeline._references()
    refs = [r for r in refs if Path(r).exists()]
    if not refs:
        raise KaggleError("No approved face references yet (python -m myra identity references). Without them the face is not Myra's")
    d = build(jobs_from(prompts, motion, seconds), refs)
    out = _run(["kernels", "push", "-p", str(d)], timeout=900)
    db.put("kaggle_push", {"jobs": len(prompts)})
    db.log("info", "kaggle", f"Started the private Kaggle script {SLUG} for {len(prompts)} photo(s)" + (f" and {motion:g}s of motion each" if motion else ""))
    return {"started": True, "kaggle_said": out.strip()[-300:], "next": "python -m myra kaggle status, then python -m myra kaggle pull"}


def cast(n=12, seed=2101) -> dict:
    """Stage 1: candidate faces. No references are needed (there is no Myra yet). Files are named as `identity approve` expects."""
    c = check()
    if not c["ready"]:
        raise KaggleError("; ".join(c["problems"]))
    from . import identity, prompts
    if identity.locked():
        raise KaggleError("The identity is locked. Casting again would replace her, so it is refused.")
    text = prompts.casting()
    jobs = [{"id": f"candidate_{seed + i}", "kind": "image", "seed": seed + i, "prompt": text, "width": 1024, "height": 1280} for i in range(n)]
    d = build(jobs, [])
    out = _run(["kernels", "push", "-p", str(d)], timeout=900)
    db.log("info", "kaggle", f"Started casting {n} candidate faces on Kaggle")
    return {"started": True, "kaggle_said": out.strip()[-300:]}


def refs(attempts=3) -> dict:
    """Stage 3: the reference set for the locked face. Several tries per picture; the studio keeps the ones that match."""
    c = check()
    if not c["ready"]:
        raise KaggleError("; ".join(c["problems"]))
    from . import identity, prompts
    bad = identity.verify_lock()
    if bad or not identity.locked():
        raise KaggleError("Lock the face first" + (": " + "; ".join(bad) if bad else ""))
    jobs = []
    for i, (name, text) in enumerate(prompts.REFERENCE_SET.items()):
        for a in range(attempts):
            jobs.append({"id": f"{name.replace('/', '_')}_{a}", "kind": "image", "seed": 7000 + i * 100 + a, "prompt": prompts.with_reference(text), "width": 1024, "height": 1280})
    d = build(jobs, [identity.master_path(), face_closeup(identity.master_path())])
    out = _run(["kernels", "push", "-p", str(d)], timeout=900)
    db.log("info", "kaggle", f"Started {len(jobs)} reference pictures on Kaggle")
    return {"started": True, "pictures": len(jobs), "kaggle_said": out.strip()[-300:]}


def wait(minutes=120, every=60) -> dict:
    """Polls Kaggle until the script ends. Returns the last status line."""
    import time
    t0, last = time.time(), ""
    while time.time() - t0 < minutes * 60:
        last = status()["kaggle_said"].lower()
        print("kaggle:", last.replace("\n", " ")[:160], f"({int((time.time() - t0) / 60)} min)", flush=True)
        if "complete" in last:
            return {"done": True, "kaggle_said": last}
        if "error" in last or "cancel" in last or "fail" in last:
            raise KaggleError("The Kaggle script ended badly: " + last)
        time.sleep(every)
    raise KaggleError(f"Kaggle was still running after {minutes} minutes: {last}")


def status() -> dict:
    out = _run(["kernels", "status", f"{_user()}/{SLUG}"]).strip()
    return {"kaggle_said": out[-300:]}


def pull(dest=None) -> dict:
    d = Path(dest) if dest else inbox()
    d.mkdir(parents=True, exist_ok=True)
    _run(["kernels", "output", f"{_user()}/{SLUG}", "-p", str(d)], timeout=1800)
    got = sorted(p.name for p in d.iterdir() if p.suffix.lower() in (".png", ".mp4", ".webp"))
    return {"folder": str(d), "files": got, "next": "Look at them, then: python -m myra identity check <file> for each photo. They are not posts yet"}


TEMPLATE = r'''# Runs on Kaggle's free GPU, in a private script made by `python -m myra kaggle push`. Do not edit by hand.
import base64, hashlib, json, os, shutil, subprocess, sys, time, urllib.request, urllib.parse
import zlib
P = json.loads(zlib.decompress(base64.b64decode("__PAYLOAD__")))
W = "/kaggle/working"
OUT = W + "/out"
os.makedirs(OUT, exist_ok=True)
def sh(*a, **k):
    print("+", " ".join(a), flush=True); subprocess.run(a, check=True, **k)

C = P["comfy"]
if not os.path.exists(W + "/ComfyUI"):
    sh("git", "clone", "--quiet", "--branch", C["tag"], C["repo"], W + "/ComfyUI")
    head = subprocess.check_output(["git", "-C", W + "/ComfyUI", "rev-parse", "HEAD"], text=True).strip()
    if head != C["commit"]:
        sys.exit("ComfyUI %s is not the commit the graphs were checked with (%s); stopping" % (head, C["commit"]))
    sh(sys.executable, "-m", "pip", "install", "-q", "-r", W + "/ComfyUI/requirements.txt")
sh(sys.executable, "-m", "pip", "install", "-q", "huggingface_hub")
from huggingface_hub import hf_hub_download

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 24), b""):
            h.update(b)
    return h.hexdigest()

for which, spec in P["models"].items():
    for f in spec["files"]:
        dest = "%s/ComfyUI/models/%s/%s" % (W, f["folder"], f["name"])
        if os.path.exists(dest) and sha(dest) == f["sha256"]:
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        got = hf_hub_download(f["repo"], f["path"], local_dir=W + "/dl")
        if sha(got) != f["sha256"]:
            sys.exit("%s does not match its pinned checksum; stopping" % f["name"])
        shutil.move(got, dest)
        print("model ok", f["name"], flush=True)

for n, b in P["refs"].items():
    open("%s/ComfyUI/input/%s" % (W, n), "wb").write(base64.b64decode(b))

srv = subprocess.Popen([sys.executable, "main.py", "--listen", "127.0.0.1", "--port", "8188", "--disable-all-custom-nodes"], cwd=W + "/ComfyUI")
U = "http://127.0.0.1:8188"
for _ in range(180):
    try:
        urllib.request.urlopen(U + "/system_stats", timeout=3); break
    except Exception:
        time.sleep(2)
else:
    sys.exit("ComfyUI did not start")

def call(path, data=None):
    req = urllib.request.Request(U + path, data=json.dumps(data).encode() if data else None, headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))

made = {}
for j in P["jobs"]:
    g = j["graph"]
    if j["kind"] == "motion":
        src = made[j["from"]]
        shutil.copy(src, "%s/ComfyUI/input/%s.png" % (W, j["id"]))
        for n in g.values():
            if n["inputs"].get("image") == "@" + j["from"]:
                n["inputs"]["image"] = j["id"] + ".png"
    pid = call("/prompt", {"prompt": g})["prompt_id"]
    t0 = time.time()
    while True:
        h = call("/history/" + pid).get(pid)
        if h and h.get("status", {}).get("status_str") == "error":
            print("job failed", j["id"], flush=True); break
        if h and h.get("outputs"):
            for node in h["outputs"].values():
                for grp in node.values():
                    for f in grp if isinstance(grp, list) else []:
                        if isinstance(f, dict) and f.get("type") == "output" and f.get("filename"):
                            q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": "output"})
                            ext = os.path.splitext(f["filename"])[1]
                            dst = "%s/%s%s" % (OUT, j["id"], ext)
                            open(dst, "wb").write(urllib.request.urlopen(U + "/view?" + q, timeout=600).read())
                            made[j["id"]] = dst
            if j["id"] in made:
                print("done", j["id"], round((time.time() - t0) / 60, 1), "min", flush=True); break
        if time.time() - t0 > 40 * 60:
            print("job too slow, skipped", j["id"], flush=True); break
        time.sleep(3)
srv.terminate()
for f in os.listdir(OUT):
    shutil.copy(OUT + "/" + f, W + "/" + f)
shutil.rmtree(W + "/ComfyUI", ignore_errors=True); shutil.rmtree(W + "/dl", ignore_errors=True); shutil.rmtree(OUT, ignore_errors=True)
'''
