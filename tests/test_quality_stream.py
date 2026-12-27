"""Full delivery validation, including cross-file coverage and interruption."""

import io
import json
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import media
import profiling
import quality
import quality_stream as scan
import store
import workspace


class StreamChecks(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(store, "ROOT", home))
        p = profiling.profile(b"code,qty\nB,1\n", "csv")
        key = workspace.command(
            dict(
                op="save",
                item=dict(
                    kind="dataset", title="Shipments", meta=dict(profile=json.dumps(p))
                ),
            )
        )["id"]
        self.data = dict(
            id=key,
            space=1,
            revision=1,
            rev=1,
            modified=time.time() * 1000,
            ext="csv",
            request=str(uuid.uuid4()),
        )
        workspace.command(
            dict(
                self.data,
                op="quality-save",
                revision=0,
                completeness=99,
                freshness_hours=24,
                reject_extra=True,
                columns=[
                    dict(
                        name="code",
                        expected="text",
                        required=True,
                        distinct_values=True,
                    ),
                    dict(
                        name="qty",
                        expected="number",
                        required=False,
                        distinct_values=True,
                        lower_bound="0",
                        upper_bound="10000",
                    ),
                ],
            )
        )

    def call(self, body, ref=None, **changes):
        data = dict(self.data, **changes)
        if ref is not None:
            data.setdefault(
                "reference",
                dict(bytes=len(ref), ext="csv", source=["code"], target=["key"]),
            )
        header = json.dumps(data).encode()
        upload = header + (ref or b"") + body
        return scan.upload(io.BytesIO(upload), len(upload), len(header))

    def read(self, **data):
        return workspace.command(dict(op="quality", id=self.data["id"], **data))

    def test_one_to_one_composite(self):
        body = b"code,qty\nB,1\nB,2\nB,1\nC,1\nC,1\n,1\n,1\n"
        ref = b"key,n\nB,1\nB,2\n"
        mapping = dict(bytes=len(ref),ext="csv",source=["code","qty"],target=["key","n"],uniqueSource=True)
        result = self.read(**self.call(body,ref,reference=mapping))["result"]
        self.assertEqual(result["relationship"]["duplicateSource"],2)
        self.assertEqual(result["relationship"]["matched"],3)
        self.assertEqual(result["relationship"]["missingSource"],2)
        self.assertFalse(result["checks"][-1]["passed"])
        with self.assertRaises(media.MediaError):
            self.call(body,ref,reference=dict(mapping,uniqueSource="yes"),request=str(uuid.uuid4()))

    def test_complete_stream_and_private_reference(self):
        body = (
            b"code,qty\r\n"
            + b"".join(f"item-{i},{i}\r\n".encode() for i in range(720))
            + b"hidden-missing,-5\n,10\n"
        )
        ref = (
            b"key\n"
            + b"".join(f"item-{i}\n".encode() for i in range(720))
            + b'item-0\nunused-secret\n""\n'
        )
        run = self.call(body, ref)
        self.assertEqual(run, self.call(body, ref))
        report = self.read(**run)
        self.assertEqual(len(report["history"]), 1)
        self.assertTrue(report["history"][0]["full"])
        r = report["result"]
        self.assertEqual(r["rows"], 722)
        self.assertFalse(r["partial"])
        self.assertEqual(
            r["relationship"],
            dict(
                source=["code"],
                target=["key"],
                referenceRows=723,
                missingReference=1,
                duplicateReference=1,
                missingSource=1,
                matched=720,
                unmatched=1,
                unused=1,
            ),
        )
        self.assertIn(
            "qty · range", {c["label"] for c in r["checks"] if not c["passed"]}
        )
        self.assertEqual(r["passed"], sum(c["passed"] for c in r["checks"]))
        with store.database() as db:
            dump = "".join(db.iterdump())
            for value in ("item-615", "hidden-missing", "unused-secret"):
                self.assertNotIn(value, dump)

    def test_composite_preserves_zeros_unicode_and_multiline(self):
        body = '\ufeffcode,qty\n"नमस्ते\nworld",1\n002,2\n'.encode()
        ref = '{"number":1,"ref":"नमस्ते\\nworld"}\n{"number":2,"ref":"2"}'.encode()
        r = self.read(
            **self.call(
                body,
                ref,
                reference=dict(
                    bytes=len(ref),
                    ext="jsonl",
                    source=["code", "qty"],
                    target=["ref", "number"],
                ),
            )
        )["result"]
        self.assertEqual(r["relationship"]["matched"], 1)
        self.assertEqual(r["relationship"]["unmatched"], 1)

    def test_jsonl_type_and_sample_parity(self):
        content = (
            '{"code":"x","qty":1}\n{"code":"z","qty":"1e0"}\n{"code":"x","qty":-1}\n'
        )
        full = self.read(**self.call(content.encode(), ext="jsonl"))
        at = full["created"]
        tiny = quality.evaluate(
            full["contract"],
            dict(self.data, text=content, ext="jsonl", truncated=False),
            at,
        )
        self.assertEqual(tiny["checks"], full["result"]["checks"])
        self.assertEqual(tiny["passed"], full["result"]["passed"])

    def test_failed_scan_no_partial_report(self):
        for body, ext in [
            (b"x,y\n1\n", "csv"),
            (b"x,x\n1,2", "csv"),
            (b'x\n"unterminated', "csv"),
            (b"x\n\xff", "csv"),
            (b"x\n" + b"a" * 131073, "csv"),
            (b'{"x":1,"x":2}', "jsonl"),
            (b'{"x":1.2345678901234567890123}', "jsonl"),
            (b"[]", "json"),
            (b"code,qty\n", "csv"),
        ]:
            with (
                self.subTest(ext=ext, length=len(body)),
                self.assertRaises(media.MediaError),
            ):
                self.call(body, ext=ext)
        with self.assertRaises(media.MediaError):
            self.call(b"code,qty\nX,10\n", b"wrong\nX\n")
        with patch.object(scan, "MAX_CELLS", 1), self.assertRaises(media.MediaError):
            self.call(b"code,qty\nA,1\n")
        self.assertFalse(self.read()["history"])

    def test_cancel_conflict_and_scope(self):
        original = quality.score

        def cancel(*args):
            status = scan.progress(dict(request=self.data["request"], stop=True))
            self.assertTrue(status["active"])
            return original(*args)

        def change(*args):
            workspace.command(
                dict(op="save", item=dict(id=self.data["id"], rev=1, title="Changed"))
            )
            return original(*args)

        body = b"code,qty\nA,1\n"
        with (
            patch.object(quality, "score", cancel),
            self.assertRaisesRegex(media.MediaError, "stopped"),
        ):
            self.call(body)
        self.assertFalse(scan.progress(self.data)["active"])
        with self.assertRaises(media.MediaError):
            self.call(body, space=9999)
        with patch.object(quality, "score", change), self.assertRaises(store.Conflict):
            self.call(body)
        self.assertFalse(self.read()["history"])

    def test_bounded_reads_and_concurrency(self):
        class Guard(io.BytesIO):
            def read(self, n=-1):
                if not 0 <= n <= 65536:
                    raise AssertionError("unbounded read")
                return super().read(n)

        header = json.dumps(self.data).encode()
        data = header + b"code,qty\n" + b"identifier,7\n" * 10000
        with (
            patch.object(scan, "_active", scan.Session("other")),
            self.assertRaises(media.MediaError),
        ):
            scan.upload(Guard(data), len(data), len(header))
        r = self.read(**scan.upload(Guard(data), len(data), len(header)))
        self.assertEqual(r["result"]["rows"], 10000)
