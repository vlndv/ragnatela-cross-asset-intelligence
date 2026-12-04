"""Synthetic, offline tests of R8 configuration and causal history semantics."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import os
import subprocess
import sys

import pytest

from ragnatela.contracts import AvailabilityPrecision, EvidenceAuthority
from ragnatela.hypotheses import Channel, Horizon
from ragnatela.regimes import RegimeSpec, RegimeState, describe_regime
from ragnatela.relationship import RelationshipState
from ragnatela.transmission import ChannelSpec, ChannelState, ChannelStatus, aggregate_channel
from tests.test_ragnatela_r7 import _metal, _synthetic_rates


_START = datetime(2025, 1, 6, 12, 30, tzinfo=timezone.utc)


def _at(slot):
    return (_START + timedelta(days=slot)).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _row(channel, slot, observations=RelationshipState.CONFIRMING, *,
         complete=True, authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION,
         precision=AvailabilityPrecision.DATE_LEVEL, stale=True):
    """R7-shaped synthetic channel; no empirical R6 or Gold assertion."""
    spec = ChannelSpec.for_channel(channel, Horizon.DAILY)
    base = aggregate_channel(specification=spec, as_of=_at(slot), relationships=())
    if not complete:
        return replace(base, state=ChannelState.INSUFFICIENT, status=ChannelStatus.PARTIAL,
                       evidence_authority=authority, availability_precision=precision,
                       stale=stale, prior_date=stale)
    if isinstance(observations, RelationshipState):
        observations = (observations,) * len(base.active_drivers)
    states = tuple(zip(base.active_drivers, observations))
    state = (ChannelState.UNDEFINED if RelationshipState.UNDEFINED in observations else
             ChannelState.CONFLICTING if {RelationshipState.CONFIRMING, RelationshipState.DIVERGENT}
             <= set(observations) else
             ChannelState.MIXED if RelationshipState.NON_CONFIRMING in observations else
             ChannelState.COHERENT)
    return replace(base, state=state, status=ChannelStatus.COMPLETE,
                   eligible_drivers=base.active_drivers, coverage=(len(base.active_drivers), len(base.active_drivers)),
                   observation_states=states, evidence_authority=authority,
                   availability_precision=precision, stale=stale, prior_date=stale)


def _regime(slot, usd=RelationshipState.CONFIRMING,
            rates=RelationshipState.CONFIRMING, *, history=(), kwargs=None):
    options = kwargs or {}
    channels = (_row(Channel.USD, slot, usd, **options.get("usd", {})),
                _row(Channel.RATES, slot, rates, **options.get("rates", {})))
    return describe_regime(specification=RegimeSpec.for_horizon(Horizon.DAILY),
                           as_of=_at(slot), channels=channels, history=history)


def test_coherence_conflict_coverage_and_exact_r7_links():
    coherent = _regime(0)
    assert coherent.state is RegimeState.COHERENT and coherent.coverage == (2, 2)
    assert coherent.eligible_channels == coherent.contributing_channels == (Channel.RATES, Channel.USD)
    assert coherent.registered_channels == tuple(sorted(Channel, key=lambda c: c.value))
    assert coherent.horizon_excluded_channels == (Channel.PRECIOUS_METALS,)
    assert coherent.deferred_channels == (Channel.INFLATION_EXPECTATIONS, Channel.RISK)
    assert coherent.single_driver_channels == (Channel.USD,)
    assert coherent.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert coherent.availability_precision is AvailabilityPrecision.DATE_LEVEL
    assert coherent.stale_channels == coherent.prior_date_channels == (Channel.RATES, Channel.USD)
    assert coherent.evidence_support == {
        "eligible_channels": 2, "active_channels": 2, "contributing_channels": 2,
        "single_driver_channels": 1, "insufficient_channels": 0,
        "undefined_channels": 0, "conflicting_channels": 0, "persistence_slots": 1}
    assert all(identifier and spec and result for _, identifier, spec, result in coherent.r7_links)
    fragmented = _regime(0, usd=RelationshipState.DIVERGENT)
    assert fragmented.state is RegimeState.FRAGMENTED
    assert len(fragmented.conflicts) == 1
    assert fragmented.conflicting_channels == (Channel.RATES, Channel.USD)
    assert fragmented.conflicts[0].nature == "R7_OBSERVATION_CONFIGURATION_DIFFERS"
    assert {fragmented.conflicts[0].left_r7_id, fragmented.conflicts[0].right_r7_id} == {
        identifier for _, identifier, _, _ in fragmented.r7_links}
    assert {fragmented.conflicts[0].left_r7_fingerprint,
            fragmented.conflicts[0].right_r7_fingerprint} == {
        result for _, _, _, result in fragmented.r7_links}
    assert fragmented.fingerprint != coherent.fingerprint
    internal = _regime(0, rates=(RelationshipState.CONFIRMING,
                                 RelationshipState.DIVERGENT, RelationshipState.CONFIRMING))
    assert internal.state is RegimeState.FRAGMENTED
    assert Channel.RATES in internal.conflicting_channels


def test_insufficient_undefined_and_rates_limit():
    limited = _regime(0, kwargs={"rates": {"complete": False}})
    assert limited.state is RegimeState.INSUFFICIENT and limited.coverage == (1, 2)
    assert limited.insufficient_channels == (Channel.RATES,)
    assert limited.single_driver_channels == (Channel.USD,)
    assert limited.evidence_authority is None  # no cross-channel configuration supported
    assert limited.stale_channels == limited.prior_date_channels == (Channel.RATES, Channel.USD)
    undefined = describe_regime(specification=RegimeSpec.for_horizon(Horizon.DAILY),
                                as_of=_at(0), channels=(_row(Channel.RATES, 0,
                                RelationshipState.UNDEFINED),))
    assert undefined.state is RegimeState.UNDEFINED and undefined.undefined_channels == (Channel.RATES,)
    assert undefined.missing_channels == (Channel.USD,)
    assert describe_regime(specification=RegimeSpec.for_horizon(Horizon.DAILY),
                           as_of=_at(0), channels=()).state is RegimeState.INSUFFICIENT
    metal_spec = RegimeSpec.for_horizon(Horizon.INTRADAY)
    assert metal_spec.channels[0].channel is Channel.PRECIOUS_METALS
    assert describe_regime(specification=metal_spec, as_of=_at(0), channels=()).coverage == (0, 1)
    real_r7_metal = _metal()
    intraday = describe_regime(specification=metal_spec, as_of=real_r7_metal.as_of,
                               channels=(real_r7_metal,))
    assert intraday.state is RegimeState.INSUFFICIENT and intraday.coverage == (1, 1)
    assert intraday.single_driver_channels == (Channel.PRECIOUS_METALS,)
    assert intraday.r7_links[0][1] == real_r7_metal.result_id
    assert intraday.r7_links[0][3] == real_r7_metal.fingerprint


def test_r7_internal_conflict_links_survive_regime_aggregation():
    spec, relationships, at = _synthetic_rates((RelationshipState.CONFIRMING,
                                                RelationshipState.CONFIRMING,
                                                RelationshipState.DIVERGENT))
    rates = aggregate_channel(specification=spec, as_of=at, relationships=relationships)
    usd = _row(Channel.USD, 0)
    regime = describe_regime(specification=RegimeSpec.for_horizon(Horizon.DAILY),
                             as_of=at, channels=(usd, rates))
    assert regime.state is RegimeState.FRAGMENTED
    assert len(regime.r7_conflicts) == len(rates.conflicts) == 2
    assert all(c is Channel.RATES and r7 == rates.fingerprint
               for c, r7, _, _ in regime.r7_conflicts)


def test_transitions_need_two_old_and_two_new_valid_slots_and_churn_is_explicit():
    a = _regime(0)
    b = _regime(1, history=(a,))
    first = _regime(2, usd=RelationshipState.DIVERGENT, history=(a, b))
    assert (a.persistence, b.persistence, first.persistence) == (1, 2, 1)
    assert first.state is RegimeState.FRAGMENTED and first.transition is None
    confirmed = _regime(3, usd=RelationshipState.DIVERGENT, history=(a, b, first))
    assert confirmed.state is RegimeState.TRANSITIONING
    assert confirmed.configuration is RegimeState.FRAGMENTED and confirmed.persistence == 2
    assert confirmed.transition.from_state is RegimeState.COHERENT
    assert confirmed.transition.to_state is RegimeState.FRAGMENTED
    assert confirmed.transition.prior_persistence == 2
    assert confirmed.transition.changed_channels == (Channel.USD,)
    settled = _regime(4, usd=RelationshipState.DIVERGENT, history=(a, b, first, confirmed))
    assert settled.state is RegimeState.FRAGMENTED and settled.persistence == 3
    back_one = _regime(5, history=(a, b, first, confirmed, settled))
    back_two = _regime(6, history=(a, b, first, confirmed, settled, back_one))
    assert back_one.transition is None and back_two.state is RegimeState.TRANSITIONING
    assert back_two.transition.from_state is RegimeState.FRAGMENTED
    churn = _regime(3, history=(a, b, first))
    assert churn.state is RegimeState.COHERENT and churn.transition is None
    assert churn.persistence == 1  # no hidden hysteresis or calendar interpolation


def test_authority_horizon_order_and_history_guards():
    options = {"usd": {"authority": EvidenceAuthority.POINT_IN_TIME_CERTIFIED,
                       "precision": AvailabilityPrecision.EXACT_TIMESTAMP, "stale": False}}
    result = _regime(0, kwargs=options)
    assert result.evidence_authority is EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION
    assert result.availability_precision is AvailabilityPrecision.DATE_LEVEL
    assert result.stale_channels == result.prior_date_channels == (Channel.RATES,)
    unknown = _regime(0, kwargs={"rates": {"authority": EvidenceAuthority.UNKNOWN}})
    assert unknown.state is RegimeState.INSUFFICIENT and unknown.undefined_channels == (Channel.RATES,)
    spec = RegimeSpec.for_horizon(Horizon.DAILY)
    rows = (_row(Channel.USD, 0), _row(Channel.RATES, 0))
    assert describe_regime(specification=spec, as_of=_at(0), channels=rows).fingerprint == \
           describe_regime(specification=spec, as_of=_at(0), channels=rows[::-1]).fingerprint
    with pytest.raises(ValueError, match="mismatch"):
        describe_regime(specification=spec, as_of=_at(0), channels=rows + (rows[0],))
    with pytest.raises(ValueError, match="mismatch"):
        describe_regime(specification=spec, as_of=_at(0), channels=(
            aggregate_channel(specification=ChannelSpec.for_channel(Channel.PRECIOUS_METALS,
                               Horizon.INTRADAY), as_of=_at(0), relationships=()),))
    with pytest.raises(ValueError):
        RegimeSpec.for_horizon(Horizon.SESSION)
    with pytest.raises(ValueError, match="past"):
        _regime(0, history=(result,))
    with pytest.raises(ValueError, match="ordered"):
        _regime(2, history=(_regime(1), result))


def test_fresh_process_fingerprint_and_neutral_states():
    assert all(token not in RegimeState.__members__ for token in
               ("BULLISH_GOLD", "BEARISH_GOLD", "BUY", "SELL", "LONG", "SHORT"))
    expected = _regime(0).fingerprint
    code = "from tests.test_ragnatela_r8 import _regime; print(_regime(0).fingerprint)"
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    command = [sys.executable, "-B", "-c", code]
    assert subprocess.check_output(command, env=env, text=True).strip() == expected
    assert subprocess.check_output(command, env=env, text=True).strip() == expected
