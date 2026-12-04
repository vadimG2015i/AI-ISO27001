"""Findings & Evidence Service Layer (TASK 6.2.2).

Converts validated :class:`~iso_assistant.analysis.contracts.SemanticAnalysisResult`
objects into persistable ``Finding`` and ``Evidence`` rows, and provides
authorized, project-scoped read and lifecycle operations.

Design boundaries
-----------------
* No DB session inside the generic Automation Core or the LLM engine: this
  service is the only place that turns an analysis result into rows.
* Uses the existing SQLAlchemy models and the existing ``AuditLogger``; it does
  not create a second repository abstraction or a second RBAC system.
* Every operation revalidates the trusted context, checks the existing
  ``Permission`` model, and enforces project access before touching data.
* Persistence is atomic: the analysis run, its findings and their evidence are
  added in one transaction and rolled back together on any error.
* Idempotent: re-processing the same ``analysis_id`` for a project is a no-op.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from iso_assistant.analysis.collector import AnalysisRecord
from iso_assistant.analysis.contracts import FindingCategory, SemanticAnalysisResult
from iso_assistant.analysis.findings import (
    STATUS_TRANSITIONS,
    EvidenceSourceLocationView,
    EvidenceView,
    FindingNotFoundError,
    FindingsPersistenceResult,
    FindingStatus,
    FindingStatusChangeError,
    FindingView,
    ReviewHistoryEntry,
)
from iso_assistant.analysis.persistence import SemanticAnalysisRepository
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import (
    AuditLog,
    Evidence,
    EvidenceSourceLocation,
    Finding,
    SemanticAnalysisRun,
    WorkflowRun,
)
from iso_assistant.db.repository import DocumentRepository
from iso_assistant.domain_config import UserContext, require_trusted_context
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

_MAX_TITLE_CHARS = 255


class EvidenceValidationError(ValueError):
    """Raised when an evidence reference cannot be validated against the source."""


def _derive_title(statement: str) -> str:
    text = statement.strip()
    if len(text) <= _MAX_TITLE_CHARS:
        return text
    return text[: _MAX_TITLE_CHARS - 3].rstrip() + "..."


def _now() -> datetime:
    return datetime.now(UTC)


class FindingsService:
    """Persist and query findings/evidence with RBAC and audit."""

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    @staticmethod
    def persist_from_analysis(
        db: Session,
        user_context: UserContext,
        project_id: str,
        record: AnalysisRecord,
        *,
        workflow_run_id: str | None = None,
    ) -> FindingsPersistenceResult:
        """Persist one analysis result into findings/evidence atomically."""

        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.RUN_ANALYSIS)
        trusted.require_project_access(project_id)

        result = record.result
        existing = SemanticAnalysisRepository.find_by_analysis(
            db, project_id, result.analysis_id
        )
        if existing is not None:
            return FindingsService._existing_result(db, existing)

        try:
            if result.document_id:
                document = DocumentRepository.find_by_id(db, result.document_id)
                if document is None or document.project_id != project_id:
                    raise EvidenceValidationError(
                        "Document reference is not valid for this project."
                    )
            if workflow_run_id:
                run = db.get(WorkflowRun, workflow_run_id)
                if run is None or run.project_id != project_id:
                    raise EvidenceValidationError(
                        "Workflow run reference is not valid for this project."
                    )
            run = SemanticAnalysisRepository.save(
                db,
                result,
                project_id=project_id,
                workflow_run_id=workflow_run_id,
            )
            finding_count = 0
            evidence_count = 0
            for semantic in result.findings:
                finding = Finding(
                    project_id=project_id,
                    document_id=result.document_id,
                    analysis_id=result.analysis_id,
                    workflow_run_id=workflow_run_id,
                    finding_key=semantic.finding_id,
                    category=semantic.category.value,
                    title=_derive_title(semantic.statement),
                    description=semantic.statement,
                    justification=semantic.justification,
                    severity=None,
                    confidence=semantic.confidence,
                    status=FindingStatus.NEW.value,
                    requirement_refs=json.dumps(
                        FindingsService._validated_requirement_refs(
                            semantic.requirement_refs
                        )
                    ),
                    standard_edition=result.standard_edition,
                )
                db.add(finding)
                db.flush()
                finding_count += 1

                for ref in semantic.source_refs:
                    evidence = FindingsService._build_evidence(
                        record, finding, result, ref
                    )
                    db.add(evidence)
                    db.flush()
                    for location in FindingsService._build_source_locations(
                        record, evidence, ref
                    ):
                        db.add(location)
                    evidence_count += 1

            AuditLogger.log_action(
                db,
                project_id,
                AuditAction.ASSESSMENT_AI_GENERATED,
                "SemanticAnalysisRun",
                result.analysis_id,
                trusted.user_id,
                comment=(
                    f"profile={result.profile_id} v{result.profile_version} "
                    f"findings={finding_count} evidence={evidence_count}"
                ),
            )
            db.flush()
            return FindingsPersistenceResult(
                analysis_id=result.analysis_id,
                analysis_run_id=run.id,
                finding_count=finding_count,
                evidence_count=evidence_count,
                created=True,
            )
        except IntegrityError:
            # Concurrent persist for the same (project_id, analysis_id): the
            # unique constraint rejects the duplicate. Roll back this
            # transaction and return the winner's result idempotently.
            db.rollback()
            winner = SemanticAnalysisRepository.find_by_analysis(
                db, project_id, result.analysis_id
            )
            if winner is not None:
                return FindingsService._existing_result(db, winner)
            raise
        except Exception:
            db.rollback()
            raise

    @staticmethod
    def persist_records(
        db: Session,
        user_context: UserContext,
        project_id: str,
        records: list[AnalysisRecord],
        *,
        workflow_run_id: str | None = None,
    ) -> list[FindingsPersistenceResult]:
        """Persist every collected analysis record for one execution."""

        return [
            FindingsService.persist_from_analysis(
                db,
                user_context,
                project_id,
                record,
                workflow_run_id=workflow_run_id,
            )
            for record in records
        ]

    @staticmethod
    def _existing_result(
        db: Session, run: SemanticAnalysisRun
    ) -> FindingsPersistenceResult:
        findings = db.query(Finding).filter(Finding.analysis_id == run.analysis_id).all()
        evidence_count = (
            db.query(Evidence)
            .join(Finding, Evidence.finding_id == Finding.id)
            .filter(Finding.analysis_id == run.analysis_id)
            .count()
        )
        return FindingsPersistenceResult(
            analysis_id=run.analysis_id,
            analysis_run_id=run.id,
            finding_count=len(findings),
            evidence_count=evidence_count,
            created=False,
        )

    @staticmethod
    def _validated_requirement_refs(refs: list[str]) -> list[str]:
        catalog = DEFAULT_ISO27001_PROFILE.control_catalog
        if not catalog:
            return []
        return [ref for ref in refs if ref in catalog]

    @staticmethod
    def _build_evidence(
        record: AnalysisRecord,
        finding: Finding,
        result: SemanticAnalysisResult,
        ref,
    ) -> Evidence:
        chunk = next(
            (c for c in record.chunks if c.chunk_index == ref.chunk_index), None
        )
        if chunk is None:
            raise EvidenceValidationError(
                f"Evidence references unknown chunk {ref.chunk_index}."
            )
        local_start = ref.start_offset - chunk.start_offset
        local_end = ref.end_offset - chunk.start_offset
        if local_start < 0 or local_end > len(chunk.text) or local_end <= local_start:
            raise EvidenceValidationError(
                "Evidence offsets are outside the source chunk bounds."
            )
        if chunk.text[local_start:local_end] != ref.quote:
            raise EvidenceValidationError(
                "Evidence quote does not match the source chunk text."
            )
        return Evidence(
            finding_id=finding.id,
            project_id=finding.project_id,
            document_id=result.document_id,
            chunk_index=ref.chunk_index,
            chunk_id=ref.chunk_id,
            source_quote=ref.quote,
            start_offset=ref.start_offset,
            end_offset=ref.end_offset,
            page_number=ref.page_number,
            section=ref.section,
            reference_metadata=None,
        )

    @staticmethod
    def _build_source_locations(
        record: AnalysisRecord, evidence: Evidence, ref
    ) -> list[EvidenceSourceLocation]:
        """Resolve the prepared-text quote range to original source locations."""

        segments = record.segments or []
        if not segments:
            return []
        q_start, q_end = ref.start_offset, ref.end_offset
        locations: list[EvidenceSourceLocation] = []
        for seg in segments:
            ps, pe = seg.prepared_start, seg.prepared_end
            if ps is None or pe is None:
                continue
            start, end = max(q_start, ps), min(q_end, pe)
            if end <= start:
                continue
            locations.append(
                EvidenceSourceLocation(
                    evidence_id=evidence.id,
                    document_id=evidence.document_id,
                    segment_index=seg.segment_index,
                    element_type=seg.element_type,
                    page_number=seg.page_number,
                    paragraph_index=seg.paragraph_index,
                    sheet_name=seg.sheet_name,
                    cell_address=seg.cell_address,
                    table_index=seg.table_index,
                    row_index=seg.row_index,
                    column_index=seg.column_index,
                    raw_start=seg.raw_start,
                    raw_end=seg.raw_end,
                    prepared_start=start,
                    prepared_end=end,
                )
            )
        locations.sort(key=lambda loc: loc.prepared_start or 0)
        return locations

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    @staticmethod
    def list_findings(
        db: Session,
        user_context: UserContext,
        project_id: str,
        *,
        status: FindingStatus | None = None,
        category: FindingCategory | None = None,
        document_id: str | None = None,
        requirement: str | None = None,
        sort_by: str = "created_at",
        sort_desc: bool = False,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[FindingView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)

        query = db.query(Finding).filter(Finding.project_id == project_id)
        if status is not None:
            query = query.filter(Finding.status == status.value)
        if category is not None:
            query = query.filter(Finding.category == category.value)
        if document_id is not None:
            query = query.filter(Finding.document_id == document_id)
        rows = query.all()

        if requirement:
            rows = [
                f
                for f in rows
                if requirement in json.loads(f.requirement_refs or "[]")
            ]

        if sort_by not in ("created_at", "updated_at"):
            raise ValueError("sort_by must be 'created_at' or 'updated_at'")
        rows.sort(
            key=lambda f: getattr(f, sort_by) or f.created_at,
            reverse=sort_desc,
        )
        if offset:
            rows = rows[offset:]
        if limit is not None:
            rows = rows[:limit]
        return [FindingsService._to_view(db, f) for f in rows]

    @staticmethod
    def allowed_transitions(
        db: Session,
        user_context: UserContext,
        project_id: str,
        finding_id: str,
    ) -> list[FindingStatus]:
        """Return the transitions the current user is permitted to perform."""

        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        finding = FindingsService._get_scoped(db, project_id, finding_id)
        current = FindingStatus(finding.status)

        allowed: list[FindingStatus] = []
        for target in STATUS_TRANSITIONS[current]:
            if target is FindingStatus.ACCEPTED:
                if trusted.has_permission(Permission.APPROVE_GAP_ASSESSMENT):
                    allowed.append(target)
            elif trusted.has_permission(Permission.REVIEW_GAP_ASSESSMENT):
                allowed.append(target)
        return sorted(allowed, key=lambda s: s.value)

    @staticmethod
    def review_history(
        db: Session,
        user_context: UserContext,
        project_id: str,
        finding_id: str,
    ) -> list[ReviewHistoryEntry]:
        """Return the human review history for a finding from the Audit Log."""

        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        FindingsService._get_scoped(db, project_id, finding_id)

        rows = (
            db.query(AuditLog)
            .filter(
                AuditLog.project_id == project_id,
                AuditLog.entity_type == "Finding",
                AuditLog.entity_id == finding_id,
            )
            .order_by(AuditLog.timestamp.asc())
            .all()
        )
        return [FindingsService._history_entry(r) for r in rows]

    @staticmethod
    def get_finding(
        db: Session, user_context: UserContext, project_id: str, finding_id: str
    ) -> FindingView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        finding = FindingsService._get_scoped(db, project_id, finding_id)
        return FindingsService._to_view(db, finding)

    @staticmethod
    def list_evidence(
        db: Session, user_context: UserContext, project_id: str, finding_id: str
    ) -> list[EvidenceView]:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        finding = FindingsService._get_scoped(db, project_id, finding_id)
        rows = (
            db.query(Evidence)
            .filter(Evidence.finding_id == finding.id)
            .order_by(Evidence.chunk_index.asc())
            .all()
        )
        return [FindingsService._evidence_view(e) for e in rows]

    @staticmethod
    def list_source_locations(
        db: Session,
        user_context: UserContext,
        project_id: str,
        finding_id: str,
    ) -> list[EvidenceSourceLocationView]:
        """Return original-document source locations for a finding's evidence."""

        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        trusted.require_project_access(project_id)
        finding = FindingsService._get_scoped(db, project_id, finding_id)

        rows = (
            db.query(EvidenceSourceLocation)
            .join(Evidence, EvidenceSourceLocation.evidence_id == Evidence.id)
            .filter(
                Evidence.finding_id == finding.id,
                Evidence.project_id == project_id,
            )
            .order_by(EvidenceSourceLocation.prepared_start.asc())
            .all()
        )
        return [FindingsService._source_location_view(r) for r in rows]

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    @staticmethod
    def transition_status(
        db: Session,
        user_context: UserContext,
        project_id: str,
        finding_id: str,
        new_status: FindingStatus,
        *,
        comment: str | None = None,
    ) -> FindingView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_project_access(project_id)
        if new_status is FindingStatus.ACCEPTED:
            trusted.require_permission(Permission.APPROVE_GAP_ASSESSMENT)
        else:
            trusted.require_permission(Permission.REVIEW_GAP_ASSESSMENT)

        finding = FindingsService._get_scoped(db, project_id, finding_id)
        try:
            current = FindingStatus(finding.status)
        except ValueError as exc:
            raise FindingStatusChangeError(
                f"Finding has an unknown status '{finding.status}'."
            ) from exc
        if new_status is current:
            raise FindingStatusChangeError(
                f"Finding is already in status '{new_status.value}'."
            )
        if new_status not in STATUS_TRANSITIONS[current]:
            raise FindingStatusChangeError(
                f"Transition {current.value} -> {new_status.value} is not allowed."
            )

        previous = current.value
        finding.status = new_status.value
        finding.updated_at = _now()

        action = FindingsService._audit_action(current, new_status)
        AuditLogger.log_action(
            db,
            project_id,
            action,
            "Finding",
            finding.id,
            trusted.user_id,
            previous_state={"status": previous},
            new_state={"status": new_status.value},
            comment=comment,
        )
        db.flush()
        return FindingsService._to_view(db, finding)

    @staticmethod
    def _audit_action(
        current: FindingStatus, new_status: FindingStatus
    ) -> AuditAction:
        if new_status is FindingStatus.ACCEPTED:
            return AuditAction.ASSESSMENT_HUMAN_APPROVED
        if new_status is FindingStatus.REJECTED:
            return AuditAction.ASSESSMENT_HUMAN_REJECTED
        return AuditAction.ASSESSMENT_HUMAN_REVISED

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _get_scoped(db: Session, project_id: str, finding_id: str) -> Finding:
        finding = (
            db.query(Finding)
            .filter(Finding.id == finding_id, Finding.project_id == project_id)
            .one_or_none()
        )
        if finding is None:
            raise FindingNotFoundError(
                f"Finding '{finding_id}' was not found in project '{project_id}'."
            )
        return finding

    @staticmethod
    def _to_view(db: Session, finding: Finding) -> FindingView:
        evidence_rows = (
            db.query(Evidence)
            .filter(Evidence.finding_id == finding.id)
            .order_by(Evidence.chunk_index.asc())
            .all()
        )
        document = (
            DocumentRepository.find_by_id(db, finding.document_id)
            if finding.document_id
            else None
        )
        return FindingView(
            finding_id=finding.id,
            project_id=finding.project_id,
            document_id=finding.document_id,
            document_filename=document.filename if document else None,
            analysis_id=finding.analysis_id,
            workflow_run_id=finding.workflow_run_id,
            category=FindingCategory(finding.category),
            title=finding.title,
            description=finding.description,
            justification=finding.justification,
            severity=finding.severity,
            confidence=finding.confidence,
            status=FindingStatus(finding.status),
            requirement_refs=json.loads(finding.requirement_refs or "[]"),
            standard_edition=finding.standard_edition,
            created_at=finding.created_at,
            updated_at=finding.updated_at,
            evidence=[FindingsService._evidence_view(e) for e in evidence_rows],
        )

    @staticmethod
    def _evidence_view(evidence: Evidence) -> EvidenceView:
        return EvidenceView(
            evidence_id=evidence.id,
            finding_id=evidence.finding_id,
            document_id=evidence.document_id,
            chunk_index=evidence.chunk_index,
            chunk_id=evidence.chunk_id,
            source_quote=evidence.source_quote,
            start_offset=evidence.start_offset,
            end_offset=evidence.end_offset,
            page_number=evidence.page_number,
            section=evidence.section,
        )

    @staticmethod
    def _source_location_view(loc: EvidenceSourceLocation) -> EvidenceSourceLocationView:
        return EvidenceSourceLocationView(
            evidence_id=loc.evidence_id,
            document_id=loc.document_id,
            element_type=loc.element_type,
            page_number=loc.page_number,
            paragraph_index=loc.paragraph_index,
            sheet_name=loc.sheet_name,
            cell_address=loc.cell_address,
            table_index=loc.table_index,
            row_index=loc.row_index,
            column_index=loc.column_index,
            prepared_start=loc.prepared_start,
            prepared_end=loc.prepared_end,
        )

    @staticmethod
    def _history_entry(row: AuditLog) -> ReviewHistoryEntry:
        return ReviewHistoryEntry(
            action=row.action,
            actor_user_id=row.performed_by,
            previous_status=FindingsService._status_from_state(row.previous_state),
            new_status=FindingsService._status_from_state(row.new_state),
            comment=row.comment,
            timestamp=row.timestamp,
        )

    @staticmethod
    def _status_from_state(raw: str | None) -> str | None:
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            return None
        if isinstance(data, dict):
            value = data.get("status")
            return value if isinstance(value, str) else None
        return None


__all__ = ["EvidenceValidationError", "FindingsService"]