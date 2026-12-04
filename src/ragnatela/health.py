"""Offline-safe health and capability reporting."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class HealthReport:
    service: str = "RAGNATELA"
    status: str = "OK"
    mode: str = "OFFLINE_RESEARCH"
    live_collection_configured: bool = False
    broker_execution_capability: bool = False
    paid_model_dependency: bool = False
    qualification: str = "RAGNATELA_RESEARCH_ONLY"
    scientific_classification: str = "NO_DEFENSIBLE_CANDIDATE"

    def payload(self) -> dict[str, object]:
        return asdict(self)


def health_report() -> HealthReport:
    return HealthReport()
