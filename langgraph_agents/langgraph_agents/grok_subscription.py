# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Grok subscription API provider (SuperGrok / X subscription).

The subscription path is distinct from the metered developer API:

  * subscription — ``https://cli-chat-proxy.grok.com/v1`` with a Grok CLI
    OAuth bearer and the CLI identity headers. Billed against the
    subscription, not API credits.
  * developer API — ``https://api.x.ai/v1`` with ``XAI_API_KEY``.

A subscription bearer is rejected by ``api.x.ai`` (HTTP 402). An API key
is not a subscription login. This module never logs token material.

Credential sources, in order:
  1. ``GROK_ACCESS_TOKEN`` / ``GROK_SUBSCRIPTION_TOKEN``
  2. ``$GROK_AUTH_FILE`` or ``$GROK_HOME/auth.json`` or ``~/.grok/auth.json``
     (the file ``grok login`` writes)

No credentials are hardcoded.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SUBSCRIPTION_BASE = "https://cli-chat-proxy.grok.com/v1"
DEFAULT_MODEL = "grok-4"
CLIENT_VERSION = "1.0.46"
ALLOWED_HOST_SUFFIXES = (".grok.com", ".x.ai")
ALLOWED_HOSTS = {"grok.com", "x.ai", "cli-chat-proxy.grok.com", "api.x.ai"}


def _host_allowed(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if urlparse(url).scheme != "https":
        return False
    if host in ALLOWED_HOSTS:
        return True
    return any(host.endswith(suf) for suf in ALLOWED_HOST_SUFFIXES)


def _auth_file() -> Path:
    explicit = os.environ.get("GROK_AUTH_FILE")
    if explicit:
        return Path(explicit)
    home = os.environ.get("GROK_HOME")
    if home:
        return Path(home) / "auth.json"
    return Path.home() / ".grok" / "auth.json"


def _token_from_auth_file(path: Path) -> str:
    if not path.is_file():
        return ""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    if not isinstance(doc, dict):
        return ""
    chosen = ""
    chosen_time = ""
    for scope, entry in doc.items():
        if scope in ("xai::api_key", "https://accounts.x.ai/sign-in"):
            continue
        if not isinstance(entry, dict):
            continue
        if entry.get("auth_mode") not in (None, "oidc", "external"):
            continue
        key = entry.get("key") or entry.get("access_token") or ""
        if not key:
            continue
        stamp = str(entry.get("create_time") or "")
        if stamp >= chosen_time:
            chosen, chosen_time = str(key), stamp
    return chosen


def load_subscription_token() -> str:
    for env in ("GROK_ACCESS_TOKEN", "GROK_SUBSCRIPTION_TOKEN"):
        val = os.environ.get(env, "").strip()
        if val:
            return val
    return _token_from_auth_file(_auth_file())


def subscription_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "x-xai-token-auth": "xai-grok-cli",
        "x-grok-client-identifier": "grok-shell",
        "x-grok-client-version": os.environ.get("GROK_CLIENT_VERSION", CLIENT_VERSION),
    }


def _content_from_chat(payload: dict[str, Any]) -> str:
    choices = payload.get("choices") or []
    if choices:
        msg = choices[0].get("message") or {}
        return str(msg.get("content") or "")
    # Responses API fallback
    output = payload.get("output") or []
    texts: list[str] = []
    for item in output:
        for part in item.get("content") or []:
            if part.get("type") in ("output_text", "text"):
                texts.append(str(part.get("text") or ""))
    if texts:
        return "".join(texts)
    if payload.get("output_text"):
        return str(payload["output_text"])
    return ""


class GrokSubscriptionBackend:
    """Callable backend: (messages) -> str, using the subscription proxy."""

    def __init__(
        self,
        base_url: str = "",
        model: str = "",
        token: str = "",
        timeout: float = 60.0,
    ) -> None:
        self.base_url = (base_url or os.environ.get("GROK_SUBSCRIPTION_BASE")
                         or SUBSCRIPTION_BASE).rstrip("/")
        self.model = model or os.environ.get("GROK_MODEL") or DEFAULT_MODEL
        self.token = token
        self.timeout = timeout

    def __call__(self, messages: list[dict]) -> str:
        import httpx

        if not _host_allowed(self.base_url):
            raise ValueError(
                "refusing to send a Grok subscription token off-origin; "
                "base URL must be HTTPS on grok.com or x.ai"
            )
        token = self.token or load_subscription_token()
        if not token:
            raise ValueError(
                "no Grok subscription token: set GROK_ACCESS_TOKEN or run "
                "`grok login` so ~/.grok/auth.json exists"
            )
        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            headers=subscription_headers(token),
            json={"model": self.model, "messages": messages, "stream": False},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        text = _content_from_chat(resp.json())
        if not text:
            raise ValueError("Grok subscription API returned an empty completion")
        return text

    def __repr__(self) -> str:
        return f"GrokSubscriptionBackend(base_url={self.base_url!r}, model={self.model!r})"


def grok_subscription_backend(messages: list[dict]) -> str:
    return GrokSubscriptionBackend()(messages)
