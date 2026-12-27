"""Launch the real shell command with a temporary browser shim and private state."""

import os
import re
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as folder:
    path = Path(folder)
    shim = path / "test-browser"
    shim.write_text(
        '#!/bin/sh\ncase "$1" in http://127.0.0.1:*/#*) touch "$STUDIO_HOME/opened";; *) exit 1;; esac\n'
    )
    shim.chmod(0o700)
    environment = {k: v for k, v in os.environ.items() if not k.startswith("STUDIO_")}
    environment.update(
        RITIK_WINDOW="browser", BROWSER=str(shim) + " %s", STUDIO_HOME=folder
    )
    app = subprocess.Popen(
        [str(root / "Start Voice Studio.sh")],
        cwd=path,
        env=environment,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        address = app.stdout.readline().split()[-1]
        assert re.fullmatch(r"http://127\.0\.0\.1:\d+/", address)
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            address, timeout=4
        ) as page:
            assert b"Ritik AI" in page.read()
        for _ in range(60):
            if (path / "opened").exists():
                break
            time.sleep(0.1)
        assert (path / "opened").exists()
        (path / "opened").unlink()
        second = subprocess.run(
            [str(root / "Start Voice Studio.sh")],
            cwd=path,
            env=environment,
            timeout=20,
            capture_output=True,
            text=True,
            check=True,
        )
        assert second.stdout.strip().split()[-1] == address and "#" not in second.stdout
        for _ in range(60):
            if (path / "opened").exists():
                break
            time.sleep(0.1)
        assert (path / "opened").exists() and app.poll() is None
        print(
            "PASS second launcher reuses the same local server and keeps the capability out of stdout"
        )
        print(
            "PASS shell startup, loopback document and browser handoff to a test shim"
        )
    finally:
        app.terminate()
        app.wait(timeout=5)
