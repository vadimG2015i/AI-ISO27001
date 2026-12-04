"""Migration 8 backfill test for pre-existing approved SoA data."""

from __future__ import annotations

from sqlalchemy import create_engine, text

from iso_assistant.db.migrations import _control_implementation


def test_control_implementation_migration_backfills_existing_approved_soa():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE local_users (id VARCHAR(36) PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE projects (id VARCHAR(36) PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE iso_controls (id VARCHAR(32) PRIMARY KEY)"))
        conn.execute(
            text(
                "CREATE TABLE soa_versions ("
                "id VARCHAR(36) PRIMARY KEY, "
                "workflow_status VARCHAR(32), "
                "approved_by VARCHAR(128))"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE soa_version_items ("
                "id VARCHAR(36) PRIMARY KEY, "
                "project_id VARCHAR(36), "
                "control_id VARCHAR(32), "
                "soa_version_id VARCHAR(36), "
                "is_applicable INTEGER)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE assessment_snapshots ("
                "id VARCHAR(36) PRIMARY KEY)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO local_users(id) VALUES ('admin'), ('owner')"
            )
        )
        conn.execute(text("INSERT INTO projects(id) VALUES ('p1')"))
        conn.execute(text("INSERT INTO iso_controls(id) VALUES ('A.5.15')"))
        conn.execute(
            text(
                "INSERT INTO soa_versions(id, workflow_status, approved_by) "
                "VALUES ('v1', 'Approved', 'admin')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO soa_version_items "
                "(id, project_id, control_id, soa_version_id, is_applicable) "
                "VALUES ('i1', 'p1', 'A.5.15', 'v1', 1)"
            )
        )

        _control_implementation(conn)
        _control_implementation(conn)

        row = conn.execute(
            text(
                "SELECT project_id, control_id, soa_version_id, implementation_status "
                "FROM control_implementations"
            )
        ).one()
        assert row == ("p1", "A.5.15", "v1", "Not Started")
        columns = {
            item[1]
            for item in conn.execute(
                text("PRAGMA table_info(assessment_snapshots)")
            ).fetchall()
        }
        assert {
            "implementation_fingerprint",
            "implementation_status",
            "control_owner_id",
            "effectiveness_result",
        }.issubset(columns)