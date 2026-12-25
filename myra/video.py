"""Vertical 1080x1920 films with FFmpeg and OpenCV: camera moves on stills, or real motion from Wan, plus sound."""
import json
import subprocess
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import settings, world

W, H = 1080, 1920
INK, PAPER = (43, 29, 21), (248, 243, 234)


def font(name, size, weight=400):
    f = ImageFont.truetype(str(settings.path("brand/fonts", name + ".ttf")), size)
    f.set_variation_by_axes([weight])
    return f


def cover_fit(im, w=W, h=H, extra=1.12):
    """Resize so the picture covers the frame with room for a camera move."""
    s = max(w / im.shape[1], h / im.shape[0]) * extra
    return cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_LANCZOS4 if s > 1 else cv2.INTER_AREA)


def still_frames(image, n, move):
    """A slow, sub-pixel camera move. The person's face is never warped, only framed."""
    im = cover_fit(cv2.cvtColor(cv2.imread(str(image)), cv2.COLOR_BGR2RGB))
    ih, iw = im.shape[:2]
    sx, sy = iw - W, ih - H
    a = {"push": (1.0, 1.07, .5, .5, .40, .36), "pull": (1.07, 1.0, .5, .5, .36, .42), "left": (1.03, 1.03, .85, .15, .4, .4), "right": (1.03, 1.03, .15, .85, .4, .4), "rise": (1.03, 1.03, .5, .5, .75, .2)}[move]
    for i in range(n):
        t = i / max(1, n - 1)
        t = t * t * (3 - 2 * t)
        z = a[0] + (a[1] - a[0]) * t
        x = (a[2] + (a[3] - a[2]) * t) * sx + W / 2 * (1 - 1 / z)
        y = (a[4] + (a[5] - a[4]) * t) * sy + H / 2 * (1 - 1 / z)
        M = np.float32([[1 / z, 0, x], [0, 1 / z, y]])
        yield cv2.warpAffine(im, M, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def clip_frames(path, n, fps):
    cap = cv2.VideoCapture(str(path))
    src, got, last, k = cap.get(cv2.CAP_PROP_FPS) or 24, -1, None, 0
    for i in range(n):
        want = int(i * src / fps)
        while got < want:
            ok, f = cap.read()
            if not ok:
                break
            got, last = got + 1, f
        if last is None:
            raise RuntimeError(f"No frames in {path}")
        im = cover_fit(cv2.cvtColor(last, cv2.COLOR_BGR2RGB), extra=1.0)
        y, x = (im.shape[0] - H) // 2, (im.shape[1] - W) // 2
        yield im[y:y + H, x:x + W]
    cap.release()


def title_layer(hook, label):
    """Hook in the brand serif over a soft shade, inside Instagram's safe area."""
    im = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(im)
    size = 92
    while True:
        f = font("BodoniModa", size, 450)
        lines, cur = [], ""
        for w in hook.split():
            t = (cur + " " + w).strip()
            if d.textlength(t, font=f) > W - 200 and cur:
                lines.append(cur)
                cur = w
            else:
                cur = t
        lines.append(cur)
        if len(lines) <= 4 or size < 60:
            break
        size -= 6
    lh = int(size * 1.16)
    top = 1240 - lh * len(lines)
    shade = np.zeros((H, W, 4), np.uint8)
    ys = np.arange(H, dtype=np.float32)
    mid, half = top + lh * len(lines) / 2 + 20, lh * len(lines) / 2 + 330
    shade[..., :3] = (24, 15, 10)
    shade[..., 3] = (np.clip(1 - np.abs(ys - mid) / half, 0, 1) ** 1.2 * 175).astype(np.uint8)[:, None]
    im = Image.fromarray(shade)
    d = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        d.text((100, top + i * lh), l, font=f, fill=PAPER + (255,))
    d.text((102, top + lh * len(lines) + 34), label, font=font("HankenGrotesk", 34, 450), fill=PAPER + (235,))
    return np.array(im)


def schedule_layer(title, lines, label):
    """The day's plan on a soft panel, inside the Story safe area. Stays up for the whole clip."""
    panel = np.zeros((H, W, 4), np.uint8)
    top, bottom = 800, 1590
    panel[top:bottom, :, :3] = (24, 15, 10)
    panel[top:bottom, :, 3] = 205
    panel[top - 90:top, :, :3] = (24, 15, 10)
    panel[top - 90:top, :, 3] = np.linspace(0, 205, 90).astype(np.uint8)[:, None]
    im = Image.fromarray(panel)
    d = ImageDraw.Draw(im)
    d.text((90, top + 36), title, font=font("BodoniModa", 84, 450), fill=PAPER + (255,))
    f_time, f_line, y = font("HankenGrotesk", 38, 600), font("HankenGrotesk", 38, 420), top + 186
    for line in lines[:6]:
        at, _, what = line.partition("  ")
        d.line([(90, y - 20), (W - 90, y - 20)], fill=PAPER + (70,), width=2)
        d.text((90, y), at, font=f_time, fill=PAPER + (255,))
        words = what.split()
        while len(words) > 1 and d.textlength(" ".join(words) + ("" if " ".join(words) == what else "…"), font=f_line) > W - 240 - 90:
            words.pop()                                   # shorten at a word, never mid-word
        shown = " ".join(words)
        d.text((240, y), shown if shown == what else shown.rstrip(",:;") + "…", font=f_line, fill=PAPER + (240,))
        y += 92
    d.text((92, bottom - 62), label, font=font("HankenGrotesk", 30, 450), fill=PAPER + (200,))
    return np.array(im)


def tag_layer(text):
    """A small, always-visible mark that the film is AI-generated."""
    im = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(im)
    f = font("HankenGrotesk", 30, 520)
    x, y, w = 64, 252, d.textlength(text, font=f)
    d.rounded_rectangle([x - 18, y - 9, x + w + 18, y + 45], radius=8, fill=(20, 16, 13, 135))
    d.text((x, y), text, font=f, fill=PAPER + (240,))
    return np.array(im)


def mark_still(im, text):
    """The same small mark on a still picture, bottom left, so it stays with the photo when it is saved or reposted."""
    im = im.convert("RGBA")
    layer = Image.new("RGBA", im.size)
    d = ImageDraw.Draw(layer)
    f = font("HankenGrotesk", 26, 520)
    w, x, y = d.textlength(text, font=f), 40, im.height - 84
    d.rounded_rectangle([x - 16, y - 8, x + w + 16, y + 40], radius=8, fill=(20, 16, 13, 135))
    d.text((x, y), text, font=f, fill=PAPER + (240,))
    return Image.alpha_composite(im, layer).convert("RGB")


def _prep(layer):
    """Keep only the rows a layer touches, so blending 30 frames a second stays cheap."""
    ys = np.flatnonzero(layer[..., 3].max(1))
    y0, y1 = (int(ys[0]), int(ys[-1]) + 1) if len(ys) else (0, 1)
    return np.ascontiguousarray(layer[y0:y1, :, :3]), np.ascontiguousarray(layer[y0:y1, :, 3]), y0, y1


def _blend(frame, prepared, op=1.0):
    rgb, alpha, y0, y1 = prepared
    a = alpha if op >= 1 else cv2.convertScaleAbs(alpha, alpha=op)
    a3 = cv2.merge([a] * 3)
    out = frame.copy()
    out[y0:y1] = cv2.add(cv2.multiply(frame[y0:y1], 255 - a3, scale=1 / 255), cv2.multiply(rgb, a3, scale=1 / 255))
    return out


def pad_audio(path, seconds, seed):
    """Original, licence-free sound: a soft four-chord pad made from sine waves."""
    sr = 48000
    n = int(seconds * sr)
    r = world.rng("pad", seed)
    root = r.choice([196.0, 207.65, 220.0, 233.08])
    prog = r.choice([[0, 9, 5, 7], [0, 5, 9, 7], [9, 5, 0, 7]])
    out, seg = np.zeros((n, 2)), n / 4
    for i, deg in enumerate(prog):
        a, b = int(i * seg - sr * .5), int((i + 1) * seg + sr * .9)
        a0, b0 = max(0, a), min(n, b)
        t = np.arange(b0 - a0) / sr
        env = np.minimum(1, t / 1.1) * np.minimum(1, (t[-1] - t) / 1.3 + 1e-4)
        third = 3 if deg == 9 else 4
        for k, semi in enumerate([0, 7, 12, 12 + third, 19]):
            f = root * 2 ** ((deg + semi - 12) / 12)
            for ch, det in enumerate((-.35, .35)):
                out[a0:b0, ch] += (np.sin(2 * np.pi * (f + det) * t) + .18 * np.sin(4 * np.pi * f * t)) * env * [.30, .2, .2, .15, .1][k]
    out *= .22 / max(1e-6, np.abs(out).max())
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((out * 32767).astype("<i2").tobytes())


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("FFmpeg failed: " + r.stderr[-700:])
    return r


def film(sources, out, hook="", label="", seed=1, seconds=None, voice=None, lines=None, tag=None):
    """sources: list of image or video paths. Shots dissolve into each other.
    lines: a schedule to show for the whole clip instead of the opening line. tag: the always-on AI mark."""
    c = settings.cfg()["video"]
    fps, n = c["fps"], int((seconds or c["shot_seconds"]) * c["fps"])
    fade = 8 if len(sources) > 1 else 0
    total = n * len(sources) - fade * (len(sources) - 1)
    work = settings.var("work", f"{Path(out).stem}_pad.wav")
    pad_audio(work, total / fps, seed)
    stay = bool(lines)
    layer = _prep(schedule_layer(hook, lines, label)) if lines else _prep(title_layer(hook, label)) if hook and c["on_screen_hook"] else None
    mark = _prep(tag_layer(tag)) if tag else None
    moves = world.rng("moves", seed).sample(["push", "left", "pull", "right", "rise"], 5)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-i", str(work)]
    if voice:
        cmd += ["-i", str(voice), "-filter_complex", "[2:a]adelay=300:all=1,apad[v];[1:a]volume=0.45[m];[m][v]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]", "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-af", "loudnorm=I=-18:TP=-1.5:LRA=11", "-map", "0:v", "-map", "1:a"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", "-t", f"{total / fps:.3f}", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    k, tail = 0, []
    hold = fps * 2.6
    try:
        for s, src in enumerate(sources):
            it = clip_frames(src, n, fps) if str(src).lower().endswith((".mp4", ".mov", ".webm")) else still_frames(src, n, moves[s % 5])
            nxt = []
            for i, f in enumerate(it):
                if s and i < fade:
                    a = (i + 1) / (fade + 1)
                    f = cv2.addWeighted(f, a, tail[i], 1 - a, 0)
                if s < len(sources) - 1 and i >= n - fade:
                    nxt.append(f)
                    continue
                if layer is not None and (stay or k < hold + 12):
                    f = _blend(f, layer, 1.0 if stay or k < hold else 1 - (k - hold) / 12)      # full strength on frame 0, so the cover reads
                if mark is not None:
                    f = _blend(f, mark)
                p.stdin.write(np.ascontiguousarray(f).tobytes())
                k += 1
            tail = nxt
        p.stdin.close()
    except BrokenPipeError:
        pass
    err = p.stderr.read().decode()
    if p.wait():
        raise RuntimeError("FFmpeg failed: " + err[-700:])
    work.unlink(missing_ok=True)
    return out


def probe(path) -> dict:
    j = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]).stdout)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    return {"width": v["width"], "height": v["height"], "vcodec": v["codec_name"], "pix": v["pix_fmt"], "acodec": a and a["codec_name"], "seconds": float(j["format"]["duration"]), "bytes": int(j["format"]["size"])}


def technical_problems(path, size=(W, H), max_seconds=90) -> list:
    i, bad = probe(path), []
    if (i["width"], i["height"]) != tuple(size):
        bad.append(f"size is {i['width']}x{i['height']}, not {size[0]}x{size[1]}")
    if i["vcodec"] != "h264" or i["pix"] != "yuv420p" or i["acodec"] != "aac":
        bad.append("not H.264 yuv420p with AAC sound")
    if not 3 <= i["seconds"] <= max_seconds:
        bad.append(f"runs {i['seconds']:.1f} s; needs 3 to {max_seconds}")
    return bad


def still(path, out, at=1.0):
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1", "-q:v", "3", str(out)])
    return out


def weekly(paths, out):
    """16:9 compilation of the week's Reels: each film in the middle, a dark soft wash of itself behind.
    The wash is blurred at thumbnail size on purpose, so no second face is left for the face check to find."""
    lst = settings.var("work", "weekly.txt")
    lst.write_text("".join("file '" + str(Path(p).resolve()).replace("'", "'\\''") + "'\n" for p in paths), encoding="utf-8")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-filter_complex",
         "[0:v]split[a][b];[a]scale=192:-2,crop=192:108,boxblur=9:3,scale=1920:1080:flags=bilinear,eq=brightness=-0.22:saturation=0.8[bg];[b]scale=-2:1080[fg];[bg][fg]overlay=(W-w)/2:0,format=yuv420p[v]",
         "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", str(settings.cfg()["video"]["fps"]),
         "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", str(out)])
    return out
