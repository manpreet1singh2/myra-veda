"""Posts today's finished videos to Instagram and the Facebook Page with the studio's own publishing code. Usage: python post.py"""
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from myra import db, facebook, guard, hourly, instagram, settings  # noqa: E402


def post_story(path, _caption):
    cid = instagram.create_video(path, "story", "")
    instagram.wait(cid)
    instagram.publish(cid)
    return "story posted"


def page_token():
    """The Page only accepts photos under its own token, which the account token can fetch."""
    page, token = settings.secret("FB_PAGE_ID"), settings.secret("IG_ACCESS_TOKEN")
    if page and token:
        r = guard.request("GET", f"{facebook.GRAPH}/{facebook._v()}/{page}", params={"fields": "access_token"},
                          headers={"Authorization": "Bearer " + token}).json()
        if r.get("access_token"):
            os.environ["FB_PAGE_ACCESS_TOKEN"] = r["access_token"]


def main():
    db.init()
    try:
        page_token()
    except Exception as e:  # Instagram does not need the Page token
        print(f"warning: no Page token: {str(e)[:200]}")
    day, failed = HERE / "output" / dt.date.today().isoformat(), []
    jobs = []
    for meta in day.glob("curiosity/*/metadata.json"):
        m = json.loads(meta.read_text(encoding="utf-8"))["metadata"]
        caption = f'{m.get("description", m.get("title", ""))}\n\nAI-generated voiceover.\n\n{" ".join(m.get("hashtags", []))}'
        jobs.append(("fact reel", hourly.post_reel, meta.parent / "final.mp4", caption))
        jobs.append(("fact story", post_story, meta.parent / "final.mp4", caption))
        jobs.append(("fact reel (Facebook)", facebook.post_reel, meta.parent / "final.mp4", caption))
    tech = day / "tech_jobs"
    if (tech / "final.mp4").exists():
        caption = (tech / "caption.txt").read_text(encoding="utf-8")[:2200]
        jobs += [("jobs reel", hourly.post_reel, tech / "final.mp4", caption), ("jobs photo", hourly.post_photo, tech / "post.jpg", caption),
                 ("jobs reel (Facebook)", facebook.post_reel, tech / "final.mp4", caption)]
    if not jobs:
        sys.exit("Nothing was made today; nothing posted.")
    for name, send, file, caption in jobs:
        for attempt in (1, 2, 3):
            try:
                print(name, send(file, caption))
                break
            except Exception as e:  # one failing must not stop the others
                # ::warning:: puts the reason on the run page, readable without opening the log
                print(f"::warning::{name} try {attempt} failed: " + " ".join(str(e).split())[:300])
                if "Upload failed" not in str(e) or attempt == 3:  # only a rejected upload is certain not to be live
                    failed.append(name)
                    break
                time.sleep(60)
    if failed and all(n == "fact story" for n in failed):
        return print("warning: only the Story failed; the Reels are up, so the run is not marked failed.")
    if failed:
        sys.exit(f"Failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
