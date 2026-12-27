import {
  S,
  $,
  api,
  esc,
  btn,
  empty,
  toast,
  modal,
  go,
  render,
  dirty,
  flush,
  project,
  val,
  media,
  download,
  choose,
  getBlob,
  task,
  opt,
  grid,
  field,
  check,
  icon,
  run,
} from "./core.js";
import { RATE, clock } from "./sound.js";
import { title, ingest, drop, record } from "./provider.js";
import { decode, encode, waveform, scope } from "./wave.js";
let data,
  range = [],
  clipboard = [],
  undo = [],
  redo = [],
  id,
  serial = 0;
const length = (list) => list.reduce((n, x) => n + x.n, 0);
export function slice(list, start, end) {
  const out = [];
  let cursor = 0;
  for (const p of list) {
    const a = Math.max(cursor, start),
      b = Math.min(cursor + p.n, end);
    if (b > a) out.push({ ...p, n: b - a, at: p.at + a - cursor });
    cursor += p.n;
  }
  return out;
}
async function build(list) {
  const n = length(list);
  if (!n || n > 1800 * RATE || list.length > 1000)
    throw Error("Use 1–1,000 clips and a timeline up to 30 minutes.");
  const a = new Float32Array(n);
  for (const file of new Set(list.map((x) => x.file).filter(Boolean))) {
    const samples = await decode(await getBlob(file));
    let at = 0;
    for (const p of list) {
      if (p.file === file) a.set(samples.subarray(p.at, p.at + p.n), at);
      at += p.n;
    }
  }
  return a;
}
function set(list) {
  if (!length(list) || length(list) > 1800 * RATE || list.length > 1000)
    throw Error("Keep some audio and stay within 30 minutes and 1,000 clips.");
  if (project().edits) undo.push(project().edits);
  redo = [];
  project().edits = list;
  dirty();
  render();
}
async function load(file, mode) {
  const d = S.project;
  const x =
    typeof file === "string"
      ? { file, duration: (await decode(await getBlob(file))).length / RATE }
      : await ingest(file);
  if (S.project !== d)
    throw Error("Project changed. Import again in the intended project.");
  if (mode === "bed") {
    project().bed = x.file;
    dirty();
    render();
    return;
  }
  const p = {
    file: x.file,
    n: Math.round(x.duration * RATE),
    at: 0,
    name: file.name || "Generated take",
  };
  if (!project().edits || mode !== "append") project().original = x.file;
  set(mode === "append" ? [...(project().edits || []), p] : [p]);
}
const controls = [
  ["cut", "scissors", "Cut"],
  ["copy", "copy", "Copy"],
  ["paste", "clipboard", "Paste"],
  ["trim", "text-select", "Trim"],
  ["split", "split", "Split"],
  ["silence", "plus", "Silence"],
  ["undo", "undo-2", "Undo"],
  ["redo", "redo-2", "Redo"],
];
const fx = (id, label, def, min, max, step) =>
  field(id, label, "number", def, `min="${min}" max="${max}" step="${step}"`);
export function bed() {
  return `<h3>Background audio</h3><p>Import your own music. It loops to match the main track.</p><div class="line">${btn("bed", "music-2", project().bed ? "Replace audio" : "Add audio")}${project().bed ? btn("unbed", "x", "Remove", "ghost") : ""}</div>${project().bed ? `<div class="bed">Track 2 · Background audio</div>${fx("music", "Music gain · 1 = original", 0.15, 0, 2, 0.05)}` : ""}`;
}
export function formats() {
  return `<div class="two">${field("format", "Format", { wav: "WAV", mp3: "MP3", flac: "FLAC" }, "wav")}${field("rate", "Sample rate", ["24000", "44100", "48000", "16000"], "24000")}</div>`;
}
function inspector() {
  return `<h2>${icon("sliders-horizontal")}Local effects</h2><div class="two">${fx("gain", "Gain · ×", 1, 0, 4, 0.1)}${fx("speedFx", "Speed · ×", 1, 0.5, 2, 0.05)}${fx("fadeIn", "Fade in · s", 0, 0, 30, 0.1)}${fx("fadeOut", "Fade out · s", 0, 0, 30, 0.1)}${fx("pitch", "Pitch · semitones", 0, -12, 12, 0.5)}${fx("bass", "Bass · dB", 0, -15, 15, 1)}${fx("treble", "Treble · dB", 0, -15, 15, 1)}</div>${check("normalize", "Normalize loudness to −16 LUFS")}${check("denoise", "Reduce background noise")}${check("compress", "Compress dynamics")}${check("silence", "Remove long silences")}<hr>${bed()}<hr>`;
}
S.views.editor = () => {
  const list = project().edits;
  return (
    title(
      list
        ? btn("mix", "play", "Preview mix", "", "preview") +
            btn("mix", "clapperboard", "Send to Video", "", "video") +
            btn("mix", "download", "Export mix", "primary", "all")
        : "",
    ) +
    grid(
      `<h2>${icon("audio-waveform")}Audio timeline</h2><p id="audioStatus" role="status"></p><div id="drop" class="${list ? "line" : "drop"}">${list ? "" : empty("file-audio", "Drop audio here", "Files stay local. Edit a mono 24 kHz working copy, up to 30 minutes.")}<div class="line" style="justify-content:center;margin:12px 0">${btn("uploadAudio", "upload", list ? "Replace" : "Import audio", "primary")}${btn("recordAudio", "mic", "Record")}${S.takes.length ? btn("pickTake", "audio-lines", "Use a take") : ""}${list ? btn("uploadAudio", "merge", "Append", "", "append") : ""}</div></div>${list ? `<hr><div id="timeline"><div class="skeleton"></div></div>` : ""}`,
      (list
        ? `<h2>${icon("download")}Export audio</h2>${formats()}${btn("mix", "scissors", "Export selection", "full", "selection")}<hr>`
        : "") + inspector(),
    )
  );
};
S.releaseEditor = () => {
  data = null;
  serial++;
  delete S.actions.preview;
};
S.init.editor = () => {
  if (id !== S.project.id) {
    id = S.project.id;
    undo = [];
    redo = [];
    clipboard = [];
  }
  drop("drop", (file) => load(file, project().edits ? "append" : ""));
  const list = project().edits,
    token = ++serial;
  data = null;
  if (!list) return;
  run(async () => {
    let a;
    try {
      a = await build(list);
    } catch (e) {
      if (token === serial && $("timeline"))
        $("timeline").innerHTML = empty(
          "circle-alert",
          "Could not open the timeline",
          e.message + " Replace the audio or restore a project backup.",
        );
      return;
    }
    if (token !== serial || !$("timeline")) return;
    data = a;
    range = [0, a.length / RATE];
    $("timeline").innerHTML =
      waveform("Track 1 · " + clock(a.length / RATE)) +
      `<div class="strip">${list.map((p) => `<span style="flex:${p.n}">${esc(p.name)} · ${(p.n / RATE).toFixed(2)}s</span>`).join("")}</div><div class="line">${controls.map(([key, i, t]) => btn("edit", i, t, "", key)).join("")}</div>${fx("silenceLength", "Insert silence at selection start · seconds", 1, 0.05, 60, 0.1)}<p>Split and paste use the selection start. Trim keeps the selection. Use Preview mix to listen to both tracks.</p>${btn("original", "rotate-ccw", "Restore original", "ghost")}`;
    scope(a, range);
  });
};
let mixing = false;
export async function mix(a, mode, extra = {}) {
  if (mixing) throw Error("Please wait for the current mix to finish.");
  const doc = S.project;
  mixing = true;
  try {
    const d = structuredClone(project());
    const ext = ["preview", "video"].includes(mode) ? "wav" : d.format || "wav";
    if ($("audioStatus"))
      $("audioStatus").textContent = "Rendering the mix locally…";
    await task("Rendering audio", async () => {
      const source = Array.isArray(a)
        ? { edits: a }
        : { file: (await ingest(await encode(a))).file };
      const result = await api("process", {
        ...source,
        saveMix: mode === "video",
        format: ext,
        rate: mode === "video" ? 24000 : d.rate || 24000,
        bed: d.bed,
        music: d.music,
        gain: d.gain,
        speed: d.speedFx,
        in: d.fadeIn,
        out: d.fadeOut,
        pitch: d.pitch,
        bass: d.bass,
        treble: d.treble,
        normalize: d.normalize,
        silence: d.silence,
        denoise: d.denoise,
        compress: d.compress,
        ...extra,
      });
      if (mode === "video") {
        doc.data.narration = result.file;
        if (doc.data.videoMode === "clip") doc.data.replaceSound = true;
        dirty(doc.id);
        await flush();
        if (doc === S.project && ["editor", "video"].includes(S.page))
          go("video");
        toast("Audio mix saved as video narration.");
      } else if (mode === "preview") await S.listen(result, "Mix preview");
      else download(result, d.name + "." + ext);
      if ($("audioStatus"))
        $("audioStatus").textContent =
          mode === "preview"
            ? "Mix loaded in the bottom player."
            : "Export ready · " + ext.toUpperCase();
    });
  } catch (e) {
    if ($("audioStatus")) $("audioStatus").textContent = e.message;
    throw e;
  } finally {
    mixing = false;
  }
}
export async function useMix() {
  if (!project().edits?.length) throw Error("Add audio to the editor first.");
  return mix(project().edits, "video");
}
Object.assign(S.actions, {
  pickTake() {
    modal(
      "Choose a take",
      S.takes
        .map((t) => btn("loadTake", "audio-lines", t.name, "full", t.file))
        .join(""),
    );
  },
  loadTake(file) {
    S.actions.close();
    return load(file, project().edits?.length ? "append" : "");
  },
  uploadAudio: (mode) => choose("audio/*", (f) => load(f, mode)),
  recordAudio: () => record((f) => load(f, "")),
  async editFile(file) {
    await go("editor");
    await load(file, "");
  },
  bed: () => choose("audio/*", (f) => load(f, "bed")),
  unbed() {
    delete project().bed;
    dirty();
    render();
  },
  original: () => load(project().original, ""),
  edit(action) {
    if (!data) throw Error("Import audio first.");
    const [a, b] = range.map((n) => Math.round(n * RATE)),
      list = project().edits;
    const left = slice(list, 0, a),
      sel = slice(list, a, b),
      right = slice(list, b, data.length),
      rest = slice(list, a, data.length);
    switch (action) {
      case "cut":
      case "copy":
        clipboard = sel;
        if (action === "cut") set([...left, ...right]);
        else toast("Selection copied.");
        break;
      case "paste":
        if (!clipboard.length) throw Error("Copy a selection first.");
        set([...left, ...clipboard, ...rest]);
        break;
      case "trim":
        set(sel);
        break;
      case "split":
        if (!a) throw Error("Move the start handle to the split point.");
        set([...left, ...rest]);
        break;
      case "silence": {
        const sec = +val("silenceLength");
        if (sec < 0.05 || sec > 60) throw Error("Choose 0.05–60 seconds.");
        set([
          ...left,
          { n: Math.round(sec * RATE), at: 0, name: "Silence" },
          ...rest,
        ]);
        break;
      }
      case "undo":
      case "redo": {
        const [from, to] = action === "undo" ? [undo, redo] : [redo, undo];
        if (!from.length) throw Error("No more changes.");
        to.push(list);
        project().edits = from.pop();
        dirty();
        render();
        break;
      }
    }
  },
  mix(mode) {
    const list = project().edits;
    if (!list?.length) throw Error("Import audio first.");
    if (mode === "selection" && !data)
      throw Error("Wait for the waveform to finish loading.");
    const selected =
      mode === "selection"
        ? slice(list, ...range.map((n) => Math.round(n * RATE)))
        : list;
    return mix(selected, mode);
  },
});
