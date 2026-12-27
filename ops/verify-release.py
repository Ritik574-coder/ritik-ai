"""Validate and exercise a local source release in disposable storage."""

from pathlib import Path
import argparse
import os
import subprocess
import sys
import tarfile
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument("archive", type=Path)
parser.add_argument(
    "--runtime", type=Path, help="Verified private Linux runtime archive"
)
parser.add_argument(
    "--browser",
    action="store_true",
    help="Run Chrome with locally installed QA modules",
)
args = parser.parse_args()
with tempfile.TemporaryDirectory() as tmp:
    app = Path(tmp) / "app"
    app.mkdir()
    with tarfile.open(args.archive) as package:
        for entry in package:
            parts = Path(entry.name).parts
            if (
                not entry.isfile()
                and not entry.isdir()
                or set(parts)
                & {
                    ".studio",
                    ".runtime",
                    ".env",
                    "backups",
                    "node_modules",
                    ".git",
                    ".codex",
                    ".aws",
                    "__pycache__",
                }
                or entry.name.endswith((".db", ".pyc", ".pem", ".key", ".gpg"))
            ):
                raise ValueError("Unexpected source archive member")
        package.extractall(app, filter="data")
    if args.runtime:
        with tarfile.open(args.runtime) as runtime:
            for entry in runtime:
                if not entry.name.startswith(".runtime/") or not (
                    entry.isfile() or entry.isdir()
                ):
                    raise ValueError("Unexpected runtime member")
            runtime.extractall(app, filter="data")
    env = {
        k: v for k, v in os.environ.items() if not k.startswith(("STUDIO_", "PYTHON"))
    }
    env.update(
        STUDIO_HOME=str(Path(tmp) / "data"),
        PYTHONPATH=str(app / ".runtime/imaging"),
        STUDIO_DISCOVERY="0",
    )

    def run(*argv):
        subprocess.run(argv, check=True, env=env, cwd=app, timeout=420)

    for _ in range(2):
        run(sys.executable, "-B", "studio.py", "--migrate")
    recovery = str(Path(tmp) / "checkpoint")
    run(sys.executable, "-B", "maintenance.py", "backup", recovery)
    run(sys.executable, "-B", "ops/recovery-drill.py", recovery)
    run(sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests")
    run(sys.executable, "-B", "tests/launcher.py")
    run("node", "tests/test_sound.mjs")
    if args.browser:
        screenshots = Path(tmp) / "screenshots"
        screenshots.mkdir()
        env["SCREENSHOTS"] = str(screenshots) + "/"
        if not env.get("NODE_PATH"):
            env["NODE_PATH"] = str(
                Path(__file__).resolve().parents[1] / "tests" / "node_modules"
            )
        for script in (
            "workspace-ui.cjs",
            "schedule-ui.cjs",
            "chat-ui.cjs",
            "file-flows.cjs",
            "media-ui.cjs",
            "ui.cjs",
        ):
            run("node", "tests/" + script)
    print(
        "PASS clean source extraction, storage isolation, migrations and local regressions"
    )
