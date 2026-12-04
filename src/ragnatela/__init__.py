"""Observer-only cross-asset contracts for XAUUSD research."""

from ragnatela.acquisition import AcquisitionReceipt
from ragnatela.contracts import (
    AvailabilityAuthority,
    AvailabilityPrecision,
    CandleObservation,
    PriorDateRule,
    SnapshotPolicy,
    TimedAgeRule,
    Context,
    ContextQuality,
    EvidenceAuthority,
    Evidence,
    EvidenceCategory,
    Frequency,
    Instrument,
    InstrumentKind,
    ObservationStatus,
    Provenance,
    ScalarObservation,
    Snapshot,
    SnapshotItem,
)
from ragnatela.alignment import build_snapshot
from ragnatela.providers import (
    ObservationProvider,
    ProviderFailure,
    ProviderFailureCode,
)

__all__ = (
    "AcquisitionReceipt",
    "AvailabilityAuthority",
    "AvailabilityPrecision",
    "CandleObservation",
    "PriorDateRule",
    "SnapshotPolicy",
    "TimedAgeRule",
    "build_snapshot",
    "Context",
    "ContextQuality",
    "EvidenceAuthority",
    "Evidence",
    "EvidenceCategory",
    "Frequency",
    "Instrument",
    "InstrumentKind",
    "ObservationProvider",
    "ObservationStatus",
    "Provenance",
    "ProviderFailure",
    "ProviderFailureCode",
    "ScalarObservation",
    "Snapshot",
    "SnapshotItem",
)
