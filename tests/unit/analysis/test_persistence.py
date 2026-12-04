"""Unit tests for semantic analysis persistence (TASK 6.2.1)."""

import uuid

from iso_assistant.analysis.contracts import (
    AnalysisStatus,
    FindingCategory,
    SemanticAnalysisResult,
    SemanticFinding,
    SourceChunkReference,
)
from iso_assistant.analysis.persistence import SemanticAnalysisRepository


def _result() -> SemanticAnalysisResult:
    return SemanticAnalysisResult(
        analysis_id=str(uuid.uuid4()),
        document_id=None,
        filename="policy.pdf",
        provider="ollama",
        model="llama3",
        profile_id="iso27001.semantic_analysis",
        profile_version="1.0.0",
        standard_edition="ISO/IEC 27001:2022",
        status=AnalysisStatus.COMPLETED,
        summary="summary",
        themes=["access"],
        findings=[
            SemanticFinding(
                finding_id="f0",
                category=FindingCategory.POTENTIAL_CONFORMITY,
                statement="Access control described.",
                source_refs=[
                    SourceChunkReference(
                        chunk_index=0,
                        chunk_id="chunk-0",
                        start_offset=0,
                        end_offset=6,
                        quote="Access",
                    )
                ],
                justification="quote",
                requirement_refs=["A.5.15"],
                confidence=0.9,
            )
        ],
        warnings=[],
        limitations=[],
        analyzed_chunk_count=1,
    )


def test_save_and_get_roundtrip(in_memory_db, sample_project):
    result = _result()
    run = SemanticAnalysisRepository.save(
        in_memory_db, result, project_id=sample_project.id
    )
    in_memory_db.commit()

    fetched = SemanticAnalysisRepository.get(in_memory_db, run.id)
    assert fetched is not None
    assert fetched.provider == "ollama"
    assert fetched.status == "COMPLETED"
    restored = SemanticAnalysisRepository.result_of(fetched)
    assert restored.analysis_id == result.analysis_id
    assert restored.findings[0].source_refs[0].quote == "Access"


def test_list_for_project(in_memory_db, sample_project):
    SemanticAnalysisRepository.save(in_memory_db, _result(), project_id=sample_project.id)
    SemanticAnalysisRepository.save(in_memory_db, _result(), project_id=sample_project.id)
    in_memory_db.commit()
    rows = SemanticAnalysisRepository.list_for_project(in_memory_db, sample_project.id)
    assert len(rows) == 2


def test_project_isolation(in_memory_db, sample_project):
    other = sample_project.__class__(
        name="Other", organization_name="Org", scope_description="s"
    )
    in_memory_db.add(other)
    in_memory_db.flush()
    SemanticAnalysisRepository.save(in_memory_db, _result(), project_id=sample_project.id)
    in_memory_db.commit()

    assert SemanticAnalysisRepository.list_for_project(in_memory_db, other.id) == []
    assert len(SemanticAnalysisRepository.list_for_project(in_memory_db, sample_project.id)) == 1


def test_save_requires_project_id(in_memory_db):
    import pytest

    with pytest.raises(ValueError, match="project_id"):
        SemanticAnalysisRepository.save(in_memory_db, _result(), project_id=" ")


def test_model_table_exists(in_memory_db):
    assert SemanticAnalysisRepository.get(in_memory_db, "missing") is None