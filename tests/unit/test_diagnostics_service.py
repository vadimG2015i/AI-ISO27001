"""Focused tests for the read-only operational diagnostics service."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine

from iso_assistant.constants import UserRole
from iso_assistant.db.models import Project, WorkflowRun
from iso_assistant.llm.exceptions import LLMProviderError, LLMTimeoutError
from iso_assistant.services.diagnostics_service import (
    FAIL,
    PASS,
    WARNING,
    DiagnosticCheckResult,
    OperationalDiagnosticsService,
    _aggregate_status,
)
from iso_assistant.services.workflow_recovery_service import (
    RECOVERY_ACTIVE,
    RECOVERY_INTERRUPTED,
    RECOVERY_UNKNOWN,
)


def _settings(**overrides):
    values = {
        "app_name": "AI ISO 27001 Compliance Assistant",
        "database_url": "sqlite:///data/app.db",
        "upload_dir": Path("data/uploads"),
        "export_dir": Path("data/exports"),
        "standards_dir": Path("data/standards"),
        "llm_provider": "mock",
        "llm_model": "mock-audit-v1",
        "ollama_base_url": None,
        "ollama_connect_timeout": 10.0,
        "ollama_read_timeout": 180.0,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _check(report, check_id: str) -> DiagnosticCheckResult:
    return next(check for check in report.checks if check.check_id == check_id)


def _diagnostics_engine():
    return create_engine("sqlite:///:memory:")


def _project(db, project_id: str) -> None:
    db.add(
        Project(
            id=project_id,
            name=f"Diagnostics Project {project_id}",
            organization_name="Org",
            scope_description="scope",
        )
    )
    db.flush()


def _run(
    db,
    project_id: str,
    *,
    status: str,
    recovery_state: str = "none",
    owner_id: str | None = None,
    lease_expires_at: datetime | None = None,
) -> WorkflowRun:
    run = WorkflowRun(
        run_id=str(uuid.uuid4()),
        project_id=project_id,
        actor_user_id=str(uuid.uuid4()),
        workflow_id="wf-diagnostics",
        workflow_version="1.0.0",
        status=status,
        recovery_state=recovery_state,
        owner_id=owner_id,
        lease_expires_at=lease_expires_at,
    )
    db.add(run)
    db.flush()
    return run


def test_report_has_structured_checks_and_aggregation():
    report = OperationalDiagnosticsService(settings_obj=_settings()).collect()

    assert report.checks
    assert all(isinstance(check, DiagnosticCheckResult) for check in report.checks)
    assert report.overall_status in {PASS, WARNING, FAIL}
    assert report.generated_at.tzinfo is not None


def test_overall_status_aggregation_prefers_fail_then_warning():
    def check(status: str) -> DiagnosticCheckResult:
        return DiagnosticCheckResult(
            check_id="synthetic",
            status=status,
            summary="synthetic",
        )

    assert _aggregate_status((check(PASS),)) == PASS
    assert _aggregate_status((check(PASS), check(WARNING))) == WARNING
    assert _aggregate_status((check(WARNING), check(FAIL))) == FAIL


def test_valid_configuration_passes_config_check():
    report = OperationalDiagnosticsService(settings_obj=_settings()).collect()

    assert _check(report, "config.settings").status == PASS
    assert _check(report, "config.ai_provider").status == WARNING


def test_mock_provider_is_warning_not_failure():
    report = OperationalDiagnosticsService(
        settings_obj=_settings(llm_provider="mock")
    ).collect()

    check = _check(report, "config.ai_provider")
    assert check.status == WARNING
    assert check.details["mode"] == "mock"


def test_unsupported_provider_fails_configuration_check():
    report = OperationalDiagnosticsService(
        settings_obj=_settings(llm_provider="openai")
    ).collect()

    check = _check(report, "config.ai_provider")
    assert check.status == FAIL
    assert check.details["supported"] is False


def test_missing_required_settings_fail_configuration_check():
    settings_obj = _settings()
    del settings_obj.app_name

    report = OperationalDiagnosticsService(settings_obj=settings_obj).collect()

    check = _check(report, "config.settings")
    assert check.status == FAIL
    assert "app_name" in check.details["missing_required"]


def test_database_success_uses_existing_diagnostics(in_memory_db):
    report = OperationalDiagnosticsService(
        settings_obj=_settings(), engine=in_memory_db.get_bind()
    ).collect()

    check = _check(report, "database.connection")
    assert check.status == PASS
    assert check.details["dialect"] == "sqlite"


def test_database_connection_error_is_reported_as_failure():
    class BrokenURL:
        password = None

        def __str__(self):
            return "sqlite:///broken.db"

    broken_engine = SimpleNamespace(
        dialect=SimpleNamespace(name="sqlite"),
        url=BrokenURL(),
    )

    report = OperationalDiagnosticsService(
        settings_obj=_settings(), engine=broken_engine
    ).collect()

    check = _check(report, "database.connection")
    assert check.status == FAIL
    assert check.details["issues"]


def test_database_issue_values_are_sanitized(monkeypatch, caplog):
    secret = "SYNTHETIC_DB_ERROR_SECRET_DO_NOT_PRINT"
    monkeypatch.setattr(
        "iso_assistant.services.diagnostics_service.get_database_diagnostics",
        lambda _engine: {
            "dialect": "sqlite",
            "issues": [f"pragma_check_failed:{secret}"],
            "integrity_check": [secret],
            "foreign_key_check": [],
            "tables": [],
        },
    )

    report = OperationalDiagnosticsService(
        settings_obj=_settings(), engine=_diagnostics_engine()
    ).collect()

    check = _check(report, "database.connection")
    rendered = "\n".join(
        [check.summary] + [str(value) for value in check.details.values()]
    )
    assert secret not in rendered
    assert secret not in caplog.text
    assert check.details["issues"] == ["pragma_check_failed"]
    assert check.details["integrity_check"] == ["integrity_check_failed"]
    assert check.status == FAIL


def test_database_check_has_no_side_effects(in_memory_db, monkeypatch):
    project_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    _run(in_memory_db, project_id, status="succeeded")
    before = in_memory_db.query(WorkflowRun).count()

    def fail_init_db():
        raise AssertionError("diagnostics must not initialize the database")

    monkeypatch.setattr("iso_assistant.db.connection.init_db", fail_init_db)
    OperationalDiagnosticsService(
        settings_obj=_settings(), engine=_diagnostics_engine()
    ).collect()

    assert in_memory_db.query(WorkflowRun).count() == before


def test_workflow_diagnostics_aggregate_states(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    now = datetime.now(UTC)
    _run(
        in_memory_db,
        project_id,
        status="running",
        recovery_state=RECOVERY_ACTIVE,
        owner_id="owner-active",
        lease_expires_at=now + timedelta(minutes=5),
    )
    _run(
        in_memory_db,
        project_id,
        status="running",
        recovery_state=RECOVERY_INTERRUPTED,
        owner_id="owner-interrupted",
        lease_expires_at=now - timedelta(minutes=5),
    )
    _run(
        in_memory_db,
        project_id,
        status="pending",
        recovery_state=RECOVERY_UNKNOWN,
    )
    _run(in_memory_db, project_id, status="failed")
    _run(in_memory_db, project_id, status="succeeded")

    report = OperationalDiagnosticsService(
        settings_obj=_settings(),
        engine=_diagnostics_engine(),
        session=in_memory_db,
        user_context=context,
        project_id=project_id,
    ).collect()

    check = _check(report, "workflow.runs")
    assert check.status == WARNING
    assert check.details["status_counts"] == {
        "pending": 1,
        "running": 2,
        "succeeded": 1,
        "failed": 1,
    }
    assert check.details["recovery_counts"][RECOVERY_ACTIVE] == 1
    assert check.details["recovery_counts"][RECOVERY_INTERRUPTED] == 1
    assert check.details["recovery_counts"][RECOVERY_UNKNOWN] == 1
    assert check.details["attention_required"] == 3


def test_workflow_statistics_are_exact_above_1000_and_project_scoped(
    in_memory_db, _make_user_context
):
    project_id = str(uuid.uuid4())
    other_project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    _project(in_memory_db, other_project_id)
    context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    in_memory_db.add_all(
        [
            WorkflowRun(
                run_id=str(uuid.uuid4()),
                project_id=project_id,
                actor_user_id=str(uuid.uuid4()),
                workflow_id="wf-diagnostics",
                workflow_version="1.0.0",
                status="running",
                recovery_state=RECOVERY_ACTIVE,
                owner_id="owner-active",
                lease_expires_at=datetime.now(UTC) + timedelta(minutes=5),
            )
            for _ in range(1005)
        ]
    )
    in_memory_db.add_all(
        [
            WorkflowRun(
                run_id=str(uuid.uuid4()),
                project_id=other_project_id,
                actor_user_id=str(uuid.uuid4()),
                workflow_id="wf-diagnostics",
                workflow_version="1.0.0",
                status="failed",
                recovery_state="none",
            )
            for _ in range(2)
        ]
    )
    in_memory_db.flush()

    report = OperationalDiagnosticsService(
        settings_obj=_settings(),
        engine=_diagnostics_engine(),
        session=in_memory_db,
        user_context=context,
        project_id=project_id,
    ).collect()

    check = _check(report, "workflow.runs")
    assert check.details["total_runs"] == 1005
    assert check.details["status_counts"]["running"] == 1005
    assert check.details["status_counts"]["failed"] == 0
    assert check.details["attention_required"] == 0


def test_workflow_diagnostics_do_not_change_records(in_memory_db, _make_user_context):
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)
    run = _run(
        in_memory_db,
        project_id,
        status="running",
        recovery_state=RECOVERY_INTERRUPTED,
        owner_id="owner",
        lease_expires_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    before = (run.status, run.recovery_state, run.recovery_attempted_at)

    OperationalDiagnosticsService(
        settings_obj=_settings(),
        engine=_diagnostics_engine(),
        session=in_memory_db,
        user_context=context,
        project_id=project_id,
    ).collect()

    after = (run.status, run.recovery_state, run.recovery_attempted_at)
    assert after == before


def test_ai_configuration_check_does_not_use_network(monkeypatch):
    def fail_available(self):
        raise AssertionError("connectivity check must not run by default")

    monkeypatch.setattr(
        "iso_assistant.llm.ollama_adapter.OllamaAdapter.is_available",
        fail_available,
    )
    report = OperationalDiagnosticsService(
        settings_obj=_settings(
            llm_provider="ollama",
            llm_model="qwen3",
            ollama_base_url="http://192.168.1.100:11434",
        )
    ).collect()

    assert all(check.check_id != "ai.connectivity" for check in report.checks)


def test_ai_connectivity_check_only_runs_when_requested():
    calls = []

    class Adapter:
        def is_available(self):
            calls.append(True)
            return True

    service = OperationalDiagnosticsService(
        settings_obj=_settings(
            llm_provider="ollama",
            llm_model="qwen3",
            ollama_base_url="http://192.168.1.100:11434",
        ),
        ai_adapter_factory=lambda _settings: Adapter(),
    )

    service.collect(check_ai_connectivity=False)
    assert calls == []

    report = service.collect(check_ai_connectivity=True)
    assert calls == [True]
    assert _check(report, "ai.connectivity").status == PASS


@pytest.mark.parametrize(
    ("error", "error_type"),
    [
        (LLMTimeoutError("timeout"), "LLMTimeoutError"),
        (LLMProviderError("unavailable"), "LLMProviderError"),
    ],
)
def test_ai_connectivity_timeout_and_unavailable_fail(error, error_type):
    class Adapter:
        def is_available(self):
            raise error

    report = OperationalDiagnosticsService(
        settings_obj=_settings(
            llm_provider="ollama",
            llm_model="qwen3",
            ollama_base_url="http://192.168.1.100:11434",
        ),
        ai_adapter_factory=lambda _settings: Adapter(),
    ).collect(check_ai_connectivity=True)

    check = _check(report, "ai.connectivity")
    assert check.status == FAIL
    assert check.details["error_type"] == error_type


def test_diagnostics_do_not_call_recovery_writes_or_workflow_execution(
    in_memory_db, _make_user_context, monkeypatch
):
    project_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())
    _project(in_memory_db, project_id)
    context = _make_user_context(user_id, UserRole.ADMINISTRATOR, project_id)

    def fail_reconcile(*args, **kwargs):
        raise AssertionError("diagnostics must not reconcile workflows")

    def fail_execute(*args, **kwargs):
        raise AssertionError("diagnostics must not execute workflows")

    monkeypatch.setattr(
        "iso_assistant.services.workflow_recovery_service.WorkflowRecoveryService.reconcile_run",
        fail_reconcile,
    )
    monkeypatch.setattr(
        "iso_assistant.services.workflow_recovery_service.WorkflowRecoveryService.reconcile_all",
        fail_reconcile,
    )
    monkeypatch.setattr(
        "iso_assistant.services.automation_service.AutomationService.execute_workflow",
        fail_execute,
    )

    OperationalDiagnosticsService(
        settings_obj=_settings(),
        engine=_diagnostics_engine(),
        session=in_memory_db,
        user_context=context,
        project_id=project_id,
    ).collect()


def test_diagnostics_output_does_not_contain_secrets_or_document_content(capsys):
    secret = "SYNTHETIC_SECRET_DO_NOT_PRINT"
    document = "SYNTHETIC_DOCUMENT_CONTENT_DO_NOT_PRINT"
    settings_obj = _settings(
        database_url=f"sqlite:///data/app.db?password={secret}",
        openai_api_key=secret,
    )

    report = OperationalDiagnosticsService(settings_obj=settings_obj).collect()
    printed = "\n".join(
        [check.summary for check in report.checks]
        + [str(value) for check in report.checks for value in check.details.values()]
    )

    assert secret not in printed
    assert document not in printed
    assert report.overall_status in {PASS, WARNING, FAIL}
    capsys.readouterr()
