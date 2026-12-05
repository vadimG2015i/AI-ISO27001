# Stage 5.3 Full Sources — Part 1 (Source)

## `src/iso_assistant/services/backup_operations_service.py`

```
"""Backup & Restore operational readiness services (Stage 5.3).

This module adds safe *operations* on top of the already-accepted Backup Set,
Restore Staging, and Restore Activation services. It introduces no new database
tables and no parallel task queue. Instead it provides:

* an append-only, hash-chained operations log that is the durable operational
  and audit evidence surviving a live SQLite replacement;
* an inter-process operation lock registry coordinating backup, retention,
  verification, staging, activation, and drills;
* a Backup scheduler that decides *when* to run and delegates the actual backup
  to the existing Automation Engine Backup task, which in turn calls
  ``BackupSetService``;
* a retention planner and a quarantine-based safe deletion service;
* an internal notification store with de-duplication;
* a monitoring read model derived from real service results and the operations
  log (never from directory presence alone);
* an isolated Restore Drill that proves a Backup Set is actually restorable.

Safety principles honoured here:

* Automation is disabled by default; automatic Backup and scheduled Drills
  require explicit administrative enablement.
* Deletion is forbidden unless a retention policy is explicitly enabled, and the
  last verified Backup Set is never deleted.
* Drills never touch live database/upload/export paths.
* No destructive recovery is ever performed automatically.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import threading
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from iso_assistant.config import settings
from iso_assistant.domain_config import UserContext
from iso_assistant.services.backup_set_service import (
    BACKUP_SET_VERIFIED,
    MANIFEST_NAME,
    BackupSetManifest,
    BackupSetVerificationService,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "BackupOperationsError",
    "BackupSchedulerService",
    "DrillError",
    "DrillResult",
    "MonitoringService",
    "NotificationStore",
    "OperationBusyError",
    "OperationLockRegistry",
    "OperationsLog",
    "RestoreDrillService",
    "RetentionCandidate",
    "RetentionError",
    "RetentionPlan",
    "RetentionPolicy",
    "RetentionService",
    "SchedulerState",
    "confirmation_phrase_for_retention",
    "is_valid_retention_confirmation",
    "schedule_due_slot",
    "schedule_next_run",
]

_LOCK_STALE_SECONDS = 3600
_QUARANTINE_DIR = ".quarantine"


class BackupOperationsError(RuntimeError):
    """Base error for operational readiness failures."""


class OperationBusyError(BackupOperationsError):
    """Raised when a required operation lock is already held."""


class RetentionError(BackupOperationsError):
    """Raised when a retention operation is unsafe or rejected."""


class DrillError(BackupOperationsError):
    """Raised when a Restore Drill cannot be executed safely."""


# ---------------------------------------------------------------------------
# Inter-process operation locks
# ---------------------------------------------------------------------------


class OperationLockRegistry:
    """Coordinates long-running operations across threads and processes.

    A lock is an atomically created directory under ``locks_dir``. The directory
    is removed on release. A lock older than ``_LOCK_STALE_SECONDS`` is treated
    as stale (e.g. left behind by a crashed process) and may be reclaimed. This
    is a best-effort inter-process guard, not a distributed lock.
    """

    def __init__(self, locks_dir: Path) -> None:
        self.locks_dir = Path(locks_dir)
        self._thread_locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    def _thread_lock(self, name: str) -> threading.Lock:
        with self._guard:
            return self._thread_locks.setdefault(name, threading.Lock())

    def _lock_dir(self, name: str) -> Path:
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
        return self.locks_dir / f"{safe}.lock"

    def _is_stale(self, lock_dir: Path) -> bool:
        try:
            age = time.time() - lock_dir.stat().st_mtime
        except OSError:
            return True
        return age > _LOCK_STALE_SECONDS

    def acquire(self, name: str, *, blocking: bool = False) -> bool:
        """Try to acquire ``name``; returns True on success, False if busy."""

        thread_lock = self._thread_lock(name)
        if not thread_lock.acquire(blocking=False):
            return False
        lock_dir = self._lock_dir(name)
        self.locks_dir.mkdir(parents=True, exist_ok=True)
        deadline = time.time() + _LOCK_STALE_SECONDS
        while True:
            try:
                os.mkdir(lock_dir)
            except FileExistsError:
                if self._is_stale(lock_dir):
                    with contextlib.suppress(OSError):
                        shutil.rmtree(lock_dir, ignore_errors=True)
                    continue
                if not blocking or time.time() > deadline:
                    thread_lock.release()
                    return False
                time.sleep(0.05)
                continue
            except OSError:
                thread_lock.release()
                return False
            with contextlib.suppress(OSError):
                (lock_dir / "pid").write_text(str(os.getpid()), encoding="utf-8")
            return True

    def release(self, name: str) -> None:
        lock_dir = self._lock_dir(name)
        with contextlib.suppress(OSError):
            shutil.rmtree(lock_dir, ignore_errors=True)
        thread_lock = self._thread_locks.get(name)
        if thread_lock is not None:
            with contextlib.suppress(RuntimeError):
                thread_lock.release()

    @contextlib.contextmanager
    def guard(self, name: str, *, blocking: bool = False) -> Iterator[None]:
        if not self.acquire(name, blocking=blocking):
            raise OperationBusyError(f"Operation '{name}' is already running.")
        try:
            yield
        finally:
            self.release(name)


# ---------------------------------------------------------------------------
# Append-only, hash-chained operations log (durable operational + audit evidence)
# ---------------------------------------------------------------------------


class OperationsLog:
    """Append-only JSONL log with a SHA-256 hash chain.

    Each record embeds the previous record's hash and its own hash, so any
    post-hoc modification or truncation is detectable via :meth:`verify_chain`.
    The log is the external evidence that survives a live database replacement;
    it is *operational* evidence and is not a substitute for the database-backed
    application AuditLogger.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _last_hash(self) -> str:
        if not self.path.is_file():
            return "GENESIS"
        last = "GENESIS"
        try:
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                record = json.loads(line)
                last = record.get("record_hash", last)
        except (OSError, json.JSONDecodeError):
            return "GENESIS"
        return last

    @staticmethod
    def _record_hash(record: dict[str, Any]) -> str:
        payload = {k: v for k, v in record.items() if k != "record_hash"}
        canonical = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def append(
        self,
        event: str,
        *,
        operation_id: str,
        status: str,
        message: str,
        backup_set_id: str | None = None,
        actor: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            record: dict[str, Any] = {
                "seq": self._next_seq(),
                "timestamp": datetime.now(UTC).isoformat(),
                "event": event,
                "operation_id": operation_id,
                "backup_set_id": backup_set_id,
                "status": status,
                "actor": actor,
                "message": message,
                "details": details or {},
                "prev_hash": self._last_hash(),
            }
            record["record_hash"] = self._record_hash(record)
            line = json.dumps(
                record, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            )
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            return record

    def _next_seq(self) -> int:
        if not self.path.is_file():
            return 1
        seq = 0
        try:
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    seq += 1
        except OSError:
            return 1
        return seq + 1

    def read_all(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        records: list[dict[str, Any]] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return records

    def verify_chain(self) -> tuple[bool, int | None]:
        """Return ``(ok, broken_index)``; ``broken_index`` is the first bad seq."""

        prev = "GENESIS"
        for index, record in enumerate(self.read_all(), start=1):
            if record.get("prev_hash") != prev:
                return False, index
            expected = self._record_hash(record)
            if record.get("record_hash") != expected:
                return False, index
            prev = record.get("record_hash", prev)
        return True, None


# ---------------------------------------------------------------------------
# Scheduler state
# ---------------------------------------------------------------------------


@dataclass
class SchedulerState:
    last_slot_key: str | None = None
    last_run_at: str | None = None
    last_status: str | None = None
    last_operation_id: str | None = None
    last_duration_seconds: float | None = None
    next_run_at: str | None = None
    success_count: int = 0
    failure_count: int = 0

    def to_json(self) -> dict[str, Any]:
        return {
            "last_slot_key": self.last_slot_key,
            "last_run_at": self.last_run_at,
            "last_status": self.last_status,
            "last_operation_id": self.last_operation_id,
            "last_duration_seconds": self.last_duration_seconds,
            "next_run_at": self.next_run_at,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> SchedulerState:
        return cls(
            last_slot_key=data.get("last_slot_key"),
            last_run_at=data.get("last_run_at"),
            last_status=data.get("last_status"),
            last_operation_id=data.get("last_operation_id"),
            last_duration_seconds=data.get("last_duration_seconds"),
            next_run_at=data.get("next_run_at"),
            success_count=int(data.get("success_count", 0)),
            failure_count=int(data.get("failure_count", 0)),
        )


# ---------------------------------------------------------------------------
# Schedule computation (pure, timezone-aware)
# ---------------------------------------------------------------------------


def _parse_hhmm(value: str) -> tuple[int, int]:
    hour_text, minute_text = value.split(":")
    return int(hour_text), int(minute_text)


def schedule_due_slot(
    now: datetime,
    *,
    schedule: str,
    time_str: str,
    weekday: int,
    tz_name: str,
) -> datetime:
    """Return the most recent scheduled slot at or before ``now`` (UTC aware)."""

    tz = ZoneInfo(tz_name)
    local_now = now.astimezone(tz)
    hour, minute = _parse_hhmm(time_str)
    if schedule == "weekly":
        delta_days = (local_now.weekday() - weekday) % 7
        candidate = (local_now - timedelta(days=delta_days)).replace(
            hour=hour, minute=minute, second=0, microsecond=0
        )
        if candidate > local_now:
            candidate -= timedelta(days=7)
    else:
        candidate = local_now.replace(
            hour=hour, minute=minute, second=0, microsecond=0
        )
        if candidate > local_now:
            candidate -= timedelta(days=1)
    return candidate.astimezone(UTC)


def schedule_next_run(
    now: datetime,
    *,
    schedule: str,
    time_str: str,
    weekday: int,
    tz_name: str,
) -> datetime:
    """Return the next scheduled slot strictly after ``now`` (UTC aware)."""

    slot = schedule_due_slot(
        now, schedule=schedule, time_str=time_str, weekday=weekday, tz_name=tz_name
    )
    tz = ZoneInfo(tz_name)
    step = timedelta(days=7) if schedule == "weekly" else timedelta(days=1)
    return (slot.astimezone(tz) + step).astimezone(UTC)


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


class NotificationStore:
    """Internal administrator notification store with de-duplication."""

    def __init__(self, path: Path, dedup_seconds: int) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.dedup_seconds = dedup_seconds
        self._lock = threading.Lock()

    def _recent_keys(self) -> dict[str, str]:
        keys: dict[str, str] = {}
        for record in self.read_all():
            keys[record.get("dedup_key", "")] = record.get("timestamp", "")
        return keys

    def notify(
        self,
        event_type: str,
        *,
        status: str,
        operation_id: str | None,
        message: str,
        backup_set_id: str | None = None,
        dedup_key: str | None = None,
    ) -> dict[str, Any] | None:
        """Record a notification unless an identical one is still fresh.

        Returns the stored record, or ``None`` when suppressed as a duplicate.
        """

        if not settings.operational_notification_enabled:
            return None
        key = dedup_key or f"{event_type}:{status}:{backup_set_id or '-'}"
        now = datetime.now(UTC)
        with self._lock:
            if self.dedup_seconds > 0:
                for record in self.read_all():
                    if record.get("dedup_key") != key:
                        continue
                    try:
                        seen = datetime.fromisoformat(record["timestamp"])
                    except (KeyError, ValueError):
                        continue
                    if (now - seen).total_seconds() < self.dedup_seconds:
                        return None
            record = {
                "timestamp": now.isoformat(),
                "event_type": event_type,
                "status": status,
                "operation_id": operation_id,
                "backup_set_id": backup_set_id,
                "message": message,
                "dedup_key": key,
                "link": "Administration > Backup & Restore",
            }
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(
                    json.dumps(
                        record, sort_keys=True, separators=(",", ":"),
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                handle.flush()
                os.fsync(handle.fileno())
            return record

    def read_all(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        records: list[dict[str, Any]] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return records


# ---------------------------------------------------------------------------
# Backup scheduler
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SchedulerTickResult:
    did_run: bool
    reason: str
    operation_id: str | None = None
    backup_set_id: str | None = None
    status: str | None = None
    slot_key: str | None = None
    next_run_at: str | None = None


class BackupSchedulerService:
    """Decides when to run a Backup and delegates to the Automation Engine.

    The scheduler never contains backup business logic. It builds a single-node
    workflow for the registered ``iso27001.backup_create`` task and executes it
    through the existing ``SequentialWorkflowExecutor``. Success is only claimed
    after the created Backup Set passes verification.
    """

    def __init__(
        self,
        *,
        operations_dir: Path | None = None,
        log: OperationsLog | None = None,
        notifications: NotificationStore | None = None,
        locks: OperationLockRegistry | None = None,
        state_path: Path | None = None,
    ) -> None:
        base = Path(operations_dir or settings.backup_operations_dir)
        self.operations_dir = base
        self.log = log or OperationsLog(base / "operations.jsonl")
        self.notifications = notifications or NotificationStore(
            base / "notifications.jsonl",
            settings.operational_notification_dedup_seconds,
        )
        self.locks = locks or OperationLockRegistry(base / "locks")
        self.state_path = Path(state_path or (base / "scheduler_state.json"))

    def _load_state(self) -> SchedulerState:
        if not self.state_path.is_file():
            return SchedulerState()
        try:
            return SchedulerState.from_json(
                json.loads(self.state_path.read_text(encoding="utf-8"))
            )
        except (OSError, json.JSONDecodeError):
            return SchedulerState()

    def _save_state(self, state: SchedulerState) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(state.to_json(), sort_keys=True, separators=(",", ":")),
            encoding="utf-8",
        )
        os.replace(tmp, self.state_path)

    def _schedule_kwargs(self) -> dict[str, Any]:
        return {
            "schedule": settings.backup_schedule,
            "time_str": settings.backup_schedule_time,
            "weekday": settings.backup_schedule_weekday,
            "tz_name": settings.backup_timezone,
        }

    def next_run(self, now: datetime | None = None) -> datetime:
        now = now or datetime.now(UTC)
        return schedule_next_run(now, **self._schedule_kwargs())

    def tick(self, now: datetime | None = None) -> SchedulerTickResult:
        now = now or datetime.now(UTC)
        kwargs = self._schedule_kwargs()
        next_run = schedule_next_run(now, **kwargs)

        if not settings.backup_scheduler_enabled or not (
            settings.backup_scheduler_admin_enabled
        ):
            return SchedulerTickResult(
                did_run=False,
                reason="disabled",
                next_run_at=next_run.isoformat(),
            )

        slot = schedule_due_slot(now, **kwargs)
        slot_key = slot.isoformat()
        state = self._load_state()
        if state.last_slot_key == slot_key:
            return SchedulerTickResult(
                did_run=False,
                reason="already_ran",
                slot_key=slot_key,
                next_run_at=next_run.isoformat(),
            )

        if not self.locks.acquire("backup", blocking=False):
            return SchedulerTickResult(
                did_run=False,
                reason="busy",
                slot_key=slot_key,
                next_run_at=next_run.isoformat(),
            )

        try:
            # Re-check after acquiring the lock: another process may have run.
            state = self._load_state()
            if state.last_slot_key == slot_key:
                return SchedulerTickResult(
                    did_run=False,
                    reason="already_ran",
                    slot_key=slot_key,
                    next_run_at=next_run.isoformat(),
                )
            return self._run_locked(now, slot_key, next_run, state)
        finally:
            self.locks.release("backup")

    def _run_locked(
        self,
        now: datetime,
        slot_key: str,
        next_run: datetime,
        state: SchedulerState,
    ) -> SchedulerTickResult:
        operation_id = str(uuid.uuid4())
        started = time.monotonic()
        try:
            output = self._execute_backup_task()
            verification = BackupSetVerificationService().verify(
                Path(settings.backup_root) / output.backup_set_name
            )
            if verification.status != BACKUP_SET_VERIFIED:
                raise BackupOperationsError(
                    "Scheduled Backup Set did not pass verification."
                )
        except Exception as exc:  # noqa: BLE001 - scheduler records safe results
            duration = time.monotonic() - started
            message = f"Scheduled Backup failed: {type(exc).__name__}."
            self.log.append(
                "backup",
                operation_id=operation_id,
                status="failed",
                message=message,
                actor="scheduler",
                details={"slot_key": slot_key, "error_code": type(exc).__name__},
            )
            self.notifications.notify(
                "backup_failed",
                status="failed",
                operation_id=operation_id,
                message=message,
                dedup_key=f"backup_failed:{slot_key}",
            )
            state.last_slot_key = slot_key
            state.last_run_at = now.isoformat()
            state.last_status = "failed"
            state.last_operation_id = operation_id
            state.last_duration_seconds = duration
            state.failure_count += 1
            state.next_run_at = next_run.isoformat()
            self._save_state(state)
            logger.warning("Scheduled backup failed operation_id=%s", operation_id)
            return SchedulerTickResult(
                did_run=True,
                reason="failed",
                operation_id=operation_id,
                status="failed",
                slot_key=slot_key,
                next_run_at=next_run.isoformat(),
            )

        duration = time.monotonic() - started
        message = "Scheduled Backup completed and verified."
        self.log.append(
            "backup",
            operation_id=operation_id,
            status="succeeded",
            message=message,
            backup_set_id=output.backup_set_id,
            actor="scheduler",
            details={
                "slot_key": slot_key,
                "file_count": output.file_count,
                "total_size_bytes": output.total_size_bytes,
            },
        )
        self.notifications.notify(
            "backup_completed",
            status="succeeded",
            operation_id=operation_id,
            backup_set_id=output.backup_set_id,
            message=message,
            dedup_key=f"backup_completed:{slot_key}",
        )
        state.last_slot_key = slot_key
        state.last_run_at = now.isoformat()
        state.last_status = "succeeded"
        state.last_operation_id = operation_id
        state.last_duration_seconds = duration
        state.success_count += 1
        state.next_run_at = next_run.isoformat()
        self._save_state(state)
        return SchedulerTickResult(
            did_run=True,
            reason="succeeded",
            operation_id=operation_id,
            backup_set_id=output.backup_set_id,
            status="succeeded",
            slot_key=slot_key,
            next_run_at=next_run.isoformat(),
        )

    @staticmethod
    def _execute_backup_task() -> Any:
        from iso_assistant.automation.bootstrap import create_default_registry
        from iso_assistant.automation.contracts import ExecutionContext
        from iso_assistant.automation.execution.sequential_executor import (
            SequentialWorkflowExecutor,
        )
        from iso_assistant.automation.workflow.compiler import WorkflowCompiler
        from iso_assistant.automation.workflow.models import (
            WorkflowDefinition,
            WorkflowNode,
        )

        registry = create_default_registry()
        definition = WorkflowDefinition(
            workflow_id="backup-scheduled",
            name="Scheduled Backup",
            version="1.0.0",
            description="Single-node scheduled Backup workflow.",
            nodes=(
                WorkflowNode(
                    node_id="backup",
                    task_type="iso27001.backup_create",
                    task_version="1.0.0",
                ),
            ),
        )
        plan = WorkflowCompiler(registry).compile(definition)
        context = ExecutionContext(
            run_id=uuid.uuid4(),
            task_run_id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            actor_user_id=uuid.uuid4(),
        )
        result = SequentialWorkflowExecutor(registry).execute(plan, context)
        if not result.is_success or "backup" not in result.node_outputs:
            error = result.error
            raise BackupOperationsError(
                f"Backup task failed: {getattr(error, 'exception_type', 'error')}."
            )
        return result.node_outputs["backup"]


# ---------------------------------------------------------------------------
# Retention
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RetentionPolicy:
    enabled: bool
    min_count: int
    max_age_days: int | None
    max_storage_bytes: int | None

    @classmethod
    def from_settings(cls) -> RetentionPolicy:
        return cls(
            enabled=settings.backup_retention_enabled,
            min_count=settings.backup_retention_min_count,
            max_age_days=settings.backup_retention_max_age_days,
            max_storage_bytes=settings.backup_retention_max_storage_bytes,
        )


@dataclass(frozen=True)
class RetentionCandidate:
    backup_set_id: str
    path: str
    reason: str
    size_bytes: int


@dataclass(frozen=True)
class RetentionPlan:
    enabled: bool
    generated_at: str
    candidates: tuple[RetentionCandidate, ...]
    retained: tuple[str, ...]
    freed_bytes: int
    warnings: tuple[str, ...]

    @property
    def count(self) -> int:
        return len(self.candidates)


def confirmation_phrase_for_retention(count: int) -> str:
    return f"DELETE {count} BACKUP SETS"


def is_valid_retention_confirmation(count: int, confirmation: str) -> bool:
    return confirmation == confirmation_phrase_for_retention(count)


def _load_manifest(path: Path) -> BackupSetManifest | None:
    manifest_path = path / MANIFEST_NAME
    if not path.is_dir() or not manifest_path.is_file():
        return None
    try:
        return BackupSetManifest.model_validate_json(manifest_path.read_bytes())
    except Exception:  # noqa: BLE001 - an unreadable set is ignored, never deleted
        return None


class RetentionService:
    """Builds retention plans and performs quarantine-based safe deletion."""

    def __init__(
        self,
        *,
        operations_dir: Path | None = None,
        log: OperationsLog | None = None,
        notifications: NotificationStore | None = None,
        locks: OperationLockRegistry | None = None,
    ) -> None:
        base = Path(operations_dir or settings.backup_operations_dir)
        self.operations_dir = base
        self.log = log or OperationsLog(base / "operations.jsonl")
        self.notifications = notifications or NotificationStore(
            base / "notifications.jsonl",
            settings.operational_notification_dedup_seconds,
        )
        self.locks = locks or OperationLockRegistry(base / "locks")

    def _inventory(
        self, root: Path
    ) -> list[tuple[Path, BackupSetManifest]]:
        root = Path(root)
        items: list[tuple[Path, BackupSetManifest]] = []
        if not root.is_dir():
            return items
        for child in sorted(root.iterdir()):
            if child.name.startswith("."):
                continue
            manifest = _load_manifest(child)
            if manifest is not None:
                items.append((child, manifest))
        items.sort(key=lambda item: item[1].created_at)
        return items

    def plan(
        self,
        root: Path,
        policy: RetentionPolicy,
        *,
        now: datetime | None = None,
        in_use_ids: frozenset[str] = frozenset(),
        unfinished_ids: frozenset[str] = frozenset(),
    ) -> RetentionPlan:
        now = now or datetime.now(UTC)
        inventory = self._inventory(root)
        all_ids = [manifest.backup_set_id for _path, manifest in inventory]
        generated_at = now.isoformat()

        if not policy.enabled:
            return RetentionPlan(
                enabled=False,
                generated_at=generated_at,
                candidates=(),
                retained=tuple(all_ids),
                freed_bytes=0,
                warnings=("retention_disabled",),
            )

        warnings: list[str] = []
        # The newest verified set is always protected.
        protected: set[str] = set()
        for _path, manifest in reversed(inventory):
            if manifest.status == BACKUP_SET_VERIFIED:
                protected.add(manifest.backup_set_id)
                break

        # Newest ``min_count`` sets are always retained.
        newest_ids = [m.backup_set_id for _p, m in reversed(inventory)][
            : policy.min_count
        ]
        protected.update(newest_ids)
        protected.update(in_use_ids)
        protected.update(unfinished_ids)

        candidates: dict[str, RetentionCandidate] = {}

        def add_candidate(path: Path, manifest: BackupSetManifest, reason: str) -> None:
            if manifest.backup_set_id in protected:
                return
            candidates[manifest.backup_set_id] = RetentionCandidate(
                backup_set_id=manifest.backup_set_id,
                path=str(path),
                reason=reason,
                size_bytes=manifest.total_size_bytes,
            )

        if policy.max_age_days is not None:
            cutoff = now - timedelta(days=policy.max_age_days)
            for path, manifest in inventory:
                if manifest.created_at < cutoff:
                    add_candidate(path, manifest, "max_age")

        if policy.max_storage_bytes is not None:
            retained_size = sum(
                manifest.total_size_bytes
                for _path, manifest in inventory
                if manifest.backup_set_id not in candidates
            )
            for path, manifest in inventory:
                if retained_size <= policy.max_storage_bytes:
                    break
                if manifest.backup_set_id in candidates:
                    continue
                if manifest.backup_set_id in protected:
                    continue
                add_candidate(path, manifest, "max_storage")
                retained_size -= manifest.total_size_bytes
            if retained_size > policy.max_storage_bytes:
                warnings.append("max_storage_unreachable_without_protected")

        candidate_list = tuple(
            candidates[key]
            for key in sorted(
                candidates,
                key=lambda cid: next(
                    m.created_at
                    for _p, m in inventory
                    if m.backup_set_id == cid
                ),
            )
        )
        retained = tuple(
            manifest.backup_set_id
            for _path, manifest in inventory
            if manifest.backup_set_id not in candidates
        )
        freed = sum(item.size_bytes for item in candidate_list)
        return RetentionPlan(
            enabled=True,
            generated_at=generated_at,
            candidates=candidate_list,
            retained=retained,
            freed_bytes=freed,
            warnings=tuple(warnings),
        )

    def execute(
        self,
        plan: RetentionPlan,
        context: UserContext | None,
        confirmation: str,
        *,
        root: Path,
        now: datetime | None = None,
        in_use_ids: frozenset[str] = frozenset(),
        unfinished_ids: frozenset[str] = frozenset(),
    ) -> dict[str, Any]:
        from iso_assistant.services.backup_restore_app_service import require_admin

        require_admin(context)
        now = now or datetime.now(UTC)
        operation_id = str(uuid.uuid4())
        root = Path(root)

        if not plan.enabled:
            raise RetentionError("Retention is not enabled; deletion is forbidden.")
        if not plan.candidates:
            raise RetentionError("No retention candidates to delete.")
        if not is_valid_retention_confirmation(plan.count, confirmation):
            raise RetentionError("Confirmation phrase does not match the plan.")

        # Re-validate every candidate against the current filesystem state.
        inventory = {m.backup_set_id: (p, m) for p, m in self._inventory(root)}
        newest_verified: str | None = None
        for _p, manifest in reversed(self._inventory(root)):
            if manifest.status == BACKUP_SET_VERIFIED:
                newest_verified = manifest.backup_set_id
                break

        for candidate in plan.candidates:
            entry = inventory.get(candidate.backup_set_id)
            if entry is None:
                raise RetentionError("A candidate Backup Set is no longer present.")
            path, manifest = entry
            if manifest.backup_set_id != candidate.backup_set_id:
                raise RetentionError("A candidate Backup Set identity changed.")
            if manifest.status != BACKUP_SET_VERIFIED:
                raise RetentionError("A candidate Backup Set is not verified.")
            if candidate.backup_set_id == newest_verified:
                raise RetentionError("The last verified Backup Set cannot be deleted.")
            if candidate.backup_set_id in in_use_ids:
                raise RetentionError("A candidate Backup Set is in use.")
            if candidate.backup_set_id in unfinished_ids:
                raise RetentionError("A candidate has an unfinished recovery.")
            resolved = Path(os.path.abspath(path))
            if not resolved.is_relative_to(Path(os.path.abspath(root))):
                raise RetentionError("A candidate lies outside the backup root.")

        # Acquire per-set locks (guards against concurrent backup/restore) and a
        # global retention lock before any destructive action.
        acquired: list[str] = []
        try:
            for candidate in plan.candidates:
                if not self.locks.acquire(
                    f"backup_set:{candidate.backup_set_id}", blocking=False
                ):
                    raise RetentionError("A candidate Backup Set is busy.")
                acquired.append(candidate.backup_set_id)
        except Exception:
            for backup_set_id in acquired:
                self.locks.release(f"backup_set:{backup_set_id}")
            raise

        quarantine = root / _QUARANTINE_DIR
        moved: list[tuple[Path, Path]] = []
        try:
            self.log.append(
                "retention_started",
                operation_id=operation_id,
                status="running",
                message="Retention deletion started.",
                actor=context.user_id,
                details={"count": plan.count, "freed_bytes": plan.freed_bytes},
            )
            quarantine.mkdir(parents=True, exist_ok=True)
            stamp = now.strftime("%Y%m%dT%H%M%S%fZ")
            for candidate in plan.candidates:
                source = inventory[candidate.backup_set_id][0]
                target = quarantine / f"{candidate.backup_set_id}-{stamp}"
                os.rename(source, target)
                moved.append((source, target))
            for _source, target in moved:
                shutil.rmtree(target, ignore_errors=True)
        except Exception as exc:
            rollback_errors: list[str] = []
            for source, target in reversed(moved):
                try:
                    if target.exists():
                        os.rename(target, source)
                except OSError:
                    rollback_errors.append(str(target))
            with contextlib.suppress(OSError):
                shutil.rmtree(quarantine, ignore_errors=True)
            for backup_set_id in acquired:
                self.locks.release(f"backup_set:{backup_set_id}")
            self.log.append(
                "retention_failed",
                operation_id=operation_id,
                status="failed",
                message="Retention deletion failed; quarantine rolled back.",
                actor=context.user_id,
                details={"error_code": type(exc).__name__},
            )
            self.notifications.notify(
                "retention_failed",
                status="failed",
                operation_id=operation_id,
                message="Retention deletion failed.",
                dedup_key=f"retention_failed:{operation_id}",
            )
            if rollback_errors:
                raise RetentionError(
                    "Retention failed and rollback was incomplete; manual review required."
                ) from exc
            raise RetentionError("Retention deletion failed; no data was removed.") from exc
        else:
            with contextlib.suppress(OSError):
                shutil.rmtree(quarantine, ignore_errors=True)
            for backup_set_id in acquired:
                self.locks.release(f"backup_set:{backup_set_id}")
            deleted_ids = [c.backup_set_id for c in plan.candidates]
            self.log.append(
                "retention_completed",
                operation_id=operation_id,
                status="succeeded",
                message="Retention deletion completed.",
                actor=context.user_id,
                details={
                    "deleted": deleted_ids,
                    "freed_bytes": plan.freed_bytes,
                },
            )
            self.notifications.notify(
                "retention_completed",
                status="succeeded",
                operation_id=operation_id,
                message="Retention deletion completed.",
                dedup_key=f"retention_completed:{operation_id}",
            )
            return {
                "operation_id": operation_id,
                "status": "succeeded",
                "deleted": deleted_ids,
                "freed_bytes": plan.freed_bytes,
            }


# ---------------------------------------------------------------------------
# Monitoring read model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MonitoringSnapshot:
    scheduler_enabled: bool
    scheduler_admin_enabled: bool
    scheduler_status: str | None
    next_run_at: str | None
    last_run_at: str | None
    success_count: int
    failure_count: int
    total_backups: int
    verified_backups: int
    last_backup_at: str | None
    last_verified_backup_id: str | None
    last_drill_status: str | None
    last_drill_at: str | None
    total_size_bytes: int
    free_bytes: int | None
    retention_enabled: bool
    retention_candidate_count: int
    warnings: tuple[str, ...]


class MonitoringService:
    """Builds a monitoring read model from real service results and the log."""

    def __init__(
        self,
        *,
        operations_dir: Path | None = None,
        log: OperationsLog | None = None,
        locks: OperationLockRegistry | None = None,
    ) -> None:
        base = Path(operations_dir or settings.backup_operations_dir)
        self.operations_dir = base
        self.log = log or OperationsLog(base / "operations.jsonl")
        self.locks = locks or OperationLockRegistry(base / "locks")

    def snapshot(
        self,
        *,
        root: Path | None = None,
        now: datetime | None = None,
    ) -> MonitoringSnapshot:
        root = Path(root or settings.backup_root)
        now = now or datetime.now(UTC)
        scheduler = BackupSchedulerService(
            operations_dir=self.operations_dir, log=self.log, locks=self.locks
        )
        state = scheduler._load_state()
        next_run = schedule_next_run(now, **scheduler._schedule_kwargs())

        inventory = RetentionService(
            operations_dir=self.operations_dir, log=self.log, locks=self.locks
        )._inventory(root)
        total_size = sum(m.total_size_bytes for _p, m in inventory)
        verified = [m for _p, m in inventory if m.status == BACKUP_SET_VERIFIED]
        last_verified = verified[-1] if verified else None

        try:
            free_bytes: int | None = shutil.disk_usage(root).free if root.is_dir() else None
        except OSError:
            free_bytes = None

        records = self.log.read_all()
        drill_records = [r for r in records if r.get("event") == "restore_drill"]
        last_drill = drill_records[-1] if drill_records else None

        retention_plan = RetentionService(
            operations_dir=self.operations_dir, log=self.log, locks=self.locks
        ).plan(root, RetentionPolicy.from_settings(), now=now)

        warnings: list[str] = []
        if not settings.backup_scheduler_admin_enabled:
            warnings.append("scheduler_admin_disabled")
        if not settings.backup_retention_enabled:
            warnings.append("retention_disabled")
        if not settings.restore_drill_enabled:
            warnings.append("restore_drill_disabled")
        if free_bytes is not None and free_bytes < total_size:
            warnings.append("storage_low")
        if last_drill is None:
            warnings.append("no_restore_drill_recorded")
        chain_ok, _broken = self.log.verify_chain()
        if not chain_ok:
            warnings.append("operations_log_chain_broken")

        return MonitoringSnapshot(
            scheduler_enabled=settings.backup_scheduler_enabled,
            scheduler_admin_enabled=settings.backup_scheduler_admin_enabled,
            scheduler_status=state.last_status,
            next_run_at=next_run.isoformat(),
            last_run_at=state.last_run_at,
            success_count=state.success_count,
            failure_count=state.failure_count,
            total_backups=len(inventory),
            verified_backups=len(verified),
            last_backup_at=inventory[-1][1].created_at.isoformat() if inventory else None,
            last_verified_backup_id=(
                last_verified.backup_set_id if last_verified else None
            ),
            last_drill_status=last_drill.get("status") if last_drill else None,
            last_drill_at=last_drill.get("timestamp") if last_drill else None,
            total_size_bytes=total_size,
            free_bytes=free_bytes,
            retention_enabled=settings.backup_retention_enabled,
            retention_candidate_count=retention_plan.count,
            warnings=tuple(warnings),
        )


# ---------------------------------------------------------------------------
# Isolated Restore Drills
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DrillResult:
    operation_id: str
    backup_set_id: str | None
    status: str
    message: str
    artifact_path: str | None
    checks: tuple[str, ...]


class RestoreDrillService:
    """Proves a Backup Set is restorable using only isolated targets.

    The drill always performs a real isolated restore via ``RestoreStagingService``
    (files copied, database opened, integrity/foreign-key/schema/reference
    checks). When a trusted administrator context is supplied (manual drill), it
    additionally runs the full ``RestoreActivationService`` against *isolated*
    targets to exercise the complete move path. Live database, upload, and export
    paths are never used as drill targets. Automatic (system) drills run the
    staging verification only, because activation requires an authenticated
    administrator; this limitation is documented.
    """

    def __init__(
        self,
        *,
        operations_dir: Path | None = None,
        log: OperationsLog | None = None,
        notifications: NotificationStore | None = None,
        locks: OperationLockRegistry | None = None,
        drill_root: Path | None = None,
    ) -> None:
        base = Path(operations_dir or settings.backup_operations_dir)
        self.operations_dir = base
        self.log = log or OperationsLog(base / "operations.jsonl")
        self.notifications = notifications or NotificationStore(
            base / "notifications.jsonl",
            settings.operational_notification_dedup_seconds,
        )
        self.locks = locks or OperationLockRegistry(base / "locks")
        self.drill_root = Path(drill_root or settings.restore_drill_root)

    def _latest_verified(self, root: Path) -> Path | None:
        inventory = RetentionService(
            operations_dir=self.operations_dir, log=self.log, locks=self.locks
        )._inventory(root)
        for path, manifest in reversed(inventory):
            if manifest.status == BACKUP_SET_VERIFIED:
                return path
        return None

    def run(
        self,
        context: UserContext | None,
        *,
        backup_set: Path | None = None,
        system: bool = False,
        now: datetime | None = None,
    ) -> DrillResult:
        from iso_assistant.services.backup_restore_app_service import require_admin

        if not system:
            require_admin(context)
        now = now or datetime.now(UTC)
        operation_id = str(uuid.uuid4())

        if not self.locks.acquire("restore_drill", blocking=False):
            raise DrillError("A Restore Drill is already running.")
        try:
            return self._run_locked(
                context, operation_id, backup_set, system, now
            )
        finally:
            self.locks.release("restore_drill")

    def _run_locked(
        self,
        context: UserContext | None,
        operation_id: str,
        backup_set: Path | None,
        system: bool,
        now: datetime,
    ) -> DrillResult:
        from iso_assistant.services.restore_activation_service import (
            RestoreActivationRequest,
            RestoreActivationService,
        )
        from iso_assistant.services.restore_staging_service import (
            RESTORE_STAGED_VERIFIED,
            RestoreRequest,
            RestoreStagingService,
        )

        source = Path(backup_set) if backup_set is not None else self._latest_verified(
            settings.backup_root
        )
        if source is None:
            message = "No verified Backup Set is available for a Restore Drill."
            self._record(
                operation_id, None, "failed", message, system, now
            )
            return DrillResult(
                operation_id, None, "failed", message, None, ()
            )

        artifact_root = self.drill_root / f"drill-{operation_id}"
        db_target = artifact_root / "live.db"
        uploads = artifact_root / "uploads"
        exports = artifact_root / "exports"
        staging_parent = artifact_root / "staging"
        safety_parent = artifact_root / "safety"
        journal = artifact_root / "journal.jsonl"
        for directory in (
            artifact_root,
            uploads,
            exports,
            staging_parent,
            safety_parent,
        ):
            directory.mkdir(parents=True, exist_ok=True)

        checks: list[str] = []
        staged = None
        backup_set_id: str | None = None
        try:
            staged = RestoreStagingService().stage(
                RestoreRequest(
                    source_backup_set=source,
                    database_target=db_target,
                    upload_target=uploads,
                    export_target=exports,
                    staging_parent=staging_parent,
                    operator_confirmed=True,
                ),
                user_context=None if system else context,
            )
            backup_set_id = staged.backup_set_id
            checks.append(f"staging:{staged.status}")
            if staged.status != RESTORE_STAGED_VERIFIED:
                raise DrillError("Isolated staging verification failed.")

            if not system and context is not None:
                # Use an isolated engine bound to the drill database so the
                # activation safety Backup Set snapshots the isolated live DB,
                # never the real application database.
                from sqlalchemy import create_engine

                from iso_assistant.db.connection import Base

                isolated_engine = create_engine(f"sqlite:///{db_target}")
                Base.metadata.create_all(isolated_engine)
                try:
                    activation = RestoreActivationService(
                        engine=isolated_engine
                    ).activate(
                        RestoreActivationRequest(
                            source_backup_set=source,
                            staged_restore_path=Path(staged.staging_path),
                            database_target=db_target,
                            upload_target=uploads,
                            export_target=exports,
                            staging_parent=staging_parent,
                            safety_backup_parent=safety_parent,
                            journal_path=journal,
                            user_context=context,
                            maintenance_confirmed=True,
                            confirmation_text=(
                                f"RESTORE {staged.backup_set_id or ''}"
                            ),
                            backup_set_id=staged.backup_set_id or "",
                        )
                    )
                finally:
                    isolated_engine.dispose()
                checks.append(f"activation:{activation.status}")
                if activation.status != "restore_completed":
                    raise DrillError("Isolated activation did not complete.")
        except Exception as exc:  # noqa: BLE001 - drill records safe results
            message = f"Restore Drill failed: {type(exc).__name__}."
            self._record(
                operation_id,
                backup_set_id,
                "failed",
                message,
                system,
                now,
                artifact=str(artifact_root),
                checks=tuple(checks),
            )
            self.notifications.notify(
                "restore_drill_failed",
                status="failed",
                operation_id=operation_id,
                message=message,
                dedup_key=f"restore_drill_failed:{operation_id}",
            )
            # Keep artifacts for investigation on failure.
            return DrillResult(
                operation_id,
                backup_set_id,
                "failed",
                message,
                str(artifact_root),
                tuple(checks),
            )

        # Success: remove temporary drill artifacts.
        shutil.rmtree(artifact_root, ignore_errors=True)
        message = "Restore Drill completed; Backup Set is restorable."
        self._record(
            operation_id,
            backup_set_id,
            "succeeded",
            message,
            system,
            now,
            checks=tuple(checks),
        )
        self.notifications.notify(
            "restore_drill_completed",
            status="succeeded",
            operation_id=operation_id,
            backup_set_id=backup_set_id,
            message=message,
            dedup_key=f"restore_drill_completed:{operation_id}",
        )
        return DrillResult(
            operation_id,
            backup_set_id,
            "succeeded",
            message,
            None,
            tuple(checks),
        )

    def _record(
        self,
        operation_id: str,
        backup_set_id: str | None,
        status: str,
        message: str,
        system: bool,
        now: datetime,
        *,
        artifact: str | None = None,
        checks: tuple[str, ...] = (),
    ) -> None:
        self.log.append(
            "restore_drill",
            operation_id=operation_id,
            status=status,
            message=message,
            backup_set_id=backup_set_id,
            actor="scheduler" if system else "administrator",
            details={
                "timestamp": now.isoformat(),
                "artifact_path": artifact,
                "checks": list(checks),
                "mode": "system" if system else "manual",
            },
        )
```

## `src/iso_assistant/automation/tasks/iso27001/backup.py`

```
"""ISO 27001 scheduled Backup task handler (Stage 5.3).

This is the single Automation Engine task that creates a Backup Set. It contains
no scheduling, retention, or RBAC logic: the scheduler decides *when* to run and
the application service enforces *who* may run. The handler only:

* reads the server-side configuration (backup root, upload/export roots);
* delegates all backup business rules, hashing, verification, and atomic
  publication to the existing :class:`BackupSetService`;
* returns a typed, JSON-serialisable output model.

The handler is a pure function with respect to the Automation Core contract. It
never starts workflows, never performs authorization, and never touches the
network. It is invoked through the existing ``SequentialWorkflowExecutor`` so no
parallel task queue is introduced.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from iso_assistant.automation.contracts import ExecutionContext, TaskMetadata
from iso_assistant.config import settings


class BackupTaskInput(BaseModel):
    """Input for the scheduled/manual Backup task.

    ``destination_name`` is a single path component (no separators) resolved
    under the configured backup root. When omitted a timestamp-based name is
    generated. ``offline_confirmed`` is asserted by the scheduler policy and is
    never derived from untrusted workflow data.
    """

    destination_name: str | None = Field(
        default=None,
        description="Optional single path component under the backup root",
    )
    offline_confirmed: bool = Field(
        default=True,
        description="Operator/scheduler offline assertion (not a write gate)",
    )

    model_config = {"extra": "forbid"}


class BackupTaskOutput(BaseModel):
    """Output from a Backup task execution."""

    backup_set_id: str = Field(description="Identifier of the created Backup Set")
    backup_set_name: str = Field(description="Directory name of the Backup Set")
    status: str = Field(description="Backup Set status after creation")
    file_count: int = Field(description="Number of copied files")
    total_size_bytes: int = Field(description="Total Backup Set size in bytes")
    database_snapshot_status: str = Field(
        description="Embedded database snapshot status"
    )

    model_config = {"extra": "forbid"}


def _resolve_destination(destination_name: str | None) -> Path:
    root = Path(settings.backup_root)
    if destination_name is None:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        return root / f"backup-{stamp}"
    name = destination_name.strip()
    if (
        not name
        or "/" in name
        or "\\" in name
        or ":" in name
        or name in {".", ".."}
        or Path(name).is_absolute()
    ):
        raise ValueError("destination_name must be a single safe path component.")
    return root / name


def backup_create_handler(
    context: ExecutionContext, input_model: BackupTaskInput
) -> BackupTaskOutput:
    """Create a verified Backup Set via the existing BackupSetService."""

    from iso_assistant.db.connection import engine
    from iso_assistant.services.backup_set_service import BackupSetService

    destination = _resolve_destination(input_model.destination_name)
    destination.parent.mkdir(parents=True, exist_ok=True)
    result = BackupSetService().create(
        engine=engine,
        destination=destination,
        offline_confirmed=bool(input_model.offline_confirmed),
        upload_dir=settings.upload_dir,
        export_dir=settings.export_dir,
    )
    return BackupTaskOutput(
        backup_set_id=result.backup_set_id,
        backup_set_name=result.backup_set_name,
        status=result.status,
        file_count=result.file_count,
        total_size_bytes=result.total_size_bytes,
        database_snapshot_status=result.database_snapshot_status,
    )


BACKUP_TASK_METADATA = TaskMetadata(
    task_type="iso27001.backup_create",
    version="1.0.0",
    name="Scheduled Backup",
    description=(
        "Creates a verified directory-based Backup Set via the existing "
        "BackupSetService. Invoked by the Backup scheduler or an administrator."
    ),
    input_schema=BackupTaskInput,
    output_schema=BackupTaskOutput,
    required_permissions=["RESTORE_EXECUTE"],
    retry_policy=None,
    handler=backup_create_handler,
)
```

## `src/iso_assistant/automation/tasks/iso27001/__init__.py`

```
"""ISO 27001 domain task handlers."""

from .backup import (
    BACKUP_TASK_METADATA,
    BackupTaskInput,
    BackupTaskOutput,
    backup_create_handler,
)
from .document_analysis import (
    DOCUMENT_ANALYSIS_METADATA,
    DocumentAnalysisInput,
    DocumentAnalysisOutput,
    DocumentAnalyzer,
    DocumentFinding,
    FindingType,
    analyze_document_handler,
    register_analyzer,
)
from .document_chunk import DocumentChunk, DocumentChunkBatch
from .document_extraction import (
    DOCUMENT_EXTRACTION_METADATA,
    DocumentExtractionInput,
    DocumentExtractionOutput,
    extract_document_handler,
)
from .document_text_chunking import (
    DOCUMENT_TEXT_CHUNKING_METADATA,
    DocumentTextChunkingInput,
    DocumentTextChunkingOutput,
    chunk_document_text,
)
from .document_text_preparation import (
    DOCUMENT_TEXT_PREPARATION_METADATA,
    DocumentTextPreparationInput,
    DocumentTextPreparationOutput,
    prepare_document_text,
)

__all__ = [
    "BACKUP_TASK_METADATA",
    "DOCUMENT_ANALYSIS_METADATA",
    "DOCUMENT_EXTRACTION_METADATA",
    "DOCUMENT_TEXT_CHUNKING_METADATA",
    "DOCUMENT_TEXT_PREPARATION_METADATA",
    "BackupTaskInput",
    "BackupTaskOutput",
    "DocumentAnalysisInput",
    "DocumentAnalysisOutput",
    "DocumentAnalyzer",
    "DocumentChunk",
    "DocumentChunkBatch",
    "DocumentExtractionInput",
    "DocumentExtractionOutput",
    "DocumentFinding",
    "DocumentTextChunkingInput",
    "DocumentTextChunkingOutput",
    "DocumentTextPreparationInput",
    "DocumentTextPreparationOutput",
    "FindingType",
    "analyze_document_handler",
    "backup_create_handler",
    "chunk_document_text",
    "extract_document_handler",
    "prepare_document_text",
    "register_analyzer",
]
```

## `src/iso_assistant/automation/bootstrap.py`

```
# -*- coding: utf-8 -*-
"""Bootstrap utilities for the Automation Core.

Provides a convenient way to create a default :class:`TaskRegistry` populated with all
ISO 27001 task metadata, and a simple ``run_workflow`` helper that validates,
compiles and executes a :class:`WorkflowDefinition`.

The implementation deliberately avoids any side‑effects such as database access,
network calls or LLM client injection – those responsibilities remain within the
individual task handlers.
"""

from __future__ import annotations

from typing import Mapping, Any

from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow.compiler import WorkflowCompiler
from iso_assistant.automation.workflow.validation import WorkflowValidator
from iso_assistant.automation.execution.sequential_executor import SequentialWorkflowExecutor
from iso_assistant.automation.execution import InputResolver
from iso_assistant.automation.contracts import ExecutionContext

# Import all ISO 27001 task metadata constants.  The LLM‑based analyzer is *not*
# imported because it requires an external ``LLMClient`` which is outside the
# scope of the bootstrap.
from iso_assistant.automation.tasks.iso27001 import (
    BACKUP_TASK_METADATA,
    DOCUMENT_ANALYSIS_METADATA,
    DOCUMENT_EXTRACTION_METADATA,
    DOCUMENT_TEXT_CHUNKING_METADATA,
    DOCUMENT_TEXT_PREPARATION_METADATA,
)

__all__ = [
    "create_default_registry",
    "create_runtime",
    "run_workflow",
]


def create_default_registry() -> TaskRegistry:
    """Instantiate a fresh :class:`TaskRegistry` and register all built‑in ISO 27001 tasks.

    The function registers the four production task metadata objects that have
    no external dependencies.  It returns the populated registry instance.
    """
    registry = TaskRegistry()
    # Register each metadata constant.  Duplicate registration would raise
    # ``DuplicateTaskError`` – the function is intended to be called on a brand‑
    # new registry, so this should never happen.
    for meta in (
        BACKUP_TASK_METADATA,
        DOCUMENT_ANALYSIS_METADATA,
        DOCUMENT_EXTRACTION_METADATA,
        DOCUMENT_TEXT_CHUNKING_METADATA,
        DOCUMENT_TEXT_PREPARATION_METADATA,
    ):
        registry.register(meta)
    return registry


def create_runtime() -> tuple[WorkflowValidator, WorkflowCompiler, SequentialWorkflowExecutor]:
    """Create a validator, compiler and executor that share a common registry.

    Returns a three‑tuple ``(validator, compiler, executor)``.  The executor is
    instantiated with the default :class:`InputResolver`.
    """
    registry = create_default_registry()
    validator = WorkflowValidator(registry)
    compiler = WorkflowCompiler(registry)
    executor = SequentialWorkflowExecutor(registry, input_resolver=InputResolver())
    return validator, compiler, executor


def run_workflow(
    definition: Any,
    context: ExecutionContext,
    external_inputs: Mapping[str, Any] | None = None,
) -> Any:
    """Validate, compile and execute a workflow definition.

    Parameters
    ----------
    definition:
        An instance of :class:`iso_assistant.automation.workflow.models.WorkflowDefinition`.
    context:
        The :class:`ExecutionContext` for the run – contains run identifiers.
    external_inputs:
        Optional mapping of external input keys to runtime values.  Forwarded to
        the executor unchanged.

    Returns
    -------
    ExecutionResult
        The result produced by :class:`SequentialWorkflowExecutor.execute`.
    """
    # Validation – ``WorkflowValidator.validate`` returns a ``ValidationResult``
    # that includes a deterministic execution order.
    validator = WorkflowValidator(create_default_registry())
    validator.validate(definition)  # will raise if invalid

    # Compilation – may raise ``WorkflowCompilationError`` on validation failure.
    compiler = WorkflowCompiler(create_default_registry())
    compiled_plan = compiler.compile(definition)

    # Execution – using a fresh executor tied to the same registry.
    executor = SequentialWorkflowExecutor(create_default_registry())
    return executor.execute(compiled_plan, context, external_inputs)
```

## `src/iso_assistant/config.py`

```
"""Application configuration module.

Defines strongly-typed configuration settings using Pydantic Settings,
supporting loading from environment variables, .env files, and runtime overrides.
"""

from pathlib import Path

from pydantic import AliasChoices, Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class DatabaseConfigurationError(RuntimeError):
    """Raised when database configuration cannot initialize the SQLAlchemy engine."""


class Settings(BaseSettings):
    """Global application settings and security thresholds."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # General
    app_name: str = Field(
        default="AI ISO 27001 Compliance Assistant",
        description="Application display name",
    )
    debug: bool = Field(
        default=False, description="Enable debug mode and verbose logging"
    )
    log_level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)",
    )
    log_format: str = Field(
        default="text", description="Operational logging format (text or json)"
    )

    # Storage & Persistence (SQLite initial database)
    database_url: str = Field(
        default=f"sqlite:///{BASE_DIR}/data/app.db",
        min_length=1,
        description="SQLAlchemy database connection URI (SQLite default)",
    )
    upload_dir: Path = Field(
        default=BASE_DIR / "data" / "uploads",
        description="Local directory for temporary or persistent storage of uploaded files",
    )
    export_dir: Path = Field(
        default=BASE_DIR / "data" / "exports",
        description="Local directory for generated assessment report export artifacts",
    )
    standards_dir: Path = Field(
        default=BASE_DIR / "data" / "standards",
        description="Directory containing non-copyrighted structural standard references",
    )
    backup_root: Path = Field(
        default=BASE_DIR / "data" / "backups",
        description="Root directory that contains Backup Sets",
    )
    restore_staging_parent: Path = Field(
        default=BASE_DIR / "data" / "restore-staging",
        description="Parent directory for isolated restore staging candidates",
    )
    restore_safety_backup_parent: Path = Field(
        default=BASE_DIR / "data" / "restore-safety",
        description="Parent directory for pre-activation safety Backup Sets",
    )
    restore_recovery_journal: Path = Field(
        default=BASE_DIR / "data" / "restore-journal.jsonl",
        description="External append-only recovery journal path",
    )

    # Backup & Restore Operational Readiness (Stage 5.3)
    # All automation is disabled by default. Enabling scheduling, retention or
    # drills requires explicit administrative configuration; the application
    # never deletes backups or runs drills implicitly.
    backup_operations_dir: Path = Field(
        default=BASE_DIR / "data" / "operations",
        description="Directory for the append-only operations log, scheduler "
        "state, notifications, and inter-process operation locks",
    )
    backup_scheduler_enabled: bool = Field(
        default=False,
        description="Enable the Backup scheduler tick (still requires "
        "BACKUP_SCHEDULER_ADMIN_ENABLED to actually run)",
    )
    backup_scheduler_admin_enabled: bool = Field(
        default=False,
        description="Explicit administrative approval for automatic Backup. "
        "This is an operator assertion, not a technical write/quiescence gate.",
    )
    backup_schedule: str = Field(
        default="daily",
        description="Backup schedule frequency: 'daily' or 'weekly'",
    )
    backup_schedule_time: str = Field(
        default="02:00",
        description="Backup time of day in HH:MM (24h), interpreted in BACKUP_TIMEZONE",
    )
    backup_schedule_weekday: int = Field(
        default=0,
        ge=0,
        le=6,
        description="Weekday for weekly schedule (0=Monday .. 6=Sunday)",
    )
    backup_timezone: str = Field(
        default="UTC",
        description="IANA timezone name used for schedule evaluation",
    )
    backup_retention_enabled: bool = Field(
        default=False,
        description="Enable retention evaluation. When disabled, automatic "
        "deletion is forbidden.",
    )
    backup_retention_min_count: int = Field(
        default=3,
        ge=1,
        description="Minimum number of Backup Sets always retained",
    )
    backup_retention_max_age_days: int | None = Field(
        default=None,
        ge=1,
        description="Optional maximum Backup Set age in days (None disables age limit)",
    )
    backup_retention_max_storage_bytes: int | None = Field(
        default=None,
        ge=1,
        description="Optional maximum total Backup Set storage in bytes (None disables)",
    )
    restore_drill_enabled: bool = Field(
        default=False,
        description="Enable scheduled Restore Drills (manual drills remain available)",
    )
    restore_drill_interval_hours: int = Field(
        default=168,
        ge=1,
        description="Minimum interval between automatic Restore Drills in hours",
    )
    restore_drill_root: Path = Field(
        default=BASE_DIR / "data" / "restore-drills",
        description="Parent directory for isolated Restore Drill artifacts",
    )
    operational_notification_enabled: bool = Field(
        default=True,
        description="Enable internal operational notifications for administrators",
    )
    operational_notification_dedup_seconds: int = Field(
        default=3600,
        ge=0,
        description="Deduplication window in seconds for identical notifications",
    )

    # File Upload Security Settings
    max_file_size_bytes: int = Field(
        default=25 * 1024 * 1024,  # 25 MB
        gt=0,
        description="Maximum allowed upload file size in bytes",
    )
    allowed_extensions: tuple[str, ...] = Field(
        default=(".pdf", ".docx", ".xlsx"),
        description="Permitted document file extensions",
    )
    allowed_mime_types: tuple[str, ...] = Field(
        default=(
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        description="Permitted MIME types verified against file headers",
    )

    # AI / LLM Configuration (Optional & Configurable)
    llm_provider: str = Field(
        default="mock",
        validation_alias=AliasChoices("AI_PROVIDER", "LLM_PROVIDER", "llm_provider"),
        description=(
            "Active AI provider backend. Supported: 'mock' (explicit test/local mode) and 'ollama'. "
            "Unsupported providers fail closed."
        ),
    )
    llm_model: str = Field(
        default="mock-audit-v1",
        validation_alias=AliasChoices("OLLAMA_MODEL", "LLM_MODEL", "llm_model"),
        description="Model identifier to invoke for the configured provider",
    )
    llm_temperature: float = Field(
        default=0.1,
        ge=0.0,
        description="Sampling temperature for deterministic audit output",
    )
    llm_request_timeout: int = Field(
        default=60,
        gt=0,
        description="Legacy LLM request timeout (seconds); retained for compatibility",
    )

    # Local Authentication & Session Policy
    auth_password_min_length: int = Field(
        default=12,
        ge=8,
        description="Minimum accepted password length for local accounts",
    )
    auth_password_max_length: int = Field(
        default=128,
        ge=1,
        description="Maximum accepted password length; bounds input processing cost",
    )
    auth_max_failed_logins: int = Field(
        default=5,
        ge=1,
        description="Consecutive failed local logins before the account is locked",
    )
    auth_lockout_minutes: int = Field(
        default=15,
        ge=1,
        description="Duration of the local login lockout window",
    )
    auth_session_ttl_minutes: int = Field(
        default=720,
        ge=1,
        description="Lifetime of a newly issued server-side auth session",
    )
    auth_argon2_time_cost: int = Field(
        default=3, ge=1, description="Argon2id time cost"
    )
    auth_argon2_memory_cost_kib: int = Field(
        default=64 * 1024,
        ge=8,
        description="Argon2id memory cost in KiB",
    )
    auth_argon2_parallelism: int = Field(
        default=2, ge=1, description="Argon2id parallelism lanes"
    )
    auth_argon2_hash_len: int = Field(
        default=32, ge=16, description="Argon2id output length in bytes"
    )
    auth_argon2_salt_len: int = Field(
        default=16, ge=8, description="Argon2id salt length in bytes"
    )

    # Provider Credentials / Endpoints (Optional unless required by selected provider)
    openai_api_key: str | None = Field(
        default=None, description="OpenAI API Key (unsupported provider in this build)"
    )
    gemini_api_key: str | None = Field(
        default=None,
        description="Google Gemini API Key (unsupported provider in this build)",
    )
    anthropic_api_key: str | None = Field(
        default=None,
        description="Anthropic API Key (unsupported provider in this build)",
    )
    ollama_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OLLAMA_BASE_URL", "ollama_base_url"),
        description="Ollama server base URL, e.g. http://192.168.1.100:11434",
    )
    ollama_connect_timeout: float = Field(
        default=10.0,
        gt=0,
        validation_alias=AliasChoices(
            "OLLAMA_CONNECT_TIMEOUT", "ollama_connect_timeout"
        ),
        description="Ollama HTTP connect timeout in seconds",
    )
    ollama_read_timeout: float = Field(
        default=180.0,
        gt=0,
        validation_alias=AliasChoices("OLLAMA_READ_TIMEOUT", "ollama_read_timeout"),
        description="Ollama HTTP read/write timeout in seconds",
    )
    azure_openai_endpoint: str | None = Field(
        default=None,
        description="Azure OpenAI Endpoint (unsupported provider in this build)",
    )
    azure_openai_api_key: str | None = Field(
        default=None,
        description="Azure OpenAI Key (unsupported provider in this build)",
    )

    @field_validator("auth_password_max_length")
    @classmethod
    def _validate_password_length_order(cls, value: int, info: ValidationInfo) -> int:
        min_length = info.data.get("auth_password_min_length")
        if min_length is not None and value < min_length:
            raise ValueError(
                "AUTH_PASSWORD_MAX_LENGTH must be greater than or equal to "
                "AUTH_PASSWORD_MIN_LENGTH."
            )
        return value

    @field_validator("backup_schedule")
    @classmethod
    def _validate_backup_schedule(cls, value: str) -> str:
        normalized = (value or "").strip().lower()
        if normalized not in {"daily", "weekly"}:
            raise ValueError("BACKUP_SCHEDULE must be 'daily' or 'weekly'.")
        return normalized

    @field_validator("backup_schedule_time")
    @classmethod
    def _validate_backup_schedule_time(cls, value: str) -> str:
        text = (value or "").strip()
        parts = text.split(":")
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            raise ValueError("BACKUP_SCHEDULE_TIME must be in HH:MM (24h) format.")
        hour, minute = int(parts[0]), int(parts[1])
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError("BACKUP_SCHEDULE_TIME must be a valid 24h time.")
        return f"{hour:02d}:{minute:02d}"

    @field_validator("backup_timezone")
    @classmethod
    def _validate_backup_timezone(cls, value: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        name = (value or "").strip()
        if not name:
            raise ValueError("BACKUP_TIMEZONE must be a non-empty IANA timezone name.")
        try:
            ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(
                f"BACKUP_TIMEZONE {value!r} is not a valid IANA timezone."
            ) from None
        return name


settings = Settings()
```

## `src/iso_assistant/services/backup_restore_app_service.py`

```
"""Application-service adapter for the Backup & Restore web workspace.

This is the only entry point the Streamlit UI uses. It is fail-closed: every
method requires a trusted administrator ``UserContext`` and delegates all
business rules, path-safety, verification, RBAC, and journaling to the existing
Backup Set, Restore Staging, and Restore Activation services. The UI never
touches SQLite or the filesystem directly.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from iso_assistant.config import settings
from iso_assistant.constants import Permission, UserRole
from iso_assistant.domain_config import UserContext
from iso_assistant.services.backup_set_service import (
    BACKUP_SET_VERIFIED,
    MANIFEST_NAME,
    BackupSetManifest,
    BackupSetService,
    BackupSetVerificationService,
)
from iso_assistant.services.restore_activation_service import (
    RestoreActivationRequest,
    RestoreActivationService,
    inspect_recovery,
)
from iso_assistant.services.restore_staging_service import (
    RestoreRequest,
    RestoreStagingService,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

_ACTIVATION_LOCKS: dict[str, threading.Lock] = {}
_ACTIVATION_LOCKS_GUARD = threading.Lock()


class BackupRestoreAccessError(PermissionError):
    """Raised when the caller is not a trusted administrator."""


@dataclass(frozen=True)
class BackupSummary:
    backup_set_id: str
    created_at: str
    status: str
    file_count: int
    total_size_bytes: int
    path: str


def require_admin(context: UserContext | None) -> UserContext:
    """Fail-closed administrator guard for every web operation."""

    if context is None:
        raise BackupRestoreAccessError("Authentication required.")
    if not context.is_trusted():
        raise BackupRestoreAccessError("A trusted session is required.")
    if context.role != UserRole.ADMINISTRATOR:
        raise BackupRestoreAccessError("Administrator role is required.")
    try:
        context.require_permission(Permission.RESTORE_EXECUTE)
    except PermissionError as exc:
        raise BackupRestoreAccessError(
            "The RESTORE_EXECUTE permission is required."
        ) from exc
    return context


def _safe_path(path: Path) -> Path:
    return Path(os.path.abspath(path.expanduser()))


def create_backup(
    context: UserContext | None,
    engine: Any,
    destination: Path,
    *,
    offline_confirmed: bool,
    upload_dir: Path | None = None,
    export_dir: Path | None = None,
) -> Any:
    require_admin(context)
    if not offline_confirmed:
        raise BackupRestoreAccessError("Offline/maintenance confirmation is required.")
    destination = _safe_path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    return BackupSetService().create(
        engine=engine,
        destination=destination,
        offline_confirmed=True,
        upload_dir=upload_dir,
        export_dir=export_dir,
        user_context=context,
    )


def verify_backup(context: UserContext | None, backup_set: Path) -> Any:
    require_admin(context)
    return BackupSetVerificationService().verify(
        _safe_path(backup_set), user_context=context
    )


def list_backups(context: UserContext | None, root: Path) -> list[BackupSummary]:
    """Read-only inventory of Backup Sets under an allowed root."""

    require_admin(context)
    root = _safe_path(root)
    summaries: list[BackupSummary] = []
    if not root.is_dir():
        return summaries
    for child in sorted(root.iterdir()):
        manifest_path = child / MANIFEST_NAME
        if not child.is_dir() or not manifest_path.is_file():
            continue
        try:
            manifest = BackupSetManifest.model_validate_json(manifest_path.read_bytes())
        except Exception:  # noqa: BLE001 - listing must not fail on a bad set
            logger.warning("Skipping unreadable Backup Set manifest under %s", child)
            continue
        summaries.append(
            BackupSummary(
                backup_set_id=manifest.backup_set_id,
                created_at=manifest.created_at.isoformat(),
                status=manifest.status,
                file_count=manifest.file_count,
                total_size_bytes=manifest.total_size_bytes,
                path=str(child),
            )
        )
    return summaries


def stage_restore(context: UserContext | None, request: RestoreRequest) -> Any:
    require_admin(context)
    request.staging_parent.mkdir(parents=True, exist_ok=True)
    return RestoreStagingService().stage(request, user_context=context)


def _activation_lock(backup_set_id: str) -> threading.Lock:
    with _ACTIVATION_LOCKS_GUARD:
        return _ACTIVATION_LOCKS.setdefault(backup_set_id, threading.Lock())


def activate_restore(
    context: UserContext | None,
    request: RestoreActivationRequest,
    engine: Any,
) -> Any:
    """Activate with a per-Backup-Set guard against double/concurrent runs."""

    require_admin(context)
    lock = _activation_lock(request.backup_set_id)
    if not lock.acquire(blocking=False):
        raise BackupRestoreAccessError(
            "Another activation for this Backup Set is already running."
        )
    service = RestoreActivationService(engine=engine)
    request.staging_parent.mkdir(parents=True, exist_ok=True)
    request.safety_backup_parent.mkdir(parents=True, exist_ok=True)
    request.journal_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        return service.activate(request)
    finally:
        service.engine.dispose()
        lock.release()


def inspect_recovery_state(
    context: UserContext | None,
    journal_path: Path,
    operation_id: str,
    rollback_dir: Path,
    safety_destination: Path,
) -> Any:
    require_admin(context)
    return inspect_recovery(
        _safe_path(journal_path), operation_id, rollback_dir, safety_destination
    )


def confirmation_phrase(backup_set_id: str) -> str:
    return f"RESTORE {backup_set_id}"


def is_valid_confirmation(backup_set_id: str, confirmation: str) -> bool:
    return confirmation == confirmation_phrase(backup_set_id)


def read_manifest(backup_set: Path) -> BackupSetManifest:
    return BackupSetManifest.model_validate_json(
        (_safe_path(backup_set) / MANIFEST_NAME).read_bytes()
    )


def is_verified(result: Any) -> bool:
    return getattr(result, "status", None) == BACKUP_SET_VERIFIED


def journal_operation_id(journal_path: Path) -> str | None:
    path = _safe_path(journal_path)
    if not path.is_file():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if record.get("event") == "activation_started":
            return record.get("operation_id")
    return None


# ---------------------------------------------------------------------------
# Stage 5.3 operational readiness wrappers (fail-closed, service-layer only)
# ---------------------------------------------------------------------------


def operational_snapshot(context: UserContext | None) -> Any:
    from iso_assistant.services.backup_operations_service import MonitoringService

    require_admin(context)
    return MonitoringService().snapshot()


def retention_preview(context: UserContext | None) -> Any:
    from iso_assistant.services.backup_operations_service import (
        RetentionPolicy,
        RetentionService,
    )

    require_admin(context)
    return RetentionService().plan(settings.backup_root, RetentionPolicy.from_settings())


def retention_execute(
    context: UserContext | None, plan: Any, confirmation: str
) -> Any:
    from iso_assistant.services.backup_operations_service import RetentionService

    require_admin(context)
    return RetentionService().execute(
        plan, context, confirmation, root=settings.backup_root
    )


def run_restore_drill(
    context: UserContext | None, backup_set: Path | None = None
) -> Any:
    from iso_assistant.services.backup_operations_service import RestoreDrillService

    require_admin(context)
    return RestoreDrillService().run(context, backup_set=backup_set, system=False)


def scheduler_tick(context: UserContext | None, now: Any = None) -> Any:
    from iso_assistant.services.backup_operations_service import (
        BackupSchedulerService,
    )

    require_admin(context)
    return BackupSchedulerService().tick(now)


def list_notifications(context: UserContext | None) -> list[dict[str, Any]]:
    from iso_assistant.services.backup_operations_service import NotificationStore

    require_admin(context)
    return NotificationStore(
        settings.backup_operations_dir / "notifications.jsonl",
        settings.operational_notification_dedup_seconds,
    ).read_all()


def retention_confirmation_phrase(count: int) -> str:
    from iso_assistant.services.backup_operations_service import (
        confirmation_phrase_for_retention,
    )

    return confirmation_phrase_for_retention(count)


def is_valid_retention_confirmation(count: int, confirmation: str) -> bool:
    from iso_assistant.services.backup_operations_service import (
        is_valid_retention_confirmation as _valid,
    )

    return _valid(count, confirmation)
```

## `ui/backup_restore.py`

```
"""Administrative Backup & Restore web workspace (Stage 5.2).

Presentation only. Every operation is delegated to
``backup_restore_app_service`` (fail-closed RBAC) and the existing Backup Set,
Restore Staging, and Restore Activation services. The UI never opens SQLite,
copies files, computes hashes, or interprets the recovery journal itself.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from iso_assistant.config import settings
from iso_assistant.services import backup_restore_app_service as app
from iso_assistant.services.restore_activation_service import RestoreActivationRequest
from iso_assistant.services.restore_staging_service import RestoreRequest
from ui.auth import TrustedSession

_MAINTENANCE_WARNING = (
    "Подтверждение является заявлением оператора. Приложение не обнаруживает "
    "автоматически все процессы, которые могут изменять базу данных или файлы. "
    "Технический write gate отсутствует."
)
_ATOMICITY_WARNING = (
    "Активация восстановления изменяет рабочую базу данных и файловые ресурсы. "
    "Операция не является глобально атомарной между SQLite и файловой системой. "
    "В случае сбоя может потребоваться ручное восстановление по журналу."
)
_AMBIGUOUS_WARNING = (
    "Автоматическое продолжение запрещено. Не выполняйте destructive операции "
    "до ручного анализа состояния файловой системы и журнала."
)


def _engine():
    from iso_assistant.db.connection import engine

    return engine


def _render_backup_management(context) -> None:
    st.subheader("Backup Management")
    st.warning(_MAINTENANCE_WARNING)
    with st.form("backup_create_form"):
        destination = st.text_input(
            "Backup Set destination", value=str(settings.backup_root)
        )
        offline = st.checkbox("I confirm the application is offline/quiescent")
        submitted = st.form_submit_button("Create Backup Set", type="primary")
    if submitted:
        if not offline:
            st.error("Offline/maintenance confirmation is required.")
        else:
            try:
                result = app.create_backup(
                    context,
                    _engine(),
                    Path(destination),
                    offline_confirmed=True,
                    upload_dir=settings.upload_dir,
                    export_dir=settings.export_dir,
                )
            except Exception:  # noqa: BLE001 - safe UI error
                st.error("Backup creation failed. See the service log for details.")
            else:
                st.success(f"Backup Set created: {result.backup_set_id}")
                st.write(f"Status: {result.status}")
                st.write(
                    f"Files: {result.file_count} ({result.total_size_bytes} bytes)"
                )

    st.divider()
    st.subheader("Available Backup Sets")
    try:
        summaries = app.list_backups(context, settings.backup_root)
    except Exception:  # noqa: BLE001
        summaries = []
    if not summaries:
        st.info("No Backup Sets found under the configured backup root.")
        return
    options = [s.backup_set_id for s in summaries]
    selected = st.selectbox("Select a Backup Set", options)
    summary = next(s for s in summaries if s.backup_set_id == selected)
    st.write(
        f"Created: {summary.created_at} | Status: {summary.status} | "
        f"Files: {summary.file_count} ({summary.total_size_bytes} bytes)"
    )
    if st.button("Verify selected Backup Set"):
        try:
            result = app.verify_backup(context, Path(summary.path))
        except Exception:  # noqa: BLE001
            st.error("Verification failed. See the service log for details.")
        else:
            st.write(f"Verification status: {result.status}")
            for check in result.checks:
                st.write(f"[{check.status}] {check.name}: {check.summary}")
            for warning in result.warnings:
                st.warning(warning)


def _render_restore_workspace(context) -> None:
    st.subheader("Restore Workspace")
    try:
        summaries = app.list_backups(context, settings.backup_root)
    except Exception:  # noqa: BLE001
        summaries = []
    if not summaries:
        st.info("No Backup Sets available to restore.")
        return
    options = [s.backup_set_id for s in summaries]
    selected = st.selectbox("Backup Set to restore", options, key="restore_backup")
    summary = next(s for s in summaries if s.backup_set_id == selected)

    with st.form("restore_stage_form"):
        database_target = st.text_input("Target database", value="")
        upload_target = st.text_input("Target uploads", value=str(settings.upload_dir))
        export_target = st.text_input("Target exports", value=str(settings.export_dir))
        operator_confirmed = st.checkbox("I have reviewed the restore intent")
        stage_submitted = st.form_submit_button("Preflight and stage")
    if stage_submitted:
        if not operator_confirmed:
            st.error("Operator confirmation is required.")
        else:
            try:
                result = app.stage_restore(
                    context,
                    RestoreRequest(
                        source_backup_set=Path(summary.path),
                        database_target=Path(database_target),
                        upload_target=Path(upload_target),
                        export_target=Path(export_target),
                        staging_parent=settings.restore_staging_parent,
                        operator_confirmed=True,
                    ),
                )
            except Exception:  # noqa: BLE001
                st.error("Restore staging failed. See the service log for details.")
            else:
                st.session_state["restore_stage_result"] = result
                st.write(f"Staging status: {result.status}")
                st.write(f"Operation ID: {result.operation_id}")
                for check in result.checks:
                    st.write(f"[{check.status}] {check.name}: {check.summary}")

    result = st.session_state.get("restore_stage_result")
    if result is None or result.status != "restore_staged_verified":
        return

    st.divider()
    st.subheader("Restore Preview")
    st.warning(_ATOMICITY_WARNING)
    st.write(f"Backup Set ID: {result.backup_set_id}")
    st.write(f"Staging operation ID: {result.operation_id}")
    st.write(f"Staging path: {result.staging_path}")
    st.write(f"Target database: {database_target}")
    st.write(f"Target uploads: {upload_target}")
    st.write(f"Target exports: {export_target}")

    with st.form("restore_activate_form"):
        maintenance = st.checkbox("I confirm maintenance/offline state")
        confirmation = st.text_input(
            "Type confirmation", value="", key="restore_confirmation"
        )
        activate = st.form_submit_button("Activate restore", type="primary")
    if activate:
        phrase = app.confirmation_phrase(result.backup_set_id or "")
        if not maintenance:
            st.error("Maintenance/offline confirmation is required.")
        elif not app.is_valid_confirmation(result.backup_set_id or "", confirmation):
            st.error(f"Confirmation must be exactly: {phrase}")
        else:
            try:
                activation = app.activate_restore(
                    context,
                    RestoreActivationRequest(
                        source_backup_set=Path(summary.path),
                        staged_restore_path=Path(result.staging_path),
                        database_target=Path(database_target),
                        upload_target=Path(upload_target),
                        export_target=Path(export_target),
                        staging_parent=settings.restore_staging_parent,
                        safety_backup_parent=settings.restore_safety_backup_parent,
                        journal_path=settings.restore_recovery_journal,
                        user_context=context,
                        maintenance_confirmed=True,
                        confirmation_text=confirmation,
                        backup_set_id=result.backup_set_id or "",
                    ),
                    _engine(),
                )
            except Exception:  # noqa: BLE001
                st.error("Activation could not be started. See the service log.")
            else:
                st.session_state["restore_activation_result"] = activation
                st.write(f"Activation status: {activation.status}")
                st.write(f"Rollback status: {activation.rollback_status}")
                st.write(f"Journal status: {activation.journal_status}")
                if activation.next_safe_step:
                    st.warning(activation.next_safe_step)


def _render_recovery_status(context) -> None:
    st.subheader("Recovery Status")
    st.caption("Read-only analysis. Inspection never performs recovery.")
    operation_id = st.text_input("Operation ID", value="", key="inspect_operation")
    if not operation_id:
        return
    if st.button("Inspect recovery journal"):
        rollback_dir = settings.restore_staging_parent / f"rollback-{operation_id}"
        safety = (
            settings.restore_safety_backup_parent
            / f"safety-backup-{st.session_state.get('inspect_backup_set_id', '')}-{operation_id}"
        )
        try:
            inspection = app.inspect_recovery_state(
                context,
                settings.restore_recovery_journal,
                operation_id,
                rollback_dir,
                safety,
            )
        except Exception:  # noqa: BLE001
            st.error("Recovery inspection failed.")
        else:
            st.write(f"State: {inspection.state}")
            st.write(f"Journal status: {inspection.journal_status}")
            for item in inspection.unresolved_renames:
                st.warning(f"Unresolved rename: {item}")
            if inspection.state in ("incomplete_activation", "incomplete_rollback"):
                st.warning(_AMBIGUOUS_WARNING)
            if inspection.next_safe_step:
                st.info(inspection.next_safe_step)


def _render_scheduling(context) -> None:
    st.subheader("Scheduling")
    st.caption(
        "Automatic Backup is disabled until an administrator enables it. "
        "Enabling the schedule is an operator assertion, not a technical "
        "write/quiescence gate."
    )
    try:
        snapshot = app.operational_snapshot(context)
    except Exception:  # noqa: BLE001
        st.error("Scheduler status is unavailable.")
        return
    st.write(f"Scheduler enabled: {snapshot.scheduler_enabled}")
    st.write(f"Administrator enabled: {snapshot.scheduler_admin_enabled}")
    st.write(f"Last status: {snapshot.scheduler_status}")
    st.write(f"Last run: {snapshot.last_run_at}")
    st.write(f"Next run: {snapshot.next_run_at}")
    st.write(
        f"Successes: {snapshot.success_count} | Failures: {snapshot.failure_count}"
    )
    if st.button("Run scheduler tick now"):
        try:
            result = app.scheduler_tick(context)
        except Exception:  # noqa: BLE001
            st.error("Scheduler tick failed. See the service log.")
        else:
            st.write(f"Tick result: {result.reason} (status={result.status})")


def _render_retention(context) -> None:
    st.subheader("Retention")
    try:
        plan = app.retention_preview(context)
    except Exception:  # noqa: BLE001
        st.error("Retention preview is unavailable.")
        return
    st.write(f"Retention enabled: {plan.enabled}")
    if not plan.enabled:
        st.warning(
            "Retention is not configured. Automatic deletion is forbidden until "
            "an administrator enables a retention policy."
        )
        return
    st.write(f"Candidates: {plan.count} | Freed bytes: {plan.freed_bytes}")
    st.write(f"Retained: {', '.join(plan.retained) or '(none)'}")
    for candidate in plan.candidates:
        st.write(
            f"[delete] {candidate.backup_set_id} ({candidate.reason}, "
            f"{candidate.size_bytes} bytes)"
        )
    for warning in plan.warnings:
        st.warning(warning)
    if plan.count == 0:
        return
    phrase = app.retention_confirmation_phrase(plan.count)
    with st.form("retention_execute_form"):
        confirmation = st.text_input(
            "Type confirmation", value="", key="retention_confirmation"
        )
        approved = st.checkbox("I have reviewed the retention plan")
        submitted = st.form_submit_button("Delete approved Backup Sets", type="primary")
    if submitted:
        if not approved:
            st.error("Review confirmation is required.")
        elif not app.is_valid_retention_confirmation(plan.count, confirmation):
            st.error(f"Confirmation must be exactly: {phrase}")
        else:
            try:
                result = app.retention_execute(context, plan, confirmation)
            except Exception:  # noqa: BLE001
                st.error("Retention deletion failed. See the service log.")
            else:
                st.success(
                    f"Deleted {len(result['deleted'])} Backup Sets "
                    f"({result['freed_bytes']} bytes freed)."
                )


def _render_monitoring(context) -> None:
    st.subheader("Monitoring")
    try:
        snapshot = app.operational_snapshot(context)
    except Exception:  # noqa: BLE001
        st.error("Monitoring is unavailable.")
        return
    c1, c2, c3 = st.columns(3)
    c1.metric("Backup Sets", snapshot.total_backups)
    c2.metric("Verified", snapshot.verified_backups)
    c3.metric("Total size (bytes)", snapshot.total_size_bytes)
    st.write(f"Last backup: {snapshot.last_backup_at}")
    st.write(f"Last verified Backup Set: {snapshot.last_verified_backup_id}")
    st.write(f"Last Restore Drill: {snapshot.last_drill_status} ({snapshot.last_drill_at})")
    st.write(f"Free storage (bytes): {snapshot.free_bytes}")
    st.write(f"Retention candidates: {snapshot.retention_candidate_count}")
    for warning in snapshot.warnings:
        st.warning(warning)


def _render_drills(context) -> None:
    st.subheader("Restore Drills")
    st.caption(
        "A Restore Drill performs a real isolated restore into temporary targets. "
        "Live data is never used as a drill target."
    )
    try:
        snapshot = app.operational_snapshot(context)
    except Exception:  # noqa: BLE001
        snapshot = None
    if snapshot is not None:
        st.write(f"Last drill: {snapshot.last_drill_status} ({snapshot.last_drill_at})")
    if st.button("Run isolated Restore Drill"):
        try:
            result = app.run_restore_drill(context)
        except Exception:  # noqa: BLE001
            st.error("Restore Drill could not be started. See the service log.")
        else:
            st.write(f"Drill status: {result.status}")
            st.write(f"Operation ID: {result.operation_id}")
            for check in result.checks:
                st.write(f"[{check}]")
            if result.artifact_path:
                st.warning(f"Artifacts retained for investigation: {result.artifact_path}")


def _render_notifications(context) -> None:
    st.subheader("Notifications")
    st.caption("Internal administrator notifications. No external channels are configured.")
    try:
        records = app.list_notifications(context)
    except Exception:  # noqa: BLE001
        st.error("Notifications are unavailable.")
        return
    if not records:
        st.info("No operational notifications recorded.")
        return
    for record in records[-20:]:
        st.write(
            f"{record.get('timestamp')} | {record.get('event_type')} | "
            f"{record.get('status')} | {record.get('message')}"
        )


def render_backup_restore(trusted: TrustedSession, project) -> None:
    """Entry point for the Administration → Backup & Restore page."""

    context = trusted.context
    if context.role.value != "ADMINISTRATOR":
        st.error("Administrator role is required.")
        return
    st.title("Backup & Restore")
    backup_tab, restore_tab, recovery_tab = st.tabs(
        ["Backup Management", "Restore Workspace", "Recovery Status"]
    )
    with backup_tab:
        _render_backup_management(context)
    with restore_tab:
        _render_restore_workspace(context)
    with recovery_tab:
        _render_recovery_status(context)

    schedule_tab, retention_tab, monitor_tab, drill_tab, notify_tab = st.tabs(
        [
            "Scheduling",
            "Retention",
            "Monitoring",
            "Restore Drills",
            "Notifications",
        ]
    )
    with schedule_tab:
        _render_scheduling(context)
    with retention_tab:
        _render_retention(context)
    with monitor_tab:
        _render_monitoring(context)
    with drill_tab:
        _render_drills(context)
    with notify_tab:
        _render_notifications(context)
```

## `.env.example`

```
﻿# Application
APP_NAME="AI ISO 27001 Compliance Assistant"
DEBUG=False
LOG_LEVEL=INFO

# Storage
# Relative paths are resolved against the process working directory.
DATABASE_URL="sqlite:///data/app.db"
UPLOAD_DIR="data/uploads"
EXPORT_DIR="data/exports"
STANDARDS_DIR="data/standards"

# Backup & Restore operational readiness (Stage 5.3)
# All automation is disabled by default. Automatic Backup, retention deletion,
# and scheduled Restore Drills require explicit administrative enablement.
BACKUP_OPERATIONS_DIR="data/operations"
BACKUP_SCHEDULER_ENABLED=False
# BACKUP_SCHEDULER_ADMIN_ENABLED is an operator assertion, NOT a technical
# write/quiescence gate. Automatic Backup stays off until this is True.
BACKUP_SCHEDULER_ADMIN_ENABLED=False
BACKUP_SCHEDULE=daily
BACKUP_SCHEDULE_TIME=02:00
BACKUP_SCHEDULE_WEEKDAY=0
BACKUP_TIMEZONE=UTC
# Retention deletion is forbidden while BACKUP_RETENTION_ENABLED=False.
BACKUP_RETENTION_ENABLED=False
BACKUP_RETENTION_MIN_COUNT=3
# Optional limits (leave unset to disable that limit):
# BACKUP_RETENTION_MAX_AGE_DAYS=30
# BACKUP_RETENTION_MAX_STORAGE_BYTES=10737418240
RESTORE_DRILL_ENABLED=False
RESTORE_DRILL_INTERVAL_HOURS=168
RESTORE_DRILL_ROOT="data/restore-drills"
OPERATIONAL_NOTIFICATION_ENABLED=True
OPERATIONAL_NOTIFICATION_DEDUP_SECONDS=3600

# Upload limits
MAX_FILE_SIZE_BYTES=26214400
ALLOWED_EXTENSIONS=[".pdf", ".docx", ".xlsx"]
ALLOWED_MIME_TYPES=["application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"]

# AI / LLM
# mock: local/offline legacy AI paths only; real semantic analysis rejects mock.
# ollama: real semantic analysis; requires OLLAMA_BASE_URL and OLLAMA_MODEL.
AI_PROVIDER=mock
# For real semantic analysis, set AI_PROVIDER=ollama and uncomment:
# OLLAMA_BASE_URL=http://localhost:11434
# OLLAMA_MODEL=qwen3
OLLAMA_CONNECT_TIMEOUT=10
OLLAMA_READ_TIMEOUT=180
LLM_TEMPERATURE=0.1
LLM_REQUEST_TIMEOUT=60

# Lower-precedence compatibility aliases (use the primary names above):
# LLM_PROVIDER=mock
# LLM_MODEL=mock-audit-v1

# Local authentication
AUTH_PASSWORD_MIN_LENGTH=12
AUTH_PASSWORD_MAX_LENGTH=128
AUTH_MAX_FAILED_LOGINS=5
AUTH_LOCKOUT_MINUTES=15
AUTH_SESSION_TTL_MINUTES=720
AUTH_ARGON2_TIME_COST=3
AUTH_ARGON2_MEMORY_COST_KIB=65536
AUTH_ARGON2_PARALLELISM=2
AUTH_ARGON2_HASH_LEN=32
AUTH_ARGON2_SALT_LEN=16
```
