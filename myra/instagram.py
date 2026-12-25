"""Official Instagram Graph API publishing (Facebook Login for Business).

Reels and Stories upload straight from this computer, so they need no public hosting. Photos and carousels are fetched
by Instagram from a web address (mediahost.py).
Every container is marked is_ai_generated, which makes Instagram show its AI label."""
import datetime as dt
import json
import os
import time

from . import db, guard, settings


class InstagramError(RuntimeError):
    def __init__(self, msg, retry=False):
        super().__init__(msg)
        self.retry = retry


GRAPH, RUPLOAD = "https://graph.facebook.com", "https://rupload.facebook.com"


def _v(): return settings.cfg()["publishing"]["graph_version"]
def _uid(): return settings.secret("IG_USER_ID")


def _token():
    t = settings.secret("IG_ACCESS_TOKEN")
    if not t or not _uid():
        raise InstagramError("Instagram is not connected yet")
    return t


def call(method, path, **data):
    """The token travels in a header, so it never appears in a web address or a log."""
    kw = {"params": data} if method == "GET" else {"data": data}
    r = guard.request(method, f"{GRAPH}/{_v()}/{path}", headers={"Authorization": f"Bearer {_token()}"}, **kw)
    try:
        j = r.json()
    except ValueError:
        raise InstagramError(f"Instagram answered {r.status_code} without data", retry=r.status_code >= 500)
    if r.status_code >= 400 or "error" in j:
        e = j.get("error", {})
        raise InstagramError(f"Instagram error {e.get('code')}: {e.get('error_user_msg') or e.get('message')}", retry=bool(e.get("is_transient")) or r.status_code >= 500 or e.get("code") in (1, 2, 4, 17, 32, 613))
    return j


def verify() -> dict:
    return call("GET", _uid(), fields="username,name,media_count")


def _ask(token, path, **params) -> dict:
    r = guard.request("GET", f"{GRAPH}/{_v()}/{path}", headers={"Authorization": f"Bearer {token}"}, params=params)
    j = r.json()
    if r.status_code >= 400 or "error" in j:
        e = j.get("error", {})
        raise InstagramError(f"Instagram error {e.get('code')}: {e.get('error_user_msg') or e.get('message')}")
    return j


def lifetime(token) -> dict:
    """When Meta says a token stops working: {"expires": "2027-02-22"}, {"expires": "never"} or {"expires": None} when Meta does not say.
    Meta answers only for some kinds of token, so no answer is not an error. This is the one request that carries the token as a
    parameter, because that is how Meta defines it; the guard logs no parameters, and a failure is dropped without its text."""
    try:
        ends = int(_ask(token, "debug_token", input_token=token)["data"]["expires_at"])
        if ends == 0:
            return {"expires": "never"}
        when = dt.datetime.fromtimestamp(ends, dt.timezone.utc)
    except Exception:
        return {"expires": None}
    return {"expires": when.date().isoformat(), "hours_left": int((when - dt.datetime.now(dt.timezone.utc)).total_seconds() // 3600)}


def key_note(today=None) -> str:
    """One line for the audit, from what was noted when the key was saved. No request is made."""
    if not settings.secret("IG_ACCESS_TOKEN"):
        return "not connected"
    k = db.get("ig_key") or {}
    if k.get("expires") == "never":
        return "connected; the key does not expire"
    if not k.get("expires"):
        return "connected; Meta did not say when the key expires. A long-lived user token lasts 60 days"
    left = (dt.date.fromisoformat(k["expires"]) - (today or dt.date.today())).days
    if left < 0:
        return f"the key expired on {k['expires']}: make a new one (docs/CONNECT_ACCOUNTS.md) and run `python -m myra key instagram`"
    return f"connected; the key expires on {k['expires']}, in {left} days" + (": make a new one now (docs/CONNECT_ACCOUNTS.md)" if left <= 10 else "")


def _pages(token) -> list:
    """The Facebook Pages a token can see, each with its Instagram account if it has one. Works with a Page token and with a user token."""
    fields = "name,instagram_business_account{id,username}"
    try:
        return [_ask(token, "me", fields=fields)]                  # a Page token: "me" is the Page
    except InstagramError:
        return _ask(token, "me/accounts", fields=fields).get("data", [])        # a user token: the Pages it was given


def accounts(token) -> list:
    """The Instagram professional accounts a token can publish to."""
    return [{"id": p["instagram_business_account"]["id"], "username": p["instagram_business_account"].get("username", ""), "page": p.get("name", "")}
            for p in _pages(token) if p.get("instagram_business_account")]


def set_key(read=None, choose=input) -> dict:
    """For `python -m myra key instagram`: ask for the token without showing it, find the account it belongs to,
    keep both in .env only, and read the account's name back from Instagram as proof."""
    import getpass
    token = (read or getpass.getpass)("Paste the Instagram (Facebook) access token (it stays hidden), then press Enter: ").strip()
    if not token or any(c.isspace() for c in token):
        raise ValueError("That is not one token. Paste the token alone")
    found = accounts(token)
    if not found:
        # Meta lists no Page for some tokens that still reach the Instagram account. The first real token, on 24 December 2026, was one:
        # the Page and the account were ticked in the consent window, the Page list came back empty, and publishing calls worked.
        number = choose("This token lists no Facebook Page with an Instagram account on it. If you know the Instagram account's number "
                        "(IG_USER_ID: digits only, shown in Meta's Access Token Debugger under the instagram permissions), type it. Otherwise press Enter: ").strip()
        if not number.isdigit():
            if not _pages(token):
                raise InstagramError("This token sees no Facebook Page at all. Either the Page was not ticked in the consent window, or the Page sits in a business portfolio and the token "
                                     "was made without the business_management permission. Make the token again, or give the Instagram account's number. Nothing was saved")
            raise InstagramError("This token sees the Facebook Page but no Instagram professional account on it. Link the Instagram account to the Page, and tick both in the consent window when the token is made. Nothing was saved")
        try:
            name = _ask(token, number, fields="username")["username"]
            _ask(token, f"{number}/content_publishing_limit", fields="quota_usage")       # reading is not enough: this one needs the right to publish
        except (InstagramError, KeyError) as e:
            raise InstagramError(f"This token cannot publish to the account with that number ({e}). Nothing was saved") from None
        found = [{"id": number, "username": name, "page": ""}]
    if len(found) > 1:
        pick = choose(f"This token reaches {', '.join('@' + a['username'] for a in found)}. Which one is this studio's? @").strip().lstrip("@").lower()
        found = [a for a in found if a["username"].lower() == pick]
        if not found:
            raise ValueError("No account of that name behind this token. Nothing was saved")
    settings.write_secret("IG_USER_ID", found[0]["id"])
    settings.write_secret("IG_ACCESS_TOKEN", token)
    os.environ.pop("IG_USER_ID", None), os.environ.pop("IG_ACCESS_TOKEN", None)       # the new values are the ones that count from here on
    me = verify()
    life = lifetime(token)
    db.put("ig_key", {"saved": dt.date.today().isoformat(), "expires": life["expires"]})
    short = life.get("hours_left", 10 ** 6) < 48
    return {"saved": True, "account": "@" + (me.get("username") or found[0]["username"]), "posts_so_far": me.get("media_count"), "IG_USER_ID": found[0]["id"], "through_page": found[0]["page"],
            "expires": life["expires"] or "Meta did not say",
            "note": ("This token stops working within two days. If it was made just now, it is the short-lived kind: extend it in Meta's Access Token Tool and run this command again with the long one"
                     if short else "The token is in .env on this computer and nowhere else. IG_USER_ID is not a secret; GitHub needs the same number")}


def quota() -> dict:
    d = call("GET", f"{_uid()}/content_publishing_limit", fields="quota_usage,config")["data"][0]
    return {"used": d["quota_usage"], "total": d.get("config", {}).get("quota_total")}


def create_video(path, kind, caption, audio=None):
    """audio: Reels only. {"audio_id", "audio_volume", "video_volume"} from Instagram's own audio library (igaudio.py);
    Instagram then lays that track over the film itself."""
    d = {"media_type": "STORIES" if kind == "story" else "REELS", "upload_type": "resumable", "is_ai_generated": "true"}
    if kind != "story":
        d.update(caption=caption, share_to_feed="true")
        if audio:
            d["audio_configuration"] = json.dumps(audio, separators=(",", ":"))
    cid = call("POST", f"{_uid()}/media", **d)["id"]
    size = path.stat().st_size
    with open(path, "rb") as f:
        r = guard.request("POST", f"{RUPLOAD}/ig-api-upload/{_v()}/{cid}", headers={"Authorization": f"OAuth {_token()}", "offset": "0", "file_size": str(size), "Content-Type": "application/octet-stream"}, data=f, timeout=900)
    ok = r.status_code < 400
    try:
        ok = ok and r.json().get("success", True)
    except ValueError:
        ok = False
    if not ok:
        raise InstagramError(f"Upload failed ({r.status_code}): {r.text[:300]}", retry=True)
    return cid


def create_image(url, caption, alt):
    """A single photo for the feed. Instagram fetches it from `url`, so that address must be public."""
    return call("POST", f"{_uid()}/media", image_url=url, caption=caption, alt_text=alt, is_ai_generated="true")["id"]


def create_carousel(urls, caption, alts):
    if not 2 <= len(urls) <= 10:
        raise InstagramError("A carousel needs 2 to 10 photos")
    kids = [call("POST", f"{_uid()}/media", image_url=u, is_carousel_item="true", alt_text=a)["id"] for u, a in zip(urls, alts)]
    for k in kids:
        wait(k)
    return call("POST", f"{_uid()}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption, is_ai_generated="true")["id"]


def status(cid):
    return call("GET", cid, fields="status_code,status")


def wait(cid, tries=30, pause=10):
    for i in range(tries):
        s = status(cid)
        if s["status_code"] in ("FINISHED", "PUBLISHED"):
            return s["status_code"]
        if s["status_code"] in ("ERROR", "EXPIRED"):
            raise InstagramError(f"Instagram could not process the file: {s.get('status') or s['status_code']}")
        time.sleep(pause)
    raise InstagramError("Instagram is still processing the file", retry=True)


def publish(cid):
    return call("POST", f"{_uid()}/media_publish", creation_id=cid)["id"]


def permalink(mid):
    return call("GET", mid, fields="permalink").get("permalink")


def recent(limit=30) -> list:
    return call("GET", f"{_uid()}/media", fields="id,caption,permalink,timestamp", limit=limit).get("data", [])


def insights(mid, kind):
    names = "reach,replies,shares" if kind == "story" else "reach,likes,comments,saved,shares" + (",views" if kind == "reel" else "")
    return {m["name"]: m["values"][0]["value"] for m in call("GET", f"{mid}/insights", metric=names)["data"]}
