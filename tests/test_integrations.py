import tempfile, os, unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit, parse_qs
import integrations, store, workspace


class Integrations(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        root = patch.object(store, "ROOT", self.dir / "data")
        root.start()
        self.addCleanup(root.stop)

    def setting(self, name, value):
        f = self.dir / name
        f.write_text(value)
        f.chmod(0o600)
        var = patch.dict(os.environ, {name: str(f)})
        var.start()
        self.addCleanup(var.stop)

    def test_calendar(self):
        self.setting(
            "STUDIO_GOOGLE_CLIENT_FILE",
            '{"installed":{"client_id":"test-client","client_secret":"fixture"}}',
        )
        c = integrations.Calendar()
        url = c.begin(8794, 1)["url"]
        args = parse_qs(urlsplit(url).query)
        self.assertEqual(args["code_challenge_method"], ["S256"])
        self.assertNotIn("fixture", url)
        path = "/oauth/calendar?code=fixture&state=" + args["state"][0]
        with self.assertRaises(ValueError):
            c.callback(path + "x")
        with patch.object(
            integrations,
            "request",
            side_effect=[
                {"access_token": "fixture"},
                {
                    "items": [
                        {
                            "id": "1",
                            "summary": "Example",
                            "start": {"dateTime": "2027-01-02T00:00:00Z"},
                            "end": {"dateTime": "2027-01-02T01:00:00Z"},
                        },
                        {
                            "id": "2",
                            "summary": "All day",
                            "start": {"date": "2027-01-03", "timeZone": "UTC"},
                            "end": {"date": "2027-01-04", "timeZone": "UTC"},
                        },
                    ]
                },
            ],
        ) as remote:
            self.assertEqual(c.callback(path), 2)
            self.assertEqual(remote.call_count, 2)
            with self.assertRaises(ValueError):
                c.callback(path)
        events = {
            i["title"]: i["meta"]["span"]
            for i in workspace.command({"op": "read"})["items"]
        }
        self.assertEqual(events, {"Example": "Timed", "All day": "All day"})
        self.assertIn(
            "DTSTART;VALUE=DATE:20270103", workspace.command({"op": "ics"})["text"]
        )

    def test_webhook_approval(self):
        self.setting(
            "STUDIO_N8N_URL_FILE", "https://hooks.example.org/webhook/fixture-123"
        )
        self.setting("STUDIO_INBOUND_TOKEN_FILE", "a" * 32)
        workspace.command(
            dict(
                op="save",
                item=dict(
                    title="Alert",
                    status="Enabled",
                    kind="rule",
                    body="Report {title}",
                    meta={"trigger": "Webhook received", "action": "Review webhook"},
                ),
            )
        )
        data = dict(event="123", space=1, title="Example")
        with self.assertRaises(ValueError):
            integrations.incoming("Bearer wrong", data)
        with patch("discovery.public_connection") as conn:
            for _ in range(2):
                integrations.incoming("Bearer " + "a" * 32, data)
            runs = workspace.command(dict(op="read"))["runs"]
            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0]["status"], "Review")
            key = runs[0]["id"]
            self.assertEqual(
                integrations.deliver(1, key, None)["message"], "Report Example"
            )
            conn.assert_not_called()
            conn.return_value.getresponse.return_value.status = 204
            self.assertEqual(integrations.deliver(1, key, True)["status"], "Success")
            with self.assertRaises(ValueError):
                integrations.deliver(1, key, True)
            conn.return_value.request.assert_called_once()
