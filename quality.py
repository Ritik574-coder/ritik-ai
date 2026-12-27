"""Versioned quality checks shared by samples and streaming scans."""

import json
import math
import re
import uuid
from decimal import Decimal, InvalidOperation

import profiling
import store
from media import MediaError


def require(condition, message="Check the quality rules."):
    if not condition:
        raise MediaError(message)


def bound(value):
    if value in ("", None):
        return None
    require(
        isinstance(value, str)
        and re.fullmatch(
            r"[+-]?(?:[0-9]{1,40}(?:\.[0-9]{0,30})?|\.[0-9]{1,30})", value
        ),
        "Use finite decimal bounds.",
    )
    return value


def flag(value):
    require(type(value) in (bool, int) and value in (0, 1))
    return int(value)


def current(db, key, revision=None):
    row = db.execute(
        "SELECT * FROM quality_contracts WHERE dataset=? AND (? IS NULL OR revision=?) ORDER BY revision DESC LIMIT 1",
        (key, revision, revision),
    ).fetchone()
    if not row:
        return None
    return dict(
        **dict(row),
        columns=[
            dict(c)
            for c in db.execute(
                "SELECT name,expected,required,distinct_values,lower_bound,upper_bound FROM quality_columns WHERE dataset=? AND revision=? ORDER BY ordinal",
                (key, row["revision"]),
            )
        ],
    )


def register(db, item, data, now, revision):
    key = item["id"]
    p = json.loads(item["meta"].get("profile") or "{}")
    require(
        p.get("sample") and 1 <= len(p["columns"]) <= 150,
        "Profile a CSV, JSON or JSONL file to register a schema.",
    )
    columns = data["columns"]
    require(isinstance(columns, list) and len(columns) == len(p["columns"]))
    require(
        len({c["name"] for c in p["columns"]}) == len(columns),
        "The registered profile has repeated columns.",
    )
    coverage = float(data["completeness"])
    hours = float(data["freshness_hours"])
    require(
        0 <= coverage <= 100 and 0 < hours <= 876000,
        "Check completeness and freshness targets.",
    )
    db.execute(
        "INSERT INTO quality_contracts VALUES(?,?,?,?,?,?,?)",
        (key, revision, now, item["rev"], coverage, hours, flag(data["reject_extra"])),
    )
    for i, (rule, observed) in enumerate(zip(columns, p["columns"])):
        require(
            isinstance(rule, dict)
            and rule["name"] == observed["name"]
            and 0 < len(rule["name"]) <= 160
        )
        expected = rule["expected"]
        require(
            expected
            in (
                "any",
                "integer",
                "number",
                "text",
                "boolean",
                "date",
                "timestamp",
                "object",
                "array",
            ),
            "Select a supported type.",
        )
        lo, hi = bound(rule.get("lower_bound")), bound(rule.get("upper_bound"))
        if lo is not None or hi is not None:
            require(
                expected in ("integer", "number"),
                "Bounds require a numeric column type.",
            )
        if lo is not None and hi is not None:
            require(Decimal(lo) <= Decimal(hi), "Minimum exceeds maximum.")
        db.execute(
            "INSERT INTO quality_columns VALUES(?,?,?,?,?,?,?,?,?)",
            (
                key,
                revision,
                i,
                rule["name"],
                expected,
                flag(rule["required"]),
                flag(rule["distinct_values"]),
                lo,
                hi,
            ),
        )
    db.execute(
        "DELETE FROM quality_contracts WHERE dataset=? AND revision<=? AND NOT EXISTS(SELECT 1 FROM quality_runs WHERE dataset=? AND revision=quality_contracts.revision)",
        (key, revision - 30, key),
    )
    return {"revision": revision}


def correct_type(value, expected):
    from datetime import date, datetime

    if expected == "any":
        return True
    if expected == "text":
        return isinstance(value, str)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "boolean":
        return (
            isinstance(value, bool)
            or isinstance(value, str)
            and value.lower() in ("true", "false")
        )
    if expected in ("date", "timestamp"):
        if not isinstance(value, str):
            return False
        try:
            if expected == "date":
                return bool(
                    re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
                    and date.fromisoformat(value)
                )
            return bool(
                re.match(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", value)
                and datetime.fromisoformat(value)
            )
        except ValueError:
            return False
    if type(value) not in (int, float, str) or len(str(value)) > 128:
        return False
    if expected == "integer":
        return bool(re.fullmatch(r"[+-]?[0-9]+", str(value)))
    try:
        return "_" not in str(value) and Decimal(str(value)).is_finite()
    except InvalidOperation:
        return False


def evaluate(contract, data, now):
    ext = data["ext"]
    require(ext in ("jsonl", "csv", "json") and isinstance(data["text"], str))
    raw = data["text"].encode()
    require(0 < len(raw) <= 1000000, "Choose up to 1 MB of sample data.")
    require(type(data["truncated"]) is bool)
    sample = profiling.profile(raw, ext, data["truncated"], True)
    modified = float(data["modified"]) / 1000
    require(math.isfinite(modified) and modified >= 0)
    seen = set()

    def repeated(index, value):
        key = (index, value)
        if key in seen:
            return True
        seen.add(key)
        return False

    return score(
        contract,
        sample,
        now,
        modified,
        repeated,
        data["truncated"] or len(sample) == 500,
    )


def identity(value, expected, valid):
    if valid and expected in ("integer", "number"):
        number = Decimal(str(value))
        if not number:
            return "n0"
        # Strip insignificant zeros without rounding to Decimal's default precision.
        sign, digits, exponent = number.as_tuple()
        raw = "".join(map(str, digits))
        trimmed = raw.rstrip("0")
        return f"n{sign}:{trimmed}:{exponent + len(raw) - len(trimmed)}"
    if valid and expected == "boolean":
        return "b" + str(value).lower()
    return "v" + json.dumps(value, sort_keys=True, allow_nan=False)


def score(contract, records, now, modified, repeated, partial):
    columns = contract["columns"]
    names = {c["name"] for c in columns}
    actual = set()
    counts = [dict(present=0, invalid=0, duplicates=0, outside=0) for c in columns]
    limits = [
        (
            Decimal(c["lower_bound"]) if c["lower_bound"] is not None else None,
            Decimal(c["upper_bound"]) if c["upper_bound"] is not None else None,
        )
        for c in columns
    ]
    total = duplicates = 0
    for row in records:
        total += 1
        actual.update(row)
        duplicates += repeated(-1, json.dumps(row, sort_keys=True, allow_nan=False))
        for i, col in enumerate(columns):
            value = row.get(col["name"])
            if value in (None, ""):
                continue
            stat = counts[i]
            stat["present"] += 1
            expected = col["expected"]
            valid = correct_type(value, expected)
            if col["distinct_values"]:
                stat["duplicates"] += repeated(i, identity(value, expected, valid))
            lo, hi = limits[i]
            if not valid:
                stat["invalid"] += 1
            elif lo is not None or hi is not None:
                number = Decimal(str(value))
                if (lo is not None and number < lo) or (hi is not None and number > hi):
                    stat["outside"] += 1

    require(total, "The file has no data rows.")
    checks = []

    def check(name, passed, detail):
        checks.append(dict(label=name, passed=bool(passed), detail=detail))

    missing = names - actual
    check("Expected columns", not missing, ", ".join(sorted(missing)) or "All present")
    extra = actual - names
    check(
        "Additional columns",
        not extra or not contract["reject_extra"],
        ", ".join(sorted(extra)) or "None",
    )
    age = (now - modified) / 3600
    check(
        "File freshness",
        0 <= age <= contract["freshness_hours"],
        f"{age:.2f} hours since modification · limit {contract['freshness_hours']:g} h",
    )
    check("Duplicate rows", not duplicates, f"{duplicates} repeats")
    for col, stat in zip(columns, counts):
        name = col["name"]
        if name not in actual:
            continue
        if col["required"]:
            count = total - stat["present"]
            check(name + " · required", not count, f"{count} missing")
        if col["expected"] != "any":
            check(
                name + " · " + col["expected"],
                not stat["invalid"],
                f"{stat['invalid']} invalid of {stat['present']} present",
            )
        if col["distinct_values"]:
            check(
                name + " · unique",
                not stat["duplicates"],
                f"{stat['duplicates']} repeats among non-null values",
            )
        lo, hi = col["lower_bound"], col["upper_bound"]
        if lo is not None or hi is not None:
            check(
                name + " · range",
                not stat["outside"],
                f"{stat['outside']} outside [{lo or '−∞'}, {hi or '∞'}] among valid numbers",
            )
    coverage = 100 * sum(c["present"] for c in counts) / (total * len(names))
    check(
        "Completeness",
        coverage >= contract["completeness"],
        f"{coverage:.2f}% of registered cells · minimum {contract['completeness']:g}%",
    )
    return dict(
        rows=total,
        partial=partial,
        checks=checks,
        passed=sum(c["passed"] for c in checks),
    )


def command(db, item, data, now):
    key = item["id"]
    contract = current(db, key)
    revision = contract["revision"] if contract else 0
    if data["op"] == "quality":
        history = [
            dict(
                id=r["id"],
                created=r["created"],
                revision=r["revision"],
                passed=r["passed"],
                total=r["total"],
                rows=r["rows"],
                full=bool(r["full"]),
            )
            for r in db.execute(
                """SELECT id,created,revision,json_extract(result,'$.full') AS full,json_extract(result,'$.passed') AS passed,
            json_array_length(result,'$.checks') AS total,json_extract(result,'$.rows') AS rows FROM quality_runs WHERE dataset=? ORDER BY id DESC LIMIT 30""",
                (key,),
            )
        ]
        out = dict(contract=contract, history=history)
        if data.get("run"):
            row = db.execute(
                "SELECT * FROM quality_runs WHERE dataset=? AND id=?",
                (key, data["run"]),
            ).fetchone()
            require(row, "Choose an existing run.")
            out.update(
                result=json.loads(row["result"]),
                created=row["created"],
                contract=current(db, key, row["revision"]),
            )
        return out
    if item["rev"] != data["rev"] or data["revision"] != revision:
        raise store.Conflict
    if data["op"] == "quality-save":
        return register(db, item, data, now, revision + 1)
    require(contract, "Save a schema before running checks.")
    request = str(uuid.UUID(data["request"]))
    row = db.execute(
        "SELECT * FROM quality_runs WHERE request=?", (request,)
    ).fetchone()
    if row:
        require(row["dataset"] == key and row["revision"] == revision)
        return dict(run=row["id"])
    result = evaluate(contract, data, now)
    return save_result(db, key, revision, now, request, result)


def save_result(db, key, revision, now, request, result):
    run = db.execute(
        "INSERT INTO quality_runs(dataset,revision,created,request,result) VALUES(?,?,?,?,?)",
        (key, revision, now, request, json.dumps(result)),
    ).lastrowid
    db.execute(
        "DELETE FROM quality_runs WHERE dataset=? AND id NOT IN (SELECT id FROM quality_runs WHERE dataset=? ORDER BY id DESC LIMIT 100)",
        (key, key),
    )
    db.execute(
        "DELETE FROM quality_contracts WHERE dataset=? AND revision<=? AND NOT EXISTS(SELECT 1 FROM quality_runs WHERE dataset=? AND revision=quality_contracts.revision)",
        (key, revision - 30, key),
    )
    return dict(run=run)
