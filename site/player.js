import {
  S,
  $,
  btn,
  icon,
  toast,
  media,
  getBlob,
  download,
  api,
  modal,
  run,
  esc,
} from "./core.js";
import { clock } from "./sound.js";
const audio = $("sound");
let source,
  peaks = [],
  url = "";
$("player").innerHTML =
  `<div class="tile">${icon("audio-lines")}</div><div class="grow"><b id="now">No audio loaded</b><p id="track">Studio player</p></div>${btn("jump", "rewind", "", "ghost jump", -5, "Back five seconds")}${btn("play", "play", "", "primary play", "", "Play audio")}${btn("jump", "fast-forward", "", "ghost jump", 5, "Forward five seconds")}<time id="elapsed">0:00</time><div class="scrub"><canvas width="1600" height="80" id="bars"></canvas><input type="range" min="0" max="1000" value="0" id="seek" aria-label="Seek audio"></div><time id="total">0:00</time>${btn("mute", "volume-2", "", "ghost", "", "Toggle mute")}<input type="range" min="0" max="1" step=".01" value="1" id="vol" aria-label="Volume">${btn("export", "download", "Export")}`;
document.querySelector("[data-do=mute]").id = "mute";
const play = document.querySelector("[data-do=play]"),
  exp = document.querySelector("[data-do=export]");
play.disabled = exp.disabled = true;
function paint() {
  const c = $("bars"),
    g = c.getContext("2d"),
    n = audio.currentTime / audio.duration || 0;
  $("seek").value = n * 1000;
  $("elapsed").textContent = clock(audio.currentTime);
  $("total").textContent = clock(audio.duration || 0);
  g.clearRect(0, 0, 1600, 80);
  for (let i = 0; i < 200; i++) {
    g.fillStyle = i / 200 < n ? "#9374ff" : "#7d839866";
    const h = peaks.length ? Math.max(4, peaks[i] * 76) : 5;
    g.fillRect(i * 8, 40 - h / 2, 5, h);
  }
}
paint();
audio.ontimeupdate = audio.onloadedmetadata = paint;
audio.onplay = audio.onpause = () => {
  play.innerHTML = icon(audio.paused ? "play" : "pause");
  play.title = audio.paused ? "Play audio" : "Pause audio";
  play.setAttribute("aria-label", play.title);
};
$("seek").oninput = (e) => {
  if (audio.duration)
    audio.currentTime = (audio.duration * e.target.value) / 1000;
};
$("vol").oninput = (e) => {
  audio.muted = false;
  audio.volume = e.target.value;
  $("mute").classList.remove("active");
};
S.listen = async (file, name = "Audio preview", auto = true) => {
  document.body.classList.remove("planning");
  const blob = typeof file === "string" ? await getBlob(file) : file;
  if (url) URL.revokeObjectURL(url);
  source = blob;
  S.current = file;
  url = URL.createObjectURL(blob);
  audio.src = url;
  $("now").textContent = name;
  $("track").textContent =
    blob.type.split("/").pop().toUpperCase() + " · Local audio";
  play.disabled = exp.disabled = false;
  peaks = [];
  paint();
  if (auto) audio.play().catch(() => toast("Press play to preview audio."));
  if (blob.size > 65000000) return;
  try {
    const decoded = await new OfflineAudioContext(1, 1, 8000).decodeAudioData(
      await blob.arrayBuffer(),
    );
    if (source !== blob) return;
    const a = decoded.getChannelData(0);
    peaks = Array.from({ length: 200 }, (_, j) => {
      let p = 0;
      for (
        let i = Math.floor((j * a.length) / 200);
        i < ((j + 1) * a.length) / 200;
        i += 4
      )
        p = Math.max(p, Math.abs(a[i]));
      return Math.sqrt(p);
    });
    paint();
  } catch {
    toast("Waveform unavailable for this file.");
  }
};
Object.assign(S.actions, {
  playFile: (file) =>
    S.listen(
      file,
      S.takes.find((t) => t.file === file)?.name ||
        S.library.find((v) => v.file === file)?.name,
    ),
  play() {
    if (source) return audio.paused ? audio.play() : audio.pause();
  },
  jump(n) {
    if (source) audio.currentTime = Math.max(0, audio.currentTime + Number(n));
  },
  mute() {
    audio.muted = !audio.muted;
    $("mute").classList.toggle("active", audio.muted);
  },
  export() {
    modal(
      "Export audio",
      `<p>${esc($("now").textContent)}</p><div class="line">${["wav", "mp3", "flac"].map((ext) => btn("format", "download", ext.toUpperCase(), "", ext)).join("")}</div>`,
    );
  },
  async format(ext) {
    const original = source;
    S.actions.close();
    const blob =
      original.type ===
      { wav: "audio/wav", mp3: "audio/mpeg", flac: "audio/flac" }[ext]
        ? original
        : await api("convert", original, { "X-Format": ext });
    download(blob, "Studio-audio." + ext);
  },
});
