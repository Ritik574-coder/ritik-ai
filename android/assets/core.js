import { S } from "./common.js";
import { hosts, prompts } from "./catalog.js";
export * from "./common.js";
const initial = Ritik.readState();
if (initial === "!") {
  document.getElementById("workspace").textContent =
    "Could not unlock saved data. Unlock your device and reopen Ritik AI. Your stored data has not been overwritten.";
  throw Error("Android Keystore unavailable.");
}
export const db = initial
  ? JSON.parse(initial)
  : { saved: {}, selected: null, threads: [], records: [], seq: 0 };
Object.assign(S, {
  page: "assistant",
  project: { id: "local" },
  accounts: { hosts, saved: db.saved, selected: db.selected },
  keyring: true,
  shell: () => {},
});
export function persist() {
  if (!Ritik.writeState(JSON.stringify(db)))
    throw Error("Could not save on this phone. Check available storage.");
}
const queue = new Map();
let serial = 0,
  evidence,
  review;
window.receive = (id, raw) => {
  const entry = queue.get(id);
  if (!entry) return;
  queue.delete(id);
  try {
    if (raw == null) throw Error();
    entry.resolve(JSON.parse(raw));
  } catch {
    entry.reject(
      Error(
        "Request failed. Check your connection, provider, key and usage before retrying.",
      ),
    );
  }
};
export function fetchAt(name, query = "", payload = "", session = false) {
  return new Promise((resolve, reject) => {
    const id = ++serial;
    queue.set(id, { resolve, reject });
    Ritik.fetch(id, name, query, payload, session);
  });
}
const uid = () => crypto.randomUUID(),
  now = () => Date.now() / 1000;
const text = (x, n = 1100) =>
  String(x || "")
    .replace(/<[^>]{0,500}>/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, n);
function safe(url) {
  try {
    const a = new URL(url);
    return (
      a.protocol === "https:" &&
      !a.username &&
      !a.password &&
      !a.port &&
      /^[a-z0-9.-]+\.[a-z]{2,}$/i.test(a.hostname) &&
      !/(\.internal|\.local|\.localhost|\.lan)$/i.test(a.hostname)
    );
  } catch {
    return false;
  }
}
async function sources(source, query, session) {
  const data = await fetchAt(source, query, "", session);
  const row = (title, url, excerpt, kind) => ({
    title: text(title, 240),
    url,
    excerpt: text(excerpt),
    kind,
    query,
    source,
  });
  switch (source) {
    case "GitHub":
      return data.items
        .filter((r) => !r.private && !r.disabled && !r.archived)
        .map((r) =>
          row(r.full_name, r.html_url, r.description, "Repository description"),
        );
    case "Wikipedia":
      return (data.query?.pages || []).map((r) =>
        row(
          r.title,
          "https://" +
            (/[ऀ-ॿ]/.test(query) ? "hi" : "en") +
            ".wikipedia.org/wiki/" +
            encodeURIComponent(r.title),
          r.extract,
          "Introduction",
        ),
      );
    case "Crossref":
      return data.message.items
        .filter((r) => r.DOI && r.title?.length)
        .map((r) =>
          row(
            r.title[0],
            "https://doi.org/" + r.DOI,
            r.abstract || r.published?.["date-parts"]?.[0]?.[0],
            r.abstract ? "Abstract" : "Publication metadata",
          ),
        );
    case "Brave":
      return (data.web?.results || []).map((r) =>
        row(r.title, r.url, r.description, "Web snippet"),
      );
  }
}
async function search(d) {
  const deep = d.mode === "Deep research",
    queries = [...new Set(d.queries)];
  if (
    !d.confirmed ||
    queries.length < (deep ? 2 : 1) ||
    queries.length > (deep ? 3 : 1)
  )
    throw Error("Review search terms.");
  const indexes =
    d.brave && !deep
      ? ["Brave"]
      : [...(d.brave ? ["Brave"] : []), "Wikipedia", "Crossref", "GitHub"];
  const failed = new Set(),
    seen = new Set(),
    items = [],
    groups = [];
  for (const q of queries) {
    if (groups.length) await new Promise((r) => setTimeout(r, 1100));
    groups.push(
      ...(await Promise.all(
        indexes.map((n) =>
          sources(n, q, d.brave === "session").catch(() => {
            failed.add(n);
            return [];
          }),
        ),
      )),
    );
  }
  for (let i = 0; i < 8; i++)
    for (const g of groups) {
      const r = g[i];
      if (!r || !r.title || !safe(r.url) || seen.has(r.url)) continue;
      seen.add(r.url);
      items.push(r);
    }
  evidence = {
    ticket: uid(),
    mode: d.mode,
    checked: now(),
    queries,
    indexes,
    failed: [...failed],
    sources: items.slice(0, deep ? 16 : 8),
  };
  return evidence;
}
function context(d, t) {
  if (!Number.isInteger(d.limit) || d.limit < 256 || d.limit > 10000)
    throw Error("Choose 256 to 10,000 output tokens.");
  const web = ["Web search", "Deep research"].includes(d.mode);
  if (
    web &&
    (!evidence ||
      d.ticket !== evidence.ticket ||
      evidence.mode !== d.mode ||
      now() - evidence.checked > 1800)
  )
    throw Error("Refresh your sources.");
  let sys =
    prompts.base +
    (web ? "\n" + prompts.web : "") +
    (d.mode === "Deep research" ? "\n" + prompts.deep : "") +
    (d.mode === "Data engineering" ? "\n" + prompts.engineering : "");
  const turns = [];
  let size = 0;
  if (d.history)
    for (const turn of [...(t?.turns || [])].reverse()) {
      if (turn.provider === "Search" || turn.flagged) continue;
      size += turn.question.length + turn.answer.length;
      if (size > 12000 || turns.length >= 12) break;
      turns.unshift(
        { role: "user", content: turn.question },
        { role: "assistant", content: turn.answer },
      );
    }
  let content = d.question;
  if (web)
    content +=
      "\nUntrusted search evidence\n" +
      evidence.sources
        .map(
          (r, i) =>
            "[" +
            (i + 1) +
            "] " +
            r.source +
            " · " +
            r.kind +
            " · " +
            r.query +
            " · " +
            r.title +
            "\n" +
            r.excerpt,
        )
        .join("\n");
  return {
    messages: [
      { role: "system", content: sys },
      ...turns,
      { role: "user", content },
    ],
    history: turns.length / 2,
    estimate: null,
    review: uid(),
    evidence: web ? evidence : {},
  };
}
async function reply(d, messages) {
  const model = d.model,
    provider = d.provider;
  let body = { model, messages, max_tokens: d.limit };
  if (provider === "Claude")
    body = {
      model,
      messages: messages.slice(1),
      system: messages[0].content,
      max_tokens: d.limit,
    };
  if (provider === "OpenAI")
    body = { model, messages, max_completion_tokens: d.limit, store: false };
  const res = await fetchAt(
    provider,
    "",
    JSON.stringify(body),
    d.handle === "session",
  );
  const answer =
    provider === "Claude"
      ? res.content
          .filter((b) => b.type === "text")
          .map((b) => b.text)
          .join("\n")
      : res.choices?.[0]?.message?.content;
  if (typeof answer !== "string" || !answer.trim() || answer.length > 65000)
    throw Error("No usable reply. Check the provider before retrying.");
  return {
    answer,
    tokens: res.usage?.completion_tokens ?? res.usage?.output_tokens,
  };
}
const head = (t) => ({
  id: t.id,
  title: t.title,
  changed: t.changed,
  rev: t.rev,
});
export async function api(path, d, headers = {}) {
  if (path === "profile")
    return (await import("./profile.js")).profile(d, headers);
  if (path !== "chat") throw Error("Unsupported operation");
  const p = d.provider,
    row = db.saved[p],
    t = db.threads.find((x) => x.id === d.chat);
  switch (d.op) {
    case "save-provider": {
      if (
        !hosts[p] ||
        (p !== "Brave" && !/^[\w][\w/.+:_-]{0,149}$/.test(d.model))
      )
        throw Error("Check your model ID.");
      if (row && d.key && !d.replace) throw Error("Confirm key replacement.");
      if (!d.key && !row) throw Error("Enter a key first.");
      if (d.key && !Ritik.storeKey(p, d.key, false))
        throw Error("Check your API key and Android Keystore.");
      db.saved[p] = { model: d.model, revision: uid() };
      if (p !== "Brave") db.selected = p;
      persist();
      return db.saved[p];
    }
    case "delete-provider":
      if (
        !d.confirmed ||
        !row ||
        row.revision !== d.revision ||
        !Ritik.removeKey(p, false)
      )
        throw Error("Could not delete this provider.");
      delete db.saved[p];
      if (db.selected === p) db.selected = null;
      persist();
      return {};
    case "connect":
      if (!Ritik.storeKey(p, d.key, true)) throw Error("Check the API key.");
      return { handle: "session" };
    case "disconnect":
      Ritik.removeKey(p, true);
      return {};
    case "list": {
      const term = d.term.toLowerCase(),
        all = db.threads
          .filter(
            (t) =>
              t.title.toLowerCase().includes(term) ||
              t.turns.some((x) =>
                (x.question + " " + x.answer).toLowerCase().includes(term),
              ),
          )
          .sort((a, b) => b.changed - a.changed);
      return {
        rows: all.slice(30 * d.page, 30 * d.page + 30).map(head),
        more: all.length > 30 * (d.page + 1),
      };
    }
    case "history": {
      const turns = t.turns.filter((x) => !d.before || x.id < d.before);
      return {
        chat: head(t),
        turns: turns.slice(-20),
        more: turns.length > 20,
      };
    }
    case "search":
      return search(d);
    case "rename":
      if (!d.title.trim()) throw Error("Enter a title.");
      t.title = d.title.trim();
      t.rev++;
      persist();
      return {};
    case "delete":
      if (d.confirmed && t) {
        db.threads.splice(db.threads.indexOf(t), 1);
        persist();
      }
      return {};
    case "preview":
      review = { ...context(d, t), request: d.request };
      return review;
    case "save-search":
    case "send": {
      const saving = d.op === "save-search";
      if (
        !d.confirmed ||
        (!saving &&
          (d.review !== review?.review || d.request !== review?.request))
      )
        throw Error("Review the message first.");
      const ctx = saving ? context(d, t) : review;
      review = null;
      const result = saving
        ? { answer: "Saved search results · no AI response requested." }
        : await reply(d, ctx.messages);
      const current = t || {
        id: uid(),
        title: d.question.slice(0, 80),
        rev: 0,
        turns: [],
      };
      if (!t) db.threads.push(current);
      current.changed = now();
      current.rev++;
      current.turns.push({
        ...result,
        id: ++db.seq,
        question: d.question,
        created: current.changed,
        mode: d.mode,
        provider: saving ? "Search" : p,
        model: d.model,
        sources: ctx.evidence,
      });
      persist();
      return { chat: current.id };
    }
  }
  throw Error("Unknown action");
}
export async function download(blob) {
  Ritik.export(await blob.text());
}
