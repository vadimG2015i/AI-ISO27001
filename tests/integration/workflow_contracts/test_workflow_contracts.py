"""Evidence-backed contracts for the twelve principal product workflows.

These tests verify that every workflow has a real registry page target (where
applicable) and a callable backend service boundary. Optional Streamlit
renderer resolution is exercised when Streamlit is installed. The suite does
not claim browser-level interaction coverage.
"""

from __future__ import annotations

import importlib
import importlib.util
from dataclasses import dataclass
from pathlib import Path

import pytest

from ui.navigation import MAIN_PAGE_TARGETS
from ui.runtime import execute_page


@dataclass(frozen=True)
class WorkflowBoundary:
    workflow_id: str
    name: str
    page_label: str | None
    service_module: str
    service_path: str


WORKFLOWS = (
    WorkflowBoundary("W01", "Login and trusted session", None,
                     "iso_assistant.security.authentication", "AuthenticationService.validate_session"),
    WorkflowBoundary("W02", "Project create/select", "Dashboard",
                     "iso_assistant.services.project_service", "ProjectService.create_project"),
    WorkflowBoundary("W03", "Document ingestion and evidence", "Document Workspace",
                     "iso_assistant.ai.pipeline", "DocumentPipelineService.run"),
    WorkflowBoundary("W04", "Control monitoring", "Control Monitoring",
                     "iso_assistant.soa.implementation_service", "ControlImplementationService.monitor"),
    WorkflowBoundary("W05", "Gap analysis", "Gap Analysis",
                     "iso_assistant.services.gap_analysis", "GapAnalysisService.get_compliance_metrics"),
    WorkflowBoundary("W06", "Risk register and treatment", "Risk Register",
                     "iso_assistant.services.risk_assessment_service", "RiskAssessmentService.list_risks"),
    WorkflowBoundary("W07", "Assessment report generation", "Reports",
                     "iso_assistant.services.assessment_report_service", "AssessmentReportService.generate_report"),
    WorkflowBoundary("W08", "ISMS objectives and measurements", "ISMS Governance",
                     "iso_assistant.services.governance_facade", "governance_services.objectives.list_objectives"),
    WorkflowBoundary("W09", "Governance operations and reviews", "ISMS Governance",
                     "iso_assistant.services.governance_facade", "governance_services.internal_audits.list_programs"),
    WorkflowBoundary("W10", "Automation execution", "Automation Center",
                     "iso_assistant.services.automation_center_service", "AutomationCenterService.execute_workflow"),
    WorkflowBoundary("W11", "Backup and restore", "Backup & Restore",
                     "iso_assistant.services.database_backup_service", "DatabaseSnapshotService.create"),
    WorkflowBoundary("W12", "Data integrity verification", "Data Integrity",
                     "iso_assistant.services.data_integrity_service", "DataIntegrityService.inventory"),
)


def _resolve_path(value, dotted_path: str):
    for part in dotted_path.split("."):
        value = getattr(value, part)
    return value


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda item: item.workflow_id)
def test_workflow_has_callable_backend_boundary(workflow: WorkflowBoundary):
    module = importlib.import_module(workflow.service_module)
    target = _resolve_path(module, workflow.service_path)
    assert callable(target), f"{workflow.workflow_id} has no callable service boundary"


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda item: item.workflow_id)
def test_workflow_page_target_is_present_and_resolves_to_a_module(workflow: WorkflowBoundary):
    if workflow.page_label is None:
        module_name = "ui.auth"
    else:
        assert workflow.page_label in MAIN_PAGE_TARGETS
        module_name, renderer_name = MAIN_PAGE_TARGETS[workflow.page_label]
        assert renderer_name
    spec = importlib.util.find_spec(module_name)
    assert spec is not None, f"{workflow.workflow_id} page module {module_name} is missing"
    assert spec.origin is not None and Path(spec.origin).is_file()


@pytest.mark.parametrize(
    "workflow",
    [item for item in WORKFLOWS if item.page_label is not None],
    ids=lambda item: item.workflow_id,
)
def test_streamlit_registry_resolves_real_renderer_when_available(workflow: WorkflowBoundary):
    pytest.importorskip("streamlit")
    from ui.navigation import resolve_renderer

    renderer = resolve_renderer(workflow.page_label, MAIN_PAGE_TARGETS)
    assert callable(renderer)


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda item: item.workflow_id)
def test_workflow_dispatch_boundary_executes_and_contains_page_failure(workflow: WorkflowBoundary):
    observed: list[str] = []
    result = execute_page(workflow.name, lambda: workflow.workflow_id)
    assert result == workflow.workflow_id

    def fail():
        raise ValueError("synthetic boundary failure")

    stopped: list[bool] = []
    failed = execute_page(
        workflow.name,
        fail,
        report=lambda name, severity, message: observed.append(name),
        stop=lambda: stopped.append(True),
    )
    assert failed is None
    assert observed == [workflow.name]
    assert stopped == [True]
