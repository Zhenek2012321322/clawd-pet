"""Silent 1-click GUI launcher for Clawd Desktop Pet (no console window)."""

from __future__ import annotations

import os
import sys

# Ensure project directory is on sys.path regardless of working directory
_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from main import run_app  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(run_app())
