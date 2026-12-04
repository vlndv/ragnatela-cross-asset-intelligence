"""Minimal standalone market-state boundary used by observer-only handoffs."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from types import MappingProxyType
from typing import Any, Mapping


class InvalidMarketDataError(ValueError):
    """Raised when a standalone candle violates its structural contract."""


@dataclass(frozen=True)
class Candle:
    instrument: str
    timestamp: datetime
    timeframe: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    source: str
    spread: float | None = None
    complete: bool = True

    def __post_init__(self) -> None:
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise InvalidMarketDataError(f"Timestamp must be timezone-aware: {self.timestamp}")
        if self.high < self.low:
            raise InvalidMarketDataError(f"High ({self.high}) cannot be below low ({self.low})")
        if not self.low <= self.open <= self.high:
            raise InvalidMarketDataError(
                f"Open ({self.open}) must be between low ({self.low}) and high ({self.high})"
            )
        if not self.low <= self.close <= self.high:
            raise InvalidMarketDataError(
                f"Close ({self.close}) must be between low ({self.low}) and high ({self.high})"
            )
        if self.volume < 0:
            raise InvalidMarketDataError(f"Volume ({self.volume}) cannot be negative")


@dataclass(frozen=True)
class MarketState:
    """Technical market state with an optional immutable observer feature map."""

    candle: Candle
    features: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if "RAGNATELA_XAU" in self.features:
            from ragnatela.market_state import validate_attachment

            validate_attachment(self, self.features["RAGNATELA_XAU"])
            object.__setattr__(self, "features", MappingProxyType(dict(self.features)))
