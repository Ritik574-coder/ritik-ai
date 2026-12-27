import { S, $, btn, esc, run } from "./core.js";
import { RATE, wav } from "./sound.js";
export async function decode(blob) {
  const decoded = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(
    await blob.arrayBuffer(),
  );
  if (decoded.numberOfChannels === 1) return decoded.getChannelData(0);
  const mono = new Float32Array(decoded.length);
  for (let ch = 0; ch < decoded.numberOfChannels; ch++) {
    const samples = decoded.getChannelData(ch);
    for (let i = 0; i < mono.length; i++)
      mono[i] += samples[i] / decoded.numberOfChannels;
  }
  return mono;
}
export function encode(a) {
  return new Promise((resolve, reject) => {
    const worker = new Worker("/encoder.js", { type: "module" });
    worker.onmessage = (e) => {
      worker.terminate();
      resolve(e.data);
    };
    worker.onerror = () => {
      worker.terminate();
      reject(Error("Could not prepare the selected audio."));
    };
    const copy = a.slice();
    worker.postMessage(copy, [copy.buffer]);
  });
}
export function analyse(a) {
  let silent = 0,
    total = 0,
    clipped = 0;
  const levels = [];
  for (let i = 0; i < a.length; i += 1200) {
    let sum = 0;
    const n = Math.min(1200, a.length - i);
    for (let j = i; j < i + n; j++) {
      sum += a[j] ** 2;
      if (Math.abs(a[j]) >= 0.999) clipped++;
    }
    total += sum;
    const level = 10 * Math.log10(sum / n || 1e-12);
    levels.push(level);
    if (level < -45) silent += n;
  }
  return {
    rms: 10 * Math.log10(total / a.length || 1e-12),
    noise: levels.sort((a, b) => a - b)[Math.floor(levels.length * 0.1)],
    clipped,
    silence: silent / a.length,
  };
}
export function waveform(name) {
  return `<h3>${esc(name)}</h3><div class="line"><label>Zoom<input id="zoom" type="range" min="1" max="15" step=".5" value="1"></label><div class="spacer"></div>${btn("preview", "play", "Play selection")}</div><div id="viewport"><canvas id="scope" height="240" width="1600" aria-label="Drag between the two selection edges"></canvas></div><div class="two"><label>Start · seconds<input type="number" id="from" min="0" step=".01"></label><label>End · seconds<input type="number" id="to" min="0" step=".01"></label></div><p id="range"></p>`;
}
export function scope(a, selection, update) {
  const c = $("scope"),
    g = c.getContext("2d"),
    len = a.length / RATE;
  let peaks = [];
  function draw(recalc = false) {
    const zoom = +$("zoom").value;
    if (recalc) {
      c.style.width = zoom * 100 + "%";
      c.width = 1600 * zoom;
      peaks = [];
      for (let x = 0; x < c.width; x += 5) {
        let peak = 0;
        for (
          let j = Math.floor((x * a.length) / c.width);
          j < ((x + 5) * a.length) / c.width;
          j += Math.max(1, Math.floor(a.length / c.width / 60))
        )
          peak = Math.max(peak, Math.abs(a[j] || 0));
        peaks.push(Math.max(3, Math.sqrt(peak) * 220));
      }
    }
    const [left, right] = selection.map((x) => (x / len) * c.width);
    g.clearRect(0, 0, c.width, 240);
    g.fillStyle = "#8363fc33";
    g.fillRect(left, 0, right - left, 240);
    peaks.forEach((h, i) => {
      g.fillStyle = i * 5 >= left && i * 5 <= right ? "#9578ff" : "#7584a8";
      g.fillRect(i * 5, 120 - h / 2, 3, h);
    });
    for (const x of [left, right]) {
      g.fillStyle = "#ad98ff";
      g.fillRect(x - 2, 0, 4, 240);
      g.fillRect(x - 8, 90, 16, 60);
    }
    $("from").value = selection[0].toFixed(3);
    $("to").value = selection[1].toFixed(3);
    $("range").textContent =
      (selection[1] - selection[0]).toFixed(2) +
      " s selected · " +
      len.toFixed(2) +
      " s total";
    update?.();
  }
  function set(side, n) {
    selection[side] = side
      ? Math.min(len, Math.max(selection[0] + 0.001, n))
      : Math.max(0, Math.min(n, selection[1] - 0.001));
    draw();
  }
  let side = null;
  const sec = (e) => {
    const r = c.getBoundingClientRect();
    return ((e.clientX - r.left) / r.width) * len;
  };
  c.onpointerdown = (e) => {
    c.setPointerCapture(e.pointerId);
    side = sec(e) < (selection[0] + selection[1]) / 2 ? 0 : 1;
    set(side, sec(e));
  };
  c.onpointermove = (e) => {
    if (side !== null) set(side, sec(e));
  };
  c.onlostpointercapture = c.onpointerup = () => {
    side = null;
  };
  $("zoom").oninput = () => {
    draw(true);
    $("viewport").scrollLeft = (selection[0] / len) * c.clientWidth;
  };
  ["from", "to"].forEach((id, i) => {
    $(id).max = len;
    $(id).onchange = (e) => set(i, +e.target.value);
  });
  S.actions.preview = async () =>
    S.listen(
      await encode(a.subarray(...selection.map((x) => Math.round(x * RATE)))),
      "Selection",
    );
  draw(true);
  return draw;
}
