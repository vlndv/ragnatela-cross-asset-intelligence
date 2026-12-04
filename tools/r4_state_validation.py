"""Bounded operational validation for a private RAGNATELA state database."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from ragnatela.api import create_app
from ragnatela.intelligence_snapshot import build_intelligence_snapshot
from ragnatela.observatory_storage import ObservatoryStore


def _api_read(database: Path, token: str, now: datetime) -> tuple[int, float]:
    app = create_app(database_path=database, api_token=token, clock=lambda: now)
    receipt: list[str] = []
    started = time.perf_counter()
    body = b"".join(app({
        "REQUEST_METHOD": "GET", "PATH_INFO": "/v1/intelligence/latest",
        "QUERY_STRING": "", "REMOTE_ADDR": "127.0.0.1",
        "HTTP_AUTHORIZATION": f"Bearer {token}",
    }, lambda status, _headers: receipt.append(status)))
    elapsed = (time.perf_counter() - started) * 1000
    payload = json.loads(body)
    if not receipt[0].startswith("200") or "deterministic_fingerprint" not in payload:
        raise RuntimeError("API validation failed")
    return len(body), elapsed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--backup", type=Path, required=True)
    args = parser.parse_args()
    database = args.database.resolve()
    backup = args.backup.resolve()
    if not database.is_file():
        raise FileNotFoundError(database)
    now = datetime.now(UTC)
    with ObservatoryStore(database) as store:
        snapshot_one = build_intelligence_snapshot(store, valid_as_of=now, known_at=now, generated_at=now)
        snapshot_two = build_intelligence_snapshot(store, valid_as_of=now, known_at=now, generated_at=now)
        counts = {table: int(store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                  for table in ("observations", "relationships", "graph_nodes", "graph_edges",
                                "provider_requests", "data_gaps", "prospective_events")}
        source_counts = {str(row["source"]): int(row["count"]) for row in store.connection.execute(
            "SELECT source,COUNT(*) AS count FROM observations GROUP BY source ORDER BY source"
        )}
        request_outcomes = {str(row["outcome"]): int(row["count"]) for row in store.connection.execute(
            "SELECT outcome,COUNT(*) AS count FROM provider_requests GROUP BY outcome ORDER BY outcome"
        )}
        integrity = store.integrity_check()
        store.backup(backup)
    with tempfile.TemporaryDirectory(prefix="ragnatela-r4-restore-") as directory:
        restored = Path(directory) / "restored.sqlite3"
        ObservatoryStore.restore(backup=backup, destination=restored)
        with ObservatoryStore.open_read_only(restored) as store:
            restore_integrity = store.integrity_check()
            restored_observations = len(store.observations(limit=10_000))
    token = "ephemeral-validation-token"
    with ThreadPoolExecutor(max_workers=4) as executor:
        reads = list(executor.map(lambda _: _api_read(database, token, now), range(20)))
    result = {
        "schema": "RAGNATELA_R4_OPERATIONAL_VALIDATION_V1",
        "database_bytes": database.stat().st_size,
        "backup_bytes": backup.stat().st_size,
        "backup_sha256": hashlib.sha256(backup.read_bytes()).hexdigest(),
        "disk_free_bytes": shutil.disk_usage(database.parent).free,
        "counts": counts,
        "source_counts": source_counts,
        "request_outcomes": request_outcomes,
        "integrity": integrity,
        "restore_integrity": restore_integrity,
        "restored_observation_count": restored_observations,
        "snapshot_deterministic": snapshot_one["deterministic_fingerprint"] == snapshot_two["deterministic_fingerprint"],
        "concurrent_api_reads": len(reads),
        "api_response_bytes": reads[0][0],
        "api_latency_ms_min": round(min(row[1] for row in reads), 3),
        "api_latency_ms_mean": round(sum(row[1] for row in reads) / len(reads), 3),
        "api_latency_ms_max": round(max(row[1] for row in reads), 3),
    }
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
