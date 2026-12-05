"""Unit tests for the versioned migration mechanism (Milestone 6.4.6)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, inspect, text

from iso_assistant.db.migrations import (
    MIGRATIONS,
    SCHEMA_VERSION,
    IncompatibleSchemaError,
    Migration,
    MigrationError,
    apply_migrations,
    get_applied_migrations,
    get_schema_version,
    pending_migrations,
    verify_integrity,
)


def _engine():
    return create_engine("sqlite:///:memory:")


def test_fresh_database_reports_version_zero():
    engine = _engine()
    assert get_schema_version(engine) == 0


def test_apply_migrations_records_baseline():
    engine = _engine()
    result = apply_migrations(engine)
    assert result.applied == tuple(m.version for m in MIGRATIONS)
    assert result.to_version == SCHEMA_VERSION
    assert get_schema_version(engine) == SCHEMA_VERSION
    assert result.integrity["ok"] is True


def test_reapply_is_idempotent():
    engine = _engine()
    apply_migrations(engine)
    second = apply_migrations(engine)
    assert second.applied == ()
    assert second.pending == ()
    assert get_schema_version(engine) == SCHEMA_VERSION


def test_migrations_apply_in_ascending_order():
    engine = _engine()
    order: list[int] = []

    def make(version: int):
        def _fn(_conn):
            order.append(version)

        return Migration(version=version, name=f"m{version}", func=_fn)

    result = apply_migrations(
        engine,
        target=3,
        migrations=(make(3), make(1), make(2)),
    )
    assert result.applied == (1, 2, 3)
    assert order == [1, 2, 3]


def test_failed_migration_leaves_no_record():
    engine = _engine()

    def _boom(_conn):
        raise RuntimeError("boom")

    bad = Migration(version=2, name="bad", func=_boom)
    with pytest.raises(MigrationError):
        apply_migrations(engine, target=2, migrations=(bad,))
    assert 2 not in get_applied_migrations(engine)


def test_downgrade_is_rejected():
    engine = _engine()
    apply_migrations(engine, target=2, migrations=(Migration(2, "v2", lambda _c: None),))
    with pytest.raises(IncompatibleSchemaError):
        apply_migrations(engine, target=1)


def test_dry_run_does_not_apply():
    engine = _engine()
    result = apply_migrations(engine, dry_run=True)
    assert result.dry_run is True
    assert result.pending == tuple(m.version for m in MIGRATIONS)
    assert get_schema_version(engine) == 0


def test_duplicate_versions_rejected():
    engine = _engine()
    with pytest.raises(MigrationError):
        apply_migrations(
            engine,
            migrations=(
                Migration(1, "a", lambda _c: None),
                Migration(1, "b", lambda _c: None),
            ),
        )


def test_pending_migrations_listing():
    engine = _engine()
    assert [m.version for m in pending_migrations(engine)] == [
        m.version for m in MIGRATIONS
    ]
    apply_migrations(engine)
    assert pending_migrations(engine) == ()


def test_verify_integrity_ok_on_fresh_database():
    engine = _engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE t (id INTEGER PRIMARY KEY)"))
    result = verify_integrity(engine)
    assert result["ok"] is True
    assert result["integrity_check"] == ["ok"]


def test_migration_16_creates_isms_objective_governance_tables():
    engine = _engine()
    result = apply_migrations(engine, target=16)
    assert result.to_version == 16
    tables = set(inspect(engine).get_table_names())
    assert {
        "isms_objectives",
        "isms_objective_revisions",
        "isms_objective_metrics",
        "isms_objective_measurements",
        "isms_objective_links",
    }.issubset(tables)
    assert verify_integrity(engine)["ok"] is True


def test_migration_16_upgrades_a_version_15_database():
    engine = _engine()
    apply_migrations(engine, target=15)
    before = set(inspect(engine).get_table_names())
    assert "isms_objectives" not in before
    result = apply_migrations(engine, target=16)
    after = set(inspect(engine).get_table_names())
    assert result.applied == (16,)
    assert {
        "isms_objectives",
        "isms_objective_revisions",
        "isms_objective_metrics",
        "isms_objective_measurements",
        "isms_objective_links",
    }.issubset(after)
    assert verify_integrity(engine)["ok"] is True


def test_migration_17_creates_audit_capa_and_management_review_tables():
    engine = _engine()
    result = apply_migrations(engine)
    assert result.to_version == 17
    tables = set(inspect(engine).get_table_names())
    assert {
        "internal_audit_programs", "internal_audit_engagements", "internal_audit_assignments",
        "internal_audit_criterion_results", "internal_audit_findings", "isms_nonconformities",
        "isms_corrective_actions", "isms_management_reviews", "isms_management_review_snapshots",
        "isms_management_review_decisions", "isms_management_review_decision_links",
        "isms_governance_evidence_links", "internal_audit_program_coverage_links",
        "internal_audit_engagement_scope_links",
    }.issubset(tables)
    assert verify_integrity(engine)["ok"] is True


def test_migration_17_upgrades_a_version_16_database_without_dropping_existing_tables():
    engine = _engine()
    apply_migrations(engine, target=16)
    before = set(inspect(engine).get_table_names())
    result = apply_migrations(engine, target=17)
    after = set(inspect(engine).get_table_names())
    assert result.applied == (17,)
    assert before.issubset(after)
    assert verify_integrity(engine)["ok"] is True