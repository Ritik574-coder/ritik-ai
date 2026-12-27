"""Optional owner-unlocked configuration bundle. Secrets never become environment values."""

import argparse
import getpass
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

from vault import cipher

NAMES = (
    "STUDIO_PASSWORD_FILE",
    "STUDIO_GOOGLE_CLIENT_FILE",
    "STUDIO_N8N_URL_FILE",
    "STUDIO_INBOUND_TOKEN_FILE",
)
_loaded = {}


def configured(name):
    return name in _loaded or bool(os.getenv(name))


def read_private(path, limit):
    # Reject symlinks and avoid waiting if a path points at a pipe.
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as stream:
        info = os.fstat(stream.fileno())
        if (
            info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or not stat.S_ISREG(info.st_mode)
            or info.st_size > limit
        ):
            raise ValueError("Owner-only, bounded regular file required.")
        data = stream.read(limit + 1)
        if not data or len(data) > limit:
            raise ValueError("Invalid configuration size.")
        return data


def read(name):
    if name not in NAMES:
        raise ValueError("Unknown setting.")
    if name in _loaded:
        return _loaded[name]
    return read_private(os.environ[name], 65536)


def create(destination, password):
    values = {
        k: read_private(os.environ[k], 65536).decode("utf-8")
        for k in NAMES
        if os.getenv(k)
    }
    if not values:
        raise ValueError("Set private file paths before sealing.")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError
    data = json.dumps(values, ensure_ascii=False).encode()
    if len(data) > 300000:
        raise ValueError("Settings too large.")
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        encrypted = Path(tmp) / "settings.gpg"
        with encrypted.open("xb") as dest:
            encrypted.chmod(0o600)
            with cipher(password, destination=dest) as source:
                source.write(data)
            dest.flush()
            os.fsync(dest.fileno())
        os.link(encrypted, destination)
    return len(values)


def unlock(path, password):
    if any(os.getenv(k) for k in NAMES):
        raise ValueError(
            "Unset plaintext file paths when using a sealed configuration."
        )
    packed = read_private(path, 400000)
    with tempfile.TemporaryFile() as source:
        source.write(packed)
        source.seek(0)
        with cipher(password, source=source) as plain:
            raw = plain.read(300001)
            if len(raw) > 300000:
                raise ValueError("Settings too large.")
    data = json.loads(raw)
    if (
        not isinstance(data, dict)
        or not data
        or any(
            k not in NAMES
            or not isinstance(v, str)
            or not 1 <= len(v.encode()) <= 65536
            for k, v in data.items()
        )
    ):
        raise ValueError("Invalid configuration bundle.")
    _loaded.clear()
    _loaded.update({k: v.encode() for k, v in data.items()})


def start():
    path = os.getenv("STUDIO_CONFIG_ARCHIVE")
    if not path:
        return
    if not sys.stdin.isatty():
        raise SystemExit(
            "Start Studio from a private terminal to unlock its configuration."
        )
    try:
        unlock(Path(path), getpass.getpass("Local configuration passphrase: ").encode())
    except (ValueError, OSError, KeyError):
        raise SystemExit(
            "Cannot unlock Studio. Check the archive, owner permissions and passphrase. Unset individual secret file paths."
        ) from None


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    config = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("Use an interactive terminal.")
    pw = getpass.getpass("New configuration passphrase: ").encode()
    if pw != getpass.getpass("Repeat passphrase: ").encode():
        parser.error("Passphrases differ.")
    try:
        count = create(config.destination, pw)
    except (ValueError, OSError):
        parser.error(
            "Could not seal configuration. Check source permissions, a fresh destination, GnuPG and a passphrase of 16 or more characters."
        )
    print("Sealed", count, "settings. Original files were left in place.")
