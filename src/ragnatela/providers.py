"""Provider boundary types only; R0 performs no acquisition."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Protocol

from ragnatela.contracts import Instrument, MarketObservation, _id


class ProviderFailureCode(str, Enum):
    UNKNOWN_INSTRUMENT = "UNKNOWN_INSTRUMENT"
    INVALID_TIME = "INVALID_TIME"
    UNSUPPORTED_FREQUENCY = "UNSUPPORTED_FREQUENCY"
    INVALID_UNITS = "INVALID_UNITS"
    INVALID_AVAILABILITY = "INVALID_AVAILABILITY"
    CONFLICT = "CONFLICT"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class ProviderFailure:
    code: ProviderFailureCode
    instrument_id: str
    reason_code: str

    def __post_init__(self) -> None:
        if not isinstance(self.code, ProviderFailureCode):
            raise ValueError("invalid provider failure code")
        _id(self.instrument_id, "instrument_id")
        _id(self.reason_code, "reason_code")


class ObservationProvider(Protocol):
    """R1 implementers must return captured, availability-qualified records.

    Mapping provider tickers never changes canonical Instrument identity.
    Retrieval must use the explicit as_of; no current-clock fallback is allowed.
    A failed request returns ProviderFailure rather than partial silent success.
    """

    def map_instrument(self, provider_symbol: str) -> Instrument | ProviderFailure: ...

    def observations(
        self, instrument: Instrument, *, start: datetime, end: datetime,
        as_of: datetime,
    ) -> tuple[MarketObservation, ...] | ProviderFailure: ...
