"""Integration tests for Backup & Restore operational readiness (Stage 5.3).

Covers the scheduler, retention deletion safety, isolated Restore Drills, audit
durability across a database replacement, restart with an unfinished operation,
and concurrency. All tests use temporary databases and directories only.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from iso_assistant.config import settings
from iso_assistant.constants import UserRole
from iso_assistant.db import models  # noqa: F401
from iso_assistant.db.connection import Base
from iso_assistant.db.models import Document, Project
from iso_assistant.domain_config import UserContext
from iso_assistant.services import backup_operations_service as ops
from iso_assistant.services import backup_restore_app_service as app
from iso_assistant.services.restore_activation_service import RestoreActivationService

_ADMIN = UserContext(user_id="admin", role=UserRole.ADMINISTRATOR, session_id="s")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _seed(path: Path, upload: Path, export: Path) -> None:
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        project = Project(name="P", organization_name="P")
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


def _prepare(tmp_path: Path):
    live_db = tmp_path / "live.db"
    uploads = tmp_path / "uploads"
    exports = tmp_path / "exports"
    uploads.mkdir(parents=True)
    exports.mkdir(parents=True)
    (uploads / "a.pdf").write_bytes(b"content-a")
    (exports / "r.pdf").write_bytes(b"export-r")
    _seed(live_db, uploads / "a.pdf", exports / "r.pdf")
    return live_db, uploads, exports


def _configure(tmp_path: Path, monkeypatch, **overrides):
    monkeypatch.setattr(settings, "backup_root", tmp_path / "backups")
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "export_dir", tmp_path / "exports")
    monkeypatch.setattr(settings, "backup_operations_dir", tmp_path / "ops")
    monkeypatch.setattr(settings, "restore_drill_root", tmp_path / "drills")
    defaults = {
        "backup_scheduler_enabled": True,
        "backup_scheduler_admin_enabled": True,
        "backup_schedule": "daily",
        "backup_schedule_time": "00:00",
        "backup_schedule_weekday": 0,
        "backup_timezone": "UTC",
        "backup_retention_enabled": False,
        "backup_retention_min_count": 1,
        "backup_retention_max_age_days": None,
        "backup_retention_max_storage_bytes": None,
        "restore_drill_enabled": False,
        "operational_notification_enabled": True,
        "operational_notification_dedup_seconds": 3600,
    }
    defaults.update(overrides)
    for key, value in defaults.items():
        monkeypatch.setattr(settings, key, value)


def _make_backup(tmp_path: Path, name: str) -> Path:
    live_db, uploads, exports = _prepare(tmp_path / name)
    engine = create_engine(f"sqlite:///{live_db}")
    dest = tmp_path / "backups" / name
    result = app.create_backup(
        _ADMIN, engine, dest, offline_confirmed=True,
        upload_dir=uploads, export_dir=exports,
    )
    engine.dispose()
    assert result.status == "backup_set_verified"
    return dest


# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------


def test_scheduler_runs_once_per_slot(tmp_path, monkeypatch):
    live_db, _uploads, _exports = _prepare(tmp_path)
    engine = create_engine(f"sqlite:///{live_db}")
    monkeypatch.setattr(
        "iso_assistant.db.connection.engine", engine, raising=False
    )
    _configure(tmp_path, monkeypatch)
    scheduler = ops.BackupSchedulerService()

    now = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
    first = scheduler.tick(now)
    assert first.did_run and first.status == "succeeded"
    assert first.backup_set_id

    # Same slot -> no duplicate run.
    second = scheduler.tick(now)
    assert not second.did_run and second.reason == "already_ran"

    # Next day's slot -> runs again.
    third = scheduler.tick(datetime(2026, 1, 2, 10, 0, tzinfo=UTC))
    assert third.did_run and third.status == "succeeded"
    engine.dispose()


def test_scheduler_disabled_by_default(tmp_path, monkeypatch):
    _configure(
        tmp_path, monkeypatch,
        backup_scheduler_enabled=False, backup_scheduler_admin_enabled=False,
    )
    result = ops.BackupSchedulerService().tick(datetime(2026, 1, 1, tzinfo=UTC))
    assert not result.did_run and result.reason == "disabled"


def test_scheduler_requires_admin_enablement(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch, backup_scheduler_admin_enabled=False)
    result = ops.BackupSchedulerService().tick(datetime(2026, 1, 1, tzinfo=UTC))
    assert not result.did_run and result.reason == "disabled"


def test_scheduler_busy_lock(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    scheduler = ops.BackupSchedulerService()
    scheduler.locks.acquire("backup", blocking=False)
    result = scheduler.tick(datetime(2026, 1, 1, 10, 0, tzinfo=UTC))
    assert not result.did_run and result.reason == "busy"
    scheduler.locks.release("backup")


# ---------------------------------------------------------------------------
# Retention
# ---------------------------------------------------------------------------


def test_retention_preview_and_safe_delete(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    for name in ("set-1", "set-2", "set-3"):
        _make_backup(tmp_path, name)

    service = ops.RetentionService()
    policy = ops.RetentionPolicy(True, 1, 1, None)
    now = datetime(2027, 1, 10, tzinfo=UTC)
    plan = service.plan(settings.backup_root, policy, now=now)
    # min_count=1 protects the newest; max_age marks older ones.
    assert plan.count >= 1
    newest = max(
        (p for p in settings.backup_root.iterdir() if not p.name.startswith(".")),
        key=lambda p: app.read_manifest(p).created_at,
    )
    newest_id = app.read_manifest(newest).backup_set_id
    assert newest_id in plan.retained
    assert newest_id not in {c.backup_set_id for c in plan.candidates}

    result = service.execute(
        plan, _ADMIN, ops.confirmation_phrase_for_retention(plan.count),
        root=settings.backup_root, now=now,
    )
    assert result["status"] == "succeeded"
    # Newest verified set survives.
    assert (settings.backup_root / newest.name).is_dir()
    # Quarantine is cleaned up.
    assert not (settings.backup_root / ".quarantine").exists()


def test_retention_rejects_last_verified(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    only = _make_backup(tmp_path, "only")
    service = ops.RetentionService()
    plan = ops.RetentionPlan(
        enabled=True,
        generated_at="now",
        candidates=(
            ops.RetentionCandidate(
                backup_set_id=app.read_manifest(only).backup_set_id,
                path=str(only), reason="max_age", size_bytes=1,
            ),
        ),
        retained=(), freed_bytes=1, warnings=(),
    )
    with pytest.raises(ops.RetentionError):
        service.execute(
            plan, _ADMIN, ops.confirmation_phrase_for_retention(1),
            root=settings.backup_root,
        )
    assert only.is_dir()


def test_retention_requires_enabled_policy(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    _make_backup(tmp_path, "set-1")
    service = ops.RetentionService()
    plan = service.plan(settings.backup_root, ops.RetentionPolicy(False, 1, 1, 1))
    with pytest.raises(ops.RetentionError):
        service.execute(plan, _ADMIN, "DELETE 0 BACKUP SETS", root=settings.backup_root)


# ---------------------------------------------------------------------------
# Restore Drills
# ---------------------------------------------------------------------------


def test_manual_drill_full_activation(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    backup = _make_backup(tmp_path, "set-1")
    monkeypatch.setattr(
        RestoreActivationService, "_authorize", lambda self, request: _ADMIN
    )
    service = ops.RestoreDrillService()
    result = service.run(_ADMIN, backup_set=backup, system=False)
    assert result.status == "succeeded"
    assert any(check.startswith("activation:restore_completed") for check in result.checks)
    # Artifacts removed on success.
    assert not (settings.restore_drill_root / f"drill-{result.operation_id}").exists()


def test_system_drill_staging_only(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    backup = _make_backup(tmp_path, "set-1")
    service = ops.RestoreDrillService()
    result = service.run(None, backup_set=backup, system=True)
    assert result.status == "succeeded"
    assert any(check.startswith("staging:restore_staged_verified") for check in result.checks)
    assert not any(check.startswith("activation:") for check in result.checks)


def test_drill_failure_keeps_artifacts(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    backup = _make_backup(tmp_path, "set-1")
    # Corrupt a copied file so staging verification fails.
    manifest = app.read_manifest(backup)
    target = backup / "files" / manifest.files[0].relative_path
    target.write_bytes(b"corrupted")
    service = ops.RestoreDrillService()
    result = service.run(None, backup_set=backup, system=True)
    assert result.status == "failed"
    assert result.artifact_path is not None
    assert Path(result.artifact_path).exists()


# ---------------------------------------------------------------------------
# Audit durability across database replacement
# ---------------------------------------------------------------------------


def test_audit_evidence_survives_db_replacement(tmp_path):
    log = ops.OperationsLog(tmp_path / "operations.jsonl")
    log.append(
        "activation", operation_id="op-1", status="running",
        message="before", actor="admin",
    )
    # Simulate a controlled live database replacement.
    old_db = tmp_path / "live.db"
    old_db.write_bytes(b"old-database")
    new_db = tmp_path / "live.db"
    new_db.write_bytes(b"new-database-from-restore")
    log.append(
        "activation", operation_id="op-1", status="succeeded",
        message="after", actor="admin",
    )
    ok, broken = log.verify_chain()
    assert ok and broken is None
    records = log.read_all()
    assert {r["operation_id"] for r in records} == {"op-1"}
    assert [r["status"] for r in records] == ["running", "succeeded"]
    # External evidence is independent of the replaced database file.
    assert new_db.read_bytes() == b"new-database-from-restore"


# ---------------------------------------------------------------------------
# Restart with unfinished operation + concurrency
# ---------------------------------------------------------------------------


def test_unfinished_operation_is_not_auto_resumed(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    log = ops.OperationsLog(settings.backup_operations_dir / "operations.jsonl")
    log.append(
        "restore_drill", operation_id="op-open", status="running",
        message="interrupted", actor="scheduler",
    )
    # A fresh scheduler instance (restart) must not resume the open operation.
    ops.BackupSchedulerService()
    snapshot = ops.MonitoringService().snapshot()
    drill_records = [r for r in log.read_all() if r["event"] == "restore_drill"]
    assert drill_records[-1]["status"] == "running"
    assert snapshot.last_drill_status == "running"


def test_concurrent_backup_lock_blocks_second(tmp_path, monkeypatch):
    _configure(tmp_path, monkeypatch)
    first = ops.OperationLockRegistry(settings.backup_operations_dir / "locks")
    second = ops.OperationLockRegistry(settings.backup_operations_dir / "locks")
    assert first.acquire("backup", blocking=False) is True
    assert second.acquire("backup", blocking=False) is False
    first.release("backup")
    assert second.acquire("backup", blocking=False) is True
    second.release("backup")