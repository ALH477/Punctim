# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Watch and moderate Punctim / DeMoDFrame networks.

The operator agent inspects 17-byte DeModFrames, records presence and
anomalies in StreamDB, and can ask an LLM (Grok subscription or any
registered backend) to summarize health and propose moderation.

Keys use StreamDB's reverse-trie suffix convention: the attribute you
scan by sits at the END of the key.

  {seq:08d}@{kind}@{thread}@watch     event
  {thread}@live@watch                 live status JSON
  {seq:08d}@{role}@{thread}@chat      chat turn
  {seq:08d}@{status}@{thread}@audit   moderation audit record

The certified DeModFrame codec is imported from python/MCP/wirelab_core.py
and is never mixed with LLM or TUI capabilities.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable

from langgraph_agents.repo_paths import punctim_root

_ROOT = punctim_root()
sys.path.insert(0, str(_ROOT / "python" / "MCP"))
sys.path.insert(0, str(_ROOT / "matrix-bridge"))

from wirelab_core import FRAME_LEN, FRAME_TYPES, decode, syndrome  # noqa: E402

WATCH_SYSTEM = (
    "You are the Punctim network watch officer. You observe DeMoDFrame "
    "traffic, peer presence, CRC/sync anomalies, and mesh health. "
    "Summarize what you see, flag suspicious peers or frames, and propose "
    "moderation actions (observe, flag, isolate). Do not invent frames. "
    "Reply in concise operator language."
)


def default_db_path() -> str:
    return os.environ.get("PUNCTIM_WATCH_DB", "punctim-watch.streamdb")


def open_store(path: str | None = None):
    from streamdb import StreamDB
    return StreamDB(path or default_db_path(), flush_ms=1000)


def inspect_frame(word: bytes) -> dict[str, Any]:
    """Decode one DeModFrame and return an operator event. Never raises."""
    event: dict[str, Any] = {
        "ts": time.time(),
        "kind": "frame",
        "len": len(word),
        "hex": word.hex(),
    }
    if len(word) != FRAME_LEN:
        event.update(kind="anomaly", reason="bad-length", severity="high")
        return event
    syn = syndrome(word)
    try:
        decoded = decode(word)
    except Exception as exc:
        event.update(kind="anomaly", reason=str(exc), syndrome=syn, severity="high")
        return event
    if decoded is None or (isinstance(decoded, dict) and decoded.get("ok") is False):
        event.update(kind="anomaly", reason="decode-refused", syndrome=syn, severity="high")
        return event
    if isinstance(decoded, dict):
        event.update(decoded)
        event["type_name"] = FRAME_TYPES.get(decoded.get("frame_type", -1), "unknown")
    event["syndrome"] = syn
    if syn != 0:
        event.update(kind="anomaly", reason="crc", severity="high")
    return event


class WatchStore:
    """StreamDB-backed event log + chat threads for the watch officer."""

    def __init__(self, db, thread: str = "ops") -> None:
        self.db = db
        self.thread = thread
        self._seq = self._load_seq()

    def _load_seq(self) -> int:
        raw = self.db.get(f"{self.thread}@seq@watch")
        if not raw:
            return 0
        try:
            return int(raw.decode())
        except ValueError:
            return 0

    def _next(self) -> int:
        self._seq += 1
        self.db.insert(f"{self.thread}@seq@watch", str(self._seq).encode())
        return self._seq

    def record(self, event: dict[str, Any]) -> str:
        seq = self._next()
        kind = str(event.get("kind") or "event")
        key = f"{seq:08d}@{kind}@{self.thread}@watch"
        self.db.insert(key, json.dumps(event, sort_keys=True).encode())
        self.db.insert(
            f"{self.thread}@live@watch",
            json.dumps({"seq": seq, "kind": kind, "ts": event.get("ts", time.time())}).encode(),
        )
        return key

    def events(self) -> list[dict[str, Any]]:
        rows = self.db.search(f"@{self.thread}@watch")
        out = []
        for key, val in rows:
            if key.endswith(b"@seq@watch") or key.endswith(b"@live@watch"):
                continue
            try:
                item = json.loads(val.decode())
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            item["_key"] = key.decode()
            out.append(item)
        out.sort(key=lambda e: e.get("_key", ""))
        return out

    def chat_append(self, role: str, text: str) -> None:
        seq = self._next()
        key = f"{seq:08d}@{role}@{self.thread}@chat"
        self.db.insert(key, text.encode())

    def chat_history(self) -> list[dict[str, str]]:
        rows = self.db.search(f"@{self.thread}@chat")
        items = []
        for key, val in rows:
            parts = key.decode().split("@")
            role = parts[1] if len(parts) >= 4 else "user"
            items.append({"key": key.decode(), "role": role, "content": val.decode(errors="replace")})
        items.sort(key=lambda m: m["key"])
        return items

    def audit(self, record: dict[str, Any]) -> str:
        seq = self._next()
        status = str(record.get("status") or "pending")
        key = f"{seq:08d}@{status}@{self.thread}@audit"
        self.db.insert(key, json.dumps(record, sort_keys=True).encode())
        return key

    def audits(self, status: str = "") -> list[dict[str, Any]]:
        suffix = f"@{self.thread}@audit"
        rows = self.db.search(suffix)
        out = []
        for key, val in rows:
            try:
                item = json.loads(val.decode())
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            item["_key"] = key.decode()
            if status and item.get("status") != status:
                continue
            out.append(item)
        out.sort(key=lambda e: e.get("_key", ""))
        return out

    def set_audit_status(self, key: str, status: str) -> None:
        raw = self.db.get(key)
        if not raw:
            raise KeyError(key)
        item = json.loads(raw.decode())
        item["status"] = status
        self.db.insert(key, json.dumps(item, sort_keys=True).encode())

    def snapshot_for_llm(self, limit: int = 20) -> str:
        """Compact digest for the LLM — not a raw frame dump."""
        from langgraph_agents.digest import Digester, compact_fact
        digest = Digester()
        flagged = []
        for ev in self.events()[-limit:]:
            hx = ev.get("hex")
            if hx:
                try:
                    fact = digest.feed(bytes.fromhex(hx))
                except ValueError:
                    continue
                if fact.get("flag") or not fact.get("ok", True):
                    flagged.append(compact_fact(fact if fact.get("kind") != "super" else fact))
            elif ev.get("kind") in ("anomaly", "llm"):
                flagged.append(json.dumps({k: ev[k] for k in ev if k != "_key"}, sort_keys=True))
        text = digest.summary()
        if flagged:
            text += "\nRECENT\n" + "\n".join(flagged[-8:])
        return text


def watch_bytes(store: WatchStore, blob: bytes) -> list[dict[str, Any]]:
    from langgraph_agents.digest import digest_stream
    _digest, facts = digest_stream(blob)
    events = []
    i = 0
    for fact in facts:
        if fact.get("kind") == "super":
            chunk = blob[i:i + 32]
            i += 32
        else:
            chunk = blob[i:i + FRAME_LEN]
            i += FRAME_LEN
        ev = inspect_frame(chunk) if len(chunk) == FRAME_LEN else {
            "ts": time.time(), "kind": fact.get("kind"), "hex": chunk.hex(), "fact": fact,
        }
        ev["digest"] = fact
        store.record(ev)
        events.append(ev)
    return events


def ask_officer(
    store: WatchStore,
    question: str,
    backend: Callable[[list[dict]], str],
) -> str:
    store.chat_append("user", question)
    history = store.chat_history()
    messages = [{"role": "system", "content": WATCH_SYSTEM}]
    messages.append({
        "role": "system",
        "content": "Recent watch events:\n" + store.snapshot_for_llm(),
    })
    for turn in history:
        role = "assistant" if turn["role"] == "agent" else "user"
        messages.append({"role": role, "content": turn["content"]})
    store.record({"ts": time.time(), "kind": "llm", "state": "thinking", "question": question})
    try:
        answer = backend(messages)
    except Exception as exc:
        store.record({"ts": time.time(), "kind": "llm", "state": "error", "error": str(exc)})
        raise
    store.chat_append("agent", answer)
    store.record({"ts": time.time(), "kind": "llm", "state": "answered", "chars": len(answer)})
    return answer
