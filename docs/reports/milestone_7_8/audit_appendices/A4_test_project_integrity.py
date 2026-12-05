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
from sqlalchemy.exc import IntegrityError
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


def test_migration_creates_unique_index_on_fresh_db(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    Base.metadata.create_all(bind=engine)
    apply_migrations(engine)
    with engine.begin() as conn:
        rows = conn.execute(
            text("PRAGMA index_list(projects)")
        ).fetchall()
    names = {row[1] for row in rows}
    assert "uq_projects_name_org" in names


def test_migration_rejects_legacy_duplicates(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    Base.metadata.create_all(bind=engine)
    # Simulate a pre-constraint database: recreate projects without the unique index.
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE projects RENAME TO projects_legacy"))
        conn.execute(
            text(
                "CREATE TABLE projects ("
                "id VARCHAR(36) PRIMARY KEY, "
                "name VARCHAR(128) NOT NULL, "
                "organization_name VARCHAR(128) NOT NULL, "
                "scope_description TEXT, "
                "created_at DATETIME NOT NULL, "
                "updated_at DATETIME NOT NULL)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO projects (id, name, organization_name, created_at, updated_at) "
                "VALUES ('p1', 'Dup', 'Org', '2026-01-01', '2026-01-01'), "
                "('p2', 'Dup', 'Org', '2026-01-01', '2026-01-01')"
            )
        )
        conn.execute(text("DROP TABLE projects_legacy"))
    with pytest.raises(MigrationError):
        apply_migrations(engine)


def test_service_translates_integrity_error(in_memory_db: Session, sample_project) -> None:
    db = in_memory_db
    admin = make_user_context(db, "u-admin", UserRole.ADMINISTRATOR, sample_project.id)
    _make_project(db, "Race", "Org")
    with pytest.raises(DomainValidationError):
        ProjectService.create_project(db, admin, name="Race", organization_name="Org")


def test_concurrent_duplicate_creation_one_winner(tmp_path) -> None:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'concurrent.db'}",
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

    barrier = threading.Barrier(2)
    results: list[str] = []
    lock = threading.Lock()

    def worker(user_id: str) -> None:
        db = SessionLocal()
        try:
            barrier.wait()
            admin = make_user_context(db, user_id, UserRole.ADMINISTRATOR, seed_project_id)
            ProjectService.create_project(
                db, admin, name="Race", organization_name="Org"
            )
            db.commit()
            outcome = "created"
        except DomainValidationError:
            db.rollback()
            outcome = "rejected"
        except Exception:  # pragma: no cover - defensive
            db.rollback()
            outcome = "error"
        finally:
            db.close()
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker, args=(uid,)) for uid in ("u1", "u2")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(results) == ["created", "rejected"]
    with engine.connect() as conn:
        count = conn.execute(
            text("SELECT COUNT(*) FROM projects WHERE name='Race'")
        ).scalar()
    assert count == 1