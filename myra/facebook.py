"""Posts the same Reel to the Facebook Page through Meta's official Page Reels API (free). The Page token travels in a header, never in a web address.
Facebook has no AI-label switch in this API, so the caption (which already carries the disclosure line) is what tells people."""
import time

from . import guard, settings

GRAPH, RUPLOAD = "https://graph.facebook.com", "https://rupload.facebook.com"


class FacebookError(RuntimeError):
    pass


def connected() -> bool:
    return bool(settings.secret("FB_PAGE_ID") and settings.secret("FB_PAGE_ACCESS_TOKEN"))


def _v(): return settings.cfg()["publishing"]["graph_version"]


def _call(method, path, **data):
    tok = settings.secret("FB_PAGE_ACCESS_TOKEN")
    kw = {"params": data} if method == "GET" else {"data": data}
    r = guard.request(method, f"{GRAPH}/{_v()}/{path}", headers={"Authorization": f"Bearer {tok}"}, **kw)
    try:
        j = r.json()
    except ValueError:
        raise FacebookError(f"Facebook answered {r.status_code} without data")
    if r.status_code >= 400 or "error" in j:
        e = j.get("error", {})
        raise FacebookError(f"Facebook error {e.get('code')}: {e.get('error_user_msg') or e.get('message')}")
    return j


def post_reel(path, caption, tries=30, pause=10) -> dict:
    """Uploads the film as a Page Reel and waits until Facebook says it is published."""
    if not connected():
        raise FacebookError("Facebook is not connected yet")
    page = settings.secret("FB_PAGE_ID")
    tok = settings.secret("FB_PAGE_ACCESS_TOKEN")
    start = _call("POST", f"{page}/video_reels", upload_phase="start")
    vid, url = start["video_id"], start["upload_url"]
    size = path.stat().st_size
    with open(path, "rb") as f:
        r = guard.request("POST", url, headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)}, data=f, timeout=900)
    if r.status_code >= 400:
        raise FacebookError(f"Upload failed ({r.status_code}): {r.text[:200]}")
    _call("POST", f"{page}/video_reels", upload_phase="finish", video_id=vid, video_state="PUBLISHED", description=caption)
    state = "unknown"
    for _ in range(tries):
        st = _call("GET", vid, fields="status").get("status", {})
        state = (st.get("video_status") or "").lower()
        if state in ("ready", "published") or (st.get("publishing_phase") or {}).get("status") == "complete":
            return {"video_id": vid, "link": f"https://www.facebook.com/reel/{vid}"}
        if state == "error":
            raise FacebookError("Facebook could not process the video")
        time.sleep(pause)
    raise FacebookError(f"Facebook did not finish processing the video (last state: {state})")
