# libpunctim and the Fluxer sidecar

`libpunctim` is the C11 library game engines link for DeModFrame digest,
text-chat pre-screen, and post-decoder voice taps. The Fluxer integration is
a **standalone sidecar**: Punctim stays `LGPL-3.0-only`; Fluxer stays
`AGPL-3.0`. The sidecar talks to Fluxer over its Discord-compatible HTTP API,
Gateway WebSocket, and LiveKit SFU. No Fluxer source is vendored or linked.

## Build `libpunctim`

```sh
make -C libpunctim          # libpunctim.a + libpunctim.so
make -C libpunctim test     # -Wall -Wextra -Werror
make -C libpunctim example  # game_lobby_demo
make -C libpunctim install PREFIX=/usr/local   # headers, .a, .so, punctim.pc
```

When `exsc` is on `PATH` (or `$EXSC`), the Makefile compiles the certified
Exsecutor unit

```
exsecutor/demodframe.exsc
exsecutor/codex.exsc
exsecutor/superpack.exsc
exsecutor/digest.exsc
```

with `exsc aedifica --hospes x86_64-linux --emitte c` and links a minimal
`exsrt_abortus` shim. Compiler output is unencumbered (Exsecutor Exception A);
`exsc` itself is never linked. Without `exsc` the same public ABI builds
against a C11 fallback codec so a plain checkout still produces
`libpunctim.a` and `libpunctim.so`. `punctim_codec_backend()` reports
`"exsecutor"` or `"c11-fallback"`.

Root `Makefile` target: `make libpunctim`. Nix: `nix build .#libpunctim`.

## C ABI (game engines)

Public header: `libpunctim/include/punctim.h`. C++ engines include it inside
`extern "C"`. Unreal, Unity (P/Invoke), and Godot (GDNative / C FFI) all
consume the same C ABI.

```c
#include "punctim.h"

punctim_ctx_t *ctx = punctim_ctx_create(PUNCTIM_POLICY_FAMILY_SAFE);
punctim_set_verdict_cb(ctx, on_verdict, NULL);
punctim_set_event_cb(ctx, on_event, NULL);

uint8_t frame[17], pack[32], a[17], b[17];
uint8_t payload[4] = {1, 2, 3, 4};
punctim_frame_encode(0, 1, 0x00a1, 0xFFFF, payload, 0, frame);
punctim_ingest_unit(ctx, frame, 17, NULL);
punctim_superpack_encode(frame, frame, pack); /* second frame must be valid */
punctim_ingest_text(ctx, "00a1", chat_line, NULL);

int16_t pcm[160]; /* post-Opus decode, 16-bit mono */
punctim_ingest_pcm16(ctx, "00a1", pcm, 160, NULL, NULL);
punctim_ctx_destroy(ctx);
```

Policy presets: `PUNCTIM_POLICY_FAMILY_SAFE`, `PUNCTIM_POLICY_GAME_SERVER`,
`PUNCTIM_POLICY_CHAT_COMMUNITY`. Verdicts carry `severity`, `category`,
`recommended_action`, and `auto_escalate`. `family-safe` auto-escalates
child-safety cues.

### Engine notes

| Engine | How to link |
| --- | --- |
| C / C++ | `#include <punctim.h>`, link `libpunctim.a` or `-lpunctim -lm` |
| Unreal | `libpunctim/bindings/unreal/` plugin (`UPunctimSubsystem`) |
| Unity | `libpunctim/bindings/unity/` UPM package (`PunctimClient`) |
| Godot | `libpunctim/bindings/godot/` GDExtension (`PunctimModerator`) |

Build steps, ABI sizes, and the optional `libopus` helper:
[`ENGINE_BINDINGS.md`](ENGINE_BINDINGS.md).

The library never opens a socket and never stores raw PCM.

## Python bridge

`langgraph_agents/libpunctim_bridge.py` loads `libpunctim.so` via `ctypes`
(`$LIBPUNCTIM_SO` or `libpunctim/libpunctim.so`). If the `.so` is absent,
screening falls back to the pure-Python pre-screen in `moderation.py` and
`audio_pipeline.py`.

## Fluxer sidecar

Fluxer ([fluxer.com](https://fluxer.com), [docs.fluxer.com](https://docs.fluxer.com))
is a FOSS Discord-compatible chat app with LiveKit voice, camera, and
screen-share. Configure the sidecar with environment variables only:

| Variable | Role |
| --- | --- |
| `FLUXER_API_BASE` | Instance API origin; REST paths are `/v1/...` |
| `FLUXER_GATEWAY_URL` | Gateway WebSocket URL (or discover via `GET /v1/gateway/bot`) |
| `FLUXER_BOT_TOKEN` | Bot token; sent as `Authorization: Bot <token>` |
| `LIVEKIT_URL` / `LIVEKIT_TOKEN` / `LIVEKIT_ROOM` | LiveKit SFU tap |
| `PUNCTIM_TRIAGE_BACKEND` / `PUNCTIM_ESCALATE_BACKEND` | Local FOSS triage vs Grok/xAI escalation |
| `PUNCTIM_STT` | `whisper.cpp`, `faster-whisper`, or OpenAI-compat STT |
| `FLUXER_ENFORCE` | `1` to opt into warn/timeout/delete/kick/ban hooks |

Default mode is human-in-the-loop advisory. Flags land in StreamDB as
`pending` and show up in `dcf-agent tui` (same watch store as
`dcf-agent watch`).

```sh
export FLUXER_API_BASE=https://fluxer.example
export FLUXER_GATEWAY_URL=wss://gateway.fluxer.example
export FLUXER_BOT_TOKEN=...          # never commit this
dcf-agent fluxer --policy family-safe --db punctim-watch.streamdb
dcf-agent tui                        # watch the same StreamDB
```

Offline dry run:

```sh
dcf-agent fluxer --mock --policy family-safe --text "hello" --peer 00a1
```

### Chat path

1. Gateway `MESSAGE_CREATE`
2. Deterministic pre-screen (`libpunctim` when built, else Python)
3. Local FOSS triage (`PUNCTIM_TRIAGE_BACKEND`)
4. Escalation (`PUNCTIM_ESCALATE_BACKEND`, default Grok) for high/critical
   and every `family-safe` child-safety flag
5. StreamDB audit (`pending`)

Optional enforcement (off by default):

| Action | Fluxer REST |
| --- | --- |
| delete / quarantine | `DELETE /v1/channels/{channel_id}/messages/{message_id}` |
| timeout / mute | `PATCH /v1/guilds/{guild_id}/members/{user_id}` with `communication_disabled_until` |
| kick | `DELETE /v1/guilds/{guild_id}/members/{user_id}` |
| ban | `PUT /v1/guilds/{guild_id}/bans/{user_id}` |

### LiveKit voice and streaming

Fluxer voice rooms are LiveKit SFUs. Guild rooms are named
`guild_{guild_id}_channel_{channel_id}`. The tap:

- Accepts post-decoder per-participant PCM16 (the LiveKit SDK decodes Opus)
- Runs VAD, clipping, and mic-spam detection
- Optionally transcribes voiced windows and feeds the same text pre-screen
- Tracks camera and screen-share publish/unpublish
- Flags stream churn / raid bursts
- Samples video / screen-share frames on a configurable interval
  (`PUNCTIM_FRAME_SAMPLE_INTERVAL`, default 5 seconds per publisher)
- Sends sampled frames to Shieldstral multimodal triage
- Logs metadata only (peer, source, sha256, byte length) unless
  `PUNCTIM_PERSIST_FRAMES=1`

Tests use `MockLiveKitTransport`. A live deployment can install the
`livekit` Python SDK.

### Shieldstral local triage

[Shieldstral](https://huggingface.co/mistralai/Shieldstral-1.0-3B)
(`mistralai/Shieldstral-1.0-3B`, Apache-2.0) is a 3B multimodal safety
classifier on Ministral-3-3B-Base-2512 with a Pixtral vision encoder. It
answers one yes/no policy question per call. Serve it locally; Punctim
never requires a hosted API key.

```sh
# vLLM (default Punctim endpoint)
vllm serve mistralai/Shieldstral-1.0-3B --max-model-len 32768

# or llama.cpp (needs the mmproj file for image moderation)
llama-server -m Shieldstral-1.0-3B-BF16.gguf \
    --mmproj mmproj-Shieldstral-1.0-3b-BF16.gguf \
    -c 32768 --host 127.0.0.1 --port 8000

export SHIELDSTRAL_BASE_URL=http://127.0.0.1:8000/v1
export SHIELDSTRAL_MODEL=mistralai/Shieldstral-1.0-3B
export PUNCTIM_TRIAGE_BACKEND=shieldstral
export PUNCTIM_ESCALATE_BACKEND=grok
dcf-agent fluxer --policy family-safe --db punctim-watch.streamdb
```

Ollama can expose the same OpenAI-compatible `/v1` surface; point
`SHIELDSTRAL_BASE_URL` at it. Text-only payloads send the Shieldstral
`<Instruct>` / `<Query>` / `<Document>` template. Image payloads use the
`[text, image_url, text]` sandwich with a JPEG or PNG data-URI.

A `yes` answer means the content is unsafe for `Is this content unsafe?`.
On `family-safe`, any `yes`, uncertain score, or parse error escalates to
`PUNCTIM_ESCALATE_BACKEND` (`grok` / `xai`) and writes a StreamDB
`shieldstral_alert`. Raw frames are discarded after hashing unless
`PUNCTIM_PERSIST_FRAMES=1`.

### E2EE caveat

Fluxer documents that today's `e2ee_key` is a **server-issued** room key,
not end-to-end encryption, and that **end-to-end encrypted calls are planned
with the new voice and video system**. When a grant carries `e2ee_key`, or
when the upcoming E2EE voice/stream beta is on, a sidecar **cannot** read
PCM or video frames. The tap records `e2ee_skip` and does not inspect media.
Text-chat moderation is unaffected.

## Licence boundary

| Component | Licence | How it is used |
| --- | --- | --- |
| `libpunctim`, sidecar Python | `LGPL-3.0-only` | Linked / imported by Punctim hosts |
| `exsc` | `GPL-3.0-or-later` | Separate process at build time only |
| Fluxer server / apps | `AGPL-3.0` | Network peer; never linked or vendored |
| LiveKit SDK | Apache-2.0 (typical) | Optional runtime dependency of the sidecar |
