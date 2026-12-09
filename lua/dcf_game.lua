-- SPDX-License-Identifier: LGPL-3.0-only
-- Copyright (c) 2026 DeMoD LLC. A commercial license is available on request — see LICENSING.md.
-- ============================================================================
--  dcf_game.lua — DCF-Game L2 framing (pure Lua), a faithful port of
--  python/MCP/gamelab_core.py (and the Go/Rust/C references).
--
--  One game message (state snapshot / input frame / opaque event) is serialised
--  into 1 + ceil(len/4) ordinary DeModFrame DATA frames, byte-identical to the
--  references, so a Lua node meshes with the other DCF-Game nodes.
--
--    seq (u16) = packet_id[15:5] | frag_idx[4:0]
--    frag 0 (descriptor): payload = [payload_len, frag_total, msg_type_id, flags]
--    frag k (data):       payload = bytes[(k-1)*4 .. +4]  (last chunk zero-padded)
--
--  Text (10-bit) and game (5-bit) both ride DATA(0) but split seq differently;
--  there is no in-band tag, so one dst channel hosts only one reassembler kind.
--
--  Requires Lua 5.3+ (native bitwise ops).
-- ============================================================================

local M = {}

-- ── certified DeModFrame codec (same gate as the wire certificate) ───────────
M.SYNC, M.VERSION, M.FRAME_SIZE = 0xD3, 1, 17

local function crc16(w, n)
  n = n or #w
  local crc = 0xFFFF
  for i = 1, n do
    crc = crc ~ (w[i] << 8)
    for _ = 1, 8 do
      crc = (crc & 0x8000) ~= 0 and ((crc << 1) ~ 0x1021) or (crc << 1)
    end
    crc = crc & 0xFFFF
  end
  return crc
end
M.crc16 = crc16

local function encode(ftype, seq, src, dst, payload, ts)
  assert(#payload == 4, "payload must be 4 bytes")
  local w = {
    M.SYNC,
    (M.VERSION << 4) | (ftype & 0x0F),
    (seq >> 8) & 0xFF, seq & 0xFF,
    (src >> 8) & 0xFF, src & 0xFF,
    (dst >> 8) & 0xFF, dst & 0xFF,
    payload[1], payload[2], payload[3], payload[4],
    (ts >> 16) & 0xFF, (ts >> 8) & 0xFF, ts & 0xFF,
  }
  local c = crc16(w, 15)
  w[16], w[17] = (c >> 8) & 0xFF, c & 0xFF
  return w
end
M.encode = encode

local function decode(w)
  if #w ~= 17 or w[1] ~= M.SYNC then return nil end
  if (w[2] >> 4) ~= M.VERSION then return nil end
  local stored = (w[16] << 8) | w[17]
  if crc16(w, 15) ~= stored then return nil end
  return {
    ftype = w[2] & 0x0F,
    seq = (w[3] << 8) | w[4],
    src = (w[5] << 8) | w[6],
    dst = (w[7] << 8) | w[8],
    payload = { w[9], w[10], w[11], w[12] },
    ts = (w[13] << 16) | (w[14] << 8) | w[15],
  }
end
M.decode = decode

-- ── L2 constants (mirror gamelab_core.py exactly) ────────────────────────────
M.FDATA        = 0
M.FRAG_BITS    = 5
M.FRAG_MASK    = 0x1F
M.MAX_FRAGS    = 31
M.MAX_PAYLOAD  = 124            -- bytes / message
M.MAX_PACKETID = 2047
M.BROADCAST    = 0xFFFF

M.GMSG_SNAPSHOT, M.GMSG_INPUT, M.GMSG_EVENT, M.GMSG_JOIN = 0, 1, 2, 3
M.FLAG_RELIABLE, M.FLAG_ORDERED, M.FLAG_END_TICK = 0x01, 0x02, 0x04

-- ── L2: packetize ───────────────────────────────────────────────────────────
-- Returns { frame, ... }: descriptor first, then frag_total data frames.
function M.packetize(msg_type_id, payload, packet_id, ts_us, src, dst, flags)
  flags = flags or 0
  local n = #payload
  assert(msg_type_id >= 0 and msg_type_id < 256, "msg_type_id must be u8")
  assert(flags >= 0 and flags < 256, "flags must be u8")
  assert(packet_id >= 0 and packet_id <= M.MAX_PACKETID,
         ("packet_id must be 0..%d"):format(M.MAX_PACKETID))
  assert(n <= M.MAX_PAYLOAD,
         ("payload %dB exceeds %dB/message cap"):format(n, M.MAX_PAYLOAD))

  local frag_total = (n + 3) // 4
  local frames = {}

  local function put(seq, b1, b2, b3, b4)
    frames[#frames + 1] = encode(M.FDATA, seq, src, dst, { b1, b2, b3, b4 }, ts_us)
  end

  put((packet_id << M.FRAG_BITS) | 0, n, frag_total, msg_type_id, flags)
  for k = 1, frag_total do
    local i = (k - 1) * 4
    local b = { payload:byte(i + 1, i + 4) }
    b[1], b[2], b[3], b[4] = b[1] or 0, b[2] or 0, b[3] or 0, b[4] or 0
    put((packet_id << M.FRAG_BITS) | k, b[1], b[2], b[3], b[4])
  end
  return frames
end

-- ── Reassembler ──────────────────────────────────────────────────────────────
-- r = M.new_reassembler(); r:push(frame) -> events (as they complete);
-- r:finalize() -> lost events.
M.new_reassembler = function()
  return {
    pkts = {},
    push = function(self, frame)
      local d = decode(frame)
      if d == nil or d.ftype ~= M.FDATA then return {} end
      local packet_id = d.seq >> M.FRAG_BITS
      local frag_idx  = d.seq & M.FRAG_MASK
      local e = self.pkts[packet_id]
      if e == nil then
        e = { frags = {} }
        self.pkts[packet_id] = e
      end
      e.ts = d.ts
      if frag_idx == 0 then
        if e.desc == nil then
          e.desc = { len = d.payload[1], frag_total = d.payload[2],
                     msg_type_id = d.payload[3], flags = d.payload[4] }
        end
      elseif e.frags[frag_idx] == nil then
        e.frags[frag_idx] = d.payload
      end
      return self:_try_emit(packet_id)
    end,
    _try_emit = function(self, packet_id)
      local e = self.pkts[packet_id]
      if e == nil or e.desc == nil then return {} end
      for k = 1, e.desc.frag_total do
        if e.frags[k] == nil then return {} end
      end
      local raw = {}
      for k = 1, e.desc.frag_total do
        for _, b in ipairs(e.frags[k]) do raw[#raw + 1] = b end
      end
      local payload = { table.unpack(raw, 1, e.desc.len) }
      self.pkts[packet_id] = nil
      return { { event = "packet", packet_id = packet_id, ts_us = e.ts,
                msg_type_id = e.desc.msg_type_id, flags = e.desc.flags,
                payload = payload } }
    end,
    finalize = function(self)
      local ids = {}
      for id in pairs(self.pkts) do ids[#ids + 1] = id end
      table.sort(ids)
      local lost = {}
      for _, id in ipairs(ids) do lost[#lost + 1] = { event = "lost", packet_id = id } end
      self.pkts = {}
      return lost
    end,
  }
end

-- ── SNAPSHOT body (msg_type 0): 14-byte player state, Q8.8 fixed point ────────
M.SNAPSHOT_LEN = 14

function M.snapshot_pack(s)
  local out = {}
  for _, f in ipairs({ "x", "y", "z", "vx", "vy", "vz" }) do
    local q = math.floor(s[f] * 256.0 + 0.5)
    q = math.max(-32768, math.min(32767, q))
    local u = q < 0 and (q + 0x10000) or q
    out[#out + 1] = (u >> 8) & 0xFF
    out[#out + 1] = u & 0xFF
  end
  out[#out + 1] = (s.yaw >> 8) & 0xFF
  out[#out + 1] = s.yaw & 0xFF
  return out
end

function M.snapshot_unpack(b)
  assert(#b == M.SNAPSHOT_LEN, "snapshot must be 14 bytes")
  local s, o = {}, 1
  for _, f in ipairs({ "x", "y", "z", "vx", "vy", "vz" }) do
    local u = (b[o] << 8) | b[o + 1]
    s[f] = (u >= 0x8000 and (u - 0x10000) or u) / 256.0
    o = o + 2
  end
  s.yaw = (b[o] << 8) | b[o + 1]
  return s
end

-- ── self-cert on load: multi-fragment round trip through the wire codec ───────
do
  local msg = string.rep("\x01\x02\x03\x04", 8)   -- 32 B => 8 data frames
  local frames = M.packetize(M.GMSG_SNAPSHOT, msg, 7, 123456, 0x00A1, 0xFFFF, 0)
  local r = M.new_reassembler()
  local got
  for _, f in ipairs(frames) do
    assert(#f == 17 and f[1] == 0xD3, "game frame must be a 17-byte DeModFrame")
    local ev = r:push(f)
    if ev[1] then got = ev[1] end
  end
  assert(got ~= nil, "dcf_game self-cert failed: packet did not reassemble")
  assert(got.msg_type_id == M.GMSG_SNAPSHOT and got.packet_id == 7,
         "dcf_game self-cert failed: header mismatch")
  local out = {}
  for _, b in ipairs(got.payload) do out[#out + 1] = string.char(b) end
  assert(table.concat(out) == msg, "dcf_game self-cert failed: payload mismatch")
end

return M
