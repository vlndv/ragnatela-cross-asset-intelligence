from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path

import pytest

from ragnatela import r6_9_audit as audit
from ragnatela.canonical import canonical_json_bytes
from ragnatela.r6_9_attestation import Attestation, issue_provenance, retained_generations
from ragnatela.r6_9_audit import AuditPersistenceError, AuditStore, ReplayBlocked, checked_record
from ragnatela.r6_9_consent import (
    ConsentError,
    LaunchBinding,
    VerifiedConsent,
    verify_consent,
    verify_windows_owner_signature,
    windows_powershell,
)
from ragnatela.r6_9_preflight import AdmissionDenied, check_first_credential_admission
from ragnatela.windows_clock_safety import ClockEvidence
from ragnatela.windows_process_discovery import NativeRecord, native_processes

NOW = datetime(2040, 1, 2, 12, tzinfo=UTC)
KEY = {"modulus": "synthetic-test-key", "exponent": "AQAB"}
PIN = sha256(canonical_json_bytes(KEY)).hexdigest()
PROCESS = get_context("spawn")


def binding_at(root: Path) -> LaunchBinding:
    directory = root / "audit"
    directory.mkdir(mode=0o700, exist_ok=True)
    return LaunchBinding("1" * 40, "2" * 40, "R69-SYNTHETIC", root / "state", root / "evidence", directory)


def receipt(binding, age=0):
    return binding.pending() | {
        "decision": "AUTHORIZED",
        "approved_timestamp": (NOW - timedelta(seconds=age)).isoformat(),
        "owner_key_sha256": PIN,
        "approval_signature": "synthetic-signature",
    }


def verify(binding, data, *, pin=PIN):
    return verify_consent(
        binding,
        data,
        now=NOW,
        pinned_owner_key=pin,
        public_key=KEY,
        verify_signature=lambda _message, signature, _key: signature == "synthetic-signature",
    )


@pytest.mark.parametrize(
    ("age", "failure"),
    [
        (0, None),
        (899.99, None),
        (900, "AUTHORIZATION_EXPIRED"),
        (400 * 86400, "AUTHORIZATION_EXPIRED"),
        (-2, None),
        (-2.001, "AUTHORIZATION_FUTURE"),
    ],
)
def test_consent_freshness_boundaries(tmp_path, age, failure):
    binding = binding_at(tmp_path)
    if failure is None:
        assert verify(binding, receipt(binding, age)).approved == NOW - timedelta(seconds=age)
    else:
        with pytest.raises(ConsentError, match=failure):
            verify(binding, receipt(binding, age))


@pytest.mark.parametrize(
    ("key", "replacement"),
    [
        ("approved_timestamp", "2040-01-02T12:00:00"),
        ("approved_timestamp", "2040-01-02T13:00:00+01:00"),
        ("approved_timestamp", "malformed"),
        ("approved_timestamp", None),
        ("decision", "PENDING_OWNER_DECISION"),
        ("candidate_commit_sha", "3" * 40),
        ("candidate_tree_sha", "4" * 40),
        ("protocol_fingerprint", "5" * 64),
        ("run_id", "OTHER"),
        ("state_root_identity", "wrong-state"),
        ("private_evidence_root_identity", "wrong-evidence"),
        ("scoped_resources", {}),
        ("approval_policy", {}),
        ("owner_key_sha256", "wrong-key"),
        ("approval_signature", "wrong-signature"),
    ],
)
def test_changed_or_pending_consent_is_denied(tmp_path, key, replacement):
    binding = binding_at(tmp_path)
    with pytest.raises(ConsentError):
        verify(binding, receipt(binding) | {key: replacement})


def test_missing_or_unpinned_owner_is_rejected(tmp_path):
    binding = binding_at(tmp_path)
    data = receipt(binding)
    with pytest.raises(ConsentError, match="TRUST_ANCHOR"):
        verify(binding, data, pin=None)
    del data["approved_timestamp"]
    with pytest.raises(ConsentError, match="AUTHORIZATION_INVALID"):
        verify(binding, data)


@pytest.mark.skipif(os.name != "nt", reason="Windows CNG verification")
def test_real_ephemeral_windows_signature_rejects_modified_message():
    script = r"""
$ErrorActionPreference = 'Stop'
$rsa = New-Object System.Security.Cryptography.RSACng
try {
    $rsa.KeySize = 2048
    $p = $rsa.ExportParameters($false)
    $message = [Text.Encoding]::ASCII.GetBytes('synthetic-r69-consent')
    $signature = $rsa.SignData($message,
        [System.Security.Cryptography.HashAlgorithmName]::SHA256,
        [System.Security.Cryptography.RSASignaturePadding]::Pss)
    @{modulus=[Convert]::ToBase64String($p.Modulus);exponent=[Convert]::ToBase64String($p.Exponent);
      signature=[Convert]::ToBase64String($signature)} | ConvertTo-Json -Compress
} finally { $rsa.Dispose() }
"""
    process = subprocess.run(
        [str(windows_powershell()), "-NoProfile", "-NonInteractive", "-Command", script],
        check=True,
        capture_output=True,
        timeout=20,
    )
    key = json.loads(process.stdout)
    signature = key.pop("signature")
    assert verify_windows_owner_signature(b"synthetic-r69-consent", signature, key)
    assert not verify_windows_owner_signature(b"changed-consent", signature, key)
    assert not verify_windows_owner_signature(b"synthetic-r69-consent", base64.b64encode(b"x").decode(), key)


@pytest.fixture
def synthetic_acl(monkeypatch):
    # These transaction fixtures never change ACLs. Real directory evidence is
    # exercised separately through the ordinary-token diagnostic.
    monkeypatch.setattr(audit, "_private_windows_directory", lambda _path: None)


def test_denial_is_canonical_sanitized_and_preserves_fresh_roots(tmp_path, synthetic_acl):
    binding = binding_at(tmp_path)
    store = AuditStore(binding)
    path = store.record(
        attempt="1" * 32,
        decision="PREFLIGHT_DENIED",
        phase="HOST_IDENTITY_CHECKED",
        reason="PROCESS_IDENTITY_UNRESOLVED",
        provenance=(
            {
                "pid": 123,
                "backend": "CIM",
                "code": "VERIFIED_EXIT",
                "command_line": "private",
                "image_sha256": "unverified-path",
            },
        ),
    )
    outcome = checked_record(path)
    assert outcome["process_and_clock_provenance"] == [
        {"pid": 123, "backend": "CIM", "code": "VERIFIED_EXIT"}
    ]
    assert not binding.state_root.exists() and not binding.evidence_root.exists()
    original = path.read_bytes()
    path.write_bytes(original.replace(b"VERIFIED_EXIT", b"OTHER_REASON"))
    with pytest.raises(AuditPersistenceError, match="AUDIT_RECORD_INVALID"):
        checked_record(path)


def test_missing_or_denied_audit_root_cannot_start_admission(tmp_path, synthetic_acl, monkeypatch):
    binding = binding_at(tmp_path)
    if os.name == "nt":

        def deny(_path):
            raise PermissionError("fixture denies ACL read")

        monkeypatch.setattr(audit, "_private_windows_directory", deny)
    else:
        binding.audit_root.rmdir()
    with pytest.raises(AuditPersistenceError):
        AuditStore(binding)
    assert not binding.state_root.exists()


def test_replaced_audit_directory_invalidates_signed_resource(tmp_path, synthetic_acl):
    old = binding_at(tmp_path)
    consent = receipt(old)
    old.audit_root.rename(tmp_path / "retired-audit")
    new = binding_at(tmp_path)
    assert old.resources["audit"] != new.resources["audit"]
    with pytest.raises(ConsentError, match="AUTHORIZATION_INVALID"):
        verify(new, consent)
    with pytest.raises(AuditPersistenceError, match="AUDIT_DIRECTORY_CHANGED"):
        AuditStore(old)


def test_attempt_limit_duplicate_and_consumed_run(tmp_path, synthetic_acl):
    binding = binding_at(tmp_path)
    store = AuditStore(binding)
    consent = VerifiedConsent("1" * 64, NOW)
    assert [store.claim_attempt(str(i) * 32, consent) for i in range(3)] == [1, 2, 3]
    with pytest.raises(ReplayBlocked, match="ATTEMPTS_EXHAUSTED"):
        store.claim_attempt("4" * 32, consent)
    store.consume("0" * 32, consent)
    restarted = AuditStore(binding)
    with pytest.raises(ReplayBlocked, match="ALREADY_CONSUMED"):
        restarted.consume("5" * 32, consent)
    with pytest.raises(ReplayBlocked, match="ALREADY_CONSUMED"):
        restarted.claim_attempt("6" * 32, consent)


def child_publish(root, start, result, *, crash=False):
    audit._private_windows_directory = lambda _path: None
    binding = binding_at(root)
    if not start.wait(20):
        raise TimeoutError("child publication barrier")
    if crash:

        def interrupt(_source, _target):
            os._exit(88)

        audit._move_without_replace = interrupt
    store = AuditStore(binding)
    attempt = f"{os.getpid():032x}"
    path = store.record(
        attempt=attempt,
        decision="PREFLIGHT_DENIED",
        phase="HOST_IDENTITY_CHECKED",
        reason="PROCESS_IDENTITY_UNRESOLVED",
    )
    try:
        store.consume(attempt, VerifiedConsent("1" * 64, NOW))
    except ReplayBlocked:
        consumed = False
    else:
        consumed = True
    result.put((os.getpid(), path.name, consumed))


def test_independent_denials_and_one_atomic_consumption(tmp_path, record_property):
    binding = binding_at(tmp_path)
    ready, result = PROCESS.Event(), PROCESS.Queue()
    children = [PROCESS.Process(target=child_publish, args=(tmp_path, ready, result)) for _ in range(2)]
    for child in children:
        child.start()
    ready.set()
    receipts = [result.get(timeout=25) for _ in children]
    for child in children:
        child.join(25)
        assert child.exitcode == 0
    assert len({item[1] for item in receipts}) == 2
    assert sum(item[2] for item in receipts) == 1
    assert all(
        checked_record(binding.audit_root / item[1])["decision"] == "PREFLIGHT_DENIED" for item in receipts
    )
    record_property("independent_publication", json.dumps(receipts))


def test_process_crash_before_publication_leaves_no_decision(tmp_path, synthetic_acl, record_property):
    binding = binding_at(tmp_path)
    start, result = PROCESS.Event(), PROCESS.Queue()
    child = PROCESS.Process(target=child_publish, args=(tmp_path, start, result), kwargs={"crash": True})
    child.start()
    start.set()
    child.join(25)
    assert child.exitcode == 88
    assert not list(binding.audit_root.glob("decision-*"))
    assert list(binding.audit_root.glob(".unpublished-*.tmp"))
    path = AuditStore(binding).record(
        attempt="1" * 32,
        decision="PREFLIGHT_DENIED",
        phase="BEFORE_AUTHORIZATION",
        reason="AUTHORIZATION_INVALID",
    )
    assert checked_record(path)["reason_code"] == "AUTHORIZATION_INVALID"
    record_property("crashed_publisher_pid", child.pid)


def valid_clock(t=NOW):
    return ClockEvidence(True, 0.1, "fixture time", 0, 5, t.isoformat(), t.isoformat(), 0)


def admission_fixture(binding):
    events = []
    consent = VerifiedConsent("1" * 64, NOW)

    @contextmanager
    def reserve():
        events.append("reserve")
        yield lambda: events.append("fence")
        events.append("release")

    return events, {
        "binding": binding,
        "verify_authorization": lambda: consent,
        "verify_executable": lambda: "1" * 64,
        "verify_host": lambda: Attestation(True, "LAUNCHER_ATTESTED", ()),
        "verify_clock": lambda: (events.append("clock"), valid_clock())[1],
        "reserve": reserve,
        "transport_ready": lambda: events.append("budget"),
        "on_admitted": lambda: events.append("synthetic_boundary"),
        "now": lambda: NOW,
    }


def test_admission_order_and_consumption_precede_credential_boundary(tmp_path, synthetic_acl):
    binding = binding_at(tmp_path)
    events, args = admission_fixture(binding)
    check_first_credential_admission(**args)
    assert events == [
        "clock",
        "reserve",
        "fence",
        "budget",
        "clock",
        "fence",
        "budget",
        "synthetic_boundary",
        "release",
    ]
    with pytest.raises(AdmissionDenied, match="ALREADY_CONSUMED"):
        check_first_credential_admission(**args)
    assert events.count("synthetic_boundary") == 1


def test_rejected_attempt_retries_under_original_fresh_consent(tmp_path, synthetic_acl):
    binding = binding_at(tmp_path)
    events, args = admission_fixture(binding)
    denied = Attestation(False, "PROCESS_IDENTITY_UNRESOLVED", ({"code": "DEPARTED_UNVERIFIED"},))
    with pytest.raises(AdmissionDenied, match="PROCESS_IDENTITY_UNRESOLVED"):
        check_first_credential_admission(**(args | {"verify_host": lambda: denied}))
    assert events == []
    check_first_credential_admission(**args)
    assert events.count("synthetic_boundary") == 1


def test_freshness_and_clock_rechecked_after_resources(tmp_path, synthetic_acl):
    binding = binding_at(tmp_path)
    events, args = admission_fixture(binding)
    end = NOW + timedelta(seconds=900)
    observations = iter([NOW, NOW, end, end, end])
    clocks = iter([valid_clock(), valid_clock(end)])
    with pytest.raises(AdmissionDenied, match="AUTHORIZATION_EXPIRED"):
        check_first_credential_admission(
            **(args | {"now": lambda: next(observations), "verify_clock": lambda: next(clocks)})
        )
    assert "reserve" in events and "synthetic_boundary" not in events
    assert not list(binding.audit_root.glob("consumed-*"))


def test_publication_failure_cannot_enter_boundary(tmp_path, synthetic_acl, monkeypatch):
    binding = binding_at(tmp_path)
    events, args = admission_fixture(binding)
    original = audit._publish

    def fail(root, name, payload):
        if name.startswith("decision-"):
            raise PermissionError("fixture denied decision publication")
        original(root, name, payload)

    monkeypatch.setattr(audit, "_publish", fail)
    with pytest.raises(AuditPersistenceError, match="AUDIT_PUBLICATION_FAILED"):
        check_first_credential_admission(**args)
    assert "synthetic_boundary" not in events
    assert len(list(binding.audit_root.glob("consumed-*"))) == 1


def test_diagnostic_audit_denial_never_uses_observations_as_admission(tmp_path, monkeypatch):
    from ragnatela import r6_9_preflight as preflight

    binding = binding_at(tmp_path)

    def denied(_binding):
        raise AuditPersistenceError("AUDIT_DIRECTORY_ACL_UNVERIFIED")

    monkeypatch.setattr(preflight, "AuditStore", denied)
    monkeypatch.setattr(preflight, "verify_runtime_tree", lambda *_: "a" * 64)
    monkeypatch.setattr(
        preflight,
        "attest_launch",
        lambda _: Attestation(True, "LAUNCHER_ATTESTED", ({"backend": "CIM", "code": "OK"},)),
    )
    monkeypatch.setattr(preflight, "windows_clock_probe", valid_clock)
    monkeypatch.setattr(preflight, "_now", lambda: NOW)
    outcome = preflight.run_offline_diagnostic(binding, tmp_path)
    assert outcome["decision"] == "AUDIT_PERSISTENCE_FAILURE"
    assert outcome["reason_code"] == "AUDIT_DIRECTORY_ACL_UNVERIFIED"
    assert (
        outcome["launcher_observation"] == "LAUNCHER_ATTESTED"
        and outcome["clock_observation"] == "CLOCK_VERIFIED"
    )
    assert outcome["backend_attempts"] == "CIM:OK"
    assert not outcome["credential_accessed"] and not outcome["network_transmitted"]
    assert not any(binding.audit_root.iterdir())
    assert not binding.state_root.exists() and not binding.evidence_root.exists()


def test_clock_error_after_reservation_is_denied_before_consumption(tmp_path, synthetic_acl):
    binding = binding_at(tmp_path)
    events, args = admission_fixture(binding)
    invalid = ClockEvidence(True, 0.1, "fixture", 0, 5, NOW.isoformat(), NOW.isoformat(), 2)
    observations = iter([valid_clock(), invalid])
    with pytest.raises(AdmissionDenied, match="CLOCK_UNSYNCHRONIZED"):
        check_first_credential_admission(**(args | {"verify_clock": lambda: next(observations)}))
    assert "reserve" in events and "synthetic_boundary" not in events
    assert not list(binding.audit_root.glob("consumed-*"))


def test_actual_resource_reservation_rechecks_and_releases_synthetic_owner(tmp_path):
    from ragnatela.observatory_storage import ObservatoryStore
    from ragnatela.r6_9_preflight import reserve_fresh_v7_resources
    from ragnatela.scoped_resources import ResourceUnavailable

    binding = binding_at(tmp_path)
    with reserve_fresh_v7_resources(binding) as fence:
        fence()
        assert (binding.state_root / "collector.lease.json").is_file()
        with pytest.raises(ResourceUnavailable), reserve_fresh_v7_resources(binding):
            pytest.fail("a parallel attempt entered the first evidence scope")
    assert not (binding.state_root / "collector.lease.json").exists()
    with ObservatoryStore.open_read_only(binding.state_root / "ragnatela.sqlite3") as store:
        assert store.integrity_check() == "ok"


def test_v7_scope_binding_stays_in_r69_consent(tmp_path):
    binding = binding_at(tmp_path)
    pending = binding.pending()
    assert pending["decision"] == "PENDING_OWNER_DECISION" and pending["approved_timestamp"] is None
    assert pending["routes"] == ["/v3/instruments/XAU_USD/candles", "/v3/instruments/XAG_USD/candles"]
    assert pending["maximum_total_get_attempts"] == 480 and pending["maximum_duration_seconds"] == 1800
    assert pending["retry_delays_seconds"] == [1, 2, 4]


@pytest.mark.parametrize(
    ("before", "after", "exited", "code"),
    [
        (True, False, True, "VERIFIED_EXIT"),
        (True, False, False, "DEPARTED_UNVERIFIED"),
        (False, True, False, "ENTERED_DURING_SNAPSHOT"),
        (False, False, False, "NO_NATIVE_MEMBERSHIP"),
    ],
)
def test_snapshot_change_reason_is_explicit(before, after, exited, code):
    row = NativeRecord(123, 42, "python.exe", 100, r"C:\example\python.exe", 1)
    warning = "PID 123: relevant process entered or exited during native inspection"
    info = issue_provenance(
        warning, {123: row} if before else {}, {123: row} if after else {}, lambda _: exited
    )
    assert info["code"] == code
    assert not any(r"C:\example" in str(value) for value in info.values())


@pytest.mark.skipif(os.name != "nt", reason="Retained Windows generation handle")
def test_real_process_exit_is_verified_from_retained_generation(record_property):
    code = "import os,sys; print(os.getpid(),flush=True); sys.stdin.read()"
    with subprocess.Popen(
        [sys.executable, "-B", "-c", code],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        assert process.stdout is not None and process.stdin is not None
        pid = int(process.stdout.readline())
        row = next(row for row in native_processes() if row.pid == pid)
        assert row.created_ticks is not None
        with retained_generations((row,)) as exited:
            assert not exited(pid)
            process.stdin.close()
            assert process.wait(timeout=20) == 0
            assert exited(pid)
            assert (
                issue_provenance(
                    f"PID {pid}: relevant process entered or exited during native inspection",
                    {pid: row},
                    {},
                    exited,
                )["code"]
                == "VERIFIED_EXIT"
            )
        record_property("verified_exited_worker_pid", pid)
