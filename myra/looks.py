"""Turns the owner's OWN Pinterest look boards into outfit and video-look ideas for Myra.

Only TEXT (title, description, alt text) is read, from boards in the owner's own account, through the official API v5. No picture is downloaded, copied or
reposted, so no other person's face or photo can ever reach a post: every image is still made with Myra's locked master face. Each idea is rewritten into a
generic, unbranded, fully covered outfit line in the style of fashion/wardrobe.yaml, or into a short video-look line (light, camera move, colour grade).

Boards (names can be changed with the env vars PINTEREST_LOOKS_BOARD / PINTEREST_VIDEO_BOARD): "Myra Looks" for clothes, "Myra Video Looks" for reels.
No Pinterest access yet? Write one idea per line in fashion/look_ideas.txt (start a line with "video:" for a video look); it is read the same way.

    python -m myra.looks sync     # read the boards, write fashion/pinterest_looks.yaml
    python -m myra.looks show     # print what is stored
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import yaml

from . import guard, settings

OUT = "fashion/pinterest_looks.yaml"
INBOX = "fashion/look_ideas.txt"
MAX_OUTFITS, MAX_VIDEO = 60, 40

def _board_names():
    return (os.environ.get("PINTEREST_LOOKS_BOARD") or "Myra Looks").strip(), (os.environ.get("PINTEREST_VIDEO_BOARD") or "Myra Video Looks").strip()

# ---------- vocabulary -------------------------------------------------------------------------------------------------------------------------
COLOURS = ["ivory", "cream", "ecru", "white", "black", "camel", "sand", "beige", "taupe", "grey", "charcoal", "navy", "blue", "sage", "olive", "emerald", "green",
           "burgundy", "maroon", "terracotta", "rust", "peach", "blush", "pink", "gold", "champagne", "mustard", "brown", "espresso", "lavender", "lilac", "red", "teal"]
FABRICS = ["silk", "satin", "linen", "cotton", "wool", "cashmere", "velvet", "chiffon", "organza", "chanderi", "chikankari", "crepe", "tweed", "denim", "knit",
           "poplin", "georgette", "banarasi", "bandhani", "khadi", "pashmina", "brocade", "tissue"]
GARMENTS = {"saree": "sari", "sari": "sari", "lehenga": "lehenga", "anarkali": "anarkali", "kurta": "kurta set", "kurti": "kurta set", "salwar": "salwar suit",
            "sharara": "sharara set", "kaftan": "kaftan", "blazer": "blazer", "suit": "tailored suit", "trench": "trench coat", "coat": "coat", "overcoat": "overcoat",
            "jacket": "jacket", "cardigan": "cardigan", "jumpsuit": "jumpsuit", "co-ord": "co-ord set", "coord": "co-ord set", "dress": "midi dress", "gown": "gown",
            "skirt": "midi skirt", "trousers": "trousers", "pants": "trousers", "shirt": "shirt", "blouse": "blouse", "sweater": "jumper", "jumper": "jumper",
            "turtleneck": "turtleneck", "waistcoat": "waistcoat", "bandhgala": "bandhgala jacket", "dupatta": "dupatta", "shawl": "shawl", "leggings": "leggings"}
BANDS = {"cold": ["coat", "overcoat", "shearling", "wool", "cashmere", "turtleneck", "velvet", "winter", "knit", "jumper", "sweater", "pashmina"],
         "cool": ["blazer", "trench", "jacket", "cardigan", "tweed", "autumn", "layered", "suit", "shawl"],
         "mild": ["spring", "shirt", "skirt", "trousers", "jumpsuit"],
         "warm": ["linen", "cotton", "midi", "kurta", "chikankari", "chanderi", "summer", "poplin"],
         "hot": ["kaftan", "linen", "cotton", "summer", "resort", "chikankari"]}
OCCASIONS = {"festive": ["wedding", "festive", "lehenga", "sari", "saree", "anarkali", "diwali", "sangeet", "sharara"],
             "evening": ["evening", "gown", "cocktail", "party", "velvet", "satin"], "dinner": ["dinner", "date night"],
             "business": ["office", "work", "business", "blazer", "suit", "bandhgala", "workwear"], "fitness": ["gym", "yoga", "pilates", "workout", "training"],
             "resort": ["resort", "beach", "vacation", "kaftan", "holiday"], "travel": ["travel", "airport", "trench", "coat", "jumpsuit"],
             "morning": ["robe", "pyjama", "loungewear", "brunch"], "study": ["campus", "casual", "smart casual"], "day": ["day", "casual", "street", "shirt"]}
LIGHT = ["golden hour", "blue hour", "soft window light", "candlelight", "overcast light", "morning light", "warm lamp light", "soft daylight", "sunset glow"]
CAMERA = ["slow push-in", "slow pan", "tracking shot", "handheld", "close-up", "wide shot", "slow tilt", "orbit", "over-the-shoulder", "mirror shot", "walking shot"]
GRADE = ["film grain", "warm tones", "muted tones", "pastel tones", "high contrast", "soft contrast", "cinematic", "vintage", "clean and bright", "moody"]
MOTION = ["slow motion", "fabric flowing", "hair moving gently", "turning slowly", "walking slowly", "pouring tea", "adjusting a cuff", "sitting by a window"]

# Anything revealing, or about a body or a real person's looks, is never turned into an idea. The wardrobe stays fully covered.
BLOCK = re.compile(r"\b(bikini|lingerie|swimsuit|swimwear|bodysuit|bodycon|backless|cleavage|plunging|see[- ]?through|sheer top|crop(ped)? top|micro|mini ?(skirt|dress)|"
                   r"thong|topless|nude|naked|sexy|seductive|hot girl|thigh[- ]?high|low[- ]?cut|strapless|bralette|bra\b|underwear|corset top)\b")
BRANDS = re.compile(r"\b(zara|h&m|gucci|prada|chanel|dior|louis vuitton|lv|nike|adidas|puma|fabindia|manyavar|sabyasachi|manish malhotra|anita dongre|biba|w for woman|"
                    r"max|myntra|ajio|amazon|shein|asos|mango|uniqlo|burberry|hermes|versace|balenciaga|fendi|armani|ralph lauren|calvin klein|tommy|levi'?s|ebay|etsy)\b")
PEOPLE = re.compile(r"\b(beautiful|gorgeous|pretty|stunning|hot|cute|girls?|women|woman|lady|ladies|model|models|her|she|face|body|figure|curvy|slim|influencer)\b")

def _clean(text):
    t = re.sub(r"https?://\S+|www\.\S+", " ", text or "")
    t = re.sub(r"[#@]\w+", " ", t.lower())
    t = BRANDS.sub(" ", t)
    t = PEOPLE.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()

def _first(words, t):
    return next((w for w in words if re.search(rf"\b{re.escape(w)}\b", t)), None)

def _all(words, t, n=3):
    return [w for w in words if re.search(rf"\b{re.escape(w)}\b", t)][:n]

def _pick(table, t, default):
    got = [k for k, v in table.items() if any(re.search(rf"\b{re.escape(w)}\b", t) for w in v)]
    return got or default

# ---------- turning text into ideas ------------------------------------------------------------------------------------------------------------
def outfit_from_text(raw):
    """One generic, unbranded outfit line for a pin's text, or None if the pin is not about clothes (or is not suitable)."""
    if BLOCK.search((raw or "").lower()):
        return None
    t = _clean(raw)
    found = sorted((m.start(), v) for k, v in GARMENTS.items() for m in [re.search(rf"\b{re.escape(k)}s?\b", t)] if m)
    garments = list(dict.fromkeys(v for _, v in found))
    if not garments:
        return None
    colour, fabric = _first(COLOURS, t), _first(FABRICS, t)
    main = " ".join(x for x in (colour, fabric, garments[0]) if x)
    second = next((g for g in garments[1:] if not set(g.split()) & set(garments[0].split()) and not ("coat" in g and "coat" in garments[0])), None)
    desc = main + ((" with " + (second if second.endswith("s") and not second.endswith("ss") else ("an " if second[0] in "aeiou" else "a ") + second)) if second else "")
    bands = [b for b in ("cold", "cool", "mild", "warm", "hot") if any(re.search(rf"\b{re.escape(w)}\b", t) for w in BANDS[b])] or ["mild", "warm"]
    occasions = _pick(OCCASIONS, t, ["day"])
    return {"description": desc, "bands": bands, "occasions": occasions}

def video_look_from_text(raw):
    """A short video-look line (light, camera, grade, motion) or None."""
    if BLOCK.search((raw or "").lower()):
        return None
    t = _clean(raw)
    parts = _all(LIGHT, t, 1) + _all(CAMERA, t, 1) + _all(GRADE, t, 2) + _all(MOTION, t, 1)
    return ", ".join(parts) if len(parts) >= 2 else None

def _groq(prompt):
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        return None
    try:
        r = guard.request("POST", "https://api.groq.com/openai/v1/chat/completions", headers={"Authorization": f"Bearer {key}"}, timeout=40,
                          json={"model": "llama-3.3-70b-versatile", "temperature": 0.3, "max_tokens": 60, "messages": [{"role": "user", "content": prompt}]})
        return r.json()["choices"][0]["message"]["content"].strip().strip('"').splitlines()[0]
    except Exception:
        return None

def polish(desc, raw):
    """Optional: Groq rewrites the line in wardrobe.yaml's voice. The answer must pass the same filters, or the plain line is kept."""
    out = _groq("Rewrite this as ONE generic, unbranded, fully covered outfit description of at most 22 words, in the style "
                f"'ivory silk shirt tucked into high-waisted camel wool trousers, slim leather belt'. No people, no brands. Notes: {raw[:300]}")
    if out and 4 <= len(out.split()) <= 28 and not BLOCK.search(out.lower()) and not BRANDS.search(out.lower()) and not PEOPLE.search(out.lower()):
        return out.rstrip(".")
    return desc

# ---------- reading the sources ----------------------------------------------------------------------------------------------------------------
def _board_id(pinterest, name):
    mark = None
    while True:
        j = pinterest.call("GET", "boards", params={"page_size": 100, **({"bookmark": mark} if mark else {})})
        for b in j.get("items", []):
            if b.get("name", "").strip().lower() == name.lower():
                return b["id"]
        mark = j.get("bookmark")
        if not mark:
            return None

def _board_pins(pinterest, name, limit=50):
    bid = _board_id(pinterest, name)
    if not bid:
        return []
    out, mark = [], None
    while len(out) < limit:
        j = pinterest.call("GET", f"boards/{bid}/pins", params={"page_size": 50, **({"bookmark": mark} if mark else {})})
        out += j.get("items", [])
        mark = j.get("bookmark")
        if not mark:
            break
    return [{"id": str(p["id"]), "text": " . ".join(x for x in (p.get("title"), p.get("description"), p.get("alt_text")) if x)} for p in out[:limit]]

def _inbox():
    f = Path(settings.ROOT) / INBOX
    outfits, video = [], []
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            (video if line.lower().startswith("video:") else outfits).append(
                {"id": "idea-" + hashlib.sha1(line.encode()).hexdigest()[:10], "text": line.split(":", 1)[1] if line.lower().startswith("video:") else line})
    return outfits, video

def _stored():
    f = Path(settings.ROOT) / OUT
    if not f.exists():
        return {"outfits": [], "video_looks": []}
    d = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
    return {"outfits": d.get("outfits") or [], "video_looks": d.get("video_looks") or []}

def sync(pinterest=None, limit=50):
    """Reads the boards (and the text file), adds new ideas, keeps old ones. Returns what was added. A Pinterest problem never stops the text file."""
    data, added, notes = _stored(), {"outfits": 0, "video_looks": 0}, []
    have_o, have_v = {o["id"] for o in data["outfits"]}, {v["id"] for v in data["video_looks"]}
    o_pins, v_pins = [], []
    try:
        if pinterest is None:
            from . import pinterest
        ob, vb = _board_names()
        o_pins, v_pins = _board_pins(pinterest, ob, limit), _board_pins(pinterest, vb, limit)
        if not o_pins and not v_pins:
            notes.append(f"no pins found in the boards '{ob}' / '{vb}' (missing board, or no read access yet)")
    except Exception as e:
        notes.append(f"Pinterest not read: {e}")
    io, iv = _inbox()
    for p in o_pins + io:
        pid = ("pin-" + p["id"]) if not p["id"].startswith("idea-") else p["id"]
        if pid in have_o:
            continue
        o = outfit_from_text(p["text"])
        if o:
            o.update(id=pid, description=polish(o["description"], _clean(p["text"])))
            data["outfits"].append(o)
            have_o.add(pid)
            added["outfits"] += 1
    for p in v_pins + iv:
        pid = ("pin-" + p["id"]) if not p["id"].startswith("idea-") else p["id"]
        if pid in have_v:
            continue
        v = video_look_from_text(p["text"])
        if v:
            data["video_looks"].append({"id": pid, "look": v})
            have_v.add(pid)
            added["video_looks"] += 1
    data["outfits"], data["video_looks"] = data["outfits"][-MAX_OUTFITS:], data["video_looks"][-MAX_VIDEO:]
    f = Path(settings.ROOT) / OUT
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("# Written by python -m myra.looks sync from the owner's own Pinterest boards (text only) and fashion/look_ideas.txt. Safe to edit by hand.\n"
                 + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=200), encoding="utf-8")
    return {**added, "total_outfits": len(data["outfits"]), "total_video_looks": len(data["video_looks"]), "notes": notes}

# ---------- used by the rest of the studio ---------------------------------------------------------------------------------------------------
def outfits():
    """Extra wardrobe entries, same shape as fashion/wardrobe.yaml. Safe to call when nothing was synced."""
    return [o for o in _stored()["outfits"] if o.get("id") and o.get("description") and o.get("bands") and o.get("occasions")]

def video_looks():
    return [v["look"] for v in _stored()["video_looks"] if v.get("look")]

MOVES = {"slow push-in": 0, "close-up": 0, "slow tilt": 0, "wide shot": 1, "slow pan": 2, "tracking shot": 2, "walking shot": 2, "orbit": 3, "handheld": 3}
GRADES = {"warm tones": "colorbalance=rs=0.06:bs=-0.06", "muted tones": "eq=saturation=0.85", "pastel tones": "eq=saturation=0.8:brightness=0.03",
          "high contrast": "eq=contrast=1.12", "soft contrast": "eq=contrast=0.95", "film grain": "noise=alls=8:allf=t", "cinematic": "eq=contrast=1.08:saturation=0.92",
          "vintage": "colorbalance=rs=0.05:bs=-0.05,eq=saturation=0.85", "moody": "eq=brightness=-0.04:contrast=1.08", "clean and bright": "eq=brightness=0.03:saturation=1.05"}

def video_style(day):
    """For zoomreel: today's saved video look as {"move": 0-3 or None, "grade": an ffmpeg filter or ""}. Any problem or nothing saved gives no change at all."""
    try:
        every = video_looks()
        if not every or os.environ.get("LOOKS_STYLE") == "NO":
            return {"move": None, "grade": ""}
        look = every[day % len(every)]
        move = next((m for k, m in MOVES.items() if k in look), None)
        if move == 2 and day % 2:
            move = 3
        return {"move": move, "grade": ",".join(GRADES[k] for k in GRADES if k in look)}
    except Exception:
        return {"move": None, "grade": ""}

def main(argv=None):
    a = (argv if argv is not None else sys.argv[1:]) or ["show"]
    if a[0] == "sync":
        print(json.dumps(sync(), indent=2, ensure_ascii=False))
    elif a[0] == "show":
        print(json.dumps(_stored(), indent=2, ensure_ascii=False))
    else:
        raise SystemExit("usage: python -m myra.looks sync|show")

if __name__ == "__main__":
    main()
