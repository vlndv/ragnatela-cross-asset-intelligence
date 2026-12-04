"""Offline mapping of pinned Federal Reserve H.15 and H.10 release facts."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from types import MappingProxyType

from ragnatela.canonical import canonical_json_bytes
from ragnatela.acquisition import AcquisitionReceipt
from ragnatela.contracts import (
    AvailabilityAuthority, AvailabilityPrecision, EvidenceAuthority, Frequency, Instrument,
    InstrumentKind, Provenance, ScalarObservation, _utc,
)
from ragnatela.providers import ProviderFailure, ProviderFailureCode


_PERCENT = "PERCENT_PER_ANNUM"
_INDEX = "INDEX_JAN_2006_100"
_RETENTION_REF = "https://www.federalreserve.gov/disclaimer.htm"
_MAPPING_VERSION = "R1_R2_BOARD_V1"
_SERIES = MappingProxyType({
    "DGS2": ("H15", "TREASURY_CONSTANT_MATURITY_NOMINAL_2Y",
             Instrument("US02Y", "RATES", "TREASURY_NOMINAL_2Y", _PERCENT, InstrumentKind.OBSERVED)),
    "DGS10": ("H15", "TREASURY_CONSTANT_MATURITY_NOMINAL_10Y",
              Instrument("US10Y", "RATES", "TREASURY_NOMINAL_10Y", _PERCENT, InstrumentKind.OBSERVED)),
    "DFII10": ("H15", "TREASURY_CONSTANT_MATURITY_TIPS_10Y",
               Instrument("US10Y_REAL", "RATES", "TREASURY_TIPS_10Y", _PERCENT, InstrumentKind.OBSERVED)),
    "DTWEXBGS": ("H10", "NOMINAL_BROAD_USD_INDEX",
                 Instrument("USD_INDEX_PROXY_FED_BROAD", "FX_INDEX", "FED_NOMINAL_BROAD_DOLLAR",
                            _INDEX, InstrumentKind.OBSERVED)),
})


def map_instrument(series_id: str) -> Instrument | ProviderFailure:
    """FRED distribution IDs map to Board release rows; DXY has no alias."""
    entry = _SERIES.get(series_id) if isinstance(series_id, str) else None
    if entry is None:
        return ProviderFailure(ProviderFailureCode.UNKNOWN_INSTRUMENT, "UNKNOWN", "NO_BOARD_MAPPING")
    return entry[2]


def _calendar(value: object) -> date:
    if not isinstance(value, str):
        raise ValueError("calendar date must be ISO text")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("invalid calendar date") from exc
    if parsed.isoformat() != value:
        raise ValueError("calendar date must be canonical ISO text")
    return parsed


def _captured(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("capture timestamp must be ISO text")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("invalid capture timestamp") from exc
    return _utc(parsed)


def map_release(bundle: Mapping) -> tuple[tuple[ScalarObservation, AcquisitionReceipt] | ProviderFailure, ...]:
    """Map one immutable, sanitized Board release fixture with no network access."""
    if not isinstance(bundle, Mapping) or set(bundle) != {
        "schema", "release", "source_ref", "release_date", "captured_at", "facts"
    } or bundle["schema"] != "RAGNATELA_BOARD_RELEASE_V1":
        raise ValueError("invalid Board release fixture")
    release = bundle["release"]
    if not isinstance(release, str) or release not in {"H15", "H10"}:
        raise ValueError("unsupported Board release")
    release_date = _calendar(bundle["release_date"])
    source_ref = f"https://www.federalreserve.gov/releases/{release.lower()}/{release_date:%Y%m%d}/"
    if bundle["source_ref"] != source_ref:
        raise ValueError("Board source reference mismatch")
    captured_at = _captured(bundle["captured_at"])
    facts = bundle["facts"]
    if not isinstance(facts, list) or not facts:
        raise ValueError("Board facts must be a nonempty list")
    mapped = []
    counts = {}
    conflicted = set()
    for fact in facts:
        if isinstance(fact, Mapping) and isinstance(fact.get("series_id"), str):
            series_id = fact["series_id"]
            counts[series_id] = counts.get(series_id, 0) + 1
    for fact in facts:
        series_id = fact.get("series_id") if isinstance(fact, Mapping) else None
        entry = _SERIES.get(series_id) if isinstance(series_id, str) else None
        instrument_id = entry[2].canonical_id if entry is not None else "UNKNOWN"
        if entry is not None and counts[series_id] > 1:
            if series_id not in conflicted:
                mapped.append(ProviderFailure(ProviderFailureCode.CONFLICT, instrument_id,
                                              "DUPLICATE_BOARD_SERIES"))
                conflicted.add(series_id)
            continue
        try:
            mapped.append(_map_fact(fact, release, release_date, source_ref, captured_at))
        except ValueError:
            code = (ProviderFailureCode.UNKNOWN_INSTRUMENT if entry is None
                    else ProviderFailureCode.CONFLICT)
            mapped.append(ProviderFailure(code, instrument_id, "INVALID_BOARD_FACT"))
    return tuple(sorted(mapped, key=lambda result: (result[0].instrument.canonical_id
                                                    if isinstance(result, tuple) else result.instrument_id)))


def _map_fact(fact: Mapping, release: str, release_date: date, source_ref: str,
              captured_at: datetime) -> tuple[ScalarObservation, AcquisitionReceipt]:
    if not isinstance(fact, Mapping) or set(fact) != {
        "series_id", "source_row", "observation_date", "unit", "value"
    }:
        raise ValueError("invalid Board fact")
    series_id = fact["series_id"]
    entry = _SERIES.get(series_id) if isinstance(series_id, str) else None
    if entry is None or entry[0] != release:
        raise ValueError("unknown series or release mismatch")
    source_release, source_row, instrument = entry
    if fact["source_row"] != source_row or fact["unit"] != instrument.unit:
        raise ValueError("Board row or unit mismatch")
    observed_on = _calendar(fact["observation_date"])
    if observed_on > release_date:
        raise ValueError("observation date exceeds release date")
    if not isinstance(fact["value"], str):
        raise ValueError("Board value must be decimal text")
    try:
        value = Decimal(fact["value"])
    except InvalidOperation as exc:
        raise ValueError("invalid Board decimal") from exc
    if not value.is_finite():
        raise ValueError("Board value must be finite")
    sanitized = {"source_ref": source_ref, "release": source_release,
                 "release_date": release_date.isoformat(), "fact": dict(fact)}
    raw_sha256 = sha256(canonical_json_bytes(sanitized)).hexdigest()
    provenance = Provenance("FEDERAL_RESERVE_BOARD", source_row, source_ref,
                            raw_sha256, captured_at)
    authority = AvailabilityAuthority(AvailabilityPrecision.DATE_LEVEL, release_date)
    observation = ScalarObservation(
        instrument=instrument, event_time=observed_on, available_at=None,
        frequency=Frequency.D1, unit=instrument.unit, provenance=provenance,
        version=_MAPPING_VERSION, availability_authority=authority, value=value,
        evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION,
    )
    receipt = AcquisitionReceipt(
        instrument=instrument, provenance=provenance,
        request_parameters=(("release_date", release_date.isoformat()),
                            ("observation_date", observed_on.isoformat()),
                            ("series_id", series_id)),
        source_event_time=observed_on, frequency=Frequency.D1, complete=None,
        mapping_version=_MAPPING_VERSION, availability_authority=authority,
        evidence_authority=EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION,
        retention_ref=_RETENTION_REF,
    )
    return observation, receipt
