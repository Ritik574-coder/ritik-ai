"""Restore a trusted local Studio backup privately and verify it after two database opens."""

import argparse
import json
import re
import sqlite3
import sys
import tempfile
from contextlib import closing
from itertools import zip_longest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import maintenance
import store


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def verify(original, restored):
    tables = [
        (row[1], row[4])
        for row in original.execute("PRAGMA main.table_list")
        if row[2] == "table" and not row[1].startswith("sqlite_")
    ]
    additions = []
    for table, without_rowid in tables:
        if table == "metadata":
            # Additive migrations create markers only when absent. Compare every old
            # key, including existing schema markers and the store identity.
            old = dict(original.execute("SELECT key,value FROM metadata"))
            new = dict(restored.execute("SELECT key,value FROM metadata"))
            for key in new.keys() - old.keys():
                if (
                    key
                    in {
                        "qualitySchema",
                        "syncSchema",
                        "eventSchema",
                        "chatSchema",
                        "modelSchema",
                    }
                    and new[key] == "1"
                ):
                    additions.append(key)
                elif key == "syncStore" and re.fullmatch("[a-f0-9]{32}", new[key]):
                    additions.append(key)
                else:
                    raise ValueError("Unexpected metadata added during recovery.")
                del new[key]
            if old != new:
                raise ValueError("Stored metadata changed during recovery.")
            continue
        columns = [
            quote(row[1])
            for row in original.execute(f"PRAGMA table_info({quote(table)})")
        ]
        # Compare the original columns even if a migration introduced new ones.
        names = ", ".join(columns)
        order = names if without_rowid else "rowid"
        query = f"SELECT {names} FROM {quote(table)} ORDER BY {order}"
        before = original.execute(query)
        after = restored.execute(query)
        if any(
            tuple(a) != tuple(b) for a, b in zip_longest(before, after, fillvalue=())
        ):
            raise ValueError("A restored table differs from the original.")
    if (
        restored.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
        or restored.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise ValueError("Integrity check failed after opening the restored database.")
    return len(tables), sorted(additions)


def exercise(source):
    with tempfile.TemporaryDirectory(prefix="ritik-drill-") as temp:
        restored = Path(temp) / "workspace"
        files = maintenance.restore(source, restored)
        old_root = store.ROOT
        try:
            store.ROOT = restored
            with closing(
                sqlite3.connect(
                    (source / "studio.db").resolve().as_uri() + "?mode=ro&immutable=1",
                    uri=True,
                )
            ) as original:
                original.execute("PRAGMA temp_store=FILE")
                for _ in range(2):
                    with store.database() as db:
                        db.execute("PRAGMA temp_store=FILE")
                        tables, added = verify(original, db)
                        schema = db.execute("PRAGMA user_version").fetchone()[0]
            for name, expected in files.items():
                if (
                    name != "studio.db"
                    and maintenance.digest(restored / name) != expected
                ):
                    raise ValueError("Restored media changed.")
            if maintenance.validate(source) != files:
                raise ValueError("The source changed during verification.")
            return {
                "verified_files": len(files),
                "media_files": len(files) - 1,
                "tables_with_original_data_preserved": tables,
                "added_migration_keys": added,
                "database_opens": 2,
                "schema": schema,
                "integrity_check": "ok",
                "foreign_key_violations": 0,
            }
        finally:
            store.ROOT = old_root


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    print(json.dumps(exercise(parser.parse_args().backup), indent=2))
