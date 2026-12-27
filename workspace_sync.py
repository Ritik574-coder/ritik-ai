"""Bounded change feed for the single-owner planning workspace."""

import json
import uuid

from scheduling import occurrences
import modeling

# A restart or opening a different restored store requires a fresh snapshot.
EPOCH = uuid.uuid4().hex


def cursor(db, sid, requested):
    identity = db.execute(
        "SELECT value FROM metadata WHERE key='syncStore'"
    ).fetchone()[0]
    prefix = f"{EPOCH}.{identity}.{sid}."
    latest = db.execute("SELECT coalesce(max(seq),0) FROM sync_log").fetchone()[0]
    since = None
    if isinstance(requested, str) and requested.startswith(prefix):
        raw = requested[len(prefix) :]
        if 0 < len(raw) <= 19 and raw.isascii() and raw.isdecimal():
            number = int(raw)
            if latest - 8192 <= number <= latest:
                since = number
    return prefix + str(latest), since


def calendar_rows(db, sid, start, end):
    # Refresh the requested range independently of the change cursor. Do not
    # load note bodies or unrelated profile metadata just to expand dates.
    for raw in db.execute(
        """
        SELECT i.id,i.kind,i.start,i.due,i.archived,i.meta
        FROM items i LEFT JOIN items p ON p.id=i.project
        WHERE i.space=? AND i.kind='event' AND i.archived=0 AND i.start<?
        AND coalesce(p.archived,0)=0 AND (i.due>? OR json_extract(i.meta,'$.repeat') IN ('daily','weekly','monthly'))
        UNION ALL
        SELECT i.id,i.kind,i.start,i.due,i.archived,'{}'
        FROM items i LEFT JOIN items p ON p.id=i.project
        WHERE i.space=? AND i.archived=0 AND ((i.due>=? AND i.due<?) OR (i.start>=? AND i.start<?))
        AND i.kind IN ('task','milestone','study','habit','goal','bug') AND coalesce(p.archived,0)=0
    """,
        (sid, end, start, sid, start, end, start, end),
    ):
        yield {**dict(raw), "meta": json.loads(raw["meta"])}


def snapshot(db, space, requested, start, end):
    sid = space["id"]
    token, since = cursor(db, sid, requested)
    incremental = since is not None
    changed = {"item": set(), "session": set()}
    if incremental:
        for row in db.execute(
            "SELECT family,entity FROM sync_log WHERE space=? AND seq>?", (sid, since)
        ):
            changed[row["family"]].add(row["entity"])

    def records(table, family):
        if incremental:
            if not changed[family]:
                return []
            return [
                dict(row)
                for row in db.execute(
                    f"SELECT * FROM {table} WHERE space=? AND id IN (SELECT value FROM json_each(?))",
                    (sid, json.dumps(sorted(changed[family]))),
                )
            ]
        order = "changed DESC,id" if table == "items" else "id DESC"
        return [
            dict(row)
            for row in db.execute(
                f"SELECT * FROM {table} WHERE space=? ORDER BY {order}", (sid,)
            )
        ]

    items = records("items", "item")
    sessions = records("sessions", "session")
    index = {item["id"]: item for item in items}
    for item in items:
        item["meta"] = json.loads(item["meta"])
        item["deps"] = []
    modeling.attach(db, index)
    if items:
        if incremental:
            edges = db.execute(
                "SELECT item,dependency FROM edges WHERE item IN (SELECT value FROM json_each(?)) ORDER BY item,dependency",
                (json.dumps(list(index)),),
            )
        else:
            edges = db.execute(
                "SELECT e.item,e.dependency FROM edges e JOIN items i ON i.id=e.item WHERE i.space=? ORDER BY e.item,e.dependency",
                (sid,),
            )
        for key, dep in edges:
            index[key]["deps"].append(dep)
    if incremental:
        visible = calendar_rows(db, sid, start, end)
    else:
        visible = (
            x for x in items if not x["project"] or not index[x["project"]]["archived"]
        )
    return dict(
        cursor=token,
        incremental=incremental,
        items=items,
        sessions=sessions,
        removedItems=sorted(changed["item"].difference(index)),
        removedSessions=sorted(
            changed["session"].difference(x["id"] for x in sessions)
        ),
        occurrences=occurrences(visible, start, end, space["zone"]),
    )
