import icons from "./icons.js";
import { clock } from "./sound.js";
export const $ = (id) => document.getElementById(id),
  val = (id) => $(id).value;
export const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (x) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        x
      ],
  );
export const icon = (name) => {
  if (!icons[name]) throw Error("Unknown icon " + name);
  return `<svg viewBox="0 0 24 24" aria-hidden="true">${icons[name]}</svg>`;
};
export const btn = (a, i, t = "", cls = "", arg = "", title = t) =>
  `<button class="${cls}" data-do="${a}" data-arg="${esc(arg)}" title="${esc(title)}" aria-label="${esc(title)}">${icon(i)}${t ? "<span>" + esc(t) + "</span>" : ""}</button>`;
export const opt = (items, v) =>
  Object.entries(
    Array.isArray(items) ? Object.fromEntries(items.map((x) => [x, x])) : items,
  )
    .map(
      ([key, s]) =>
        `<option value="${esc(key)}" ${String(v ?? "") === key ? "selected" : ""}>${esc(s)}</option>`,
    )
    .join("");
export const money = (n) => "₹" + Number(n).toFixed(n > 0 && n < 0.01 ? 4 : 2);
export const bytes = (n) =>
  n >= 1e6 ? (n / 1e6).toFixed(2) + " MB" : (n / 1e3).toFixed(1) + " KB";
export const date = (t) =>
  new Date(t * 1000).toLocaleString("en-IN", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
export const S = {
  page: "home",
  docs: [],
  usage: [],
  project: null,
  prefs: {},
  voices: [],
  library: [],
  takes: [],
  tasks: [],
  views: {},
  init: {},
  actions: {},
  key: "",
  cap: location.hash.slice(1),
  dirty: new Set(),
};
if (S.cap) history.replaceState(null, "", location.pathname);
export function providerMatch(p, value) {
  const aliases = {
    Claude: "Anthropic",
    OpenAI: "ChatGPT GPT",
    Gemini: "Google AI Google Gemini Google AI Studio",
    Ollama: "local",
    Brave: "web search",
    Sarvam: "Sarvam AI",
    Groq: "Llama",
    NVIDIA: "NIM nvedia",
    "Hugging Face": "HF",
  };
  const normalize = (s) => s.toLowerCase().replace(/[\s._-]+/g, "");
  return normalize(
    [
      p,
      aliases[p] || "",
      S.accounts?.saved[p]?.model || "",
      S.accounts?.hosts[p] || "",
    ].join(" "),
  ).includes(normalize(value));
}
export const project = () => S.project.data;
export const projects = () =>
  S.docs
    .filter((x) => x.id.length === 36)
    .sort((a, b) => b.changed - a.changed);
export const field = (key, label, type = "text", def = "", extra = "") => {
  const v = project()[key] ?? def,
    attr = `id="${key}" data-field="${key}" ${extra}`;
  return `<label>${esc(label)}${typeof type === "object" ? `<select ${attr}>${opt(type, v)}</select>` : type === "area" ? `<textarea ${attr}>${esc(v)}</textarea>` : `<input type="${type}" ${attr} value="${esc(v)}">`}</label>`;
};
export const check = (key, label) =>
  `<label class="check"><input data-field="${key}" id="${key}" type="checkbox" ${project()[key] ? "checked" : ""}>${esc(label)}</label>`;
export const grid = (left, right) =>
  `<div class="work"><section>${left}</section><section class="inspector">${right}</section></div>`;
export const head = (title, sub = "", actions = "") =>
  `<div class="head"><div><h1>${esc(title)}</h1>${sub ? "<p>" + esc(sub) + "</p>" : ""}</div><div class="line">${actions}</div></div>`;
export const empty = (iconName, title, sub, action = "") =>
  `<div class="empty">${icon(iconName)}<b>${esc(title)}</b><p>${esc(sub)}</p>${action}</div>`;
let noticeTimer;
export function toast(msg) {
  $("notice").textContent = msg;
  $("notice").hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => ($("notice").hidden = true), 5500);
}
export async function api(path, body = {}, extra = {}) {
  const binary = body instanceof Blob;
  const r = await fetch("/api/" + path, {
    method: "POST",
    headers: {
      "X-Voice-Studio": "1",
      "Content-Type": binary ? "application/octet-stream" : "application/json",
      ...extra,
    },
    body: binary ? body : JSON.stringify(body),
    redirect: "error",
    credentials: "same-origin",
  }).catch(() => {
    throw Error(
      "Local connection interrupted. Reopen the studio and check usage before retrying.",
    );
  });
  if (!r.ok)
    throw Error(
      (await r.json().catch(() => ({}))).error ||
        "Request failed. Check usage before retrying.",
    );
  return r.headers.get("Content-Type").includes("application/json")
    ? r.json()
    : r.blob();
}
export function modal(title, html, submit, fn) {
  const m = $("modal");
  m.innerHTML = `<div class="head"><h2>${esc(title)}</h2>${btn("close", "x", "", "ghost", "", "Close")}</div>${html}<p role="alert" id="problem"></p>${submit ? `<div class="line end">${btn("close", "x", "Cancel", "ghost")}${btn("accept", "check", submit, "primary")}</div>` : ""}`;
  m.showModal();
  S.actions.accept = async (_, el) => {
    if (el.disabled) return;
    el.disabled = true;
    m.dataset.busy = "1";
    try {
      const next = await fn();
      S.actions.close();
      delete m.dataset.busy;
      if (typeof next === "function") await next();
    } catch (e) {
      if (m.open) $("problem").textContent = e.message;
      else toast(e.message);
    } finally {
      delete m.dataset.busy;
      el.disabled = false;
    }
  };
}
S.actions.close = () => {
  $("modal").close();
  $("modal").replaceChildren();
};
$("modal").oncancel = (e) => {
  e.preventDefault();
  if (!$("modal").dataset.busy) S.actions.close();
};
export const ask = (title, msg, submit, fn) =>
  modal(title, "<p>" + esc(msg) + "</p>", submit, fn);
export function download(blob, name) {
  const a = document.createElement("a");
  a.href = typeof blob === "string" ? blob : URL.createObjectURL(blob);
  a.download = name;
  a.click();
  if (typeof blob !== "string")
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
export const media = (name) => {
  if (!/^[a-f0-9]{64}\.(wav|mp3|flac|mp4|jpg)$/.test(name))
    throw Error("Invalid local media ID");
  return "/media/" + name;
};
export async function getBlob(name) {
  const r = await fetch(media(name));
  if (!r.ok) throw Error("Media missing from local storage.");
  return r.blob();
}
export const b64 = (blob) =>
  new Promise((ok, fail) => {
    const r = new FileReader();
    r.onload = () => ok(r.result.split(",")[1]);
    r.onerror = fail;
    r.readAsDataURL(blob);
  });
export function choose(accept, fn, multiple = false) {
  const f = document.createElement("input");
  f.type = "file";
  f.accept = accept;
  f.multiple = multiple;
  f.onchange = () => {
    if (f.files.length) run(() => fn(multiple ? [...f.files] : f.files[0]));
  };
  f.click();
}
export async function run(fn) {
  try {
    await fn();
  } catch (e) {
    toast(e.message || String(e));
  }
}
let timer,
  writing = Promise.resolve();
export function dirty(id = S.project.id) {
  S.dirty.add(id);
  clearTimeout(timer);
  timer = setTimeout(() => run(flush), 500);
  if ($("saving")) $("saving").textContent = "Saving…";
}
export function flush() {
  clearTimeout(timer);
  writing = writing
    .catch(() => {})
    .then(async () => {
      for (const id of [...S.dirty]) {
        const d = S.docs.find((x) => x.id === id);
        S.dirty.delete(id);
        S.saving = true;
        try {
          Object.assign(d, await api("save", d));
        } catch (e) {
          S.dirty.add(id);
          if ($("saving")) $("saving").textContent = "Save failed";
          throw e;
        } finally {
          S.saving = false;
        }
      }
      if ($("saving") && !S.dirty.size)
        $("saving").textContent = "Saved locally";
    });
  return writing;
}
export function newProject(name = "Untitled project", data = {}) {
  const d = {
    id: crypto.randomUUID(),
    data: { ...data, name },
    rev: 0,
    changed: Date.now() / 1000,
  };
  S.docs.unshift(d);
  S.project = d;
  dirty();
  return d;
}
export function remember() {
  S.prefs.active = S.project.id;
  dirty("prefs");
}
export async function refresh() {
  const result = await api("state");
  S.usage = result.usage;
  S.storage = result.storage;
  S.ffmpeg = result.ffmpeg;
  S.mediaVersion = result.mediaVersion || 0;
  S.keyring = result.keyring;
  S.accounts = result.accounts;
  S.sarvamSaved = result.accounts?.saved.Sarvam;
  S.integrations = result.integrations || {};
  S.localModel = result.localModel;
  return result;
}
export async function boot() {
  const startup = await refresh();
  S.docs = startup.docs;
  for (const id of ["prefs", "library", "takes"]) {
    let d = S.docs.find((x) => x.id === id);
    if (!d) {
      d = { id, data: id === "prefs" ? {} : { items: [] }, rev: 0 };
      S.docs.push(d);
    }
    S[id] = id === "prefs" ? d.data : d.data.items;
  }
  if (S.sarvamSaved && !S.prefs.disabled) {
    S.key = true;
    S.voices = startup.cachedVoices || [];
  }
  S.project = projects().find((d) => d.id === S.prefs.active) ||
    projects()[0] || {
      id: crypto.randomUUID(),
      rev: 0,
      changed: Date.now() / 1000,
      data: { name: "Untitled project" },
    };
  if (!S.project.rev) S.docs.push(S.project);
}
export function render() {
  document.body.classList.toggle("light", !!S.prefs.light);
  document.body.classList.toggle("small", !!S.prefs.small);
  S.dispose?.();
  S.dispose = null;
  document.body.classList.toggle(
    "planning",
    !!S.workPages?.includes(S.page) && !$("sound").src,
  );
  S.shell();
  $("main").innerHTML = `<div class="wrap">${S.views[S.page]()}</div>`;
  if (["editor", "video", "podcast"].includes(S.page)) {
    const issue =
      S.mediaVersion < 2
        ? "This tab is connected to an older local server. Save the draft and reopen Ritik AI from Applications. No Sarvam key is needed for local exports."
        : !S.ffmpeg
          ? "Local rendering needs FFmpeg. Install FFmpeg and restart the studio."
          : "";
    if (issue)
      $("main")
        .querySelector(".wrap")
        .insertAdjacentHTML(
          "afterbegin",
          `<section role="alert" class="danger">${esc(issue)}</section>`,
        );
  }
  S.init[S.page]?.();
}
let navigation = 0;
export function go(id) {
  const seq = ++navigation;
  const module = S.lazy?.[id];
  if (module) {
    S.actions.close();
    return import("./" + module + ".js")
      .then(() => {
        delete S.lazy[id];
        if (seq === navigation) go(id);
      })
      .catch(() =>
        toast("Could not load this module. Reopen the studio to retry."),
      );
  }
  if (!S.views[id]) throw Error("Workspace unavailable");
  S.actions.close();
  document.body.classList.remove("menu");
  if (S.page === "editor" && id !== "editor") S.releaseEditor?.();
  S.page = id;
  if (["creative", "usage", "history", "settings"].includes(id))
    run(async () => {
      await flush();
      await refresh();
      if (S.page === id && id === "creative" && !$("modal").open) render();
    });
  if (
    [
      "speech",
      "clone",
      "editor",
      "writer",
      "stt",
      "translate",
      "podcast",
      "video",
      "interview",
    ].includes(id)
  ) {
    S.project.data.page = id;
    remember();
  }
  render();
  $("main").scrollTop = 0;
  $("main").focus({ preventScroll: true });
}
S.actions.go = go;
document.addEventListener(
  "input",
  (e) => {
    const x = e.target;
    if (x.dataset.field) {
      project()[x.dataset.field] = x.type === "checkbox" ? x.checked : x.value;
      dirty();
    }
  },
  true,
);
document.addEventListener("click", (e) => {
  const x = e.target.closest("[data-do]");
  if (!x || x.disabled || ($("modal").dataset.busy && x.closest("dialog")))
    return;
  run(() => S.actions[x.dataset.do](x.dataset.arg, x));
});
window.addEventListener("beforeunload", (e) => {
  if (S.dirty.size || S.tasks.length || S.recording || S.saving) {
    e.preventDefault();
    e.returnValue = true;
  }
});
export async function task(name, fn) {
  const t = { name };
  S.tasks.push(t);
  S.shell();
  try {
    return await fn(t);
  } finally {
    S.tasks.splice(S.tasks.indexOf(t), 1);
    S.shell();
  }
}
