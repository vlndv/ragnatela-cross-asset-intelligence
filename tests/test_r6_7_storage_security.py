from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from multiprocessing import get_context
from pathlib import Path

import pytest

from ragnatela import observatory_storage
from ragnatela.observatory_storage import ObservatoryStore
from ragnatela.ownership import (
    ActiveOwnershipError,
    CollectorOwnership,
    OwnershipLostError,
    OwnershipStateError,
)
from ragnatela.r6_5_live_ab import AuthorizationError
from ragnatela.scoped_resources import ResourceUnavailable, reserve_evidence_root
from ragnatela.windows_clock_safety import parse_windows_status
from tests.test_r6_5_5_closure import offline_runner

NOW = datetime(2026, 12, 6, 12, tzinfo=UTC)
STATUS = """Leap Indicator: 0(no warning)
Stratum: 5 (secondary reference)
Source: time.windows.com,0x8
Last Successful Sync Time: 06/12/2026 11:59:44
Last Sync Error: 0 (The command completed successfully.)
Phase Offset: -0.0308857s"""


def make_owner(path: Path, *, elapsed: int = 0) -> CollectorOwnership:
    return CollectorOwnership(
        path, path.with_suffix(".lease"), stale_seconds=120, clock=lambda: NOW + timedelta(seconds=elapsed)
    )


def test_stale_open_and_offline_writer_have_no_durable_side_effect(tmp_path):
    path = tmp_path / "state.sqlite3"
    with ObservatoryStore(path) as offline:
        offline.set_cursor("SYNTH", "M5", "original", NOW)
        original = make_owner(path)
        fence = original.acquire()
        replacement = make_owner(path, elapsed=121)
        current_fence = replacement.acquire()
        with (
            closing(sqlite3.connect(path)) as observer,
            ObservatoryStore.open_collector(path, current_fence, clock=replacement.clock) as current,
        ):
            before = observer.execute("PRAGMA data_version").fetchone()[0]
            with pytest.raises(OwnershipLostError):
                ObservatoryStore.open_collector(path, fence, clock=replacement.clock)
            with pytest.raises(PermissionError):
                offline.set_cursor("SYNTH", "M5", "offline-overwrite", NOW)
            offline.connection.execute("PRAGMA query_only = OFF")
            with pytest.raises(sqlite3.OperationalError, match="readonly"):
                offline.connection.execute("UPDATE provider_cursors SET cursor='raw'")
            with pytest.raises(PermissionError):
                ObservatoryStore.open_maintenance(path)
            with ObservatoryStore.open_read_only(path) as reader:
                assert reader.get_cursor("SYNTH", "M5") == "original"
            assert observer.execute("PRAGMA data_version").fetchone()[0] == before
            assert original.release() is False
            current.set_cursor("SYNTH", "M5", "current", NOW)
        assert replacement.release()
        offline.set_cursor("SYNTH", "M5", "isolated-offline", NOW)
        assert offline.get_cursor("SYNTH", "M5") == "isolated-offline"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE collector_ownership SET state='UNKNOWN'",
        "UPDATE collector_ownership SET generation=3",
        "UPDATE collector_ownership SET owner_token=''",
        "UPDATE collector_ownership SET owner_id='not-an-owner'",
        "UPDATE collector_ownership SET heartbeat_at='broken'",
        "UPDATE collector_ownership SET heartbeat_at='2026-12-06T12:00:00'",
        "UPDATE collector_ownership SET heartbeat_at='2026-12-06T13:00:00+00:00'",
        "UPDATE collector_ownership SET acquired_at='2026-12-06T13:00:00+00:00'",
        "UPDATE collector_ownership SET released_at=NULL",
        "DELETE FROM collector_ownership",
        "DROP TABLE collector_ownership_history",
        "ALTER TABLE collector_ownership RENAME COLUMN generation TO old_generation",
    ],
)
def test_malformed_authority_fails_closed(tmp_path, statement):
    path = tmp_path / "authority.sqlite3"
    with make_owner(path):
        pass
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute(statement)
    before = path.read_bytes()
    with pytest.raises((OwnershipStateError, sqlite3.DatabaseError)):
        make_owner(path, elapsed=121).acquire()
    assert path.read_bytes() == before


def test_missing_current_schema_authority_and_corrupt_db_fail_closed(tmp_path):
    path = tmp_path / "missing.sqlite3"
    with ObservatoryStore(path):
        pass
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("DROP TABLE collector_ownership")
        connection.execute("DROP TABLE collector_ownership_history")
    with pytest.raises(OwnershipStateError, match="missing authoritative"):
        make_owner(path).acquire()
    corrupt = tmp_path / "corrupt.sqlite3"
    corrupt.write_bytes(b"synthetic malformed database")
    with pytest.raises(sqlite3.DatabaseError):
        make_owner(corrupt).acquire()


def test_alternate_hard_link_is_not_admitted_for_writes(tmp_path):
    original = tmp_path / "original.sqlite3"
    with ObservatoryStore(original):
        pass
    alias = tmp_path / "alias.sqlite3"
    os.link(original, alias)
    assert os.path.samefile(original, alias)
    for path in (original, alias):
        with pytest.raises(PermissionError, match="single-link"):
            make_owner(path).acquire()


def test_orphaned_lease_mirror_cannot_grant_new_ownership(tmp_path):
    path = tmp_path / "state.sqlite3"
    lease = make_owner(path)
    lease.lease_path.write_text("synthetic orphaned marker", encoding="utf-8")
    with pytest.raises(OwnershipStateError, match="without authoritative ownership"):
        lease.acquire()
    assert lease.fence is None


def test_orphaned_sqlite_sidecar_blocks_fresh_restore(tmp_path):
    with ObservatoryStore(tmp_path / "source.sqlite3") as store:
        backup = store.backup(tmp_path / "backup.sqlite3")
    target = tmp_path / "missing.sqlite3"
    orphan = target.with_suffix(".sqlite3-wal")
    orphan.write_bytes(b"synthetic orphaned WAL bytes")
    with pytest.raises(PermissionError, match="orphaned sidecars"):
        ObservatoryStore.restore(backup=backup, destination=target)
    assert not target.exists()
    assert orphan.read_bytes() == b"synthetic orphaned WAL bytes"


def test_initialization_and_maintenance_rollback(tmp_path, monkeypatch):
    path = tmp_path / "initial.sqlite3"
    schema = observatory_storage.SCHEMA
    monkeypatch.setattr(observatory_storage, "SCHEMA", schema + "\nSELECT * FROM missing_fixture;\n")
    with pytest.raises(sqlite3.OperationalError):
        ObservatoryStore(path)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0
    monkeypatch.setattr(observatory_storage, "SCHEMA", schema)
    with ObservatoryStore(path) as store, store.transaction() as conn:
        conn.execute("UPDATE schema_meta SET value='3' WHERE key='schema_version'")
    with pytest.raises(PermissionError, match="isolated maintenance"):
        ObservatoryStore(path)
    monkeypatch.setattr(observatory_storage, "SCHEMA", schema + "\nSELECT * FROM missing_fixture;\n")
    with pytest.raises(sqlite3.OperationalError):
        ObservatoryStore.open_maintenance(path)
    with ObservatoryStore.open_read_only(path) as reader:
        assert (
            reader.connection.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[
                0
            ]
            == "3"
        )
    monkeypatch.setattr(observatory_storage, "SCHEMA", schema)
    with ObservatoryStore.open_maintenance(path) as migrated:
        assert migrated.integrity_check() == "ok"
    completed_database = path.read_bytes()
    with ObservatoryStore.open_read_only(path), ObservatoryStore(path):
        pass
    assert path.read_bytes() == completed_database


def test_restore_fresh_identity_retains_cursor_and_invalidates_old_authority(tmp_path, record_property):
    source = tmp_path / "source.sqlite3"
    original = make_owner(source)
    fence = original.acquire()
    with ObservatoryStore.open_collector(source, fence, clock=original.clock) as store:
        store.set_cursor("SYNTH", "M5", "saved-cursor", NOW)
        backup = store.backup(tmp_path / "backup.sqlite3")
    with pytest.raises(OwnershipStateError, match="backup must be restored"):
        make_owner(backup).acquire()
    with pytest.raises(PermissionError, match="new database identity"):
        ObservatoryStore.restore(backup=backup, destination=source)
    assert original.release()
    successor = make_owner(source, elapsed=1)
    higher = successor.acquire()
    assert successor.release()
    with pytest.raises(PermissionError, match="new database identity"):
        ObservatoryStore.restore(backup=backup, destination=source)
    target = ObservatoryStore.restore(backup=backup, destination=tmp_path / "clone.sqlite3")
    assert ObservatoryStore.is_restored_snapshot(target)
    with pytest.raises(OwnershipLostError):
        ObservatoryStore.open_collector(target, fence, clock=original.clock)
    restored = make_owner(target, elapsed=1)
    new = restored.acquire()
    assert (fence.generation, higher.generation, new.generation) == (1, 2, 2)
    assert len({fence.owner_token, higher.owner_token, new.owner_token}) == 3
    assert new.database_identity != fence.database_identity
    with ObservatoryStore.open_collector(target, new, clock=restored.clock) as reader:
        assert reader.get_cursor("SYNTH", "M5") == "saved-cursor"
        assert reader.integrity_check() == "ok"
    assert not original.release()
    assert restored.release()
    record_property("source_generations", "1,2")
    record_property("fresh_database_generation", new.generation)
    record_property("distinct_synthetic_capabilities", 3)


@pytest.mark.parametrize("damage", ("missing", "modified", "corrupt"))
def test_invalid_backup_never_publishes_a_target(tmp_path, damage):
    source = tmp_path / "state.sqlite3"
    with ObservatoryStore(source) as store:
        backup = store.backup(tmp_path / "backup.sqlite3")
    if damage == "corrupt":
        backup.write_bytes(b"not SQLite")
    else:
        with closing(sqlite3.connect(backup)) as conn, conn:
            if damage == "missing":
                conn.execute("DROP TABLE ragnatela_backup_manifest")
            else:
                conn.execute("UPDATE ragnatela_backup_manifest SET payload='{}'")
    destination = tmp_path / "unpublished.sqlite3"
    with pytest.raises((ValueError, sqlite3.DatabaseError)):
        ObservatoryStore.restore(backup=backup, destination=destination)
    assert not destination.exists()


def _exit_before_publish(backup: Path, destination: Path) -> None:
    def exit_staging(*_args: object) -> None:
        os._exit(84)

    observatory_storage.publish_new = exit_staging
    ObservatoryStore.restore(backup=backup, destination=destination)


def test_interrupted_restore_uses_fresh_publication_after_restart(tmp_path, record_property):
    with ObservatoryStore(tmp_path / "source.sqlite3") as source:
        source.set_cursor("SYNTH", "M5", "before-crash", NOW)
        backup = source.backup(tmp_path / "backup.sqlite3")
    destination = tmp_path / "restored.sqlite3"
    process = get_context("spawn").Process(target=_exit_before_publish, args=(backup, destination))
    process.start()
    process.join(20)
    assert process.exitcode == 84
    assert not destination.exists()
    assert list(tmp_path.glob(".ragnatela-sqlite-*/state.sqlite3"))
    ObservatoryStore.restore(backup=backup, destination=destination)
    with ObservatoryStore.open_read_only(destination) as restored:
        assert restored.get_cursor("SYNTH", "M5") == "before-crash"
        assert restored.integrity_check() == "ok"
    record_property("crashed_restore_pid", process.pid)


@pytest.mark.parametrize(
    ("text", "running", "sync_age", "sample_age", "message"),
    [
        (STATUS.replace("Error: 0", "Error: 2"), True, 10, 0, "error 2"),
        (STATUS, False, 10, 0, "not running"),
        (STATUS, True, 3601, 0, "synchronization is stale"),
        (STATUS, True, 10, 31, "sample is stale"),
        (STATUS, True, -1, 0, "synchronization is stale"),
        (STATUS.replace("Stratum: 5", "Stratum: 16"), True, 10, 0, "stratum"),
        (STATUS.replace("Leap Indicator: 0", "Leap Indicator: 3"), True, 10, 0, "leap"),
        (STATUS.replace("time.windows.com,0x8", "Local CMOS Clock"), True, 10, 0, "source"),
        (STATUS.replace("-0.0308857s", "2.00001s"), True, 10, 0, "offset"),
        (STATUS.replace("Last Sync Error", "Unexpected field"), True, 10, 0, "incomplete"),
        (STATUS + "\nLast Sync Error: 0", True, 10, 0, "duplicate"),
    ],
)
def test_clock_rejects_insufficient_or_stale_evidence(text, running, sync_age, sample_age, message):
    sample = NOW - timedelta(seconds=sample_age)
    with pytest.raises(RuntimeError, match=message):
        parse_windows_status(
            text, running=running, last_sync=sample - timedelta(seconds=sync_age), sampled=sample, now=NOW
        )


def test_clock_accepts_recent_clean_synchronized_status():
    observed = parse_windows_status(STATUS, running=True, last_sync=NOW, sampled=NOW, now=NOW)
    assert observed.synchronized and observed.absolute_offset_seconds == pytest.approx(0.0308857)
    assert observed.last_sync_error == 0


def test_authoritative_acquisition_precedes_stop_namespace_mutation(tmp_path):
    path = tmp_path / "state.sqlite3"
    stop = tmp_path / "collector.stop"
    stop.write_text("synthetic current owner stop", encoding="utf-8")
    with make_owner(path):
        contender = CollectorOwnership(
            path,
            path.with_suffix(".lease"),
            stale_seconds=120,
            clock=lambda: NOW,
            before_activation=stop.unlink,
        )
        with pytest.raises(ActiveOwnershipError):
            contender.acquire()
        assert stop.read_text(encoding="utf-8") == "synthetic current owner stop"


def test_v7_rejects_evidence_collision_before_side_effects(tmp_path, monkeypatch):
    fixture = offline_runner(tmp_path, monkeypatch)
    with reserve_evidence_root(fixture.evidence), pytest.raises(ResourceUnavailable):
        fixture.run()
    assert fixture.audit
    assert not fixture.evidence.exists() and not fixture.state.exists()
    assert fixture.credentials == []


def test_restored_database_cannot_enter_v7_resume(tmp_path, monkeypatch):
    fixture = offline_runner(tmp_path, monkeypatch)
    fixture.evidence.mkdir()
    fixture.state.mkdir()
    with ObservatoryStore(tmp_path / "isolated.sqlite3") as source:
        backup = source.backup(tmp_path / "archived.sqlite3")
    ObservatoryStore.restore(backup=backup, destination=fixture.state / "ragnatela.sqlite3")
    with pytest.raises(AuthorizationError, match="restored database"):
        fixture.run(resume=True)
    assert fixture.credentials == []
