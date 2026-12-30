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
CHAR_S, CHAR_X, CHAR_Y = 1.15, 540, 1260
LEAD, GAP, TAIL, MIN_LEN = .5, .22, 1.3, 15.2
TITLE_END = 3.0
FRAMINGS = {  # zoom, focus point in world, where the focus lands on screen
    "wide": (1.04, (540, 960), (540, 960)),
    "medium": (1.5, (540, 930), (540, 830)),
    "close": (2.4, (540, 760), (540, 800)),
}


def ffmpeg():
    for c in (os.environ.get("FFMPEG"), shutil.which("ffmpeg"), str(HERE / "bin/ffmpeg")):
        if c and Path(c).exists():
            return c
    sys.exit("ffmpeg not found (set FFMPEG)")


FF = ffmpeg()


# ------------------------------------------------------------------ voice
def tts(text):
    CACHE.mkdir(exist_ok=True)
    key = hashlib.sha1(f"{VOICE}|{RATE}|{PITCH}|{text}".encode()).hexdigest()[:16]
    f = CACHE / f"{key}.mp3"
    if not f.exists():
        import edge_tts

        async def go():
            data = b""
            async for ch in edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH).stream():
                if ch["type"] == "audio":
                    data += ch["data"]
            return data

        for attempt in range(4):
            try:
                data = asyncio.run(asyncio.wait_for(go(), 60))
                if data:
                    f.write_bytes(data)
                    break
            except Exception as e:
                print("  tts retry", attempt, type(e).__name__, e)
                time.sleep(2 * (attempt + 1))
        else:
            sys.exit("edge-tts failed (needs internet)")
    r = subprocess.run([FF, "-v", "error", "-i", str(f), "-f", "f32le", "-ac", "1", "-ar", str(SR), "pipe:1"], capture_output=True)
    a = np.frombuffer(r.stdout, np.float32).copy()
    loud = np.flatnonzero(np.abs(a) > .012)
    if len(loud):
        a = a[max(0, loud[0] - int(.05 * SR)): loud[-1] + int(.09 * SR)]
    return a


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
        for it in items:
            a = tts(it["say"])
            it.update(start=t, end=t + len(a) / SR, audio=a)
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
        self.mouth = m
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
        return 0.0 if seg["action"] in ("laugh", "shrug", "think", "heart") else 1.0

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
            p = blend(q, p, ease(k))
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
        return z, fx + 5 * math.sin(t * .6), fy + 3 * math.sin(t * .8 + 1), ax, ay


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
    cues = []
    for seg in tl.segs:
        ch = chunk_text(seg["text"])
        wts = [len(x) + 3 for x in ch]
        t0, tot = seg["start"], sum(wts)
        dur = seg["end"] - seg["start"]
        acc = 0
        for x, w in zip(ch, wts):
            a, b = t0 + dur * acc / tot, t0 + dur * (acc + w) / tot
            cues.append((a, b + .04, x))
            acc += w
    return cues


def draw_subtitle(c, text, t0, t):
    size = 64
    ls = wrap(text, FONT_B, size, 800)
    lh = 78
    tw = max(text_w(l, FONT_B, size) for l in ls)
    pw, ph = tw + 76, len(ls) * lh + 34
    k = ease((t - t0) / .12)
    cx, cy = 520, 1445
    c.save()
    c.translate(cx, cy)
    c.scale(.9 + .1 * k, .9 + .1 * k)
    c.translate(-cx, -cy)
    r = skia.RRect.MakeRectXY(rect(cx - pw / 2, cy - ph / 2, cx + pw / 2, cy + ph / 2), 34, 34)
    c.drawRRect(r, fill(PLUM, 232))
    c.drawRRect(r, line(PINK, 5, 255))
    for i, l in enumerate(ls):
        draw_text(c, l, cx, cy - ph / 2 + 17 + lh * (i + .78) - 4, FONT_B, size, CREAM, int(255 * k))
    c.restore()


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
    label = f"DAY {ep['day']}"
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


def draw_cta(c, cta_t, t, text_line):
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
    draw_text(c, "Single + from Chandigarh?", 540, 396, FONT_B, 46, CREAM, int(255 * k))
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
    t = f / FPS
    ep = tl.ep
    z, fx, fy, ax, ay = tl.camera(t)
    c.save()
    c.translate(ax, ay)
    c.scale(z, z)
    c.translate(-fx, -fy)
    scroll = tl.scroll[f]
    scene.draw(c, t, scroll)
    pose = tl.pose(t, tl.phase[f])
    c.save()
    c.translate(CHAR_X, CHAR_Y)
    c.scale(CHAR_S, CHAR_S)
    sim.draw(c, t, pose, float(tl.mouth[f]), tl.phase[f])
    c.restore()
    scene.front(c, t, scroll)
    c.restore()
    vignette(c)
    draw_badges(c, ep, scene.name + ", Chandigarh", t)
    draw_title(c, ep["title"], t)
    cue = next((q for q in cues if q[0] <= t < q[1]), None)
    if cue and t >= .25:
        draw_subtitle(c, cue[2], cue[0], t)
    if t >= tl.cta_start:
        draw_cta(c, t - tl.cta_start, t, None)
        if cue and t >= tl.cta_start + .3:
            pass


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
    sf.write(path, np.clip(mix_, -.98, .98), SR)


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
    buf = np.zeros((H, W, 4), np.uint8)
    s2 = skia.Surface.MakeRasterDirect(skia.ImageInfo.Make(W, H, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType), buf)
    try:
        for f in range(tl.frames):
            render_frame(s2.getCanvas(), f, tl, scene, sim, cues)
            proc.stdin.write(buf.tobytes())
            if f % 150 == 0:
                print(f"  day {ep['day']} frame {f}/{tl.frames}", flush=True)
    finally:
        proc.stdin.close()
    if proc.wait():
        sys.exit("ffmpeg failed")
    print(f"day {ep['day']}: {outp.name} {tl.total:.1f}s loudness {lufs} LUFS, rendered in {time.time() - t0:.0f}s")
    return tl.total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", default=str(HERE / "episodes.json"))
    ap.add_argument("--day", type=int)
    ap.add_argument("--preview", help="comma-separated seconds; writes PNG stills instead of video")
    a = ap.parse_args()
    eps = json.load(open(a.episodes, encoding="utf-8"))["episodes"]
    for ep in eps:
        if a.day and ep["day"] != a.day:
            continue
        render(ep, [float(x) for x in a.preview.split(",")] if a.preview else None)


if __name__ == "__main__":
    main()
