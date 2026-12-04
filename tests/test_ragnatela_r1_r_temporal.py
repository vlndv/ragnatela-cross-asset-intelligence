"""Availability precision is separate from observation status and does not invent time."""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256

import pytest

from ragnatela import (
    AvailabilityAuthority, AvailabilityPrecision, CandleObservation, Frequency,
    Instrument, InstrumentKind, ObservationStatus, Provenance, ScalarObservation,
    Snapshot, SnapshotItem,
)


UTC = timezone.utc
T = datetime(2025, 1, 3, 12, tzinfo=UTC)
GOLD = Instrument("XAUUSD", "COMMODITY", "SPOT", "USD_PER_TROY_OUNCE",
                  InstrumentKind.OBSERVED, "XAU", "USD")
YIELD = Instrument("US10Y_REAL", "RATES", "TREASURY_TIPS_10Y", "PERCENT_PER_ANNUM",
                   InstrumentKind.OBSERVED)


def provenance(captured_at=T):
    return Provenance("TEST", "SOURCE_ID", "fixed-source", sha256(b"fixed raw").hexdigest(), captured_at)


def scalar(**changes):
    args = dict(instrument=YIELD, event_time=T, available_at=T,
                frequency=Frequency.D1, unit=YIELD.unit, provenance=provenance(),
                version="V1", value=Decimal("2.5"))
    args.update(changes)
    return ScalarObservation(**args)


def candle(**changes):
    args = dict(instrument=GOLD, start_time=T - timedelta(minutes=5),
                event_time=T, available_at=T, frequency=Frequency.M5,
                unit=GOLD.unit, provenance=provenance(), version="V1",
                open=Decimal("1"), high=Decimal("2"), low=Decimal("1"),
                close=Decimal("1.5"))
    args.update(changes)
    return CandleObservation(**args)


def item(observation, status=ObservationStatus.FRESH):
    return SnapshotItem(observation.instrument, status, observation,
                        () if status is ObservationStatus.FRESH else ("AGE_EXCEEDED",))


def test_exact_timestamp_boundary_and_offset_equivalence():
    exact = AvailabilityAuthority(AvailabilityPrecision.EXACT_TIMESTAMP)
    observed = scalar(availability_authority=exact)
    assert Snapshot(T, (item(observed),)).items[0].observation is observed
    with pytest.raises(ValueError, match="future"):
        Snapshot(T - timedelta(microseconds=1), (item(observed),))
    shifted = T.astimezone(timezone(timedelta(hours=2)))
    same = scalar(event_time=shifted, available_at=shifted,
                  provenance=provenance(shifted), availability_authority=exact)
    assert same.fingerprint == observed.fingerprint
    assert Snapshot(shifted, (item(same),)).fingerprint == Snapshot(T, (item(observed),)).fingerprint
    with pytest.raises(ValueError, match="timezone-aware"):
        scalar(available_at=T.replace(tzinfo=None), availability_authority=exact)


def test_candle_close_requires_completed_boundary_and_captured_proof():
    close = AvailabilityAuthority(AvailabilityPrecision.CANDLE_CLOSE)
    observed = candle(availability_authority=close)
    assert Snapshot(T, (item(observed),)).items[0].observation is observed
    with pytest.raises(ValueError, match="future"):
        Snapshot(T - timedelta(microseconds=1), (item(observed),))
    with pytest.raises(ValueError, match="candle close"):
        candle(available_at=T + timedelta(seconds=1), availability_authority=close)
    with pytest.raises(ValueError, match="availability"):
        candle(provenance=provenance(T + timedelta(seconds=1)), availability_authority=close)
    with pytest.raises(ValueError, match="candle-close"):
        scalar(availability_authority=close)


def test_date_level_preserves_calendar_precision_and_excludes_intraday_snapshot():
    authority = AvailabilityAuthority(AvailabilityPrecision.DATE_LEVEL, date(2025, 1, 4))
    observed = scalar(event_time=date(2025, 1, 3), available_at=None,
                      availability_authority=authority)
    assert observed.event_time == date(2025, 1, 3)
    assert observed.available_at is None
    assert observed._payload()["availability_authority"] == {
        "precision": "DATE_LEVEL", "date": "2025-01-04"}
    assert observed.fingerprint == replace(observed).fingerprint
    for as_of in (datetime(2025, 1, 4, 9, tzinfo=UTC),
                  datetime(2025, 1, 5, tzinfo=UTC)):
        with pytest.raises(ValueError, match="future"):
            Snapshot(as_of, (item(observed),))
    with pytest.raises(ValueError, match="intraday"):
        scalar(event_time=T, available_at=None, availability_authority=authority)
    with pytest.raises(ValueError, match="availability date"):
        scalar(event_time=date(2025, 1, 5), available_at=None,
               availability_authority=authority)
    with pytest.raises(ValueError, match="calendar date"):
        AvailabilityAuthority(AvailabilityPrecision.DATE_LEVEL, T)


def test_unknown_never_becomes_snapshot_eligible_and_precision_is_not_quality():
    unknown = scalar(event_time=date(2025, 1, 3), available_at=None,
                     availability_authority=AvailabilityAuthority(AvailabilityPrecision.UNKNOWN))
    for status in (ObservationStatus.FRESH, ObservationStatus.STALE):
        assert item(unknown, status).status is status
        with pytest.raises(ValueError, match="future"):
            Snapshot(T + timedelta(days=30), (item(unknown, status),))
    missing = SnapshotItem(YIELD, ObservationStatus.MISSING, reason_codes=("NO_SOURCE",))
    assert Snapshot(T, (missing,)).items[0].status is ObservationStatus.MISSING
    with pytest.raises(ValueError, match="availability timestamp"):
        scalar(availability_authority=AvailabilityAuthority(AvailabilityPrecision.UNKNOWN))


def test_legacy_r0_fingerprint_and_status_behavior_remain_stable():
    legacy = scalar()
    assert "availability_authority" not in legacy._payload()
    assert legacy.fingerprint != scalar(
        availability_authority=AvailabilityAuthority(AvailabilityPrecision.EXACT_TIMESTAMP)).fingerprint
    assert Snapshot(T, (item(legacy),)).items[0].status is ObservationStatus.FRESH
    assert Snapshot(T, (item(legacy, ObservationStatus.STALE),)).items[0].status is ObservationStatus.STALE
