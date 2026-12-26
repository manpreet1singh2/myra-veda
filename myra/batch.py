"""Stage 4: the first batch (10 photos and 3 moving shots) made on Kaggle's free GPU, checked against the locked face, and
laid out for one combined approval. Nothing here posts anything.

    python -m myra.batch make      starts the private Kaggle script
    python -m myra.batch wait      waits for it to finish
    python -m myra.batch pull DIR  brings the files into DIR
    python -m myra.batch review DIR OUT   face-checks every file and writes OUT/report.json next to the files

The ten shots are generic concept shots of an original fictional character (no real brand, no real person, no claim that she
visited a real place). They span 4 outfits, 4 kinds of light and 5 settings, which is what the go-live check asks for.
"""
import json
import shutil
import sys
import time
from pathlib import Path

from . import backends, db, identity, kaggle, pipeline, prompts, settings

MOTION = ("A gentle, natural, realistic moving shot: she breathes and turns her head slightly, a light breeze moves her hair and clothes, "
          "the camera drifts slowly closer. Same woman, same face, same outfit and place throughout, no sudden changes")

SHOTS = [
    {"scene": "standing on a sunlit marble terrace of a heritage hotel, one hand on a carved stone railing", "outfit": "an ivory silk kurta set with a fine tonal embroidered border",
     "hair": "long hair loose in soft waves", "jewellery": "small gold jhumka earrings", "camera": "medium portrait from the waist up, 50mm lens, natural expression", "light": "soft early window light"},
    {"scene": "seated at a quiet window table in a sunny cafe, a ceramic cup and a notebook in front of her", "outfit": "a cream knit top and wide tailored trousers",
     "hair": "hair in a low relaxed bun", "jewellery": "thin gold hoop earrings", "camera": "candid three-quarter view, slight movement, 50mm lens", "light": "clear diffused daylight"},
    {"scene": "walking slowly along a palm-lined seaside promenade at golden hour, looking out at the water", "outfit": "a flowing sage-green linen dress",
     "hair": "long hair moving in the breeze", "jewellery": "a delicate gold chain", "camera": "wide establishing frame, full figure, 35mm lens", "light": "low warm golden-hour side light"},
    {"scene": "standing in a bright modern art gallery in front of a large abstract canvas, hands clasped behind her back", "outfit": "a black sleeveless tailored jumpsuit",
     "hair": "sleek long hair behind the shoulders", "jewellery": "small pearl studs", "camera": "seated or leaning full-length composition, 35mm lens", "light": "clear diffused daylight"},
    {"scene": "at a long candle-lit dinner table in an elegant restaurant, a glass of water in her hand, smiling softly", "outfit": "a deep emerald satin evening dress",
     "hair": "hair pinned back with a few loose strands", "jewellery": "gold drop earrings", "camera": "close portrait, 85mm lens, shallow depth of field, soft eye contact", "light": "warm practical lamps and soft shadows"},
    {"scene": "on a hotel balcony at sunrise with a view of low rooftops, holding a cup of tea", "outfit": "a soft white cotton set and a light shawl",
     "hair": "long hair loose and slightly tousled", "jewellery": "no jewellery except a thin gold ring", "camera": "medium portrait from the waist up, 50mm lens, natural expression", "light": "soft early window light"},
    {"scene": "waiting in a bright airport lounge with a small leather travel bag beside her, reading a paperback", "outfit": "a camel trench coat over a cream knit and straight trousers",
     "hair": "hair in a neat low ponytail", "jewellery": "small gold studs", "camera": "candid three-quarter view, slight movement, 50mm lens", "light": "clear diffused daylight"},
    {"scene": "standing in a quiet courtyard garden with flowering shrubs and a stone fountain", "outfit": "an ivory silk kurta set with a fine tonal embroidered border",
     "hair": "long hair in a loose side braid", "jewellery": "small gold jhumka earrings", "camera": "wide establishing frame, full figure, 35mm lens", "light": "low warm golden-hour side light"},
    {"scene": "browsing shelves in a calm independent bookshop, one book open in her hands", "outfit": "a cream knit top and wide tailored trousers",
     "hair": "hair behind the ears, long and straight", "jewellery": "thin gold hoop earrings", "camera": "close portrait, 85mm lens, shallow depth of field, soft eye contact", "light": "clear diffused daylight"},
    {"scene": "standing by a tall window in a quiet hotel suite in the evening, city lights softly out of focus behind her", "outfit": "a deep emerald satin evening dress",
     "hair": "long hair in soft waves over one shoulder", "jewellery": "gold drop earrings", "camera": "medium portrait from the waist up, 50mm lens, natural expression", "light": "warm practical lamps and soft shadows"},
]
VIDEOS_FROM = [1, 3, 5]      # the moving shots are made from these photos


def jobs(part="all") -> list:
    """part: photos = the 10 photos; videos = the 3 source photos again (same seeds) and their moving shots; all = both."""
    cfg = settings.cfg()["image"]
    out = []
    for i, s in enumerate(SHOTS):
        if part == "videos" and (i + 1) not in VIDEOS_FROM:
            continue
        out.append({"id": f"photo{i + 1}", "kind": "image", "seed": 41000 + i * 37, "prompt": prompts.shot(s), "width": cfg["width"], "height": cfg["height"]})
    if part != "photos":
        for n in VIDEOS_FROM:
            out.append({"id": f"video{n}", "kind": "motion", "from": f"photo{n}", "seed": 42000 + n, "prompt": MOTION, "seconds": 3.0, "size": [480, 832], "steps": 12})
    return out


def make(part="all") -> dict:
    c = kaggle.check()
    if not c["ready"]:
        raise kaggle.KaggleError("; ".join(c["problems"]))
    bad = identity.verify_lock()
    if bad or not identity.locked():
        raise kaggle.KaggleError("Lock the face first" + (": " + "; ".join(bad) if bad else ""))
    refs = [r for r in pipeline._references() if Path(r).exists()]
    if not refs:
        raise kaggle.KaggleError("No face references found")
    j = jobs(part)
    d = kaggle.build(j, refs)
    out = kaggle._run(["kernels", "push", "-p", str(d)], timeout=900)
    db.log("info", "kaggle", f"Started the first batch ({part}) on Kaggle: {len(j)} jobs")
    return {"started": True, "jobs": len(j), "references": [Path(r).name for r in refs], "kaggle_said": out.strip()[-300:]}


def review(src, out) -> dict:
    """Checks each photo and each clip against the locked face and copies them, with report.json, into the output folder. Failures are kept so a person can see why."""
    src, out = Path(src), Path(out)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    rep = {}
    for p in sorted(src.glob("photo*.png"), key=lambda x: int(x.stem[5:])):
        r = identity.check(identity.read(p))
        rep[p.name] = {"kind": "photo", "verdict": r["verdict"], "similarity": r.get("similarity"), "geometry": r.get("geometry"), "reasons": r.get("reasons", [])}
        shutil.copy(p, out / p.name)
    for p in sorted(src.glob("video*.mp4"), key=lambda x: int(x.stem[5:])):
        r = identity.check_video(p)
        rep[p.name] = {"kind": "video", "verdict": r["verdict"], "similarity": r.get("similarity"), "lowest": r.get("lowest"), "reasons": r.get("reasons", [])}
        shutil.copy(p, out / p.name)
    for i in range(1, len(SHOTS) + 1):
        rep.setdefault(f"photo{i}.png", {"kind": "photo", "verdict": "missing", "reasons": ["Kaggle did not return this picture"]})
    for n in VIDEOS_FROM:
        rep.setdefault(f"video{n}.mp4", {"kind": "video", "verdict": "missing", "reasons": ["Kaggle did not return this clip"]})
    count = lambda k, v: sum(1 for x in rep.values() if x["kind"] == k and x["verdict"] in v)
    summary = {"photos_pass_or_review": count("photo", ("pass", "review")), "photos_fail": count("photo", ("fail",)), "photos_missing": count("photo", ("missing",)),
               "videos_pass_or_review": count("video", ("pass", "review")), "videos_fail": count("video", ("fail",)), "videos_missing": count("video", ("missing",)),
               "note": "Nothing is approved or posted. A person looks at every file; 'review' means the software cannot judge it alone."}
    (out / "report.json").write_text(json.dumps({"summary": summary, "files": rep}, indent=2), encoding="utf-8")
    return summary


def main(argv):
    db.init()
    cmd = argv[0] if argv else ""
    if cmd == "make":
        r = make(argv[1] if len(argv) > 1 else "all")
    elif cmd == "wait":
        time.sleep(90)             # right after a push Kaggle can still show the previous run as complete
        r = kaggle.wait(int(argv[1]) if len(argv) > 1 else 120)
    elif cmd == "pull":
        r = kaggle.pull(argv[1])
    elif cmd == "merge" and len(argv) == 3:
        r = {"copied": [p.name for p in Path(argv[1]).glob("*.mp4") if shutil.copy(p, Path(argv[2]) / p.name)]}
    elif cmd == "review" and len(argv) == 3:
        r = review(argv[1], argv[2])
    else:
        raise ValueError("Use: make | wait [minutes] | pull DIR | merge FROM INTO | review DIR OUT")
    print(json.dumps(r, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (RuntimeError, ValueError) as e:
        sys.exit(f"Stopped: {e}")
