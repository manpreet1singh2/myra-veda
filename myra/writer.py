"""Optional caption writers.

The written library always produces a caption. A writer may then reword that caption's one line, a few posts at a time, for
the posts coming up next. Writers are asked in the order given in settings (`writer.order`): Groq first, then a local Ollama
model. If one cannot answer, the next is asked; if none can, the library's own line stays. A reworded line is used only if
it passes the same checks as every caption, so a writer can change the wording of a post but never what it claims.

Groq uses ONE key (GROQ_API_KEY) from one account on the Free plan, which cannot be billed. When Groq says the allowance is
used up, the studio waits until the time Groq gives. It does not move on to a second account: Groq's acceptable-use policy
forbids spreading use over several accounts to get past its limits, and the library covers the gap anyway."""
import datetime as dt
import hashlib
import json
import re

import requests

from . import db, guard, settings

GROQ = "https://api.groq.com/openai/v1"
PREFERRED = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.3-70b-versatile", "qwen/qwen3.8-27b", "llama-3.1-8b-instant")
NOT_FOR_TEXT = ("whisper", "tts", "guard", "orpheus", "playai", "speech", "embed", "vision")
PROMPT = ("Rewrite one caption line for an Instagram post by a fictional lifestyle character. First person, calm, a little dry, plain words. "
          "At most {words} words, one or two sentences. Keep every fact in the line and add none: no new places, people, brands, prices, purchases, "
          "offers or claims of real travel. No emojis, no hashtags, no question to the reader. "
          'Answer with JSON only, like {{"text": "..."}}.\nFirst line of the post (do not repeat it): {hook}\nLine to rewrite: {body}')


class Resting(Exception):
    """This writer cannot be used right now (no key, allowance used up, key refused, switched off)."""


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _groq_cfg():
    return settings.cfg().get("groq") or {}


def _fingerprint(key):
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def _calls_key():
    return "groq_calls:" + _now().date().isoformat()


def groq_state() -> dict:
    """Why Groq can or cannot be asked right now. Never includes the key."""
    c, key = _groq_cfg(), settings.secret("GROQ_API_KEY").strip()
    wait = db.get("groq_wait_until")
    several = bool(re.search(r"[\s,;|]", key))          # two keys in one line: one account only, so neither is used
    return {"on": bool(c.get("enabled", True)), "key": bool(key) and not several, "several_keys": several,
            "refused": bool(key) and db.get("groq_refused") == _fingerprint(key),
            "waiting_until": wait if wait and dt.datetime.fromisoformat(wait) > _now() else None,
            "today": db.get(_calls_key(), 0), "cap": c.get("max_per_day", 80), "model": (db.get("groq_model") or {}).get("id")}


def _groq_ready():
    s = groq_state()
    if s["several_keys"] and db.get("groq_several_told") != _now().date().isoformat():
        db.put("groq_several_told", _now().date().isoformat())
        db.log("warn", "captions", "GROQ_API_KEY holds more than one key. Groq is used with one key from one account, so neither is used. Keep one (docs/CONNECT_ACCOUNTS.md).")
    if not (s["on"] and s["key"]) or s["refused"] or s["waiting_until"] or s["today"] >= s["cap"]:
        raise Resting()


def _groq_answer(r):
    """Turn Groq's refusals into a rest. Limits are respected, never worked around."""
    key = settings.secret("GROQ_API_KEY").strip()
    if r.status_code == 429:
        try:
            secs = float(r.headers.get("retry-after", 3600))
        except ValueError:
            secs = 3600
        until = _now() + dt.timedelta(seconds=min(max(secs, 60), 86400))
        db.put("groq_wait_until", until.isoformat())
        db.log("info", "captions", f"Groq's free allowance is used up for now. The built-in captions are used until {until.astimezone():%H:%M}.")
        raise Resting()
    if r.status_code in (401, 403):
        db.put("groq_refused", _fingerprint(key))
        db.log("warn", "captions", "Groq refused the key in .env. The built-in captions are used until the key is replaced.")
        raise Resting()
    if r.status_code == 404:
        db.put("groq_model", None)          # the model was retired: look for another next time
    if r.status_code >= 400:
        raise ValueError(f"Groq answered {r.status_code}: {r.text[:160]}")
    return r.json()


def set_key(read=None) -> dict:
    """For `python -m myra key groq`: ask for the key without showing it, keep it in .env only, and try it once."""
    import getpass
    key = (read or getpass.getpass)("Paste the Groq key (it stays hidden), then press Enter: ").strip()
    if not key or re.search(r"[\s,;|]", key):
        raise ValueError("That is not one key. Paste a single key, from one account on Groq's Free plan")
    settings.write_secret("GROQ_API_KEY", key)
    for k in ("groq_refused", "groq_wait_until", "groq_model"):
        db.put(k, None)
    try:
        ids = [m["id"] for m in _groq_answer(guard.request("GET", GROQ + "/models", headers={"Authorization": f"Bearer {key}"}, timeout=20)).get("data", [])]
    except Resting:
        return {"saved": True, "works": False, "note": "Groq did not accept this key, or its allowance is used up for now. The built-in captions are used meanwhile"}
    except (requests.RequestException, ValueError, guard.CostGuardError) as e:
        return {"saved": True, "works": None, "note": f"Saved, but Groq could not be reached to try it ({type(e).__name__})"}
    return {"saved": True, "works": True, "models_on_offer": len(ids), "note": "Groq rewords the next captions. The key is in .env on this computer and nowhere else"}


def _groq_model(auth) -> str:
    want = _groq_cfg().get("model", "auto")
    if want != "auto":
        return want
    today, had = _now().date().isoformat(), db.get("groq_model") or {}
    if had.get("day") == today and had.get("id"):
        return had["id"]
    ids = [m["id"] for m in _groq_answer(guard.request("GET", GROQ + "/models", headers=auth, timeout=20)).get("data", []) if m.get("active", True)]
    pick = next((p for p in PREFERRED if p in ids), None) or next((i for i in ids if not any(w in i.lower() for w in NOT_FOR_TEXT)), None)
    if not pick:
        raise ValueError("Groq lists no text model for this key")
    db.put("groq_model", {"id": pick, "day": today})
    return pick


def _groq(prompt) -> str:
    _groq_ready()
    auth = {"Authorization": f"Bearer {settings.secret('GROQ_API_KEY').strip()}"}
    model = _groq_model(auth)
    db.put(_calls_key(), db.get(_calls_key(), 0) + 1)
    j = _groq_answer(guard.request("POST", GROQ + "/chat/completions", headers=auth, timeout=40,
                                   json={"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.9, "max_completion_tokens": 700}))
    return j["choices"][0]["message"]["content"]


def _ollama(prompt) -> str:
    o = settings.cfg().get("ollama") or {}
    if not o.get("enabled"):
        raise Resting()
    r = guard.request("POST", o["url"] + "/api/generate", json={"model": o["model"], "prompt": prompt, "stream": False, "format": "json"}, timeout=120)
    if r.status_code >= 400:
        raise ValueError(f"Ollama answered {r.status_code}")
    return r.json()["response"]


WRITERS = {"groq": _groq, "ollama": _ollama}


def order() -> list:
    return [w for w in (settings.cfg().get("writer") or {}).get("order", ["groq", "ollama"]) if w in WRITERS]


def available() -> list:
    """The writers that could be asked right now, in order."""
    out = []
    for name in order():
        if name == "groq":
            try:
                _groq_ready()
                out.append(name)
            except Resting:
                pass
        elif (settings.cfg().get("ollama") or {}).get("enabled"):
            out.append(name)
    return out


def _text(raw: str) -> str:
    """Models wrap answers in many ways. Take the "text" value if there is JSON, else the bare line."""
    raw = (raw or "").strip()
    m = re.search(r"\{.*\}", raw, re.S)
    if m:
        try:
            raw = str(json.loads(m[0]).get("text", ""))
        except ValueError:
            pass
    return re.sub(r"\s+", " ", raw).strip().strip('"“”').strip()


def reword(hook: str, body: str):
    """Ask each writer in turn. Returns (text, writer name) or None. The caller checks the text before using it."""
    prompt = PROMPT.format(words=max(14, min(45, len(body.split()) + 8)), hook=hook, body=body)
    for name in order():
        try:
            text = _text(WRITERS[name](prompt))
            if text:
                return text, name
        except Resting:
            continue
        except (requests.RequestException, ValueError, KeyError, TypeError, IndexError) as e:
            db.log("warn", "captions", f"{name} could not reword a caption: {type(e).__name__}: {e}")
    return None
