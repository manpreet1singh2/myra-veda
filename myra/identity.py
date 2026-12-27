"""The face gate, and the locked master identity.

Four automatic checks, then a person:
  1. exactly one clear face            MediaPipe Face Landmarker (Apache-2.0)
  2. same recognisable identity        SFace embedding similarity against several references (Apache-2.0)
  3. same facial proportions           pose-corrected 3D landmark ratios
  4. usable photograph                 size, sharpness, exposure, open eyes
"""
import atexit
import hashlib
import json
import os
import re
import shutil
import stat
import threading
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from . import backends, db, guard, prompts, settings

MODELS = {
    # name: (official address, SHA-256 of the copy the tests ran with, must a download match it exactly?)
    # sface.onnx: the hash is the one in OpenCV Zoo's own Git LFS pointer, so the official download must match.
    "sface.onnx": ("https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
                   "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79", True),
    # face_landmarker.task: Google publishes no hash, so its own copy is accepted as it comes, over TLS from Google's bucket.
    "face_landmarker.task": ("https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
                             "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff", False),
}
# Fallback when an official address cannot be reached: an npm package that carries both files. Its copies are only
# accepted if they match the hashes above, byte for byte.
MIRROR = "https://registry.npmjs.org/maystar-facecompare/-/maystar-facecompare-1.0.2.tgz"
ALIGN = np.float32([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]])


class IdentityError(RuntimeError):
    pass


def sha256(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fetch_models(official=False) -> dict:
    """Fetch the two face-check models: official source first, checksum-pinned mirror second.
    official=True fetches the landmarker from Google again even if a copy is already here."""
    out, missing = {}, []
    for name, (url, digest, strict) in MODELS.items():
        f = settings.path("models", name)
        have = sha256(f) if f.exists() else None
        if have and not (official and not strict):
            out[name] = "ready, identical to the tested copy" if have == digest else "ready (the official file; it differs from the tested copy)"
            continue
        try:
            r = guard.request("GET", url, timeout=300)
            r.raise_for_status()
            got = hashlib.sha256(r.content).hexdigest()
            if (strict and got != digest) or len(r.content) < 1_000_000:
                raise OSError("unexpected content")
        except OSError as e:          # no connection, blocked, moved, or not the file we expect
            if have:
                out[name] = f"kept the copy already here (the official address did not answer: {type(e).__name__})"
            else:
                missing.append(name)
            continue
        f.parent.mkdir(exist_ok=True)
        f.write_bytes(r.content)
        out[name] = "fetched from the official source" + (", identical to the tested copy" if got == digest else "; it differs from the tested copy, so run the tests once (python -m pytest -q)")
    if missing:
        out.update(_from_mirror(missing))
    return out


def _from_mirror(names) -> dict:
    import io
    import tarfile
    try:
        r = guard.request("GET", MIRROR, timeout=900)
        r.raise_for_status()
        tar = tarfile.open(fileobj=io.BytesIO(r.content), mode="r:gz")
    except (OSError, tarfile.TarError) as e:
        raise IdentityError(f"The face-check models could not be fetched from their official addresses or from the mirror ({type(e).__name__}). Check the connection and run ./setup.sh again.")
    out = {}
    for name in names:
        try:
            data = tar.extractfile(f"package/weights/{name}").read()
        except (KeyError, AttributeError):
            raise IdentityError(f"{name}: not found in the mirror")
        if hashlib.sha256(data).hexdigest() != MODELS[name][1]:
            raise IdentityError(f"{name}: the mirror's copy does not match the expected checksum, so it was not saved")
        settings.path("models").mkdir(exist_ok=True)
        settings.path("models", name).write_bytes(data)
        out[name] = "fetched from the mirror, identical to the tested copy"
    return out


def face_library() -> dict:
    """Which MediaPipe is installed, and whether that build can send usage statistics to Google.
    Builds from 0.10.35 on carry a usage logger with no off switch; they hand the native library
    the host details it reports, which is what this looks for."""
    from importlib import metadata
    try:
        version = metadata.version("mediapipe")
    except Exception:
        return {"version": None, "reports_usage": None}
    try:
        from mediapipe.tasks.python.core import base_options_c
        reports = any(name == "host_environment" for name, _ in base_options_c.BaseOptionsC._fields_)
    except Exception:
        reports = None
    return {"version": version, "reports_usage": reports}


def models_ready() -> bool:
    return all(settings.path("models", n).exists() for n in MODELS)


def _close_at_exit(landmarker):
    """MediaPipe frees itself through a worker thread. Python stops those threads before ordinary
    exit hooks run, which used to end every command with a harmless but alarming traceback.
    Closing it one step earlier keeps the exit quiet."""
    def close():
        try:
            landmarker.close()
        except Exception:
            pass
    try:
        threading._register_atexit(close)
    except Exception:
        atexit.register(close)


@lru_cache(maxsize=1)
def _nets():
    if not models_ready():
        raise IdentityError("Face models are missing. Run: python -m myra models fetch")
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(settings.path("models/face_landmarker.task"))), num_faces=4,
        min_face_detection_confidence=0.4, output_face_blendshapes=True, output_facial_transformation_matrixes=True))
    _close_at_exit(lm)
    return mp, lm, cv2.FaceRecognizerSF.create(str(settings.path("models/sface.onnx")), "")


def read(p):
    im = cv2.imread(str(p), cv2.IMREAD_COLOR)
    if im is None:
        raise IdentityError(f"Cannot read {p}")
    return im


def _ratios(pts):
    """Proportions of the face, measured in 3D and divided by overall face size, so distance from camera drops out."""
    d = lambda a, b: float(np.linalg.norm(pts[a] - pts[b]))
    eye_l, eye_r = d(33, 133), d(263, 362)
    size = (d(10, 152) + d(234, 454)) / 2
    m = {"face_width": d(234, 454), "face_height": d(10, 152), "jaw_width": d(172, 397), "chin": d(17, 152), "eye_width": (eye_l + eye_r) / 2, "eye_spacing": d(133, 362),
         "brow_eye": (d(105, 159) + d(334, 386)) / 2, "nose_length": d(168, 2), "nose_width": d(98, 327), "mouth_width": d(61, 291), "nose_lip": d(2, 0), "cheek": d(116, 345)}
    return {k: v / size for k, v in m.items()}


# features that move with expression count for less
WEIGHT = {"mouth_width": 0.4, "nose_lip": 0.4, "chin": 0.5, "brow_eye": 0.4}


def faces(bgr) -> list:
    """Every face found: embedding, proportions, pose, size and eye openness."""
    mp, lm, net = _nets()
    h, w = bgr.shape[:2]
    # a face that is small in a tall frame is found more reliably in a second, upper-half pass
    found = []
    for y0, y1 in ((0, h), (0, int(h * .6))):
        crop = np.ascontiguousarray(bgr[y0:y1])
        res = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)))
        if not res.face_landmarks:
            continue
        for i, pts in enumerate(res.face_landmarks):
            ch = y1 - y0
            p = np.float32([[a.x * w, a.y * ch + y0, a.z * w] for a in pts])
            iris = [p[468:473, :2].mean(0), p[473:478, :2].mean(0)]
            five = np.float32([iris[0], iris[1], p[1, :2], p[61, :2], p[291, :2]])
            M, _ = cv2.estimateAffinePartial2D(five, ALIGN, method=cv2.LMEDS)
            if M is None:
                continue
            chip = cv2.warpAffine(bgr, M, (112, 112), flags=cv2.INTER_AREA)
            e = net.feature(chip).flatten()
            R = np.array(res.facial_transformation_matrixes[i])[:3, :3]
            R = R / np.linalg.norm(R, axis=0)
            blend = {b.category_name: b.score for b in res.face_blendshapes[i]}
            x0, yy0 = p[:, 0].min(), p[:, 1].min()
            bw, bh = p[:, 0].max() - x0, p[:, 1].max() - yy0
            face = bgr[max(0, int(yy0)):int(yy0 + bh), max(0, int(x0)):int(x0 + bw)]
            gray = cv2.cvtColor(cv2.resize(face, (160, 200), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY) if face.size else np.zeros((9, 9), np.uint8)
            found.append({"embedding": e / np.linalg.norm(e), "ratios": _ratios(p), "yaw": float(np.degrees(np.arctan2(R[0, 2], R[2, 2]))), "pitch": float(np.degrees(np.arcsin(np.clip(-R[1, 2], -1, 1)))),
                          "box": (float(x0), float(yy0), float(bw), float(bh)), "width_px": float(bw), "sharpness": float(cv2.Laplacian(gray, cv2.CV_64F).var()), "brightness": float(gray.mean()),
                          "eyes_closed": max(blend.get("eyeBlinkLeft", 0), blend.get("eyeBlinkRight", 0)), "smile": max(blend.get("mouthSmileLeft", 0), blend.get("mouthSmileRight", 0))})
        if found:
            break
    return found


# ---- reference set ---------------------------------------------------------------------------
def master_path() -> Path:
    return settings.path("identity/master_face.png")


def locked() -> bool:
    return prompts.profile()["status"] == "locked"


def verify_lock() -> list:
    """Files that changed since the identity was locked. Must be empty before anything is made or published."""
    p = prompts.profile()
    if p["status"] != "locked":
        return ["the master identity has not been approved yet"]
    return [f"{rel} is missing or was changed" for rel, digest in p["references"].items()
            if not settings.path("identity", rel).exists() or sha256(settings.path("identity", rel)) != digest]


@lru_cache(maxsize=4)
def _gallery(stamp):
    out = []
    for rel in prompts.profile()["references"]:
        f = faces(read(settings.path("identity", rel)))
        if f:
            out.append({"name": rel, **max(f, key=lambda x: x["width_px"])})
    if not out:
        raise IdentityError("No usable face in the reference set")
    return out


def gallery():
    return _gallery(json.dumps(prompts.profile()["references"], sort_keys=True))


def thresholds() -> dict:
    return {**settings.cfg()["identity"], **prompts.profile().get("thresholds", {})}


def compare(face, refs) -> dict:
    """Similarity = mean of the three closest references. Proportions = weighted difference from the reference with the nearest head pose."""
    sims = sorted((float(face["embedding"] @ r["embedding"]) for r in refs), reverse=True)
    near = min(refs, key=lambda r: abs(r["yaw"] - face["yaw"]) + abs(r["pitch"] - face["pitch"]))
    diffs = {k: abs(face["ratios"][k] / near["ratios"][k] - 1) for k in near["ratios"]}
    w = {k: WEIGHT.get(k, 1.0) for k in diffs}
    geo = sum(diffs[k] * w[k] for k in diffs) / sum(w.values())
    return {"similarity": round(sum(sims[:3]) / len(sims[:3]), 4), "best": round(sims[0], 4), "geometry": round(geo, 4),
            "largest_differences": sorted(((k, round(v, 3)) for k, v in diffs.items()), key=lambda x: -x[1])[:3], "nearest_reference": near["name"]}


def check(bgr, refs=None, strict=True) -> dict:
    """verdict: pass | fail | review. 'review' means the software cannot judge it (profile views) and a person must."""
    t, refs = thresholds(), refs or gallery()
    fs = faces(bgr)
    if not fs:
        return {"verdict": "fail", "reasons": ["no face found"], "similarity": None, "geometry": None}
    main = max(fs, key=lambda f: f["width_px"])
    r = {**compare(main, refs), "yaw": round(main["yaw"], 1), "face_px": round(main["width_px"]), "sharpness": round(main["sharpness"], 1), "brightness": round(main["brightness"]), "smile": round(main["smile"], 2)}
    bad = []
    if len([f for f in fs if f["width_px"] > main["width_px"] * .5]) > 1:
        bad.append("more than one main face")
    if r["similarity"] < t["min_similarity"]:
        bad.append(f"looks like someone else (similarity {r['similarity']:.2f}, needs {t['min_similarity']:.2f})")
    turned = abs(main["yaw"]) > 35
    if not turned and r["geometry"] > t["max_geometry"]:
        bad.append(f"facial proportions moved ({r['geometry']:.3f}, limit {t['max_geometry']:.3f}; mostly {r['largest_differences'][0][0]})")
    if main["width_px"] < t["min_face_px"]:
        bad.append(f"face too small to verify ({r['face_px']} px)")
    if strict and main["sharpness"] < t["min_sharpness"]:
        bad.append("face is soft or out of focus")
    if not 35 < main["brightness"] < 235:
        bad.append("face is too dark or blown out")
    if strict and main["eyes_closed"] > .75 and main["smile"] < .4:
        bad.append("eyes closed")
    r["reasons"] = bad
    r["verdict"] = "fail" if bad else "review" if turned else "pass"
    return r


def check_video(path, samples=12) -> dict:
    """Samples frames across the clip. Drift in the middle of a shot fails the whole clip."""
    cap = cv2.VideoCapture(str(path))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    res = []
    for i in np.linspace(0, max(0, n - 2), samples).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, fr = cap.read()
        if ok:
            res.append(check(fr, strict=False))
    cap.release()
    scored = [r for r in res if r["similarity"] is not None]
    if len(scored) < max(1, len(res) * .6):
        return {"verdict": "review", "reasons": ["face visible in too few frames to verify"], "similarity": None, "geometry": None, "frames": len(res)}
    t, sims = thresholds(), [r["similarity"] for r in scored]
    bad = []
    if min(sims) < t["min_similarity"] - .08:
        bad.append(f"identity drifts (lowest frame {min(sims):.2f})")
    low = sum(x < t["min_similarity"] for x in sims) / len(sims)
    if low > .2:
        bad.append(f"looks like someone else in {low:.0%} of the frames checked")
    front = [r["geometry"] for r in scored if abs(r["yaw"]) <= 35]
    if front and sum(g > t["max_geometry"] for g in front) / len(front) > .3:
        bad.append("facial proportions change during the clip")
    return {"verdict": "fail" if bad else "pass", "reasons": bad, "similarity": round(float(np.median(sims)), 4), "lowest": round(min(sims), 4),
            "geometry": round(float(np.median([r["geometry"] for r in scored])), 4), "frames": len(res)}


# ---- creating the character ------------------------------------------------------------------
def cast(n=12, seed=2101) -> list:
    """Make candidate faces. You choose one; it becomes Myra for good."""
    if locked():
        raise IdentityError("The identity is locked. Casting again would replace her, so it is refused.")
    out = []
    for i in range(n):
        f = settings.path("identity/candidates", f"candidate_{seed + i}.png")
        if not f.exists():
            backends.make(prompts.casting(), f, seed + i, width=1024, height=1280)
        out.append(str(f))
        db.log("info", "identity", f"Candidate ready: {f.name}")
    return out


def _save(p):
    f = settings.path("identity/identity_profile.json")
    os.chmod(f, 0o644)
    f.write_text(json.dumps(p, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def approve(candidate) -> str:
    """Lock the chosen candidate as the permanent master face."""
    if locked():
        raise IdentityError("A master face is already locked")
    src = Path(candidate).resolve()
    if src.parent != settings.path("identity/candidates").resolve() or not src.exists():
        raise IdentityError("Choose a file from identity/candidates")
    if backends.current() == "placeholder":
        raise IdentityError("Placeholder images cannot become the master face")
    fs = faces(read(src))
    if len(fs) != 1 or abs(fs[0]["yaw"]) > 20 or fs[0]["width_px"] < 200:
        raise IdentityError("The master must be one large, front-facing face")
    shutil.copyfile(src, master_path())
    p = prompts.profile()
    p.update(status="locked", locked_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), master_seed=int(src.stem.split("_")[-1]) if src.stem.split("_")[-1].isdigit() else None,
             generator={"backend": backends.current(), "model": settings.cfg()["image"]["model"]}, references={"master_face.png": sha256(master_path())})
    _save(p)
    os.chmod(master_path(), stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    db.log("info", "identity", f"Master face locked from {src.name}")
    return p["references"]["master_face.png"]


def build_references(attempts=6, pool=None) -> dict:
    """Make the profile, full-body, expression, light and hair references from the master and keep only faces that match it.
    pool: a folder of pictures made elsewhere (Kaggle), named <reference>_<try>.png with "/" written as "_"; they are checked, not generated."""
    bad = verify_lock()
    if bad:
        raise IdentityError("; ".join(bad))
    p, master = prompts.profile(), [{"name": "master_face.png", **faces(read(master_path()))[0]}]
    report = {}
    for i, (name, text) in enumerate(prompts.REFERENCE_SET.items()):
        rel = name + ".png"
        if rel in p["references"]:
            continue
        dst = settings.path("identity", rel)
        ok, r = False, {"verdict": "fail", "reasons": ["no picture to check"]}
        for a in range(attempts):
            if pool:
                tmp = Path(pool) / f"{name.replace('/', '_')}_{a}.png"
                if not tmp.exists():
                    continue
            else:
                tmp = settings.var("refs", f"{name.replace('/', '_')}_{a}.png")
                backends.make(prompts.with_reference(text), tmp, 7000 + i * 100 + a, refs=[master_path()], width=1024, height=1280)
            r = check(read(tmp), refs=master)
            ok = r["verdict"] == "pass" or (name in prompts.PROFILE_VIEWS and (r["similarity"] is None or r["similarity"] > .3))
            if ok:
                dst.parent.mkdir(exist_ok=True)
                shutil.copyfile(tmp, dst)
                if r["verdict"] == "pass":
                    p["references"][rel] = sha256(dst)     # only verified faces join the comparison set
                else:
                    p.setdefault("unverified_references", {})[rel] = "check this one by eye"
                _save(p)
                break
        report[name] = {"ok": ok, **{k: r.get(k) for k in ("verdict", "similarity", "geometry", "reasons")}}
        db.log("info" if ok else "warn", "identity", f"Reference {name}: {'kept' if ok else 'no attempt matched the master'}")
    settings.path("identity/identity_test_results/references.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def calibrate() -> dict:
    """Set the pass mark from Myra's own references instead of a generic number. It can only sit inside a safe range."""
    g = gallery()
    if len(g) < 4:
        raise IdentityError("Calibration needs at least 4 verified references")
    sims, geos = [], []
    for i, f in enumerate(g):
        r = compare(f, g[:i] + g[i + 1:])
        sims.append(r["similarity"])
        if abs(f["yaw"]) < 35:
            geos.append(r["geometry"])
    t = {"min_similarity": round(float(np.clip(np.mean(sims) - 2 * np.std(sims), .50, .70)), 3), "max_geometry": round(float(np.clip(np.mean(geos) + 2 * np.std(geos), .05, .09)), 3)}
    p = prompts.profile()
    p["thresholds"] = t
    _save(p)
    settings.path("identity/identity_test_results/calibration.json").write_text(json.dumps({"references": [x["name"] for x in g], "similarities": sims, "geometry": geos, "set": t}, indent=2), encoding="utf-8")
    return t


def rename(full_name: str, force=False) -> dict:
    """Change the character's public name everywhere at once. Meant for before launch."""
    parts = full_name.split()
    if len(parts) < 2 or not all(re.fullmatch(r"[^\W\d_]+(?:['-][^\W\d_]+)*", x) for x in parts):
        raise IdentityError("Give a first name and a surname, in letters")
    made = db.one("SELECT COUNT(*) n FROM posts WHERE status!='planned'")["n"]
    if made and not force:
        raise IdentityError(f"{made} posts were already made or published under the current name. Add --force to rename anyway; films already made keep the old name on screen.")
    from . import world
    p = prompts.profile()
    old = p["name"]
    p.update(name=" ".join(parts), first_name=parts[0], surname=parts[-1], hashtag="".join(x[:1].upper() + x[1:] for x in parts))
    _save(p)
    world._universe.cache_clear()
    for f in ("brand/instagram_bio.txt", "brand/youtube_about.txt"):      # the ready-to-paste profile texts follow the name
        t = settings.path(f)
        if t.exists():
            text = re.sub(rf"\b{re.escape(old)}\b", p["name"], t.read_text(encoding="utf-8"))
            t.write_text(re.sub(rf"\b{re.escape(old.split()[0])}\b", parts[0], text), encoding="utf-8")
    cleared = db.run("DELETE FROM posts WHERE status='planned'")      # their captions carried the old name; planning writes them again
    db.log("info", "identity", f"Renamed from {old} to {p['name']}; {cleared} planned posts cleared for re-planning")
    return {"was": old, "now": p["name"], "hashtag": "#" + p["hashtag"], "planned_posts_cleared": cleared,
            "next": ["python -m myra plan --days 30", "python brand/build_assets.py   (redraws the profile picture, banner and intro post)"]}


def bootstrap() -> dict:
    """Runs once after the face is chosen: build the reference set, then set the pass marks from it."""
    db.put("identity_bootstrap", "running")
    try:
        report = build_references()
        marks = calibrate() if len(prompts.profile()["references"]) >= 4 else None
    except Exception:
        db.put("identity_bootstrap", "failed")
        raise
    db.put("identity_bootstrap", "done")
    kept = sum(1 for r in report.values() if r["ok"])
    db.log("info", "identity", f"Reference set ready: {kept} of {len(report)} new references kept" + (f"; pass marks set to {marks}" if marks else "; too few verified references to calibrate, so the default pass marks stay"))
    return {"references": report, "thresholds": marks}


def lora_prepare() -> Path:
    """Dataset and config for training an identity LoRA with mflux on the Apache-2.0 base model.
    The config follows the FLUX.2 example in mflux 0.25.0's own documentation, with laptop memory settings."""
    if verify_lock():
        raise IdentityError("Lock the identity first")
    token = prompts.persona()["token"]
    d = settings.path("identity/character_lora/dataset")
    d.mkdir(parents=True, exist_ok=True)
    imgs = [settings.path("identity", r) for r in prompts.profile()["references"]]
    imgs += [settings.path(a["path"]) for a in db.rows("SELECT path FROM assets WHERE kind='image' AND human_ok=1 AND verdict='pass' ORDER BY similarity DESC LIMIT 20")]
    if len(imgs) < 12:
        raise IdentityError(f"Only {len(imgs)} verified images so far. Approve at least {12 - len(imgs)} more photos first.")
    for i, f in enumerate(imgs):
        shutil.copyfile(f, d / f"{i:02d}{Path(f).suffix}")
        (d / f"{i:02d}.txt").write_text(f"photo of {token} woman, an adult Indian woman", encoding="utf-8")
    (d / "preview_1.txt").write_text(f"photo of {token} woman, an adult Indian woman, in a stone trench coat on a quiet street, 50mm lens", encoding="utf-8")
    double = ["attn.to_q", "attn.to_k", "attn.to_v", "attn.to_out", "attn.add_q_proj", "attn.add_k_proj", "attn.add_v_proj", "attn.to_add_out", "ff.linear_in", "ff.linear_out", "ff_context.linear_in", "ff_context.linear_out"]
    targets = [{"module_path": "transformer_blocks.{block}." + m, "blocks": {"start": 0, "end": 5}, "rank": 16} for m in double]
    targets += [{"module_path": "single_transformer_blocks.{block}." + m, "blocks": {"start": 0, "end": 20}, "rank": 16} for m in ("attn.to_qkv_mlp_proj", "attn.to_out")]
    conf = {"model": "flux2-klein-base-4b", "data": "dataset/", "seed": 42, "steps": 40, "guidance": 1.0, "quantize": 8, "low_ram": True, "gradient_checkpointing": True, "max_resolution": 768,
            "training_loop": {"num_epochs": 60, "batch_size": 1, "timestep_low": 25, "timestep_high": 40}, "optimizer": {"name": "AdamW", "learning_rate": 1e-4},
            "checkpoint": {"output_path": "training", "save_frequency": 100}, "monitoring": {"plot_frequency": 20, "generate_image_frequency": 100},
            "lora_layers": {"targets": targets}}
    f = settings.path("identity/character_lora/train.json")
    f.write_text(json.dumps(conf, indent=2), encoding="utf-8")
    return f
