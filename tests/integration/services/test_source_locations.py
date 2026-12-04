"""Source-location / provenance integration tests (TASK 6.2.4)."""

from __future__ import annotations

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
from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
from iso_assistant.automation.tasks.iso27001.document_chunk import (
    DocumentChunk,
    TextSegmentModel,
)
from iso_assistant.constants import UserRole
from iso_assistant.db.models import Finding, Project
from iso_assistant.domain_config import UnauthorizedActionError
from iso_assistant.services.findings_service import FindingsService

PROJECT_ID = "44444444-4444-4444-4444-444444444444"
OTHER_PROJECT_ID = "55555555-5555-5555-5555-555555555555"


def _segment(index, element_type, raw_start, raw_end, prepared_start, prepared_end, **kw):
    return TextSegmentModel(
        segment_index=index,
        element_type=element_type,
        raw_start=raw_start,
        raw_end=raw_end,
        prepared_start=prepared_start,
        prepared_end=prepared_end,
        text="x" * (raw_end - raw_start),
        **kw,
    )


def _record(*, segments, quote="Access", chunk_text="Access Control", analysis_id=None):
    chunk = DocumentChunk(
        chunk_index=0, text=chunk_text, start_offset=0, end_offset=len(chunk_text)
    )
    finding = SemanticFinding(
        finding_id="f0",
        category=FindingCategory.POTENTIAL_GAP,
        statement="Access control statement.",
        source_refs=[
            SourceChunkReference(
                chunk_index=0,
                chunk_id="chunk-0",
                start_offset=0,
                end_offset=len(quote),
                quote=quote,
            )
        ],
        justification="j",
        requirement_refs=[],
    )
    result = SemanticAnalysisResult(
        analysis_id=analysis_id or str(uuid.uuid4()),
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
    return AnalysisRecord(result=result, chunks=[chunk], segments=list(segments))


def _setup(db, factory):
    db.add(Project(id=PROJECT_ID, name="P", organization_name="O", scope_description="s"))
    db.flush()
    ctx = factory("u-1", UserRole.ADMINISTRATOR, PROJECT_ID)
    db.commit()
    return ctx


def test_single_source_location(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    record = _record(segments=[_segment(0, "PAGE", 0, 14, 0, 14, page_number=1)])
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, record)
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()
    locs = FindingsService.list_source_locations(in_memory_db, ctx, PROJECT_ID, finding.id)
    assert len(locs) == 1
    assert locs[0].element_type == "PAGE"
    assert locs[0].page_number == 1
    assert locs[0].prepared_start == 0 and locs[0].prepared_end == 6


def test_multiple_source_locations_ordered(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    record = _record(
        segments=[
            _segment(0, "PAGE", 0, 5, 0, 5, page_number=1),
            _segment(1, "PAGE", 5, 14, 5, 14, page_number=2),
        ]
    )
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, record)
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()
    locs = FindingsService.list_source_locations(in_memory_db, ctx, PROJECT_ID, finding.id)
    assert [l.page_number for l in locs] == [1, 2]
    assert locs[0].prepared_start == 0 and locs[1].prepared_start == 5
    assert locs[0].prepared_end == 5 and locs[1].prepared_end == 6


def test_legacy_record_without_segments(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    record = _record(segments=[])
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, record)
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()
    assert FindingsService.list_source_locations(in_memory_db, ctx, PROJECT_ID, finding.id) == []


def test_missing_document_is_safe(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    record = _record(segments=[_segment(0, "PAGE", 0, 14, 0, 14, page_number=1)])
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, record)
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()
    locs = FindingsService.list_source_locations(in_memory_db, ctx, PROJECT_ID, finding.id)
    assert locs[0].document_id is None


def test_source_locations_project_isolation(in_memory_db, _make_user_context):
    ctx = _setup(in_memory_db, _make_user_context)
    record = _record(segments=[_segment(0, "PAGE", 0, 14, 0, 14, page_number=1)])
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, record)
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()

    in_memory_db.add(
        Project(id=OTHER_PROJECT_ID, name="O", organization_name="O", scope_description="s")
    )
    in_memory_db.flush()
    other = _make_user_context("u-2", UserRole.ADMINISTRATOR, OTHER_PROJECT_ID)
    in_memory_db.commit()
    with pytest.raises(UnauthorizedActionError):
        FindingsService.list_source_locations(in_memory_db, other, PROJECT_ID, finding.id)