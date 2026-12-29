#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-3.0-only
# Copyright (C) 2026 DeMoD LLC.
#
# Write LAUNCH_KIT-style GitHub Release notes for a Punctim version.
#
#   scripts/release-notes.sh 0.1.0
#   scripts/release-notes.sh v0.1.0 dist/RELEASE_NOTES.md
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${1:-}"
OUT="${2:-}"

if [ -z "$VERSION" ]; then
  echo "usage: scripts/release-notes.sh VERSION [OUTFILE]" >&2
  exit 2
fi

VERSION="${VERSION#v}"
ARCH_HINT="$(uname -m 2>/dev/null || echo '<arch>')"

NOTES="$(cat <<EOF
## Punctim ${VERSION} — libpunctim, engine bindings, Fluxer sidecar

Pre-1.0. Deterministic 17-byte DeModFrame wire plus a local moderation toolset.

### Artifacts
- \`libpunctim-${VERSION}-<arch>.tar.gz\` — headers, \`libpunctim.a\`, \`libpunctim.so\`, \`punctim.pc\`, LICENSE
- \`punctim-unity-${VERSION}.tgz\` — Unity Package Manager package
- \`punctim-godot-${VERSION}.tar.gz\` — Godot 4.x GDExtension, \`.so\`, example
- \`punctim-unreal-${VERSION}.tar.gz\` — Unreal 5.x plugin and headers
- \`SHA256SUMS\`

This workflow built Linux \`${ARCH_HINT}\` native archives. Verify: \`sha256sum -c SHA256SUMS\`

### What ships
- \`libpunctim\` C11: text pre-screen, PCM16 VAD/clipping/mic-spam, DeModFrame/SuperPack digest, policy presets (\`family-safe\`, \`game-server\`, \`chat-community\`)
- Optional Opus helper (\`punctim_opus_*\`) when libopus is present
- Unity / Godot / Unreal bindings on the same ABI
- \`dcf-agent\` CLI + TUI, StreamDB watch store
- Fluxer sidecar: Gateway chat + LiveKit tap, advisory by default
- Three-stage moderation: zero-token pre-screen → local FOSS/Shieldstral → Grok/xAI escalation

### Install
    make -C libpunctim install PREFIX=/usr/local
    pip install ".[all]"
    dcf-agent tui
    scripts/package-release.sh --version ${VERSION} --out dist

Container: \`ghcr.io/alh477/punctim:v${VERSION}\` (and \`:latest\` on version tags).

### Licence
Punctim library and sidecar: LGPL-3.0-only.
Fluxer (separate product): AGPL-3.0, network peer only.

### Known limits
- Pre-1.0
- Unreal plugin is source; compile with your UE5 toolchain
- Godot editor required to load the GDExtension at runtime
- LiveKit Python SDK tap is best-effort; tests use the mock transport
- No wire encryption (export-control posture)

Launch copy: [\`Documentation/LAUNCH_KIT.md\`](https://github.com/ALH477/Punctim/blob/main/Documentation/LAUNCH_KIT.md)
EOF
)"

if [ -n "$OUT" ]; then
  mkdir -p "$(dirname "$OUT")"
  printf '%s\n' "$NOTES" > "$OUT"
  echo "release-notes: wrote ${OUT}"
else
  printf '%s\n' "$NOTES"
fi
