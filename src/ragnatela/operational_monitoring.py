"""Deterministic local health classification and deduplicated alerts."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

from ragnatela.canonical import canonical_json_bytes
from ragnatela.observatory_contracts import iso, utc
from ragnatela.observatory_storage import ObservatoryStore

HEALTH_STATES = frozenset(
    {
        "HEALTHY",
        "DEGRADED",
        "SOURCE_UNAVAILABLE",
        "MARKET_CLOSED",
        "STALE",
        "RECOVERING",
        "SUSPENDED",
        "STOPPED",
        "CRASHED",
        "OWNERSHIP_LOST",
        "UNKNOWN",
    }
)


def classify_operational_health(
    store: ObservatoryStore,
    *,
    now: datetime,
    heartbeat_stale_seconds: int = 120,
) -> dict[str, Any]:
    """Classify operational state from durable signals, never process existence alone."""
    moment = utc(now)
    service = store.service_status()
    durable_state = str(service.get("state", "UNKNOWN"))
    state = str(service.get("effective_state", durable_state))
    signals: dict[str, Any] = {
        "collector_state": durable_state,
        "effective_state": state,
        "ownership": service.get("ownership"),
    }
    if state == "CRASHED":
        return {"status": "CRASHED", "signals": signals}
    if state == "OWNERSHIP_LOST":
        return {"status": "OWNERSHIP_LOST", "signals": signals}
    if state == "STALE":
        return {"status": "STALE", "signals": signals}
    if state in {"NOT_STARTED", "STOPPED"}:
        return {"status": "STOPPED", "signals": signals}
    if state == "SUSPENDED":
        return {"status": "SUSPENDED", "signals": signals}
    if state in {"RECOVERING", "STOP_REQUESTED", "FINAL_CHECKPOINT"}:
        return {"status": "RECOVERING", "signals": signals}
    heartbeat_raw = service.get("heartbeat_at")
    if not heartbeat_raw:
        return {"status": "UNKNOWN", "signals": signals}
    heartbeat = datetime.fromisoformat(str(heartbeat_raw))
    heartbeat_age = max(0.0, (moment - heartbeat).total_seconds())
    signals["heartbeat_age_seconds"] = heartbeat_age
    if heartbeat_age > heartbeat_stale_seconds:
        return {"status": "STALE", "signals": signals}
    open_gaps = [
        dict(row)
        for row in store.connection.execute(
            "SELECT reason FROM data_gaps WHERE ended_at IS NULL ORDER BY recorded_at"
        )
    ]
    signals["open_gap_count"] = len(open_gaps)
    if open_gaps:
        reasons = {str(row["reason"]).upper() for row in open_gaps}
        if reasons and all("CLOSED" in reason for reason in reasons):
            return {"status": "MARKET_CLOSED", "signals": signals}
        return {"status": "SOURCE_UNAVAILABLE", "signals": signals}
    failures = int(
        store.connection.execute("SELECT COUNT(*) FROM collection_runs WHERE status='FAILED'").fetchone()[0]
    )
    metrics = dict(service.get("metrics") or {})
    signals.update({"failed_collection_runs": failures, "queue_backlog": metrics.get("queue_backlog", 0)})
    if failures or int(metrics.get("queue_backlog", 0)):
        return {"status": "DEGRADED", "signals": signals}
    return {"status": "HEALTHY", "signals": signals}


def evaluate_operational_health(
    store: ObservatoryStore,
    *,
    now: datetime,
    heartbeat_stale_seconds: int = 120,
    minimum_disk_free_bytes: int = 1_073_741_824,
    database_path: Path | None = None,
    cursor_stale_seconds: int = 28_800,
    backup_path: Path | None = None,
    backup_stale_seconds: int = 86_400,
    maximum_wal_bytes: int = 134_217_728,
    maximum_database_bytes: int | None = None,
) -> list[dict[str, Any]]:
    moment = utc(now)
    alerts: list[dict[str, Any]] = []
    status = store.service_status()
    effective_state = status.get("effective_state", status["state"])
    if effective_state in {"NOT_STARTED", "STOPPED"}:
        alerts.append(_alert("COLLECTOR_STOPPED", "CRITICAL", moment, {"state": effective_state}))
    elif effective_state in {"CRASHED", "STALE", "OWNERSHIP_LOST", "UNKNOWN"}:
        alerts.append(
            _alert(
                "COLLECTOR_OWNERSHIP_UNSAFE",
                "CRITICAL",
                moment,
                {
                    "state": effective_state,
                    "ownership": status.get("ownership"),
                },
            )
        )
    elif "heartbeat_at" in status:
        heartbeat = datetime.fromisoformat(str(status["heartbeat_at"]))
        age = (moment - heartbeat).total_seconds()
        if age > heartbeat_stale_seconds:
            alerts.append(_alert("STALE_HEARTBEAT", "CRITICAL", moment, {"age_seconds": age}))
    recent = iso(moment - timedelta(hours=1))
    failures = int(
        store.connection.execute(
            """SELECT COUNT(*) FROM provider_requests
        WHERE started_at>=? AND outcome NOT IN ('SUCCESS','NOT_MODIFIED')""",
            (recent,),
        ).fetchone()[0]
    )
    if failures >= 3:
        alerts.append(_alert("REPEATED_PROVIDER_FAILURE", "WARNING", moment, {"failure_count": failures}))
    open_gaps = int(
        store.connection.execute("SELECT COUNT(*) FROM data_gaps WHERE ended_at IS NULL").fetchone()[0]
    )
    if open_gaps:
        alerts.append(_alert("EXCESSIVE_DATA_GAPS", "WARNING", moment, {"gap_count": open_gaps}))
    if store.integrity_check() != "ok":
        alerts.append(_alert("DATABASE_INTEGRITY_FAILURE", "CRITICAL", moment, {}))
    pending = int(
        store.connection.execute(
            "SELECT COUNT(*) FROM prospective_outcomes WHERE status='PENDING' AND matures_at<=?",
            (iso(moment),),
        ).fetchone()[0]
    )
    if pending:
        alerts.append(
            _alert(
                "PERSISTENT_QUEUE_BACKLOG",
                "WARNING",
                moment,
                {
                    "queue": "prospective_outcomes",
                    "count": pending,
                },
            )
        )
    metrics = dict(status.get("metrics") or {})
    queue_backlog = int(metrics.get("queue_backlog", 0))
    queue_limit = max(1, int(metrics.get("queue_limit", 1)))
    if queue_backlog >= queue_limit:
        alerts.append(
            _alert(
                "PERSISTENT_QUEUE_BACKLOG",
                "CRITICAL",
                moment,
                {
                    "queue": "collector",
                    "count": queue_backlog,
                    "limit": queue_limit,
                },
            )
        )
    stale_cursor_cutoff = iso(moment - timedelta(seconds=cursor_stale_seconds))
    stalled = int(
        store.connection.execute(
            "SELECT COUNT(*) FROM provider_cursors WHERE updated_at<?", (stale_cursor_cutoff,)
        ).fetchone()[0]
    )
    if stalled:
        alerts.append(_alert("STALLED_CURSOR", "WARNING", moment, {"cursor_count": stalled}))
    if database_path:
        resolved_database = Path(database_path).resolve()
        free = shutil.disk_usage(resolved_database.parent).free
        if free < minimum_disk_free_bytes:
            alerts.append(_alert("DISK_EXHAUSTION_RISK", "CRITICAL", moment, {"free_bytes": free}))
        wal = resolved_database.with_name(resolved_database.name + "-wal")
        wal_bytes = wal.stat().st_size if wal.is_file() else 0
        if wal_bytes > maximum_wal_bytes:
            alerts.append(
                _alert(
                    "EXCESSIVE_WAL_GROWTH",
                    "WARNING",
                    moment,
                    {
                        "wal_bytes": wal_bytes,
                        "maximum_wal_bytes": maximum_wal_bytes,
                    },
                )
            )
        if (
            maximum_database_bytes is not None
            and resolved_database.is_file()
            and resolved_database.stat().st_size > maximum_database_bytes
        ):
            alerts.append(
                _alert(
                    "EXCESSIVE_DATABASE_GROWTH",
                    "WARNING",
                    moment,
                    {
                        "database_bytes": resolved_database.stat().st_size,
                        "maximum_database_bytes": maximum_database_bytes,
                    },
                )
            )
    if backup_path:
        backup = Path(backup_path).resolve()
        if not backup.is_file():
            alerts.append(_alert("BACKUP_FAILURE", "CRITICAL", moment, {"reason": "BACKUP_MISSING"}))
        else:
            age = moment.timestamp() - backup.stat().st_mtime
            if age > backup_stale_seconds:
                alerts.append(
                    _alert(
                        "BACKUP_FAILURE",
                        "WARNING",
                        moment,
                        {
                            "reason": "BACKUP_STALE",
                            "age_seconds": age,
                        },
                    )
                )
    return alerts


def persist_alerts(store: ObservatoryStore, alerts: list[dict[str, Any]]) -> int:
    """Persist one row per active incident type and resolve absent incidents."""
    store._write_guard()
    active_ids = {str(alert["alert_id"]) for alert in alerts}
    with store.transaction() as conn:
        if active_ids:
            placeholders = ",".join("?" for _ in active_ids)
            conn.execute(
                f"UPDATE operational_alerts SET status='RESOLVED' "
                f"WHERE status='OPEN' AND alert_id NOT IN ({placeholders})",
                tuple(sorted(active_ids)),
            )
        else:
            conn.execute("UPDATE operational_alerts SET status='RESOLVED' WHERE status='OPEN'")
        inserted = 0
        for alert in alerts:
            existing = conn.execute(
                "SELECT status FROM operational_alerts WHERE alert_id=?", (alert["alert_id"],)
            ).fetchone()
            if existing is None:
                conn.execute(
                    "INSERT INTO operational_alerts VALUES(?,?,?,?,?,?)",
                    (
                        alert["alert_id"],
                        alert["alert_type"],
                        alert["severity"],
                        alert["detected_at"],
                        alert["status"],
                        canonical_json_bytes(alert["evidence"]).decode("utf-8"),
                    ),
                )
                inserted += 1
            elif existing["status"] == "RESOLVED":
                conn.execute(
                    """UPDATE operational_alerts SET severity=?,detected_at=?,status='OPEN',evidence_json=?
                    WHERE alert_id=?""",
                    (
                        alert["severity"],
                        alert["detected_at"],
                        canonical_json_bytes(alert["evidence"]).decode("utf-8"),
                        alert["alert_id"],
                    ),
                )
                inserted += 1
            else:
                conn.execute(
                    "UPDATE operational_alerts SET evidence_json=? WHERE alert_id=?",
                    (canonical_json_bytes(alert["evidence"]).decode("utf-8"), alert["alert_id"]),
                )
        return inserted


def _alert(alert_type: str, severity: str, detected_at: datetime, evidence: dict[str, Any]) -> dict[str, Any]:
    scope = str(evidence.get("queue", "GLOBAL"))
    identity = {"schema": "RAGNATELA_OPERATIONAL_INCIDENT_V1", "alert_type": alert_type, "scope": scope}
    return {
        "alert_type": alert_type,
        "severity": severity,
        "detected_at": iso(detected_at),
        "evidence": json.loads(canonical_json_bytes(evidence)),
        "alert_id": sha256(canonical_json_bytes(identity)).hexdigest(),
        "status": "OPEN",
    }


__all__ = [
    "HEALTH_STATES",
    "classify_operational_health",
    "evaluate_operational_health",
    "persist_alerts",
]
