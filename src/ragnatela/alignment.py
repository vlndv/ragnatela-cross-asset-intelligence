"""Offline as-of selection of R1 observations; no resampling or features."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta

from ragnatela.contracts import (
    AvailabilityPrecision, CandleObservation, EvidenceAuthority, Instrument,
    MarketObservation, ObservationStatus, ScalarObservation, Snapshot, SnapshotItem,
    SnapshotPolicy, _session_age, _utc,
)
from ragnatela.providers import ProviderFailure, ProviderFailureCode


_INACTIVE = frozenset({"DXY"})


def _eligible(observation: MarketObservation, as_of: datetime,
              policy: SnapshotPolicy) -> tuple[bool, str, ObservationStatus | None]:
    authority = observation.availability_authority
    evidence = observation.evidence_authority
    if authority is None or evidence is None or evidence is EvidenceAuthority.UNKNOWN:
        return False, "UNQUALIFIED_AUTHORITY", None
    if evidence is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION and not policy.allow_historical_representation:
        return False, "EVIDENCE_POLICY", None
    if evidence is EvidenceAuthority.POINT_IN_TIME_CERTIFIED and observation.provenance.captured_at > as_of:
        return False, "FUTURE_CAPTURE", None
    if authority.precision is AvailabilityPrecision.DATE_LEVEL:
        if authority.date >= as_of.date():
            return False, "DATE_LEVEL_INTRADAY" if authority.date == as_of.date() else "FUTURE_OBSERVATION", None
        rule = next((r for r in policy.prior_date_rules
                     if r.instrument_id == observation.instrument.canonical_id), None)
        if rule is None:
            return False, "PRIOR_DATE_POLICY", None
        if _session_age(authority.date, as_of.date(), rule.closed_dates) > rule.max_prior_sessions:
            return False, "AGE_LIMIT", None
        return True, "PRIOR_DATE", ObservationStatus.STALE
    if authority.precision not in {AvailabilityPrecision.EXACT_TIMESTAMP, AvailabilityPrecision.CANDLE_CLOSE}:
        return False, "UNQUALIFIED_AUTHORITY", None
    if isinstance(observation, CandleObservation) and authority.precision is not AvailabilityPrecision.CANDLE_CLOSE:
        return False, "UNQUALIFIED_CANDLE_COMPLETION", None
    if observation.available_at > as_of:
        return False, "FUTURE_OBSERVATION", None
    age = as_of - observation.available_at
    rule = next((r for r in policy.timed_age_rules
                 if r.instrument_id == observation.instrument.canonical_id
                 and r.frequency is observation.frequency), None)
    if rule is None:
        if age != timedelta(0):
            return False, "NO_AGE_POLICY", None
    elif age > rule.max_age:
        return False, "AGE_LIMIT", None
    elif age > rule.fresh_for:
        return True, "AGE_EXCEEDED", ObservationStatus.STALE
    return True, "", ObservationStatus.FRESH


def _rank(observation: MarketObservation) -> tuple:
    authority = observation.availability_authority
    strength = 1 if observation.evidence_authority is EvidenceAuthority.POINT_IN_TIME_CERTIFIED else 0
    if authority.precision is AvailabilityPrecision.DATE_LEVEL:
        return (authority.date.toordinal(), 0, None,
                observation.event_time.toordinal(), None, strength)
    available = observation.available_at
    event = observation.event_time
    return (available.date().toordinal(), 1,
            (available.hour * 3600 + available.minute * 60 + available.second) * 1_000_000 + available.microsecond,
            event.date().toordinal(),
            (event.hour * 3600 + event.minute * 60 + event.second) * 1_000_000 + event.microsecond,
            strength)


def build_snapshot(*, as_of: datetime, instruments: Iterable[Instrument],
                   observations: Mapping[str, Iterable[MarketObservation] | ProviderFailure],
                   policy: SnapshotPolicy | None = None) -> Snapshot:
    """Select the latest eligible record per canonical instrument at aware UTC T.

    A missing input, typed provider failure, evidence exclusion, or conflict
    affects only its own instrument. The input mapping is never queried live.
    """
    as_of = _utc(as_of)
    policy = SnapshotPolicy() if policy is None else policy
    if not isinstance(policy, SnapshotPolicy):
        raise ValueError("invalid snapshot policy")
    requested = tuple(instruments)
    if any(not isinstance(instrument, Instrument) for instrument in requested):
        raise ValueError("invalid requested instrument")
    ids = [instrument.canonical_id for instrument in requested]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate requested instrument")
    if not isinstance(observations, Mapping):
        raise ValueError("observations must be a mapping")
    items = []
    for instrument in requested:
        key = instrument.canonical_id
        if key in _INACTIVE:
            items.append(SnapshotItem(instrument, ObservationStatus.UNSUPPORTED,
                                      reason_codes=("INACTIVE_INSTRUMENT",)))
            continue
        supplied = observations.get(key)
        if supplied is None:
            items.append(SnapshotItem(instrument, ObservationStatus.MISSING,
                                      reason_codes=("NO_SOURCE",)))
            continue
        if isinstance(supplied, ProviderFailure):
            if supplied.instrument_id != key:
                items.append(SnapshotItem(instrument, ObservationStatus.CONFLICT,
                                          reason_codes=("SOURCE_ID_MISMATCH",)))
                continue
            status = (ObservationStatus.MISSING if supplied.code is ProviderFailureCode.SOURCE_UNAVAILABLE
                      else ObservationStatus.CONFLICT)
            items.append(SnapshotItem(instrument, status, reason_codes=(supplied.reason_code,)))
            continue
        try:
            rows = tuple(supplied)
        except Exception:
            items.append(SnapshotItem(instrument, ObservationStatus.CONFLICT,
                                      reason_codes=("SOURCE_FAILURE",)))
            continue
        candidates = []
        exclusions = set()
        for observation in rows:
            if not isinstance(observation, (ScalarObservation, CandleObservation)) or observation.instrument != instrument:
                exclusions.add("INVALID_OBSERVATION")
                continue
            allowed, reason, status = _eligible(observation, as_of, policy)
            if allowed:
                candidates.append((_rank(observation), observation, status, reason))
            else:
                exclusions.add(reason)
        if not candidates:
            if not exclusions:
                items.append(SnapshotItem(instrument, ObservationStatus.MISSING,
                                          reason_codes=("NO_OBSERVATION",)))
            else:
                authority_only = exclusions <= {"EVIDENCE_POLICY", "UNQUALIFIED_AUTHORITY", "UNQUALIFIED_CANDLE_COMPLETION", "PRIOR_DATE_POLICY", "DATE_LEVEL_INTRADAY"}
                status = ObservationStatus.REJECTED if authority_only else ObservationStatus.MISSING
                items.append(SnapshotItem(instrument, status, reason_codes=tuple(exclusions)))
            continue
        latest = max(rank for rank, *_ in candidates)
        top = [(observation, status, reason) for rank, observation, status, reason in candidates
               if rank == latest]
        fingerprints = {observation.fingerprint for observation, _, _ in top}
        if len(fingerprints) != 1:
            items.append(SnapshotItem(instrument, ObservationStatus.CONFLICT,
                                      reason_codes=("SAME_AUTHORITY_CONFLICT",)))
            continue
        observation, status, reason = top[0]
        items.append(SnapshotItem(instrument, status, observation,
                                  () if not reason else (reason,)))
    return Snapshot(as_of, tuple(items), policy)
