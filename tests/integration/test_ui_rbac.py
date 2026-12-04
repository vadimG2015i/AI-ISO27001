from types import SimpleNamespace

import pytest

from iso_assistant.constants import UserRole
from iso_assistant.db.models import Project
from ui import assessment_reports, findings_review, risk_register


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSt:
    def __init__(self):
        self.session_state = {}
        self.errors = []
        self.warnings = []
        self.dataframes = []

    def subheader(self, *a, **k):
        pass

    def write(self, *a, **k):
        pass

    def markdown(self, *a, **k):
        pass

    def caption(self, *a, **k):
        pass

    def info(self, message):
        pass

    def warning(self, message):
        self.warnings.append(message)

    def error(self, message):
        self.errors.append(message)

    def success(self, message):
        pass

    def dataframe(self, data, **k):
        self.dataframes.append(data)

    def selectbox(self, label, options, **k):
        return options[0]

    def number_input(self, label, min_value=None, max_value=None, value=None, **k):
        return value

    def text_area(self, label, **k):
        return ""

    def checkbox(self, label, **k):
        return False

    def button(self, label, **k):
        return False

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


@pytest.fixture()
def cross_project(in_memory_db, _make_user_context):
    project_a = Project(id="a", name="A", organization_name="O", scope_description="s")
    project_b = Project(id="b", name="B", organization_name="O", scope_description="s")
    in_memory_db.add_all([project_a, project_b])
    in_memory_db.flush()
    ctx = _make_user_context("analyst-a", UserRole.ANALYST, project_a.id)
    in_memory_db.commit()
    return SimpleNamespace(context=ctx), project_b, in_memory_db


def test_findings_review_denies_cross_project(cross_project, monkeypatch):
    trusted, project_b, in_memory_db = cross_project
    fake = FakeSt()
    monkeypatch.setattr(findings_review, "st", fake)
    monkeypatch.setattr(findings_review, "SessionLocal", lambda: _SessionProxy(in_memory_db))
    findings_review.render_findings_review(trusted, project_b)
    assert fake.errors
    assert fake.dataframes == []


def test_assessment_reports_denies_cross_project(cross_project, monkeypatch):
    trusted, project_b, in_memory_db = cross_project
    fake = FakeSt()
    monkeypatch.setattr(assessment_reports, "st", fake)
    monkeypatch.setattr(assessment_reports, "SessionLocal", lambda: _SessionProxy(in_memory_db))
    assessment_reports.render_assessment_reports(trusted, project_b)
    assert fake.errors
    assert fake.dataframes == []


def test_risk_register_denies_cross_project(cross_project, monkeypatch):
    trusted, project_b, in_memory_db = cross_project
    fake = FakeSt()
    monkeypatch.setattr(risk_register, "st", fake)
    monkeypatch.setattr(risk_register, "SessionLocal", lambda: _SessionProxy(in_memory_db))
    risk_register.render_risk_register(trusted, project_b)
    assert fake.errors
    assert fake.dataframes == []


class _SessionProxy:
    def __init__(self, session):
        self._session = session

    def __enter__(self):
        return self._session

    def __exit__(self, *exc):
        return False

    def close(self):
        pass