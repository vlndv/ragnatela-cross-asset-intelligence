"""Preregistered prospective event/outcome lifecycle."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import json
from typing import Callable

from ragnatela.observatory_contracts import DataQuality, fingerprint
from ragnatela.observatory_storage import ObservatoryStore


OutcomeResolver = Callable[[dict[str, object], int, datetime], tuple[Decimal | None, DataQuality, dict[str, object]]]


def register_event(store: ObservatoryStore, *, event_type: str, observed_at: datetime,
                   available_at: datetime, registered_at: datetime,
                   input_snapshot: dict[str, object], eligibility_version: str,
                   horizons_seconds: tuple[int, ...]) -> str:
    event_id = fingerprint("RAGNATELA_PROSPECTIVE_EVENT_V1", {
        "event_type": event_type,
        "observed_at": observed_at.isoformat(),
        "available_at": available_at.isoformat(),
        "input_snapshot": input_snapshot,
        "eligibility_version": eligibility_version,
        "horizons_seconds": sorted(set(horizons_seconds)),
    })
    store.register_event(
        event_id=event_id, event_type=event_type, observed_at=observed_at,
        available_at=available_at, registered_at=registered_at,
        input_snapshot=input_snapshot, eligibility_version=eligibility_version,
        horizons_seconds=horizons_seconds,
    )
    return event_id


def mature_outcomes(store: ObservatoryStore, *, as_of: datetime,
                    resolver: OutcomeResolver) -> list[dict[str, object]]:
    completed: list[dict[str, object]] = []
    for row in store.pending_outcomes(as_of):
        snapshot = json.loads(str(row["input_snapshot_json"]))
        horizon = int(row["horizon_seconds"])
        value, quality, details = resolver(snapshot, horizon, as_of)
        status = "MATURED" if value is not None else "MISSING"
        store.complete_outcome(
            event_id=str(row["event_id"]), horizon_seconds=horizon,
            evaluated_at=as_of, status=status, value=value, quality=quality,
            details=details,
        )
        completed.append({
            "event_id": row["event_id"], "horizon_seconds": horizon,
            "status": status, "value": None if value is None else format(value, "f"),
            "quality": quality.value,
        })
    return completed


__all__ = ["OutcomeResolver", "mature_outcomes", "register_event"]
