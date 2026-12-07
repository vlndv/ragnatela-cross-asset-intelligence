"""Offline-only R6.5 protocol inspection and receipt validation."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from ragnatela.r6_5_live_ab import R65Protocol, validate_owner_authorization


def _protocol(arguments: argparse.Namespace) -> R65Protocol:
    return R65Protocol(arguments.candidate_commit, arguments.candidate_tree)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate_commit")
    parser.add_argument("candidate_tree")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("fingerprint")
    subparsers.add_parser("schedule")
    validate = subparsers.add_parser("validate-receipt")
    validate.add_argument("receipt", type=Path)
    validate.add_argument("run_id")
    validate.add_argument("state_root", type=Path)
    validate.add_argument("evidence_root", type=Path)
    arguments = parser.parse_args()
    protocol = _protocol(arguments)
    if arguments.command == "fingerprint":
        print(protocol.fingerprint)
        return 0
    if arguments.command == "schedule":
        print(json.dumps(protocol.payload(), indent=2, sort_keys=True))
        return 0
    receipt = json.loads(arguments.receipt.read_text(encoding="utf-8"))
    digest = validate_owner_authorization(
        receipt,
        protocol=protocol,
        run_id=arguments.run_id,
        state_root=arguments.state_root,
        evidence_root=arguments.evidence_root,
        now=datetime.now(UTC),
    )
    print(digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
