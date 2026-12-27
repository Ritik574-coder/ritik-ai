import {
  S,
  $,
  api,
  esc,
  btn,
  empty,
  toast,
  go,
  render,
  dirty,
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
  ask,
} from "./core.js";
import { title, ingest, drop, langs } from "./provider.js";
import { voiceList } from "./voice.js";
import { parse } from "./writing.js";
import { bed, formats, mix, useMix } from "./editor.js";
import { decode, encode } from "./wave.js";
import { chunks, clock, RATE } from "./sound.js";
let previewURL = "",
  rendering = false;
const presets = {
  Interview:
    "Host: Welcome. Tell us about your project.\nGuest: [Describe your project here.]\nHost: What would you change next time?",
  Explainer:
    "Host: Today we explore [topic].\nGuest: Let’s start with a simple example.\nHost: What should listeners remember?",
};
const source = (key) =>
  `<label>${key === "narration" ? "Narration" : "Dialogue track"}<select id="${key}" data-field="${key}">${opt(Object.fromEntries([["", "Choose a take or upload audio"], ...(project()[key] ? [[project()[key], "Current audio"]] : []), ...S.takes.map((t) => [t.file, t.name])]), project()[key])}</select></label>${btn("mediaAudio", "upload", "Upload audio", "", key)}${project()[key] ? `<audio controls src="${media(project()[key])}"></audio>` : ""}`;
const track = (k, label) =>
  `<div class="row"><b>${esc(label)}</b><div class="line">${btn("mediaAudio", "upload", project()[k] ? "Replace" : "Add audio", "", k)}${project()[k] ? btn("playFile", "play", "", "ghost", project()[k], "Listen to " + label) + btn("clearTrack", "x", "", "ghost", k, "Remove " + label) : ""}</div></div>`;
S.views.podcast = () =>
  title() +
  grid(
    `<h2>${icon("podcast")}Episode script</h2><p>Start each turn with Host, Guest or Speaker 3 followed by a colon. Replace bracketed prompts before generation.</p><div class="line">${Object.keys(
      presets,
    )
      .map((k) => btn("episode", "file-text", k, "", k))
      .join(
        "",
      )}</div>${field("dialog", "Dialogue", "area", "", 'rows="10" placeholder="Host: Welcome to the show.&#10;Guest: Thanks for having me."')}${S.permission}${btn("episodeGenerate", "audio-lines", "Generate dialogue", "primary")}<div id="job">${S.queuePanel()}</div><hr><h2>Episode timeline</h2><div class="strip">${
      ["introFile", "dialogue", "outroFile"]
        .filter((k) => project()[k])
        .map((k) =>
          btn(
            "playFile",
            "play",
            k === "introFile"
              ? "Intro"
              : k === "outroFile"
                ? "Outro"
                : "Dialogue",
            "soft",
            project()[k],
          ),
        )
        .join("") || "<p>Add a dialogue track to start mixing.</p>"
    }</div>${track("introFile", "Intro")}${source("dialogue")}${track("outroFile", "Outro")}`,
    `<h2>${icon("mic")}Speakers</h2>${field("host", "Host", voiceList())}${field("guest", "Guest", voiceList())}${field("third", "Speaker 3", voiceList())}${field("language", "Output language", langs)}${field("gap", "Pause between turns · s", "number", ".35", 'min="0" max="5" step=".05"')}<hr>${bed()}${check("balance", "Balance levels across clips")}${formats()}${btn("episodeMix", "play", "Preview episode", "full", "preview")}${btn("episodeMix", "download", "Export episode", "primary full", "all")}`,
  );
async function episodeMix(mode) {
  const d = structuredClone(project());
  if (!d.dialogue) throw Error("Generate or import dialogue first.");
  const take = S.takes.find((t) => t.file === d.dialogue);
  const clips = [
    d.introFile,
    ...(d.balance && take ? take.parts.map((x) => x.file) : [d.dialogue]),
    d.outroFile,
  ].filter(Boolean);
  const blocks = [];
  let n = 0;
  for (const file of clips) {
    const samples = await decode(await getBlob(file));
    if (d.balance) {
      let power = 0,
        peak = 0;
      for (const v of samples) {
        power += v * v;
        peak = Math.max(peak, Math.abs(v));
      }
      const gain = Math.min(
        0.12 / (Math.sqrt(power / samples.length) || 1),
        0.95 / (peak || 1),
        5,
      );
      for (let i = 0; i < samples.length; i++) samples[i] *= gain;
    }
    if (blocks.length) {
      const gap = new Float32Array(
        Math.round(Math.min(5, Math.max(0, +(d.gap ?? 0.35))) * RATE),
      );
      blocks.push(gap);
      n += gap.length;
    }
    blocks.push(samples);
    n += samples.length;
    if (n > RATE * 1800) throw Error("Episode exceeds 30 minutes.");
  }
  const all = new Float32Array(n);
  let at = 0;
  for (const x of blocks) {
    all.set(x, at);
    at += x.length;
  }
  await mix(all, mode, {
    normalize: !!d.balance,
    gain: 1,
    speed: 1,
    in: 0,
    out: 0,
    bass: 0,
    treble: 0,
    silence: false,
    denoise: false,
    compress: false,
  });
}
async function addMedia(k, file) {
  const d = S.project,
    a = await ingest(file);
  d.data[k] = a.file;
  dirty(d.id);
  render();
}
Object.assign(S.actions, {
  mediaAudio: (k) => choose("audio/*", (file) => addMedia(k, file)),
  clearTrack(k) {
    delete project()[k];
    dirty();
    render();
  },
  episode(k) {
    const fn = () => {
      project().dialog = presets[k];
      dirty();
      render();
    };
    if (val("dialog")) ask("Replace dialogue?", k + " template", "Replace", fn);
    else fn();
  },
  episodeGenerate() {
    const parts = val("dialog")
      .split("\n")
      .filter((x) => x.trim())
      .flatMap((line, i) => {
        const m = line.match(/^\s*(Host|Guest|Speaker 3):\s*(.+)$/i);
        if (!m || !m[2].trim())
          throw Error("Check speaker and text on turn " + (i + 1));
        const id = { host: "host", guest: "guest", "speaker 3": "third" }[
          m[1].toLowerCase()
        ];
        return chunks(m[2]).map((text) => ({
          text,
          voice: val(id),
          paragraph: i,
        }));
      });
    S.startSpeech(parts, false, "Podcast");
  },
  episodeMix,
});
function scenes() {
  return (project().scenes || [])
    .map(
      (name, i) =>
        `<div><img src="${media(name)}" alt="Scene ${i + 1}">${field("weight" + i, "Length ×", "number", 1, 'min=".1" max="100" step=".1"')}<div class="line">${i ? btn("moveScene", "arrow-left", "", "ghost", i, "Move left") : ""}${btn("removeScene", "x", "", "ghost", i, "Remove scene")}</div></div>`,
    )
    .join("");
}
function scenePanel() {
  return `<div class="drop" id="drop">${empty("images", "Drop a portrait or scene", "JPEG or PNG · Up to 12 images", btn("images", "plus", "Add scenes", "primary"))}</div>
  ${field("storyboard", "Script and storyboard", "area", "", 'placeholder="Outline each scene, then add matching images and narration."')}
  <div class="line">${btn("scriptBoard", "file-text", "Use narration script")}${btn("go", "files", "Export history", "", "assets")}</div>
  <div class="strip">${scenes()}</div>
  <p>Scene lengths are proportional to their weights. A weight of 2 gets twice as much time as 1. Drag an audio file here or choose a soundtrack below.</p>`;
}
function clipPanel() {
  const d = project();
  return `<div id="drop" class="${d.videoFile ? "" : "drop"}">${
    d.videoFile
      ? `<video id="clipPlayer" controls preload="metadata" src="${media(d.videoFile)}"></video>
  <div class="line spread"><p>${esc(d.videoName)} · ${clock(+d.clipDuration)}</p>${btn("clipUpload", "upload", "Replace MP4")}</div>
  <div class="two">${field("clipStart", "Start · seconds", "number", 0, 'min="0" step=".01"')}${field("clipEnd", "End · seconds", "number", d.clipDuration, 'min="0" step=".01"')}</div>
  <div class="line">${btn("markClip", "scissors", "Set start", "", "clipStart")}${btn("markClip", "scissors", "Set end", "", "clipEnd")}${btn("playClip", "play", "Play trim")}</div>
  <p>Move the playhead to mark a boundary. Subtitle times start at the beginning of the trim.</p>`
      : empty(
          "film",
          "Drop an MP4 here",
          "Up to 100 MB · 10 minutes · H.264 recommended",
          btn("clipUpload", "upload", "Import MP4", "primary"),
        )
  }</div>`;
}
S.views.video = () => {
  const d = project(),
    clip = d.videoMode === "clip";
  return (
    title(
      btn("go", "files", "Exports", "", "assets") +
        btn("renderVideo", "play", "Render preview") +
        btn("renderVideo", "download", "Export MP4", "primary", "download"),
    ) +
    grid(
      `<div class="tabs">${btn("videoMode", "images", "Image scenes", !clip ? "selected" : "", "images")}${btn("videoMode", "film", "Edit MP4", clip ? "selected" : "", "clip")}</div>
  <p id="renderStatus" role="status"></p>
  <details><summary>Workflow presets</summary><p>Save these settings and media links for reviewed local renders in Automation Center. Each run needs your approval.</p><div class="line"><input id="presetName" maxlength="120" aria-label="Video preset name" placeholder="Video preset name">${btn("saveRenderPreset", "save", "Save preset")}</div></details>
  <div id="rendered"></div>${clip ? clipPanel() : scenePanel()}
  <hr><h2>${icon("audio-lines")}Soundtrack</h2>
  ${clip ? check("replaceSound", "Replace the original audio with narration") : ""}
  ${!clip || d.replaceSound ? source("narration") + `<div class="line">${d.edits?.length ? btn("videoMix", "sliders-horizontal", "Use Audio Editor mix") : btn("go", "mic", "Record in Audio Editor", "", "editor")}${d.narration ? btn("clearTrack", "x", "Remove narration", "ghost", "narration") : ""}</div>` : "<p>The exported clip keeps its original audio, if present.</p>"}
  <hr><h2>${icon("captions")}Subtitles</h2>${field("captions", "Editable timing · seconds", "area", "", 'placeholder="0.00 --> 3.50 | Caption text"')}
  <div class="line">${!clip || d.replaceSound ? btn("videoStt", "scan-text", "Transcribe narration") : ""}${btn("fromTranscript", "copy", "Use transcript")}</div>`,
      `<h2>${icon("settings-2")}Composition</h2>${field("ratio", "Aspect ratio", { "16:9": "16:9 · YouTube", "9:16": "9:16 · Shorts", "1:1": "1:1 · Square", "4:5": "4:5 · Social" })}${field("background", "Canvas background", ["Midnight", "Graphite", "Pearl", "Ocean"])}${field("overlay", "Animated title")}${field("brand", "Brand watermark")}${field("intro", "Opening text")}${field("outro", "Closing text")}${check("fade", clip ? "Fade in and out" : "Fade between scenes")}<p>MP4 · H.264 · 24 fps · up to 10 minutes. Opening and closing titles last up to two seconds each.</p><hr><p>Rendering stays on this computer. No API key is required.</p>`,
    )
  );
};
async function images(files) {
  const d = S.project;
  if (files.length + (d.data.scenes || []).length > 12)
    throw Error("Use up to 12 scenes.");
  const added = [];
  for (const file of files) added.push((await ingest(file, "jpg")).file);
  (d.data.scenes ||= []).push(...added);
  d.data.videoMode = "images";
  dirty(d.id);
  if (S.project === d && S.page === "video") render();
}
async function importClip(file) {
  if (!file.size || file.size > 100000000)
    throw Error("Choose an MP4 under 100 MB.");
  const doc = S.project;
  const response = await task("Inspecting MP4", () => api("clip", file));
  Object.assign(doc.data, {
    videoFile: response.file,
    videoMode: "clip",
    videoName: file.name,
    clipDuration: response.duration,
    clipStart: 0,
    clipEnd: response.duration,
    replaceSound: false,
  });
  dirty(doc.id);
  if (S.project === doc && S.page === "video") render();
}
function bounds() {
  const d = project(),
    start = Number(d.clipStart),
    end = Number(d.clipEnd);
  if (!(start >= 0 && end <= d.clipDuration && end - start >= 0.25))
    throw Error(
      "Choose a trim of at least 0.25 seconds within the source video.",
    );
  return { start, end };
}
function payload() {
  const d = project(),
    clip = d.videoMode === "clip";
  if (clip && !d.videoFile) throw Error("Import an MP4 to edit.");
  if (!clip && !d.scenes?.length)
    throw Error("Add an image first, or switch to Edit MP4.");
  if ((!clip || d.replaceSound) && !d.narration)
    throw Error("Choose narration, upload audio or use your Audio Editor mix.");
  return {
    renderer: clip ? "clip" : "slideshow",
    ...(clip
      ? { file: d.videoFile, ...bounds() }
      : {
          images: d.scenes,
          weights: d.scenes.map((_, i) => d["weight" + i] ?? 1),
        }),
    audio: clip && !d.replaceSound ? undefined : d.narration,
    ratio: val("ratio"),
    background: val("background"),
    title: d.overlay,
    brand: d.brand,
    intro: d.intro,
    outro: d.outro,
    fade: d.fade,
    captions: parse(d.captions),
  };
}
let result, owner, signature;
function updateStatus(message) {
  if ($("renderStatus")) $("renderStatus").textContent = message;
}
function showPreview() {
  const panel = $("rendered");
  if (!panel) return;
  let current = false;
  try {
    current =
      result &&
      owner === S.project.id &&
      signature === JSON.stringify(payload());
  } catch {}
  if (!current) {
    panel.replaceChildren();
    return;
  }
  if (!panel.firstChild)
    panel.innerHTML = `<video id="finalVideo" controls src="${previewURL}"></video>${btn("exportVideo", "download", "Download this MP4", "primary")}<hr>`;
}
S.init.video = () => {
  drop("drop", async (file) => {
    if (file.type === "video/mp4" || /\.mp4$/i.test(file.name))
      return importClip(file);
    if (file.type.startsWith("audio/")) {
      if (project().videoMode === "clip") project().replaceSound = true;
      return addMedia("narration", file);
    }
    return images([file]);
  });
  for (const id of ["narration", "replaceSound"])
    if ($(id)) $(id).onchange = () => render();
  document.querySelector("main .work").oninput = () => {
    showPreview();
    if (!rendering) updateStatus("");
  };
  showPreview();
  if (rendering)
    updateStatus(
      "Rendering locally… You can keep working in another workspace.",
    );
};
S.init.podcast = () => {
  $("dialogue").onchange = () => render();
  for (const k of ["host", "guest", "third"])
    $(k).onchange = () => {
      $("consent").checked = false;
    };
};
Object.assign(S.actions, {
  videoMode(mode) {
    project().videoMode = mode;
    dirty();
    render();
  },
  clipUpload: () => choose("video/mp4,.mp4", importClip),
  markClip(key) {
    const v = $("clipPlayer");
    if (!v.readyState) throw Error("Wait for the MP4 to load.");
    project()[key] = $(key).value = String(
      Math.min(project().clipDuration, Number(v.currentTime.toFixed(2))),
    );
    dirty();
    showPreview();
  },
  async playClip() {
    const v = $("clipPlayer"),
      { start, end } = bounds();
    $("sound").pause();
    v.currentTime = start;
    v.ontimeupdate = () => {
      if (v.currentTime >= end) {
        v.pause();
        v.ontimeupdate = null;
      }
    };
    await v.play();
  },
  videoMix: () => useMix(),
  images: () => choose("image/jpeg,image/png", images, true),
  scriptBoard() {
    if (!project().text)
      throw Error("Add a narration script in Text to Speech.");
    if (
      project().storyboard &&
      !confirm("Replace storyboard notes with the narration script?")
    )
      return;
    project().storyboard = project().text;
    dirty();
    render();
  },
  removeScene(i) {
    for (let j = +i; j < project().scenes.length - 1; j++)
      project()["weight" + j] = project()["weight" + (j + 1)] ?? 1;
    delete project()["weight" + (project().scenes.length - 1)];
    project().scenes.splice(+i, 1);
    dirty();
    render();
  },
  moveScene(i) {
    const list = project().scenes;
    const a = "weight" + i,
      b = "weight" + (i - 1);
    [project()[a], project()[b]] = [project()[b] ?? 1, project()[a] ?? 1];
    list.splice(i - 1, 0, list.splice(i, 1)[0]);
    dirty();
    render();
  },
  fromTranscript() {
    if (!project().transcript) throw Error("No project transcript yet.");
    project().captions = project().transcript;
    dirty();
    render();
  },
  async videoStt() {
    const d = project();
    if (!d.narration) throw Error("Choose a narration track first.");
    const length = (await decode(await getBlob(d.narration))).length / RATE;
    if (d !== project()) return;
    Object.assign(d, {
      sttName: "Video narration",
      sttFile: d.narration,
      sttDuration: length,
    });
    dirty();
    go("stt");
  },
  async saveRenderPreset() {
    const name = val("presetName").trim();
    if (!name) throw Error("Enter a preset name.");
    await api("render", {
      op: "preset",
      id: crypto.randomUUID(),
      config: { ...payload(), name, project: S.project.id },
    });
    toast("Saved in Automation Center");
  },
  stopRender: (id) => api("render", { op: "cancel", id }),
  exportVideo() {
    if (result && owner === S.project.id)
      download(previewURL, project().name + ".mp4");
  },
  async renderVideo(mode, button) {
    if (rendering) throw Error("A video is already rendering.");
    const doc = S.project;
    try {
      const config = payload(),
        tag = JSON.stringify(config);
      if (!result || owner !== doc.id || signature !== tag) {
        rendering = button.disabled = true;
        updateStatus(
          "Rendering locally… You can keep working in another workspace.",
        );
        const blob = await task("Rendering MP4", async () => {
          const id = crypto.randomUUID();
          let job = await api("render", {
            op: "submit",
            id,
            config: { ...config, project: doc.id, name: doc.data.name },
          });
          while (["Queued", "Rendering"].includes(job.state)) {
            if ($("renderStatus") && S.project === doc)
              $("renderStatus").innerHTML =
                esc(job.state) +
                " · " +
                job.progress +
                "% " +
                btn("stopRender", "circle-stop", "Cancel", "ghost", id);
            await new Promise((resolve) => setTimeout(resolve, 900));
            job = await api("render", { op: "status", id });
          }
          if (job.state !== "Ready")
            throw Error(job.error || "Render cancelled.");
          return job;
        });
        previewURL = media(blob.file);
        result = blob;
        owner = doc.id;
        signature = tag;
      }
      if (mode === "download") download(previewURL, doc.data.name + ".mp4");
      if (S.project === doc && S.page === "video") {
        showPreview();
        updateStatus(
          $("finalVideo")
            ? "MP4 ready · " + (result.size / 1e6).toFixed(2) + " MB"
            : "Settings changed. Render again to preview these edits.",
        );
        if ($("finalVideo"))
          $("finalVideo").scrollIntoView({ block: "nearest" });
      } else toast("Video ready in " + doc.data.name);
    } catch (e) {
      if (S.project === doc) updateStatus(e.message);
      throw e;
    } finally {
      rendering = button.disabled = false;
    }
  },
});
