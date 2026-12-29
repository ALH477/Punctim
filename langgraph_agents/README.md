# LangGraph Multi-Agent System

LLM-powered agents that communicate over the Punctim DCF mesh in realtime using the Model Context Protocol (MCP).

![License: LGPL v3](https://img.shields.io/badge/License-LGPLv3-blue.svg)
![Encryption-free](https://img.shields.io/badge/Encryption-EAR%2FITAR%20compliant-green)

## Overview

Agents are built as LangGraph state graphs (receive → route → process → respond) with pluggable LLM backends, MCP tool wrappers, a universal HTTP API server, and an MCP server. The system includes a Rich-powered CLI and Textual TUI with a Sierpinski triangle greeting banner.

## Export control

**Encryption-free** for export control purposes. Agents communicate over the same plaintext DCF transport — there is no separate encrypted channel. This keeps the system within EAR/ITAR export compliance boundaries. Any security layer is external to this package and connected through IPC barriers.

## Architecture

```
mesh_recv → receive → route → process (LLM backend) → respond → mesh_send
                                                      ↑
                                         coordinator routes by prefix:
                                         echo:       → echo specialist
                                         summarize:  → summarizer specialist
                                         (default)   → echo
```

- **State graph**: LangGraph `StateGraph` with `AgentState` (messages, channel, sender, routing_decision, response, metadata).
- **LLM backends**: `echo` (test), local FOSS (`ollama`, `llamacpp`, `vllm`, `openai-compat`, `shieldstral`), hosted (`grok` subscription, `xai`, `openai`, `anthropic`, `openrouter`), `glm5p2`.
- **Two-tier watch**: `PUNCTIM_TRIAGE_BACKEND` (default `echo`) for routine digest questions; `PUNCTIM_ESCALATE_BACKEND` (default `grok`) for complex moderation. TUI: Ctrl+B cycles provider/model, Ctrl+E escalates the next turn.
- **Watch officer**: inspects DeMoDFrames, records events and chat in StreamDB, and answers operator questions. CLI: `dcf-agent watch`. TUI: `dcf-agent tui`.
- **Frame digest**: `langgraph_agents/digest.py` and `exsecutor/digest.exsc` classify frames/SuperPacks, track per-peer duplicates/gaps/bursts, and feed the LLM a compact summary instead of raw bytes. Thresholds: `PUNCTIM_DIGEST_BURST`, `PUNCTIM_DIGEST_GAP`.
- **Moderation presets**: `--policy family-safe|game-server|chat-community` or `--policy-file`. A zero-token pre-screen scores wire, audio, and text cues. `family-safe` auto-escalates child-safety and high/critical flags. Actions stay advisory (`pending`) until an operator approves or dismisses them in the TUI (Ctrl+A / Ctrl+D). Ctrl+P cycles policy.
- **Audio pipeline**: DeMoDFrame payload grabber, WAV/FIFO/host capture, VAD gating, clipping and mic-spam detection, optional STT (`PUNCTIM_STT=http|whisper.cpp`). Raw audio is not stored unless `PUNCTIM_PERSIST_AUDIO=1`.
- **Universal backend**: `UniversalBackend` class — one interface for any OpenAI-compatible API. Provider presets include Grok subscription, xAI API key, Fireworks, OpenAI, Anthropic, Ollama, DeepSeek, OpenRouter.
- **MCP tools**: `MeshSendTool`, `MeshRecvTool`, `MeshStatusTool` — LangChain tool wrappers that call the MCP server over HTTP.
- **Streaming bridge**: chunks LLM responses to fit DCF-Text's per-message cap with UTF-8 boundary safety (never splits mid-character).
- **Coordinator graph**: prefix-based routing to specialist subgraphs. Add new specialists by registering a process function.

## Install

```bash
# From the repository root (includes the Fluxer sidecar package):
pip install ".[tui]"
pip install ".[fluxer,livekit]"
pip install ".[all]"
dcf-agent --help

# Agent CLI only:
pip install "./langgraph_agents[tui]"
```

Watch, TUI, and Fluxer StreamDB paths expect a source checkout or
`PUNCTIM_ROOT` pointing at one (`python/MCP`, `lisp/streamdb`).

## CLI

```bash
# List configured agents
dcf-agent agents --config agents.jsonc

# List available LLM backends
dcf-agent backends

# One-shot: send a message, get response
dcf-agent chat --backend echo "hello mesh"
dcf-agent chat --graph coordinator "echo: test routing"

# Start the mesh poll loop (long-lived)
dcf-agent run --config agents.jsonc

# Query mesh endpoint status
dcf-agent status --mesh-url http://127.0.0.1:8765

# Start the HTTP API server
dcf-agent serve --host 0.0.0.0 --port 8000

# Start the MCP server (stdio)
dcf-agent mcp

# Watch frames and pre-screen chat under a moderation preset
dcf-agent watch --hex "$FRAMES" --policy game-server
dcf-agent watch --policy family-safe --text "hello" --peer 00a1
dcf-agent watch --policy game-server --audio-wav clip.wav --peer 0003

# Fluxer sidecar (chat + LiveKit voice/streaming). Secrets from the environment.
dcf-agent fluxer --policy family-safe --db punctim-watch.streamdb
dcf-agent fluxer --mock --policy family-safe --text "hello" --peer 00a1
```

Every CLI command prints a Sierpinski triangle greeting banner.

## TUI

```bash
dcf-agent tui --config agents.jsonc
```

Interactive Textual-based TUI with:
- Agent config sidebar (left)
- Message log (main panel, scrolling)
- Input bar — type a message, press Enter to process
- `Ctrl+B` — cycle LLM backend
- `Ctrl+E` — escalate the next turn
- `Ctrl+P` — cycle moderation policy (`family-safe` / `game-server` / `chat-community`)
- `Ctrl+A` — approve the latest pending moderation alert
- `Ctrl+D` — dismiss the latest pending moderation alert
- `Ctrl+G` — cycle graph type (base / coordinator)
- `Ctrl+S` — query mesh status
- `Ctrl+T` — toggle Sierpinski triangle display
- `Ctrl+C` — quit

The status bar shows the active backend, moderation policy, audio/STT status, and pending alert count.

## HTTP API server

```bash
dcf-agent serve --port 8000
```

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| GET | `/agents` | List configured agents |
| GET | `/backends` | List LLM backends + providers |
| GET | `/providers` | List provider presets |
| POST | `/chat` | One-shot chat (JSON body) |
| POST | `/chat/stream` | SSE chunked response |
| POST | `/mesh/send` | Proxy mesh_send |
| POST | `/mesh/recv` | Proxy mesh_recv |
| GET | `/mesh/status` | Proxy mesh_status |
| WS | `/ws` | WebSocket chat |

## MCP server

```bash
dcf-agent mcp
```

Exposes 7 MCP tools over stdio for any MCP client (Hermes, Claude, etc.):

| Tool | Description |
|------|-------------|
| `agent_chat` | Send message to agent, get response |
| `agent_list` | List configured agents |
| `backend_list` | List LLM backends + providers |
| `provider_list` | List provider presets |
| `mesh_send` | Send text onto DCF mesh |
| `mesh_recv` | Receive messages from DCF mesh |
| `mesh_status` | Query mesh endpoint status |

## Universal LLM backends

| Backend | Provider | Model |
|---------|----------|-------|
| `echo` | (local) | Mirrors input — for testing |
| `grok` | Grok subscription (`cli-chat-proxy.grok.com`) | grok-4 |
| `xai` | xAI developer API (`api.x.ai`) | grok-4 |
| `glm5p2` | Fireworks | accounts/fireworks/models/glm-5p2 |

### Provider presets

| Provider | Default model | API key env |
|----------|---------------|-------------|
| `fireworks` | glm-5p2 | `FIREWORKS_API_KEY` |
| `openai` | gpt-4o | `OPENAI_API_KEY` |
| `anthropic` | claude-sonnet-4 | `ANTHROPIC_API_KEY` |
| `grok` | grok-4 | `GROK_ACCESS_TOKEN` or `~/.grok/auth.json` (`grok login`) |
| `xai` | grok-4 | `XAI_API_KEY` |
| `ollama` | llama3 | (none — local; `OLLAMA_BASE_URL`, `OLLAMA_MODEL`) |
| `llamacpp` | local | optional `LLAMACPP_API_KEY`; `LLAMACPP_BASE_URL` default `http://127.0.0.1:8080/v1` |
| `vllm` | local | optional `VLLM_API_KEY`; `VLLM_BASE_URL` default `http://127.0.0.1:8000/v1` |
| `openai-compat` | local | `OPENAI_COMPAT_BASE_URL` required; key optional |
| `shieldstral` | mistralai/Shieldstral-1.0-3B | (none — local; `SHIELDSTRAL_BASE_URL` default `http://127.0.0.1:8000/v1`, `SHIELDSTRAL_MODEL`) |
| `deepseek` | deepseek-chat | `DEEPSEEK_API_KEY` |
| `openrouter` | openai/gpt-4o | `OPENROUTER_API_KEY` |

Local FOSS servers need no API key. A Grok subscription bearer is never attached to those hosts.

Register custom providers at runtime via `agents.jsonc`:

```jsonc
"providers": [
  {"name": "my-backend", "provider": "fireworks", "model": "accounts/fireworks/models/glm-5p2"},
  {"name": "local-llama", "provider": "ollama", "model": "llama3"}
]
```

## Nix integration

```bash
# Run the CLI, TUI, API server, or MCP server directly
nix run .#agent -- backends
nix run .#agent-tui
nix run .#agent-serve
nix run .#agent-mcp

# Dev shell with everything on PATH
nix develop .#agents
dcf-agent backends
dcf-agent tui
dcf-agent serve
dcf-agent mcp

# Docker
docker run -p 8000:8000 alh477/dcf-agent
```

## Configuration (`agents.jsonc`)

```jsonc
{
  "agents": [
    {
      "name": "echo-agent",
      "graph": "base",
      "llm_backend": "echo",
      "channel": "echo",
      "mesh_url": "http://127.0.0.1:8765"
    },
    {
      "name": "glm5p2-agent",
      "graph": "coordinator",
      "llm_backend": "glm5p2",
      "channel": "glm",
      "mesh_url": "http://127.0.0.1:8765"
    }
  ],
  "providers": [
    {"name": "fireworks-glm5p2", "provider": "fireworks", "model": "accounts/fireworks/models/glm-5p2"},
    {"name": "ollama-local", "provider": "ollama", "model": "llama3"}
  ]
}
```

## Lisp DSL integration

The Lisp SDK (`lisp/src/punctim.lisp`) has native agent functions that call the API server over HTTP. No external HTTP library needed — the implementation uses usocket + flexi-streams (already in the dependency closure).

```lisp
(dcf-agent-health)                         ;; check API server
(dcf-agent-backends)                       ;; list LLM backends
(dcf-agent-providers)                      ;; list provider presets
(dcf-agent-chat "hello" :backend "echo")   ;; one-shot chat
(dcf-agent-chat "echo: test" :graph "coordinator")
(dcf-agent-chat "hello" :backend "glm5p2") ;; GLM-5p2 via Fireworks
(dcf-agent-set-url "http://192.168.1.50:8000")  ;; point at remote API
```

CLI subcommands:
```bash
punctim agent-health
punctim agent-backends
punctim agent-providers
punctim agent-chat "hello"
```

## Use cases

- **Disconnected/edge deployments**: agents communicate over UDP, acoustic, SDR, or any DCF transport — no internet required.
- **Multi-agent coordination**: a coordinator routes messages to specialists. Add translators, analysts, coders — they plug into the graph.
- **Pluggable LLM backends**: echo for testing, Grok via xAI, GLM-5p2 via Fireworks. Any OpenAI-compatible endpoint works.
- **Realtime mesh integration**: agents poll the mesh via MCP, process through a LangGraph state machine, and respond back. The streaming bridge chunks responses to fit DCF-Text's frame limit.
- **Export-compliant**: encryption-free by design. Safe for EAR/ITAR-regulated environments where cryptographic layers are restricted.

## Tests

```bash
cd langgraph_agents && pytest -v    # 60 tests
```

CI: the `langgraph-agents` job in `.github/workflows/ci.yml` runs the full test suite on Python 3.13 for every push/PR to `main`.

## Docker

```bash
docker run -p 8000:8000 alh477/dcf-agent              # HTTP API server
docker run -it alh477/dcf-agent tui                    # interactive TUI
docker run alh477/dcf-agent backends                   # list LLM backends
docker run alh477/dcf-agent chat "hello" --backend echo
docker run -i alh477/dcf-agent mcp                     # MCP server (stdio)
```

See [`DOCKERHUB.md`](DOCKERHUB.md) for the full DockerHub README.
