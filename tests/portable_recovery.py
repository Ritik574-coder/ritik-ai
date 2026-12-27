"""Offline encrypted recovery with disposable GnuPG homes, no user's keys."""

import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import maintenance
import store
import vault

with tempfile.TemporaryDirectory() as work:
    folder = Path(work)
    store.ROOT = folder / "test-data"
    media = store.put(b"synthetic-media-" * 1048576, "mp4")
    store.query("save", dict(id="library", rev=0, data={"items": [{"file": media}]}))
    expected = maintenance.backup(folder / "source")
    password = secrets.token_urlsafe(48).encode()
    start = time.monotonic()
    for step in ["sender", "receiver"]:
        home = folder / step
        home.mkdir(mode=0o700)
        try:
            with patch.dict(os.environ, GNUPGHOME=str(home)):
                if step == "sender":
                    assert vault.seal(
                        folder / "source", folder / "archive.gpg", password
                    ) == len(expected)
                else:
                    assert vault.unseal(
                        folder / "archive.gpg", folder / "opened", password
                    ) == len(expected)
        finally:
            subprocess.run(
                ["gpgconf", "--homedir", str(home), "--kill", "gpg-agent"], check=True
            )
    assert maintenance.validate(folder / "opened") == expected
    assert maintenance.restore(folder / "opened", folder / "restored") == expected
    assert maintenance.digest(folder / "restored" / media) == media.split(".")[0]
    print(
        json.dumps(
            {
                "temporary_gnupg_homes": 2,
                "hosts": 1,
                "synthetic_media_bytes": (folder / "restored" / media).stat().st_size,
                "files_matched": len(expected),
                "elapsed_seconds": round(time.monotonic() - start, 3),
            },
            indent=2,
        )
    )
