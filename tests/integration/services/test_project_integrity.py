"""Database integrity, migration and concurrency tests (TASK 7.8.1).

Covers:
* database-level uniqueness on projects(name, organization_name);
* migration behaviour on fresh and legacy-duplicate databases;
* concurrent duplicate creation (exactly one winner);
* integrity-error translation in ProjectService.
"""

from __future__ import annotations

import threading

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from iso_assistant.constants import UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.migrations import MigrationError, apply_migrations
from iso_assistant.db.models import Project
from iso_assistant.domain_config import DomainValidationError
from iso_assistant.services.project_service import ProjectService
from tests.conftest import make_user_context


def _make_project(db: Session, name: str, org: str) -> Project:
    project = Project(name=name, organization_name=org)
    db.add(project)
    db.flush()
    return project


def test_db_uniqueness_rejects_duplicate(in_memory_db: Session) -> None:
    _make_project(in_memory_db, "Acme", "Acme Inc")
    in_memory_db.add(Project(name="Acme", organization_name="Acme Inc"))
    with pytest.raises(IntegrityError):
        in_memory_db.flush()


def test_db_uniqueness_allows_same_name_different_org(in_memory_db: Session) -> None:
    _make_project(in_memory_db, "Acme", "Org A")
    _make_project(in_memory_db, "Acme", "Org B")
    assert in_memory_db.query(Project).count() == 2


def _unique_project_indexes(engine):
    """Return unique indexes on (name, organization_name) via SQLite PRAGMA."""

    with engine.connect() as conn:
        rows = conn.execute(text("PRAGMA index_list(projects)")).fetchall()
        found = []
        for row in rows:
            if not row[2]:
                continue
            columns = [
                info[2]
                for info in conn.execute(
                    text(f"PRAGMA index_info({row[1]})")
                ).fetchall()
            ]
            if columns == ["name", "organization_name"]:
                found.append({"name": row[1], "origin": row[3]})
    return found


def test_migration_creates_single_unique_index_on_fresh_db(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    Base.metadata.create_all(bind=engine)
    apply_migrations(engine)
    indexes = _unique_project_indexes(engine)
    assert len(indexes) == 1
    assert indexes[0]["origin"] == "u"
    # Idempotent: a second run must not reintroduce a duplicate index.
    apply_migrations(engine)
    assert len(_unique_project_indexes(engine)) == 1


def _make_legacy_db(tmp_path, rows: list[tuple[str, str, str]]):
    """Build a realistic pre-constraint database (migrations 1-13 applied).

    The ``projects`` table is recreated without the unique constraint while
    preserving the foreign keys other tables rely on. The table is rebuilt via a
    temporary name rather than ``ALTER TABLE ... RENAME`` because SQLite rewrites
    foreign-key references on rename, which would break earlier migrations.
    """

    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    Base.metadata.create_all(bind=engine)
    apply_migrations(engine, target=13)
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.exec_driver_sql(
            "CREATE TABLE projects_new ("
            "id VARCHAR(36) PRIMARY KEY, "
            "name VARCHAR(128) NOT NULL, "
            "organization_name VARCHAR(128) NOT NULL, "
            "scope_description TEXT, "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL)"
        )
        conn.exec_driver_sql("INSERT INTO projects_new SELECT * FROM projects")
        conn.exec_driver_sql("DROP TABLE projects")
        conn.exec_driver_sql("ALTER TABLE projects_new RENAME TO projects")
        for pid, name, org in rows:
            conn.exec_driver_sql(
                "INSERT INTO projects (id, name, organization_name, created_at, updated_at) "
                "VALUES (:p, :n, :o, '2026-01-01', '2026-01-01')",
                {"p": pid, "n": name, "o": org},
            )
        conn.commit()
    return engine


def test_migration_rejects_legacy_duplicates(tmp_path) -> None:
    engine = _make_legacy_db(
        tmp_path, [("p1", "Dup", "Org"), ("p2", "Dup", "Org"), ("p3", "Other", "Org")]
    )
    with pytest.raises(MigrationError) as exc_info:
        apply_migrations(engine)
    message = str(exc_info.value)
    assert "Migration 14 (project_uniqueness)" in message
    cause = str(exc_info.value.__cause__)
    assert "duplicate group(s)" in cause
    assert "Resolve duplicates manually" in cause

    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM projects")).scalar() == 3
        versions = {
            row[0]
            for row in conn.execute(text("SELECT version FROM schema_migrations"))
        }
    assert 14 not in versions
    assert versions == set(range(1, 14))

    # The database remains usable after the failed migration.
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM projects")).scalar() == 3


def test_migration_applies_to_clean_legacy_db(tmp_path) -> None:
    engine = _make_legacy_db(tmp_path, [("p1", "A", "Org"), ("p2", "B", "Org")])
    result = apply_migrations(engine)
    assert 14 in result.applied
    indexes = _unique_project_indexes(engine)
    assert len(indexes) == 1
    assert indexes[0]["name"] == "uq_projects_name_org"
    assert indexes[0]["origin"] == "c"


def test_service_translates_integrity_error(in_memory_db: Session, sample_project) -> None:
    db = in_memory_db
    admin = make_user_context(db, "u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    _make_project(db, "Race", "Org")
    with pytest.raises(DomainValidationError):
        ProjectService.create_project(db, admin, name="Race", organization_name="Org")


def test_concurrent_duplicate_creation_one_winner(tmp_path) -> None:
    """Two independent sessions race to create the same project.

    Exactly one session may commit; the other must observe the projects unique
    violation and be classified as a duplicate (never as a lock error). The test
    is repeated with a fresh database per round to avoid timing flakiness while
    still exercising the real constraint under contention.

    SQLite configuration under test: file-backed database, WAL journal mode and
    ``busy_timeout=5000`` applied by ``iso_assistant.db.connection``; this test
    additionally sets ``check_same_thread=False`` and ``timeout=10``. It does not
    establish PostgreSQL/MySQL or multi-process safety.
    """

    for round_index in range(3):
        engine = create_engine(
            f"sqlite:///{tmp_path / f'concurrent_{round_index}.db'}",
            connect_args={"check_same_thread": False, "timeout": 10},
        )
        Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

        seed = SessionLocal()
        seed_project = Project(name="Seed", organization_name="SeedOrg")
        seed.add(seed_project)
        seed.commit()
        seed_project_id = seed_project.id
        seed.close()

        project_name = f"Race{round_index}"
        barrier = threading.Barrier(2)
        results: list[str] = []
        lock = threading.Lock()

        def worker(
            user_id: str,
            session_factory=SessionLocal,
            start_barrier=barrier,
            seed_id=seed_project_id,
            name=project_name,
            result_lock=lock,
            result_sink=results,
        ) -> None:
            db = session_factory()
            try:
                start_barrier.wait()
                admin = make_user_context(
                    db, user_id, UserRole.ADMINISTRATOR, seed_id
                )
                ProjectService.create_project(
                    db, admin, name=name, organization_name="Org"
                )
                db.commit()
                outcome = "created"
            except DomainValidationError:
                db.rollback()
                outcome = "rejected"
            except SQLAlchemyError:  # pragma: no cover - defensive
                db.rollback()
                outcome = "error"
            finally:
                db.close()
            with result_lock:
                result_sink.append(outcome)

        threads = [
            threading.Thread(target=worker, args=(uid,)) for uid in ("u1", "u2")
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert sorted(results) == ["created", "rejected"]
        assert "error" not in results
        with engine.connect() as conn:
            count = conn.execute(
                text("SELECT COUNT(*) FROM projects WHERE name=:n"),
                {"n": project_name},
            ).scalar()
        assert count == 1
        engine.dispose()