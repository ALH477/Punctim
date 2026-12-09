// SPDX-License-Identifier: LGPL-3.0-only
'use strict';

// Certifies src/game.js byte-for-byte against the cross-language golden vectors in
// Documentation/game_vectors.json (DCF-Game L2 framing: packetize bytes, reassembly
// law, and the certified SNAPSHOT layout). Dependency-free.
//   node JS/nodejs/test/certify_game.js   (from the repo root)

const fs = require('fs');
const path = require('path');
const {
  packetize, GameReassembler, snapshotPack, snapshotUnpack,
  FRAG_BITS, MAX_FRAGS, MAX_PAYLOAD, MAX_PACKET_ID, FDATA,
  GMSG_SNAPSHOT, GMSG_INPUT, GMSG_EVENT, GMSG_JOIN,
  FLAG_RELIABLE, FLAG_ORDERED, FLAG_END_TICK, SNAPSHOT_LEN,
} = require('../src/game.js');

function loadVectors() {
  const candidates = [
    path.join(__dirname, '..', '..', '..', 'Documentation', 'game_vectors.json'),
    path.join(__dirname, '..', '..', '..', 'python', 'MCP', 'game_vectors.json'),
  ];
  for (const p of candidates) {
    if (fs.existsSync(p)) return JSON.parse(fs.readFileSync(p, 'utf8'));
  }
  throw new Error('game_vectors.json not found (run gen_game_vectors.py)');
}

let fails = 0;
function check(cond, label) {
  console.log((cond ? '  PASS  ' : '  FAIL  ') + label);
  if (!cond) fails += 1;
}

const v = loadVectors();
const hx = (s) => Buffer.from(s, 'hex');

// 0. constants agree with the spec
const c = v.constants;
check(
  FRAG_BITS === c.frag_bits && MAX_FRAGS === c.max_frags && MAX_PAYLOAD === c.max_payload &&
  MAX_PACKET_ID === c.max_packet_id && FDATA === c.frame_type_data,
  `constants match the certificate (${JSON.stringify(c)})`,
);

// 1. packetize matches every framing case byte-for-byte
const framing = v.framing;
let framingOk = 0;
for (let i = 0; i < framing.length; i++) {
  const tc = framing[i];
  const frames = packetize(tc.msg_type_id, hx(tc.payload), tc.packet_id, tc.ts_us,
                           tc.src, tc.dst, tc.flags);
  let ok = frames.length === tc.frames.length;
  for (let k = 0; ok && k < frames.length; k++) {
    ok = frames[k].toString('hex') === tc.frames[k].toLowerCase();
  }
  if (ok) framingOk += 1; else console.log(`  FAIL  framing[${i}] bytes`);
}
check(framingOk === framing.length, `${framingOk}/${framing.length} framing cases byte-identical`);

// 2. reassembly scenarios
const reasm = v.reassembly;
let reasmOk = 0;
for (let i = 0; i < reasm.length; i++) {
  const sc = reasm[i];
  const r = new GameReassembler();
  const packets = [];
  for (const fh of sc.input_frames) {
    const ev = r.push(hx(fh));
    for (const e of ev) if (!('lost' in e)) packets.push(e);
  }
  const lost = r.finalize().map((e) => e.lost).sort((a, b) => a - b);
  const wantLost = (sc.lost || []).slice().sort((a, b) => a - b);
  let ok = packets.length === sc.packets.length &&
    JSON.stringify(lost) === JSON.stringify(wantLost);
  for (let k = 0; ok && k < packets.length; k++) {
    const g = packets[k];
    const w = sc.packets[k];
    ok = g.packetId === w.packet_id && g.tsUs === w.ts_us && g.msgTypeId === w.msg_type_id &&
      g.flags === w.flags && g.payload.toString('hex') === w.payload.toLowerCase();
  }
  if (ok) reasmOk += 1; else console.log(`  FAIL  reassembly[${i}] (${sc.name})`);
}
check(reasmOk === reasm.length, `${reasmOk}/${reasm.length} reassembly scenarios (order/dup/loss)`);

// 3. SNAPSHOT body layout (certified 14-byte player state, Q8.8)
let snapOk = 0;
for (const s of v.snapshot_roundtrip) {
  const packed = snapshotPack(s.fields).toString('hex');
  const back = snapshotUnpack(hx(s.bytes));
  if (packed === s.bytes.toLowerCase() &&
    back.yaw === s.fields.yaw &&
    SNAPSHOT_FIELDS_OK(s.fields, back)) snapOk += 1;
}
function SNAPSHOT_FIELDS_OK(want, got) {
  for (const f of ['x', 'y', 'z', 'vx', 'vy', 'vz']) {
    if (Math.abs(got[f] - want[f]) > 1e-9) return false;
  }
  return true;
}
check(snapOk === v.snapshot_roundtrip.length,
  `${snapOk}/${v.snapshot_roundtrip.length} SNAPSHOT layouts match (14 B, Q8.8)`);

// 4. message-type ids + descriptor flags agree with the spec registry
check(
  GMSG_SNAPSHOT === 0 && GMSG_INPUT === 1 && GMSG_EVENT === 2 && GMSG_JOIN === 3 &&
  FLAG_RELIABLE === 0x01 && FLAG_ORDERED === 0x02 && FLAG_END_TICK === 0x04 &&
  SNAPSHOT_LEN === 14,
  'message-type ids, descriptor flags, and SNAPSHOT_LEN match the registry',
);

// 5. bounds: the 124-byte cap and the over-cap rejection
{
  const big = packetize(GMSG_EVENT, Buffer.alloc(MAX_PAYLOAD, 0xAB), MAX_PACKET_ID, 0, 1, 0xFFFF);
  const okCount = big.length === 1 + MAX_FRAGS;
  let rejected = false;
  try { packetize(GMSG_EVENT, Buffer.alloc(MAX_PAYLOAD + 1), 0, 0, 1, 0xFFFF); } catch (e) { rejected = true; }
  check(okCount && rejected, '124 B cap = 32 frames; over-cap payload rejected');
}

if (fails === 0) console.log('certify_game: ALL CHECKS PASS');
else { console.log(`certify_game: ${fails} CHECK(S) FAILED`); process.exit(1); }
