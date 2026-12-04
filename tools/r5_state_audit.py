"""Sanitized reproducible audit of an R5 observatory database."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from ragnatela.canonical import canonical_json_bytes
from ragnatela.intelligence_snapshot import build_intelligence_snapshot
from ragnatela.market_memory import MarketMemory
from ragnatela.observatory_contracts import iso, utc
from ragnatela.observatory_storage import ObservatoryStore


def audit(database: Path, *, started_at: datetime, finished_at: datetime) -> dict[str, object]:
    start = utc(started_at)
    finish = utc(finished_at)
    before = start - timedelta(microseconds=1)
    with ObservatoryStore.open_read_only(database.resolve()) as store:
        tables = (
            "observations", "relationships", "graph_nodes", "graph_edges", "prospective_events",
            "prospective_outcomes", "provider_requests", "collection_runs", "data_gaps",
            "observation_revisions", "event_state_history", "operational_alerts",
        )
        counts = {
            table: int(store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for table in tables
        }
        run_counts = dict(store.connection.execute(
            """SELECT COUNT(*) AS cycles,
            COALESCE(SUM(inserted_count),0) AS inserted,
            COALESCE(SUM(duplicate_count),0) AS duplicates,
            COALESCE(SUM(failure_count),0) AS failures
            FROM collection_runs WHERE started_at>=? AND started_at<=?""",
            (iso(start), iso(finish)),
        ).fetchone())
        accepted = int(store.connection.execute(
            "SELECT COUNT(*) FROM observations WHERE receipt_timestamp>=? AND receipt_timestamp<=?",
            (iso(start), iso(finish)),
        ).fetchone()[0])
        authentic = int(store.connection.execute(
            """SELECT COUNT(*) FROM observations
            WHERE receipt_timestamp>=? AND receipt_timestamp<=? AND source!='RAGNATELA_DERIVED'""",
            (iso(start), iso(finish)),
        ).fetchone()[0])
        cursor_rows = store.connection.execute(
            "SELECT provider,stream,cursor,updated_at FROM provider_cursors ORDER BY provider,stream"
        ).fetchall()
        cursors = [{
            "provider": row["provider"],
            "stream": row["stream"],
            "cursor_sha256": sha256(str(row["cursor"]).encode("utf-8")).hexdigest(),
            "updated_at": row["updated_at"],
        } for row in cursor_rows]
        requests = dict(store.connection.execute(
            """SELECT COUNT(*) AS requests,COALESCE(SUM(bytes_received),0) AS bytes_received,
            COALESCE(SUM(CASE WHEN outcome NOT IN ('SUCCESS','NOT_MODIFIED') THEN 1 ELSE 0 END),0)
                AS failures
            FROM provider_requests WHERE started_at>=? AND started_at<=?""",
            (iso(start), iso(finish)),
        ).fetchone())
        expenditure = store.connection.execute(
            """SELECT estimated_expenditure_usd FROM provider_requests
            WHERE started_at>=? AND started_at<=?""",
            (iso(start), iso(finish)),
        ).fetchall()
        invalid_times = {
            "receipt_before_first_available": int(store.connection.execute(
                "SELECT COUNT(*) FROM observations WHERE receipt_timestamp<first_available_timestamp"
            ).fetchone()[0]),
            "availability_before_source_time": int(store.connection.execute(
                "SELECT COUNT(*) FROM observations WHERE first_available_timestamp<source_timestamp"
            ).fetchone()[0]),
        }
        graph_orphans = int(store.connection.execute(
            """SELECT COUNT(*) FROM graph_edges g LEFT JOIN relationships r
            ON r.record_id=g.relationship_record_id
            WHERE g.relationship_record_id IS NOT NULL AND r.record_id IS NULL"""
        ).fetchone()[0])
        missing_provenance = 0
        for row in store.connection.execute("SELECT source_observation_ids_json FROM relationships"):
            if not json.loads(row[0]):
                missing_provenance += 1
        before_visible = len(MarketMemory(store).snapshot_observations(
            valid_as_of=finish, known_at=before
        ))
        current_one = build_intelligence_snapshot(
            store, valid_as_of=finish, known_at=finish, generated_at=finish
        )
        current_two = build_intelligence_snapshot(
            store, valid_as_of=finish, known_at=finish, generated_at=finish
        )
        latest = [dict(row) for row in store.connection.execute(
            """SELECT instrument,MAX(source_timestamp) AS latest_source_timestamp,
            COUNT(*) AS records FROM observations GROUP BY instrument ORDER BY instrument"""
        )]
        outcome_counts = {
            str(row["status"]): int(row["count"])
            for row in store.connection.execute(
                "SELECT status,COUNT(*) AS count FROM prospective_outcomes GROUP BY status"
            )
        }
        report = {
            "schema": "RAGNATELA_R5_SANITIZED_STATE_AUDIT_V1",
            "window": {"started_at": iso(start), "finished_at": iso(finish)},
            "integrity": store.integrity_check(),
            "counts": counts,
            "window_collection": run_counts,
            "window_accepted_records": accepted,
            "window_authentic_records": authentic,
            "window_derived_records": accepted - authentic,
            "provider_requests": requests,
            "estimated_expenditure_usd": format(sum(
                (Decimal(str(row[0])) for row in expenditure),
                start=Decimal(0),
            ), "f") if expenditure else "0",
            "cursors": cursors,
            "invalid_timestamp_ordering": invalid_times,
            "graph_orphan_relationship_references": graph_orphans,
            "relationships_without_source_provenance": missing_provenance,
            "records_visible_before_window": before_visible,
            "snapshot_fingerprint": current_one["deterministic_fingerprint"],
            "snapshot_deterministic": (
                current_one["deterministic_fingerprint"] == current_two["deterministic_fingerprint"]
            ),
            "latest_by_instrument": latest,
            "outcome_counts": outcome_counts,
            "service_status": store.service_status(),
        }
    report["audit_fingerprint"] = sha256(canonical_json_bytes(report)).hexdigest()
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--started-at", required=True)
    parser.add_argument("--finished-at", required=True)
    args = parser.parse_args()
    print(json.dumps(audit(
        args.database,
        started_at=datetime.fromisoformat(args.started_at),
        finished_at=datetime.fromisoformat(args.finished_at),
    ), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
