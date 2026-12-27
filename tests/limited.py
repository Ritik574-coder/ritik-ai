"""Run all browser flows in an existing Linux cgroup with a verified memory cap."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

base = Path(__file__).resolve().parents[1]
group = next(
    x.split("::", 1)[1]
    for x in Path("/proc/self/cgroup").read_text().splitlines()
    if x.startswith("0::")
)
folder = Path("/sys/fs/cgroup") / group.lstrip("/")


def read(key):
    return (folder / key).read_text().strip()


limit = int(read("memory.max"))
assert 0 < limit <= 3 * 1024**3 and read("memory.swap.max") == "0"
results = {
    "limit_bytes": limit,
    "swap_limit": 0,
    "cpu_quota": read("cpu.max"),
    "suites": [],
}
with tempfile.TemporaryDirectory() as tmp:
    env = {k: v for k, v in os.environ.items() if not k.startswith("STUDIO_")}
    env.update(
        STUDIO_HOME=tmp,
        STUDIO_DISCOVERY="0",
        SCREENSHOTS=tmp + "/",
        PYTHONPATH=str(base / ".runtime/imaging"),
    )
    for file in [
        "workspace-ui.cjs",
        "schedule-ui.cjs",
        "chat-ui.cjs",
        "file-flows.cjs",
        "media-ui.cjs",
        "ui.cjs",
    ]:
        start = time.monotonic()
        subprocess.run(
            ["node", str(base / "tests" / file)],
            cwd=base,
            env=env,
            timeout=420,
            stdout=sys.stderr,
            check=True,
        )
        results["suites"].append(
            dict(script=file, elapsed_s=round(time.monotonic() - start, 2))
        )
    results.update(
        peak_bytes=int(read("memory.peak")),
        events=dict(
            (a, int(b))
            for a, b in (x.split() for x in read("memory.events").splitlines())
        ),
    )
    assert results["events"]["oom_kill"] == 0
    print(json.dumps(results, indent=2))
