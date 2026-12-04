"""Read-only provider contracts and explicit qualification inventory."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Protocol

from ragnatela.observatory_contracts import DataQuality, ObservationRecord, utc


class ProviderQualification(str, Enum):
    LIVE_STREAM_QUALIFIED = "LIVE_STREAM_QUALIFIED"
    CURRENT_PERIODIC_QUALIFIED = "CURRENT_PERIODIC_QUALIFIED"
    DELAYED_OFFICIAL_QUALIFIED = "DELAYED_OFFICIAL_QUALIFIED"
    HISTORICAL_FIXTURE_QUALIFIED = "HISTORICAL_FIXTURE_QUALIFIED"
    OFFLINE_FIXTURE_ONLY = "OFFLINE_FIXTURE_ONLY"
    AUTHORIZED_LOCAL_ADAPTER_UNCONFIGURED = "AUTHORIZED_LOCAL_ADAPTER_UNCONFIGURED"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    RIGHTS_NOT_QUALIFIED = "RIGHTS_NOT_QUALIFIED"
    PROVIDER_BLOCKED = "PROVIDER_BLOCKED"


ASSET_UNIVERSE: dict[str, dict[str, str]] = {
    "XAUUSD": {"status": ProviderQualification.CURRENT_PERIODIC_QUALIFIED.value, "source": "OANDA_PRACTICE_CANDLES"},
    "XAGUSD": {"status": ProviderQualification.CURRENT_PERIODIC_QUALIFIED.value, "source": "OANDA_PRACTICE_CANDLES"},
    "USD_INDEX_PROXY_FED_BROAD": {"status": ProviderQualification.DELAYED_OFFICIAL_QUALIFIED.value, "source": "FEDERAL_RESERVE_BOARD_H10"},
    "US02Y": {"status": ProviderQualification.DELAYED_OFFICIAL_QUALIFIED.value, "source": "FEDERAL_RESERVE_BOARD_H15"},
    "US10Y": {"status": ProviderQualification.DELAYED_OFFICIAL_QUALIFIED.value, "source": "FEDERAL_RESERVE_BOARD_H15"},
    "US10Y_REAL": {"status": ProviderQualification.SOURCE_UNAVAILABLE.value, "source": "NONE"},
    "SP500": {"status": ProviderQualification.SOURCE_UNAVAILABLE.value, "source": "NONE"},
    "NASDAQ100": {"status": ProviderQualification.SOURCE_UNAVAILABLE.value, "source": "NONE"},
    "VIX": {"status": ProviderQualification.SOURCE_UNAVAILABLE.value, "source": "NONE"},
    "MOVE": {"status": ProviderQualification.SOURCE_UNAVAILABLE.value, "source": "NONE"},
    "WTI": {"status": ProviderQualification.SOURCE_UNAVAILABLE.value, "source": "NONE"},
    "BRENT": {"status": ProviderQualification.SOURCE_UNAVAILABLE.value, "source": "NONE"},
    "COMEX_GC": {"status": ProviderQualification.SOURCE_UNAVAILABLE.value, "source": "NONE"},
    "GOLD_SILVER_RATIO": {"status": ProviderQualification.CURRENT_PERIODIC_QUALIFIED.value, "source": "DERIVED_REQUIRES_XAUUSD_XAGUSD"},
    "US10Y_US02Y_SPREAD": {"status": ProviderQualification.DELAYED_OFFICIAL_QUALIFIED.value, "source": "DERIVED_FROM_FEDERAL_RESERVE_BOARD_H15"},
}


@dataclass(frozen=True, slots=True)
class ProviderBatch:
    provider_id: str
    observations: tuple[ObservationRecord, ...]
    next_cursor: str | None
    source_status: str = "AVAILABLE"
    gap_reason: str | None = None


class ObservatoryProvider(Protocol):
    provider_id: str
    minimum_interval_seconds: float

    def collect(self, *, cursor: str | None, as_of: datetime, run_id: str) -> ProviderBatch: ...


def validate_batch(batch: ProviderBatch, *, as_of: datetime) -> tuple[ObservationRecord, ...]:
    cutoff = utc(as_of)
    if not batch.provider_id or batch.source_status not in {"AVAILABLE", "CLOSED", "UNAVAILABLE"}:
        raise ValueError("invalid provider batch")
    seen: set[str] = set()
    ordered: list[ObservationRecord] = []
    for record in sorted(batch.observations, key=lambda item: (item.source_timestamp, item.record_id)):
        if record.source != batch.provider_id:
            raise ValueError("provider identity mismatch")
        if record.first_available_timestamp > cutoff or record.receipt_timestamp > cutoff:
            raise ValueError("provider returned information unavailable at evaluation time")
        if record.quality is DataQuality.REJECTED:
            raise ValueError("rejected observation cannot enter persistence")
        if record.record_id in seen:
            continue
        seen.add(record.record_id)
        ordered.append(record)
    return tuple(ordered)


class StaticFixtureProvider:
    """Deterministic offline provider for tests and explicitly supplied fixtures."""

    minimum_interval_seconds = 0.0

    def __init__(self, provider_id: str, observations: tuple[ObservationRecord, ...], *, stream: str = "DEFAULT") -> None:
        self.provider_id = provider_id
        self._observations = tuple(observations)
        self.stream = stream

    def collect(self, *, cursor: str | None, as_of: datetime, run_id: str) -> ProviderBatch:
        start = int(cursor or "0")
        available = tuple(
            record for record in self._observations[start:]
            if record.first_available_timestamp <= utc(as_of)
        )
        return ProviderBatch(
            provider_id=self.provider_id,
            observations=available,
            next_cursor=str(start + len(available)),
            source_status="AVAILABLE",
        )


__all__ = [
    "ASSET_UNIVERSE", "ObservatoryProvider", "ProviderBatch", "ProviderQualification",
    "StaticFixtureProvider", "validate_batch",
]
