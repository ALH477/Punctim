# Engine bindings for `libpunctim`

Drop-in wrappers for Unity, Godot 4.x, and Unreal Engine 5.x sit on the same
C ABI as [`LIBPUNCTIM_AND_FLUXER.md`](LIBPUNCTIM_AND_FLUXER.md). Every binding
is `LGPL-3.0-only`. The library still never opens a socket and never stores
raw PCM.

Public headers:

- `libpunctim/include/punctim.h` — context, frames, text, PCM16
- `libpunctim/include/punctim_opus.h` — optional Opus → PCM16 helper

## Build the native library

```sh
make -C libpunctim          # libpunctim.a + libpunctim.so
make -C libpunctim test     # ABI lock + core + Opus helper (and the stub)
```

`pkg-config opus` turns on `PUNCTIM_WITH_OPUS`. Without libopus the helper
still links: `punctim_opus_create` returns `NULL` and
`punctim_opus_ingest_packet` returns `PUNCTIM_ERR_UNSUPPORTED` (`-2`).
Force either side with `make -C libpunctim OPUS=0` or `OPUS=1`.

## ABI guarantees

`libpunctim/tests/test_abi_layout.c` locks the layouts the wrappers assume.
On the LP64 ABI used by the C#, GDExtension, Unreal, and ctypes bridges:

| Type | Size | Notes |
| --- | --- | --- |
| `punctim_policy_t` and the other public enums | 4 | C `enum` |
| `punctim_verdict_t` | 276 | five `int32`, `peer_id[64]`, `rationale[192]` |
| `punctim_audio_event_t` | 80 | `kind`, `vad`, `rms`, `clip_ratio`, `peer_id[64]` |
| `punctim_frame_t` | 16 | packed fields, `ts_us` at offset 8, payload at 12 |

Constants: `PUNCTIM_FRAME_LEN=17`, `PUNCTIM_SUPER_LEN=32`,
`PUNCTIM_PEER_ID_MAX=64`, `PUNCTIM_RATIONALE_MAX=192`.

Policy switching recreates the native context. There is no
`punctim_ctx_set_policy` in the C ABI; `punctim_ctx_policy` only reads.

Callbacks (`punctim_verdict_cb`, `punctim_event_cb`) run on the ingest
thread. Bindings pin the managed delegate / keep the `UObject` alive for
the life of the context.

## Optional `libopus` helper

```c
#include "punctim_opus.h"

punctim_opus_t *dec = punctim_opus_create(48000, 1);
punctim_opus_ingest_packet(dec, ctx, "00a1", packet, packet_len, &event, &verdict);
punctim_opus_destroy(dec);
```

- Sample rates: 8000 / 12000 / 16000 / 24000 / 48000. Voice defaults to 48 kHz.
- Channels: 1 or 2. Stereo is downmixed to mono before `punctim_ingest_pcm16`.
- Output buffer is 5760 samples (120 ms at 48 kHz), the longest Opus packet.
- `packet == NULL && packet_len == 0` runs 20 ms packet-loss concealment.
- If the engine already decoded the voice packet, skip this helper and call
  `punctim_ingest_pcm16` directly.

## Unity (UPM)

Package root: `libpunctim/bindings/unity/`.

1. Build `libpunctim` and copy the native library into the Unity project:
   - Windows: `punctim.dll` → `Assets/Plugins/x86_64/`
   - Linux: `libpunctim.so` → `Assets/Plugins/x86_64/`
   - macOS: `libpunctim.dylib` → `Assets/Plugins/`
2. Add the folder as a local UPM package (`Packages/manifest.json`):

```json
"com.demod.punctim": { "file": "../../libpunctim/bindings/unity" }
```

3. Use `PunctimClient`:

```csharp
using DeMoD.Punctim;

var client = new PunctimClient(PunctimPolicy.FamilySafe);
client.VerdictEmitted += v => {
    if (v.AutoEscalate != 0) Debug.LogError(v.RationaleString);
};
client.IngestText("00a1", chatLine);
client.IngestPcm16("00a1", pcm16, out var ev, out var verdict);
client.IngestOpusPacket("00a1", opusPacket, out ev, out verdict);
client.IngestFrame(frame17OrSuperPack32);
client.SetPolicy(PunctimPolicy.GameServer);
client.Dispose();
```

`PunctimNative` uses `[DllImport("punctim")]`, `CallingConvention.Cdecl`,
and `[StructLayout(LayoutKind.Sequential)]` structs that match `punctim.h`.
Delegates stay rooted on the client; IL2CPP builds mark the thunks with
`[MonoPInvokeCallback]`. Sample: `Samples~/LobbyModerationExample.cs`.

## Godot 4.x (GDExtension)

Sources: `libpunctim/bindings/godot/`.

```sh
make -C libpunctim
make -C libpunctim/bindings/godot          # C GDExtension
# optional godot-cpp build:
# make -C libpunctim/bindings/godot cpp GODOT_CPP=/path/to/godot-cpp
```

Copy into the Godot project:

```
res://addons/punctim/punctim.gdextension
res://addons/punctim/bin/libpunctim_godot.so
```

Put `libpunctim.so` next to the extension or on the loader path.
`PunctimModerator` is a `RefCounted` with signals `verdict_emitted` and
`audio_flagged`.

```gdscript
var moderator := PunctimModerator.new()
moderator.set_policy(0) # FAMILY_SAFE
moderator.verdict_emitted.connect(_on_verdict)
moderator.audio_flagged.connect(_on_audio)
var verdict := moderator.ingest_text("00a1", chat_line)
moderator.ingest_pcm16("00a1", pcm16_le_bytes) # PackedByteArray of int16 LE
moderator.ingest_frame(frame_or_superpack)
```

See `examples/lobby_moderator.gd`. The C wrapper vendors Godot 4.4
`gdextension_interface.h` (MIT) and assumes the official 64-bit
`float_64` builtin sizes.

## Unreal Engine 5.x

Plugin root: `libpunctim/bindings/unreal/`.

1. `make -C libpunctim`
2. Copy the plugin to `YourProject/Plugins/Punctim/`
3. Optionally stage natives under `Plugins/Punctim/ThirdParty/{include,lib/<Platform>}`
   (`Punctim.Build.cs` otherwise looks two directories up for the in-tree
   `libpunctim` headers and `.so` / `.a`)
4. Enable the plugin and regenerate project files

```cpp
UPunctimSubsystem* Punctim = GetGameInstance()->GetSubsystem<UPunctimSubsystem>();
Punctim->SetPolicy(EPunctimPolicy::FamilySafe);
Punctim->OnVerdict.AddDynamic(this, &ALobbyGameMode::HandleVerdict);
const FPunctimVerdict Verdict = Punctim->IngestText(PeerId, ChatLine);
```

Blueprint: **Get Game Instance → Get Subsystem (Punctim Subsystem)**, bind
`On Verdict` / `On Audio Flagged`, then call `Ingest Text`, `Ingest Pcm16`,
`Ingest Frame`, or `Ingest Opus Packet`. Snippet:
`bindings/unreal/Examples/LobbyModeration.cpp.txt`.

## What each binding exposes

| Binding | High-level type | Text | PCM16 | Opus packet | Frame / SuperPack | Policy |
| --- | --- | --- | --- | --- | --- | --- |
| Unity | `PunctimClient` | `IngestText` | `IngestPcm16` | `IngestOpusPacket` | `IngestFrame` | `SetPolicy` |
| Godot | `PunctimModerator` | `ingest_text` | `ingest_pcm16` | engine decode → PCM | `ingest_frame` | `set_policy` |
| Unreal | `UPunctimSubsystem` | `IngestText` | `IngestPcm16` | `IngestOpusPacket` | `IngestFrame` | `SetPolicy` |
