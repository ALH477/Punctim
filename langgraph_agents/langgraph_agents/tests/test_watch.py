# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Watch officer + StreamDB chat + Grok subscription provider (offline)."""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_ROOT / "python" / "MCP"))

from langgraph_agents.grok_subscription import (
    GrokSubscriptionBackend,
    _host_allowed,
    load_subscription_token,
)
from langgraph_agents.llm_node import BACKENDS, PROVIDER_PRESETS, list_backends, list_providers
from langgraph_agents.watch import WatchStore, ask_officer, inspect_frame, watch_bytes


def _echo(messages):
    return "watch-ok:" + messages[-1]["content"][:40]


def test_inspect_valid_and_corrupt_frames():
    from wirelab_core import encode
    good = encode(0, 1, 2, 3, b"abcd", 0)
    ev = inspect_frame(good)
    assert ev["kind"] == "frame"
    bad = bytearray(good)
    bad[16] ^= 0x01
    ev2 = inspect_frame(bytes(bad))
    assert ev2["kind"] == "anomaly"


def test_streamdb_watch_and_chat(tmp_path):
    from streamdb import StreamDB
    db = StreamDB(str(tmp_path / "watch.db"), flush_ms=0)
    store = WatchStore(db, thread="ops")
    from wirelab_core import encode
    frame = encode(3, 0x1234, 1, 0xFFFF, b"\xde\xad\xbe\xef", 0xABC)
    watch_bytes(store, frame)
    events = store.events()
    assert events and events[-1]["kind"] == "frame"
    answer = ask_officer(store, "what is the mesh health?", _echo)
    assert answer.startswith("watch-ok:")
    hist = store.chat_history()
    assert hist[0]["role"] == "user"
    assert hist[-1]["role"] == "agent"
    db.close()


def test_grok_is_subscription_backend():
    assert "grok" in BACKENDS
    assert "xai" in BACKENDS or "xai" in PROVIDER_PRESETS
    assert "grok" in list_backends()
    assert "grok" in list_providers()


def test_subscription_host_guard():
    assert _host_allowed("https://cli-chat-proxy.grok.com/v1")
    assert not _host_allowed("http://cli-chat-proxy.grok.com/v1")
    assert not _host_allowed("https://evil.example/v1")


def test_subscription_token_from_env(monkeypatch):
    monkeypatch.setenv("GROK_ACCESS_TOKEN", "tok-test")
    assert load_subscription_token() == "tok-test"


def test_subscription_refuses_missing_token(monkeypatch):
    monkeypatch.delenv("GROK_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("GROK_SUBSCRIPTION_TOKEN", raising=False)
    monkeypatch.setenv("GROK_AUTH_FILE", "/nonexistent/grok-auth.json")
    try:
        GrokSubscriptionBackend(token="")([{"role": "user", "content": "hi"}])
        assert False, "expected missing-token error"
    except ValueError as exc:
        assert "subscription token" in str(exc)
