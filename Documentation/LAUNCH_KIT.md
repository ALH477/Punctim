<!--
SPDX-License-Identifier: LGPL-3.0-only
Copyright (C) 2026 DeMoD LLC
-->

# Punctim launch kit

Ready-to-edit copy for a GitHub release and community posts. Every number
below is taken from the tree: 17-byte `DeModFrame`, 32-byte `SuperPack`,
Exsecutor **246/246** golden vectors, SuperPack **7/7**, three moderation
stages, `LGPL-3.0-only` library vs `AGPL-3.0` Fluxer sidecar. There are
**no** published latency or throughput benchmarks in this kit. Do not add
invented ones.

Punctim is **pre-1.0**. Say that in public posts.

## Pitches

**One sentence.** Punctim is an LGPL deterministic wire (17-byte `DeModFrame`) plus a game, voice, and chat moderation toolset that pre-screens locally before any LLM sees the traffic.

**30 seconds.** Games and FOSS chat hosts can link `libpunctim` (C11) or drop in Unity, Godot 4, and Unreal 5 bindings. The library digests DeModFrames and SuperPacks, pre-screens lobby text, and taps post-decoder PCM16. It never opens a socket and never spends tokens. Fluxer hosts run a separate sidecar for Gateway chat and LiveKit voice / screen-share. Stage 1 is deterministic. Stage 2 can call a local OpenAI-compatible model (Ollama, Shieldstral). Stage 3 escalates to Grok / xAI. Flags land in StreamDB as `pending` for `dcf-agent tui`. Raw audio and frames stay off disk unless you opt in.

**2 minutes.** The certified invariant is the 17-byte `DeModFrame`. SuperPack packs two frames into 32 bytes. The Exsecutor codec is checked against the same 246-vector certificate as the other bindings (`exsecutor/certify.sh`). `libpunctim` builds with `cc`/`gcc`/`clang`; when `exsc` is present it links the certified Exsecutor emit, otherwise a C11 fallback with the same ABI. Optional `libopus` decode is a helper, not a requirement.

Engine packages: Unity UPM (`com.demod.punctim`), Godot 4 GDExtension, Unreal 5 `UPunctimSubsystem`. Release script: `scripts/package-release.sh`.

The Fluxer sidecar (`dcf-agent fluxer`) speaks Fluxer's Discord-compatible HTTP API, Gateway, and LiveKit. Punctim stays `LGPL-3.0-only`. Fluxer stays `AGPL-3.0`. Nothing from Fluxer is vendored or linked. Default mode is advisory. Enforcement hooks run only with `FLUXER_ENFORCE=1`. `family-safe` auto-escalates child-safety cues. LiveKit frame samples keep peer, source, sha256, and length unless `PUNCTIM_PERSIST_FRAMES=1`. If a room grant carries `e2ee_key`, the tap records `e2ee_skip` and does not inspect media.

Self-host the sidecar with `deploy/docker-compose.moderation.yml`: StreamDB volume, local Ollama triage, Grok / xAI keys only for escalation. You still run your own Fluxer instance.

## Talking points

- **Privacy by default.** `libpunctim` never stores raw PCM. The audio pipeline stores raw audio only if `PUNCTIM_PERSIST_AUDIO=1`. LiveKit samples store metadata only unless `PUNCTIM_PERSIST_FRAMES=1`.
- **Zero-token pre-screen.** Text, PCM16, and frame digest checks run in-process before any model call.
- **Licence split.** Linkable Punctim code is `LGPL-3.0-only`. The Fluxer sidecar talks over the network. `exsc` is a GPL compiler invoked at build time and never linked.
- **Human in the loop.** Moderation actions stay `pending` until an operator approves or dismisses them in the TUI (Ctrl+A / Ctrl+D), unless enforcement is explicitly enabled.
- **Honest limits.** Pre-1.0. Unreal sources were not compiled in the binding PR environment (no UE5 toolchain). Godot runtime load needs a Godot editor. Cloud SaaS comparison is architectural, not a measured latency table. DCF has no confidentiality on the wire ([`DCF_SECURITY_EXPOSURE.md`](DCF_SECURITY_EXPOSURE.md)).

## GitHub Release notes (template)

```markdown
## Punctim 0.1.0 — libpunctim, engine bindings, Fluxer sidecar

Pre-1.0. Deterministic 17-byte DeModFrame wire plus a local moderation toolset.

### Artifacts
- `libpunctim-0.1.0-<arch>.tar.gz` — headers, `libpunctim.a`, `libpunctim.so`, `punctim.pc`, LICENSE
- `punctim-unity-0.1.0.tgz` — Unity Package Manager package
- `punctim-godot-0.1.0.tar.gz` — Godot 4.x GDExtension, `.so`, example
- `punctim-unreal-0.1.0.tar.gz` — Unreal 5.x plugin and headers
- `SHA256SUMS`

Verify: `sha256sum -c SHA256SUMS`

### What ships
- `libpunctim` C11: text pre-screen, PCM16 VAD/clipping/mic-spam, DeModFrame/SuperPack digest, policy presets (`family-safe`, `game-server`, `chat-community`)
- Optional Opus helper (`punctim_opus_*`) when libopus is present
- Unity / Godot / Unreal bindings on the same ABI
- `dcf-agent` CLI + TUI, StreamDB watch store
- Fluxer sidecar: Gateway chat + LiveKit tap, advisory by default
- Three-stage moderation: zero-token pre-screen → local FOSS/Shieldstral → Grok/xAI escalation

### Install
    make -C libpunctim install PREFIX=/usr/local
    pip install ".[all]"
    dcf-agent tui
    scripts/package-release.sh

### Licence
Punctim library and sidecar: LGPL-3.0-only.
Fluxer (separate product): AGPL-3.0, network peer only.

### Known limits
- Pre-1.0
- Unreal plugin is source; compile with your UE5 toolchain
- Godot editor required to load the GDExtension at runtime
- LiveKit Python SDK tap is best-effort; tests use the mock transport
- No wire encryption (export-control posture)
```

Attach the files from `scripts/package-release.sh`.

## Show HN

**Title:** Show HN: Punctim – 17-byte deterministic game wire and local moderation toolset

**Body:**

Punctim is a pre-1.0 FOSS project from DeMoD LLC. The certified invariant is a 17-byte `DeModFrame` (plus an optional 32-byte SuperPack of two frames). The Exsecutor codec is checked 246/246 against the same golden vectors as the other language bindings.

What we added around that wire:

- `libpunctim`, a C11 library for lobby text, post-decoder PCM16 taps, and frame digest. It does not open sockets and does not call an LLM.
- Drop-in Unity, Godot 4, and Unreal 5 bindings.
- A Fluxer sidecar (`dcf-agent fluxer`) for Discord-compatible chat and LiveKit voice/screen-share. Punctim is LGPL-3.0-only; Fluxer is AGPL-3.0; the sidecar is a network client.
- Three-stage moderation: deterministic pre-screen (zero tokens), optional local OpenAI-compatible triage (Ollama / Shieldstral), then Grok/xAI escalation. StreamDB stores `pending` flags for a Textual TUI.

Defaults: advisory mode, no raw audio/frame persistence, no Fluxer code linked into Punctim.

Repo: https://github.com/ALH477/Punctim

Happy to answer questions about the ABI lock, the licence boundary, or what is *not* certified yet (this is still 0.x).

## X / Twitter thread

1/ Punctim is a 17-byte deterministic game/chat wire plus a local moderation toolset. Pre-1.0, LGPL-3.0-only. https://github.com/ALH477/Punctim

2/ The invariant is the DeModFrame. SuperPack packs two frames into 32 bytes. The Exsecutor codec certifies 246/246 against the same golden vectors as the other bindings.

3/ libpunctim is C11: lobby text pre-screen, post-decoder PCM16 VAD/clip/mic-spam, frame digest. No sockets. No tokens. `pkg-config --libs punctim`.

4/ Unity UPM, Godot 4 GDExtension, Unreal 5 subsystem — same ABI. Release bundles: `scripts/package-release.sh`.

5/ Fluxer hosts: `dcf-agent fluxer` taps Gateway chat and LiveKit. Sidecar only. Punctim never links AGPL Fluxer.

6/ Moderation stages: zero-token pre-screen → local FOSS/Shieldstral → Grok/xAI. StreamDB + TUI for human review. Raw audio/frames stay off disk unless you opt in.

7/ Compose file for the sidecar + Ollama triage: `deploy/docker-compose.moderation.yml`. Bring your own Fluxer instance. Docs: Documentation/LAUNCH_KIT.md

## Reddit — r/gamedev

**Title:** Open-source lobby moderation you can link into Unity/Godot/Unreal (Punctim, pre-1.0)

**Body:**

I work on Punctim. It's a deterministic 17-byte wire plus a C11 library (`libpunctim`) for lobby chat, voice taps after the engine has already decoded audio, and DeModFrame digest checks.

The library does not call a cloud API. Pre-screen is local and spends zero LLM tokens. If you want a model in the loop, that is a later stage (local Ollama/Shieldstral, then optional Grok/xAI).

Bindings: Unity UPM, Godot 4 GDExtension, Unreal 5 plugin. Same C ABI. LGPL-3.0-only, so you can link it; changes to Punctim itself stay LGPL.

Honest status: pre-1.0. Godot runtime needs the editor. Unreal you compile with your own UE5 install. No published latency numbers.

https://github.com/ALH477/Punctim
Docs: Documentation/ENGINE_BINDINGS.md

Feedback on the ABI and the Unity/Godot drop-in path is welcome.

## Reddit — r/godot

**Title:** Punctim GDExtension: local lobby chat + voice-tap moderation for Godot 4 (pre-1.0)

**Body:**

Punctim now ships a Godot 4.x GDExtension (`PunctimModerator`) over `libpunctim`.

- `ingest_text`, `ingest_pcm16`, `ingest_frame`
- signals `verdict_emitted` and `audio_flagged`
- policies: family-safe, game-server, chat-community
- C wrapper against the vendored Godot 4.4 `gdextension_interface.h` (MIT header; Punctim code is LGPL-3.0-only)

Build:

    make -C libpunctim
    make -C libpunctim/bindings/godot

Release tarball (`punctim-godot-<ver>.tar.gz`) lays out `addons/punctim/` plus `libpunctim.so`.

The extension was compiled in CI-style Linux builds. Loading it inside the Godot editor still needs a Godot 4.x install on your machine.

Example: `libpunctim/bindings/godot/examples/lobby_moderator.gd`

https://github.com/ALH477/Punctim

## Reddit — r/selfhosted

**Title:** Self-hosted Fluxer moderation sidecar: local pre-screen, optional Ollama/Shieldstral, StreamDB audit (Punctim)

**Body:**

Punctim's Fluxer integration is a sidecar, not a Fluxer fork. Fluxer stays AGPL-3.0. Punctim stays LGPL-3.0-only. The sidecar talks Gateway + REST + LiveKit.

Pipeline:

1. Deterministic pre-screen (no tokens)
2. Local OpenAI-compatible triage (Ollama in the compose file; Shieldstral if you host it)
3. Grok/xAI only on escalation
4. StreamDB `pending` records; review in `dcf-agent tui`

Privacy defaults: raw audio/frames are not stored unless you set `PUNCTIM_PERSIST_AUDIO=1` or `PUNCTIM_PERSIST_FRAMES=1`. Enforcement (delete/timeout/kick/ban) is off until `FLUXER_ENFORCE=1`.

    cp deploy/.env.example deploy/.env
    docker compose -f deploy/docker-compose.moderation.yml --env-file deploy/.env up --build

You still run Fluxer yourself. Mock mode works offline:

    dcf-agent fluxer --mock --policy family-safe --text "hello" --peer 00a1

Pre-1.0. E2EE voice/stream grants skip media inspection (`e2ee_skip`).

https://github.com/ALH477/Punctim
