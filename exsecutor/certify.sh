#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-3.0-only
# Copyright (C) 2026 DeMoD LLC.
#
# Certify the in-tree Exsecutor DeModFrame codec against THIS repo's live
# Documentation/golden_vectors.json — the same 246-vector certificate every
# other binding is held to (109 encode + 137 syndrome), plus the anchors and
# the affine laws. Also certifies the 32-byte SuperPack container against
# Documentation/superpack_vectors.json, runs mutation checks, and (when a C
# compiler and the upstream verification shim are available) repeats the
# wire certificate through `--emitte c`.
#
#   exsecutor/certify.sh
#
# Toolchain, in order of preference:
#   $EXSC / $FASMG        explicit paths
#   exsc / fasmg on PATH
#   nix build .#exsc      the pinned upstream compiler (needs nix)
#   nix build .#fasmg     the pinned assembler when fasmg is not on PATH
# Missing toolchain SKIPS (exit 0) locally and FAILS under
# PUNCTIM_REQUIRE_EXSECUTOR=1.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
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
    echo "building the pinned Exsecutor compiler (nix build .#exsc) ..." >&2
    if nix build "$ROOT#exsc" --no-link --print-out-paths >"$WORK/p" 2>"$WORK/nixlog"; then
      EXSC="$(cat "$WORK/p")/bin/exsc"
    else
      sed 's/^/  /' "$WORK/nixlog" >&2 || true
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
    echo "building the pinned fasmg assembler (nix build .#fasmg) ..." >&2
    if nix build "$ROOT#fasmg" --no-link --print-out-paths >"$WORK/fasmg" 2>"$WORK/fasmglog"; then
      FASMG="$(cat "$WORK/fasmg")/bin/fasmg"
    else
      sed 's/^/  /' "$WORK/fasmglog" >&2 || true
      skip "could not build .#fasmg"
    fi
  else
    skip "no usable fasmg (set \$FASMG); it assembles exsc's output"
  fi
fi
usable "$FASMG" || skip "no usable fasmg (set \$FASMG); it assembles exsc's output"

if [ -z "${INCLUDE:-}" ] || [ ! -d "${INCLUDE:-/nonexistent}" ]; then
  if command -v nix >/dev/null 2>&1 \
     && nix build "$ROOT#fasmg-x86" --no-link --print-out-paths >"$WORK/inc" 2>"$WORK/inclog"; then
    INCLUDE="$(cat "$WORK/inc")"
    export INCLUDE
  else
    skip "no \$INCLUDE for fasmg's macro package and could not build .#fasmg-x86"
  fi
fi

VEC="${PUNCTIM_GOLDEN_VECTORS:-$ROOT/Documentation/golden_vectors.json}"
[ -f "$VEC" ] || { echo "FAIL: no certificate at $VEC" >&2; exit 1; }
export PUNCTIM_GOLDEN_VECTORS="$VEC"
SPVEC="${PUNCTIM_SUPERPACK_VECTORS:-$ROOT/Documentation/superpack_vectors.json}"
[ -f "$SPVEC" ] || { echo "FAIL: no SuperPack certificate at $SPVEC" >&2; exit 1; }
export PUNCTIM_SUPERPACK_VECTORS="$SPVEC"

echo "exsc:    $EXSC"
echo "fasmg:   $FASMG"
echo "vectors: $VEC"

build_fasmg() {  # build_fasmg OUTBIN SOURCES...
  local outbin="$1"; shift
  "$EXSC" aedifica --hospes x86_64-linux "$@" -o "$WORK/u.asm" >"$WORK/exsclog" 2>&1 \
    || { echo "FAIL: exsc refused the unit:" >&2; sed 's/^/  /' "$WORK/exsclog" >&2; exit 1; }
  "$FASMG" "$WORK/u.asm" "$outbin" >"$WORK/asmlog" 2>&1 \
    || { echo "FAIL: fasmg could not assemble exsc's output:" >&2; sed 's/^/  /' "$WORK/asmlog" >&2; exit 1; }
  chmod +x "$outbin"
}

# ── 246-vector wire certificate ──────────────────────────────────────────────
build_fasmg "$WORK/e.bin" \
    "$HERE/demodframe.exsc" "$HERE/codex.exsc" "$HERE/probatio.exsc"

"$WORK/e.bin" >"$WORK/out" 2>"$WORK/err" \
  || { echo "FAIL: the certifier exited non-zero:" >&2; sed 's/^/  /' "$WORK/err" >&2; exit 1; }
[ -s "$WORK/err" ] && { echo "FAIL: the certifier wrote to stderr:" >&2; sed 's/^/  /' "$WORK/err" >&2; exit 1; }

"$WORK/e.bin" >"$WORK/out2" 2>/dev/null
cmp -s "$WORK/out" "$WORK/out2" \
  || { echo "FAIL: two runs wrote different streams (determinism)" >&2; exit 1; }

python3 "$HERE/expecta.py" --compara "$WORK/out"
echo "Exsecutor DeModFrame codec: certified against $(basename "$VEC")"

# ── mutation checks (certificate must discriminate) ──────────────────────────
mutate_and_expect_fail() {
  local name="$1" file="$2" expr="$3"
  local dir="$WORK/mut-$name"
  mkdir -p "$dir"
  cp "$HERE/demodframe.exsc" "$HERE/codex.exsc" "$HERE/probatio.exsc" "$dir/"
  sed -i "$expr" "$dir/$file"
  if ! "$EXSC" aedifica --hospes x86_64-linux \
        "$dir/demodframe.exsc" "$dir/codex.exsc" "$dir/probatio.exsc" \
        -o "$dir/u.asm" >"$dir/exsc.log" 2>&1; then
    echo "FAIL: mutant $name did not compile" >&2
    sed 's/^/  /' "$dir/exsc.log" >&2
    exit 1
  fi
  "$FASMG" "$dir/u.asm" "$dir/u.bin" >"$dir/asm.log" 2>&1
  chmod +x "$dir/u.bin"
  set +e
  "$dir/u.bin" >"$dir/out" 2>/dev/null
  python3 "$HERE/expecta.py" --compara "$dir/out" >"$dir/cmp.log" 2>&1
  local rc=$?
  set -e
  if [ "$rc" -eq 0 ]; then
    echo "FAIL: mutant $name still certified 246/246 (certificate did not discriminate)" >&2
    exit 1
  fi
  echo "mutant $name: fails as required"
}

mutate_and_expect_fail polynomial codex.exsc 's/0x1021/0x1020/'
mutate_and_expect_fail endian demodframe.exsc 's/numerus: u16:maior/numerus: u16:minor/'
python3 - "$HERE" "$WORK" <<'PY'
import pathlib, sys
here, work = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
src = (here / "demodframe.exsc").read_text()
old = "    versio:  u4\n    genus:   u4\n"
new = "    genus:   u4\n    versio:  u4\n"
if old not in src:
    sys.stderr.write("FAIL: versio/genus declaration lines moved; nibble mutant cannot be applied\n")
    sys.exit(1)
(work / "nibble-decl.exsc").write_text(src.replace(old, new, 1))
PY
mkdir -p "$WORK/mut-nibble2"
cp "$WORK/nibble-decl.exsc" "$WORK/mut-nibble2/demodframe.exsc"
cp "$HERE/codex.exsc" "$HERE/probatio.exsc" "$WORK/mut-nibble2/"
"$EXSC" aedifica --hospes x86_64-linux \
    "$WORK/mut-nibble2/demodframe.exsc" "$WORK/mut-nibble2/codex.exsc" "$WORK/mut-nibble2/probatio.exsc" \
    -o "$WORK/mut-nibble2/u.asm" >"$WORK/mut-nibble2/exsc.log" 2>&1
"$FASMG" "$WORK/mut-nibble2/u.asm" "$WORK/mut-nibble2/u.bin" >/dev/null
chmod +x "$WORK/mut-nibble2/u.bin"
set +e
"$WORK/mut-nibble2/u.bin" >"$WORK/mut-nibble2/out" 2>/dev/null
python3 "$HERE/expecta.py" --compara "$WORK/mut-nibble2/out" >"$WORK/mut-nibble2/cmp.log" 2>&1
nibble_rc=$?
set -e
if [ "$nibble_rc" -eq 0 ]; then
  echo "FAIL: nibble-swap mutant still certified 246/246" >&2
  exit 1
fi
echo "mutant nibble-swap: fails as required"

# ── SuperPack certificate ────────────────────────────────────────────────────
build_fasmg "$WORK/sp.bin" \
    "$HERE/demodframe.exsc" "$HERE/codex.exsc" "$HERE/superpack.exsc" "$HERE/superpack_probatio.exsc"
python3 "$HERE/expecta_superpack.py" --stdin | "$WORK/sp.bin" >"$WORK/sp.out"
python3 "$HERE/expecta_superpack.py" --compara "$WORK/sp.out"
echo "Exsecutor SuperPack: certified against $(basename "$SPVEC")"

# ── frame pre-digest (pure parser in front of the watch officer) ─────────────
build_fasmg "$WORK/dg.bin" \
    "$HERE/demodframe.exsc" "$HERE/codex.exsc" "$HERE/superpack.exsc" \
    "$HERE/digest.exsc" "$HERE/digest_probatio.exsc"
python3 - "$WORK" "$ROOT" <<'PY'
import pathlib, subprocess, sys
work, root = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
sys.path.insert(0, str(root / "python" / "MCP"))
from wirelab_core import encode
frame = encode(3, 0x1234, 1, 0xFFFF, b"\xde\xad\xbe\xef", 0)
out = subprocess.check_output([str(work / "dg.bin")], input=frame)
assert len(out) == 8, len(out)
assert out[0] == 0 and out[1] == 3
assert out[2:4] == b"\x12\x34" and out[4:6] == b"\x00\x01"
print("digest: frame fact ok")
bad = bytearray(frame); bad[0] = 0
out = subprocess.check_output([str(work / "dg.bin")], input=bytes(bad))
assert out[0] == 1, out.hex()
print("digest: bad-sync fact ok")
PY

# ── differential fasmg vs --emitte c (optional unless CI requires Exsecutor) ─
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
  "$EXSC" aedifica --hospes x86_64-linux --emitte c \
      "$HERE/demodframe.exsc" "$HERE/codex.exsc" "$HERE/probatio.exsc" \
      -o "$WORK/e.c" >"$WORK/cemit.log" 2>&1 \
    || { echo "FAIL: --emitte c refused the wire unit:" >&2; sed 's/^/  /' "$WORK/cemit.log" >&2; exit 1; }
  "$CC" -std=c11 -O2 -ffp-contract=off -fno-fast-math -Wno-unused-function -Wno-cpp \
      "$WORK/e.c" "$SHIM" -o "$WORK/e-c" \
    || { echo "FAIL: C11 wire unit did not compile" >&2; exit 1; }
  "$WORK/e-c" >"$WORK/c.out"
  python3 "$HERE/expecta.py" --compara "$WORK/c.out" >/dev/null
  cmp -s "$WORK/out" "$WORK/c.out" \
    || { echo "FAIL: fasmg and --emitte c wire streams differ" >&2; exit 1; }
  echo "differential: fasmg and --emitte c streams are byte-identical (246/246)"
else
  echo "SKIP: --emitte c differential (need a C compiler and tests/c/exsrt_shim.c; set \$EXSECUTOR_SRC or \$EXSRT_SHIM)"
fi
