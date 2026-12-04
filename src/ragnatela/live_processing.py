"""Point-in-time processing of synchronized live observations."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal

from ragnatela.observatory_analytics import calculate_pair_relationships
from ragnatela.observatory_contracts import DataQuality, MarketStatus, ObservationRecord, RelationshipKind
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.prospective import mature_outcomes, register_event
from ragnatela.temporal_graph import TemporalGraph


class LiveRelationshipProcessor:
    """Persist only relationships backed by compatible completed intervals."""

    pairs = (
        ("XAUUSD", "XAGUSD", "M5", timedelta(hours=4), "4H_M5"),
        ("US10Y", "US02Y", "D1", timedelta(days=60), "60D_D1"),
    )
    event_horizon_seconds = 10_800

    @staticmethod
    def _rows(store: ObservatoryStore, instrument: str, *, timeframe: str,
              start: datetime, as_of: datetime) -> list[dict[str, object]]:
        return [
            row for row in store.observations(
                instrument=instrument, start=start, end=as_of,
                available_as_of=as_of, limit=10_000,
            ) if row["timeframe"] == timeframe and row["quality"] in {"QUALIFIED", "PARTIAL", "STALE"}
        ]

    def _mature(self, store: ObservatoryStore, *, as_of: datetime) -> list[dict[str, object]]:
        def resolver(snapshot: dict[str, object], horizon: int, evaluated: datetime):
            observed = datetime.fromisoformat(str(snapshot["observed_at"]))
            target = observed + timedelta(seconds=horizon)
            rows = store.observations(
                instrument=str(snapshot["target_instrument"]), start=observed,
                end=evaluated, available_as_of=evaluated, limit=10_000,
            )
            start_rows = [row for row in rows if row["source_timestamp"] <= snapshot["observed_at"]]
            end_rows = [row for row in rows if row["source_timestamp"] >= target.isoformat().replace("+00:00", "Z")]
            if not start_rows or not end_rows:
                return None, DataQuality.MISSING, {"reason": "NO_CAUSAL_MATURE_OBSERVATION"}
            start_value = Decimal(str(start_rows[-1]["value"]))
            end_value = Decimal(str(end_rows[0]["value"]))
            if start_value == 0:
                return None, DataQuality.MISSING, {"reason": "ZERO_START_VALUE"}
            return (end_value / start_value) - Decimal(1), DataQuality.QUALIFIED, {
                "start_record_id": start_rows[-1]["record_id"],
                "end_record_id": end_rows[0]["record_id"],
                "calculation": "SIMPLE_RETURN",
            }
        return mature_outcomes(store, as_of=as_of, resolver=resolver)

    def process(self, store: ObservatoryStore, *, as_of: datetime) -> dict[str, object]:
        persisted = 0
        derived = 0
        edges = 0
        events = 0
        graph = TemporalGraph(store)
        for left, right, timeframe, lookback, window in self.pairs:
            left_rows = self._rows(store, left, timeframe=timeframe, start=as_of - lookback, as_of=as_of)
            right_rows = self._rows(store, right, timeframe=timeframe, start=as_of - lookback, as_of=as_of)
            common = sorted(
                {str(row["source_timestamp"]) for row in left_rows}
                & {str(row["source_timestamp"]) for row in right_rows}
            )
            if len(common) < 4:
                continue
            latest_timestamp = common[-1]
            left_latest = next(row for row in reversed(left_rows) if row["source_timestamp"] == latest_timestamp)
            right_latest = next(row for row in reversed(right_rows) if row["source_timestamp"] == latest_timestamp)
            left_value = Decimal(str(left_latest["value"]))
            right_value = Decimal(str(right_latest["value"]))
            if right_value != 0:
                derived_name = "GOLD_SILVER_RATIO" if (left, right) == ("XAUUSD", "XAGUSD") else "US10Y_US02Y_SPREAD"
                derived_value = left_value / right_value if derived_name == "GOLD_SILVER_RATIO" else left_value - right_value
                derived_unit = "RATIO" if derived_name == "GOLD_SILVER_RATIO" else "PERCENTAGE_POINTS"
                available = max(
                    datetime.fromisoformat(str(left_latest["first_available_timestamp"])),
                    datetime.fromisoformat(str(right_latest["first_available_timestamp"])),
                )
                derived_record = ObservationRecord(
                    instrument=derived_name, source="RAGNATELA_DERIVED",
                    source_symbol=f"{left}/{right}",
                    source_timestamp=datetime.fromisoformat(latest_timestamp),
                    receipt_timestamp=as_of, first_available_timestamp=available,
                    timeframe=timeframe, price_basis="DETERMINISTIC_DERIVED_VALUE",
                    value=derived_value, unit=derived_unit, market_status=MarketStatus.UNKNOWN,
                    freshness_seconds=max(0, int((as_of - available).total_seconds())),
                    quality=(DataQuality.QUALIFIED if left_latest["quality"] == right_latest["quality"] == "QUALIFIED"
                             else DataQuality.PARTIAL),
                    quality_flags=(
                        "DERIVED_NOT_PROVIDER_QUOTE", f"SOURCE_RECORD:{left_latest['record_id']}",
                        f"SOURCE_RECORD:{right_latest['record_id']}",
                    ), collection_run_id="R3_DERIVED_PROCESSOR",
                )
                if store.insert_observation(derived_record):
                    derived += 1
            relationship_time = datetime.fromisoformat(common[-1])
            used = [row for row in left_rows + right_rows if str(row["source_timestamp"]) in common]
            available_at = max(
                datetime.fromisoformat(str(row["first_available_timestamp"]))
                for row in used
            )
            calculated = calculate_pair_relationships(
                left_rows=left_rows, right_rows=right_rows,
                left_instrument=left, right_instrument=right,
                as_of=relationship_time, window=window,
            )
            for record in calculated:
                record = replace(record, available_at=max(relationship_time, available_at))
                if store.append_relationship(record):
                    persisted += 1
                    if record.quality is DataQuality.QUALIFIED and graph.record(record) is not None:
                        edges += 1
                    if record.kind is RelationshipKind.DIVERGENCE and record.quality is DataQuality.QUALIFIED:
                        snapshot = {
                            "target_instrument": left,
                            "comparison_instrument": right,
                            "relationship_record_id": record.record_id,
                            "observed_at": record.payload()["as_of"],
                            "classification": record.classification,
                        }
                        try:
                            register_event(
                                store, event_type="CROSS_ASSET_DIVERGENCE",
                                observed_at=record.as_of, available_at=record.available_at,
                                registered_at=as_of, input_snapshot=snapshot,
                                eligibility_version="RAGNATELA_R3_DIVERGENCE_V1",
                                horizons_seconds=(self.event_horizon_seconds,),
                            )
                            events += 1
                        except sqlite3.IntegrityError:
                            pass
        matured = self._mature(store, as_of=as_of)
        return {
            "status": "SUCCESS", "relationships_inserted": persisted,
            "derived_observations_inserted": derived,
            "graph_edges_inserted": edges, "events_registered": events,
            "outcomes_evaluated": len(matured),
        }


__all__ = ["LiveRelationshipProcessor"]
