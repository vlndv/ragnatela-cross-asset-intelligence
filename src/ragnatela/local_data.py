"""Read receipt-bound candle payloads from an explicitly external local root."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import os
from pathlib import Path

from ragnatela.canonical import canonical_json_bytes
from ragnatela.acquisition import AcquisitionReceipt
from ragnatela.contracts import (
    AvailabilityPrecision, CandleObservation, EvidenceAuthority, Frequency,
    Instrument, InstrumentKind, _utc,
)
from ragnatela.providers import ProviderFailure, ProviderFailureCode


DATA_ROOT_ENV = "RAGNATELA_DATA_ROOT"
_REPOSITORY = Path(__file__).resolve().parents[2]
_SYMBOLS = {
    "OANDA": {"XAU_USD": "XAU", "XAG_USD": "XAG"},
    "SYNTHETIC": {"SYNTH_XAU": "XAU", "SYNTH_XAG": "XAG"},
}


def resolve_data_root(root: str | Path | None = None,
                      environment: Mapping[str, str] | None = None) -> Path | None:
    """Require an explicit absolute root outside this repository."""
    values = os.environ if environment is None else environment
    selected = root if root is not None else values.get(DATA_ROOT_ENV)
    if selected is None or selected == "":
        return None
    path = Path(selected)
    if not path.is_absolute():
        raise ValueError("Ragnatela data root must be absolute")
    resolved = path.resolve()
    if resolved == _REPOSITORY or resolved.is_relative_to(_REPOSITORY):
        raise ValueError("Ragnatela data root must be outside the repository")
    return resolved


def map_instrument(provider: str, symbol: str) -> Instrument | ProviderFailure:
    """Resolve only the two metal identities; synthetic is an explicit source."""
    base = (_SYMBOLS.get(provider, {}).get(symbol)
            if isinstance(provider, str) and isinstance(symbol, str) else None)
    if base is None:
        return ProviderFailure(ProviderFailureCode.UNKNOWN_INSTRUMENT, "UNKNOWN",
                               "NO_LOCAL_METAL_MAPPING")
    return Instrument("XAUUSD" if base == "XAU" else "XAGUSD", "COMMODITY", "SPOT",
                      "USD_PER_TROY_OUNCE", InstrumentKind.OBSERVED, base, "USD")


def _timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("candle time must be text")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("invalid candle time") from exc
    return _utc(parsed)


def _price(value: object) -> Decimal:
    if not isinstance(value, str):
        raise ValueError("candle price must be decimal text")
    try:
        price = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("invalid candle price") from exc
    if not price.is_finite() or price <= 0:
        raise ValueError("candle price must be positive and finite")
    return price


def map_candles(payload: object, receipt: AcquisitionReceipt) -> tuple[CandleObservation, ...] | ProviderFailure:
    """Map one bounded response without confusing synthetic and provider facts."""
    if not isinstance(receipt, AcquisitionReceipt):
        raise ValueError("acquisition receipt is required")
    provider = receipt.provenance.provider
    symbol = receipt.provenance.provider_symbol
    instrument = map_instrument(provider, symbol)
    if isinstance(instrument, ProviderFailure):
        return instrument
    if (receipt.instrument != instrument or receipt.frequency is not Frequency.M5
            or receipt.complete is not True
            or receipt.availability_authority.precision is not AvailabilityPrecision.CANDLE_CLOSE
            or receipt.evidence_authority is not (
                EvidenceAuthority.UNKNOWN if provider == "SYNTHETIC"
                else EvidenceAuthority.HISTORICAL_PROVIDER_REPRESENTATION)):
        return ProviderFailure(ProviderFailureCode.CONFLICT, instrument.canonical_id,
                               "RECEIPT_SOURCE_MISMATCH")
    try:
        if sha256(canonical_json_bytes(payload)).hexdigest() != receipt.provenance.raw_sha256:
            raise ValueError("receipt payload hash mismatch")
        expected_keys = ({"fixture_kind", "instrument", "granularity", "candles"}
                         if provider == "SYNTHETIC" else
                         {"instrument", "granularity", "candles"})
        if (not isinstance(payload, dict) or set(payload) != expected_keys
                or (provider == "SYNTHETIC" and payload["fixture_kind"] != "SYNTHETIC_TEST_ONLY")
                or payload["instrument"] != symbol or payload["granularity"] != "M5"
                or not isinstance(payload["candles"], list) or not payload["candles"]):
            raise ValueError("invalid candle response")
        rows = []
        starts = set()
        for raw in payload["candles"]:
            if (not isinstance(raw, dict) or set(raw) != {"time", "complete", "mid", "volume"}
                    or raw["complete"] is not True or not isinstance(raw["mid"], dict)
                    or set(raw["mid"]) != {"o", "h", "l", "c"}
                    or type(raw["volume"]) is not int or raw["volume"] < 0):
                raise ValueError("incomplete or malformed candle")
            start = _timestamp(raw["time"])
            if start in starts:
                raise ValueError("duplicate candle")
            starts.add(start)
            close = start + timedelta(minutes=5)
            if close > receipt.provenance.captured_at:
                raise ValueError("completed candle closes after capture")
            rows.append(CandleObservation(
                instrument=instrument, start_time=start, event_time=close,
                available_at=close, frequency=Frequency.M5, unit=instrument.unit,
                provenance=receipt.provenance, version=receipt.mapping_version,
                availability_authority=receipt.availability_authority,
                evidence_authority=receipt.evidence_authority,
                open=_price(raw["mid"]["o"]), high=_price(raw["mid"]["h"]),
                low=_price(raw["mid"]["l"]), close=_price(raw["mid"]["c"]),
                volume=Decimal(raw["volume"]),
            ))
        if rows[0].start_time != receipt.source_event_time:
            raise ValueError("receipt source event mismatch")
        if any(rows[index].start_time >= rows[index + 1].start_time
               for index in range(len(rows) - 1)):
            raise ValueError("candles must be ordered")
        return tuple(rows)
    except (ValueError, TypeError, KeyError):
        return ProviderFailure(ProviderFailureCode.CONFLICT, instrument.canonical_id,
                               "INVALID_LOCAL_CANDLE_PAYLOAD")


class LocalCandleStore:
    """Read only: the caller supplies a receipt and no source fallback exists."""

    def __init__(self, root: str | Path | None = None,
                 environment: Mapping[str, str] | None = None) -> None:
        self.root = resolve_data_root(root, environment)

    def path_for(self, receipt: AcquisitionReceipt) -> Path | None:
        if self.root is None:
            return None
        provider = receipt.provenance.provider
        symbol = receipt.provenance.provider_symbol
        if isinstance(map_instrument(provider, symbol), ProviderFailure):
            raise ValueError("unsupported local source or symbol")
        return (self.root / provider.lower() / symbol / receipt.frequency.value /
                f"{receipt.provenance.raw_sha256}.json")

    def load(self, receipt: AcquisitionReceipt) -> tuple[CandleObservation, ...] | ProviderFailure:
        if not isinstance(receipt, AcquisitionReceipt):
            raise ValueError("acquisition receipt is required")
        instrument_id = receipt.instrument.canonical_id
        mapping = map_instrument(receipt.provenance.provider, receipt.provenance.provider_symbol)
        if isinstance(mapping, ProviderFailure):
            return mapping
        path = self.path_for(receipt)
        if path is None or not path.is_file():
            return ProviderFailure(ProviderFailureCode.SOURCE_UNAVAILABLE, instrument_id,
                                   "LOCAL_PAYLOAD_UNAVAILABLE")
        if not path.resolve().is_relative_to(self.root):
            return ProviderFailure(ProviderFailureCode.CONFLICT, instrument_id,
                                   "LOCAL_PATH_ESCAPES_ROOT")
        try:
            if path.stat().st_size > 2_000_000:
                raise ValueError("local payload exceeds bounded reader")
            def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise ValueError("duplicate local payload key")
                    result[key] = value
                return result

            payload = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
            digest = sha256(canonical_json_bytes(payload)).hexdigest()
            if digest != receipt.provenance.raw_sha256:
                raise ValueError("local payload hash mismatch")
        except (OSError, UnicodeError, ValueError, TypeError):
            return ProviderFailure(ProviderFailureCode.CONFLICT, instrument_id,
                                   "INVALID_LOCAL_PAYLOAD")
        return map_candles(payload, receipt)
