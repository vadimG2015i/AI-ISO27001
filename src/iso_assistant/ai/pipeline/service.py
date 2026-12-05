"""Version 1 adapter over the existing document processing services."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from iso_assistant.ai.pipeline.contracts import (
    DocumentIndexRequest,
    DocumentPipelineRequest,
    DocumentPipelineResult,
    PassageEvidenceRequest,
    PipelineErrorCategory,
    PipelineExecutionStatus,
    PipelineStage,
    PipelineStageError,
    PipelineStageResult,
    PipelineStageStatus,
)
from iso_assistant.domain_config import UnauthorizedActionError, UserContext
from iso_assistant.extractors.base import DocumentExtractionError
from iso_assistant.llm.contracts import LLMClient
from iso_assistant.llm.exceptions import LLMError
from iso_assistant.security.file_validator import (
    DocumentValidationError,
    DuplicateDocumentError,
)
from iso_assistant.services.document_intelligence_service import (
    DocumentIntelligenceNotFoundError,
    DocumentIntelligenceService,
)
from iso_assistant.services.document_service import DocumentPostCommitError, DocumentService
from iso_assistant.services.passage_evidence_service import (
    PassageEvidenceNotFoundError,
    PassageEvidenceService,
    PassageEvidenceValidationError,
)


class DocumentPipelineService:
    """Expose versioned stage contracts while delegating to existing services.

    Ingestion and indexing retain their existing transaction boundaries. If
    indexing fails after ingestion commits, ``run`` returns PARTIAL and the
    persisted ``document_id`` can be passed to ``index_document`` without
    re-uploading the file. Evidence creation is a separate explicit operation
    so human review and control association remain deliberate.
    """

    @staticmethod
    def _error(exc: Exception) -> PipelineStageError:
        if isinstance(exc, DuplicateDocumentError):
            category = PipelineErrorCategory.DUPLICATE
        elif isinstance(exc, (DocumentValidationError, ValueError)):
            category = PipelineErrorCategory.VALIDATION
        elif isinstance(exc, UnauthorizedActionError):
            category = PipelineErrorCategory.AUTHORIZATION
        elif isinstance(exc, DocumentExtractionError):
            category = PipelineErrorCategory.EXTRACTION
        elif isinstance(exc, LLMError):
            category = PipelineErrorCategory.PROVIDER
        elif isinstance(exc, (DocumentIntelligenceNotFoundError, PassageEvidenceNotFoundError)):
            category = PipelineErrorCategory.NOT_FOUND
        elif isinstance(exc, PassageEvidenceValidationError):
            category = PipelineErrorCategory.VALIDATION
        else:
            category = PipelineErrorCategory.UNEXPECTED
        # Never expose exception text, file paths, document content or provider details.
        retryable = category is PipelineErrorCategory.PROVIDER
        return PipelineStageError(
            category=category,
            code=type(exc).__name__,
            retryable=retryable,
            message="The document processing stage could not be completed.",
        )

    @classmethod
    def run(
        cls,
        db: Session,
        user_context: UserContext | None,
        request: DocumentPipelineRequest,
        *,
        upload_dir: Path | None = None,
        llm_client: LLMClient | None = None,
        model: str | None = None,
    ) -> DocumentPipelineResult:
        """Ingest and index one document, preserving partial-stage outcomes."""

        try:
            document = DocumentService.ingest_document(
                db,
                request.project_id,
                request.filename,
                request.content,
                upload_dir=upload_dir,
                user_context=user_context,
            )
        except Exception as exc:  # stage boundary converts failures to contract results
            persisted_id = exc.document_id if isinstance(exc, DocumentPostCommitError) else None
            failed = PipelineStageResult(
                stage=PipelineStage.INGESTION,
                status=PipelineStageStatus.FAILED,
                document_id=persisted_id,
                error=cls._error(exc),
            )
            return DocumentPipelineResult(
                status=(
                    PipelineExecutionStatus.PARTIAL
                    if persisted_id is not None
                    else PipelineExecutionStatus.FAILED
                ),
                document_id=persisted_id,
                stages=(failed,),
                failed_stage=PipelineStage.INGESTION,
            )

        ingested = PipelineStageResult(
            stage=PipelineStage.INGESTION,
            status=PipelineStageStatus.SUCCEEDED,
            document_id=document.id,
            output={"filename": document.filename, "extraction_status": document.extraction_status},
        )
        indexed = cls.index_document(
            db,
            user_context,
            DocumentIndexRequest(
                document_id=document.id,
                use_ai=request.use_ai,
                force_reindex=request.force_reindex,
            ),
            llm_client=llm_client,
            model=model,
        )
        if indexed.status is PipelineStageStatus.FAILED:
            return DocumentPipelineResult(
                status=PipelineExecutionStatus.PARTIAL,
                document_id=document.id,
                stages=(ingested, indexed),
                completed_stages=(PipelineStage.INGESTION,),
                failed_stage=PipelineStage.INDEXING,
            )
        return DocumentPipelineResult(
            status=PipelineExecutionStatus.COMPLETED,
            document_id=document.id,
            stages=(ingested, indexed),
            completed_stages=(PipelineStage.INGESTION, PipelineStage.INDEXING),
        )

    @classmethod
    def index_document(
        cls,
        db: Session,
        user_context: UserContext | None,
        request: DocumentIndexRequest,
        *,
        llm_client: LLMClient | None = None,
        model: str | None = None,
    ) -> PipelineStageResult:
        """Run or retry indexing for an already persisted document."""

        try:
            result = DocumentIntelligenceService.process_document(
                db,
                request.document_id,
                user_context,
                use_ai=request.use_ai,
                llm_client=llm_client,
                model=model,
                force=request.force_reindex,
            )
        except Exception as exc:  # stage boundary converts failures to contract results
            return PipelineStageResult(
                stage=PipelineStage.INDEXING,
                status=PipelineStageStatus.FAILED,
                document_id=request.document_id,
                error=cls._error(exc),
            )
        return PipelineStageResult(
            stage=PipelineStage.INDEXING,
            status=PipelineStageStatus.SUCCEEDED,
            document_id=result.document_id,
            output={
                "category": result.classification.category,
                "section_count": result.section_count,
                "passage_count": result.passage_count,
            },
        )

    @classmethod
    def create_evidence(
        cls,
        db: Session,
        user_context: UserContext | None,
        request: PassageEvidenceRequest,
        *,
        commit: bool = True,
    ) -> PipelineStageResult:
        """Create provenance-backed evidence and optional control mappings."""

        try:
            evidence = PassageEvidenceService.create_from_passage(
                db,
                request.project_id,
                request.passage_id,
                user_context,
                control_ids=list(request.control_ids),
                origin=request.origin,
                mapping_reason=request.mapping_reason,
                commit=commit,
            )
        except Exception as exc:  # stage boundary converts failures to contract results
            return PipelineStageResult(
                stage=PipelineStage.EVIDENCE,
                status=PipelineStageStatus.FAILED,
                error=cls._error(exc),
            )
        return PipelineStageResult(
            stage=PipelineStage.EVIDENCE,
            status=PipelineStageStatus.SUCCEEDED,
            document_id=evidence.document_id,
            output={
                "evidence_id": evidence.evidence_id,
                "control_link_count": len(evidence.control_links),
                "source_status": evidence.source_status,
            },
        )


__all__ = ["DocumentPipelineService"]
