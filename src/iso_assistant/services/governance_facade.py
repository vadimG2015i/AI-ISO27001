"""Stable service boundary for ISMS governance operations.

The facade deliberately composes the existing domain services instead of
moving or duplicating their business logic. UI modules and other application
entry points should import this module rather than depend on the internal
module layout of individual governance services.

All methods on the composed service classes continue to receive the caller's
SQLAlchemy Session and trusted UserContext. Transaction ownership,
authorization, project isolation and audit logging therefore remain in the
existing domain services.
"""

from __future__ import annotations

from dataclasses import dataclass

from iso_assistant.services.corrective_action_service import CorrectiveActionService
from iso_assistant.services.governance_dashboard_service import GovernanceDashboardService
from iso_assistant.services.internal_audit_service import InternalAuditService
from iso_assistant.services.isms_governance_service import ISMSGovernanceService
from iso_assistant.services.management_review_service import ManagementReviewService


@dataclass(frozen=True, slots=True)
class GovernanceServiceFacade:
    """Explicit, immutable registry of supported governance service domains."""

    objectives: type[ISMSGovernanceService] = ISMSGovernanceService
    internal_audits: type[InternalAuditService] = InternalAuditService
    corrective_actions: type[CorrectiveActionService] = CorrectiveActionService
    management_reviews: type[ManagementReviewService] = ManagementReviewService
    dashboard: type[GovernanceDashboardService] = GovernanceDashboardService


# One application-wide, immutable service-resolution seam. The facade does not
# create sessions or hide transaction boundaries; callers continue to inject DB
# sessions and trusted contexts explicitly.
governance_services = GovernanceServiceFacade()


def get_governance_services() -> GovernanceServiceFacade:
    """Return the canonical governance service facade."""

    return governance_services


__all__ = ["GovernanceServiceFacade", "get_governance_services", "governance_services"]
