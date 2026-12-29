#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-3.0-only
# Copyright (C) 2026 DeMoD LLC.
#
# Compile the pure Event Fabric unit (topic match, ACL, envelope framing,
# handshake state machine) and check the self-test driver. When a C compiler
# and the upstream verification shim are available, also require that
# `--emitte c` writes the same stdout as the fasmg binary.
#
# Missing toolchain SKIPS (exit 0) unless PUNCTIM_REQUIRE_EXSECUTOR=1.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

req="${PUNCTIM_REQUIRE_EXSECUTOR:-0}"
skip() {
  if [ "$req" = "1" ]; then echo "FAIL: $1" >&2; exit 1; fi
  echo "SKIP: $1" >&2; exit 0
}
usable() { [ -n "$1" ] && command -v "$1" >/dev/null 2>&1; }

EXSC="${EXSC:-$(command -v exsc || true)}"
usable "$EXSC" || EXSC=""
if [ -z "$EXSC" ]; then
  if command -v nix >/dev/null 2>&1; then
    if nix build "$ROOT#exsc" --no-link --print-out-paths >"$WORK/p" 2>"$WORK/nixlog"; then
      EXSC="$(cat "$WORK/p")/bin/exsc"
    else
      skip "could not build .#exsc"
    fi
  else
    skip "no exsc on PATH and no nix to build one (set \$EXSC)"
  fi
fi
FASMG="${FASMG:-$(command -v fasmg || true)}"
usable "$FASMG" || FASMG=""
if [ -z "$FASMG" ]; then
  if command -v nix >/dev/null 2>&1; then
    if nix build "$ROOT#fasmg" --no-link --print-out-paths >"$WORK/fasmg" 2>"$WORK/fasmglog"; then
      FASMG="$(cat "$WORK/fasmg")/bin/fasmg"
    else
      skip "could not build .#fasmg"
    fi
  else
    skip "no usable fasmg (set \$FASMG)"
  fi
fi
usable "$FASMG" || skip "no usable fasmg (set \$FASMG)"

if [ -z "${INCLUDE:-}" ] || [ ! -d "${INCLUDE:-/nonexistent}" ]; then
  if command -v nix >/dev/null 2>&1 \
     && nix build "$ROOT#fasmg-x86" --no-link --print-out-paths >"$WORK/inc" 2>"$WORK/inclog"; then
    INCLUDE="$(cat "$WORK/inc")"
    export INCLUDE
  else
    skip "no \$INCLUDE for fasmg's macro package"
  fi
fi

UNIT=(
  "$HERE/caput.exsc"
  "$HERE/titulus.exsc"
  "$HERE/concede.exsc"
  "$HERE/nuntium.exsc"
  "$HERE/iunge.exsc"
  "$HERE/probatio.exsc"
)

"$EXSC" aedifica --hospes x86_64-linux "${UNIT[@]}" -o "$WORK/u.asm" \
  >"$WORK/exsclog" 2>&1 \
  || { echo "FAIL: exsc refused the fabric unit:" >&2; sed 's/^/  /' "$WORK/exsclog" >&2; exit 1; }
"$FASMG" "$WORK/u.asm" "$WORK/u.bin" >"$WORK/asmlog" 2>&1 \
  || { echo "FAIL: fasmg could not assemble the fabric unit:" >&2; sed 's/^/  /' "$WORK/asmlog" >&2; exit 1; }
chmod +x "$WORK/u.bin"
"$WORK/u.bin" >"$WORK/out" 2>"$WORK/err" \
  || { echo "FAIL: fabric self-test exited non-zero" >&2; exit 1; }
[ -s "$WORK/err" ] && { echo "FAIL: fabric self-test wrote to stderr" >&2; exit 1; }

python3 - "$WORK/out" <<'PY'
import sys
got = open(sys.argv[1], "rb").read()
# 25 case bytes + trailer 0xA5. Expected values are the verdicts the
# Exsecutor unit itself defines; this list is the oracle.
want = bytes([
    1, 0, 1, 0, 1, 1, 0,          # topic match
    0, 1, 2, 4, 6,                # ACL allow/deny/expiry/issuer/topic
    0, 1,                         # envelope header
    0, 1,                         # handshake framing
    0, 1, 2, 3,                   # client INIT -> HELLO_SENT -> ESTABLISHED -> replay FAILED
    0, 0, 1, 1,                   # nonce tx/rx, replay, skip-ahead
    3,                            # server out-of-order ServerHello
    0xA5,
])
if got != want:
    sys.stderr.write("FAIL: fabric self-test stream mismatch\n")
    sys.stderr.write(" got %s\n want %s\n" % (got.hex(), want.hex()))
    sys.exit(1)
print("fabric self-test: %d cases ok" % (len(want) - 1))
PY

"$WORK/u.bin" >"$WORK/out2"
cmp -s "$WORK/out" "$WORK/out2" || { echo "FAIL: fabric self-test is not deterministic" >&2; exit 1; }

CC="${CC:-$(command -v gcc || command -v cc || true)}"
SHIM="${EXSRT_SHIM:-}"
if [ -z "$SHIM" ]; then
  for cand in \
      "${EXSECUTOR_SRC:-}/tests/c/exsrt_shim.c" \
      "$ROOT/../exsecutor/tests/c/exsrt_shim.c" \
      "/tmp/exsecutor-src/tests/c/exsrt_shim.c"; do
    if [ -n "$cand" ] && [ -f "$cand" ]; then SHIM="$cand"; break; fi
  done
fi
if [ -n "$CC" ] && [ -n "$SHIM" ]; then
  "$EXSC" aedifica --hospes x86_64-linux --emitte c "${UNIT[@]}" -o "$WORK/u.c" \
    >"$WORK/cemit.log" 2>&1 \
    || { echo "FAIL: --emitte c refused the fabric unit:" >&2; sed 's/^/  /' "$WORK/cemit.log" >&2; exit 1; }
  "$CC" -std=c11 -O2 -ffp-contract=off -fno-fast-math -Wno-unused-function -Wno-cpp \
      "$WORK/u.c" "$SHIM" -o "$WORK/u-c" \
    || { echo "FAIL: C11 fabric unit did not compile" >&2; exit 1; }
  "$WORK/u-c" >"$WORK/c.out"
  cmp -s "$WORK/out" "$WORK/c.out" \
    || { echo "FAIL: fasmg and --emitte c fabric streams differ" >&2; exit 1; }
  echo "differential: fasmg and --emitte c fabric streams are byte-identical"
else
  echo "SKIP: --emitte c differential (need a C compiler and tests/c/exsrt_shim.c)"
fi
