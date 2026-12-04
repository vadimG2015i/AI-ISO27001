"""Migration 9 test for risk treatment effectiveness (TASK 7.5.1)."""

from __future__ import annotations

from sqlalchemy import create_engine, text

from iso_assistant.db.migrations import (
    _risk_governance,
    _risk_review_workflow,
    _risk_treatment_effectiveness,
)


def test_risk_treatment_effectiveness_migration_is_idempotent():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE projects (id VARCHAR(36) PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE risks (id VARCHAR(36) PRIMARY KEY)"))
        conn.execute(
            text(
                "CREATE TABLE risk_treatments ("
                "id VARCHAR(36) PRIMARY KEY, "
                "risk_id VARCHAR(36))"
            )
        )
        conn.execute(text("INSERT INTO projects(id) VALUES ('p1')"))
        conn.execute(text("INSERT INTO risks(id) VALUES ('r1')"))
        conn.execute(
            text(
                "INSERT INTO risk_treatments(id, risk_id) VALUES ('t1', 'r1')"
            )
        )

        _risk_treatment_effectiveness(conn)
        _risk_treatment_effectiveness(conn)

        columns = {
            row[1]
            for row in conn.execute(
                text("PRAGMA table_info(risk_treatments)")
            ).fetchall()
        }
        assert {"blocked_reason", "status_reason", "completed_at"}.issubset(columns)
        tables = {
            row[0]
            for row in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type = 'table'")
            ).fetchall()
        }
        assert {
            "risk_treatment_effectiveness_reviews",
            "risk_residual_assessments",
            "risk_acceptance_decisions",
        }.issubset(tables)


def test_risk_review_workflow_migration_is_idempotent():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE projects (id VARCHAR(36) PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE risks (id VARCHAR(36) PRIMARY KEY)"))
        conn.execute(
            text(
                "CREATE TABLE risk_reviews ("
                "id VARCHAR(36) PRIMARY KEY, "
                "risk_id VARCHAR(36))"
            )
        )
        conn.execute(text("INSERT INTO projects(id) VALUES ('p1')"))
        conn.execute(text("INSERT INTO risks(id) VALUES ('r1')"))
        conn.execute(
            text("INSERT INTO risk_reviews(id, risk_id) VALUES ('rev1', 'r1')")
        )

        _risk_review_workflow(conn)
        _risk_review_workflow(conn)

        columns = {
            row[1]
            for row in conn.execute(
                text("PRAGMA table_info(risk_reviews)")
            ).fetchall()
        }
        assert {
            "review_type",
            "status",
            "owner_id",
            "due_at",
            "started_at",
            "completed_at",
            "reason",
            "source_event_type",
            "source_event_id",
        }.issubset(columns)
        tables = {
            row[0]
            for row in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type = 'table'")
            ).fetchall()
        }
        assert "risk_reassessment_triggers" in tables
        indexes = {
            row[0]
            for row in conn.execute(
                text(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'index'"
                )
            ).fetchall()
        }
        assert "uq_risk_reassessment_trigger_dedupe" in indexes


def test_risk_governance_migration_is_idempotent():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE projects (id VARCHAR(36) PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE risks (id VARCHAR(36) PRIMARY KEY)"))
        conn.execute(
            text(
                "CREATE TABLE risk_acceptance_decisions ("
                "id VARCHAR(36) PRIMARY KEY)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE risk_reassessment_triggers ("
                "id VARCHAR(36) PRIMARY KEY)"
            )
        )

        _risk_governance(conn)
        _risk_governance(conn)

        tables = {
            row[0]
            for row in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type = 'table'")
            ).fetchall()
        }
        assert {
            "risk_appetite_profiles",
            "risk_acceptance_criteria",
            "risk_scoring_methodology_versions",
        }.issubset(tables)
        decision_columns = {
            row[1]
            for row in conn.execute(
                text("PRAGMA table_info(risk_acceptance_decisions)")
            ).fetchall()
        }
        assert {
            "methodology_id",
            "appetite_profile_id",
            "acceptance_criterion_id",
            "criterion_result",
        }.issubset(decision_columns)
        trigger_columns = {
            row[1]
            for row in conn.execute(
                text("PRAGMA table_info(risk_reassessment_triggers)")
            ).fetchall()
        }
        assert {"old_version", "new_version"}.issubset(trigger_columns)