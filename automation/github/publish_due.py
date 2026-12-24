#!/usr/bin/env python3
"""Runs on GitHub Actions. Publishes Instagram posts that the studio uploaded earlier and that are now due.

It keeps no state and needs no files: Instagram itself says whether each post is still waiting (FINISHED)
or already live (PUBLISHED), so running this twice can never post twice. Python standard library only."""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

GRAPH = os.environ.get("GRAPH_URL", "https://graph.facebook.com")
VERSION = os.environ.get("GRAPH_VERSION", "v25.0")


def secret(name):
    """A pasted secret often carries a line break or a space at its end. Inside it, either would break the request."""
    value = os.environ.get(name, "").strip()
    if not value or any(c.isspace() or not c.isascii() or not c.isprintable() for c in value):
        raise RuntimeError(f"the secret {name} is empty, or holds a space, a line break or a letter no key has. Paste it again")
    return value


def call(method, path, **params):
    """The token travels in a header and is never printed."""
    url, data = f"{GRAPH}/{VERSION}/{path}", None
    if method == "GET":
        url += "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={"Authorization": "Bearer " + secret("IG_ACCESS_TOKEN")})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            err = json.load(e).get("error", {})
        except Exception:
            err = {}
        raise RuntimeError(f"Instagram error {err.get('code', e.code)}: {err.get('message', 'no details given')}") from None


def state_of(container):
    return call("GET", container, fields="status_code")["status_code"]


def run(queue, now=None) -> int:
    now = now or dt.datetime.now(dt.timezone.utc)
    if queue.get("stopped"):
        print("The studio is paused or stopped. Nothing was published.")
        return 0
    grace = dt.timedelta(hours=queue.get("grace_hours", 6))
    problems = 0
    for item in queue.get("items", []):
        due, label = dt.datetime.fromisoformat(item["due"]), f"post {item['post']} ({item['kind']})"
        if due > now:
            continue
        if now - due > grace:
            print(f"{label}: more than {queue.get('grace_hours', 6)} hours late, left alone")
            continue
        try:
            state = state_of(item["container"])
            if state == "PUBLISHED":
                print(f"{label}: already live")
            elif state == "IN_PROGRESS":
                print(f"{label}: Instagram is still processing it; the next run tries again")
            elif state != "FINISHED":
                print(f"{label}: cannot be published, Instagram says {state}")
                problems += 1
            else:
                call("POST", f"{secret('IG_USER_ID')}/media_publish", creation_id=item["container"])
                print(f"{label}: published")
        except Exception as e:
            # The answer can get lost after Instagram has accepted the post. Ask once more before calling it a failure.
            try:
                live = state_of(item["container"]) == "PUBLISHED"
            except Exception:
                live = False
            if live:
                print(f"{label}: published")
            else:
                print(f"{label}: {e}")
                problems += 1
    return 1 if problems else 0        # a failed run makes GitHub email the repository owner


def lifetime(now=None):
    """(sentence, soon): how long Meta says the key lasts. Meta answers only for some kinds of key; no answer is not a failure.
    This one question carries the key as a parameter, because that is how Meta defines it. Nothing of it is printed."""
    try:
        ends = int(call("GET", "debug_token", input_token=secret("IG_ACCESS_TOKEN"))["data"]["expires_at"])
    except Exception:
        return "Meta did not say when this key expires.", False
    if ends == 0:
        return "This key does not expire.", False
    when, now = dt.datetime.fromtimestamp(ends, dt.timezone.utc), now or dt.datetime.now(dt.timezone.utc)
    hours = int((when - now).total_seconds() // 3600)
    if hours < 48:
        return (f"This key expires in about {max(hours, 0)} hours. If it was made just now, it is the short-lived kind: extend it in "
                "Meta's Access Token Tool. Put a long-lived one in the secret IG_ACCESS_TOKEN."), True
    return f"This key expires on {when.day} {when:%B %Y}, in {hours // 24} days. Put a new one in the secret before then.", False


def check() -> int:
    """A run started by hand asks Instagram whether the two secrets work. It publishes nothing."""
    missing = [k for k in ("IG_USER_ID", "IG_ACCESS_TOKEN") if not os.environ.get(k, "").strip()]
    if missing:
        print("Not set in this repository (Settings, Secrets and variables, Actions): " + ", ".join(missing))
        return 1
    try:
        if not secret("IG_USER_ID").isdigit():
            raise RuntimeError("the secret IG_USER_ID must be the Instagram account's number, digits only")
        name = call("GET", secret("IG_USER_ID"), fields="username")["username"]
        used = call("GET", f"{secret('IG_USER_ID')}/content_publishing_limit", fields="quota_usage,config")["data"][0]
    except Exception as e:
        print(f"The Instagram key does not work from here: {e}")
        return 1
    print(f"The Instagram key works: @{name}, {used['quota_usage']} of {used.get('config', {}).get('quota_total', '?')} posts used in the last 24 hours. Nothing was published.")
    sentence, soon = lifetime()
    print(sentence)
    return 1 if soon else 0            # a key that dies within two days turns the run red, so it cannot be missed


if __name__ == "__main__":
    if sys.argv[1] == "--check":
        sys.exit(check())
    with open(sys.argv[1], encoding="utf-8") as f:
        sys.exit(run(json.load(f)))
