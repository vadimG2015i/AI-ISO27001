"""Tests for additive GapAssessment AI provenance migration."""

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from iso_assistant.db.connection import init_db
from iso_assistant.db.models import GapAssessment


def test_additive_migration_adds_gap_assessment_ai_provenance_columns(tmp_path, monkeypatch):
    db_path = tmp_path / "legacy.db"
    db_url = f"sqlite:///{db_path}"
    engine = create_engine(db_url)

    # Simulate an older gap_assessments table without AI provenance columns.
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE projects (id VARCHAR(36) PRIMARY KEY, name VARCHAR(128) NOT NULL, organization_name VARCHAR(128) NOT NULL, scope_description TEXT, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)"))
        conn.execute(text("CREATE TABLE iso_controls (id VARCHAR(32) PRIMARY KEY, category VARCHAR(32) NOT NULL, theme VARCHAR(64) NOT NULL, title VARCHAR(255) NOT NULL, summary TEXT, guidance TEXT, standard_version VARCHAR(32) NOT NULL, is_active BOOLEAN NOT NULL)"))
        conn.execute(text("""
            CREATE TABLE gap_assessments (
                id VARCHAR(36) PRIMARY KEY,
                project_id VARCHAR(36) NOT NULL,
                control_id VARCHAR(32) NOT NULL,
                review_status VARCHAR(32) NOT NULL,
                ai_status VARCHAR(32),
                ai_compliance_score FLOAT,
                ai_evidence_found TEXT,
                ai_evidence_references TEXT,
                ai_identified_gaps TEXT,
                ai_missing_information TEXT,
                ai_remediation_plan TEXT,
                ai_confidence_score FLOAT,
                ai_reasoning TEXT,
                ai_limitations TEXT,
                ai_model_name VARCHAR(128),
                ai_assessed_at DATETIME,
                human_status VARCHAR(32),
                human_compliance_score FLOAT,
                human_notes TEXT,
                approved_by VARCHAR(128),
                approved_at DATETIME,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )
        """))
        conn.execute(text("INSERT INTO projects (id, name, organization_name, created_at, updated_at) VALUES ('p1','P','Org', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
        conn.execute(text("INSERT INTO iso_controls (id, category, theme, title, standard_version, is_active) VALUES ('A.5.1','Annex A','Organizational','Policies','ISO/IEC 27001:2022', 1)"))
        conn.execute(text("INSERT INTO gap_assessments (id, project_id, control_id, review_status, ai_status, ai_model_name, created_at, updated_at) VALUES ('g1','p1','A.5.1','AI Draft','Information Absent','MockLLMProvider', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))

    # Point app DB to legacy file and run init.
    from iso_assistant.db import connection

    monkeypatch.setattr(connection, "engine", engine)
    connection.Base.metadata.bind = engine
    init_db()

    inspector = inspect(engine)
    cols = {c["name"] for c in inspector.get_columns("gap_assessments")}
    assert {"ai_provider", "ai_is_mock", "ai_generated_at", "ai_generation_status", "ai_request_id", "ai_duration_ms", "ai_schema_version", "ai_model_version"}.issubset(cols)
    assert inspector.has_table("ai_risk_draft_runs")

    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        row = db.query(GapAssessment).filter(GapAssessment.id == "g1").one()
        assert row.ai_status == "Information Absent"
        assert row.ai_model_name == "MockLLMProvider"
        assert row.ai_provider is None
        assert row.ai_is_mock is None
        assert row.ai_generated_at is None
        assert row.ai_generation_status is None
        assert row.ai_request_id is None
        assert row.ai_duration_ms is None
        assert row.ai_schema_version is None
        assert row.ai_model_version is None
    finally:
        db.close()
