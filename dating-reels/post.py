"""Two Simran reels a day on Myra's Instagram and Facebook Page, built to survive late schedules and failed runs.

    python dating-reels/post.py --check   is a slot due? (standard library only, tells the workflow whether to go on)
    python dating-reels/post.py           post the due slot, then render the next videos ahead of time
    python dating-reels/post.py --stock   only render the videos ahead of time

A slot can be posted from EARLY before its time (the run waits) until LATE after it, so any one of the day's many
runs can do it. posted.json and a look at what is already on the accounts stop anything being posted twice."""
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
SLOTS = ("12:45", "20:15")  # lunch break and evening, India time
EARLY, LATE, APART = dt.timedelta(minutes=100), dt.timedelta(hours=6), dt.timedelta(hours=3)
HASHTAGS = "#ViralReels #Trending #Chandigarh #ChandigarhReels #DatingTips"  # Instagram allows five
# Lunch time is student tips (school and college, never dating); the evening is Simran's dating tips for adults.
POOLS = {SLOTS[0]: "students", SLOTS[1]: "dating", "now": "students"}
FILES = {"students": "students.json", "dating": "episodes.json"}
STATE, BUFFER, AHEAD = HERE / "posted.json", "simran-buffer", 2


def load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def save(log):
    STATE.write_text(json.dumps(log, indent=1), encoding="utf-8")


def done(item):
    return bool(item.get("instagram") and item.get("facebook"))


def due(log, now):
    """(date, slot, time of slot) to work on now, or None."""
    for back in (1, 0, -1):
        day = now.date() - dt.timedelta(days=back)
        for slot in SLOTS:
            at = dt.datetime.combine(day, dt.time.fromisoformat(slot), IST)
            if not at - EARLY <= now <= at + LATE:
                continue
            same = [i for i in log if i["date"] == day.isoformat() and i.get("slot", SLOTS[0]) == slot]
            if same and done(same[0]):
                continue
            last = max((dt.datetime.fromisoformat(i["at"]) for i in log if i.get("at") and i not in same), default=None)
            if last and max(at, now) - last < APART:
                continue
            return day.isoformat(), slot, at
    return None


def episodes(pool):
    return json.loads((HERE / FILES[pool]).read_text(encoding="utf-8"))["episodes"]


def asset(ep):
    """A name that changes whenever the script or the drawing code does, so a stored video is never out of date."""
    h = hashlib.sha1(json.dumps(ep, sort_keys=True).encode())
    for f in ("character.py", "scenes.py", "make_reels.py"):
        h.update((HERE / f).read_bytes())
    return f"day{ep['day']}-{h.hexdigest()[:10]}.mp4"


def special(date, slot):
    """A festival or occasion reel that takes a slot's place for one day (specials.json)."""
    path = HERE / "specials.json"
    eps = json.loads(path.read_text(encoding="utf-8"))["episodes"] if path.exists() else []
    return next((e for e in eps if e["date"] == date and e["slot"] == slot), None)


def episode_for(item):
    """(script, caption) for a log entry."""
    ep = special(item["date"], item.get("slot"))
    pool = item.get("pool", "dating")
    if ep is None:
        eps = episodes(pool)
        ep = eps[(item["n"] - 1) % len(eps)]
    own = pool != "dating" or "date" in ep
    tags = " ".join(ep["hashtags"][:5]) if own else HASHTAGS
    return ep, f"{ep['caption']}\n\nSimran is an animated AI character.\n\n{tags}"


def gh(*args):
    return subprocess.run(["gh", *args], capture_output=True, text=True)


def video(ep):
    """The video made ahead of time if there is one, otherwise render now (three tries)."""
    path = HERE / "videos" / f"day{ep['day']}.mp4"
    path.parent.mkdir(exist_ok=True)
    name = asset(ep)
    if gh("release", "download", BUFFER, "-p", name, "-O", str(path), "--clobber").returncode == 0:
        return path
    for attempt in (1, 2, 3):
        env = dict(os.environ, **({"REEL_WORKERS": "1"} if attempt > 1 else {}))  # retries use the simple one-process path
        if subprocess.run([sys.executable, "make_reels.py", "--day", str(ep["day"])], cwd=HERE, env=env).returncode == 0:
            return path
        print(f"render try {attempt} failed", flush=True)
        time.sleep(60 * attempt)
    raise RuntimeError(f"could not render day {ep['day']}")


def count(log, pool):
    """Reels of this kind already up (the first ever post was a dating one)."""
    return sum(1 for i in log if (i.get("instagram") or i.get("facebook")) and i.get("pool", "dating") == pool
               and not i.get("special"))


def stock(log):
    """Keep the next videos ready, so a voice or render outage does not stop the next posts."""
    if gh("release", "view", BUFFER).returncode:
        gh("release", "create", BUFFER, "--title", BUFFER, "--notes", "Simran videos made ahead of time", "--latest=false")
    have = gh("release", "view", BUFFER, "--json", "assets", "-q", ".assets[].name").stdout.split()
    upcoming = [episodes(p)[(count(log, p) + k) % len(episodes(p))] for k in range(AHEAD) for p in FILES]
    today = dt.datetime.now(IST).date().isoformat()
    path = HERE / "specials.json"
    if path.exists():
        upcoming = [e for e in json.loads(path.read_text(encoding="utf-8"))["episodes"] if e["date"] >= today] + upcoming
    for ep in upcoming:
        if asset(ep) in have:
            continue
        try:
            path = video(ep)
            named = path.with_name(asset(ep))
            path.replace(named)
            r = gh("release", "upload", BUFFER, str(named), "--clobber")
            print("stocked" if r.returncode == 0 else f"could not store: {r.stderr[:200]}", named.name, flush=True)
        except Exception as e:
            print("warning: stock failed:", str(e)[:200])


def alert(title, body):
    """One open GitHub issue per problem; GitHub emails the owner."""
    open_ = gh("issue", "list", "--state", "open", "--search", f'"{title}" in:title', "--json", "number", "-q", ".[0].number // empty").stdout.strip()
    if not open_:
        gh("issue", "create", "--title", title, "--body", body)


def fresh(stamp):
    """True for something put up in the last two days (Meta writes +0000, Python 3.12 reads it)."""
    return dt.datetime.now(dt.timezone.utc) - dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S%z") < dt.timedelta(days=2)


def page_token():
    """Reels on the Page need the Page's own token, which the account token can fetch."""
    from myra import facebook, guard, settings
    page, token = settings.secret("FB_PAGE_ID"), settings.secret("IG_ACCESS_TOKEN")
    if page and token:
        try:
            r = guard.request("GET", f"{facebook.GRAPH}/{facebook._v()}/{page}", params={"fields": "access_token"},
                              headers={"Authorization": "Bearer " + token}).json()
            if r.get("access_token"):
                os.environ["FB_PAGE_ACCESS_TOKEN"] = r["access_token"]
        except Exception as e:  # the Page token saved in the secrets is the fallback
            print(f"warning: page token: {str(e)[:150]}")


def on_instagram(caption):
    from myra import instagram
    for m in instagram.recent(25):
        if (m.get("caption") or "").strip() == caption.strip() and fresh(m["timestamp"]):
            return m.get("permalink") or m["id"]


def on_facebook(caption):
    from myra import facebook, settings
    page_token()
    got = facebook._call("GET", f"{settings.secret('FB_PAGE_ID')}/video_reels", fields="id,description,created_time", limit=25)
    for v in got.get("data", []):
        if (v.get("description") or "").strip() == caption.strip() and fresh(v["created_time"]):
            return f"https://www.facebook.com/reel/{v['id']}"


def to_instagram(file, caption):
    from myra import instagram
    cid = instagram.create_video(file, "reel", caption)
    instagram.wait(cid, tries=60)
    mid = instagram.publish(cid)
    try:
        return instagram.permalink(mid) or mid
    except Exception:
        return mid  # it is up; a missing link must not cause a second post


def to_facebook(file, caption):
    from myra import facebook
    page_token()
    return facebook.post_reel(file, caption, tries=60)["link"]


def send(name, look, put, file, caption):
    """Up to three tries, each one first checking that an earlier try did not in fact succeed."""
    for attempt in (1, 2, 3):
        try:
            try:
                found = look(caption)
            except Exception as e:
                if attempt > 1:
                    raise  # after a failed try, never post without being able to check
                print(f"warning: could not list {name}: {str(e)[:200]}")
                found = None
            link = found or put(file, caption)
            print(name, link, flush=True)
            return link
        except Exception as e:
            print(f"{name} try {attempt} failed: {str(e)[:300]}", flush=True)
            error = str(e)[:300]
            if "did not finish processing" in error:
                break  # it may still go up; a later run looks first, so nothing is sent twice
            time.sleep(90 * attempt)
    raise RuntimeError(f"{name}: {error}")


def key_warning():
    from myra import instagram, settings
    left = instagram.lifetime(settings.secret("IG_ACCESS_TOKEN")).get("hours_left")
    if left is not None and left < 240:
        alert("Simran: the Instagram token expires soon", f"Meta says the token stops working in about {left // 24} days. "
              "Make a new long-lived token and update the IG_ACCESS_TOKEN secret, or all posting stops.")


def verify(log):
    """Read-only: can both accounts be reached, and is the last posted reel found again? Nothing is posted."""
    from myra import instagram, settings
    last = [i for i in log if i.get("instagram") and i.get("facebook")][-1]
    ep, caption = episode_for(last)
    print("account:", instagram.verify().get("username"))
    print("token:", instagram.lifetime(settings.secret("IG_ACCESS_TOKEN")))
    print("quota:", instagram.quota())
    ig, fb = on_instagram(caption), on_facebook(caption)
    print("instagram lookup:", ig, "| expected", last["instagram"])
    print("facebook lookup:", fb, "| expected", last["facebook"])
    if not (ig and fb):
        sys.exit("duplicate check could not find the last reel")


def main():
    now, log = dt.datetime.now(IST), load(STATE)
    slot = due(log, now)
    if "--check" in sys.argv:
        with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
            f.write(f"due={'yes' if slot else 'no'}\n")
        return print("due:", slot and slot[:2])
    from myra import db
    db.init()
    if "--verify" in sys.argv:
        return verify(log)
    if "--stock" in sys.argv:
        return stock(log)
    if "--now" in sys.argv:  # an extra reel on request: the next student tip, outside the two daily slots
        slot = now.date().isoformat(), "now", now
    if not slot:
        return print("Nothing is due.")
    date, name, at = slot
    item = next((i for i in log if i["date"] == date and i.get("slot", SLOTS[0]) == name), None)
    if item is None:
        item = {"n": count(log, POOLS[name]) + 1, "date": date, "slot": name, "pool": POOLS[name]}
    if special(date, name):
        item["special"] = True
    ep, caption = episode_for(item)
    file = video(ep)
    time.sleep(max(0, (at - dt.datetime.now(IST)).total_seconds()))
    failed = []
    for where, look, put in (("instagram", on_instagram, to_instagram), ("facebook", on_facebook, to_facebook)):
        if item.get(where):
            continue
        try:
            item[where] = send(where, look, put, file, caption)
            item["at"] = dt.datetime.now(IST).isoformat(timespec="seconds")
            if item not in log:
                log.append(item)
            save(log)
        except Exception as e:
            failed.append(str(e))
    try:
        key_warning()
    except Exception as e:
        print("warning: token check failed:", str(e)[:200])
    if not failed:
        return stock(log)
    if failed:
        alert("Simran: a reel could not be posted", f"Slot {date} {name}, episode {ep['day']}.\n\n" + "\n".join(failed) +
              "\n\nLater runs keep trying for six hours. Run log: " +
              f"https://github.com/{os.environ.get('GITHUB_REPOSITORY')}/actions/runs/{os.environ.get('GITHUB_RUN_ID')}")
        sys.exit("; ".join(failed))


if __name__ == "__main__":
    main()
