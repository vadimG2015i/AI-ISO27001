"""Integration tests for the Risk Register UI (TASK 6.3.1).

A fake Streamlit module records calls; all data access goes through the real
RiskAssessmentService against the in-memory database.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy.orm import sessionmaker

from iso_assistant.constants import UserRole
from iso_assistant.db.models import Project, Risk
from iso_assistant.services.risk_assessment_service import RiskAssessmentService
from ui import risk_register

PROJECT_ID = "44444444-4444-4444-4444-444444444444"


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSt:
    def __init__(self) -> None:
        self.session_state: dict = {}
        self.selectbox_answers: dict = {}
        self.text_input_answers: dict = {}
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
        return self.selectbox_answers.get(k.get("key"), options[0])

    def text_input(self, label, **k):
        return self.text_input_answers.get(k.get("key"), "")

    def radio(self, label, options, **k):
        return self.session_state.get(k.get("key"), options[0])

    def button(self, label, **k):
        return label in self.pressed_buttons

    def rerun(self):
        pass

    def expander(self, *a, **k):
        return _Ctx()

    def columns(self, spec):
        return [_Ctx() for _ in range(spec)]


@pytest.fixture()
def seeded(in_memory_db, _make_user_context, monkeypatch):
    in_memory_db.add(
        Project(id=PROJECT_ID, name="Acme", organization_name="O", scope_description="s")
    )
    in_memory_db.flush()
    ctx = _make_user_context("u-1", UserRole.ADMINISTRATOR, PROJECT_ID)
    in_memory_db.commit()

    engine = in_memory_db.get_bind()
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(risk_register, "SessionLocal", TestingSessionLocal)
    return SimpleNamespace(context=ctx), in_memory_db


def test_empty_register_shows_info(seeded, monkeypatch):
    trusted, _ = seeded
    fake = FakeSt()
    monkeypatch.setattr(risk_register, "st", fake)

    risk_register.render_risk_register(trusted, SimpleNamespace(id=PROJECT_ID))

    assert fake.errors == []
    assert any("No risks" in m for m in fake.infos)


def test_create_view_creates_risk(seeded, monkeypatch):
    trusted, db = seeded
    fake = FakeSt()
    fake.session_state["risk_view"] = "Create"
    fake.text_input_answers = {
        "risk_title": "Unauthorised access",
        "risk_category": "ACCESS",
        "risk_description": "Description",
        "risk_owner": "u-1",
        "risk_findings": "",
    }
    fake.pressed_buttons.add("Create risk")
    monkeypatch.setattr(risk_register, "st", fake)

    risk_register.render_risk_register(trusted, SimpleNamespace(id=PROJECT_ID))

    assert fake.errors == []
    assert any("Risk created" in m for m in fake.successes)
    assert db.query(Risk).filter(Risk.project_id == PROJECT_ID).count() == 1


def test_assess_view_updates_risk(seeded, monkeypatch):
    trusted, db = seeded
    risk = RiskAssessmentService.create_risk(
        db, trusted.context, PROJECT_ID, title="Risk"
    )
    db.commit()

    fake = FakeSt()
    fake.session_state["risk_view"] = "Assess & treat"
    fake.text_input_answers = {"risk_likelihood": "5", "risk_impact": "5"}
    fake.pressed_buttons.add("Assess risk")
    monkeypatch.setattr(risk_register, "st", fake)

    risk_register.render_risk_register(trusted, SimpleNamespace(id=PROJECT_ID))

    assert fake.errors == []
    assert any("Risk assessed" in m for m in fake.successes)
    refreshed = RiskAssessmentService.get_risk(db, trusted.context, PROJECT_ID, risk.risk_id)
    assert refreshed.inherent_risk_level == "CRITICAL"


def test_detail_view_renders_risk(seeded, monkeypatch):
    trusted, db = seeded
    risk = RiskAssessmentService.create_risk(
        db, trusted.context, PROJECT_ID, title="Detail risk"
    )
    db.commit()

    fake = FakeSt()
    fake.session_state["risk_view"] = "Detail"
    fake.session_state["risk_selected_id"] = risk.risk_id
    monkeypatch.setattr(risk_register, "st", fake)

    risk_register.render_risk_register(trusted, SimpleNamespace(id=PROJECT_ID))

    assert fake.errors == []


def test_row_builders_are_pure(seeded):
    trusted, db = seeded
    risk = RiskAssessmentService.create_risk(
        db, trusted.context, PROJECT_ID, title="Row risk"
    )
    RiskAssessmentService.assess_risk(
        db, trusted.context, PROJECT_ID, risk.risk_id, likelihood=3, impact=4
    )
    db.commit()

    summaries = RiskAssessmentService.list_risks(db, trusted.context, PROJECT_ID)
    rows = risk_register.risk_rows(summaries)
    assert rows[0]["Title"] == "Row risk"
    assert rows[0]["Initial risk"] == "HIGH"

    view = RiskAssessmentService.get_risk(db, trusted.context, PROJECT_ID, risk.risk_id)
    assert risk_register.treatment_rows(view) == []
    assert risk_register.review_rows(view) == []
    assert risk_register.history_rows([]) == []