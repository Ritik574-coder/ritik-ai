"""Local calendaring regression tests. No accounts, files or clocks outside a temp store."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import media
import store
import workspace
from scheduling import instant, parse_ics


class Calendar(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        change = patch.object(store, "ROOT", Path(root.name))
        change.start()
        self.addCleanup(change.stop)
        self.space("America/New_York")

    def call(self, op="read", **kw):
        return workspace.command(dict(op=op, **kw))

    def space(self, zone, new=False):
        return self.call(
            "space",
            name="Remote" if new else "Local",
            zone=zone,
            new=new,
            hours="09:00–17:00",
        )["id"]

    def save(self, start, end, **meta):
        return self.call(
            "save",
            item=dict(kind="event", title="Planning", start=start, due=end, meta=meta),
        )["id"]

    def dates(self, begin, end, **kw):
        return [
            r["at"]
            for r in self.call(**{"from": begin, "to": end, **kw})["occurrences"]
        ]

    def test_all_day_folded_roundtrip(self):
        title = "R&D, research; " + "योजना " * 15
        source = (
            "BEGIN:VEVENT\nUID:a\\,b\nSUMMARY:"
            + title.strip()
            + "\nDTSTART;VALUE=DATE:20260308\nRRULE:FREQ=DAILY;INTERVAL=2;COUNT=4\nEXDATE;VALUE=DATE:20260310\nLOCATION:Desk\\; 1\nDESCRIPTION:Line 1\\nLine 2\\\\end\nBEGIN:VALARM\nACTION:DISPLAY\nTRIGGER:-PT1H5M\nEND:VALARM\nEND:VEVENT"
        )
        self.assertEqual(self.call("import", text=source)["count"], 1)
        first = self.call()["items"][0]
        self.assertEqual(first["due"] - first["start"], 23 * 3600)
        self.assertEqual(first["meta"]["lead"], 65)
        self.assertEqual(first["body"], "Line 1\nLine 2\\end")
        expected = [instant(f"2026-03-{d:02}", "America/New_York") for d in [8, 12, 14]]
        self.assertEqual(self.dates("2026-03-01", "2026-03-21"), expected)
        data = self.call("ics")["text"]
        self.assertIn("DTEND;VALUE=DATE:20260309", data)
        self.assertIn("LOCATION:Desk\\; 1", data)
        self.assertTrue(all(len(line.encode()) <= 75 for line in data.split("\r\n")))
        self.assertEqual(self.call("import", text=data)["count"], 0)
        sid = self.space("America/New_York", True)
        self.assertEqual(self.call("import", space=sid, text=data)["count"], 1)
        new = self.call(space=sid)["items"][0]
        for k in ("title", "meta", "body", "start", "due"):
            self.assertEqual(first[k], new[k])

    def test_all_day_rebase_and_timed_instants(self):
        self.save(
            "2027-06-14", "2027-06-16", span="All day", repeat="weekly", repeatCount=2
        )
        self.save(
            "2027-06-14T09:00", "2027-06-14T10:00", repeat="weekly", repeatCount=2
        )
        self.space("Pacific/Honolulu")
        self.assertEqual(
            self.dates("2027-06-01", "2027-07-01"),
            [
                instant("2027-06-" + d + t, z)
                for d in ["14", "21"]
                for t, z in [("", "Pacific/Honolulu"), ("T09:00", "America/New_York")]
            ],
        )

    def test_gap_does_not_consume_count(self):
        self.save("2026-03-07T02:30", "2026-03-07T03:30", repeat="daily", repeatCount=3)
        self.assertEqual(
            self.dates("2026-03-01", "2026-03-21"),
            [instant(f"2026-03-{d:02}T02:30", "America/New_York") for d in [7, 9, 10]],
        )

    def test_month_end_and_inclusive_limit(self):
        self.save(
            "2027-01-31T09:00",
            "2027-01-31T10:00",
            repeat="monthly",
            repeatUntil="2027-03-31",
        )
        data = self.call("ics")["text"]
        self.assertIn("BYMONTHDAY=28,29,30,31;BYSETPOS=-1", data)
        self.assertEqual(parse_ics(data, "UTC")[0]["repeatUntil"], "2027-03-31")
        dates = self.dates("2027-01-01", "2027-05-01")
        self.assertEqual(len(dates), 3)
        sid = self.space("America/New_York", True)
        self.call(
            "import",
            space=sid,
            text=data.replace(";BYMONTHDAY=28,29,30,31;BYSETPOS=-1", ""),
        )
        self.assertEqual(self.dates("2027-01-01", "2027-05-01", space=sid), dates[::2])

    def test_move_one_and_reminder_cursor(self):
        key = self.save(
            "2027-03-10T11:00",
            "2027-03-10T12:00",
            repeat="daily",
            repeatCount=5,
            lead=10,
        )
        at = lambda d: instant("2027-03-" + str(d) + "T11:00", "America/New_York")
        for d in [10, 11]:
            workspace.tick(at(d) - 600)
            workspace.tick(at(d) - 600)
        self.call("save", item=dict(id=key, rev=1, title="Revised"))
        args = dict(id=key, rev=2, at=at(12), target="2027-03-16")
        with self.assertRaises(media.MediaError):
            self.call("move-occurrence", **{**args, "at": at(12) + 60})
        self.call("move-occurrence", **args)
        with self.assertRaises(store.Conflict):
            self.call("move-occurrence", **args)
        self.assertEqual(
            self.dates("2027-03-01", "2027-04-01"),
            [at(d) for d in (10, 11, 13, 14, 16)],
        )
        self.assertEqual(len({x["meta"]["uid"] for x in self.call()["items"]}), 2)
        for d, n in [(12, 2), (13, 3), (14, 4), (15, 4), (16, 5), (17, 5)]:
            workspace.tick(at(d) - 600)
            self.assertEqual(len(self.call()["notices"]), n)
        with store.database() as db:
            self.assertIsNone(
                db.execute(
                    "select next from event_jobs where item=?", (key,)
                ).fetchone()[0]
            )

    def test_unskip_future_and_extend_exhausted_series(self):
        key = self.save(
            "2027-02-01",
            "2027-02-02",
            span="All day",
            repeat="daily",
            skipDates="2027-02-02",
            repeatCount=3,
        )
        event = self.call()["items"][0]
        start = event["start"]
        workspace.tick(start)
        event["meta"]["skipDates"] = ""
        self.call("save", item=event)
        workspace.tick(start + 86400)
        workspace.tick(start + 2 * 86400)
        self.assertEqual(len(self.call()["notices"]), 3)
        event = self.call()["items"][0]
        event["meta"]["repeatCount"] = 4
        self.call("save", item=event)
        workspace.tick(start + 3 * 86400)
        self.assertEqual(len(self.call()["notices"]), 4)
        self.call("save", item=dict(id=key, rev=3, archived=1))
        with store.database() as db:
            self.assertFalse(db.execute("select * from event_jobs").fetchall())

    def test_invalid_file_is_atomic(self):
        good = "BEGIN:VEVENT\nSUMMARY:Valid\nDTSTART;VALUE=DATE:20270307\nEND:VEVENT\n"
        bad = (
            "BEGIN:VEVENT\nSUMMARY:Invalid\nDTSTART;VALUE=DATE:20270308\n{}\nEND:VEVENT"
        )
        for entry in [
            "RDATE;VALUE=DATE:20270311",
            "RRULE:FREQ=WEEKLY;BYDAY=MO,WE",
            "RRULE:FREQ=DAILY;COUNT=1;UNTIL=20270501",
            "BEGIN:VALARM\nACTION:EMAIL\nTRIGGER:-PT1M\nEND:VALARM",
            "DTEND;VALUE=DATE:20270307",
            "RRULE:FREQ=DAILY;INTERVAL=0",
            "RRULE:FREQ=DAILY;COUNT=5001",
            "UID:bad\\nidentifier",
        ]:
            with self.subTest(entry=entry), self.assertRaises(media.MediaError):
                self.call("import", text=good + bad.format(entry))
            self.assertEqual(self.call()["items"], [])
