"""Bounded iCalendar subset. Text and display reminders only, no network access."""

import re
from datetime import datetime, timedelta, timezone

from scheduling import instant, zone


def check(ok):
    if not ok:
        raise ValueError("Invalid or unsupported calendar entry.")


def unescape(value):
    return re.sub(r"\\([nN,;\\])", lambda m: "\n" if m[1] in "nN" else m[1], value)


def escape(value):
    return (
        str(value)
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def fold(line):
    chunks = []
    current = ""
    length = 0
    for char in line:
        size = len(char.encode())
        if length + size > 75:
            chunks.append(current)
            current = " "
            length = 1
        current += char
        length += size
    return "\r\n".join(chunks + [current])


def read_time(value, params, default):
    all_day = params.get("VALUE") == "DATE"
    tz = params.get("TZID", default)
    zone(tz)
    if all_day:
        check("TZID" not in params and re.fullmatch(r"[0-9]{8}", value))
        local = datetime.strptime(value, "%Y%m%d")
    else:
        check(
            params.get("VALUE", "DATE-TIME") == "DATE-TIME"
            and re.fullmatch(r"[0-9]{8}T[0-9]{6}Z?", value)
        )
        local = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
        if value.endswith("Z"):
            check("TZID" not in params)
            tz = "UTC"
    return instant(local.isoformat(), tz), tz, all_day


def decode_rule(text, begin, tz, all_day):
    pieces = text.upper().split(";")
    terms = dict(part.split("=", 1) for part in pieces)
    check(len(terms) == len(pieces))
    repeat = terms.pop("FREQ").lower()
    check(repeat in ("daily", "weekly", "monthly"))
    result = dict(repeat=repeat, interval=terms.pop("INTERVAL", "1"))
    if repeat == "monthly":
        result["monthMode"] = "skip"
        if "BYMONTHDAY" in terms:
            expected = ",".join(str(i) for i in range(28, begin.day + 1))
            check(
                begin.day > 28
                and terms.pop("BYMONTHDAY") == expected
                and terms.pop("BYSETPOS", "") == "-1"
            )
            result["monthMode"] = "clamp"
    if "BYDAY" in terms:
        check(
            repeat == "weekly"
            and terms.pop("BYDAY")
            == ["MO", "TU", "WE", "TH", "FR", "SA", "SU"][begin.weekday()]
        )
    if "WKST" in terms:
        check(terms.pop("WKST") in ("MO", "TU", "WE", "TH", "FR", "SA", "SU"))
    if "COUNT" in terms:
        check("UNTIL" not in terms)
        result["repeatCount"] = terms.pop("COUNT")
    if "UNTIL" in terms:
        value = terms.pop("UNTIL")
        at, _, _ = read_time(value, {"VALUE": "DATE"} if all_day else {}, tz)
        limit = datetime.fromtimestamp(at, zone(tz))
        day = limit.date()
        if limit.time() < begin.time():
            day -= timedelta(days=1)
        result["repeatUntil"] = day.isoformat()
    check(not terms)
    return result


def decode_event(fields, default):
    values = {}
    exclusions = []
    alarms = []
    alarm = None
    for key, params, val in fields:
        if key == "BEGIN":
            check(val == "VALARM" and alarm is None)
            alarm = {}
        elif key == "END":
            check(val == "VALARM" and alarm is not None)
            alarms.append(alarm)
            alarm = None
        elif alarm is not None:
            if key in ("ACTION", "TRIGGER", "REPEAT"):
                check(key not in alarm and params.get("RELATED", "START") == "START")
                alarm[key] = val
        elif key == "EXDATE":
            exclusions.extend((params, x) for x in val.split(","))
        elif key in ("RECURRENCE-ID", "RDATE", "EXRULE", "DURATION"):
            raise ValueError
        elif key in (
            "UID",
            "SUMMARY",
            "DTSTART",
            "DTEND",
            "DESCRIPTION",
            "LOCATION",
            "RRULE",
            "STATUS",
        ):
            check(key not in values)
            values[key] = (params, val)
    check(
        alarm is None
        and len(alarms) <= 1
        and "DTSTART" in values
        and "SUMMARY" in values
    )
    get = lambda k: values.get(k, ({}, ""))[1]
    check(get("STATUS") != "CANCELLED")
    start, tz, all_day = read_time(get("DTSTART"), values["DTSTART"][0], default)
    begin = datetime.fromtimestamp(start, zone(tz))
    if "DTEND" in values:
        due, _, is_date = read_time(get("DTEND"), values["DTEND"][0], default)
        check(is_date == all_day)
    else:
        check(all_day)
        due = (begin + timedelta(days=1)).timestamp()
    check(due > start)
    row = dict(
        start=start,
        due=due,
        zone=tz,
        title=unescape(get("SUMMARY")).replace("\n", " "),
        body=unescape(get("DESCRIPTION")),
        location=unescape(get("LOCATION")),
        span="All day" if all_day else "Timed",
    )
    if get("UID"):
        row["uid"] = unescape(get("UID"))
    if "RRULE" in values:
        row.update(decode_rule(get("RRULE"), begin, tz, all_day))
    if exclusions:
        check("RRULE" in values and len(exclusions) <= 366)
        days = []
        for params, value in exclusions:
            skip, _, is_date = read_time(value, params, tz)
            when = datetime.fromtimestamp(skip, zone(tz))
            check(is_date == all_day and when.time() == begin.time())
            days.append(when.date().isoformat())
        row["skipDates"] = ",".join(days)
    if alarms:
        alert = alarms[0]
        check(alert.get("ACTION") == "DISPLAY" and "REPEAT" not in alert)
        match = re.fullmatch(
            r"-P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?", alert.get("TRIGGER", "")
        )
        check(match and any(match.groups()))
        d, h, m = (int(v or "0") for v in match.groups())
        row["lead"] = d * 1440 + h * 60 + m
    return row


def parse(text, tz):
    check(
        isinstance(text, str) and len(text.encode()) <= 1000000 and "\x00" not in text
    )
    events = []
    fields = None
    for line in re.sub(r"\r?\n[ \t]", "", text.lstrip("\ufeff")).splitlines():
        if not line:
            continue
        if line == "BEGIN:VEVENT":
            check(fields is None)
            fields = []
        elif line == "END:VEVENT":
            check(fields is not None and len(events) < 500)
            events.append(decode_event(fields, tz))
            fields = None
        elif fields is not None:
            prefix, sep, val = line.partition(":")
            check(sep and len(fields) < 256)
            name, *options = prefix.split(";")
            params = {}
            for option in options:
                k, _, v = option.partition("=")
                check(k.upper() not in params)
                params[k.upper()] = v.strip('"')
            fields.append((name.upper(), params, val))
    check(events and fields is None)
    return events


def serialize(events, now):
    def utc(t):
        return datetime.fromtimestamp(t, timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Ritik Studio//Calendar//EN"]
    for x in events:
        m = x["meta"]
        tz = m.get("zone", "UTC")
        z = zone(tz)
        repeating = m.get("repeat", "once") != "once"
        all_day = m.get("span") == "All day"
        begin = datetime.fromtimestamp(x["start"], z)

        def stamp(t, all_day=all_day, repeating=repeating, tz=tz, z=z):
            if all_day:
                return ";VALUE=DATE:" + datetime.fromtimestamp(t, z).strftime("%Y%m%d")
            if not repeating or tz == "UTC":
                return ":" + utc(t)
            return (
                ";TZID="
                + tz
                + ":"
                + datetime.fromtimestamp(t, z).strftime("%Y%m%dT%H%M%S")
            )

        lines.extend(
            [
                "BEGIN:VEVENT",
                "UID:" + escape(m.get("uid") or str(x["id"]) + "@ritik.local"),
                "DTSTAMP:" + utc(now),
                "DTSTART" + stamp(x["start"]),
                "DTEND" + stamp(x["due"]),
                "SUMMARY:" + escape(x["title"]),
            ]
        )
        if x["body"]:
            lines.append("DESCRIPTION:" + escape(x["body"]))
        if m.get("location"):
            lines.append("LOCATION:" + escape(m["location"]))
        if repeating:
            parts = ["FREQ=" + m["repeat"].upper()]
            if int(m.get("interval") or 1) > 1:
                parts.append("INTERVAL=" + str(m["interval"]))
            if (
                m["repeat"] == "monthly"
                and begin.day > 28
                and m.get("monthMode") != "skip"
            ):
                parts.append(
                    "BYMONTHDAY=" + ",".join(str(i) for i in range(28, begin.day + 1))
                )
                parts.append("BYSETPOS=-1")
            if m.get("repeatCount"):
                parts.append("COUNT=" + str(m["repeatCount"]))
            if m.get("repeatUntil"):
                end = datetime.fromisoformat(m["repeatUntil"]).replace(
                    hour=23, minute=59, second=59, tzinfo=z
                )
                parts.append(
                    "UNTIL="
                    + (end.strftime("%Y%m%d") if all_day else utc(end.timestamp()))
                )
            lines.append("RRULE:" + ";".join(parts))
            for day in (m.get("skipDates") or "").split(","):
                if day:
                    skipped = datetime.combine(
                        datetime.fromisoformat(day).date(), begin.time(), tzinfo=z
                    )
                    lines.append("EXDATE" + stamp(skipped.timestamp()))
        if int(m.get("lead") or 0) > 0:
            lines.extend(
                [
                    "BEGIN:VALARM",
                    "ACTION:DISPLAY",
                    "DESCRIPTION:Reminder",
                    "TRIGGER:-PT" + str(int(m["lead"])) + "M",
                    "END:VALARM",
                ]
            )
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(x) for x in lines) + "\r\n"
