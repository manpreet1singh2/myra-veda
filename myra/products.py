"""Verified product facts. A record exists only if it was read from structured data on an official page. Nothing is guessed."""
import datetime as dt
import html
import json
import re
from urllib.parse import urlparse

from . import db, guard, rss, settings


class ProductError(RuntimeError):
    pass


def brand_for(url):
    host = (urlparse(url).hostname or "").lower()
    b = settings.load("fashion/brands.yaml")
    for source, table in (("official", b["brands"]), ("licensed retailer", b.get("licensed_retailers") or {})):
        for name, doms in table.items():
            if any(host == d or host.endswith("." + d) for d in doms):
                return name, source
    raise ProductError(f"{host} is not an official brand site or an approved retailer")


def _walk(x):
    if isinstance(x, list):
        for i in x:
            yield from _walk(i)
    elif isinstance(x, dict):
        yield x
        for v in x.values():
            if isinstance(v, (dict, list)):
                yield from _walk(v)


def extract(page: str) -> dict:
    """Reads schema.org Product data. Missing facts stay empty."""
    for raw in re.findall(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", page, re.S | re.I):
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for x in _walk(data):
            t = x.get("@type")
            if "Product" in (t if isinstance(t, list) else [t]) and x.get("name"):
                offers = [o for o in _walk(x.get("offers") or []) if o.get("price") or o.get("lowPrice")]
                o = offers[0] if len({(str(q.get("price")), q.get("priceCurrency")) for q in offers}) == 1 else {}
                try:
                    price = float(str(o.get("price")).replace(",", "")) if o.get("price") else None
                except ValueError:
                    price = None
                return {"name": html.unescape(str(x["name"])).strip()[:200], "category": str(x.get("category") or "")[:80] or None, "price": price if o.get("priceCurrency") else None,
                        "currency": o.get("priceCurrency") if price else None, "availability": str(o.get("availability") or "").rsplit("/", 1)[-1] or None}
    raise ProductError("The page has no structured product data, so nothing was saved")


def add(url) -> dict:
    if urlparse(url).scheme != "https":
        raise ProductError("Use the https address of the product page")
    brand, source = brand_for(url)
    if not rss.allowed_by_robots(url):
        raise ProductError("The site's robots.txt does not allow this page to be read")
    r = guard.request("GET", url, timeout=30)
    r.raise_for_status()
    return save(url, brand, source, extract(r.text))


def save(url, brand, source, p):
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    db.run("""INSERT INTO products(brand,name,category,url,price,currency,availability,verified_at,source) VALUES(?,?,?,?,?,?,?,?,?)
        ON CONFLICT(url) DO UPDATE SET name=excluded.name,category=excluded.category,price=excluded.price,currency=excluded.currency,availability=excluded.availability,verified_at=excluded.verified_at,source=excluded.source""",
           (brand, p["name"], p["category"], url, p["price"], p["currency"], p["availability"], now, source))
    return db.one("SELECT * FROM products WHERE url=?", (url,))


def _cut():
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(settings.load("fashion/brands.yaml")["max_age_days"])).isoformat(timespec="seconds")


def fresh(brand) -> bool:
    return bool(db.one("SELECT 1 x FROM products WHERE brand=? AND verified_at>=?", (brand, _cut())))


def listing():
    return [{**p, "stale": p["verified_at"] < _cut()} for p in db.rows("SELECT * FROM products ORDER BY verified_at DESC")]
