"""Posts today's finished videos to Instagram with the studio's own publishing code. Usage: python post.py"""
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from myra import db, hourly  # noqa: E402


def main():
    db.init()
    day, failed = HERE / "output" / dt.date.today().isoformat(), []
    jobs = []
    for meta in day.glob("curiosity/*/metadata.json"):
        m = json.loads(meta.read_text(encoding="utf-8"))["metadata"]
        caption = f'{m.get("description", m.get("title", ""))}\n\nAI-generated voiceover.\n\n{" ".join(m.get("hashtags", []))}'
        jobs.append(("fact reel", hourly.post_reel, meta.parent / "final.mp4", caption))
    tech = day / "tech_jobs"
    if (tech / "final.mp4").exists():
        caption = (tech / "caption.txt").read_text(encoding="utf-8")[:2200]
        jobs += [("jobs reel", hourly.post_reel, tech / "final.mp4", caption), ("jobs photo", hourly.post_photo, tech / "post.jpg", caption)]
    if not jobs:
        sys.exit("Nothing was made today; nothing posted.")
    for name, send, file, caption in jobs:
        try:
            print(name, send(file, caption))
        except Exception as e:  # one failing must not stop the others
            failed.append(name)
            print(f"{name} failed: {str(e)[:300]}")
    if failed:
        sys.exit(f"Failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
