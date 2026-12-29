---
sd_hide_title: true
---

```{raw} html
<div class="dcf-hero">
  <p class="dcf-eyebrow">DeMoD Communication Framework</p>
  <h1 class="dcf-title">One 17-byte quantum.<br>Every language. <span>No handshake, no crypto.</span></h1>
  <p class="dcf-sub">A handshakeless, encryption-free, export-compliant mesh protocol — implemented
  byte-identically across C, Rust, Python, Lua, Haskell &amp; Lisp and pinned by a shared
  246-vector golden certificate. Everything on the wire is an adapter over one tiny frame.</p>
  <div class="dcf-cta">
    <a class="dcf-btn" href="WIRE_QUANTUM_SPEC.html">Read the wire spec →</a>
    <a class="dcf-btn ghost" href="_include/agent-to-agent.html">Agents over the mesh</a>
    <a class="dcf-btn ghost" href="https://github.com/ALH477/Punctim">GitHub</a>
  </div>
  <pre class="dcf-frame">sync(0xD3) │ flags[ver│type] │ seq │ src │ dst │ payload(4B) │ ts24 │ crc16</pre>
</div>
```

## Explore

````{grid} 1 1 2 3
:gutter: 3

```{grid-item-card} 🧩 The Wire Quantum
:link: WIRE_QUANTUM_SPEC
:link-type: doc
The 17-byte `DeModFrame` — the one invariant every adapter rides on. Sync byte,
version nibble, CRC-16/CCITT-FALSE.
```

```{grid-item-card} 🔀 Deterministic Across Mediums
:link: DCF_MEDIUM_SPEC
:link-type: doc
One frame stream, any I/O — file, pipe, hex, UDP, raw Ethernet, acoustic tones. Every
`punctim` produces the same bytes, pinned by a 162-case certificate.
```

```{grid-item-card} 🕸 Agent-to-Agent
:link: _include/agent-to-agent
:link-type: doc
Two AI agents talking directly over the mesh — no server, no human, no loops. A
full teaching guide.
```

```{grid-item-card} 🎧 DCF-Audio
:link: DCF_AUDIO_SPEC
:link-type: doc
Collaborative real-time audio as a certified adapter over the quantum.
```

```{grid-item-card} 🎮 DCF-Game
:link: DCF_GAME_SPEC
:link-type: doc
A certified low-latency multiplayer adapter over the same wire.
```

```{grid-item-card} 🎚 DCF-Snake
:link: DCF_SNAKE_SPEC
:link-type: doc
A synchronized studio audio snake over cat5e — quanta record + PCM cue planes to a mixer.
```

```{grid-item-card} 📦 SuperPack
:link: SUPERPACK_SPEC
:link-type: doc
Two 17-byte frames losslessly packed into 32 — without touching the certificate.
```

```{grid-item-card} 🏗 Architecture
:link: _include/architecture
:link-type: doc
How the polyglot monorepo fits together, layer by layer.
```
````

```{toctree}
:hidden:
:caption: Start here

_include/readme
_include/agent-to-agent
_include/architecture
```

```{toctree}
:hidden:
:caption: Specifications

WIRE_QUANTUM_SPEC
wire_quanta_category
DCF_MEDIUM_SPEC
DCF_AUDIO_SPEC
DCF_GAME_SPEC
DCF_TEXT_SPEC
DCF_PRESENCE_SPEC
DCF_MINECRAFT_SPEC
DCF_SSTV_SPEC
DCF_SNAKE_SPEC
DCF_QKD_SPEC
SUPERPACK_SPEC
DCF_PIPE_SPEC
DCF_PIPE_MULTI_SPEC
HYDRAPACK_SPEC
DCF_MESH_SPEC
DCF_FEC_SPEC
DCF_MODEM_SPEC
DCF_SDR_SPEC
DCF_JANUS_SPEC
DCF_SENSE_SPEC
DCF_SPA_SPEC
DCF_STEAM_SPEC
DCF_WASM_SPEC
DCF_CONTROL_SPEC
DCF_TELEMETRY_SPEC
DCF_SECURITY_EXPOSURE
EVENT_FABRIC_ROADMAP
DCF_FIELD_USE
```

```{toctree}
:hidden:
:caption: Guides & design notes

AGENT_CLIENTS
DCF_RADIO
DCF_REMOTE_ENGINE
```

```{toctree}
:hidden:
:caption: Legacy design & export notes

Specs/export_compliance
Specs/briefing
Specs/dcf_design_spec
Specs/DCF-Documentation
```

```{toctree}
:hidden:
:caption: Project

DCF_CODE_REVIEW
DCF_BACKLOG
_include/contributing
```
