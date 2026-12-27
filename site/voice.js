import {
  S,
  $,
  api,
  esc,
  btn,
  head,
  empty,
  modal,
  ask,
  toast,
  go,
  render,
  dirty,
  flush,
  project,
  val,
  money,
  date,
  media,
  download,
  choose,
  b64,
  getBlob,
  task,
  opt,
  grid,
  field,
  check,
  icon,
  run,
} from "./core.js";
import { RATE, size, clock, chunks, suggest, clipWav } from "./sound.js";
import {
  langs,
  remote,
  paid,
  review,
  title,
  ingest,
  drop,
  record,
} from "./provider.js";
import { decode, encode, analyse, waveform, scope } from "./wave.js";
import { samples } from "./samples.js";
import { takes } from "./projects.js";
let ref = null,
  range = [],
  redraw,
  sessionVoice = null;
const available = () => [
  ...(sessionVoice ? [sessionVoice] : []),
  ...S.library,
  ...S.voices.filter(
    (v) => !["failed", "inactive", "deleted", "processing"].includes(v.status),
  ),
];
export const voiceList = () =>
  Object.fromEntries([
    ["", "Choose a voice"],
    ...available().map((v) => [
      v.id,
      v.name + " · " + (v.blob ? "Session" : v.file ? "Local" : "Sarvam"),
    ]),
  ]);
const find = (id) => available().find((v) => v.id === id);
async function load(file) {
  if (file.size > 50000000) throw Error("Choose a reference under 50 MB.");
  let a;
  try {
    a = await decode(file);
  } catch {
    a = await decode(await api("convert", file, { "X-Format": "wav" }));
  }
  if (a.length < 5 * RATE || a.length > 600 * RATE)
    throw Error("Choose 5 seconds to 10 minutes of speech.");
  ref = { a, name: file.name || "Voice reference" };
  best();
  go("clone");
}
function best() {
  const len = Math.min(12, ref.a.length / RATE),
    at = suggest(ref.a, len);
  range = [at, at + len];
}
function clip() {
  const duration = range[1] - range[0];
  if (!ref || duration < 4.99999 || duration > 15.00001)
    throw Error("Select 5–15 seconds of clear speech.");
  return clipWav(ref.a, range[0], duration);
}
function consent() {
  if (!$("consent")?.checked)
    throw Error("Confirm permission to use the selected voice first.");
}
const permission = `<label class="check"><input id="consent" type="checkbox">I own or have permission to clone and use the selected voice(s).</label>`;
S.permission = permission;
const inputButtons = () =>
  btn("uploadRef", "upload", "Choose audio", "primary") +
  btn("recordRef", "mic", "Record") +
  (S.cap ? btn("source", "hard-drive", "Load Ritik’s MP3") : "");
S.views.clone = () =>
  title(btn("go", "library", "Voice library", "", "library")) +
  grid(
    `<h2>${icon("mic")}Reference recording</h2><p>Record one speaker in a quiet room. Aim for 10–15 seconds of natural speech with no background music.</p>${ref ? `<div id="drop" class="line">${inputButtons()}</div><hr>${waveform(ref.name)}<div class="line">${btn("best", "sparkles", "Suggest clip")}${btn("refDownload", "download", "Trimmed WAV")}</div><hr><h3>Selection analysis</h3><p id="quality"></p><p>Noise is estimated from the quietest 10% of windows. Silence threshold −45 dBFS. Check the clip by ear.</p>` : `<div id="drop" class="drop">${empty("audio-waveform", "Drop a recording here", "MP3, WAV, FLAC, M4A or WebM · Up to 50 MB")}<div class="line" style="justify-content:center;margin-top:18px">${inputButtons()}</div></div><p>Audio is processed locally. Only a selected clip is sent after confirmation.</p>`}`,
    `<h2>${icon("settings-2")}Voice details</h2>${field("voiceName", "Voice name", "text", "", 'placeholder="My narration" maxlength="100"')}${field("spoken", "Reference language", langs, "en-IN")}${field("tags", "Local tags", "text", "", 'placeholder="Narration, English"')}${permission}${btn("saveLocal", "save", "Save locally & use", "primary full")}${btn("once", "audio-lines", "Use once without saving", "full")}<hr>${check("denoiseVoice", "Remove background noise on Sarvam")}${btn("saveCloud", "cloud", "Save voice to Sarvam", "full")}<p>This stores a reusable voice in your Sarvam workspace.</p>`,
  );
S.init.clone = () => {
  drop("drop", load);
  if (ref)
    redraw = scope(ref.a, range, () => {
      $("consent").checked = false;
      const a = ref.a.subarray(...range.map((t) => Math.round(t * RATE)));
      if (a.length > 15 * RATE || a.length < 5 * RATE) {
        $("quality").textContent = "Select between 5 and 15 seconds.";
        return;
      }
      const q = analyse(a);
      $("quality").textContent =
        `RMS ${q.rms.toFixed(1)} dBFS · Noise floor ≈ ${q.noise.toFixed(1)} dBFS · ${(100 * q.silence).toFixed(1)}% silence · ${q.clipped} clipped samples`;
    });
};
function name() {
  const n = val("voiceName").trim();
  if (!n) throw Error("Name the voice first.");
  return n;
}
function selectVoice(id) {
  project().voice = id;
  dirty();
  go("speech");
}
Object.assign(S.actions, {
  uploadRef: () => choose("audio/*", load),
  recordRef: () => record(load),
  source: async () => load(await api("source", {}, { "X-Clip-Access": S.cap })),
  best() {
    best();
    S.init.clone();
  },
  refDownload() {
    download(clip(), "reference.wav");
  },
  once() {
    const blob = clip();
    consent();
    sessionVoice = {
      name: val("voiceName").trim() || "Unsaved reference",
      language: val("spoken"),
      id: crypto.randomUUID(),
      blob,
    };
    selectVoice(sessionVoice.id);
  },
  async saveLocal() {
    const n = name(),
      blob = clip();
    consent();
    const language = val("spoken"),
      tags = project().tags || "",
      doc = S.project;
    const audio = await ingest(blob);
    const item = {
      id: crypto.randomUUID(),
      name: n,
      tags,
      language,
      ...audio,
    };
    S.library.unshift(item);
    dirty("library");
    if (doc === S.project && S.page === "clone") selectVoice(item.id);
    await flush();
  },
  saveCloud() {
    const n = name(),
      blob = clip(),
      language = val("spoken"),
      denoise = $("denoiseVoice").checked;
    consent();
    if (!S.key) return S.actions.connect();
    ask(
      "Save to Sarvam?",
      "Upload this clip and name to your shared Sarvam workspace. Other members may access it. A separate registration price is unavailable. Check your plan first.",
      "Upload & save",
      async () => {
        const item = await remote("create", {
          name: n,
          clip: await b64(blob),
          consent: true,
          language,
          denoise,
        });
        S.voices.unshift(item);
        const local = await ingest(blob);
        S.library.unshift({
          ...item,
          ...local,
          id: crypto.randomUUID(),
          cloud: item.id,
          tags: project().tags || "",
        });
        dirty("library");
        selectVoice(item.id);
      },
    );
  },
  useVoice: selectVoice,
  starVoice(id) {
    const v = find(id);
    if (v.file) {
      v.fav = !v.fav;
      dirty("library");
    } else {
      const a = (S.prefs.stars ||= []);
      if (a.includes(id)) a.splice(a.indexOf(id), 1);
      else a.push(id);
      dirty("prefs");
    }
    render();
  },
  removeVoice(id) {
    ask(
      "Remove local voice?",
      "This removes the reference from the local library. Any saved Sarvam voice is unaffected.",
      "Remove",
      () => {
        S.library.splice(
          S.library.findIndex((v) => v.id === id),
          1,
        );
        dirty("library");
        render();
      },
    );
  },
  compareVoice: () => S.compare(S.library),
  voicePreview() {
    const v = find(val("voice"));
    if (v?.blob) return S.listen(v.blob, v.name);
    const file =
      v?.file ||
      S.library.find((l) => l.cloud === v?.id && v)?.file ||
      S.takes.find((t) => v && t.voice === v.id)?.file;
    if (!file)
      throw Error(
        "Choose a voice with a local reference or a previous take to preview it.",
      );
    return S.listen(file, v.name);
  },
});
const favorite = (v) => v.fav || S.prefs.stars?.includes(v.id);
function voices(filter = "") {
  return (
    available()
      .filter((v) =>
        [v.name, v.tags, v.language]
          .join(" ")
          .toLowerCase()
          .includes(filter.toLowerCase()),
      )
      .sort((a, b) => !!favorite(b) - !!favorite(a))
      .map((v) => {
        const file =
          v.file ||
          S.library.find((x) => x.cloud === v.id)?.file ||
          S.takes.find((x) => x.voice === v.id)?.file;
        return `<div class="row"><div class="grow"><b>${esc(v.name)}</b><p>${v.blob ? "Session" : v.file ? "Local" : "Sarvam"} · ${esc(langs[v.language] || v.language)} ${esc(v.tags)}${file ? "" : " · No local preview"}</p></div><div class="line">${btn("starVoice", "star", "", favorite(v) ? "ghost gold" : "ghost", v.id, "Favorite voice")}${file ? btn("playFile", "play", "Preview", "", file) : ""}${btn("useVoice", "audio-lines", "Use voice", "soft", v.id)}${v.file ? btn("removeVoice", "trash-2", "", "ghost", v.id, "Remove local voice") : ""}</div></div>`;
      })
      .join("") ||
    empty(
      "mic",
      "No matching voices",
      "Save a local reference or load voices from your Sarvam workspace.",
    )
  );
}
S.views.library = () =>
  head(
    "Voice library",
    "Keep multiple references and compare their sound.",
    btn("compareVoice", "headphones", "Compare") +
      btn("sync", "refresh-cw", S.key ? "Refresh Sarvam" : "Connect Sarvam") +
      btn("go", "plus", "Add voice", "primary", "clone"),
  ) +
  `<section><input id="voiceSearch" placeholder="Search by name, tag or language" aria-label="Search voices"><div id="savedRows">${voices()}</div></section>`;
S.init.library = () => {
  $("voiceSearch").oninput = () => {
    $("savedRows").innerHTML = voices(val("voiceSearch"));
  };
};

function lines(text, d = project()) {
  for (const rule of (d.dictionary || "").split("\n")) {
    const [word, replacement] = rule.split("=").map((x) => x.trim());
    if (word && replacement) {
      text = text.replaceAll(word, () => replacement);
      if (text.length > 100000) throw Error("Dictionary expansion too large.");
    }
  }
  return text
    .split(/\n+/)
    .flatMap((p, i) =>
      chunks(p).map((t) => ({ text: t, voice: d.voice, paragraph: i })),
    );
}
function estimate(parts) {
  return parts.reduce((n, p) => n + size(p.text) * 0.002, 0);
}
function counts() {
  const text = val("text"),
    n = text.trim() ? text.trim().split(/\s+/).length : 0,
    parts = lines(text),
    cost = estimate(parts);
  $("counter").textContent =
    `${n} words · ${size(text).toLocaleString()} characters · ≈ ${clock((n * 60) / (135 * Number(val("pace"))))}`;
  $("price").textContent = money(cost);
  $("speed").textContent = Number(val("pace")).toFixed(2) + "×";
  $("parts").textContent = parts.length + " API parts";
  $("paragraphs").innerHTML = text
    .split(/\n+/)
    .map((p, i) =>
      p.trim()
        ? `<div class="row"><div class="grow"><p>${i + 1}. ${esc(p.slice(0, 80))}</p></div>${btn("paragraph", "refresh-cw", "Generate", "ghost", i)}</div>`
        : "",
    )
    .join("");
}
S.views.speech = () =>
  title(btn("go", "wand-sparkles", "Script assistant", "", "writer")) +
  grid(
    `<div class="head"><h2>${icon("file-text")}Speech script</h2><div class="line">${btn("undo", "undo-2", "", "ghost", "", "Undo script")}${btn("redo", "redo-2", "", "ghost", "", "Redo script")}${btn("textImport", "upload", "Import TXT", "ghost")}</div></div><div class="line">${btn("template", "file-text", "Short sample", "soft", "sample")}${btn("template", "briefcase-business", "1 min · Job intro", "", "intro")}${btn("template", "x", "Clear", "ghost", "clear")}</div><textarea id="text" aria-label="Speech script" class="big" data-field="text" placeholder="Write or paste a script here. Start a new line for each paragraph…">${esc(project().text)}</textarea><div class="line spread"><p id="counter"></p>${btn("generate", "text-select", "Generate selection", "ghost", "selection")}</div><details><summary>Paragraphs & batch generation</summary><p>Generate any paragraph as a new take, or use Generate speech for all paragraphs in sequence.</p><div id="paragraphs"></div></details><div id="job">${queuePanel()}</div><hr><h2>Project takes</h2>${takes(S.takes.filter((t) => t.project === S.project.id).slice(0, 6))}`,
    `<h2>${icon("sliders-horizontal")}Speech settings</h2>${field("voice", "Voice", voiceList())}<div class="line">${btn("voicePreview", "play", "Preview", "ghost")}${btn("go", "plus", "Add voice", "ghost", "clone")}${btn("go", "library", "Library", "ghost", "library")}</div>${field("language", "Output language", langs, "en-IN")}<div class="line spread"><b>Speed</b>${btn("normal", "rotate-ccw", "Reset", "ghost")}<b id="speed"></b></div><input aria-label="Speech speed" type="range" min=".5" max="2" step=".05" id="pace" data-field="pace" value="${esc(project().pace || 1)}">${field("gap", "Paragraph pause · seconds (local)", "number", "0.35", 'min="0" max="5" step=".05"')}<details><summary>Pronunciation dictionary</summary>${field("dictionary", "Local replacements · one per line", "area", "", 'placeholder="SQL = sequel"')}</details>${permission}<hr><div class="line spread">Estimated cost<h2 id="price"></h2></div><div class="line spread"><p id="parts"></p><p>₹2 / 1,000 characters</p></div>${btn("generate", "audio-lines", "Generate speech", "primary full")}<p>Sarvam · Review your script and estimate before sending.</p>`,
  );
let undo = [],
  redo = [],
  last = "";
S.init.speech = () => {
  last = val("text");
  undo = [];
  redo = [];
  for (const id of ["text", "pace", "dictionary"])
    $(id).addEventListener("input", () => queueMicrotask(() => run(counts)));
  $("text").addEventListener("input", () => {
    undo.push(last);
    if (undo.length > 80) undo.shift();
    redo = [];
    last = val("text");
  });
  $("voice").onchange = () => {
    $("consent").checked = false;
  };
  counts();
};
function setText(s) {
  $("text").value = s;
  $("text").dispatchEvent(new Event("input", { bubbles: true }));
}
function history(from, to) {
  if (!from.length) throw Error("No more changes.");
  to.push(last);
  last = from.pop();
  project().text = $("text").value = last;
  dirty();
  counts();
}
Object.assign(S.actions, {
  undo: () => history(undo, redo),
  redo: () => history(redo, undo),
  normal() {
    project().pace = $("pace").value = "1";
    dirty();
    counts();
  },
  template(k) {
    const fn = () => setText(samples[k] || "");
    if (val("text").trim())
      ask("Replace the script?", "You can undo this edit.", "Replace", fn);
    else fn();
  },
  textImport: () =>
    choose(".txt", async (f) => {
      if (f.size > 400000) throw Error("Use a shorter document.");
      const text = await f.text();
      if (val("text"))
        ask("Replace script?", f.name, "Replace", () => setText(text));
      else setText(text);
    }),
  paragraph: (i) => start(lines(val("text").split(/\n+/)[i])),
  generate(mode) {
    const x = $("text");
    start(
      lines(
        mode === "selection"
          ? x.value.slice(x.selectionStart, x.selectionEnd)
          : x.value,
      ),
    );
  },
});
let running = null;
function queuePanel() {
  const q = running?.q || project().queue;
  if (!q) return "";
  return `<div class="sectionline"><h3>${running ? "Generating" : "Interrupted batch"} · ${q.done.length} / ${q.parts.length}</h3><progress value="${q.done.length}" max="${q.parts.length}"></progress><div class="line">${running ? btn("pause", "pause", running.pause ? "Pausing…" : "Pause after part") : btn("resume", "play", "Resume") + (q.done.length ? btn("partial", "download", "Save completed parts") : "")}${btn("cancel", "x", "Cancel")}</div>${q.pending ? "<p>Check Sarvam billing before retrying the unfinished part.</p>" : ""}${q.done.length ? "<details><summary>Completed sections</summary>" + q.done.map((p, i) => btn("download", "download", "Part " + (i + 1), "ghost", p.file)).join("") + "</details>" : ""}</div>`;
}
S.queuePanel = queuePanel;
function progress() {
  if ($("job")) $("job").innerHTML = queuePanel();
  if ($("modal").open && $("modal").querySelector("progress"))
    S.actions.tasks();
}
function start(parts, resume = false, kind = "Speech") {
  if (!parts.length) throw Error("Enter or select text first.");
  if (running) throw Error("A speech batch is already running.");
  if (project().queue && !resume)
    throw Error("Resume or cancel the existing batch first.");
  const d = S.project,
    q = resume
      ? project().queue
      : {
          parts,
          done: [],
          pace: +(project().pace || 1),
          language: project().language || "en-IN",
          gap: +(project().gap ?? 0.35),
          kind,
        };
  if (
    q.gap < 0 ||
    q.gap > 5 ||
    !Number.isFinite(q.gap) ||
    parts.length > 300 ||
    estimate(parts) > 120
  )
    throw Error(
      "Use up to 60,000 characters, 300 parts and a 0–5 second pause.",
    );
  const rest = parts.slice(q.done.length);
  if (rest.length) {
    if (rest.some((p) => !find(p.voice)))
      throw Error("Select each voice, or reconnect its Sarvam account first.");
    consent();
  }
  const duplicate = S.takes.some(
    (t) =>
      t.parts.map((p) => p.text).join(" ") ===
      parts.map((p) => p.text).join(" "),
  );
  const msg = `${duplicate ? "A take already exists for this text. " : ""}${q.pending ? "This attempt may already have been billed. " : ""}${rest.length} requests · ${langs[q.language]} · ${q.pace}×. Send text and ${rest.some((p) => find(p.voice).file || find(p.voice).blob) ? "selected reference clips with each local-voice part" : "saved voice IDs"} to Sarvam. Voices: ${[...new Set(rest.map((p) => find(p.voice).name))].join(", ")}. ${resume ? "Next section: " + (rest[0]?.text || "").slice(0, 90) : ""}`;
  if (!rest.length) return finish(d, q).then(render);
  review(
    resume ? "Resume speech?" : "Generate " + kind.toLowerCase() + "?",
    msg,
    estimate(rest),
    async () => {
      if (running) throw Error("A batch is running.");
      d.data.queue = q;
      running = { q, d };
      progress();
      try {
        for (const part of rest) {
          const voice = find(part.voice);
          if (!voice)
            throw Error("Voice unavailable. Reconnect or restore the source.");
          const src =
            voice.blob || voice.file
              ? { clip: await b64(voice.blob || (await getBlob(voice.file))) }
              : { voice: voice.id };
          q.pending = true;
          dirty(d.id);
          await flush();
          if (!running || running.d !== d) throw Error("Batch changed.");
          const r = await paid(
            "speech",
            {
              ...src,
              language: q.language,
              pace: q.pace,
              consent: true,
              text: part.text,
            },
            d.id,
          );
          q.done.push({ ...part, ...r });
          q.pending = false;
          dirty(d.id);
          await flush();
          progress();
          if (running.pause) break;
        }
        if (
          q.done.length === q.parts.length ||
          (running.cancel && q.done.length)
        )
          await finish(d, q);
        else if (running.cancel) {
          delete d.data.queue;
          dirty(d.id);
        }
      } finally {
        running = null;
        progress();
        if (S.project === d && ["speech", "podcast"].includes(S.page)) render();
      }
    },
  );
}
S.startSpeech = start;
async function finish(d, q, keep = false) {
  const audio = await api("merge", {
    parts: q.done.map((part, i) => ({
      file: part.file,
      pause:
        i === 0 ? 0 : q.done[i - 1].paragraph === part.paragraph ? 0.16 : q.gap,
    })),
  });
  const take = {
    ...audio,
    project: d.id,
    name: d.data.name + " · " + q.kind + " " + (S.takes.length + 1),
    voice: q.parts[0].voice,
    id: crypto.randomUUID(),
    parts: q.done,
    time: Date.now() / 1000,
  };
  S.takes.unshift(take);
  dirty("takes");
  d.data.lastTake = audio.file;
  if (q.kind === "Podcast") d.data.dialogue = audio.file;
  if (!keep) delete d.data.queue;
  dirty(d.id);
  await flush();
  await S.listen(audio.file, take.name, false);
  toast("Take saved to history");
  progress();
}
Object.assign(S.actions, {
  pause() {
    running.pause = true;
    progress();
    toast("Pausing after this request.");
  },
  resume() {
    S.actions.close();
    if (!["speech", "podcast"].includes(S.page)) {
      go("speech");
      return;
    }
    start(project().queue.parts, true);
  },
  cancel() {
    if (running) {
      running.cancel = running.pause = true;
      toast("Stopping after this request. Completed audio will be kept.");
      return;
    }
    ask(
      "Cancel remaining sections?",
      "Save completed parts first if needed. No further requests will be sent.",
      "Cancel batch",
      () => {
        delete project().queue;
        dirty();
        render();
      },
    );
  },
  partial() {
    S.actions.close();
    return finish(S.project, structuredClone(project().queue), true).then(
      render,
    );
  },
});
