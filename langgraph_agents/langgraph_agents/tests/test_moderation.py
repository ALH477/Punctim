# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Moderation presets, pre-screen, escalation routing, StreamDB audit."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "python" / "MCP"))

from langgraph_agents.moderation import (
    PRESETS, audit_record, load_policy, route_backend, screen_digest, screen_text,
)
from langgraph_agents.watch import WatchStore


def test_presets_exist():
    for name in ("family-safe", "game-server", "chat-community"):
        assert name in PRESETS
        assert load_policy(name)["name"] == name


def test_custom_policy_file(tmp_path):
    path = tmp_path / "policy.json"
    path.write_text(json.dumps({"name": "game-server", "flood_frames": 3}))
    policy = load_policy(path=str(path))
    assert policy["flood_frames"] == 3
    assert policy["name"] == "game-server"


def test_custom_policy_toml(tmp_path):
    path = tmp_path / "policy.toml"
    path.write_text('name = "chat-community"\nflood_frames = 4\n')
    policy = load_policy(path=str(path))
    assert policy["flood_frames"] == 4
    assert policy["name"] == "chat-community"


def test_family_safe_child_cues_escalate():
    policy = load_policy("family-safe")
    flags = screen_text("how old are you? add me on snapchat", policy, peer_id="00a1")
    assert any(f["child_safety"] for f in flags)
    assert route_backend(flags, policy) == "escalate"


def test_chat_community_scam_and_pii():
    policy = load_policy("chat-community")
    flags = screen_text("free nitro click this link mail me at a@b.co", policy)
    cats = {f["category"] for f in flags}
    assert "scam" in cats and "pii" in cats


def test_game_server_digest_flood_and_replay():
    policy = load_policy("game-server")
    summary = "DIGEST ok=20 bad=0 super=0 peers=12\nPEER 0001 n=9 dup=2 gap=1"
    flags = screen_digest(summary, policy)
    cats = {f["category"] for f in flags}
    assert "replay" in cats and "seq_gap" in cats and "flood" in cats


def test_info_warn_stays_on_triage():
    policy = load_policy("game-server")
    flags = screen_digest("DIGEST ok=2 bad=0 super=0 peers=1\nPEER 0001 n=2 dup=1 gap=0", policy)
    assert route_backend(flags, policy) == "triage"


def test_streamdb_audit_pending_approve(tmp_path):
    from streamdb import StreamDB
    db = StreamDB(str(tmp_path / "mod.db"), flush_ms=0)
    store = WatchStore(db, thread="ops")
    policy = load_policy("family-safe")
    flag = screen_text("don't tell your parents", policy, peer_id="0002")[0]
    key = store.audit(audit_record(policy, flag))
    pending = store.audits(status="pending")
    assert pending and pending[0]["policy"] == "family-safe"
    store.set_audit_status(key, "approved")
    assert store.audits(status="approved")
    db.close()
