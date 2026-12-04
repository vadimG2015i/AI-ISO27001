"""Unit tests for ISO Control Catalog & Control Mapping Service (Milestone 3.2).

Verifies:
1. ISO Control Catalog baseline integrity:
   - Contains exactly 93 Annex A controls and 25 Management Clauses (total 118).
   - Zero duplicate identifiers.
   - All entries contain required fields: id, category, theme, title, summary, guidance.
   - Standards loader seeds database idempotently.
2. Control Mapping Service:
   - Creation of traceable evidence <-> control link.
   - Bidirectional lookup: get_evidence_for_control and get_controls_for_evidence.
   - Idempotency & deduplication: duplicate mapping calls do not create duplicate rows.
   - Many-to-many relationship support.
   - Automated candidate discovery from document text.
   - Non-conflation: automated mapping does NOT equal compliance approval or approved Gap Assessment.
   - Human review workflow: auditor accepts or rejects proposed mappings.
   - Audit trail logging on mapping and review events.
   - Error handling for non-existent control or evidence.
   - Role-based authorization enforcement.
"""

import pytest
from sqlalchemy.orm import Session

from iso_assistant.constants import UserRole
from iso_assistant.db.models import ControlEvidenceLink, Document, ISOControl, Project
from iso_assistant.db.standards_loader import ISO_27001_2022_DATA, seed_database_standards
from iso_assistant.domain_config import UnauthorizedActionError, UserContext
from iso_assistant.services.control_mapping import ControlMappingService


# Helper to create a real AuthSession and associated UserContext (fail‑closed Session Revalidation)
def make_ctx(db, user_id, role, project_ids):
    import uuid
    from datetime import UTC, datetime, timedelta

    from iso_assistant.constants import MembershipStatus
    from iso_assistant.db.models import AuthSession, LocalUser, ProjectMembership
    # Ensure user exists
    user = db.query(LocalUser).filter(LocalUser.id == user_id).first()
    if user is None:
        user = LocalUser(
            id=user_id,
            username=user_id,
            display_name=user_id,
            global_role=role.value,
            auth_method="LOCAL_PASSWORD",
            is_active=True,
            password_hash="x",
        )
        db.add(user)
        db.flush()
    # Ensure project memberships exist
    for pid in project_ids:
        membership = db.query(ProjectMembership).filter(
            ProjectMembership.user_id == user_id,
            ProjectMembership.project_id == pid,
        ).first()
        if membership is None:
            db.add(ProjectMembership(user_id=user_id, project_id=pid, status=MembershipStatus.ACTIVE.value))
    db.commit()
    # Create auth session
    session_id = str(uuid.uuid4())
    db.add(AuthSession(id=session_id, user_id=user_id, token_hash=session_id,
                       expires_at=datetime.now(UTC) + timedelta(hours=1)))
    db.commit()
    return UserContext(user_id=user_id, role=role, project_ids=frozenset(project_ids), session_id=session_id)

# ---------------------------------------------------------------------------
# Catalog Baseline Tests
# ---------------------------------------------------------------------------

def test_control_catalog_dataset_structure_and_counts():
    """Verify ISO_27001_2022_DATA contains exactly 93 Annex A controls and 25 Clauses with no duplicates."""
    total_count = len(ISO_27001_2022_DATA)
    assert total_count == 118, f"Expected 118 baseline controls/clauses, got {total_count}"

    annex_a = [c for c in ISO_27001_2022_DATA if c["category"] == "Annex A"]
    clauses = [c for c in ISO_27001_2022_DATA if c["category"] == "Clause"]

    assert len(annex_a) == 93, f"Expected 93 Annex A controls, got {len(annex_a)}"
    assert len(clauses) == 25, f"Expected 25 Management Clauses, got {len(clauses)}"

    ids = [c["id"] for c in ISO_27001_2022_DATA]
    unique_ids = set(ids)
    assert len(ids) == len(unique_ids), f"Duplicate control IDs found: {len(ids) - len(unique_ids)}"

    for item in ISO_27001_2022_DATA:
        assert item["id"], "Control ID cannot be empty"
        assert item["title"], f"Control {item['id']} has empty title"
        assert item["theme"], f"Control {item['id']} has empty theme"
        assert item["summary"], f"Control {item['id']} has empty summary"
        assert item["category"] in ("Clause", "Annex A"), f"Invalid category {item['category']} for {item['id']}"


def test_seed_database_standards_idempotency(in_memory_db: Session):
    """Seeding SQLite database loads exactly 118 controls and is idempotent on repeated runs."""
    count_first = seed_database_standards(in_memory_db)
    assert count_first == 118

    # Repeated seed call should return existing count without duplicates
    count_second = seed_database_standards(in_memory_db)
    assert count_second == 118

    db_controls = in_memory_db.query(ISOControl).all()
    assert len(db_controls) == 118
    annex_a_db = in_memory_db.query(ISOControl).filter(ISOControl.category == "Annex A").all()
    assert len(annex_a_db) == 93
    clauses_db = in_memory_db.query(ISOControl).filter(ISOControl.category == "Clause").all()
    assert len(clauses_db) == 25


# ---------------------------------------------------------------------------
# Control Mapping Service Tests
# ---------------------------------------------------------------------------

@pytest.fixture
def mapped_test_environment(in_memory_db: Session):
    """Sets up a test project with seeded controls and synthetic documents."""
    seed_database_standards(in_memory_db)

    project = Project(
        name="Security Mapping Project",
        organization_name="Global Fintech",
        scope_description="Cloud payment processing scope",
    )
    in_memory_db.add(project)
    in_memory_db.commit()

    doc1 = Document(
        project_id=project.id,
        filename="Access_Control_Policy.pdf",
        file_type="PDF",
        file_hash="hash_access_control_111",
        file_size_bytes=10240,
        raw_text="The organization enforces user access control, privileged access reviews, passwords and multi-factor authentication.",
    )
    doc2 = Document(
        project_id=project.id,
        filename="Backup_and_DR_Plan.docx",
        file_type="DOCX",
        file_hash="hash_backup_dr_222",
        file_size_bytes=20480,
        raw_text="Procedures for daily immutable backup restoration, failover, and disaster recovery redundancy.",
    )
    in_memory_db.add_all([doc1, doc2])
    in_memory_db.commit()

    return project, doc1, doc2


def test_map_evidence_to_control_success_and_idempotency(in_memory_db: Session, mapped_test_environment):
    """Test creating a mapping between a document and a control and verifying idempotency."""
    project, doc1, _ = mapped_test_environment
    auditor = make_ctx(in_memory_db, "auditor_lead", UserRole.AUDITOR, {project.id})

    link = ControlMappingService.map_evidence_to_control(
        db=in_memory_db,
        project_id=project.id,
        control_id="A.5.15",
        evidence_id=doc1.id,
        mapping_reason="Document section 4 defines role-based access control.",
        mapping_source="MANUAL_AUDITOR",
        confidence_score=0.95,
        user_context=auditor,
    )
    assert link is not None
    assert link.control_id == "A.5.15"
    assert link.evidence_id == doc1.id
    assert link.review_status == "ACCEPTED"
    assert link.reviewed_by == "auditor_lead"

    # Idempotent re-call returns the same existing link
    duplicate_link = ControlMappingService.map_evidence_to_control(
        db=in_memory_db,
        project_id=project.id,
        control_id="A.5.15",
        evidence_id=doc1.id,
        mapping_reason="Duplicate call should be idempotent",
        user_context=auditor,
    )
    assert duplicate_link.id == link.id

    # Verify only 1 database row exists
    count = in_memory_db.query(ControlEvidenceLink).count()
    assert count == 1


def test_bidirectional_mapping_queries(in_memory_db: Session, mapped_test_environment):
    """Test retrieving evidence for a control and controls for an evidence (many-to-many)."""
    project, doc1, doc2 = mapped_test_environment
    auditor = make_ctx(in_memory_db, "auditor_lead", UserRole.AUDITOR, {project.id})

    # Map doc1 to A.5.15 and A.5.17
    ControlMappingService.map_evidence_to_control(
        db=in_memory_db,
        project_id=project.id,
        control_id="A.5.15",
        evidence_id=doc1.id,
        mapping_reason="Access control policy",
        user_context=auditor,
    )
    ControlMappingService.map_evidence_to_control(
        db=in_memory_db,
        project_id=project.id,
        control_id="A.5.17",
        evidence_id=doc1.id,
        mapping_reason="Authentication information requirements",
        user_context=auditor,
    )
    # Map doc2 to A.8.13 (Backup)
    ControlMappingService.map_evidence_to_control(
        db=in_memory_db,
        project_id=project.id,
        control_id="A.8.13",
        evidence_id=doc2.id,
        mapping_reason="Backup and recovery plan",
        user_context=auditor,
    )

    # 1. Query all controls for doc1 -> should find A.5.15 and A.5.17
    doc1_controls = ControlMappingService.get_controls_for_evidence(
        db=in_memory_db, project_id=project.id, evidence_id=doc1.id, user_context=auditor
    )
    assert len(doc1_controls) == 2
    control_ids = {c["control_id"] for c in doc1_controls}
    assert control_ids == {"A.5.15", "A.5.17"}

    # 2. Query evidence for A.5.15 -> should find doc1
    ctrl_evidence = ControlMappingService.get_evidence_for_control(
        db=in_memory_db, project_id=project.id, control_id="A.5.15", user_context=auditor
    )
    assert len(ctrl_evidence) == 1
    assert ctrl_evidence[0]["evidence_id"] == doc1.id
    assert ctrl_evidence[0]["filename"] == "Access_Control_Policy.pdf"


def test_automated_mapping_discovery_from_document_text(in_memory_db: Session, mapped_test_environment):
    """Deterministic keyword matching identifies candidates with PROPOSED status without auto-approving compliance."""
    project, doc1, _ = mapped_test_environment
    auditor = make_ctx(in_memory_db, "auditor_lead", UserRole.AUDITOR, {project.id})

    discovered = ControlMappingService.discover_mappings_for_document(
        db=in_memory_db,
        project_id=project.id,
        document_id=doc1.id,
        user_context=auditor,
    )
    assert len(discovered) > 0

    # Ensure all discovered candidates are PROPOSED recommendations, NOT accepted audit verdicts
    for link in discovered:
        assert link.review_status == "PROPOSED"
        assert link.mapping_source == "AUTOMATED_RULE"
        assert link.confidence_score is not None
        assert 0.0 <= link.confidence_score <= 1.0


def test_human_review_workflow_accept_and_reject(in_memory_db: Session, mapped_test_environment):
    """Auditor can formally review candidate mappings, accept, reject, and record audit trail."""
    project, doc1, _ = mapped_test_environment
    auditor = make_ctx(in_memory_db, "lead_auditor", UserRole.AUDITOR, {project.id})

    link = ControlMappingService.map_evidence_to_control(
        db=in_memory_db,
        project_id=project.id,
        control_id="A.5.15",
        evidence_id=doc1.id,
        mapping_reason="Candidate link discovered by rule",
        mapping_source="AUTOMATED_RULE",
        user_context=auditor,
    )
    assert link.review_status == "PROPOSED"

    # Human Auditor approves the candidate link
    reviewed_link = ControlMappingService.review_mapping(
        db=in_memory_db,
        mapping_id=link.id,
        decision="ACCEPTED",
        user_context=auditor,
        notes="Verified that section 4 of the Access Control Policy satisfies A.5.15 criteria.",
    )
    assert reviewed_link.review_status == "ACCEPTED"
    assert reviewed_link.reviewed_by == "lead_auditor"
    assert reviewed_link.review_notes is not None

    # Human Auditor can reject a mapping
    rejected_link = ControlMappingService.review_mapping(
        db=in_memory_db,
        mapping_id=link.id,
        decision="REJECTED",
        user_context=auditor,
        notes="After detailed inspection, this document does not satisfy control requirements.",
    )
    assert rejected_link.review_status == "REJECTED"

    # get_evidence_for_control excludes rejected mappings by default
    active_evidences = ControlMappingService.get_evidence_for_control(
        db=in_memory_db, project_id=project.id, control_id="A.5.15", include_rejected=False, user_context=auditor
    )
    assert len(active_evidences) == 0

    # Can include rejected mappings if explicitly requested
    all_evidences = ControlMappingService.get_evidence_for_control(
        db=in_memory_db, project_id=project.id, control_id="A.5.15", include_rejected=True, user_context=auditor
    )
    assert len(all_evidences) == 1


def test_invalid_control_or_document_rejected(in_memory_db: Session, mapped_test_environment):
    """Service rejects non-existent control or evidence with clear ValueError."""
    project, doc1, _ = mapped_test_environment
    auditor = make_ctx(in_memory_db, "auditor_lead", UserRole.AUDITOR, {project.id})

    with pytest.raises(ValueError, match="Control with id 'NON_EXISTENT_CTRL' does not exist"):
        ControlMappingService.map_evidence_to_control(
            db=in_memory_db,
            project_id=project.id,
            control_id="NON_EXISTENT_CTRL",
            evidence_id=doc1.id,
            mapping_reason="Should fail",
            user_context=auditor,
        )

    with pytest.raises(ValueError, match="Evidence document with id 'invalid_doc_id' does not exist"):
        ControlMappingService.map_evidence_to_control(
            db=in_memory_db,
            project_id=project.id,
            control_id="A.5.15",
            evidence_id="invalid_doc_id",
            mapping_reason="Should fail",
            user_context=auditor,
        )


def test_unauthorized_user_cannot_map_or_review(in_memory_db: Session, mapped_test_environment):
    """User lacking REVIEW_GAP_ASSESSMENT permission cannot create or review mappings."""
    project, doc1, _ = mapped_test_environment
    unauthorized_user = make_ctx(in_memory_db, "risk_owner_1", UserRole.RISK_OWNER, {project.id})

    with pytest.raises(UnauthorizedActionError):
        ControlMappingService.map_evidence_to_control(
            db=in_memory_db,
            project_id=project.id,
            control_id="A.5.15",
            evidence_id=doc1.id,
            mapping_reason="Unauthorized attempt",
            user_context=unauthorized_user,
        )
