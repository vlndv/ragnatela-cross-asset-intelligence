"""Reproduce the R6.4 localhost-only HTTPS transport A/B comparison."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from types import ModuleType


def _qualification_module() -> ModuleType:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "src"))
    path = root / "tests" / "test_r6_4_persistent_https.py"
    specification = importlib.util.spec_from_file_location("r6_4_persistent_https_fixture", path)
    if specification is None or specification.loader is None:
        raise RuntimeError("unable to load the R6.4 qualification fixture")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    specification.loader.exec_module(module)
    return module


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--requests", type=int, default=10)
    arguments = parser.parse_args()
    if not 1 <= arguments.requests <= 100:
        raise ValueError("request count must be between 1 and 100")
    with tempfile.TemporaryDirectory(prefix="ragnatela-r6-4-ab-") as temporary:
        result = _qualification_module().run_offline_ab(Path(temporary), arguments.requests)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
