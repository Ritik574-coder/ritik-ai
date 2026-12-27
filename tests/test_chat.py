"""Offline Chat tests. Provider requests terminate at spies."""

from pathlib import Path
import json, tempfile, unittest, uuid
from unittest.mock import Mock, patch
import accounts, chat, chat_providers as adapters, media, research, store


class ChatTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(store, "ROOT", Path(folder.name)))
        self.enterContext(patch.dict(adapters._KEYS, clear=True))
        self.enterContext(patch.dict(chat._EVIDENCE, clear=True))
        self.connect = self.enterContext(
            patch.object(adapters.discovery, "public_connection")
        )
        self.exchange = self.enterContext(
            patch.object(
                adapters,
                "exchange",
                return_value={
                    "choices": [{"message": {"content": "Hello"}}],
                    "usage": {"completion_tokens": 8},
                },
            )
        )
        self.sarvam = Mock(
            return_value={"choices": [{"message": {"content": "reply"}}]}
        )
        self.dummy = "dummy-testing-secret"
        self.handle = self.call("connect", provider="Gemini", key=self.dummy)["handle"]

    def call(self, op, **d):
        return chat.command({"op": op, "space": 1, **d}, {}, self.sarvam)

    def payload(self, **kwargs):
        d = dict(
            provider="Gemini",
            model="chat-fixture",
            question="नमस्ते",
            history=True,
            limit=512,
            mode="Chat",
            request=str(uuid.uuid4()),
            confirmed=True,
            handle=self.handle,
        )
        d.update(kwargs)
        return dict(**d, review=self.call("preview", **d)["review"])

    def send(self, **kwargs):
        return self.call("send", **self.payload(**kwargs))["chat"]

    def test_memory_bound_history_pagination_and_delete(self):
        cid = self.send()
        for i in range(1, 21):
            self.send(chat=cid, rev=i, question=f"ask {i}")
        h = self.call("history", chat=cid)
        self.assertTrue(h["more"])
        self.assertEqual(len(h["turns"]), 20)
        self.assertEqual(
            len(self.call("history", chat=cid, before=h["turns"][0]["id"])["turns"]), 1
        )
        self.assertEqual(len(self.call("list", term="ASK 7")["rows"]), 1)
        d = self.payload(chat=cid, rev=21)
        self.assertEqual(self.call("preview", **d)["history"], 6)
        self.assertEqual(self.call("preview", **dict(d, history=False))["history"], 0)
        self.call("rename", chat=cid, rev=21, title="Updated")
        self.assertRaises(store.Conflict, self.call, "send", **d)
        self.call("delete", chat=cid, rev=22, confirmed=True)
        self.assertEqual(self.call("list")["rows"], [])
        with store.database() as db:
            self.assertEqual(
                db.execute("select count(*) from chat_turns").fetchone()[0], 0
            )
            self.assertEqual(
                db.execute("select count(*) from chat_receipts").fetchone()[0], 21
            )

    def test_scope(self):
        cid = self.send()
        with store.database() as db:
            db.execute("insert into spaces(id,name) values(2,'Another')")
        self.assertRaises(media.MediaError, self.call, "history", space=2, chat=cid)
        self.assertRaises(
            media.MediaError,
            self.call,
            "delete",
            space=2,
            chat=cid,
            rev=1,
            confirmed=True,
        )
        self.assertEqual(self.call("list", space=2)["rows"], [])

    def test_changed_or_duplicate_message_does_not_send(self):
        d = self.payload()
        for change in [
            dict(question="Changed"),
            dict(limit=3072),
            dict(confirmed=False),
            dict(model="new"),
        ]:
            self.assertRaises(media.MediaError, self.call, "send", **{**d, **change})
        self.exchange.assert_not_called()
        self.call("send", **d)
        self.assertRaises(media.MediaError, self.call, "send", **d)
        self.exchange.assert_called_once()

    def test_failure_no_automatic_retry_or_secret_in_db(self):
        self.exchange.side_effect = OSError(self.dummy)
        d = self.payload()
        with self.assertRaises(media.MediaError) as caught:
            self.call("send", **d)
        self.assertNotIn(self.dummy, str(caught.exception))
        self.assertRaises(media.MediaError, self.call, "send", **d)
        self.exchange.assert_called_once()
        with store.database() as db:
            self.assertEqual(
                db.execute("select status from chat_receipts").fetchone()[0],
                "unconfirmed",
            )
        for file in store.ROOT.glob("studio.db*"):
            self.assertNotIn(self.dummy.encode(), file.read_bytes())
            self.assertNotIn(self.handle.encode(), file.read_bytes())

    def test_sessions_expire_disconnect_or_deny_wrong_provider(self):
        self.assertRaises(media.MediaError, adapters.secret, "Groq", self.handle)
        self.call("disconnect", provider="Gemini", handle=self.handle)
        self.assertRaises(media.MediaError, adapters.secret, "Gemini", self.handle)
        with patch.object(adapters.time, "monotonic", return_value=0):
            key = self.call("connect", provider="Groq", key=self.dummy)["handle"]
        with patch.object(adapters.time, "monotonic", return_value=14400):
            self.assertRaises(media.MediaError, adapters.secret, "Groq", key)
        self.assertNotIn(key, adapters._KEYS)

    def test_interactive_response_budgets(self):
        for cap in (256, 3072, 8000, 9500, 10000):
            self.send(limit=cap)
            data = self.exchange.call_args.args[3]
            self.assertEqual(data["max_tokens"], cap)
            self.assertIn("```flow", data["messages"][0]["content"])
            self.assertIn("```quiz", data["messages"][0]["content"])
        for cap in (True, "8000", 10001, 0, -1, 256.1):
            self.assertRaises(media.MediaError, self.payload, limit=cap)

    def test_cloud_routes_and_prompt(self):
        for provider, (host, path) in adapters.CLOUD.items():
            handle = self.call("connect", provider=provider, key=self.dummy)["handle"]
            cid = self.send(provider=provider, handle=handle, mode="Data engineering")
            self.connect.assert_called_with(host)
            _, method, route, body, headers = self.exchange.call_args.args
            self.assertEqual((method, route), ("POST", path))
            self.assertEqual(headers["Authorization"], "Bearer " + self.dummy)
            self.assertIn("backfills", body["messages"][0]["content"])
            self.assertNotIn(self.dummy, json.dumps(self.call("history", chat=cid)))
        self.assertRaises(media.MediaError, self.payload, model="../bad")
        self.assertRaises(media.MediaError, self.payload, provider="Arbitrary")

    def test_claude_messages_and_openai_completion_limit(self):
        handle = self.call("connect", provider="Claude", key=self.dummy)["handle"]
        self.exchange.return_value = {
            "content": [{"type": "text", "text": "Sample answer"}],
            "usage": {"output_tokens": 8},
        }
        cid = self.send(provider="Claude", handle=handle)
        self.connect.assert_called_with("api.anthropic.com")
        _, method, path, payload, headers = self.exchange.call_args.args
        self.assertEqual(path, "/v1/messages")
        self.assertEqual(headers["x-api-key"], self.dummy)
        self.assertEqual(payload["messages"][0]["role"], "user")
        self.assertIn("system", payload)
        self.assertEqual(self.call("history", chat=cid)["turns"][0]["tokens"], 8)
        self.exchange.return_value = {"choices": [{"message": {"content": "Answer"}}]}
        handle = self.call("connect", provider="OpenAI", key=self.dummy)["handle"]
        self.send(provider="OpenAI", handle=handle)
        payload = self.exchange.call_args.args[3]
        self.assertEqual(payload["max_completion_tokens"], 512)
        self.assertFalse(payload["store"])
        self.assertNotIn("max_tokens", payload)

    def test_saved_provider_reopen_and_deletion(self):
        keys = {}

        def fake(op, name, key=""):
            if op == "read":
                return keys.get(name)
            if op == "save":
                keys[name] = key
                return True
            return keys.pop(name, None) is not None

        with patch.object(accounts, "credential", fake):
            args = dict(provider="NVIDIA", model="example/model", key=self.dummy)
            record = self.call("save-provider", **args)
            adapters._KEYS.clear()
            data = self.call("providers")
            self.assertNotIn(self.dummy, json.dumps(data))
            self.assertEqual(data["selected"], "NVIDIA")
            handle = "saved:" + record["revision"]
            self.send(provider="NVIDIA", model=args["model"], handle=handle)
            self.assertRaises(
                media.MediaError,
                self.call,
                "save-provider",
                revision=record["revision"],
                **args,
            )
            self.assertRaises(
                media.MediaError,
                self.call,
                "delete-provider",
                provider="NVIDIA",
                revision=record["revision"],
            )
            self.call(
                "delete-provider",
                provider="NVIDIA",
                revision=record["revision"],
                confirmed=True,
            )
            self.assertFalse(keys)
            self.assertRaises(
                media.MediaError, self.send, provider="NVIDIA", handle=handle
            )
            self.assertEqual(len(self.call("list")["rows"]), 1)

    def test_failed_keyring_save_and_voice_metadata_lifecycle(self):
        with patch.object(accounts, "credential", return_value=False):
            self.assertRaises(
                media.MediaError,
                self.call,
                "save-provider",
                provider="Groq",
                key=self.dummy,
                model="demo",
            )
            self.assertNotIn("Groq", self.call("providers")["saved"])
        with patch.object(accounts, "credential", return_value=True):
            r = accounts.remember(
                "Sarvam",
                "sarvam-105b",
                self.dummy,
                voice=True,
                voices=[dict(id="example")],
            )
            self.assertEqual(accounts.voice_list(), [{"id": "example"}])
            accounts.remove("Sarvam", r["revision"])
            self.assertEqual(accounts.voice_list(), [])
            self.assertNotIn(
                self.dummy.encode(), (store.ROOT / "studio.db").read_bytes()
            )

    def test_sarvam_spending_gate(self):
        handle = self.call("connect", provider="Sarvam", key=self.dummy)["handle"]
        info = dict(
            provider="Sarvam",
            handle=handle,
            project=str(uuid.uuid4()),
            model="sarvam-105b",
        )
        self.send(**info)
        with store.database() as db:
            self.assertEqual(
                db.execute("select status from usage").fetchone()[0], "completed"
            )
            db.execute(
                "insert into docs values('prefs',1,0,?)",
                (json.dumps(dict(budget=0.0001)),),
            )
        self.assertRaises(media.MediaError, self.send, **info)
        self.sarvam.assert_called_once()

    def test_ollama_installed_only(self):
        d = dict(provider="Ollama", model="local:1")
        tags = dict(
            models=[
                dict(name="local:1"),
                dict(name="x:cloud"),
                dict(name="remote", remote_host="remote"),
            ]
        )
        self.exchange.side_effect = [
            tags,
            dict(done=True, message=dict(content="local")),
            tags,
        ]
        self.send(**d)
        self.assertRaises(
            media.MediaError, self.send, provider="Ollama", model="missing"
        )
        self.assertEqual(
            [c.args[2] for c in self.exchange.call_args_list],
            ["/api/tags", "/api/chat", "/api/tags"],
        )
        self.connect.assert_not_called()

    @patch.object(research, "lookup")
    def test_no_key_search_and_save(self, lookup):
        lookup.side_effect = lambda name, q, k: [
            ("Title", "https://example.org/" + name, "<b>abc</b>", "snippet")
        ]
        r = self.call(
            "search",
            mode="Web search",
            queries=["public"],
            confirmed=True,
            question="confidential",
        )
        self.assertEqual(len(r["sources"]), 3)
        self.assertTrue(
            all(c.args[1:] == ("public", "") for c in lookup.call_args_list)
        )
        d = dict(ticket=r["ticket"], mode="Web search")
        cid = self.call(
            "save-search",
            **d,
            confirmed=True,
            question="My notes",
            request=str(uuid.uuid4()),
        )["chat"]
        turn = self.call("history", chat=cid)["turns"][0]
        self.assertEqual(turn["provider"], "Search")
        self.assertEqual(turn["sources"]["sources"][0]["excerpt"], "abc")
        self.exchange.assert_not_called()
        self.assertRaises(
            media.MediaError, self.payload, mode="Deep research", ticket=r["ticket"]
        )
        self.send(**d)
        self.assertIn("[1]", self.exchange.call_args.args[3]["messages"][-1]["content"])

    @patch.object(research.time, "sleep")
    @patch.object(research, "lookup")
    def test_deep_research_query_review_and_brave_key_isolation(self, lookup, sleep):
        def fake(name, q, key):
            if name == "GitHub":
                raise OSError
            return [("x", "https://example.org/" + q, "text", "kind")]

        lookup.side_effect = fake
        key = self.call("connect", provider="Brave", key=self.dummy)["handle"]
        args = dict(mode="Deep research", brave=key, confirmed=True)
        for bad in [[], ["same", "Same"], ["s"], ["1", "2", "3", "4"]]:
            self.assertRaises(
                media.MediaError, self.call, "search", queries=bad, **args
            )
        lookup.assert_not_called()
        r = self.call("search", queries=["a", "b"], **args)
        self.assertEqual(len(r["sources"]), 2)
        self.assertEqual(r["failed"], ["GitHub"])
        for c in lookup.call_args_list:
            self.assertEqual(c.args[2], self.dummy if c.args[0] == "Brave" else "")
        self.assertNotIn(self.dummy, json.dumps(r))

    def test_link_filter(self):
        for bad in [
            "javascript:alert(1)",
            "file:///etc",
            "http://example.org",
            "https://127.0.0.1",
            "https://a.local",
            "https://name:pass@example.org",
            "https://example.com:8443",
            "https://example.org\\foo",
        ]:
            self.assertFalse(research.safe_url(bad))
        self.assertTrue(research.safe_url("https://example.org/a"))
