"""TASK 7.6.2.5 - Transaction integrity of the journey orchestrator.

The orchestrator must never commit; it participates in the caller's transaction and
only flushes. This is verified both behaviourally (commit is trapped) and
structurally (the module contains no commit call).
"""

from __future__ import annotations

import pathlib

from iso_assistant.journey.contracts import StageId
from iso_assistant.services.journey_orchestrator_service import (
    JourneyOrchestratorService as Svc,
)
from tests.integration.compliance_workspace._journey_fixtures import ctx, seed_document


def test_orchestrator_never_calls_commit(in_memory_db, sample_project, monkeypatch):
    db = in_memory_db
    pid = sample_project.id
    admin = ctx(db, pid)
    doc = seed_document(db, pid)

    def _boom(*_a, **_k):
        raise AssertionError("JourneyOrchestratorService must not commit")

    monkeypatch.setattr(db, "commit", _boom)

    # None of these may commit; they must only flush within the caller's unit of work.
    state = Svc.start_journey(db, admin, pid, document_id=doc.id)
    Svc.begin_stage(db, admin, pid, state.journey_id, StageId.J2_UPLOAD)
    Svc.complete_stage(db, admin, pid, state.journey_id, StageId.J2_UPLOAD)

    # Flushed state is visible in the same transaction.
    assert Svc.get_journey(db, admin, pid, state.journey_id).current_stage == (
        StageId.J3_INTELLIGENCE
    )


def test_orchestrator_source_has_no_commit_call():
    import iso_assistant.services.journey_orchestrator_service as mod

    text = pathlib.Path(mod.__file__).read_text(encoding="utf-8")
    assert ".commit(" not in text, "orchestrator must not call commit()"