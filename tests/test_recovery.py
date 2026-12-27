import json, os, tempfile, unittest, base64
from pathlib import Path
from unittest.mock import patch
import access, discovery, maintenance, media, profiling, store, workspace


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        root = patch.object(store, "ROOT", self.root / "data")
        root.start()
        self.addCleanup(root.stop)

    def test_restore(self):
        store.query("save", dict(id="prefs", rev=0, data={"name": "Fixture"}))
        f = store.put(b"bytes", "jpg")
        directory = self.root / "copy"
        maintenance.backup(directory)
        dest = self.root / "restored"
        maintenance.restore(directory, dest)
        with patch.object(store, "ROOT", dest):
            self.assertEqual(
                store.query("state", {})["docs"][0]["data"]["name"], "Fixture"
            )
            self.assertEqual(store.asset(f).read_bytes(), b"bytes")
        with self.assertRaises(FileExistsError):
            maintenance.restore(directory, dest)
        (directory / f).write_bytes(b"bad")
        with self.assertRaises(ValueError):
            maintenance.validate(directory)

    def test_seed(self):
        r = discovery.command(dict(op="list"))
        self.assertGreaterEqual(r["count"], 220)
        with store.database() as db:
            self.assertEqual(
                db.execute("SELECT count(distinct lower(url)) FROM tools").fetchone()[
                    0
                ],
                r["count"],
            )
            self.assertEqual(
                db.execute("SELECT count(distinct lower(name)) FROM tools").fetchone()[
                    0
                ],
                r["count"],
            )
            for row in db.execute("SELECT details FROM tools"):
                x = json.loads(row[0])
                self.assertEqual(
                    x["source"], x["url"].replace("github.com", "api.github.com/repos")
                )
                self.assertIn(x["license"], discovery.LICENSES)

    def test_discovery_recovery(self):
        r = dict(
            id=1234567890123,
            name="FixtureAI",
            full_name="other/FixtureAI",
            owner=dict(login="other"),
            html_url="https://github.com/other/FixtureAI",
            private=False,
            fork=False,
            archived=False,
            disabled=False,
            description="Test agent",
            topics=["ai-agents"],
            language="Python",
            stargazers_count=15,
        )
        with patch.object(discovery, "search", side_effect=TimeoutError):
            self.assertEqual(discovery.update(), "Failed")
        with store.database() as db:
            self.assertIsNone(db.execute("SELECT watermark FROM sources").fetchone()[0])
            db.execute("UPDATE discovery SET started=1,status='Running'")
        with patch.object(
            discovery, "search", return_value=dict(items=[r, r], total_count=2)
        ):
            self.assertIn("1 new", discovery.update(force=True))
            with store.database() as db:
                db.execute("UPDATE discovery SET started=1")
            self.assertIn("0 new", discovery.update(force=True))
        self.assertEqual(discovery.command(dict(op="list", mode="Review"))["count"], 1)
        self.assertEqual(
            discovery.command(dict(op="list"))["runs"][-1]["status"], "Interrupted"
        )

    def test_url_and_limits(self):
        for u in [
            "http://github.com/a/b",
            "https://127.0.0.1/a/b",
            "https://github.com@private.example/a/b",
            "https://github.com/a/../b",
        ]:
            with self.assertRaises(media.MediaError):
                discovery.canonical(u)
        with patch(
            "discovery.socket.getaddrinfo",
            return_value=[(None, None, None, None, ("127.0.0.1", 443))],
        ):
            with self.assertRaises(ValueError):
                discovery.search({})
        a = access.Access()
        self.assertFalse(a.throttle("test", 1))
        self.assertTrue(a.throttle("test", 1))

    def test_access(self):
        f = self.root / "test-key"
        f.write_text("fixture-owner-only")
        f.chmod(0o600)
        with patch.dict(os.environ, STUDIO_PASSWORD_FILE=str(f)):
            a = access.Access()
            self.assertFalse(a.allowed(""))
            self.assertTrue(
                a.allowed(
                    "Basic " + base64.b64encode(b"studio:fixture-owner-only").decode()
                )
            )
            f.chmod(0o644)
            with self.assertRaises(RuntimeError):
                access.Access()

    def test_profile(self):
        p = profiling.profile(b"id,code\n1,\n2,ok\n", "csv")
        self.assertEqual(p["completeness"], 75)
        self.assertTrue(p["columns"][0]["candidate"])
        self.assertNotIn('"ok"', json.dumps(p))
        for raw, fmt in [
            (b"a,a\n1,2", "csv"),
            (b"bad", "json"),
            (b"[]", "json"),
            (b"PAR1", "parquet"),
        ]:
            with self.assertRaises(media.MediaError):
                profiling.profile(raw, fmt)
        self.assertEqual(
            profiling.profile(b'{"id":1}\n' * 1000, "jsonl")["sample"], 500
        )
        footer = bytes.fromhex("1502192c4804726f6f7425020015023802696400160400")
        p = profiling.profile(
            b"PAR1" + footer + len(footer).to_bytes(4, "little") + b"PAR1", "parquet"
        )
        self.assertEqual(p["columns"], [dict(name="id", type="int32")])
        self.assertEqual(p["total"], 2)

    def test_referenced_media(self):
        f = store.put(b"bytes", "jpg")
        os.utime(store.asset(f), (0, 0))
        workspace.command(
            dict(op="save", item=dict(kind="note", title="File", meta={"file": f}))
        )
        self.assertEqual(store.cleanup(True)["count"], 0)

    def test_reconcile(self):
        left = dict(ext="csv", truncated=False, text="id,value\n1,5\n2,-2\n2,\n")
        right = dict(ext="jsonl", truncated=False, text='{"code":1}\n{"code":1}')
        report = profiling.reconcile(
            dict(
                samples=[left, right],
                left="id",
                right="code",
                column="value",
                operator="at least",
                value="0",
            )
        )
        self.assertEqual(report["Unmatched source rows"], 2)
        self.assertEqual(report["Repeated reference keys"], 1)
        self.assertEqual(report["Business rule failures including null or invalid"], 2)

    def test_render_interrupt_and_cancel(self):
        import renders, uuid

        config = dict(
            renderer="clip",
            project=str(uuid.uuid4()),
            name="Test",
            file="a" * 64 + ".mp4",
        )
        key = str(uuid.uuid4())
        with patch.object(renders, "wake"):
            for _ in range(2):
                renders.command(dict(op="submit", config=config, id=key))
            self.assertEqual(len(renders.command(dict(op="list"))["rows"]), 1)
            renders.command(dict(op="cancel", id=key))
            renders.drain()
            self.assertEqual(
                renders.command(dict(op="status", id=key))["state"], "Cancelled"
            )
            key = str(uuid.uuid4())
            renders.command(dict(op="submit", config=config, id=key))
            with store.database() as db:
                db.execute(
                    "UPDATE renders SET state='Rendering',attempts=1 WHERE id=?", (key,)
                )
            with patch.dict(
                renders.composition.RENDERERS,
                clip=lambda data: dict(file=store.put(b"test", "mp4"), size=4),
            ):
                renders.drain()
            self.assertEqual(
                renders.command(dict(op="status", id=key))["state"], "Ready"
            )

    def test_release_provenance(self):
        fixture = dict(
            html_url="https://github.com/acme/project/releases/tag/v1.2",
            tag_name="v1.2",
            published_at="2020-01-01T00:00:00Z",
            prerelease=False,
            draft=False,
        )
        with patch.object(discovery, "public_json", return_value=fixture):
            self.assertEqual(
                discovery.latest_release("https://github.com/acme/project", 1700000000)[
                    "latest"
                ],
                "2020-01-01",
            )
            with self.assertRaises(ValueError):
                discovery.latest_release("https://github.com/other/project", 1700000000)
        with (
            patch.object(
                discovery, "latest_release", return_value={"latest": "2020-01-01"}
            ),
            patch.object(discovery.time, "sleep"),
        ):
            self.assertIn("2 version dates", discovery.update("releases"))
        with store.database() as db:
            self.assertEqual(
                db.execute(
                    "SELECT count(*) FROM tools WHERE json_extract(details,'$.releaseChecked')>0"
                ).fetchone()[0],
                2,
            )

    def test_verify_manual_and_soft_disable(self):
        url = "https://github.com/example/AnyProject"
        discovery.command(
            dict(
                op="edit",
                name="QA fixture",
                url=url,
                category="Example",
                description="Example",
            )
        )
        result = dict(
            items=[
                dict(
                    id=123, html_url=url, private=False, disabled=False, archived=False
                )
            ]
        )
        with patch.object(discovery, "search", return_value=result):
            self.assertIn("1 available", discovery.update("verify"))
        for _ in range(3):
            with store.database() as db:
                db.execute("UPDATE tools SET checked=1 WHERE url=?", (url,))
                db.execute("UPDATE discovery SET started=1")
            with patch.object(discovery, "search", return_value={"items": []}):
                discovery.update("verify", force=True)
        x = discovery.command(dict(op="list", mode="Review"))["items"][0]
        self.assertEqual(x["state"], "inactive")
        self.assertEqual(x["failures"], 3)

    def test_thumbnail_cleanup(self):
        video = store.put(b"video", "mp4")
        image = store.put(b"thumb", "jpg")
        for name in [video, image]:
            os.utime(store.asset(name), (1, 1))
        with self.assertRaises(media.MediaError):
            workspace.command(dict(op="cover", file=video, image=video))
        workspace.command(dict(op="cover", file=video, image=image))
        self.assertEqual(store.cleanup(False)["count"], 0)
        library = workspace.command(dict(op="assets"))["rows"]
        self.assertEqual(next(x for x in library if x["file"] == video)["cover"], image)
        workspace.command(dict(op="cover", file=video, image=None))
        self.assertEqual(store.cleanup(False)["count"], 2)

    def test_public_repository_review(self):
        url = "https://github.com/example/repository"
        with patch.object(discovery, "public_json") as remote:
            with self.assertRaises(media.MediaError):
                discovery.repository(dict(url=url))
            with self.assertRaises(media.MediaError):
                discovery.repository(
                    dict(url="https://invalid.example.org/example/main", confirmed=True)
                )
            remote.assert_not_called()
            remote.return_value = dict(
                html_url=url,
                full_name="example/repository",
                private=False,
                disabled=False,
                archived=False,
                default_branch="main",
                language="SQL",
                pushed_at="2025-03-01T06:15:01Z",
            )
            self.assertEqual(
                discovery.repository(dict(url=url, confirmed=True))["lastPush"],
                "2025-03-01",
            )
            remote.assert_called_once_with("/repos/example/repository")
            remote.return_value["private"] = True
            with self.assertRaises(media.MediaError):
                discovery.repository(dict(url=url, confirmed=True))
