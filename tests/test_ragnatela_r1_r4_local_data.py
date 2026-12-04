"""Offline local-boundary tests use explicitly synthetic prices only."""

from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

import pytest

from ragnatela.canonical import canonical_json_bytes
from ragnatela import (
    AcquisitionReceipt, AvailabilityAuthority, AvailabilityPrecision,
    EvidenceAuthority, Frequency, ObservationStatus, Provenance, Snapshot,
    SnapshotItem,
)
from ragnatela.local_data import (
    DATA_ROOT_ENV, LocalCandleStore, map_candles, map_instrument, resolve_data_root,
)
from ragnatela.providers import ProviderFailure, ProviderFailureCode


UTC = timezone.utc
FIXTURE = Path(__file__).parent / "fixtures" / "ragnatela_r1r4" / "synthetic_metals.json"
FIXTURE_SHA256 = "bcd84f23b0c45ade8d486def6679a52e5e9f774a68b8a28678142d7e56287510"
CAPTURE = datetime(2025, 1, 3, 12, tzinfo=UTC)
START = datetime(2025, 1, 3, 11, 55, tzinfo=UTC)


def cases():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == FIXTURE_SHA256
    fixture = json.loads(raw)
    assert fixture["schema"] == "RAGNATELA_SYNTHETIC_METALS_V1"
    assert "SYNTHETIC TEST DATA ONLY" in fixture["notice"]
    return fixture["cases"]


def receipt(payload):
    symbol = payload["instrument"]
    instrument = map_instrument("SYNTHETIC", symbol)
    return AcquisitionReceipt(
        instrument=instrument,
        provenance=Provenance("SYNTHETIC", symbol, "synthetic-fixture",
                              sha256(canonical_json_bytes(payload)).hexdigest(), CAPTURE),
        request_parameters=(("granularity", "M5"), ("price", "M")),
        source_event_time=START, frequency=Frequency.M5, complete=True,
        mapping_version="SYNTHETIC_R1_R4_V1",
        availability_authority=AvailabilityAuthority(AvailabilityPrecision.CANDLE_CLOSE),
        evidence_authority=EvidenceAuthority.UNKNOWN, retention_ref="synthetic-fixture",
    )


def test_explicit_synthetic_mapping_and_oanda_identity_are_distinct():
    assert map_instrument("OANDA", "XAU_USD").canonical_id == "XAUUSD"
    assert map_instrument("OANDA", "XAG_USD").canonical_id == "XAGUSD"
    assert map_instrument("SYNTHETIC", "SYNTH_XAU").canonical_id == "XAUUSD"
    assert map_instrument("SYNTHETIC", "SYNTH_XAG").canonical_id == "XAGUSD"
    assert isinstance(map_instrument("OANDA", "SYNTH_XAU"), ProviderFailure)
    assert isinstance(map_instrument("SYNTHETIC", "XAU_USD"), ProviderFailure)
    assert isinstance(map_instrument("OANDA", "DXY"), ProviderFailure)


@pytest.mark.parametrize("name,canonical_id", [
    ("gold_complete", "XAUUSD"), ("silver_complete", "XAGUSD"),
])
def test_synthetic_candles_have_utc_close_unknown_evidence_and_stable_fingerprint(name, canonical_id):
    payload = cases()[name]
    acquisition = receipt(payload)
    observations = map_candles(payload, acquisition)
    assert len(observations) == 1
    observation = observations[0]
    assert observation.instrument.canonical_id == canonical_id
    assert observation.provenance.provider == "SYNTHETIC"
    assert observation.evidence_authority is EvidenceAuthority.UNKNOWN
    assert observation.availability_authority.precision is AvailabilityPrecision.CANDLE_CLOSE
    assert observation.start_time == START and observation.event_time == CAPTURE
    assert observation.fingerprint == map_candles(deepcopy(payload), receipt(payload))[0].fingerprint
    assert acquisition.fingerprint == replace(acquisition).fingerprint
    with pytest.raises(ValueError, match="uncertified"):
        Snapshot(CAPTURE, (SnapshotItem(observation.instrument, ObservationStatus.FRESH,
                                        observation),))


def test_incomplete_and_malformed_synthetic_candles_fail_closed():
    payload = cases()["gold_incomplete"]
    result = map_candles(payload, receipt(payload))
    assert result == ProviderFailure(ProviderFailureCode.CONFLICT, "XAUUSD",
                                     "INVALID_LOCAL_CANDLE_PAYLOAD")
    payload = deepcopy(cases()["gold_complete"])
    acquisition = receipt(payload)
    payload["candles"][0]["time"] = "2025-01-03T11:55:00"
    assert isinstance(map_candles(payload, acquisition), ProviderFailure)
    payload = deepcopy(cases()["gold_complete"])
    altered = replace(receipt(payload), provenance=replace(
        receipt(payload).provenance, raw_sha256="0" * 64))
    assert isinstance(map_candles(payload, altered), ProviderFailure)
    payload = deepcopy(cases()["gold_complete"])
    premature = replace(receipt(payload), provenance=replace(
        receipt(payload).provenance,
        captured_at=datetime(2025, 1, 3, 11, 59, tzinfo=UTC)))
    assert isinstance(map_candles(payload, premature), ProviderFailure)
    payload = deepcopy(cases()["gold_complete"])
    payload["fixture_kind"] = "OANDA"
    assert isinstance(map_candles(payload, acquisition), ProviderFailure)
    payload = deepcopy(cases()["gold_complete"])
    payload["Authorization"] = "forbidden"
    assert isinstance(map_candles(payload, acquisition), ProviderFailure)


def test_external_root_required_and_missing_never_substitutes_synthetic(tmp_path):
    repository = Path(__file__).resolve().parents[1]
    with pytest.raises(ValueError, match="absolute"):
        resolve_data_root("relative/path", {})
    with pytest.raises(ValueError, match="outside the repository"):
        resolve_data_root(repository / "local-market-data", {})
    assert resolve_data_root(environment={}) is None
    assert resolve_data_root(environment={DATA_ROOT_ENV: str(tmp_path)}) == tmp_path.resolve()
    acquisition = receipt(cases()["gold_complete"])
    unavailable = LocalCandleStore(environment={}).load(acquisition)
    assert unavailable == ProviderFailure(ProviderFailureCode.SOURCE_UNAVAILABLE, "XAUUSD",
                                          "LOCAL_PAYLOAD_UNAVAILABLE")
    missing = LocalCandleStore(root=tmp_path).load(acquisition)
    assert missing == unavailable


def test_local_payload_is_hash_bound_and_source_specific(tmp_path):
    payload = cases()["silver_complete"]
    acquisition = receipt(payload)
    store = LocalCandleStore(root=tmp_path, environment={})
    path = store.path_for(acquisition)
    assert path.is_relative_to(tmp_path)
    assert path.parts[-4:-1] == ("synthetic", "SYNTH_XAG", "M5")
    path.parent.mkdir(parents=True)
    path.write_bytes(canonical_json_bytes(payload))
    loaded = store.load(acquisition)
    assert loaded == map_candles(payload, acquisition)
    assert loaded[0].provenance.raw_sha256 == acquisition.provenance.raw_sha256
    assert loaded[0].provenance.provider == "SYNTHETIC"
    mismatched = replace(acquisition, provenance=replace(
        acquisition.provenance, provider="OANDA", provider_symbol="XAG_USD"))
    assert store.load(mismatched) == ProviderFailure(
        ProviderFailureCode.SOURCE_UNAVAILABLE, "XAGUSD", "LOCAL_PAYLOAD_UNAVAILABLE")
    path.write_text(path.read_text(encoding="utf-8").replace("20.10", "20.11"), encoding="utf-8")
    assert store.load(acquisition) == ProviderFailure(
        ProviderFailureCode.CONFLICT, "XAGUSD", "INVALID_LOCAL_PAYLOAD")
