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
