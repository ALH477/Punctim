# Punctim Universal Event Fabric roadmap (v0.2–v0.5)

This note is the honest plan for an **application-layer event fabric** on top of
Punctim. It is not a wire-format change, and it is not the DeMoD Secure Protocol
(DSP). The certified 17-byte `DeModFrame` and 32-byte `SuperPack` stay frozen.

## What this is

Two flagship tracks share one fabric:

1. **Game / voice / child-safe moderation.** Lobbies, voice taps, and operator
   review already ride `libpunctim` and the Fluxer sidecar. The fabric adds
   node identity, signed events, and topic grants so a moderator, a game
   server, and a parent-facing client can tell *who* published *what* on
   *which* topic.
2. **Personal data mesh and distributed local AI agents.** A household or
   small team runs agents that publish and subscribe to local topics
   (notes, sensor summaries, tool results) without a central broker, then
   sync when a peer comes back online.

v0.2 ships identity, signed outer envelopes, and capability-scoped topic
ACLs. Pub/sub transport, discovery, and agent bridges come later.

## Boring crypto, and a hard DSP boundary

The outer application-envelope layer uses **commodity, off-the-shelf
primitives only**:

| Concern | Primitive | Library |
| --- | --- | --- |
| Node identity and ACL signatures | Ed25519 | C: `libsodium` `crypto_sign_ed25519`. Python: `cryptography` Ed25519 |
| Optional payload confidentiality | X25519 key agreement + AEAD | C: `libsodium` `crypto_box_easy` (X25519 + XSalsa20-Poly1305) with a random nonce. Python: X25519 + ChaCha20-Poly1305 |
| Connection handshake | ephemeral X25519 `crypto_kx_*` + Ed25519 transcript signatures | C: `crypto_kx_client_session_keys` / `crypto_kx_server_session_keys`, then `crypto_aead_xchacha20poly1305_ietf_*` with monotonic counters. Python prefers the same native path |
| Topic authorization | MQTT-style wildcards (`+`, `#`) on signed JSON grants | no cryptography beyond the Ed25519 grant signature |

Rules that do not move:

- **Zero custom crypto, zero custom handshakes, zero DSP-specific mechanisms.**
  No Punctim-invented cipher, MAC, KDF, or handshake. If a construction is not
  already a documented `libsodium` / TLS-style / `cryptography` API, it does
  not ship here.
- **Zero encryption inside the 17-byte `DeModFrame` core wire path.** Frames
  and SuperPacks stay the certified plaintext quantum. Optional envelope
  encryption wraps an *application payload* before that payload is fragmented
  by an existing adapter. The codec, CRC, and golden vectors are untouched.
- **This layer is not DSP.** DSP is a historical name for the encryption-free
  DCF wire (see [`DCF_SECURITY_EXPOSURE.md`](DCF_SECURITY_EXPOSURE.md)). The
  fabric is a separate, opt-in application envelope. Linking `libsodium` into
  `libpunctim` for identity does not put cryptography into `DeModFrame`.
- **The connection handshake is textbook and off-the-shelf.** Client and
  server exchange ephemeral X25519 keys (`crypto_kx_*`), sign the transcript
  (static Ed25519 pk, ephemeral pk, nonce, role tag) with
  `crypto_sign_detached`, and derive independent rx/tx session keys. There
  is no Punctim-invented handshake and no DSP mechanism. Handshake framing
  and the INIT → HELLO_SENT → ESTABLISHED / FAILED state machine live in
  `exsecutor/fabric/`.
- **Default builds never break.** `libpunctim/Makefile` auto-detects
  `pkg-config libsodium`. `SODIUM=0` compiles stubs that return
  `PUNCTIM_ERR_UNSUPPORTED`.
- **No hardcoded keys.** Identities are generated locally and stored with
  `0600` permissions.

C and Python share Ed25519 signatures and canonical JSON for grants and
envelopes. The optional AEAD constructions are both standard, and each
language uses the library named above; they are outer envelopes, not a new
wire codec.

## Phases

### Phase 1 — v0.2 Identity and ACLs (this change)

- Ed25519 node identity (`punctim_fabric_keygen` / `sign` / `verify`;
  Python `NodeIdentity`).
- Signed capability grants: issuer, subject, topics, actions
  (`publish` \| `subscribe` \| `moderate`), issued/expiry timestamps.
- MQTT-style topic match (`+` one level, `#` remainder).
- Typed outer `EventEnvelope` with optional standard payload encryption.
- Mutual-authentication handshake and encrypted session messages with
  monotonic counters (replay / out-of-order rejection).
- Protocol matching, ACL verdicts, envelope framing, and handshake state
  in pure Exsecutor (`exsecutor/fabric/`), compiled with `exsc --emitte c`
  and checked against `fasmg`. A C11 fallback keeps default builds working
  without `exsc`.
- CLI: `dcf-agent identity init|show`, `dcf-agent acl grant|verify`.

### Phase 2 — v0.3 Pub/Sub topics, mDNS, StreamDB offline sync

- Topic publish/subscribe over the existing mesh adapters (still fragmented
  as ordinary frames).
- LAN discovery via mDNS / DNS-SD.
- StreamDB catch-up so a node that was offline can replay missed events
  after ACL checks.

### Phase 3 — v0.4 A2A / MCP-over-Punctim bridge

- Map Agent-to-Agent and MCP tool calls onto fabric topics and envelopes.
- Keep the current MCP HTTP/stdio servers; the bridge is an adapter, not a
  replacement for the certified wire.

### Phase 4 — v0.5 Personal mesh and automation / observability adapters

- Household / small-team mesh profiles on the same identity and ACL model.
- Adapters that export fabric events to local automation and observability
  tools without changing `DeModFrame`.

## What v0.2 does not claim

- No confidentiality on the default plaintext mesh. Operators who need a
  private pipe still use WireGuard or another transport beneath the socket.
- No change to the 246-vector wire certificate, SuperPack, or medium certs.
- No DSP handshake, no Punctim cipher, no key material inside a frame payload
  (the DCF-QKD rule still holds).
