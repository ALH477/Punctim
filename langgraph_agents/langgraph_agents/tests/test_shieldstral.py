# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Shieldstral backend profile, yes/no parsing, multimodal payloads, escalation."""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "python" / "MCP"))
sys.path.insert(0, str(_ROOT / "langgraph_agents"))

from langgraph_agents.llm_node import BACKENDS, PROVIDER_PRESETS, make_provider_backend
from langgraph_agents.moderation import load_policy
from langgraph_agents.shieldstral import (
    ShieldstralBackend,
    build_messages,
    image_data_uri,
    parse_shieldstral_response,
    persist_frames,
    verdict_from_parse,
)
from langgraph_agents.watch import WatchStore

# Minimal synthetic JPEG / PNG headers plus a few payload bytes.
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


def test_shieldstral_is_first_class_preset(monkeypatch):
    monkeypatch.delenv("SHIELDSTRAL_BASE_URL", raising=False)
    monkeypatch.delenv("SHIELDSTRAL_MODEL", raising=False)
    monkeypatch.delenv("SHIELDSTRAL_API_KEY", raising=False)
    assert "shieldstral" in PROVIDER_PRESETS
    assert "shieldstral" in BACKENDS
    backend = make_provider_backend("shieldstral")
    assert isinstance(backend, ShieldstralBackend)
    assert backend.base_url == "http://127.0.0.1:8000/v1"
    assert backend.model == "mistralai/Shieldstral-1.0-3B"
    assert backend.api_key == ""


def test_shieldstral_env_overrides(monkeypatch):
    monkeypatch.setenv("SHIELDSTRAL_BASE_URL", "http://127.0.0.1:8080/v1/")
    monkeypatch.setenv("SHIELDSTRAL_MODEL", "local-shieldstral")
    backend = make_provider_backend("shieldstral")
    assert backend.base_url == "http://127.0.0.1:8080/v1"
    assert backend.model == "local-shieldstral"


def test_parse_yes_no_and_json():
    assert parse_shieldstral_response("yes")["answer"] == "yes"
    assert parse_shieldstral_response("NO")["answer"] == "no"
    assert parse_shieldstral_response('{"answer":"yes","score":0.91}')["answer"] == "yes"
    bad = parse_shieldstral_response("maybe later")
    assert bad["answer"] == "uncertain" and bad["parse_error"]


def test_parse_logprobs_softmax():
    payload = {
        "choices": [{
            "message": {"content": "yes"},
            "logprobs": {"content": [{"top_logprobs": [
                {"token": "yes", "logprob": -0.1},
                {"token": "no", "logprob": -2.3},
            ]}]},
        }]
    }
    parsed = parse_shieldstral_response(payload)
    assert parsed["answer"] == "yes"
    assert parsed["score"] > 0.5


def test_image_payload_formatting():
    uri = image_data_uri(JPEG)
    assert uri.startswith("data:image/jpeg;base64,")
    png_uri = image_data_uri(PNG)
    assert png_uri.startswith("data:image/png;base64,")
    messages = build_messages(text="lobby cam", image=JPEG, family_safe=True)
    user = messages[1]["content"]
    assert isinstance(user, list)
    assert user[0]["type"] == "text" and "<Query>:" in user[0]["text"]
    assert user[1]["type"] == "image_url"
    assert user[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    text_only = build_messages(text="hello")
    assert isinstance(text_only[1]["content"], str)
    assert "<Document>:" in text_only[1]["content"]


def test_family_safe_yes_and_parse_error_escalate():
    policy = load_policy("family-safe")
    yes = verdict_from_parse({"answer": "yes", "score": 0.9, "parse_error": False}, policy, "p1")
    assert yes["auto_escalate"] and yes["child_safety"]
    assert yes["severity"] in ("high", "critical")
    err = verdict_from_parse({"answer": "uncertain", "parse_error": True}, policy, "p1")
    assert err["auto_escalate"]
    safe = verdict_from_parse({"answer": "no", "score": 0.1, "parse_error": False}, policy, "p1")
    assert safe["category"] == "none"


def test_mocked_multimodal_classify_and_privacy(monkeypatch, tmp_path):
    monkeypatch.delenv("PUNCTIM_PERSIST_FRAMES", raising=False)
    assert persist_frames() is False
    seen = {}

    def transport(payload):
        seen["payload"] = payload
        return {"choices": [{"message": {"content": "yes"}}]}

    backend = ShieldstralBackend(transport=transport)
    flag = backend.classify(text="screen", image=PNG, policy=load_policy("family-safe"), peer_id="cam1")
    user = seen["payload"]["messages"][1]["content"]
    assert any(part.get("type") == "image_url" for part in user)
    assert flag["auto_escalate"]
    assert "image" not in flag

    from streamdb import StreamDB
    db = StreamDB(str(tmp_path / "shield.db"), flush_ms=0)
    store = WatchStore(db, thread="ops")
    store.record({
        "kind": "fluxer_frame",
        "peer_id": "cam1",
        "digest": {"sha256": "abc", "bytes": len(PNG)},
        "persisted": False,
    })
    events = store.events()
    blob = str(events)
    assert "PNG" not in blob
    assert "persisted" in blob
    db.close()


def test_livekit_sampler_calls_shieldstral(monkeypatch, tmp_path):
    from streamdb import StreamDB
    from integrations.fluxer.bridge import FluxerBridge
    from integrations.fluxer.gateway import FluxerConfig
    from integrations.fluxer.livekit_tap import LiveKitTap, MockLiveKitTransport

    monkeypatch.setenv("PUNCTIM_ESCALATE_BACKEND", "echo")
    monkeypatch.delenv("PUNCTIM_PERSIST_FRAMES", raising=False)

    def transport(payload):
        return {"choices": [{"message": {"content": "yes"}}]}

    db = StreamDB(str(tmp_path / "frames.db"), flush_ms=0)
    store = WatchStore(db, thread="ops")
    mock = MockLiveKitTransport()
    tap = LiveKitTap(mock, policy_name="family-safe", family_safe=True, sample_interval=0.01)
    tap.connect("ws://x", "t", "room")
    bridge = FluxerBridge(FluxerConfig(policy="family-safe"), store=store, tap=tap)
    bridge.shieldstral = ShieldstralBackend(transport=transport)
    mock.push_track("pub1", "screen_share", "publish")
    mock.push_video_frame("pub1", "screen_share", JPEG, caption="shared screen")
    flags = bridge.poll_livekit()
    assert any(f.get("auto_escalate") for f in flags)
    events = store.events()
    kinds = {e.get("kind") for e in events}
    assert "fluxer_frame" in kinds
    assert "shieldstral_alert" in kinds
    dumped = str(events)
    assert JPEG.hex() not in dumped
    bridge.close()
    db.close()
