import base64, http.client, json, os, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
import studio, store, media, providers


class Api(unittest.TestCase):
    def test_private_server(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(store, "ROOT", Path(tmp) / "test"),
        ):
            f = Path(tmp) / "owner"
            f.write_text("test-owner-only-123")
            f.chmod(0o600)
            with (
                patch.dict(os.environ, STUDIO_PASSWORD_FILE=str(f)),
                studio.Studio(0) as server,
            ):
                t = threading.Thread(target=server.serve_forever, daemon=True)
                t.start()
                try:
                    addr = "127.0.0.1:" + str(server.server_port)

                    def post(op, auth=True, url="work"):
                        headers = {
                            "X-Voice-Studio": "1",
                            "Origin": "http://" + addr,
                            "Content-Type": "application/json",
                        }
                        if auth:
                            headers["Authorization"] = (
                                "Basic "
                                + base64.b64encode(
                                    b"studio:test-owner-only-123"
                                ).decode()
                            )
                        conn = http.client.HTTPConnection(addr, timeout=5)
                        conn.request("POST", "/api/" + url, json.dumps(op), headers)
                        result = conn.getresponse()
                        data = json.loads(result.read())
                        conn.close()
                        return result.status, data

                    self.assertEqual(post(dict(op="read"), False)[0], 401)
                    self.assertEqual(
                        post(dict(op="save", item=dict(title="T", kind="task")))[0], 200
                    )
                    self.assertEqual(post(dict(op="read"))[1]["items"][0]["title"], "T")
                    self.assertEqual(
                        post(dict(op="save", item=dict(id=1, rev=0)))[0], 409
                    )
                    self.assertEqual(post(dict(op="list"), url="catalog")[0], 200)
                    chat_list = dict(op="list", space=1)
                    self.assertEqual(post(chat_list, False, "chat")[0], 401)
                    self.assertEqual(
                        post(chat_list, url="chat"), (200, {"rows": [], "more": False})
                    )
                    invalid = dict(
                        op="search",
                        space=1,
                        mode="Web search",
                        queries=["test"],
                        confirmed=False,
                    )
                    self.assertEqual(post(invalid, url="chat")[0], 400)
                    self.assertEqual(
                        post(dict(chat_list, term="x" * 200001), url="chat")[0], 400
                    )
                    self.assertEqual(
                        post(
                            dict(
                                op="save",
                                item=dict(
                                    title="X",
                                    kind="note",
                                    meta={"url": "javascript:bad"},
                                ),
                            )
                        )[0],
                        400,
                    )
                    store.query(
                        "save", dict(id="prefs", rev=0, data={"disabled": True})
                    )
                    self.assertEqual(post({}, url="voices")[0], 403)
                finally:
                    server.shutdown()
                    t.join()

    def test_local_offline(self):
        with (
            patch.dict(os.environ, STUDIO_OLLAMA_MODEL="test-model"),
            patch("http.client.HTTPConnection") as http,
        ):
            http.return_value.request.side_effect = TimeoutError()
            with self.assertRaises(media.MediaError):
                providers.local_write(
                    dict(model="test-model", confirmed=True, text="Sample")
                )
            http.return_value.request.assert_called_once()

    def test_pitch(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(store, "ROOT", Path(tmp)),
        ):
            f = store.put(media.wav(bytes(96000)), "wav")
            raw, _ = media.process(dict(file=f, pitch=3, format="wav"))
            self.assertLess(abs(len(raw) - 96000), 6000)

    def test_normalized_podcast(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(store, "ROOT", Path(tmp)),
        ):
            file = store.put(media.wav(bytes(112800)), "wav")
            for rate in (16000, 24000, 44100, 48000):
                for ext in ("mp3", "flac", "wav"):
                    blob, _ = media.process(
                        dict(file=file, rate=rate, format=ext, normalize=True)
                    )
                    self.assertGreater(len(blob), 500)

    def test_local_semantic_review(self):
        with (
            patch.dict(os.environ, STUDIO_OLLAMA_EMBED_MODEL="fixture"),
            patch("http.client.HTTPConnection") as http,
        ):
            body = dict(texts=["query", "a", "b"], model="fixture")
            with self.assertRaises(ValueError):
                providers.rank_local(body)
            http.assert_not_called()
            reply = http.return_value.getresponse.return_value
            reply.status = 200
            reply.read.return_value = b'{"embeddings":[[1,0],[0,1],[2,0]]}'
            self.assertEqual(
                providers.rank_local(dict(**body, confirmed=True))["order"], [1, 0]
            )
            reply.read.return_value = b'{"embeddings":[[1,0],[0,1],[2]]}'
            with self.assertRaises(media.MediaError):
                providers.rank_local(dict(**body, confirmed=True))
