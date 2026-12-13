from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from ragnatela.api import ApiLimits, FixedWindowLimiter, create_app
from ragnatela.intelligence_snapshot import build_intelligence_snapshot
from ragnatela.market_memory import MarketMemory, ObservationQuery, VersionSelection
from ragnatela.matched_controls import ControlCandidate, select_matched_controls
from ragnatela.observatory_contracts import DataQuality, MarketStatus, ObservationRecord
from ragnatela.observatory_storage import SCHEMA_VERSION, ObservatoryStore
from ragnatela.operational_monitoring import evaluate_operational_health

T0 = datetime(2026, 12, 4, 10, tzinfo=UTC)


def observation(value: str, *, received: datetime = T0, run: str = "RUN") -> ObservationRecord:
    return ObservationRecord(
        instrument="XAUUSD",
        source="TEST_SOURCE",
        source_symbol="XAU_USD",
        source_timestamp=T0,
        receipt_timestamp=received,
        first_available_timestamp=received,
        timeframe="M5",
        price_basis="MID_CLOSE",
        value=Decimal(value),
        unit="USD",
        currency="USD",
        market_status=MarketStatus.OPEN,
        freshness_seconds=0,
        quality=DataQuality.QUALIFIED,
        collection_run_id=run,
    )


def call(
    app,
    path: str,
    *,
    query: str = "",
    token: str | None = None,
    method: str = "GET",
    remote: str = "127.0.0.1",
):
    receipt: dict[str, object] = {}

    def start(status, headers):
        receipt["status"] = status
        receipt["headers"] = dict(headers)

    environ = {"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": query, "REMOTE_ADDR": remote}
    if token:
        environ["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    body = b"".join(app(environ, start))
    return int(str(receipt["status"]).split()[0]), json.loads(body), receipt


def test_schema_v3_migrates_without_discarding_v2_observations(tmp_path: Path) -> None:
    path = tmp_path / "memory.sqlite3"
    with ObservatoryStore(path) as store:
        assert store.insert_observation(observation("2000"))
        with store.transaction() as connection:
            connection.execute("UPDATE schema_meta SET value='2' WHERE key='schema_version'")
    with ObservatoryStore.open_maintenance(path) as store:
        assert store.connection.execute(
            "SELECT value FROM schema_meta WHERE key='schema_version'"
        ).fetchone()[0] == str(SCHEMA_VERSION)
        assert len(store.observations()) == 1
        assert (
            store.connection.execute(
                "SELECT name FROM sqlite_master WHERE name='observation_revisions'"
            ).fetchone()
            is not None
        )


def test_revision_is_append_only_and_respects_information_cutoff(tmp_path: Path) -> None:
    path = tmp_path / "memory.sqlite3"
    correction_time = T0 + timedelta(minutes=10)
    original = observation("2000")
    correction = observation("2001", received=correction_time, run="CORRECTION")
    with ObservatoryStore(path) as store:
        assert store.insert_observation(original)
        assert store.append_observation_revision(
            record=correction,
            supersedes_record_id=original.record_id,
            recorded_at=correction_time,
            reason="PROVIDER_CORRECTION",
        )
        memory = MarketMemory(store)
        early = memory.observations(ObservationQuery(known_at=T0 + timedelta(minutes=5)))
        late = memory.observations(ObservationQuery(known_at=correction_time))
        all_versions = memory.observations(
            ObservationQuery(
                known_at=correction_time,
                version=VersionSelection.ALL,
            )
        )
        assert [row["value"] for row in early["observations"]] == ["2000"]
        assert [row["value"] for row in late["observations"]] == ["2001"]
        assert [row["value"] for row in all_versions["observations"]] == ["2000", "2001"]
        assert late["observations"][0]["revision"]["supersedes_record_id"] == original.record_id
        assert store.connection.execute("SELECT COUNT(*) FROM observations").fetchone()[0] == 2


def test_market_memory_filters_paginates_and_bounds_queries(tmp_path: Path) -> None:
    path = tmp_path / "memory.sqlite3"
    with ObservatoryStore(path) as store:
        for index in range(3):
            row = ObservationRecord(
                instrument="XAUUSD",
                source="TEST_SOURCE",
                source_symbol="XAU_USD",
                source_timestamp=T0 + timedelta(minutes=5 * index),
                receipt_timestamp=T0 + timedelta(minutes=5 * index),
                first_available_timestamp=T0 + timedelta(minutes=5 * index),
                timeframe="M5",
                price_basis="MID_CLOSE",
                value=Decimal(2000 + index),
                unit="USD",
                market_status=MarketStatus.OPEN,
                quality=DataQuality.QUALIFIED,
            )
            store.insert_observation(row)
        memory = MarketMemory(store)
        first = memory.observations(ObservationQuery(instrument="XAUUSD", limit=2))
        assert first["page"]["has_more"] is True
        second = memory.observations(
            ObservationQuery(
                instrument="XAUUSD",
                limit=2,
                after_record_id=first["page"]["next_after_record_id"],
            )
        )
        assert second["page"]["returned"] == 1
        with pytest.raises(ValueError, match="between"):
            ObservationQuery(limit=501)


def test_snapshot_fingerprint_is_independent_of_generation_clock(tmp_path: Path) -> None:
    with ObservatoryStore(tmp_path / "memory.sqlite3") as store:
        store.insert_observation(observation("2000"))
        first = build_intelligence_snapshot(
            store,
            valid_as_of=T0,
            known_at=T0,
            generated_at=T0 + timedelta(seconds=1),
        )
        second = build_intelligence_snapshot(
            store,
            valid_as_of=T0,
            known_at=T0,
            generated_at=T0 + timedelta(seconds=2),
        )
        assert first["generated_at"] != second["generated_at"]
        assert first["deterministic_fingerprint"] == second["deterministic_fingerprint"]
        assert first["snapshot_id"] == second["snapshot_id"]


def test_snapshot_rejects_future_information_cutoff(tmp_path: Path) -> None:
    with (
        ObservatoryStore(tmp_path / "memory.sqlite3") as store,
        pytest.raises(ValueError, match="cannot precede"),
    ):
        build_intelligence_snapshot(
            store,
            valid_as_of=T0 + timedelta(hours=1),
            known_at=T0,
        )


def test_api_authentication_read_only_and_stable_serialization(tmp_path: Path) -> None:
    path = tmp_path / "memory.sqlite3"
    with ObservatoryStore(path) as store:
        store.insert_observation(observation("2000"))
    app = create_app(database_path=path, api_token="separate-research-token", clock=lambda: T0)
    assert call(app, "/v1/intelligence/latest")[0] == 401
    status, first, _ = call(app, "/v1/intelligence/latest", token="separate-research-token")
    assert status == 200 and first["schema_version"] == "RAGNATELA_CROSS_ASSET_INTELLIGENCE_V1"
    assert call(app, "/v1/market-memory/observations", token="wrong")[0] == 401
    assert (
        call(app, "/v1/market-memory/observations", token="separate-research-token", method="POST")[0] == 405
    )
    assert "separate-research-token" not in json.dumps(first)


def test_api_historical_cutoff_excludes_late_observation(tmp_path: Path) -> None:
    path = tmp_path / "memory.sqlite3"
    late = T0 + timedelta(minutes=10)
    with ObservatoryStore(path) as store:
        store.insert_observation(observation("2000", received=late))
    app = create_app(database_path=path, api_token="token", clock=lambda: late)
    status, payload, _ = call(
        app,
        "/v1/market-memory/observations",
        query="known_at=2026-12-04T10%3A05%3A00Z",
        token="token",
    )
    assert status == 200
    assert payload["availability"] == "NO_MATCHING_OBSERVATIONS"


@pytest.mark.parametrize(
    "query",
    [
        "known_at=not-a-time",
        "limit=501",
        "version=INVALID",
        "known_at=%ZZ",
        "malformed",
        "instrument=XAUUSD%27%20OR%201%3D1--",
    ],
)
def test_api_rejects_or_safely_parameterizes_malformed_queries(tmp_path: Path, query: str) -> None:
    path = tmp_path / "memory.sqlite3"
    with ObservatoryStore(path):
        pass
    status, payload, _ = call(
        create_app(database_path=path, api_token="token", clock=lambda: T0),
        "/v1/market-memory/observations",
        query=query,
        token="token",
    )
    if "instrument=" in query:
        assert status == 200 and payload["observations"] == []
    else:
        assert status == 400


def test_api_enforces_query_response_and_rate_limits(tmp_path: Path) -> None:
    path = tmp_path / "memory.sqlite3"
    with ObservatoryStore(path):
        pass
    limits = ApiLimits(max_query_bytes=8, max_response_bytes=60, max_requests_per_minute=1)
    app = create_app(database_path=path, api_token="token", limits=limits)
    assert call(app, "/v1/health", query="a=123456789")[0] == 414
    app = create_app(
        database_path=path, api_token="token", limits=limits, limiter=FixedWindowLimiter(1, clock=lambda: 1.0)
    )
    assert call(app, "/v1/health", remote="one")[0] in {200, 413}
    assert call(app, "/v1/health", remote="one")[0] == 429


def test_api_database_failure_is_redacted(tmp_path: Path) -> None:
    status, payload, _ = call(
        create_app(database_path=tmp_path / "missing.sqlite3", api_token="token"),
        "/v1/intelligence/latest",
        token="token",
    )
    assert status == 503
    assert payload == {"status": "UNAVAILABLE", "reason": "DATABASE_NOT_FOUND"}


def test_operational_monitoring_detects_stale_service_and_integrity_is_clean(tmp_path: Path) -> None:
    with ObservatoryStore(tmp_path / "memory.sqlite3") as store:
        alerts = evaluate_operational_health(store, now=T0, database_path=store.path)
        assert [alert["alert_type"] for alert in alerts] == ["COLLECTOR_STOPPED"]
        assert store.integrity_check() == "ok"


def test_event_lifecycle_is_append_only_and_outcomes_never_mature_early(tmp_path: Path) -> None:
    with ObservatoryStore(tmp_path / "memory.sqlite3") as store:
        store.register_event(
            event_id="event",
            event_type="DIVERGENCE",
            observed_at=T0,
            available_at=T0,
            registered_at=T0,
            input_snapshot={"evidence": "recorded"},
            eligibility_version="FROZEN_V1",
            horizons_seconds=(3600,),
        )
        assert [row["state"] for row in store.event_history(event_id="event")] == [
            "REGISTERED",
            "PENDING_OUTCOME",
        ]
        assert store.pending_outcomes(T0 + timedelta(minutes=59)) == []
        store.complete_outcome(
            event_id="event",
            horizon_seconds=3600,
            evaluated_at=T0 + timedelta(hours=1),
            status="MATURE",
            value=Decimal("0.01"),
            quality=DataQuality.QUALIFIED,
            details={"source_record_id": "observation"},
        )
        assert store.event_history(event_id="event")[-1]["state"] == "MATURE"


def test_new_modules_contain_no_execution_routes() -> None:
    package = Path(__file__).parents[1] / "src" / "ragnatela"
    text = "\n".join(
        (package / name).read_text(encoding="utf-8")
        for name in (
            "market_memory.py",
            "intelligence_snapshot.py",
            "api.py",
            "operational_monitoring.py",
        )
    )
    assert not any(term in text for term in ("submit_order(", "cancel_order(", "close_position("))


def test_matched_controls_are_prior_and_outcome_blind() -> None:
    common = {"instrument": "XAUUSD", "direction": "UP", "session": "LONDON", "volatility_regime": "HIGH"}
    candidates = [
        ControlCandidate("old-positive", T0 - timedelta(days=2), outcome="PROFIT", **common),
        ControlCandidate("recent-negative", T0 - timedelta(days=1), outcome="LOSS", **common),
        ControlCandidate("future", T0 + timedelta(minutes=1), outcome="PROFIT", **common),
        ControlCandidate(
            "wrong-regime",
            T0 - timedelta(days=1),
            outcome="PROFIT",
            instrument="XAUUSD",
            direction="UP",
            session="LONDON",
            volatility_regime="LOW",
        ),
    ]
    assert select_matched_controls(event_time=T0, limit=2, candidates=candidates, **common) == [
        "recent-negative",
        "old-positive",
    ]
