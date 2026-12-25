"""Phase 1 hardware audit. Run it on the computer that will make the pictures."""
import platform
import shutil
import subprocess

from . import backends, comfy, guard, identity, instagram, mediahost, settings, voice, writer


def _out(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception:
        return ""


def hardware() -> dict:
    mac = platform.system() == "Darwin"
    gpu = _out("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader")
    vram = max([int("".join(c for c in l.split(",")[1] if c.isdigit())) / 1024 for l in gpu.splitlines() if "," in l] or [0])
    return {"mac": mac, "apple": mac and platform.machine() == "arm64", "memory_gb": backends.memory_gb(), "gpu": gpu, "vram_gb": vram}


def run() -> dict:
    hw = hardware()
    mac, ram, gpu, vram, apple = hw["mac"], hw["memory_gb"], hw["gpu"], hw["vram_gb"], hw["apple"]
    chip = _out("sysctl", "-n", "machdep.cpu.brand_string") if mac else platform.processor() or platform.machine()
    free = shutil.disk_usage(settings.ROOT).free / 2**30
    if apple:
        photos = "yes, with mflux" if ram >= 15 else "unlikely: needs about 16 GB of memory"
        motion = "yes, slowly, with ComfyUI and Wan 2.2 5B" if ram >= 30 else "try it, tight on memory" if ram >= 23 else "no: use stills"
    elif vram:
        photos = "yes, with ComfyUI" if vram >= 8 else "unlikely: needs 8 GB of GPU memory"
        motion = "yes, with ComfyUI and Wan 2.2 5B" if vram >= 8 else "no: use stills"
    else:
        photos = motion = "no: this computer has no suitable GPU"
    lib = identity.face_library()
    face_lib = ("not installed" if not lib["version"] else f"mediapipe {lib['version']}, sends nothing" if lib["reports_usage"] is False else
                f"mediapipe {lib['version']}: this build sends usage statistics to Google. Run ./setup.sh to put the tested version back")
    return {"system": platform.platform(), "chip": chip, "memory_gb": round(ram, 1), "gpu": gpu or ("Apple GPU" if apple else "none"), "disk_free_gb": round(free),
            "disk_ok": free > 25,          # the image model is a 16 GB download; generated motion needs about 20 GB more
            "photos": photos, "real_motion": motion, "ffmpeg": bool(shutil.which("ffmpeg")), "mflux": bool(backends.find_exe("mflux-generate-flux2-edit")),
            "comfyui": ("installed in ./comfyui" if comfy.installed() else "not installed: ./setup_comfyui.sh") + (", running" if comfy.version(2) else ""),
            "image_maker": settings.cfg()["image"]["backend"], "film_motion": "real motion (Wan 2.2 through ComfyUI)" if settings.cfg()["video"]["backend"] == "wan" else "camera moves on photos",
            "face_models": identity.models_ready(),
            "face_library": face_lib, "voice": voice.ready(), "identity_locked": identity.locked(),
            "instagram_key": instagram.key_note(), "caption_writers": writer.available() or "built-in captions only", "picture_address": mediahost.configured() or "not set: photos and carousels will wait",
            "cost": guard.report()["total_inr"]}
