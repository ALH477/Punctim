# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Token-efficient DeMoDFrame / SuperPack pre-digest for the watch officer.

The certified codec validates structure. This layer classifies units,
tracks per-peer counters, sequence gaps, duplicates, and bursts, and
emits compact facts. Ordinary healthy frames collapse into a one-line
rollup unless they trip a threshold.
"""
from __future__ import annotations

import os
import sys
from collections import defaultdict
from typing import Any

from langgraph_agents.repo_paths import punctim_root

_ROOT = punctim_root()
sys.path.insert(0, str(_ROOT / "python" / "MCP"))

from wirelab_core import FRAME_LEN, FRAME_TYPES, decode, syndrome  # noqa: E402

SUPER_LEN = 32
SUPER_TAG = 0x15


def _thresholds() -> dict[str, int]:
    return {
        "burst": int(os.environ.get("PUNCTIM_DIGEST_BURST", "8")),
        "gap": int(os.environ.get("PUNCTIM_DIGEST_GAP", "4")),
        "keep_normal": int(os.environ.get("PUNCTIM_DIGEST_KEEP_NORMAL", "0")),
    }


def is_superpack(buf: bytes) -> bool:
    return len(buf) >= 2 and buf[0] == 0xD3 and buf[1] == SUPER_TAG


def parse_unit(buf: bytes) -> dict[str, Any]:
    """Classify one 17-byte frame or 32-byte SuperPack."""
    if len(buf) == SUPER_LEN and is_superpack(buf):
        sys.path.insert(0, str(_ROOT / "python" / "MCP"))
        from superpack import unpack
        try:
            a, b = unpack(buf)
            return {
                "kind": "super",
                "ok": True,
                "a": parse_unit(a),
                "b": parse_unit(b),
            }
        except Exception as exc:
            return {"kind": "super", "ok": False, "reason": str(exc), "flag": True}
    if len(buf) != FRAME_LEN:
        return {"kind": "bad", "ok": False, "reason": "length", "len": len(buf), "flag": True}
    syn = syndrome(buf)
    try:
        fields = decode(buf)
    except ValueError as exc:
        return {
            "kind": "anomaly",
            "ok": False,
            "reason": str(exc),
            "syndrome": syn,
            "flag": True,
        }
    return {
        "kind": "frame",
        "ok": True,
        "type": fields["frame_type"],
        "type_name": FRAME_TYPES.get(fields["frame_type"], "?"),
        "seq": fields["seq"],
        "src": fields["src"],
        "dst": fields["dst"],
        "ts": fields["ts_us"],
        "flag": False,
    }


class Digester:
    """Stateful, deterministic digest over a stream of units."""

    def __init__(self) -> None:
        self.peers: dict[int, dict[str, int]] = defaultdict(
            lambda: {"n": 0, "dup": 0, "gap": 0, "last_seq": -1, "burst": 0}
        )
        self.ok = 0
        self.bad = 0
        self.supers = 0
        self.flags: list[str] = []

    def feed(self, buf: bytes) -> dict[str, Any]:
        fact = parse_unit(buf)
        th = _thresholds()
        if fact.get("kind") == "super" and fact.get("ok"):
            self.supers += 1
            self.feed_fact(fact["a"], th)
            self.feed_fact(fact["b"], th)
            return fact
        self.feed_fact(fact, th)
        return fact

    def feed_fact(self, fact: dict[str, Any], th: dict[str, int] | None = None) -> None:
        th = th or _thresholds()
        if not fact.get("ok"):
            self.bad += 1
            self.flags.append(compact_fact(fact))
            return
        if fact.get("kind") != "frame":
            return
        self.ok += 1
        src = int(fact["src"])
        peer = self.peers[src]
        peer["n"] += 1
        last = peer["last_seq"]
        seq = int(fact["seq"])
        if last >= 0:
            if seq == last:
                peer["dup"] += 1
                fact["flag"] = True
                fact["reason"] = "duplicate"
                self.flags.append(compact_fact(fact))
            elif seq > last + th["gap"]:
                peer["gap"] += 1
                fact["flag"] = True
                fact["reason"] = f"seq-gap {last}->{seq}"
                self.flags.append(compact_fact(fact))
        peer["last_seq"] = seq
        peer["burst"] += 1
        if peer["burst"] >= th["burst"]:
            fact["flag"] = True
            fact["reason"] = f"burst {peer['burst']}"
            self.flags.append(compact_fact(fact))
            peer["burst"] = 0

    def summary(self) -> str:
        """Compact LLM context: rollup plus flagged events only."""
        th = _thresholds()
        lines = [
            f"DIGEST ok={self.ok} bad={self.bad} super={self.supers} peers={len(self.peers)}"
        ]
        for src, peer in sorted(self.peers.items()):
            lines.append(
                f"PEER {src:04x} n={peer['n']} dup={peer['dup']} gap={peer['gap']}"
            )
        if self.flags:
            lines.append("FLAGS")
            lines.extend(self.flags[-16:])
        elif th["keep_normal"]:
            lines.append("FLAGS none")
        return "\n".join(lines)


def compact_fact(fact: dict[str, Any]) -> str:
    if fact.get("kind") == "frame" and fact.get("ok"):
        extra = f" {fact['reason']}" if fact.get("reason") else ""
        return (
            f"F t={fact['type']} seq={fact['seq']:04x} "
            f"src={fact['src']:04x} dst={fact['dst']:04x}{extra}"
        )
    if fact.get("kind") == "super":
        return f"S ok={int(bool(fact.get('ok')))} {fact.get('reason', '')}".strip()
    return f"A {fact.get('reason', 'bad')} syn={fact.get('syndrome', '-')}"


def digest_stream(blob: bytes) -> tuple[Digester, list[dict[str, Any]]]:
    d = Digester()
    facts = []
    i = 0
    while i < len(blob):
        if i + 2 <= len(blob) and blob[i] == 0xD3 and blob[i + 1] == SUPER_TAG and i + SUPER_LEN <= len(blob):
            facts.append(d.feed(blob[i:i + SUPER_LEN]))
            i += SUPER_LEN
        else:
            facts.append(d.feed(blob[i:i + FRAME_LEN]))
            i += FRAME_LEN
    return d, facts
