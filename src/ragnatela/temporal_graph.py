"""Relational temporal graph built from append-only analytical evidence."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ragnatela.observatory_contracts import GraphEdge, GraphNode, RelationshipRecord, fingerprint
from ragnatela.observatory_storage import ObservatoryStore

EDGE_TYPE = {
    "CORRELATION": "CORRELATED_WITH",
    "DIVERGENCE": "DIVERGED_FROM",
    "RELATIVE_STRENGTH": "OUTPERFORMED",
    "REGIME": "ASSOCIATED_WITH_REGIME",
    "VOLATILITY": "CORRELATED_WITH",
}


NODE_TYPES = frozenset({
    "INSTRUMENT", "PROVIDER", "OBSERVATION_SERIES", "RELATIONSHIP_CALCULATION",
    "DIVERGENCE_EVENT", "REGIME_OBSERVATION", "RESEARCH_HYPOTHESIS", "RESEARCH_STUDY",
    "FORWARD_OUTCOME",
})
RELATIONSHIP_TYPES = frozenset({
    "CORRELATED_WITH", "DIVERGED_FROM", "OUTPERFORMED", "ASSOCIATED_WITH_REGIME",
    "DERIVED_FROM", "OBSERVED_BY", "REGISTERED_AS_EVENT", "TESTED_IN", "HAS_OUTCOME",
})


def instrument_node(instrument: str, *, at: datetime, recorded_at: datetime | None = None) -> GraphNode:
    return GraphNode(
        node_type="INSTRUMENT", natural_key=instrument, label=instrument,
        valid_from=at, recorded_at=recorded_at or at, attributes={},
    )


def append_relationship_graph(store: ObservatoryStore, record: RelationshipRecord) -> GraphEdge | None:
    left = instrument_node(record.left_instrument, at=record.as_of, recorded_at=record.available_at)
    store.append_node(left)
    if record.right_instrument is None:
        target = GraphNode(
            node_type="REGIME_OBSERVATION", natural_key=record.classification,
            label=record.classification, valid_from=record.as_of,
            recorded_at=record.available_at, attributes={"quality": record.quality.value},
        )
    else:
        target = instrument_node(record.right_instrument, at=record.as_of, recorded_at=record.available_at)
    store.append_node(target)
    edge_type = EDGE_TYPE.get(record.kind.value)
    if edge_type is None:
        return None
    input_fingerprint = fingerprint("RAGNATELA_RELATIONSHIP_INPUTS_V1", {
        "source_observation_ids": list(record.source_observation_ids),
        "algorithm_version": record.algorithm_version,
    })
    edge = GraphEdge(
        edge_type=edge_type,
        from_node_id=left.node_id,
        to_node_id=target.node_id,
        valid_from=record.as_of,
        recorded_at=record.available_at,
        relationship_record_id=record.record_id,
        attributes={
            "classification": record.classification,
            "value": None if record.value is None else format(record.value, "f"),
            "window": record.window,
            "sample_count": record.sample_count,
            "algorithm_version": record.algorithm_version,
            "input_fingerprint": input_fingerprint,
            "source_observation_ids": list(record.source_observation_ids),
            "first_available_timestamp": record.payload()["available_at"],
            "units": record.details.get("units", "DIMENSIONLESS"),
            "quality": record.quality.value,
            "scientific_qualification": "DESCRIPTIVE_RESEARCH_ONLY",
            "causal_claim": False,
        },
    )
    store.append_edge(edge)
    return edge


class TemporalGraph:
    def __init__(self, store: ObservatoryStore) -> None:
        self.store = store

    def record(self, relationship: RelationshipRecord) -> GraphEdge | None:
        return append_relationship_graph(self.store, relationship)

    def snapshot(self, *, valid_at: datetime, known_at: datetime | None = None) -> dict[str, Any]:
        return self.store.graph_snapshot(valid_at=valid_at, known_at=known_at)


__all__ = [
    "NODE_TYPES", "RELATIONSHIP_TYPES", "TemporalGraph", "append_relationship_graph", "instrument_node",
]
