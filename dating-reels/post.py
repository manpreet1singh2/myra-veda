"""Post the next Simran reel to Myra's Instagram and Facebook Page: one a day, with the trending hashtags.
Run by .github/workflows/simran-daily.yml. Progress is kept in posted.json, so a re-run never posts a platform twice."""
import datetime as dt
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from myra import db, facebook, guard, instagram, settings  # noqa: E402

HASHTAGS = "#ViralReels #Trending #Chandigarh #ChandigarhReels #DatingTips"  # Instagram allows five
STATE = HERE / "posted.json"


def save(log):
    STATE.write_text(json.dumps(log, indent=1), encoding="utf-8")


def page_token():
    """Reels on the Page need the Page's own token, which the account token can fetch."""
    page, token = settings.secret("FB_PAGE_ID"), settings.secret("IG_ACCESS_TOKEN")
    if page and token:
        r = guard.request("GET", f"{facebook.GRAPH}/{facebook._v()}/{page}", params={"fields": "access_token"},
                          headers={"Authorization": "Bearer " + token}).json()
        if r.get("access_token"):
            os.environ["FB_PAGE_ACCESS_TOKEN"] = r["access_token"]


def video(day):
    """The ready-made file from the release if there is one, otherwise render it now."""
    path = HERE / "videos" / f"day{day}.mp4"
    path.parent.mkdir(exist_ok=True)
    url = f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/releases/download/dating-reels/day{day}.mp4"
    try:
        urllib.request.urlretrieve(url, path)
    except OSError:
        subprocess.run([sys.executable, "make_reels.py", "--day", str(day)], cwd=HERE, check=True)
    return path


def main():
    db.init()
    episodes = json.loads((HERE / "episodes.json").read_text(encoding="utf-8"))["episodes"]
    log = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else []
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date().isoformat()
    item = log[-1] if log and not (log[-1].get("instagram") and log[-1].get("facebook")) else None
    if item is None:
        if log and log[-1]["date"] == today:
            return print("Today's reel is already posted.")
        item = {"n": len(log) + 1, "date": today}
        log.append(item)
    ep = episodes[(item["n"] - 1) % len(episodes)]
    caption = f"{ep['caption']}\n\nSimran is an animated AI character.\n\n{HASHTAGS}"
    file, failed = video(ep["day"]), []
    if not item.get("instagram"):
        try:
            cid = instagram.create_video(file, "reel", caption)
            instagram.wait(cid)
            item["instagram"] = instagram.permalink(instagram.publish(cid))
            save(log)
            print("instagram", item["instagram"])
        except Exception as e:
            failed.append(f"instagram: {str(e)[:300]}")
    if not item.get("facebook"):
        try:
            page_token()
            item["facebook"] = facebook.post_reel(file, caption)["link"]
            save(log)
            print("facebook", item["facebook"])
        except Exception as e:
            failed.append(f"facebook: {str(e)[:300]}")
    if not (item.get("instagram") or item.get("facebook")):
        log.remove(item)
    save(log)
    if failed:
        sys.exit("; ".join(failed))


if __name__ == "__main__":
    main()
