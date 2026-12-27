"""A one-off introduction Reel, made without a GPU from the locked master picture (a slow zoom), posted to Instagram and the Facebook Page.
It is separate from the daily engine: it needs a person to start it by hand and type POST, it refuses to run twice, and its caption carries the AI disclosure."""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import db, facebook, identity, instagram, settings

MARK = "identity/intro_posted.json"
CAPTION = ("Meet Myra ✨ A virtual creator from Myra Veda. This is an AI-generated character, not a real person.\n\n"
           "#AIinfluencer #VirtualCreator #MyraVeda")


def build(dst: Path, seconds=6) -> Path:
    """A 1080x1920 H.264 Reel with a silent AAC track, slowly zooming toward the face."""
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    frames = seconds * 30
    vf = (f"scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
          f"zoompan=z='1+0.12*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih*0.35-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30,format=yuv420p")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(identity.master_path()),
                    "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100", "-t", str(seconds), "-vf", vf,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(dst)], check=True)
    return dst


def post(path="var/intro/intro.mp4") -> dict:
    db.init()
    if settings.path(MARK).exists():
        raise SystemExit("The introduction Reel was already posted; this will not post it again.")
    bad = identity.verify_lock() if identity.locked() else ["the face is not locked"]
    if bad:
        raise SystemExit("Not posting: " + "; ".join(bad))
    if not (settings.secret("IG_USER_ID") and settings.secret("IG_ACCESS_TOKEN")):
        raise SystemExit("Not posting: Instagram is not connected")
    reel = build(Path(path))
    cid = instagram.create_video(reel, "reel", CAPTION)
    instagram.wait(cid)
    media = instagram.publish(cid)
    try:
        link = instagram.permalink(media)
    except Exception:
        link = None
    fb = None
    if facebook.connected():
        try:
            fb = facebook.post_reel(reel, CAPTION)["link"]
        except Exception as e:           # Instagram is already out; report the Facebook problem instead of hiding it
            print(f"Facebook did not take the Reel: {e}", file=sys.stderr)
    out = {"posted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "instagram": link, "facebook": fb}
    settings.path(MARK).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    post(*sys.argv[1:])
