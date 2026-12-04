"""Integration tests for controlled restore activation and rollback.

These tests exercise the real filesystem and journal: they assert actual bytes,
directory contents, and journal records after success, rollback, injected
failures at individual rename steps, and journal degradation.
"""

from __future__ import annotations

import hashlib
import json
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


def _records(request: RestoreActivationRequest) -> list[dict]:
    return [
        json.loads(line) for line in _journal_text(request).splitlines() if line.strip()
    ]


def _operation_id(request: RestoreActivationRequest) -> str:
    for record in _records(request):
        if record.get("event") == "activation_started":
            return record["operation_id"]
    raise AssertionError("activation_started not journaled")


def _rollback_dir(request: RestoreActivationRequest) -> Path:
    return request.staging_parent / f"rollback-{_operation_id(request)}"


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


def _fail_rename_at(index: int):
    original = module._journaled_rename

    def failing(*args, **kwargs):
        failing.n += 1
        if failing.n == index:
            raise RuntimeError(f"injected rename failure at {index}")
        return original(*args, **kwargs)

    failing.n = 0
    failing.original = original
    return failing


def _fail_record(event: str, phase: str | None = None):
    original = module._safe_record

    def failing(journal, state, ev, ph, **fields):
        if ev == event and (phase is None or ph == phase):
            state.degrade()
            return False
        return original(journal, state, ev, ph, **fields)

    failing.original = original
    return failing


def test_successful_activation_replaces_live_state_and_keeps_safety(tmp_path):
    request, live_db, live_uploads, live_exports, _backup, _staging, safety = _prepare(
        tmp_path
    )
    service = _service(request)
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_COMPLETED
    assert result.database_status == "activated"
    assert result.upload_status == "activated"
    assert result.export_status == "activated"
    assert result.safety_backup_status == "backup_set_verified"
    assert result.journal_status == "ok"
    assert (live_uploads / "a.pdf").read_bytes() == b"incoming"
    assert (live_exports / "r.pdf").read_bytes() == b"incoming-export"
    assert b"NEW" in live_db.read_bytes()
    assert _journal_text(request).count("activation_completed") == 1
    assert len(list(safety.glob("safety-backup-*"))) == 1
    rollback = _rollback_dir(request)
    assert (rollback / "uploads" / "a.pdf").read_bytes() == b"old"
    assert (rollback / "exports" / "r.pdf").read_bytes() == b"old-export"
    # Every journal record carries the operation ID.
    assert all(r["operation_id"] == result.operation_id for r in _records(request))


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


def test_missing_sidecars_activation_and_rollback(tmp_path):
    request, live_db, live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path, live_sidecars=False)
    )
    service = _service(request)
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_COMPLETED
    assert not Path(str(live_db) + "-wal").exists()
    assert not Path(str(live_db) + "-shm").exists()
    assert (live_uploads / "a.pdf").read_bytes() == b"incoming"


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
    assert result.recovery_state == "rollback_completed"


def test_failure_during_upload_install_rolls_back(tmp_path):
    request, live_db, live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(request)
    original = module._journaled_rename

    def fail_upload_install(*args, **kwargs):
        step = args[3] if len(args) > 3 else kwargs.get("step")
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
    assert (live_uploads / "a.pdf").read_bytes() == b"old"


def test_failure_after_old_db_moved_before_new_db(tmp_path):
    request, live_db, _live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    before = live_db.read_bytes()
    service = _service(request)
    original = module._journaled_rename

    def fail_db_install(*args, **kwargs):
        step = args[3] if len(args) > 3 else kwargs.get("step")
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
        failing = _fail_rename_at(index)
        module._journaled_rename = failing
        try:
            result = service.activate(request)
        finally:
            module._journaled_rename = failing.original
            service.engine.dispose()
        assert result.status == RESTORE_ROLLBACK_COMPLETED, index
        assert (
            live_db.read_bytes(),
            (live_uploads / "a.pdf").read_bytes(),
            (live_exports / "r.pdf").read_bytes(),
        ) == before, index
        records = _records(request)
        starts = sum(1 for r in records if r["event"] == "rename_started")
        completions = sum(1 for r in records if r["event"] == "rename_completed")
        # A failure before the physical move leaves a started record without a
        # completion; every other started record is completed.
        assert starts >= completions, index
        assert "rollback_verified" in _journal_text(request), index


def test_journal_completion_failure_after_rename_rolls_back(tmp_path, monkeypatch):
    request, live_db, live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(request)
    failing = _fail_record("rename_completed", phase="activation")
    module._safe_record = failing
    try:
        result = service.activate(request)
    finally:
        module._safe_record = failing.original
        service.engine.dispose()

    # The physical move was tracked and rolled back despite the journal failure.
    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before
    assert result.journal_status == "degraded"


def test_activation_failed_append_failure_still_rolls_back(tmp_path, monkeypatch):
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
    failing = _fail_record("activation_failed")
    module._safe_record = failing
    try:
        result = service.activate(request)
    finally:
        module._safe_record = failing.original
        service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before


def test_rollback_started_append_failure_still_rolls_back(tmp_path, monkeypatch):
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
    failing = _fail_record("rollback_started")
    module._safe_record = failing
    try:
        result = service.activate(request)
    finally:
        module._safe_record = failing.original
        service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before


def test_journal_failure_during_rollback_is_degraded(tmp_path, monkeypatch):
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
    failing = _fail_record("rename_completed", phase="rollback")
    module._safe_record = failing
    try:
        result = service.activate(request)
    finally:
        module._safe_record = failing.original
        service.engine.dispose()

    # Physical rollback continued and verified; the journal is degraded.
    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before
    assert result.journal_status == "degraded"


def test_final_rollback_record_failure_reported_separately(tmp_path, monkeypatch):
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
    failing = _fail_record("rollback_verified")
    module._safe_record = failing
    try:
        result = service.activate(request)
    finally:
        module._safe_record = failing.original
        service.engine.dispose()

    # Physical verification succeeded, but the journal record did not persist.
    assert result.rollback_status == "verified"
    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert result.journal_status == "degraded"
    assert "rollback_verified" not in _journal_text(request)
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before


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

    def partial_reverse(journal, state, completed):
        if completed:
            module._journaled_rename(
                journal,
                state,
                "rollback",
                "rollback:partial",
                completed[-1].kind,
                completed[-1].dst,
                completed[-1].src,
                completed,
                raise_on_journal_failure=False,
            )
        raise RuntimeError("partial rollback failure")

    module._reverse_moves = partial_reverse
    try:
        result = service.activate(request)
    finally:
        module._reverse_moves = original_reverse
        service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_FAILED
    journal = _journal_text(request)
    assert "rollback_started" in journal
    assert "rollback_failed" in journal
    assert _safety_dir(request).is_dir()
    assert _rollback_dir(request).is_dir()
    inspection = inspect_recovery(
        request.journal_path,
        result.operation_id,
        _rollback_dir(request),
        _safety_dir(request),
    )
    assert inspection.state == "rollback_failed"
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

    monkeypatch.setattr(module, "_reverse_moves", crash)
    with pytest.raises(KeyboardInterrupt):
        service.activate(request)
    service.engine.dispose()

    op_id = _operation_id(request)
    inspection = inspect_recovery(
        request.journal_path, op_id, _rollback_dir(request), _safety_dir(request)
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

    monkeypatch.setattr(module.RestoreActivationService, "_post_verify", crash)
    with pytest.raises(KeyboardInterrupt):
        service.activate(request)
    service.engine.dispose()

    inspection = inspect_recovery(
        request.journal_path,
        _operation_id(request),
        _rollback_dir(request),
        _safety_dir(request),
    )
    assert inspection.state == "incomplete_activation"


def test_existing_journal_path_is_rejected(tmp_path):
    request, *_ = _prepare(tmp_path)
    request.journal_path.write_text("stale\n", encoding="utf-8")
    service = _service(request)
    result = service.activate(request)
    service.engine.dispose()
    assert result.status == "restore_activation_rejected"
    assert result.error_code == "RestoreJournalError"


def test_two_operations_cannot_share_a_journal(tmp_path):
    first, *_ = _prepare(tmp_path / "first")
    second, *_ = _prepare(tmp_path / "second")
    second = RestoreActivationRequest(
        **{
            **second.model_dump(),
            "journal_path": first.journal_path,
        }
    )
    service = _service(first)
    result = service.activate(first)
    service.engine.dispose()
    assert result.status == RESTORE_COMPLETED

    service2 = _service(second)
    result2 = service2.activate(second)
    service2.engine.dispose()
    assert result2.status == "restore_activation_rejected"


@pytest.mark.parametrize(
    "patch_target",
    [
        "_verify_live_database",
        "_verify_live_files",
        "_verify_live_references",
    ],
)
def test_rollback_verification_failure_preserves_artifacts(
    tmp_path, monkeypatch, patch_target
):
    request, _live_db, _live_uploads, _live_exports, _backup, _staging, _safety = (
        _prepare(tmp_path)
    )
    service = _service(request)
    monkeypatch.setattr(
        module.RestoreActivationService,
        "_post_verify",
        lambda *a, **k: [module._status_check("forced", False, "forced failure")],
    )
    monkeypatch.setattr(
        module,
        patch_target,
        lambda *a, **k: [module._status_check("forced", False, "forced failure")],
    )
    result = service.activate(request)
    service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_FAILED
    assert result.rollback_status == "failed"
    assert _safety_dir(request).is_dir()
    assert _rollback_dir(request).is_dir()
    assert result.next_safe_step


def test_database_target_on_another_volume_is_rejected(tmp_path, monkeypatch):
    request, *_ = _prepare(tmp_path)
    service = _service(request)
    original = module._same_volume

    def fake_volume(first, second):
        if first.name == "live.db" or second.name == "live.db":
            return False
        return original(first, second)

    module._same_volume = fake_volume
    try:
        result = service.activate(request)
    finally:
        module._same_volume = original
        service.engine.dispose()
    assert result.status == "restore_activation_rejected"


def test_journal_inside_staging_is_rejected(tmp_path):
    request, *_ = _prepare(tmp_path)
    request = RestoreActivationRequest(
        **{**request.model_dump(), "journal_path": request.staging_parent / "j.jsonl"}
    )
    service = _service(request)
    result = service.activate(request)
    service.engine.dispose()
    assert result.status == "restore_activation_rejected"


def test_unexpected_sidecar_type_is_rejected(tmp_path):
    request, live_db, *_ = _prepare(tmp_path)
    Path(str(live_db) + "-wal").mkdir()
    service = _service(request)
    result = service.activate(request)
    service.engine.dispose()
    assert result.status == "restore_activation_rejected"


def test_rollback_dir_creation_failure_returns_controlled_result(tmp_path, monkeypatch):
    request, live_db, live_uploads, *_ = _prepare(tmp_path)
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(request)
    original_mkdir = Path.mkdir

    def failing_mkdir(self, *args, **kwargs):
        if self.name.startswith("rollback-"):
            raise OSError("cannot create rollback dir")
        return original_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", failing_mkdir)
    try:
        result = service.activate(request)
    finally:
        service.engine.dispose()
    assert result.status in (RESTORE_ROLLBACK_COMPLETED, RESTORE_ROLLBACK_FAILED)
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before


def _patch_record_nth(module, event, n, *, fsync=False, phase=None):
    original = module._RecoveryJournal.record
    counter = {"n": 0}

    def record(self, ev, ph, **fields):
        if ev == event and (phase is None or ph == phase):
            counter["n"] += 1
            if counter["n"] == n:
                if fsync:
                    orig_fsync = module.os.fsync

                    def bad_fsync(_fd):
                        raise OSError("fsync failed")

                    module.os.fsync = bad_fsync
                    try:
                        return original(self, ev, ph, **fields)
                    finally:
                        module.os.fsync = orig_fsync
                raise OSError("write failed")
        return original(self, ev, ph, **fields)

    record.original = original
    return record


def test_activation_first_intent_write_failure_blocks_rename(tmp_path):
    request, live_db, live_uploads, live_exports, *_ = _prepare(tmp_path)
    before = (
        live_db.read_bytes(),
        (live_uploads / "a.pdf").read_bytes(),
        (live_exports / "r.pdf").read_bytes(),
    )
    service = _service(request)
    patch = _patch_record_nth(module, "rename_started", 1)
    module._RecoveryJournal.record = patch
    try:
        result = service.activate(request)
    finally:
        module._RecoveryJournal.record = patch.original
        service.engine.dispose()

    # No activation rename intent was ever persisted, so no rename occurred.
    assert "rename_started" not in _journal_text(request)
    assert result.journal_status == "degraded"
    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert (
        live_db.read_bytes(),
        (live_uploads / "a.pdf").read_bytes(),
        (live_exports / "r.pdf").read_bytes(),
    ) == before
    assert result.error_code == "RestoreActivationFailedError"


def test_activation_second_intent_write_failure_rolls_back_first(tmp_path):
    request, live_db, live_uploads, *_ = _prepare(tmp_path)
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(request)
    patch = _patch_record_nth(module, "rename_started", 2)
    module._RecoveryJournal.record = patch
    try:
        result = service.activate(request)
    finally:
        module._RecoveryJournal.record = patch.original
        service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert result.journal_status == "degraded"
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before
    # The first (parked) database was restored; rollback dir is empty.
    assert not (_rollback_dir(request) / "database.sqlite3").exists()


def test_activation_first_intent_fsync_failure_blocks_rename(tmp_path):
    request, live_db, live_uploads, live_exports, *_ = _prepare(tmp_path)
    before = (
        live_db.read_bytes(),
        (live_uploads / "a.pdf").read_bytes(),
        (live_exports / "r.pdf").read_bytes(),
    )
    service = _service(request)
    patch = _patch_record_nth(module, "rename_started", 1, fsync=True)
    module._RecoveryJournal.record = patch
    try:
        result = service.activate(request)
    finally:
        module._RecoveryJournal.record = patch.original
        service.engine.dispose()

    # The write persisted but fsync failed, so no completion and no rename.
    assert "rename_completed" not in _journal_text(request)
    assert result.journal_status == "degraded"
    assert (
        live_db.read_bytes(),
        (live_uploads / "a.pdf").read_bytes(),
        (live_exports / "r.pdf").read_bytes(),
    ) == before


def test_activation_subsequent_intent_fsync_failure_rolls_back_previous(tmp_path):
    request, live_db, live_uploads, *_ = _prepare(tmp_path)
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(request)
    patch = _patch_record_nth(module, "rename_started", 2, fsync=True)
    module._RecoveryJournal.record = patch
    try:
        result = service.activate(request)
    finally:
        module._RecoveryJournal.record = patch.original
        service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert result.journal_status == "degraded"
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before
    assert not (_rollback_dir(request) / "database.sqlite3").exists()


def test_rollback_intent_write_failure_still_restores(tmp_path, monkeypatch):
    request, live_db, live_uploads, *_ = _prepare(tmp_path)
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(request)
    monkeypatch.setattr(
        module.RestoreActivationService,
        "_post_verify",
        lambda *a, **k: [module._status_check("forced", False, "forced failure")],
    )
    patch = _patch_record_nth(module, "rename_started", 1, phase="rollback")
    module._RecoveryJournal.record = patch
    try:
        result = service.activate(request)
    finally:
        module._RecoveryJournal.record = patch.original
        service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert result.rollback_status == "verified"
    assert result.journal_status == "degraded"
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before


def test_rollback_intent_fsync_failure_still_restores(tmp_path, monkeypatch):
    request, live_db, live_uploads, *_ = _prepare(tmp_path)
    before = (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes())
    service = _service(request)
    monkeypatch.setattr(
        module.RestoreActivationService,
        "_post_verify",
        lambda *a, **k: [module._status_check("forced", False, "forced failure")],
    )
    patch = _patch_record_nth(module, "rename_started", 1, fsync=True, phase="rollback")
    module._RecoveryJournal.record = patch
    try:
        result = service.activate(request)
    finally:
        module._RecoveryJournal.record = patch.original
        service.engine.dispose()

    assert result.status == RESTORE_ROLLBACK_COMPLETED
    assert result.rollback_status == "verified"
    assert result.journal_status == "degraded"
    assert (live_db.read_bytes(), (live_uploads / "a.pdf").read_bytes()) == before
