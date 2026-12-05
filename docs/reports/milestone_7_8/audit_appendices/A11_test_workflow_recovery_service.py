# -*- coding: utf-8 -*-
"""Tests for TASK 6.1.14 workflow run recovery & persistence reconciliation.

Covers:
* recovery-state classification (none/active/interrupted/unknown);
* read-only diagnostics and unfinished-run discovery;
* idempotent, concurrency-safe reconciliation (conditional UPDATE);
* project isolation and authorization (fail-closed);
* history DTO exposure of recovery fields + ``recovery_state`` filter;
* observer writes owner/heartbeat/lease metadata.
"""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iso_assistant.constants import MembershipStatus, UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.models import (
    AuthSession,
    LocalUser,
    Project,
    ProjectMembership,
    WorkflowRun,
)
from iso_assistant.domain_config import UnauthorizedActionError, UserContext
from iso_assistant.security.authentication import AuthenticationService
from iso_assistant.services.automation_service import AutomationService
from iso_assistant.services.workflow_history_service import WorkflowHistoryService
from iso_assistant.services.workflow_recovery_service import (
    RECOVERY_ACTIVE,
    RECOVERY_INTERRUPTED,
    RECOVERY_NONE,
    RECOVERY_UNKNOWN,
    WorkflowRecoveryService,
    WorkflowRunNotFoundError,
)

from tests.unit.test_workflow_history_and_concurrency import (
    _definition,
    _echo_registry,
    _runtime,
)


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------


def _make_project(db, project_id: str) -> None:
    db.add(
        Project(
            id=project_id,
            name=f"P-{project_id}",
            organization_name="Org",
            scope_description="s",
        )
    )
    db.flush()


def _insert_run(
    db,
    project_id: str,
    actor_user_id: str,
    *,
    status: str = "running",
    owner_id: str | None = None,
    lease_expires_at: datetime | None = None,
    heartbeat_at: datetime | None = None,
    recovery_state: str = "none",
) -> str:
    run_id = str(uuid.uuid4())
    db.add(
        WorkflowRun(
            run_id=run_id,
            project_id=project_id,
            actor_user_id=actor_user_id,
            workflow_id="wf",
            workflow_version="1.0.0",
            status=status,
            started_at=datetime.now(UTC),
            finished_at=datetime.now(UTC) if status in ("succeeded", "failed") else None,
            owner_id=owner_id,
            lease_expires_at=lease_expires_at,
            heartbeat_at=heartbeat_at,
            recovery_state=recovery_state,
        )
    )
    db.commit()
    return run_id


# ==================================================================
# Classification / diagnostics
# ==================================================================


def test_terminal_run_is_none(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    run_id = _insert_run(in_memory_db, project_id, user_id, status="succeeded")

    diag = WorkflowRecoveryService.get_run_diagnostics(
        in_memory_db, ctx, project_id, run_id
    )
    assert diag.recovery_state == RECOVERY_NONE
    assert diag.is_active is False
    assert diag.is_terminal is True


def test_failed_run_is_none(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    run_id = _insert_run(in_memory_db, project_id, user_id, status="failed")

    diag = WorkflowRecoveryService.get_run_diagnostics(
        in_memory_db, ctx, project_id, run_id
    )
    assert diag.recovery_state == RECOVERY_NONE
    assert diag.is_terminal is True


def test_active_run_with_live_lease(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    now = datetime.now(UTC)
    run_id = _insert_run(
        in_memory_db,
        project_id,
        user_id,
        status="running",
        owner_id=str(uuid.uuid4()),
        lease_expires_at=now + timedelta(seconds=60),
        heartbeat_at=now,
    )

    diag = WorkflowRecoveryService.get_run_diagnostics(
        in_memory_db, ctx, project_id, run_id
    )
    assert diag.recovery_state == RECOVERY_ACTIVE
    assert diag.is_active is True
    assert diag.is_terminal is False


def test_interrupted_run_with_expired_lease(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    now = datetime.now(UTC)
    run_id = _insert_run(
        in_memory_db,
        project_id,
        user_id,
        status="running",
        owner_id=str(uuid.uuid4()),
        lease_expires_at=now - timedelta(seconds=60),
        heartbeat_at=now - timedelta(seconds=120),
    )

    diag = WorkflowRecoveryService.get_run_diagnostics(
        in_memory_db, ctx, project_id, run_id
    )
    assert diag.recovery_state == RECOVERY_INTERRUPTED
    assert diag.is_active is False


def test_unknown_run_without_activity_metadata(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    run_id = _insert_run(in_memory_db, project_id, user_id, status="running")

    diag = WorkflowRecoveryService.get_run_diagnostics(
        in_memory_db, ctx, project_id, run_id
    )
    assert diag.recovery_state == RECOVERY_UNKNOWN
    assert diag.is_active is False


def test_find_unfinished_runs_excludes_terminal(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    _insert_run(in_memory_db, project_id, user_id, status="succeeded")
    running = _insert_run(
        in_memory_db,
        project_id,
        user_id,
        status="running",
        owner_id=str(uuid.uuid4()),
        lease_expires_at=datetime.now(UTC) + timedelta(seconds=60),
    )

    unfinished = WorkflowRecoveryService.find_unfinished_runs(
        in_memory_db, ctx, project_id
    )
    ids = {d.run_id for d in unfinished}
    assert ids == {running}


def test_check_active(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    active = _insert_run(
        in_memory_db,
        project_id,
        user_id,
        status="running",
        owner_id=str(uuid.uuid4()),
        lease_expires_at=datetime.now(UTC) + timedelta(seconds=60),
    )
    interrupted = _insert_run(
        in_memory_db,
        project_id,
        user_id,
        status="running",
        owner_id=str(uuid.uuid4()),
        lease_expires_at=datetime.now(UTC) - timedelta(seconds=60),
    )
    assert (
        WorkflowRecoveryService.check_active(in_memory_db, ctx, project_id, active)
        is True
    )
    assert (
        WorkflowRecoveryService.check_active(
            in_memory_db, ctx, project_id, interrupted
        )
        is False
    )


# ==================================================================
# Reconciliation
# ==================================================================


def test_reconcile_persists_and_is_idempotent(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    run_id = _insert_run(
        in_memory_db,
        project_id,
        user_id,
        status="running",
        owner_id=str(uuid.uuid4()),
        lease_expires_at=datetime.now(UTC) - timedelta(seconds=60),
    )

    first = WorkflowRecoveryService.reconcile_run(
        in_memory_db, ctx, project_id, run_id
    )
    assert first.recovery_state == RECOVERY_INTERRUPTED
    # Core status is never rewritten by recovery.
    assert first.status == "running"

    stored = in_memory_db.get(WorkflowRun, run_id)
    assert stored.recovery_state == RECOVERY_INTERRUPTED
    assert stored.status == "running"

    # Second reconcile is a no-op (idempotent) and still returns the same state.
    second = WorkflowRecoveryService.reconcile_run(
        in_memory_db, ctx, project_id, run_id
    )
    assert second.recovery_state == RECOVERY_INTERRUPTED


def test_reconcile_active_stays_active(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    run_id = _insert_run(
        in_memory_db,
        project_id,
        user_id,
        status="running",
        owner_id=str(uuid.uuid4()),
        lease_expires_at=datetime.now(UTC) + timedelta(seconds=60),
    )

    diag = WorkflowRecoveryService.reconcile_run(
        in_memory_db, ctx, project_id, run_id
    )
    assert diag.recovery_state == RECOVERY_ACTIVE


def test_reconcile_all(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    _insert_run(in_memory_db, project_id, user_id, status="succeeded")
    interrupted = _insert_run(
        in_memory_db,
        project_id,
        user_id,
        status="running",
        owner_id=str(uuid.uuid4()),
        lease_expires_at=datetime.now(UTC) - timedelta(seconds=60),
    )
    unknown = _insert_run(in_memory_db, project_id, user_id, status="pending")

    results = WorkflowRecoveryService.reconcile_all(
        in_memory_db, ctx, project_id
    )
    by_id = {d.run_id: d.recovery_state for d in results}
    assert interrupted not in by_id or by_id[interrupted] == RECOVERY_INTERRUPTED
    assert by_id[interrupted] == RECOVERY_INTERRUPTED
    assert by_id[unknown] == RECOVERY_UNKNOWN
    # Terminal run is excluded from reconciliation results.
    assert all(d.recovery_state != RECOVERY_NONE for d in results)


# ==================================================================
# Authorization / project isolation
# ==================================================================


def test_project_isolation(in_memory_db, _make_user_context):
    project_a, project_b = str(uuid.uuid4()), str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_a)
    _make_project(in_memory_db, project_b)
    ctx_a = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_a)
    run_id = _insert_run(in_memory_db, project_a, user_id, status="running")

    # Grant membership in B so the failure is project scoping, not membership.
    in_memory_db.add(
        ProjectMembership(
            user_id=user_id, project_id=project_b, status=MembershipStatus.ACTIVE.value
        )
    )
    in_memory_db.commit()

    with pytest.raises(WorkflowRunNotFoundError):
        WorkflowRecoveryService.get_run_diagnostics(
            in_memory_db, ctx_a, project_b, run_id
        )
    with pytest.raises(WorkflowRunNotFoundError):
        WorkflowRecoveryService.reconcile_run(
            in_memory_db, ctx_a, project_b, run_id
        )


def test_unauthorized_and_untrusted(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    with pytest.raises(UnauthorizedActionError):
        WorkflowRecoveryService.find_unfinished_runs(in_memory_db, None, project_id)

    # Non-member (no access to project) fails closed.
    outsider = UserContext(
        user_id=str(uuid.uuid4()),
        role=UserRole.ADMINISTRATOR,
        project_ids=frozenset({str(uuid.uuid4())}),
        session_id=str(uuid.uuid4()),
    )
    with pytest.raises(UnauthorizedActionError):
        WorkflowRecoveryService.reconcile_all(in_memory_db, outsider, project_id)


# ==================================================================
# History DTO exposure + recovery filter
# ==================================================================


def test_history_exposes_recovery_fields_and_filter(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    interrupted = _insert_run(
        in_memory_db,
        project_id,
        user_id,
        status="running",
        owner_id=str(uuid.uuid4()),
        lease_expires_at=datetime.now(UTC) - timedelta(seconds=60),
    )

    WorkflowRecoveryService.reconcile_run(in_memory_db, ctx, project_id, interrupted)

    runs = WorkflowHistoryService.list_workflow_runs(
        in_memory_db, ctx, project_id, recovery_state=RECOVERY_INTERRUPTED
    )
    assert [r.run_id for r in runs] == [interrupted]
    assert runs[0].recovery_state == RECOVERY_INTERRUPTED
    assert runs[0].is_active is False
    assert runs[0].lease_expires_at is not None


# ==================================================================
# Observer writes owner / heartbeat / lease
# ==================================================================


def test_observer_records_activity_metadata(in_memory_db, _make_user_context):
    project_id, user_id = str(uuid.uuid4()), str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    ctx = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    service = AutomationService(runtime=_runtime(_echo_registry()))
    result = service.execute_workflow(
        in_memory_db, _definition(), project_id, ctx
    )
    run_id = str(result.state.run_id)
    stored = in_memory_db.get(WorkflowRun, run_id)
    assert stored is not None
    # Owner and heartbeat were recorded during execution; terminal run is 'none'.
    assert stored.owner_id is not None
    assert stored.heartbeat_at is not None
    assert stored.recovery_state == RECOVERY_NONE
    assert (
        WorkflowRecoveryService.check_active(in_memory_db, ctx, project_id, run_id)
        is False
    )


# ==================================================================
# Concurrency: two reconcilers, conditional UPDATE is safe
# ==================================================================


def test_concurrent_reconcile_is_safe(tmp_path):
    db_path = tmp_path / "wf_recovery_concurrency.db"
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    project_id = str(uuid.uuid4())
    setup = SessionLocal()
    _make_project(setup, project_id)
    user_id = str(uuid.uuid4())
    user = LocalUser(
        id=user_id,
        username=user_id,
        display_name=user_id,
        global_role=UserRole.ADMINISTRATOR.value,
        auth_method="LOCAL_PASSWORD",
        is_active=True,
        password_hash="x",
    )
    setup.add(user)
    setup.add(
        ProjectMembership(
            user_id=user_id, project_id=project_id, status=MembershipStatus.ACTIVE.value
        )
    )
    raw = AuthenticationService._new_session_token()
    session_id = str(uuid.uuid4())
    setup.add(
        AuthSession(
            id=session_id,
            user_id=user_id,
            token_hash=AuthenticationService._hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    run_id = str(uuid.uuid4())
    setup.add(
        WorkflowRun(
            run_id=run_id,
            project_id=project_id,
            actor_user_id=user_id,
            workflow_id="wf",
            workflow_version="1.0.0",
            status="running",
            started_at=datetime.now(UTC),
            owner_id=str(uuid.uuid4()),
            lease_expires_at=datetime.now(UTC) - timedelta(seconds=60),
            recovery_state="none",
        )
    )
    setup.commit()
    setup.close()

    ctx = UserContext(
        user_id=user_id,
        role=UserRole.ADMINISTRATOR,
        project_ids=frozenset({project_id}),
        session_id=session_id,
    )

    barrier = Barrier(2)

    def reconcile():
        db = SessionLocal()
        try:
            barrier.wait(timeout=5)
            return WorkflowRecoveryService.reconcile_run(
                db, ctx, project_id, run_id
            )
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(reconcile)
        f2 = pool.submit(reconcile)
        d1 = f1.result(timeout=30)
        d2 = f2.result(timeout=30)

    assert d1.recovery_state == RECOVERY_INTERRUPTED
    assert d2.recovery_state == RECOVERY_INTERRUPTED

    verify = SessionLocal()
    try:
        stored = verify.get(WorkflowRun, run_id)
        assert stored.recovery_state == RECOVERY_INTERRUPTED
        assert stored.status == "running"
    finally:
        verify.close()
    engine.dispose()


# ==================================================================
# Additive schema migration for legacy databases
# ==================================================================


def test_additive_migration_adds_recovery_columns(tmp_path):
    from sqlalchemy import inspect, text

    from iso_assistant.db.connection import _ensure_additive_schema_compatibility

    db_path = tmp_path / "legacy_workflow.db"
    engine = create_engine(f"sqlite:///{db_path}")
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE workflow_runs ("
                "run_id VARCHAR(36) PRIMARY KEY, "
                "project_id VARCHAR(36), "
                "status VARCHAR(32))"
            )
        )
        conn.execute(
            text(
                "INSERT INTO workflow_runs (run_id, project_id, status) "
                "VALUES ('r1', 'p1', 'running')"
            )
        )

    _ensure_additive_schema_compatibility(engine)

    columns = {c["name"] for c in inspect(engine).get_columns("workflow_runs")}
    assert {
        "owner_id",
        "heartbeat_at",
        "lease_expires_at",
        "recovery_state",
        "recovery_attempted_at",
    } <= columns

    # Existing row is preserved and backfilled with the default recovery state.
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT status, recovery_state FROM workflow_runs WHERE run_id='r1'")
        ).one()
    assert row[0] == "running"
    assert row[1] == "none"
    engine.dispose()