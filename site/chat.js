import {
  S,
  $,
  api,
  ask,
  btn,
  esc,
  icon,
  modal,
  opt,
  go,
  toast,
  val,
  run,
  download,
  money,
  providerMatch,
  task,
} from "./core.js";
import { W, rows, find, control, edit, refresh, change } from "./workspace.js";
import { filePanel, filePicker } from "./attachments.js";
import { rich } from "./answer.js";

const css = document.createElement("link");
css.rel = "stylesheet";
css.href = "/chat.css";
document.head.append(css);
const modes = ["Chat", "Web search", "Deep research", "Data engineering"];
const hosts = S.accounts.hosts;
const names = Object.keys(hosts).filter((p) => p !== "Brave");
const handle = (p) =>
  handles.get(p) ||
  (S.accounts.saved[p] ? "saved:" + S.accounts.saved[p].revision : undefined);
const models = {
  Sarvam: S.prefs.model || "sarvam-105b",
  Ollama: S.localModel || "",
  ...Object.fromEntries(
    Object.entries(S.accounts.saved).map(([p, r]) => [p, r.model]),
  ),
};
const handles = new Map(),
  drafts = new Map();
let scope,
  thread,
  turns = [],
  older = false,
  mode = "Chat",
  provider = S.accounts.selected || "Sarvam",
  limit = 8000,
  history = true,
  planner = false,
  results = null,
  busy = "",
  problem = "",
  term = "",
  page = 0,
  folded = innerWidth <= 1000,
  loading = 0,
  toolsModule;
const key = () => scope + "/" + (thread?.id || "new");
const draft = () => drafts.get(key()) || "";
function setDraft(s) {
  if (s) drafts.set(key(), s);
  else drafts.delete(key());
  if ($("chatText")) $("chatText").value = s;
}
function reset(id) {
  scope = id;
  thread = null;
  turns = [];
  older = false;
  results = null;
  problem = "";
  term = "";
  page = 0;
  mode = "Chat";
  planner = false;
  loading++;
}
function syncSpace() {
  if (scope !== W.space.id) reset(W.space.id);
}
const request = (op, data = {}, headers = {}) =>
  api("chat", { space: scope, op, ...data }, headers);
const ref = () => ({ chat: thread?.id || null, rev: thread?.rev || 0 });
const working = () => S.page === "assistant" && !planner;
const redraw = () => {
  if (working()) refresh();
};
const ready = (p) =>
  !!handle(p) ||
  (p === "Sarvam" && !!S.key && !S.prefs.disabled) ||
  (p === "Ollama" && !!models.Ollama);
const pretty = (t) =>
  new Date(t * 1000).toLocaleString("en-IN", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
const emptyIdeas = [
  [
    "database",
    "Debug a pipeline",
    "Trace a failed incremental load",
    "How should I diagnose duplicate rows after an incremental load? Give me SQL checks and a safe replay plan.",
    3,
  ],
  [
    "search",
    "Search the web",
    "Find public sources",
    "data warehouse architecture",
    1,
  ],
  [
    "book-open",
    "Deep research",
    "Compare evidence and trade-offs",
    "Compare data vault and dimensional modeling for a warehouse with changing source systems.",
    2,
  ],
  [
    "file-text",
    "Explain something",
    "Start with plain language",
    "Explain the difference between a primary key and a business key with an example.",
    0,
  ],
];
function sources(data) {
  if (!data?.sources?.length) return "";
  return `<details class="chatSources"><summary>${data.sources.length} sources · ${esc(pretty(data.checked))}</summary>
 <p>${data.queries.map(esc).join(" · ")}</p>${data.sources.map((s, i) => `<div class="chatSource"><small>[${i + 1}] ${esc(s.source)} · ${esc(s.kind)} · ${esc(s.query)}</small><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">${esc(s.title)} ${icon("arrow-up-right")}</a><p>${esc(s.excerpt || "Title only")}</p></div>`).join("")}</details>`;
}
function turn(t) {
  return `<article class="chatTurn"><div class="chatQuestion">${esc(t.question)}</div>
 <div class="chatBy">${icon("sparkles")}<b>${esc(t.provider)}</b> ${esc(t.model)} · ${esc(pretty(t.created))}${t.tokens != null ? " · " + t.tokens + " output tokens" : ""}</div>
 <div class="chatAnswer">${rich(t.answer, t.sources)}</div>${sources(t.sources)}
 <div class="line">${btn("chatCopy", "copy", "Copy", "ghost", t.id)}${btn("chatMarkdown", "download", "Markdown", "ghost", t.id)}${btn("chatNote", "bookmark", "Save note", "ghost", t.id)}${btn("chatTasks", "rows-3", "Make tasks", "ghost", t.id)}${btn("chatReuse", "pen-line", "Ask again", "ghost", t.id)}</div></article>`;
}
function sidebar(list) {
  return `<div id="chatHistory" ${folded ? "hidden" : ""}>
 ${btn("chatNew", "plus", "New chat", "soft")}<input id="chatFilter" type="search" aria-label="Search conversations" placeholder="Search chats" maxlength="120" value="${esc(term)}">
 <small>${term ? "Matches" : "Recent chats"}</small>
 <div class="chatThreads">${list.rows.map((x) => btn("chatOpen", "message-square-text", x.title, thread?.id === x.id ? "active" : "ghost", x.id)).join("") || `<p>${term ? "No matching chats." : "Your conversations will appear here."}</p>`}</div>
 <div class="line">${page ? btn("chatPage", "arrow-left", "Previous", "ghost", "-1") : ""}${list.more ? btn("chatPage", "arrow-right", "Next", "ghost", "1") : ""}</div>
 ${btn("chatPlanner", "calendar-days", "Workspace planner", "ghost")}</div>`;
}
function intro() {
  return `<div class="chatIntro"><div class="chatMark">${icon("sparkles")}</div><h1>What can I help with?</h1>
 <p>Ask a question, explore sources or work through a data problem.</p>
 <div class="chatIdeas">${emptyIdeas.map(([ic, t, sub], i) => `<button data-do="chatIdea" data-arg="${i}">${icon(ic)}<span>${esc(t)}<small>${esc(sub)}</small></span></button>`).join("")}</div></div>`;
}
function renderPanel(list) {
  const searching = modes.slice(1, 3).includes(mode);
  const prompt =
    searching && !results
      ? "Find sources"
      : mode === "Data engineering"
        ? "Review analysis"
        : "Send";
  return `<div class="chatShell ${folded ? "compact" : ""}">${sidebar(list)}<div class="chatMain">
  <div class="chatBar">${btn("chatFold", "panel-left", "", "ghost", "", "Toggle chat history")}${btn("chatNew", "square-pen", "", "ghost", "", "New chat")}
   <b>${esc(thread?.title || "New chat")}</b><span class="spacer"></span>
   ${thread ? btn("chatMore", "more-horizontal", "", "ghost", "", "Chat options") : ""}
   ${btn("chatProviders", "plug", "Providers", "ghost")}</div>
  <div id="chatStream" role="log" aria-label="Chat messages" tabindex="0">
  ${older ? btn("chatOlder", "history", "Earlier messages", "ghost") : ""}
  ${turns.length ? turns.map(turn).join("") : !results ? intro() : ""}
  ${
    results
      ? `<section class="chatEvidence"><b>${esc(mode)} · ${results.sources.length} results</b>
  <p>${esc(results.indexes.join(" · "))}${results.failed.length ? " · Some requests failed for " + esc(results.failed.join(", ")) : ""}</p>
  ${sources(results)}<div class="line">${results.sources.length ? btn("chatSaveSearch", "bookmark", "Save sources", "soft") : ""}${btn("chatSearch", "search", "Refine search", "ghost")}${btn("chatClearSearch", "x", "Clear", "ghost")}</div></section>`
      : ""
  }
  </div>
  <div class="chatBottom">${problem ? `<p role="alert" class="danger">${esc(problem)}</p>` : ""}
  ${busy ? `<p class="chatBusy" role="status">${esc(busy)}</p>` : ""}
  <div class="chatComposer">
  <textarea id="chatText" aria-label="Message" rows="3" maxlength="12000" placeholder="${mode === "Data engineering" ? "Describe the issue or attach a dataset profile…" : "Message Chat…"}">${esc(draft())}</textarea>
  <div class="line">${btn("chatContext", "plus", "Files", "ghost", "", "Add files or workspace context")}<select id="chatMode" aria-label="Chat mode">${opt(modes, mode)}</select><select id="chatProvider" aria-label="AI provider">${opt(names, provider)}</select>
   ${btn("chatOptions", "sliders-horizontal", "", "ghost", "", "Response settings")}<span class="spacer"></span>
   ${btn("chatSend", searching && !results ? "search" : "send", results?.sources.length ? "Answer with sources" : prompt, "primary")}</div></div>
  <div class="chatCaption">${ready(provider) ? esc(models[provider]) : "Connect " + esc(provider) + " for AI replies"} · ${searching && !results ? "Review search terms before sharing" : "Enter to review · Shift + Enter for a new line"}</div>
  </div></div></div>`;
}

export async function view() {
  syncSpace();
  if (S.openChatProvider) planner = false;
  if (planner) {
    toolsModule = await import("./resources.js");
    return await toolsModule.view("assistant");
  }
  return renderPanel(await request("list", { term, page }));
}
export function init() {
  if (planner) {
    toolsModule.init("assistant");
    const dispose = S.dispose;
    S.dispose = () => {
      dispose?.();
      if (S.page !== "assistant") planner = false;
    };
    return;
  }
  const area = $("chatText"),
    stream = $("chatStream");
  if (!area) return;
  if (S.openChatProvider) {
    const p = S.openChatProvider;
    S.openChatProvider = "";
    settings(p);
  }
  area.oninput = () => setDraft(area.value);
  area.onkeydown = (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      if (!busy) run(() => S.actions.chatSend());
    }
  };
  $("chatMode").onchange = (e) => {
    mode = e.target.value;
    results = null;
    problem = "";
    redraw();
  };
  $("chatProvider").onchange = (e) => {
    provider = e.target.value;
    problem = "";
    redraw();
  };
  if (busy)
    $("workspace")
      .querySelectorAll("button,input,select,textarea")
      .forEach((x) => (x.disabled = true));
  const latest = stream.querySelector(".chatTurn:last-child");
  if (latest && latest.offsetHeight > stream.clientHeight && !results) {
    const start = latest.querySelector(".chatBy");
    stream.scrollTop +=
      start.getBoundingClientRect().top -
      stream.getBoundingClientRect().top -
      14;
  } else stream.scrollTop = stream.scrollHeight;
  let timer;
  $("chatFilter").oninput = (e) => {
    term = e.target.value;
    page = 0;
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (working()) {
        redraw();
      }
    }, 350);
  };
  S.dispose = () => clearTimeout(timer);
  if (results && stream.querySelector(".chatEvidence details"))
    stream.querySelector(".chatEvidence details").open = true;
}
export function openPlanner() {
  syncSpace();
  if (innerWidth <= 1000) folded = true;
  planner = true;
  go("assistant");
}
function localChecks(x, p) {
  const checks = [];
  const pk = p.columns.find((c) => c.name === x.meta.pk);
  if (
    x.meta.drift &&
    x.meta.drift !== "Added or changed: none · Removed or changed: none"
  )
    checks.push(
      "Compare changed names and types with the registered schema before replacing any downstream table.",
    );
  if (!p.sample)
    checks.push(
      "Only file metadata is available. Check nulls, types and duplicates on records before drawing conclusions.",
    );
  if (pk && (pk.nulls || pk.duplicates))
    checks.push(
      "The registered key " +
        pk.name +
        " has nulls or repeats in the sample. Quarantine affected keys and check whether a composite key is required.",
    );
  if (p.duplicates)
    checks.push(
      "Repeated rows found. Compare source batch IDs and target keys to distinguish replayed events from valid duplicate activity.",
    );
  const missing = p.columns
    .filter((c) => c.nulls > 0)
    .sort((a, b) => b.nulls - a.nulls);
  if (missing.length)
    checks.push(
      "Check missing values in " +
        missing
          .slice(0, 5)
          .map((c) => c.name + " (" + c.nulls + "/" + p.sample + ")")
          .join(", ") +
        " against required fields before filling or discarding records.",
    );
  if (p.sample && !x.meta.pk) {
    const keys = p.columns
      .filter((c) => c.candidate)
      .slice(0, 3)
      .map((c) => c.name);
    checks.push(
      keys.length
        ? "Confirm uniqueness and non-null counts on the full input for candidate columns " +
            keys.join(", ") +
            "."
        : "Define the row grain and test combinations of business keys across batches.",
    );
  }
  checks.push(
    "Stage one batch twice and compare row counts and key totals after each run. Advance the watermark only after reconciliation.",
  );
  return (
    "Local checks to review (rule-based)\n" +
    checks.map((t, i) => i + 1 + ". " + t).join("\n")
  );
}
function profile(x) {
  const p = JSON.parse(x.meta.profile || "null");
  if (!p) return x.title + "\n" + x.body.slice(0, 3000);
  return [
    x.title,
    "Sample rows: " +
      (p.sample ?? 0) +
      " · Total rows: " +
      (p.total ?? "unknown") +
      " · Duplicate rows in sample: " +
      (p.duplicates ?? "unknown") +
      " · Completeness: " +
      (p.completeness ?? "unknown") +
      "%",
    x.meta.grain && "Grain: " + x.meta.grain,
    x.meta.pk && "Registered key: " + x.meta.pk,
    localChecks(x, p),
    x.meta.drift,
    ...p.columns.map((c) =>
      [
        c.name,
        c.type,
        "nulls " + (c.nulls ?? "n/a"),
        "repeats " + (c.duplicates ?? "n/a"),
        c.candidate ? "candidate in sample" : "",
      ].join(" · "),
    ),
  ]
    .filter(Boolean)
    .join("\n")
    .slice(0, 9000);
}
export function fromDataset(x) {
  syncSpace();
  planner = false;
  if (innerWidth <= 1000) folded = true;
  thread = null;
  turns = [];
  results = null;
  older = false;
  mode = "Data engineering";
  const summary =
    "Review this dataset. What should I validate first, and how can I load it safely?\n\n" +
    profile(x);
  if (!draft().includes(summary)) {
    if (draft().length + summary.length + 2 <= 12000)
      setDraft([draft(), summary].filter(Boolean).join("\n\n"));
    else toast("Your draft is full. Shorten it before adding a profile.");
  }
  go("assistant");
}

async function loadThread(id, before) {
  const n = ++loading,
    sid = scope;
  const data = await request("history", { chat: id, before });
  if (n !== loading || sid !== scope) return;
  thread = data.chat;
  turns = before ? [...data.turns, ...turns] : data.turns;
  older = data.more;
  problem = "";
  results = null;
  if (!before) mode = "Chat";
  if (innerWidth <= 1000) folded = true;
  redraw();
}
function attach(text) {
  const next = [draft(), text].filter(Boolean).join("\n\n");
  if (next.length > 12000)
    throw Error(
      "This would exceed 12,000 characters. Shorten your draft first.",
    );
  setDraft(next);
  $("chatText")?.focus();
}
function getTurn(id) {
  return turns.find((t) => t.id === +id);
}
function settings(initial = provider) {
  modal(
    "Providers",
    `<label>Search providers<input type="search" id="chatProviderSearch" autocomplete="off" placeholder="Provider or model, e.g. Claude or GPT"></label>
    <div class="line" id="savedProviders"></div>
    <label>Service<select id="chatService"></select></label><div id="chatConnectForm"></div>`,
    "Apply",
    async () => {
      const p = val("chatService"),
        model = $("chatModel")?.value.trim() || "",
        k = $("chatKey")?.value.trim() || "";
      if (!p) throw Error("Choose a provider.");
      if (p !== "Brave" && !model)
        throw Error("Enter a model ID from your provider.");
      const saved = S.accounts.saved[p];
      const remember = $("chatRemember").checked;
      if (k) $("chatKey").value = "";
      if (remember) {
        const row = await request("save-provider", {
          provider: p,
          model,
          key: k,
          revision: saved?.revision,
          replace: !!$("chatReplace")?.checked,
        });
        S.accounts.saved[p] = row;
        if (p !== "Brave") S.accounts.selected = p;
        if (p === "Sarvam") {
          S.sarvamSaved = row;
          if (!S.prefs.disabled) S.key = true;
          if (k) S.voices = [];
        }
        if (handles.has(p)) {
          const old = handles.get(p);
          handles.delete(p);
          await request("disconnect", { provider: p, handle: old });
        }
      } else if (k) {
        const result = await request("connect", {
          provider: p,
          key: k,
          handle: handles.get(p),
        });
        handles.set(p, result.handle);
      } else if (p !== "Ollama" && !ready(p)) throw Error("Enter an API key.");
      if (p !== "Brave") {
        models[p] = model;
        provider = p;
      }
      problem = "";
      redraw();
      toast(
        remember
          ? p + " saved on this computer. Access is checked on use."
          : "Using this connection for this tab.",
      );
    },
  );
  const service = $("chatService"),
    input = $("chatProviderSearch");
  const saved = Object.keys(S.accounts.saved).filter((p) => hosts[p]);
  const all = [...new Set([...saved, ...Object.keys(hosts)])];
  function form() {
    const p = service.value,
      stored = S.accounts.saved[p];
    const submit = $("modal").querySelector("[data-do=accept]");
    submit.disabled = !p;
    if (!p) {
      $("chatConnectForm").innerHTML =
        "<p>No matching provider. Try a different name.</p>";
      return;
    }
    const local = p === "Ollama";
    const canSave = local || S.keyring;
    const hint = handles.has(p)
      ? "Session key"
      : stored
        ? "Saved on this computer"
        : p === "Sarvam" && S.key
          ? "Voice Studio session"
          : "Not connected";
    $("chatConnectForm").innerHTML =
      `<p>${esc(hosts[p])} · ${esc(local ? (stored ? "Model saved" : "Local") : hint)}</p>
    ${p === "Brave" ? "<p>Optional general web search. Brave may charge per query. Without Brave, search uses Wikipedia, Crossref and GitHub.</p>" : `<label>Model ID${p === "Sarvam" ? `<select id="chatModel">${opt(["sarvam-105b", "sarvam-105b-conversations"], models.Sarvam)}</select>` : `<input id="chatModel" list="chatModelList" maxlength="150" placeholder="Exact model ID" value="${esc(models[p] || "")}"><datalist id="chatModelList"></datalist>`}</label>`}
    ${local ? btn("chatModels", "server", "List installed models", "soft") + "<p>Uses your local Ollama service. Nothing is downloaded.</p>" : `<label>API key<input type="password" id="chatKey" autocomplete="off" maxlength="512" placeholder="${ready(p) ? "Leave blank to keep current key" : "Enter key locally"}"></label>`}
    <label class="check"><input id="chatRemember" type="checkbox" ${canSave ? "checked" : "disabled"}> ${local ? "Remember this model" : "Save in Ubuntu keyring until I delete it"}</label>
    ${stored && !local ? '<label id="chatReplaceLabel" class="check" hidden><input type="checkbox" id="chatReplace"> Replace the saved key</label>' : ""}
    ${p === "Sarvam" ? "<p>Saved Sarvam keys are shared with Voice Studio.</p>" : ""}
    ${p === "OpenRouter" || p === "Hugging Face" ? "<p>This service can route your request to another provider.</p>" : ""}
    ${!canSave ? "<p>Keyring support unavailable. A temporary key lasts up to four hours in this tab.</p>" : !local ? "<p>Uncheck for this tab only. Provider charges may apply. Keys stay out of chat history and exports.</p>" : ""}
    <div class="line">${handles.has(p) ? btn("chatDisconnect", "unplug", "End session", "ghost", p) : ""}${stored ? btn("chatForget", "trash-2", "Delete saved provider", "danger", p) : ""}</div>`;
    const toggle = () => {
      if ($("chatReplaceLabel"))
        $("chatReplaceLabel").hidden = !(
          $("chatKey").value.trim() && $("chatRemember").checked
        );
    };
    if ($("chatKey")) $("chatKey").oninput = toggle;
    $("chatRemember").onchange = toggle;
    toggle();
  }
  function filter(preferred) {
    const hits = all.filter((p) => providerMatch(p, input.value));
    const sel = hits.includes(preferred) ? preferred : hits[0];
    service.innerHTML = opt(
      Object.fromEntries(
        hits.map((p) => [
          p,
          (p === "Gemini"
            ? "Google AI · Gemini"
            : p === "NVIDIA"
              ? "NVIDIA NIM"
              : p) + (saved.includes(p) ? " · Saved" : ""),
        ]),
      ),
      sel,
    );
    $("savedProviders").innerHTML = saved
      .filter((p) => hits.includes(p))
      .map(
        (p) =>
          `<button type="button" class="soft" data-saved-provider="${esc(p)}">${esc(p)}</button>`,
      )
      .join("");
    form();
  }
  $("savedProviders").onclick = (e) => {
    const p = e.target.closest("button")?.dataset.savedProvider;
    if (p) {
      service.value = p;
      form();
    }
  };
  service.onchange = form;
  input.oninput = () => filter(service.value);
  input.onkeydown = (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      if (service.value) ($("chatModel") || $("chatKey"))?.focus();
    }
  };
  filter(initial);
  input.focus();
}
function searchDialog() {
  const deep = mode === "Deep research",
    brave = handle("Brave");
  const previous = results?.queries || [];
  const text = previous[0] || draft().trim().split("\n")[0].slice(0, 240);
  const destinations = brave
    ? deep
      ? "Brave, Wikipedia, Crossref and GitHub"
      : "Brave Web Search"
    : "Wikipedia, Crossref and GitHub";
  modal(
    deep ? "Review research queries" : "Review web search",
    `<p>Only these search terms go to ${destinations}. ${brave ? "Brave may bill one request per query." : "For general web results, add a Brave key in Providers."}</p>
 <label>Search terms<input id="chatQuery" maxlength="240" value="${esc(text)}"></label>
 ${deep ? `<label>Second angle<input id="chatAngle" maxlength="240" placeholder="Alternative approach or comparison" value="${esc(previous[1] || "")}"></label><label>Optional third query<input id="chatThird" maxlength="240" placeholder="Limitations, benchmarks or recent evidence" value="${esc(previous[2] || "")}"></label>` : ""}
 <p>Exclude private data. Results include introductions, abstracts, metadata or snippets. No model receives them until you review a separate request.</p>`,
    deep ? "Research" : "Search",
    () => {
      const queries = [
        val("chatQuery").trim(),
        ...(deep ? [val("chatAngle").trim(), val("chatThird").trim()] : []),
      ].filter(Boolean);
      if (!queries.length || !val("chatQuery").trim())
        throw Error("Enter a search query.");
      if (deep && new Set(queries).size < 2)
        throw Error("Enter a second, distinct search angle.");
      if (!draft().trim()) setDraft(queries[0]);
      const payload = { mode, queries, brave, confirmed: true };
      return () =>
        perform("Searching " + destinations + "…", async () => {
          const r = await request("search", payload);
          return () => {
            results = r;
            if (!r.sources.length)
              problem =
                "No sources returned. Refine the search or check the listed providers.";
          };
        });
    },
  );
}
async function perform(label, operation) {
  if (busy) return;
  const id = scope,
    original = key();
  busy = label;
  problem = "";
  redraw();
  try {
    const finish = await task(label, operation);
    if (scope === id && original === key()) await finish();
    else toast("Request finished in the previous chat.");
  } catch (e) {
    if (scope === id) problem = e.message;
    else toast(e.message);
  } finally {
    busy = "";
    redraw();
  }
}
function payload() {
  return {
    ...ref(),
    mode,
    provider,
    model: models[provider],
    limit,
    question: draft().trim(),
    ticket: results?.ticket,
    history,
    project: S.project.id,
    request: crypto.randomUUID(),
  };
}
function sendTurn(data, save = false) {
  const headers = {};
  if (!save && data.provider === "Sarvam" && !handle("Sarvam")) {
    if (S.key === true) headers["X-Keyring"] = "read";
    else if (S.key) headers["X-Sarvam-Key"] = S.key;
  }
  const requestKey = key();
  return perform(
    save ? "Saving sources…" : "Waiting for " + data.provider + "…",
    async () => {
      const saved = await request(
        save ? "save-search" : "send",
        { ...data, confirmed: true, handle: handle(data.provider) },
        headers,
      );
      drafts.delete(requestKey);
      return async () => {
        const lastMode = mode;
        await loadThread(saved.chat);
        mode = lastMode === "Data engineering" ? lastMode : "Chat";
      };
    },
  );
}
async function reviewTurn() {
  if (busy) return;
  if (modes.slice(1, 3).includes(mode) && !results?.sources?.length)
    return searchDialog();
  if (!draft().trim()) throw Error("Write a message first.");
  if (!ready(provider) || !models[provider]) return settings();
  const data = payload(),
    id = scope,
    original = key();
  const info = await request("preview", data);
  if (
    scope !== id ||
    key() !== original ||
    !working() ||
    data.question !== draft().trim() ||
    $("modal").open
  )
    return;
  const pricing =
    info.estimate !== null
      ? "Estimated maximum " +
        money(info.estimate) +
        ". Your Sarvam spending limit applies."
      : provider === "Ollama"
        ? "Uses your local Ollama service."
        : "Your provider may charge for this request. Sarvam limits do not cover this provider.";
  modal(
    "Send to " + provider + "?",
    `<p>${esc(hosts[provider])} · ${esc(data.model)} · up to ${limit} output tokens</p><p>${esc(pricing)} ${info.history} previous exchanges included.</p>
 <div class="chatReview">${info.messages.map((x) => `<details ${x === info.messages.at(-1) ? "open" : ""}><summary>${esc(x.role === "system" ? "Instructions" : x.role === "assistant" ? "Previous answer" : "Your message")}</summary><pre>${esc(x.content)}</pre></details>`).join("")}</div>
 <p>Cancel to edit. Messages and answers are saved locally in this workspace.</p>`,
    provider === "Ollama" ? "Run locally" : "Send to " + provider,
    () => () => sendTurn({ ...data, review: info.review }),
  );
}
function exportText(t) {
  return [
    t.answer,
    ...(t.sources?.sources || []).map(
      (s, i) => "[" + (i + 1) + "] " + s.title + " — " + s.url,
    ),
  ].join("\n\n");
}
Object.assign(S.actions, {
  chatFold() {
    folded = !folded;
    redraw();
  },
  chatPlanner: openPlanner,
  plannerDraft(service, text) {
    if (!names.includes(service)) throw Error("Select an available provider.");
    const previous = drafts.get(scope + "/new") || "";
    const next = [previous, text].filter(Boolean).join("\n\n");
    if (next.length > 12000)
      throw Error(
        "Shorten the brief or clear the existing new Chat draft. Chat holds 12,000 characters.",
      );
    planner = false;
    thread = null;
    turns = [];
    older = false;
    results = null;
    problem = "";
    mode = "Chat";
    provider = service;
    setDraft(next);
    refresh();
  },
  chatBack() {
    planner = false;
    refresh();
  },
  chatNew() {
    loading++;
    thread = null;
    turns = [];
    older = false;
    problem = "";
    results = null;
    term = "";
    page = 0;
    mode = "Chat";
    if (innerWidth <= 1000) folded = true;
    redraw();
  },
  chatOpen: (id) => loadThread(id),
  chatPage(delta) {
    page = Math.max(0, page + Number(delta));
    redraw();
  },
  chatOlder: () => loadThread(thread.id, turns[0].id),
  chatIdea(i) {
    const idea = emptyIdeas[i];
    mode = modes[idea[3]];
    if (!draft()) setDraft(idea[2]);
    redraw();
  },
  chatProviders: () => settings(),
  chatForget(p) {
    const revision = S.accounts.saved[p]?.revision;
    ask(
      "Delete saved " + p + "?",
      "This removes the saved connection from this computer. " +
        (p === "Sarvam" ? "Voice Studio shares this key. " : "") +
        "Your chat history stays. Your provider account and its API key remain active.",
      "Delete",
      async () => {
        await request("delete-provider", {
          provider: p,
          confirmed: true,
          revision,
        });
        delete S.accounts.saved[p];
        if (S.accounts.selected === p) S.accounts.selected = null;
        if (p === "Sarvam") {
          S.sarvamSaved = null;
          S.key = "";
          S.voices = [];
        }
        if (handles.has(p)) {
          await request("disconnect", { provider: p, handle: handles.get(p) });
          handles.delete(p);
        }
        models[p] = p === "Sarvam" ? "sarvam-105b" : "";
        redraw();
        toast("Removed saved " + p);
      },
    );
  },
  async chatDisconnect(p) {
    await request("disconnect", { provider: p, handle: handles.get(p) });
    handles.delete(p);
    if (S.accounts.saved[p]) models[p] = S.accounts.saved[p].model;
    S.actions.close();
    redraw();
    toast("Disconnected " + p);
  },
  async chatModels() {
    try {
      const data = await request("models");
      if (!$("chatModelList") || val("chatService") !== "Ollama") return;
      $("chatModelList").innerHTML = data.models
        .map((m) => `<option value="${esc(m)}"></option>`)
        .join("");
      if (data.models.length) $("chatModel").value = data.models[0];
      else $("problem").textContent = "No installed models found.";
    } catch (e) {
      if ($("problem")) $("problem").textContent = e.message;
    }
  },
  chatSetLimit(value) {
    $("chatLimit").value = value;
  },
  chatMarkdown(id) {
    return download(
      new Blob([exportText(getTurn(id))], {
        type: "text/markdown;charset=utf-8",
      }),
      "answer-" + id + ".md",
    );
  },
  chatOptions() {
    modal(
      "Response settings",
      `<label>Maximum output tokens<input type="number" id="chatLimit" min="256" max="10000" step="1" value="${limit}"></label><div class="line tokenChoices">${[1024, 3072, 4096, 8000, 10000].map((n) => btn("chatSetLimit", "type", n.toLocaleString("en-US"), "ghost", n)).join("")}</div><p>Default 8,000 · maximum 10,000. A model may stop earlier or reject a limit above its capacity. Longer replies may cost more.</p><label class="check"><input id="chatMemory" type="checkbox" ${history ? "checked" : ""}> Include recent conversation</label><p>Up to six complete exchanges and 12,000 characters, shown before sending. Older messages remain available to read.</p>`,
      "Save",
      () => {
        const selected = +$("chatLimit").value;
        if (!Number.isInteger(selected) || selected < 256 || selected > 10000)
          throw Error("Use a whole number from 256 to 10,000.");
        limit = selected;
        history = $("chatMemory").checked;
      },
    );
  },
  chatSend: reviewTurn,
  chatSearch: searchDialog,
  chatClearSearch() {
    results = null;
    problem = "";
    redraw();
  },
  chatSaveSearch() {
    const data = payload();
    return sendTurn(
      {
        ...data,
        provider: "Search",
        model: "",
        question: data.question || results.queries[0],
      },
      true,
    );
  },
  chatContext() {
    const list = rows().filter((x) =>
      [
        "project",
        "dataset",
        "pipeline",
        "stage",
        "run",
        "note",
        "research",
        "source",
        "task",
        "repository",
      ].includes(x.kind),
    );
    modal(
      "Add files or context",
      filePanel() +
        `<label>Or choose a workspace record<select id="chatRecord">${opt({ "": "Choose a record", ...Object.fromEntries(list.map((x) => [x.id, x.kind + " · " + x.title])) }, "")}</select></label>
 <p>Review the draft before sending. Keep keys and private data out of your message.</p>`,
      "Insert",
      async () => {
        const x = find(val("chatRecord"));
        const files = await pick(12000 - draft().length - 2);
        if (files) {
          if (x) throw Error("Insert files and workspace records separately.");
          attach(files.text);
          if (files.data) {
            mode = "Data engineering";
            results = null;
          }
          return () => {
            redraw();
          };
        }
        if (!x) throw Error("Choose a record or file.");
        if (x.kind === "dataset") {
          mode = "Data engineering";
          attach(profile(x));
        } else {
          const fields = [
            "grain",
            "system",
            "layer",
            "strategy",
            "retry",
            "load",
            "engine",
            "quality",
            "phase",
            "type",
            "scd",
            "architecture",
            "idempotency",
            "source",
            "transform",
            "failure",
            "result",
            "count",
            "workflow",
            "deploy",
            "code",
          ];
          const lines = [
            x.kind + " · " + x.title + " · " + x.status,
            x.body,
            ...fields
              .filter((k) => x.meta[k])
              .map((k) => k + " · " + x.meta[k]),
            ...(x.deps || []).map((id) => "Depends on " + find(id)?.title),
          ];
          if (["project", "pipeline"].includes(x.kind))
            lines.push(
              ...rows()
                .filter((r) => r.project === x.id || r.parent === x.id)
                .slice(0, 50)
                .map((r) => r.kind + " · " + r.title + " · " + r.status),
            );
          attach(lines.filter(Boolean).join("\n").slice(0, 9000));
        }
        redraw();
      },
    );
    const pick = filePicker();
  },
  chatReuse(id) {
    const t = getTurn(id);
    setDraft(t.question);
    mode = t.mode;
    results = null;
    redraw();
  },
  async chatCopy(id) {
    await navigator.clipboard.writeText(exportText(getTurn(id)));
    toast("Copied answer and sources");
  },
  chatNote(id) {
    const t = getTurn(id);
    return edit({
      kind: t.sources?.sources ? "research" : "note",
      title: t.question.slice(0, 160),
      body: exportText(t),
      meta: {},
    });
  },
  chatTasks(id) {
    const t = getTurn(id);
    modal(
      "Review proposed tasks",
      control("chatProject", "Project", {
        "": "No project",
        ...Object.fromEntries(rows("project").map((x) => [x.id, x.title])),
      }) +
        control(
          "chatTasks",
          "One task per line",
          "area",
          t.answer
            .split("\n")
            .map((x) => x.replace(/^\s*(?:[-*]|\d+\.)\s*/, ""))
            .filter(Boolean)
            .join("\n"),
          "rows=10",
        ) +
        "<p>Creating tasks can trigger enabled workflows.</p>",
      "Create tasks",
      () => {
        const lines = val("w_chatTasks")
          .split("\n")
          .map((x) => x.trim())
          .filter(Boolean);
        if (
          !lines.length ||
          lines.length > 50 ||
          lines.some((x) => x.length > 180)
        )
          throw Error("Use 1–50 tasks, up to 180 characters each.");
        return change("batch", {
          items: lines.map((title) => ({
            title,
            kind: "task",
            project: +val("w_chatProject") || null,
          })),
        });
      },
    );
  },
  chatMore() {
    modal(
      "Chat options",
      control(
        "chatTitle",
        "Conversation title",
        "text",
        thread.title,
        "maxlength=120",
      ) +
        `<div class="line">${btn("chatExport", "download", "Export Markdown")}${btn("chatDelete", "trash", "Delete chat", "danger")}</div>`,
      "Rename",
      async () => {
        await request("rename", { ...ref(), title: val("w_chatTitle") });
        await loadThread(thread.id);
      },
    );
  },
  chatDelete() {
    ask(
      "Delete this chat?",
      "Remove the saved messages and sources from this workspace. Usage receipts and existing backups remain.",
      "Delete",
      async () => {
        await request("delete", { ...ref(), confirmed: true });
        drafts.delete(key());
        S.actions.chatNew();
      },
    );
  },
  async chatExport() {
    let before;
    const chunks = [];
    const current = thread;
    do {
      const data = await request("history", { chat: current.id, before });
      if (data.chat.rev !== current.rev)
        throw Error("This chat changed. Reopen it before exporting.");
      chunks.unshift(
        data.turns
          .map(
            (t) =>
              "## You\n" +
              t.question +
              "\n\n## " +
              t.provider +
              "\n" +
              exportText(t),
          )
          .join("\n\n"),
      );
      before = data.more ? data.turns[0].id : null;
    } while (before);
    download(
      new Blob(["# " + current.title + "\n\n", chunks.join("\n\n")], {
        type: "text/markdown",
      }),
      "chat.md",
    );
  },
});
