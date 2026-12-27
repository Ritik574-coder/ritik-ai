"""Compare incremental reads with an independent full snapshot of the same store."""

from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import store
import workspace
import workspace_sync


class WorkspaceSync(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = patch.object(store, "ROOT", Path(folder.name))
        root.start()
        self.addCleanup(root.stop)

    def call(self, op="read", **args):
        return workspace.command({"op": op, **args})

    def save(self, kind="task", **fields):
        return self.call("save", item={"kind": kind, "title": "Fixture", **fields})[
            "id"
        ]

    def compare(self, origin, **args):
        delta = self.call(cursor=origin["cursor"], **args)
        self.assertTrue(delta["incremental"])
        full = self.call(**args)
        self.assertEqual(full["cursor"], delta["cursor"])
        for field, removed in (
            ("items", "removedItems"),
            ("sessions", "removedSessions"),
        ):
            result = {r["id"]: r for r in origin[field]}
            for key in delta[removed]:
                result.pop(key, None)
            result.update({r["id"]: r for r in delta[field]})
            self.assertEqual(result, {r["id"]: r for r in full[field]})
        for k in (
            "occurrences",
            "notices",
            "space",
            "spaces",
            "history",
            "runs",
            "recently",
            "videos",
        ):
            self.assertEqual(delta[k], full[k], k)
        return delta

    def test_edit_coalescing_deps_and_rollback(self):
        a = self.save()
        b = self.save()
        first = self.call()
        self.assertFalse(first["incremental"])
        self.assertEqual(self.compare(first)["items"], [])
        with self.assertRaises(store.Conflict):
            self.call(
                "batch",
                items=[
                    dict(id=a, rev=1, title="Ignore"),
                    dict(id=b, rev=9, title="Stale"),
                ],
            )
        self.assertEqual(first["cursor"], self.call()["cursor"])
        self.save(id=b, rev=1, deps=[a])
        self.save(id=b, rev=2, title="Changed")
        delta = self.compare(first)
        self.assertEqual(len(delta["items"]), 1)
        self.assertEqual(delta["items"][0]["deps"], [a])
        self.assertEqual(delta["items"][0]["rev"], 3)

    def test_deletion_timer_and_worker(self):
        key = self.save()
        self.call("timer", item=key, mode="Countdown", minutes=1)
        running = self.call()
        workspace.tick(time.time() + 65)
        delta = self.compare(running)
        self.assertEqual(len(delta["sessions"]), 1)
        self.assertIsNotNone(delta["sessions"][0]["end"])
        finished = self.call()
        self.save(id=key, rev=1, archived=True)
        self.call("delete", id=key, rev=2)
        delta = self.compare(finished)
        self.assertEqual(delta["removedItems"], [key])
        self.assertIsNone(delta["sessions"][0]["item"])
        self.assertEqual(delta["items"], [])

    def test_project_and_date_window(self):
        project = self.save("project")
        self.save(
            "event",
            project=project,
            start="2027-01-01",
            due="2027-01-03",
            meta=dict(span="All day", repeat="weekly", repeatCount=4),
        )
        self.save(project=project, due="2027-01-10")
        before = self.call()
        dates = {"from": "2027-01-09", "to": "2027-01-24"}
        delta = self.compare(before, **dates)
        self.assertEqual(len(delta["occurrences"]), 4)
        self.assertFalse(delta["items"])
        self.save("project", id=project, rev=1, archived=True)
        self.assertEqual(self.compare(before, **dates)["occurrences"], [])

    def test_task_blocks_and_independent_calendar_boundaries(self):
        first = self.call()
        spans = self.save(start="2027-03-08T16:00", due="2027-03-11T10:30")
        start_only = self.save(start="2027-03-08T17:00")
        due_only = self.save(due="2027-03-11T14:00")
        block = self.save(start="2027-03-08T03:30", due="2027-03-08T07:30")
        dates = {"from": "2027-03-08", "to": "2027-03-09"}
        one = self.compare(first, **dates)["occurrences"]
        self.assertEqual(
            [(o["id"], o["marker"]) for o in one],
            [(block, "block"), (spans, "start"), (start_only, "start")],
        )
        self.assertEqual(one[0]["end"] - one[0]["at"], 4 * 3600)
        two = self.compare(first, **{"from": "2027-03-11", "to": "2027-03-12"})[
            "occurrences"
        ]
        self.assertEqual(
            [(o["id"], o["marker"]) for o in two], [(spans, "due"), (due_only, "due")]
        )
        self.assertEqual(
            self.compare(first, **{"from": "2027-03-09", "to": "2027-03-10"})[
                "occurrences"
            ],
            [],
        )
        with store.database() as db:
            self.assertEqual(
                db.execute(
                    "SELECT COUNT(*) FROM schedules WHERE item=?", (start_only,)
                ).fetchone()[0],
                0,
            )

    def test_scope_and_restart(self):
        self.save("note", body="Private to first workspace")
        one = self.call()
        other = self.call(
            "space", name="Other", zone="UTC", hours="09:00–17:00", new=True
        )["id"]
        self.call("save", space=other, item=dict(title="Other item", kind="task"))
        other_data = self.call(space=other, cursor=one["cursor"])
        self.assertFalse(other_data["incremental"])
        self.assertEqual([x["title"] for x in other_data["items"]], ["Other item"])
        self.assertEqual(self.compare(one)["items"], [])
        with patch.object(workspace_sync, "EPOCH", "restart"):
            self.assertFalse(self.call(cursor=one["cursor"])["incremental"])
        for cursor in ({}, 123, one["cursor"] + "9999999", one["cursor"] + "1" * 5000):
            self.assertFalse(self.call(cursor=cursor)["incremental"])

    def test_expired_cursor_gets_full_snapshot(self):
        key = self.save()
        old = self.call()
        with store.database() as db:
            db.executemany(
                "INSERT INTO sync_log(space,family,entity) VALUES(1,'item',?)",
                [(key,)] * 8400,
            )
            self.assertLess(
                db.execute("SELECT count(*) FROM sync_log").fetchone()[0], 8320
            )
        refreshed = self.call(cursor=old["cursor"])
        self.assertFalse(refreshed["incremental"])
        self.assertEqual(old["items"], refreshed["items"])

    def test_recurring_task_and_project_copy(self):
        project = self.save("project")
        a = self.save(project=project, status="Done")
        b = self.save(
            project=project,
            parent=a,
            deps=[a],
            due=time.time() + 86400,
            meta={"repeat": "weekly"},
        )
        old = self.call()
        self.save(id=b, rev=1, status="Done")
        self.assertEqual(len(self.compare(old)["items"]), 2)
        old = self.call()
        new = self.call("duplicate", id=project)["id"]
        self.assertIn(new, {x["id"] for x in self.compare(old)["items"]})
