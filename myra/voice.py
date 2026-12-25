"""Local speech with Kokoro (Apache-2.0). Off until its model files are present."""
import wave

import numpy as np

from . import guard, prompts, settings

FILES = {n: f"https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/{n}" for n in ("kokoro-v1.0.onnx", "voices-v1.0.bin")}


def fetch():
    for n, url in FILES.items():
        f = settings.path("models", n)
        if not f.exists():
            r = guard.request("GET", url, timeout=1200)
            r.raise_for_status()
            f.write_bytes(r.content)
    return "ready"


def ready() -> bool:
    return settings.cfg()["voice"]["enabled"] and all(settings.path("models", n).exists() for n in FILES)


def say(text, out):
    from kokoro_onnx import Kokoro
    v = prompts.profile()["voice"]
    audio, sr = Kokoro(str(settings.path("models/kokoro-v1.0.onnx")), str(settings.path("models/voices-v1.0.bin"))).create(text, voice=v["voice_id"], speed=v["speed"], lang="en-us")
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return len(audio) / sr
