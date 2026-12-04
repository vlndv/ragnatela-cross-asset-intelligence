"""Pre-outcome matched-control selection for descriptive prospective studies."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ragnatela.observatory_contracts import utc


@dataclass(frozen=True, slots=True)
class ControlCandidate:
    candidate_id: str
    observed_at: datetime
    instrument: str
    direction: str
    session: str
    volatility_regime: str
    outcome: Any = None


def select_matched_controls(*, event_time: datetime, instrument: str, direction: str,
                            session: str, volatility_regime: str,
                            candidates: list[ControlCandidate], limit: int = 20) -> list[str]:
    """Select prior controls without inspecting their outcome field."""
    cutoff = utc(event_time)
    if not 1 <= limit <= 100:
        raise ValueError("control limit must be between 1 and 100")
    eligible = [candidate for candidate in candidates if (
        utc(candidate.observed_at) < cutoff
        and candidate.instrument == instrument
        and candidate.direction == direction
        and candidate.session == session
        and candidate.volatility_regime == volatility_regime
    )]
    eligible.sort(key=lambda item: (item.observed_at, item.candidate_id), reverse=True)
    return [candidate.candidate_id for candidate in eligible[:limit]]


__all__ = ["ControlCandidate", "select_matched_controls"]
