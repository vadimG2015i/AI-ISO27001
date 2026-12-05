# -*- coding: utf-8 -*-
"""Tests for workflow history service and concurrency-safe observer handling.

Covers TASK 6.1.11 Parts A (concurrency) and B (history service).
"""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iso_assistant.automation.contracts import TaskMetadata
from iso_assistant.automation.execution import InputResolver, SequentialWorkflowExecutor
from iso_assistant.automation.registry import TaskRegistry
from iso_assistant.automation.workflow import WorkflowCompiler, WorkflowValidator
from iso_assistant.automation.workflow.models import LiteralInput, WorkflowDefinition, WorkflowNode
from iso_assistant.constants import MembershipStatus, Permission, UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.models import (
    AuthSession,
    LocalUser,
    Project,
    ProjectMembership,
    WorkflowNodeRun,
    WorkflowRun,
)
from iso_assistant.domain_config import UnauthorizedActionError, UserContext
from iso_assistant.runtime.composition import ISO27001Runtime
from iso_assistant.security.authentication import AuthenticationService
from iso_assistant.services.automation_service import AutomationService
from iso_assistant.services.workflow_history_service import (
    WorkflowHistoryService,
    WorkflowRunNotFoundError,
)

handler_calls: list = []


class EchoInput(BaseModel):
    value: str = ""


class EchoOutput(BaseModel):
    value: str


def _echo_handler(context, inp: EchoInput) -> EchoOutput:
    handler_calls.append(context)
    return EchoOutput(value=inp.value)


class EchoBoom(RuntimeError):
    pass


def _boom_handler(context, inp: EchoInput) -> EchoOutput:
    handler_calls.append(context)
    raise EchoBoom("boom")


def _reset() -> None:
    handler_calls.clear()


def _metadata(task_type: str, handler) -> TaskMetadata:
    return TaskMetadata(
        task_type=task_type,
        version="1.0.0",
        name=task_type,
        description=task_type,
        input_schema=EchoInput,
        output_schema=EchoOutput,
        required_permissions=[],
        handler=handler,
    )


def _runtime(registry: TaskRegistry) -> ISO27001Runtime:
    return ISO27001Runtime(
        registry=registry,
        validator=WorkflowValidator(registry),
        compiler=WorkflowCompiler(registry),
        resolver=InputResolver(),
        executor=SequentialWorkflowExecutor(registry),
    )


def _echo_registry(handler=_echo_handler) -> TaskRegistry:
    registry = TaskRegistry()
    registry.register(_metadata("test.echo", handler))
    return registry


def _definition(run_value: str = "hello") -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="wf-echo",
        name="Echo",
        version="1.0.0",
        description="echo",
        nodes=(
            WorkflowNode(
                node_id="echo",
                task_type="test.echo",
                task_version="1.0.0",
                input_mapping={"value": LiteralInput(value=run_value)},
            ),
        ),
    )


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


def _seed_user(db, user_id: str, role: UserRole, project_id: str) -> UserContext:
    """Create user + membership + session (committed) and return a trusted context."""
    _make_project(db, project_id)
    user = LocalUser(
        id=user_id,
        username=user_id,
        display_name=user_id,
        global_role=role.value,
        auth_method="LOCAL_PASSWORD",
        is_active=True,
        password_hash="x",
    )
    db.add(user)
    db.add(
        ProjectMembership(
            user_id=user_id, project_id=project_id, status=MembershipStatus.ACTIVE.value
        )
    )
    raw = AuthenticationService._new_session_token()
    session_id = str(uuid.uuid4())
    db.add(
        AuthSession(
            id=session_id,
            user_id=user_id,
            token_hash=AuthenticationService._hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    db.commit()
    return UserContext(
        user_id=user_id, role=role, project_ids=frozenset({project_id}), session_id=session_id
    )


# ==================================================================
# PART A — Concurrency-safe observer integration
# ==================================================================


def test_concurrent_executions_isolated(tmp_path):
    """Two concurrent executions must not exchange observer events or data."""
    _reset()
    db_path = tmp_path / "wf_concurrency.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    # Seed two projects/users with one setup session.
    setup = SessionLocal()
    project_a, project_b = str(uuid.uuid4()), str(uuid.uuid4())
    user_a, user_b = str(uuid.uuid4()), str(uuid.uuid4())
    ctx_a = _seed_user(setup, user_a, UserRole.ADMINISTRATOR, project_a)
    ctx_b = _seed_user(setup, user_b, UserRole.ADMINISTRATOR, project_b)
    setup.close()

    runtime = _runtime(_echo_registry())
    service = AutomationService(runtime=runtime)  # shared across threads

    barrier = Barrier(2)
    results: dict[str, object] = {}

    def run(tag: str, project_id: str, ctx: UserContext, value: str):
        db = SessionLocal()  # per-thread session
        try:
            barrier.wait(timeout=5)
            results[tag] = service.execute_workflow(
                db, _definition(value), project_id, ctx
            )
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        fa = pool.submit(run, "a", project_a, ctx_a, "AAA")
        fb = pool.submit(run, "b", project_b, ctx_b, "BBB")
        fa.result(timeout=30)
        fb.result(timeout=30)

    res_a, res_b = results["a"], results["b"]
    assert res_a.is_success and res_b.is_success
    assert res_a.observer_errors == () and res_b.observer_errors == ()
    assert res_a.state.run_id != res_b.state.run_id

    # Verify persisted ownership and node-to-run association in a fresh session.
    verify = SessionLocal()
    try:
        runs = verify.query(WorkflowRun).all()
        assert len(runs) == 2
        by_project = {r.project_id: r for r in runs}
        assert by_project[project_a].actor_user_id == user_a
        assert by_project[project_b].actor_user_id == user_b
        assert by_project[project_a].status == "succeeded"
        assert by_project[project_b].status == "succeeded"

        for run in runs:
            nodes = (
                verify.query(WorkflowNodeRun)
                .filter(WorkflowNodeRun.workflow_run_id == run.run_id)
                .all()
            )
            assert len(nodes) == 1
            assert nodes[0].workflow_run_id == run.run_id
            # No cross-run leakage: the single node's output matches its run.
            expected = "AAA" if run.project_id == project_a else "BBB"
            assert expected in (nodes[0].output_json or "")
    finally:
        verify.close()

    # Shared runtime remains usable after concurrent use (observer not mutated).
    assert getattr(runtime.executor, "_observer", None) is None
    after = SessionLocal()
    try:
        result = service.execute_workflow(after, _definition("CCC"), project_a, ctx_a)
        assert result.is_success
    finally:
        after.close()
    engine.dispose()


def test_concurrent_observer_failure_isolated(tmp_path):
    """A persistence failure in one run must not leak into the other run."""
    _reset()
    db_path = tmp_path / "wf_concurrency_fail.db"
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    setup = SessionLocal()
    project_a, project_b = str(uuid.uuid4()), str(uuid.uuid4())
    ctx_a = _seed_user(setup, str(uuid.uuid4()), UserRole.ADMINISTRATOR, project_a)
    ctx_b = _seed_user(setup, str(uuid.uuid4()), UserRole.ADMINISTRATOR, project_b)
    setup.close()

    # One runtime whose executor always fails persistence via a bad observer is
    # not used; instead we inject a per-call failing observer for run A only.
    runtime = _runtime(_echo_registry())
    service = AutomationService(runtime=runtime)
    barrier = Barrier(2)
    results: dict[str, object] = {}

    class _FailObserver:
        def on_workflow_start(self, state):
            raise RuntimeError("persist boom")

        def on_node_start(self, node_state, ctx):
            pass

        def on_node_success(self, node_state, output, ctx):
            pass

        def on_node_failure(self, node_state, error, ctx, stage="execution"):
            pass

        def on_workflow_finish(self, result):
            pass

    def run(tag, project_id, ctx, observer):
        db = SessionLocal()
        try:
            barrier.wait(timeout=5)
            results[tag] = service.execute_workflow(
                db, _definition("X"), project_id, ctx, persistence_observer=observer
            )
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        fa = pool.submit(run, "a", project_a, ctx_a, _FailObserver())
        fb = pool.submit(run, "b", project_b, ctx_b, None)
        fa.result(timeout=30)
        fb.result(timeout=30)

    res_a, res_b = results["a"], results["b"]
    # Run A: workflow succeeded but persistence observer failed (isolated).
    assert res_a.is_success
    assert any(e.event_name == "on_workflow_start" for e in res_a.observer_errors)
    # Run B: unaffected, no observer errors.
    assert res_b.is_success
    assert res_b.observer_errors == ()
    engine.dispose()


# ==================================================================
# PART B — Workflow history service
# ==================================================================


def test_list_and_get_run(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    service = AutomationService(runtime=_runtime(_echo_registry()))
    result = service.execute_workflow(
        in_memory_db, _definition(), project_id, user_context
    )

    runs = WorkflowHistoryService.list_workflow_runs(
        in_memory_db, user_context, project_id
    )
    assert len(runs) == 1
    assert runs[0].run_id == str(result.state.run_id)
    assert runs[0].project_id == project_id
    assert runs[0].actor_user_id == user_id
    assert runs[0].is_terminal is True

    detail = WorkflowHistoryService.get_workflow_run(
        in_memory_db, user_context, project_id, str(result.state.run_id)
    )
    assert detail.run_id == str(result.state.run_id)
    assert len(detail.nodes) == 1
    assert detail.nodes[0].node_id == "echo"
    assert detail.nodes[0].output_available is True


def test_get_node_runs(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    service = AutomationService(runtime=_runtime(_echo_registry()))
    result = service.execute_workflow(
        in_memory_db, _definition(), project_id, user_context
    )

    nodes = WorkflowHistoryService.get_workflow_node_runs(
        in_memory_db, user_context, project_id, str(result.state.run_id)
    )
    assert len(nodes) == 1
    assert nodes[0].status == "succeeded"
    assert nodes[0].task_run_id is not None


def test_reject_other_project_access(in_memory_db, _make_user_context):
    _reset()
    project_a, project_b = str(uuid.uuid4()), str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_a)
    _make_project(in_memory_db, project_b)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_a)

    service = AutomationService(runtime=_runtime(_echo_registry()))
    result = service.execute_workflow(
        in_memory_db, _definition(), project_a, user_context
    )
    run_id = str(result.state.run_id)

    # User is not a member of project B: both list and get are rejected by the
    # project-access check before any lookup occurs.
    with pytest.raises(UnauthorizedActionError):
        WorkflowHistoryService.list_workflow_runs(
            in_memory_db, user_context, project_b
        )
    with pytest.raises(UnauthorizedActionError):
        WorkflowHistoryService.get_workflow_run(
            in_memory_db, user_context, project_b, run_id
        )

    # A member of BOTH projects must still not read project A's run via project B
    # (project ownership scoping on the run id). Grant real membership in B so the
    # revalidated context includes both projects.
    in_memory_db.add(
        ProjectMembership(
            user_id=user_id, project_id=project_b, status=MembershipStatus.ACTIVE.value
        )
    )
    in_memory_db.commit()
    with pytest.raises(WorkflowRunNotFoundError):
        WorkflowHistoryService.get_workflow_run(
            in_memory_db, user_context, project_b, run_id
        )
    assert (
        WorkflowHistoryService.list_workflow_runs(in_memory_db, user_context, project_b)
        == []
    )


def test_reject_untrusted_and_inactive_user(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    with pytest.raises(UnauthorizedActionError):
        WorkflowHistoryService.list_workflow_runs(in_memory_db, None, project_id)

    # Deactivate the user; revalidation must fail closed.
    user = in_memory_db.query(LocalUser).filter(LocalUser.id == user_id).first()
    user.is_active = False
    in_memory_db.commit()
    with pytest.raises(UnauthorizedActionError):
        WorkflowHistoryService.list_workflow_runs(
            in_memory_db, user_context, project_id
        )


def test_pagination_and_filters(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    ok_service = AutomationService(runtime=_runtime(_echo_registry()))
    fail_service = AutomationService(runtime=_runtime(_echo_registry(_boom_handler)))

    corr_id = str(uuid.uuid4())
    r1 = ok_service.execute_workflow(
        in_memory_db, _definition(), project_id, user_context,
        correlation_id=corr_id,
    )
    r2 = fail_service.execute_workflow(in_memory_db, _definition(), project_id, user_context)
    r3 = ok_service.execute_workflow(in_memory_db, _definition(), project_id, user_context)

    # Pagination.
    page1 = WorkflowHistoryService.list_workflow_runs(
        in_memory_db, user_context, project_id, limit=2, offset=0
    )
    page2 = WorkflowHistoryService.list_workflow_runs(
        in_memory_db, user_context, project_id, limit=2, offset=2
    )
    assert len(page1) == 2 and len(page2) == 1
    ids = {r.run_id for r in page1} | {r.run_id for r in page2}
    assert ids == {str(r1.state.run_id), str(r2.state.run_id), str(r3.state.run_id)}

    # Status filter.
    failed = WorkflowHistoryService.list_workflow_runs(
        in_memory_db, user_context, project_id, status="failed"
    )
    assert [r.run_id for r in failed] == [str(r2.state.run_id)]

    # Correlation filter.
    corr = WorkflowHistoryService.list_workflow_runs(
        in_memory_db, user_context, project_id, correlation_id=corr_id
    )
    assert [r.run_id for r in corr] == [str(r1.state.run_id)]

    # Date range filter (naive bounds match stored SQLite timestamps).
    now = datetime.now(UTC).replace(tzinfo=None)
    recent = WorkflowHistoryService.list_workflow_runs(
        in_memory_db,
        user_context,
        project_id,
        started_from=now - timedelta(minutes=5),
        started_to=now + timedelta(minutes=5),
    )
    assert len(recent) == 3


def test_missing_run_and_truncated_output(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    with pytest.raises(WorkflowRunNotFoundError):
        WorkflowHistoryService.get_workflow_run(
            in_memory_db, user_context, project_id, str(uuid.uuid4())
        )

    # Insert a run with a node whose output was deliberately not stored.
    run_id = str(uuid.uuid4())
    in_memory_db.add(
        WorkflowRun(
            run_id=run_id,
            project_id=project_id,
            actor_user_id=user_id,
            workflow_id="wf-trunc",
            workflow_version="1.0.0",
            status="succeeded",
            started_at=datetime.now(UTC),
            finished_at=datetime.now(UTC),
        )
    )
    in_memory_db.add(
        WorkflowNodeRun(
            workflow_run_id=run_id,
            node_id="echo",
            task_type="test.echo",
            task_version="1.0.0",
            task_run_id=str(uuid.uuid4()),
            status="succeeded",
            output_json=None,
            output_truncated=True,
        )
    )
    in_memory_db.commit()

    detail = WorkflowHistoryService.get_workflow_run(
        in_memory_db, user_context, project_id, run_id
    )
    assert detail.nodes[0].output_available is False
    assert detail.nodes[0].output_truncated is True


def test_history_does_not_expose_sensitive_fields(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    service = AutomationService(runtime=_runtime(_echo_registry()))
    result = service.execute_workflow(
        in_memory_db,
        _definition(),
        project_id,
        user_context,
        external_inputs={"password": "TOPSECRET"},
    )
    detail = WorkflowHistoryService.get_workflow_run(
        in_memory_db, user_context, project_id, str(result.state.run_id)
    )
    dumped = detail.model_dump()
    assert "external_inputs" not in dumped
    assert "TOPSECRET" not in str(dumped)
    # No raw output content is returned, only availability flags.
    assert "output_json" not in dumped["nodes"][0]


def test_running_run_is_not_reported_terminal(in_memory_db, _make_user_context):
    _reset()
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _make_project(in_memory_db, project_id)
    user_context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    run_id = str(uuid.uuid4())
    in_memory_db.add(
        WorkflowRun(
            run_id=run_id,
            project_id=project_id,
            actor_user_id=user_id,
            workflow_id="wf-run",
            workflow_version="1.0.0",
            status="running",
            started_at=datetime.now(UTC),
        )
    )
    in_memory_db.commit()

    runs = WorkflowHistoryService.list_workflow_runs(
        in_memory_db, user_context, project_id
    )
    assert len(runs) == 1
    assert runs[0].status == "running"
    assert runs[0].is_terminal is False
