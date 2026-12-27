"""Local full-file checks. Never hold a workspace transaction while scanning."""

import csv
import hashlib
import io
import json
import math
import os
import sqlite3
import tempfile
import threading
import time
import uuid
from contextlib import closing
from pathlib import Path

import profiling
import quality
import store
import workspace
from media import MediaError
from quality import require

MAX_BYTES = 128 * 1024 * 1024
MAX_ROWS = 1_000_000
MAX_CELLS = 6_000_000
MAX_RECORD = 131072
MAX_HEADER = 8192
_lock = threading.Lock()
_active = None


class Session:
    def __init__(self, request):
        self.request = request
        self.start = time.monotonic()
        self.rows = self.cells = 0
        self.cancelled = False
        self.phase = "Reading files"

    def check(self):
        require(not self.cancelled, "Scan stopped. No report was saved.")
        require(
            time.monotonic() - self.start < 300,
            "Scan exceeded five minutes. Split the delivery and retry.",
        )

    def count(self, cells):
        self.rows += 1
        self.cells += cells
        require(
            self.rows <= MAX_ROWS and self.cells <= MAX_CELLS,
            "Split the files into smaller deliveries. The scan limit is 1 million rows or 6 million cells combined.",
        )
        if self.rows % 256 == 0:
            self.check()


def progress(data):
    with _lock:
        if (
            not _active
            or _active.request != data["request"]
            or _active.phase == "Saving report"
        ):
            return {"active": False}
        if data.get("stop") is True:
            _active.cancelled = True
        return dict(active=True, rows=_active.rows, phase=_active.phase)


class Part(io.RawIOBase):
    """Expose exactly one file without reading ahead into the next one."""

    def __init__(self, source, length):
        self.source, self.remaining = source, length

    def readable(self):
        return True

    def readinto(self, buf):
        if not self.remaining:
            return 0
        piece = self.source.read(min(len(buf), self.remaining))
        require(piece, "The upload was interrupted.")
        buf[: len(piece)] = piece
        self.remaining -= len(piece)
        return len(piece)


def records(stream, size, ext, session, side, width=0):
    require(ext in ("csv", "jsonl"), "Choose a CSV or JSONL file for a full scan.")
    names = set()
    session.phase = "Checking " + side
    with io.TextIOWrapper(
        io.BufferedReader(Part(stream, size)), encoding="utf-8-sig", newline=""
    ) as file:
        consumed = 0
        line_number = 0

        def lines():
            nonlocal consumed, line_number
            while line := file.readline(MAX_RECORD + 1):
                line_number += 1
                consumed += len(line)
                require(
                    consumed <= MAX_RECORD, "One record exceeds 131,072 characters."
                )
                if "\x00" in line:
                    raise ValueError
                if line_number % 256 == 0:
                    session.check()
                yield line

        def valid(keys):
            if any(not key.strip() or len(key) > 160 or "\x00" in key for key in keys):
                raise ValueError
            names.update(keys)
            if not 0 < len(names) <= 150:
                raise ValueError
            # SQLite text and the report UI must both be able to represent field names.
            for name in keys:
                name.encode("utf8")

        try:
            if ext == "csv":
                reader = csv.reader(lines(), strict=True)
                header = next(reader, [])
                if len(set(header)) != len(header):
                    raise ValueError
                valid(header)
                consumed = 0
                for row in reader:
                    consumed = 0
                    if not row:
                        continue
                    if len(row) != len(header):
                        raise ValueError
                    session.count(max(len(row), width))
                    yield dict(zip(header, row))
            else:
                for line in lines():
                    consumed = 0
                    if not line.strip():
                        continue
                    row = profiling.strict_json(line, precise=True)
                    if not isinstance(row, dict) or not row:
                        raise ValueError
                    valid(row)
                    session.count(max(len(row), width))
                    yield row
        except (
            UnicodeError,
            ValueError,
            TypeError,
            RecursionError,
            csv.Error,
            OverflowError,
        ):
            raise MediaError(
                f"Invalid {side} near line {max(line_number, 1)}. Check UTF-8, field names, numeric precision, row width and file format."
            ) from None


class Index:
    """A private, disposable SQLite index with keyed fingerprints only."""

    def __init__(self, db):
        self.db = db
        self.secret = os.urandom(32)
        db.executescript("""
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        PRAGMA cache_size=-4096;
        PRAGMA max_page_count=131072;
        CREATE TABLE seen (col INTEGER, token BLOB, PRIMARY KEY(col, token)) WITHOUT ROWID;
        CREATE TABLE refs (token BLOB PRIMARY KEY, matched INTEGER DEFAULT 0) WITHOUT ROWID;
        BEGIN;
        """)

    def token(self, value):
        return hashlib.blake2b(value.encode(), key=self.secret, digest_size=24).digest()

    def repeated(self, index, value):
        return (
            self.db.execute(
                "INSERT OR IGNORE INTO seen VALUES(?,?)", (index, self.token(value))
            ).rowcount
            == 0
        )


class Relationship:
    def __init__(self, index, mapping, contract):
        self.index = index
        self.source = mapping["source"]
        self.target = mapping["target"]
        names = {c["name"] for c in contract["columns"]}
        for keys in (self.source, self.target):
            require(
                isinstance(keys, list)
                and 1 <= len(keys) <= 3
                and all(
                    isinstance(key, str)
                    and key.strip()
                    and len(key) <= 160
                    and "\x00" not in key
                    for key in keys
                )
                and len(set(keys)) == len(keys),
                "Choose up to three different key columns per file.",
            )
        require(
            len(self.source) == len(self.target) and set(self.source) <= names,
            "Choose matching key columns.",
        )
        self.stats = dict(
            source=self.source,
            target=self.target,
            referenceRows=0,
            missingReference=0,
            duplicateReference=0,
            missingSource=0,
            matched=0,
            unmatched=0,
            unused=0,
        )

        self.unique_source = mapping.get("uniqueSource", False)
        require(type(self.unique_source) is bool, "Choose whether source keys must be unique.")
        if self.unique_source:
            self.stats["duplicateSource"] = 0

    def key(self, row, fields):
        values = []
        for name in fields:
            value = row.get(name)
            if value in (None, ""):
                return None
            require(
                isinstance(value, (str, int, float)),
                "Use scalar key fields, without nested objects or arrays.",
            )
            values.append(str(value).lower() if type(value) is bool else str(value))
        return self.index.token(json.dumps(values))

    def load(self, rows):
        seen = set()
        for row in rows:
            self.stats["referenceRows"] += 1
            seen.update(row)
            token = self.key(row, self.target)
            if token is None:
                self.stats["missingReference"] += 1
            elif not self.index.db.execute(
                "INSERT OR IGNORE INTO refs(token) VALUES(?)", (token,)
            ).rowcount:
                self.stats["duplicateReference"] += 1
        require(
            set(self.target) <= seen,
            "Check the reference column names and supply at least one reference row.",
        )

    def compare(self, rows):
        for row in rows:
            token = self.key(row, self.source)
            # -1 is reserved for whole rows, non-negative indices for individual fields.
            if token is not None and self.unique_source and not self.index.db.execute(
                "INSERT OR IGNORE INTO seen VALUES(-2,?)", (token,)
            ).rowcount:
                self.stats["duplicateSource"] += 1
            if token is None:
                self.stats["missingSource"] += 1
            elif self.index.db.execute(
                "UPDATE refs SET matched=1 WHERE token=?", (token,)
            ).rowcount:
                self.stats["matched"] += 1
            else:
                self.stats["unmatched"] += 1
            yield row

    def finish(self, result):
        s = self.stats
        s["unused"] = self.index.db.execute(
            "SELECT COUNT(*) FROM refs WHERE matched=0"
        ).fetchone()[0]
        result["relationship"] = s
        checks = [
            ("Missing reference keys", s["missingReference"]),
            ("Repeated reference keys", s["duplicateReference"]),
            ("Missing source keys", s["missingSource"]),
            ("Unmatched source rows", s["unmatched"]),
        ]
        if self.unique_source:
            checks.append(("Repeated source keys", s["duplicateSource"]))
        for name, count in checks:
            result["checks"].append(
                dict(label=name, passed=count == 0, detail=f"{count:,} rows")
            )
            result["passed"] += int(count == 0)


def snapshot(db, data):
    item = workspace.active_dataset(db, data["space"], data["id"])
    contract = quality.current(db, item["id"])
    require(contract, "Save a schema before running checks.")
    if item["rev"] != data["rev"] or data["revision"] != contract["revision"]:
        raise store.Conflict
    return contract


def scan(source, data, size, session):
    for field in ("id", "space", "rev", "revision"):
        require(type(data[field]) is int and data[field] > 0)
    modified = float(data["modified"]) / 1000
    require(math.isfinite(modified) and modified >= 0)
    ref = data.get("reference")
    require(ref is None or isinstance(ref, dict))
    ref_size = ref["bytes"] if ref is not None else 0
    require(
        type(ref_size) is int and 0 <= ref_size < size and (ref is None or ref_size > 0)
    )
    with store.database() as db:
        db.execute("BEGIN")
        contract = snapshot(db, data)
    with (
        tempfile.TemporaryDirectory(prefix="ritik-scan-") as tmp,
        closing(sqlite3.connect(Path(tmp) / "index")) as db,
    ):
        index = Index(db)
        rows = records(
            source,
            size - ref_size,
            data["ext"],
            session,
            "delivery",
            len(contract["columns"]),
        )
        if ref is not None:
            mapping = Relationship(index, ref, contract)
            mapping.load(records(source, ref_size, ref["ext"], session, "reference"))
            rows = mapping.compare(rows)
        result = quality.score(
            contract, rows, time.time(), modified, index.repeated, False
        )
        if ref is not None:
            mapping.finish(result)
        result.update(full=True, bytes=size - ref_size, format=data["ext"])
    session.check()
    with store.database() as db:
        db.execute("BEGIN IMMEDIATE")
        if snapshot(db, data) != contract:
            raise store.Conflict
        previous = db.execute(
            "SELECT * FROM quality_runs WHERE request=?", (session.request,)
        ).fetchone()
        if previous:
            require(
                previous["dataset"] == data["id"]
                and previous["revision"] == data["revision"]
                and json.loads(previous["result"]).get("full")
            )
            return dict(run=previous["id"])
        with _lock:
            session.check()
            session.phase = "Saving report"
            return quality.save_result(
                db, data["id"], data["revision"], time.time(), session.request, result
            )


def upload(stream, length, header_size):
    global _active
    require(
        0 < header_size <= MAX_HEADER and 0 < length - header_size <= MAX_BYTES,
        "Choose up to 128 MiB of data in total.",
    )
    source = Part(stream, length)
    try:
        data = profiling.strict_json(source.read(header_size).decode())
        require(isinstance(data, dict) and isinstance(data.get("request"), str))
        session = Session(str(uuid.UUID(data["request"])))
        with _lock:
            require(
                _active is None, "Another file scan is active. Wait for it to finish."
            )
            _active = session
        try:
            return scan(source, data, length - header_size, session)
        finally:
            with _lock:
                _active = None
    except sqlite3.OperationalError:
        raise MediaError(
            "Local storage is busy or full. Check free space and retry."
        ) from None
    finally:
        # Finish the bounded request so a browser can read an early validation error.
        while source.remaining:
            source.read(min(65536, source.remaining))
