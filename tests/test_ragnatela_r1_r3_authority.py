"""Synthetic evidence tests; no provider price in this module certifies OANDA data."""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import pytest

from ragnatela import (
    AcquisitionReceipt, AvailabilityAuthority, AvailabilityPrecision,
    CandleObservation, EvidenceAuthority, Frequency, Instrument, InstrumentKind,
    ObservationStatus, Provenance, ScalarObservation, Snapshot, SnapshotItem,
)
from ragnatela.board import map_release


UTC = timezone.utc
CLOSE = datetime(2025, 1, 3, 12, tzinfo=UTC)
CAPTURE = CLOSE + timedelta(days=1)
SYNTHETIC = Instrument("SYNTHETIC_METAL", "COMMODITY", "SYNTHETIC_SPOT",
                       "USD_PER_TROY_OUNCE", InstrumentKind.OBSERVED, "METAL", "USD")
PROVENANCE = Provenance("SYNTHETIC", "SYNTHETIC_METAL", "synthetic-local",
                        sha256(b"synthetic candle v1").hexdigest(), CAPTURE)
CLOSE_PRECISION = AvailabilityAuthority(AvailabilityPrecision.CANDLE_CLOSE)


def synthetic_candle(**changes):
    fields = dict(instrument=SYNTHETIC, start_time=CLOSE - timedelta(minutes=5),
                  event_time=CLOSE, available_at=CLOSE, frequency=Frequency.M5,
                  unit=SYNTHETIC.unit, provenance=PROVENANCE, version="SYNTHETIC_V1",
                  availability_authority=CLOSE_PRECISION,
                  evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION,
                  open=Decimal("100"), high=Decimal("101"), low=Decimal("99"),
                  close=Decimal("100.5"))
    fields.update(changes)
    return CandleObservation(**fields)


def test_historical_representation_keeps_close_structure_without_certifying_ohlc():
    candle = synthetic_candle()
    assert candle.available_at == candle.event_time < candle.provenance.captured_at
    assert candle.availability_authority.precision is AvailabilityPrecision.CANDLE_CLOSE
    assert candle.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert candle._payload()["evidence_authority"] == "HISTORICAL_PROVIDER_REPRESENTATION"
    with pytest.raises(ValueError, match="uncertified"):
        Snapshot(CAPTURE + timedelta(days=1),
                 (SnapshotItem(SYNTHETIC, ObservationStatus.FRESH, candle),))
    with pytest.raises(ValueError, match="availability"):
        replace(candle, evidence_authority=EvidenceAuthority.POINT_IN_TIME_CERTIFIED)
    with pytest.raises(ValueError, match="availability"):
        replace(candle, evidence_authority=EvidenceAuthority.UNKNOWN)


def test_certified_synthetic_fact_is_strictly_eligible_only_after_its_real_capture():
    certified = synthetic_candle(
        available_at=CAPTURE, availability_authority=AvailabilityAuthority(
            AvailabilityPrecision.EXACT_TIMESTAMP),
        evidence_authority=EvidenceAuthority.POINT_IN_TIME_CERTIFIED)
    assert Snapshot(CAPTURE, (SnapshotItem(SYNTHETIC, ObservationStatus.FRESH,
                                           certified),)).items[0].observation is certified
    with pytest.raises(ValueError, match="future"):
        Snapshot(CAPTURE - timedelta(microseconds=1),
                 (SnapshotItem(SYNTHETIC, ObservationStatus.FRESH, certified),))
    unknown = replace(certified, evidence_authority=EvidenceAuthority.UNKNOWN)
    with pytest.raises(ValueError, match="uncertified"):
        Snapshot(CAPTURE, (SnapshotItem(SYNTHETIC, ObservationStatus.FRESH, unknown),))


def test_receipt_records_strength_without_upgrading_observation_or_time():
    candle = synthetic_candle()
    receipt = AcquisitionReceipt(
        instrument=SYNTHETIC, provenance=PROVENANCE,
        request_parameters=(("price", "M"), ("granularity", "M5")),
        source_event_time=candle.start_time, frequency=Frequency.M5, complete=True,
        mapping_version="SYNTHETIC_V1", availability_authority=CLOSE_PRECISION,
        evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION,
        retention_ref="synthetic-local")
    assert receipt.provenance.captured_at == CAPTURE
    assert receipt.source_event_time < receipt.provenance.captured_at
    assert receipt.fingerprint == replace(receipt, request_parameters=tuple(
        reversed(receipt.request_parameters))).fingerprint
    assert receipt.fingerprint != replace(
        receipt, evidence_authority=EvidenceAuthority.POINT_IN_TIME_CERTIFIED).fingerprint
    assert candle.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    with pytest.raises(ValueError, match="incomplete"):
        replace(receipt, complete=False)


def test_board_releases_have_independent_date_precision_and_evidence_strength():
    for name in ("h15_20150928.json", "h10_20260921.json"):
        path = Path(__file__).parent / "fixtures" / "ragnatela_r1r2" / name
        for observation, receipt in map_release(json.loads(path.read_text(encoding="utf-8"))):
            assert observation.availability_authority.precision is AvailabilityPrecision.DATE_LEVEL
            assert observation.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
            assert receipt.evidence_authority is observation.evidence_authority
            assert receipt.provenance == observation.provenance
            assert observation.available_at is None
            with pytest.raises(ValueError, match="unqualified"):
                Snapshot(CAPTURE + timedelta(days=1000),
                         (SnapshotItem(observation.instrument, ObservationStatus.FRESH,
                                       observation),))


def test_legacy_projection_and_new_strength_fingerprints_are_distinct():
    legacy = ScalarObservation(
        instrument=SYNTHETIC, event_time=CAPTURE, available_at=CAPTURE,
        frequency=Frequency.D1, unit=SYNTHETIC.unit, provenance=PROVENANCE,
        version="LEGACY_V1", value=Decimal("1"))
    assert "evidence_authority" not in legacy._payload()
    stronger = replace(legacy, evidence_authority=EvidenceAuthority.POINT_IN_TIME_CERTIFIED)
    weaker = replace(legacy, evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION)
    assert len({legacy.fingerprint, stronger.fingerprint, weaker.fingerprint}) == 3
    assert replace(stronger).fingerprint == stronger.fingerprint
    assert Snapshot(CAPTURE, (SnapshotItem(SYNTHETIC, ObservationStatus.FRESH,
                                           legacy),)).items[0].observation is legacy
    with pytest.raises(ValueError, match="uncertified"):
        Snapshot(CAPTURE, (SnapshotItem(SYNTHETIC, ObservationStatus.FRESH, weaker),))
    with pytest.raises(ValueError, match="invalid evidence authority"):
        replace(legacy, evidence_authority="POINT_IN_TIME_CERTIFIED")
