"""A daily Reel without a GPU: a slow camera move over the locked master picture, the day's idea on screen, and an original licence-free music pad.

    python -m myra.zoomreel gate        is posting allowed (a person must have approved the sample once: identity/zoom_approved.json on main)
    python -m myra.zoomreel sample DIR  make a sample Reel (DIR/reel.mp4) and post NOTHING
    python -m myra.zoomreel post DIR    pick today's idea, make the Reel and post it (Instagram, then the Facebook Page if it takes it)

It never posts without the approval file, never posts twice on one day, and every caption carries the AI disclosure."""
import datetime as dt
import json
import os
import subprocess
import sys
import time
import textwrap
from pathlib import Path

from . import daily, db, facebook, identity, instagram, looks, settings, video

APPROVAL = "identity/zoom_approved.json"
SECONDS = 12
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def _moves(f):
    y = "y='ih*0.38-(ih/zoom/2)'"
    return [f"zoompan=z='1+0.15*on/{f}':x='iw/2-(iw/zoom/2)':{y}",
            f"zoompan=z='1.15-0.15*on/{f}':x='iw/2-(iw/zoom/2)':{y}",
            f"zoompan=z='1.12':x='(iw-iw/zoom)*on/{f}':{y}",
            f"zoompan=z='1.12':x='(iw-iw/zoom)*(1-on/{f})':{y}"]

def build(dst, hook, day, seconds=SECONDS) -> Path:
    """1080x1920 H.264 Reel with AAC sound. The camera move changes with the day so the days do not look identical."""
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    f = seconds * 30
    style = looks.video_style(day) # the owner's saved video look (fashion/pinterest_looks.yaml); no change when none is saved
    move = _moves(f)[day % 4 if style["move"] is None else style["move"]]
    vf = f"scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,{move}:d={f}:s=1080x1920:fps=30"
    if style["grade"]:
        vf += "," + style["grade"]
    text = "\n".join(textwrap.wrap(" ".join(str(hook).split()), 22)[:3])
    if text and Path(FONT).exists():
        hook_file = dst.with_suffix(".hook.txt")
        hook_file.write_text(text, encoding="utf-8")
        vf += (f",drawtext=fontfile={FONT}:textfile={hook_file}:fontcolor=white:fontsize=58:line_spacing=12:box=1:boxcolor=black@0.35:boxborderw=22"
               f":x=(w-text_w)/2:y=h*0.66:enable='between(t,0.4,{seconds - 0.6})'")
    vf += ",format=yuv420p"
    pad = dst.with_suffix(".pad.wav")
    video.pad_audio(pad, seconds + 1, day % 100000)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(identity.master_path()), "-i", str(pad), "-t", str(seconds), "-vf", vf,
                    "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                    "-shortest", "-movflags", "+faststart", str(dst)], check=True)
    return dst

def gate() -> list:
    why = []
    if not settings.path(APPROVAL).exists():
        why.append("the sample Reel has not been approved by a person yet")
    if not identity.locked() or identity.verify_lock():
        why.append("the face is not locked, or it changed after locking")
    if not (settings.secret("IG_USER_ID") and settings.secret("IG_ACCESS_TOKEN")):
        why.append("Instagram is not connected")
    return why

def sample(folder) -> dict:
    folder = Path(folder)
    r = daily.plan(folder)
    b = json.loads((folder / "brief.json").read_text(encoding="utf-8"))
    reel = build(folder / "reel.mp4", b["hook"], dt.date.today().toordinal())
    (folder / "caption.txt").write_text(daily.caption_text(b), encoding="utf-8")
    return {"sample": str(reel), "posted": False} | r

def post(folder) -> dict:
    folder = Path(folder)
    wait = gate()
    if wait:
        return {"posted": False, "waiting_because": wait}
    st = daily.state()
    today = dt.date.today().isoformat()
    n_today = sum(1 for p in st["posted"] if p.get("day") == today)
    limit = 4 if os.environ.get("ZOOM_EXTRA") == "YES" else 2
    if n_today >= limit:
        return {"posted": False, "waiting_because": [f"{n_today} Reels were already posted today (limit {limit})"]}
    daily.plan(folder)
    b = json.loads((folder / "brief.json").read_text(encoding="utf-8"))
    reel = build(folder / "reel.mp4", b["hook"], dt.date.today().toordinal() + n_today)
    cap = daily.caption_text(b)
    for attempt in (1, 2, 3):   # a rejected upload is certainly not live, so it is safe to send again
        try:
            cid = instagram.create_video(reel, "reel", cap)
            break
        except instagram.InstagramError as e:
            if "Upload failed" not in str(e) or attempt == 3:
                raise
            time.sleep(60 * attempt)
    instagram.wait(cid, tries=60)
    media = instagram.publish(cid)
    try:
        link = instagram.permalink(media)
    except Exception:
        link = None
    # written down the moment Instagram has it, so a hang or kill during Facebook can never cause a second post
    record = {"day": today, "theme": b["theme"], "writer": b.get("writer"), "source": b.get("source"), "track": None, "link": link, "facebook": None}
    st["posted"].append(record)
    if b.get("source"):
        st["used_sources"].append(b["source"])
    daily.save_state(st)
    fb = None
    if facebook.connected():
        try:
            fb = facebook.post_reel(reel, cap)["link"]
        except Exception as e: # Instagram is already out; a Facebook problem must not fail the run or be retried
            print(f"Facebook did not take the Reel: {e}", file=sys.stderr)
    record["facebook"] = fb
    daily.save_state(st)
    return {"posted": True, "link": link, "facebook": fb, "theme": b["theme"]}

def check_refs() -> list:
    """Compares every picture under identity/ with the locked master face, so nothing with another face is ever posted by mistake."""
    root = Path(settings.ROOT)
    out = []
    for p in sorted((root / "identity").rglob("*.png")):
        if p.name == "master_face.png":
            continue
        rel = str(p.relative_to(root))
        try:
            r = identity.check(identity.read(p))
            out.append({"file": rel, "result": {k: v for k, v in r.items() if isinstance(v, (str, int, float, bool, list))}})
        except Exception as e:
            out.append({"file": rel, "error": type(e).__name__ + ": " + str(e)[:120]})
    return out

def main(argv):
    db.init()
    cmd = argv[0] if argv else ""
    if cmd == "gate":
        why = gate()
        print(json.dumps({"open": not why, "waiting_because": why}))
        sys.exit(1 if why else 0)
    elif cmd == "check-refs":
        r = check_refs()
    elif cmd == "sample" and len(argv) == 2:
        r = sample(argv[1])
    elif cmd == "post" and len(argv) == 2:
        r = post(argv[1])
    else:
        raise ValueError("Use: gate | sample DIR | post DIR")
    print(json.dumps(r, indent=2, ensure_ascii=False, default=str))

if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (RuntimeError, ValueError) as e:
        sys.exit(f"Stopped: {e}")
