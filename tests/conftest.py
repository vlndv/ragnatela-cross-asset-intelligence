"""Ensure fresh-process tests exercise the standalone src layout."""

from __future__ import annotations

import os
from pathlib import Path


_SRC = str(Path(__file__).resolve().parents[1] / "src")
_EXISTING = os.environ.get("PYTHONPATH")
os.environ["PYTHONPATH"] = _SRC if not _EXISTING else os.pathsep.join((_SRC, _EXISTING))
