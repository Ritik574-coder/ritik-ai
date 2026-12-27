import { wav } from "./sound.js";
function encode(a) {
  const pcm = new Int16Array(a.length);
  for (let i = 0; i < a.length; i++)
    pcm[i] = Math.round(Math.max(-1, Math.min(a[i], 1)) * 32767);
  return wav([pcm]);
}

self.onmessage = (event) => self.postMessage(encode(event.data));
