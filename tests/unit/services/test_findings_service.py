"""Unit tests for FindingsService (TASK 6.2.2)."""

import json
import uuid

import pytest

from iso_assistant.analysis.collector import AnalysisRecord
from iso_assistant.analysis.contracts import (
    AnalysisStatus,
    FindingCategory,
    SemanticAnalysisResult,
    SemanticFinding,
    SourceChunkReference,
)
from iso_assistant.analysis.findings import (
    FindingNotFoundError,
    FindingStatus,
    FindingStatusChangeError,
)
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.automation.tasks.iso27001.document_chunk import DocumentChunk
from iso_assistant.constants import AuditAction, UserRole
from iso_assistant.db.models import (
    AuditLog,
    Evidence,
    Finding,
    Project,
    SemanticAnalysisRun,
)
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.services.findings_service import (
    EvidenceValidationError,
    FindingsService,
)

PROJECT_ID = "11111111-1111-1111-1111-111111111111"
OTHER_PROJECT_ID = "22222222-2222-2222-2222-222222222222"
USER_ID = "u-1"


def _chunk(text="Access Control Policy", start=0):
    return DocumentChunk(
        chunk_index=0, text=text, start_offset=start, end_offset=start + len(text)
    )


def _record(*, analysis_id=None, quote="Access", requirement_refs=None, chunk=None):
    chunk = chunk or _chunk()
    finding = SemanticFinding(
        finding_id="f0",
        category=FindingCategory.POTENTIAL_GAP,
        statement="Access control statement.",
        source_refs=[
            SourceChunkReference(
                chunk_index=0,
                chunk_id="chunk-0",
                start_offset=chunk.start_offset,
                end_offset=chunk.start_offset + len(quote),
                quote=quote,
            )
        ],
        justification="The quote names access control.",
        requirement_refs=requirement_refs if requirement_refs is not None else ["A.5.15"],
        confidence=0.8,
    )
    result = SemanticAnalysisResult(
        analysis_id=analysis_id or str(uuid.uuid4()),
        filename="policy.pdf",
        provider="ollama",
        model="m",
        profile_id=DEFAULT_ISO27001_PROFILE.profile_id,
        profile_version=DEFAULT_ISO27001_PROFILE.version,
        standard_edition=DEFAULT_ISO27001_PROFILE.standard_edition,
        status=AnalysisStatus.COMPLETED,
        summary="s",
        findings=[finding],
        analyzed_chunk_count=1,
    )
    return AnalysisRecord(result=result, chunks=[chunk])


def _setup(db, factory, role=UserRole.ADMINISTRATOR):
    db.add(Project(id=PROJECT_ID, name="P", organization_name="O", scope_description="s"))
    db.flush()
    factory(USER_ID, role, PROJECT_ID)
    db.commit()
    return factory(USER_ID, role, PROJECT_ID)


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def test_persist_creates_finding_and_evidence(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    result = FindingsService.persist_from_analysis(
        in_memory_db, ctx, PROJECT_ID, _record()
    )
    in_memory_db.commit()

    assert result.created is True
    assert result.finding_count == 1
    assert result.evidence_count == 1
    finding = in_memory_db.query(Finding).one()
    assert finding.status == FindingStatus.NEW.value
    assert finding.category == FindingCategory.POTENTIAL_GAP.value
    evidence = in_memory_db.query(Evidence).one()
    assert evidence.source_quote == "Access"
    assert evidence.start_offset == 0 and evidence.end_offset == 6


def test_persist_is_idempotent(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    record = _record()
    first = FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, record)
    in_memory_db.commit()
    second = FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, record)
    in_memory_db.commit()

    assert first.created is True
    assert second.created is False
    assert in_memory_db.query(Finding).count() == 1
    assert in_memory_db.query(Evidence).count() == 1


def test_quote_mismatch_rolls_back(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    with pytest.raises(EvidenceValidationError):
        FindingsService.persist_from_analysis(
            in_memory_db, ctx, PROJECT_ID, _record(quote="Wrong")
        )
    assert in_memory_db.query(Finding).count() == 0
    assert in_memory_db.query(SemanticAnalysisRun).count() == 0


def test_unknown_requirement_refs_dropped(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    FindingsService.persist_from_analysis(
        in_memory_db, ctx, PROJECT_ID, _record(requirement_refs=["A.5.15", "Z.9.9"])
    )
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()
    assert json.loads(finding.requirement_refs) == ["A.5.15"]


def test_multiple_evidence_per_finding(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    chunk = _chunk("Access Control Policy")
    finding = SemanticFinding(
        finding_id="f0",
        category=FindingCategory.CONFIRMED_INFORMATION,
        statement="Two quotes.",
        source_refs=[
            SourceChunkReference(
                chunk_index=0, chunk_id="chunk-0", start_offset=0, end_offset=6, quote="Access"
            ),
            SourceChunkReference(
                chunk_index=0, chunk_id="chunk-0", start_offset=7, end_offset=14, quote="Control"
            ),
        ],
        justification="j",
        requirement_refs=[],
    )
    result = SemanticAnalysisResult(
        analysis_id=str(uuid.uuid4()),
        filename="p.pdf",
        provider="ollama",
        model="m",
        profile_id=DEFAULT_ISO27001_PROFILE.profile_id,
        profile_version=DEFAULT_ISO27001_PROFILE.version,
        standard_edition=DEFAULT_ISO27001_PROFILE.standard_edition,
        status=AnalysisStatus.COMPLETED,
        summary="s",
        findings=[finding],
        analyzed_chunk_count=1,
    )
    res = FindingsService.persist_from_analysis(
        in_memory_db, ctx, PROJECT_ID, AnalysisRecord(result=result, chunks=[chunk])
    )
    in_memory_db.commit()
    assert res.finding_count == 1
    assert res.evidence_count == 2


# ---------------------------------------------------------------------------
# RBAC / project isolation
# ---------------------------------------------------------------------------

def test_persist_requires_run_analysis_permission(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context, role=UserRole.RISK_OWNER)
    with pytest.raises(UnauthorizedActionError):
        FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, _record())


def test_list_isolated_by_project(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, _record())
    in_memory_db.commit()
    in_memory_db.add(
        Project(id=OTHER_PROJECT_ID, name="Other", organization_name="O", scope_description="s")
    )
    in_memory_db.flush()
    other_ctx = _make_user_context("u-2", UserRole.ADMINISTRATOR, OTHER_PROJECT_ID)
    in_memory_db.commit()
    with pytest.raises(UnauthorizedActionError):
        FindingsService.list_findings(in_memory_db, other_ctx, PROJECT_ID)


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

def test_transition_new_to_under_review(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, _record())
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()

    auditor = _make_user_context("aud", UserRole.AUDITOR, PROJECT_ID)
    in_memory_db.commit()
    view = FindingsService.transition_status(
        in_memory_db, auditor, PROJECT_ID, finding.id, FindingStatus.UNDER_REVIEW
    )
    in_memory_db.commit()
    assert view.status is FindingStatus.UNDER_REVIEW
    logs = (
        in_memory_db.query(AuditLog)
        .filter(AuditLog.action == AuditAction.ASSESSMENT_HUMAN_REVISED.value)
        .all()
    )
    assert len(logs) == 1


def test_accept_requires_approve_permission(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, _record())
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()

    analyst = _make_user_context("an", UserRole.ANALYST, PROJECT_ID)
    in_memory_db.commit()
    with pytest.raises(UnauthorizedActionError):
        FindingsService.transition_status(
            in_memory_db, analyst, PROJECT_ID, finding.id, FindingStatus.ACCEPTED
        )


def test_invalid_transition_rejected(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, _record())
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()
    auditor = _make_user_context("aud", UserRole.AUDITOR, PROJECT_ID)
    in_memory_db.commit()
    FindingsService.transition_status(
        in_memory_db, auditor, PROJECT_ID, finding.id, FindingStatus.ACCEPTED
    )
    in_memory_db.commit()
    with pytest.raises(FindingStatusChangeError):
        FindingsService.transition_status(
            in_memory_db, auditor, PROJECT_ID, finding.id, FindingStatus.ACCEPTED
        )


def test_get_finding_not_found(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    with pytest.raises(FindingNotFoundError):
        FindingsService.get_finding(in_memory_db, ctx, PROJECT_ID, "missing")


# ---------------------------------------------------------------------------
# Filtering / sorting / pagination
# ---------------------------------------------------------------------------

def _persist_two(in_memory_db, ctx):
    FindingsService.persist_from_analysis(
        in_memory_db, ctx, PROJECT_ID, _record(analysis_id="a-1")
    )
    FindingsService.persist_from_analysis(
        in_memory_db,
        ctx,
        PROJECT_ID,
        _record(analysis_id="a-2", requirement_refs=["A.5.1"]),
    )
    in_memory_db.commit()


def test_filter_by_requirement(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    _persist_two(in_memory_db, ctx)
    views = FindingsService.list_findings(
        in_memory_db, ctx, PROJECT_ID, requirement="A.5.1"
    )
    assert len(views) == 1
    assert views[0].requirement_refs == ["A.5.1"]
    assert (
        FindingsService.list_findings(
            in_memory_db, ctx, PROJECT_ID, requirement="Z.9.9"
        )
        == []
    )


def test_pagination(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    for i in range(3):
        FindingsService.persist_from_analysis(
            in_memory_db, ctx, PROJECT_ID, _record(analysis_id=f"a-{i}")
        )
    in_memory_db.commit()
    page1 = FindingsService.list_findings(
        in_memory_db, ctx, PROJECT_ID, limit=2, offset=0
    )
    page2 = FindingsService.list_findings(
        in_memory_db, ctx, PROJECT_ID, limit=2, offset=2
    )
    assert len(page1) == 2
    assert len(page2) == 1


def test_sort_newest_first(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    _persist_two(in_memory_db, ctx)
    views = FindingsService.list_findings(
        in_memory_db, ctx, PROJECT_ID, sort_by="created_at", sort_desc=True
    )
    assert views[0].created_at >= views[-1].created_at


# ---------------------------------------------------------------------------
# Allowed transitions & review history
# ---------------------------------------------------------------------------

def test_allowed_transitions_admin(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, _record())
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()
    allowed = FindingsService.allowed_transitions(
        in_memory_db, ctx, PROJECT_ID, finding.id
    )
    assert FindingStatus.ACCEPTED in allowed
    assert FindingStatus.REJECTED in allowed


def test_allowed_transitions_analyst_none(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, _record())
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()
    analyst = _make_user_context("an", UserRole.ANALYST, PROJECT_ID)
    in_memory_db.commit()
    assert (
        FindingsService.allowed_transitions(in_memory_db, analyst, PROJECT_ID, finding.id)
        == []
    )


def test_review_history_records_decision(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, _record())
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()
    auditor = _make_user_context("aud", UserRole.AUDITOR, PROJECT_ID)
    in_memory_db.commit()
    FindingsService.transition_status(
        in_memory_db,
        auditor,
        PROJECT_ID,
        finding.id,
        FindingStatus.UNDER_REVIEW,
        comment="looks valid",
    )
    in_memory_db.commit()
    history = FindingsService.review_history(in_memory_db, auditor, PROJECT_ID, finding.id)
    assert len(history) == 1
    entry = history[0]
    assert entry.previous_status == FindingStatus.NEW.value
    assert entry.new_status == FindingStatus.UNDER_REVIEW.value
    assert entry.actor_user_id == "aud"
    assert entry.comment == "looks valid"


# ---------------------------------------------------------------------------
# Concurrency (section 8, risk 1)
# ---------------------------------------------------------------------------

def test_concurrent_persist_no_duplicate(in_memory_db, _make_user_context, monkeypatch):
    from iso_assistant.analysis.persistence import SemanticAnalysisRepository

    ctx = _setup(in_memory_db, _make_user_context)
    record = _record(analysis_id="race-1")
    # Pre-insert a committed run with the same (project_id, analysis_id).
    SemanticAnalysisRepository.save(
        in_memory_db, record.result, project_id=PROJECT_ID
    )
    in_memory_db.commit()

    original = SemanticAnalysisRepository.find_by_analysis
    state = {"calls": 0}

    def fake_find(db, pid, aid):
        state["calls"] += 1
        if state["calls"] == 1:
            return None  # simulate the race window
        return original(db, pid, aid)

    monkeypatch.setattr(
        SemanticAnalysisRepository, "find_by_analysis", staticmethod(fake_find)
    )
    result = FindingsService.persist_from_analysis(
        in_memory_db, ctx, PROJECT_ID, record
    )
    in_memory_db.commit()
    assert result.created is False
    assert in_memory_db.query(Finding).count() == 0