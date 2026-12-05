# TASK 6.4.3 Stage 4.2 Hardening Full Sources — PART_2_TESTS

Date: 2026-11-27  
Repository: `C:\projects\backup\1511\AI-ISO27001`

This file contains the complete tests contents for the Stage 4.2 hardening pass. No abbreviations, ellipses, or partial fragments are used.

## Tests 1: `tests/unit/test_restore_activation_service.py`

```text
"""Focused tests for Stage 4.2 activation authorization and preflight."""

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


def test_wrong_backup_set_id_is_rejected(tmp_path, monkeypatch):
    service = RestoreActivationService(engine=object())
    monkeypatch.setattr(
        module,
        "require_trusted_context",
        lambda _context, db=None: _ADMIN,
    )
    result = service.activate(
        _request(tmp_path, confirmation_text="RESTORE other", backup_set_id="other")
    )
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


def _journal(tmp_path: Path) -> module._RecoveryJournal:
    return module._RecoveryJournal(tmp_path / "journal.jsonl")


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
    completed: list[module._FileMove] = []

    module.RestoreActivationService._activate_database(
        staged_db, live_db, rollback_dir, journal, "op", completed
    )
    journal.close()

    assert live_db.read_bytes() == b"new-db"
    rollback_db = rollback_dir / "database.sqlite3"
    assert rollback_db.read_bytes() == b"old-db"
    assert Path(str(rollback_db) + "-wal").read_bytes() == b"old-wal"
    assert Path(str(rollback_db) + "-shm").read_bytes() == b"old-shm"
    assert len(completed) == 4
    records = [
        json.loads(line)
        for line in (tmp_path / "journal.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert sum(1 for r in records if r["event"] == "rename_completed") == 4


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
    completed: list[module._FileMove] = []

    module.RestoreActivationService._activate_database(
        staged_db, live_db, rollback_dir, journal, "op", completed
    )
    assert Path(str(live_db) + "-wal").read_bytes() == b"new-wal"
    module._reverse_moves(journal, completed)
    journal.close()

    # The new sidecars are moved back out of live and the staged set is restored.
    assert not Path(str(live_db) + "-wal").exists()
    assert Path(str(staged_db) + "-wal").read_bytes() == b"new-wal"
    assert live_db.read_bytes() == b"old-db"


def test_reverse_restores_original_bytes(tmp_path):
    live_db = tmp_path / "live.db"
    staged_db = tmp_path / "staged" / "database.sqlite3"
    staged_db.parent.mkdir()
    live_db.write_bytes(b"old-db")
    staged_db.write_bytes(b"new-db")
    rollback_dir = tmp_path / "rollback"
    rollback_dir.mkdir()
    journal = _journal(tmp_path)
    completed: list[module._FileMove] = []
    module.RestoreActivationService._activate_database(
        staged_db, live_db, rollback_dir, journal, "op", completed
    )
    module._reverse_moves(journal, completed)
    journal.close()
    assert live_db.read_bytes() == b"old-db"
    assert staged_db.read_bytes() == b"new-db"


def test_journal_records_rename_before_and_after(tmp_path):
    src = tmp_path / "a"
    dst = tmp_path / "b"
    src.write_bytes(b"x")
    journal = _journal(tmp_path)
    journal.record("activation_started", "activation", operation_id="op")
    module._journaled_rename(journal, "activation", "step", "kind", src, dst)
    journal.close()
    records = [
        json.loads(line)
        for line in (tmp_path / "journal.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    events = [r["event"] for r in records]
    assert events == ["activation_started", "rename_started", "rename_completed"]
    assert records[1]["phase"] == "activation"
    assert records[1]["step"] == "step"


def test_inspect_recovery_states(tmp_path):
    journal_path = tmp_path / "journal.jsonl"
    rollback = tmp_path / "rollback"
    safety = tmp_path / "safety"

    assert inspect_recovery(journal_path, rollback, safety).state == "no_journal"

    journal_path.write_text(
        json.dumps({"event": "activation_started", "phase": "activation"}) + "\n",
        encoding="utf-8",
    )
    assert (
        inspect_recovery(journal_path, rollback, safety).state
        == "incomplete_activation"
    )

    journal_path.write_text(
        json.dumps({"event": "rollback_started", "phase": "rollback"}) + "\n",
        encoding="utf-8",
    )
    assert (
        inspect_recovery(journal_path, rollback, safety).state == "incomplete_rollback"
    )

    journal_path.write_text(
        json.dumps({"event": "rollback_failed", "phase": "rollback"}) + "\n",
        encoding="utf-8",
    )
    inspection = inspect_recovery(journal_path, rollback, safety)
    assert inspection.state == "rollback_failed"
    assert inspection.next_safe_step

    journal_path.write_text(
        json.dumps({"event": "activation_completed", "phase": "activation"}) + "\n",
        encoding="utf-8",
    )
    assert inspect_recovery(journal_path, rollback, safety).state == "completed"


def test_inspect_recovery_counts_renames(tmp_path):
    journal_path = tmp_path / "journal.jsonl"
    rollback = tmp_path / "rollback"
    safety = tmp_path / "safety"
    lines = [
        {"event": "rename_completed", "phase": "activation"},
        {"event": "rename_completed", "phase": "activation"},
        {"event": "rename_started", "phase": "activation"},
    ]
    journal_path.write_text(
        "\n".join(json.dumps(line) for line in lines) + "\n", encoding="utf-8"
    )
    inspection = inspect_recovery(journal_path, rollback, safety)
    assert inspection.completed_renames == 2
    assert inspection.state == "incomplete_activation"
```

## Tests 2: `tests/integration/test_restore_activation_service.py`

```text
"""Integration tests for controlled restore activation and rollback.

These tests exercise the real filesystem: they assert the actual bytes and
directory contents after success, after rollback, and after injected failures at
individual rename steps.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from iso_assistant.constants import UserRole
from iso_assistant.db import models  # noqa: F401
from iso_assistant.db.connection import Base
from iso_assistant.db.models import Document, Project
from iso_assistant.domain_config import UserContext
from iso_assistant.services import restore_activation_service as module
from iso_assistant.services.backup_set_service import BackupSetService
from iso_assistant.services.restore_activation_service import (
    RESTORE_COMPLETED,
    RESTORE_ROLLBACK_COMPLETED,
    RESTORE_ROLLBACK_FAILED,
    RESTORE_SAFETY_BACKUP_FAILED,
    RestoreActivationRequest,
    RestoreActivationService,
    inspect_recovery,
)
from iso_assistant.services.restore_staging_service import (
    RestoreRequest,
    RestoreStagingService,
)

_ADMIN = UserContext(user_id="admin", role=UserRole.ADMINISTRATOR, session_id="session")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _seed(path: Path, name: str, upload: Path, export: Path) -> None:
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        project = Project(name=name, organization_name=name)
        db.add(project)
        db.flush()
        db.add(
            Document(
                project_id=project.id,
                filename="a.pdf",
                stored_path=str(upload),
                file_type="PDF",
                file_extension=".pdf",
                file_hash=_sha(upload),
                file_size_bytes=upload.stat().st_size,
            )
        )
        db.commit()
    engine.dispose()


def _prepare(tmp_path: Path, live_sidecars: bool = False):
    live_db = tmp_path / "live.db"
    live_uploads = tmp_path / "live-uploads"
    live_exports = tmp_path / "live-exports"
    incoming_uploads = tmp_path / "incoming-uploads"
    incoming_exports = tmp_path / "incoming-exports"
    staging = tmp_path / "staging"
    safety = tmp_path / "safety"
    for directory in (
        live_uploads,
        live_exports,
        incoming_uploads,
        incoming_exports,
        staging,
        safety,
    ):
        directory.mkdir(parents=True, exist_ok=True)
    (live_uploads / "a.pdf").write_bytes(b"old")
    (live_exports / "r.pdf").write_bytes(b"old-export")
    (incoming_uploads / "a.pdf").write_bytes(b"incoming")
    (incoming_exports / "r.pdf").write_bytes(b"incoming-export")
    _seed(live_db, "OLD", live_uploads / "a.pdf", live_exports / "r.pdf")
    if live_sidecars:
        Path(str(live_db) + "-wal").write_bytes(b"old-wal")
        Path(str(live_db) + "-shm").write_bytes(b"old-shm")
    incoming_db = tmp_path / "incoming.db"
    _seed(incoming_db, "NEW", incoming_uploads / "a.pdf", incoming_exports / "r.pdf")
    incoming_engine = create_engine(f"sqlite:///{incoming_db}")
    backup = tmp_path / "incoming-backup"
    BackupSetService().create(
        engine=incoming_engine,
        destination=backup,
        offline_confirmed=True,
        upload_dir=incoming_uploads,
        export_dir=incoming_exports,
    )
    incoming_engine.dispose()
    staged = RestoreStagingService().stage(
        RestoreRequest(
            source_backup_set=backup,
            database_target=live_db,
            upload_target=live_uploads,
            export_target=live_exports,
            staging_parent=staging,
            operator_confirmed=True,
        )
    )
    assert staged.staging_path is not None
    request = RestoreActivationRequest(
        source_backup_set=backup,
        staged_restore_path=Path(staged.staging_path),
        database_target=live_db,
        upload_target=live_uploads,
        export_target=live_exports,
        staging_parent=staging,
        safety_backup_parent=safety,
        journal_path=tmp_path / "journal.jsonl",
        user_context=_ADMIN,
        maintenance_confirmed=True,
        confirmation_text=f"RESTORE {staged.backup_set_id}",
        backup_set_id=staged.backup_set_id,
        correlation_id="integration",
    )
    return request, live_db, live_uploads, live_exports, backup, staging, safety


def _service(request: RestoreActivationRequest):
    service = RestoreActivationService(
        engine=create_engine(f"sqlite:///{request.database_target}"),
        backup_service=BackupSetService(),
    )
    service._authorize = lambda _request: _ADMIN
    return service


def _journal_text(request: RestoreActivationRequest) -> str:
    return request.journal_path.read_text(encoding="utf-8")


def _rollback_dir(request: RestoreActivationRequest) -> Path:
    return request.staging_parent / f"rollback-{_operation_id(request)}"


def _operation_id(request: RestoreActivationRequest) -> str:
    for line in _journal_text(request).splitlines():
        if '"event":"activation_started"' in line:
            import json

            return json.loads(line)["operation_id"]
    raise AssertionError("activation_started not journaled")


def _safety_dir(request: RestoreActivationRequest) -> Path:
    return request.safety_backup_parent / (
        f"safety-backup-{request.backup_set_id}-{_operation_id(request)}"
    )


def _count_renames(tmp_path: Path) -> int:
    request, *_ = _prepare(tmp_path)
    service = _service(request)
    original = module._journaled_rename
    counter = {"n": 0}

    def counting(*args, **kwargs):
        counter["n"] += 1
        return original(*args, **kwargs)

    module._journaled_rename = counting
    try:
        result = service.activate(request)
    finally:
        module._journaled_rename = original
        service.engine.dispose()
    assert result.status == RESTORE_COMPLETED
    return counter["n"]


def _fail_at(module_target, index: int):
    original = module_target

    def failing(*args, **kwargs):
        failing.n += 1
        if failing.n == index:
            raise RuntimeError(f"injected rename failure at {index}")
        return original(*args, **kwargs)

    failing.n = 0
    return failing


def test_successful_activation_replaces_live_state_and_keeps_safety(tmp_path):
    request, live_db, live_uploads, live_exports, backup, _staging, safety = _prepare(
        tmp_path
    )
    service = _service(request)
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_COMPLETED
    assert result.database_status == "activated"
    assert result.upload_status == "activated"
    assert result.export_status == "activated"
    assert result.safety_backup_set_id
    assert result.safety_backup_status == "backup_set_verified"
    assert result.recovery_state == "not_applicable"
    assert (live_uploads / "a.pdf").read_bytes() == b"incoming"
    assert (live_exports / "r.pdf").read_bytes() == b"incoming-export"
    assert b"NEW" in live_db.read_bytes()
    assert _journal_text(request).count("activation_completed") == 1
    assert "safety_backup_verified" in _journal_text(request)
    assert len(list(safety.glob("safety-backup-*"))) == 1
    assert backup.is_dir()
    # The rollback directory preserves the previous live state after success.
    rollback = _rollback_dir(request)
    assert (rollback / "database.sqlite3").read_bytes() != live_db.read_bytes()
    assert (rollback / "uploads" / "a.pdf").read_bytes() == b"old"
    assert (rollback / "exports" / "r.pdf").read_bytes() == b"old-export"


def test_safety_backup_failure_leaves_live_untouched(tmp_path, monkeypatch):
    request, live_db, live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(request)

    def fail_backup(**_kwargs):
        raise RuntimeError("safety failed")

    monkeypatch.setattr(service.backup_service, "create", fail_backup)
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_SAFETY_BACKUP_FAILED
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before
    assert "safety_backup_failed" in _journal_text(request)


def test_missing_sidecars_activation_and_rollback(tmp_path):
    request, live_db, live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path, live_sidecars=False)
    )
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(request)
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_COMPLETED
    # No sidecars were staged, so none may appear on the live database.
    assert not Path(str(live_db) + "-wal").exists()
    assert not Path(str(live_db) + "-shm").exists()
    assert (live_uploads / "a.pdf").read_bytes() == b"incoming"
    assert before[1] == b"old"


def test_post_activation_failure_rolls_back(tmp_path, monkeypatch):
    request, live_db, live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(request)
    monkeypatch.setattr(
        module.RestoreActivationService,
        "_post_verify",
        lambda *a, **k: [module._status_check("forced", False, "forced failure")],
    )
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert result.rollback_status == "verified"
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before
    assert "rollback_verified" in _journal_text(request)
    assert result.recovery_state == "rollback_completed"


def test_failure_during_upload_install_rolls_back(tmp_path):
    request, live_db, live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(request)
    original = module._journaled_rename

    def fail_upload_install(*args, **kwargs):
        step = args[2] if len(args) > 2 else kwargs.get("step")
        if step == "upload_install":
            raise RuntimeError("upload install failed")
        return original(*args, **kwargs)

    module._journaled_rename = fail_upload_install
    try:
        result = service.activate(request)
    finally:
        module._journaled_rename = original
        service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before
    # The old upload directory was parked and must be restored.
    assert (live_uploads / "a.pdf").read_bytes() == b"old"


def test_failure_after_old_db_moved_before_new_db(tmp_path):
    request, live_db, _live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    before = live_db.read_bytes()
    service = _service(request)
    original = module._journaled_rename

    def fail_db_install(*args, **kwargs):
        step = args[2] if len(args) > 2 else kwargs.get("step")
        if step == "database_install":
            raise RuntimeError("db install failed")
        return original(*args, **kwargs)

    module._journaled_rename = fail_db_install
    try:
        result = service.activate(request)
    finally:
        module._journaled_rename = original
        service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert live_db.read_bytes() == before
    # The parked old database must have been restored, not left in rollback.
    assert not (_rollback_dir(request) / "database.sqlite3").exists()


def test_error_on_each_individual_rename(tmp_path):
    total = _count_renames(tmp_path / "count")
    assert total >= 6
    for index in range(1, total + 1):
        case = tmp_path / f"case-{index}"
        case.mkdir()
        request, live_db, live_uploads, live_exports, _b, _s, _sf = _prepare(case)
        before = (
            live_db.read_bytes(),
            (live_uploads / "a.pdf").read_bytes(),
            (live_exports / "r.pdf").read_bytes(),
        )
        service = _service(request)
        module._journaled_rename = _fail_at(module._journaled_rename, index)
        try:
            result = service.activate(request)
        finally:
            service.engine.dispose()
        assert result.status == RESTORE_ROLLBACK_COMPLETED, index
        assert (
            live_db.read_bytes(),
            (live_uploads / "a.pdf").read_bytes(),
            (live_exports / "r.pdf").read_bytes(),
        ) == before, index
        journal = _journal_text(request)
        assert "rollback_verified" in journal, index
        # Every started rename must have a matching completion or failure record.
        assert journal.count("rename_started") == journal.count(
            "rename_completed"
        ) + journal.count("rename_failed"), index


def test_rollback_failure_preserves_artifacts(tmp_path, monkeypatch):
    request, _live_db, _live_uploads, _live_exports, _backup, _staging, safety = (
        _prepare(tmp_path)
    )
    service = _service(request)
    monkeypatch.setattr(
        module.RestoreActivationService,
        "_post_verify",
        lambda *a, **k: [module._status_check("forced", False, "forced failure")],
    )
    monkeypatch.setattr(
        module.RestoreActivationService, "_rollback", lambda *a, **k: "failed"
    )
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_FAILED
    assert result.rollback_status == "failed"
    assert len(list(safety.glob("safety-backup-*"))) == 1
    assert request.journal_path.is_file()
    assert "activation_failed" in _journal_text(request)
    # The rollback directory and safety Backup Set are preserved.
    assert _rollback_dir(request).is_dir()
    assert _safety_dir(request).is_dir()
    assert result.next_safe_step


def test_partial_rollback_preserves_artifacts_and_reports(tmp_path, monkeypatch):
    request, live_db, live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(request)
    monkeypatch.setattr(
        module.RestoreActivationService,
        "_post_verify",
        lambda *a, **k: [module._status_check("forced", False, "forced failure")],
    )
    original_reverse = module._reverse_moves

    def partial_reverse(journal, completed):
        # Reverse only the first move, then fail.
        if completed:
            module._journaled_rename(
                journal,
                "rollback",
                "rollback:partial",
                completed[-1].kind,
                completed[-1].dst,
                completed[-1].src,
            )
        raise RuntimeError("partial rollback failure")

    module._reverse_moves = partial_reverse
    try:
        result = service.activate(request)
    finally:
        module._reverse_moves = original_reverse
        service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_FAILED
    assert result.rollback_status == "failed"
    journal = _journal_text(request)
    assert "rollback_started" in journal
    assert "rollback_failed" in journal
    # Artifacts are preserved: safety Backup Set and rollback directory remain.
    assert _safety_dir(request).is_dir()
    assert _rollback_dir(request).is_dir()
    inspection = inspect_recovery(
        request.journal_path, _rollback_dir(request), _safety_dir(request)
    )
    assert inspection.state == "rollback_failed"
    assert inspection.next_safe_step
    # The live state is not silently empty: the old database is still parked.
    assert (
        before[0] != live_db.read_bytes()
        or before[1] != (live_uploads / "a.pdf").read_bytes()
    )


def test_recovery_inspection_after_simulated_crash(tmp_path, monkeypatch):
    request, _live_db, _live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    service = _service(request)
    monkeypatch.setattr(
        module.RestoreActivationService,
        "_post_verify",
        lambda *a, **k: [module._status_check("forced", False, "forced failure")],
    )

    def crash(*_a, **_k):
        raise KeyboardInterrupt("simulated process death")

    # The real _rollback journals rollback_started, then the injected crash
    # aborts the reverse moves, leaving an incomplete rollback.
    monkeypatch.setattr(module, "_reverse_moves", crash)
    with pytest.raises(KeyboardInterrupt):
        service.activate(request)
    service.engine.dispose()

    inspection = inspect_recovery(
        request.journal_path, _rollback_dir(request), _safety_dir(request)
    )
    assert inspection.state == "incomplete_rollback"
    assert inspection.rollback_dir_exists
    assert inspection.safety_backup_exists
    assert inspection.next_safe_step


def test_crash_during_activation_is_incomplete_activation(tmp_path, monkeypatch):
    request, _live_db, _live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    service = _service(request)

    def crash(*_a, **_k):
        raise KeyboardInterrupt("simulated process death")

    # Fail before any rollback begins by crashing inside post-verify.
    monkeypatch.setattr(module.RestoreActivationService, "_post_verify", crash)
    with pytest.raises(KeyboardInterrupt):
        service.activate(request)
    service.engine.dispose()

    inspection = inspect_recovery(
        request.journal_path, _rollback_dir(request), _safety_dir(request)
    )
    assert inspection.state == "incomplete_activation"
    assert inspection.next_safe_step
```
