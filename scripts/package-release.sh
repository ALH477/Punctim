#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-3.0-only
# Copyright (C) 2026 DeMoD LLC.
#
# Build versioned Punctim release artifacts into dist/ (or --out DIR)
# and write SHA256SUMS.
#
#   scripts/package-release.sh
#   scripts/package-release.sh --version 0.1.0 --out dist
#   scripts/package-release.sh --out /tmp/punctim-dist
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${ROOT}/dist"
VERSION="$(tr -d '[:space:]' < "${ROOT}/libpunctim/VERSION")"
ARCH="$(uname -m)"

usage() {
  echo "usage: scripts/package-release.sh [--version VER] [--out DIR]" >&2
  exit 2
}

while [ $# -gt 0 ]; do
  case "$1" in
    --version)
      [ $# -ge 2 ] || usage
      VERSION="$2"
      shift 2
      ;;
    --out)
      [ $# -ge 2 ] || usage
      OUT="$2"
      shift 2
      ;;
    -h|--help)
      usage
      ;;
    *)
      usage
      ;;
  esac
done

# Accept v0.1.0 or 0.1.0; archive names never include the leading v.
VERSION="${VERSION#v}"
if [ -z "$VERSION" ]; then
  echo "package-release: empty version" >&2
  exit 2
fi

mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

echo "package-release: version=${VERSION} arch=${ARCH} out=${OUT}"

make -C "${ROOT}/libpunctim" VERSION="${VERSION}" all
make -C "${ROOT}/libpunctim/bindings/godot"

# ── libpunctim staged install ───────────────────────────────────────────────
LIB_STAGE="${STAGE}/libpunctim-prefix"
make -C "${ROOT}/libpunctim" VERSION="${VERSION}" install PREFIX=/usr DESTDIR="${LIB_STAGE}"

LIB_NAME="libpunctim-${VERSION}-${ARCH}"
LIB_DIR="${STAGE}/${LIB_NAME}"
mkdir -p "${LIB_DIR}"
cp -a "${LIB_STAGE}/usr/include" "${LIB_DIR}/include"
cp -a "${LIB_STAGE}/usr/lib" "${LIB_DIR}/lib"
cp "${ROOT}/LICENSE" "${LIB_DIR}/LICENSE"
cp "${ROOT}/libpunctim/README.md" "${LIB_DIR}/README.md"
tar -C "${STAGE}" -czf "${OUT}/${LIB_NAME}.tar.gz" "${LIB_NAME}"

# pkg-config smoke test against the staged prefix
export PKG_CONFIG_PATH="${LIB_STAGE}/usr/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
export PKG_CONFIG_SYSROOT_DIR="${LIB_STAGE}"
CFLAGS="$(pkg-config --cflags punctim)"
LIBS="$(pkg-config --libs punctim)"
SMOKE="${STAGE}/punctim_pkgconfig_smoke.c"
cat > "${SMOKE}" <<'EOF'
#include <punctim.h>
int main(void) {
    return PUNCTIM_FRAME_LEN == 17 && PUNCTIM_SUPER_LEN == 32 ? 0 : 1;
}
EOF
# SYSROOT rewrites -I and -L; compile against the staged headers/libs.
# shellcheck disable=SC2086
cc ${CFLAGS} -o "${STAGE}/punctim_pkgconfig_smoke" "${SMOKE}" ${LIBS}
LD_LIBRARY_PATH="${LIB_STAGE}/usr/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
  "${STAGE}/punctim_pkgconfig_smoke"
echo "package-release: pkg-config smoke ok (${CFLAGS} ${LIBS})"
unset PKG_CONFIG_SYSROOT_DIR

# ── Unity UPM ───────────────────────────────────────────────────────────────
UNITY_NAME="punctim-unity-${VERSION}"
UNITY_DIR="${STAGE}/${UNITY_NAME}"
mkdir -p "${UNITY_DIR}"
cp -a "${ROOT}/libpunctim/bindings/unity/." "${UNITY_DIR}/"
cp "${ROOT}/LICENSE" "${UNITY_DIR}/LICENSE"
tar -C "${STAGE}" -czf "${OUT}/${UNITY_NAME}.tgz" "${UNITY_NAME}"

# ── Godot 4.x GDExtension ───────────────────────────────────────────────────
GODOT_NAME="punctim-godot-${VERSION}"
GODOT_DIR="${STAGE}/${GODOT_NAME}"
mkdir -p "${GODOT_DIR}/addons/punctim/bin" "${GODOT_DIR}/examples"
cp "${ROOT}/libpunctim/bindings/godot/punctim.gdextension" \
   "${GODOT_DIR}/addons/punctim/punctim.gdextension"
cp "${ROOT}/libpunctim/bindings/godot/bin/libpunctim_godot.so" \
   "${GODOT_DIR}/addons/punctim/bin/libpunctim_godot.so"
cp "${ROOT}/libpunctim/libpunctim.so" \
   "${GODOT_DIR}/addons/punctim/bin/libpunctim.so"
cp "${ROOT}/libpunctim/bindings/godot/examples/lobby_moderator.gd" \
   "${GODOT_DIR}/examples/lobby_moderator.gd"
cp "${ROOT}/LICENSE" "${GODOT_DIR}/LICENSE"
cp "${ROOT}/libpunctim/bindings/README.md" "${GODOT_DIR}/README.md"
tar -C "${STAGE}" -czf "${OUT}/${GODOT_NAME}.tar.gz" "${GODOT_NAME}"

# ── Unreal Engine 5.x plugin ────────────────────────────────────────────────
UNREAL_NAME="punctim-unreal-${VERSION}"
UNREAL_DIR="${STAGE}/${UNREAL_NAME}"
mkdir -p "${UNREAL_DIR}/Plugins" "${UNREAL_DIR}/include" \
         "${UNREAL_DIR}/Plugins/Punctim/ThirdParty/include" \
         "${UNREAL_DIR}/Plugins/Punctim/ThirdParty/lib/Linux"
cp -a "${ROOT}/libpunctim/bindings/unreal/." "${UNREAL_DIR}/Plugins/Punctim/"
cp "${ROOT}/libpunctim/include/punctim.h" "${UNREAL_DIR}/include/punctim.h"
cp "${ROOT}/libpunctim/include/punctim_opus.h" "${UNREAL_DIR}/include/punctim_opus.h"
cp "${ROOT}/libpunctim/include/punctim.h" \
   "${UNREAL_DIR}/Plugins/Punctim/ThirdParty/include/punctim.h"
cp "${ROOT}/libpunctim/include/punctim_opus.h" \
   "${UNREAL_DIR}/Plugins/Punctim/ThirdParty/include/punctim_opus.h"
cp "${ROOT}/libpunctim/libpunctim.so" \
   "${UNREAL_DIR}/Plugins/Punctim/ThirdParty/lib/Linux/libpunctim.so"
cp "${ROOT}/libpunctim/libpunctim.a" \
   "${UNREAL_DIR}/Plugins/Punctim/ThirdParty/lib/Linux/libpunctim.a"
cp "${ROOT}/LICENSE" "${UNREAL_DIR}/LICENSE"
tar -C "${STAGE}" -czf "${OUT}/${UNREAL_NAME}.tar.gz" "${UNREAL_NAME}"

(
  cd "$OUT"
  sha256sum \
    "${LIB_NAME}.tar.gz" \
    "${UNITY_NAME}.tgz" \
    "${GODOT_NAME}.tar.gz" \
    "${UNREAL_NAME}.tar.gz" \
    > SHA256SUMS
)

echo "package-release: wrote"
ls -l "${OUT}/${LIB_NAME}.tar.gz" \
      "${OUT}/${UNITY_NAME}.tgz" \
      "${OUT}/${GODOT_NAME}.tar.gz" \
      "${OUT}/${UNREAL_NAME}.tar.gz" \
      "${OUT}/SHA256SUMS"
