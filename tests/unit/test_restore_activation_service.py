"""Focused tests for Stage 4.2.1 activation authorization, journal, and recovery."""

from __future__ import annotations

import json
from pathlib import Path

from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext
from iso_assistant.services import restore_activation_service as module
from iso_assistant.services.backup_set_service import (
    BackupSetVerificationResult,
    BackupSetVerificationService,
)
from iso_assistant.services.restore_activation_service import (
    RESTORE_ACTIVATION_REJECTED,
    RestoreActivationRequest,
    RestoreActivationService,
    RestoreJournalError,
    inspect_recovery,
)

_ADMIN = UserContext(user_id="admin", role=UserRole.ADMINISTRATOR, session_id="session")


def _request(tmp_path: Path, **overrides) -> RestoreActivationRequest:
    values = {
        "source_backup_set": tmp_path / "backup",
        "staged_restore_path": tmp_path / "staging" / "candidate",
        "database_target": tmp_path / "live.db",
        "upload_target": tmp_path / "live-uploads",
        "export_target": tmp_path / "live-exports",
        "staging_parent": tmp_path / "staging",
        "safety_backup_parent": tmp_path / "safety",
        "journal_path": tmp_path / "journal.jsonl",
        "user_context": _ADMIN,
        "maintenance_confirmed": True,
        "confirmation_text": "RESTORE set-1",
        "backup_set_id": "set-1",
        "correlation_id": "test",
    }
    values.update(overrides)
    return RestoreActivationRequest(**values)


def test_missing_trusted_context_is_rejected(tmp_path):
    service = RestoreActivationService(engine=object())
    result = service.activate(_request(tmp_path, user_context=None))
    assert result.status == RESTORE_ACTIVATION_REJECTED
    assert result.error_code


def test_non_administrator_is_rejected(tmp_path, monkeypatch):
    service = RestoreActivationService(engine=object())
    analyst = UserContext(
        user_id="analyst", role=UserRole.ANALYST, session_id="session"
    )
    monkeypatch.setattr(
        module,
        "require_trusted_context",
        lambda _context, db=None: analyst,
    )
    result = service.activate(_request(tmp_path))
    assert result.status == RESTORE_ACTIVATION_REJECTED
    assert result.error_code == "RestoreActivationRejectedError"


def test_wrong_confirmation_is_rejected(tmp_path, monkeypatch):
    service = RestoreActivationService(engine=object())
    monkeypatch.setattr(
        module,
        "require_trusted_context",
        lambda _context, db=None: _ADMIN,
    )
    result = service.activate(_request(tmp_path, confirmation_text="RESTORE wrong"))
    assert result.status == RESTORE_ACTIVATION_REJECTED


def test_maintenance_confirmation_is_required(tmp_path, monkeypatch):
    service = RestoreActivationService(engine=object())
    monkeypatch.setattr(
        module,
        "require_trusted_context",
        lambda _context, db=None: _ADMIN,
    )
    result = service.activate(_request(tmp_path, maintenance_confirmed=False))
    assert result.status == RESTORE_ACTIVATION_REJECTED
    assert result.error_code == "RestoreActivationRejectedError"


def test_unverified_staging_is_rejected(tmp_path, monkeypatch):
    service = RestoreActivationService(engine=object())
    monkeypatch.setattr(
        module,
        "require_trusted_context",
        lambda _context, db=None: _ADMIN,
    )
    monkeypatch.setattr(
        BackupSetVerificationService,
        "verify",
        lambda self, _source: BackupSetVerificationResult(
            backup_set_id="set-1",
            status="backup_set_invalid",
            checks=[],
            warnings=[],
        ),
    )
    result = service.activate(_request(tmp_path))
    assert result.status == RESTORE_ACTIVATION_REJECTED


def _journal(tmp_path: Path, operation_id: str = "op") -> module._RecoveryJournal:
    return module._RecoveryJournal(tmp_path / "journal.jsonl", operation_id)


def test_journal_is_created_exclusively(tmp_path):
    path = tmp_path / "journal.jsonl"
    path.write_text("existing\n", encoding="utf-8")
    try:
        module._RecoveryJournal(path, "op")
    except RestoreJournalError:
        pass
    else:  # pragma: no cover - must reject
        raise AssertionError("existing journal path must be rejected")


def test_journal_records_operation_id(tmp_path):
    journal = _journal(tmp_path, "op-1")
    journal.record("activation_started", "activation", operation_id="op-1")
    journal.close()
    record = json.loads(
        (tmp_path / "journal.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    assert record["operation_id"] == "op-1"
    assert record["event"] == "activation_started"
    assert record["phase"] == "activation"


def test_physical_move_tracked_before_completion_record(tmp_path):
    src = tmp_path / "a"
    dst = tmp_path / "b"
    src.write_bytes(b"x")
    journal = _journal(tmp_path)
    state = module._RunState()
    completed: list[module._FileMove] = []
    # Fail the completion record after the physical rename.
    original = journal.record

    def failing(event, phase, **fields):
        if event == "rename_completed":
            raise OSError("journal full")
        return original(event, phase, **fields)

    journal.record = failing  # type: ignore[method-assign]
    try:
        module._journaled_rename(
            journal,
            state,
            "activation",
            "step",
            "kind",
            src,
            dst,
            completed,
            raise_on_journal_failure=True,
        )
    except module.RestoreActivationFailedError:
        pass
    else:  # pragma: no cover - must raise
        raise AssertionError("completion failure must trigger failure handling")
    finally:
        journal.close()
    # The physical move was tracked despite the journal failure.
    assert len(completed) == 1
    assert completed[0].src == src
    assert completed[0].dst == dst
    assert dst.read_bytes() == b"x"
    assert state.journal_degraded


def test_rename_failure_before_move_records_nothing(tmp_path):
    src = tmp_path / "a"
    dst = tmp_path / "b"
    src.write_bytes(b"x")
    journal = _journal(tmp_path)
    state = module._RunState()
    completed: list[module._FileMove] = []
    original = module.os.rename

    def failing(*args, **kwargs):
        raise OSError("rename failed")

    module.os.rename = failing  # type: ignore[assignment]
    try:
        try:
            module._journaled_rename(
                journal,
                state,
                "activation",
                "step",
                "kind",
                src,
                dst,
                completed,
                raise_on_journal_failure=True,
            )
        except OSError:
            pass
    finally:
        module.os.rename = original  # type: ignore[assignment]
        journal.close()
    assert completed == []
    assert src.exists()
    assert not dst.exists()


def test_db_set_move_relocates_sidecars_as_a_unit(tmp_path):
    live_db = tmp_path / "live.db"
    staged_db = tmp_path / "staged" / "database.sqlite3"
    staged_db.parent.mkdir()
    live_db.write_bytes(b"old-db")
    Path(str(live_db) + "-wal").write_bytes(b"old-wal")
    Path(str(live_db) + "-shm").write_bytes(b"old-shm")
    staged_db.write_bytes(b"new-db")
    rollback_dir = tmp_path / "rollback"
    rollback_dir.mkdir()
    journal = _journal(tmp_path)
    state = module._RunState()
    completed: list[module._FileMove] = []

    module.RestoreActivationService._activate_database(
        staged_db, live_db, rollback_dir, journal, state, "op", completed
    )
    journal.close()

    assert live_db.read_bytes() == b"new-db"
    rollback_db = rollback_dir / "database.sqlite3"
    assert rollback_db.read_bytes() == b"old-db"
    assert Path(str(rollback_db) + "-wal").read_bytes() == b"old-wal"
    assert Path(str(rollback_db) + "-shm").read_bytes() == b"old-shm"
    assert len(completed) == 4


def test_new_db_sidecars_are_rolled_back(tmp_path):
    live_db = tmp_path / "live.db"
    staged_db = tmp_path / "staged" / "database.sqlite3"
    staged_db.parent.mkdir()
    live_db.write_bytes(b"old-db")
    staged_db.write_bytes(b"new-db")
    Path(str(staged_db) + "-wal").write_bytes(b"new-wal")
    Path(str(staged_db) + "-shm").write_bytes(b"new-shm")
    rollback_dir = tmp_path / "rollback"
    rollback_dir.mkdir()
    journal = _journal(tmp_path)
    state = module._RunState()
    completed: list[module._FileMove] = []

    module.RestoreActivationService._activate_database(
        staged_db, live_db, rollback_dir, journal, state, "op", completed
    )
    module._reverse_moves(journal, state, completed)
    journal.close()

    assert not Path(str(live_db) + "-wal").exists()
    assert Path(str(staged_db) + "-wal").read_bytes() == b"new-wal"
    assert live_db.read_bytes() == b"old-db"


def test_inspect_recovery_states(tmp_path):
    journal_path = tmp_path / "journal.jsonl"
    rollback = tmp_path / "rollback"
    safety = tmp_path / "safety"

    assert inspect_recovery(journal_path, "op", rollback, safety).state == "no_journal"

    journal_path.write_text(
        json.dumps(
            {"event": "activation_started", "phase": "activation", "operation_id": "op"}
        )
        + "\n",
        encoding="utf-8",
    )
    assert (
        inspect_recovery(journal_path, "op", rollback, safety).state
        == "incomplete_activation"
    )

    journal_path.write_text(
        json.dumps(
            {"event": "rollback_started", "phase": "rollback", "operation_id": "op"}
        )
        + "\n",
        encoding="utf-8",
    )
    assert (
        inspect_recovery(journal_path, "op", rollback, safety).state
        == "incomplete_rollback"
    )

    journal_path.write_text(
        json.dumps(
            {"event": "rollback_failed", "phase": "rollback", "operation_id": "op"}
        )
        + "\n",
        encoding="utf-8",
    )
    inspection = inspect_recovery(journal_path, "op", rollback, safety)
    assert inspection.state == "rollback_failed"
    assert inspection.next_safe_step

    journal_path.write_text(
        json.dumps(
            {
                "event": "activation_completed",
                "phase": "activation",
                "operation_id": "op",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert inspect_recovery(journal_path, "op", rollback, safety).state == "completed"


def test_inspect_recovery_rejects_mixed_operations(tmp_path):
    journal_path = tmp_path / "journal.jsonl"
    rollback = tmp_path / "rollback"
    safety = tmp_path / "safety"
    journal_path.write_text(
        json.dumps(
            {
                "event": "activation_completed",
                "phase": "activation",
                "operation_id": "a",
            }
        )
        + "\n"
        + json.dumps(
            {"event": "activation_started", "phase": "activation", "operation_id": "b"}
        )
        + "\n",
        encoding="utf-8",
    )
    inspection = inspect_recovery(journal_path, "b", rollback, safety)
    assert inspection.state == "invalid_evidence"
    assert inspection.journal_status == "invalid"


def test_inspect_recovery_rejects_malformed_trailing_record(tmp_path):
    journal_path = tmp_path / "journal.jsonl"
    rollback = tmp_path / "rollback"
    safety = tmp_path / "safety"
    journal_path.write_text(
        json.dumps(
            {"event": "activation_started", "phase": "activation", "operation_id": "op"}
        )
        + "\n{not json\n",
        encoding="utf-8",
    )
    inspection = inspect_recovery(journal_path, "op", rollback, safety)
    assert inspection.state == "invalid_evidence"


def test_inspect_recovery_detects_unresolved_rename(tmp_path):
    journal_path = tmp_path / "journal.jsonl"
    rollback = tmp_path / "rollback"
    safety = tmp_path / "safety"
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.write_bytes(b"x")
    journal_path.write_text(
        json.dumps(
            {
                "event": "rename_started",
                "phase": "activation",
                "operation_id": "op",
                "step": "database_park",
                "src": str(src),
                "dst": str(dst),
            }
        )
        + "\n",
        encoding="utf-8",
    )
    inspection = inspect_recovery(journal_path, "op", rollback, safety)
    assert inspection.state == "incomplete_activation"
    assert inspection.unresolved_renames
    assert inspection.unresolved_renames[0]["outcome"] == "not_applied"
    assert inspection.filesystem_observations


def test_inspect_recovery_ambiguous_rename_requires_investigation(tmp_path):
    journal_path = tmp_path / "journal.jsonl"
    rollback = tmp_path / "rollback"
    safety = tmp_path / "safety"
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.write_bytes(b"x")
    dst.write_bytes(b"y")
    journal_path.write_text(
        json.dumps(
            {
                "event": "rename_started",
                "phase": "activation",
                "operation_id": "op",
                "step": "database_park",
                "src": str(src),
                "dst": str(dst),
            }
        )
        + "\n",
        encoding="utf-8",
    )
    inspection = inspect_recovery(journal_path, "op", rollback, safety)
    assert inspection.unresolved_renames[0]["outcome"] == "ambiguous"
    assert "investigate" in (inspection.next_safe_step or "").lower()


def test_inspect_recovery_is_read_only(tmp_path):
    journal_path = tmp_path / "journal.jsonl"
    rollback = tmp_path / "rollback"
    safety = tmp_path / "safety"
    content = (
        json.dumps(
            {"event": "activation_started", "phase": "activation", "operation_id": "op"}
        )
        + "\n"
    )
    journal_path.write_text(content, encoding="utf-8")
    before = journal_path.read_bytes()
    inspect_recovery(journal_path, "op", rollback, safety)
    assert journal_path.read_bytes() == before
    assert not rollback.exists()
