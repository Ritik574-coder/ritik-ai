"""Bounded, workspace-local observations, independent of editable task history."""

import json
from datetime import datetime, timedelta

from scheduling import zone


def series(db, sid):
    row = db.execute(
        "SELECT value FROM metadata WHERE key=?", (f"trend:{sid}",)
    ).fetchone()
    return json.loads(row[0]) if row else []


def observe(db, now):
    for space in db.execute("SELECT id,zone FROM spaces").fetchall():
        sid = space["id"]
        today = datetime.fromtimestamp(now, zone(space["zone"])).date().isoformat()
        history = series(db, sid)
        if history and history[-1]["at"] > now:
            continue
        if (
            history
            and history[-1]["date"] == today
            and history[-1]["zone"] == space["zone"]
        ):
            if now - history[-1]["at"] < 900:
                continue
            history.pop()
        overdue = db.execute(
            """SELECT count(*) FROM items i LEFT JOIN items p ON p.id=i.project
               WHERE i.space=? AND i.archived=0 AND coalesce(p.archived,0)=0
               AND i.kind IN ('task','study','goal','habit','milestone','bug')
               AND i.status!='Done' AND i.due<?""",
            (sid, now),
        ).fetchone()[0]
        history.append(dict(at=now, date=today, zone=space["zone"], overdue=overdue))
        db.execute(
            "INSERT OR REPLACE INTO metadata VALUES(?,?)",
            (f"trend:{sid}", json.dumps(history[-90:])),
        )


def summary(db, space, now):
    tz = zone(space["zone"])
    today = datetime.fromtimestamp(now, tz).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    bounds = [today, today - timedelta(days=6), today.replace(day=1)]

    def tracked(period):
        start = period.timestamp()
        return db.execute(
            """SELECT coalesce(sum(min(coalesce(end,target,?),?)-max(start,?)),0)
            FROM sessions WHERE space=? AND start<? AND coalesce(end,target,?)>?""",
            (now, now, start, space["id"], now, now, start),
        ).fetchone()[0]

    return dict(
        seconds=[tracked(x) for x in bounds], observations=series(db, space["id"])
    )
