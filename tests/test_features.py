"""All storage is disposable. Speech, text and translation providers are mocked."""

import base64
import io
import json
import random
import subprocess
import sys
import tempfile
import unittest
import uuid
import wave
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image

import composition
import media
import providers
import store
import studio


class Features(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        original = store.ROOT
        store.ROOT = Path(temp.name)
        self.addCleanup(setattr, store, "ROOT", original)
        self.d = {"project": str(uuid.uuid4()), "request": str(uuid.uuid4())}
        pcm = bytearray()
        noise = random.Random(0)
        for i in range(48000):
            sample = noise.randrange(-16000, 16001)
            pcm.extend(sample.to_bytes(2, "little", signed=True))
        self.source = media.wav(bytes(pcm))
        self.name = store.put(self.source, "wav")

    def test_reopen_versions_and_conflict(self):
        d = {
            "id": self.d["project"],
            "data": {"name": "draft", "queue": {"done": [self.name]}},
            "rev": 0,
        }
        store.query("save", d)
        with self.assertRaises(store.Conflict):
            store.query("save", d)
        d.update(rev=1, data={"name": "revised"})
        store.query("save", d)
        self.assertEqual(
            store.query("versions", d)["versions"][0]["data"]["queue"]["done"],
            [self.name],
        )
        code = "import store;print(store.query('state',{})['docs'][0]['data']['name'])"
        import os

        output = subprocess.check_output(
            [sys.executable, "-B", "-c", code],
            env={**os.environ, "STUDIO_HOME": str(store.ROOT)},
        )
        self.assertEqual(output.strip(), b"revised")
        store.query("delete", {**d, "rev": 2})
        self.assertFalse(store.query("state", {})["docs"])
        self.assertTrue(store.asset(self.name).exists())

    def test_unsafe_media(self):
        for path in ("../studio.py", "/etc/hosts", "f" * 64 + ".svg", "file:bad"):
            with self.assertRaises(ValueError):
                store.asset(path)
        with self.assertRaises(media.MediaError):
            media.ingest(b"invalid")
        with self.assertRaises(media.MediaError):
            media.ingest(b"%PDF", "jpg")
        with self.assertRaises(media.MediaError):
            media.process({"file": self.name, "gain": float("inf")})
        with self.assertRaises(ValueError):
            media.process({"file": self.name, "format": "../test"})

    def test_budget_reserves_uncertain_attempts_and_duplicates(self):
        store.query("save", {"id": "prefs", "rev": 0, "data": {"budget": 0.01}})
        providers.reserve(self.d, "Speech", 0.008, 4)
        with self.assertRaises(media.MediaError):
            providers.reserve(self.d, "Speech", 0.008, 4)
        with self.assertRaises(media.MediaError):
            providers.reserve(
                {**self.d, "request": str(uuid.uuid4())}, "Speech", 0.004, 2
            )
        usage = store.query("state", {})["usage"]
        self.assertEqual(len(usage), 1)
        self.assertEqual(usage[0]["status"], "unconfirmed")

    def test_speech_receipt_and_no_retry(self):
        body = {
            **self.d,
            "text": "नमस्ते",
            "consent": True,
            "voice": "svc-qa",
            "language": "hi-IN",
        }
        with patch.object(
            studio,
            "sarvam",
            return_value={"audio_b64": base64.b64encode(self.source).decode()},
        ) as send:
            result = studio.handle_api("/api/speech", "mock-key", body)
            self.assertEqual(result, {"file": self.name, "duration": 2})
            with self.assertRaises(media.MediaError):
                studio.handle_api("/api/speech", "mock-key", body)
            send.assert_called_once()
        self.assertEqual(store.query("state", {})["usage"][0]["status"], "completed")

    def test_provider_contracts(self):
        send = Mock(return_value={"transcript": "hello", "language_code": "en-IN"})
        result = providers.speech_to_text(
            {**self.d, "file": self.name, "language": "unknown"}, "mock", send
        )
        self.assertEqual(result["duration"], 2)
        self.assertEqual(send.call_args.args[2]["timestamp_granularity"], "segment")
        self.assertEqual(send.call_args.args[1], "/speech-to-text")
        send.return_value = {"translated_text": "test"}
        providers.translate(
            {
                **self.d,
                "request": str(uuid.uuid4()),
                "source": "en-IN",
                "language": "hi-IN",
                "text": "hello",
            },
            "mock",
            send,
        )
        self.assertTrue(send.call_args.kwargs["as_json"])
        self.assertEqual(send.call_args.args[1], "/translate")
        send.return_value = {"choices": [{"message": {"content": "test"}}]}
        providers.write(
            {
                **self.d,
                "request": str(uuid.uuid4()),
                "model": "sarvam-105b",
                "text": "hello",
            },
            "mock",
            send,
        )
        self.assertEqual(send.call_args.args[1], "/v2/chat/completions")
        self.assertNotIn("mock", json.dumps(store.query("state", {})))

    def test_resume(self):
        self.assertEqual(media.resume("हिन्दी".encode())["text"], "हिन्दी")
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr(
                "word/document.xml",
                '<w:d xmlns:w="urn:word"><w:p><w:t>Local resume</w:t></w:p></w:d>',
            )
        self.assertEqual(media.resume(data.getvalue())["text"], "Local resume")
        with self.assertRaises(media.MediaError):
            media.resume(b"PKbad")

    def test_merge(self):
        combined = media.merge(
            [{"file": self.name}, {"file": self.name, "pause": 0.25}]
        )
        self.assertEqual(combined["duration"], 4.25)
        self.assertEqual(media.samples(combined["file"]), 102000)

    @unittest.skipUnless(media.FF, "FFmpeg absent")
    def test_audio_export(self):
        for ext in ("flac", "mp3", "wav"):
            raw, _ = media.process(
                dict(
                    file=self.name,
                    bed=self.name,
                    music=0.25,
                    normalize=True,
                    denoise=True,
                    compress=True,
                    speed=1.1,
                    bass=1,
                    treble=-2,
                    format=ext,
                    rate=44100,
                )
            )
            self.assertTrue(
                raw.startswith({"flac": b"fLaC", "wav": b"RIFF", "mp3": b"ID3"}[ext])
            )
            if ext == "wav":
                with wave.open(io.BytesIO(raw)) as f:
                    self.assertEqual(f.getframerate(), 44100)
        self.assertEqual(store.asset(self.name).read_bytes(), self.source)

    @unittest.skipUnless(media.FF, "FFmpeg absent")
    def test_all_ratios(self):
        buf = io.BytesIO()
        Image.new("RGB", (320, 240), "#374683").save(buf, "JPEG")
        image = store.put(media.ingest(buf.getvalue(), "jpg"), "jpg")
        for ratio, (width, height) in composition.RATIOS.items():
            content = composition.slideshow(
                {
                    "images": [image, image],
                    "ratio": ratio,
                    "audio": self.name,
                    "background": "Pearl",
                    "fade": True,
                    "captions": [{"start": 0, "end": 1, "text": "एक"}],
                    "intro": "hello",
                    "brand": "test",
                }
            )
            self.assertEqual(content[4:8], b"ftyp")
            path = store.ROOT / "review.mp4"
            path.write_bytes(content)
            probe = subprocess.run(
                [str(media.FF), "-i", str(path), "-vframes", "1", "-f", "null", "-"],
                capture_output=True,
                check=True,
            )
            self.assertIn(f"{width}x{height}".encode(), probe.stderr)
            self.assertIn(b"Audio: aac", probe.stderr)
            self.assertIn(b"Video: h264", probe.stderr)
            self.assertGreater(len(media.ingest(content)), 48000)

    def test_timeline_bounds_and_silence(self):
        dest = store.ROOT / "timeline.wav"
        duration = media.render_timeline(
            [{"file": self.name, "at": 24000, "n": 12000}, {"at": 0, "n": 6000}], dest
        )
        self.assertEqual(duration, 0.75)
        with wave.open(str(dest)) as clip:
            self.assertEqual(clip.getnframes(), 18000)
        for offset, length in [(-10, 10), (40000, 9000), (0, 0)]:
            with self.assertRaises(media.MediaError):
                media.render_timeline(
                    [{"file": self.name, "at": offset, "n": length}], dest
                )

    def test_invalid_video(self):
        with self.assertRaises(media.MediaError):
            composition.inspect_clip(b"not an mp4")
        with self.assertRaises(media.MediaError):
            composition.clip({"file": self.name, "start": 0, "end": 1})

    def test_assets_are_pinned_to_the_server(self):
        self.assertEqual(studio.MEDIA_VERSION, 2)
        self.assertIn("/encoder.js", studio.ASSETS)
        self.assertIn("clip", composition.RENDERERS)
        self.assertIn("slideshow", composition.RENDERERS)
        with patch.object(Path, "read_bytes", return_value=b"unrelated future release"):
            self.assertIn(b"self.onmessage", studio.ASSETS["/encoder.js"][0])
