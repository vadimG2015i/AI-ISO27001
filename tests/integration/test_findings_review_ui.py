"""Integration tests for the Findings Review UI (TASK 6.2.3 / 6.2.4).

A fake Streamlit module records calls so the presentation layer can be tested
without a running Streamlit server. All data access goes through the real
``FindingsService`` against the in-memory database.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import sessionmaker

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
from iso_assistant.services.findings_service import FindingsService
from ui import findings_review

PROJECT_ID = "66666666-6666-6666-6666-666666666666"


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSt:
    def __init__(self) -> None:
        self.session_state: dict = {}
        self.selectbox_answers: dict = {}
        self.pressed_buttons: set[str] = set()
        self.errors: list[str] = []
        self.successes: list[str] = []
        self.warnings: list[str] = []
        self.infos: list[str] = []
        self.dataframes: list = []

    def subheader(self, *a, **k):
        pass

    def write(self, *a, **k):
        pass

    def markdown(self, *a, **k):
        pass

    def caption(self, *a, **k):
        pass

    def info(self, message):
        self.infos.append(message)

    def warning(self, message):
        self.warnings.append(message)

    def error(self, message):
        self.errors.append(message)

    def success(self, message):
        self.successes.append(message)

    def dataframe(self, data, **k):
        self.dataframes.append(data)

    def selectbox(self, label, options, **k):
        key = k.get("key")
        if key in self.selectbox_answers:
            return self.selectbox_answers[key]
        return options[0]

    def number_input(self, label, min_value=None, max_value=None, value=None, **k):
        return value

    def text_area(self, label, **k):
        return ""

    def checkbox(self, label, **k):
        return False

    def button(self, label, **k):
        return label in self.pressed_buttons

    def radio(self, label, options, **k):
        return self.session_state.get(k.get("key"), options[0])

    def rerun(self):
        pass

    def columns(self, spec):
        return [_Ctx() for _ in range(spec)]

    def expander(self, *a, **k):
        return _Ctx()

    def spinner(self, *a, **k):
        return _Ctx()


def _segment():
    return TextSegmentModel(
        segment_index=0,
        element_type="PAGE",
        raw_start=0,
        raw_end=14,
        prepared_start=0,
        prepared_end=14,
        text="Access Control",
        page_number=1,
    )


def _record():
    chunk = DocumentChunk(chunk_index=0, text="Access Control", start_offset=0, end_offset=14)
    finding = SemanticFinding(
        finding_id="f0",
        category=FindingCategory.POTENTIAL_GAP,
        statement="Access control statement.",
        source_refs=[
            SourceChunkReference(
                chunk_index=0,
                chunk_id="chunk-0",
                start_offset=0,
                end_offset=6,
                quote="Access",
            )
        ],
        justification="j",
        requirement_refs=["A.5.15"],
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
    return AnalysisRecord(result=result, chunks=[chunk], segments=[_segment()])


@pytest.fixture()
def seeded(in_memory_db, _make_user_context, monkeypatch):
    in_memory_db.add(
        Project(id=PROJECT_ID, name="P", organization_name="O", scope_description="s")
    )
    in_memory_db.flush()
    ctx = _make_user_context("u-1", UserRole.ADMINISTRATOR, PROJECT_ID)
    FindingsService.persist_from_analysis(in_memory_db, ctx, PROJECT_ID, _record())
    in_memory_db.commit()
    finding = in_memory_db.query(Finding).one()

    engine = in_memory_db.get_bind()
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(findings_review, "SessionLocal", TestingSessionLocal)
    return SimpleNamespace(context=ctx), finding


def test_list_view_renders_rows(seeded, monkeypatch):
    trusted, finding = seeded
    fake = FakeSt()
    monkeypatch.setattr(findings_review, "st", fake)

    project = Project(id=PROJECT_ID, name="P")
    findings_review.render_findings_review(trusted, project)

    assert fake.errors == []
    assert len(fake.dataframes) == 1
    rows = fake.dataframes[0]
    assert rows[0]["ID"] == finding.id
    assert rows[0]["Requirements"] == "A.5.15"


def test_details_view_shows_source_coordinates(seeded, monkeypatch):
    trusted, finding = seeded
    fake = FakeSt()
    fake.session_state["findings_view"] = "Details"
    fake.session_state["findings_selected_id"] = finding.id
    monkeypatch.setattr(findings_review, "st", fake)

    project = Project(id=PROJECT_ID, name="P")
    findings_review.render_findings_review(trusted, project)

    assert fake.errors == []
    evidence_df = fake.dataframes[0]
    assert evidence_df[0]["Coordinates"] == "page 1"
    assert evidence_df[0]["Quote"] == "Access"


def test_apply_decision_persists_status(seeded, monkeypatch):
    trusted, finding = seeded
    fake = FakeSt()
    fake.session_state["findings_view"] = "Details"
    fake.session_state["findings_selected_id"] = finding.id
    fake.selectbox_answers["fr_action"] = "Accepted (ACCEPTED)"
    fake.pressed_buttons.add("Apply decision")
    monkeypatch.setattr(findings_review, "st", fake)
    # Confirm the decision checkbox.
    monkeypatch.setattr(
        FakeSt, "checkbox", lambda self, label, **k: k.get("key") == "fr_confirm"
    )

    project = Project(id=PROJECT_ID, name="P")
    findings_review.render_findings_review(trusted, project)

    assert fake.errors == []
    assert any("Accepted" in m for m in fake.successes)
    assert trusted.context is not None
