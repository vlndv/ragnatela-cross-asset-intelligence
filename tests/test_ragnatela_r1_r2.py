"""Pinned Board facts and credential-free acquisition provenance replay offline."""

from copy import deepcopy
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import pytest

from ragnatela import AvailabilityAuthority, AvailabilityPrecision, ObservationStatus, Snapshot, SnapshotItem
from ragnatela.board import map_instrument, map_release
from ragnatela.providers import ProviderFailure, ProviderFailureCode


FIXTURES = Path(__file__).parent / "fixtures" / "ragnatela_r1r2"
H15_HASH = "a9388fee7e6247b9ca2e1fdddf6f29d48af1ec2de65abcbc9fdb5760fad8f095"
H10_HASH = "9c9b274a7137714464babeebcb262e3a1ee3e94be3c22d81fc090b806c511e80"


def fixture(name):
    raw = (FIXTURES / name).read_bytes()
    assert sha256(raw).hexdigest() == (H15_HASH if name.startswith("h15") else H10_HASH)
    return json.loads(raw)


def rows(name):
    result = map_release(fixture(name))
    assert all(isinstance(item, tuple) for item in result)
    return result


def test_board_rate_facts_have_exact_identity_units_and_date_precision():
    mapped = rows("h15_20150928.json")
    assert [(observation.instrument.canonical_id, observation.value) for observation, _ in mapped] == [
        ("US02Y", Decimal("0.70")), ("US10Y", Decimal("2.17")),
        ("US10Y_REAL", Decimal("0.71")),
    ]
    for observation, receipt in mapped:
        assert observation.unit == "PERCENT_PER_ANNUM"
        assert observation.event_time == date(2015, 9, 25)
        assert observation.available_at is None
        assert observation.availability_authority == AvailabilityAuthority(
            AvailabilityPrecision.DATE_LEVEL, date(2015, 9, 28))
        assert receipt.provenance.captured_at == datetime(
            2026, 9, 28, 20, 50, 28, 398917, tzinfo=timezone.utc)
        assert receipt.source_event_time == observation.event_time
        assert receipt.provenance.raw_sha256 == observation.provenance.raw_sha256
        assert receipt.retention_ref == "https://www.federalreserve.gov/disclaimer.htm"
        with pytest.raises(ValueError, match="unqualified"):
            Snapshot(datetime(2026, 9, 29, tzinfo=timezone.utc),
                     (SnapshotItem(observation.instrument, ObservationStatus.FRESH, observation),))


def test_true_dxy_is_not_aliased_to_federal_reserve_proxy():
    proxy, receipt = rows("h10_20260921.json")[0]
    assert proxy.instrument.canonical_id == "USD_INDEX_PROXY_FED_BROAD"
    assert proxy.instrument.market == "FED_NOMINAL_BROAD_DOLLAR"
    assert proxy.unit == "INDEX_JAN_2006_100"
    assert proxy.value == Decimal("119.5133")
    assert proxy.event_time == date(2026, 9, 18)
    assert proxy.availability_authority.date == date(2026, 9, 21)
    assert receipt.provenance.provider_symbol == "NOMINAL_BROAD_USD_INDEX"
    assert map_instrument("DTWEXBGS") == proxy.instrument
    assert map_instrument("DXY") == ProviderFailure(
        ProviderFailureCode.UNKNOWN_INSTRUMENT, "UNKNOWN", "NO_BOARD_MAPPING")


def test_board_mapping_is_order_independent_and_raw_versions_remain_distinct():
    bundle = fixture("h15_20150928.json")
    frozen = deepcopy(bundle)
    first = map_release(bundle)
    assert bundle == frozen
    bundle["facts"].reverse()
    second = map_release(bundle)
    assert [(o.fingerprint, r.fingerprint) for o, r in first] == [
        (o.fingerprint, r.fingerprint) for o, r in second]
    bundle["facts"][0]["value"] = "0.710"
    changed = map_release(bundle)
    assert changed[-1][0].value == first[-1][0].value
    assert changed[-1][0].fingerprint != first[-1][0].fingerprint


def test_malformed_fact_and_duplicate_series_do_not_erase_unrelated_facts():
    bundle = fixture("h15_20150928.json")
    baseline = map_release(bundle)
    bundle["facts"][1]["unit"] = "BASIS_POINTS"
    result = map_release(bundle)
    assert result[0] == baseline[0]
    assert result[2] == baseline[2]
    assert result[1] == ProviderFailure(ProviderFailureCode.CONFLICT, "US10Y", "INVALID_BOARD_FACT")
    bundle = fixture("h15_20150928.json")
    bundle["facts"].append(deepcopy(bundle["facts"][0]))
    result = map_release(bundle)
    assert sum(isinstance(item, ProviderFailure) and item.instrument_id == "US02Y" for item in result) == 1
    assert any(isinstance(item, tuple) and item[0].instrument.canonical_id == "US10Y_REAL" for item in result)


def test_source_and_time_conflicts_fail_closed():
    bundle = fixture("h15_20150928.json")
    bundle["source_ref"] = "https://fred.stlouisfed.org/series/DGS2"
    with pytest.raises(ValueError, match="source reference"):
        map_release(bundle)
    bundle = fixture("h15_20150928.json")
    bundle["captured_at"] = "2026-09-28T20:50:28"
    with pytest.raises(ValueError, match="timezone-aware"):
        map_release(bundle)
    bundle = fixture("h15_20150928.json")
    bundle["facts"][0]["series_id"] = "DXY"
    assert any(isinstance(item, ProviderFailure) and
               item.code is ProviderFailureCode.UNKNOWN_INSTRUMENT for item in map_release(bundle))


def test_receipt_rejects_secrets_and_incomplete_candle_claims():
    _, receipt = rows("h15_20150928.json")[0]
    assert receipt.fingerprint == replace(receipt, request_parameters=tuple(reversed(receipt.request_parameters))).fingerprint
    with pytest.raises(ValueError, match="unsafe request"):
        replace(receipt, request_parameters=receipt.request_parameters + (("api_key", "redacted"),))
    with pytest.raises(ValueError, match="incomplete"):
        replace(receipt, complete=False)
    with pytest.raises(ValueError, match="candle-close"):
        replace(receipt, availability_authority=AvailabilityAuthority(AvailabilityPrecision.CANDLE_CLOSE))
    with pytest.raises(ValueError, match="credentials"):
        replace(receipt, retention_ref="https://example.com/?token=redacted")


def test_proprietary_oanda_archives_are_not_bundled():
    root = Path(__file__).resolve().parents[1]
    assert not (root / "data").exists()
