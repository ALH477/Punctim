#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-3.0-only
# Copyright (C) 2026 DeMoD LLC.
"""Build SuperPack certification stdin/stdout from Documentation/superpack_vectors.json.

  expecta_superpack.py --stdin     write concatenated A||B pairs
  expecta_superpack.py --compara OUT
                                   compare the driver's stream to the certificate
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VECTORS = os.environ.get(
    "PUNCTIM_SUPERPACK_VECTORS",
    os.path.join(HERE, "..", "Documentation", "superpack_vectors.json"))


def load():
    with open(VECTORS, "r", encoding="utf-8") as fh:
        cert = json.load(fh)
    cases = cert["cases"]
    assert cert["super_len"] == 32 and cert["core_len"] == 14
    assert cert["anchors"]["zero_core_joint_crc"] == 0x5B75
    return cases


def stdin_bytes():
    out = bytearray()
    for case in load():
        a = bytes.fromhex(case["a"])
        b = bytes.fromhex(case["b"])
        assert len(a) == 17 and len(b) == 17
        out += a + b
    return bytes(out)


def expected_stdout():
    out = bytearray()
    for case in load():
        a = bytes.fromhex(case["a"])
        b = bytes.fromhex(case["b"])
        sp = bytes.fromhex(case["super"])
        assert len(sp) == 32
        out += sp + a + b + b"\x00"
    return bytes(out)


def compara(path):
    with open(path, "rb") as fh:
        got = fh.read()
    want = expected_stdout()
    cases = load()
    rec = 32 + 17 + 17 + 1
    ok = True
    good = 0
    if len(got) != len(want):
        print("MISMATCH SuperPack stream is %d bytes, expected %d" % (len(got), len(want)))
        ok = False
    n = min(len(got), len(want)) // rec
    for i in range(len(cases)):
        sl = got[i * rec:(i + 1) * rec]
        exp = want[i * rec:(i + 1) * rec]
        if sl == exp:
            good += 1
        else:
            ok = False
            print("MISMATCH superpack case %d" % i)
            print("  got:      %s" % sl.hex())
            print("  expected: %s" % exp.hex())
    print("superpack: %d/%d cases" % (good, len(cases)))
    # zero-core joint CRC anchor: first case's packed CRC
    if cases:
        sp0 = bytes.fromhex(cases[0]["super"])
        # find the all-zero-core pair if present; otherwise check the pinned case 0 CRC field
        joint = int.from_bytes(sp0[30:32], "big")
        print("superpack case0 joint CRC: 0x%04X" % joint)
    return 0 if ok and good == len(cases) else 1


def main(argv):
    if len(argv) == 2 and argv[1] == "--stdin":
        sys.stdout.buffer.write(stdin_bytes())
        return 0
    if len(argv) == 3 and argv[1] == "--compara":
        return compara(argv[2])
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
