"""Linux real-time recovery drill. Uses only a disposable workspace and test media."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base))
import maintenance
import store
import workspace


def check_database(folder, expected_count, media):
    with closing(
        sqlite3.connect((folder / "studio.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT count(*) FROM items").fetchone()[0] == expected_count
        assert db.execute("SELECT file FROM assets").fetchone() == (media,)
        assert maintenance.digest(folder / media) == media.split(".")[0]
        rows = db.execute("SELECT token, created FROM notices").fetchall()
        assert len(rows) == len(dict(rows))
        return dict(rows)


def observe(folder, seconds):
    if not 90 <= seconds <= 7200:
        raise ValueError("Use a duration from 90 seconds to two hours.")
    env = {k: v for k, v in os.environ.items() if not k.startswith("STUDIO_")}
    env.update(STUDIO_HOME=str(store.ROOT), STUDIO_DISCOVERY="0")
    workspace.command(
        dict(
            op="batch",
            items=[dict(kind="task", title=f"Backlog {n}") for n in range(500)],
        )
    )
    media = store.put(b"synthetic bytes " * 262144, "mp4")
    with store.database() as db:
        db.execute(
            "INSERT INTO assets VALUES(?,?,?,?,?)",
            (media, time.time(), "Fixture", None, "Video export"),
        )
    start = time.monotonic()
    origin = time.time()
    offsets = sorted({0, 8, seconds // 2 + 1, *range(19, seconds - 22, 21)})
    records = [
        dict(kind="task", title=f"Due {n}", due=origin + offset)
        if n % 2 == 0
        else dict(
            kind="event",
            title=f"Event {n}",
            start=origin + offset,
            due=origin + offset + 3600,
            meta={"repeat": "daily", "repeatCount": 1},
        )
        for n, offset in enumerate(offsets)
    ]
    ids = workspace.command(dict(op="batch", items=records))["ids"]
    expected = dict(zip(ids, [origin + x for x in offsets], strict=True))
    inserts = 0
    samples = []
    peak = 0
    worker = None
    initial_size = (store.ROOT / "studio.db").stat().st_size
    baseline = os.times()
    launched = 0
    next_insert = 0

    def stop():
        worker.terminate()
        output, _ = worker.communicate(timeout=8)
        if output:
            raise RuntimeError("Unexpected worker diagnostics")

    try:
        while (elapsed := time.monotonic() - start) < seconds:
            if worker is not None:
                if worker.poll() is not None:
                    raise RuntimeError("Worker stopped unexpectedly")
                usage = (Path("/proc") / str(worker.pid) / "status").read_text()
                peak = max(peak, int(usage.split("VmHWM:")[1].split()[0]))
                if launched == 1 and elapsed >= seconds // 2:
                    stop()
                    worker = None
            if worker is None and (not launched or elapsed >= seconds // 2 + 6):
                worker = subprocess.Popen(
                    [sys.executable, "-B", str(base / "studio.py"), "--worker"],
                    cwd=base,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                )
                launched += 1
            if elapsed >= next_insert:
                workspace.command(
                    dict(
                        op="save",
                        item=dict(
                            kind="note",
                            title=f"Observation {inserts}",
                            body="Synthetic recovery exercise",
                        ),
                    )
                )
                inserts += 1
                next_insert += 2
            if (
                len(samples) < 4
                and elapsed >= seconds * (0.15, 0.4, 0.6, 0.9)[len(samples)]
            ):
                checkpoint = folder / f"copy-{len(samples)}"
                restored = folder / f"restore-{len(samples)}"
                then = time.monotonic()
                files = maintenance.backup(checkpoint)
                assert len(files) == 2
                assert maintenance.restore(checkpoint, restored) == files
                count = 500 + len(ids) + inserts
                rows = check_database(restored, count, media)
                assert rows == check_database(checkpoint, count, media)
                samples.append(
                    dict(
                        elapsed=round(elapsed, 2),
                        records=count,
                        notices=len(rows),
                        copy_and_verify_seconds=round(time.monotonic() - then, 3),
                    )
                )
            time.sleep(0.25)
    finally:
        if worker is not None:
            stop()
    measured = os.times()
    rows = check_database(store.ROOT, 500 + len(ids) + inserts, media)
    delivered = {int(token.split("@")[0]): t for token, t in rows.items()}
    assert len(rows) == len(delivered) and delivered.keys() == expected.keys()
    lag = [round(delivered[k] - v, 3) for k, v in expected.items()]
    assert min(lag) >= 0 and max(lag) < 30 and len(samples) == 4 and launched == 2
    return dict(
        duration_seconds=round(time.monotonic() - start, 2),
        worker_launches=launched,
        worker_gap_seconds=6,
        unique_reminders=len(rows),
        delivery_lag_seconds=lag,
        initial_tasks=500,
        additional_writes=inserts,
        initial_db_bytes=initial_size,
        final_db_bytes=(store.ROOT / "studio.db").stat().st_size,
        worker_peak_sampled_kib=peak,
        worker_cpu_seconds=round(
            measured.children_user
            + measured.children_system
            - baseline.children_user
            - baseline.children_system,
            3,
        ),
        synthetic_media_bytes=(store.ROOT / media).stat().st_size,
        recovery_checks=samples,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=240)
    args = parser.parse_args()
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.object(store, "ROOT", Path(tmp) / "workspace"),
    ):
        print(json.dumps(observe(Path(tmp), args.seconds), indent=2))
