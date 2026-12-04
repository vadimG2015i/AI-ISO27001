"""Structured ISO 27001 Assessment Report engine (TASK 6.2.5).

The package turns persisted findings/evidence/analyses and the human review
Audit Log into an immutable, versioned, traceable report snapshot. It contains
no second findings/evidence/RBAC/audit mechanism and performs no LLM calls.
"""

from __future__ import annotations

from iso_assistant.reports.contracts import (
    AssessmentReportSnapshot,
    AssessmentReportSummary,
    AssessmentReportView,
    AssessmentScope,
    ExecutiveSummary,
    FindingsOverview,
    ReportAnalysis,
    ReportDocument,
    ReportEvidence,
    ReportFinding,
    ReportIntegrityError,
    ReportLimitations,
    ReportNotFoundError,
    ReportReviewEvent,
    ReportScopeOption,
    ReportScopeOptions,
    ReportSnapshotError,
    ReportSourceLocation,
    ReportSources,
    ReportStatus,
    ReportType,
)

__all__ = [
    "AssessmentReportSnapshot",
    "AssessmentReportSummary",
    "AssessmentReportView",
    "AssessmentScope",
    "ExecutiveSummary",
    "FindingsOverview",
    "ReportAnalysis",
    "ReportDocument",
    "ReportEvidence",
    "ReportFinding",
    "ReportIntegrityError",
    "ReportLimitations",
    "ReportNotFoundError",
    "ReportReviewEvent",
    "ReportScopeOption",
    "ReportScopeOptions",
    "ReportSnapshotError",
    "ReportSourceLocation",
    "ReportSources",
    "ReportStatus",
    "ReportType",
]