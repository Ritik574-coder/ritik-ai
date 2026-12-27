"""Private, verified local recovery directories. Refuse overwrites and symlinks."""

import argparse
import ctypes
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path

import store


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _sync_directory(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def staged_directory(dest):
    """Publish a complete directory in one Linux rename. Never replace a rival."""
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Choose a fresh destination.")
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".ritik-recovery-", dir=dest.parent) as tmp:
        ready = Path(tmp) / "ready"
        ready.mkdir(mode=0o700)
        yield ready
        for path in ready.iterdir():
            with path.open("rb") as stream:
                os.fsync(stream.fileno())
        _sync_directory(ready)
        # pathlib.rename can silently replace an empty directory made during the copy.
        rename = ctypes.CDLL(None, use_errno=True).renameat2
        rename.argtypes = [
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_uint,
        ]
        rename.restype = ctypes.c_int
        at_fdcwd, no_replace = -100, 1
        if rename(
            at_fdcwd, os.fsencode(ready), at_fdcwd, os.fsencode(dest), no_replace
        ):
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err), dest)
        _sync_directory(dest.parent)


def _manifest(pairs):
    files = dict(pairs)
    if len(files) != len(pairs):
        raise ValueError("Repeated backup entry.")
    return files


def _check_references(db, files):
    """Inspect structural media links, ignoring scripts, notes and free text."""
    tables = {
        row[0]
        for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if not {"docs", "snapshots", "usage"} <= tables:
        raise ValueError("Not a Studio project database.")

    def require(name):
        store.asset(name)
        if name not in files:
            raise ValueError(f"Backup missing referenced media: {name}")

    if "assets" in tables:
        for (name,) in db.execute("SELECT file FROM assets"):
            require(name)
    if "metadata" in tables:
        for key, image in db.execute(
            "SELECT key,value FROM metadata WHERE key LIKE 'cover:%'"
        ):
            require(key[6:])
            require(image)
    if "renders" in tables:
        for (name,) in db.execute("SELECT file FROM renders WHERE state='Ready'"):
            require(name)
    # The original pre-workspace format had no planning or render tables.
    queries = [
        ("docs", "SELECT data FROM docs"),
        ("snapshots", "SELECT data FROM snapshots"),
        ("items", "SELECT meta FROM items"),
        ("render_presets", "SELECT config FROM render_presets"),
        ("renders", "SELECT config FROM renders WHERE state IN ('Queued','Rendering')"),
    ]
    fields = {
        "file",
        "original",
        "bed",
        "lastTake",
        "answerFile",
        "sttFile",
        "introFile",
        "outroFile",
        "dialogue",
        "narration",
        "videoFile",
        "images",
        "scenes",
        "audio",
    }
    for table, query in queries:
        if table not in tables:
            continue
        for (raw,) in db.execute(query):
            if not raw:
                continue
            pending = [("", json.loads(raw))]
            while pending:
                field, value = pending.pop()
                if isinstance(value, dict):
                    pending.extend(value.items())
                elif isinstance(value, list):
                    pending.extend((field, child) for child in value)
                elif (
                    field in fields
                    and isinstance(value, str)
                    and re.fullmatch(r"[a-f0-9]{64}\.(?:wav|mp3|flac|mp4|jpg)", value)
                ):
                    require(value)


def validate(folder):
    if folder.is_symlink():
        raise ValueError("Use a local directory")
    manifest = folder / "manifest.json"
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError("Expected a backup manifest.")
    files = json.loads(manifest.read_text(), object_pairs_hook=_manifest)
    if not isinstance(files, dict) or "studio.db" not in files:
        raise ValueError("Database missing")
    if any(
        (folder / ("studio.db" + suffix)).exists()
        for suffix in ("-wal", "-shm", "-journal")
    ):
        raise ValueError("Check a standalone backup, not a live database.")
    for name, expected in files.items():
        if name != "studio.db":
            store.asset(name)
        path = folder / name
        if path.is_symlink() or not path.is_file() or digest(path) != expected:
            raise ValueError("Backup verification failed")
        if name != "studio.db" and path.stem != expected:
            raise ValueError("Media hash mismatch")
    with closing(
        sqlite3.connect(
            (folder / "studio.db").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
        )
    ) as db:
        if (
            db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
            or db.execute("PRAGMA foreign_key_check").fetchall()
        ):
            raise ValueError("Database integrity check failed")
        _check_references(db, files)
    return files


def backup(dest):
    database = store.ROOT / "studio.db"
    if database.is_symlink() or not database.is_file():
        raise ValueError("No local studio database")
    with staged_directory(dest) as stage:
        with (
            closing(
                sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
            ) as src,
            closing(sqlite3.connect(stage / "studio.db")) as copy,
        ):
            src.backup(copy)
        for p in store.ROOT.iterdir():
            if p.suffix[1:] in store.TYPES:
                if p.is_symlink() or not p.is_file():
                    raise ValueError("Expected a local media file.")
                store.asset(p.name)
                shutil.copyfile(p, stage / p.name)
        files = {p.name: digest(p) for p in stage.iterdir()}
        (stage / "manifest.json").write_text(json.dumps(files, indent=2))
        return validate(stage)


def restore(source, dest):
    files = validate(source)
    with staged_directory(dest) as stage:
        for name, expected in files.items():
            shutil.copyfile(source / name, stage / name)
            if digest(stage / name) != expected:
                raise ValueError("Copy verification failed")
    return files


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("backup", "check", "restore"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--to", type=Path)
    args = parser.parse_args()
    if args.operation == "restore" and not args.to:
        parser.error("Choose a fresh --to directory")
    result = (
        restore(args.directory, args.to)
        if args.operation == "restore"
        else (backup if args.operation == "backup" else validate)(args.directory)
    )
    print(json.dumps(dict(operation=args.operation, verified=len(result))))
