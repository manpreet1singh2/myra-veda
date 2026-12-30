"""Daily tech jobs post (1080x1080) and reel, built only from real listings (Jobicy public API). Posts nothing.
Usage: .venv/bin/python tech_jobs.py"""
import copy
import datetime as dt
import html
import re

import requests
from PIL import Image, ImageDraw, ImageFont

from src.assemble import assemble
from src.captions import build_captions
from src.config import channel_config
from src.utils import ffprobe_duration, save_json
from src.visuals import gather_visuals
from src.voiceover import synthesize

TECH = re.compile(r"developer|engineer|devops|data|software|frontend|backend|full.?stack|\bqa\b|security|cloud", re.I)
OPEN_TO_INDIA = re.compile(r"anywhere|apac|asia|india", re.I)
FONT = next((f for f in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf") if __import__("os").path.exists(f)), None)


def jobs(n=4):
    r = requests.get("https://jobicy.com/api/v2/remote-jobs", params={"count": 100, "industry": "dev"}, timeout=30, headers={"User-Agent": "daily-jobs"})
    r.raise_for_status()
    out, companies = [], set()
    for j in sorted(r.json().get("jobs", []), key=lambda j: not OPEN_TO_INDIA.search(j.get("jobGeo", ""))):  # open to India first
        title, company = html.unescape(j.get("jobTitle", "")), html.unescape(j.get("companyName", ""))
        geo = html.unescape(j.get("jobGeo", ""))
        if TECH.search(title) and not re.search(r"based only", title, re.I) and company not in companies:
            companies.add(company)
            out.append({"title": title, "company": company, "geo": geo, "url": j["url"]})
        if len(out) == n:
            break
    if not out:
        raise SystemExit("No matching listings today; nothing made.")
    return out


def card(items, path):
    im = Image.new("RGB", (1080, 1080), (14, 18, 28))
    d = ImageDraw.Draw(im)
    big, mid, small = (ImageFont.truetype(FONT, s) for s in (64, 36, 28))

    def fit(text, font):
        while d.textlength(text, font=font) > 940:
            text = text[:-2].rstrip() + "…"
        return text

    d.text((70, 70), "Remote Tech Jobs", font=big, fill=(6, 214, 160))
    d.text((70, 150), dt.date.today().strftime("%d %B %Y"), font=small, fill=(170, 178, 195))
    for i, j in enumerate(items):
        y = 240 + i * 180
        d.text((70, y), fit(j["title"], mid), font=mid, fill="white")
        d.text((70, y + 52), fit(f'{j["company"]}  |  {j["geo"]}', small), font=small, fill=(170, 178, 195))
    d.text((70, 1000), "Source: Jobicy. Apply links in caption.", font=small, fill=(120, 130, 150))
    im.save(path, quality=93)


def main():
    cfg = copy.deepcopy(channel_config("curiosity"))
    cfg["channel"]["visual_style"] = "software developer working on laptop"
    items = jobs()
    out = cfg_dir = __import__("pathlib").Path("output") / dt.date.today().isoformat() / "tech_jobs"
    out.mkdir(parents=True, exist_ok=True)
    card(items, out / "post.jpg")
    text = "Here are today's remote tech jobs. " + " ".join(f'{j["title"]}, at {j["company"]}.' for j in items) + " Check the caption for apply links. Listings from Jobicy."
    voice = synthesize(cfg, text, out)
    cues = ["software developer laptop", "programmer typing code", "remote work home office", "team video call"]
    clips = gather_visuals(cfg, {"beats": [{"visual_cue": c} for c in cues]}, out, ffprobe_duration(voice))
    video = assemble(cfg, clips, voice, build_captions(cfg, voice, out, hook_title="Remote Tech Jobs Today"), out)
    caption = "Today's remote tech jobs (source: Jobicy)\n\n" + "\n".join(f'• {j["title"]} at {j["company"]}: {j["url"]}' for j in items) + "\n\n#techjobs #remotejobs #developerjobs #hiring"
    (out / "caption.txt").write_text(caption, encoding="utf-8")
    save_json(out / "jobs.json", items)
    print(out, video, sep="\n")


if __name__ == "__main__":
    main()
