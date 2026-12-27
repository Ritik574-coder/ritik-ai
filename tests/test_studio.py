"""Smoke tests. No Sarvam keys, accounts or internet needed."""

import io, json, sys, base64, wave, unittest, http.client, threading
from pathlib import Path
from unittest.mock import patch
from email.parser import BytesParser

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import studio

VOICE = "svc-efb9cac0-c63d-433a-9903-b3f0b0865b2b"
KEY = "fake-key-only-for-tests"


def silence(seconds=12):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setparams((1, 2, 24000, 0, "NONE", "PCM"))
        f.writeframes(bytes(seconds * 48000))
    return buf.getvalue()


def encoded(n=12):
    return base64.b64encode(silence(n)).decode()


class Core(unittest.TestCase):
    def test_mp3(self):
        audio = studio.mp3(silence(5))
        self.assertTrue(79000 < len(audio) < 85000)
        self.assertEqual(audio[0], 255)

    def test_reference_limits(self):
        for n in [5, 12, 15]:
            self.assertEqual(len(studio.read_wav(silence(n), True)), n * 48000)
        for bad in [silence(1), silence(16), b"a", b""]:
            with self.assertRaises(studio.Problem):
                studio.read_wav(bad, True)

    def test_multipart(self):
        mime, body = studio.multipart(
            {"text": "नमस्ते", "language_code": "hi-IN"}, ("file", silence())
        )
        parsed = BytesParser().parsebytes(
            b"Content-Type: " + mime.encode() + b"\r\n\r\n" + body
        )
        self.assertTrue(parsed.is_multipart())
        parts = parsed.get_payload()
        self.assertEqual(parts[0].get_payload(decode=True).decode(), "नमस्ते")
        self.assertEqual(parts[2].get_payload(decode=True), silence())
        self.assertEqual(parts[2].get_content_type(), "audio/wav")

    @patch.object(studio.http.client, "HTTPSConnection")
    def test_no_retry_or_external_errors(self, https):
        conn = https.return_value
        for code in [302, 400, 401, 402, 403, 404, 422, 429, 500]:
            conn.getresponse.return_value.status = code
            conn.getresponse.return_value.read.return_value = KEY.encode()
            with self.assertRaises(studio.Problem) as e:
                studio.sarvam(KEY, "/voices")
            self.assertNotIn(KEY, str(e.exception))
        self.assertEqual(conn.request.call_count, 9)
        conn.request.side_effect = TimeoutError()
        with self.assertRaises(studio.Problem) as e:
            studio.sarvam(KEY, "/voices/clone", {"text": "test"})
        self.assertIn("internet", str(e.exception))
        self.assertEqual(conn.request.call_count, 10)
        self.assertEqual(https.call_args.args[0], "api.sarvam.ai")


class LocalServer(unittest.TestCase):
    def setUp(self):
        import tempfile, store

        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(store, "ROOT", Path(temp)))
        self.remote = self.enterContext(patch.object(studio, "sarvam"))
        # Join every request before replacing the mock or removing the store.
        server = self.enterContext(studio.Studio(0))
        self.server = server
        server.daemon_threads = False
        thread = threading.Thread(
            target=server.serve_forever, args=(0.05,), daemon=True
        )
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.addr = "127.0.0.1:" + str(server.server_port)

    def call(self, path, payload=None, **headers):
        con = http.client.HTTPConnection(self.addr, timeout=30)
        hdr = {
            "Origin": "http://" + self.addr,
            "X-Voice-Studio": "1",
            "X-Sarvam-Key": KEY,
            "Content-Type": "application/json",
            **headers,
        }
        try:
            con.request(
                "GET" if payload is None else "POST",
                path,
                payload if isinstance(payload, bytes) else json.dumps(payload),
                hdr,
            )
            res = con.getresponse()
            body = res.read()
        finally:
            con.close()
        self.assertEqual(res.headers.get("Cache-Control"), "no-store")
        self.assertNotIn(KEY.encode(), body)
        return res.status, body

    def test_assets(self):
        for name in studio.STATIC:
            self.assertEqual(self.call(name)[0], 200)
        for name in ["/../studio.py", "/api/source", "/package.json", "/studio.py"]:
            self.assertEqual(self.call(name)[0], 404)

    def test_security(self):
        for change in [
            {"Host": "example.com"},
            {"Origin": "https://rogue.invalid"},
            {"X-Voice-Studio": ""},
        ]:
            self.assertEqual(self.call("/api/voices", {}, **change)[0], 403)
        self.assertEqual(self.call("/api/source", {})[0], 403)
        self.assertEqual(self.call("/api/voices", {}, **{"X-Sarvam-Key": ""})[0], 400)
        self.remote.assert_not_called()

    def test_source_not_configured(self):
        with patch.object(studio, "SOURCE", None):
            self.assertEqual(
                self.call(
                    "/api/source",
                    {},
                    **{"X-Clip-Access": self.server.clip_key},
                )[0],
                404,
            )

    def test_list(self):
        self.remote.return_value = {
            "data": {
                "voices": [
                    {
                        "id": VOICE,
                        "name": "Ritik",
                        "created_by_email": "private",
                        "language": "en-IN",
                        "status": "active",
                    }
                ],
                "total": 1,
            }
        }
        status, body = self.call("/api/voices", {})
        self.assertEqual(status, 200)
        self.assertNotIn(b"private", body)
        self.assertEqual(json.loads(body)["voices"][0]["id"], VOICE)

    def test_create(self):
        self.remote.return_value = {"data": {"voice_id": VOICE, "status": "saved"}}
        data = {"consent": True, "name": "Test", "clip": encoded(), "language": "hi-IN"}
        status, body = self.call("/api/create", data)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["id"], VOICE)
        self.assertEqual(self.remote.call_args.args[1], "/voices/create")
        self.assertEqual(self.remote.call_args.args[3], ("file", silence()))

    def test_saved_and_inline(self):
        for field, src in [
            ("audio", {"voice": VOICE}),
            ("audio_b64", {"clip": encoded()}),
        ]:
            self.remote.return_value = {field: encoded(1)}
            status, body = self.call(
                "/api/speech",
                {
                    "consent": True,
                    **src,
                    "language": "hi-IN",
                    "text": "नमस्ते",
                    "pace": 1.1,
                },
            )
            self.assertEqual(status, 200)
            self.assertEqual(body, bytes(48000))
            _, path, fields, upload = self.remote.call_args.args
            self.assertEqual(path, "/voices/clone")
            self.assertEqual(fields["language_code"], "hi-IN")
            self.assertEqual(fields["speech_sample_rate"], 24000)
            if "voice" in src:
                self.assertEqual(fields["voice_id"], VOICE)
                self.assertIsNone(upload)
            else:
                self.assertNotIn("voice_id", fields)
                self.assertEqual(upload, ("ref_audio", silence()))

    def test_invalid_input(self):
        body = {"consent": True, "language": "en-IN", "text": "Hi", "voice": VOICE}
        for v in [
            {"clip": encoded()},
            {"text": "x" * 1001},
            {"voice": None},
            {"consent": False},
            {"pace": 3},
            {"language": "zz"},
        ]:
            self.assertEqual(self.call("/api/speech", {**body, **v})[0], 400)
        self.remote.assert_not_called()

    def test_mp3_endpoint(self):
        status, body = self.call("/api/mp3", silence(1))
        self.assertEqual(status, 200)
        self.assertTrue(len(body) > 12000)
        self.remote.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
