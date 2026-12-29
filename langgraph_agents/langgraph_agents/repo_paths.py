# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Locate the Punctim checkout (or PUNCTIM_ROOT) from an installed package."""
from __future__ import annotations

import os
from pathlib import Path


def punctim_root() -> Path:
    env = os.environ.get("PUNCTIM_ROOT", "").strip()
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "python" / "MCP" / "wirelab_core.py").is_file():
            return parent
    return here.parents[2]
