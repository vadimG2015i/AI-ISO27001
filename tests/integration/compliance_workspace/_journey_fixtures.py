"""Shared seeding helpers for the Compliance Workspace acceptance suite (TASK 7.6.2.5).

These helpers seed only *test data* (documents, classifications, criterion sets,
passages, evidence and snapshots) directly through the ORM. All *behaviour* is
exercised through the real domain services and the real
:class:`JourneyOrchestratorService`; nothing here re-implements orchestration or
verification logic.
"""

from __future__ import annotations

from datetime import UTC, datetime

from iso_assistant.constants import UserRole
from iso_assistant.db.models import (
    AssessmentCriterionSet,
    AssessmentSnapshot,
    Document,
    DocumentClassification,
    DocumentPassage,
    ISOControl,
    PassageEvidence,
)
from iso_assistant.services.journey_orchestrator_service import (
    JourneyOrchestratorService as Svc,
)
from tests.conftest import make_user_context


def ctx(db, project_id, user_id="u-admin", role=UserRole.ADMINISTRATOR):
    return make_user_context(db, user_id, role, project_id)


def seed_control(db, control_id="A.5.1", *, title="Policies"):
    row = db.get(ISOControl, control_id)
    if row is not None:
        return row
    row = ISOControl(
        id=control_id,
        category="Annex A",
        theme="Organizational",
        title=title,
        summary="s",
    )
    db.add(row)
    db.flush()
    return row


def seed_document(db, project_id, *, hash_="e2e"):
    doc = Document(
        project_id=project_id,
        filename="policy.pdf",
        file_type="PDF",
        file_hash=hash_,
        file_size_bytes=10,
        extraction_status="SUCCESS",
    )
    db.add(doc)
    db.flush()
    return doc


def seed_classification(db, project_id, document_id, *, status="COMPLETED"):
    row = DocumentClassification(
        project_id=project_id,
        document_id=document_id,
        category="POLICY",
        status=status,
        review_status="PROPOSED",
    )
    db.add(row)
    db.flush()
    return row


def seed_passage(db, project_id, document_id, *, key="p1"):
    text = "The organization shall protect information."
    passage = DocumentPassage(
        project_id=project_id,
        document_id=document_id,
        section_key="4.1",
        passage_key=key,
        text=text,
        order_index=0,
        start_offset=0,
        end_offset=len(text),
        content_hash="hash-" + key,
    )
    db.add(passage)
    db.flush()
    return passage


def seed_evidence(db, project_id, document_id, passage, *, status="PROPOSED"):
    row = PassageEvidence(
        project_id=project_id,
        document_id=document_id,
        passage_id=passage.id,
        passage_key=passage.passage_key,
        section_key=passage.section_key,
        source_quote=passage.text,
        start_offset=passage.start_offset,
        end_offset=passage.end_offset,
        content_hash=passage.content_hash,
        origin="MANUAL",
        status=status,
        created_by="u-admin",
    )
    db.add(row)
    db.flush()
    return row


def seed_criterion_set(db, project_id, control_id, *, verified=True):
    now = datetime.now(UTC)
    row = AssessmentCriterionSet(
        project_id=project_id,
        control_id=control_id,
        scope="CONTROL",
        set_version="1.0",
        source_type="INTERNAL",
        source_title="Policy",
        criteria_json="[]",
        criteria_fingerprint="fp-" + control_id,
        completeness_status="COMPLETE" if verified else "UNVERIFIED",
        source_verification_status="VERIFIED" if verified else "UNVERIFIED",
        verified_by="u-reviewer" if verified else None,
        verified_at=now if verified else None,
        created_by="u-admin",
    )
    db.add(row)
    db.flush()
    return row


def seed_snapshot(
    db,
    project_id,
    control_id,
    criterion_set_id,
    *,
    version=1,
    approval_status="PENDING_HUMAN",
    supersedes=None,
):
    row = AssessmentSnapshot(
        project_id=project_id,
        control_id=control_id,
        supersedes_snapshot_id=supersedes,
        snapshot_version=version,
        schema_version="1.0",
        algorithm_version="1.0",
        status="COMPLIANT",
        rationale="seeded",
        evidence_fingerprint="ev-" + control_id,
        criteria_json="[]",
        criterion_set_id=criterion_set_id,
        approval_status=approval_status,
        approved_by="u-reviewer" if approval_status == "APPROVED" else None,
        approved_at=datetime.now(UTC) if approval_status == "APPROVED" else None,
        created_by="u-admin",
    )
    db.add(row)
    db.flush()
    return row


def run_to_stage(db, admin, project_id, journey_id, stage):
    """Begin then complete ``stage`` (no result refs). Returns the new state."""
    Svc.begin_stage(db, admin, project_id, journey_id, stage)
    return Svc.complete_stage(db, admin, project_id, journey_id, stage)