"""Paths, YAML config and secrets. MYRA_HOME can point at a copy of the repo (tests do this)."""
import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("MYRA_HOME") or Path(__file__).resolve().parent.parent)


def path(*parts) -> Path:
    return ROOT.joinpath(*parts)


def var(*parts) -> Path:
    p = ROOT.joinpath("var", *parts)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


LOCAL = "config/local.yaml"      # this computer's own choices (which image maker, whether films get real motion). Not committed


def _merge(base, over):
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


@lru_cache(maxsize=None)
def load(rel: str):
    with open(path(rel), encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if rel == "config/settings.yaml" and path(LOCAL).exists():
        _merge(data, yaml.safe_load(path(LOCAL).read_text(encoding="utf-8")))
    return data


def shared() -> dict:
    """config/settings.yaml as committed, without this computer's own choices."""
    return yaml.safe_load(path("config/settings.yaml").read_text(encoding="utf-8"))


def set_local(changes: dict):
    """Record a choice for this computer only, on top of config/settings.yaml."""
    f = path(LOCAL)
    have = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}) if f.exists() else {}
    f.write_text("# Choices made on this computer. They override config/settings.yaml. Delete a line to go back to the default.\n"
                 + yaml.safe_dump(_merge(have, changes), sort_keys=False, allow_unicode=True), encoding="utf-8")
    load.cache_clear()


def cfg() -> dict:
    return load("config/settings.yaml")


def _read_env_file() -> dict:
    out, f = {}, path(".env")
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def secret(name: str) -> str:
    """Environment wins over .env. Values are never logged."""
    # a pasted secret often carries a trailing newline or space, which an HTTP header refuses
    return (os.environ.get(name) or _read_env_file().get(name, "")).strip()


def write_secret(name: str, value: str):
    f = path(".env")
    lines = f.read_text(encoding="utf-8").splitlines() if f.exists() else path(".env.example").read_text(encoding="utf-8").splitlines()
    done = False
    for i, line in enumerate(lines):
        if line.startswith(name + "="):
            lines[i], done = f"{name}={value}", True
    if not done:
        lines.append(f"{name}={value}")
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as h:
        h.write("\n".join(lines) + "\n")
    os.chmod(f, 0o600)
