# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Fluxer gateway + LiveKit voice/stream mock tests."""
import struct
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "python" / "MCP"))
sys.path.insert(0, str(_ROOT / "langgraph_agents"))

from integrations.fluxer.bridge import FluxerBridge
from integrations.fluxer.gateway import (
    FluxerConfig,
    FluxerGateway,
    FluxerRest,
    MockGatewayTransport,
)
from integrations.fluxer.livekit_tap import LiveKitTap, MockLiveKitTransport
from langgraph_agents.cli import build_parser, main
from langgraph_agents.watch import WatchStore


def _pcm(samples):
    return struct.pack("<" + "h" * len(samples), *samples)


def test_gateway_handshake_and_message_create():
    cfg = FluxerConfig(bot_token="test-token", policy="family-safe")
    transport = MockGatewayTransport([
        {"op": 10, "d": {"heartbeat_interval": 41250}},
        {"op": 0, "t": "READY", "s": 1, "d": {"session_id": "sess"}},
        {"op": 0, "t": "MESSAGE_CREATE", "s": 2, "d": {
            "id": "m1", "channel_id": "c1", "guild_id": "g1",
            "content": "how old are you? add me on snapchat",
            "author": {"id": "u1", "bot": False},
        }},
    ])
    seen = []
    gw = FluxerGateway(cfg, transport, FluxerRest(cfg, opener=lambda *a, **k: None),
                       on_message=seen.append)
    gw.handshake()
    gw.pump_once()
    gw.pump_once()
    assert gw.session_id == "sess"
    assert seen and seen[0]["content"].startswith("how old")
    assert any(p.get("op") == 2 for p in transport.outgoing)


def test_family_safe_message_audits_and_stays_advisory(tmp_path):
    from streamdb import StreamDB
    db = StreamDB(str(tmp_path / "fluxer.db"), flush_ms=0)
    store = WatchStore(db, thread="ops")
    cfg = FluxerConfig(policy="family-safe", enforce=False)
    bridge = FluxerBridge(cfg, store=store)
    flags = bridge.handle_message({
        "id": "m2", "channel_id": "c1", "guild_id": "g1",
        "content": "don't tell your parents",
        "author": {"id": "u2", "bot": False},
    })
    assert flags
    pending = store.audits(status="pending")
    assert pending
    assert bridge.actions == []
    bridge.close()
    db.close()


def test_livekit_voice_and_stream_mock():
    mock = MockLiveKitTransport()
    tap = LiveKitTap(mock, policy_name="family-safe", family_safe=True)
    tap.connect("ws://livekit.test", "tok", "guild_1_channel_2")
    mock.push_pcm("user_1_conn", _pcm([0] * 160))
    mock.push_pcm("user_1_conn", _pcm([2500] * 160))
    mock.push_track("user_1_conn", "screen_share", "publish")
    mock.push_track("user_1_conn", "camera", "publish")
    events = tap.poll()
    kinds = {e["kind"] for e in events}
    assert "pcm" in kinds and "stream" in kinds
    tap.close()


def test_livekit_churn_raid_and_e2ee_skip():
    mock = MockLiveKitTransport()
    tap = LiveKitTap(mock, policy_name="chat-community")
    tap.connect("ws://x", "t", "room")
    for i in range(8):
        mock.push_track(f"u{i}", "screen_share", "publish" if i % 2 == 0 else "unpublish")
    events = tap.poll()
    assert any(e.get("kind") == "raid" for e in events)
    tap.mark_e2ee({"e2ee_key": "abc"})
    skipped = tap.poll()
    assert skipped and skipped[0]["kind"] == "e2ee_skip"


def test_bridge_voice_pcm_and_stream(tmp_path):
    from streamdb import StreamDB
    db = StreamDB(str(tmp_path / "voice.db"), flush_ms=0)
    store = WatchStore(db, thread="ops")
    mock = MockLiveKitTransport()
    tap = LiveKitTap(mock, policy_name="game-server")
    tap.connect("ws://x", "t", "room")
    cfg = FluxerConfig(policy="game-server")
    bridge = FluxerBridge(cfg, store=store, tap=tap)
    mock.push_pcm("p1", _pcm([32767] * 160))
    mock.push_track("p1", "screen_share", "publish")
    flags = bridge.poll_livekit()
    assert flags or store.events()
    bridge.close()
    db.close()


def test_cli_fluxer_mock(capsys, tmp_path):
    db = tmp_path / "cli.db"
    rc = main([
        "fluxer", "--mock", "--policy", "family-safe",
        "--db", str(db), "--text", "how old are you?", "--peer", "00a1",
    ])
    assert rc == 0
    out = capsys.readouterr().out
    assert "family-safe" in out
    parser = build_parser()
    cmds = set()
    for action in parser._actions:
        if hasattr(action, "choices") and action.choices:
            cmds.update(action.choices.keys())
    assert "fluxer" in cmds


def test_enforce_hook_records_action():
    calls = []

    def opener(method, path, body):
        calls.append((method, path, body))
        return None

    cfg = FluxerConfig(policy="family-safe", enforce=True, api_base="http://fluxer.test")
    bridge = FluxerBridge(cfg)
    bridge.rest._opener = opener
    bridge.handle_message({
        "id": "m9", "channel_id": "c1", "guild_id": "g1",
        "content": "kill yourself",
        "author": {"id": "u9", "bot": False},
    })
    assert bridge.actions
    bridge.close()
