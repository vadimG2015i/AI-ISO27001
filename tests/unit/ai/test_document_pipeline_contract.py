from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from iso_assistant.ai.pipeline import (
    DOCUMENT_PIPELINE_CONTRACT_VERSION,
    DocumentPipelineRequest,
    DocumentPipelineService,
    PipelineExecutionStatus,
    PipelineStage,
    PipelineStageStatus,
)
from iso_assistant.services.document_intelligence_service import DocumentIntelligenceService
from iso_assistant.services.document_service import DocumentService
from iso_assistant.services.passage_evidence_service import PassageEvidenceService


def _request(**overrides):
    values = {
        "project_id": "project-1",
        "filename": "policy.pdf",
        "content": b"%PDF-1.4 test",
    }
    values.update(overrides)
    return DocumentPipelineRequest(**values)


def test_pipeline_contract_is_explicit_and_versioned():
    request = _request()
    assert DOCUMENT_PIPELINE_CONTRACT_VERSION == "1.0"
    assert request.project_id == "project-1"
    assert request.content == b"%PDF-1.4 test"
    assert "content" not in request.model_dump()


def test_pipeline_request_rejects_missing_project_and_empty_content():
    with pytest.raises(ValidationError):
        _request(project_id="")
    with pytest.raises(ValidationError):
        _request(content=b"")


def test_pipeline_run_returns_completed_ingestion_and_indexing(monkeypatch):
    document = SimpleNamespace(id="doc-1", filename="policy.pdf", extraction_status="SUCCESS")
    processing = SimpleNamespace(
        document_id="doc-1",
        classification=SimpleNamespace(category="POLICY"),
        section_count=2,
        passage_count=4,
    )
    monkeypatch.setattr(DocumentService, "ingest_document", staticmethod(lambda *a, **k: document))
    monkeypatch.setattr(
        DocumentIntelligenceService,
        "process_document",
        staticmethod(lambda *a, **k: processing),
    )

    result = DocumentPipelineService.run(object(), object(), _request())

    assert result.status is PipelineExecutionStatus.COMPLETED
    assert result.document_id == "doc-1"
    assert result.completed_stages == (PipelineStage.INGESTION, PipelineStage.INDEXING)
    assert [stage.status for stage in result.stages] == [
        PipelineStageStatus.SUCCEEDED,
        PipelineStageStatus.SUCCEEDED,
    ]
    assert result.stages[1].output["passage_count"] == 4


def test_pipeline_run_reports_partial_when_indexing_fails(monkeypatch):
    document = SimpleNamespace(id="doc-2", filename="policy.pdf", extraction_status="SUCCESS")
    monkeypatch.setattr(DocumentService, "ingest_document", staticmethod(lambda *a, **k: document))

    def fail_index(*args, **kwargs):
        raise RuntimeError("private document text must not escape")

    monkeypatch.setattr(DocumentIntelligenceService, "process_document", staticmethod(fail_index))
    result = DocumentPipelineService.run(object(), object(), _request())

    assert result.status is PipelineExecutionStatus.PARTIAL
    assert result.document_id == "doc-2"
    assert result.completed_stages == (PipelineStage.INGESTION,)
    assert result.failed_stage is PipelineStage.INDEXING
    assert result.stages[-1].error is not None
    assert "private document text" not in result.stages[-1].error.message


def test_pipeline_run_reports_ingestion_failure_without_document_id(monkeypatch):
    def fail_ingest(*args, **kwargs):
        raise ValueError("private path")

    monkeypatch.setattr(DocumentService, "ingest_document", staticmethod(fail_ingest))
    result = DocumentPipelineService.run(object(), object(), _request())

    assert result.status is PipelineExecutionStatus.FAILED
    assert result.document_id is None
    assert result.failed_stage is PipelineStage.INGESTION
    assert result.stages[0].error is not None
    assert result.stages[0].error.category.value == "VALIDATION"
    assert "private path" not in result.stages[0].error.message


def test_evidence_stage_delegates_project_and_control_scope(monkeypatch):
    expected = SimpleNamespace(
        evidence_id="evidence-1",
        document_id="doc-3",
        control_links=[object(), object()],
        source_status="CURRENT",
    )
    captured = {}

    def create(db, project_id, passage_id, user_context, **kwargs):
        captured.update(project_id=project_id, passage_id=passage_id, kwargs=kwargs)
        return expected

    monkeypatch.setattr(PassageEvidenceService, "create_from_passage", staticmethod(create))
    from iso_assistant.ai.pipeline import PassageEvidenceRequest

    result = DocumentPipelineService.create_evidence(
        object(),
        object(),
        PassageEvidenceRequest(
            project_id="project-3",
            passage_id="passage-3",
            control_ids=("A.5.1", "A.5.2"),
        ),
    )

    assert result.status is PipelineStageStatus.SUCCEEDED
    assert result.document_id == "doc-3"
    assert result.output["evidence_id"] == "evidence-1"
    assert result.output["control_link_count"] == 2
    assert captured["project_id"] == "project-3"
    assert captured["passage_id"] == "passage-3"
    assert captured["kwargs"]["control_ids"] == ["A.5.1", "A.5.2"]
