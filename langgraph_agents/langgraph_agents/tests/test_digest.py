# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Parser / digester output and anomaly detection."""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_ROOT / "python" / "MCP"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from digest import Digester, compact_fact, digest_stream, parse_unit  # noqa: E402
from superpack import pack  # noqa: E402
from wirelab_core import encode  # noqa: E402


def test_parse_valid_frame():
    w = encode(3, 0x1234, 1, 0xFFFF, b"\xde\xad\xbe\xef", 0xABC)
    fact = parse_unit(w)
    assert fact["ok"] and fact["seq"] == 0x1234 and fact["src"] == 1
    assert compact_fact(fact).startswith("F t=3")


def test_parse_crc_anomaly():
    w = bytearray(encode(0, 1, 2, 3, b"abcd", 0))
    w[16] ^= 1
    fact = parse_unit(bytes(w))
    assert not fact["ok"] and fact["flag"]
    assert "CRC" in fact["reason"] or "crc" in fact["reason"].lower() or "CRC" in compact_fact(fact) or "A " in compact_fact(fact)


def test_superpack_digest():
    a = encode(0, 1, 2, 3, b"aaaa", 1)
    b = encode(1, 2, 2, 3, b"bbbb", 2)
    fact = parse_unit(pack(a, b))
    assert fact["kind"] == "super" and fact["ok"]
    assert fact["a"]["seq"] == 1 and fact["b"]["seq"] == 2


def test_duplicate_and_gap_flags():
    d = Digester()
    d.feed(encode(0, 1, 9, 1, b"xxxx", 0))
    dup = d.feed(encode(0, 1, 9, 1, b"xxxx", 0))
    assert dup["ok"]
    gap = d.feed(encode(0, 20, 9, 1, b"xxxx", 0))
    summary = d.summary()
    assert "DIGEST" in summary
    assert "dup=1" in summary
    assert "gap=1" in summary
    assert "duplicate" in summary or "seq-gap" in summary
    assert gap["seq"] == 20


def test_digest_stream_mixed():
    a = encode(0, 1, 1, 2, b"aaaa", 0)
    b = encode(0, 2, 1, 2, b"bbbb", 0)
    blob = pack(a, b) + encode(3, 3, 1, 2, b"cccc", 0)
    dig, facts = digest_stream(blob)
    assert facts[0]["kind"] == "super"
    assert dig.ok == 3
    text = dig.summary()
    assert "ok=3" in text
    # healthy rollup stays short
    assert len(text) < 400
