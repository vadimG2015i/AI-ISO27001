"""TASK 7.6.2.5 - Project isolation for the compliance workspace journey.

A journey started in one project must be invisible and inaccessible from another
project, and cross-project documents must be rejected at start time.
"""

from __future__ import annotations

import pytest

from iso_assistant.db.models import Project
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.journey.contracts import StageId
from iso_assistant.journey.errors import JourneyNotFoundError
from iso_assistant.services.journey_orchestrator_service import (
    JourneyOrchestratorService as Svc,
)
from tests.integration.compliance_workspace._journey_fixtures import (
    ctx,
    seed_document,
)


def test_journey_not_visible_across_projects(in_memory_db, sample_project):
    db = in_memory_db
    admin = ctx(db, sample_project.id)
    doc = seed_document(db, sample_project.id)
    state = Svc.start_journey(db, admin, sample_project.id, document_id=doc.id)
    db.commit()

    other = Project(name="Other", organization_name="Other")
    db.add(other)
    db.flush()
    other_ctx = ctx(db, other.id, user_id="u-other")

    # Invisible in the other project's listing.
    assert Svc.list_journeys(db, other_ctx, other.id) == []
    # Direct access is refused as not-found (never leaks existence).
    with pytest.raises(JourneyNotFoundError):
        Svc.get_journey(db, other_ctx, other.id, state.journey_id)
    # Acting on it from the other project is refused.
    with pytest.raises(JourneyNotFoundError):
        Svc.begin_stage(db, other_ctx, other.id, state.journey_id, StageId.J2_UPLOAD)


def test_outsider_cannot_start(in_memory_db, sample_project):
    db = in_memory_db
    other = Project(name="Other", organization_name="Other")
    db.add(other)
    db.flush()
    outsider = ctx(db, other.id, user_id="u-outsider")
    with pytest.raises(UnauthorizedActionError):
        Svc.start_journey(db, outsider, sample_project.id)


def test_cross_project_document_rejected(in_memory_db, sample_project):
    db = in_memory_db
    admin = ctx(db, sample_project.id)
    other = Project(name="Other", organization_name="Other")
    db.add(other)
    db.flush()
    foreign_doc = seed_document(db, other.id, hash_="foreign")
    # The admin has no access to the other project, so the foreign document is
    # refused before any journey is created (isolation, not existence leak).
    with pytest.raises(UnauthorizedActionError):
        Svc.start_journey(db, admin, sample_project.id, document_id=foreign_doc.id)