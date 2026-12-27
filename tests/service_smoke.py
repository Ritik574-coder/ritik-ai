"""Explicit Ubuntu user-manager integration drill. No unit files installed."""

import configparser
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import store, workspace


def command(*args):
    return subprocess.run(
        args, capture_output=True, text=True, timeout=12, check=True
    ).stdout.strip()


def drill():
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.optionxform = str
    cfg.read(ROOT / "ops/studio-worker.service")
    settings = cfg["Service"]
    name = "studio-qa-" + uuid.uuid4().hex[:16] + ".service"
    private = ROOT / "backups"
    private.mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=private) as temp:
        store.ROOT = Path(temp)
        workspace.command(
            dict(
                op="save",
                item=dict(
                    kind="rule",
                    title="One report",
                    status="Enabled",
                    start=time.time() - 120,
                    meta={"trigger": "Scheduled", "action": "Write report"},
                ),
            )
        )

        def control(*args):
            return command("systemctl", "--user", *args, name)

        def wait_for(count):
            end = time.monotonic() + 50
            while time.monotonic() < end:
                snapshot = workspace.command(dict(op="read"))
                if len(snapshot["notices"]) == count and len(snapshot["runs"]) == 1:
                    return snapshot
                time.sleep(0.5)
            raise RuntimeError("Worker did not process the expected fixtures.")

        def marker():
            workspace.command(
                dict(
                    op="save",
                    item=dict(
                        kind="task", title="Missed deadline", due=time.time() - 60
                    ),
                )
            )

        marker()
        args = [
            "systemd-run",
            "--user",
            "--quiet",
            "--collect",
            "--unit=" + name,
            "--working-directory=" + str(ROOT),
            "--setenv=STUDIO_HOME=" + temp,
            "--setenv=STUDIO_DISCOVERY=0",
            "--property=RuntimeMaxSec=120",
            "--property=StartLimitIntervalSec=600",
            "--property=StartLimitBurst=2",
        ]
        for key, value in settings.items():
            if key in {"ExecStart", "WorkingDirectory", "EnvironmentFile"}:
                continue
            args.append(
                "--property=" + key + "=" + (temp if key == "ReadWritePaths" else value)
            )
        args.extend(settings["ExecStart"].split())
        command(*args)
        try:
            wait_for(1)
            original = control("show", "-p", "MainPID", "--value")
            assert int(original) > 1
            # Terminate only the synthetic unit started by this invocation.
            control("kill", "--signal=SIGKILL", "--kill-whom=main")
            marker()
            result = wait_for(2)
            second = control("show", "-p", "MainPID", "--value")
            assert original != second and int(second) > 1
            assert int(control("show", "-p", "NRestarts", "--value")) == 1
            assert len([x for x in result["items"] if x["kind"] == "note"]) == 1
            print(
                json.dumps(
                    dict(
                        manager="systemd --user",
                        restarts=1,
                        scheduled_reports=1,
                        distinct_notices=len(result["notices"]),
                        external_discovery=False,
                    ),
                    indent=2,
                )
            )
        finally:
            subprocess.run(
                ["systemctl", "--user", "stop", name], capture_output=True, timeout=15
            )


if __name__ == "__main__":
    drill()
