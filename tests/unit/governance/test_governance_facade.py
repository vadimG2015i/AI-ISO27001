from __future__ import annotations

from iso_assistant.services.corrective_action_service import CorrectiveActionService
from iso_assistant.services.governance_dashboard_service import GovernanceDashboardService
from iso_assistant.services.governance_facade import (
    GovernanceServiceFacade,
    get_governance_services,
    governance_services,
)
from iso_assistant.services.internal_audit_service import InternalAuditService
from iso_assistant.services.isms_governance_service import ISMSGovernanceService
from iso_assistant.services.management_review_service import ManagementReviewService


def test_governance_facade_is_a_stable_explicit_service_boundary():
    facade = get_governance_services()

    assert facade is governance_services
    assert isinstance(facade, GovernanceServiceFacade)
    assert facade.objectives is ISMSGovernanceService
    assert facade.internal_audits is InternalAuditService
    assert facade.corrective_actions is CorrectiveActionService
    assert facade.management_reviews is ManagementReviewService
    assert facade.dashboard is GovernanceDashboardService


def test_governance_facade_exposes_expected_public_operations():
    assert callable(governance_services.objectives.list_objectives)
    assert callable(governance_services.internal_audits.list_programs)
    assert callable(governance_services.corrective_actions.list_nonconformities)
    assert callable(governance_services.management_reviews.list_reviews)
    assert callable(governance_services.dashboard.build)


def test_governance_facade_is_immutable():
    try:
        governance_services.objectives = object()  # type: ignore[misc]
    except (AttributeError, TypeError):
        pass
    else:  # pragma: no cover - defensive assertion
        raise AssertionError("The governance facade must be immutable.")
