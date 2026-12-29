# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Fluxer sidecar: chat pre-screen, LiveKit taps, StreamDB audit, optional enforce.

Default mode is human-in-the-loop advisory. Enforcement hooks (warn / timeout /
delete / kick / ban) run only when ``enforce=True`` or ``FLUXER_ENFORCE=1``.
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def _fluxer_root() -> Path:
    env = os.environ.get("PUNCTIM_ROOT", "").strip()
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "python" / "MCP" / "wirelab_core.py").is_file():
            return parent
    return here.parents[2]


_ROOT = _fluxer_root()
_AGENTS = _ROOT / "langgraph_agents"
for _p in (str(_ROOT), str(_AGENTS), str(_ROOT / "python" / "MCP")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from langgraph_agents.audio_pipeline import make_transcriber  # noqa: E402
from langgraph_agents.libpunctim_bridge import (  # noqa: E402
    NativeSession,
    codec_backend,
    native_available,
)
from langgraph_agents.llm_node import watch_backend  # noqa: E402
from langgraph_agents.shieldstral import (  # noqa: E402
    frame_digest,
    persist_frames,
    triage_multimodal,
)
from langgraph_agents.moderation import (  # noqa: E402
    audit_record,
    load_policy,
    route_backend,
    screen_audio,
    screen_text as py_screen_text,
)
from langgraph_agents.watch import WatchStore, default_db_path, open_store  # noqa: E402

from integrations.fluxer.gateway import (  # noqa: E402
    FluxerConfig,
    FluxerGateway,
    FluxerRest,
    MockGatewayTransport,
)
from integrations.fluxer.livekit_tap import LiveKitTap, make_livekit_transport  # noqa: E402


class FluxerBridge:
    def __init__(
        self,
        config: FluxerConfig,
        store: WatchStore | None = None,
        gateway: FluxerGateway | None = None,
        tap: LiveKitTap | None = None,
        ask_llm: bool = False,
    ) -> None:
        self.config = config
        self.policy = load_policy(config.policy)
        self.store = store
        self.ask_llm = ask_llm
        self.rest = FluxerRest(config)
        self.gateway = gateway
        self.tap = tap
        self.native = NativeSession(self.policy["name"]) if native_available() else None
        self.transcriber = make_transcriber()
        self.flags: list[dict[str, Any]] = []
        self.actions: list[dict[str, Any]] = []
        self.shieldstral = None
        if tap is not None:
            tap.frame_sample_hook = self._sample_frame

    def close(self) -> None:
        if self.native:
            self.native.close()
        if self.gateway:
            self.gateway.close()
        if self.tap:
            self.tap.close()

    def handle_message(self, message: dict[str, Any]) -> list[dict[str, Any]]:
        author = message.get("author") or {}
        if author.get("bot"):
            return []
        text = str(message.get("content") or "")
        peer = str(author.get("id") or message.get("author_id") or "")
        flags = self._screen_text(text, peer)
        if os.environ.get("PUNCTIM_TRIAGE_BACKEND", "") == "shieldstral":
            flags.extend(self._shieldstral_text(text, peer))
        event = {
            "ts": time.time(),
            "kind": "fluxer_message",
            "peer_id": peer,
            "channel_id": message.get("channel_id"),
            "guild_id": message.get("guild_id"),
            "message_id": message.get("id"),
            "text": text,
            "flags": flags,
        }
        if self.store:
            self.store.record(event)
        self._record_flags(flags, message)
        if self.ask_llm and flags:
            self._triage(flags)
        return flags

    def handle_pcm(self, peer_id: str, pcm: bytes) -> list[dict[str, Any]]:
        flags: list[dict[str, Any]] = []
        if self.native:
            event, flag = self.native.ingest_pcm16(pcm, peer_id)
            audio_events = [event]
            if flag:
                flags.append(flag)
        else:
            from langgraph_agents.audio_pipeline import AudioFloodDetector, prescreen_pcm
            if not hasattr(self, "_flood"):
                self._flood = {}
            event = prescreen_pcm(pcm, peer_id)
            audio_events = [event]
            det = self._flood.setdefault(peer_id, AudioFloodDetector())
            spam = det.feed(event)
            if spam:
                audio_events.append(spam)
            flags.extend(screen_audio(audio_events, self.policy))
        if event.get("vad"):
            transcript = self.transcriber.transcribe(pcm)
            if transcript:
                flags.extend(self._screen_text(transcript, peer_id))
        if self.store:
            self.store.record({
                "ts": time.time(),
                "kind": "fluxer_audio",
                "peer_id": peer_id,
                "audio": audio_events,
                "flags": flags,
            })
        self._record_flags(flags, {"author": {"id": peer_id}})
        return flags

    def handle_stream_event(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        flags: list[dict[str, Any]] = []
        if event.get("kind") == "raid":
            flags.append({
                "severity": "high",
                "category": "raid",
                "recommended_action": "escalate_human",
                "rationale": event.get("rationale", "stream churn"),
                "peer_id": event.get("peer_id", ""),
                "child_safety": bool(self.policy.get("child_safety")),
                "status": "pending",
            })
        if self.store:
            self.store.record({"ts": time.time(), "kind": "fluxer_stream", **event, "flags": flags})
        self._record_flags(flags, {"author": {"id": event.get("peer_id", "")}})
        return flags

    def poll_livekit(self) -> list[dict[str, Any]]:
        if not self.tap:
            return []
        flags: list[dict[str, Any]] = []
        for ev in self.tap.poll():
            if ev.get("kind") == "pcm":
                flags.extend(self.handle_pcm(str(ev.get("peer_id") or ""), ev.get("pcm") or b""))
            elif ev.get("kind") == "frame_sample":
                flags.extend(self.handle_frame_sample(ev))
            else:
                flags.extend(self.handle_stream_event(ev))
        return flags

    def pump_gateway(self) -> None:
        if self.gateway:
            self.gateway.pump_once()

    def _sample_frame(self, event: dict[str, Any]) -> dict[str, Any] | None:
        image = event.get("image") or b""
        if isinstance(image, str):
            image_bytes = image.encode("utf-8")
        else:
            image_bytes = bytes(image)
        digest = frame_digest(image_bytes) if image_bytes else {"sha256": "", "bytes": 0, "mime": ""}
        flag = triage_multimodal(
            text=str(event.get("caption") or ""),
            image=image_bytes or None,
            policy=self.policy,
            peer_id=str(event.get("peer_id") or ""),
            backend=self.shieldstral,
        )
        sample = {
            "kind": "frame_sample",
            "peer_id": event.get("peer_id"),
            "source": event.get("source"),
            "digest": digest,
            "flag": {k: flag[k] for k in flag if k != "messages"},
        }
        if persist_frames() and image_bytes:
            import base64
            sample["image_b64"] = base64.b64encode(image_bytes).decode("ascii")
            sample["persisted"] = True
        else:
            sample["persisted"] = False
        return sample

    def handle_frame_sample(self, event: dict[str, Any]) -> list[dict[str, Any]]:
        flag = dict(event.get("flag") or {})
        flags = [flag] if flag and flag.get("category") not in ("", "none", None) else []
        record = {
            "ts": time.time(),
            "kind": "fluxer_frame",
            "peer_id": event.get("peer_id"),
            "source": event.get("source"),
            "digest": event.get("digest"),
            "persisted": bool(event.get("persisted")),
            "flags": flags,
        }
        if self.store:
            self.store.record(record)
        if flags:
            self._record_flags(flags, {"author": {"id": event.get("peer_id", "")}})
            family = bool(self.policy.get("child_safety"))
            parsed = (flag.get("shieldstral") or {})
            if family and (
                flag.get("auto_escalate")
                or parsed.get("answer") in ("yes", "uncertain")
                or parsed.get("parse_error")
            ):
                self._escalate_shieldstral(flag)
        return flags

    def _escalate_shieldstral(self, flag: dict[str, Any]) -> str:
        backend = watch_backend(escalate=True)
        prompt = (
            "Shieldstral family-safe frame/text triage requires escalation.\n"
            f"peer={flag.get('peer_id')} severity={flag.get('severity')} "
            f"rationale={flag.get('rationale')}"
        )
        try:
            answer = backend([{"role": "user", "content": prompt}])
        except Exception as exc:
            answer = f"(escalation backend unavailable: {exc})"
        alert = {
            "ts": time.time(),
            "kind": "shieldstral_alert",
            "severity": flag.get("severity"),
            "category": flag.get("category"),
            "peer_id": flag.get("peer_id"),
            "route": "escalate",
            "escalate_backend": os.environ.get("PUNCTIM_ESCALATE_BACKEND", "grok"),
            "answer": answer,
            "status": "pending",
        }
        if self.store:
            self.store.record(alert)
            self.store.audit(audit_record(self.policy, {**flag, "status": "pending"}))
        return answer

    def _shieldstral_text(self, text: str, peer_id: str) -> list[dict[str, Any]]:
        flag = triage_multimodal(
            text=text, policy=self.policy, peer_id=peer_id, backend=self.shieldstral,
        )
        flag.pop("messages", None)
        if flag.get("category") in ("", "none", None):
            return []
        family = bool(self.policy.get("child_safety"))
        parsed = flag.get("shieldstral") or {}
        if family and (
            flag.get("auto_escalate")
            or parsed.get("answer") in ("yes", "uncertain")
            or parsed.get("parse_error")
        ):
            self._escalate_shieldstral(flag)
        return [flag]

    def _screen_text(self, text: str, peer_id: str) -> list[dict[str, Any]]:
        if self.native:
            flag = self.native.ingest_text(text, peer_id)
            return [flag] if flag else []
        return py_screen_text(text, self.policy, peer_id)

    def _record_flags(self, flags: list[dict[str, Any]], message: dict[str, Any]) -> None:
        for flag in flags:
            rec = audit_record(self.policy, flag)
            rec["source"] = "fluxer"
            rec["message_id"] = message.get("id")
            rec["channel_id"] = message.get("channel_id")
            rec["guild_id"] = message.get("guild_id")
            rec["route"] = route_backend(flags, self.policy)
            rec["codec"] = codec_backend()
            if self.store:
                self.store.audit(rec)
            self.flags.append(rec)
            if self.config.enforce:
                self._enforce(rec, message)

    def _triage(self, flags: list[dict[str, Any]]) -> str:
        escalate = route_backend(flags, self.policy) == "escalate"
        backend = watch_backend(escalate=escalate)
        prompt = "Fluxer moderation flags:\n" + "\n".join(
            f"{f.get('severity')} {f.get('category')} {f.get('rationale')}" for f in flags
        )
        try:
            answer = backend([{"role": "user", "content": prompt}])
        except Exception as exc:
            answer = f"(triage backend unavailable: {exc})"
        if self.store:
            self.store.record({"ts": time.time(), "kind": "llm", "state": "answered", "text": answer})
        return answer

    def _enforce(self, flag: dict[str, Any], message: dict[str, Any]) -> None:
        action = str(flag.get("recommended_action") or "")
        guild_id = str(message.get("guild_id") or "")
        channel_id = str(message.get("channel_id") or "")
        message_id = str(message.get("id") or "")
        user_id = str((message.get("author") or {}).get("id") or flag.get("peer_id") or "")
        done = {"action": action, "user_id": user_id, "ok": False}
        try:
            if action in ("warn", "escalate_human") and channel_id:
                done["ok"] = True
                done["note"] = "advisory warn recorded; no automatic channel post"
            elif action in ("quarantine",) and channel_id and message_id:
                self.rest.delete_message(channel_id, message_id)
                done["ok"] = True
            elif action in ("mute", "rate_limit") and guild_id and user_id:
                until = datetime.now(timezone.utc) + timedelta(seconds=self.config.timeout_seconds)
                self.rest.timeout_member(guild_id, user_id, until.isoformat(), flag.get("rationale", ""))
                done["ok"] = True
            elif action == "kick" and guild_id and user_id:
                self.rest.kick_member(guild_id, user_id)
                done["ok"] = True
            elif action == "ban" and guild_id and user_id:
                self.rest.ban_member(guild_id, user_id, flag.get("rationale", ""))
                done["ok"] = True
        except Exception as exc:
            done["error"] = str(exc)
        self.actions.append(done)
        if self.store:
            self.store.record({"ts": time.time(), "kind": "fluxer_enforce", **done})


def run_bridge(
    policy: str = "",
    db_path: str = "",
    mock: bool = False,
    enforce: bool = False,
    once: bool = False,
) -> FluxerBridge:
    config = FluxerConfig.from_env(policy=policy or None, enforce=enforce or None)
    if policy:
        config.policy = policy
    if enforce:
        config.enforce = True
    db = open_store(db_path or default_db_path())
    store = WatchStore(db, thread="ops")
    if mock:
        transport = MockGatewayTransport([
            {"op": 10, "d": {"heartbeat_interval": 41250}},
            {"op": 0, "t": "READY", "s": 1, "d": {"session_id": "mock"}},
        ])
        gateway = FluxerGateway(config, transport, FluxerRest(config, opener=lambda *a, **k: None))
        tap = LiveKitTap(make_livekit_transport(mock=True), policy_name=config.policy,
                         family_safe=config.policy == "family-safe")
    else:
        from integrations.fluxer.gateway import StdlibGatewayTransport
        rest = FluxerRest(config)
        url = config.gateway_url or rest.discover_gateway()
        gateway = FluxerGateway(config, StdlibGatewayTransport(url), rest)
        tap = LiveKitTap(make_livekit_transport(mock=False), policy_name=config.policy,
                         family_safe=config.policy == "family-safe")
        if os.environ.get("LIVEKIT_URL") and os.environ.get("LIVEKIT_TOKEN"):
            tap.connect()
    bridge = FluxerBridge(config, store=store, gateway=gateway, tap=tap, ask_llm=not mock)
    gateway.on_message = bridge.handle_message
    gateway.on_voice_server = lambda grant: tap.mark_e2ee(grant)
    if mock:
        gateway.handshake()
        gateway.pump_once()
        if once:
            return bridge
    else:
        gateway.handshake()
        while True:
            gateway.pump_once()
            bridge.poll_livekit()
            gateway.heartbeat()
            if once:
                break
    return bridge
