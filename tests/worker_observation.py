"""Linux real-clock worker check, with no network or account configuration."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base))
import store, workspace


def observe(seconds):
    if not 60 <= seconds <= 604800:
        raise ValueError("Set a duration of one minute to seven days")
    with tempfile.TemporaryDirectory() as temp:
        store.ROOT = Path(temp)
        env = {k: v for k, v in os.environ.items() if not k.startswith("STUDIO_")}
        env.update(STUDIO_HOME=temp, STUDIO_DISCOVERY="0")
        origin = time.time()
        deadlines = [origin + x for x in (0, 7, 23, 38)]
        deadlines.extend(origin + x for x in range(68, min(seconds - 20, 2400), 30))
        workspace.command(
            dict(
                op="batch",
                items=[
                    dict(title="Worker observation", kind="task", due=t)
                    if i % 2 == 0
                    else dict(
                        title="Calendar observation",
                        kind="event",
                        start=t,
                        due=t + 3600,
                        meta=dict(repeat="daily", repeatCount=1),
                    )
                    for i, t in enumerate(deadlines)
                ],
            )
        )
        worker = subprocess.Popen(
            [sys.executable, "-B", str(base / "studio.py"), "--worker"],
            env=env,
            cwd=base,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

        def counters():
            path = Path("/proc") / str(worker.pid)
            stats = (path / "stat").read_text().split()
            ticks = int(stats[13]) + int(stats[14])
            high = next(
                line
                for line in (path / "status").read_text().splitlines()
                if line.startswith("VmHWM:")
            )
            return ticks / os.sysconf("SC_CLK_TCK"), int(high.split()[1])

        def size():
            return (store.ROOT / "studio.db").stat().st_size

        try:
            until = time.monotonic() + 20
            while not workspace.command({"op": "read"})["notices"]:
                if worker.poll() is not None or time.monotonic() >= until:
                    raise RuntimeError("Worker failed to start")
                time.sleep(0.1)
            start = time.monotonic()
            before, initial_rss = counters()
            initial_bytes = size()
            try:
                worker.wait(timeout=seconds)
                raise RuntimeError("Worker exited during observation")
            except subprocess.TimeoutExpired:
                pass
            elapsed = time.monotonic() - start
            after, peak = counters()
            with store.database() as db:
                notices = db.execute(
                    "SELECT created,token FROM notices ORDER BY created,id"
                ).fetchall()
                assert (
                    len(notices)
                    == len(set(r["token"] for r in notices))
                    == len(deadlines)
                )
                assert not db.execute(
                    "SELECT 1 FROM schedules WHERE next IS NOT NULL UNION ALL SELECT 1 FROM event_jobs WHERE next IS NOT NULL"
                ).fetchone()
                assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
                assert not db.execute("PRAGMA foreign_key_check").fetchall()
            lag = [
                round(row["created"] - due, 3) for row, due in zip(notices, deadlines)
            ]
            assert min(lag) >= 0 and max(lag) < 30
            result = dict(
                elapsed_seconds=round(elapsed, 3),
                cpu_seconds=round(after - before, 3),
                cpu_percent_one_core=round((after - before) * 100 / elapsed, 4),
                initial_high_water_kib=initial_rss,
                peak_rss_kib=peak,
                initial_db_bytes=initial_bytes,
                final_db_bytes=size(),
                delivery_lag_seconds=lag,
                unique_reminders=len(notices),
                finite_series=len(deadlines) // 2,
                discovery_enabled=False,
            )
        finally:
            if worker.poll() is None:
                worker.terminate()
            out, _ = worker.communicate(timeout=8)
        if out:
            raise RuntimeError("Worker produced unexpected diagnostics.")
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=75)
    print(json.dumps(observe(parser.parse_args().seconds), indent=2))
