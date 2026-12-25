"""RSS intelligence. Stores headline, link, date and publisher only; never article text or pictures."""
import calendar
import datetime as dt
import re
from collections import Counter
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import feedparser

from . import db, guard, settings

# Each theme can end up in a public caption ("the fashion pages are full of ... this week"), so the patterns are narrow on purpose:
# "to watch" is not about watches, a "fashion house" is not a house, and "resort wear" is not a hotel.
THEMES = {"tailoring": r"tailor|\bsuits?\b|\bsuiting\b|blazer", "quiet luxury": r"quiet luxury|minimalis|understated",
          "craft and handloom": r"\bcrafts?\b|craftsmanship|handloom|artisan|\bweav|textile|embroider", "sari and Indian fashion": r"\bsaris?\b|sarees?\b|lehenga|\bkurta|indian (?:wear|couture|bridal|fashion|textiles?|designers?)",
          "handbags": r"\bbags?\b|handbag", "watches": r"\bwatches\b|wristwatch|watchmak|horolog|timepiece|chronograph", "jewellery": r"jewel",
          "hotels": r"\bhotels?\b|hospitality|\bresorts?\b(?!\s+(?:wear|collections?|shows?|season|20\d\d))", "interiors": r"interior|furniture|\bvillas?\b|apartment|home decor",
          "architecture": r"architect|pavilion|museum", "beauty": r"skincare|beauty|fragrance|perfume", "resort and travel": r"\btravel|cruise|destination|resort wear|holiday",
          "technology": r"\bai\b|technology|wearable|robot", "sustainability": r"sustainab|recycl|circular", "runway": r"runway|fashion week|\bcollections?\b|couture"}
SKIP = re.compile(r"\b(killed|dead|dies|death|war|lawsuit|arrest|assault|layoffs?|bankrupt\w*)\b", re.I)


def allowed_by_robots(url) -> bool:
    u = urlparse(url)
    r = guard.request("GET", f"{u.scheme}://{u.netloc}/robots.txt", timeout=20)
    if r.status_code in (401, 403):
        return False
    if r.status_code >= 500:
        raise RuntimeError("robots.txt is unavailable")
    if r.status_code >= 400:
        return True
    p = RobotFileParser()
    p.parse(r.text.splitlines())
    return p.can_fetch(guard.USER_AGENT, url)


def parse(content: bytes, feed: dict) -> list:
    out = []
    for e in feedparser.parse(content).entries[:60]:
        title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", e.get("title", ""))).strip()[:240]
        link = e.get("link", "")
        if not title or urlparse(link).scheme not in ("http", "https") or SKIP.search(title):
            continue
        t = e.get("published_parsed") or e.get("updated_parsed")
        out.append({"feed": feed["id"], "title": title, "link": link, "published": dt.datetime.fromtimestamp(calendar.timegm(t), dt.timezone.utc).isoformat() if t else None, "topics": ",".join(feed["topics"])})
    return out


def _get(feed):
    if not allowed_by_robots(feed["url"]):
        raise RuntimeError("robots.txt does not allow it")
    r = guard.request("GET", feed["url"], timeout=30)
    r.raise_for_status()
    items = parse(r.content, feed)
    if not items:
        raise RuntimeError("no RSS items found")
    return items


def refresh() -> dict:
    rep = {}
    for f in settings.load("rss/feeds.yaml")["feeds"]:
        if not f["enabled"]:
            continue
        try:
            items = _get(f)
            rep[f["id"]] = sum(1 for i in items if db.run("INSERT OR IGNORE INTO feed_items(feed,title,link,published,topics,score) VALUES(:feed,:title,:link,:published,:topics,:score)", {**i, "score": score(i["title"])}))
        except Exception as e:
            why = f"could not be reached ({type(e).__name__})" if isinstance(e, OSError) else db.redact(e)
            rep[f["id"]] = f"skipped: {why}"
            db.log("warn", "rss", f"{f['name']}: {why}")
    db.put("rss_last", {"at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "result": rep})
    return rep


def check_all() -> dict:
    """Test every listed feed, including those switched off."""
    out = {}
    for f in settings.load("rss/feeds.yaml")["feeds"]:
        try:
            out[f["id"]] = f"ok, {len(_get(f))} items"
        except Exception as e:
            out[f["id"]] = "no: " + (f"could not be reached ({type(e).__name__})" if isinstance(e, OSError) else db.redact(e))
    return out


def score(title) -> float:
    return float(sum(1 for p in THEMES.values() if re.search(p, title, re.I)))


def trends(days=14) -> list:
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days)).isoformat()
    c, ex = Counter(), {}
    for r in db.rows("SELECT title,link,feed FROM feed_items WHERE COALESCE(published,fetched_at)>=? ORDER BY published DESC, id", (since,)):
        for name, p in THEMES.items():
            if re.search(p, r["title"], re.I):
                c[name] += 1
                ex.setdefault(name, {"title": r["title"], "link": r["link"], "feed": r["feed"]})
    return [{"theme": n, "count": k, "example": ex[n]} for n, k in c.most_common(10)]
