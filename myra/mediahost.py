"""Where Instagram fetches photos from.

Reels and Stories are uploaded straight from this computer. Photos and carousels are different: Instagram downloads them
from a web address, so each picture has to be reachable on the public internet for a moment. Two free ways:

  PUBLIC_MEDIA_REPO=owner/name      a public GitHub repository of your own. Each approved picture is pushed to its `media`
                                    branch just before it is uploaded to Instagram, and dropped again a day and a half later.
  PUBLIC_MEDIA_BASE_URL=https://…   any address of yours that serves the folder var/public.

Only approved pictures that are about to be posted are ever put there. With neither set, photos and carousels wait."""
import hashlib
import re
import shutil
import time

import requests

from . import cloud, db, guard, settings
from .instagram import InstagramError

BRANCH, RAW, KEEP_HOURS = "media", "https://raw.githubusercontent.com", 36
NOTE = "Pictures for scheduled posts of a fictional, AI-generated character. Each file is removed about a day and a half after it is added.\n"


def repo() -> str:
    r = settings.secret("PUBLIC_MEDIA_REPO").strip()
    r = re.sub(r"^https://github\.com/|\.git$", "", r).strip("/")
    return r if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}", r) else ""


def base() -> str:
    return settings.secret("PUBLIC_MEDIA_BASE_URL").rstrip("/")


def configured() -> str:
    """'github', 'address' or '' (nothing set: photos and carousels are held back)."""
    return "github" if repo() else "address" if base().startswith("https://") else ""


def _remote() -> str:
    return f"https://github.com/{repo()}.git"


def urls(post, files) -> list:
    """Put these pictures where Instagram can fetch them and return their addresses."""
    how = configured()
    if not how:
        raise InstagramError("Photos and carousels need a public web address, because Instagram fetches the pictures itself. "
                             "Set PUBLIC_MEDIA_REPO or PUBLIC_MEDIA_BASE_URL in .env (docs/CONNECT_ACCOUNTS.md)")
    if how == "address":
        d = settings.path("var/public", str(post["id"]))
        d.mkdir(parents=True, exist_ok=True)
        for f in files:
            shutil.copyfile(f, d / f.name)
        return [f"{base()}/{post['id']}/{f.name}" for f in files]
    folder = settings.path("var/public/hosted")
    folder.mkdir(parents=True, exist_ok=True)
    names = []
    for f in files:
        name = f"{post['id']}-{hashlib.sha256(f.read_bytes()).hexdigest()[:20]}.jpg"       # the name cannot be guessed ahead, and never changes for a file
        shutil.copyfile(f, folder / name)
        names.append(name)
    push()
    out = [f"{RAW}/{repo()}/{BRANCH}/{n}" for n in names]
    _wait(out)
    return out


def push():
    """Replace the `media` branch with the pictures still needed. It always holds one commit, so the repository never grows."""
    folder = settings.path("var/public/hosted")
    folder.mkdir(parents=True, exist_ok=True)
    old = time.time() - KEEP_HOURS * 3600
    for f in folder.glob("*.jpg"):
        if f.stat().st_mtime < old:
            f.unlink()
    try:
        if not cloud._remote_ok(_remote()):
            raise cloud.CloudError("PUBLIC_MEDIA_REPO must be a repository on github.com, written as owner/name")
        lines = [f"100644 blob {cloud._git('hash-object', '-w', '--stdin', input=NOTE)}\tREADME.md"]
        lines += [f"100644 blob {cloud._git('hash-object', '-w', str(f))}\t{f.name}" for f in sorted(folder.glob("*.jpg"))]
        tree = cloud._git("mktree", input="\n".join(lines) + "\n")
        commit = cloud._git("-c", "user.name=studio", "-c", "user.email=studio@localhost", "commit-tree", tree, "-m", "pictures for scheduled posts")
        db.run("INSERT INTO calls(host,method,allowed) VALUES('github.com','PUSH',1)")
        cloud._git("push", "--force", "--quiet", _remote(), f"{commit}:refs/heads/{BRANCH}")
    except cloud.CloudError as e:
        raise InstagramError(f"The pictures could not be sent to {repo()}: {e}", retry=True)


def _wait(addresses, seconds=90):
    """GitHub serves a new file within seconds. If it never appears, the repository is probably private."""
    end = time.time() + seconds
    for u in addresses:
        while True:
            try:
                if guard.request("GET", u, timeout=20).status_code == 200:
                    break
            except requests.RequestException:
                pass
            if time.time() > end:
                raise InstagramError(f"The picture was sent to {repo()} but cannot be opened at its public address. Is that repository public?", retry=True)
            time.sleep(3)


def check() -> dict:
    """For `python -m myra media check`: push the (possibly empty) branch and read its note back from the public address."""
    how = configured()
    if how != "github":
        return {"way": how or "none", "ok": how == "address", "note": "PUBLIC_MEDIA_BASE_URL is used as given; open one picture address yourself to test it" if how else "Set PUBLIC_MEDIA_REPO=owner/name in .env"}
    push()
    _wait([f"{RAW}/{repo()}/{BRANCH}/README.md"])
    return {"way": "github", "repository": repo(), "branch": BRANCH, "ok": True}
