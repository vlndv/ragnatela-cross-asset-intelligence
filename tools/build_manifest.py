"""Build the deterministic standalone candidate manifest."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "final_manifest.json"


def git(*args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], check=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).stdout


files = []
paths = sorted(path for path in git("ls-files", "-z", "--cached").decode().split("\0") if path)
for path in paths:
    if path == "final_manifest.json":
        continue
    data = git("show", f":{path}")
    files.append(
        {
            "path": path,
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
        }
    )

manifest = {
    "schema_version": "RAGNATELA_FINAL_MANIFEST_V1",
    "generated_date": "2026-12-03",
    "source_commit": "724618f1e19f45a60302737e26d882350b6ddf67",
    "source_qualification": "RAGNATELA_SOURCE_VERIFIED",
    "extraction_qualification": "RAGNATELA_EXTRACTION_PASS",
    "publication_qualification": "RAGNATELA_PUBLICATION_BLOCKED_PENDING_FINAL_TREE_APPROVAL",
    "project_license": "Apache-2.0",
    "owner_declaration_execution": "VERIFIED_BY_AUTHENTICATED_CONVERSATION_PROCEDURE",
    "scientific_classification": "NO_DEFENSIBLE_CANDIDATE",
    "remote_commit_sha": None,
    "files": files,
}
with OUTPUT.open("w", encoding="utf-8", newline="\n") as stream:
    stream.write(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
