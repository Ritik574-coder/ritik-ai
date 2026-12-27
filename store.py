"""Private project documents and content-addressed local media."""

import hashlib
import json
import os
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(os.environ.get("STUDIO_HOME", Path(__file__).resolve().parent / ".studio"))
TYPES = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "flac": "audio/flac",
    "mp4": "video/mp4",
    "jpg": "image/jpeg",
}


class Conflict(Exception):
    pass


@contextmanager
def database():
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(ROOT / "studio.db", timeout=8)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                db.executescript("""
            CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY, rev INTEGER, changed REAL, data TEXT);
            CREATE TABLE IF NOT EXISTS snapshots(id TEXT, rev INTEGER, changed REAL, data TEXT, PRIMARY KEY(id,rev));
            CREATE TABLE IF NOT EXISTS usage(id TEXT PRIMARY KEY,created REAL,project TEXT,kind TEXT,chars INTEGER,seconds REAL,cost REAL,status TEXT);
            """)
                db.executescript(Path(__file__).with_name("schema.sql").read_text())
            if db.execute("PRAGMA user_version").fetchone()[0] == 1:
                db.executescript(
                    Path(__file__).with_name("render-schema.sql").read_text()
                )
            if db.execute("PRAGMA user_version").fetchone()[0] == 2:
                db.executescript(
                    Path(__file__).with_name("workflow-schema.sql").read_text()
                )
            if db.execute("PRAGMA user_version").fetchone()[0] != 3:
                raise RuntimeError("This database requires a different Studio version.")
            if not db.execute(
                "SELECT 1 FROM metadata WHERE key='qualitySchema'"
            ).fetchone():
                db.executescript(
                    Path(__file__).with_name("quality-schema.sql").read_text()
                )
            if not db.execute(
                "SELECT 1 FROM metadata WHERE key='eventSchema'"
            ).fetchone():
                db.executescript(
                    Path(__file__).with_name("event-schema.sql").read_text()
                )
            if not db.execute(
                "SELECT 1 FROM metadata WHERE key='syncSchema'"
            ).fetchone():
                db.executescript(
                    Path(__file__).with_name("sync-schema.sql").read_text()
                )
            if not db.execute(
                "SELECT 1 FROM metadata WHERE key='chatSchema'"
            ).fetchone():
                db.executescript(
                    Path(__file__).with_name("chat-schema.sql").read_text()
                )
            if not db.execute(
                "SELECT 1 FROM metadata WHERE key='modelSchema'"
            ).fetchone():
                db.executescript(
                    Path(__file__).with_name("model-schema.sql").read_text()
                )
            yield db
    finally:
        db.close()


def asset(name):
    if not isinstance(name, str) or not re.fullmatch(
        r"[0-9a-f]{64}\.(wav|mp3|flac|mp4|jpg)", name
    ):
        raise ValueError
    return ROOT / name


def put(data, ext):
    name = hashlib.sha256(data).hexdigest() + "." + ext
    path = asset(name)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not path.exists():
        tmp = ROOT / (uuid.uuid4().hex + ".part")
        tmp.write_bytes(data)
        tmp.replace(path)
    return name


def doc(row):
    return {**dict(row), "data": json.loads(row["data"])}


def query(action, body):
    with database() as db:
        if action == "state":
            return {
                "docs": [
                    doc(r)
                    for r in db.execute("SELECT * FROM docs ORDER BY changed DESC")
                ],
                "usage": [
                    dict(r)
                    for r in db.execute("SELECT * FROM usage ORDER BY created DESC")
                ],
                "storage": sum(
                    p.stat().st_size
                    for p in ROOT.iterdir()
                    if p.is_file() and p.suffix != ".part"
                ),
            }
        key = body.get("id", "")
        if not re.fullmatch(r"prefs|library|takes|[a-f0-9-]{36}", key):
            raise ValueError
        if action == "versions":
            return {
                "versions": [
                    doc(r)
                    for r in db.execute(
                        "SELECT * FROM snapshots WHERE id=? ORDER BY rev DESC LIMIT 30",
                        (key,),
                    )
                ]
            }
        db.execute("BEGIN IMMEDIATE")
        prev = db.execute("SELECT * FROM docs WHERE id=?", (key,)).fetchone()
        rev = prev["rev"] if prev else 0
        if body.get("rev") != rev:
            raise Conflict
        if action == "delete":
            if key in ("prefs", "library", "takes"):
                raise ValueError
            for table in ("docs", "snapshots"):
                db.execute(f"DELETE FROM {table} WHERE id=?", (key,))
            return {}
        data = body.get("data")
        if not isinstance(data, dict) or action != "save":
            raise ValueError
        raw = json.dumps(data, ensure_ascii=False, allow_nan=False)
        if prev and key not in ("prefs", "library", "takes"):
            db.execute("INSERT INTO snapshots VALUES(?,?,?,?)", tuple(prev))
            db.execute("DELETE FROM snapshots WHERE id=? AND rev<=?", (key, rev - 30))
        now = time.time()
        db.execute(
            "INSERT OR REPLACE INTO docs VALUES(?,?,?,?)", (key, rev + 1, now, raw)
        )
        return {"rev": rev + 1, "changed": now}


def cleanup(remove):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        used = set()
        for row in db.execute(
            "SELECT data FROM docs UNION ALL SELECT data FROM snapshots"
        ):
            used.update(re.findall(r"[a-f0-9]{64}\.(?:wav|mp3|jpg|mp4|flac)", row[0]))
        used.update(r[0] for r in db.execute("SELECT file FROM assets"))
        for key, image in db.execute(
            "SELECT key,value FROM metadata WHERE key LIKE 'cover:%'"
        ):
            used.update([key[6:], image])
        for row in db.execute(
            "SELECT meta FROM items UNION ALL SELECT snapshot FROM activity UNION ALL SELECT config FROM render_presets UNION ALL SELECT config FROM renders WHERE state IN ('Queued','Rendering')"
        ):
            used.update(
                re.findall(r"[a-f0-9]{64}\.(?:wav|mp3|jpg|mp4|flac)", row[0] or "")
            )
        files = [
            p
            for p in ROOT.iterdir()
            if p.suffix[1:] in TYPES
            and p.name not in used
            and time.time() - p.stat().st_mtime > 86400
        ]
        result = {"count": len(files), "bytes": sum(p.stat().st_size for p in files)}
        if remove is True:
            for p in files:
                asset(p.name).unlink()
        return result


def put_path(path, ext):
    import shutil

    with path.open("rb") as stream:
        name = hashlib.file_digest(stream, "sha256").hexdigest() + "." + ext
    dest = asset(name)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not dest.exists():
        tmp = ROOT / (uuid.uuid4().hex + ".part")
        try:
            shutil.copyfile(path, tmp)
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)
    return dict(file=name, size=dest.stat().st_size)
