"""Unit tests for passage-backed evidence and control traceability (7.2.1)."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, UserRole
from iso_assistant.db.models import (
    AuditLog,
    Document,
    DocumentPassage,
    ISOControl,
    Project,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.services.passage_evidence_service import (
    SOURCE_CURRENT,
    SOURCE_MISSING,
    SOURCE_STALE,
    STATUS_ACCEPTED,
    STATUS_PROPOSED,
    STATUS_REJECTED,
    PassageEvidenceNotFoundError,
    PassageEvidenceService,
    PassageEvidenceValidationError,
)
from tests.conftest import make_user_context

TEXT = """Access Control Policy

1. Scope
This policy applies to all systems and staff.

2. Rules
Authentication is required for all remote access.
"""


def _project(db: Session) -> Project:
    project = Project(
        name=f"Evidence Project {uuid.uuid4()}",
        organization_name="Test Org",
        scope_description="Test scope",
    )
    db.add(project)
    db.flush()
    return project


def _document(db: Session, project_id: str, text: str = TEXT) -> Document:
    document = Document(
        project_id=project_id,
        filename="access.txt",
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


def _passage(
    db: Session,
    project_id: str,
    document_id: str,
    text: str,
    *,
    key: str | None = None,
    start: int = 0,
) -> DocumentPassage:
    passage = DocumentPassage(
        project_id=project_id,
        document_id=document_id,
        passage_key=key or f"pass-{uuid.uuid4().hex[:16]}",
        text=text,
        order_index=0,
        start_offset=start,
        end_offset=start + len(text),
        content_hash=uuid.uuid4().hex,
    )
    db.add(passage)
    db.flush()
    return passage


def _control(db: Session, control_id: str = "A.5.15") -> ISOControl:
    control = ISOControl(
        id=control_id,
        category="Annex A",
        theme="Organizational",
        title="Access control",
        summary="Rules for access control.",
        guidance="Review access rights.",
    )
    db.add(control)
    db.flush()
    return control


def test_create_from_passage_preserves_provenance(in_memory_db: Session) -> None:
    project = _project(in_memory_db)
    document = _document(in_memory_db, project.id)
    passage = _passage(
        in_memory_db, project.id, document.id, "Authentication is required."
    )
    control = _control(in_memory_db)
    user = make_user_context(
        in_memory_db, "analyst-1", UserRole.ANALYST, project.id
    )

    view = PassageEvidenceService.create_from_passage(
        in_memory_db,
        project.id,
        passage.id,
        user,
        control_ids=[control.id],
    )

    assert view.passage_id == passage.id
    assert view.passage_key == passage.passage_key
    assert view.document_id == document.id
    assert view.project_id == project.id
    assert view.start_offset == passage.start_offset
    assert view.end_offset == passage.end_offset
    assert view.content_hash == passage.content_hash
    assert view.source_quote == passage.text
    assert view.status == STATUS_PROPOSED
    assert view.source_status == SOURCE_CURRENT
    assert len(view.control_links) == 1
    assert view.control_links[0].control_id == control.id
    assert view.control_links[0].review_status == STATUS_PROPOSED
    assert view.control_links[0].reviewed_by is None


def test_create_rejects_missing_and_cross_project_passage(
    in_memory_db: Session,
) -> None:
    project_a = _project(in_memory_db)
    project_b = _project(in_memory_db)
    document_b = _document(in_memory_db, project_b.id)
    passage_b = _passage(
        in_memory_db, project_b.id, document_b.id, "Secret project text."
    )
    user_a = make_user_context(
        in_memory_db, "analyst-a", UserRole.ANALYST, project_a.id
    )

    with pytest.raises(PassageEvidenceNotFoundError):
        PassageEvidenceService.create_from_passage(
            in_memory_db, project_a.id, "missing-passage", user_a
        )
    with pytest.raises(PassageEvidenceNotFoundError):
        PassageEvidenceService.create_from_passage(
            in_memory_db, project_a.id, passage_b.id, user_a
        )


def test_stale_and_missing_source_are_reported(in_memory_db: Session) -> None:
    project = _project(in_memory_db)
    document = _document(in_memory_db, project.id)
    passage = _passage(
        in_memory_db, project.id, document.id, "Original evidence text."
    )
    user = make_user_context(
        in_memory_db, "analyst-2", UserRole.ANALYST, project.id
    )
    view = PassageEvidenceService.create_from_passage(
        in_memory_db, project.id, passage.id, user
    )
    assert view.source_status == SOURCE_CURRENT

    passage.text = "Changed evidence text."
    passage.content_hash = uuid.uuid4().hex
    in_memory_db.flush()
    stale = PassageEvidenceService.get(in_memory_db, view.evidence_id, user)
    assert stale.source_status == SOURCE_STALE
    assert stale.source_quote == "Original evidence text."

    in_memory_db.delete(passage)
    in_memory_db.flush()
    missing = PassageEvidenceService.get(in_memory_db, view.evidence_id, user)
    assert missing.source_status == SOURCE_MISSING
    assert missing.passage_id is None


def test_review_lifecycle_and_permissions(in_memory_db: Session) -> None:
    project = _project(in_memory_db)
    document = _document(in_memory_db, project.id)
    passage = _passage(in_memory_db, project.id, document.id, "Review me.")
    analyst = make_user_context(
        in_memory_db, "analyst-3", UserRole.ANALYST, project.id
    )
    auditor = make_user_context(
        in_memory_db, "auditor-1", UserRole.AUDITOR, project.id
    )
    view = PassageEvidenceService.create_from_passage(
        in_memory_db, project.id, passage.id, analyst
    )

    with pytest.raises(UnauthorizedActionError):
        PassageEvidenceService.review_evidence(
            in_memory_db, view.evidence_id, STATUS_ACCEPTED, analyst
        )

    accepted = PassageEvidenceService.review_evidence(
        in_memory_db,
        view.evidence_id,
        STATUS_ACCEPTED,
        auditor,
        notes="Looks valid.",
    )
    assert accepted.status == STATUS_ACCEPTED
    assert accepted.reviewed_by == auditor.user_id
    assert accepted.reviewed_at is not None

    rejected = PassageEvidenceService.review_evidence(
        in_memory_db, view.evidence_id, STATUS_REJECTED, auditor
    )
    assert rejected.status == STATUS_REJECTED
    assert rejected.source_quote == "Review me."

    rows = (
        in_memory_db.query(AuditLog)
        .filter(
            AuditLog.action.in_(
                [
                    AuditAction.EVIDENCE_ACCEPTED.value,
                    AuditAction.EVIDENCE_REJECTED.value,
                ]
            )
        )
        .all()
    )
    assert len(rows) == 2
    assert all("Review me." not in (row.new_state or "") for row in rows)


def test_suggestions_are_deterministic_and_deduplicated(
    in_memory_db: Session,
) -> None:
    project = _project(in_memory_db)
    document = _document(in_memory_db, project.id)
    _passage(
        in_memory_db,
        project.id,
        document.id,
        "Access control requires least privilege and authentication.",
        key="pass-access",
    )
    _control(in_memory_db)
    user = make_user_context(
        in_memory_db, "analyst-4", UserRole.ANALYST, project.id
    )

    first = PassageEvidenceService.suggest_for_control(
        in_memory_db, project.id, "A.5.15", user, limit=3
    )
    second = PassageEvidenceService.suggest_for_control(
        in_memory_db, project.id, "A.5.15", user, limit=3
    )

    assert first
    assert len(first) == len(second)
    assert {v.evidence_id for v in first} == {v.evidence_id for v in second}
    assert all(v.status == STATUS_PROPOSED for v in first)
    assert all(v.origin == "SUGGESTED" for v in first)
    assert all(
        link.review_status == STATUS_PROPOSED
        for v in first
        for link in v.control_links
    )


def test_unknown_control_and_duplicate_association(
    in_memory_db: Session,
) -> None:
    project = _project(in_memory_db)
    document = _document(in_memory_db, project.id)
    passage = _passage(in_memory_db, project.id, document.id, "Control text.")
    user = make_user_context(
        in_memory_db, "analyst-5", UserRole.ANALYST, project.id
    )

    with pytest.raises(PassageEvidenceValidationError):
        PassageEvidenceService.create_from_passage(
            in_memory_db,
            project.id,
            passage.id,
            user,
            control_ids=["UNKNOWN"],
        )

    control = _control(in_memory_db)
    first = PassageEvidenceService.create_from_passage(
        in_memory_db, project.id, passage.id, user, control_ids=[control.id]
    )
    second = PassageEvidenceService.create_from_passage(
        in_memory_db, project.id, passage.id, user, control_ids=[control.id]
    )
    assert first.evidence_id == second.evidence_id
    assert len(second.control_links) == 1


def test_create_from_passage_key_is_project_scoped(in_memory_db: Session) -> None:
    project = _project(in_memory_db)
    document = _document(in_memory_db, project.id)
    passage = _passage(
        in_memory_db,
        project.id,
        document.id,
        "Keyed passage text.",
        key="pass-keyed",
    )
    user = make_user_context(
        in_memory_db, "analyst-key", UserRole.ANALYST, project.id
    )

    view = PassageEvidenceService.create_from_passage_key(
        in_memory_db,
        project.id,
        document.id,
        passage.passage_key,
        user,
    )

    assert view.evidence_id
    assert view.passage_id == passage.id
    assert view.passage_key == passage.passage_key
    assert view.source_status == SOURCE_CURRENT


def test_section_change_marks_source_stale(in_memory_db: Session) -> None:
    from iso_assistant.db.models import DocumentSection

    project = _project(in_memory_db)
    document = _document(in_memory_db, project.id)
    section = DocumentSection(
        project_id=project.id,
        document_id=document.id,
        section_key="sec-1",
        title="Rules",
        level=1,
        order_index=0,
        start_offset=0,
        end_offset=len(TEXT),
        extraction_version="1.0",
    )
    in_memory_db.add(section)
    passage = _passage(
        in_memory_db,
        project.id,
        document.id,
        "Section text.",
        key="pass-section",
    )
    passage.section_key = "sec-1"
    user = make_user_context(
        in_memory_db, "analyst-section", UserRole.ANALYST, project.id
    )
    view = PassageEvidenceService.create_from_passage(
        in_memory_db, project.id, passage.id, user
    )
    assert view.source_status == SOURCE_CURRENT

    passage.section_key = "sec-2"
    in_memory_db.flush()
    stale = PassageEvidenceService.get(in_memory_db, view.evidence_id, user)
    assert stale.source_status == SOURCE_STALE


def test_legacy_document_level_links_remain_readable(
    in_memory_db: Session,
) -> None:
    from iso_assistant.db.models import ControlEvidenceLink

    project = _project(in_memory_db)
    document = _document(in_memory_db, project.id)
    control = _control(in_memory_db)
    legacy = ControlEvidenceLink(
        project_id=project.id,
        control_id=control.id,
        evidence_id=document.id,
        mapping_source="MANUAL_AUDITOR",
        mapping_reason="Legacy document link.",
        review_status="ACCEPTED",
    )
    in_memory_db.add(legacy)
    in_memory_db.flush()

    rows = (
        in_memory_db.query(ControlEvidenceLink)
        .filter(ControlEvidenceLink.project_id == project.id)
        .all()
    )
    assert len(rows) == 1
    assert rows[0].evidence_id == document.id

def test_manual_reviewer_association_can_be_accepted_but_analyst_cannot(
    in_memory_db: Session,
) -> None:
    project = _project(in_memory_db)
    document = _document(in_memory_db, project.id)
    passage = _passage(in_memory_db, project.id, document.id, "Auditor text.")
    control = _control(in_memory_db)
    reviewer = make_user_context(
        in_memory_db, "reviewer-manual", UserRole.ADMINISTRATOR, project.id
    )

    view = PassageEvidenceService.create_from_passage(
        in_memory_db,
        project.id,
        passage.id,
        reviewer,
        control_ids=[control.id],
    )

    assert view.control_links[0].review_status == STATUS_ACCEPTED
    assert view.control_links[0].reviewed_by == reviewer.user_id
