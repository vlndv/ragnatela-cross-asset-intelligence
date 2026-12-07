from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ragnatela.credential_config import CredentialSource, SecretMaterial
from ragnatela.live_providers import HttpsConnectionPolicy, ReadOnlyTransportError
from ragnatela.observatory_providers import ProviderBatch
from ragnatela.r6_5_1_runner import (
    R651_AUTHORIZATION_GRANTED,
    R651_AUTHORIZATION_SCHEMA,
    R651_PROTOCOL_ID,
    ClockEvidence,
    DurableRequestBudget,
    R651Protocol,
    authorization_draft,
    preflight,
    run_live_ab,
    validate_authorization,
)
from ragnatela.r6_5_live_ab import (
    R65_ALLOWED_PATHS,
    R65_CONTROL,
    R65_EXPERIMENTAL,
    R65_MAX_GET_ATTEMPTS,
    R65_QUERY,
    RequestBudgetExceeded,
)

CANDIDATE = "a" * 40
TREE = "b" * 40
RUN_ID = "R6-5-1-LIVE-AB-PROPOSED-001"
T0 = datetime(2026, 12, 8, 10, tzinfo=UTC)


def protocol() -> R651Protocol:
    return R651Protocol(CANDIDATE, TREE)


def authorized_receipt(state: Path, evidence: Path) -> dict[str, object]:
    result = authorization_draft(protocol=protocol(), run_id=RUN_ID, state_root=state, evidence_root=evidence)
    result["decision"] = R651_AUTHORIZATION_GRANTED
    result["approved_timestamp"] = T0.isoformat()
    return result


def test_protocol_v2_is_deterministic_balanced_and_exact() -> None:
    value = protocol()
    assert value.payload()["protocol"] == R651_PROTOCOL_ID
    assert len(value.fingerprint) == 64
    assert value.fingerprint == protocol().fingerprint
    schedule = value.schedule()
    assert len(schedule) == 60
    assert [row.policy for row in schedule[:4]] == [
        R65_CONTROL,
        R65_EXPERIMENTAL,
        R65_EXPERIMENTAL,
        R65_CONTROL,
    ]
    assert sum(row.policy is R65_CONTROL for row in schedule) == 30
    assert sum(row.policy is R65_EXPERIMENTAL for row in schedule) == 30


def test_pending_receipt_is_non_authorizing_and_contains_exact_schema(tmp_path: Path) -> None:
    state, evidence = tmp_path / "state", tmp_path / "evidence"
    receipt = authorization_draft(
        protocol=protocol(), run_id=RUN_ID, state_root=state, evidence_root=evidence
    )
    assert receipt["schema"] == R651_AUTHORIZATION_SCHEMA
    assert receipt["decision"] == "PENDING_OWNER_DECISION"
    assert receipt["approved_timestamp"] is None
    with pytest.raises(PermissionError, match="timestamp"):
        validate_authorization(
            receipt,
            protocol=protocol(),
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            now=T0,
        )


def test_v2_authorization_receipt_cannot_authorize_v3_candidate(tmp_path: Path) -> None:
    state, evidence = tmp_path / "state", tmp_path / "evidence"
    receipt = authorized_receipt(state, evidence)
    receipt["schema"] = "RAGNATELA_R6_5_1_OWNER_AUTHORIZATION_V1"
    receipt["protocol_identity"] = "RAGNATELA_R6_5_1_LIVE_TRANSPORT_AB_V2"
    receipt["approved_timestamp"] = "2026-12-07T16:26:17.1982942Z"
    with pytest.raises(PermissionError, match="mismatch"):
        validate_authorization(
            receipt,
            protocol=protocol(),
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            now=T0,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("candidate_commit_sha", "c" * 40),
        ("protocol_fingerprint", "d" * 64),
        ("maximum_total_get_attempts", 481),
        ("routes", ["/v3/accounts/1/orders"]),
        ("trading_execution_authority", "ORDERS"),
    ],
)
def test_authorization_rejects_every_bound_mismatch(tmp_path: Path, field: str, value: object) -> None:
    state, evidence = tmp_path / "state", tmp_path / "evidence"
    receipt = authorized_receipt(state, evidence)
    receipt[field] = value
    with pytest.raises(PermissionError, match="mismatch"):
        validate_authorization(
            receipt,
            protocol=protocol(),
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            now=T0,
        )


def test_authorization_rejects_unknown_fields_and_future_approval(tmp_path: Path) -> None:
    state, evidence = tmp_path / "state", tmp_path / "evidence"
    receipt = authorized_receipt(state, evidence)
    receipt["unbound"] = True
    with pytest.raises(PermissionError, match="unknown"):
        validate_authorization(
            receipt,
            protocol=protocol(),
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            now=T0,
        )
    receipt.pop("unbound")
    receipt["approved_timestamp"] = (T0 + timedelta(seconds=1)).isoformat()
    with pytest.raises(PermissionError, match="future"):
        validate_authorization(
            receipt,
            protocol=protocol(),
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            now=T0,
        )


def test_preflight_fails_closed_before_candidate_or_credential_work(tmp_path: Path) -> None:
    state, evidence = tmp_path / "state", tmp_path / "evidence"
    receipt = authorized_receipt(state, evidence)
    receipt["decision"] = "PENDING_OWNER_DECISION"
    calls: list[str] = []
    with pytest.raises(PermissionError):
        preflight(
            receipt=receipt,
            protocol=protocol(),
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            repository_root=tmp_path,
            now=T0,
            candidate_verifier=lambda *_: calls.append("candidate"),
            clock_probe=lambda: ClockEvidence(True, 0.1, "TEST"),
            conflict_probe=lambda *_: (),
        )
    assert calls == []
    assert not state.exists()
    assert not evidence.exists()


@pytest.mark.parametrize(
    ("clock", "conflicts", "message"),
    [
        (ClockEvidence(False, 0.1, "LOCAL"), (), "synchronization"),
        (ClockEvidence(True, 2.1, "TEST"), (), "synchronization"),
        (ClockEvidence(True, 0.1, "TEST"), ("123:python",), "conflicting"),
    ],
)
def test_preflight_rejects_clock_and_process_conflicts(
    tmp_path: Path, clock: ClockEvidence, conflicts: tuple[str, ...], message: str
) -> None:
    state, evidence = tmp_path / "state", tmp_path / "evidence"
    with pytest.raises((RuntimeError, PermissionError), match=message):
        preflight(
            receipt=authorized_receipt(state, evidence),
            protocol=protocol(),
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            repository_root=tmp_path,
            now=T0,
            candidate_verifier=lambda *_: None,
            clock_probe=lambda: clock,
            conflict_probe=lambda *_: conflicts,
        )


def test_preflight_rejects_stale_root_and_existing_lease(tmp_path: Path) -> None:
    state, evidence = tmp_path / "state", tmp_path / "evidence"
    state.mkdir()
    (state / "old").write_text("x", encoding="utf-8")
    with pytest.raises(PermissionError, match="absent or empty"):
        preflight(
            receipt=authorized_receipt(state, evidence),
            protocol=protocol(),
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            repository_root=tmp_path,
            now=T0,
            candidate_verifier=lambda *_: None,
            clock_probe=lambda: ClockEvidence(True, 0.1, "TEST"),
            conflict_probe=lambda *_: (),
        )


def test_durable_budget_records_before_delegate_and_blocks_481st(tmp_path: Path) -> None:
    ledger = tmp_path / "budget.jsonl"
    budget = DurableRequestBudget(R65_MAX_GET_ATTEMPTS, ledger)
    for index in range(R65_MAX_GET_ATTEMPTS):
        budget.authorize(
            policy=R65_CONTROL if index % 2 == 0 else R65_EXPERIMENTAL,
            path=R65_ALLOWED_PATHS[index % 2],
            attempt_number=index % 4,
        )
    assert len(ledger.read_text(encoding="utf-8").splitlines()) == 480
    with pytest.raises(RequestBudgetExceeded):
        budget.authorize(policy=R65_CONTROL, path=R65_ALLOWED_PATHS[0], attempt_number=0)
    assert len(ledger.read_text(encoding="utf-8").splitlines()) == 480


def test_deadline_guard_refuses_get_without_consuming_budget(tmp_path: Path) -> None:
    budget = DurableRequestBudget(
        R65_MAX_GET_ATTEMPTS, tmp_path / "budget.jsonl", admission_guard=lambda: False
    )
    with pytest.raises(ReadOnlyTransportError, match="deadline"):
        budget.authorize(policy=R65_CONTROL, path=R65_ALLOWED_PATHS[0], attempt_number=0)
    assert budget.used == 0
    assert not (tmp_path / "budget.jsonl").exists()


class FakeTime:
    def __init__(self, seconds: float = 0.0) -> None:
        self.seconds = seconds

    def monotonic(self) -> float:
        return self.seconds

    def utc(self) -> datetime:
        return T0 + timedelta(seconds=self.seconds)

    def sleep(self, seconds: float) -> None:
        self.seconds += seconds


class SyntheticTransport:
    def __init__(self, policy: HttpsConnectionPolicy, calls: list[tuple[str, str, int]]) -> None:
        self.policy = policy
        self.calls = calls
        self.attempt = 0
        self.closed = False

    def begin_request_chain(self, _run_id: str) -> None:
        return

    def get(
        self,
        path: str,
        query: dict[str, str],
        *,
        endpoint_class: str,
        retry_count: int = 0,
    ) -> tuple[bytes, int]:
        assert query == R65_QUERY
        assert endpoint_class.startswith("INSTRUMENT_CANDLES")
        self.calls.append((self.policy.value, path, retry_count))
        return b"{}", 200

    def finish_request(self, *, record_count: int, data_quality: str) -> None:
        return

    def drain_request_ledger(self) -> tuple[dict[str, object], ...]:
        return ()

    def close(self) -> None:
        self.closed = True


class SyntheticProvider:
    provider_id = "OANDA_PRACTICE_CANDLES"
    minimum_interval_seconds = 0.0

    def __init__(self, transport: object) -> None:
        self.transport = transport
        self.attempt = 0

    def begin_collection_attempt(self, *, run_id: str, attempt_number: int) -> None:
        self.attempt = attempt_number
        self.transport.begin_collection_attempt(run_id=run_id, attempt_number=attempt_number)

    def collect(self, *, cursor: str | None, as_of: datetime, run_id: str) -> ProviderBatch:
        for path in R65_ALLOWED_PATHS:
            self.transport.get(
                path,
                R65_QUERY,
                endpoint_class=f"INSTRUMENT_CANDLES_{path.split('/')[-2]}",
            )
            self.transport.finish_request(record_count=0, data_quality="NO_CHANGE")
        return ProviderBatch(self.provider_id, (), cursor or "{}", "AVAILABLE")

    def drain_request_ledger(self) -> tuple[dict[str, object], ...]:
        return self.transport.drain_request_ledger()


def test_end_to_end_runner_invokes_both_policies_and_stops_cleanly(tmp_path: Path) -> None:
    state, evidence = tmp_path / "state", tmp_path / "evidence"
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text(json.dumps(authorized_receipt(state, evidence)), encoding="utf-8")
    fake_time = FakeTime()
    calls: list[tuple[str, str, int]] = []
    credential_calls: list[str] = []

    def load_credential() -> SecretMaterial:
        credential_calls.append("loaded")
        return SecretMaterial(CredentialSource.WINDOWS_CREDENTIAL_MANAGER, "synthetic-not-live")

    def factory(material, policy, budget, clock):
        assert material.value == "synthetic-not-live"
        from ragnatela.r6_5_live_ab import BudgetedABTransport

        return SyntheticProvider(
            BudgetedABTransport(SyntheticTransport(policy, calls), policy=policy, budget=budget)
        )

    result = run_live_ab(
        receipt_path=receipt_path,
        run_id=RUN_ID,
        state_root=state,
        evidence_root=evidence,
        repository_root=tmp_path,
        candidate_commit=CANDIDATE,
        candidate_tree=TREE,
        utc_clock=fake_time.utc,
        monotonic=fake_time.monotonic,
        sleeper=fake_time.sleep,
        clock_probe=lambda: ClockEvidence(True, 0.01, "SYNTHETIC"),
        conflict_probe=lambda *_: (),
        candidate_verifier=lambda *_: None,
        credential_loader=load_credential,
        provider_factory=factory,
    )
    assert credential_calls == ["loaded"]
    assert result["classification"] == "R6_5_2_LIVE_AB_MECHANICAL_COMPLETE"
    assert result["transmitted_gets"] == 120
    assert len(calls) == 120
    assert {call[0] for call in calls} == {R65_CONTROL.value, R65_EXPERIMENTAL.value}
    assert [call[0] for call in calls[:8]] == [
        R65_CONTROL.value,
        R65_CONTROL.value,
        R65_EXPERIMENTAL.value,
        R65_EXPERIMENTAL.value,
        R65_EXPERIMENTAL.value,
        R65_EXPERIMENTAL.value,
        R65_CONTROL.value,
        R65_CONTROL.value,
    ]
    assert result["final_verification"]["sqlite_integrity"] == "ok"
    assert result["final_verification"]["service_state"] == "STOPPED"
    assert result["final_verification"]["ownership_state"] == "RELEASED"
    assert not state.joinpath("collector.lease.json").exists()
    assert evidence.joinpath("final-result.json").exists()


def test_missing_credential_stops_after_preflight_without_network(tmp_path: Path) -> None:
    state, evidence = tmp_path / "state", tmp_path / "evidence"
    receipt_path = tmp_path / "receipt.json"
    receipt_path.write_text(json.dumps(authorized_receipt(state, evidence)), encoding="utf-8")
    provider_calls: list[str] = []
    with pytest.raises(PermissionError, match="absent"):
        run_live_ab(
            receipt_path=receipt_path,
            run_id=RUN_ID,
            state_root=state,
            evidence_root=evidence,
            repository_root=tmp_path,
            candidate_commit=CANDIDATE,
            candidate_tree=TREE,
            utc_clock=lambda: T0,
            monotonic=lambda: 0.0,
            clock_probe=lambda: ClockEvidence(True, 0.01, "SYNTHETIC"),
            conflict_probe=lambda *_: (),
            candidate_verifier=lambda *_: None,
            credential_loader=lambda: None,
            provider_factory=lambda *_: provider_calls.append("provider"),
        )
    assert provider_calls == []
    assert evidence.joinpath("preflight.json").exists()
    assert not state.joinpath("ragnatela.sqlite3").exists()


def test_same_run_crash_recovery_restores_budget_and_never_replays_in_progress_arm(
    tmp_path: Path,
) -> None:
    state, evidence = tmp_path / "state", tmp_path / "evidence"
    state.mkdir()
    evidence.mkdir()
    receipt_path = tmp_path / "receipt.json"
    receipt = authorized_receipt(state, evidence)
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    digest = (
        __import__("hashlib")
        .sha256(json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode())
        .hexdigest()
    )
    # canonical_json_bytes uses the same compact sorted representation for this receipt.
    evidence.joinpath("authorization-receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
    evidence.joinpath("checkpoint.json").write_text(
        json.dumps(
            {
                "schema": "RAGNATELA_R6_5_2_CHECKPOINT_V2",
                "run_id": RUN_ID,
                "started_at": T0.isoformat(),
                "immutable_deadline": (T0 + timedelta(seconds=1800)).isoformat(),
                "completed_arms": [
                    {
                        "block": 1,
                        "position": 1,
                        "policy": R65_CONTROL.value,
                        "started_at": T0.isoformat(),
                        "status": "IN_PROGRESS",
                    }
                ],
                "transmitted_gets": 1,
                "receipt_sha256": digest,
                "state": "RUNNING",
            }
        ),
        encoding="utf-8",
    )
    evidence.joinpath("get-budget.jsonl").write_text(
        json.dumps(
            {
                "sequence": 1,
                "policy": R65_CONTROL.value,
                "path": R65_ALLOWED_PATHS[0],
                "instrument": "XAU_USD",
                "attempt_number": 0,
                "retry": False,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    fake_time = FakeTime(10)
    calls: list[tuple[str, str, int]] = []

    def factory(material, policy, budget, clock):
        from ragnatela.r6_5_live_ab import BudgetedABTransport

        return SyntheticProvider(
            BudgetedABTransport(SyntheticTransport(policy, calls), policy=policy, budget=budget)
        )

    result = run_live_ab(
        receipt_path=receipt_path,
        run_id=RUN_ID,
        state_root=state,
        evidence_root=evidence,
        repository_root=tmp_path,
        candidate_commit=CANDIDATE,
        candidate_tree=TREE,
        utc_clock=fake_time.utc,
        monotonic=fake_time.monotonic,
        sleeper=fake_time.sleep,
        clock_probe=lambda: ClockEvidence(True, 0.01, "SYNTHETIC"),
        conflict_probe=lambda *_: (),
        candidate_verifier=lambda *_: None,
        credential_loader=lambda: SecretMaterial(
            CredentialSource.WINDOWS_CREDENTIAL_MANAGER, "synthetic-not-live"
        ),
        provider_factory=factory,
        resume=True,
    )
    assert result["completed_arms"][0]["status"] == "INTERRUPTED_NO_REPLAY"
    assert len(calls) == 118
    assert result["transmitted_gets"] == 119
    assert result["immutable_deadline"] == (T0 + timedelta(seconds=1800)).isoformat()
    assert result["classification"] == "R6_5_2_LIVE_AB_INTERRUPTED_OR_FAILED"


def test_forbidden_endpoint_is_rejected_before_transport(tmp_path: Path) -> None:
    ledger = tmp_path / "budget.jsonl"
    budget = DurableRequestBudget(R65_MAX_GET_ATTEMPTS, ledger)
    with pytest.raises(ReadOnlyTransportError, match="allow-list"):
        budget.authorize(
            policy=R65_CONTROL,
            path="/v3/accounts/1/orders",
            attempt_number=0,
        )
    assert not ledger.exists()
