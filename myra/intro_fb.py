"""One-off: send the introduction Reel to the Facebook Page only (Instagram already has it). Run by hand through the post-facebook-reel workflow."""
import json
import subprocess
from pathlib import Path

from . import db, facebook, identity, intro, settings, video


def main():
    db.init()
    mark = settings.path(intro.MARK)
    rec = json.loads(mark.read_text(encoding="utf-8")) if mark.exists() else {}
    if rec.get("facebook"):
        raise SystemExit("The introduction Reel is already on Facebook; this will not post it again.")
    bad = identity.verify_lock() if identity.locked() else ["the face is not locked"]
    if bad:
        raise SystemExit("Not posting: " + "; ".join(bad))
    if not facebook.connected():
        raise SystemExit("Not posting: the Facebook Page is not connected")
    Path("var/intro").mkdir(parents=True, exist_ok=True)
    silent = intro.build(Path("var/intro/intro_silent.mp4"))
    pad = Path("var/intro/pad.wav")
    video.pad_audio(pad, 6, 11)
    final = Path("var/intro/intro_sound.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(pad), "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(final)], check=True)
    link = facebook.post_reel(final, intro.CAPTION)["link"]
    rec["facebook"] = link
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    print(json.dumps(rec, indent=2))


if __name__ == "__main__":
    main()
