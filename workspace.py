"""Personal planning service. One SQLite transaction per command."""

import json, re, time, sqlite3, uuid
from datetime import datetime, timedelta
from urllib.parse import urlsplit
import store, media, trends, series, workspace_sync, modeling
from scheduling import (
    instant,
    following,
    notice,
    next_slot,
    parse_ics,
    schedule,
    zone,
)

KINDS = set(
    "project task milestone bug risk decision event goal habit study note research dataset source repository pipeline stage rule run".split()
)
TASKS = {"task", "milestone", "bug", "study", "habit", "goal"}


def check(ok, message="Check the workspace fields."):
    if not ok:
        raise media.MediaError(message)


def clean(v, limit=180):
    check(isinstance(v, str) and 0 < len(v.strip()) <= limit and "\0" not in v)
    return v.strip()


def record(r):
    return {**dict(r), "meta": json.loads(r["meta"])}


def rows(db, query, values=()):
    return [dict(r) for r in db.execute(query, values)]


def lookup(db, space, key):
    r = db.execute(
        "SELECT * FROM items WHERE space=? AND id=?", (space, key)
    ).fetchone()
    check(r, "This record is unavailable in this workspace.")
    d = record(r)
    d["deps"] = [
        r[0] for r in db.execute("SELECT dependency FROM edges WHERE item=?", (key,))
    ]
    modeling.attach(db, {d["id"]: d})
    return d


def history(db, d, action, now):
    db.execute(
        "INSERT INTO activity(space,item,action,created,snapshot) VALUES(?,?,?,?,?)",
        (d["space"], d["id"], action, now, json.dumps(d)),
    )
    db.execute(
        "DELETE FROM activity WHERE id IN (SELECT id FROM activity WHERE item=? ORDER BY id DESC LIMIT -1 OFFSET 50)",
        (d["id"],),
    )


def save(db, space, d, now, emit=True):
    sid = space["id"]
    key = d.get("id") or None
    prev = lookup(db, sid, key) if key else {}
    if prev and prev["rev"] != d.get("rev"):
        raise store.Conflict
    v = {**prev, **d}
    kind = v["kind"]
    check(kind in KINDS and kind == prev.get("kind", kind))
    title = clean(v["title"])
    status = clean(v.get("status", "To do"), 45)
    priority = clean(v.get("priority", "Normal"), 30)
    meta = v.get("meta", {})
    body = v.get("body", "")
    check(
        isinstance(body, str)
        and len(body) <= 100000
        and isinstance(meta, dict)
        and len(json.dumps(meta, allow_nan=False)) <= 200000
    )
    check(
        all(
            isinstance(k, str) and isinstance(x, (str, int, float, bool))
            for k, x in meta.items()
        )
    )
    for tag in (
        "tags",
        "statuses",
        "checklist",
        "url",
        "file",
        "creative",
        "profile",
        "zone",
    ):
        if tag in meta:
            check(isinstance(meta[tag], str))
    if "phase" in meta:
        check(
            isinstance(meta["phase"], str)
            and len(meta["phase"].strip()) <= 80
            and "\n" not in meta["phase"],
            "Use up to 80 characters for a phase.",
        )
        meta["phase"] = meta["phase"].strip()
    if "phases" in meta:
        check(isinstance(meta["phases"], str) and len(meta["phases"]) <= 4050)
        stages = list(
            dict.fromkeys(x.strip() for x in meta["phases"].splitlines() if x.strip())
        )
        check(
            len(stages) <= 50 and all(len(x) <= 80 for x in stages),
            "Use up to 50 phases of 80 characters each.",
        )
        meta["phases"] = "\n".join(stages)
    if meta.get("url"):
        u = urlsplit(meta["url"])
        check(
            u.scheme == "https" and u.hostname and not u.username and not u.password,
            "Use an HTTPS link without credentials.",
        )
    if meta.get("file"):
        check(store.asset(meta["file"]).is_file(), "Choose available local media.")
    if meta.get("creative"):
        check(re.fullmatch("[a-f0-9-]{36}", meta["creative"]))
    if kind == "rule":
        check(status in ("Disabled", "Enabled"))
        check(
            meta.get("trigger")
            in [
                "Scheduled",
                "Task created",
                "Task completed",
                "Project changed",
                "Deadline",
                "Pipeline completed",
                "File uploaded",
                "Tool discovered",
                "Webhook received",
            ]
        )
        check(
            meta.get("action")
            in [
                "Notify",
                "Create task",
                "Write report",
                "Daily summary",
                "Raise priority",
                "Record project progress",
                "Review render",
                "Review calendar import",
                "Review webhook",
            ]
        )
        if status == "Enabled":
            if meta["action"] == "Raise priority":
                check(
                    str(meta.get("targetTask", "")).isdigit(),
                    "Choose the task to update.",
                )
                target = lookup(db, sid, int(meta["targetTask"]))
                check(
                    target["kind"] == "task" and not target["archived"],
                    "Choose an active task.",
                )
            if meta["action"] == "Record project progress":
                check(v.get("project"), "Select the project to measure.")
            if meta["action"] == "Review render":
                check(
                    db.execute(
                        "SELECT 1 FROM render_presets WHERE id=?", (meta.get("preset"),)
                    ).fetchone(),
                    "Save and choose a Video Studio preset.",
                )
    start, due = [instant(v.get(k), space["zone"]) for k in ("start", "due")]
    if kind == "event" and not meta.get("uid"):
        meta["uid"] = (
            prev.get("meta", {}).get("uid") or str(uuid.uuid4()) + "@ritik.local"
        )
    if kind == "event":
        check(
            start is not None and due is not None and due > start,
            "Set an end after the event start.",
        )
    if kind == "rule" and meta["trigger"] == "Scheduled":
        check(start is not None, "Set a schedule first.")
    if kind == "rule" and meta["trigger"] != "Scheduled":
        start = None
    if start and due:
        check(due >= start, "End is before start.")
    if not prev or start != prev.get("start") or due != prev.get("due"):
        meta["zone"] = v.get("importZone") or space["zone"]
        meta.pop("anchor", None)
    elif prev.get("meta", {}).get("zone"):
        meta["zone"] = prev["meta"]["zone"]
    zone(meta.get("zone", space["zone"]))
    if kind == "event":
        series.normalize(meta, start, due, meta.get("zone", space["zone"]))
    if kind == "dataset" and meta.get("sourceId"):
        check(
            str(meta["sourceId"]).isdigit()
            and lookup(db, sid, int(meta["sourceId"]))["kind"] == "source",
            "Choose a source from this workspace.",
        )
    if kind == "dataset":
        check(
            isinstance(meta.get("pk", ""), str),
            "Use a column name for the primary key.",
        )
        if "pkFields" in meta:
            check(isinstance(meta["pkFields"], str))
            primary = json.loads(meta["pkFields"])
            check(
                isinstance(primary, list)
                and len(primary) <= 3
                and all(isinstance(x, str) for x in primary)
            )
            if meta.get("pk") != ", ".join(primary):
                meta.pop("pkFields")
    if kind == "dataset" and meta.get("profile"):
        p = json.loads(meta["profile"])
        check(
            isinstance(p, dict)
            and isinstance(p.get("columns"), list)
            and len(p["columns"]) <= 513
        )
        for c in p["columns"]:
            check(
                isinstance(c, dict)
                and isinstance(c.get("name"), str)
                and isinstance(c.get("type"), str)
            )
            for k in ("duplicates", "nulls", "distinct"):
                if k in c:
                    check(type(c[k]) == int)
        for k in ("size", "modified", "sample", "total", "duplicates", "completeness"):
            if k in p:
                check(type(p[k]) in (int, float))

    project = v.get("project") or None
    parent = v.get("parent") or None
    deps = list(set(v.get("deps", [])))
    check(len(deps) <= 100 and all(type(x) == int for x in deps))
    if project:
        check(kind != "project" and lookup(db, sid, project)["kind"] == "project")
    for ref in deps + ([parent] if parent else []):
        other = lookup(db, sid, ref)
        check(
            other["project"] == project and ref != key,
            "Parent and dependencies must belong to this project.",
        )
        if ref in deps and status == "Done" and kind in TASKS:
            check(other["status"] == "Done", "Finish dependencies first.")
        if key:
            cycle = db.execute(
                """WITH RECURSIVE paths(x) AS (VALUES(?) UNION SELECT dependency FROM edges JOIN paths ON item=x UNION SELECT parent FROM items JOIN paths ON id=x WHERE parent IS NOT NULL) SELECT 1 FROM paths WHERE x=?""",
                (ref, key),
            ).fetchone()
            check(not cycle, "That would create a dependency cycle.")
    if prev and prev["project"] != project:
        if kind == "dataset":
            check(
                not db.execute(
                    "SELECT 1 FROM dataset_links WHERE child=? OR parent=?", (key, key)
                ).fetchone(),
                "Remove modeled relationships before moving a table to a different project.",
            )
        check(
            not db.execute(
                "SELECT 1 FROM edges WHERE dependency=? UNION SELECT 1 FROM items WHERE parent=?",
                (key, key),
            ).fetchone(),
            "Move linked tasks together or remove their links first.",
        )
    completed = (prev.get("completed") or now) if status == "Done" else None
    fields = (
        project,
        parent,
        title,
        status,
        priority,
        start,
        due,
        int(media.number(v.get("estimate") or 0, 0, 1000000)),
        completed,
        int(bool(v.get("archived"))),
        body,
        json.dumps(meta),
        now,
    )
    if prev:
        db.execute(
            """UPDATE items SET project=?,parent=?,title=?,status=?,priority=?,start=?,due=?,estimate=?,completed=?,archived=?,body=?,meta=?,changed=?,rev=rev+1 WHERE id=?""",
            (*fields, key),
        )
        db.execute("DELETE FROM edges WHERE item=?", (key,))
    else:
        key = db.execute(
            """INSERT INTO items(id,project,parent,title,status,priority,start,due,estimate,completed,archived,body,meta,changed,space,kind,created,rev)
            VALUES(max(coalesce((SELECT max(id) FROM items),0),coalesce((SELECT CAST(value AS INTEGER) FROM metadata WHERE key='deletedItem'),0))+1,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
            (*fields, sid, kind, now),
        ).lastrowid
    db.executemany("INSERT INTO edges VALUES(?,?)", [(key, x) for x in deps])
    db.execute("DELETE FROM searchItems WHERE rowid=?", (key,))
    db.execute(
        "INSERT INTO searchItems(rowid,title,body,tags) VALUES(?,?,?,?)",
        (key, title, body, meta.get("tags", "")),
    )
    item = lookup(db, sid, key)
    schedule(db, item, meta.get("zone", space["zone"]))
    if kind == "project" and item["archived"] != prev.get("archived", 0):
        for child in db.execute(
            "SELECT * FROM items WHERE project=?", (key,)
        ).fetchall():
            c = record(child)
            if item["archived"]:
                db.execute("DELETE FROM schedules WHERE item=?", (c["id"],))
                db.execute("DELETE FROM event_jobs WHERE item=?", (c["id"],))
            else:
                schedule(db, c, c["meta"].get("zone", space["zone"]))
    if project and lookup(db, sid, project)["archived"]:
        db.execute("DELETE FROM schedules WHERE item=?", (key,))
        db.execute("DELETE FROM event_jobs WHERE item=?", (key,))
    if emit and not item["archived"]:
        event = None
        if kind in TASKS:
            if completed and not prev.get("completed"):
                event = "Task completed"
                repeat = meta.get("repeat", "once")
                if (
                    due
                    and repeat != "once"
                    and not prev.get("meta", {}).get("nextId")
                    and not meta.get("nextId")
                ):
                    tz = meta["zone"]
                    anchor = meta.get(
                        "anchor", datetime.fromtimestamp(due, zone(tz)).day
                    )
                    next_due = following(due, repeat, tz, anchor)
                    while next_due <= now:
                        next_due = following(next_due, repeat, tz, anchor)
                    new = save(
                        db,
                        space,
                        {
                            **item,
                            "id": None,
                            "status": "To do",
                            "due": next_due,
                            "start": start + next_due - due if start else None,
                            "meta": {**meta, "checklist": ""},
                        },
                        now,
                        False,
                    )
                    db.execute(
                        "UPDATE items SET meta=json_set(meta,'$.nextId',?) WHERE id=?",
                        (new, key),
                    )
                    db.execute(
                        "UPDATE schedules SET anchor=? WHERE item=?", (anchor, new)
                    )
                    db.execute(
                        "UPDATE items SET meta=json_set(meta,'$.anchor',?) WHERE id=?",
                        (anchor, new),
                    )
            elif not prev:
                event = "Task created"
        elif kind == "project" and prev and prev["status"] != status:
            event = "Project changed"
        elif kind == "run" and status == "Done" and not prev.get("completed"):
            event = "Pipeline completed"
        elif meta.get("file") and meta.get("file") != prev.get("meta", {}).get("file"):
            event = "File uploaded"
        if event:
            fire(db, space, event, f"{key}-{item['rev']}", title, now)
    history(db, lookup(db, sid, key), "Updated" if prev else "Created", now)
    return key


def fire(db, space, event, token, title, now, only=None):
    for raw in db.execute(
        "SELECT * FROM items WHERE space=? AND kind='rule' AND archived=0 AND status='Enabled' AND (project IS NULL OR project IN (SELECT id FROM items WHERE archived=0))",
        (space["id"],),
    ).fetchall():
        rule = record(raw)
        m = rule["meta"]
        if (only and rule["id"] != only) or (not only and m["trigger"] != event):
            continue
        unique = f"{rule['id']}:{event}:{token}"
        if db.execute("SELECT 1 FROM executions WHERE token=?", (unique,)).fetchone():
            continue
        text = (rule["body"] or rule["title"]).replace("{title}", title)[:160]
        db.execute("SAVEPOINT workflow")
        try:
            action = m["action"]
            status = {
                "Review webhook": "Review",
                "Review render": "Render approval",
                "Review calendar import": "Calendar approval",
            }.get(action, "Success")
            if action == "Review render":
                preset = db.execute(
                    "SELECT name FROM render_presets WHERE id=?", (m["preset"],)
                ).fetchone()
                check(preset, "Missing video preset.")
                text = preset["name"]
            elif action == "Raise priority":
                target = lookup(db, space["id"], int(m["targetTask"]))
                check(
                    target["kind"] == "task"
                    and not target["archived"]
                    and not target["completed"]
                )
                if target["project"]:
                    check(not lookup(db, space["id"], target["project"])["archived"])
                if target["priority"] not in ("High", "Urgent"):
                    save(
                        db,
                        space,
                        dict(id=target["id"], rev=target["rev"], priority="High"),
                        now,
                        False,
                    )
            elif action == "Notify":
                notice(db, space["id"], unique, text, now)
            elif action == "Record project progress":
                parent = lookup(db, space["id"], rule["project"])
                n, finished = db.execute(
                    "SELECT count(*),count(completed) FROM items WHERE project=? AND archived=0 AND kind IN ('task','milestone','bug','study','habit','goal')",
                    (parent["id"],),
                ).fetchone()
                text = f"{parent['title']} · {finished}/{n} completed"
                save(
                    db,
                    space,
                    dict(
                        id=parent["id"],
                        rev=parent["rev"],
                        meta={
                            **parent["meta"],
                            "lastProgress": text,
                            "measuredAt": now,
                        },
                    ),
                    now,
                    False,
                )
            elif action in ("Create task", "Write report", "Daily summary"):
                body = ""
                if action == "Write report":
                    counts = rows(
                        db,
                        "SELECT status,count(*) AS n FROM items WHERE space=? AND kind IN ('task','bug','milestone') AND archived=0 AND (project IS NULL OR project IN (SELECT id FROM items WHERE archived=0)) GROUP BY status",
                        (space["id"],),
                    )
                    body = (
                        "\n".join(f"{r['status']} — {r['n']}" for r in counts)
                        or "No tasks yet."
                    )
                elif action == "Daily summary":
                    today = datetime.fromtimestamp(now, zone(space["zone"])).replace(
                        hour=0, minute=0, second=0, microsecond=0
                    )
                    start = today.timestamp()
                    finished, late, due = db.execute(
                        """SELECT count(*) FILTER(WHERE completed BETWEEN ? AND ?),
                     count(*) FILTER(WHERE completed IS NULL AND due<?),count(*) FILTER(WHERE completed IS NULL AND due>=? AND due<?)
                     FROM items WHERE space=? AND archived=0 AND kind IN ('task','bug','milestone','goal','study','habit')
                     AND (project IS NULL OR project IN (SELECT id FROM items WHERE archived=0))""",
                        (
                            start,
                            now,
                            now,
                            now,
                            (today + timedelta(days=1)).timestamp(),
                            space["id"],
                        ),
                    ).fetchone()
                    seconds = db.execute(
                        "SELECT coalesce(sum(min(coalesce(end,target,?),?)-max(start,?)),0) FROM sessions WHERE space=? AND start<=? AND coalesce(end,target,?)>?",
                        (now, now, start, space["id"], now, now, start),
                    ).fetchone()[0]
                    body = f"{today.date()} · {space['zone']}\nCompleted today — {finished}\nOverdue — {late}\nDue later today — {due}\nTracked minutes — {int(seconds // 60)}"
                save(
                    db,
                    space,
                    dict(
                        kind="task" if action == "Create task" else "note",
                        title=text,
                        project=rule["project"],
                        body=body,
                    ),
                    now,
                    False,
                )
        except (ValueError, media.MediaError, sqlite3.IntegrityError):
            db.execute("ROLLBACK TO workflow")
            status = "Failed"
            notice(
                db,
                space["id"],
                unique + "-failed",
                "Workflow failed · " + rule["title"],
                now,
            )
        db.execute("RELEASE workflow")
        execution = db.execute(
            "INSERT INTO executions(rule,token,created,status,detail) VALUES(?,?,?,?,?)",
            (
                rule["id"],
                unique,
                now,
                status,
                text
                if status in ("Review", "Render approval", "Calendar approval")
                or m["action"] == "Record project progress"
                else event + " · " + title,
            ),
        )
        if status == "Render approval":
            db.execute(
                "INSERT INTO render_reviews(execution,preset) VALUES(?,?)",
                (execution.lastrowid, m["preset"]),
            )


def tick(now=None):
    now = now if now is not None else time.time()
    with store.database() as db:
        db.execute("BEGIN IMMEDIATE")
        for session in db.execute(
            "SELECT * FROM sessions WHERE end IS NULL AND target<=?", (now,)
        ).fetchall():
            db.execute("UPDATE sessions SET end=target WHERE id=?", (session["id"],))
            notice(
                db,
                session["space"],
                f"timer-{session['id']}",
                session["mode"] + " finished",
                now,
            )
        for r in db.execute(
            """SELECT i.*,s.next,s.repeat,s.lead,s.zone,s.anchor,0 AS series FROM schedules s JOIN items i ON i.id=s.item WHERE s.next<=?
             UNION ALL SELECT i.*,j.next,'once',j.lead,j.zone,NULL,1 FROM event_jobs j JOIN items i ON i.id=j.item WHERE j.next<=?
             ORDER BY next LIMIT 200""",
            (now, now),
        ).fetchall():
            space = db.execute(
                "SELECT * FROM spaces WHERE id=?", (r["space"],)
            ).fetchone()
            if (
                r["archived"]
                or r["status"] == "Done"
                or (
                    r["project"]
                    and db.execute(
                        "SELECT archived FROM items WHERE id=?", (r["project"],)
                    ).fetchone()[0]
                )
            ):
                for table in ("schedules", "event_jobs"):
                    db.execute("DELETE FROM " + table + " WHERE item=?", (r["id"],))
                continue
            token = f"{r['id']}@{r['next']}"
            if r["kind"] == "rule":
                fire(db, space, "Scheduled", token, r["title"], now, r["id"])
            else:
                notice(
                    db, r["space"], token, r["kind"].title() + " · " + r["title"], now
                )
                fire(db, space, "Deadline", token, r["title"], now)
            if r["series"]:
                nxt = series.after(record(r), r["zone"], r["lead"], now)
                db.execute(
                    "UPDATE event_jobs SET next=?, processed=? WHERE item=?",
                    (nxt, now, r["id"]),
                )
                continue
            nxt = None
            if r["repeat"] != "once" and r["kind"] in ("rule", "event"):
                nxt = r["next"]
                while nxt <= now:
                    nxt = (
                        following(
                            nxt + r["lead"] * 60, r["repeat"], r["zone"], r["anchor"]
                        )
                        - r["lead"] * 60
                    )
            db.execute("UPDATE schedules SET next=? WHERE item=?", (nxt, r["id"]))

        trends.observe(db, now)


def active_dataset(db, sid, key):
    dataset = lookup(db, sid, key)
    check(
        dataset["kind"] == "dataset" and not dataset["archived"],
        "Choose an active dataset.",
    )
    if dataset["project"]:
        check(
            not lookup(db, sid, dataset["project"])["archived"],
            "Restore the project first.",
        )
    return dataset


def command(data):
    op = data["op"]
    now = time.time()
    sid = int(data.get("space", 1))
    with store.database() as db:
        db.execute(
            "BEGIN"
            if op
            in (
                "read",
                "versions",
                "search",
                "assets",
                "suggest",
                "trends",
                "quality",
                "ics",
            )
            else "BEGIN IMMEDIATE"
        )
        space = db.execute("SELECT * FROM spaces WHERE id=?", (sid,)).fetchone()
        check(space, "Select an existing workspace.")
        if op in ("model-link", "model-remove", "model-key"):
            return modeling.command(db, space, data, now)
        if op in ("quality", "quality-save", "quality-run"):
            import quality

            dataset = active_dataset(db, sid, data["id"])
            return quality.command(db, dataset, data, now)
        if op == "trends":
            return trends.summary(db, space, now)
        if op == "space":
            name = clean(data["name"], 60)
            zone(data["zone"])
            hours = clean(data["hours"], 40)
            check(
                re.fullmatch(
                    r"(?:[01]\d|2[0-3]):[0-5]\d–(?:[01]\d|2[0-3]):[0-5]\d", hours
                )
                and hours[:5] < hours[6:],
                "Check working hours.",
            )
            if data.get("new"):
                sid = db.execute(
                    "INSERT INTO spaces(name,zone,hours) VALUES(?,?,?)",
                    (name, data["zone"], hours),
                ).lastrowid
            else:
                db.execute(
                    "UPDATE spaces SET name=?,zone=?,hours=? WHERE id=?",
                    (name, data["zone"], hours, sid),
                )
                if data["zone"] != space["zone"]:
                    # A date-only entry follows the workspace date, even across DST.
                    ids = db.execute(
                        "SELECT id FROM items WHERE space=? AND kind='event' AND json_extract(meta,'$.span')='All day'",
                        (sid,),
                    ).fetchall()
                    for row in ids:
                        event = lookup(db, sid, row[0])
                        old = zone(event["meta"].get("zone", space["zone"]))
                        for name in ("start", "due"):
                            event[name] = (
                                datetime.fromtimestamp(event[name], old)
                                .date()
                                .isoformat()
                            )
                        save(
                            db, {**dict(space), "zone": data["zone"]}, event, now, False
                        )
            return dict(id=sid)
        if op == "move-occurrence":
            event = lookup(db, sid, data["id"])
            if event["rev"] != data["rev"]:
                raise store.Conflict
            m = event["meta"]
            check(
                event["kind"] == "event"
                and not event["archived"]
                and m.get("repeat", "once") != "once"
            )
            if event["project"]:
                check(not lookup(db, sid, event["project"])["archived"])
            at = instant(data["at"], space["zone"])
            check(
                at is not None
                and next(series.starts(event, space["zone"], at), None) == at,
                "This occurrence is no longer on the calendar.",
            )
            source = datetime.fromtimestamp(at, zone(m["zone"])).date().isoformat()
            local = datetime.fromtimestamp(at, zone(space["zone"]))
            target = series.day_value(data["target"])
            check(target != local.date(), "Choose a different date.")
            start = instant(
                datetime.combine(target, local.time()).isoformat(), space["zone"]
            )
            due = series.finish(event, start, space["zone"])
            save(
                db,
                space,
                {
                    **event,
                    "meta": {
                        **m,
                        "skipDates": ",".join(
                            filter(None, [m.get("skipDates"), source])
                        ),
                    },
                },
                now,
                False,
            )
            detached = {
                **event,
                "id": None,
                "start": start,
                "due": due,
                "meta": {**m, "repeat": "once"},
            }
            detached["meta"].pop("uid", None)
            return dict(id=save(db, space, detached, now, False))
        if op in ("suggest", "reschedule"):
            item = lookup(db, sid, data["id"])
            check(
                item["kind"] in TASKS
                and not item["archived"]
                and item["status"] != "Done"
                and item["due"] is not None
                and item["due"] < now,
                "Choose an overdue open task.",
            )
            if item["rev"] != data["rev"]:
                raise store.Conflict
            slot = next_slot(db, space, item, now)
            if op == "suggest":
                return slot
            check(
                (data["start"], data["due"]) == (slot["start"], slot["due"]),
                "The available time has changed. Review a new suggestion.",
            )
            return dict(
                id=save(
                    db,
                    space,
                    dict(
                        id=item["id"],
                        rev=item["rev"],
                        start=slot["start"],
                        due=slot["due"],
                    ),
                    now,
                )
            )
        if op == "save":
            item = data["item"]
            result = save(db, space, item, now)
            if template := data.get("template"):
                check(
                    item["kind"] == "project"
                    and not item.get("id")
                    and isinstance(template, list)
                    and len(template) <= 50
                )
                for title in template:
                    save(db, space, dict(kind="task", title=title, project=result), now)
            return dict(id=result)
        if op == "batch":
            check(0 < len(data["items"]) <= 500)
            return dict(ids=[save(db, space, x, now) for x in data["items"]])
        if op == "ics":
            import calendar_io

            project = data.get("project") or None
            if project:
                check(lookup(db, sid, project)["kind"] == "project")
            events = [
                record(row)
                for row in db.execute(
                    """SELECT i.* FROM items i LEFT JOIN items p ON p.id=i.project
                WHERE i.space=? AND i.kind='event' AND i.archived=0 AND coalesce(p.archived,0)=0 AND (? IS NULL OR i.project=?) ORDER BY i.start,i.id LIMIT 501""",
                    (sid, project, project),
                )
            ]
            check(events, "Add an event before exporting.")
            check(
                len(events) <= 500
                and sum(len(e["body"].encode()) for e in events) <= 1000000,
                "Export a smaller project.",
            )
            text = calendar_io.serialize(events, now)
            check(len(text.encode()) <= 1000000, "Export a smaller project.")
            return dict(text=text)
        if op == "import":
            project = data.get("project") or None
            if project:
                selected = lookup(db, sid, project)
                check(
                    selected["kind"] == "project" and not selected["archived"],
                    "Choose an active project.",
                )
            count = 0
            try:
                events = parse_ics(data["text"], space["zone"])
            except (ValueError, KeyError, TypeError, OverflowError):
                raise media.MediaError(
                    "Invalid or unsupported ICS. Use up to 500 events with simple daily, weekly or monthly repeats. No events were imported."
                ) from None
            for e in events:
                uid = e.get("uid") or str(e["start"]) + e["title"]
                if db.execute(
                    "SELECT 1 FROM items WHERE space=? AND kind='event' AND json_extract(meta,'$.uid')=?",
                    (sid, uid),
                ).fetchone():
                    continue
                save(
                    db,
                    space,
                    dict(
                        kind="event",
                        title=e["title"],
                        project=project,
                        start=e["start"],
                        due=e["due"],
                        importZone=e.get("zone"),
                        body=e.get("body", ""),
                        meta={
                            **{
                                k: v
                                for k, v in e.items()
                                if k not in ("title", "body", "start", "due", "zone")
                            },
                            "uid": uid,
                            "repeat": e.get("repeat", "once"),
                        },
                    ),
                    now,
                )
                count += 1
            return dict(count=count)
        if op in ("approve-render", "discard"):
            pending = db.execute(
                "SELECT e.*,i.status enabled,i.archived FROM executions e JOIN items i ON i.id=e.rule WHERE i.space=? AND e.id=? AND e.status IN ('Render approval','Calendar approval','Review')",
                (sid, data["id"]),
            ).fetchone()
            check(pending, "This request has already been handled.")
            if op == "discard":
                db.execute(
                    "UPDATE executions SET status='Cancelled' WHERE id=?",
                    (pending["id"],),
                )
                return {}
            check(
                pending["status"] == "Render approval"
                and pending["enabled"] == "Enabled"
                and not pending["archived"]
            )
            preset = db.execute(
                "SELECT p.* FROM render_reviews r JOIN render_presets p ON p.id=r.preset WHERE execution=?",
                (pending["id"],),
            ).fetchone()
            check(preset, "This video preset was removed.")
            check(
                db.execute(
                    "SELECT count(*) FROM renders WHERE state IN ('Queued','Rendering')"
                ).fetchone()[0]
                < 8,
                "Wait for a render to finish.",
            )
            job = str(uuid.uuid4())
            db.execute(
                "INSERT INTO renders(id,name,config,created,changed,state) VALUES(?,?,?,?,?,'Queued')",
                (job, preset["name"], preset["config"], now, now),
            )
            db.execute(
                "UPDATE render_reviews SET job=? WHERE execution=?",
                (job, pending["id"]),
            )
            db.execute(
                "UPDATE executions SET status='Queued' WHERE id=?", (pending["id"],)
            )
            return dict(job=job)
        if op == "execution-status":
            ids = data["ids"]
            check(
                isinstance(ids, list)
                and 1 <= len(ids) <= 100
                and all(type(v) == int for v in ids)
            )
            pending = db.execute(
                """SELECT count(*) FROM executions e JOIN items i ON i.id=e.rule
            WHERE i.space=? AND e.status='Queued' AND e.id IN (SELECT value FROM json_each(?))""",
                (sid, json.dumps(ids)),
            ).fetchone()[0]
            return dict(finished=pending < len(ids))
        if op == "seen":
            db.execute("UPDATE notices SET seen=1 WHERE space=?", (sid,))
            return {}
        if op == "timer":
            current = db.execute(
                "SELECT id FROM sessions WHERE space=? AND end IS NULL", (sid,)
            ).fetchone()
            if data.get("stop"):
                if current:
                    session = db.execute(
                        "SELECT * FROM sessions WHERE id=?", (current["id"],)
                    ).fetchone()
                    if session["target"] and session["target"] <= now:
                        notice(
                            db,
                            sid,
                            f"timer-{session['id']}",
                            session["mode"] + " finished",
                            now,
                        )
                db.execute(
                    "UPDATE sessions SET end=min(?,coalesce(target,?)) WHERE space=? AND end IS NULL",
                    (now, now, sid),
                )
            else:
                check(not current, "Stop your running timer first.")
                key = data.get("item") or None
                if key:
                    lookup(db, sid, key)
                mode = data["mode"]
                check(mode in ["Pomodoro", "Stopwatch", "Countdown"])
                target = (
                    now + 60 * media.number(data["minutes"], 1, 1440)
                    if mode != "Stopwatch"
                    else None
                )
                db.execute(
                    "INSERT INTO sessions(space,item,mode,start,target) VALUES(?,?,?,?,?)",
                    (sid, key, mode, now, target),
                )
            return {}
        if op in ("run", "versions", "delete", "duplicate"):
            item = lookup(db, sid, data["id"])
            if op == "versions":
                return dict(
                    rows=[
                        json.loads(r[0])
                        for r in db.execute(
                            "SELECT snapshot FROM activity WHERE item=? ORDER BY id DESC",
                            (item["id"],),
                        )
                    ]
                )
            if op == "run":
                check(
                    item["kind"] == "rule"
                    and item["status"] == "Enabled"
                    and not item["archived"],
                    "Enable this workflow first.",
                )
                fire(
                    db,
                    space,
                    "Manual",
                    clean(data["token"]),
                    item["title"],
                    now,
                    item["id"],
                )
                return {}
            if op == "duplicate":

                def duplicate_fields(x):
                    return {
                        **x,
                        "importZone": x["meta"].get("zone"),
                        "meta": {
                            k: v
                            for k, v in x["meta"].items()
                            if k not in ("uid", "nextId")
                        },
                        "status": "Disabled" if x["kind"] == "rule" else x["status"],
                    }

                new = save(
                    db,
                    space,
                    {
                        **duplicate_fields(item),
                        "id": None,
                        "title": item["title"][:170] + " copy",
                        "archived": 0,
                    },
                    now,
                    False,
                )
                if item["kind"] == "dataset":
                    targets = {link["target"]: link["target"] for link in item["links"]}
                    targets[item["id"]] = new
                    modeling.duplicate(db, item, new, targets, now)
                    db.execute(
                        "UPDATE activity SET snapshot=? WHERE item=?",
                        (json.dumps(lookup(db, sid, new)), new),
                    )
                if item["kind"] == "project":
                    mapping = {}
                    children = [
                        lookup(db, sid, r[0])
                        for r in db.execute(
                            "SELECT id FROM items WHERE project=? AND archived=0",
                            (item["id"],),
                        )
                    ]
                    for child in children:
                        mapping[child["id"]] = save(
                            db,
                            space,
                            {
                                **duplicate_fields(child),
                                "id": None,
                                "project": new,
                                "parent": None,
                                "deps": [],
                                "status": "Disabled"
                                if child["kind"] == "rule"
                                else child["status"],
                            },
                            now,
                            False,
                        )
                    for c in children:
                        db.execute(
                            "UPDATE items SET parent=? WHERE id=?",
                            (mapping.get(c["parent"]), mapping[c["id"]]),
                        )
                        db.executemany(
                            "INSERT INTO edges VALUES(?,?)",
                            [
                                (mapping[c["id"]], mapping[k])
                                for k in c["deps"]
                                if k in mapping
                            ],
                        )
                        modeling.duplicate(db, c, mapping[c["id"]], mapping, now)
                        new_item = lookup(db, sid, mapping[c["id"]])
                        db.execute(
                            "UPDATE activity SET snapshot=? WHERE item=?",
                            (json.dumps(new_item), new_item["id"]),
                        )
                return dict(id=new)
            check(
                item["archived"] and data["rev"] == item["rev"],
                "Archive before deleting.",
            )
            if item["kind"] == "dataset":
                check(
                    not db.execute(
                        "SELECT 1 FROM dataset_links WHERE parent=? AND child<>?",
                        (item["id"], item["id"]),
                    ).fetchone(),
                    "Remove incoming model relationships before deleting this dataset.",
                )
            if item["kind"] == "source":
                check(
                    not db.execute(
                        "SELECT 1 FROM items WHERE space=? AND kind='dataset' AND CAST(json_extract(meta,'$.sourceId') AS INTEGER)=?",
                        (sid, item["id"]),
                    ).fetchone(),
                    "Unlink this source from its datasets first.",
                )
            db.execute("DELETE FROM activity WHERE item=?", (item["id"],))
            db.execute("DELETE FROM searchItems WHERE rowid=?", (item["id"],))
            db.execute("DELETE FROM items WHERE id=?", (item["id"],))
            return {}
        if op == "retrieve":
            words = re.findall(r"\w+", clean(data["term"], 300))[:20]
            check(words, "Enter a search phrase.")
            matches = rows(
                db,
                """SELECT i.id, i.title,snippet(searchItems,1,'','',' … ',56) excerpt
            FROM searchItems JOIN items i ON i.id=searchItems.rowid
            WHERE searchItems MATCH ? AND i.space=? AND i.kind IN ('note','research','decision','risk') AND i.archived=0
            AND (i.project IS NULL OR i.project IN (SELECT id FROM items WHERE archived=0)) ORDER BY rank LIMIT 12""",
                (" OR ".join('"' + w + '"*' for w in words), sid),
            )
            for m in matches:
                m["excerpt"] = m["excerpt"][:1200]
            return dict(rows=matches)
        if op == "search":
            words = re.findall(r"\w+", data["term"][:150])
            return dict(
                rows=rows(
                    db,
                    "SELECT i.id,kind,i.title FROM searchItems JOIN items i ON i.id=searchItems.rowid WHERE searchItems MATCH ? AND i.space=? ORDER BY rank LIMIT 20",
                    (" ".join('"' + w + '"*' for w in words), sid),
                )
                if words
                else []
            )
        if op == "cover":
            movie = store.asset(data["file"])
            check(movie.suffix == ".mp4" and movie.is_file())
            key = "cover:" + movie.name
            if data["image"] is None:
                db.execute("DELETE FROM metadata WHERE key=?", (key,))
            else:
                image = store.asset(data["image"])
                check(image.suffix == ".jpg" and image.is_file())
                db.execute(
                    "INSERT OR REPLACE INTO metadata VALUES(?,?)", (key, image.name)
                )
            return {}
        if op == "assets":
            covers = {
                r["key"][6:]: r["value"]
                for r in db.execute("SELECT * FROM metadata WHERE key LIKE 'cover:%'")
            }
            info = {r["file"]: dict(r) for r in db.execute("SELECT * FROM assets")}
            files = [
                dict(
                    **info.get(
                        p.name,
                        dict(
                            file=p.name,
                            created=p.stat().st_mtime,
                            title=p.name[:12],
                            kind=p.suffix[1:],
                        ),
                    ),
                    size=p.stat().st_size,
                    cover=covers.get(p.name),
                )
                for p in store.ROOT.iterdir()
                if p.suffix[1:] in store.TYPES and re.fullmatch("[0-9a-f]{64}", p.stem)
            ]
            return dict(rows=sorted(files, key=lambda x: -x["created"]))
        check(op == "read")
        start = instant(data.get("from"), space["zone"]) or now - 35 * 86400
        end = instant(data.get("to"), space["zone"]) or now + 60 * 86400
        check(0 < end - start <= 400 * 86400)
        return dict(
            **workspace_sync.snapshot(db, space, data.get("cursor"), start, end),
            spaces=rows(db, "SELECT * FROM spaces"),
            space=dict(space),
            notices=rows(
                db,
                "SELECT * FROM notices WHERE space=? ORDER BY id DESC LIMIT 100",
                (sid,),
            ),
            history=rows(
                db,
                "SELECT item,created,action FROM activity WHERE space=? ORDER BY id DESC LIMIT 100",
                (sid,),
            ),
            runs=rows(
                db,
                "SELECT e.* FROM executions e JOIN items i ON i.id=e.rule WHERE i.space=? ORDER BY e.id DESC LIMIT 100",
                (sid,),
            ),
            videos=rows(db, "SELECT * FROM assets ORDER BY created DESC LIMIT 10"),
            recently=rows(
                db,
                "SELECT name,url FROM tools WHERE viewed IS NOT NULL AND state='published' ORDER BY viewed DESC LIMIT 6",
            ),
        )
