"""Unit tests for deterministic document classification and retrieval (7.1.2)."""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy.orm import Session

from iso_assistant.constants import UserRole
from iso_assistant.db.models import AuditLog, Document, Project
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.llm.exceptions import LLMError
from iso_assistant.llm.fake import FakeLLMClient
from iso_assistant.services.document_intelligence_service import (
    METHOD_MANUAL,
    METHOD_RULE,
    STATUS_CLASSIFIED,
    DocumentIntelligenceNotFoundError,
    DocumentIntelligenceService,
)
from iso_assistant.services.document_taxonomy import (
    OTHER_CATEGORY_CODE,
    classify_by_keywords,
    validate_category,
)
from tests.conftest import make_user_context

DOCUMENT_TEXT = """Information Security Policy

1. Purpose
This policy defines how the organization protects information assets.

2. Access Control
Access to systems is granted on a least-privilege basis and reviewed quarterly.

3. Risk Management
Risks are identified, assessed, and treated according to the risk register.
"""


def _make_document(db: Session, project_id: str, text: str = DOCUMENT_TEXT) -> Document:
    document = Document(
        project_id=project_id,
        filename="policy.txt",
        file_type="TXT",
        file_extension=".txt",
        file_hash=uuid.uuid4().hex,
        file_size_bytes=len(text.encode("utf-8")),
        extraction_status="SUCCESS",
        raw_text=text,
    )
    db.add(document)
    db.flush()
    return document


def _project(db: Session) -> Project:
    project = Project(
        name=f"Classification Project {uuid.uuid4()}",
        organization_name="Test Org",
        scope_description="Test scope",
    )
    db.add(project)
    db.flush()
    return project


def test_taxonomy_rejects_unknown_category() -> None:
    with pytest.raises(ValueError):
        validate_category("NOT_A_CATEGORY")


def test_keyword_classifier_is_deterministic() -> None:
    first = classify_by_keywords(DOCUMENT_TEXT)
    second = classify_by_keywords(DOCUMENT_TEXT)
    assert first == second
    assert first
    assert first[0][0] != OTHER_CATEGORY_CODE


def test_process_document_classifies_and_indexes(in_memory_db: Session) -> None:
    project = _project(in_memory_db)
    document = _make_document(in_memory_db, project.id)
    user = make_user_context(
        in_memory_db, "analyst-1", UserRole.ANALYST, project.id
    )

    result = DocumentIntelligenceService.process_document(
        in_memory_db, document.id, user
    )

    assert result.classification.method == METHOD_RULE
    assert result.classification.status in {STATUS_CLASSIFIED, "NEEDS_REVIEW"}
    assert result.section_count >= 2
    assert result.passage_count >= 1

    sections = DocumentIntelligenceService.list_sections(
        in_memory_db, document.id, user
    )
    passages = DocumentIntelligenceService.list_passages(
        in_memory_db, document.id, user
    )
    assert [section.order_index for section in sections] == list(
        range(len(sections))
    )
    assert all(passage.document_id == document.id for passage in passages)
    assert all(passage.page_number is None for passage in passages)


def test_reprocessing_is_idempotent(in_memory_db: Session) -> None:
    project = _project(in_memory_db)
    document = _make_document(in_memory_db, project.id)
    user = make_user_context(
        in_memory_db, "analyst-2", UserRole.ANALYST, project.id
    )

    first = DocumentIntelligenceService.process_document(
        in_memory_db, document.id, user
    )
    second = DocumentIntelligenceService.process_document(
        in_memory_db, document.id, user
    )

    assert first.section_count == second.section_count
    assert first.passage_count == second.passage_count
    assert first.classification.category == second.classification.category

    first_sections = DocumentIntelligenceService.list_sections(
        in_memory_db, document.id, user
    )
    second_sections = DocumentIntelligenceService.list_sections(
        in_memory_db, document.id, user
    )
    assert [s.section_key for s in first_sections] == [
        s.section_key for s in second_sections
    ]


def test_ai_classification_is_validated(in_memory_db: Session) -> None:
    project = _project(in_memory_db)
    document = _make_document(in_memory_db, project.id)
    user = make_user_context(
        in_memory_db, "analyst-3", UserRole.ANALYST, project.id
    )
    client = FakeLLMClient(
        json.dumps(
            {
                "categories": ["ACCESS_CONTROL_POLICY"],
                "confidence": 0.9,
                "explanation": "Access control terms dominate.",
            }
        )
    )

    result = DocumentIntelligenceService.process_document(
        in_memory_db,
        document.id,
        user,
        use_ai=True,
        llm_client=client,
        model="fake-model",
    )

    assert result.classification.method == "AI"
    assert result.classification.category == "ACCESS_CONTROL_POLICY"
    assert result.classification.provider == "fake"
    assert client.call_count == 1


def test_ai_failure_falls_back_to_rules(in_memory_db: Session) -> None:
    project = _project(in_memory_db)
    document = _make_document(in_memory_db, project.id)
    user = make_user_context(
        in_memory_db, "analyst-4", UserRole.ANALYST, project.id
    )
    client = FakeLLMClient("unused", error=LLMError("provider unavailable"))

    result = DocumentIntelligenceService.process_document(
        in_memory_db,
        document.id,
        user,
        use_ai=True,
        llm_client=client,
        model="fake-model",
    )

    assert result.classification.method == METHOD_RULE
    assert result.classification.category != OTHER_CATEGORY_CODE
    assert "AI classification failed" in (result.classification.explanation or "")


def test_manual_correction_requires_review_permission(
    in_memory_db: Session,
) -> None:
    project = _project(in_memory_db)
    document = _make_document(in_memory_db, project.id)
    analyst = make_user_context(
        in_memory_db, "analyst-5", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-1", UserRole.AUDITOR, project.id
    )
    DocumentIntelligenceService.process_document(in_memory_db, document.id, analyst)

    with pytest.raises(UnauthorizedActionError):
        DocumentIntelligenceService.correct_classification(
            in_memory_db, document.id, "ACCESS_CONTROL_POLICY", analyst
        )

    corrected = DocumentIntelligenceService.correct_classification(
        in_memory_db, document.id, "ACCESS_CONTROL_POLICY", auditor
    )
    assert corrected.method == METHOD_MANUAL
    assert corrected.category == "ACCESS_CONTROL_POLICY"
    assert corrected.review_status == "ACCEPTED"

    audit_rows = (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.action == "DOCUMENT_CLASSIFICATION_CORRECTED")
        .all()
    )
    assert len(audit_rows) == 1


def test_retrieve_is_lexical_and_filtered(in_memory_db: Session) -> None:
    project = _project(in_memory_db)
    access_doc = _make_document(in_memory_db, project.id)
    risk_doc = _make_document(
        in_memory_db,
        project.id,
        "Risk Management\n\nRisks are identified and treated in the risk register.\n",
    )
    user = make_user_context(
        in_memory_db, "analyst-6", UserRole.ANALYST, project.id
    )
    DocumentIntelligenceService.process_document(in_memory_db, access_doc.id, user)
    DocumentIntelligenceService.process_document(in_memory_db, risk_doc.id, user)

    results = DocumentIntelligenceService.retrieve(
        in_memory_db, project.id, "access least privilege", user, limit=10
    )
    assert results
    assert all(result.retrieval_method == "LEXICAL" for result in results)
    assert results[0].document_id == access_doc.id
    assert results[0].explanation.startswith("Matched terms:")

    filtered = DocumentIntelligenceService.retrieve(
        in_memory_db,
        project.id,
        "risk register",
        user,
        category="RISK_ASSESSMENT",
        limit=10,
    )
    assert filtered
    assert all(result.document_id == risk_doc.id for result in filtered)


def test_retrieve_enforces_project_isolation(in_memory_db: Session) -> None:
    project_a = _project(in_memory_db)
    project_b = _project(in_memory_db)
    document = _make_document(in_memory_db, project_b.id)
    user = make_user_context(
        in_memory_db, "analyst-7", UserRole.ANALYST, project_a.id
    )
    DocumentIntelligenceService.process_document(
        in_memory_db,
        document.id,
        make_user_context(
            in_memory_db, "admin-1", UserRole.ADMINISTRATOR, project_b.id
        ),
    )

    assert (
        DocumentIntelligenceService.retrieve(
            in_memory_db, project_a.id, "policy", user
        )
        == []
    )
    with pytest.raises(UnauthorizedActionError):
        DocumentIntelligenceService.get_classification(
            in_memory_db, document.id, user
        )


def test_missing_document_raises_not_found(in_memory_db: Session) -> None:
    project = _project(in_memory_db)
    user = make_user_context(
        in_memory_db, "analyst-8", UserRole.ANALYST, project.id
    )
    with pytest.raises(DocumentIntelligenceNotFoundError):
        DocumentIntelligenceService.get_classification(
            in_memory_db, "missing-document", user
        )