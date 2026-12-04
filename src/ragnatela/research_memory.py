"""Deterministic research retrieval; language never computes statistics."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
import re
from typing import Any

from ragnatela.observatory_contracts import iso
from ragnatela.observatory_storage import ObservatoryStore


ALIASES = {
    "gold": "XAUUSD", "xau": "XAUUSD", "xauusd": "XAUUSD",
    "silver": "XAGUSD", "xag": "XAGUSD", "xagusd": "XAGUSD",
    "dxy": "USD_INDEX_PROXY_FED_BROAD", "dollar": "USD_INDEX_PROXY_FED_BROAD",
    "us10y": "US10Y", "10-year": "US10Y", "us02y": "US02Y", "2-year": "US02Y",
}


@dataclass(frozen=True, slots=True)
class DeterministicResearchQuery:
    target: str
    condition_assets: tuple[str, ...]
    condition_direction: str
    horizon_seconds: int
    as_of: datetime


def parse_question(question: str, *, as_of: datetime) -> DeterministicResearchQuery:
    lowered = question.casefold()
    assets: list[str] = []
    for alias, canonical in ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", lowered) and canonical not in assets:
            assets.append(canonical)
    if not assets:
        raise ValueError("no supported asset identity found")
    match = re.search(r"(?:following|next)\s+(\d+)\s*(hour|hours|minute|minutes)", lowered)
    if not match:
        raise ValueError("an explicit forward horizon is required")
    amount = int(match.group(1))
    horizon = amount * (3600 if match.group(2).startswith("hour") else 60)
    direction = "UP" if any(word in lowered for word in ("rise", "rises", "rising", "up")) else "DOWN" if any(
        word in lowered for word in ("fall", "falls", "falling", "decline", "down")
    ) else "ANY"
    return DeterministicResearchQuery(
        target=assets[0], condition_assets=tuple(assets), condition_direction=direction,
        horizon_seconds=horizon, as_of=as_of,
    )


def _series(store: ObservatoryStore, instrument: str, as_of: datetime) -> list[tuple[datetime, Decimal, str]]:
    result = []
    for row in store.observations(instrument=instrument, end=as_of, available_as_of=as_of):
        text = row.get("value") or row.get("close")
        if text is None:
            continue
        timestamp = datetime.fromisoformat(str(row["source_timestamp"]).replace("Z", "+00:00"))
        result.append((timestamp, Decimal(str(text)), str(row["record_id"])))
    return result


def execute_query(store: ObservatoryStore, query: DeterministicResearchQuery) -> dict[str, Any]:
    series = {asset: _series(store, asset, query.as_of) for asset in query.condition_assets}
    returns: dict[str, dict[datetime, Decimal]] = {}
    for asset, rows in series.items():
        changes: dict[datetime, Decimal] = {}
        for previous, current in zip(rows, rows[1:]):
            if previous[1] != 0:
                changes[current[0]] = (current[1] / previous[1]) - Decimal(1)
        returns[asset] = changes
    common = set.intersection(*(set(values) for values in returns.values())) if returns else set()
    target_rows = series[query.target]
    target_by_time = {row[0]: row for row in target_rows}
    outcomes: list[Decimal] = []
    event_times: list[str] = []
    missing_outcomes = 0
    for event_time in sorted(common):
        values = [returns[asset][event_time] for asset in query.condition_assets]
        eligible = (query.condition_direction == "ANY"
                    or query.condition_direction == "UP" and all(value > 0 for value in values)
                    or query.condition_direction == "DOWN" and all(value < 0 for value in values))
        if not eligible:
            continue
        start = target_by_time[event_time][1]
        maturity = event_time + timedelta(seconds=query.horizon_seconds)
        future = next((row for row in target_rows if row[0] >= maturity), None)
        if future is None or future[0] > query.as_of or start == 0:
            missing_outcomes += 1
            continue
        outcomes.append((future[1] / start) - Decimal(1))
        event_times.append(iso(event_time))
    statistics: dict[str, str | None]
    if not outcomes:
        statistics = {"mean_return": None, "minimum_return": None, "maximum_return": None, "standard_error": None}
    else:
        with localcontext() as context:
            context.prec = 40
            count = Decimal(len(outcomes))
            mean = sum(outcomes, Decimal(0)) / count
            variance = (sum(((value - mean) ** 2 for value in outcomes), Decimal(0)) / (count - 1)
                        if len(outcomes) > 1 else Decimal(0))
            stderr = variance.sqrt() / count.sqrt()
        statistics = {
            "mean_return": format(mean, "f"),
            "minimum_return": format(min(outcomes), "f"),
            "maximum_return": format(max(outcomes), "f"),
            "standard_error": format(stderr, "f"),
        }
    documents = store.search_documents(" ".join(query.condition_assets), limit=5)
    return {
        "schema": "RAGNATELA_DETERMINISTIC_RESEARCH_RESULT_V1",
        "mode": "RETROSPECTIVE_CAUSAL_CONDITION_SEARCH",
        "target": query.target,
        "condition_assets": list(query.condition_assets),
        "condition_direction": query.condition_direction,
        "horizon_seconds": query.horizon_seconds,
        "as_of": iso(query.as_of),
        "sample_count": len(outcomes),
        "missing_outcome_count": missing_outcomes,
        "statistics": statistics,
        "event_times": event_times,
        "documents": [{"document_id": item["document_id"], "title": item["title"],
                       "source_ref": item["source_ref"]} for item in documents],
        "limitations": [
            "DESCRIPTIVE_NOT_CAUSAL", "DEPENDENT_SAMPLES_NOT_INDEPENDENT_ALPHA_EVIDENCE",
            "NO_TRANSACTION_COST_OR_EXECUTION_CONCLUSION",
        ],
    }


def answer_question(store: ObservatoryStore, question: str, *, as_of: datetime) -> dict[str, Any]:
    return execute_query(store, parse_question(question, as_of=as_of))


__all__ = [
    "DeterministicResearchQuery", "answer_question", "execute_query", "parse_question",
]
