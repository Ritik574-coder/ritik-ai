// Local processing only. No browser storage and no network calls in this module.
export const RATE = 24000;
export function clock(seconds) {
  const n = Math.max(0, Math.round(seconds));
  return Math.floor(n / 60) + ':' + String(n % 60).padStart(2, '0');
}
export const size = s => Array.from(s).length;
export function chunks(text, limit = 950) {
  const chars = Array.from(text.trim()), out = [];
  let at = 0;
  while (at < chars.length) {
    let end = Math.min(at + limit, chars.length);
    if (end < chars.length) {
      let sentence = 0, word = 0;
      for (let j = at + 1; j <= end; j++) {
        if (/\s/u.test(chars[j])) {
          word = j;
          if (/[.!?।。！？]/u.test(chars[j-1]) || chars[j] === '\n') sentence = j;
        }
      }
      end = sentence || word || end;
    }
    const part = chars.slice(at, end).join('').trim();
    if (part) out.push(part);
    at = end;
    while (at < chars.length && /\s/u.test(chars[at])) at++;
  }
  return out;
}

export function wav(blocks) {
  const bytes = blocks.reduce((sum,b) => sum + b.byteLength, 0);
  const h = new ArrayBuffer(44), v = new DataView(h);
  const tag = (p, s) => [...s].forEach((c,i) => v.setUint8(p+i,c.charCodeAt(0)));
  const i32 = (p,n) => v.setUint32(p,n,true), i16 = (p,n) => v.setUint16(p,n,true);
  tag(0,'RIFF'); i32(4,bytes+36); tag(8,'WAVEfmt '); i32(16,16); i16(20,1); i16(22,1);
  i32(24,RATE); i32(28,RATE*2); i16(32,2); i16(34,16); tag(36,'data'); i32(40,bytes);
  return new Blob([h,...blocks],{type:'audio/wav'});
}

export function clipWav(samples, start, length) {
  const count = Math.min(Math.round(length * RATE), samples.length);
  const offset = Math.min(Math.max(0, Math.round(start*RATE)), samples.length-count);
  const buf = new ArrayBuffer(count*2), dv = new DataView(buf);
  for (let i=0;i<count;i++) {
    const fade = Math.min(1,i/120,(count-i-1)/120);
    const v = Math.max(-1,Math.min(1, samples[offset+i])) * fade;
    dv.setInt16(2*i, Math.round(v*32767), true);
  }
  return wav([buf]);
}

// Score candidate windows by audible coverage, level variation and quiet edges.
// This is a level heuristic, not speech identification or a transcript.
export function suggest(samples, seconds) {
  const step = RATE/20, n = Math.floor(samples.length/step), width = Math.round(seconds*20);
  if (n <= width) return 0;
  const levels = new Float32Array(n);
  for (let i=0; i<n; i++) {
    let e=0;
    for (let j=i*step; j<(i+1)*step; j+=4) e+=samples[j]**2;
    levels[i]=Math.sqrt(e*4/step);
  }
  const sorted = levels.slice().sort();
  const active = Math.max(.002, sorted[Math.floor(.88*n)]*.14);
  let best=-Infinity, winner=0;
  for (let i=0; i<=n-width; i+=1) {
    let voiced=0, silent=0, penalty=0;
    for (let k=i;k<i+width;k++) {
      if (levels[k] > active) { voiced++; silent=0; } else silent++;
      if (silent>9) penalty+=1.4;
      if (levels[k]>.42) penalty+=2;
    }
    const edges = levels[i]+levels[i+1]+levels[i+width-1]+levels[i+width-2];
    const score = voiced - penalty - Math.min(edges/active, 7)*3;
    if (score>best) { best=score; winner=i; }
  }
  return winner/20;
}

export function joined(parts) {
  const blocks = [];
  for (const part of parts) {
    if (blocks.length) blocks.push(new Uint8Array(2*Math.round(RATE*.16)));
    blocks.push(part);
  }
  return wav(blocks);
}
