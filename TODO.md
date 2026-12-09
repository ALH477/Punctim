# DCF / Punctim — Work Backlog

A comprehensive inventory of incomplete, deferred, and planned work across the
repo, assembled by sweeping for code markers (`TODO`/`FIXME`/stubs), spec
deferrals (`Deferred to v0.2`, `Phase N`, `future`, `out of scope`), the
module-by-module status in `Documentation/DCF_CODE_REVIEW.md`, and the curated
`Documentation/DCF_BACKLOG.md`. Re-generate / re-validate when a codec or a
spec changes (see DEV.md conventions).

## Legend

**Difficulty** (anchored to effort; "a change to any codec is a change to all
of them"):

| Size | Meaning |
|------|---------|
| **S** | Single file / single language, no certificate impact. Hours. |
| **M** | One module or one-language fix; may touch one certificate. A day. |
| **L** | Multi-file or multi-language; regenerates golden vectors. Days. |
| **XL** | New subsystem, many languages, or new build machinery. Weeks. |

**Status taxonomy**

- `DEFECT` — a verified-open correctness gap; erodes the byte-certification
  contract. Highest priority class.
- `STUB` — code that is present but a placeholder / mock / no-op.
- `DEFERRED` — a normative "v0.2 / Phase-N / future" deferral; additive,
  wire-format-safe.
- `PORT` — a missing language/module port (canonical C/Rust/Python exists).
- `ASPIRE` — long-term / roadmap; not on the critical path.
- `BUILD` — build / CI / packaging / infrastructure.

---

## Priority reading (highest leverage)

1. **R6 — the divergent frame-decoder gate** (`DEFECT`, L). The one
   cross-cutting correctness gap: it propagates into every Rust adapter
   reassembler, the WASM browser Wire inspector, and the desktop Tauri client.
2. **C_SDK header→implementation gap + quarantine** (`STUB`/`DEFECT`, XL).
   Public headers promise ~2× what the build delivers; 6 declaration-only
   modules, 5 dead transports, 1 missing plugin loader.
3. **DCF-Medium v0.2 set** (`PORT`/`DEFERRED`, XL). The single largest
   normative deferral block: live media + five missing language medium ports.

---

## 1. Verified defects / correctness gaps (`DEFECT`)

Open findings from `Documentation/DCF_CODE_REVIEW.md` (R = review finding).
These come first — they undermine the certificate-is-the-contract invariant.

- [x] **[L] DEFECT — R6: frame decoders diverge from the wire gate (version nibble).**
  `codec/frame.rs` `Frame::decode` rejects reserved types 4–15 (via
  `FrameType::from_nibble`) but never checks the version nibble; C
  `dcf_frame_decode`/`dcf_frame_valid` (`codec/demod_frame.h:147-178`) check
  sync+CRC only; Lisp `lisp/src/punctim.lisp:355-362` checks length+sync+CRC
  only. Inherited by every Rust reassembler
  (`codec/src/{audio,text,sstv,game,snake,monitor,qkd}.rs`), the WASM
  inspector (`codec-wasm/src/lib.rs`), and the Tauri client
  (`client/src-tauri/src/lib.rs:192`). The five DCF-Medium `punctim` CLIs gate
  correctly and are unaffected. Unify on the medium gate: `0xD3` + version
  nibble 1 + CRC-16. — `DCF_CODE_REVIEW.md` R6.
  **DONE 2026-12-09** — unified on the medium gate in every divergent decoder:
  Rust `FrameType::Reserved(u8)` + `FrameError::BadVersion` (109/109 encode-basis
  vectors now decode + round-trip), C `DCF_FRAME_VERSION` gates, Haskell
  `Reserved Word8` + `BadVersion`, HandHelds `no_std` mirror, and Lisp
  `punctim.lisp` version gates. Wire/medium/SuperPack certs + all C adapter certs green.
- [x] **[S] DEFECT — R11: Pipe `lan` profile fragments every chunk.**
  `python/dcf/pipe/protocol.py` `PROFILES["lan"]` = 1400-B chunk, nparity 16 →
  FEC-wrapped 1521 B + 6-B header + 28 B IP/UDP = 1555 B > 1500-B MTU, so
  each chunk IP-fragments. Fix: chunk_size 1300 (or per-block parity so
  wrapped ≤ 1472 B). Changes a certified profile → regenerate pipe vectors.
  — `DCF_CODE_REVIEW.md` R11. **DONE 2026-12-09** — `chunk_size` 1300, pipe
  vectors + both gen.h copies regenerated, `test_lan_datagram_fits_mtu` added.
- [x] **[M] DEFECT — R12: one full SSTV image overruns the default 256-frame queue.**
  An 8188-B image = 2048 `DATA` frames; `OutboundQueue` in
  `python/dcf/transport.py` (and `punctim io --queue`) defaults to 256 →
  un-paced send sheds frames on slow media. Apply sender pacing / larger
  default for the SSTV path. — `DCF_CODE_REVIEW.md` R12.
  **DONE 2026-12-09** — added `Transport.send_all` / `OutboundQueue.put_wait`
  (backpressure, never sheds); `sstv_demo.py` uses it; regression test pins a
  2048-frame burst through an 8-slot queue with 0 drops.
- [x] **[S] DEFECT — R5a: Haskell SuperPack `unpackSuper` rejects reserved types.**
  Re-checks via `decodeFrame` whose `nibbleToFrameType` rejects types 4–15 and
  skips the version nibble. Re-check with `frameCore` instead.
  — `haskell/src/DCF/Transport/SuperPack.hs`; `DCF_CODE_REVIEW.md` R5a.
  **DONE 2026-12-09** — `unpackSuper` now uses `frameCore`; `Certify.hs` pins
  `pair_type4_type15` + two bad-inner-version rejections.
- [x] **[S] DEFECT — R5b: Lua SuperPack `unpack` doesn't re-check rebuilt frames.**
  An inner version nibble ≠ 1 passes (version edge only).
  — `lua/dcf_superpack.lua`; `DCF_CODE_REVIEW.md` R5b.
  **DONE 2026-12-09** — `M.unpack` re-checks both rebuilt frames with
  `frame_core`; self-cert gained a reserved-type case.
- [x] **[M] DEFECT — R2: Lua never validates the 246 golden vectors.**
  `GUI/wirelab.lua` / `lua/selftest.lua` self-certify against anchors only;
  nothing in `lua/` reads `golden_vectors.json`. Add a Lua wire cert that
  parses the JSON (as `lisp/src/wire.lisp` does). — `DCF_CODE_REVIEW.md` R2.
  **DONE 2026-12-09** — `lua/certify_wire.lua` reads the certificate file
  (stdlib-only JSON reader) and certifies `dcf_audio.lua`'s codec against all
  109 encode-basis + 137 syndrome-basis vectors + anchors, with explicit
  version-gate / reserved-type pins. Mutation-tested (CRC-poly and
  removed-version-gate mutants both fail). Wired into `certify-lua` + `ci-local.sh`.
- [x] **[L] DEFECT — R3: generated C headers omit the largest text/SSTV/snake cases.**
  The C certs bound `payload[128]`/`frames[33][17]`, so multi-frame rails
  never reach C: text 7/9, sstv 6/9, snake 6/10. Fix the generator
  (`python/MCP/gen_*_vectors.py`) to emit large cases as per-case arrays, then
  regenerate the 3 `codec/*_vectors.gen.h` + 3 C cert tests. — `DCF_CODE_REVIEW.md` R3.
  **DONE 2026-12-09** — all three generators now emit every framing case at exact
  size (per-case static arrays behind pointers, `n_frames` widened to `u16`);
  the 3 `codec/*_vectors.gen.h` regenerated; C certs now run **text 9/9,
  sstv 9/9, snake 10/10**. JSON certificates and their `python/MCP/` copies are
  byte-unchanged.
- [x] **[M] DEFECT — R7: `python/modem/main.py` sends a non-conforming 15-byte frame.**
  `>BIQH` + payload + CRC-8, no `0xD3`/version/CRC-16. Port to the certified
  `afsk_bits` codec (`python/MCP/mediumlab_core.py`). Also its `crc8` is
  mislabelled "CRC-8/MAXIM" (it's poly-0x31 non-reflected, check `0xA2`).
  — `python/modem/main.py:17`; `DCF_CODE_REVIEW.md` R7. *(Overlaps DCF-Medium
  v0.2 live-audio — see §3.)*
  **DONE 2026-12-09 (ported)** — `main.py` now carries certified 17-byte
  `DeModFrame`s (via `wirelab_core.encode`) over the shared `acoustic_frame`
  bit layer (== the certified `afsk_bits` codec, verified byte-identical).
  TX/RX/loopback decode via the shared codec; interoperates with the numpy
  modem and the `afsk:` medium. The `crc8` "MAXIM" mislabel is moot (the
  shared `acoustic_frame.crc8` docstring is already correct).

---

## 2. Stubs / mocks / placeholders (`STUB`)

Code that exists but is a placeholder, mock, or no-op.

- [x] **[M] STUB — `python/dcf/master.py`: every master op is a mock.**
  `health_check`, `list_peers`, `heal_peer`, `group_peers`, `simulate_failure`,
  `set_log_level`, `load_plugin` all short-circuit through `use_mock`
  ("mock if not implemented", "mock for now"). Wire to the real node/runtime.
  — `python/dcf/master.py:143-322`.
  **DONE 2026-12-09** — the `use_mock` flag and every mock branch are removed
  (it had no caller in the tree); the gRPC control path is the only path.
  `load_plugin` now actually sends a `load_plugin` control message to peers.
  Per the "no Python-runtime dependency" decision, master.py was NOT wired to
  the stdlib mesh runtime — it stays the optional gRPC control plane.
- [x] **[S] STUB — Rust mDNS RTT measured by a random placeholder.**
  `measure_rtt()` returns `rand::random::<i64>().abs() % 100`
  ("Placeholder — real implementation would use TCP or ICMP ping").
  — `rust/src/main.rs:594` (+ `main.rs:569`).
  **DONE 2026-12-09** — discovery now probes RTT with the node's **own**
  PING/PONG path: register the peer, send a real PING, poll the smoothed
  per-peer RTT (500 ms window), and keep the peer only if it answers within
  `group_rtt_threshold` (removing it otherwise). `DcfNode::local_port()` /
  `UdpEndpoint::local_port()` added (needed for ephemeral-port tests).
  Pinned by `test_probe_rtt_{answered,unanswered}_peer`.
- [x] **[M] STUB — matrix-bridge `a2a doctor` / `a2a init` are Phase-5 placeholders.**
  `_stub()` prints "is not implemented yet", exits 2. — `matrix-bridge/a2a.py:43-64`.
  **DONE 2026-12-09** — implemented in the new `matrix-bridge/a2a_admin.py`:
  `doctor` runs real diagnostics (python/codec/bridge modules, optional MCP,
  UDP bind, `DCF_PEERS` syntax+reachability, channel) with `--json` and
  `--only`, exit 0/1; `init` scaffolds a config through the existing
  generator (valid `mcpServers` JSON, `--pair`, no-clobber, `--force`).
  Also fixed `a2a_cli`'s eager `int(DCF_AGENT_UDP_PORT)` at import time
  (crashed `a2a.py` on a bad env var). 8 tests in `test_a2a_admin.py`.
- [x] **[S] STUB — matrix-bridge MCP live HTTP smoke test is a placeholder.**
  Only asserts import; no subprocess bind + initialize.
  — `matrix-bridge/tests/test_mesh_http.py:43`.
  **DONE 2026-12-09** — real subprocess smoke: bind + initialize + list_tools.
  Found and fixed a real latent bug on the way: `mesh_mcp.py` called
  `mcp.run_streamable_http()` / `mcp.run_stdio()`, which don't exist on
  FastMCP 1.x (`mcp>=1.2` pinned) — it's `mcp.run(transport=...)`. The
  server now starts and serves the streamable-HTTP transport.
- [x] **[S] STUB — C SDK connpool never waits on graceful destroy.**
  `(void)graceful; /* TODO: wait for active connections if graceful */`.
  — `C_SDK/src/dcf_connpool.c:815`.
  **DONE 2026-12-09** — `dcf_connpool_close_peer(graceful=true)` now does a
  bounded wait (2 s deadline, 5 ms poll) for checked-out connections to be
  released, closing each as it lands; a stuck holder can no longer wedge
  the call. Pinned by `G1` in `test_regressions` (plain + ASan clean).
- [x] **[S] STUB — Lisp StreamDB wrapper ignores config / no quick-mode / no async.**
  Hardcodes 5000 ms flush; quick-mode stub is a no-op; async stubs return -1.
  — `lisp/streamdb/libstreamdb_wrapper.c:13,74-95`, `.h:40-43`.
  **DONE 2026-12-09** — `streamdb_open_with_config` now parses
  `flush_interval_ms` from the config JSON (default 5000); quick mode is real
  (quick = 200 ms flush, durable = 5000 ms) via the new
  `streamdb_set_flush_interval`/`streamdb_get_flush_interval` library API;
  async stubs stay `-1` (ENOSYS — the synchronous API is the supported path) but
  are now documented as such. Functional test covers config parse, quick-mode
  toggle, and the data path; existing `test_streamdb_regress` still passes.
- [x] **[S] STUB — Lisp QUIC transport plugin receive handler is a fixed-buffer placeholder.**
  Returns an unread 1024-byte buffer; "Simplified; use event loop in production".
  — `lisp/plugins/quic-transport.lisp:34-37`.
  **DONE 2026-12-09** — `receive` now returns NIL ("no data this poll") instead
  of a fabricated 1024-byte zero buffer, which the node would have treated as
  received wire data (silent corruption — worse than a stub). Also fixed two
  undefined `defcfun` calls (`lsquic_conn_get_rtt`, `lsquic_engine_close`) that
  would have crashed `send`/`destroy`, and made the `liblsquic` load lazy so a
  missing library doesn't break unrelated plugins. A real QUIC event loop
  remains future work (documented in the plugin).
- [x] **[S] STUB — `python/dcf/utils.py` is a one-helper stub module.**
  Just `parse_peer`; either grow the body it was scaffolded for or fold into
  the caller. — `python/dcf/utils.py` (9 lines).
  **DONE 2026-12-09** — folded into `master.py` as `_parse_peer`; module deleted;
  unused `redundancy.py` import removed.
- [x] **[S] STUB — delete dead `punctim sim` fallback branch.**
  `python/punctim.py:244` prints "sim: not yet implemented (WP-Sim)" but
  `python/dcf/sim/plan.py:750` now provides `main` — the branch is dead code.
  — `python/punctim.py:244`.
  **DONE 2026-12-09** — fallback removed; `cmd_sim` imports `dcf.sim.main`
  unconditionally; `tests.test_sim` (28) green.
- [ ] **[M] STUB — WASM browser peer-health stats are placeholder zeros.**
  `web/src/wasm-ipc.ts:291` returns `last_rtt:0, avg_rtt:0, jitter:0` for every
  peer ("No RTT from the relay"); needs PING/PONG in JS (see DCF-WASM
  follow-ups). — `web/src/wasm-ipc.ts:291`.
- [ ] **[S] STUB — HydraModem `sense_node.c` host demo stubs sensor/TX/sleep.**
  Synthetic temperature, WAV write instead of TX, `node_sleep` no-op. Acceptable
  as a demo; flesh out for a real node. — `hydramodem/dcf-tools/sense_node.c:25-32`.

---

## 3. Spec-deferred (`DEFERRED`) — "v0.2 / Phase-N / future"

Normative, additive deferrals; none changes the wire format or existing vectors.

### DCF-Medium v0.2
- [ ] **[XL] DEFERRED — live `tcp:` / `serial:` / `ws:` media.**
  3 new medium families; must land in all 5 Tier-A CLIs (Python/C/Rust/Go/Node)
  to keep the io-matrix contract. — `DCF_MEDIUM_SPEC.md:283`.
- [ ] **[L] DEFERRED — conforming live-audio medium port.** Subsumes R7 port;
  a real C PortAudio/ALSA backend was never written (`DCF_MODEM_AUDIO` removed).
  — `DCF_MEDIUM_SPEC.md:283`, `DCF_MODEM_SPEC.md:90`.
- [ ] **[L] DEFERRED — `sdr_bytes` medium family + SDR outside Python.**
  SDR `.cf32` is loopback-tested, Python-only. — `DCF_MEDIUM_SPEC.md:283`,
  `DCF_SDR_SPEC.md:69`.
- [ ] **[M] DEFERRED — gRPC / GNS as a medium.** — `DCF_MEDIUM_SPEC.md:283`.
- [ ] **[M] DEFERRED — `libhydramodem` linked into the C `punctim`**
  (`hydra:impl=cffi` is Python-only). — `DCF_MEDIUM_SPEC.md:283`.
- [ ] **[L] DEFERRED — WAV byte-determinism across DSP backends** (certification
  stops at the symbol/bit stream; cross-backend waveform identity is open).
  — `DCF_MEDIUM_SPEC.md:285-287`.

### HydraPack v0.2
- [ ] **[L] DEFERRED — `blob` / `optional` / `fixed[N]` field types.**
  v0.1 ships fixed-width only; additive, vectors won't move, but touches the
  generic BitReader/BitWriter in 3 languages + new vectors.
  — `HYDRAPACK_SPEC.md:112-115,324`.
- [ ] **[L] DEFERRED — HydraPack delta / predictive mode.**
  Descriptor flag bit reserved; per-peer prediction state lives outside
  HydraPack. — `HYDRAPACK_SPEC.md:134-145`.

### DCF-Pipe / Pipe-Multi
- [ ] **[M] DEFERRED — Pipe-Multi Active-Set management (ADD/REMOVE messages).**
  v0.1 is codec-only; `local_idx ↔ session_id` is caller-managed runtime state,
  not byte-certified. — `DCF_PIPE_MULTI_SPEC.md:59,247`.
- [ ] **[L] DEFERRED — Pipe TCP-friendly sender-side congestion windows (with RTT
  estimation).** Receiver-driven credit is the default; sender windows are a
  future additive option. — `DCF_PIPE_SPEC.md:99,206`.

### DCF-Game
- [ ] **[L] DEFERRED — multi-hop mesh forwarding.** Direct P2P/LAN first;
  TTL-bounded flooding / routing table is a future additive extension (wire
  untouched). — `DCF_GAME_SPEC.md:151-154`.

### DCF-QKD
- [ ] **[XL] DEFERRED — SDN control (ETSI GS QKD 015) + key management (ITU-T
  Y.3803/Y.3804) adapters.** Explicitly "not yet". — `DCF_QKD_SPEC.md:48-49`.
- [x] **[S] DEFERRED — QKD extension constraint (design guardrail):** future
  extensions must use a separate `dst` channel or epoch subrange, not descriptor
  flags. Document-and-hold. — `DCF_QKD_SPEC.md:100-103`.
  **DONE 2026-12-09 (document-and-hold)** — the spec now states explicitly that
  this is a guardrail, not a reserved mechanism: no extension is defined, and
  in-band flags instead of a separate channel/epoch range are non-conforming.

### DCF-Snake
- [ ] **[M] DEFERRED — true sub-sample word-clock via NIC PTP/PHC hardware
  timestamping.** v1 uses software timestamps + mixer ASRC.
  — `DCF_SNAKE_SPEC.md:193`.

### DCF-Sense — Phase 2/3
- [ ] **[M] DEFERRED — Phase-2 reading bundling** (two readings via SuperPack,
  or a multi-sensor bundle as a DCF-Game `EVENT`; reuses certified L2, no new
  vectors). — `DCF_SENSE_SPEC.md:48-50`.
- [ ] **[M] DEFERRED — FDMA MAC runtime (`csma`/`fdma` in Phase 2).** FDMA needs
  a CFFI binding to `libhydramodem` (`dcf.hydramodem_cffi`) for concurrent
  decoders; stated next step. — `python/dcf/sense/mac.py:14`, `DCF_SENSE_SPEC.md:84,111,116`.
- [ ] **[L] DEFERRED — Phase-3 mesh topology / MCU port of the node.**
  `network.py` only supports `star`; "mesh = Phase 3".
  — `python/dcf/sense/network.py:8,79`, `DCF_SENSE_SPEC.md:48`.

### DCF-WASM — "Not yet"
- [ ] **[L] DEFERRED — browser Opus Jam via WebCodecs `AudioEncoder/Decoder`**
  (gated on `capabilities.opus`). — `DCF_WASM_SPEC.md:86-93`.
- [ ] **[M] DEFERRED — per-peer RTT in the browser roster** (PING/PONG in JS;
  unblocks the §2 placeholder-zeros stub). — `DCF_WASM_SPEC.md:86-93`.

### DCF-JANUS — "Future"
- [ ] **[M] DEFERRED — live ALSA PER campaign over real interfaces** (reuse
  HydraModem `field-test.sh` method). — `DCF_JANUS_SPEC.md` (Future).
- [ ] **[XL] DEFERRED — clean-room LGPL native JANUS PHY (`python/modem/janus.py`)
  to drop the GPL janus-c subprocess dependency.** — `DCF_JANUS_SPEC.md`.
- [ ] **[L] DEFERRED — a Faust FH-BFSK JANUS PHY** (build on the HydraModem Faust
  backend). — `DCF_JANUS_SPEC.md`.

### DeMoD TERMINUS / remote-engine (out-of-tree designs)
- [ ] **[XL] DEFERRED — `demod-jam` app (device-bridge `/v1/mesh`).** Future, a
  separate repo. — `DCF_AUDIO_SPEC.md:136`.
- [ ] **[XL] DEFERRED — DeMoD remote-engine split** (`demod-remote-bridge`,
  `dm.dcf`, `remote.lua`); DCF-Control / DCF-Telemetry are draft specs; bridge +
  GUI live in the DeMoD monorepo, not this tree. — `DCF_CONTROL_SPEC.md` (draft),
  `DCF_TELEMETRY_SPEC.md` (draft), `DCF_REMOTE_ENGINE.md`.
- [ ] **[M] DEFERRED — DCF-Control v2 compact binary op-codec** (optional;
  keyed like audio `codec_id`; ~4× fewer frames/op). — `DCF_CONTROL_SPEC.md:74-76`.

---

## 4. Missing language ports (`PORT`)

Canonical C/Rust/Python exists; these adapters have no port in the listed
languages. (SuperPack + FEC are the only 13-language-certified adapters; every
other matrix is partial by design.)

- [ ] **[XL] PORT — DCF-Medium for Kotlin / Swift / Haskell / Lua / Lisp.**
  Deferred to v0.2; wire codecs stay certified, medium layer deferred (Tier B =
  codec + cert, no `io`). — `DCF_MEDIUM_SPEC.md:503`, `README.md:101`.
- [ ] **[XL] PORT — HydraPack beyond C/Rust/Python** (currently 3 languages).
  — `HYDRAPACK_SPEC.md`.
- [ ] **[L] PORT — DCF-Pipe beyond Python/C/Rust** (no Go/Node/Java/C++ port).
  — `DCF_PIPE_SPEC.md`.
- [ ] **[L] PORT — Pipe-Multi beyond C/Rust/Python.** — `DCF_PIPE_MULTI_SPEC.md`.
- [ ] **[L] PORT — QKD beyond C/Rust/Python** (bridge runtime is Python-only).
  — `DCF_QKD_SPEC.md`.
- [ ] **[L] PORT — Snake/Monitor cue-plane beyond C/Rust/Python** (+Lua for snake).
  — `DCF_SNAKE_SPEC.md`.
- [x] **[M] PORT — DCF-Game for Node / Lua** (Go, Python, C, Rust, Java exist;
  Node/Lua absent). — `DCF_GAME_SPEC.md`.
  **DONE 2026-12-09** — Node: `JS/nodejs/src/game.js` + `certify_game.js`
  (7/7 framing, 4/4 reassembly, 4/4 SNAPSHOT layouts; wired into
  `npm run certify`). Lua: `lua/dcf_game.lua` + `selftest_game.lua` reading
  the full `game_vectors.json` (wired into `certify-lua` + `ci-local.sh`).
- [x] **[M] PORT — DCF-SSTV for Java / Kotlin / Swift** (C/Rust/Python/Go/Node exist).
  — `DCF_SSTV_SPEC.md`.
  **PARTLY 2026-12-09** — **Perl** added (`perl/lib/DCF/SSTV.pm` + `t/sstv.t`,
  3454 assertions against `sstv_vectors.json`). Java/Kotlin/Swift remain open
  (no toolchain in the current environment — deferred rather than shipping
  uncertified code).
- [ ] **[M] PORT — DCF-Text for Perl / Kotlin / Swift / Haskell / Lisp**
  (C/Rust/Python/Go/Node/Lua exist). — `DCF_TEXT_SPEC.md`.
  **PARTLY 2026-12-09** — **Perl** added (`perl/lib/DCF/Text.pm` + `t/text.t`,
  1197 assertions against `text_vectors.json`). Kotlin/Swift/Haskell/Lisp
  remain open.
- [x] **[M] PORT — Lisp SuperPack.** DEV.md lists SuperPack as certified in
  Lisp, but `lisp/src/` carries only `wire.lisp` + `fec.lisp`; no SuperPack
  module present. — `lisp/src/`.
  **DONE 2026-12-09 (stale entry — it already existed, now strengthened)** —
  `pack-super`/`unpack-super`/`superpackp` already lived in
  `lisp/src/wire.lisp` (the TODO's premise was wrong). It certified only an
  embedded 3-case subset; `wire.lisp` now reads the full
  `superpack_vectors.json` (7/7 cases) on load, mirroring `certify-golden`.
- [x] **[S] PORT — Go audio: Opus/PM synthesis.** Go has byte-certified L2
  framing + PM-param layout only; the codecs are absent (feature-gated in
  C/Rust). — `go/audio/audio.go:18,228`.
  **DONE 2026-12-09 (stale entry)** — Go already carries both byte-certified
  halves: `PcmDiagEncode/Decode` (byte-lossless, pinned by `pcm_roundtrip`) and
  `PmParams.Pack/PmUnpack` (pinned by `pm_param_vectors.json`), with
  `TestAudioPcmRoundtrip` + `TestAudioPmParams` green. Only **Opus** is absent —
  by design, since Opus output is not byte-certified in any language
  (the C/Rust `--features opus` path shells to libopus). No work needed.

---

## 5. C SDK — quarantine & header→implementation gap (`STUB`/`DEFECT`)

The largest single cluster. Public headers promise ~2× what the build ships
(only `dcf_platform`, `dcf_error`, `dcf_ringbuf`, `dcf_connpool` compile).

- [ ] **[XL] STUB/DEFECT — implement or permanently exclude 6 declaration-only modules.**
  `dcf_client`, `dcf_config`, `dcf_networking`, `dcf_serialization`,
  `dcf_redundancy`, `dcf_cancel` are declared but never compiled.
  — `C_SDK/include/experimental/`; `DCF_CODE_REVIEW.md` (verdict: "close the
  header→implementation gap").
- [ ] **[XL] STUB — rework the 5 quarantined un-compilable transports** (written
  against dead APIs/ABIs; from-scratch ports to `DCFTransportV1`/`ITransport`,
  not patches):
  `bluetooth_transport.c` (unbounded recursion, nonexistent `dcf_parse_message`),
  `unified_dual_transport.c` (struct-pointer payload, `send` clashes with
  POSIX `send(2)`, extinct `DCFConfig`), `quic_transport.c` (MsQuic misuse),
  `irc_transport.c` (base64 off-by-3, over-read), `zigbee_transport.c`
  (fictional API). — `C_SDK/plugins/experimental/`.
- [ ] **[M] STUB — revive a real v2 plugin loader (`ITransport`).**
  `DCF_BUILD_PLUGINS=ON` only compile-checks v1 plugins; the loader +
  plugin-manager wiring is unwritten. — `DCF_BACKLOG.md`; `C_SDK/include/experimental/`
  (`dcf_interface.h`, `dcf_plugin_manager.h`).
- [ ] **[M] DEFECT — dead test files referencing nonexistent APIs.**
  `tests/test_plugin.c`, `tests/test_redundancy.c` reference
  `dcf_config_load`/`dcf_config_get_host`; `lisp/tests/main.lisp` references
  `streamdb_close`, `dcf-group-peers`, `dcf-simulate-failure`, etc. Either
  implement the APIs or leave excluded in `tests/legacy/`.
  — `DCF_CODE_REVIEW.md` D2.
- [ ] **[S] STUB — non-Linux snake raw-L2 transport.**
  `snake_l2.c` is Linux-only (`AF_PACKET`); other platforms get failing stubs.
  — `hydramodem/dcf-tools/snake_l2.c:4`.
  **ASSESSMENT 2026-12-09 — platform work, not a quick stub.** A conforming
  port needs `dl_ppi`/`dl_tx` (macOS) or `BPF` with tap devices (BSD) — the
  Linux path is correct as-is. Keep open until someone can test on those
  platforms; do not fake it with a loopback fallback.
- [x] **[S] STUB — HydraModem baseline FEC is repetition-3.** The
  convolutional+Viterbi / Reed-Solomon upgrade is documented but not in the
  portable-C baseline (`hydra_fec.h`); the compiled-Faust backend already has
  conv FEC. — `hydramodem/src/hydra_fec.h:8`.
  **DONE 2026-12-09 (stale entry)** — the portable-C baseline already defaults
  to conv FEC + soft Viterbi + interleaver (`hydra_conv.c` / `hydra_interleave.c`);
  `hydra_fec.h` is the optional legacy `--rep3` mode and its header comment now says so.
- [x] **[S] STUB — Lisp Thunderbolt transport payload fixed at 16 bytes.**
  `(declare (ignore payload-size))`. — `lisp/plugins/thunderbolt-transport.lisp:736`.
  **DONE 2026-12-09** — the ignored `payload-size` keyword was removed (the
  fixed 16-byte RTT probe format is now explicit in the docstring; callers were
  already not passing it).

---

## 6. Build / CI / infra (`BUILD`)

- [ ] **[S] BUILD — make `wire-certify.yml` a *required* status check on `main`.**
  GitHub branch protection, not a code change. — `DCF_BACKLOG.md`.
- [ ] **[M] BUILD — hermetic Nix WASM packages** (`dcf-codec-wasm`, `dcf-web`,
  `dcf-ws-bridge`): need committed `Cargo.lock`s + vendor hashes; today the
  `.#wasm` dev shell drives the build. — `DCF_WASM_SPEC.md:86-93`.
- [ ] **[M] BUILD — repair aspirational Nix SDK proto-gen build steps.**
  — `DCF_BACKLOG.md` (Still open).
- [ ] **[M] BUILD — add `dcf-haskell` / `dcf-kotlin` / `dcf-swift` Nix
  derivations + devShell toolchains** (packaging only; certification doesn't
  need them). — `DCF_BACKLOG.md`.
- [ ] **[S] BUILD — assign the Zenodo DOI and drop the placeholder.**
  `CITATION.cff:18` (`10.5281/zenodo.XXXXXXX`), also in
  `hydramodem/docs/WHITEPAPER.md:166`.
- [x] **[S] BUILD — keep `LOCAL_CI_RESULTS.md` fresh** via `make ci-local`.
  — `DCF_BACKLOG.md`.
  **PARTLY 2026-12-09** — `DCF_BACKLOG.md` now states that plain `make ci-local`
  verifies while `CI_LOCAL_REPORT=1 make ci-local` appends the dated report;
  the report itself is still stale and needs a fresh `CI_LOCAL_REPORT=1` run.
- [x] **[S] BUILD — index the legacy `Documentation/Specs/*.markdown` set** in
  `Documentation/index.md` (incl. `export_compliance.markdown`, cited normative
  by DEV.md but unindexed). — `DCF_CODE_REVIEW.md` R10.
  **DONE 2026-12-09** — indexed under "Legacy design & export notes";
  `.markdown` registered as a MyST source suffix in `conf.py`.
- [x] **[S] BUILD — remove the orphaned `GUI/MCP/__pycache__/wirelab_core.cpython-313.pyc`**
  (stale cache of the removed `GUI/MCP` symlink target). — `GUI/MCP/`.
  **DONE 2026-12-09** — deleted (it was untracked/ignored; `GUI/MCP/` is gone).

---

## 7. Aspirational / long-term roadmap (`ASPIRE`)

Roadmap / "planned / in progress" items; not on the certification critical
path but tracked for planning.

- [ ] **[XL] ASPIRE — monitoring TUI.** Planned; a CLI (the medium layer)
  ships today, the TUI does not. — `README.md` (status/roadmap).
- [ ] **[XL] ASPIRE — AI-driven topology optimization.** The DCF-Mesh metrics +
  routing/role-assignment ship; the AI layer on top does not. — `README.md`.
- [ ] **[XL] ASPIRE — full transport compatibility layer across languages.**
  UDP/TCP/WebSocket/gRPC/custom interop "in progress"; tracks language tiers
  (overlaps §3 Medium v0.2). — `README.md`.
- [ ] **[L] ASPIRE — StreamDB beyond Lisp.** Lisp-SDK-only today; C SDK CFFI
  bindings + Python wrappers aspirational. — `README.md:232,805,861`; `lisp/streamdb/`.
- [ ] **[XL] ASPIRE — Interface Module / CLI-TUI for future SDKs.** Legacy
  design docs describe it as "planned for future SDKs"; several of those SDKs
  now exist and are certified, but the Interface Module itself isn't built.
  — `Documentation/Specs/briefing.markdown:25,92`.
- [ ] **[XL] ASPIRE — ESP32-S3 MCU field node (firmware port).** A Raspberry Pi
  Zero 2 W-class SBC runs the modem today; the MCU target is a future firmware
  port using the certified `afsk_bits` codec (relates to DCF-Sense Phase-3).
  — `DCF_FIELD_USE.md:139-141`.
- [ ] **[M] ASPIRE — Nix mobile SDK packages (Android / iOS).** Placeholder
  echoes in the flake generator; Nix mobile support needs real setup.
  — `flake-edit-gen.sh:207,210,274`.
- [ ] **[S] ASPIRE — HandHelds (PSP) demo gaps.** Image display stubbed (needs
  `gu` texture rendering), 4-KB file limit (no chunking), 4-peer cap.
  — `HandHelds/README.markdown:163-165`.

---

## Done / resolved context (for reference — do not re-list)

Per `DCF_CODE_REVIEW.md`: R1 (hosted CI re-enabled), R4 (SuperPack, fixed in
`43bebe0`), R8 (dead `DCF_MODEM_AUDIO` option removed), R9 (aux_cable comment),
R10 (doc corrections), R13 (license sweep), and C1–C9 / H1–H7 / M1–M6 are
**resolved**. The interop nightly cold-start flake (`docker/mesh-interop-test.sh`
identity greps) was fixed in PR #37 (`ed49e9b`).
