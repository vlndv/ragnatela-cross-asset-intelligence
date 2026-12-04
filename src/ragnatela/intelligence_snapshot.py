"""Deterministic, external-consumer intelligence snapshots."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ragnatela.market_memory import MarketMemory
from ragnatela.observatory_contracts import fingerprint, iso, utc
from ragnatela.observatory_storage import ObservatoryStore

SNAPSHOT_SCHEMA = "RAGNATELA_CROSS_ASSET_INTELLIGENCE_V1"


def build_intelligence_snapshot(store: ObservatoryStore, *, valid_as_of: datetime,
                                known_at: datetime, generated_at: datetime | None = None,
                                mode: str = "HISTORICAL_INTELLIGENCE") -> dict[str, Any]:
    valid = utc(valid_as_of)
    known = utc(known_at)
    if known < valid:
        raise ValueError("known-at cutoff cannot precede valid-as-of time")
    if mode not in {"CURRENT_INTELLIGENCE", "HISTORICAL_INTELLIGENCE", "RETROSPECTIVE_ANALYSIS"}:
        raise ValueError("unsupported intelligence mode")
    observations = MarketMemory(store).snapshot_observations(valid_as_of=valid, known_at=known)
    latest: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for row in observations:
        key = (str(row["instrument"]), str(row["source"]), str(row["timeframe"]), str(row["price_basis"]))
        latest[key] = row
    summaries = [latest[key] for key in sorted(latest)]
    relationships = store.relationships(as_of=known, limit=10_000)
    relationships = [row for row in relationships if row["as_of"] <= iso(valid)]
    graph = store.graph_snapshot(valid_at=valid, known_at=known)
    gaps = [row for row in store.gaps(end=valid, limit=10_000) if row["recorded_at"] <= iso(known)]
    stable = {
        "schema_version": SNAPSHOT_SCHEMA,
        "mode": mode,
        "valid_as_of": iso(valid),
        "known_at": iso(known),
        "observation_summaries": summaries,
        "relationship_summaries": relationships,
        "graph_references": [edge["edge_id"] for edge in graph["edges"]],
        "missing_data_inventory": gaps,
        "qualification": {
            "engineering": "RESEARCH_ONLY",
            "scientific": "NO_DEFENSIBLE_CANDIDATE",
            "causal_claim": False,
        },
    }
    digest = fingerprint(SNAPSHOT_SCHEMA, stable)
    return {
        **stable,
        "snapshot_id": digest,
        "deterministic_fingerprint": digest,
        "generated_at": iso(generated_at) if generated_at else None,
    }


__all__ = ["SNAPSHOT_SCHEMA", "build_intelligence_snapshot"]
