// Offline metadata reader for the bounded attachment slice. No row values leave this module.
const check = (value) => {
  if (!value)
    throw Error("Check the data format, UTF-8 encoding and column names.");
};
const utf8 = (b) => new TextDecoder("utf-8", { fatal: true }).decode(b);
function parquet(data) {
  const bytes = new Uint8Array(data);
  check(
    bytes.length >= 12 &&
      utf8(bytes.slice(0, 4)) === "PAR1" &&
      utf8(bytes.slice(-4)) === "PAR1" &&
      new DataView(data).getUint32(bytes.length - 8, true) ===
        bytes.length - 12,
  );
  let pos = 4,
    budget = 32000;
  const byte = () => {
    check(pos < bytes.length - 8);
    return bytes[pos++];
  };
  function variable() {
    let n = 0;
    for (let shift = 0; shift < 63; shift += 7) {
      const b = byte();
      n += (b & 127) * 2 ** shift;
      if (b < 128) {
        check(Number.isSafeInteger(n));
        return n;
      }
    }
    check(false);
  }
  function read(kind, depth) {
    check(--budget > 0 && depth < 14);
    if (kind === 1 || kind === 2) return kind === 1;
    if (kind === 3) return byte();
    if (kind >= 4 && kind <= 6) {
      const x = variable();
      return x % 2 ? -(x + 1) / 2 : x / 2;
    }
    if (kind === 8) {
      const n = variable();
      check(n <= 4096 && pos + n <= bytes.length - 8);
      const start = pos;
      pos += n;
      return utf8(bytes.subarray(start, pos));
    }
    if (kind === 9 || kind === 10) {
      const b = byte(),
        n = b >> 4 === 15 ? variable() : b >> 4;
      check(n <= 513);
      return Array.from({ length: n }, () => read(b & 15, depth + 1));
    }
    check(kind === 12);
    const object = Object.create(null);
    let field = 0,
      tag;
    while ((tag = byte())) {
      field = tag >> 4 ? field + (tag >> 4) : read(4, depth + 1);
      object[field] = read(tag & 15, depth + 1);
      if (depth === 0 && field === 3) break;
    }
    return object;
  }
  const schema = read(12, 0),
    types = [
      "boolean",
      "int32",
      "int64",
      "int96",
      "float",
      "double",
      "bytes",
      "fixed bytes",
    ];
  check(
    Array.isArray(schema[2]) &&
      Number.isSafeInteger(schema[3]) &&
      schema[3] >= 0,
  );
  const columns = schema[2]
    .slice(1)
    .filter((c) => Number.isInteger(c[1]) && types[c[1]])
    .map((c) => ({ name: c[4], type: types[c[1]] }));
  check(
    columns.length &&
      columns.every((c) => typeof c.name === "string" && c.name.length),
  );
  return { columns, total: schema[3], sample: 0 };
}
function csv(text, truncated) {
  const rows = [];
  let row = [],
    field = "",
    quotes = false,
    closed = false;
  for (let i = 0; i <= text.length && rows.length <= 500; i++) {
    const c = text[i];
    if (c === undefined && truncated) break;
    if (quotes) {
      check(c !== undefined);
      if (c === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          quotes = false;
          closed = true;
        }
      } else field += c;
    } else if ([",", "\r", "\n", undefined].includes(c)) {
      check(row.length < 150);
      row.push(field);
      field = "";
      closed = false;
      if (c !== ",") {
        if (row.length > 1 || row[0]) rows.push(row);
        row = [];
        if (c === "\r" && text[i + 1] === "\n") i++;
      }
    } else if (c === '"') {
      check(!field && !closed);
      quotes = true;
    } else {
      check(!closed);
      field += c;
    }
  }
  const header = rows.shift();
  check(header && new Set(header).size === header.length);
  return rows.map((r) => {
    check(r.length === header.length);
    return Object.fromEntries(header.map((k, i) => [k, r[i]]));
  });
}
export async function profile(blob, headers) {
  const ext = headers["X-Format"],
    truncated = headers["X-Truncated"] === "1",
    data = await blob.arrayBuffer();
  if (ext === "parquet") return parquet(data);
  const text = new TextDecoder("utf-8", { fatal: true }).decode(data, {
    stream: truncated,
  });
  let rows;
  if (ext === "csv") rows = csv(text, truncated);
  else if (ext === "jsonl") {
    const lines = text.split("\n", 501);
    if (truncated && lines.length < 501) lines.pop();
    rows = lines
      .filter((l) => l.trim())
      .slice(0, 500)
      .map((l) => JSON.parse(l));
  } else {
    if (truncated) throw Error("For JSON over 1 MB use JSONL.");
    const obj = JSON.parse(text);
    rows = Array.isArray(obj) ? obj.slice(0, 500) : [obj];
  }
  check(rows.length);
  const types = new Map();
  for (const row of rows) {
    check(
      row &&
        typeof row === "object" &&
        !Array.isArray(row) &&
        Object.keys(row).length > 0,
    );
    for (const [name, value] of Object.entries(row)) {
      check(name.trim() && name.length <= 160);
      if (!types.has(name)) types.set(name, { kinds: new Set(), present: 0 });
      check(types.size <= 150);
      const stat = types.get(name);
      if (value == null || value === "") continue;
      stat.present++;
      stat.kinds.add(Array.isArray(value) ? "array" : typeof value);
    }
  }
  return {
    sample: rows.length,
    columns: Array.from(types, ([name, s]) => ({
      name,
      type: [...s.kinds].join("/") || "empty",
      nulls: rows.length - s.present,
    })),
  };
}
