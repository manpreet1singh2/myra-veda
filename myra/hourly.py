"""One photo and one Reel every hour from Myra's OWN pictures (content/hourly/). Never uses pictures of real people.

    python -m myra.hourly test DIR    make the pair from the next picture (or the master face) and post NOTHING
    python -m myra.hourly post DIR    make the pair and post it: Instagram if HOURLY_LIVE=YES, Pinterest if PINTEREST_LIVE=YES
    python -m myra.hourly pins DIR    make the pair and send it to the Pinterest sandbox (only the owner sees it)
    python -m myra.hourly connect CODE    link Pinterest once

Every picture must pass the face check, is used once only, and the photo is always square, never portrait."""
import datetime as dt
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import cv2

from . import daily, db, facebook, guard, identity, instagram, mediahost, pinterest, prompts, settings, video, zoomreel

SECONDS = 10

def _state_file(): return Path(settings.ROOT) / "state_hourly" / "hourly.json"

def state():
    f = _state_file()
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"posts": []}

def save(st):
    f = _state_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")

def pick(testing):
    """The first unused picture that is really her. Refused pictures are printed with the reason."""
    used = {p["sha"] for p in state()["posts"]}
    q = sorted(p for p in settings.path("content/hourly").glob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
    for p in q + ([identity.master_path()] if testing else []):
        sha = identity.sha256(p)
        if sha in used:
            continue
        im = identity.read(p)
        r = identity.check(im)
        print(f"{p.name}: {r['verdict']} {r['reasons']}", file=sys.stderr)
        if r["verdict"] == "pass":
            x, y, w, h = max(identity.faces(im), key=lambda f: f["width_px"])["box"]
            left = sum(identity.sha256(o) not in used for o in q) - (p in q)
            return p, sha, im, (x + w / 2, y + h / 2), left
    return None

def crop(im, face, ratio):
    """The largest crop of this width/height ratio, with the face in the middle and a little above centre."""
    h, w = im.shape[:2]
    cw, ch = min(w, int(h * ratio)), min(h, int(w / ratio))
    x = int(min(max(face[0] - cw / 2, 0), w - cw))
    y = int(min(max(face[1] - ch * .42, 0), h - ch))
    return im[y:y + ch, x:x + cw]

def make(folder, im, face, hook, n):
    photo, frame, reel = folder / "photo.jpg", folder / "frame.png", folder / "reel.mp4"
    cv2.imwrite(str(photo), cv2.resize(crop(im, face, 1), (1080, 1080), interpolation=cv2.INTER_CUBIC), [cv2.IMWRITE_JPEG_QUALITY, 93])
    cv2.imwrite(str(frame), cv2.resize(crop(im, face, 9 / 16), (2160, 3840), interpolation=cv2.INTER_CUBIC))
    pad, txt, f = folder / "pad.wav", folder / "hook.txt", SECONDS * 30
    video.pad_audio(pad, SECONDS + 1, n % 100000)
    txt.write_text("\n".join(textwrap.wrap(hook, 22)[:3]), encoding="utf-8")
    vf = (f"{zoomreel._moves(f)[n % 4]}:d={f}:s=1080x1920:fps=30,drawtext=fontfile={zoomreel.FONT}:textfile={txt}:fontcolor=white:fontsize=58:"
          f"line_spacing=12:box=1:boxcolor=black@0.35:boxborderw=22:x=(w-text_w)/2:y=h*0.72:enable='between(t,0.4,{SECONDS - .6})',format=yuv420p")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(frame), "-i", str(pad), "-vf", vf, "-map", "0:v:0", "-map", "1:a:0", "-t", str(SECONDS),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", str(reel)], check=True)
    return photo, reel

def post_photo(path, caption):
    """Instagram fetches photos from a web address: the public media repo if set, else a hidden photo on her own Page, deleted afterwards."""
    alt, hidden = "Myra Veda, a fictional AI-generated character", None
    if mediahost.configured():
        url = mediahost.urls({"id": "h" + dt.datetime.now().strftime("%m%d%H")}, [path])[0]
    else:
        v, page = facebook._v(), settings.secret("FB_PAGE_ID")
        with open(path, "rb") as f:
            r = guard.request("POST", f"{facebook.GRAPH}/{v}/{page}/photos", headers={"Authorization": "Bearer " + settings.secret("FB_PAGE_ACCESS_TOKEN")},
                              data={"published": "false"}, files={"source": f}, timeout=120).json()
        if "id" not in r:
            raise RuntimeError(f"the Page did not take the photo: {r.get('error', {}).get('message')}")
        hidden = r["id"]
        url = facebook._call("GET", hidden, fields="images")["images"][0]["source"]
    try:
        cid = instagram.create_image(url, caption, alt)
        instagram.wait(cid)
        return instagram.permalink(instagram.publish(cid))
    finally:
        if hidden:
            try:
                facebook._call("DELETE", hidden)
            except Exception as e:
                print(f"hidden photo not deleted: {e}", file=sys.stderr)

def post_reel(path, caption):
    cid = instagram.create_video(path, "reel", caption)
    instagram.wait(cid)
    return instagram.permalink(instagram.publish(cid))

def run(folder, mode):
    live = mode == "post"
    ig, pins = live and os.environ.get("HOURLY_LIVE") == "YES", mode == "pins" or live and os.environ.get("PINTEREST_LIVE") == "YES"
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if live and not (ig or pins):
        return {"posted": False, "why": "neither HOURLY_LIVE nor PINTEREST_LIVE is YES"}
    if pins:
        pinterest.access()  # not connected: stop before a picture is used up
    if not identity.locked() or identity.verify_lock():
        raise RuntimeError("the face is not locked, or it changed after locking")
    got = pick(not live)
    if not got:
        return {"posted": False, "why": "no unused picture of Myra in content/hourly/"}
    p, sha, im, face, left = got
    st = state()
    daily.save_state({"posted": [{"theme": x["theme"]} for x in st["posts"]], "used_sources": [], "used_tracks": []})  # so themes do not repeat
    daily.plan(folder)
    b = json.loads((folder / "brief.json").read_text(encoding="utf-8"))
    photo, reel = make(folder, im, face, b["hook"], len(st["posts"]))
    caps = {"photo": f"{b['hook']}\n\n{prompts.disclosure()}\n\n" + " ".join("#" + t for t in b["hashtags"][:5]), "reel": daily.caption_text(b)}
    (folder / "captions.json").write_text(json.dumps(caps, indent=2, ensure_ascii=False), encoding="utf-8")
    out = {"posted": ig or pins, "picture": p.name, "pictures_left": left, "theme": b["theme"], "writer": b.get("writer")}
    if not (ig or pins):
        return out
    rec = {"sha": sha, "picture": p.name, "theme": b["theme"], "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    if live:
        st["posts"].append(rec)
        save(st)  # noted first, so a crash can never post the same picture twice
    jobs = [("photo", lambda: post_photo(photo, caps["photo"])), ("reel", lambda: post_reel(reel, caps["reel"]))] if ig else []
    if pins:
        jobs += [("pin_photo", lambda: pinterest.photo(photo, b["hook"], caps["photo"])), ("pin_reel", lambda: pinterest.reel(reel, photo, b["hook"], caps["reel"]))]
    for kind, job in jobs:
        try:
            rec[kind] = job()
        except Exception as e:  # one failing must not stop the others
            rec[kind + "_error"] = str(e)[:300]
        if live:
            save(st)
    return out | rec

if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("test", "post", "pins", "connect"):
        sys.exit("Use: test DIR | post DIR | pins DIR | connect CODE")
    db.init()
    try:
        res = pinterest.connect(sys.argv[2]) if sys.argv[1] == "connect" else run(sys.argv[2], sys.argv[1])
    except pinterest.PinterestError as e:
        sys.exit(f"Stopped: {e}")
    print(json.dumps(res, indent=2, ensure_ascii=False))
    if any(k.endswith("_error") for k in res):
        sys.exit(1)
