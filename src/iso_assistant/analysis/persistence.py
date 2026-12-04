"""Minimal persistence integration for semantic analysis results.

Uses the existing SQLAlchemy DB architecture (``iso_assistant.db``). It does not
duplicate Document/Project/User/AuditLog/WorkflowRun; it only adds a dedicated
``semantic_analysis_runs`` table that references them.

The stored payload is the validated :class:`SemanticAnalysisResult` serialized as
JSON. API keys, secrets, raw prompts, and raw provider bodies are never stored.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from iso_assistant.analysis.contracts import SemanticAnalysisResult
from iso_assistant.db.models import SemanticAnalysisRun


class SemanticAnalysisRepository:
    """Repository for persisting and retrieving semantic analysis runs."""

    @staticmethod
    def save(
        db: Session,
        result: SemanticAnalysisResult,
        *,
        project_id: str,
        document_id: str | None = None,
        workflow_run_id: str | None = None,
    ) -> SemanticAnalysisRun:
        """Persist ``result`` and return the created row.

        The caller owns the transaction boundary (commit/rollback).
        """

        if not project_id or not project_id.strip():
            raise ValueError("project_id must not be empty")
        run = SemanticAnalysisRun(
            id=str(uuid.uuid4()),
            analysis_id=result.analysis_id,
            project_id=project_id,
            document_id=result.document_id or document_id,
            workflow_run_id=workflow_run_id,
            provider=result.provider,
            model=result.model,
            profile_id=result.profile_id,
            profile_version=result.profile_version,
            standard_edition=result.standard_edition,
            status=result.status.value,
            result_json=result.model_dump_json(),
        )
        db.add(run)
        db.flush()
        return run

    @staticmethod
    def find_by_analysis(
        db: Session, project_id: str, analysis_id: str
    ) -> SemanticAnalysisRun | None:
        """Return the stored run for ``(project_id, analysis_id)`` if present."""

        return (
            db.query(SemanticAnalysisRun)
            .filter(
                SemanticAnalysisRun.project_id == project_id,
                SemanticAnalysisRun.analysis_id == analysis_id,
            )
            .one_or_none()
        )

    @staticmethod
    def find_by_workflow_run(
        db: Session, project_id: str, workflow_run_id: str
    ) -> SemanticAnalysisRun | None:
        """Return the newest stored analysis for a workflow run in a project."""

        return (
            db.query(SemanticAnalysisRun)
            .filter(
                SemanticAnalysisRun.project_id == project_id,
                SemanticAnalysisRun.workflow_run_id == workflow_run_id,
            )
            .order_by(SemanticAnalysisRun.created_at.desc())
            .first()
        )

    @staticmethod
    def get(db: Session, run_id: str) -> SemanticAnalysisRun | None:
        return db.get(SemanticAnalysisRun, run_id)

    @staticmethod
    def list_for_project(
        db: Session, project_id: str, *, limit: int = 100
    ) -> list[SemanticAnalysisRun]:
        return (
            db.query(SemanticAnalysisRun)
            .filter(SemanticAnalysisRun.project_id == project_id)
            .order_by(SemanticAnalysisRun.created_at.desc())
            .limit(limit)
            .all()
        )

    @staticmethod
    def list_by_document(
        db: Session, project_id: str, document_id: str
    ) -> list[SemanticAnalysisRun]:
        return (
            db.query(SemanticAnalysisRun)
            .filter(
                SemanticAnalysisRun.project_id == project_id,
                SemanticAnalysisRun.document_id == document_id,
            )
            .order_by(SemanticAnalysisRun.created_at.desc())
            .all()
        )

    @staticmethod
    def result_of(run: SemanticAnalysisRun) -> SemanticAnalysisResult:
        """Deserialize the stored validated result."""

        return SemanticAnalysisResult.model_validate_json(run.result_json)


__all__ = ["SemanticAnalysisRepository"]
