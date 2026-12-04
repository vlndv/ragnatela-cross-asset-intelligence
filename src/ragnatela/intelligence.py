"""Immutable standalone intelligence-envelope contract.

The envelope separates observations, derived measurements, descriptive
classifications, and hypotheses.  It does not assign trading authority.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256

from ragnatela.canonical import canonical_json_bytes


SCHEMA_VERSION = "RAGNATELA_CROSS_ASSET_SNAPSHOT_V1"
QUALIFICATION = "NO_DEFENSIBLE_CANDIDATE"


def _timestamp(value: datetime) -> str:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("snapshot timestamps must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _unique(values: tuple[str, ...], label: str) -> None:
    if not isinstance(values, tuple) or len(values) != len(set(values)):
        raise ValueError(f"{label} must be a unique tuple")
    if any(type(value) is not str or not value for value in values):
        raise ValueError(f"{label} contains an invalid identity")


@dataclass(frozen=True, slots=True)
class CrossAssetSnapshot:
    snapshot_id: str
    generated_at: str
    as_of: str
    source_identities: tuple[str, ...]
    instrument_identities: tuple[str, ...]
    observation_freshness: tuple[tuple[str, str], ...]
    data_quality_status: str
    missing_data: tuple[str, ...]
    raw_observation_fingerprints: tuple[str, ...]
    derived_indicators: tuple[tuple[str, str], ...]
    interpretive_classifications: tuple[tuple[str, str], ...]
    research_hypotheses: tuple[str, ...]
    qualification_status: str = QUALIFICATION
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION or self.qualification_status != QUALIFICATION:
            raise ValueError("unsupported snapshot schema or qualification")
        if type(self.snapshot_id) is not str or not self.snapshot_id:
            raise ValueError("snapshot identity is required")
        generated = datetime.fromisoformat(self.generated_at.replace("Z", "+00:00"))
        as_of = datetime.fromisoformat(self.as_of.replace("Z", "+00:00"))
        if _timestamp(generated) != self.generated_at or _timestamp(as_of) != self.as_of:
            raise ValueError("snapshot timestamps must be canonical UTC")
        if generated < as_of:
            raise ValueError("generated_at cannot precede as_of")
        for values, label in (
            (self.source_identities, "sources"),
            (self.instrument_identities, "instruments"),
            (self.missing_data, "missing data"),
            (self.raw_observation_fingerprints, "observation fingerprints"),
            (self.research_hypotheses, "hypotheses"),
        ):
            _unique(values, label)
        for rows, label in (
            (self.observation_freshness, "freshness"),
            (self.derived_indicators, "derived indicators"),
            (self.interpretive_classifications, "classifications"),
        ):
            if not isinstance(rows, tuple) or any(
                not isinstance(row, tuple) or len(row) != 2
                or any(type(value) is not str or not value for value in row)
                for row in rows
            ):
                raise ValueError(f"invalid {label}")
        if self.data_quality_status not in {"AVAILABLE", "PARTIAL", "UNAVAILABLE"}:
            raise ValueError("invalid data quality status")

    def payload(self) -> dict[str, object]:
        return {
            "snapshot_id": self.snapshot_id,
            "schema_version": self.schema_version,
            "generated_at": self.generated_at,
            "as_of": self.as_of,
            "source_identities": list(self.source_identities),
            "instrument_identities": list(self.instrument_identities),
            "observation_freshness": [list(row) for row in self.observation_freshness],
            "data_quality_status": self.data_quality_status,
            "missing_data": list(self.missing_data),
            "raw_observations": list(self.raw_observation_fingerprints),
            "derived_indicators": [list(row) for row in self.derived_indicators],
            "interpretive_classifications": [list(row) for row in self.interpretive_classifications],
            "research_hypotheses": list(self.research_hypotheses),
            "qualification_status": self.qualification_status,
        }

    @property
    def fingerprint(self) -> str:
        return sha256(canonical_json_bytes(self.payload())).hexdigest()


def unavailable_snapshot(*, snapshot_id: str, as_of: datetime, generated_at: datetime,
                         missing_data: tuple[str, ...]) -> CrossAssetSnapshot:
    """Build an explicit unavailable state without fabricating neutral values."""
    return CrossAssetSnapshot(
        snapshot_id=snapshot_id,
        generated_at=_timestamp(generated_at),
        as_of=_timestamp(as_of),
        source_identities=(),
        instrument_identities=(),
        observation_freshness=(),
        data_quality_status="UNAVAILABLE",
        missing_data=missing_data,
        raw_observation_fingerprints=(),
        derived_indicators=(),
        interpretive_classifications=(),
        research_hypotheses=(),
    )
