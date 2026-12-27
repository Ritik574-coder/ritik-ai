"""Verify timer and workflow execution without a browser or external credentials."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import store
import workspace


class WorkerRestart(unittest.TestCase):
    def test_worker_recovers_and_deduplicates(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(store, "ROOT", Path(tmp)),
        ):
            deadline = time.time() - 90

            def add(**item):
                return workspace.command(dict(op="save", item=item))["id"]

            add(title="Missed work", kind="task", due=deadline)
            add(
                title="Once a day",
                kind="rule",
                start=deadline,
                status="Enabled",
                meta={
                    "repeat": "daily",
                    "action": "Write report",
                    "trigger": "Scheduled",
                },
            )
            env = {k: v for k, v in os.environ.items() if not k.startswith("STUDIO_")}
            env.update(STUDIO_HOME=tmp, STUDIO_DISCOVERY="0")
            for cycle in range(2):
                add(title=f"Marker {cycle}", kind="task", due=deadline)
                workers = []
                try:
                    for _ in range(2):
                        workers.append(
                            subprocess.Popen(
                                [
                                    sys.executable,
                                    "-B",
                                    str(
                                        Path(__file__).resolve().parents[1]
                                        / "studio.py"
                                    ),
                                    "--worker",
                                ],
                                env=env,
                                stdout=subprocess.DEVNULL,
                            )
                        )
                    until = time.monotonic() + 20
                    while time.monotonic() < until:
                        data = workspace.command(dict(op="read"))
                        if len(data["notices"]) == cycle + 2:
                            break
                        time.sleep(0.1)
                    self.assertTrue(all(p.poll() is None for p in workers))
                    self.assertEqual(len(data["notices"]), cycle + 2)
                    self.assertEqual(len(data["runs"]), 1)
                    self.assertEqual(
                        len([x for x in data["items"] if x["kind"] == "note"]), 1
                    )
                finally:
                    for proc in workers:
                        proc.terminate()
                        proc.wait(timeout=5)
