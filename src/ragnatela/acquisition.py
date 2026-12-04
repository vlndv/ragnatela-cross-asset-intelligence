"""Immutable, credential-free receipts for separately qualified source facts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256

from ragnatela.canonical import canonical_json_bytes
from ragnatela.contracts import (
    AvailabilityAuthority, AvailabilityPrecision, EvidenceAuthority, Frequency, Instrument,
    Provenance, _id, _time, _utc,
)


_REQUEST_KEYS = frozenset({
    "from", "to", "granularity", "price", "smooth", "includeFirst",
    "release_date", "observation_date", "series_id",
})


@dataclass(frozen=True, slots=True)
class AcquisitionReceipt:
    instrument: Instrument
    provenance: Provenance
    request_parameters: tuple[tuple[str, str], ...]
    source_event_time: datetime | date
    frequency: Frequency
    complete: bool | None
    mapping_version: str
    availability_authority: AvailabilityAuthority
    evidence_authority: EvidenceAuthority
    retention_ref: str

    def __post_init__(self) -> None:
        if not isinstance(self.instrument, Instrument) or not isinstance(self.provenance, Provenance):
            raise ValueError("instrument and provenance are required")
        if not isinstance(self.request_parameters, tuple):
            raise ValueError("request parameters must be a tuple")
        keys = []
        for pair in self.request_parameters:
            if (not isinstance(pair, tuple) or len(pair) != 2
                    or not isinstance(pair[0], str) or pair[0] not in _REQUEST_KEYS
                    or not isinstance(pair[1], str)
                    or not pair[1] or pair[1] != pair[1].strip()):
                raise ValueError("unsupported or unsafe request parameter")
            keys.append(pair[0])
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate request parameter")
        object.__setattr__(self, "request_parameters", tuple(sorted(self.request_parameters)))
        if isinstance(self.source_event_time, datetime):
            object.__setattr__(self, "source_event_time", _utc(self.source_event_time))
        elif type(self.source_event_time) is not date:
            raise ValueError("source event must be an aware timestamp or calendar date")
        if not isinstance(self.frequency, Frequency):
            raise ValueError("invalid frequency")
        if self.complete is not None and self.complete is not True:
            raise ValueError("incomplete source fact cannot have an acquisition receipt")
        _id(self.mapping_version, "mapping_version")
        if not isinstance(self.availability_authority, AvailabilityAuthority):
            raise ValueError("availability authority is required")
        if not isinstance(self.evidence_authority, EvidenceAuthority):
            raise ValueError("evidence authority is required")
        if (self.availability_authority.precision is AvailabilityPrecision.CANDLE_CLOSE
                and self.complete is not True):
            raise ValueError("candle-close authority requires a completed candle")
        for value in (self.provenance.source_ref, self.retention_ref):
            if (not isinstance(value, str) or not value or value != value.strip()
                    or any(mark in value for mark in ("?", "#", "@"))):
                raise ValueError("source and retention references must exclude credentials and query strings")

    @property
    def fingerprint(self) -> str:
        event = (_time(self.source_event_time) if isinstance(self.source_event_time, datetime)
                 else self.source_event_time.isoformat())
        payload = {
            "domain": "RAGNATELA_ACQUISITION_RECEIPT",
            "instrument": self.instrument.fingerprint,
            "provenance": self.provenance._payload(),
            "request_parameters": [list(pair) for pair in self.request_parameters],
            "source_event_time": event,
            "frequency": self.frequency.value,
            "complete": self.complete,
            "mapping_version": self.mapping_version,
            "availability_authority": self.availability_authority._payload(),
            "evidence_authority": self.evidence_authority.value,
            "retention_ref": self.retention_ref,
        }
        return sha256(canonical_json_bytes(payload)).hexdigest()
