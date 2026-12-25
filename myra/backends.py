"""Image makers. mflux (Apple Silicon), ComfyUI (any GPU) and a placeholder for tests that can never be published."""
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from . import comfy, settings
from .comfy import BackendError          # noqa: F401  (one error type for every image maker)


def _lora_args():
    from .prompts import profile
    lora = profile().get("lora")
    return ["--lora-paths", str(settings.path(lora["path"])), "--lora-scales", str(lora.get("scale", 0.8))] if lora else []


def find_exe(name):
    """mflux lives in its own environment (.venv-mflux) so its heavy dependencies never clash with the studio's. PATH is the fallback."""
    for folder in (settings.path(".venv-mflux/bin"), Path(sys.executable).parent):
        if (folder / name).exists():
            return str(folder / name)
    return shutil.which(name)


def memory_gb() -> float:
    try:
        if platform.system() == "Darwin":
            return int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=15).stdout or 0) / 2**30
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    except Exception:
        return 0.0


def low_ram() -> bool:
    """image.low_ram: true | false | auto. Auto turns mflux's low-memory mode on below 24 GB, where it matters."""
    want = settings.cfg()["image"].get("low_ram", "auto")
    return memory_gb() < 24 if want == "auto" else bool(want)


def mflux_cmd(prompt, out, seed, refs, width, height) -> list:
    c = settings.cfg()["image"]
    exe = "mflux-generate-flux2-edit" if refs else "mflux-generate-flux2"
    cmd = [exe, "--model", c["model"], "--prompt", prompt, "--output", str(out), "--seed", str(seed), "--steps", str(c["steps"]),
           "--width", str(width), "--height", str(height), "--quantize", str(c["quantize"])]
    if low_ram():
        cmd.append("--low-ram")
    if refs:
        cmd += ["--image-paths", *map(str, refs)]
    return cmd + _lora_args()


def _mflux(prompt, out, seed, refs, width, height):
    cmd = mflux_cmd(prompt, out, seed, refs, width, height)
    exe = find_exe(cmd[0])
    if not exe:
        raise BackendError("mflux is not installed. Run ./setup.sh on an Apple Silicon Mac, or use ComfyUI: ./setup_comfyui.sh photos")
    cmd[0] = exe
    quiet = {**os.environ, "HF_HUB_DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1"}      # the model download reports nothing about you
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600, env=quiet)
    if r.returncode or not Path(out).exists():
        raise BackendError("mflux failed: " + (r.stderr or r.stdout)[-600:])


# ---- ComfyUI (transport, start-up and model files live in comfy.py) -----------------------------
def workflow(name) -> dict:
    return json.loads(settings.path("generation", name).read_text(encoding="utf-8"))


def comfy_image_graph(prompt, seed, ref_names, width, height) -> dict:
    """Builds the FLUX.2 klein 4B graph. Each reference image adds a chain of ReferenceLatent nodes, as in ComfyUI's own template."""
    g = workflow("flux2_klein_image.api.json")
    g["prompt"]["inputs"]["text"] = prompt
    g["noise"]["inputs"]["noise_seed"] = seed
    g["sigmas"]["inputs"]["steps"] = settings.cfg()["image"]["steps"]
    for n in ("latent", "sigmas"):
        g[n]["inputs"].update(width=width, height=height)
    pos, neg = ["prompt", 0], ["negative", 0]
    for i, name in enumerate(ref_names):
        g[f"ref{i}"] = {"class_type": "LoadImage", "inputs": {"image": name}}
        g[f"ref{i}_scale"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": [f"ref{i}", 0], "upscale_method": "lanczos", "megapixels": 1.0, "resolution_steps": 1}}
        g[f"ref{i}_lat"] = {"class_type": "VAEEncode", "inputs": {"pixels": [f"ref{i}_scale", 0], "vae": ["vae", 0]}}
        g[f"ref{i}_pos"] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": pos, "latent": [f"ref{i}_lat", 0]}}
        g[f"ref{i}_neg"] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": neg, "latent": [f"ref{i}_lat", 0]}}
        pos, neg = [f"ref{i}_pos", 0], [f"ref{i}_neg", 0]
    g["guider"]["inputs"].update(positive=pos, negative=neg)
    return g


def _comfyui(prompt, out, seed, refs, width, height):
    comfy.run(comfy_image_graph(prompt, seed, [comfy.upload(r) for r in refs], width, height), out)


def comfy_motion_graph(image_name, prompt, seed, seconds) -> dict:
    g = workflow("wan22_ti2v_5b.api.json")
    g["prompt"]["inputs"]["text"] = prompt
    g["image"]["inputs"]["image"] = image_name
    g["sampler"]["inputs"].update(seed=seed, steps=settings.cfg()["video"].get("wan_steps", 20))
    g["latent"]["inputs"]["length"] = int(seconds * 24) // 4 * 4 + 1
    return g


def comfy_motion(image, prompt, out, seed, seconds=3.0, minutes=None) -> float:
    """Wan 2.2 TI2V-5B: turns an approved photo into a real moving shot (704x1280, 24 fps). Returns the minutes it took."""
    return comfy.run(comfy_motion_graph(comfy.upload(image), prompt, seed, seconds), out, minutes)


def _placeholder(prompt, out, seed, refs, width, height):
    im = Image.new("RGB", (width, height), (232 - seed % 24, 222 - seed % 17, 208 - seed % 31))
    d = ImageDraw.Draw(im)
    d.rectangle([40, 40, width - 40, height - 40], outline=(90, 66, 48), width=3)
    d.text((80, height // 2), f"PLACEHOLDER, NOT MYRA\nseed {seed}\nPipeline test only. Cannot be published.", fill=(60, 42, 32), font_size=max(18, width // 26), spacing=14)
    im.save(out)


BACKENDS = {"mflux": _mflux, "comfyui": _comfyui, "placeholder": _placeholder}


def current() -> str:
    return settings.cfg()["image"]["backend"]


def make(prompt, out, seed, refs=(), width=None, height=None):
    c = settings.cfg()["image"]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    BACKENDS[current()](prompt, out, seed, list(refs), width or c["width"], height or c["height"])
    return out
