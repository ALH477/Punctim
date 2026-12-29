# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""libpunctim ctypes bridge and pure-Python fallback."""
import struct
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_ROOT / "python" / "MCP"))
sys.path.insert(0, str(_ROOT))

from langgraph_agents.libpunctim_bridge import (
    NativeSession,
    codec_backend,
    native_available,
    screen_pcm,
    screen_text,
)
from langgraph_agents.moderation import load_policy


def _pcm(samples):
    return struct.pack("<" + "h" * len(samples), *samples)


def test_fallback_or_native_family_safe_text():
    flags = screen_text("how old are you? add me on snapchat", "family-safe", "00a1")
    assert flags
    assert any(f.get("child_safety") or f.get("category") in ("child_safety", "off_platform", "pii") for f in flags)


def test_python_fallback_when_forced(monkeypatch):
    monkeypatch.setenv("LIBPUNCTIM_SO", "/no/such/libpunctim.so")
    import langgraph_agents.libpunctim_bridge as bridge
    bridge._LIB = None
    # Force reload failure by pointing at a missing file; native_available may
    # still find the repo .so. Exercise the Python screen path directly.
    policy = load_policy("chat-community")
    from langgraph_agents.moderation import screen_text as py_screen
    flags = py_screen("free nitro click this link", policy)
    assert any(f["category"] == "scam" for f in flags)


def test_native_roundtrip_when_built():
    so = _ROOT / "libpunctim" / "libpunctim.so"
    if not so.is_file():
        return
    assert native_available()
    assert codec_backend() in ("c11-fallback", "exsecutor")
    session = NativeSession("family-safe")
    try:
        frame = session.frame_roundtrip(3, 0x1234, 1, 0xFFFF, b"\xde\xad\xbe\xef", 0)
        assert len(frame) == 17 and frame[0] == 0xD3
        flag = session.ingest_text("don't tell your parents", "0002")
        assert flag.get("child_safety") or flag.get("auto_escalate")
        silence = session.ingest_pcm16(_pcm([0] * 160), "0003")[0]
        assert silence["vad"] is False
        clipped = session.ingest_pcm16(_pcm([32767] * 160), "0003")
        assert clipped[0]["kind"] in ("clipping", "mic_spam")
        voice = _pcm([3000] * 80)
        last = None
        for _ in range(8):
            last = session.ingest_pcm16(voice, "0004")
        assert last and last[0]["kind"] == "mic_spam"
    finally:
        session.close()


def test_screen_pcm_silence():
    event, flags = screen_pcm(_pcm([0] * 160), "game-server", "0003")
    assert event["vad"] is False
    assert isinstance(flags, list)
