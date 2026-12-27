import tempfile, unittest, time, sqlite3
from pathlib import Path
from unittest.mock import patch
import workspace as w, store, media
from scheduling import instant, following, parse_ics


class Workspace(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = patch.object(store, "ROOT", Path(t.name))
        root.start()
        self.addCleanup(root.stop)

    def call(self, op="read", **data):
        return w.command({"op": op, **data})

    def save(self, kind="task", **data):
        return self.call("save", item={"title": "Fixture", "kind": kind, **data})["id"]

    def test_migration(self):
        with sqlite3.connect(store.ROOT / "studio.db") as db:
            db.executescript(
                """CREATE TABLE docs(id TEXT PRIMARY KEY,rev INTEGER,changed REAL,data TEXT);INSERT INTO docs VALUES('prefs',1,1,'{}')"""
            )
        self.save()
        self.assertEqual(store.query("state", {})["docs"][0]["rev"], 1)
        with store.database() as db:
            self.assertFalse(db.execute("pragma foreign_key_check").fetchall())

    def test_graph_transaction(self):
        x = self.save()
        y = self.save(deps=[x])
        with self.assertRaises(media.MediaError):
            self.save(id=x, rev=1, parent=y)
        with self.assertRaises(store.Conflict):
            self.call(
                "batch",
                items=[{"id": x, "rev": 1, "status": "Done"}, {"id": y, "rev": 2}],
            )
        self.assertTrue(all(i["rev"] == 1 for i in self.call()["items"]))
        self.assertEqual(len(self.call("search", term="fix")["rows"]), 2)

    def test_zone(self):
        self.assertEqual(
            instant("2026-12-25T05:30", "Asia/Kolkata"),
            instant("2026-12-25T00:00Z", "UTC"),
        )
        t = instant("2026-03-07T09:00", "America/New_York")
        self.assertEqual(following(t, "daily", "America/New_York", 7) - t, 23 * 3600)
        with self.assertRaises(media.MediaError):
            instant("2026-03-08T02:30", "America/New_York")
        t = instant("2026-01-31T09:00", "UTC")
        self.assertEqual(
            following(following(t, "monthly", "UTC", 31), "monthly", "UTC", 31),
            instant("2026-03-31T09:00", "UTC"),
        )

    def test_catchup(self):
        now = time.time()
        self.save(
            "event", start=now - 200000, due=now - 199000, meta={"repeat": "daily"}
        )
        w.tick(now)
        w.tick(now)
        self.assertEqual(len(self.call()["notices"]), 1)
        w.tick(now + 86400)
        self.assertEqual(len(self.call()["notices"]), 2)

    def test_recurring_task(self):
        key = self.save(due=time.time() + 60, meta={"repeat": "weekly"})
        self.save(id=key, rev=1, status="Done")
        self.assertEqual(len(self.call()["items"]), 2)
        self.save(id=key, rev=2, status="Done")
        self.assertEqual(len(self.call()["items"]), 2)

    def test_automation(self):
        key = self.save(
            "rule",
            status="Enabled",
            meta={"action": "Create task", "trigger": "Task created"},
        )
        self.save()
        for _ in range(2):
            self.call("run", id=key, token="once")
        self.assertEqual(len(self.call()["items"]), 4)
        self.assertEqual(len(self.call()["runs"]), 2)

    def test_ics(self):
        text = "BEGIN:VEVENT\nUID:abc\nSUMMARY:Demo\nDTSTART:20261225T120000Z\nDTEND:20261225T130000Z\nEND:VEVENT"
        self.assertEqual(self.call("import", text=text)["count"], 1)
        self.assertEqual(self.call("import", text=text)["count"], 0)
        with self.assertRaises(ValueError):
            parse_ics(text.replace("UID:abc", "RRULE:FREQ=YEARLY"), "UTC")

    def test_timer(self):
        self.call("timer", mode="Pomodoro", minutes=1)
        w.tick(time.time() + 100)
        self.assertTrue(self.call()["sessions"][0]["end"])
        self.assertEqual(len(self.call()["notices"]), 1)

    def test_automation_progress_and_summary(self):
        project = self.save("project")
        self.save(project=project, status="Done")
        self.save(project=project, due=time.time() - 10)
        for action in ["Daily summary", "Record project progress"]:
            key = self.save(
                "rule",
                project=project,
                status="Enabled",
                meta={"trigger": "Task created", "action": action},
            )
            self.call("run", id=key, token="once")
        data = self.call()
        self.assertIn(
            "1/2",
            next(x for x in data["items"] if x["kind"] == "project")["meta"][
                "lastProgress"
            ],
        )
        body = next(x for x in data["items"] if x["kind"] == "note")["body"]
        self.assertIn("Completed today — 1", body)
        self.assertIn("Overdue — 1", body)

    def test_automation_target_identity(self):
        task = self.save()
        rule = self.save(
            "rule",
            status="Enabled",
            meta={
                "trigger": "Task created",
                "action": "Raise priority",
                "targetTask": task,
            },
        )
        self.call("run", id=rule, token="first")
        self.assertEqual(
            next(x for x in self.call()["items"] if x["id"] == task)["priority"], "High"
        )
        self.save(id=task, archived=1, rev=2)
        self.call("delete", id=task, rev=3)
        another = self.save()
        self.assertNotEqual(another, task)
        self.assertEqual(self.call()["runs"][0]["status"], "Failed")
        self.save(id=another, archived=1, rev=1)
        self.call("delete", id=another, rev=2)
        self.assertGreater(self.save(), another)

    def test_review_queue(self):
        import renders, uuid

        preset = str(uuid.uuid4())
        renders.command(
            dict(
                op="preset",
                id=preset,
                config=dict(renderer="clip", name="Review", project=str(uuid.uuid4())),
            )
        )
        key = self.save(
            "rule",
            status="Enabled",
            meta={
                "trigger": "Task created",
                "action": "Review render",
                "preset": preset,
            },
        )
        self.call("run", id=key, token="a")
        self.assertEqual(renders.command(dict(op="list"))["rows"], [])
        run = self.call()["runs"][0]["id"]
        job = self.call("approve-render", id=run)["job"]
        with self.assertRaises(media.MediaError):
            self.call("approve-render", id=run)
        renders.command(dict(op="cancel", id=job))
        self.assertEqual(self.call()["runs"][0]["status"], "Cancelled")
        self.call("run", id=key, token="b")
        self.call("discard", id=self.call()["runs"][0]["id"])
        self.assertEqual(len(renders.command(dict(op="list"))["rows"]), 1)

    def test_context_scope(self):
        self.save("note", body="Warehouse shipment")
        self.save("research", body="Archived shipment", archived=True)
        self.save("task", body="Unrelated shipment")
        other = self.call(
            "space", new=True, name="Other", zone="UTC", hours="08:00–17:00"
        )["id"]
        self.call("save", space=other, item=dict(title="Other shipment", kind="note"))
        hits = self.call("retrieve", term="warehouse shipment")["rows"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["excerpt"], "Warehouse shipment")


class Suggestions(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(store, "ROOT", Path(folder)))
        self.enterContext(
            patch.object(
                w.time, "time", return_value=instant("2026-12-25T12:00", "Asia/Kolkata")
            )
        )
        self.task = self.save(
            "task", "2026-12-24T10:00", "2026-12-24T11:00", estimate=45
        )

    def save(self, kind, start, due, **extra):
        return w.command(
            dict(
                op="save",
                item=dict(kind=kind, title="Test", start=start, due=due, **extra),
            )
        )["id"]

    def test_proposal_and_conflict_recheck(self):
        self.save(
            "event", "2026-12-24T08:30", "2026-12-24T09:30", meta={"repeat": "daily"}
        )
        self.save("task", "2026-12-26T10:00", "2026-12-26T10:30")
        request = dict(id=self.task, rev=1)
        proposal = w.command(dict(op="suggest", **request))
        self.assertEqual(proposal["start"], instant("2026-12-26T10:30", "Asia/Kolkata"))
        self.save("event", "2026-12-26T10:40", "2026-12-26T18:00")
        with self.assertRaises(media.MediaError):
            w.command(dict(op="reschedule", **request, **proposal))
        proposal = w.command(dict(op="suggest", **request))
        self.assertEqual(proposal["start"], instant("2026-12-27T09:30", "Asia/Kolkata"))
        w.command(dict(op="reschedule", **request, **proposal))
        item = next(
            i for i in w.command(dict(op="read"))["items"] if i["id"] == self.task
        )
        self.assertEqual(item["due"] - item["start"], 45 * 60)
        self.assertEqual(item["rev"], 2)

    def test_no_slot(self):
        self.save(
            "event", "2026-12-25T08:00", "2026-12-25T19:00", meta={"repeat": "daily"}
        )
        with self.assertRaisesRegex(media.MediaError, "14 days"):
            w.command(dict(op="suggest", id=self.task, rev=1))

    def test_trends_preserve_observed_counts_and_split_midnight(self):
        now = time.time()
        w.tick(now)
        w.command(dict(op="save", item=dict(id=self.task, rev=1, status="Done")))
        w.tick(now + 30)
        w.tick(now + 86400)
        with store.database() as db:
            db.execute(
                "INSERT INTO sessions(space,mode,start,end) VALUES(1,'Focus',?,?)",
                (now - 13 * 3600, now - 11 * 3600),
            )
        result = w.command(dict(op="trends"))
        self.assertEqual(result["seconds"], [3600, 7200, 7200])
        self.assertEqual([x["overdue"] for x in result["observations"]], [1, 0])
