"""R3 definitions have identity and authority, never research results or trade control."""

from dataclasses import replace
import json
import os
import subprocess
import sys

import pytest

from ragnatela.canonical import canonical_json_bytes
from ragnatela.contracts import AvailabilityPrecision, EvidenceAuthority, InstrumentKind
from ragnatela.driver_registry import REGISTRY
from ragnatela.hypotheses import (
    Channel, Driver, ExpectedSign, Feasibility, Horizon, HorizonPlan, Hypothesis,
    ResearchRegistry, ResearchStatus, SourceStatus,
)


def test_registry_is_canonical_and_order_independent():
    reversed_registry = ResearchRegistry(REGISTRY.version, tuple(reversed(REGISTRY.drivers)),
                                         tuple(reversed(REGISTRY.hypotheses)))
    assert REGISTRY.fingerprint == reversed_registry.fingerprint
    assert canonical_json_bytes(REGISTRY.payload()) == canonical_json_bytes(reversed_registry.payload())
    assert len(REGISTRY.drivers) == 13
    assert len(REGISTRY.hypotheses) == 18
    assert len({d.fingerprint for d in REGISTRY.drivers}) == 13
    assert len({h.fingerprint for h in REGISTRY.hypotheses}) == 18
    assert len(REGISTRY.fingerprint) == 64


def test_fingerprint_matches_fresh_process():
    script = "from ragnatela.driver_registry import REGISTRY; print(REGISTRY.fingerprint)"
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    observed = subprocess.check_output([sys.executable, "-B", "-c", script],
                                       text=True, env=env).strip()
    assert observed == REGISTRY.fingerprint


def test_source_identity_priority_and_channels_are_not_directional_scores():
    drivers = {d.driver_id: d for d in REGISTRY.drivers}
    assert "XAUUSD" not in drivers
    assert {d.driver_id for d in REGISTRY.drivers if d.research_status is ResearchStatus.CORE_RESEARCH} == {
        "XAGUSD", "US02Y", "US10Y", "US10Y_REAL", "USD_INDEX_PROXY_FED_BROAD"}
    assert {d.channel for d in REGISTRY.drivers} == set(Channel)
    assert drivers["DXY"].source_identity.startswith("ICE U.S. Dollar Index")
    assert drivers["DXY"].source_status is SourceStatus.DEFERRED
    assert drivers["USD_INDEX_PROXY_FED_BROAD"].source_status is SourceStatus.HISTORICAL_REPRESENTATION
    assert drivers["DXY"].fingerprint != drivers["USD_INDEX_PROXY_FED_BROAD"].fingerprint
    assert len({drivers[key].source_identity for key in ("US02Y", "US10Y", "US10Y_REAL")}) == 3
    assert "DFII10" in drivers["US10Y_REAL"].source_identity
    assert all(drivers[key].kind is InstrumentKind.DERIVED
               and drivers[key].source_status is SourceStatus.DERIVED_CANDIDATE
               for key in ("US10Y2Y", "GSR"))
    assert drivers["US10Y_BREAKEVEN"].source_status is SourceStatus.SOURCE_CANDIDATE


def test_every_hypothesis_has_null_and_explicit_feasibility():
    ids = {d.driver_id for d in REGISTRY.drivers}
    for hypothesis in REGISTRY.hypotheses:
        assert hypothesis.target_id == "XAUUSD"
        assert hypothesis.driver_id in ids
        assert hypothesis.test_statement and hypothesis.null_hypothesis
        assert hypothesis.promotion_criteria and hypothesis.rejection_criteria
        assert all(plan.limitation and plan.minimum_evidence is not EvidenceAuthority.UNKNOWN
                   and plan.minimum_precision is not AvailabilityPrecision.UNKNOWN
                   for plan in hypothesis.horizons)
    assert {h.expected_sign for h in REGISTRY.hypotheses} == set(ExpectedSign)
    assert all(plan.feasibility is Feasibility.UNSUPPORTED
               for h in REGISTRY.hypotheses if h.driver_id in {"DXY", "MOVE", "GSR", "SPX"}
               for plan in h.horizons)
    assert all(plan.feasibility is Feasibility.UNSUPPORTED
               for h in REGISTRY.hypotheses if h.driver_id in {"US02Y", "US10Y_REAL", "USD_INDEX_PROXY_FED_BROAD"}
               for plan in h.horizons if plan.horizon is Horizon.INTRADAY)
    assert all(plan.minimum_precision is not AvailabilityPrecision.DATE_LEVEL
               for h in REGISTRY.hypotheses for plan in h.horizons
               if plan.horizon in (Horizon.INTRADAY, Horizon.SESSION))


def test_invalid_identity_authority_and_duplicate_definitions_fail_closed():
    driver = REGISTRY.drivers[0]
    hypothesis = REGISTRY.hypotheses[0]
    with pytest.raises(ValueError):
        replace(driver, driver_id="XAUUSD")
    with pytest.raises(ValueError):
        replace(driver, kind=InstrumentKind.DERIVED)
    with pytest.raises(ValueError):
        replace(hypothesis, target_id="XAGUSD")
    with pytest.raises(ValueError):
        replace(hypothesis, null_hypothesis="")
    with pytest.raises(ValueError):
        replace(hypothesis, version="latest")
    with pytest.raises(ValueError):
        HorizonPlan(Horizon.INTRADAY, AvailabilityPrecision.DATE_LEVEL,
                    EvidenceAuthority.POINT_IN_TIME_CERTIFIED, Feasibility.UNSUPPORTED, "No intraday time")
    with pytest.raises(ValueError):
        ResearchRegistry("1.0.0", REGISTRY.drivers + (driver,), REGISTRY.hypotheses)
    with pytest.raises(ValueError):
        ResearchRegistry("1.0.0", REGISTRY.drivers, REGISTRY.hypotheses + (hypothesis,))
    with pytest.raises(ValueError):
        ResearchRegistry("1.0.0", REGISTRY.drivers,
                         (replace(hypothesis, channel=Channel.USD),))
    future = next(h for h in REGISTRY.hypotheses if h.driver_id == "DXY")
    with pytest.raises(ValueError):
        ResearchRegistry("1.0.0", REGISTRY.drivers,
                         (replace(future, horizons=(replace(future.horizons[0],
                                                           feasibility=Feasibility.R1_R2_RESEARCH_ONLY),)),))


def test_registry_contains_only_definitions_and_has_no_runtime_imports():
    payload = json.dumps(REGISTRY.payload(), sort_keys=True)
    assert not any(key in payload for key in ('"result"', '"p_value"', '"correlation"',
                                              '"signal"', '"trade"', '"score"', '"weight"'))
    import ragnatela.driver_registry as registry_module
    import ragnatela.hypotheses as hypotheses_module
    assert "spectral" not in registry_module.__dict__
    assert "spectral" not in hypotheses_module.__dict__
    assert "belial" not in registry_module.__dict__
    assert "belial" not in hypotheses_module.__dict__
