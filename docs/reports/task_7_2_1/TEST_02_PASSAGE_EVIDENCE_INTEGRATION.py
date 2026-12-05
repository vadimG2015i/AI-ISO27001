"""Integration tests for passage evidence schema and service (7.2.1)."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from iso_assistant.constants import UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.migrations import (
    SCHEMA_VERSION,
    apply_migrations,
    get_schema_version,
)
from iso_assistant.db.models import (
    ControlEvidenceLink,
    Document,
    DocumentPassage,
    ISOControl,
    Project,
)
from iso_assistant.services.passage_evidence_service import (
    PassageEvidenceService,
)
from tests.conftest import make_user_context

TEXT = """Access Control Policy

Authentication is required for all remote access.
"""


@pytest.fixture()
def migrated_db() -> Session:
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    apply_migrations(engine)
    apply_migrations(engine)
    assert get_schema_version(engine) == SCHEMA_VERSION
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_migration_is_idempotent_and_evidence_is_traceable(
    migrated_db: Session,
) -> None:
    project = Project(
        name="Traceability Project",
        organization_name="Test Org",
        scope_description="Test scope",
    )
    migrated_db.add(project)
    migrated_db.flush()
    document = Document(
        project_id=project.id,
        filename="access.txt",
        file_type="TXT",
        file_extension=".txt",
        file_hash=uuid.uuid4().hex,
        file_size_bytes=len(TEXT.encode("utf-8")),
        extraction_status="SUCCESS",
        raw_text=TEXT,
    )
    migrated_db.add(document)
    migrated_db.flush()
    passage = DocumentPassage(
        project_id=project.id,
        document_id=document.id,
        passage_key="pass-integration",
        text="Authentication is required for all remote access.",
        order_index=0,
        start_offset=0,
        end_offset=len("Authentication is required for all remote access."),
        content_hash=uuid.uuid4().hex,
    )
    migrated_db.add(passage)
    control = ISOControl(
        id="A.5.15",
        category="Annex A",
        theme="Organizational",
        title="Access control",
        summary="Access control rules.",
        guidance="Review access.",
    )
    migrated_db.add(control)
    migrated_db.flush()
    user = make_user_context(
        migrated_db, "integration-analyst", UserRole.ANALYST, project.id
    )

    view = PassageEvidenceService.create_from_passage(
        migrated_db,
        project.id,
        passage.id,
        user,
        control_ids=[control.id],
    )
    assert view.source_status == "CURRENT"
    assert view.control_links[0].control_id == control.id

    fetched = PassageEvidenceService.get(
        migrated_db, view.evidence_id, user, project_id=project.id
    )
    assert fetched.content_hash == passage.content_hash
    assert fetched.source_quote == passage.text


def test_legacy_document_link_survives_migration(migrated_db: Session) -> None:
    project = Project(
        name="Legacy Project",
        organization_name="Test Org",
        scope_description="Test scope",
    )
    migrated_db.add(project)
    migrated_db.flush()
    document = Document(
        project_id=project.id,
        filename="legacy.txt",
        file_type="TXT",
        file_extension=".txt",
        file_hash=uuid.uuid4().hex,
        file_size_bytes=10,
        extraction_status="SUCCESS",
        raw_text=TEXT,
    )
    migrated_db.add(document)
    migrated_db.flush()
    control = ISOControl(
        id="A.5.16",
        category="Annex A",
        theme="Organizational",
        title="Identity management",
        summary="Identity rules.",
        guidance="Review identities.",
    )
    migrated_db.add(control)
    migrated_db.add(
        ControlEvidenceLink(
            project_id=project.id,
            control_id=control.id,
            evidence_id=document.id,
            mapping_source="MANUAL_AUDITOR",
            mapping_reason="Legacy link.",
            review_status="ACCEPTED",
        )
    )
    migrated_db.flush()

    rows = (
        migrated_db.query(ControlEvidenceLink)
        .filter(ControlEvidenceLink.project_id == project.id)
        .all()
    )
    assert len(rows) == 1
    assert rows[0].review_status == "ACCEPTED"