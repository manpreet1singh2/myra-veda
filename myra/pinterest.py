"""Posts Myra's own photo and Reel to her Pinterest board through the official API v5 (free).

Quick test: secret PINTEREST_ACCESS_TOKEN (sandbox only). For good: PINTEREST_APP_ID, PINTEREST_APP_SECRET. The user token is never pasted anywhere: connect() swaps the one-time code for it
and keeps it encrypted (key: the app secret) in state_hourly/. It renews itself.
PINTEREST_ENV=sandbox: pins only the owner can see (Trial access). PINTEREST_ENV=production: public pins (needs Standard access)."""
import base64
import json
import os
import subprocess
import time
from pathlib import Path

from . import guard, settings

BOARD, REDIRECT = "Myra Veda", "http://localhost/"

class PinterestError(RuntimeError):
    pass

def _env(): return "production" if os.environ.get("PINTEREST_ENV") == "production" else "sandbox"
def _base(): return "https://api.pinterest.com/v5" if _env() == "production" else "https://api-sandbox.pinterest.com/v5"
def _file(): return Path(settings.ROOT) / "state_hourly" / f"pinterest-{_env()}.enc"

def _keys():
    k = [os.environ.get(n, "").strip() for n in ("PINTEREST_APP_ID", "PINTEREST_APP_SECRET")]
    if not all(k):
        raise PinterestError("PINTEREST_APP_ID or PINTEREST_APP_SECRET is missing in the GitHub secrets")
    return k

def _crypt(data, *flags):
    r = subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-a", "-pass", "env:PIN_KEY", *flags], input=data, capture_output=True,
                       env={**os.environ, "PIN_KEY": _keys()[1]})
    if r.returncode:
        raise PinterestError("the saved Pinterest token cannot be read (was the app secret reset?): connect again")
    return r.stdout

def _json(r, what):
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.status_code >= 400:
        raise PinterestError(f"{what}: Pinterest error {r.status_code}/{j.get('code')}: {j.get('message')}")
    return j

def _token(**form):
    basic = base64.b64encode(":".join(_keys()).encode()).decode()
    j = _json(guard.request("POST", f"{_base()}/oauth/token", headers={"Authorization": f"Basic {basic}"}, data=form), "token")
    t = {"access": j["access_token"], "until": time.time() + j.get("expires_in", 2592000), "refresh": j.get("refresh_token") or form.get("refresh_token")}
    _file().parent.mkdir(parents=True, exist_ok=True)
    _file().write_bytes(_crypt(json.dumps(t).encode(), "-e"))
    return t

def access():
    pasted = os.environ.get("PINTEREST_ACCESS_TOKEN", "").strip()
    if pasted and _env() == "sandbox" and not _file().exists():
        return pasted  # the test token from Pinterest's app page
    if not _file().exists():
        raise PinterestError(f"Pinterest ({_env()}) is not connected yet: run the pinterest-connect mode once")
    t = json.loads(_crypt(_file().read_bytes(), "-d"))
    if t["until"] - time.time() < 20 * 86400:  # renewed about every ten days, long before the 60-day limit
        t = _token(grant_type="refresh_token", refresh_token=t["refresh"])
    return t["access"]

def call(method, path, **kw):
    return _json(guard.request(method, f"{_base()}/{path}", headers={"Authorization": f"Bearer {access()}"}, **kw), path)

def connect(code):
    if not code.strip():
        raise PinterestError("paste the code from the address bar into the 'code' field")
    _token(grant_type="authorization_code", code=code.strip(), redirect_uri=REDIRECT)
    return {"connected": call("GET", "user_account").get("username"), "environment": _env(), "board": board()}

def board():
    """The id of her board; it is made the first time."""
    mark = None
    while True:
        j = call("GET", "boards", params={"page_size": 100, **({"bookmark": mark} if mark else {})})
        for b in j.get("items", []):
            if b["name"].strip().lower() == BOARD.lower():
                return b["id"]
        mark = j.get("bookmark")
        if not mark:
            return call("POST", "boards", json={"name": BOARD, "description": "Myra Veda, a fictional AI-generated character."})["id"]

def _pin(title, text, media):
    j = call("POST", "pins", json={"board_id": board(), "title": title[:100], "description": text[:800], "alt_text": "Myra Veda, a fictional AI-generated character",
                                   "ai_disclosures": {"values": ["AI_MODIFIED"]}, "media_source": media})
    return f"https://www.pinterest.com/pin/{j['id']}/"

def _b64(p): return base64.b64encode(Path(p).read_bytes()).decode()

def photo(path, title, text):
    return _pin(title, text, {"source_type": "image_base64", "content_type": "image/jpeg", "data": _b64(path)})

def reel(path, cover, title, text, tries=30, pause=10):
    m = call("POST", "media", json={"media_type": "video"})
    with open(path, "rb") as f:
        r = guard.request("POST", m["upload_url"], data=m["upload_parameters"], files={"file": ("reel.mp4", f)}, timeout=600)
    if r.status_code >= 300:
        raise PinterestError(f"video upload failed ({r.status_code})")
    for _ in range(tries):
        s = call("GET", f"media/{m['media_id']}").get("status")
        if s == "succeeded":
            return _pin(title, text, {"source_type": "video_id", "media_id": m["media_id"], "cover_image_content_type": "image/jpeg", "cover_image_data": _b64(cover)})
        if s == "failed":
            raise PinterestError("Pinterest could not process the video")
        time.sleep(pause)
    raise PinterestError("Pinterest is still processing the video")
