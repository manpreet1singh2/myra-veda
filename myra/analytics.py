import datetime as dt

from . import db, instagram, youtube


def refresh(days=30) -> int:
    n, today = 0, dt.date.today().isoformat()
    since = (dt.datetime.now().astimezone() - dt.timedelta(days)).isoformat()
    for p in db.rows("SELECT u.*, p.kind FROM publications u JOIN posts p ON p.id=u.post_id WHERE u.state='published' AND u.published_at>=?", (since,)):
        if p["platform"] == "instagram" and p["remote_id"] == p["container_id"]:
            continue        # published from GitHub with no caption to match it by (a Story): there is no media id to ask about
        try:
            m = youtube.stats(p["remote_id"]) if p["platform"] == "youtube" else instagram.insights(p["remote_id"], p["kind"])
        except Exception as e:
            db.log("warn", "analytics", f"Post {p['post_id']}: {e}")
            continue
        for k, v in m.items():
            db.run("INSERT INTO analytics VALUES(?,?,?,?,?) ON CONFLICT DO UPDATE SET value=excluded.value", (p["post_id"], p["platform"], today, k, float(v)))
            n += 1
    return n


def summary() -> dict:
    latest = """SELECT a.* FROM analytics a JOIN (SELECT post_id,platform,metric,MAX(day) d FROM analytics GROUP BY 1,2,3) m
                ON m.post_id=a.post_id AND m.platform=a.platform AND m.metric=a.metric AND m.d=a.day"""
    return {"totals": db.rows(f"SELECT platform,metric,SUM(value) total FROM ({latest}) GROUP BY 1,2 ORDER BY 1,3 DESC"),
            "by_format": db.rows(f"SELECT p.format, COUNT(DISTINCT p.id) posts, ROUND(AVG(l.value)) avg_reach FROM ({latest}) l JOIN posts p ON p.id=l.post_id WHERE l.metric='reach' GROUP BY 1 ORDER BY 3 DESC")}
