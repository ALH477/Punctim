// SPDX-License-Identifier: LGPL-3.0-only
'use strict';

// DCF-Game L2 framing for Node.js — a faithful port of python/MCP/gamelab_core.py
// (and the Go/Rust/C references): one game message is serialised into a descriptor
// + data DeModFrame DATA frames, byte-identical to the references, so a JS node
// meshes with the Go/Rust/Python game nodes.
//
//   seq (u16) = packet_id[15:5] | frag_idx[4:0]
//   frag 0 (descriptor): payload = [payload_len, frag_total, msg_type_id, flags]
//   frag k (data):       payload = bytes[(k-1)*4 .. +4]  (last chunk zero-padded)
//
// Text (10-bit) and game (5-bit) both ride DATA(0) but split seq differently; there
// is no in-band tag, so one dst channel hosts only one reassembler kind.

const { encode, decode } = require('./frame.js');

const FDATA = 0;
const FRAG_BITS = 5;
const FRAG_MASK = (1 << FRAG_BITS) - 1; // 0x1F
const MAX_FRAGS = FRAG_MASK; // 31
const MAX_PAYLOAD = MAX_FRAGS * 4; // 124
const MAX_PACKET_ID = (1 << (16 - FRAG_BITS)) - 1; // 2047

// Message-type registry ids (profiles live in DCF_GAME_SPEC.md)
const GMSG_SNAPSHOT = 0; // packed player state (pos/vel/yaw) — byte-deterministic
const GMSG_INPUT = 1; // input bitfield + tick — byte-deterministic
const GMSG_EVENT = 2; // opaque application bytes — not certified
const GMSG_JOIN = 3; // lobby membership — byte-deterministic

// Descriptor flags — request transport behaviour; do not change the L2 bytes
const FLAG_RELIABLE = 0x01;
const FLAG_ORDERED = 0x02;
const FLAG_END_TICK = 0x04;

/** Serialise one game message (<= 124 bytes) into 17-byte DATA frame Buffers. */
function packetize(msgTypeId, payload, packetId, tsUs, src, dst, flags = 0) {
  const body = Buffer.isBuffer(payload) ? payload : Buffer.from(payload);
  if (msgTypeId < 0 || msgTypeId > 255) throw new Error('msg_type_id must be u8');
  if (flags < 0 || flags > 255) throw new Error('flags must be u8');
  if (packetId < 0 || packetId > MAX_PACKET_ID) throw new Error(`packet_id must be 0..${MAX_PACKET_ID}`);
  if (body.length > MAX_PAYLOAD) throw new Error(`payload ${body.length}B exceeds ${MAX_PAYLOAD}B/message cap`);

  const fragTotal = Math.ceil(body.length / 4);
  const frames = [];
  const descSeq = (packetId << FRAG_BITS) | 0;
  const descPayload = Buffer.from([body.length, fragTotal, msgTypeId & 0xFF, flags & 0xFF]);
  frames.push(encode({ type: FDATA, seq: descSeq, src, dst, payload: descPayload, tsUs }));

  for (let k = 1; k <= fragTotal; k++) {
    const chunk = Buffer.alloc(4);
    body.copy(chunk, 0, (k - 1) * 4, (k - 1) * 4 + 4);
    frames.push(encode({ type: FDATA, seq: (packetId << FRAG_BITS) | k, src, dst, payload: chunk, tsUs }));
  }
  return frames;
}

/** Stateful reassembler: push() emits completed packets; ignores dups. */
class GameReassembler {
  constructor() {
    this._pkts = new Map();
  }

  push(frame) {
    let d;
    try {
      d = decode(frame);
    } catch (e) {
      return [];
    }
    if (d.type !== FDATA) return [];
    const seq = d.seq;
    const packetId = seq >> FRAG_BITS;
    const fragIdx = seq & FRAG_MASK;
    const body = d.payload; // Buffer(4)

    let entry = this._pkts.get(packetId);
    if (!entry) {
      entry = { desc: null, ts: d.tsUs, frags: new Map() };
      this._pkts.set(packetId, entry);
    }
    entry.ts = d.tsUs;
    if (fragIdx === 0) {
      if (entry.desc === null) {
        entry.desc = { payloadLen: body[0], fragTotal: body[1], msgTypeId: body[2], flags: body[3] };
      }
    } else if (!entry.frags.has(fragIdx)) {
      entry.frags.set(fragIdx, Buffer.from(body));
    }
    return this._tryEmit(packetId);
  }

  _tryEmit(packetId) {
    const entry = this._pkts.get(packetId);
    if (!entry || entry.desc === null) return [];
    const { fragTotal, payloadLen, msgTypeId, flags } = entry.desc;
    for (let k = 1; k <= fragTotal; k++) {
      if (!entry.frags.has(k)) return [];
    }
    const parts = [];
    for (let k = 1; k <= fragTotal; k++) parts.push(entry.frags.get(k));
    const payload = Buffer.concat(parts).subarray(0, payloadLen);
    this._pkts.delete(packetId);
    return [{ packetId, tsUs: entry.ts, msgTypeId, payload, flags }];
  }

  finalize() {
    const lost = [...this._pkts.keys()].sort((a, b) => a - b).map((pid) => ({ lost: pid }));
    this._pkts.clear();
    return lost;
  }
}

// ── SNAPSHOT body (msg_type 0): 14-byte player state, Q8.8 fixed-point ────────
// Layout (big-endian): x y z vx vy vz as i16 Q8.8 metres / metres-per-tick, then
// yaw as u16 mapping 0..2π over 0..65535.
const SNAPSHOT_LEN = 14;
const SNAPSHOT_FIELDS = ['x', 'y', 'z', 'vx', 'vy', 'vz', 'yaw'];

function q88(v) {
  const q = Math.round(v * 256.0);
  return Math.max(-32768, Math.min(32767, q)) & 0xFFFF;
}

function unq88(u) {
  return (u >= 0x8000 ? u - 0x10000 : u) / 256.0;
}

function snapshotPack(s) {
  const out = Buffer.alloc(SNAPSHOT_LEN);
  let o = 0;
  for (const f of ['x', 'y', 'z', 'vx', 'vy', 'vz']) {
    out.writeUInt16BE(q88(Number(s[f])), o);
    o += 2;
  }
  out.writeUInt16BE(s.yaw & 0xFFFF, o);
  return out;
}

function snapshotUnpack(buf) {
  if (!Buffer.isBuffer(buf) || buf.length !== SNAPSHOT_LEN) {
    throw new Error(`snapshot must be exactly ${SNAPSHOT_LEN} bytes`);
  }
  const s = {};
  let o = 0;
  for (const f of ['x', 'y', 'z', 'vx', 'vy', 'vz']) {
    s[f] = unq88(buf.readUInt16BE(o));
    o += 2;
  }
  s.yaw = buf.readUInt16BE(o);
  return s;
}

module.exports = {
  FDATA, FRAG_BITS, FRAG_MASK, MAX_FRAGS, MAX_PAYLOAD, MAX_PACKET_ID,
  GMSG_SNAPSHOT, GMSG_INPUT, GMSG_EVENT, GMSG_JOIN,
  FLAG_RELIABLE, FLAG_ORDERED, FLAG_END_TICK,
  packetize, GameReassembler,
  SNAPSHOT_LEN, SNAPSHOT_FIELDS, snapshotPack, snapshotUnpack,
};
