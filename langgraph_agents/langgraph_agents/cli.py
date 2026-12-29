# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""CLI for the Punctim LangGraph agent system.

Subcommands:
  agents    — list configured agents from agents.jsonc
  backends  — list available LLM backends
  chat      — one-shot: send a message, print the response
  run       — start the mesh poll loop (long-lived)
  status    — query mesh endpoint status via MCP
  tui       — launch the interactive TUI

Usage:
  dcf-agent chat --backend echo "hello mesh"
  dcf-agent run --config agents.jsonc
  dcf-agent status --mesh-url http://127.0.0.1:8765
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path

logger = logging.getLogger("dcf-agent")


# ── helpers ──────────────────────────────────────────────────────────────────

def _try_rich_print():
    """Return rich console if available, else None."""
    try:
        from rich.console import Console
        from rich.table import Table
        from rich.panel import Panel
        from rich.markdown import Markdown
        return Console(), Table, Panel, Markdown
    except ImportError:
        return None, None, None, None


def _sierpinski(depth: int = 4, char: str = "▲") -> str:
    """Generate a Sierpinski triangle as a string.

    depth=1 → 1 triangle, depth=4 → 81 chars wide.
    Uses the classic substitution: each ▲ spawns ▲▲▲, gaps fill with spaces.
    """
    if depth < 1:
        depth = 1
    if depth > 7:
        depth = 7  # cap to avoid terminal explosion

    # Start with a single upward triangle
    triangle = [char]
    for _ in range(depth):
        # Each line: duplicate the current pattern (left + right with gap)
        spaces = " " * len(triangle[0])
        new_triangle = []
        for line in triangle:
            new_triangle.append(line + " " + line)
        for line in triangle:
            new_triangle.append(line + spaces + line)
        triangle = new_triangle

    # Pad each line to center the triangle
    width = len(triangle[-1])
    result = []
    for line in triangle:
        pad = (width - len(line)) // 2
        result.append(" " * pad + line)
    return "\n".join(result)


def _load_config(path: str) -> dict:
    """Load agents.jsonc (strips comments, allows trailing commas)."""
    import re
    raw = Path(path).read_text()
    text = re.sub(r'(?m)^\s*//.*$', '', raw)
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.DOTALL)
    text = re.sub(r',\s*([}\]])', r'\1', text)
    return json.loads(text)


# ── subcommands ──────────────────────────────────────────────────────────────

def cmd_agents(args: argparse.Namespace) -> int:
    """List configured agents from the JSONC config."""
    config = _load_config(args.config)
    agents = config.get("agents", [])

    console, Table, *_ = _try_rich_print()
    if console and Table:
        table = Table(title="Configured Agents")
        table.add_column("Name", style="cyan")
        table.add_column("Graph", style="green")
        table.add_column("Backend", style="yellow")
        table.add_column("Channel", style="magenta")
        table.add_column("Mesh URL", style="dim")
        for a in agents:
            table.add_row(
                a.get("name", "?"),
                a.get("graph", "base"),
                a.get("llm_backend", "echo"),
                a.get("channel", "agent"),
                a.get("mesh_url", "(none)"),
            )
        console.print(table)
    else:
        print(f"{'Name':<20} {'Graph':<14} {'Backend':<10} {'Channel':<10} {'Mesh URL'}")
        print("-" * 70)
        for a in agents:
            print(f"{a.get('name','?'):<20} {a.get('graph','base'):<14} "
                  f"{a.get('llm_backend','echo'):<10} {a.get('channel','agent'):<10} "
                  f"{a.get('mesh_url','(none)')}")

    mesh_srv = config.get("mesh_server")
    if mesh_srv:
        print(f"\nMesh server: {mesh_srv.get('command','?')} {' '.join(mesh_srv.get('args',[]))}")
    return 0


def cmd_backends(args: argparse.Namespace) -> int:
    """List available LLM backends."""
    from langgraph_agents.llm_node import BACKENDS, describe_backend

    console, Table, *_ = _try_rich_print()
    if console and Table:
        table = Table(title="Available LLM Backends")
        table.add_column("Name", style="cyan")
        table.add_column("Provider/model", style="green")
        table.add_column("Function", style="dim")
        for name, fn in sorted(BACKENDS.items()):
            table.add_row(name, describe_backend(name), f"{fn.__module__}.{fn.__name__}")
        console.print(table)
    else:
        print("Available LLM backends:")
        for name, fn in sorted(BACKENDS.items()):
            print(f"  {name:<16} {describe_backend(name):<24} ({fn.__module__}.{fn.__name__})")
    return 0


def cmd_chat(args: argparse.Namespace) -> int:
    """One-shot: send a message through a graph, print the response."""
    from langgraph_agents.agent_graph import build_agent_graph
    from langgraph_agents.coordinator import build_coordinator_graph

    if args.model or args.base_url:
        from langgraph_agents.llm_node import make_provider_backend, register_provider
        register_provider(args.backend, make_provider_backend(
            args.backend, model=args.model, base_url=args.base_url))
    if args.graph == "coordinator":
        graph = build_coordinator_graph()
    else:
        graph = build_agent_graph(llm_backend=args.backend)

    result = graph.invoke({
        "messages": [{"role": "user", "content": args.message}],
        "channel": args.channel,
        "sender": args.sender,
        "routing_decision": "",
        "response": "",
        "metadata": {},
    })

    response = result.get("response", "")
    console, _, Panel, _ = _try_rich_print()
    if console and Panel:
        console.print(Panel(response, title=f"[{args.backend}] Response", border_style="green"))
    else:
        print(response)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Start the mesh poll loop for all configured agents."""
    from langgraph_agents.__main__ import main as run_main
    asyncio.run(run_main(args.config))
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Query mesh endpoint status via MCP."""
    import httpx

    console, _, Panel, _ = _try_rich_print()
    try:
        resp = httpx.post(
            f"{args.mesh_url}/tools/mesh_status",
            json={},
            timeout=5.0,
        )
        resp.raise_for_status()
        data = resp.json().get("result", {})
    except Exception as e:
        msg = f"[red]Mesh status failed:[/red] {e}" if console else f"Mesh status failed: {e}"
        if console:
            console.print(msg)
        else:
            print(msg)
        return 1

    if console and Panel:
        console.print(Panel(
            json.dumps(data, indent=2),
            title=f"Mesh Status — {args.mesh_url}",
            border_style="cyan",
        ))
    else:
        print(json.dumps(data, indent=2))
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    """Inspect frames into StreamDB and optionally ask the watch officer."""
    from langgraph_agents.watch import WatchStore, ask_officer, default_db_path, open_store, watch_bytes

    db = open_store(args.db or default_db_path())
    store = WatchStore(db, thread="ops")
    from langgraph_agents.moderation import (
        audit_record, load_policy, route_backend, screen_audio, screen_digest, screen_text,
    )
    policy = load_policy(args.policy, args.policy_file)
    flags = []
    if args.hex:
        blob = bytes.fromhex(args.hex.replace(" ", ""))
        events = watch_bytes(store, blob)
        print(json.dumps(events, indent=2))
        flags.extend(screen_digest(store.snapshot_for_llm(), policy))
        if args.audio_frames:
            from langgraph_agents.audio_pipeline import (
                AudioFloodDetector, make_transcriber, prescreen_pcm, windows_from_frames,
            )
            flood = AudioFloodDetector()
            audio_events = []
            frames = [blob[i:i + 17] for i in range(0, len(blob) - len(blob) % 17, 17)]
            for src, window in windows_from_frames(frames):
                ev = prescreen_pcm(window, peer_id=f"{src:04x}")
                audio_events.append(ev)
                spam = flood.feed(ev)
                if spam:
                    audio_events.append(spam)
                if ev.get("vad"):
                    text = make_transcriber().transcribe(window)
                    if text:
                        flags.extend(screen_text(text, policy, peer_id=f"{src:04x}"))
            flags.extend(screen_audio(audio_events, policy))
            print(json.dumps(audio_events, indent=2))
    else:
        print(json.dumps(store.events(), indent=2))
    if args.text:
        flags.extend(screen_text(args.text, policy, peer_id=args.peer))
    if args.audio_wav or args.audio_source:
        from langgraph_agents.audio_pipeline import (
            AudioFloodDetector, HostAudioGrabber, make_transcriber, prescreen_pcm,
        )
        if args.audio_wav:
            grab = HostAudioGrabber.from_wav(args.audio_wav)
        elif args.audio_source == "capture":
            grab = HostAudioGrabber.from_capture()
        elif args.audio_source == "-":
            grab = HostAudioGrabber(source="stdin", pcm=sys.stdin.buffer.read())
        else:
            grab = HostAudioGrabber(source="file", path=args.audio_source)
        flood = AudioFloodDetector()
        audio_events = []
        while True:
            window = grab.read_window(3200)
            if not window:
                break
            ev = prescreen_pcm(window, peer_id=args.peer)
            audio_events.append(ev)
            spam = flood.feed(ev)
            if spam:
                audio_events.append(spam)
            if ev.get("vad"):
                text = make_transcriber().transcribe(window)
                if text:
                    flags.extend(screen_text(text, policy, peer_id=args.peer))
        flags.extend(screen_audio(audio_events, policy))
        print(json.dumps(audio_events, indent=2))
    for flag in flags:
        store.audit(audit_record(policy, flag))
    if flags:
        print(json.dumps({"policy": policy["name"], "route": route_backend(flags, policy), "flags": flags}, indent=2))
    if args.ask:
        from langgraph_agents.llm_node import make_provider_backend, watch_backend
        if args.backend and (args.model or args.base_url):
            backend = make_provider_backend(args.backend, model=args.model, base_url=args.base_url)
        else:
            escalate = args.escalate or route_backend(flags, policy) == "escalate"
            backend = watch_backend(escalate=escalate, override=args.backend)
        print(ask_officer(store, args.ask, backend))
    db.close()
    return 0


def cmd_tui(args: argparse.Namespace) -> int:
    """Launch the interactive TUI."""
    from langgraph_agents.tui import AgentTUI
    app = AgentTUI(config_path=args.config, mesh_url=args.mesh_url)
    app.run()
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    """Start the HTTP API server."""
    from langgraph_agents.api_server import run_server
    run_server(host=args.host, port=args.port, config_path=args.config)
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    """Start the MCP server (stdio transport)."""
    import asyncio
    from langgraph_agents.mcp_server import run_stdio
    asyncio.run(run_stdio(config_path=args.config))
    return 0


def cmd_fluxer(args: argparse.Namespace) -> int:
    """Run the Fluxer chat + LiveKit voice/streaming sidecar bridge."""
    from langgraph_agents.repo_paths import punctim_root

    root = punctim_root()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from integrations.fluxer.bridge import run_bridge

    if args.policy:
        os.environ["PUNCTIM_MODERATION_POLICY"] = args.policy
    if args.db:
        os.environ["PUNCTIM_WATCH_DB"] = args.db
    if args.enforce:
        os.environ["FLUXER_ENFORCE"] = "1"
    bridge = run_bridge(
        policy=args.policy,
        db_path=args.db,
        mock=args.mock,
        enforce=args.enforce,
        once=args.once or args.mock,
    )
    print(json.dumps({
        "policy": bridge.policy.get("name"),
        "flags": len(bridge.flags),
        "enforce": bridge.config.enforce,
        "db": args.db or os.environ.get("PUNCTIM_WATCH_DB", "punctim-watch.streamdb"),
        "tui": "dcf-agent tui  # reads the same StreamDB watch store",
    }, indent=2))
    if args.mock and args.text:
        flags = bridge.handle_message({
            "id": "mock-1",
            "channel_id": "c1",
            "guild_id": "g1",
            "content": args.text,
            "author": {"id": args.peer or "00a1", "bot": False},
        })
        print(json.dumps({"mock_flags": flags}, indent=2))
    bridge.close()
    return 0


# ── entry point ──────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dcf-agent",
        description="Punctim LangGraph agent CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # agents
    p = sub.add_parser("agents", help="List configured agents")
    p.add_argument("--config", default="agents.jsonc", help="Path to agents.jsonc")
    p.set_defaults(func=cmd_agents)

    # backends
    p = sub.add_parser("backends", help="List available LLM backends")
    p.set_defaults(func=cmd_backends)

    # chat
    p = sub.add_parser("chat", help="One-shot: send a message, get response")
    p.add_argument("message", help="Message text to send")
    p.add_argument("--backend", default="echo",
                    help="LLM backend (echo, grok, xai, ollama, llamacpp, vllm, openai-compat, openai, anthropic, openrouter, glm5p2)")
    p.add_argument("--model", default="", help="Override model name for the selected backend")
    p.add_argument("--base-url", default="", help="Override OpenAI-compatible base URL")
    p.add_argument("--graph", default="base", choices=["base", "coordinator"],
                    help="Graph type (base or coordinator)")
    p.add_argument("--channel", default="cli", help="DCF channel name")
    p.add_argument("--sender", default="cli-user", help="Sender identity")
    p.set_defaults(func=cmd_chat)

    # run
    p = sub.add_parser("run", help="Start the mesh poll loop")
    p.add_argument("--config", default="agents.jsonc", help="Path to agents.jsonc")
    p.set_defaults(func=cmd_run)

    # status
    p = sub.add_parser("status", help="Query mesh endpoint status")
    p.add_argument("--mesh-url", default="http://127.0.0.1:8765",
                    help="Mesh MCP server URL")
    p.set_defaults(func=cmd_status)

    # watch
    p = sub.add_parser("watch", help="Inspect DeMoDFrame bytes and record StreamDB watch events")
    p.add_argument("--hex", default="", help="Hex-encoded frame bytes (17-byte units)")
    p.add_argument("--ask", default="", help="Ask the watch officer about recorded events")
    p.add_argument("--backend", default="", help="LLM backend for --ask (default: triage backend)")
    p.add_argument("--escalate", action="store_true",
                    help="Use the escalation backend (default grok) for this question")
    p.add_argument("--model", default="", help="Override model name")
    p.add_argument("--base-url", default="", help="Override OpenAI-compatible base URL")
    p.add_argument("--db", default="", help="StreamDB path (default $PUNCTIM_WATCH_DB)")
    p.add_argument("--policy", default="", help="Moderation preset: family-safe, game-server, chat-community")
    p.add_argument("--policy-file", default="", help="Custom policy JSON or TOML")
    p.add_argument("--text", default="", help="Chat/transcript text to pre-screen")
    p.add_argument("--audio-wav", default="", help="WAV file to VAD/pre-screen")
    p.add_argument("--audio-source", default="", help="PCM/FIFO/file path, or 'capture' for parec/pw-record/arecord")
    p.add_argument("--audio-frames", action="store_true",
                    help="Treat --hex frames as a DeMoDFrame audio payload stream")
    p.add_argument("--peer", default="", help="Peer id for text/audio screening")
    p.set_defaults(func=cmd_watch)

    # tui
    p = sub.add_parser("tui", help="Launch interactive TUI")
    p.add_argument("--config", default="agents.jsonc", help="Path to agents.jsonc")
    p.add_argument("--mesh-url", default="http://127.0.0.1:8765",
                    help="Mesh MCP server URL")
    p.set_defaults(func=cmd_tui)

    # serve (HTTP API server)
    p = sub.add_parser("serve", help="Start the HTTP API server")
    p.add_argument("--host", default="0.0.0.0", help="Bind address")
    p.add_argument("--port", type=int, default=8000, help="Port")
    p.add_argument("--config", default="agents.jsonc", help="Path to agents.jsonc")
    p.set_defaults(func=cmd_serve)

    # mcp (MCP server over stdio)
    p = sub.add_parser("mcp", help="Start the MCP server (stdio transport)")
    p.add_argument("--config", default="agents.jsonc", help="Path to agents.jsonc")
    p.set_defaults(func=cmd_mcp)

    # fluxer sidecar
    p = sub.add_parser("fluxer", help="Run the Fluxer chat + LiveKit voice/streaming sidecar")
    p.add_argument("--policy", default="",
                    help="Moderation preset: family-safe, game-server, chat-community")
    p.add_argument("--db", default="", help="StreamDB path (default $PUNCTIM_WATCH_DB)")
    p.add_argument("--enforce", action="store_true",
                    help="Opt-in enforcement hooks (warn/timeout/delete/kick/ban)")
    p.add_argument("--mock", action="store_true",
                    help="Use offline Gateway + LiveKit mocks (tests / dry run)")
    p.add_argument("--once", action="store_true", help="Process one Gateway pump then exit")
    p.add_argument("--text", default="", help="With --mock, pre-screen this chat line")
    p.add_argument("--peer", default="", help="Peer id for --text")
    p.set_defaults(func=cmd_fluxer)

    # identity / ACL (Event Fabric, outer envelope only)
    p = sub.add_parser("identity", help="Create or show a local Ed25519 node identity")
    idsub = p.add_subparsers(dest="identity_cmd", required=True)
    pi = idsub.add_parser("init", help="Generate a node identity")
    pi.add_argument("--path", default="", help="Identity file (default $PUNCTIM_IDENTITY)")
    ps = idsub.add_parser("show", help="Show the local node identity")
    ps.add_argument("--path", default="", help="Identity file (default $PUNCTIM_IDENTITY)")
    p.set_defaults(func=cmd_identity)

    p = sub.add_parser("acl", help="Grant or verify a signed topic capability")
    aclsub = p.add_subparsers(dest="acl_cmd", required=True)
    pg = aclsub.add_parser("grant", help="Sign a topic capability grant")
    pg.add_argument("--path", default="", help="Issuer identity file")
    pg.add_argument("--subject", required=True, help="Subject Ed25519 public key hex")
    pg.add_argument("--topic", required=True, help="Topic or MQTT-style pattern")
    pg.add_argument("--action", required=True, choices=["publish", "subscribe", "moderate"])
    pg.add_argument("--ttl", type=int, default=3600, help="Lifetime in seconds")
    pg.add_argument("--out", default="", help="Write grant JSON to this path")
    pv = aclsub.add_parser("verify", help="Verify a signed topic capability grant")
    pv.add_argument("--grant", required=True, help="Grant JSON path")
    pv.add_argument("--issuer", required=True, help="Trusted issuer public key hex")
    pv.add_argument("--topic", required=True, help="Topic to authorize")
    pv.add_argument("--action", required=True, choices=["publish", "subscribe", "moderate"])
    p.set_defaults(func=cmd_acl)

    return parser


def _identity_path(explicit: str) -> Path:
    if explicit:
        return Path(explicit)
    env = os.environ.get("PUNCTIM_IDENTITY", "")
    if env:
        return Path(env)
    return Path.home() / ".config" / "punctim" / "identity.json"


def cmd_identity(args: argparse.Namespace) -> int:
    from langgraph_agents.fabric_auth import NodeIdentity
    path = _identity_path(args.path)
    if args.identity_cmd == "init":
        ident = NodeIdentity.generate()
        ident.save(path)
        print(json.dumps({"path": str(path), "node_id": ident.node_id,
                          "public_key": ident.public_key.hex()}, indent=2))
        return 0
    ident = NodeIdentity.load(path)
    print(json.dumps({"path": str(path), "node_id": ident.node_id,
                      "public_key": ident.public_key.hex()}, indent=2))
    return 0


def cmd_acl(args: argparse.Namespace) -> int:
    import time
    from langgraph_agents.fabric_auth import CapabilityACL, NodeIdentity, TopicGrant
    if args.acl_cmd == "grant":
        ident = NodeIdentity.load(_identity_path(args.path))
        now = int(time.time())
        grant = TopicGrant(
            issuer=ident.public_key.hex(),
            subject=args.subject,
            topics=[args.topic],
            actions=[args.action],
            issued_at=now,
            expires_at=now + int(args.ttl),
        ).sign(ident)
        text = grant.to_json()
        if args.out:
            Path(args.out).write_text(text)
        print(text)
        return 0
    grant = TopicGrant.from_json(Path(args.grant).read_text())
    acl = CapabilityACL([args.issuer])
    ok = acl.allows(grant, grant.subject, args.topic, args.action)
    print(json.dumps({"ok": ok, "topic": args.topic, "action": args.action}))
    return 0 if ok else 1


def _print_banner() -> None:
    """Print the Sierpinski greeting banner."""
    tri = _sierpinski(depth=3, char="▲")
    console, _, Panel, _ = _try_rich_print()
    if console and Panel:
        console.print(Panel(
            f"[cyan]{tri}[/cyan]\n[dim]Punctim LangGraph Agent System v0.1.0[/dim]",
            border_style="cyan",
            padding=(0, 2),
        ))
    else:
        print(tri)
        print("Punctim LangGraph Agent System v0.1.0")
    print()


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    parser = build_parser()
    args = parser.parse_args(argv)
    _print_banner()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
