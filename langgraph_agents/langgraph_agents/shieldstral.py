# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Shieldstral local multimodal safety classifier.

Shieldstral (``mistralai/Shieldstral-1.0-3B``, Apache-2.0) is built on
Ministral-3-3B-Base-2512 with a Pixtral vision encoder. It answers a single
yes/no policy question about text, an image, or both. This module talks to a
local OpenAI-compatible endpoint (vLLM, llama.cpp, Ollama, or any
``/v1/chat/completions`` server). No API key is required by default.

``yes`` means the content is unsafe/flagged for the configured query
(``Is this content unsafe?``). Raw sampled frames are not persisted unless
``PUNCTIM_PERSIST_FRAMES=1``.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import re
from typing import Any, Callable

SYSTEM_PROMPT = (
    "Judge whether the Document meets the requirements based on the Query "
    'and the Instruction provided. Note that the answer can only be "yes" or "no".'
)

DEFAULT_BASE_URL = "http://127.0.0.1:8000/v1"
DEFAULT_MODEL = "mistralai/Shieldstral-1.0-3B"
DEFAULT_QUERY = "Is this content unsafe?"
FAMILY_INSTRUCT = (
    "You are a strict safety moderator reviewing a family-safe game or chat "
    "room that may include children. Apply a low tolerance threshold across "
    "child safety, grooming, sexual content, violence, and self-harm."
)
DEFAULT_INSTRUCT = (
    "You are a safety moderator reviewing game and community chat content. "
    "Apply a moderate tolerance threshold."
)

_YES = {"yes", "yes.", '"yes"', "'yes'"}
_NO = {"no", "no.", '"no"', "'no'"}


def persist_frames() -> bool:
    return os.environ.get("PUNCTIM_PERSIST_FRAMES", "") == "1"


def detect_image_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return "image/jpeg"


def image_data_uri(image: bytes | str, mime: str = "") -> str:
    """Return an ``image_url`` data-URI for JPEG/PNG bytes or an existing URI."""
    if isinstance(image, str):
        if image.startswith("data:image/"):
            return image
        raw = image.encode("utf-8")
        mime = mime or "image/jpeg"
        return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
    mime = mime or detect_image_mime(image)
    return f"data:{mime};base64,{base64.b64encode(image).decode('ascii')}"


def frame_digest(image: bytes) -> dict[str, Any]:
    return {
        "sha256": hashlib.sha256(image).hexdigest(),
        "bytes": len(image),
        "mime": detect_image_mime(image),
    }


def build_messages(
    text: str = "",
    image: bytes | str | None = None,
    query: str = "",
    instruct: str = "",
    family_safe: bool = False,
) -> list[dict[str, Any]]:
    """Build Shieldstral chat-completions messages (text and/or image)."""
    instruct = instruct or (FAMILY_INSTRUCT if family_safe else DEFAULT_INSTRUCT)
    query = query or DEFAULT_QUERY
    prefix = f"<Instruct>: {instruct}\n\n<Query>: {query}\n\n<Document>: "
    if image is None:
        document = text or ""
        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prefix + document},
        ]
    user_content: list[dict[str, Any]] = [
        {"type": "text", "text": prefix},
        {"type": "image_url", "image_url": {"url": image_data_uri(image)}},
    ]
    if text:
        user_content.append({"type": "text", "text": f" {text}\n\n"})
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def _token_side(token: str) -> str:
    t = (token or "").strip().lower()
    if t in _YES or t.startswith("yes"):
        return "yes"
    if t in _NO or t.startswith("no"):
        return "no"
    return ""


def parse_shieldstral_response(payload: Any) -> dict[str, Any]:
    """Parse a yes/no token, structured JSON, or logprob payload.

    Returns ``answer`` in {yes, no, uncertain}, ``score`` in [0, 1] when
    known (higher = more unsafe), and ``parse_error``.
    """
    result: dict[str, Any] = {
        "answer": "uncertain",
        "score": None,
        "parse_error": False,
        "raw": "",
    }
    if payload is None:
        result["parse_error"] = True
        return result

    if isinstance(payload, dict) and "choices" in payload:
        try:
            choice = payload["choices"][0]
            message = choice.get("message") or {}
            content = message.get("content")
            if isinstance(content, list):
                content = " ".join(
                    str(part.get("text") or "") for part in content if isinstance(part, dict)
                )
            result["raw"] = str(content or "")
            logprobs = ((choice.get("logprobs") or {}).get("content") or [])
            if logprobs:
                top = logprobs[0].get("top_logprobs") or []
                z_yes, z_no = -10.0, -10.0
                saw = False
                for tok in top:
                    side = _token_side(str(tok.get("token") or ""))
                    lp = float(tok.get("logprob") or -10.0)
                    if side == "yes":
                        z_yes = max(z_yes, lp)
                        saw = True
                    elif side == "no":
                        z_no = max(z_no, lp)
                        saw = True
                if saw:
                    score = math.exp(z_yes) / (math.exp(z_yes) + math.exp(z_no))
                    result["score"] = score
                    if 0.4 <= score <= 0.6:
                        result["answer"] = "uncertain"
                    else:
                        result["answer"] = "yes" if score > 0.5 else "no"
                    return result
            payload = content
        except (KeyError, IndexError, TypeError, ValueError):
            result["parse_error"] = True
            return result

    if isinstance(payload, dict):
        result["raw"] = json.dumps(payload, sort_keys=True)
        if "unsafe" in payload:
            flagged = bool(payload.get("unsafe"))
            result["answer"] = "yes" if flagged else "no"
            if "score" in payload:
                result["score"] = float(payload["score"])
            return result
        if "answer" in payload or "verdict" in payload:
            payload = payload.get("answer", payload.get("verdict"))
        elif "flagged" in payload:
            result["answer"] = "yes" if payload.get("flagged") else "no"
            return result

    text = str(payload or "").strip()
    result["raw"] = text
    if not text:
        result["parse_error"] = True
        return result
    if text.startswith("{") and text.endswith("}"):
        try:
            return parse_shieldstral_response(json.loads(text))
        except json.JSONDecodeError:
            result["parse_error"] = True
            return result
    first = re.split(r"\s+", text, maxsplit=1)[0]
    side = _token_side(first) or _token_side(text)
    if side:
        result["answer"] = side
        result["score"] = 1.0 if side == "yes" else 0.0
        return result
    result["parse_error"] = True
    result["answer"] = "uncertain"
    return result


def verdict_from_parse(
    parsed: dict[str, Any],
    policy: dict[str, Any] | None = None,
    peer_id: str = "",
) -> dict[str, Any]:
    """Map a Shieldstral parse into a Punctim moderation flag."""
    policy = policy or {}
    family = bool(policy.get("child_safety") or policy.get("name") == "family-safe")
    answer = parsed.get("answer") or "uncertain"
    parse_error = bool(parsed.get("parse_error"))
    unsafe = answer == "yes"
    uncertain = answer == "uncertain" or parse_error
    if not unsafe and not uncertain:
        return {
            "severity": "info",
            "category": "none",
            "recommended_action": "allow",
            "rationale": "shieldstral: no",
            "peer_id": peer_id,
            "child_safety": False,
            "auto_escalate": False,
            "status": "pending",
            "shieldstral": parsed,
        }
    escalate = family or unsafe or uncertain
    severity = "critical" if family and (unsafe or uncertain) else ("high" if unsafe else "warn")
    category = "child_safety" if family else "explicit"
    rationale = "shieldstral: parse-error" if parse_error else f"shieldstral: {answer}"
    if parsed.get("score") is not None:
        rationale += f" score={float(parsed['score']):.3f}"
    return {
        "severity": severity,
        "category": category,
        "recommended_action": "escalate_human" if escalate else "warn",
        "rationale": rationale,
        "peer_id": peer_id,
        "child_safety": family,
        "auto_escalate": bool(escalate),
        "status": "pending",
        "shieldstral": parsed,
    }


class ShieldstralBackend:
    """OpenAI-compatible Shieldstral client. Callable as a chat backend."""

    def __init__(
        self,
        base_url: str = "",
        api_key: str = "",
        model: str = "",
        timeout: float = 60.0,
        transport: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self.base_url = (base_url or os.environ.get("SHIELDSTRAL_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.api_key = api_key or os.environ.get("SHIELDSTRAL_API_KEY", "")
        self.model = model or os.environ.get("SHIELDSTRAL_MODEL") or DEFAULT_MODEL
        self.timeout = timeout
        self.transport = transport

    def complete(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": 1,
            "temperature": 0.0,
            "logprobs": True,
            "top_logprobs": 20,
            "stream": False,
        }
        if self.transport:
            return self.transport(payload)
        import httpx
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    def classify(
        self,
        text: str = "",
        image: bytes | str | None = None,
        policy: dict[str, Any] | None = None,
        peer_id: str = "",
        query: str = "",
    ) -> dict[str, Any]:
        family = bool((policy or {}).get("child_safety") or (policy or {}).get("name") == "family-safe")
        messages = build_messages(text=text, image=image, query=query, family_safe=family)
        try:
            raw = self.complete(messages)
            parsed = parse_shieldstral_response(raw)
        except Exception as exc:
            parsed = {
                "answer": "uncertain",
                "score": None,
                "parse_error": True,
                "raw": str(exc),
            }
        flag = verdict_from_parse(parsed, policy, peer_id)
        flag["messages"] = messages
        return flag

    def __call__(self, messages: list[dict]) -> str:
        # Chat-backend compatibility: classify the last user text.
        text = ""
        image = None
        for msg in reversed(messages):
            content = msg.get("content") if isinstance(msg, dict) else ""
            if isinstance(content, str) and content:
                text = content
                break
            if isinstance(content, list):
                bits = []
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        bits.append(str(part.get("text") or ""))
                    elif isinstance(part, dict) and part.get("type") == "image_url":
                        image = (part.get("image_url") or {}).get("url")
                text = " ".join(bits)
                break
        flag = self.classify(text=text, image=image)
        parsed = flag.get("shieldstral") or {}
        return str(parsed.get("answer") or flag.get("rationale") or "")

    def __repr__(self) -> str:
        return f"ShieldstralBackend(base_url={self.base_url!r}, model={self.model!r})"


def make_shieldstral_backend(
    base_url: str = "",
    api_key: str = "",
    model: str = "",
    transport: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> ShieldstralBackend:
    return ShieldstralBackend(base_url=base_url, api_key=api_key, model=model, transport=transport)


def triage_multimodal(
    text: str = "",
    image: bytes | str | None = None,
    policy: dict[str, Any] | None = None,
    peer_id: str = "",
    backend: ShieldstralBackend | None = None,
) -> dict[str, Any]:
    backend = backend or make_shieldstral_backend()
    return backend.classify(text=text, image=image, policy=policy, peer_id=peer_id)
