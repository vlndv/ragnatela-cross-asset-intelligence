"""Versioned descriptive analytics for persisted observatory records."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, localcontext
from ragnatela.observatory_contracts import (
    DataQuality, RelationshipKind, RelationshipRecord,
)
from ragnatela.observatory_storage import ObservatoryStore


ANALYTICS_VERSION = "RAGNATELA_OBSERVATORY_ANALYTICS_V1"


def _returns(rows: list[dict[str, object]]) -> dict[str, tuple[Decimal, str]]:
    result: dict[str, tuple[Decimal, str]] = {}
    prior: Decimal | None = None
    for row in rows:
        text = row.get("value") or row.get("close")
        if text is None:
            continue
        value = Decimal(str(text))
        if prior is not None and prior != 0:
            result[str(row["source_timestamp"])] = ((value / prior) - Decimal(1), str(row["record_id"]))
        prior = value
    return result


def _pearson(pairs: list[tuple[Decimal, Decimal]]) -> Decimal | None:
    if len(pairs) < 3:
        return None
    with localcontext() as context:
        context.prec = 40
        n = Decimal(len(pairs))
        mean_x = sum((x for x, _ in pairs), Decimal(0)) / n
        mean_y = sum((y for _, y in pairs), Decimal(0)) / n
        covariance = sum(((x - mean_x) * (y - mean_y) for x, y in pairs), Decimal(0))
        scale_x = sum(((x - mean_x) ** 2 for x, _ in pairs), Decimal(0))
        scale_y = sum(((y - mean_y) ** 2 for _, y in pairs), Decimal(0))
        if scale_x == 0 or scale_y == 0:
            return None
        return covariance / (scale_x * scale_y).sqrt()


def calculate_pair_relationships(*, left_rows: list[dict[str, object]],
                                 right_rows: list[dict[str, object]],
                                 left_instrument: str, right_instrument: str,
                                 as_of: datetime, window: str) -> tuple[RelationshipRecord, ...]:
    left = _returns(left_rows)
    right = _returns(right_rows)
    timestamps = sorted(set(left).intersection(right))
    pairs = [(left[t][0], right[t][0]) for t in timestamps]
    source_ids = tuple(item for t in timestamps for item in (left[t][1], right[t][1]))
    correlation = _pearson(pairs)
    quality = DataQuality.QUALIFIED if correlation is not None else DataQuality.PARTIAL
    correlation_record = RelationshipRecord(
        kind=RelationshipKind.CORRELATION,
        left_instrument=left_instrument,
        right_instrument=right_instrument,
        as_of=as_of,
        available_at=as_of,
        window=window,
        sample_count=len(pairs),
        algorithm_version=ANALYTICS_VERSION,
        value=correlation,
        classification=("OBSERVED_POSITIVE" if correlation is not None and correlation > 0
                        else "OBSERVED_NEGATIVE" if correlation is not None and correlation < 0
                        else "UNDEFINED"),
        source_observation_ids=source_ids,
        quality=quality,
        details={"measure": "PEARSON_ON_SIMPLE_RETURNS", "causal_claim": False},
    )
    records: list[RelationshipRecord] = [correlation_record]
    if pairs:
        left_latest, right_latest = pairs[-1]
        relative = left_latest - right_latest
        records.append(RelationshipRecord(
            kind=RelationshipKind.RELATIVE_STRENGTH,
            left_instrument=left_instrument,
            right_instrument=right_instrument,
            as_of=as_of,
            available_at=as_of,
            window="LATEST_COMPATIBLE_INTERVAL",
            sample_count=1,
            algorithm_version=ANALYTICS_VERSION,
            value=relative,
            classification="LEFT_MINUS_RIGHT_RETURN",
            source_observation_ids=(left[timestamps[-1]][1], right[timestamps[-1]][1]),
            quality=DataQuality.QUALIFIED,
            details={"left_return": format(left_latest, "f"), "right_return": format(right_latest, "f")},
        ))
        if left_latest != 0 and right_latest != 0 and (left_latest > 0) != (right_latest > 0):
            records.append(RelationshipRecord(
                kind=RelationshipKind.DIVERGENCE,
                left_instrument=left_instrument,
                right_instrument=right_instrument,
                as_of=as_of,
                available_at=as_of,
                window="LATEST_COMPATIBLE_INTERVAL",
                sample_count=1,
                algorithm_version=ANALYTICS_VERSION,
                value=relative,
                classification="OPPOSITE_OBSERVED_RETURN_SIGNS",
                source_observation_ids=(left[timestamps[-1]][1], right[timestamps[-1]][1]),
                quality=DataQuality.QUALIFIED,
                details={"interpretation": "DESCRIPTIVE_ONLY", "gold_direction": "NOT_ASSUMED"},
            ))
    return tuple(records)


def persist_pair_relationships(store: ObservatoryStore, *, left_instrument: str,
                               right_instrument: str, as_of: datetime,
                               start: datetime, window: str = "CONFIGURED_PERIOD") -> tuple[RelationshipRecord, ...]:
    left = store.observations(
        instrument=left_instrument, start=start, end=as_of, available_as_of=as_of
    )
    right = store.observations(
        instrument=right_instrument, start=start, end=as_of, available_as_of=as_of
    )
    records = calculate_pair_relationships(
        left_rows=left, right_rows=right, left_instrument=left_instrument,
        right_instrument=right_instrument, as_of=as_of, window=window,
    )
    for record in records:
        store.append_relationship(record)
    return records


__all__ = ["ANALYTICS_VERSION", "calculate_pair_relationships", "persist_pair_relationships"]
