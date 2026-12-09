-- SPDX-License-Identifier: LGPL-3.0-only
-- Copyright (c) 2026 DeMoD LLC. A commercial license is available on request — see LICENSING.md.
-- ============================================================================
--  certify_wire.lua — certify the Lua DeModFrame codec against the FULL 246-vector
--  certificate (Documentation/golden_vectors.json): all 109 encode_basis frames and
--  all 137 syndrome_basis words, plus the published CRC anchors.
--
--  Run:  lua lua/certify_wire.lua   (Lua 5.3+).  Exit 0 iff every check passes.
--
--  The codec under test is lua/dcf_audio.lua's M.encode / M.decode / M.crc16, so
--  this certifies the exact functions the Lua DCF-Audio framework uses on the wire.
--  The certificate is read as a file (no embedded copy), exactly as
--  lisp/src/wire.lisp does for the Lisp binding.
-- ============================================================================

local HERE = (debug.getinfo(1, "S").source:gsub("^@", "")):match("(.*/)") or "./"
local A = dofile(HERE .. "dcf_audio.lua")

-- ── minimal JSON reader (the certificate's subset: objects, arrays, strings,
--    numbers, true/false/null; no comments, no \u escapes needed for this file) ──
local function json_parse(s)
    local pos = 1
    local function err(msg) error(("golden_vectors.json: %s at byte %d"):format(msg, pos), 0) end
    local function skip_ws()
        while pos <= #s do
            local c = s:sub(pos, pos)
            if c == " " or c == "\t" or c == "\n" or c == "\r" then pos = pos + 1 else break end
        end
    end
    local parse_value
    local function parse_string()
        if s:sub(pos, pos) ~= '"' then err("expected string") end
        pos = pos + 1
        local out = {}
        while true do
            local c = s:sub(pos, pos)
            if c == "" then err("unterminated string") end
            if c == '"' then pos = pos + 1; break end
            if c == "\\" then
                local n = s:sub(pos + 1, pos + 1)
                local map = { ['"'] = '"', ["\\"] = "\\", ["/"] = "/", b = "\b",
                              f = "\f", n = "\n", r = "\r", t = "\t" }
                if map[n] then out[#out + 1] = map[n]; pos = pos + 2
                elseif n == "u" then
                    local hex = s:sub(pos + 2, pos + 5)
                    if not hex:match("^%x%x%x%x$") then err("bad \\u escape") end
                    out[#out + 1] = utf8 and utf8.char(tonumber(hex, 16))
                                      or string.char(tonumber(hex, 16) % 256)
                    pos = pos + 6
                else err("bad escape") end
            else
                out[#out + 1] = c; pos = pos + 1
            end
        end
        return table.concat(out)
    end
    local function parse_number()
        local n = s:match("^-?%d+%.?%d*[eE]?[-+]?%d*", pos)
        if not n or n == "" then err("expected number") end
        pos = pos + #n
        return tonumber(n)
    end
    function parse_value()
        skip_ws()
        local c = s:sub(pos, pos)
        if c == "{" then
            pos = pos + 1
            local obj = {}
            skip_ws()
            if s:sub(pos, pos) == "}" then pos = pos + 1; return obj end
            while true do
                skip_ws()
                local key = parse_string()
                skip_ws()
                if s:sub(pos, pos) ~= ":" then err("expected ':'") end
                pos = pos + 1
                obj[key] = parse_value()
                skip_ws()
                local d = s:sub(pos, pos)
                if d == "," then pos = pos + 1
                elseif d == "}" then pos = pos + 1; return obj
                else err("expected ',' or '}'") end
            end
        elseif c == "[" then
            pos = pos + 1
            local arr = {}
            skip_ws()
            if s:sub(pos, pos) == "]" then pos = pos + 1; return arr end
            while true do
                arr[#arr + 1] = parse_value()
                skip_ws()
                local d = s:sub(pos, pos)
                if d == "," then pos = pos + 1
                elseif d == "]" then pos = pos + 1; return arr
                else err("expected ',' or ']'") end
            end
        elseif c == '"' then
            return parse_string()
        elseif s:sub(pos, pos + 3) == "true" then pos = pos + 4; return true
        elseif s:sub(pos, pos + 4) == "false" then pos = pos + 5; return false
        elseif s:sub(pos, pos + 3) == "null" then pos = pos + 4; return nil
        elseif c:match("^[%-%d]") then
            return parse_number()
        else
            err("unexpected character '" .. c .. "'")
        end
    end
    local v = parse_value()
    skip_ws()
    if pos <= #s then err("trailing data") end
    return v
end

local function find_golden()
    local candidates = {}
    local function add(p) if p then candidates[#candidates + 1] = p end end
    local env = os.getenv("PUNCTIM_VECTORS")
    if env then add(env:match("%.json$") and env or (env .. "/golden_vectors.json")) end
    add(HERE .. "../Documentation/golden_vectors.json")
    add(HERE .. "../python/MCP/golden_vectors.json")
    add("Documentation/golden_vectors.json")
    add("python/MCP/golden_vectors.json")
    for _, p in ipairs(candidates) do
        local f = io.open(p, "r")
        if f then f:close(); return p end
    end
    return nil
end

local function hex_to_bytes(h)
    if #h % 2 ~= 0 or h:find("[^0-9a-fA-F]") then return nil end
    local w = {}
    for i = 1, #h // 2 do w[i] = tonumber(h:sub(i * 2 - 1, i * 2), 16) end
    return w
end

local function bytes_to_hex(w)
    local t = {}
    for i = 1, #w do t[i] = ("%02x"):format(w[i]) end
    return table.concat(t)
end

local function word_from_bit(bit)
    local w = {}
    for i = 1, 17 do w[i] = 0 end
    local byte, off = math.floor(bit / 8), bit % 8
    w[byte + 1] = 1 << (7 - off)
    return w
end

local function syndrome(w)
    return A.crc16(w, 15) ~ ((w[16] << 8) | w[17])
end

local ok, fail = 0, 0
local function check(name, cond, detail)
    if cond then ok = ok + 1; print("  PASS  " .. name)
    else fail = fail + 1; print("  FAIL  " .. name .. (detail and (" — " .. detail) or "")) end
end

local path = find_golden()
if not path then
    io.stderr:write("golden_vectors.json not found (set PUNCTIM_VECTORS or run from the repo)\n")
    os.exit(1)
end
local f = io.open(path, "r")
local root = json_parse(f:read("a"))
f:close()
print(("certify_wire.lua — certifying against %s"):format(path))

local anchors = root.anchors or {}
local a1 = tonumber((anchors.crc_123456789 or ""):gsub("^0[xX]", ""), 16)
local a0 = tonumber((anchors.crc_zero15 or ""):gsub("^0[xX]", ""), 16)
local abc = {}
for i = 1, 9 do abc[i] = ("123456789"):byte(i) end
local zero15 = {}
for i = 1, 15 do zero15[i] = 0 end
check("CRC('123456789') = 0x29B1", a1 == 0x29B1 and A.crc16(abc, 9) == 0x29B1)
check("CRC(0^15) = 0x4EC3", a0 == 0x4EC3 and A.crc16(zero15, 15) == 0x4EC3)

local ex_hex = anchors.exampleFrame_full
local ex = ex_hex and hex_to_bytes(ex_hex)
local ex_ok = ex ~= nil and #ex == 17
if ex_ok then
    local d = A.decode(ex)
    ex_ok = d ~= nil
        and d.ftype == 3 and d.seq == 0x1234 and d.src == 1 and d.dst == 0xFFFF
        and d.ts == 0xAB12CD and bytes_to_hex(d.payload) == "deadbeef"
    local re = A.encode(3, 0x1234, 0x0001, 0xFFFF, { 0xDE, 0xAD, 0xBE, 0xEF }, 0xAB12CD)
    ex_ok = ex_ok and bytes_to_hex(re) == ex_hex:lower()
end
check("exampleFrame_full matches (decode + re-encode)", ex_ok,
      ex_hex and ("anchor " .. ex_hex) or "missing anchor")

if ex then
    local badver = {}
    for i = 1, 17 do badver[i] = ex[i] end
    badver[2] = (2 << 4) | (badver[2] & 0x0F)
    local c = A.crc16(badver, 15)
    badver[16], badver[17] = (c >> 8) & 0xFF, c & 0xFF
    check("version nibble gated (CRC-valid version-2 frame rejected)", A.decode(badver) == nil)
    local t8 = {}
    for i = 1, 17 do t8[i] = ex[i] end
    t8[2] = (1 << 4) | 8
    local c8 = A.crc16(t8, 15)
    t8[16], t8[17] = (c8 >> 8) & 0xFF, c8 & 0xFF
    local d8 = A.decode(t8)
    check("reserved type nibble 8 is not gated (decodes verbatim)",
          d8 ~= nil and d8.ftype == 8)
end

local encs = root.encode_basis or {}
local syns = root.syndrome_basis or {}
local enc_fail, syn_fail = 0, 0
for i, o in ipairs(encs) do
    local w = o.frame and hex_to_bytes(o.frame)
    if not w or #w ~= 17 then
        enc_fail = enc_fail + 1
        print(("  FAIL  encode_basis[%d]: bad frame hex"):format(i - 1))
    else
        local d = A.decode(w)
        local crc_ok = A.crc16(w, 15) == ((w[16] << 8) | w[17])
        if not d or not crc_ok then
            enc_fail = enc_fail + 1
            print(("  FAIL  encode_basis[%d]: gate rejected a certificate frame"):format(i - 1))
        else
            local re = A.encode(d.ftype, d.seq, d.src, d.dst, d.payload, d.ts)
            if bytes_to_hex(re) ~= o.frame:lower() then
                enc_fail = enc_fail + 1
                print(("  FAIL  encode_basis[%d]: re-encode mismatch"):format(i - 1))
            end
        end
    end
end
check(("all %d encode_basis frames pass the gate and re-encode byte-identically"):format(#encs),
      enc_fail == 0 and #encs == 109, ("%d failures"):format(enc_fail))

for i, o in ipairs(syns) do
    local w = o.word and hex_to_bytes(o.word) or (o.bit and word_from_bit(o.bit)) or nil
    if not w or #w ~= 17 then
        syn_fail = syn_fail + 1
        print(("  FAIL  syndrome_basis[%d]: bad word"):format(i - 1))
    else
        local want = o.syndrome
        if syndrome(w) ~= want then
            syn_fail = syn_fail + 1
            print(("  FAIL  syndrome_basis[%d]: got 0x%04X want 0x%04X"):format(
                i - 1, syndrome(w), want or -1))
        end
    end
end
check(("all %d syndrome_basis words hash to their recorded syndrome"):format(#syns),
      syn_fail == 0 and #syns == 137, ("%d failures"):format(syn_fail))

print(("\n%d passed, %d failed"):format(ok, fail))
if fail == 0 then print("ALL 246 VECTORS HOLD — Lua wire codec is cemented.") end
os.exit(fail == 0 and 0 or 1)
