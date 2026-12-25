"""Official YouTube Data API: Google sign-in in your own browser, then resumable uploads marked as synthetic media."""
import base64
import hashlib
import http.server
import json
import secrets
import urllib.parse
import webbrowser

import requests

from . import guard, settings


class YouTubeError(RuntimeError):
    def __init__(self, msg, retry=False):
        super().__init__(msg)
        self.retry = retry


API, UPLOAD, TOKEN = "https://www.googleapis.com/youtube/v3", "https://www.googleapis.com/upload/youtube/v3/videos", "https://oauth2.googleapis.com/token"
SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"


def authorize():
    """You sign in and consent on Google's own page. Only the resulting token is kept, in .env on this computer."""
    cid, sec = settings.secret("YT_CLIENT_ID"), settings.secret("YT_CLIENT_SECRET")
    if not cid or not sec:
        raise YouTubeError("Put YT_CLIENT_ID and YT_CLIENT_SECRET in .env first")
    ver, state, got = secrets.token_urlsafe(60), secrets.token_urlsafe(24), {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            if q.get("state") == state:
                got.update(q)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab." if q.get("state") == state else b"Not recognised.")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_port}/"
    ch = base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).rstrip(b"=").decode()
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({"client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": SCOPES, "access_type": "offline",
                                                                                 "prompt": "consent", "state": state, "code_challenge": ch, "code_challenge_method": "S256"})
    print("Opening Google's sign-in page. If nothing opens, paste this into your browser:\n" + url)
    webbrowser.open(url)
    while not got:
        srv.handle_request()
    srv.server_close()
    if "code" not in got:
        raise YouTubeError(f"Google said: {got.get('error')}")
    r = guard.request("POST", TOKEN, data={"code": got["code"], "client_id": cid, "client_secret": sec, "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": ver}).json()
    if "refresh_token" not in r:
        raise YouTubeError("Google did not return a lasting token. Try again and accept every permission.")
    settings.write_secret("YT_REFRESH_TOKEN", r["refresh_token"])
    return "YouTube is connected"


def _access():
    rt = settings.secret("YT_REFRESH_TOKEN")
    if not rt:
        raise YouTubeError("YouTube is not connected yet")
    r = guard.request("POST", TOKEN, data={"client_id": settings.secret("YT_CLIENT_ID"), "client_secret": settings.secret("YT_CLIENT_SECRET"), "refresh_token": rt, "grant_type": "refresh_token"})
    j = r.json()
    if "access_token" not in j:
        raise YouTubeError(f"Google sign-in expired or was revoked ({j.get('error')}). Connect YouTube again.")
    return j["access_token"]


def metadata(post) -> dict:
    from . import prompts
    name = prompts.persona()["name"]
    if post["kind"] == "weekly":
        title = f"A week with {name} (AI character): {post['hook'].rstrip('.')}"
    else:
        title = f"{post['hook'].rstrip('.')} | {name} (AI character) #Shorts"
    if len(title) > 100:
        title = post["hook"][:70].rstrip() + f" | {name}" + ("" if post["kind"] == "weekly" else " #Shorts")
    return {"snippet": {"title": title[:100], "description": post["caption"], "tags": [t.lstrip("#") for t in (post["hashtags"] or "").split()], "categoryId": "22", "defaultLanguage": "en"},
            "status": {"privacyStatus": settings.cfg()["publishing"]["youtube_privacy"], "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}


def _err(r):
    try:
        e = r.json()["error"]
        return f"YouTube error {r.status_code}: {e.get('message')}"
    except Exception:
        return f"YouTube error {r.status_code}"


def start(path, post):
    """Opens an upload session. Its address is saved first, so an interrupted upload resumes instead of duplicating."""
    r = guard.request("POST", UPLOAD, params={"uploadType": "resumable", "part": "snippet,status"}, headers={"Authorization": f"Bearer {_access()}", "Content-Type": "application/json; charset=UTF-8",
                      "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(path.stat().st_size)}, data=json.dumps(metadata(post)).encode())
    if r.status_code != 200:
        raise YouTubeError(_err(r), retry=r.status_code >= 500)
    return r.headers["Location"]


def send(session, path):
    size = path.stat().st_size
    h = {"Authorization": f"Bearer {_access()}"}
    q = guard.request("PUT", session, headers={**h, "Content-Range": f"bytes */{size}", "Content-Length": "0"})
    if q.status_code in (200, 201):
        return q.json()["id"]
    if q.status_code == 404:
        raise YouTubeError("The upload session expired", retry=False)
    if q.status_code != 308:
        raise YouTubeError(_err(q), retry=q.status_code >= 500)
    at = int(q.headers["Range"].split("-")[1]) + 1 if q.headers.get("Range") else 0
    with open(path, "rb") as f:
        f.seek(at)
        try:
            r = guard.request("PUT", session, headers={**h, "Content-Range": f"bytes {at}-{size - 1}/{size}", "Content-Length": str(size - at)}, data=f, timeout=1800)
        except requests.RequestException as e:
            raise YouTubeError(f"Connection lost during upload: {type(e).__name__}", retry=True)
    if r.status_code not in (200, 201):
        raise YouTubeError(_err(r), retry=r.status_code >= 500 or r.status_code == 308)
    return r.json()["id"]


def verify():
    j = guard.request("GET", API + "/channels", params={"part": "snippet", "mine": "true"}, headers={"Authorization": f"Bearer {_access()}"}).json()
    return {"channel": j["items"][0]["snippet"]["title"]} if j.get("items") else {"channel": None}


def stats(vid):
    j = guard.request("GET", API + "/videos", params={"part": "statistics", "id": vid}, headers={"Authorization": f"Bearer {_access()}"}).json()
    return {k.replace("Count", "s"): float(v) for k, v in j["items"][0]["statistics"].items()} if j.get("items") else {}
