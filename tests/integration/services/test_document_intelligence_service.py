"""Integration tests for document intelligence schema and retrieval (7.1.2)."""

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
from iso_assistant.db.models import Document, Project
from iso_assistant.services.document_intelligence_service import (
    DocumentIntelligenceService,
)
from tests.conftest import make_user_context

TEXT = """Access Control Policy

1. Scope
This policy applies to all systems and staff.

2. Rules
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


def test_migration_is_idempotent_and_retrieval_works(migrated_db: Session) -> None:
    project = Project(
        name="Integration Project",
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
    user = make_user_context(
        migrated_db, "integration-analyst", UserRole.ANALYST, project.id
    )

    result = DocumentIntelligenceService.process_document(
        migrated_db, document.id, user
    )
    assert result.passage_count > 0

    retrieved = DocumentIntelligenceService.retrieve(
        migrated_db, project.id, "remote access authentication", user
    )
    assert retrieved
    assert retrieved[0].document_id == document.id
    assert retrieved[0].retrieval_method == "LEXICAL"
    assert retrieved[0].start_offset >= 0
    assert retrieved[0].end_offset > retrieved[0].start_offset