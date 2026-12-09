-- SPDX-License-Identifier: LGPL-3.0-only
-- Copyright (c) 2026 DeMoD LLC. A commercial license is available on request — see LICENSING.md.
-- ============================================================================
--  selftest_game.lua — certify lua/dcf_game.lua against the FULL golden vectors
--  in Documentation/game_vectors.json (read as a file, not an embedded subset).
--  Run:  lua lua/selftest_game.lua   (Lua 5.3+).  Exit 0 iff every check passes.
-- ============================================================================

local HERE = (debug.getinfo(1, "S").source:gsub("^@", "")):match("(.*/)") or "./"
local G = dofile(HERE .. "dcf_game.lua")

-- ── minimal JSON reader (same subset as certify_wire.lua) ────────────────────
local function json_parse(s)
    local pos = 1
    local function err(msg) error(("game_vectors.json: %s at byte %d"):format(msg, pos), 0) end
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

local function find_vectors()
    for _, p in ipairs({ HERE .. "../Documentation/game_vectors.json",
                         HERE .. "../python/MCP/game_vectors.json",
                         "Documentation/game_vectors.json" }) do
        local f = io.open(p, "r")
        if f then f:close(); return p end
    end
    return nil
end

local function hex_to_bytes(h)
    local w = {}
    for i = 1, #h // 2 do w[i] = tonumber(h:sub(i * 2 - 1, i * 2), 16) end
    return w
end

local function bytes_to_hex(w)
    local t = {}
    for i = 1, #w do t[i] = ("%02x"):format(w[i]) end
    return table.concat(t)
end

local function bytes_to_str(w)
    local t = {}
    for i = 1, #w do t[i] = string.char(w[i]) end
    return table.concat(t)
end

local ok, fail = 0, 0
local function check(name, cond, detail)
    if cond then ok = ok + 1; print("  PASS  " .. name)
    else fail = fail + 1; print("  FAIL  " .. name .. (detail and (" — " .. detail) or "")) end
end

local path = find_vectors()
if not path then
    io.stderr:write("game_vectors.json not found (run from the repo)\n")
    os.exit(1)
end
local f = io.open(path, "r")
local root = json_parse(f:read("a"))
f:close()
print(("selftest_game.lua — certifying against %s"):format(path))

-- 1. framing: packetize matches every case byte-for-byte
local fr = root.framing
local fr_fail = 0
for i, c in ipairs(fr) do
    local frames = G.packetize(c.msg_type_id, bytes_to_str(hex_to_bytes(c.payload)), c.packet_id,
                               c.ts_us, c.src, c.dst, c.flags)
    if #frames ~= #c.frames then fr_fail = fr_fail + 1 end
    for k = 1, math.min(#frames, #c.frames) do
        if bytes_to_hex(frames[k]) ~= c.frames[k]:lower() then fr_fail = fr_fail + 1 end
    end
end
check(("all %d framing cases packetize byte-identically"):format(#fr),
      fr_fail == 0, ("%d mismatches"):format(fr_fail))

-- 2. reassembly scenarios
local re = root.reassembly
local re_fail = 0
for i, sc in ipairs(re) do
    local r = G.new_reassembler()
    local got = {}
    for _, fh in ipairs(sc.input_frames) do
        for _, ev in ipairs(r:push(hex_to_bytes(fh))) do
            if ev.event == "packet" then got[#got + 1] = ev end
        end
    end
    local lost = r:finalize()
    if #got ~= #sc.packets then re_fail = re_fail + 1 end
    for k, w in ipairs(sc.packets) do
        local g = got[k]
        if g == nil or g.packet_id ~= w.packet_id or g.msg_type_id ~= w.msg_type_id
           or g.flags ~= w.flags
           or bytes_to_hex(g.payload) ~= w.payload:lower() then
            re_fail = re_fail + 1
        end
    end
    if #lost ~= #(sc.lost or {}) then re_fail = re_fail + 1 end
end
check(("all %d reassembly scenarios (order/dup/loss)"):format(#re),
      re_fail == 0, ("%d mismatches"):format(re_fail))

-- 3. SNAPSHOT layout (14 B, Q8.8)
local snap_fail = 0
for _, s in ipairs(root.snapshot_roundtrip) do
    local packed = G.snapshot_pack(s.fields)
    if bytes_to_hex(packed) ~= s.bytes:lower() then snap_fail = snap_fail + 1 end
    local back = G.snapshot_unpack(hex_to_bytes(s.bytes))
    if back.yaw ~= s.fields.yaw then snap_fail = snap_fail + 1 end
end
check(("all %d SNAPSHOT layouts match (14 B, Q8.8)"):format(#(root.snapshot_roundtrip)),
      snap_fail == 0, ("%d mismatches"):format(snap_fail))

-- 4. bounds + registry
local rejected_over = not pcall(G.packetize, G.GMSG_EVENT, string.rep("x", G.MAX_PAYLOAD + 1),
                                  0, 0, 1, 1)
local rejected_pid = not pcall(G.packetize, G.GMSG_EVENT, "x", G.MAX_PACKETID + 1, 0, 1, 1)
check("over-cap payload and packet_id overflow rejected", rejected_over and rejected_pid)
check("message-type ids + flags + SNAPSHOT_LEN agree with the registry",
      G.GMSG_SNAPSHOT == 0 and G.GMSG_INPUT == 1 and G.GMSG_EVENT == 2 and G.GMSG_JOIN == 3
      and G.FLAG_RELIABLE == 0x01 and G.FLAG_ORDERED == 0x02 and G.FLAG_END_TICK == 0x04
      and G.SNAPSHOT_LEN == 14)

print(("\n%d passed, %d failed"):format(ok, fail))
if fail == 0 then print("ALL GAME VECTORS HOLD — lua/dcf_game.lua CERTIFIED") end
os.exit(fail == 0 and 0 or 1)
