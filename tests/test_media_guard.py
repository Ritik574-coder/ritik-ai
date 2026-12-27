"""Exercise the decoder process boundary against disposable, benign fixtures."""

import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import media
import media_guard
from PIL import Image


class MediaGuard(unittest.TestCase):
    def setUp(self):
        env = patch.dict(
            os.environ,
            {"STUDIO_MEDIA_POLICY": "restricted", "STUDIO_GUARD_TEST": "synthetic"},
        )
        env.start()
        self.addCleanup(env.stop)

    def test_read_write_and_network_boundaries(self):
        audit = """
from pathlib import Path
import os, resource, socket, sys
source,private,output=map(Path,sys.argv[-3:])
assert source.read_text()=="allowed"
assert "STUDIO_GUARD_TEST" not in os.environ
assert resource.getrlimit(resource.RLIMIT_CORE)[0]==0
assert resource.getrlimit(resource.RLIMIT_AS)[0]<=1536*1024*1024
(output/"result").write_text("ok")
for op in [private.read_bytes,lambda:source.write_text("changed"),lambda:private.write_text("changed"),lambda:socket.socket(),lambda:socket.socket(socket.AF_UNIX)]:
    try: op()
    except PermissionError: continue
    raise AssertionError("An operation outside the job was allowed")
"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, private, output = root / "input", root / "private", root / "output"
            source.write_text("allowed")
            private.write_text("unchanged")
            output.mkdir()
            cmd = [
                sys.executable,
                "-I",
                "-B",
                "-S",
                "-c",
                audit,
                "-i",
                source,
                private,
                output,
            ]
            result = subprocess.run(
                **media_guard.launch(cmd, output), capture_output=True, timeout=10
            )
            self.assertEqual(result.returncode, 0, result.stderr[-500:])
            self.assertEqual((output / "result").read_text(), "ok")
            self.assertEqual(source.read_text(), "allowed")
            self.assertEqual(private.read_text(), "unchanged")

    def test_symlink_and_unknown_setting_fail_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "target").write_text("fixture")
            (root / "link").symlink_to(root / "target")
            with patch.dict(os.environ, {"STUDIO_MEDIA_POLICY": "invalid"}):
                self.assertEqual(media_guard.policy(), "restricted")
                result = subprocess.run(
                    **media_guard.launch(
                        [sys.executable, "-I", "-c", "pass", "-i", root / "link"]
                    ),
                    capture_output=True,
                    timeout=10,
                )
            self.assertNotEqual(result.returncode, 0)

    def test_image_process(self):
        for kind in ("PNG", "JPEG"):
            stream = io.BytesIO()
            Image.new("RGB", (2100, 210), "navy").save(stream, kind)
            with Image.open(
                io.BytesIO(media.ingest(stream.getvalue(), "jpg"))
            ) as image:
                self.assertEqual((image.format, image.size), ("JPEG", (1920, 192)))
        with self.assertRaises(media.MediaError):
            media.ingest(b"\xff\xd8\xffinvalid", "jpg")

    def test_pdf_text_in_restricted_child(self):
        text = b"BT /F1 14 Tf 20 80 Td (Studio sample) Tj ET"
        parts = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 120] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Length %d >>\nstream\n" % len(text) + text + b"\nendstream",
        ]
        doc = bytearray(b"%PDF-1.4\n")
        offsets = []
        for i, part in enumerate(parts, 1):
            offsets.append(len(doc))
            doc.extend(b"%d 0 obj\n" % i + part + b"\nendobj\n")
        start = len(doc)
        doc.extend(b"xref\n0 6\n0000000000 65535 f \n")
        for off in offsets:
            doc.extend(b"%010d 00000 n \n" % off)
        doc.extend(
            b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % start
        )
        self.assertIn("Studio sample", media.resume(bytes(doc))["text"])
