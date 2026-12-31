#!/usr/bin/env python3
"""Render the Simran x Chandigarh reel series from episodes.json into videos/dayN.mp4 (1080x1920, 30 fps, H.264/AAC).

    python make_reels.py                 render every episode
    python make_reels.py --day 3         render one
    python make_reels.py --day 3 --preview 0,2,6,12   write PNG stills (no video) to preview/

Needs: skia-python, numpy, soundfile, edge-tts (internet for the voice), ffmpeg (env FFMPEG, PATH, or ./bin/ffmpeg).
No API keys are used. Voice: edge-tts hi-IN-SwaraNeural. Music is synthesised in this file.
"""
import argparse
import asyncio
import hashlib
import json
import math
import multiprocessing as mp
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import skia
import soundfile as sf

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from character import (Simran, pose_for, blend, ease, lerp, fill, line, rect, oval, col,  # noqa: E402
                       PLUM, PINK, GOLD, TEAL, CREAM, INK)
from scenes import SCENES, W, H  # noqa: E402

FPS, SR = 30, 48000
FONT_B, FONT_S = str(HERE / "fonts/Poppins-Bold.ttf"), str(HERE / "fonts/Poppins-SemiBold.ttf")
VOICE, RATE, PITCH = "hi-IN-SwaraNeural", "+8%", "+10Hz"
CACHE = HERE / ".cache"
CHAR_S, CHAR_X, CHAR_Y = 1.34, 540, 1372
LEAD, GAP, TAIL, MIN_LEN = .5, .22, 1.3, 15.2
TITLE_END = 3.0
FRAMINGS = {  # zoom, focus point in world, where the focus lands on screen
    "wide": (1.04, (540, 960), (540, 960)),
    "medium": (1.38, (540, 900), (540, 880)),
    "close": (1.95, (540, 700), (540, 790)),
}


def ffmpeg():
    for c in (os.environ.get("FFMPEG"), shutil.which("ffmpeg"), str(HERE / "bin/ffmpeg")):
        if c and Path(c).exists():
            return c
    sys.exit("ffmpeg not found (set FFMPEG)")


FF = ffmpeg()


# ------------------------------------------------------------------ voice
def tts(text, rate=RATE, pitch=PITCH):
    """Voice for one line: samples plus (start, end, word) timings in seconds."""
    CACHE.mkdir(exist_ok=True)
    key = hashlib.sha1(f"{VOICE}|{rate}|{pitch}|{text}|w".encode()).hexdigest()[:16]
    f, fw = CACHE / f"{key}.mp3", CACHE / f"{key}.json"
    if not (f.exists() and fw.exists()):
        import edge_tts

        async def go():
            data, words = b"", []
            try:
                com = edge_tts.Communicate(text, VOICE, rate=rate, pitch=pitch, boundary="WordBoundary")
            except TypeError:   # older edge-tts always sends word boundaries
                com = edge_tts.Communicate(text, VOICE, rate=rate, pitch=pitch)
            async for ch in com.stream():
                if ch["type"] == "audio":
                    data += ch["data"]
                elif ch["type"] == "WordBoundary":
                    a = ch["offset"] / 1e7
                    words.append((a, a + ch["duration"] / 1e7, ch["text"]))
            return data, words

        for attempt in range(4):
            try:
                data, words = asyncio.run(asyncio.wait_for(go(), 60))
                if data:
                    f.write_bytes(data)
                    fw.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
                    break
            except Exception as e:
                print("  tts retry", attempt, type(e).__name__, e)
                time.sleep(2 * (attempt + 1))
        else:
            sys.exit("edge-tts failed (needs internet)")
    r = subprocess.run([FF, "-v", "error", "-i", str(f), "-f", "f32le", "-ac", "1", "-ar", str(SR), "pipe:1"], capture_output=True)
    a = np.frombuffer(r.stdout, np.float32).copy()
    cut = 0
    loud = np.flatnonzero(np.abs(a) > .012)
    if len(loud):
        cut = max(0, loud[0] - int(.05 * SR))
        a = a[cut: loud[-1] + int(.09 * SR)]
    dur, off = len(a) / SR, cut / SR
    words = [(max(0.0, x - off), min(dur, y - off), w) for x, y, w in json.loads(fw.read_text(encoding="utf-8"))]
    return a, words or [(0.0, dur, text)]


def visemes(word):
    """Mouth shapes (open, wide, round) for one Devanagari word, in speaking order."""
    out = []
    for ch in word:
        if ch in "पफबभम":
            out.append((.0, 0, 0))
        elif ch in "ाआअ":
            out.append((1.0, .1, 0))
        elif ch in "िीइईेैएऐ":
            out.append((.5, 1.0, 0))
        elif ch in "ुूउऊ":
            out.append((.4, 0, 1.0))
        elif ch in "ोौओऔॉ":
            out.append((.8, 0, .9))
        elif "क" <= ch <= "ह":
            out.append((.45, .2, 0))
    return out or [(.55, .2, 0)]


def music(seconds, seed):
    """Light original groove: plucked pentatonic motif, soft pad, bass and shaker. Nothing sampled."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    out = np.zeros(n + SR * 3, np.float32)
    bpm = 102 + (seed % 4) * 4
    beat = 60 / bpm
    root = 196 * 2 ** (((seed * 5) % 7) / 12)
    scale = root * 2 ** (np.array([0, 2, 4, 7, 9, 12, 14, 16]) / 12)
    prog = [0, 5, 3, 4]

    def add(t0, sig, vol):
        i = int(t0 * SR)
        if 0 <= i < n:
            out[i:i + len(sig)] += (sig * vol)[: len(out) - i]

    def pluck(f, dur=.7):
        x = np.arange(int(dur * SR)) / SR
        return sum(np.sin(2 * np.pi * f * k * x) * np.exp(-x * (5 + 3 * k)) / k for k in range(1, 5)).astype(np.float32)

    def pad(f, dur):
        x = np.arange(int(dur * SR)) / SR
        env = np.minimum(1, x / .25) * np.minimum(1, (dur - x) / .3)
        return ((np.sin(2 * np.pi * f * x) + .5 * np.sin(2 * np.pi * f * 1.5 * x)) * env).astype(np.float32)

    xk = np.arange(int(.2 * SR)) / SR
    kick = (np.sin(2 * np.pi * (52 * xk + 8 * (1 - np.exp(-xk * 28)))) * np.exp(-xk * 16)).astype(np.float32)
    hat = (np.diff(rng.standard_normal(int(.04 * SR) + 1)) * np.exp(-np.arange(int(.04 * SR)) / SR * 110)).astype(np.float32)
    motif = [rng.integers(0, 8, 8) for _ in range(2)]
    for b in range(int(seconds / beat) + 2):
        t, bar = b * beat, b // 4
        deg = prog[bar % 4]
        if b % 4 == 0:
            add(t, pad(scale[deg] / 2, beat * 4), .16)
            add(t, pluck(scale[deg] / 4, 1.2), .5)
        if b % 2 == 0:
            add(t, kick, .55)
        add(t + beat / 2, hat, .18)
        for h in (0, 1):
            if rng.random() < (.8 if h == 0 else .45):
                add(t + h * beat / 2, pluck(scale[motif[bar % 2][(b % 4) * 2 + h]]), .22)
    out = out[:n]
    fade = int(min(1.2, seconds / 4) * SR)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out / max(1e-6, np.abs(out).max())


def whoosh(dur=.5):
    rng = np.random.default_rng(3)
    n = int(dur * SR)
    x = rng.standard_normal(n).astype(np.float32)
    k = np.ones(40) / 40
    x = np.convolve(x, k, "same")
    env = np.sin(np.linspace(0, np.pi, n)) ** 2
    return x * env


def loudnorm(src, dst, target=-14.0):
    base = [FF, "-hide_banner", "-nostats", "-i", str(src), "-af"]
    r = subprocess.run(base + [f"loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True)
    j = json.loads(r.stderr[r.stderr.rindex("{"): r.stderr.rindex("}") + 1])
    flt = (f"loudnorm=I={target}:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
           f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(src), "-af", flt, "-ar", str(SR), str(dst)], check=True)
    r = subprocess.run([FF, "-hide_banner", "-nostats", "-i", str(dst), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    last = [l for l in r.stderr.splitlines() if "I:" in l and "LUFS" in l]
    return last[-1].split("I:")[1].split("LUFS")[0].strip() if last else "?"


# ------------------------------------------------------------------ timeline
class Timeline:
    def __init__(self, ep):
        self.ep = ep
        cta = ep["cta"]
        items = [dict(l) for l in ep["lines"]] + [dict(say=cta["say"], text=cta["text"], action="wink", framing="wide", cta=True)]
        t, self.segs, parts = LEAD, [], []
        styles = {"laugh": ("+12%", "+22Hz"), "wink": ("+4%", "+16Hz"), "think": ("-2%", "+4Hz"),
                  "shrug": ("+5%", "+6Hz"), "heart": ("+0%", "+12Hz"), "wave": ("+12%", "+18Hz")}
        for it in items:
            a, words = tts(it["say"], *styles.get(it["action"], (RATE, PITCH)))
            it.update(start=t, end=t + len(a) / SR, audio=a, words=[(t + x, t + y, w) for x, y, w in words])
            self.segs.append(it)
            t = it["end"] + GAP
        self.cta_start = self.segs[-1]["start"] - .45
        self.total = max(self.segs[-1]["end"] + TAIL, MIN_LEN)
        n = int(self.total * SR)
        self.voice = np.zeros(n, np.float32)
        for it in self.segs:
            i = int(it["start"] * SR)
            self.voice[i:i + len(it["audio"])] += it["audio"][: n - i]
        self.voice *= .85 / max(1e-6, np.abs(self.voice).max())
        self.frames = int(round(self.total * FPS))
        # lip-sync: loudness envelope per frame, fast attack and slower release
        hop = SR // FPS
        rms = np.array([np.sqrt(np.mean(self.voice[i * hop: i * hop + 1440] ** 2) + 1e-12) for i in range(self.frames)])
        ref = max(np.percentile(rms[rms > .01], 85) if (rms > .01).any() else 1, 1e-4)
        m, cur = np.zeros(self.frames), 0.0
        for i, v in enumerate(rms):
            tgt = 0.0 if v < .012 else min(1.0, (v / ref) ** .8)
            cur = tgt if tgt > cur else cur + (tgt - cur) * .45
            m[i] = cur
        # mouth shape from the letters being spoken, loudness still sets how far it opens
        shape = np.zeros((self.frames, 3))
        shape[:, 0] = .6
        for it in self.segs:
            for a0, a1, w in it["words"]:
                v = visemes(w)
                for f in range(int(a0 * FPS), min(self.frames, int(a1 * FPS) + 1)):
                    shape[f] = v[min(len(v) - 1, int(max(0, f / FPS - a0) / max(.04, a1 - a0) * len(v)))]
        for f in range(1, self.frames):
            shape[f] = shape[f - 1] * .35 + shape[f] * .65
        self.mouth = [(float(min(1.0, m[f] * (.3 + .9 * shape[f, 0]))), float(shape[f, 1]), float(shape[f, 2]))
                      for f in range(self.frames)]
        # pose / camera / scroll curves per frame
        self.scroll, self.phase = np.zeros(self.frames), np.zeros(self.frames)
        self.walkamt = np.zeros(self.frames)
        s = ph = 0.0
        for f in range(self.frames):
            seg, _, k, prev = self.at(f / FPS)
            w = lerp(self.walk_of(prev), self.walk_of(seg), ease(k))
            self.walkamt[f] = w
            s += w * 300 / FPS
            ph += w * 2 * math.pi * 1.75 / FPS if w > .02 else 0
            self.scroll[f], self.phase[f] = s, ph

    @staticmethod
    def walk_of(seg):
        if seg.get("cta"):
            return 0.0
        return 1.0 if seg["action"] == "walk" else 0.0

    def at(self, t):
        idx = 0
        for i, s in enumerate(self.segs):
            if t >= s["start"] - .05:
                idx = i
        seg = self.segs[idx]
        prev = self.segs[max(0, idx - 1)]
        k = (t - (seg["start"] - .05)) / .4 if idx else 1.0
        return seg, idx, k, prev

    def pose(self, t, phase):
        seg, idx, k, prev = self.at(t)
        p = pose_for(seg["action"], t, phase)
        p["walk"] = self.walk_of(seg)
        if idx and k < 1:
            q = pose_for(prev["action"], t, phase)
            q["walk"] = self.walk_of(prev)
            kk = ease(k)
            p = blend(q, p, kk + .16 * math.sin(math.pi * kk) * kk)   # slight overshoot, like a real gesture
        return p

    def camera(self, t):
        keys = []
        for i, sg in enumerate(self.segs):
            ts = 0.0 if i == 0 else sg["start"] - .05
            fr = sg["framing"]
            if ts < TITLE_END and fr != "wide":      # keep the title area clear of her head
                if i == 0:
                    keys.append((0.0, "wide"))       # the first shot is always wide, then moves in
                ts = TITLE_END
            keys.append((ts, fr))
        j = max([i for i, k in enumerate(keys) if k[0] <= t] or [0])
        a = FRAMINGS[keys[j][1]]
        b = FRAMINGS[keys[j - 1][1]] if j else a
        e = ease((t - keys[j][0]) / .65) if j else 1.0
        seg = self.segs[self.at(t)[1]]
        z = lerp(b[0], a[0], e)
        fx, fy = lerp(b[1][0], a[1][0], e), lerp(b[1][1], a[1][1], e)
        ax, ay = lerp(b[2][0], a[2][0], e), lerp(b[2][1], a[2][1], e)
        z *= 1 + .025 * max(0, t - seg["start"]) / max(.5, seg["end"] - seg["start"])   # slow push-in on each line
        z *= 1 + .004 * math.sin(t * .9)
        # step her down while the title or the call-to-action card is on screen
        card = max(1 - ease((t - TITLE_END) / .5), ease((t - self.cta_start) / .5))
        z *= 1 + .1 * card
        return z, fx + 5 * math.sin(t * .6), fy + 3 * math.sin(t * .8 + 1), ax, ay + 95 * card


# ------------------------------------------------------------------ overlays
class Fonts:
    def __init__(self):
        self.cache = {}

    def get(self, path, size):
        k = (path, size)
        if k not in self.cache:
            self.cache[k] = skia.Font(skia.Typeface.MakeFromFile(path), size)
        return self.cache[k]


FONTS = Fonts()


def text_w(s, path, size):
    return FONTS.get(path, size).measureText(s)


def draw_text(c, s, x, y, path, size, color, a=255, align="center", stroke=None):
    f = FONTS.get(path, size)
    w = f.measureText(s)
    x0 = x - w / 2 if align == "center" else x
    if stroke:
        c.drawString(s, x0, y, f, line(stroke[0], stroke[1], a))
    c.drawString(s, x0, y, f, fill(color, a))
    return w


def wrap(s, path, size, maxw):
    words, lines_, cur = s.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if cur and text_w(t, path, size) > maxw:
            lines_.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines_.append(cur)
    return lines_


def chunk_text(text):
    out, cur = [], []
    for w in text.split():
        if cur and (len(" ".join(cur + [w])) > 21 or len(cur) >= 4):
            out.append(" ".join(cur))
            cur = []
        cur.append(w)
        if w[-1] in ",.?!;" and len(cur) >= 2:
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    if len(out) > 1 and len(out[-1]) < 6:
        out[-2] += " " + out.pop()
    return out


def subtitle_cues(tl):
    """(start, end, text, [time each word starts]) using the real speech timing."""
    cues = []
    for seg in tl.segs:
        spoken = seg["words"]
        lens = [max(1, len(w)) for _, _, w in spoken]
        total = sum(lens)

        def when(frac):
            acc = 0
            for (a, b, _), n in zip(spoken, lens):
                if acc + n >= frac * total:
                    return a + (b - a) * max(0.0, frac * total - acc) / n
                acc += n
            return spoken[-1][1]

        chunks = chunk_text(seg["text"])
        all_len = sum(len(w) for ch in chunks for w in ch.split())
        done = 0
        for ch in chunks:
            times = []
            for w in ch.split():
                times.append(when(done / all_len + 1e-4))
                done += len(w)
            cues.append((times[0] - .04, when(done / all_len) + .12, ch, times))
    for i in range(len(cues) - 1):
        a, b, x, tt = cues[i]
        cues[i] = (a, min(b, cues[i + 1][0]), x, tt)
    return cues


def draw_subtitle(c, cue, t):
    t0, _, text, times = cue
    size = 70
    ls = wrap(text, FONT_B, size, 820)
    lh = 86
    k = ease((t - t0) / .14)
    cx, cy = 540, 1515
    c.save()
    c.translate(cx, cy)
    c.scale(.86 + .14 * k, .86 + .14 * k)
    c.translate(-cx, -cy)
    f = FONTS.get(FONT_B, size)
    space = f.measureText(" ")
    n = 0
    for i, l in enumerate(ls):
        words = l.split()
        x = cx - f.measureText(l) / 2
        y = cy + (i - (len(ls) - 1) / 2) * lh + size * .34
        for w in words:
            ww = f.measureText(w)
            active = times[n] <= t and (n + 1 >= len(times) or t < times[n + 1])
            if active:
                c.drawRRect(skia.RRect.MakeRectXY(rect(x - 12, y - size * .86, x + ww + 12, y + size * .3), 20, 20), fill(PINK))
            else:
                c.drawString(w, x, y, f, line(PLUM, 14))
            c.drawString(w, x, y, f, fill(CREAM if active or times[n] > t else GOLD))
            x += ww + space
            n += 1
    c.restore()


def draw_progress(c, t, total):
    c.drawRect(rect(0, 0, W, 12), fill(PLUM, 150))
    c.drawRect(rect(0, 0, W * min(1, t / total), 12), fill(GOLD))


def draw_fireworks(c, t):
    """Bursts in the sky behind her, for occasion reels."""
    colours = (GOLD, PINK, TEAL, CREAM)
    for i in range(7):
        k = ((t + i * .43) % 2.1) / 1.3
        if k >= 1:
            continue
        turn = int((t + i * .43) / 2.1)
        x = 130 + (i * 347 + turn * 211) % 820
        y = 380 + (i * 173 + turn * 97) % 330
        r = 150 * (1 - (1 - k) ** 3)
        a = int(255 * (1 - k ** 2))
        for n in range(18):
            ang = n * math.tau / 18
            dx, dy = math.cos(ang), math.sin(ang)
            drop = 60 * k * k
            c.drawLine(x + dx * r * .6, y + dy * r * .6 + drop, x + dx * r, y + dy * r + drop, line(colours[(i + turn) % 4], 7, a))
            c.drawCircle(x + dx * r, y + dy * r + drop, 6, fill(CREAM, a))


def draw_sparkles(c, t):
    for i in range(16):
        ph = (t * (.035 + (i % 5) * .008) + i * .137) % 1
        x = (i * 263 + 40 * math.sin(t * .7 + i)) % W
        y = H * (1 - ph)
        r = 5 + (i % 4) * 4
        p = fill("#FFE3A6", int(95 * math.sin(math.pi * ph)))
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, r * .6))
        c.drawCircle(x, y, r, p)


def pin_icon(c, x, y, s, color):
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    p = skia.Path()
    p.moveTo(0, 14)
    p.cubicTo(-14, -2, -12, -16, 0, -16)
    p.cubicTo(12, -16, 14, -2, 0, 14)
    c.drawPath(p, fill(color))
    c.drawCircle(0, -6, 4.5, fill(PLUM))
    c.restore()


def draw_badges(c, ep, loc_name, t):
    k = ease(t / .3)
    c.save()
    c.translate(0, -30 * (1 - k))
    f = FONTS.get(FONT_B, 42)
    label = ep.get("badge") or f"DAY {ep['day']}"
    bw = f.measureText(label) + 56
    rr = skia.RRect.MakeRectXY(rect(50, 236, 50 + bw, 312), 38, 38)
    c.drawRRect(rr, fill(GOLD))
    c.drawString(label, 50 + 28, 236 + 52, f, fill(INK))
    fs = FONTS.get(FONT_S, 33)
    lw = fs.measureText(loc_name)
    x0 = 50 + bw + 18
    rr2 = skia.RRect.MakeRectXY(rect(x0, 240, x0 + lw + 84, 308), 34, 34)
    c.drawRRect(rr2, fill(PLUM, 215))
    pin_icon(c, x0 + 40, 274, 1.25, PINK)
    c.drawString(loc_name, x0 + 66, 285, fs, fill(CREAM))
    c.restore()


def draw_title(c, title, t):
    if t > TITLE_END + .5:
        return
    k_in = ease(t / .01 + 1) if t == 0 else 1
    k_out = 1 - ease((t - TITLE_END) / .5)
    size = 72
    ls = wrap(title, FONT_B, size, 820)
    while len(ls) > 2 and size > 50:
        size -= 4
        ls = wrap(title, FONT_B, size, 820)
    lh = size * 1.16
    tw = max(text_w(l, FONT_B, size) for l in ls)
    pw, ph = tw + 80, lh * len(ls) + 50
    cx, top = 540, 345
    c.save()
    c.translate(0, -60 * (1 - k_out))
    a = int(255 * k_out)
    r = skia.RRect.MakeRectXY(rect(cx - pw / 2, top, cx + pw / 2, top + ph), 44, 44)
    c.drawRRect(r.makeOffset(10, 12) if hasattr(r, "makeOffset") else r, fill(INK, int(90 * k_out)))
    c.drawRRect(r, fill(PLUM, int(240 * k_out)))
    c.drawRRect(r, line(GOLD, 6, a))
    tag = "SIMRAN'S CHANDIGARH DIARIES"
    tf = FONTS.get(FONT_B, 28)
    tgw = tf.measureText(tag) + 44
    rt = skia.RRect.MakeRectXY(rect(cx - tgw / 2, top - 30, cx + tgw / 2, top + 24), 27, 27)
    c.drawRRect(rt, fill(PINK, a))
    c.drawString(tag, cx - tgw / 2 + 22, top + 8, tf, fill(CREAM, a))
    for i, l in enumerate(ls):
        draw_text(c, l, cx, top + 40 + lh * (i + .8), FONT_B, size, CREAM if i % 2 == 0 else GOLD, a)
    c.restore()


def icon(c, kind, x, y, s, color):
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    if kind == "heart":
        p = skia.Path()
        p.moveTo(0, 18)
        p.cubicTo(-30, -2, -18, -26, 0, -11)
        p.cubicTo(18, -26, 30, -2, 0, 18)
        c.drawPath(p, fill(color))
    elif kind == "comment":
        c.drawRRect(skia.RRect.MakeRectXY(rect(-22, -18, 22, 12), 12, 12), fill(color))
        poly = skia.Path()
        poly.moveTo(-10, 10)
        poly.lineTo(-14, 24)
        poly.lineTo(4, 10)
        poly.close()
        c.drawPath(poly, fill(color))
    elif kind == "share":
        p = skia.Path()
        p.moveTo(-24, -2)
        p.lineTo(24, -20)
        p.lineTo(8, 22)
        p.lineTo(-2, 4)
        p.close()
        c.drawPath(p, fill(color))
        c.drawLine(-2, 4, 24, -20, line(PLUM, 3))
    else:
        c.drawLine(-16, 0, 16, 0, line(color, 9))
        c.drawLine(0, -16, 0, 16, line(color, 9))
    c.restore()


def draw_cta(c, cta_t, t, headline):
    """CTA card: wipe bands, dim, headline and four action chips."""
    p = cta_t / .55
    if p < 1:
        for i, colr in enumerate((PINK, GOLD, TEAL)):
            q = max(0, min(1, p * 1.25 - i * .12))
            x = -520 + ease(q) * (W + 1040)
            path = skia.Path()
            path.moveTo(x, 0)
            path.lineTo(x + 420, 0)
            path.lineTo(x + 420 - 260, H)
            path.lineTo(x - 260, H)
            path.close()
            c.drawPath(path, fill(colr))
    k = ease((cta_t - .3) / .4)
    if k <= 0:
        return
    c.drawRect(rect(0, 0, W, H), fill(PLUM, int(70 * k)))
    c.save()
    c.translate(0, -80 * (1 - k))
    r = skia.RRect.MakeRectXY(rect(60, 334, 1020, 566), 44, 44)
    c.drawRRect(r, fill(PLUM, int(245 * k)))
    c.drawRRect(r, line(PINK, 6, int(255 * k)))
    draw_text(c, headline or "Single + from Chandigarh?", 540, 396, FONT_B, 46, CREAM, int(255 * k))
    labels = (("FOLLOW", "plus", PINK), ("COMMENT", "comment", TEAL), ("LIKE", "heart", PINK), ("SHARE", "share", GOLD))
    for i, (lab, ic, colr) in enumerate(labels):
        cx = 540 + (i - 1.5) * 225
        s = ease((cta_t - .55 - i * .18) / .3)
        s = 1 + .12 * math.sin(min(1, s) * math.pi) if s > 0 else 0
        pulse = 1 + .05 * math.sin(cta_t * 6 + i) if cta_t > 1.2 else 1
        c.save()
        c.translate(cx, 462)
        c.scale(s * pulse, s * pulse)
        c.drawCircle(0, 0, 42, fill(colr))
        icon(c, ic, 0, 0, .85, CREAM if colr != GOLD else INK)
        c.restore()
        draw_text(c, lab, cx, 544, FONT_B, 24, CREAM, int(255 * k))
    c.restore()


def vignette(c):
    sh = skia.GradientShader.MakeRadial((540, 900), 1250, [col(INK, 0), col(INK, 0), col(INK, 120)], [0, .6, 1])
    c.drawRect(rect(0, 0, W, H), skia.Paint(Shader=sh))
    sh2 = skia.GradientShader.MakeLinear([(0, 1240), (0, 1650)], [col(PLUM, 0), col(PLUM, 150)], [0, 1])
    c.drawRect(rect(0, 1240, W, H), skia.Paint(Shader=sh2))


# ------------------------------------------------------------------ frame
def render_frame(c, f, tl, scene, sim, cues):
    c.clear(skia.ColorBLACK)   # every frame starts from the same pixels, so frames can be drawn in any order
    t = f / FPS
    ep = tl.ep
    z, fx, fy, ax, ay = tl.camera(t)
    c.save()
    c.translate(ax, ay)
    c.scale(z, z)
    c.translate(-fx, -fy)
    scroll = tl.scroll[f]
    blur = max(0.0, (z - 1.06) * 5.5)
    if blur > .3:
        c.saveLayer(None, skia.Paint(ImageFilter=skia.ImageFilters.Blur(blur, blur, skia.TileMode.kClamp)))
        scene.draw(c, t, scroll)
        c.restore()
    else:
        scene.draw(c, t, scroll)
    if ep.get("fireworks"):
        draw_fireworks(c, t)
    pose = tl.pose(t, tl.phase[f])
    c.save()
    c.translate(CHAR_X, CHAR_Y)
    c.scale(CHAR_S, CHAR_S)
    sim.draw(c, t, pose, tl.mouth[f], tl.phase[f])
    c.restore()
    scene.front(c, t, scroll)
    c.restore()
    vignette(c)
    draw_sparkles(c, t)
    draw_progress(c, t, tl.total)
    draw_badges(c, ep, scene.name + ", Chandigarh", t)
    draw_title(c, ep["title"], t)
    cue = next((q for q in cues if q[0] <= t < q[1]), None)
    if t >= tl.cta_start:
        draw_cta(c, t - tl.cta_start, t, ep.get("card"))
    if cue and t >= .25:
        draw_subtitle(c, cue, t)


def build_audio(tl, path, seed):
    n = len(tl.voice)
    m = music(tl.total, seed)[:n]
    env = np.abs(tl.voice[::480])
    env = np.convolve(env, np.ones(30) / 30, "same")
    duck = 1 - .72 * np.clip(np.interp(np.arange(n) / 480, np.arange(len(env)), env) * 7, 0, 1)
    mix_ = tl.voice + m * .15 * duck
    w = whoosh()
    i = int(tl.cta_start * SR)
    mix_[i:i + len(w)] += w[: n - i] * .12
    x = np.arange(int(.12 * SR)) / SR
    pop = (np.sin(2 * np.pi * (380 * x + 2600 * x * x)) * np.exp(-x * 34)).astype(np.float32)
    for s in tl.segs[1:]:
        j = max(0, int((s["start"] - .08) * SR))
        mix_[j:j + len(pop)] += pop[: n - j] * .09
    sf.write(path, np.clip(mix_, -.98, .98), SR)


# ------------------------------------------------------------------ parallel frames
# Frames are independent (every pose / camera / scroll value is a function of the frame number), so worker
# processes render them into a ring of shared-memory slots and the parent feeds ffmpeg in frame order.
_WK = {}
SLOT = W * H * 4


def _wk_init(ep, tl, shm_name, nslots):
    from multiprocessing import shared_memory
    shm = shared_memory.SharedMemory(name=shm_name)
    # (workers share the parent's resource tracker, so they must not unregister the block)
    _WK.update(shm=shm, tl=tl, scene=SCENES[ep["location"]](FONT_B), sim=Simran(), cues=subtitle_cues(tl))
    _WK["surfs"] = []
    for i in range(nslots):
        arr = np.ndarray((H, W, 4), np.uint8, buffer=shm.buf, offset=i * SLOT)
        _WK["surfs"].append(skia.Surface.MakeRasterDirect(
            skia.ImageInfo.Make(W, H, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType), arr))


def _wk_frame(args):
    f, slot = args
    render_frame(_WK["surfs"][slot].getCanvas(), f, _WK["tl"], _WK["scene"], _WK["sim"], _WK["cues"])
    return f


def render_frames(ep, tl, scene, sim, cues, sink, workers):
    """Call sink(memoryview of RGBA bytes) for every frame, in order."""
    n = tl.frames
    if workers <= 1:
        buf = np.zeros((H, W, 4), np.uint8)
        s2 = skia.Surface.MakeRasterDirect(skia.ImageInfo.Make(W, H, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType), buf)
        for f in range(n):
            render_frame(s2.getCanvas(), f, tl, scene, sim, cues)
            sink(memoryview(buf).cast("B"))
            if f % 150 == 0:
                print(f"  day {ep['day']} frame {f}/{n}", flush=True)
        return
    from multiprocessing import shared_memory
    nslots = workers * 3
    shm = shared_memory.SharedMemory(create=True, size=SLOT * nslots)
    ctx = mp.get_context("spawn")   # same behaviour on Linux and macOS
    pool = ctx.Pool(workers, _wk_init, (ep, tl, shm.name, nslots))
    try:
        free = list(range(nslots))
        pending = []   # (frame, slot, AsyncResult) in frame order
        nxt = 0
        while nxt < n or pending:
            while nxt < n and free:
                slot = free.pop(0)
                pending.append((nxt, slot, pool.apply_async(_wk_frame, ((nxt, slot),))))
                nxt += 1
            f, slot, res = pending.pop(0)
            res.get()
            sink(shm.buf[slot * SLOT:(slot + 1) * SLOT])
            free.append(slot)
            if f % 150 == 0:
                print(f"  day {ep['day']} frame {f}/{n}", flush=True)
    finally:
        pool.terminate()
        pool.join()
        shm.close()
        shm.unlink()


def n_workers():
    try:
        w = int(os.environ.get("REEL_WORKERS", "0"))
    except ValueError:
        w = 0
    return max(1, w or min(4, os.cpu_count() or 1))


def render(ep, preview=None):
    t0 = time.time()
    tl = Timeline(ep)
    scene = SCENES[ep["location"]](FONT_B)
    sim = Simran()
    cues = subtitle_cues(tl)
    surf = skia.Surface(W, H)
    if preview is not None:
        out = Path(os.environ.get("PREVIEW_DIR", HERE / "preview"))
        out.mkdir(exist_ok=True)
        for pt in preview:
            f = min(tl.frames - 1, int(pt * FPS))
            surf.getCanvas().clear(skia.ColorBLACK)
            render_frame(surf.getCanvas(), f, tl, scene, sim, cues)
            surf.makeImageSnapshot().save(str(out / f"day{ep['day']}_{pt:05.2f}.png"))
        print(f"day {ep['day']}: total {tl.total:.1f}s, previews written")
        return
    vids = HERE / "videos"
    vids.mkdir(exist_ok=True)
    tmp = CACHE / f"day{ep['day']}.wav"
    tmpn = CACHE / f"day{ep['day']}_norm.wav"
    build_audio(tl, tmp, ep["day"])
    lufs = loudnorm(tmp, tmpn)
    outp = vids / f"day{ep['day']}.mp4"
    cmd = [FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", str(tmpn), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-profile:v", "high",
           "-pix_fmt", "yuv420p", "-g", "60", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
           "-t", f"{tl.frames / FPS:.3f}", "-movflags", "+faststart", str(outp)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        render_frames(ep, tl, scene, sim, cues, proc.stdin.write, n_workers())
    finally:
        proc.stdin.close()
    if proc.wait():
        sys.exit("ffmpeg failed")
    print(f"day {ep['day']}: {outp.name} {tl.total:.1f}s loudness {lufs} LUFS, rendered in {time.time() - t0:.0f}s")
    return tl.total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", nargs="*", default=[str(HERE / f) for f in ("episodes.json", "students.json", "specials.json")])
    ap.add_argument("--day", type=int)
    ap.add_argument("--preview", help="comma-separated seconds; writes PNG stills instead of video")
    a = ap.parse_args()
    eps = [e for f in a.episodes if Path(f).exists() for e in json.load(open(f, encoding="utf-8"))["episodes"]]
    for ep in eps:
        if a.day and ep["day"] != a.day:
            continue
        render(ep, [float(x) for x in a.preview.split(",")] if a.preview else None)


if __name__ == "__main__":
    main()
