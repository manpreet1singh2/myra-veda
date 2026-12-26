"""Zero-cost guard. Every outgoing request goes through request(); unknown hosts are refused."""
import os
from urllib.parse import urljoin, urlparse

import requests

from . import db, settings

USER_AGENT = "PersonaStudio/1.1 (personal RSS reader and publisher)"


class CostGuardError(RuntimeError):
    pass


def _match(host, allowed):
    return host == allowed or host.endswith("." + allowed)


def allowed_hosts() -> list:
    hosts = list(settings.load("config/allowed_hosts.yaml")["hosts"])
    hosts += [urlparse(f["url"]).hostname for f in settings.load("rss/feeds.yaml")["feeds"]]
    hosts += [urlparse(f["url"]).hostname for f in settings.load("rss/trending.yaml")["feeds"]]
    brands = settings.load("fashion/brands.yaml")
    for doms in list(brands["brands"].values()) + list((brands.get("licensed_retailers") or {}).values()):
        hosts += doms
    return hosts


def check(url: str, method="GET", quiet=False):
    """quiet: an allowed call is not written to the log (used when asking this computer's own ComfyUI "are you done yet?" every few seconds).
    A blocked call is always logged."""
    u = urlparse(url)
    host = (u.hostname or "").lower()
    local = host in ("127.0.0.1", "localhost")
    ok = u.scheme in (("http", "https") if local else ("https",)) and any(_match(host, h) for h in allowed_hosts())
    if not (ok and quiet):
        db.run("INSERT INTO calls(host,method,allowed) VALUES(?,?,?)", (host, method, int(ok)))
    if not ok:
        db.log("error", "cost-guard", f"Blocked a {method} request to {host or url!r}: it is not in config/allowed_hosts.yaml")
        raise CostGuardError(f"Blocked: {host} is not an approved zero-cost host")


def request(method, url, **kw):
    """requests.request with the allowlist applied to the first URL and to every redirect."""
    kw.setdefault("timeout", 60)
    quiet = kw.pop("quiet", False)
    headers = {"User-Agent": USER_AGENT, **(kw.pop("headers", None) or {})}
    for hop in range(6):
        check(url, method, quiet)
        r = requests.request(method, url, headers=headers, allow_redirects=False, **kw)
        if r.is_redirect and method == "GET":
            nxt = urljoin(url, r.headers["location"])
            if urlparse(nxt).hostname != urlparse(url).hostname:
                headers.pop("Authorization", None)
            kw.pop("params", None)
            url = nxt
            continue
        return r
    raise CostGuardError("Too many redirects")


def paid_keys_present() -> list:
    names = settings.load("config/allowed_hosts.yaml")["paid_env_vars"]
    return [n for n in names if os.environ.get(n)]


def report() -> dict:
    r = db.rows("SELECT host, COUNT(*) n, SUM(1-allowed) blocked, SUM(cost_inr) cost FROM calls GROUP BY host ORDER BY n DESC")
    return {"total_inr": sum(x["cost"] or 0 for x in r), "hosts": r, "paid_keys_in_environment_but_unused": paid_keys_present()}
