from __future__ import annotations

import base64
import json
import os
import subprocess
from contextlib import contextmanager
from datetime import timedelta
from hashlib import sha256

import pytest

from ragnatela import r6_9_audit as audit
from ragnatela.canonical import canonical_json_bytes
from ragnatela.credential_config import CredentialSource, SecretMaterial
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.r6_5_1_runner import AuthorizationError
from ragnatela.r6_9_attestation import Attestation
from ragnatela.r6_9_audit import AuditPersistenceError, AuditStore, receipt_chain_digest, verify_receipt_chain
from ragnatela.r6_9_consent import (
    ConsentError,
    LaunchBinding,
    owner_key_fingerprint,
    verify_consent,
    verify_windows_owner_signature,
    windows_powershell,
)
from ragnatela.r6_9_preflight import AdmissionDenied, check_first_credential_admission
from ragnatela.scoped_resources import ResourceUnavailable, reserve_evidence_root
from tests.test_r6_5_5_closure import Abrupt, offline_runner
from tests.test_r6_9_launch_security import (
    NOW,
    admission_fixture,
    binding_at,
    receipt,
    synthetic_acl,  # noqa: F401 - fixture loaded by pytestmark
    verify,
)

pytestmark = pytest.mark.usefixtures("synthetic_acl")


def test_fingerprint_only_canonical_rsa_public_parameters():
    modulus = base64.b64encode(b"\x81" + b"\0" * 254 + b"\x01").decode("ascii")
    key = {"modulus": modulus, "exponent": "AQAB"}
    assert owner_key_fingerprint(key) == sha256(canonical_json_bytes(key)).hexdigest()
    for bad in ({**key, "exponent": "Aw=="}, {**key, "modulus": modulus + "="}, {**key, "extra": "x"}):
        with pytest.raises(ConsentError, match="OWNER_PUBLIC_KEY_INVALID"):
            owner_key_fingerprint(bad)


@pytest.mark.skipif(os.name != "nt", reason="Windows CNG synthetic signer")
def test_complete_consent_bound_to_ephemeral_rsa_pss_key(tmp_path):
    binding = binding_at(tmp_path)
    pending_signature = receipt(binding) | {"owner_key_sha256": "PIN_PLACEHOLDER"}
    del pending_signature["approval_signature"]
    script = r"""
$ErrorActionPreference = 'Stop'
$rsa = New-Object System.Security.Cryptography.RSACng
$sha = [Security.Cryptography.SHA256]::Create()
try {
    $rsa.KeySize = 2048
    $p = $rsa.ExportParameters($false)
    $m = [Convert]::ToBase64String($p.Modulus)
    $e = [Convert]::ToBase64String($p.Exponent)
    $key = '{"exponent":"' + $e + '","modulus":"' + $m + '"}'
    $pin = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($key))).Replace('-','').ToLowerInvariant()
    $data = [Console]::In.ReadToEnd().Replace('PIN_PLACEHOLDER', $pin)
    $signature = $rsa.SignData([Text.Encoding]::UTF8.GetBytes($data),
        [Security.Cryptography.HashAlgorithmName]::SHA256,[Security.Cryptography.RSASignaturePadding]::Pss)
    @{modulus=$m; exponent=$e; pin=$pin; signature=[Convert]::ToBase64String($signature)} | ConvertTo-Json -Compress
} finally { $sha.Dispose(); $rsa.Dispose() }
"""
    signed = json.loads(
        subprocess.run(  # nosec B603 - fixed local synthetic signer with no key export
            [str(windows_powershell()), "-NoProfile", "-NonInteractive", "-Command", script],
            input=canonical_json_bytes(pending_signature),
            capture_output=True,
            check=True,
            timeout=20,
        ).stdout
    )
    key = {field: signed[field] for field in ("modulus", "exponent")}
    pin = signed["pin"]
    assert owner_key_fingerprint(key) == pin
    approval = pending_signature | {"owner_key_sha256": pin, "approval_signature": signed["signature"]}
    settings = {
        "now": NOW,
        "pinned_owner_key": pin,
        "public_key": key,
        "verify_signature": verify_windows_owner_signature,
    }
    assert verify_consent(binding, approval, **settings).approved == NOW
    with pytest.raises(ConsentError, match="OWNER_KEY_MISMATCH"):
        verify_consent(binding, approval, **(settings | {"pinned_owner_key": "0" * 64}))
    with pytest.raises(ConsentError, match="SIGNATURE_INVALID"):
        verify_consent(
            binding, approval | {"approved_timestamp": (NOW - timedelta(seconds=1)).isoformat()}, **settings
        )


@pytest.mark.parametrize("damage", ["modify", "truncate", "missing", "omitted", "reordered", "duplicate"])
def test_checksummed_receipt_inventory_against_independent_anchor(tmp_path, damage):
    store = AuditStore(binding_at(tmp_path))
    records = [
        store.record(
            attempt=character * 32, decision="PREFLIGHT_DENIED", phase="BEFORE_AUTHORIZATION", reason=reason
        )
        for character, reason in [("a", "AUTHORIZATION_INVALID"), ("b", "OWNER_TRUST_ANCHOR_UNAVAILABLE")]
    ]
    anchor = receipt_chain_digest(records)
    verify_receipt_chain(records, anchor)
    if damage == "modify":
        payload = audit.checked_record(records[0]) | {"reason_code": "CLOCK_UNSYNCHRONIZED"}
        records[0].write_bytes(
            canonical_json_bytes(
                {"payload": payload, "evidence_sha256": sha256(canonical_json_bytes(payload)).hexdigest()}
            )
        )
    elif damage == "truncate":
        records[0].write_bytes(b"{")
    elif damage == "missing":
        records[0].unlink()
    elif damage == "omitted":
        records.pop(0)
    elif damage == "reordered":
        records.reverse()
    else:
        records.append(records[0])
    with pytest.raises(
        AuditPersistenceError, match="AUDIT_(RECORD_INVALID|CHAIN_MISMATCH|INVENTORY_INVALID)"
    ):
        verify_receipt_chain(records, anchor)


@pytest.mark.skipif(os.name != "nt", reason="Windows ACL recheck")
def test_acl_changed_after_durable_record_cannot_enter_credential_boundary(tmp_path, monkeypatch):
    binding = binding_at(tmp_path)
    events, args = admission_fixture(binding)
    publish = audit._publish
    acl_changed = False

    def decision_changes_acl(root, name, payload):
        nonlocal acl_changed
        publish(root, name, payload)
        acl_changed |= name.startswith("decision-")

    def require_acl(_root):
        if acl_changed:
            raise AuditPersistenceError("AUDIT_DIRECTORY_ACL_UNVERIFIED")

    monkeypatch.setattr(audit, "_publish", decision_changes_acl)
    monkeypatch.setattr(audit, "_private_windows_directory", require_acl)
    with pytest.raises(AuditPersistenceError, match="AUDIT_DIRECTORY_ACL_UNVERIFIED"):
        check_first_credential_admission(**args)
    assert "synthetic_boundary" not in events


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        ("invalid_signature", "AUTHORIZATION_SIGNATURE_INVALID"),
        ("expired", "AUTHORIZATION_EXPIRED"),
        ("acl", "AUDIT_DIRECTORY_ACL_UNVERIFIED"),
        ("clock", "CLOCK_UNSYNCHRONIZED"),
        ("process", "PROCESS_IDENTITY_UNRESOLVED"),
        ("resource", "RESOURCE_CONFLICT"),
        ("audit", "AUDIT_PUBLICATION_FAILED"),
        ("runtime", "RUNTIME_TREE_UNVERIFIED"),
        ("crash_before_get", None),
        ("ready", None),
    ],
)
def test_v7_adapter_calls_only_guarded_synthetic_credential(tmp_path, monkeypatch, condition, expected):
    adapter = offline_runner(tmp_path, monkeypatch)
    audit_root = binding_at(tmp_path).audit_root
    launch = LaunchBinding(
        adapter.proto.candidate_commit,
        adapter.proto.candidate_tree,
        "OFFLINE-V7-CLOSURE-TEST",
        adapter.state,
        adapter.evidence,
        audit_root,
    )
    events, opts = admission_fixture(launch)
    captured = []
    open_collector = ObservatoryStore.open_collector

    def capture_store(*args, **kwargs):
        store = open_collector(*args, **kwargs)
        captured.append(store)
        return store

    monkeypatch.setattr(ObservatoryStore, "open_collector", staticmethod(capture_store))

    @contextmanager
    def existing_adapter_reservations():
        if condition == "resource":
            raise ResourceUnavailable("synthetic denial")
        with pytest.raises(ResourceUnavailable), reserve_evidence_root(adapter.evidence):
            pytest.fail("V7 must hold its evidence root at the credential boundary")

        def recheck_v7_store():
            with captured[0].transaction():
                pass

        yield recheck_v7_store

    def authorized_consent():
        data = receipt(launch, age=900 if condition == "expired" else 0)
        if condition == "invalid_signature":
            data["approval_signature"] = "changed-fixture-signature"
        return verify(launch, data)

    def fake_credential():
        events.append("fake_credential")
        if condition == "crash_before_get":
            raise Abrupt()
        return SecretMaterial(CredentialSource.WINDOWS_CREDENTIAL_MANAGER, "r691-fixture-value")

    def require_runtime():
        if condition == "runtime":
            raise AdmissionDenied("RUNTIME_TREE_UNVERIFIED")
        return "1" * 64

    if condition == "acl":
        if os.name != "nt":
            pytest.skip("Windows ACL denial seam")

        def deny_acl(_path):
            raise AuditPersistenceError("AUDIT_DIRECTORY_ACL_UNVERIFIED")

        monkeypatch.setattr(audit, "_private_windows_directory", deny_acl)
    if condition == "audit":
        publish = audit._publish

        def deny_decision(root, name, payload):
            if name.startswith("decision-"):
                raise PermissionError("fixture denial")
            publish(root, name, payload)

        monkeypatch.setattr(audit, "_publish", deny_decision)

    overrides = {
        "verify_authorization": authorized_consent,
        "reserve": existing_adapter_reservations,
        "verify_executable": require_runtime,
        "on_admitted": fake_credential,
    }
    if condition == "clock":
        from dataclasses import replace

        overrides["verify_clock"] = lambda: replace(opts["verify_clock"](), last_sync_error=2)
    if condition == "process":
        overrides["verify_host"] = lambda: Attestation(False, "PROCESS_IDENTITY_UNRESOLVED", ())

    def guarded_credential():
        return check_first_credential_admission(**(opts | overrides))

    if expected:
        with pytest.raises((AdmissionDenied, AuditPersistenceError), match=expected):
            adapter.run(credential_loader=guarded_credential)
        assert "fake_credential" not in events
        assert not adapter.wire.sends
    elif condition == "crash_before_get":
        with pytest.raises(Abrupt):
            adapter.run(credential_loader=guarded_credential)
        initial = json.loads((adapter.evidence / "checkpoint.json").read_bytes())
        with pytest.raises(AdmissionDenied, match="AUTHORIZATION_RUN_ALREADY_CONSUMED"):
            adapter.run(credential_loader=guarded_credential, resume=True)
        restarted = json.loads((adapter.evidence / "checkpoint.json").read_bytes())
        assert initial["monotonic_deadline"] == restarted["monotonic_deadline"] == 1800
        assert events.count("fake_credential") == 1
        assert not adapter.wire.sends
        assert len(list(audit_root.glob("consumed-*"))) == 1
    else:
        adapter.run(credential_loader=guarded_credential)
        assert events.count("fake_credential") == 1
        checkpoint = json.loads((adapter.evidence / "checkpoint.json").read_bytes())
        assert checkpoint["state"] == "STOPPED"
        assert checkpoint["conservatively_charged_gets"] == 120
        assert checkpoint["monotonic_deadline"] - checkpoint["monotonic_start"] == 1800
        assert not (adapter.state / "collector.lease.json").exists()
        with pytest.raises(AuthorizationError):
            adapter.run(credential_loader=guarded_credential, resume=True)
        assert events.count("fake_credential") == 1
