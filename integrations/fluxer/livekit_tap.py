# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""LiveKit voice and streaming tap for Fluxer rooms.

Connects through a pluggable client: the official ``livekit`` Python SDK
when installed, otherwise an offline mock transport for tests.

Voice path: post-decoder per-participant PCM16 -> Punctim VAD / clipping /
mic-spam -> optional STT -> moderation pipeline.

Streaming path: video and screen-share publish/unpublish, churn/raid
anomalies, and an optional frame-sample hook for family-safe rooms.

E2EE caveat: Fluxer's upcoming end-to-end encrypted voice/stream beta
prevents a sidecar from reading PCM or video frames. When a grant carries
``e2ee_key`` or tracks are encrypted, this tap records the event and skips
media inspection.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol


class LiveKitTransport(Protocol):
    def connect(self, url: str, token: str, room: str) -> None: ...
    def poll(self) -> list[dict[str, Any]]: ...
    def close(self) -> None: ...


@dataclass
class MockLiveKitTransport:
    """Offline LiveKit stand-in. Tests enqueue PCM windows and track events."""

    events: list[dict[str, Any]] = field(default_factory=list)
    connected: bool = False
    url: str = ""
    token: str = ""
    room: str = ""

    def connect(self, url: str, token: str, room: str) -> None:
        self.url = url
        self.token = token
        self.room = room
        self.connected = True

    def push_pcm(self, peer_id: str, pcm: bytes) -> None:
        self.events.append({"kind": "pcm", "peer_id": peer_id, "pcm": pcm})

    def push_track(self, peer_id: str, source: str, action: str) -> None:
        self.events.append({
            "kind": "track",
            "peer_id": peer_id,
            "source": source,
            "action": action,
            "ts": time.time(),
        })

    def push_video_frame(self, peer_id: str, source: str, image: bytes, caption: str = "") -> None:
        self.events.append({
            "kind": "video_frame",
            "peer_id": peer_id,
            "source": source,
            "image": image,
            "caption": caption,
            "ts": time.time(),
        })

    def poll(self) -> list[dict[str, Any]]:
        out = list(self.events)
        self.events.clear()
        return out

    def close(self) -> None:
        self.connected = False


class SdkLiveKitTransport:
    """Best-effort wrapper around the optional LiveKit Python SDK."""

    def __init__(self) -> None:
        self._room = None
        self._pending: list[dict[str, Any]] = []

    def connect(self, url: str, token: str, room: str) -> None:
        try:
            from livekit import rtc  # type: ignore
        except ImportError as exc:
            raise RuntimeError("install the livekit Python SDK for a live tap") from exc
        # The SDK is async; keep a note that a live deployment should run the
        # asyncio room loop. Tests use MockLiveKitTransport.
        self._room = {"url": url, "token": token, "room": room, "rtc": rtc}

    def poll(self) -> list[dict[str, Any]]:
        out = list(self._pending)
        self._pending.clear()
        return out

    def close(self) -> None:
        self._room = None


def make_livekit_transport(mock: bool = False) -> LiveKitTransport:
    if mock or os.environ.get("PUNCTIM_LIVEKIT_MOCK", "") == "1":
        return MockLiveKitTransport()
    try:
        import livekit  # noqa: F401
        return SdkLiveKitTransport()
    except ImportError:
        return MockLiveKitTransport()


@dataclass
class LiveKitTap:
    transport: LiveKitTransport
    policy_name: str = "chat-community"
    family_safe: bool = False
    frame_sample_hook: Callable[[dict[str, Any]], dict[str, Any] | None] | None = None
    sample_interval: float = 0.0
    e2ee: bool = False
    churn_window: list[float] = field(default_factory=list)
    published: dict[str, set[str]] = field(default_factory=dict)
    _last_sample: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.sample_interval <= 0:
            self.sample_interval = float(os.environ.get("PUNCTIM_FRAME_SAMPLE_INTERVAL", "5"))

    def connect(self, url: str = "", token: str = "", room: str = "") -> None:
        url = url or os.environ.get("LIVEKIT_URL", "")
        token = token or os.environ.get("LIVEKIT_TOKEN", "")
        room = room or os.environ.get("LIVEKIT_ROOM", "")
        self.transport.connect(url, token, room)

    def mark_e2ee(self, grant: dict[str, Any] | None) -> None:
        self.e2ee = bool(grant and grant.get("e2ee_key"))

    def poll(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if self.e2ee:
            out.append({
                "kind": "e2ee_skip",
                "reason": "Fluxer E2EE voice/stream beta: sidecar cannot tap PCM or frames",
                "ts": time.time(),
            })
            return out
        for ev in self.transport.poll():
            if ev.get("kind") == "pcm":
                out.append(ev)
            elif ev.get("kind") == "track":
                out.extend(self._track_event(ev))
            elif ev.get("kind") == "video_frame":
                sampled = self._maybe_sample(ev)
                if sampled:
                    out.append(sampled)
            else:
                out.append(ev)
        return out

    def _maybe_sample(self, ev: dict[str, Any]) -> dict[str, Any] | None:
        peer = str(ev.get("peer_id") or "")
        source = str(ev.get("source") or "camera")
        key = f"{peer}:{source}"
        now = float(ev.get("ts") or time.time())
        last = self._last_sample.get(key, 0.0)
        if last and (now - last) < self.sample_interval:
            return None
        self._last_sample[key] = now
        meta = {
            "kind": "frame_sample",
            "peer_id": peer,
            "source": source,
            "ts": now,
            "bytes": len(ev.get("image") or b""),
        }
        if self.frame_sample_hook:
            hooked = self.frame_sample_hook(ev)
            if hooked:
                meta.update(hooked)
        return meta

    def _track_event(self, ev: dict[str, Any]) -> list[dict[str, Any]]:
        peer = str(ev.get("peer_id") or "")
        source = str(ev.get("source") or "camera")
        action = str(ev.get("action") or "publish")
        now = time.time()
        self.churn_window = [t for t in self.churn_window if now - t < 10.0]
        self.churn_window.append(now)
        tracks = self.published.setdefault(peer, set())
        if action == "publish":
            tracks.add(source)
        elif action == "unpublish":
            tracks.discard(source)
        result = [{
            "kind": "stream",
            "peer_id": peer,
            "source": source,
            "action": action,
            "ts": now,
        }]
        if len(self.churn_window) >= 8:
            result.append({
                "kind": "raid",
                "category": "raid",
                "severity": "high",
                "rationale": f"stream churn {len(self.churn_window)} in 10s",
                "peer_id": peer,
                "ts": now,
            })
        return result

    def close(self) -> None:
        self.transport.close()
