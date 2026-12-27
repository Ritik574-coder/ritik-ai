import assert from 'node:assert/strict';
import {RATE,chunks,suggest,clipWav,joined,size} from '../site/sound.js';
for (const script of ['', 'A long but natural sentence. '.repeat(160), 'हिंदी में बोलिए। '.repeat(480), '🌿'.repeat(2030), 'hi'+' '.repeat(2050)+'world', 'a'.repeat(950)]) {
  const parts=chunks(script);
  assert.ok(parts.every(part=>size(part)<=950&&size(part)>0));
  assert.equal(parts.join('').replace(/\s+/g,''),script.replace(/\s+/g,''));
}
assert.deepEqual(chunks('A sentence! Another one.',14),['A sentence!','Another one.']);
const raw=new Float32Array(RATE*94);
assert.ok(suggest(raw,12)<=82);
const ref=clipWav(raw,82,12);
assert.equal(ref.size,44+12*48000);
const full=joined([new ArrayBuffer(48000),new ArrayBuffer(96000)]);
const v=new DataView(await full.arrayBuffer());
assert.equal(v.getUint32(24,true),24000);
assert.equal(v.getUint32(40,true),full.size-44);
assert.equal(full.size,44+48000*3.16);
console.log('PASS: splitting, Unicode, selection, WAV assembly and joins.');
