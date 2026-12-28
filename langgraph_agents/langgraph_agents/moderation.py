# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Moderation policy presets and a zero-token deterministic pre-screen.

The pre-screen scores wire anomalies, audio anomalies, and text/transcript
cues before any LLM call. ``info``/``warn`` stay on the triage backend;
``high``/``critical`` and every child-safety flag escalate. Default mode is
human-in-the-loop advisory: actions are recommended, not executed.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

SEVERITIES = ("info", "warn", "high", "critical")
ACTIONS = (
    "allow", "log", "warn", "rate_limit", "mute", "kick", "quarantine", "escalate_human",
)

# Defensive cue lists for operator screening. These are detection patterns,
# not instructions for producing harmful content.
_PII = re.compile(
    r"(\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b|"
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b|"
    r"\b(?:snap(?:chat)?|discord|telegram|whatsapp|kik)\b)",
    re.I,
)
_OFF_PLATFORM = re.compile(
    r"\b(?:add me on|dm me|text me|meet me|don't tell|do not tell|"
    r"keep this secret|our secret|send pics?|send photos?)\b",
    re.I,
)
_GROOMING = re.compile(
    r"\b(?:how old are you|are you alone|don't tell your parents|"
    r"do not tell your parents|delete this chat)\b",
    re.I,
)
_HARASS = re.compile(
    r"\b(?:kill yourself|kys|stupid kid|nobody likes you)\b",
    re.I,
)
_EXPLICIT = re.compile(r"\b(?:nsfw|explicit|porn)\b", re.I)
_SCAM = re.compile(r"\b(?:free nitro|gift card|click this link|verify your account)\b", re.I)
_IMPERSONATE = re.compile(r"\b(?:i am the admin|official support|moderator here)\b", re.I)

PRESETS: dict[str, dict[str, Any]] = {
    "family-safe": {
        "name": "family-safe",
        "description": "Strict preset for networks that include children.",
        "child_safety": True,
        "auto_escalate": ["high", "critical"],
        "flood_frames": 6,
        "categories": [
            "child_safety", "pii", "off_platform", "explicit", "harassment", "flood",
        ],
    },
    "game-server": {
        "name": "game-server",
        "description": "Multiplayer lobby / match watch.",
        "child_safety": False,
        "auto_escalate": ["critical"],
        "flood_frames": 12,
        "categories": [
            "flood", "replay", "seq_gap", "peer_churn", "audio_flood", "toxicity",
        ],
    },
    "chat-community": {
        "name": "chat-community",
        "description": "Community chat watch.",
        "child_safety": False,
        "auto_escalate": ["high", "critical"],
        "flood_frames": 10,
        "categories": [
            "spam", "raid", "harassment", "scam", "impersonation", "pii",
        ],
    },
}


def load_policy(name: str = "", path: str = "") -> dict[str, Any]:
    path = path or os.environ.get("PUNCTIM_MODERATION_POLICY_FILE", "")
    if path:
        raw = Path(path).read_text(encoding="utf-8")
        if path.endswith(".toml"):
            try:
                import tomllib
            except ImportError:  # pragma: no cover
                import tomli as tomllib  # type: ignore
            data = tomllib.loads(raw)
        else:
            data = json.loads(raw)
        base = dict(PRESETS.get(data.get("name", ""), PRESETS["chat-community"]))
        base.update(data)
        return base
    key = name or os.environ.get("PUNCTIM_MODERATION_POLICY", "chat-community")
    if key not in PRESETS:
        raise ValueError(f"unknown moderation policy: {key!r}")
    return dict(PRESETS[key])


def _flag(severity: str, category: str, action: str, rationale: str,
          peer_id: str = "", child_safety: bool = False) -> dict[str, Any]:
    return {
        "severity": severity,
        "category": category,
        "recommended_action": action,
        "rationale": rationale,
        "peer_id": peer_id,
        "child_safety": child_safety,
        "status": "pending",
    }


def screen_text(text: str, policy: dict[str, Any], peer_id: str = "") -> list[dict[str, Any]]:
    flags: list[dict[str, Any]] = []
    if not text:
        return flags
    family = bool(policy.get("child_safety"))
    if _PII.search(text):
        flags.append(_flag(
            "high" if family else "warn", "pii",
            "escalate_human" if family else "warn",
            "possible contact-info or off-platform handle",
            peer_id, child_safety=family,
        ))
    if _OFF_PLATFORM.search(text):
        flags.append(_flag(
            "critical" if family else "high", "off_platform",
            "escalate_human",
            "off-platform lure cue",
            peer_id, child_safety=family,
        ))
    if family and _GROOMING.search(text):
        flags.append(_flag(
            "critical", "child_safety", "escalate_human",
            "child-safety cue",
            peer_id, child_safety=True,
        ))
    if _HARASS.search(text):
        flags.append(_flag("high", "harassment", "mute", "harassment cue", peer_id))
    if _EXPLICIT.search(text):
        flags.append(_flag(
            "high" if family else "warn", "explicit",
            "quarantine" if family else "warn",
            "explicit-content cue", peer_id, child_safety=family,
        ))
    if policy.get("name") == "chat-community" and _SCAM.search(text):
        flags.append(_flag("high", "scam", "warn", "scam or link-flood cue", peer_id))
    if policy.get("name") == "chat-community" and _IMPERSONATE.search(text):
        flags.append(_flag("high", "impersonation", "escalate_human", "impersonation cue", peer_id))
    return flags


def screen_digest(summary: str, policy: dict[str, Any]) -> list[dict[str, Any]]:
    flags: list[dict[str, Any]] = []
    flood = int(policy.get("flood_frames", 10))
    if "dup=" in summary:
        dups = sum(int(x) for x in re.findall(r"dup=(\d+)", summary))
        if dups:
            flags.append(_flag("warn", "replay", "rate_limit", f"duplicate frames: {dups}"))
    if "gap=" in summary:
        gaps = sum(int(x) for x in re.findall(r"gap=(\d+)", summary))
        if gaps:
            flags.append(_flag("warn", "seq_gap", "log", f"sequence gaps: {gaps}"))
    peer_m = re.search(r"peers=(\d+)", summary)
    peers = int(peer_m.group(1)) if peer_m else len(re.findall(r"^PEER ", summary, re.M))
    if peers >= flood:
        flags.append(_flag("high", "flood", "rate_limit", f"peer/frame flood ({peers})"))
    if "bad=" in summary:
        bad = int(re.search(r"bad=(\d+)", summary).group(1)) if re.search(r"bad=(\d+)", summary) else 0
        if bad:
            flags.append(_flag("high", "tamper", "escalate_human", f"invalid frames: {bad}"))
    return flags


def screen_audio(events: list[dict[str, Any]], policy: dict[str, Any]) -> list[dict[str, Any]]:
    flags: list[dict[str, Any]] = []
    for ev in events:
        kind = ev.get("kind")
        peer = str(ev.get("peer_id", ""))
        if kind == "mic_spam":
            flags.append(_flag("high", "audio_flood", "mute", "mic-spam / audio flood", peer))
        elif kind == "clipping":
            flags.append(_flag("warn", "audio_flood", "warn", "sustained clipping", peer))
    return flags


def route_backend(flags: list[dict[str, Any]], policy: dict[str, Any]) -> str:
    """Return 'escalate' or 'triage' for the LLM hop. No tokens spent here."""
    escalate_on = set(policy.get("auto_escalate") or [])
    for flag in flags:
        if flag.get("child_safety") or flag.get("severity") in escalate_on:
            return "escalate"
        if flag.get("severity") in ("high", "critical") and policy.get("child_safety"):
            return "escalate"
    return "triage"


def audit_record(policy: dict[str, Any], flag: dict[str, Any]) -> dict[str, Any]:
    rec = dict(flag)
    rec["policy"] = policy.get("name", "")
    rec.setdefault("status", "pending")
    rec.setdefault("recommended_action", "log")
    return rec
