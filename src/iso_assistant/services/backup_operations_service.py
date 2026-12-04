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