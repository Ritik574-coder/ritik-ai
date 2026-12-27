"""Profile a bounded local sample. Never retain row values."""

import csv, io, json, re
from collections import Counter
from media import MediaError


def parquet(raw):
    # Only the leading FileMetaData fields (version, schema and row count).
    if (
        raw[:4] != b"PAR1"
        or raw[-4:] != b"PAR1"
        or int.from_bytes(raw[-8:-4], "little") != len(raw) - 12
    ):
        raise ValueError
    buf = io.BytesIO(raw[4:-8])

    def byte():
        b = buf.read(1)
        if not b:
            raise ValueError
        return b[0]

    def varint():
        value = 0
        for shift in range(0, 70, 7):
            b = byte()
            value |= (b & 127) << shift
            if b < 128:
                return value
        raise ValueError

    def read(code, depth):
        if depth > 12:
            raise ValueError
        if code in (1, 2):
            return code == 1
        if code == 3:
            return byte()
        if code in (4, 5, 6):
            n = varint()
            return (n >> 1) ^ -(n & 1)
        if code == 8:
            n = varint()
            if n > 4096:
                raise ValueError
            return buf.read(n).decode()
        if code in (9, 10):
            tag = byte()
            n = tag >> 4
            if n == 15:
                n = varint()
            if n > 513:
                raise ValueError
            return [read(tag & 15, depth + 1) for _ in range(n)]
        if code == 12:
            obj = {}
            key = 0
            while tag := byte():
                key = key + (tag >> 4) if tag >> 4 else read(4, depth + 1)
                obj[key] = read(tag & 15, depth + 1)
                if depth == 0 and key == 3:
                    return obj
            return obj
        raise ValueError

    data = read(12, 0)
    types = [
        "boolean",
        "int32",
        "int64",
        "int96",
        "float",
        "double",
        "bytes",
        "fixed bytes",
    ]
    columns = [
        dict(name=c[4], type=types[c[1]])
        for c in data[2][1:]
        if 1 in c and 0 <= c[1] < 8
    ]
    if not columns or data[3] < 0:
        raise ValueError
    return dict(total=data[3], columns=columns, sample=0)


def strict_json(text, precise=False):
    """Reject ambiguous duplicate fields and non-finite values in JSON samples."""
    import math

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError
        return obj

    def number(value):
        result = float(value)
        if precise:
            from decimal import Decimal

            if Decimal(value) != Decimal(str(result)):
                raise ValueError
        if not math.isfinite(result):
            raise ValueError
        return result

    return json.loads(
        text, object_pairs_hook=unique, parse_constant=number, parse_float=number
    )


def profile(raw, ext, truncated=False, include_rows=False):
    try:
        if ext == "parquet":
            return parquet(raw)
        if truncated:
            if b"\n" not in raw:
                raise MediaError("No complete line in the bounded sample.")
            raw = raw.rsplit(b"\n", 1)[0]
        text = raw.decode("utf-8-sig")
        if "\x00" in text:
            raise ValueError
        if ext == "csv":
            reader = csv.DictReader(io.StringIO(text), strict=True)
            if len(set(reader.fieldnames or [])) != len(reader.fieldnames or []) or any(
                not key.strip() for key in reader.fieldnames or []
            ):
                raise ValueError
            records = reader
        elif ext == "jsonl":
            records = (strict_json(line) for line in io.StringIO(text) if line.strip())
        elif ext == "json":
            if truncated:
                raise MediaError("For JSON over 1 MB, export a JSONL sample.")
            records = strict_json(text)
            if isinstance(records, dict):
                records = [records]
        else:
            raise ValueError
        sample = []
        names = {}
        for r in records:
            if (
                not isinstance(r, dict)
                or not r
                or any(not k or len(k) > 160 for k in r)
            ):
                raise ValueError
            names.update(dict.fromkeys(r))
            if len(names) > 150:
                raise MediaError("Profile up to 150 columns at a time.")
            sample.append(r)
            if len(sample) >= 500:
                break
        if not sample:
            raise ValueError
        if include_rows:
            return sample
        result = []
        for name in names:
            values = [r[name] for r in sample if r.get(name) not in (None, "")]
            distinct = len(
                {json.dumps(v, sort_keys=True, allow_nan=False) for v in values}
            )
            kinds = Counter(
                "integer"
                if re.fullmatch(r"-?\d+", str(v))
                else "number"
                if re.fullmatch(r"-?\d+\.\d+", str(v))
                else type(v).__name__
                for v in values
            )
            result.append(
                dict(
                    name=name,
                    type="/".join(sorted(kinds)) or "unknown",
                    nulls=len(sample) - len(values),
                    duplicates=len(values) - distinct,
                    distinct=distinct,
                    candidate=distinct == len(sample),
                )
            )
        return dict(
            columns=result,
            sample=len(sample),
            duplicates=len(sample)
            - len({json.dumps(v, sort_keys=True) for v in sample}),
            completeness=round(
                100 * (1 - sum(c["nulls"] for c in result) / len(sample) / len(names)),
                2,
            ),
        )
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RecursionError,
        OverflowError,
        csv.Error,
    ):
        raise MediaError(
            "Invalid dataset sample. Check encoding, column names and format."
        )


def reconcile(d):
    """Compare two transient samples. Never interpolate or evaluate rule text."""
    from decimal import Decimal, InvalidOperation
    import operator

    left, right = d["samples"]

    def records(x):
        if x["ext"] not in ("csv", "jsonl", "json") or len(x["text"]) > 500000:
            raise ValueError
        return profile(x["text"].encode(), x["ext"], x["truncated"], True)

    a, b = records(left), records(right)

    def keys(items, key):
        if not key or not any(key in r for r in items):
            raise MediaError("Check the column names.")
        return Counter(str(r[key]) for r in items if r.get(key) not in (None, ""))

    source = keys(a, d["left"])
    target = keys(b, d["right"])
    result = {
        "Source rows": len(a),
        "Reference rows": len(b),
        "Missing source keys": len(a) - sum(source.values()),
        "Repeated reference keys": sum(target.values()) - len(target),
        "Unmatched source rows": sum(n for k, n in source.items() if k not in target),
        "Unused reference keys": len(target.keys() - source.keys()),
        "Key count differences": sum(
            source[k] != target[k] for k in source.keys() | target.keys()
        ),
    }
    if d.get("column"):
        column = d["column"]
        if not any(column in r for r in a):
            raise MediaError("No such numeric source column.")
        compare = {
            "at least": operator.ge,
            "at most": operator.le,
            "equal": operator.eq,
        }[d["operator"]]
        try:
            threshold = Decimal(d["value"])
            if not threshold.is_finite():
                raise InvalidOperation
        except InvalidOperation:
            raise MediaError("Enter a finite numeric target.")
        failed = 0
        for row in a:
            try:
                value = Decimal(str(row.get(column)))
                if not value.is_finite() or not compare(value, threshold):
                    failed += 1
            except InvalidOperation:
                failed += 1
        result["Business rule failures including null or invalid"] = failed
    return result
