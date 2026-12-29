# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Fluxer Discord-compatible REST + Gateway adapter.

This module is a standalone sidecar. It talks to Fluxer over HTTP/WebSocket
and never links Fluxer (AGPL-3.0) code into Punctim (LGPL-3.0-only).

Secrets come from the environment or CLI only:
  FLUXER_API_BASE, FLUXER_GATEWAY_URL, FLUXER_BOT_TOKEN
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol


class GatewayTransport(Protocol):
    def connect(self) -> None: ...
    def recv(self) -> dict[str, Any] | None: ...
    def send(self, payload: dict[str, Any]) -> None: ...
    def close(self) -> None: ...


@dataclass
class FluxerConfig:
    api_base: str = ""
    gateway_url: str = ""
    bot_token: str = ""
    policy: str = "chat-community"
    enforce: bool = False
    timeout_seconds: int = 600

    @classmethod
    def from_env(cls, **overrides: Any) -> "FluxerConfig":
        cfg = cls(
            api_base=os.environ.get("FLUXER_API_BASE", "").rstrip("/"),
            gateway_url=os.environ.get("FLUXER_GATEWAY_URL", ""),
            bot_token=os.environ.get("FLUXER_BOT_TOKEN", ""),
            policy=os.environ.get("PUNCTIM_MODERATION_POLICY", "chat-community"),
            enforce=os.environ.get("FLUXER_ENFORCE", "") == "1",
        )
        for key, value in overrides.items():
            if value not in (None, ""):
                setattr(cfg, key, value)
        return cfg


class MockGatewayTransport:
    """In-memory Gateway for tests. Feed JSON payloads with push()."""

    def __init__(self, incoming: list[dict[str, Any]] | None = None) -> None:
        self.incoming = list(incoming or [])
        self.outgoing: list[dict[str, Any]] = []
        self.connected = False

    def connect(self) -> None:
        self.connected = True

    def push(self, payload: dict[str, Any]) -> None:
        self.incoming.append(payload)

    def recv(self) -> dict[str, Any] | None:
        if not self.incoming:
            return None
        return self.incoming.pop(0)

    def send(self, payload: dict[str, Any]) -> None:
        self.outgoing.append(payload)

    def close(self) -> None:
        self.connected = False


class StdlibGatewayTransport:
    """Minimal WebSocket client using the optional ``websockets`` package."""

    def __init__(self, url: str) -> None:
        self.url = url
        self._ws = None
        self._loop = None

    def connect(self) -> None:
        import asyncio
        try:
            import websockets
        except ImportError as exc:
            raise RuntimeError("install websockets to connect to a live Fluxer Gateway") from exc
        self._loop = asyncio.new_event_loop()
        self._ws = self._loop.run_until_complete(websockets.connect(self.url))

    def recv(self) -> dict[str, Any] | None:
        if not self._ws or not self._loop:
            return None
        raw = self._loop.run_until_complete(self._ws.recv())
        return json.loads(raw)

    def send(self, payload: dict[str, Any]) -> None:
        if not self._ws or not self._loop:
            raise RuntimeError("gateway is not connected")
        self._loop.run_until_complete(self._ws.send(json.dumps(payload)))

    def close(self) -> None:
        if self._ws and self._loop:
            self._loop.run_until_complete(self._ws.close())
        if self._loop:
            self._loop.close()
        self._ws = None
        self._loop = None


class FluxerRest:
    def __init__(self, config: FluxerConfig, opener: Callable[..., Any] | None = None) -> None:
        self.config = config
        self._opener = opener

    def _headers(self) -> dict[str, str]:
        token = self.config.bot_token
        return {
            "Authorization": f"Bot {token}" if token else "",
            "Content-Type": "application/json",
            "User-Agent": "PunctimFluxerBridge (LGPL-3.0-only sidecar)",
        }

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        if self._opener:
            return self._opener(method, path, body)
        if not self.config.api_base:
            raise RuntimeError("FLUXER_API_BASE is required for live REST calls")
        url = self.config.api_base + path
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(url, data=data, method=method, headers=self._headers())
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Fluxer REST {method} {path} failed: {exc.code}") from exc
        if not raw:
            return None
        return json.loads(raw.decode())

    def discover_gateway(self) -> str:
        if self.config.gateway_url:
            return self.config.gateway_url
        info = self.request("GET", "/v1/gateway/bot")
        return str((info or {}).get("url") or "")

    def delete_message(self, channel_id: str, message_id: str) -> None:
        self.request("DELETE", f"/v1/channels/{channel_id}/messages/{message_id}")

    def timeout_member(self, guild_id: str, user_id: str, until_iso: str, reason: str) -> None:
        self.request(
            "PATCH",
            f"/v1/guilds/{guild_id}/members/{user_id}",
            {"communication_disabled_until": until_iso, "timeout_reason": reason[:512]},
        )

    def kick_member(self, guild_id: str, user_id: str) -> None:
        self.request("DELETE", f"/v1/guilds/{guild_id}/members/{user_id}")

    def ban_member(self, guild_id: str, user_id: str, reason: str) -> None:
        self.request(
            "PUT",
            f"/v1/guilds/{guild_id}/bans/{user_id}",
            {"reason": reason[:512]},
        )


@dataclass
class FluxerGateway:
    config: FluxerConfig
    transport: GatewayTransport
    rest: FluxerRest
    on_message: Callable[[dict[str, Any]], None] | None = None
    on_voice_state: Callable[[dict[str, Any]], None] | None = None
    on_voice_server: Callable[[dict[str, Any]], None] | None = None
    seq: int | None = None
    session_id: str = ""
    identified: bool = False
    events: list[dict[str, Any]] = field(default_factory=list)

    def handshake(self) -> None:
        self.transport.connect()
        hello = self.transport.recv() or {}
        if int(hello.get("op", -1)) != 10:
            raise RuntimeError("expected Gateway Hello (op 10)")
        self.transport.send({
            "op": 2,
            "d": {
                "token": self.config.bot_token,
                "properties": {
                    "os": "linux",
                    "browser": "punctim-fluxer-bridge",
                    "device": "punctim",
                },
            },
        })
        self.identified = True

    def pump_once(self) -> dict[str, Any] | None:
        payload = self.transport.recv()
        if payload is None:
            return None
        op = int(payload.get("op", -1))
        if op == 0:
            if payload.get("s") is not None:
                self.seq = int(payload["s"])
            self._dispatch(str(payload.get("t") or ""), payload.get("d") or {})
        elif op == 1:
            self.transport.send({"op": 1, "d": self.seq})
        elif op == 11:
            pass
        self.events.append(payload)
        return payload

    def heartbeat(self) -> None:
        self.transport.send({"op": 1, "d": self.seq})

    def _dispatch(self, name: str, data: dict[str, Any]) -> None:
        if name == "READY":
            self.session_id = str(data.get("session_id") or "")
        elif name == "MESSAGE_CREATE" and self.on_message:
            self.on_message(data)
        elif name == "VOICE_STATE_UPDATE" and self.on_voice_state:
            self.on_voice_state(data)
        elif name == "VOICE_SERVER_UPDATE" and self.on_voice_server:
            self.on_voice_server(data)

    def close(self) -> None:
        self.transport.close()
