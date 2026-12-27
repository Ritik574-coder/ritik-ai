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
import store
import workspace


class Quality(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(store, "ROOT", root))
        p = profiling.profile(b"id,amount\n1,10\n2,15\n", "csv")
        self.key = workspace.command(
            dict(
                op="save",
                item=dict(
                    kind="dataset", title="Invoices", meta={"profile": json.dumps(p)}
                ),
            )
        )["id"]
        self.rules = dict(
            revision=0,
            rev=1,
            completeness=100,
            freshness_hours=12,
            reject_extra=True,
            columns=[
                dict(name="id", expected="text", required=True, distinct_values=True),
                dict(
                    name="amount",
                    expected="number",
                    lower_bound="0",
                    upper_bound="20.99",
                    required=True,
                    distinct_values=False,
                ),
            ],
        )
        self.sample = dict(
            revision=1,
            rev=1,
            ext="csv",
            modified=time.time() * 1000,
            truncated=False,
            text="id,amount\nprivate-one,15\nprivate-two,20.99\n",
            request=str(uuid.uuid4()),
        )

    def call(self, op, **data):
        return workspace.command(dict(op=op, id=self.key, **data))

    def test_contract_history_privacy_and_idempotency(self):
        self.assertEqual(self.call("quality-save", **self.rules)["revision"], 1)
        run = self.call("quality-run", **self.sample)
        self.assertEqual(run, self.call("quality-run", **self.sample))
        self.rules.update(revision=1, completeness=70)
        self.call("quality-save", **self.rules)
        detail = self.call("quality", **run)
        self.assertEqual(detail["contract"]["completeness"], 100)
        self.assertEqual(detail["result"]["passed"], len(detail["result"]["checks"]))
        self.assertEqual(len(detail["history"]), 1)
        self.assertEqual(self.call("quality")["contract"]["revision"], 2)
        with self.assertRaises(store.Conflict):
            self.call("quality-run", **self.sample)
        with store.database() as db:
            self.assertNotIn("private-one", "".join(db.iterdump()))
            self.assertFalse(db.execute("pragma foreign_key_check").fetchall())

    def test_rejections_and_rollbacks(self):
        self.rules["columns"][1]["lower_bound"] = "21"
        with self.assertRaises(media.MediaError):
            self.call("quality-save", **self.rules)
        self.assertIsNone(self.call("quality")["contract"])
        self.rules["columns"][1]["lower_bound"] = "0"
        self.call("quality-save", **self.rules)
        self.sample.update(
            text="id,amount,extra\nA,-1,x\nA,NaN,y\n,,z\n,,z", modified=1
        )
        report = self.call("quality", **self.call("quality-run", **self.sample))
        failures = {x["label"] for x in report["result"]["checks"] if not x["passed"]}
        self.assertEqual(
            failures,
            {
                "id · required",
                "id · unique",
                "amount · range",
                "amount · number",
                "amount · required",
                "Duplicate rows",
                "Additional columns",
                "File freshness",
                "Completeness",
            },
        )
        self.sample.update(request=str(uuid.uuid4()), text="id\nX")
        report = self.call("quality", **self.call("quality-run", **self.sample))
        self.assertIn(
            "Expected columns",
            [x["label"] for x in report["result"]["checks"] if not x["passed"]],
        )

    def test_scope_and_retention(self):
        self.call("quality-save", **self.rules)
        sid = workspace.command(
            dict(op="space", new=True, name="Other", zone="UTC", hours="09:00–17:00")
        )["id"]
        with self.assertRaises(media.MediaError):
            self.call("quality", space=sid)
        for i in range(103):
            self.sample.update(request=str(uuid.uuid4()))
            self.call("quality-run", **self.sample)
        self.assertEqual(len(self.call("quality")["history"]), 30)
        with store.database() as db:
            self.assertEqual(
                db.execute("SELECT count(*) FROM quality_runs").fetchone()[0], 100
            )
        self.call("save", item=dict(id=self.key, rev=1, archived=True))
        with self.assertRaises(media.MediaError):
            self.call("quality")
        self.call("delete", rev=2)
        with store.database() as db:
            for table in ("quality_contracts", "quality_columns", "quality_runs"):
                self.assertEqual(
                    db.execute("SELECT count(*) FROM " + table).fetchone()[0], 0
                )

    def test_typed_values(self):
        for value, kind in [
            ("2027-02-29", "date"),
            ("2026-00-02T10:30", "timestamp"),
            ("1_000", "number"),
            ("nan", "number"),
            (True, "integer"),
            ("12.1", "integer"),
        ]:
            self.assertFalse(quality.correct_type(value, kind))
        for value, kind in [
            ("2028-02-29", "date"),
            ("2026-02-02T10:30Z", "timestamp"),
            ("false", "boolean"),
            ("2.55e4", "number"),
            (12, "integer"),
            ({}, "object"),
            ([], "array"),
        ]:
            self.assertTrue(quality.correct_type(value, kind))

    def test_invalid_json_and_numeric_distinctness(self):
        for raw in (
            b'{"id":1,"id":2}',
            b'{"x":NaN}',
            b'{"x":1e888}',
            b'{"x":{"a":1,"a":2}}',
        ):
            with self.assertRaises(media.MediaError):
                profiling.profile(raw, "json")
        with self.assertRaises(media.MediaError):
            profiling.profile(b'{"id": 1}', "jsonl", truncated=True)
        self.rules["columns"][1]["distinct_values"] = True
        self.call("quality-save", **self.rules)
        self.sample.update(text="id,amount\nx,20\ny,20.0\nz,2e1")
        result = self.call("quality", **self.call("quality-run", **self.sample))[
            "result"
        ]
        self.assertEqual(
            [x["detail"] for x in result["checks"] if not x["passed"]],
            ["2 repeats among non-null values"],
        )
