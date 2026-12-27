"""Backup completeness, atomic publication and migration compatibility."""

import json
import shutil
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import maintenance
import store


class BackupIntegrity(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(store, "ROOT", self.root / "live"))
        self.folder = self.root / "backups" / "checked"
        self.restored = self.root / "restored"
        self.media = store.put(b"synthetic data", "mp4")
        self.key = str(uuid.uuid4())
        store.query("save", dict(id=self.key, rev=0, data={"videoFile": self.media}))

    def test_missing_historical_clip(self):
        store.query("save", dict(id=self.key, rev=1, data={"name": "New draft"}))
        store.asset(self.media).unlink()
        with self.assertRaisesRegex(ValueError, "missing referenced media"):
            maintenance.backup(self.folder)
        self.assertFalse(self.folder.exists())
        self.assertEqual(list(self.folder.parent.iterdir()), [])

    def test_references_versus_plain_text(self):
        missing = "a" * 64 + ".jpg"
        store.query("save", dict(id=self.key, rev=1, data={"script": missing}))
        maintenance.backup(self.folder)
        store.query("save", dict(id=self.key, rev=2, data={"scenes": [missing]}))
        with self.assertRaisesRegex(ValueError, "missing referenced media"):
            maintenance.backup(self.root / "later")

    def test_interview_transcript_and_podcast_files(self):
        for rev, field in enumerate(
            ("answerFile", "sttFile", "introFile", "outroFile")
        ):
            with self.subTest(field=field):
                name = store.put(field.encode(), "wav")
                store.query("save", dict(id=self.key, rev=rev + 1, data={field: name}))
                store.asset(name).unlink()
                with self.assertRaisesRegex(ValueError, "missing referenced media"):
                    maintenance.backup(self.folder)
                store.put(field.encode(), "wav")

    def test_omitted_manifest_member(self):
        files = maintenance.backup(self.folder)
        del files[self.media]
        (self.folder / "manifest.json").write_text(json.dumps(files))
        with self.assertRaisesRegex(ValueError, "missing referenced media"):
            maintenance.restore(self.folder, self.restored)
        self.assertFalse(self.restored.exists())

    def test_registered_assets_and_thumbnails(self):
        missing = "b" * 64 + ".jpg"
        with store.database() as db:
            db.execute(
                "INSERT INTO assets VALUES(?,0,'Fixture','','Video export')", (missing,)
            )
        with self.assertRaisesRegex(ValueError, "missing referenced media"):
            maintenance.backup(self.folder)
        with store.database() as db:
            db.execute("DELETE FROM assets")
            db.execute(
                "INSERT INTO metadata VALUES(?,?)", ("cover:" + self.media, missing)
            )
        with self.assertRaisesRegex(ValueError, "missing referenced media"):
            maintenance.backup(self.folder)

    def test_interrupted_copy_and_retry(self):
        original = shutil.copyfile

        def fail(src, dst):
            original(src, dst)
            if Path(src).name == self.media:
                raise OSError("Synthetic disk failure")

        with (
            patch.object(shutil, "copyfile", side_effect=fail),
            self.assertRaises(OSError),
        ):
            maintenance.backup(self.folder)
        self.assertFalse(self.folder.exists())
        maintenance.backup(self.folder)
        with (
            patch.object(shutil, "copyfile", side_effect=fail),
            self.assertRaises(OSError),
        ):
            maintenance.restore(self.folder, self.restored)
        self.assertFalse(self.restored.exists())
        self.assertFalse(list(self.root.rglob(".ritik-recovery-*")))
        maintenance.restore(self.folder, self.restored)
        self.assertEqual((self.restored / self.media).read_bytes(), b"synthetic data")
        self.assertEqual(self.restored.stat().st_mode & 0o777, 0o700)

    def test_destination_appears_during_copy(self):
        with self.assertRaises(FileExistsError):
            with maintenance.staged_directory(self.restored) as stage:
                (stage / "payload").write_text("temporary")
                self.restored.mkdir()
                original = self.restored.stat().st_ino
        self.assertEqual(self.restored.stat().st_ino, original)
        self.assertEqual(list(self.restored.iterdir()), [])

    def test_duplicate_members_and_live_sidecars(self):
        manifest = maintenance.backup(self.folder)
        path = self.folder / "manifest.json"
        path.write_text('{"studio.db":"duplicate",' + json.dumps(manifest)[1:])
        with self.assertRaisesRegex(ValueError, "Repeated"):
            maintenance.validate(self.folder)
        path.write_text(json.dumps(manifest))
        (self.folder / "studio.db-wal").write_bytes(b"test")
        with self.assertRaisesRegex(ValueError, "standalone"):
            maintenance.validate(self.folder)

    def test_not_a_studio_database(self):
        self.folder.mkdir(parents=True)
        database = self.folder / "studio.db"
        db = sqlite3.connect(database)
        db.execute("CREATE TABLE other(id INTEGER)")
        db.close()
        (self.folder / "manifest.json").write_text(
            json.dumps({"studio.db": maintenance.digest(database)})
        )
        with self.assertRaisesRegex(ValueError, "Not a Studio"):
            maintenance.validate(self.folder)

    def test_original_three_table_format(self):
        old = self.root / "original"
        old.mkdir()
        with patch.object(store, "ROOT", old):
            db = sqlite3.connect(old / "studio.db")
            db.executescript("""
                CREATE TABLE docs(id TEXT PRIMARY KEY, rev INTEGER, changed REAL, data TEXT);
                CREATE TABLE snapshots(id TEXT, rev INTEGER, changed REAL, data TEXT, PRIMARY KEY(id,rev));
                CREATE TABLE usage(id TEXT PRIMARY KEY,created REAL,project TEXT,kind TEXT,chars INTEGER,seconds REAL,cost REAL,status TEXT);
                INSERT INTO docs VALUES('prefs',1,123,'{"name":"original"}');
            """)
            db.close()
            maintenance.backup(self.folder)
        maintenance.restore(self.folder, self.restored)
        with patch.object(store, "ROOT", self.restored):
            self.assertEqual(
                store.query("state", {})["docs"][0]["data"], {"name": "original"}
            )
