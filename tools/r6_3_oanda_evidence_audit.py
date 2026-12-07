"""Read-only reconstruction of exhausted OANDA request chains from R6 evidence."""

from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _duration_ms(started_at: str, finished_at: str) -> float:
    return round((_parse(finished_at) - _parse(started_at)).total_seconds() * 1000, 3)


def reconstruct(database: Path) -> dict[str, Any]:
    resolved = Path(database).expanduser().resolve()
    connection = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only=ON")
        failed_runs = connection.execute(
            """SELECT * FROM collection_runs
            WHERE provider='OANDA_PRACTICE_CANDLES' AND status='FAILED'
            ORDER BY started_at"""
        ).fetchall()
        incidents: list[dict[str, Any]] = []
        for failed_run in failed_runs:
            run = dict(failed_run)
            request_rows = [
                dict(row)
                for row in connection.execute(
                    """SELECT request_id,endpoint_class,http_method,started_at,finished_at,
                    outcome,status_code,record_count,bytes_received,retry_count,rate_limit_state,
                    estimated_expenditure_usd,data_quality,details_json
                    FROM provider_requests
                    WHERE provider='OANDA_PRACTICE_CANDLES' AND started_at>=? AND finished_at<=?
                    ORDER BY started_at""",
                    (run["started_at"], run["finished_at"]),
                )
            ]
            for request in request_rows:
                request["duration_ms"] = _duration_ms(
                    request["started_at"], request["finished_at"]
                )
                request["instrument"] = str(request["endpoint_class"]).removeprefix(
                    "INSTRUMENT_CANDLES_"
                )
                request["granularity"] = "M5_FROM_FROZEN_PROVIDER_IMPLEMENTATION"
                request["sanitized_endpoint"] = (
                    f"/v3/instruments/{request['instrument']}/candles"
                )
                request["provider_correlation_id"] = "NOT_RECORDED"
                request["response_headers"] = "NOT_RECORDED"
                request["connection_reuse_evidence"] = "NEW_CONNECTION_PER_REQUEST_FROM_CODE"
                request["timeout_classification"] = (
                    "HTTP_504_RESPONSE_BEFORE_10_SECOND_CLIENT_TIMEOUT"
                    if request["status_code"] == 504
                    else "NOT_APPLICABLE"
                )
            attempts: list[dict[str, Any]] = []
            previous_finished: str | None = None
            for attempt_number in sorted({int(row["retry_count"]) for row in request_rows}):
                rows = [row for row in request_rows if int(row["retry_count"]) == attempt_number]
                first_started = min(str(row["started_at"]) for row in rows)
                last_finished = max(str(row["finished_at"]) for row in rows)
                retry_delay = (
                    None
                    if previous_finished is None
                    else round((_parse(first_started) - _parse(previous_finished)).total_seconds(), 6)
                )
                attempts.append(
                    {
                        "attempt_number": attempt_number,
                        "first_started_at": first_started,
                        "last_finished_at": last_finished,
                        "observed_delay_after_prior_attempt_seconds": retry_delay,
                        "requests": rows,
                    }
                )
                previous_finished = last_finished
            gaps = [
                dict(row)
                for row in connection.execute(
                    "SELECT * FROM data_gaps WHERE provider='OANDA_PRACTICE_CANDLES' AND started_at=?",
                    (run["started_at"],),
                )
            ]
            for gap in gaps:
                gap["recovery_after_failed_run_seconds"] = (
                    None
                    if gap["ended_at"] is None
                    else round(
                        (_parse(gap["ended_at"]) - _parse(run["finished_at"])).total_seconds(), 6
                    )
                )
            later_success = connection.execute(
                """SELECT started_at,finished_at FROM collection_runs
                WHERE provider='OANDA_PRACTICE_CANDLES' AND status='SUCCESS' AND started_at>?
                ORDER BY started_at LIMIT 1""",
                (run["finished_at"],),
            ).fetchone()
            incidents.append(
                {
                    "collection_run": run,
                    "attempts": attempts,
                    "gap": gaps[0] if gaps else None,
                    "next_successful_collection": dict(later_success) if later_success else None,
                    "circuit_state_after_failure": "CLOSED_WITH_ONE_FAILED_COLLECTION_CYCLE",
                    "circuit_state_basis": (
                        "The breaker increments once per exhausted collection cycle, opens after five, "
                        "and the next successful cycle resets it."
                    ),
                }
            )
        return {
            "schema": "RAGNATELA_R6_3_OANDA_EVIDENCE_RECONSTRUCTION_V1",
            "database": str(resolved),
            "access_mode": "SQLITE_URI_MODE_RO_QUERY_ONLY",
            "incident_count": len(incidents),
            "incidents": incidents,
        }
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    arguments = parser.parse_args()
    print(json.dumps(reconstruct(arguments.database), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
