"""Wall time input, UTC instants in SQLite. Floating times use the space zone."""

import calendar
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import media
import series


def zone(name):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise media.MediaError("Choose a valid IANA time zone.")


def instant(value, tz):
    if value is None or value == "":
        return None
    if type(value) in (int, float):
        return media.number(value, 0, 4102444800)
    wall = datetime.fromisoformat(value)
    if not 1970 <= wall.year < 2100:
        raise ValueError
    if wall.tzinfo:
        return wall.timestamp()
    stamp = wall.replace(tzinfo=zone(tz)).timestamp()
    if datetime.fromtimestamp(stamp, zone(tz)).replace(tzinfo=None) != wall:
        raise media.MediaError("This local time does not exist. Choose another time.")
    return stamp


def following(stamp, rule, tz, anchor):
    dt = datetime.fromtimestamp(stamp, zone(tz))
    if rule == "monthly":
        year = dt.year + int(dt.month == 12)
        month = dt.month % 12 + 1
        dt = dt.replace(
            year=year, month=month, day=min(anchor, calendar.monthrange(year, month)[1])
        )
    else:
        dt += timedelta(days={"daily": 1, "weekly": 7}[rule])
    return dt.timestamp()


def notice(db, space, token, message, now):
    db.execute(
        "INSERT OR IGNORE INTO notices(space,token,message,created) VALUES(?,?,?,?)",
        (space, token, message, now),
    )


def schedule(db, item, tz):
    key = item["id"]
    db.execute("DELETE FROM schedules WHERE item=?", (key,))
    repeat = item["meta"].get("repeat", "once")
    if repeat not in ("once", "daily", "weekly", "monthly"):
        raise ValueError
    lead = int(media.number(item["meta"].get("lead") or 0, 0, 43200))
    when = item["start"] if item["kind"] in ("event", "rule") else item["due"]
    active = (
        when is not None
        and not item["archived"]
        and item["status"] != "Done"
        and not (item["kind"] == "rule" and item["status"] == "Disabled")
    )
    if item["kind"] == "event" and active and repeat != "once":
        series.enqueue(db, item, tz, lead)
        return
    db.execute("DELETE FROM event_jobs WHERE item=?", (key,))
    if not active:
        return
    anchor = int(
        media.number(
            item["meta"].get("anchor") or datetime.fromtimestamp(when, zone(tz)).day,
            1,
            31,
        )
    )
    db.execute(
        "INSERT INTO schedules VALUES(?,?,?,?,?,?)",
        (key, tz, repeat, lead, when - lead * 60, anchor),
    )


def occurrences(rows, start, end, tz):
    out = []
    local_zone = zone(tz)

    def append(key, at, finish, marker=None):
        if len(out) >= 5000:
            raise media.MediaError("Narrow your calendar range.")
        entry = {"id": key, "at": at, "end": finish}
        if marker:
            entry["marker"] = marker
        out.append(entry)

    for r in rows:
        if r["archived"] or r["kind"] not in (
            "event",
            "task",
            "milestone",
            "study",
            "habit",
            "goal",
            "bug",
        ):
            continue
        if r["kind"] == "event":
            window = start - (r["due"] - r["start"]) - 86400
            for at in series.starts(r, tz, window):
                if at >= end:
                    break
                finish = series.finish(r, at, tz)
                if at >= start or finish > start:
                    append(r["id"], at, finish)
            continue
        begin, deadline = r["start"], r["due"]
        if (
            begin is not None
            and deadline is not None
            and datetime.fromtimestamp(begin, local_zone).date()
            == datetime.fromtimestamp(deadline, local_zone).date()
        ):
            if begin < end and (begin >= start or deadline > start):
                append(r["id"], begin, deadline, "block")
        else:
            # Spanning several dates does not reserve every intervening hour.
            for at, marker in ((begin, "start"), (deadline, "due")):
                if at is not None and start <= at < end:
                    append(r["id"], at, at, marker)
    return sorted(out, key=lambda r: (r["at"], r["id"]))


def parse_ics(text, tz):
    from calendar_io import parse

    return parse(text, tz)


def next_slot(db, space, task, now):
    """First continuous opening in the next fourteen local workdays, including weekends."""
    tz = space["zone"]
    today = datetime.fromtimestamp(now, zone(tz)).date()
    opening, closing = space["hours"].split("–")
    minutes = task["estimate"] or 30
    busy = []
    events = []
    for row in db.execute(
        """SELECT i.id,i.kind,i.start,i.due,i.meta,i.archived FROM items i
           LEFT JOIN items p ON p.id=i.project WHERE i.space=? AND i.id!=?
           AND i.archived=0 AND coalesce(p.archived,0)=0 AND i.status!='Done'
           AND i.kind IN ('event','task','study','goal','habit','milestone','bug')
           AND i.start IS NOT NULL AND i.due IS NOT NULL""",
        (space["id"], task["id"]),
    ):
        if row["kind"] == "event":
            import json

            events.append({**dict(row), "meta": json.loads(row["meta"])})
        elif row["due"] > now and row["start"] < row["due"]:
            busy.append((row["start"], row["due"]))
    for event in occurrences(events, now, now + 16 * 86400, tz):
        busy.append((event["at"], event["end"]))
    busy.sort()
    for n in range(1, 15):
        day = (today + timedelta(days=n)).isoformat()
        try:
            start = instant(day + "T" + opening, tz)
            end = instant(day + "T" + closing, tz)
        except media.MediaError:
            continue
        for left, right in busy:
            if right <= start:
                continue
            if left >= start + minutes * 60:
                break
            start = max(start, right)
            if start >= end:
                break
        if start + minutes * 60 <= end:
            return dict(start=start, due=start + minutes * 60, minutes=minutes)
    raise media.MediaError(
        "No continuous opening in the next 14 days. Shorten the estimate or edit the task manually."
    )
