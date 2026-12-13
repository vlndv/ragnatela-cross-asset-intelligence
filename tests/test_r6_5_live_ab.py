from __future__ import annotations

import json
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ragnatela.credential_config import CredentialSource, SecretMaterial
from ragnatela.live_providers import (
    HttpsConnectionPolicy,
    PersistentReadOnlyHttpsTransport,
    ReadOnlyHttpsTransport,
    ReadOnlyTransportError,
)
from ragnatela.observatory_config import ObservatoryConfig
from ragnatela.observatory_providers import ProviderBatch
from ragnatela.observatory_service import CollectorService
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.ownership import CollectorOwnership
from ragnatela.r6_5_live_ab import (
    R65_ALLOWED_PATHS,
    R65_AUTHORIZATION_GRANTED,
    R65_CONTROL,
    R65_CREDENTIAL_SOURCE,
    R65_DURATION_SECONDS,
    R65_EXPERIMENTAL,
    R65_MAX_GET_ATTEMPTS,
    R65_PROTOCOL_ID,
    R65_QUERY,
    R65_RETRY_DELAYS_SECONDS,
    R65_SCHEDULED_GETS,
    AttemptEvidence,
    AuthorizationError,
    BudgetedABTransport,
    R65Protocol,
    RequestBudget,
    RequestBudgetExceeded,
    authorization_draft,
    execute_offline_schedule,
    immutable_deadline,
    reconcile_checkpoint,
    root_identity,
    summarize_attempts,
    validate_clock_preflight,
    validate_credential_material,
    validate_fresh_roots,
    validate_owner_authorization,
)

CANDIDATE = "1" * 40
TREE = "2" * 40
RUN_ID = "R6-5-LIVE-AB-PROPOSED-001"
T0 = datetime(2026, 12, 8, 10, tzinfo=UTC)


def protocol() -> R65Protocol:
    return R65Protocol(CANDIDATE, TREE)


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, str], str, int]] = []
        self.chains: list[str] = []
        self.closed = False

    def begin_request_chain(self, request_chain_id: str) -> None:
        self.chains.append(request_chain_id)

    def get(
        self,
        path: str,
        query: dict[str, str],
        *,
        endpoint_class: str,
        retry_count: int = 0,
    ) -> tuple[bytes, int]:
        self.calls.append((path, dict(query), endpoint_class, retry_count))
        return b"{}", 200

    def finish_request(self, *, record_count: int, data_quality: str) -> None:
        return

    def drain_request_ledger(self) -> tuple[dict[str, object], ...]:
        return ()

    def close(self) -> None:
        self.closed = True


def test_protocol_is_exact_and_fingerprint_is_deterministic() -> None:
    first = protocol()
    second = protocol()
    assert first.fingerprint == second.fingerprint
    assert len(first.fingerprint) == 64
    assert first.payload()["protocol"] == R65_PROTOCOL_ID
    assert first.payload()["retry_delays_seconds"] == list(R65_RETRY_DELAYS_SECONDS)
    assert first.payload()["maximum_attempts_per_collection"] == 4
    assert first.payload()["circuit_failure_threshold"] == 5
    assert first.payload()["circuit_reset_seconds"] == 300


@pytest.mark.parametrize("commit,tree", [("x", TREE), (CANDIDATE, "ABC" * 13 + "A")])
def test_invalid_candidate_identity_is_rejected(commit: str, tree: str) -> None:
    with pytest.raises(ValueError, match="Git SHAs"):
        R65Protocol(commit, tree)


def test_protocol_constants_cannot_be_reinterpreted() -> None:
    with pytest.raises(ValueError, match="immutable"):
        R65Protocol(CANDIDATE, TREE, duration_seconds=1_801)
    with pytest.raises(ValueError, match="immutable"):
        R65Protocol(CANDIDATE, TREE, maximum_total_get_attempts=481)


def test_schedule_is_balanced_deterministic_and_sequential() -> None:
    rows = protocol().schedule()
    assert len(rows) == 60
    assert sum(row.policy is R65_CONTROL for row in rows) == 30
    assert sum(row.policy is R65_EXPERIMENTAL for row in rows) == 30
    assert [row.policy for row in rows[:4]] == [
        R65_CONTROL,
        R65_EXPERIMENTAL,
        R65_EXPERIMENTAL,
        R65_CONTROL,
    ]
    assert [row.offset_seconds for row in rows[::2]] == list(range(0, 1_800, 60))
    assert all(rows[index].block == rows[index + 1].block for index in range(0, 60, 2))


def test_request_budget_calculation_covers_every_retry() -> None:
    assert R65_SCHEDULED_GETS == 30 * 2 * 2 == 120
    assert R65_MAX_GET_ATTEMPTS == 120 * 4 == 480


def test_budget_fails_before_the_481st_get() -> None:
    budget = RequestBudget(R65_MAX_GET_ATTEMPTS)
    for index in range(R65_MAX_GET_ATTEMPTS):
        budget.authorize(
            policy=R65_CONTROL if index % 2 == 0 else R65_EXPERIMENTAL,
            path=R65_ALLOWED_PATHS[index % 2],
            attempt_number=index % 4,
        )
    assert budget.used == 480
    assert budget.remaining == 0
    with pytest.raises(RequestBudgetExceeded, match="ceiling"):
        budget.authorize(policy=R65_CONTROL, path=R65_ALLOWED_PATHS[0], attempt_number=0)
    assert budget.used == 480


def test_budget_accounting_is_thread_safe() -> None:
    budget = RequestBudget(R65_MAX_GET_ATTEMPTS)
    threads = [
        threading.Thread(
            target=budget.authorize,
            kwargs={"policy": R65_CONTROL, "path": R65_ALLOWED_PATHS[0], "attempt_number": 0},
        )
        for _ in range(20)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=2)
        assert not thread.is_alive()
    assert budget.used == 20
    assert [event.sequence for event in budget.events()] == list(range(1, 21))


@pytest.mark.parametrize(
    "path,attempt",
    [("/v3/accounts/x/orders", 0), (R65_ALLOWED_PATHS[0], -1), (R65_ALLOWED_PATHS[0], 4)],
)
def test_budget_rejects_route_and_retry_deviation(path: str, attempt: int) -> None:
    with pytest.raises(ReadOnlyTransportError):
        RequestBudget(R65_MAX_GET_ATTEMPTS).authorize(
            policy=R65_CONTROL,
            path=path,
            attempt_number=attempt,
        )


def test_budgeted_transport_enforces_equal_parameters_and_attempt_accounting() -> None:
    inner = FakeTransport()
    budget = RequestBudget(R65_MAX_GET_ATTEMPTS)
    transport = BudgetedABTransport(inner, policy=R65_EXPERIMENTAL, budget=budget)
    transport.begin_collection_attempt(run_id="chain", attempt_number=2)
    assert transport.get(R65_ALLOWED_PATHS[0], R65_QUERY, endpoint_class="INSTRUMENT_CANDLES_XAU_USD") == (
        b"{}",
        200,
    )
    assert budget.events()[0].attempt_number == 2
    assert budget.events()[0].retry is True
    assert inner.calls[0][3] == 2
    assert inner.chains == ["chain"]
    with pytest.raises(ReadOnlyTransportError, match="parameters"):
        transport.get(R65_ALLOWED_PATHS[0], {**R65_QUERY, "count": "47"}, endpoint_class="BAD")
    assert budget.used == 1
    transport.close()
    assert inner.closed is True


def test_connection_diagnostics_are_comparable_across_policies() -> None:
    class Response:
        status = 200
        will_close = False

        @staticmethod
        def getheader(name: str) -> str | None:
            return "2" if name == "Content-Length" else None

        @staticmethod
        def read(_limit: int) -> bytes:
            return b"{}"

    class Connection:
        def connect(self) -> None:
            return

        def request(self, _method: str, _target: str, *, headers: dict[str, str]) -> None:
            assert "Authorization" not in headers

        @staticmethod
        def getresponse() -> Response:
            return Response()

        def close(self) -> None:
            return

    def factory(_host: str, _timeout: float) -> Connection:
        return Connection()

    per_request = ReadOnlyHttpsTransport(
        "TEST", "example.invalid", frozenset({R65_ALLOWED_PATHS[0]}), connection_factory=factory
    )
    persistent = PersistentReadOnlyHttpsTransport(
        "TEST", "example.invalid", frozenset({R65_ALLOWED_PATHS[0]}), connection_factory=factory
    )
    for transport in (per_request, persistent):
        transport.get(R65_ALLOWED_PATHS[0], R65_QUERY, endpoint_class="CANDLES")
        transport.get(R65_ALLOWED_PATHS[0], R65_QUERY, endpoint_class="CANDLES")
    per_rows = per_request.drain_request_ledger()
    persistent_rows = persistent.drain_request_ledger()
    assert [row["details"]["connection_generation"] for row in per_rows] == [1, 2]
    assert [row["details"]["connection_state"] for row in per_rows] == [
        "CLOSED_AFTER_REQUEST",
        "CLOSED_AFTER_REQUEST",
    ]
    assert [row["details"]["connection_generation"] for row in persistent_rows] == [1, 1]
    assert persistent_rows[1]["details"]["connection_reused"] is True
    assert persistent_rows[1]["details"]["requests_on_connection_before"] == 1
    assert persistent_rows[1]["details"]["requests_on_connection_after"] == 2
    assert persistent_rows[1]["details"]["connection_idle_duration_ms"] >= 0
    assert persistent_rows[1]["details"]["connection_age_ms"] >= 0
    persistent.close()


class AttemptAwareProvider:
    provider_id = "ATTEMPT_AWARE"
    minimum_interval_seconds = 0.0

    def __init__(self) -> None:
        self.attempts: list[int] = []

    def begin_collection_attempt(self, *, run_id: str, attempt_number: int) -> None:
        assert run_id
        self.attempts.append(attempt_number)

    def collect(self, *, cursor: str | None, as_of: datetime, run_id: str) -> ProviderBatch:
        if len(self.attempts) < 4:
            raise ReadOnlyTransportError("synthetic failure")
        return ProviderBatch(self.provider_id, (), None, "AVAILABLE")


def test_collector_exposes_exact_attempt_context_without_changing_retry(tmp_path: Path) -> None:
    provider = AttemptAwareProvider()
    config = ObservatoryConfig(state_root=tmp_path, reconnect_attempts=3, reconnect_base_seconds=1)
    delays: list[float] = []
    service = CollectorService(config, (provider,), clock=lambda: T0, sleeper=delays.append)
    with ObservatoryStore(config.database_path) as store:
        result = service.run_once(store, as_of=T0)
    assert result["providers"][provider.provider_id]["status"] == "SUCCESS"
    assert provider.attempts == [0, 1, 2, 3]
    assert delays == [1, 2, 4]


def test_stale_stop_is_cleared_before_ownership_becomes_visible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = ObservatoryConfig(
        state_root=tmp_path / "state",
        poll_seconds=0.05,
        heartbeat_seconds=0.02,
        lease_stale_seconds=2,
    )
    config.ensure_directories()
    config.stop_path.write_text("stale", encoding="utf-8")
    observed: list[bool] = []
    original = CollectorOwnership.acquire
    publish = CollectorOwnership._write_mirror

    def checked_acquire(ownership: CollectorOwnership):
        assert config.stop_path.read_text(encoding="utf-8") == "stale"
        return original(ownership)

    def checked_publish(ownership: CollectorOwnership, moment: datetime):
        observed.append(not config.stop_path.exists())
        return publish(ownership, moment)

    monkeypatch.setattr(CollectorOwnership, "acquire", checked_acquire)
    monkeypatch.setattr(CollectorOwnership, "_write_mirror", checked_publish)
    service = CollectorService(config, ())
    thread = threading.Thread(target=service.run_forever)
    thread.start()
    deadline = datetime.now(UTC) + timedelta(seconds=3)
    while not config.lease_path.exists() and datetime.now(UTC) < deadline:
        threading.Event().wait(0.01)
    service.request_stop()
    thread.join(timeout=3)
    assert not thread.is_alive()
    assert observed and observed[0] is True


def test_immutable_deadline_is_exact_and_requires_aware_start() -> None:
    assert immutable_deadline(T0, protocol()) == T0 + timedelta(seconds=R65_DURATION_SECONDS)
    with pytest.raises(ValueError, match="aware"):
        immutable_deadline(datetime(2026, 12, 8, 10), protocol())


def test_offline_schedule_stops_at_deadline_without_catch_up() -> None:
    times = iter([T0] * 5 + [T0 + timedelta(seconds=R65_DURATION_SECONDS)])
    observed = []
    executed = execute_offline_schedule(protocol(), observed.append, started_at=T0, clock=lambda: next(times))
    assert executed == 5
    assert len(observed) == 5


def test_fresh_roots_are_distinct_empty_and_stably_identified(tmp_path: Path) -> None:
    state = tmp_path / "state"
    evidence = tmp_path / "evidence"
    identities = validate_fresh_roots(state, evidence)
    assert identities == (root_identity(state), root_identity(evidence))
    state.mkdir()
    (state / "existing").write_text("occupied", encoding="utf-8")
    with pytest.raises(ValueError, match="absent or empty"):
        validate_fresh_roots(state, evidence)
    with pytest.raises(ValueError, match="distinct"):
        validate_fresh_roots(evidence, evidence)


def _authorized_receipt(tmp_path: Path) -> tuple[dict[str, object], Path, Path]:
    state = tmp_path / "new-state"
    evidence = tmp_path / "new-private-evidence"
    receipt = authorization_draft(
        protocol=protocol(), run_id=RUN_ID, state_root=state, evidence_root=evidence
    )
    receipt["decision"] = R65_AUTHORIZATION_GRANTED
    receipt["approved_timestamp"] = T0.isoformat()
    return receipt, state, evidence


def test_owner_draft_is_pending_null_and_contains_no_credential(tmp_path: Path) -> None:
    receipt = authorization_draft(
        protocol=protocol(),
        run_id=RUN_ID,
        state_root=tmp_path / "state",
        evidence_root=tmp_path / "evidence",
    )
    assert receipt["decision"] == "PENDING_OWNER_DECISION"
    assert receipt["approved_timestamp"] is None
    assert receipt["maximum_total_get_attempts"] == 480
    assert receipt["oanda_practice_credential_source"] == R65_CREDENTIAL_SOURCE
    serialized = json.dumps(receipt).lower()
    assert "bearer" not in serialized
    assert "api_token" not in serialized


def test_pending_owner_draft_cannot_authorize_execution(tmp_path: Path) -> None:
    receipt, state, evidence = _authorized_receipt(tmp_path)
    receipt["decision"] = "PENDING_OWNER_DECISION"
    receipt["approved_timestamp"] = None
    with pytest.raises(AuthorizationError):
        validate_owner_authorization(
            receipt,
            protocol=protocol(),
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            now=T0,
        )


def test_exact_owner_receipt_validates_without_retrieving_credential(tmp_path: Path) -> None:
    receipt, state, evidence = _authorized_receipt(tmp_path)
    digest = validate_owner_authorization(
        receipt,
        protocol=protocol(),
        run_id=RUN_ID,
        state_root=state,
        evidence_root=evidence,
        now=T0,
    )
    assert len(digest) == 64


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("candidate_commit_sha", "3" * 40),
        ("protocol_fingerprint", "4" * 64),
        ("maximum_total_get_attempts", 481),
        ("trading_execution_authority", "ORDER"),
        ("transport_a", HttpsConnectionPolicy.PERSISTENT_EXPERIMENTAL.value),
    ],
)
def test_owner_authorization_rejects_bound_field_mismatch(tmp_path: Path, field: str, value: object) -> None:
    receipt, state, evidence = _authorized_receipt(tmp_path)
    receipt[field] = value
    with pytest.raises(AuthorizationError, match="mismatch"):
        validate_owner_authorization(
            receipt,
            protocol=protocol(),
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            now=T0,
        )


def test_owner_authorization_rejects_naive_or_future_timestamp(tmp_path: Path) -> None:
    receipt, state, evidence = _authorized_receipt(tmp_path)
    receipt["approved_timestamp"] = "2026-12-08T10:00:00"
    with pytest.raises(AuthorizationError, match="aware"):
        validate_owner_authorization(
            receipt,
            protocol=protocol(),
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            now=T0,
        )
    receipt["approved_timestamp"] = (T0 + timedelta(seconds=1)).isoformat()
    with pytest.raises(AuthorizationError, match="future"):
        validate_owner_authorization(
            receipt,
            protocol=protocol(),
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            now=T0,
        )


def test_clock_preflight_is_fail_closed() -> None:
    validate_clock_preflight(synchronized=True, absolute_offset_seconds=0.5)
    with pytest.raises(RuntimeError, match="synchronization"):
        validate_clock_preflight(synchronized=False, absolute_offset_seconds=0)
    with pytest.raises(RuntimeError, match="synchronization"):
        validate_clock_preflight(synchronized=True, absolute_offset_seconds=2.01)


def test_missing_or_wrong_source_credential_is_rejected_without_lookup() -> None:
    with pytest.raises(AuthorizationError, match="absent"):
        validate_credential_material(None)
    wrong = SecretMaterial(CredentialSource.PROCESS_ENVIRONMENT, "fixture")
    with pytest.raises(AuthorizationError, match="Windows"):
        validate_credential_material(wrong)
    approved = SecretMaterial(CredentialSource.WINDOWS_CREDENTIAL_MANAGER, "fixture")
    validate_credential_material(approved)
    assert "fixture" not in repr(approved)


def test_checkpoint_reconciliation_preserves_deadline_budget_and_order() -> None:
    deadline = immutable_deadline(T0, protocol())
    assert (
        reconcile_checkpoint(
            protocol=protocol(),
            completed_blocks=(1, 2, 3),
            used_get_attempts=17,
            stored_deadline=deadline,
            expected_deadline=deadline,
        )
        == 4
    )
    with pytest.raises(ValueError, match="deadline"):
        reconcile_checkpoint(
            protocol=protocol(),
            completed_blocks=(1,),
            used_get_attempts=1,
            stored_deadline=deadline + timedelta(seconds=1),
            expected_deadline=deadline,
        )
    with pytest.raises(ValueError, match="ceiling"):
        reconcile_checkpoint(
            protocol=protocol(),
            completed_blocks=(1,),
            used_get_attempts=481,
            stored_deadline=deadline,
            expected_deadline=deadline,
        )
    with pytest.raises(ValueError, match="contiguous"):
        reconcile_checkpoint(
            protocol=protocol(),
            completed_blocks=(1, 3),
            used_get_attempts=2,
            stored_deadline=deadline,
            expected_deadline=deadline,
        )


def _evidence(
    policy: str,
    *,
    outcome: str = "SUCCESS",
    status: int | None = 200,
    generation: int = 1,
    reused: bool = False,
    stale: bool = False,
    attempt: int = 0,
    duration: float = 5.0,
) -> AttemptEvidence:
    return AttemptEvidence(
        policy=policy,
        block=1,
        request_chain_id="chain",
        instrument="XAU_USD",
        attempt_number=attempt,
        started_at=T0,
        duration_ms=duration,
        status_code=status,
        outcome=outcome,
        failure_classification=None if outcome == "SUCCESS" else "UPSTREAM_GATEWAY_HTTP_STATUS",
        connection_generation=generation,
        connection_reused=reused,
        connection_recreated=False,
        stale_socket=stale,
    )


def test_no_504_events_produce_not_established_not_pass() -> None:
    summary = summarize_attempts(
        [_evidence(R65_CONTROL.value), _evidence(R65_EXPERIMENTAL.value, reused=True)]
    )
    assert summary["gateway_reliability_conclusion"] == "NOT_ESTABLISHED_NO_HTTP_504_EVENTS"
    assert summary["arms"][R65_CONTROL.value]["http_504_rate"] == 0


def test_504_and_stale_socket_remain_in_denominators() -> None:
    rows = [
        _evidence(R65_CONTROL.value),
        _evidence(R65_CONTROL.value, outcome="FAILED", status=504, attempt=1),
        _evidence(R65_EXPERIMENTAL.value),
        _evidence(
            R65_EXPERIMENTAL.value,
            outcome="FAILED",
            status=None,
            stale=True,
            attempt=1,
        ),
    ]
    summary = summarize_attempts(rows)
    control = summary["arms"][R65_CONTROL.value]
    experimental = summary["arms"][R65_EXPERIMENTAL.value]
    assert control["http_attempts"] == 2
    assert control["http_504_responses"] == 1
    assert control["http_504_rate"] == 0.5
    assert experimental["http_attempts"] == 2
    assert experimental["failed_gets"] == 1
    assert experimental["stale_socket_failures"] == 1
    assert summary["gateway_reliability_conclusion"].startswith("INSUFFICIENT")


def test_metrics_include_connection_efficiency_latency_and_intervals() -> None:
    summary = summarize_attempts(
        [
            _evidence(R65_CONTROL.value, generation=1, duration=10),
            _evidence(R65_CONTROL.value, generation=2, duration=20),
            _evidence(R65_EXPERIMENTAL.value, generation=1, duration=5),
            _evidence(R65_EXPERIMENTAL.value, generation=1, reused=True, duration=6),
        ]
    )
    control = summary["arms"][R65_CONTROL.value]
    experimental = summary["arms"][R65_EXPERIMENTAL.value]
    assert control["connections_per_successful_get"] == 1
    assert experimental["connections_per_successful_get"] == 0.5
    assert experimental["connection_reuse_count"] == 1
    assert experimental["latency_ms"] == {"p50": 5.5, "p95": 6, "p99": 6}
    assert control["http_504_wilson_95"] is not None


def test_protocol_tool_contains_no_live_execution_or_credential_lookup() -> None:
    source = (Path(__file__).parents[1] / "tools" / "r6_5_protocol.py").read_text(encoding="utf-8")
    forbidden = (
        "HTTPSConnection(",
        "load_oanda_credential(",
        "CredReadW",
        "OandaPracticeCandlesProvider(",
        "run_forever(",
    )
    assert not any(value in source for value in forbidden)
