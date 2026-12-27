"""Compare two disposable source and Debian builds under distinct umasks and time zones."""

import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

root = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(work, archive, mask):
    env = dict(os.environ, TZ="UTC" if mask == 0o077 else "Asia/Kolkata")
    with tarfile.open(archive) as tar:
        tar.extractall(work, filter="data")
    for script in ("ops/build-deb.sh", "ops/package.sh"):
        subprocess.run(
            ["sh", script],
            cwd=work,
            env=env,
            umask=mask,
            check=True,
            stdout=subprocess.DEVNULL,
        )
    (package,) = (work / "releases").glob("*.deb")
    (source,) = (work / "backups").glob("*.tar.gz")
    # Check actual archive permissions, unaffected by the umask used to extract it.
    with subprocess.Popen(
        ["dpkg-deb", "--fsys-tarfile", package], stdout=subprocess.PIPE
    ) as result:
        with tarfile.open(fileobj=result.stdout, mode="r|") as entries:
            paths = set()
            for entry in entries:
                name = str(Path(entry.name))
                paths.add(name)
                assert entry.uid == entry.gid == 0, name
                assert entry.isfile() or entry.isdir(), name
                expected = (
                    0o755 if entry.isdir() or name == "usr/bin/ritik-ai" else 0o644
                )
                assert entry.mode == expected, (name, oct(entry.mode))
            assert {
                "usr/bin/ritik-ai",
                "usr/lib/ritik-ai/ops/recovery-drill.py",
                "usr/share/applications/ritik-ai.desktop",
            } <= paths
        assert result.wait() == 0
    assert source.stat().st_mode & 0o077 == 0
    return digest(package), digest(source)


if __name__ == "__main__":
    import sys

    archive = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        first = build(Path(tmp) / "public", archive, 0o022)
        second = build(Path(tmp) / "private", archive, 0o077)
        assert first == second, "Installers differ across build environments"
        assert first[1] == digest(archive), "Repacked source differs from input"
        print(
            "PASS public and private umasks, package permissions, two time zones, identical source and Debian builds"
        )
        built = root / "releases" / "ritik-ai_1.2.0-1_all.deb"
    if built.exists():
        assert first[0] == digest(built), "Debian package differs from release"
        print("PASS matches the desktop package in releases")
    print("deb", first[0])
    print("source", first[1])
