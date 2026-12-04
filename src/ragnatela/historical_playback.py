"""Point-in-time reconstruction from recorded observatory state."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ragnatela.observatory_contracts import iso
from ragnatela.observatory_storage import ObservatoryStore


def replay_interval(store: ObservatoryStore, *, start: datetime, end: datetime,
                    known_at: datetime | None = None) -> dict[str, Any]:
    if end < start:
        raise ValueError("playback end precedes start")
    knowledge_cutoff = end if known_at is None else known_at
    if knowledge_cutoff < end:
        raise ValueError("known-at cutoff cannot precede playback end")
    observations = store.observations(start=start, end=end, available_as_of=knowledge_cutoff)
    relationships = [
        row for row in store.relationships(as_of=knowledge_cutoff, limit=10_000)
        if start <= datetime.fromisoformat(row["as_of"]) <= end
    ]
    graph = store.graph_snapshot(valid_at=end, known_at=knowledge_cutoff)
    gaps = [row for row in store.gaps(start=start, end=end, limit=10_000)
            if datetime.fromisoformat(row["recorded_at"]) <= knowledge_cutoff]
    instruments = sorted({row["instrument"] for row in observations})
    missing = [instrument for instrument in instruments if not any(
        row["instrument"] == instrument and row["quality"] == "QUALIFIED" for row in observations
    )]
    return {
        "schema": "RAGNATELA_HISTORICAL_PLAYBACK_V1",
        "start": iso(start),
        "end": iso(end),
        "known_at": iso(knowledge_cutoff),
        "mode": "AS_RECORDED_POINT_IN_TIME",
        "observations": observations,
        "relationships": relationships,
        "graph": graph,
        "data_gaps": gaps,
        "missing_or_unqualified_instruments": missing,
        "retrospective_recomputation": False,
    }


__all__ = ["replay_interval"]
