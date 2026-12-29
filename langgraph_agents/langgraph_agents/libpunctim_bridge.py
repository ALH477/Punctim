# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""ctypes bridge to libpunctim.so with a pure-Python fallback.

When the native library is built, game/chat/voice screening calls the C11
core. When ``libpunctim.so`` is absent, the same functions use the existing
Python pre-screen, digest, and audio pipeline.
"""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
from typing import Any

from langgraph_agents.repo_paths import punctim_root

_ROOT = punctim_root()
_LIB: ctypes.CDLL | None = None
_LOAD_ERROR = ""

POLICY_NAME_TO_ID = {
    "family-safe": 0,
    "game-server": 1,
    "chat-community": 2,
}
SEVERITY_NAMES = ("info", "warn", "high", "critical")
CATEGORY_NAMES = (
    "none", "pii", "off_platform", "child_safety", "harassment", "explicit",
    "scam", "impersonation", "flood", "replay", "seq_gap", "tamper",
    "audio_flood", "spam",
)
ACTION_NAMES = (
    "allow", "log", "warn", "rate_limit", "mute", "kick", "quarantine",
    "escalate_human",
)


class PunctimVerdict(ctypes.Structure):
    _fields_ = [
        ("severity", ctypes.c_int32),
        ("category", ctypes.c_int32),
        ("recommended_action", ctypes.c_int32),
        ("auto_escalate", ctypes.c_int32),
        ("child_safety", ctypes.c_int32),
        ("peer_id", ctypes.c_char * 64),
        ("rationale", ctypes.c_char * 192),
    ]


class PunctimAudioEvent(ctypes.Structure):
    _fields_ = [
        ("kind", ctypes.c_int32),
        ("vad", ctypes.c_int32),
        ("rms", ctypes.c_float),
        ("clip_ratio", ctypes.c_float),
        ("peer_id", ctypes.c_char * 64),
    ]


class PunctimFrame(ctypes.Structure):
    _fields_ = [
        ("verdict", ctypes.c_uint8),
        ("frame_type", ctypes.c_uint8),
        ("seq", ctypes.c_uint16),
        ("src", ctypes.c_uint16),
        ("dst", ctypes.c_uint16),
        ("ts_us", ctypes.c_uint32),
        ("payload", ctypes.c_uint8 * 4),
    ]


def _candidate_paths() -> list[Path]:
    env = os.environ.get("LIBPUNCTIM_SO", "")
    paths = []
    if env:
        paths.append(Path(env))
    paths.extend([
        _ROOT / "libpunctim" / "libpunctim.so",
        Path.cwd() / "libpunctim.so",
        Path.cwd() / "libpunctim" / "libpunctim.so",
    ])
    return paths


def load_library() -> ctypes.CDLL | None:
    """Load libpunctim.so once. Returns None when the shared library is absent."""
    global _LIB, _LOAD_ERROR
    if _LIB is not None:
        return _LIB
    for path in _candidate_paths():
        if not path.is_file():
            continue
        try:
            lib = ctypes.CDLL(str(path))
        except OSError as exc:
            _LOAD_ERROR = str(exc)
            continue
        _bind(lib)
        _LIB = lib
        return lib
    return None


def native_available() -> bool:
    return load_library() is not None


def codec_backend() -> str:
    lib = load_library()
    if lib is None:
        return "python-fallback"
    lib.punctim_codec_backend.restype = ctypes.c_char_p
    raw = lib.punctim_codec_backend()
    return raw.decode() if raw else "native"


def _bind(lib: ctypes.CDLL) -> None:
    lib.punctim_ctx_create.argtypes = [ctypes.c_int]
    lib.punctim_ctx_create.restype = ctypes.c_void_p
    lib.punctim_ctx_destroy.argtypes = [ctypes.c_void_p]
    lib.punctim_ctx_destroy.restype = None
    lib.punctim_frame_encode.argtypes = [
        ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint16,
        ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint8),
    ]
    lib.punctim_frame_encode.restype = ctypes.c_int
    lib.punctim_frame_decode.argtypes = [
        ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(PunctimFrame),
    ]
    lib.punctim_frame_decode.restype = ctypes.c_int
    lib.punctim_superpack_encode.argtypes = [
        ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint8),
        ctypes.POINTER(ctypes.c_uint8),
    ]
    lib.punctim_superpack_encode.restype = ctypes.c_int
    lib.punctim_superpack_decode.argtypes = [
        ctypes.POINTER(ctypes.c_uint8), ctypes.POINTER(ctypes.c_uint8),
        ctypes.POINTER(ctypes.c_uint8),
    ]
    lib.punctim_superpack_decode.restype = ctypes.c_int
    lib.punctim_ingest_unit.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_size_t,
        ctypes.POINTER(PunctimVerdict),
    ]
    lib.punctim_ingest_unit.restype = ctypes.c_int
    lib.punctim_ingest_text.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p,
        ctypes.POINTER(PunctimVerdict),
    ]
    lib.punctim_ingest_text.restype = ctypes.c_int
    lib.punctim_ingest_pcm16.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int16),
        ctypes.c_size_t, ctypes.POINTER(PunctimAudioEvent),
        ctypes.POINTER(PunctimVerdict),
    ]
    lib.punctim_ingest_pcm16.restype = ctypes.c_int
    lib.punctim_codec_backend.restype = ctypes.c_char_p


def verdict_to_flag(v: PunctimVerdict | dict[str, Any]) -> dict[str, Any]:
    if isinstance(v, dict):
        return v
    cat = CATEGORY_NAMES[v.category] if 0 <= v.category < len(CATEGORY_NAMES) else "none"
    if cat == "none":
        return {}
    sev = SEVERITY_NAMES[v.severity] if 0 <= v.severity < len(SEVERITY_NAMES) else "info"
    act = ACTION_NAMES[v.recommended_action] if 0 <= v.recommended_action < len(ACTION_NAMES) else "log"
    return {
        "severity": sev,
        "category": cat,
        "recommended_action": act,
        "rationale": v.rationale.decode("utf-8", errors="replace"),
        "peer_id": v.peer_id.decode("utf-8", errors="replace"),
        "child_safety": bool(v.child_safety),
        "auto_escalate": bool(v.auto_escalate),
        "status": "pending",
    }


class NativeSession:
    """Thin owner of a native punctim_ctx_t."""

    def __init__(self, policy: str = "chat-community") -> None:
        lib = load_library()
        if lib is None:
            raise RuntimeError("libpunctim.so is not available")
        self.lib = lib
        self.policy = policy
        pid = POLICY_NAME_TO_ID.get(policy, 2)
        self.ctx = lib.punctim_ctx_create(pid)
        if not self.ctx:
            raise RuntimeError(f"punctim_ctx_create failed for {policy!r}")

    def close(self) -> None:
        if self.ctx:
            self.lib.punctim_ctx_destroy(self.ctx)
            self.ctx = None

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def ingest_text(self, text: str, peer_id: str = "") -> dict[str, Any]:
        out = PunctimVerdict()
        self.lib.punctim_ingest_text(
            self.ctx, peer_id.encode(), text.encode(), ctypes.byref(out),
        )
        return verdict_to_flag(out)

    def ingest_unit(self, buf: bytes) -> dict[str, Any]:
        arr = (ctypes.c_uint8 * len(buf)).from_buffer_copy(buf)
        out = PunctimVerdict()
        self.lib.punctim_ingest_unit(self.ctx, arr, len(buf), ctypes.byref(out))
        return verdict_to_flag(out)

    def ingest_pcm16(self, pcm: bytes, peer_id: str = "") -> tuple[dict[str, Any], dict[str, Any]]:
        n = len(pcm) // 2
        samples = (ctypes.c_int16 * n).from_buffer_copy(pcm[: n * 2])
        ev = PunctimAudioEvent()
        verd = PunctimVerdict()
        self.lib.punctim_ingest_pcm16(
            self.ctx, peer_id.encode(), samples, n, ctypes.byref(ev), ctypes.byref(verd),
        )
        event = {
            "kind": {0: "audio", 1: "audio", 2: "clipping", 3: "mic_spam"}.get(ev.kind, "audio"),
            "peer_id": ev.peer_id.decode("utf-8", errors="replace"),
            "rms": round(float(ev.rms), 2),
            "clip": round(float(ev.clip_ratio), 4),
            "vad": bool(ev.vad),
            "bytes": n * 2,
        }
        if ev.kind == 2:
            event["severity"] = "warn"
        if ev.kind == 3:
            event["kind"] = "mic_spam"
            event["severity"] = "high"
        return event, verdict_to_flag(verd)

    def frame_roundtrip(self, frame_type: int, seq: int, src: int, dst: int,
                        payload: bytes, ts_us: int) -> bytes:
        pay = (ctypes.c_uint8 * 4).from_buffer_copy(payload)
        out = (ctypes.c_uint8 * 17)()
        rc = self.lib.punctim_frame_encode(frame_type, seq, src, dst, pay, ts_us, out)
        if rc != 0:
            raise ValueError("frame encode failed")
        return bytes(out)


def screen_text(text: str, policy: dict[str, Any] | str, peer_id: str = "") -> list[dict[str, Any]]:
    name = policy if isinstance(policy, str) else str(policy.get("name") or "chat-community")
    if native_available():
        session = NativeSession(name)
        try:
            flag = session.ingest_text(text, peer_id)
            return [flag] if flag else []
        finally:
            session.close()
    from langgraph_agents.moderation import load_policy, screen_text as py_screen
    pol = policy if isinstance(policy, dict) else load_policy(name)
    return py_screen(text, pol, peer_id)


def screen_pcm(pcm: bytes, policy: dict[str, Any] | str, peer_id: str = "") -> tuple[dict[str, Any], list[dict[str, Any]]]:
    name = policy if isinstance(policy, str) else str(policy.get("name") or "chat-community")
    if native_available():
        session = NativeSession(name)
        try:
            event, flag = session.ingest_pcm16(pcm, peer_id)
            return event, ([flag] if flag else [])
        finally:
            session.close()
    from langgraph_agents.audio_pipeline import prescreen_pcm
    from langgraph_agents.moderation import load_policy, screen_audio
    pol = policy if isinstance(policy, dict) else load_policy(name)
    event = prescreen_pcm(pcm, peer_id)
    return event, screen_audio([event], pol)
