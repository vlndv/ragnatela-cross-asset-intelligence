"""Synthetic R7 channel evidence; no empirical Gold or trade findings."""

from dataclasses import replace
import os
import subprocess
import sys

import pytest

from ragnatela.association import AssociationSpec
from ragnatela.contracts import AvailabilityPrecision, EvidenceAuthority
from ragnatela.hypotheses import Channel, Horizon
from ragnatela.relationship import RelationshipState
from ragnatela.transmission import (
    ChannelSpec, ChannelState, ChannelStatus, _classify, aggregate_channel,
)
from tests.test_ragnatela_r6 import _run


_TARGET = (1, 2, 1, 2, 1, 3)
_DRIVER = (1, 2, 1, 2, 1, 3)


def _metal(result=None):
    result = result or _run(_TARGET, _DRIVER)
    return aggregate_channel(specification=ChannelSpec.for_channel(
        Channel.PRECIOUS_METALS, Horizon.INTRADAY), as_of=result.as_of,
        relationships=(result,))


def test_canonical_r3_membership_and_single_driver_limits():
    metal = _metal()
    assert metal.state is ChannelState.COHERENT and metal.status is ChannelStatus.COMPLETE
    assert metal.result_id == "PRECIOUS_METALS_INTRADAY_CHANNEL_R7_V1" and metal.version == "R7_V1"
    assert metal.registered_drivers == ("GSR", "XAGUSD")
    assert metal.active_drivers == ("XAGUSD",) and metal.deferred_drivers == ("GSR",)
    assert metal.coverage == (1, 1) and metal.redundant_pairs == ()
    assert metal.contributing[0][0] == "XAGUSD"
    assert metal.contributing[0][1] == metal.specification.relationships[0].hypothesis.fingerprint
    assert metal.contributing[0][3] == _run(_TARGET, _DRIVER).fingerprint
    assert metal.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert metal.availability_precision is AvailabilityPrecision.CANDLE_CLOSE
    assert not metal.stale and not metal.prior_date
    assert ChannelSpec.for_channel(Channel.USD, Horizon.DAILY).relationships[0].hypothesis.driver_id == "USD_INDEX_PROXY_FED_BROAD"
    rates = ChannelSpec.for_channel(Channel.RATES, Horizon.DAILY)
    assert tuple(s.hypothesis.driver_id for s in rates.relationships) == ("US02Y", "US10Y", "US10Y_REAL")
    empty = aggregate_channel(specification=rates, as_of=metal.as_of, relationships=())
    assert empty.coverage == (0, 3) and empty.state is ChannelState.UNDEFINED
    assert empty.status is ChannelStatus.UNAVAILABLE
    assert empty.redundant_pairs == (("US02Y", "US10Y"), ("US02Y", "US10Y_REAL"),
                                     ("US10Y", "US10Y_REAL"))
    with pytest.raises(ValueError):
        ChannelSpec.for_channel(Channel.RISK, Horizon.DAILY)
    with pytest.raises(ValueError):
        ChannelSpec.for_channel(Channel.INFLATION_EXPECTATIONS, Horizon.DAILY)
    with pytest.raises(ValueError):
        ChannelSpec.for_channel(Channel.RATES, Horizon.INTRADAY)


@pytest.mark.parametrize("target,driver,state", [
    ((1, 2, 3, 4, 5, 0.1), (1, 2, 3, 4, 5, 3), ChannelState.MIXED),
    ((1, 2, 3, 4, 5, -3), (1, 2, 3, 4, 5, 3), ChannelState.COHERENT),
])
def test_single_driver_observation_without_independent_corroboration(target, driver, state):
    result = _run(target, driver)
    channel = _metal(result)
    assert channel.state is state and channel.coverage == (1, 1)
    assert channel.conflicts == ()
    assert channel.observation_states == (("XAGUSD", result.observation_state),)


def test_weakening_and_undefined_are_distinct():
    weakening = _run((1, 2, 3, 4, 5, -8), (1, 2, 3, 4, 5, 8))
    channel = _metal(weakening)
    assert channel.state is ChannelState.WEAKENING
    assert channel.weakening_drivers == ("XAGUSD",)
    assert channel.observation_states == (("XAGUSD", RelationshipState.DIVERGENT),)
    undefined = _run(_TARGET, _DRIVER, hypothesis="XAG_RELATIVE_STRENGTH")
    # The R7 selection is fixed to the R3 XAG confirmation slice.
    with pytest.raises(ValueError, match="identity"):
        _metal(undefined)
    absent = replace(_run(_TARGET, _DRIVER), observation_state=RelationshipState.UNDEFINED,
                     state=RelationshipState.UNDEFINED)
    channel = _metal(absent)
    assert channel.state is ChannelState.UNDEFINED
    assert channel.status is ChannelStatus.PARTIAL
    assert channel.undefined_drivers == ("XAGUSD",) and channel.coverage == (0, 1)


def test_conflict_precedence_and_non_voting_semantics():
    c, d, n = (RelationshipState.CONFIRMING, RelationshipState.DIVERGENT,
               RelationshipState.NON_CONFIRMING)
    assert _classify((c, c, d), False, False) is ChannelState.CONFLICTING
    assert _classify((c, d, n), True, True) is ChannelState.CONFLICTING
    assert _classify((c,), True, True) is ChannelState.INSUFFICIENT
    assert _classify((c,), False, True) is ChannelState.WEAKENING
    assert _classify((c, n), False, False) is ChannelState.MIXED
    assert _classify((d, d), False, False) is ChannelState.COHERENT
    assert _classify((), False, False) is ChannelState.UNDEFINED


def _synthetic_rates(states):
    """Construct R6-shaped cases for R7 conflict semantics, not empirical R6 findings."""
    base = _run(_TARGET, _DRIVER)
    spec = ChannelSpec.for_channel(Channel.RATES, Horizon.DAILY)
    results = []
    for index, (item, state) in enumerate(zip(spec.relationships, states)):
        association = replace(base.association, specification=AssociationSpec(
            item.association_hypothesis_id, Horizon.DAILY))
        results.append(replace(
            base, specification=item, association=association,
            state=state, observation_state=(RelationshipState.CONFIRMING
                                            if state is RelationshipState.RELATIONSHIP_WEAKENING else state),
            evidence_authority=(EvidenceAuthority.POINT_IN_TIME_CERTIFIED if index == 0 else
                                EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION),
            availability_precision=AvailabilityPrecision.DATE_LEVEL,
            stale=True, prior_date=True,
        ))
    return spec, tuple(results), base.as_of


def test_synthetic_multi_driver_conflict_coverage_and_input_order():
    c, d, n, w, u = (RelationshipState.CONFIRMING, RelationshipState.DIVERGENT,
                     RelationshipState.NON_CONFIRMING, RelationshipState.RELATIONSHIP_WEAKENING,
                     RelationshipState.UNDEFINED)
    spec, rows, at = _synthetic_rates((c, c, d))
    conflict = aggregate_channel(specification=spec, as_of=at, relationships=rows)
    reversed_result = aggregate_channel(specification=spec, as_of=at, relationships=rows[::-1])
    assert conflict.fingerprint == reversed_result.fingerprint
    assert conflict.state is ChannelState.CONFLICTING and conflict.coverage == (3, 3)
    assert len(conflict.conflicts) == 2  # no two-against-one majority rule
    assert all(item.nature == "CONFIRMING_VS_DIVERGENT" and item.horizon is Horizon.DAILY
               and (item.eligible_count, item.active_count) == (3, 3) for item in conflict.conflicts)
    assert all({item.left_state, item.right_state} == {c, d} for item in conflict.conflicts)
    assert {item.right_r6_id for item in conflict.conflicts} == {rows[2].fingerprint}
    assert conflict.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert conflict.availability_precision is AvailabilityPrecision.DATE_LEVEL
    assert conflict.stale and conflict.prior_date
    assert conflict.redundant_pairs == (("US02Y", "US10Y"), ("US02Y", "US10Y_REAL"),
                                        ("US10Y", "US10Y_REAL"))
    assert aggregate_channel(specification=spec, as_of=at, relationships=rows[:2]).state is ChannelState.INSUFFICIENT
    assert aggregate_channel(specification=spec, as_of=at, relationships=_synthetic_rates((c, n, c))[1]).state is ChannelState.MIXED
    assert aggregate_channel(specification=spec, as_of=at, relationships=_synthetic_rates((c, c, c))[1]).state is ChannelState.COHERENT
    weak = aggregate_channel(specification=spec, as_of=at, relationships=_synthetic_rates((w, c, c))[1])
    assert weak.state is ChannelState.WEAKENING and weak.weakening_drivers == ("US02Y",)
    partial = aggregate_channel(specification=spec, as_of=at, relationships=_synthetic_rates((u, c, c))[1])
    assert partial.state is ChannelState.INSUFFICIENT and partial.undefined_drivers == ("US02Y",)


def test_identity_input_order_and_authority_fail_closed():
    result = _run(_TARGET, _DRIVER)
    spec = ChannelSpec.for_channel(Channel.PRECIOUS_METALS, Horizon.INTRADAY)
    assert _metal(result).fingerprint == _metal(result).fingerprint
    assert _metal(result).fingerprint != _metal(replace(result, stale=True)).fingerprint
    weak = _metal(replace(result, evidence_authority=EvidenceAuthority.UNKNOWN,
                          availability_precision=AvailabilityPrecision.UNKNOWN,
                          stale=True, prior_date=True))
    assert weak.state is ChannelState.UNDEFINED and weak.coverage == (0, 1)
    assert weak.evidence_authority is EvidenceAuthority.UNKNOWN
    assert weak.availability_precision is AvailabilityPrecision.UNKNOWN
    assert weak.stale and weak.prior_date
    missing_authority = _metal(replace(result, evidence_authority=None,
                                       availability_precision=None))
    assert missing_authority.coverage == (0, 1)
    assert missing_authority.evidence_authority is EvidenceAuthority.UNKNOWN
    assert missing_authority.availability_precision is AvailabilityPrecision.UNKNOWN
    with pytest.raises(ValueError, match="mismatch"):
        aggregate_channel(specification=spec, as_of=result.as_of, relationships=(result, result))
    with pytest.raises(ValueError, match="mismatch"):
        aggregate_channel(specification=spec, as_of="2025-01-06T12:35:00.000000Z", relationships=(result,))
    with pytest.raises(ValueError):
        aggregate_channel(specification=spec, as_of=result.as_of, relationships=(_run(
            _TARGET, _DRIVER, hypothesis="XAG_DIVERGENCE"),))
    with pytest.raises(ValueError):
        aggregate_channel(specification=spec, as_of=result.as_of.replace("Z", "+00:00"), relationships=())


def test_fresh_process_fingerprint():
    fingerprint = _metal().fingerprint
    script = ("from tests.test_ragnatela_r7 import _metal; print(_metal().fingerprint)")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    command = [sys.executable, "-B", "-c", script]
    assert subprocess.check_output(command, env=env, text=True).strip() == fingerprint
    assert subprocess.check_output(command, env=env, text=True).strip() == fingerprint
