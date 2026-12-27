"""One wall-clock expansion for calendar views, availability and durable reminders."""

import calendar
import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from media import MediaError


def require(ok, message="Check event recurrence."):
    if not ok:
        raise MediaError(message)


def day_value(value):
    require(isinstance(value, str) and len(value) == 10, "Use YYYY-MM-DD dates.")
    result = date.fromisoformat(value)
    require(1970 <= result.year < 2100 and result.isoformat() == value)
    return result


def positive(value, limit):
    require(
        str(value).isascii() and str(value).isdigit() and 1 <= int(value) <= limit,
        f"Choose a whole number from 1 to {limit}.",
    )
    return int(value)


def normalize(meta, start, due, tz):
    z = ZoneInfo(tz)
    begin = datetime.fromtimestamp(start, z)
    end = datetime.fromtimestamp(due, z)
    require(meta.get("span", "Timed") in ("Timed", "All day"))
    if meta.get("span") == "All day":
        require(
            not any(
                (
                    begin.hour,
                    begin.minute,
                    begin.second,
                    begin.microsecond,
                    end.hour,
                    end.minute,
                    end.second,
                    end.microsecond,
                )
            ),
            "All-day events must start and finish at midnight.",
        )
    require(
        isinstance(meta.get("location", ""), str)
        and len(meta.get("location", "")) <= 500,
        "Use a location of up to 500 characters.",
    )
    require(
        isinstance(meta.get("uid"), str)
        and 1 <= len(meta["uid"]) <= 512
        and not any(ord(c) < 32 for c in meta["uid"]),
        "Invalid event identifier.",
    )
    lead = meta.get("lead") or 0
    require(
        str(lead).isascii() and str(lead).isdigit() and int(lead) <= 43200,
        "Use whole reminder minutes between 0 and 43,200.",
    )
    meta["lead"] = int(lead)
    rule = meta.get("repeat", "once")
    require(rule in ("once", "daily", "weekly", "monthly"))
    if rule == "once":
        for key in ("interval", "repeatCount", "repeatUntil", "skipDates", "monthMode"):
            meta.pop(key, None)
        return
    meta["interval"] = positive(meta.get("interval", 1), 365)
    require(
        not (meta.get("repeatCount") and meta.get("repeatUntil")),
        "Choose either an end date or an occurrence count.",
    )
    if meta.get("repeatCount") not in ("", None):
        meta["repeatCount"] = positive(meta["repeatCount"], 5000)
    if meta.get("repeatUntil"):
        require(
            day_value(meta["repeatUntil"]) >= begin.date(),
            "The last date precedes the start.",
        )
    if rule != "monthly":
        meta.pop("monthMode", None)
    else:
        require(meta.get("monthMode", "clamp") in ("clamp", "skip"))
    exclude = meta.get("skipDates", "")
    require(
        isinstance(exclude, str) and len(exclude) <= 5000, "Too many excluded dates."
    )
    excluded = {
        day_value(s.strip()).isoformat() for s in exclude.split(",") if s.strip()
    }
    require(len(excluded) <= 366, "Exclude up to 366 dates.")
    meta["skipDates"] = ",".join(sorted(excluded))


def starts(item, tz, earliest):
    """Yield valid starts at or after earliest. COUNT applies before exclusions."""
    meta = item["meta"]
    stamp = item["start"]
    rule = meta.get("repeat", "once")
    if rule == "once":
        if stamp >= earliest:
            yield stamp
        return
    z = ZoneInfo(meta.get("zone", tz))
    origin = datetime.fromtimestamp(stamp, z)
    every = int(meta.get("interval") or 1)
    count = int(meta.get("repeatCount") or 0)
    last = (
        date.fromisoformat(meta["repeatUntil"])
        if meta.get("repeatUntil")
        else date(2099, 12, 31)
    )
    skipped = set(meta.get("skipDates", "").split(","))
    step = every * (7 if rule == "weekly" else 1)
    n = 0
    if not count and earliest > stamp:
        near = datetime.fromtimestamp(earliest, z)
        if rule == "monthly":
            n = max(
                0,
                ((near.year - origin.year) * 12 + near.month - origin.month) // every
                - 1,
            )
        else:
            n = max(0, (near.date() - origin.date()).days // step - 1)
    used = 0
    while not count or used < count:
        if rule == "monthly":
            y, m = divmod(origin.year * 12 + origin.month - 1 + n * every, 12)
            if y > last.year:
                return
            n += 1
            days = calendar.monthrange(y, m + 1)[1]
            if days < origin.day and meta.get("monthMode") == "skip":
                continue
            local = origin.replace(year=y, month=m + 1, day=min(origin.day, days))
        else:
            local = origin + timedelta(days=n * step)
            n += 1
        if local.date() > last:
            return
        moment = stamp if n == 1 else local.timestamp()
        if datetime.fromtimestamp(moment, z).replace(tzinfo=None) != local.replace(
            tzinfo=None
        ):
            continue
        used += 1
        if moment >= earliest and local.date().isoformat() not in skipped:
            yield moment


def finish(item, stamp, tz):
    if item["meta"].get("span") != "All day":
        return stamp + (item["due"] - item["start"])
    z = ZoneInfo(item["meta"].get("zone", tz))
    length = (
        datetime.fromtimestamp(item["due"], z).date()
        - datetime.fromtimestamp(item["start"], z).date()
    )
    return (datetime.fromtimestamp(stamp, z) + length).timestamp()


def enqueue(db, item, tz, lead):
    meta = item["meta"]
    signature = json.dumps(
        [
            item["start"],
            tz,
            lead,
            *[
                meta.get(k)
                for k in (
                    "repeat",
                    "interval",
                    "repeatCount",
                    "repeatUntil",
                    "monthMode",
                    "skipDates",
                )
            ],
        ]
    )
    old = db.execute(
        "SELECT signature,processed FROM event_jobs WHERE item=?", (item["id"],)
    ).fetchone()
    if old and old[0] == signature:
        return
    earliest = item["start"]
    # A title change, exception or extension must never replay consumed dates.
    processed = old[1] if old else None
    if processed is not None:
        earliest = max(earliest, processed + lead * 60 + 0.00001)
    first = next(starts(item, tz, earliest), None)
    db.execute(
        "INSERT OR REPLACE INTO event_jobs VALUES(?,?,?,?,?,?)",
        (
            item["id"],
            tz,
            lead,
            first - lead * 60 if first is not None else None,
            signature,
            processed,
        ),
    )


def after(item, tz, lead, now):
    start = next(starts(item, tz, now + lead * 60 + 0.00001), None)
    return start - lead * 60 if start is not None else None
