import json
import re
import sqlite3
from contextlib import contextmanager

from . import settings


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(settings.var("myra.db"), timeout=30, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


MIGRATIONS = {"posts": {"trend": "TEXT", "product_id": "INTEGER", "extra": "TEXT", "writer": "TEXT", "audio": "TEXT"}}   # columns added after 1.0


def init():
    with session() as con:
        con.executescript(settings.path("database/schema.sql").read_text(encoding="utf-8"))
        for table, cols in MIGRATIONS.items():
            have = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
            for name, kind in cols.items():
                if name not in have:
                    con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")


@contextmanager
def session():
    con = connect()
    try:
        yield con
    finally:
        con.close()


@contextmanager
def tx():
    """A write transaction that holds the lock from the start, so two workers cannot claim one post."""
    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def rows(sql, args=()):
    with session() as con:
        return [dict(r) for r in con.execute(sql, args).fetchall()]


def one(sql, args=()):
    r = rows(sql, args)
    return r[0] if r else None


def run(sql, args=()):
    with session() as con:
        cur = con.execute(sql, args)
        return cur.rowcount if cur.lastrowid is None or not sql.lstrip().upper().startswith("INSERT") else cur.lastrowid


def get(key, default=None):
    r = one("SELECT value FROM settings WHERE key=?", (key,))
    return json.loads(r["value"]) if r else default


def put(key, value):
    run("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, json.dumps(value)))


_SECRETISH = re.compile(r"(access_token|refresh_token|client_secret|code|Authorization)([=:]\s*(?:OAuth |Bearer )?)[^&\s\"',}]+", re.I)


def redact(text: str) -> str:
    text = _SECRETISH.sub(r"\1\2[hidden]", str(text))
    text = re.sub(r"\bgsk_[A-Za-z0-9]{12,}", "[hidden]", text)          # a Groq key, wherever it turns up
    for name in ("IG_ACCESS_TOKEN", "YT_REFRESH_TOKEN", "YT_CLIENT_SECRET", "DASHBOARD_TOKEN", "GROQ_API_KEY"):
        v = settings.secret(name)
        if v and len(v) > 6:
            text = text.replace(v, "[hidden]")
    return text


def log(level, area, message):
    run("INSERT INTO events(level,area,message) VALUES(?,?,?)", (level, area, redact(message)[:2000]))


def set_post(post_id, **fields):
    keys = ", ".join(f"{k}=?" for k in fields)
    run(f"UPDATE posts SET {keys}, updated_at=datetime('now') WHERE id=?", (*fields.values(), post_id))
