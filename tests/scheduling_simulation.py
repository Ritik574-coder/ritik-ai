"""Simulate recurring local work across leap dates, DST and worker re-entry."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys, tempfile, time, resource

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import store, workspace


def run():
    start = datetime(2027, 1, 1, tzinfo=timezone.utc)
    days = 430
    clock = time.monotonic()
    with tempfile.TemporaryDirectory() as folder:
        store.ROOT = Path(folder)
        for zone in ("Asia/Kolkata", "America/New_York"):
            sid = workspace.command(
                dict(op="space", new=True, name=zone, zone=zone, hours="09:00–18:00")
            )["id"]
            items = [
                dict(
                    title="Daily time block",
                    kind="event",
                    start="2027-01-01T09:00",
                    due="2027-01-01T10:00",
                    meta=dict(repeat="daily", lead=10),
                ),
                dict(
                    title="Weekly summary",
                    kind="rule",
                    start="2027-01-01T12:00",
                    status="Enabled",
                    meta=dict(
                        trigger="Scheduled", action="Write report", repeat="weekly"
                    ),
                ),
                dict(
                    title="Monthly close",
                    kind="event",
                    start="2027-01-31T17:00",
                    due="2027-01-31T17:30",
                    meta=dict(repeat="monthly"),
                ),
            ]
            workspace.command(dict(op="batch", space=sid, items=items))
        for i in range(days):
            now = (start + timedelta(days=i, hours=23)).timestamp()
            workspace.tick(now)
            workspace.tick(now)
        with store.database() as db:
            count = lambda sql: db.execute(sql).fetchone()[0]
            months = sum((start + timedelta(days=i + 1)).day == 1 for i in range(days))
            notices = count("SELECT count(*) FROM notices")
            summaries = count("SELECT count(*) FROM items WHERE kind='note'")
            executions = count("SELECT count(*) FROM executions WHERE status='Success'")
            assert notices == 2 * (days + months), (notices, months)
            assert summaries == executions == 2 * ((days + 6) // 7)
            assert count("SELECT count(DISTINCT token) FROM notices") == notices
            assert count("SELECT count(*) FROM schedules WHERE next IS NOT NULL") == 2
            assert count("SELECT count(*) FROM event_jobs WHERE next IS NOT NULL") == 4
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            return dict(
                simulated_days=days,
                spaces=2,
                ticks=days * 2,
                unique_inbox_entries=notices,
                successful_weekly_reports=executions,
                integrity="ok",
                elapsed_s=round(time.monotonic() - clock, 2),
                peak_process_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
