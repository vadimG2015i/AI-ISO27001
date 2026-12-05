# Stage 5.3 Full Sources — Part 2 (Tests)

## `tests/unit/test_backup_operations_service.py`

```
"""Unit tests for Backup & Restore operational readiness (Stage 5.3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext
from iso_assistant.services import backup_operations_service as ops
from iso_assistant.services.backup_restore_app_service import BackupRestoreAccessError

_ADMIN = UserContext(user_id="admin", role=UserRole.ADMINISTRATOR, session_id="s")
_ANALYST = UserContext(user_id="u", role=UserRole.ANALYST, session_id="s")


# ---------------------------------------------------------------------------
# Schedule computation
# ---------------------------------------------------------------------------


def test_daily_due_slot_and_next_run():
    now = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
    slot = ops.schedule_due_slot(
        now, schedule="daily", time_str="02:00", weekday=0, tz_name="UTC"
    )
    assert slot == datetime(2026, 1, 1, 2, 0, tzinfo=UTC)
    nxt = ops.schedule_next_run(
        now, schedule="daily", time_str="02:00", weekday=0, tz_name="UTC"
    )
    assert nxt == datetime(2026, 1, 2, 2, 0, tzinfo=UTC)


def test_daily_due_slot_before_time_uses_previous_day():
    now = datetime(2026, 1, 1, 1, 0, tzinfo=UTC)
    slot = ops.schedule_due_slot(
        now, schedule="daily", time_str="02:00", weekday=0, tz_name="UTC"
    )
    assert slot == datetime(2025, 12, 31, 2, 0, tzinfo=UTC)


def test_weekly_next_run_is_seven_days_after_slot():
    now = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)  # Thursday
    slot = ops.schedule_due_slot(
        now, schedule="weekly", time_str="02:00", weekday=0, tz_name="UTC"
    )
    nxt = ops.schedule_next_run(
        now, schedule="weekly", time_str="02:00", weekday=0, tz_name="UTC"
    )
    assert slot.weekday() == 0
    assert nxt - slot == timedelta(days=7)
    assert nxt > now


def test_timezone_affects_slot():
    # 02:00 New York is 07:00 UTC (winter offset -5).
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    slot = ops.schedule_due_slot(
        now, schedule="daily", time_str="02:00", weekday=0, tz_name="America/New_York"
    )
    assert slot == datetime(2026, 1, 1, 7, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Operations log hash chain
# ---------------------------------------------------------------------------


def test_operations_log_chain_intact(tmp_path):
    log = ops.OperationsLog(tmp_path / "operations.jsonl")
    for i in range(3):
        log.append("backup", operation_id=f"op{i}", status="succeeded", message="m")
    ok, broken = log.verify_chain()
    assert ok and broken is None
    assert len(log.read_all()) == 3


def test_operations_log_detects_tampering(tmp_path):
    path = tmp_path / "operations.jsonl"
    log = ops.OperationsLog(path)
    log.append("backup", operation_id="op1", status="succeeded", message="m")
    log.append("backup", operation_id="op2", status="succeeded", message="m")
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0].replace("op1", "opX")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok, broken = log.verify_chain()
    assert not ok and broken == 1


# ---------------------------------------------------------------------------
# Notification de-duplication
# ---------------------------------------------------------------------------


def test_notification_dedup(tmp_path):
    store = ops.NotificationStore(tmp_path / "n.jsonl", dedup_seconds=3600)
    first = store.notify("backup_failed", status="failed", operation_id="op1", message="x")
    second = store.notify("backup_failed", status="failed", operation_id="op1", message="x")
    assert first is not None
    assert second is None
    assert len(store.read_all()) == 1


def test_notification_distinct_keys_not_deduped(tmp_path):
    store = ops.NotificationStore(tmp_path / "n.jsonl", dedup_seconds=3600)
    a = store.notify("e", status="s", operation_id="a", message="m", dedup_key="k:a")
    b = store.notify("e", status="s", operation_id="b", message="m", dedup_key="k:b")
    assert a is not None and b is not None


# ---------------------------------------------------------------------------
# Inter-process locks
# ---------------------------------------------------------------------------


def test_lock_registry_mutual_exclusion(tmp_path):
    locks = ops.OperationLockRegistry(tmp_path / "locks")
    assert locks.acquire("backup", blocking=False) is True
    assert locks.acquire("backup", blocking=False) is False
    locks.release("backup")
    assert locks.acquire("backup", blocking=False) is True
    locks.release("backup")


def test_lock_guard_raises_when_busy(tmp_path):
    locks = ops.OperationLockRegistry(tmp_path / "locks")
    locks.acquire("restore_drill", blocking=False)
    with pytest.raises(ops.OperationBusyError), locks.guard("restore_drill"):
        pass
    locks.release("restore_drill")


# ---------------------------------------------------------------------------
# Retention planning safety (manifest loading stubbed)
# ---------------------------------------------------------------------------


@dataclass
class _FakeManifest:
    backup_set_id: str
    created_at: datetime
    status: str
    total_size_bytes: int


def _patch_inventory(monkeypatch, root, specs):
    for name in specs:
        (root / name).mkdir(parents=True, exist_ok=True)
    mapping = {name: _FakeManifest(*spec) for name, spec in specs.items()}
    monkeypatch.setattr(ops, "_load_manifest", lambda path: mapping.get(path.name))


def test_retention_disabled_never_deletes(tmp_path, monkeypatch):
    _patch_inventory(
        monkeypatch,
        tmp_path,
        {
            "a": ("a", datetime(2020, 1, 1, tzinfo=UTC), "backup_set_verified", 10),
            "b": ("b", datetime(2020, 1, 2, tzinfo=UTC), "backup_set_verified", 10),
        },
    )
    service = ops.RetentionService(operations_dir=tmp_path / "ops")
    plan = service.plan(
        tmp_path, ops.RetentionPolicy(False, 1, 1, 1)
    )
    assert not plan.enabled
    assert plan.candidates == ()
    assert plan.warnings == ("retention_disabled",)


def test_retention_preserves_newest_and_min_count(tmp_path, monkeypatch):
    _patch_inventory(
        monkeypatch,
        tmp_path,
        {
            "a": ("a", datetime(2020, 1, 1, tzinfo=UTC), "backup_set_verified", 10),
            "b": ("b", datetime(2020, 1, 2, tzinfo=UTC), "backup_set_verified", 10),
            "c": ("c", datetime(2020, 1, 3, tzinfo=UTC), "backup_set_verified", 10),
        },
    )
    service = ops.RetentionService(operations_dir=tmp_path / "ops")
    plan = service.plan(
        tmp_path,
        ops.RetentionPolicy(True, 2, 1, None),
        now=datetime(2020, 1, 10, tzinfo=UTC),
    )
    # max_age marks all as candidates; min_count=2 protects newest two (c, b);
    # the newest verified (c) is also protected. 'a' is the only candidate.
    assert [c.backup_set_id for c in plan.candidates] == ["a"]
    assert set(plan.retained) == {"b", "c"}


def test_retention_never_selects_last_verified(tmp_path, monkeypatch):
    _patch_inventory(
        monkeypatch,
        tmp_path,
        {"only": ("only", datetime(2020, 1, 1, tzinfo=UTC), "backup_set_verified", 10)},
    )
    service = ops.RetentionService(operations_dir=tmp_path / "ops")
    plan = service.plan(
        tmp_path, ops.RetentionPolicy(True, 1, 1, 1)
    )
    assert plan.candidates == ()


def test_retention_skips_in_use_and_unfinished(tmp_path, monkeypatch):
    _patch_inventory(
        monkeypatch,
        tmp_path,
        {
            "a": ("a", datetime(2020, 1, 1, tzinfo=UTC), "backup_set_verified", 10),
            "b": ("b", datetime(2020, 1, 2, tzinfo=UTC), "backup_set_verified", 10),
            "c": ("c", datetime(2020, 1, 3, tzinfo=UTC), "backup_set_verified", 10),
        },
    )
    service = ops.RetentionService(operations_dir=tmp_path / "ops")
    plan = service.plan(
        tmp_path,
        ops.RetentionPolicy(True, 1, 1, None),
        now=datetime(2020, 1, 10, tzinfo=UTC),
        in_use_ids=frozenset({"a"}),
        unfinished_ids=frozenset({"b"}),
    )
    # newest (c) protected by min_count; a in-use; b unfinished -> no candidates.
    assert plan.candidates == ()


# ---------------------------------------------------------------------------
# RBAC
# ---------------------------------------------------------------------------


def test_retention_execute_requires_admin(tmp_path):
    service = ops.RetentionService(operations_dir=tmp_path / "ops")
    plan = ops.RetentionPlan(True, "now", (), (), 0, ())
    with pytest.raises(BackupRestoreAccessError):
        service.execute(plan, _ANALYST, "DELETE 0 BACKUP SETS", root=tmp_path)


def test_drill_requires_admin_when_not_system(tmp_path):
    service = ops.RestoreDrillService(operations_dir=tmp_path / "ops")
    with pytest.raises(BackupRestoreAccessError):
        service.run(_ANALYST, system=False)
```

## `tests/integration/test_backup_operations_service.py`

```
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
```

## `tests/integration/test_backup_restore_ui.py`

```
"""UI tests for the Backup & Restore web workspace (Stage 5.2 + 5.3)."""

from __future__ import annotations

from types import SimpleNamespace

from iso_assistant.constants import UserRole
from iso_assistant.domain_config import UserContext
from ui import backup_restore


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def metric(self, *a, **k):
        pass


class FakeSt:
    def __init__(self):
        self.errors = []
        self.infos = []
        self.warnings = []
        self.session_state = {}

    def title(self, *a, **k):
        pass

    def caption(self, *a, **k):
        pass

    def subheader(self, *a, **k):
        pass

    def write(self, *a, **k):
        pass

    def markdown(self, *a, **k):
        pass

    def info(self, message):
        self.infos.append(message)

    def warning(self, message):
        self.warnings.append(message)

    def error(self, message):
        self.errors.append(message)

    def success(self, message):
        pass

    def divider(self, *a, **k):
        pass

    def columns(self, spec):
        count = spec if isinstance(spec, int) else len(spec)
        return [_Ctx() for _ in range(count)]

    def tabs(self, labels):
        return [_Ctx() for _ in labels]

    def form(self, *a, **k):
        return _Ctx()

    def text_input(self, label, value="", **k):
        return value

    def checkbox(self, label, **k):
        return False

    def selectbox(self, label, options, **k):
        return options[0] if options else None

    def button(self, *a, **k):
        return False

    def form_submit_button(self, *a, **k):
        return False


def _trusted(role: UserRole):
    context = UserContext(user_id="u", role=role, session_id="s")
    return SimpleNamespace(context=context)


def _patch_reads(monkeypatch):
    monkeypatch.setattr(backup_restore.app, "list_backups", lambda *a, **k: [])
    monkeypatch.setattr(
        backup_restore.app,
        "operational_snapshot",
        lambda *a, **k: SimpleNamespace(
            scheduler_enabled=False,
            scheduler_admin_enabled=False,
            scheduler_status=None,
            next_run_at=None,
            last_run_at=None,
            success_count=0,
            failure_count=0,
            total_backups=0,
            verified_backups=0,
            last_backup_at=None,
            last_verified_backup_id=None,
            last_drill_status=None,
            last_drill_at=None,
            total_size_bytes=0,
            free_bytes=None,
            retention_enabled=False,
            retention_candidate_count=0,
            warnings=("scheduler_admin_disabled",),
        ),
    )
    monkeypatch.setattr(
        backup_restore.app,
        "retention_preview",
        lambda *a, **k: SimpleNamespace(
            enabled=False, count=0, freed_bytes=0, retained=(), candidates=(),
            warnings=("retention_disabled",),
        ),
    )
    monkeypatch.setattr(backup_restore.app, "list_notifications", lambda *a, **k: [])


def test_non_admin_is_denied(monkeypatch):
    fake = FakeSt()
    monkeypatch.setattr(backup_restore, "st", fake)
    backup_restore.render_backup_restore(_trusted(UserRole.ANALYST), None)
    assert fake.errors


def test_admin_sees_workspace(monkeypatch):
    fake = FakeSt()
    monkeypatch.setattr(backup_restore, "st", fake)
    _patch_reads(monkeypatch)
    backup_restore.render_backup_restore(_trusted(UserRole.ADMINISTRATOR), None)
    assert any("No Backup Sets" in m for m in fake.infos)
    # Scheduling/retention disabled warnings are surfaced.
    assert any("Retention is not configured" in m for m in fake.warnings) or any(
        "Automatic Backup is disabled" in m for m in fake.warnings
    )


def test_admin_sees_operational_tabs(monkeypatch):
    fake = FakeSt()
    monkeypatch.setattr(backup_restore, "st", fake)
    _patch_reads(monkeypatch)
    backup_restore.render_backup_restore(_trusted(UserRole.ADMINISTRATOR), None)
    # No errors raised while rendering the operational tabs.
    assert fake.errors == []
```

## `tests/integration/browser/test_backup_restore_browser_journeys.py`

```
"""Browser E2E journeys for the Backup & Restore workspace (Stage 5.3).

Covers the critical administrative journeys and RBAC visibility. The test is
skipped (not failed) when Playwright's browser is unavailable, matching the
existing browser-test convention. It never asserts PASS for a hung run.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iso_assistant.constants import MembershipStatus, UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.models import LocalUser, Project, ProjectMembership
from iso_assistant.security.bootstrap import BootstrapService
from iso_assistant.security.password_hasher import PasswordHasher

ROOT = Path(__file__).resolve().parents[3]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_for_port(port: int, process: subprocess.Popen, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            output = process.stdout.read() if process.stdout else ""
            raise RuntimeError(f"Streamlit exited early: {output}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.2)
    raise TimeoutError(f"Streamlit did not listen on port {port}")


@pytest.fixture()
def streamlit_url(tmp_path):
    db_path = tmp_path / "browser.db"
    upload_dir = tmp_path / "uploads"
    export_dir = tmp_path / "exports"
    upload_dir.mkdir()
    export_dir.mkdir()

    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = session_factory()
    try:
        BootstrapService(db).bootstrap_admin(
            username="admin", password="ChangeMe_123!"
        )
        admin = db.query(LocalUser).filter(LocalUser.username == "admin").one()
        admin.must_change_password = False
        project = Project(name="P", organization_name="O")
        db.add(project)
        db.flush()
        db.add(
            ProjectMembership(
                user_id=admin.id,
                project_id=project.id,
                status=MembershipStatus.ACTIVE.value,
            )
        )
        auditor = LocalUser(
            username="auditor",
            display_name="Auditor",
            password_hash=PasswordHasher().hash_password("ChangeMe_123!"),
            global_role=UserRole.AUDITOR.value,
            auth_method="LOCAL_PASSWORD",
            is_active=True,
            must_change_password=False,
        )
        db.add(auditor)
        db.flush()
        db.add(
            ProjectMembership(
                user_id=auditor.id,
                project_id=project.id,
                status=MembershipStatus.ACTIVE.value,
            )
        )
        db.commit()
    finally:
        db.close()

    port = _free_port()
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    env["DATABASE_URL"] = f"sqlite:///{db_path}"
    env["UPLOAD_DIR"] = str(upload_dir)
    env["EXPORT_DIR"] = str(export_dir)
    env["BACKUP_SCHEDULER_ENABLED"] = "false"
    env["BACKUP_RETENTION_ENABLED"] = "false"
    env["RESTORE_DRILL_ENABLED"] = "false"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(ROOT / "ui" / "app.py"),
            "--server.port",
            str(port),
            "--server.headless",
            "true",
            "--browser.gatherUsageStats",
            "false",
        ],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        _wait_for_port(port, process)
        yield f"http://127.0.0.1:{port}"
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def _login(page, url, username, password):
    page.goto(url, wait_until="domcontentloaded")
    page.get_by_label("Username", exact=True).fill(username)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()


def test_admin_backup_restore_journey(streamlit_url):
    sync_api = pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import Error as PlaywrightError

    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except PlaywrightError as exc:
            pytest.skip(f"Playwright browser unavailable: {exc}")
        try:
            page = browser.new_page()
            page_errors = []
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            _login(page, streamlit_url, "admin", "ChangeMe_123!")
            page.get_by_text("Project dashboard", exact=True).wait_for(timeout=30000)

            page.get_by_test_id("stSidebar").locator(
                "label", has_text="Backup & Restore"
            ).click()
            page.get_by_text("Backup & Restore", exact=True).first.wait_for(
                timeout=20000
            )
            # Operational tabs are present.
            for tab in ("Scheduling", "Retention", "Monitoring", "Restore Drills"):
                page.get_by_text(tab, exact=True).first.wait_for(timeout=15000)

            content = page.content()
            assert "Traceback" not in content
            assert page_errors == []
        finally:
            browser.close()


def test_auditor_cannot_access_admin_controls(streamlit_url):
    sync_api = pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import Error as PlaywrightError

    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except PlaywrightError as exc:
            pytest.skip(f"Playwright browser unavailable: {exc}")
        try:
            page = browser.new_page()
            _login(page, streamlit_url, "auditor", "ChangeMe_123!")
            page.get_by_text("Project dashboard", exact=True).wait_for(timeout=30000)
            sidebar = page.get_by_test_id("stSidebar")
            assert sidebar.locator("label", has_text="Backup & Restore").count() == 0
        finally:
            browser.close()
```

## `tests/unit/automation/bootstrap/test_bootstrap.py`

```
# -*- coding: utf-8 -*-
"""Bootstrap integration tests for Automation Core.

These tests verify that the helper functions in ``src/iso_assistant/automation/bootstrap.py``
correctly create a ``TaskRegistry`` populated with the ISO 27001 tasks, share a single
registry across validator, compiler and executor, and can run a minimal workflow.
"""

import base64
import io
import uuid

import pytest
from reportlab.pdfgen import canvas

from iso_assistant.automation.bootstrap import (
    create_default_registry,
    create_runtime,
    run_workflow,
)
from iso_assistant.automation.workflow.models import (
    WorkflowDefinition,
    WorkflowNode,
    NodeOutputReference,
    ExternalInputDeclaration,
    ExternalInputField,
    ExternalInputReference,
    WorkflowEdge,
)
from iso_assistant.automation.workflow.errors import UnknownTaskTypeError
from iso_assistant.automation.contracts import ExecutionContext


def test_default_registry_contains_all_tasks():
    registry = create_default_registry()
    # The registry should have the ISO‑27001 task metadata entries, including
    # the Stage 5.3 scheduled Backup task.
    expected_keys = {
        "iso27001.backup_create",
        "iso27001.document_analysis",
        "iso27001.document_extraction",
        "iso27001.document_text_chunking",
        "iso27001.document_text_preparation",
    }
    # Registry keys are (task_type, version) tuples; extract task_type part.
    actual_keys = {k[0] for k in registry.list_metadata().keys()}
    assert expected_keys == actual_keys


def test_registries_are_independent():
    reg1 = create_default_registry()
    reg2 = create_default_registry()
    # Registries should be separate instances with identical content.
    assert reg1 is not reg2
    assert reg1.list_metadata() == reg2.list_metadata()


def test_create_runtime_shares_registry():
    validator, compiler, executor = create_runtime()
    # All three should reference the same TaskRegistry instance (by identity).
    assert validator._registry is compiler._registry is executor._registry


def _valid_pdf_bytes() -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 750, "Synthetic bootstrap policy evidence.")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def test_run_minimal_workflow_success():
    # Build a simple workflow: document_extraction -> document_text_preparation
    # Minimal workflow using the real ISO‑27001 tasks and external inputs.
    external_decl = ExternalInputDeclaration(
        fields=(
            ExternalInputField(name="filename", field_type=str),
            ExternalInputField(name="content_b64", field_type=str),
        )
    )
    definition = WorkflowDefinition(
        workflow_id="test_wf",
        name="Test Workflow",
        version="1.0.0",
        description="Minimal test workflow",
        nodes=[
            WorkflowNode(
                node_id="extract",
                task_type="iso27001.document_extraction",
                task_version="1.0.0",
                input_mapping={
                    "filename": ExternalInputReference(input_key="filename", input_field="filename"),
                    "content_b64": ExternalInputReference(input_key="content_b64", input_field="content_b64"),
                },
            ),
            WorkflowNode(
                node_id="prepare",
                task_type="iso27001.document_text_preparation",
                task_version="1.0.0",
                input_mapping={
                    "filename": NodeOutputReference(node_id="extract", output_field="filename"),
                    "raw_text": NodeOutputReference(node_id="extract", output_field="raw_text"),
                },
            ),
        ],
        edges=(WorkflowEdge(source_node_id="extract", target_node_id="prepare"),),
        external_inputs=external_decl,
    )
    context = ExecutionContext(run_id=uuid.uuid4(), task_run_id=uuid.uuid4(), project_id=uuid.uuid4(), actor_user_id=uuid.uuid4())
    external_inputs = {
        "filename": {"filename": "test.pdf"},
        "content_b64": {"content_b64": base64.b64encode(_valid_pdf_bytes()).decode("utf-8")},
    }
    result = run_workflow(definition, context, external_inputs)
    # Expect no error and presence of both node outputs.
    assert result.error is None
    assert "extract" in result.node_outputs
    assert "prepare" in result.node_outputs


def test_invalid_workflow_raises():
    definition = WorkflowDefinition(
        workflow_id="bad_wf",
        name="Bad Workflow",
        version="1.0.0",
        description="Invalid task type test",
        nodes=[
            WorkflowNode(
                node_id="bad",
                task_type="nonexistent_task",
                task_version="1.0.0",
                input_mapping={},
            ),
        ],
        edges=(),
        external_inputs=None,
    )
    context = ExecutionContext(run_id=uuid.uuid4(), task_run_id=uuid.uuid4(), project_id=uuid.uuid4(), actor_user_id=uuid.uuid4())
    with pytest.raises(UnknownTaskTypeError):
        run_workflow(definition, context)
```
