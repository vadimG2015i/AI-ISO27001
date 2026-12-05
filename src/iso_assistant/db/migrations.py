"""Minimal, versioned, SQLite-safe schema migration mechanism (Milestone 6.4.6).

The project deliberately does not depend on Alembic. This module provides the
smallest reliable mechanism that satisfies the deployment/upgrade contract:

* a ``schema_migrations`` table records every applied migration exactly once;
* migrations are ordered, explicit and idempotent (a completed migration is never
  re-applied);
* each migration runs in its own transaction together with its bookkeeping row,
  so a failure leaves no half-applied migration and no silent drift;
* a database whose recorded version is newer than the code (``downgrade``) is
  rejected with an explicit, actionable error;
* integrity is verified with SQLite ``PRAGMA integrity_check`` and
  ``foreign_key_check`` after migration.

The module never drops tables or columns and never performs destructive data
transformations. Additive, backward-compatible changes belong in the model
metadata; this mechanism versions them.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "MIGRATIONS",
    "SCHEMA_VERSION",
    "IncompatibleSchemaError",
    "Migration",
    "MigrationError",
    "MigrationResult",
    "apply_migrations",
    "ensure_migrations_table",
    "get_applied_migrations",
    "get_schema_version",
    "pending_migrations",
    "verify_integrity",
]

# Bump this constant (and append a Migration) whenever the model changes in a
# way that requires an explicit, versioned migration step.
SCHEMA_VERSION = 17

_MIGRATIONS_TABLE = "schema_migrations"


class MigrationError(RuntimeError):
    """Raised when a migration cannot be applied; the schema is left unchanged."""


class IncompatibleSchemaError(MigrationError):
    """Raised when the database schema is newer than the running code."""


@dataclass(frozen=True)
class Migration:
    """One ordered, named migration step.

    ``func`` receives the active :class:`Connection`; it must not commit or
    close it. The caller wraps ``func`` and the bookkeeping insert in one
    transaction.
    """

    version: int
    name: str
    func: Callable[[Connection], None]


@dataclass(frozen=True)
class MigrationResult:
    """Explicit, structured outcome of a migration run."""

    from_version: int
    to_version: int
    applied: tuple[int, ...]
    skipped: tuple[int, ...]
    pending: tuple[int, ...]
    dry_run: bool
    integrity: dict[str, Any] = field(default_factory=dict)

    @property
    def changed(self) -> bool:
        return bool(self.applied)


def _baseline(_conn: Connection) -> None:
    """Version 1 baseline: tables are created from model metadata.

    Kept as an explicit no-op so a fresh database and a pre-versioning database
    both converge on the same recorded version without touching data.
    """

    return


def _document_intelligence(conn: Connection) -> None:
    """Version 2: document classification, sections and passages (7.1.2).

    Additive and idempotent. ``CREATE TABLE IF NOT EXISTS`` keeps fresh
    databases (where ``Base.metadata.create_all`` already created the tables)
    and pre-existing databases on the same schema without touching data.
    """

    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS document_classifications ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "document_id VARCHAR(36) NOT NULL, "
            "category VARCHAR(64) NOT NULL, "
            "secondary_categories TEXT NOT NULL DEFAULT '[]', "
            "confidence FLOAT, "
            "method VARCHAR(32) NOT NULL DEFAULT 'RULE', "
            "explanation TEXT, "
            "status VARCHAR(32) NOT NULL DEFAULT 'PENDING', "
            "review_status VARCHAR(32) NOT NULL DEFAULT 'PROPOSED', "
            "provider VARCHAR(32), "
            "model VARCHAR(128), "
            "classifier_version VARCHAR(32) NOT NULL DEFAULT '1.0', "
            "reviewed_by VARCHAR(128), "
            "reviewed_at DATETIME, "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS "
            "uq_document_classification_document "
            "ON document_classifications(document_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_document_classifications_project "
            "ON document_classifications(project_id)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS document_sections ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "document_id VARCHAR(36) NOT NULL, "
            "section_key VARCHAR(64) NOT NULL, "
            "title VARCHAR(255), "
            "level INTEGER NOT NULL DEFAULT 0, "
            "parent_key VARCHAR(64), "
            "order_index INTEGER NOT NULL DEFAULT 0, "
            "start_offset INTEGER NOT NULL, "
            "end_offset INTEGER NOT NULL, "
            "page_number INTEGER, "
            "extraction_version VARCHAR(32) NOT NULL DEFAULT '1.0', "
            "created_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_document_section_key "
            "ON document_sections(document_id, section_key)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_document_sections_document_order "
            "ON document_sections(document_id, order_index)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_document_sections_project "
            "ON document_sections(project_id)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS document_passages ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "document_id VARCHAR(36) NOT NULL, "
            "section_key VARCHAR(64), "
            "passage_key VARCHAR(64) NOT NULL, "
            "text TEXT NOT NULL, "
            "order_index INTEGER NOT NULL DEFAULT 0, "
            "start_offset INTEGER NOT NULL, "
            "end_offset INTEGER NOT NULL, "
            "page_number INTEGER, "
            "content_hash VARCHAR(64) NOT NULL, "
            "segmentation_version VARCHAR(32) NOT NULL DEFAULT '1.0', "
            "created_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_document_passage_key "
            "ON document_passages(document_id, passage_key)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_document_passages_document_order "
            "ON document_passages(document_id, order_index)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_document_passages_project_order "
            "ON document_passages(project_id, order_index)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_document_passages_section "
            "ON document_passages(section_key)"
        )
    )


def _passage_evidence(conn: Connection) -> None:
    """Version 3: passage-backed evidence and control links (7.2.1).

    Additive and idempotent. Existing ``evidence`` and
    ``control_evidence_links`` tables are not modified. The new tables preserve
    an immutable source snapshot so reprocessing cannot silently rewrite the
    passage behind accepted evidence.
    """

    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS passage_evidence ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "document_id VARCHAR(36), "
            "passage_id VARCHAR(36), "
            "finding_id VARCHAR(36), "
            "passage_key VARCHAR(64) NOT NULL, "
            "section_key VARCHAR(64), "
            "source_quote TEXT NOT NULL, "
            "start_offset INTEGER NOT NULL, "
            "end_offset INTEGER NOT NULL, "
            "content_hash VARCHAR(64) NOT NULL, "
            "origin VARCHAR(32) NOT NULL DEFAULT 'MANUAL', "
            "status VARCHAR(32) NOT NULL DEFAULT 'PROPOSED', "
            "review_notes TEXT, "
            "created_by VARCHAR(128) NOT NULL, "
            "created_at DATETIME NOT NULL, "
            "reviewed_by VARCHAR(128), "
            "reviewed_at DATETIME, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE SET NULL, "
            "FOREIGN KEY(passage_id) REFERENCES document_passages(id) ON DELETE SET NULL, "
            "FOREIGN KEY(finding_id) REFERENCES findings(id) ON DELETE SET NULL)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_passage_evidence_identity "
            "ON passage_evidence(project_id, passage_key, content_hash, origin)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_passage_evidence_project_status "
            "ON passage_evidence(project_id, status)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_passage_evidence_document "
            "ON passage_evidence(document_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_passage_evidence_passage "
            "ON passage_evidence(passage_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_passage_evidence_review "
            "ON passage_evidence(project_id, status)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS passage_evidence_control_links ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "passage_evidence_id VARCHAR(36) NOT NULL, "
            "control_id VARCHAR(32) NOT NULL, "
            "mapping_source VARCHAR(64) NOT NULL DEFAULT 'MANUAL_AUDITOR', "
            "mapping_reason TEXT NOT NULL, "
            "confidence_score FLOAT, "
            "review_status VARCHAR(32) NOT NULL DEFAULT 'PROPOSED', "
            "reviewed_by VARCHAR(128), "
            "reviewed_at DATETIME, "
            "review_notes TEXT, "
            "created_by VARCHAR(128) NOT NULL, "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(passage_evidence_id) REFERENCES passage_evidence(id) ON DELETE CASCADE, "
            "FOREIGN KEY(control_id) REFERENCES iso_controls(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_passage_evidence_control "
            "ON passage_evidence_control_links(passage_evidence_id, control_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_passage_evidence_control_project "
            "ON passage_evidence_control_links(project_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_passage_evidence_control_control "
            "ON passage_evidence_control_links(control_id)"
        )
    )


def _assessment_snapshots(conn: Connection) -> None:
    """Version 4: immutable control assessment snapshots (7.3.1).

    Additive and idempotent. Existing project/control data is untouched.
    """

    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS assessment_snapshots ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "control_id VARCHAR(32) NOT NULL, "
            "supersedes_snapshot_id VARCHAR(36), "
            "snapshot_version INTEGER NOT NULL, "
            "schema_version VARCHAR(32) NOT NULL, "
            "algorithm_version VARCHAR(32) NOT NULL, "
            "status VARCHAR(32) NOT NULL, "
            "preliminary_status VARCHAR(32), "
            "rationale TEXT NOT NULL, "
            "evidence_fingerprint VARCHAR(64) NOT NULL, "
            "evidence_provenance_json TEXT NOT NULL DEFAULT '[]', "
            "finding_ids_json TEXT NOT NULL DEFAULT '[]', "
            "criteria_json TEXT NOT NULL DEFAULT '[]', "
            "approval_status VARCHAR(32) NOT NULL DEFAULT 'PENDING_HUMAN', "
            "approved_by VARCHAR(128), "
            "approved_at DATETIME, "
            "approval_notes TEXT, "
            "created_by VARCHAR(128) NOT NULL, "
            "created_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(control_id) REFERENCES iso_controls(id) ON DELETE CASCADE, "
            "FOREIGN KEY(supersedes_snapshot_id) REFERENCES assessment_snapshots(id) ON DELETE SET NULL)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_assessment_snapshots_project_control_version "
            "ON assessment_snapshots(project_id, control_id, snapshot_version)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_assessment_snapshots_project_control "
            "ON assessment_snapshots(project_id, control_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_assessment_snapshots_project_created "
            "ON assessment_snapshots(project_id, created_at)"
        )
    )


def _assessment_preliminary_status(conn: Connection) -> None:
    """Version 5: preserve the pre-approval status on snapshots (7.3.2)."""

    columns = {
        str(row[1])
        for row in conn.execute(
            text("PRAGMA table_info(assessment_snapshots)")
        ).fetchall()
    }
    if "preliminary_status" not in columns:
        conn.execute(
            text(
                "ALTER TABLE assessment_snapshots "
                "ADD COLUMN preliminary_status VARCHAR(32)"
            )
        )


def _criterion_provenance(conn: Connection) -> None:
    """Version 6: criterion provenance, completeness and reviewed links (7.3.3)."""

    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS assessment_criterion_sets ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "control_id VARCHAR(32) NOT NULL, "
            "supersedes_set_id VARCHAR(36), "
            "scope VARCHAR(64) NOT NULL DEFAULT 'CONTROL', "
            "set_version VARCHAR(32) NOT NULL, "
            "source_type VARCHAR(32) NOT NULL, "
            "source_title VARCHAR(255) NOT NULL, "
            "source_document_id VARCHAR(36), "
            "source_document_version VARCHAR(32), "
            "source_location TEXT, "
            "criteria_json TEXT NOT NULL DEFAULT '[]', "
            "criteria_fingerprint VARCHAR(64) NOT NULL, "
            "completeness_status VARCHAR(32) NOT NULL DEFAULT 'UNVERIFIED', "
            "source_verification_status VARCHAR(32) NOT NULL DEFAULT 'UNVERIFIED', "
            "normative_basis TEXT, "
            "verified_by VARCHAR(128), "
            "verified_at DATETIME, "
            "created_by VARCHAR(128) NOT NULL, "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(control_id) REFERENCES iso_controls(id) ON DELETE CASCADE, "
            "FOREIGN KEY(source_document_id) REFERENCES documents(id) ON DELETE SET NULL, "
            "FOREIGN KEY(supersedes_set_id) REFERENCES assessment_criterion_sets(id) ON DELETE SET NULL)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_assessment_criterion_sets_project_control "
            "ON assessment_criterion_sets(project_id, control_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_assessment_criterion_sets_scope "
            "ON assessment_criterion_sets(project_id, control_id, scope)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS assessment_criterion_evidence_links ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "control_id VARCHAR(32) NOT NULL, "
            "criterion_set_id VARCHAR(36) NOT NULL, "
            "criterion_id VARCHAR(64) NOT NULL, "
            "passage_evidence_id VARCHAR(36) NOT NULL, "
            "relation VARCHAR(16) NOT NULL, "
            "review_status VARCHAR(32) NOT NULL DEFAULT 'PROPOSED', "
            "rationale TEXT NOT NULL DEFAULT '', "
            "reviewed_by VARCHAR(128), "
            "reviewed_at DATETIME, "
            "created_by VARCHAR(128) NOT NULL, "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(control_id) REFERENCES iso_controls(id) ON DELETE CASCADE, "
            "FOREIGN KEY(criterion_set_id) REFERENCES assessment_criterion_sets(id) ON DELETE CASCADE, "
            "FOREIGN KEY(passage_evidence_id) REFERENCES passage_evidence(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_assessment_criterion_evidence "
            "ON assessment_criterion_evidence_links"
            "(project_id, criterion_set_id, criterion_id, passage_evidence_id, relation)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_assessment_criterion_evidence_set "
            "ON assessment_criterion_evidence_links(criterion_set_id, criterion_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_assessment_criterion_evidence_project "
            "ON assessment_criterion_evidence_links(project_id, review_status)"
        )
    )

    columns = {
        str(row[1])
        for row in conn.execute(
            text("PRAGMA table_info(assessment_snapshots)")
        ).fetchall()
    }
    additions = {
        "criterion_set_id": "VARCHAR(36)",
        "criterion_set_version": "VARCHAR(32)",
        "criterion_set_fingerprint": "VARCHAR(64)",
        "completeness_status": "VARCHAR(32)",
        "source_verification_status": "VARCHAR(32)",
        "conflicts_json": "TEXT NOT NULL DEFAULT '[]'",
    }
    for column, definition in additions.items():
        if column not in columns:
            conn.execute(
                text(
                    f"ALTER TABLE assessment_snapshots ADD COLUMN {column} {definition}"
                )
            )


def _soa_lifecycle(conn: Connection) -> None:
    """Version 7: versioned SoA lifecycle and assessment linkage (7.4.1)."""

    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS soa_versions ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "supersedes_version_id VARCHAR(36), "
            "version_number INTEGER NOT NULL, "
            "catalog_version VARCHAR(32) NOT NULL, "
            "workflow_status VARCHAR(32) NOT NULL DEFAULT 'Draft', "
            "fingerprint VARCHAR(64) NOT NULL, "
            "created_by VARCHAR(128) NOT NULL, "
            "created_at DATETIME NOT NULL, "
            "submitted_by VARCHAR(128), "
            "submitted_at DATETIME, "
            "approved_by VARCHAR(128), "
            "approved_at DATETIME, "
            "approval_rationale TEXT, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(supersedes_version_id) REFERENCES soa_versions(id) ON DELETE SET NULL)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_soa_versions_project_number "
            "ON soa_versions(project_id, version_number)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_soa_versions_project_status "
            "ON soa_versions(project_id, workflow_status)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS soa_version_items ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "soa_version_id VARCHAR(36) NOT NULL, "
            "project_id VARCHAR(36) NOT NULL, "
            "control_id VARCHAR(32) NOT NULL, "
            "is_applicable INTEGER NOT NULL DEFAULT 1, "
            "justification TEXT NOT NULL DEFAULT '', "
            "implementation_status VARCHAR(64) NOT NULL DEFAULT 'Planned', "
            "responsible_role VARCHAR(128), "
            "target_date VARCHAR(32), "
            "risk_ids_json TEXT NOT NULL DEFAULT '[]', "
            "treatment_ids_json TEXT NOT NULL DEFAULT '[]', "
            "evidence_ids_json TEXT NOT NULL DEFAULT '[]', "
            "assessment_snapshot_id VARCHAR(36), "
            "review_status VARCHAR(32) NOT NULL DEFAULT 'Draft', "
            "updated_by VARCHAR(128) NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(soa_version_id) REFERENCES soa_versions(id) ON DELETE CASCADE, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(control_id) REFERENCES iso_controls(id) ON DELETE CASCADE, "
            "FOREIGN KEY(assessment_snapshot_id) REFERENCES assessment_snapshots(id) ON DELETE SET NULL)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_soa_version_items_control "
            "ON soa_version_items(soa_version_id, control_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_soa_version_items_project_control "
            "ON soa_version_items(project_id, control_id)"
        )
    )

    columns = {
        str(row[1])
        for row in conn.execute(
            text("PRAGMA table_info(assessment_snapshots)")
        ).fetchall()
    }
    additions = {
        "soa_version_id": "VARCHAR(36)",
        "soa_fingerprint": "VARCHAR(64)",
        "soa_workflow_status": "VARCHAR(32)",
    }
    for column, definition in additions.items():
        if column not in columns:
            conn.execute(
                text(
                    f"ALTER TABLE assessment_snapshots ADD COLUMN {column} {definition}"
                )
            )


def _control_implementation(conn: Connection) -> None:
    """Version 8: control implementation and effectiveness review (7.4.2)."""

    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS control_implementations ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "control_id VARCHAR(32) NOT NULL, "
            "soa_version_id VARCHAR(36), "
            "owner_user_id VARCHAR(36), "
            "assignment_rationale TEXT NOT NULL DEFAULT '', "
            "assigned_at DATETIME, "
            "start_date DATETIME, "
            "target_date DATETIME, "
            "last_reviewed_at DATETIME, "
            "next_review_at DATETIME, "
            "implementation_status VARCHAR(32) NOT NULL DEFAULT 'Not Started', "
            "implementation_rationale TEXT NOT NULL DEFAULT '', "
            "evidence_ids_json TEXT NOT NULL DEFAULT '[]', "
            "blocked_reason TEXT, "
            "updated_by VARCHAR(128) NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(control_id) REFERENCES iso_controls(id) ON DELETE CASCADE, "
            "FOREIGN KEY(soa_version_id) REFERENCES soa_versions(id) ON DELETE SET NULL, "
            "FOREIGN KEY(owner_user_id) REFERENCES local_users(id) ON DELETE SET NULL)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_control_implementations_control "
            "ON control_implementations(project_id, control_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_control_implementations_project_status "
            "ON control_implementations(project_id, implementation_status)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS control_effectiveness_reviews ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "control_id VARCHAR(32) NOT NULL, "
            "implementation_id VARCHAR(36) NOT NULL, "
            "soa_version_id VARCHAR(36), "
            "review_period_start DATETIME NOT NULL, "
            "review_period_end DATETIME NOT NULL, "
            "reviewed_at DATETIME NOT NULL, "
            "reviewer_id VARCHAR(128) NOT NULL, "
            "evidence_ids_json TEXT NOT NULL DEFAULT '[]', "
            "result VARCHAR(32) NOT NULL, "
            "rationale TEXT NOT NULL, "
            "deficiencies TEXT NOT NULL DEFAULT '', "
            "follow_up_required INTEGER NOT NULL DEFAULT 0, "
            "next_review_at DATETIME, "
            "created_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(control_id) REFERENCES iso_controls(id) ON DELETE CASCADE, "
            "FOREIGN KEY(implementation_id) REFERENCES control_implementations(id) ON DELETE CASCADE, "
            "FOREIGN KEY(soa_version_id) REFERENCES soa_versions(id) ON DELETE SET NULL)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_control_effectiveness_project_control "
            "ON control_effectiveness_reviews(project_id, control_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_control_effectiveness_result "
            "ON control_effectiveness_reviews(project_id, result)"
        )
    )
    has_local_users = conn.execute(
        text(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name = 'local_users'"
        )
    ).first()
    if has_local_users is not None:
        conn.execute(
            text(
                "INSERT OR IGNORE INTO control_implementations "
                "(id, project_id, control_id, soa_version_id, implementation_status, "
                "implementation_rationale, evidence_ids_json, updated_by, updated_at) "
                "SELECT lower(hex(randomblob(16))), i.project_id, i.control_id, i.soa_version_id, "
                "'Not Started', '', '[]', COALESCE(v.approved_by, 'system'), "
                "strftime('%Y-%m-%d %H:%M:%f', 'now') "
                "FROM soa_version_items i "
                "JOIN soa_versions v ON v.id = i.soa_version_id "
                "WHERE v.workflow_status = 'Approved' AND i.is_applicable = 1"
            )
        )

    columns = {
        str(row[1])
        for row in conn.execute(
            text("PRAGMA table_info(assessment_snapshots)")
        ).fetchall()
    }
    additions = {
        "implementation_fingerprint": "VARCHAR(64)",
        "implementation_status": "VARCHAR(32)",
        "control_owner_id": "VARCHAR(36)",
        "effectiveness_result": "VARCHAR(32)",
    }
    for column, definition in additions.items():
        if column not in columns:
            conn.execute(
                text(
                    f"ALTER TABLE assessment_snapshots ADD COLUMN {column} {definition}"
                )
            )


def _risk_treatment_effectiveness(conn: Connection) -> None:
    """Version 9: treatment effectiveness, residual assessment, acceptance (7.5.1)."""

    has_risk_treatments = conn.execute(
        text(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name = 'risk_treatments'"
        )
    ).first()
    columns = {
        str(row[1])
        for row in conn.execute(text("PRAGMA table_info(risk_treatments)")).fetchall()
    }
    additions = {
        "blocked_reason": "TEXT NOT NULL DEFAULT ''",
        "status_reason": "TEXT NOT NULL DEFAULT ''",
        "completed_at": "DATETIME",
    }
    for column, definition in additions.items():
        if has_risk_treatments is not None and column not in columns:
            conn.execute(
                text(
                    f"ALTER TABLE risk_treatments ADD COLUMN {column} {definition}"
                )
            )

    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS risk_treatment_effectiveness_reviews ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "risk_id VARCHAR(36) NOT NULL, "
            "treatment_id VARCHAR(36) NOT NULL, "
            "result VARCHAR(32) NOT NULL, "
            "rationale TEXT NOT NULL DEFAULT '', "
            "evidence_ids_json TEXT NOT NULL DEFAULT '[]', "
            "reviewer_id VARCHAR(128) NOT NULL, "
            "reviewed_at DATETIME NOT NULL, "
            "next_review_at DATETIME, "
            "follow_up_required BOOLEAN NOT NULL DEFAULT 0, "
            "created_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(risk_id) REFERENCES risks(id) ON DELETE CASCADE, "
            "FOREIGN KEY(treatment_id) REFERENCES risk_treatments(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS risk_residual_assessments ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "risk_id VARCHAR(36) NOT NULL, "
            "inherent_likelihood INTEGER, "
            "inherent_impact INTEGER, "
            "inherent_risk_level VARCHAR(32), "
            "current_likelihood INTEGER, "
            "current_impact INTEGER, "
            "current_risk_level VARCHAR(32), "
            "residual_likelihood INTEGER NOT NULL, "
            "residual_impact INTEGER NOT NULL, "
            "residual_risk_level VARCHAR(32) NOT NULL, "
            "methodology_id VARCHAR(64) NOT NULL, "
            "methodology_version VARCHAR(32) NOT NULL, "
            "treatment_ids_json TEXT NOT NULL DEFAULT '[]', "
            "effectiveness_review_ids_json TEXT NOT NULL DEFAULT '[]', "
            "evidence_ids_json TEXT NOT NULL DEFAULT '[]', "
            "confidence VARCHAR(32) NOT NULL, "
            "rationale TEXT NOT NULL DEFAULT '', "
            "assessed_by VARCHAR(128) NOT NULL, "
            "assessed_at DATETIME NOT NULL, "
            "created_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(risk_id) REFERENCES risks(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS risk_acceptance_decisions ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "risk_id VARCHAR(36) NOT NULL, "
            "residual_assessment_id VARCHAR(36), "
            "status VARCHAR(32) NOT NULL DEFAULT 'PENDING', "
            "acceptance_criterion TEXT NOT NULL DEFAULT '', "
            "residual_likelihood INTEGER, "
            "residual_impact INTEGER, "
            "residual_risk_level VARCHAR(32), "
            "residual_acceptable BOOLEAN NOT NULL DEFAULT 0, "
            "rationale TEXT NOT NULL DEFAULT '', "
            "evidence_ids_json TEXT NOT NULL DEFAULT '[]', "
            "treatment_ids_json TEXT NOT NULL DEFAULT '[]', "
            "submitted_by VARCHAR(128) NOT NULL, "
            "submitted_at DATETIME NOT NULL, "
            "decided_by VARCHAR(128), "
            "decided_at DATETIME, "
            "valid_until DATETIME, "
            "review_required BOOLEAN NOT NULL DEFAULT 0, "
            "review_reason TEXT NOT NULL DEFAULT '', "
            "created_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(risk_id) REFERENCES risks(id) ON DELETE CASCADE, "
            "FOREIGN KEY(residual_assessment_id) "
            "REFERENCES risk_residual_assessments(id) ON DELETE SET NULL)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_risk_treatment_effectiveness_project "
            "ON risk_treatment_effectiveness_reviews(project_id, reviewed_at)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_risk_treatment_effectiveness_treatment "
            "ON risk_treatment_effectiveness_reviews(treatment_id, reviewed_at)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_risk_residual_assessments_project_date "
            "ON risk_residual_assessments(project_id, assessed_at)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_risk_residual_assessments_risk "
            "ON risk_residual_assessments(risk_id, assessed_at)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_risk_acceptance_decisions_project_status "
            "ON risk_acceptance_decisions(project_id, status)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_risk_acceptance_decisions_risk "
            "ON risk_acceptance_decisions(risk_id, submitted_at)"
        )
    )


def _risk_review_workflow(conn: Connection) -> None:
    """Version 10: review lifecycle and reassessment triggers (7.5.2)."""

    has_reviews = conn.execute(
        text(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name = 'risk_reviews'"
        )
    ).first()
    columns = {
        str(row[1])
        for row in conn.execute(text("PRAGMA table_info(risk_reviews)")).fetchall()
    }
    additions = {
        "review_type": "VARCHAR(32) NOT NULL DEFAULT 'PERIODIC'",
        "status": "VARCHAR(32) NOT NULL DEFAULT 'COMPLETED'",
        "owner_id": "VARCHAR(128)",
        "due_at": "DATETIME",
        "started_at": "DATETIME",
        "completed_at": "DATETIME",
        "reason": "TEXT NOT NULL DEFAULT ''",
        "source_event_type": "VARCHAR(64) NOT NULL DEFAULT ''",
        "source_event_id": "VARCHAR(36)",
    }
    for column, definition in additions.items():
        if has_reviews is not None and column not in columns:
            conn.execute(
                text(f"ALTER TABLE risk_reviews ADD COLUMN {column} {definition}")
            )

    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS risk_reassessment_triggers ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "risk_id VARCHAR(36) NOT NULL, "
            "event_type VARCHAR(64) NOT NULL, "
            "source_type VARCHAR(64) NOT NULL DEFAULT '', "
            "source_id VARCHAR(64) NOT NULL DEFAULT '', "
            "reason TEXT NOT NULL DEFAULT '', "
            "required_action VARCHAR(64) NOT NULL DEFAULT 'REASSESS', "
            "status VARCHAR(32) NOT NULL DEFAULT 'OPEN', "
            "dedupe_key VARCHAR(255) NOT NULL, "
            "created_by VARCHAR(128) NOT NULL DEFAULT 'system', "
            "created_at DATETIME NOT NULL, "
            "resolved_at DATETIME, "
            "resolved_by VARCHAR(128), "
            "resolution TEXT NOT NULL DEFAULT '', "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(risk_id) REFERENCES risks(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_risk_reassessment_trigger_dedupe "
            "ON risk_reassessment_triggers(project_id, dedupe_key)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS "
            "ix_risk_reassessment_triggers_project_status "
            "ON risk_reassessment_triggers(project_id, status)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_risk_reassessment_triggers_risk "
            "ON risk_reassessment_triggers(risk_id, created_at)"
        )
    )


def _risk_governance(conn: Connection) -> None:
    """Version 11: appetite, criteria and methodology governance (7.5.3)."""

    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS risk_appetite_profiles ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "profile_key VARCHAR(64) NOT NULL, "
            "version VARCHAR(32) NOT NULL, "
            "name VARCHAR(255) NOT NULL, "
            "scope TEXT NOT NULL DEFAULT '', "
            "description TEXT NOT NULL DEFAULT '', "
            "status VARCHAR(32) NOT NULL DEFAULT 'DRAFT', "
            "author_id VARCHAR(128) NOT NULL, "
            "approver_id VARCHAR(128), "
            "approved_at DATETIME, "
            "effective_from DATETIME, "
            "supersedes_id VARCHAR(36), "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_risk_appetite_profile_version "
            "ON risk_appetite_profiles(project_id, profile_key, version)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_risk_appetite_profiles_project_status "
            "ON risk_appetite_profiles(project_id, status)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS risk_acceptance_criteria ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "appetite_profile_id VARCHAR(36) NOT NULL, "
            "criterion_key VARCHAR(64) NOT NULL, "
            "version VARCHAR(32) NOT NULL, "
            "meaning TEXT NOT NULL DEFAULT '', "
            "applicability TEXT NOT NULL DEFAULT '', "
            "rule_type VARCHAR(32) NOT NULL DEFAULT 'QUALITATIVE', "
            "rule_value TEXT NOT NULL DEFAULT '', "
            "basis TEXT NOT NULL DEFAULT '', "
            "source TEXT NOT NULL DEFAULT '', "
            "status VARCHAR(32) NOT NULL DEFAULT 'DRAFT', "
            "author_id VARCHAR(128) NOT NULL, "
            "approver_id VARCHAR(128), "
            "approved_at DATETIME, "
            "effective_from DATETIME, "
            "supersedes_id VARCHAR(36), "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(appetite_profile_id) REFERENCES risk_appetite_profiles(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_risk_acceptance_criterion_version "
            "ON risk_acceptance_criteria(project_id, criterion_key, version)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_risk_acceptance_criteria_profile "
            "ON risk_acceptance_criteria(appetite_profile_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_risk_acceptance_criteria_project_status "
            "ON risk_acceptance_criteria(project_id, status)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS risk_scoring_methodology_versions ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "methodology_id VARCHAR(64) NOT NULL, "
            "version VARCHAR(32) NOT NULL, "
            "title VARCHAR(255) NOT NULL, "
            "description TEXT NOT NULL DEFAULT '', "
            "likelihood_scale_json TEXT NOT NULL DEFAULT '{}', "
            "impact_scale_json TEXT NOT NULL DEFAULT '{}', "
            "thresholds_json TEXT NOT NULL DEFAULT '[]', "
            "calculation_rule TEXT NOT NULL DEFAULT 'likelihood * impact', "
            "algorithm_version VARCHAR(32) NOT NULL DEFAULT '1.0', "
            "scope TEXT NOT NULL DEFAULT '', "
            "status VARCHAR(32) NOT NULL DEFAULT 'DRAFT', "
            "is_active BOOLEAN NOT NULL DEFAULT 0, "
            "author_id VARCHAR(128) NOT NULL, "
            "approver_id VARCHAR(128), "
            "approved_at DATETIME, "
            "effective_from DATETIME, "
            "supersedes_id VARCHAR(36), "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_risk_scoring_methodology_version "
            "ON risk_scoring_methodology_versions(project_id, methodology_id, version)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_risk_scoring_methodology_project_status "
            "ON risk_scoring_methodology_versions(project_id, status)"
        )
    )
    for table, column, definition in (
        ("risks", "appetite_profile_id", "VARCHAR(64)"),
        ("risks", "appetite_profile_version", "VARCHAR(32)"),
        ("risk_acceptance_decisions", "methodology_id", "VARCHAR(64)"),
        ("risk_acceptance_decisions", "methodology_version", "VARCHAR(32)"),
        ("risk_acceptance_decisions", "appetite_profile_id", "VARCHAR(64)"),
        ("risk_acceptance_decisions", "appetite_profile_version", "VARCHAR(32)"),
        ("risk_acceptance_decisions", "acceptance_criterion_id", "VARCHAR(36)"),
        ("risk_acceptance_decisions", "acceptance_criterion_version", "VARCHAR(32)"),
        ("risk_acceptance_decisions", "criterion_status", "VARCHAR(32) NOT NULL DEFAULT 'NOT_AVAILABLE'"),
        ("risk_acceptance_decisions", "criterion_result", "VARCHAR(32) NOT NULL DEFAULT 'NOT_EVALUATED'"),
        ("risk_acceptance_decisions", "criterion_rule", "TEXT NOT NULL DEFAULT ''"),
        ("risk_reassessment_triggers", "old_version", "TEXT NOT NULL DEFAULT ''"),
        ("risk_reassessment_triggers", "new_version", "TEXT NOT NULL DEFAULT ''"),
    ):
        exists = conn.execute(
            text(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name = :table"
            ),
            {"table": table},
        ).first()
        if exists is None:
            continue
        columns = {
            str(row[1])
            for row in conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
        }
        if column not in columns:
            conn.execute(
                text(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            )


def _asset_inventory(conn: Connection) -> None:
    """Version 12: asset inventory domain (TASK 7.6.1).

    Additive only: new tables and indexes, no destructive change to existing
    tables. Existing data is preserved; the migration is idempotent.
    """

    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS information_assets ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "asset_code VARCHAR(64) NOT NULL, "
            "name VARCHAR(255) NOT NULL, "
            "description TEXT NOT NULL DEFAULT '', "
            "category VARCHAR(64) NOT NULL, "
            "asset_type VARCHAR(64) NOT NULL DEFAULT '', "
            "owner_user_id VARCHAR(36), "
            "custodian_user_id VARCHAR(36), "
            "organizational_area VARCHAR(128) NOT NULL DEFAULT '', "
            "registration_source VARCHAR(64) NOT NULL DEFAULT 'MANUAL', "
            "confidentiality VARCHAR(32) NOT NULL DEFAULT '', "
            "integrity VARCHAR(32) NOT NULL DEFAULT '', "
            "availability VARCHAR(32) NOT NULL DEFAULT '', "
            "business_criticality VARCHAR(32) NOT NULL DEFAULT '', "
            "information_classification VARCHAR(32) NOT NULL DEFAULT '', "
            "regulatory_relevance TEXT NOT NULL DEFAULT '', "
            "status VARCHAR(32) NOT NULL DEFAULT 'DRAFT', "
            "archived_at DATETIME, "
            "created_by VARCHAR(128) NOT NULL, "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(owner_user_id) REFERENCES local_users(id) ON DELETE SET NULL, "
            "FOREIGN KEY(custodian_user_id) REFERENCES local_users(id) ON DELETE SET NULL)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_information_assets_project_code "
            "ON information_assets(project_id, asset_code)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_information_assets_project_status "
            "ON information_assets(project_id, status)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_information_assets_project_category "
            "ON information_assets(project_id, category)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_information_assets_project_owner "
            "ON information_assets(project_id, owner_user_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_information_assets_project_criticality "
            "ON information_assets(project_id, business_criticality)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS asset_relationships ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "asset_id VARCHAR(36) NOT NULL, "
            "related_asset_id VARCHAR(36) NOT NULL, "
            "relationship_type VARCHAR(32) NOT NULL, "
            "rationale TEXT NOT NULL DEFAULT '', "
            "created_by VARCHAR(128) NOT NULL, "
            "created_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(asset_id) REFERENCES information_assets(id) ON DELETE CASCADE, "
            "FOREIGN KEY(related_asset_id) REFERENCES information_assets(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_asset_relationships_identity "
            "ON asset_relationships(project_id, asset_id, related_asset_id, relationship_type)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_asset_relationships_asset "
            "ON asset_relationships(asset_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_asset_relationships_related "
            "ON asset_relationships(related_asset_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_asset_relationships_project "
            "ON asset_relationships(project_id)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS asset_risk_links ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "asset_id VARCHAR(36) NOT NULL, "
            "risk_id VARCHAR(36) NOT NULL, "
            "relation_type VARCHAR(32) NOT NULL DEFAULT 'AFFECTS', "
            "rationale TEXT NOT NULL DEFAULT '', "
            "created_by VARCHAR(128) NOT NULL, "
            "created_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(asset_id) REFERENCES information_assets(id) ON DELETE CASCADE, "
            "FOREIGN KEY(risk_id) REFERENCES risks(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_asset_risk_links_identity "
            "ON asset_risk_links(project_id, asset_id, risk_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_asset_risk_links_asset "
            "ON asset_risk_links(asset_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_asset_risk_links_risk "
            "ON asset_risk_links(risk_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_asset_risk_links_project "
            "ON asset_risk_links(project_id)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS asset_control_links ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "asset_id VARCHAR(36) NOT NULL, "
            "control_id VARCHAR(32) NOT NULL, "
            "purpose TEXT NOT NULL DEFAULT '', "
            "provenance VARCHAR(64) NOT NULL DEFAULT 'MANUAL', "
            "created_by VARCHAR(128) NOT NULL, "
            "created_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(asset_id) REFERENCES information_assets(id) ON DELETE CASCADE, "
            "FOREIGN KEY(control_id) REFERENCES iso_controls(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_asset_control_links_identity "
            "ON asset_control_links(project_id, asset_id, control_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_asset_control_links_asset "
            "ON asset_control_links(asset_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_asset_control_links_control "
            "ON asset_control_links(control_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_asset_control_links_project "
            "ON asset_control_links(project_id)"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS asset_evidence_links ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "asset_id VARCHAR(36) NOT NULL, "
            "passage_evidence_id VARCHAR(36) NOT NULL, "
            "purpose TEXT NOT NULL DEFAULT '', "
            "provenance VARCHAR(64) NOT NULL DEFAULT 'MANUAL', "
            "created_by VARCHAR(128) NOT NULL, "
            "created_at DATETIME NOT NULL, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(asset_id) REFERENCES information_assets(id) ON DELETE CASCADE, "
            "FOREIGN KEY(passage_evidence_id) REFERENCES passage_evidence(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_asset_evidence_links_identity "
            "ON asset_evidence_links(project_id, asset_id, passage_evidence_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_asset_evidence_links_asset "
            "ON asset_evidence_links(asset_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_asset_evidence_links_evidence "
            "ON asset_evidence_links(passage_evidence_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_asset_evidence_links_project "
            "ON asset_evidence_links(project_id)"
        )
    )


def _journey_orchestration(conn: Connection) -> None:
    """Version 13: journey orchestration core (TASK 7.6.2.2).

    Additive only: two new tables and their indexes. No destructive change to
    existing tables; existing data is preserved and the migration is idempotent.
    """

    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS assessment_jobs ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "project_id VARCHAR(36) NOT NULL, "
            "document_id VARCHAR(36), "
            "assessment_id VARCHAR(36), "
            "report_id VARCHAR(36), "
            "status VARCHAR(32) NOT NULL DEFAULT 'DRAFT', "
            "current_stage VARCHAR(32) NOT NULL DEFAULT 'J2_UPLOAD', "
            "stage_state TEXT NOT NULL DEFAULT '[]', "
            "state_version INTEGER NOT NULL DEFAULT 1, "
            "revision INTEGER NOT NULL DEFAULT 1, "
            "started_by VARCHAR(128) NOT NULL, "
            "last_error TEXT, "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "completed_at DATETIME, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE, "
            "FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE SET NULL)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_assessment_jobs_project "
            "ON assessment_jobs(project_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_assessment_jobs_project_status "
            "ON assessment_jobs(project_id, status)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_assessment_jobs_updated "
            "ON assessment_jobs(updated_at)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_assessment_jobs_active_document "
            "ON assessment_jobs(project_id, document_id) "
            "WHERE status IN "
            "('READY','RUNNING','WAITING_FOR_USER','PAUSED','RECOVERY_REQUIRED')"
        )
    )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS assessment_job_operations ("
            "id VARCHAR(36) NOT NULL PRIMARY KEY, "
            "journey_id VARCHAR(36) NOT NULL, "
            "project_id VARCHAR(36) NOT NULL, "
            "stage VARCHAR(32) NOT NULL, "
            "operation_type VARCHAR(64) NOT NULL, "
            "operation_key VARCHAR(160) NOT NULL, "
            "status VARCHAR(32) NOT NULL DEFAULT 'PENDING', "
            "result_refs TEXT, "
            "error_code VARCHAR(64), "
            "created_at DATETIME NOT NULL, "
            "updated_at DATETIME NOT NULL, "
            "FOREIGN KEY(journey_id) REFERENCES assessment_jobs(id) ON DELETE CASCADE, "
            "FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE)"
        )
    )
    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_assessment_job_operations_identity "
            "ON assessment_job_operations(journey_id, operation_key)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_assessment_job_operations_project "
            "ON assessment_job_operations(project_id)"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_assessment_job_operations_journey "
            "ON assessment_job_operations(journey_id)"
        )
    )


def _project_uniqueness(conn: Connection) -> None:
    """Add database-level uniqueness on ``projects(name, organization_name)``.

    The application already rejects duplicates, but that check is subject to race
    conditions. This migration adds the authoritative constraint. It is additive and
    idempotent. If pre-existing duplicate rows are found the migration fails loudly
    with an actionable remediation message instead of silently deleting user data.
    """

    if not conn.dialect.has_table(conn, "projects"):
        return

    duplicates = conn.execute(
        text(
            "SELECT name, organization_name, COUNT(*) AS n "
            "FROM projects "
            "GROUP BY name, organization_name "
            "HAVING COUNT(*) > 1 "
            "ORDER BY n DESC, name, organization_name"
        )
    ).fetchall()
    if duplicates:
        sample = ", ".join(
            f"{row.name!r}/{row.organization_name!r} (x{row.n})"
            for row in duplicates[:10]
        )
        more = "" if len(duplicates) <= 10 else f" (+{len(duplicates) - 10} more)"
        raise MigrationError(
            "Cannot add projects(name, organization_name) uniqueness: "
            f"{len(duplicates)} duplicate group(s) exist: {sample}{more}. "
            "Resolve duplicates manually (merge or rename) and re-run the migration."
        )

    conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_projects_name_org "
            "ON projects(name, organization_name)"
        )
    )


def _remove_redundant_project_index(conn: Connection) -> None:
    """Drop the explicit migration index when the table constraint already exists.

    Fresh databases created from current metadata already carry a table-level
    ``UNIQUE (name, organization_name)`` constraint, which SQLite materialises as
    an automatic index. Migration 14 also creates an explicit index, leaving two
    physical indexes for one invariant. This migration removes the explicit index
    only when a unique constraint index on the same columns is present, so legacy
    databases (constraint absent, explicit index present) keep their protection.

    Additive, idempotent and non-destructive: no table is rebuilt and no unrelated
    index is touched.
    """

    if not conn.dialect.has_table(conn, "projects"):
        return

    constraint_index: str | None = None
    explicit_index: str | None = None
    for row in conn.execute(text("PRAGMA index_list(projects)")).fetchall():
        name, unique, origin = row[1], row[2], row[3]
        if unique and origin == "u":
            columns = [
                info[2]
                for info in conn.execute(text(f"PRAGMA index_info({name})")).fetchall()
            ]
            if columns == ["name", "organization_name"]:
                constraint_index = name
        if name == "uq_projects_name_org":
            explicit_index = name

    if constraint_index is not None and explicit_index is not None:
        conn.execute(text("DROP INDEX IF EXISTS uq_projects_name_org"))


def _isms_objectives_and_measurements(conn: Connection) -> None:
    """Version 16: ISMS objectives, metrics, measurement history and traceability."""
    statements = (
        """CREATE TABLE IF NOT EXISTS isms_objectives (
            id VARCHAR(36) NOT NULL PRIMARY KEY,
            project_id VARCHAR(36) NOT NULL,
            objective_code VARCHAR(64) NOT NULL,
            title VARCHAR(255) NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            intended_outcome TEXT NOT NULL DEFAULT '',
            scope TEXT NOT NULL DEFAULT '',
            owner_user_id VARCHAR(36),
            priority VARCHAR(16) NOT NULL DEFAULT 'MEDIUM',
            status VARCHAR(24) NOT NULL DEFAULT 'DRAFT',
            revision_number INTEGER NOT NULL DEFAULT 1,
            start_date DATE,
            due_date DATE,
            approved_by VARCHAR(128),
            approved_at DATETIME,
            closed_at DATETIME,
            created_by VARCHAR(128) NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            CONSTRAINT uq_isms_objectives_project_code UNIQUE (project_id, objective_code),
            CONSTRAINT ck_isms_objectives_priority CHECK (priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
            CONSTRAINT ck_isms_objectives_status CHECK (status IN ('DRAFT', 'ACTIVE', 'ON_HOLD', 'ACHIEVED', 'CANCELLED')),
            CONSTRAINT ck_isms_objectives_revision_positive CHECK (revision_number >= 1),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(owner_user_id) REFERENCES local_users(id) ON DELETE SET NULL
        )""",
        """CREATE TABLE IF NOT EXISTS isms_objective_revisions (
            id VARCHAR(36) NOT NULL PRIMARY KEY,
            project_id VARCHAR(36) NOT NULL,
            objective_id VARCHAR(36) NOT NULL,
            revision_number INTEGER NOT NULL,
            snapshot_json TEXT NOT NULL,
            change_reason TEXT NOT NULL DEFAULT '',
            changed_by VARCHAR(128) NOT NULL,
            created_at DATETIME NOT NULL,
            CONSTRAINT uq_isms_objective_revisions_number UNIQUE (project_id, objective_id, revision_number),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(objective_id) REFERENCES isms_objectives(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS isms_objective_metrics (
            id VARCHAR(36) NOT NULL PRIMARY KEY,
            project_id VARCHAR(36) NOT NULL,
            objective_id VARCHAR(36) NOT NULL,
            metric_code VARCHAR(64) NOT NULL,
            name VARCHAR(255) NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            unit VARCHAR(64) NOT NULL,
            baseline_value FLOAT,
            target_value FLOAT NOT NULL,
            target_operator VARCHAR(16) NOT NULL DEFAULT 'AT_LEAST',
            frequency VARCHAR(24) NOT NULL DEFAULT 'MONTHLY',
            aggregation VARCHAR(16) NOT NULL DEFAULT 'LATEST',
            is_active BOOLEAN NOT NULL DEFAULT 1,
            created_by VARCHAR(128) NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            CONSTRAINT uq_isms_objective_metrics_code UNIQUE (project_id, objective_id, metric_code),
            CONSTRAINT ck_isms_objective_metrics_operator CHECK (target_operator IN ('AT_LEAST', 'AT_MOST', 'EQUALS')),
            CONSTRAINT ck_isms_objective_metrics_frequency CHECK (frequency IN ('WEEKLY', 'MONTHLY', 'QUARTERLY', 'ANNUALLY', 'AD_HOC')),
            CONSTRAINT ck_isms_objective_metrics_aggregation CHECK (aggregation IN ('LATEST', 'AVERAGE', 'SUM', 'MIN', 'MAX')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(objective_id) REFERENCES isms_objectives(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS isms_objective_measurements (
            id VARCHAR(36) NOT NULL PRIMARY KEY,
            project_id VARCHAR(36) NOT NULL,
            objective_id VARCHAR(36) NOT NULL,
            metric_id VARCHAR(36) NOT NULL,
            measured_value FLOAT NOT NULL,
            period_start DATE NOT NULL,
            period_end DATE NOT NULL,
            measured_at DATETIME NOT NULL,
            source VARCHAR(64) NOT NULL DEFAULT 'MANUAL',
            notes TEXT NOT NULL DEFAULT '',
            evidence_document_ids_json TEXT NOT NULL DEFAULT '[]',
            recorded_by VARCHAR(128) NOT NULL,
            verified_by VARCHAR(128),
            verified_at DATETIME,
            created_at DATETIME NOT NULL,
            CONSTRAINT ck_isms_objective_measurements_period CHECK (period_end >= period_start),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(objective_id) REFERENCES isms_objectives(id) ON DELETE CASCADE,
            FOREIGN KEY(metric_id) REFERENCES isms_objective_metrics(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS isms_objective_links (
            id VARCHAR(36) NOT NULL PRIMARY KEY,
            project_id VARCHAR(36) NOT NULL,
            objective_id VARCHAR(36) NOT NULL,
            entity_type VARCHAR(32) NOT NULL,
            entity_id VARCHAR(36) NOT NULL,
            relationship VARCHAR(32) NOT NULL DEFAULT 'SUPPORTS',
            rationale TEXT NOT NULL DEFAULT '',
            created_by VARCHAR(128) NOT NULL,
            created_at DATETIME NOT NULL,
            CONSTRAINT uq_isms_objective_links_identity UNIQUE (project_id, objective_id, entity_type, entity_id),
            CONSTRAINT ck_isms_objective_links_entity_type CHECK (entity_type IN ('ASSET', 'RISK', 'GAP_ASSESSMENT', 'SOA_ITEM', 'DOCUMENT', 'CONTROL')),
            CONSTRAINT ck_isms_objective_links_relationship CHECK (relationship IN ('SUPPORTS', 'MEASURES', 'MITIGATES', 'DEPENDS_ON', 'EVIDENCES')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(objective_id) REFERENCES isms_objectives(id) ON DELETE CASCADE
        )""",
        "CREATE INDEX IF NOT EXISTS ix_isms_objectives_project_status ON isms_objectives(project_id, status)",
        "CREATE INDEX IF NOT EXISTS ix_isms_objectives_project_due ON isms_objectives(project_id, due_date)",
        "CREATE INDEX IF NOT EXISTS ix_isms_objective_revisions_objective ON isms_objective_revisions(project_id, objective_id, revision_number)",
        "CREATE INDEX IF NOT EXISTS ix_isms_objective_metrics_project_objective ON isms_objective_metrics(project_id, objective_id)",
        "CREATE INDEX IF NOT EXISTS ix_isms_objective_measurements_metric_time ON isms_objective_measurements(project_id, metric_id, measured_at)",
        "CREATE INDEX IF NOT EXISTS ix_isms_objective_measurements_objective ON isms_objective_measurements(project_id, objective_id, measured_at)",
        "CREATE INDEX IF NOT EXISTS ix_isms_objective_links_entity ON isms_objective_links(project_id, entity_type, entity_id)",
    )
    for statement in statements:
        conn.execute(text(statement))


def _isms_governance_operations(conn: Connection) -> None:
    """Version 17: internal audits, nonconformity/CAPA and management reviews."""
    statements = (
        """CREATE TABLE IF NOT EXISTS internal_audit_programs (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, program_code VARCHAR(64) NOT NULL,
            title VARCHAR(255) NOT NULL, period_start DATE NOT NULL, period_end DATE NOT NULL,
            frequency VARCHAR(32) NOT NULL DEFAULT 'ANNUAL', risk_based_rationale TEXT NOT NULL,
            coverage_json TEXT NOT NULL DEFAULT '[]', owner_user_id VARCHAR(36), status VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
            revision_number INTEGER NOT NULL DEFAULT 1, created_by VARCHAR(128) NOT NULL, approved_by VARCHAR(128),
            approved_at DATETIME, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
            CONSTRAINT uq_internal_audit_program_code UNIQUE(project_id, program_code),
            CONSTRAINT ck_internal_audit_program_period CHECK(period_end >= period_start),
            CONSTRAINT ck_internal_audit_program_status CHECK(status IN ('DRAFT','APPROVED','CLOSED')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(owner_user_id) REFERENCES local_users(id) ON DELETE SET NULL
        )""",
        """CREATE TABLE IF NOT EXISTS internal_audit_engagements (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, program_id VARCHAR(36) NOT NULL,
            engagement_code VARCHAR(64) NOT NULL, title VARCHAR(255) NOT NULL, audit_objective TEXT NOT NULL,
            scope TEXT NOT NULL, criteria TEXT NOT NULL, method TEXT NOT NULL, scope_refs_json TEXT NOT NULL DEFAULT '[]',
            planned_start DATE NOT NULL, planned_end DATE NOT NULL, actual_start DATE, actual_end DATE,
            lead_auditor_user_id VARCHAR(36), status VARCHAR(24) NOT NULL DEFAULT 'DRAFT', report_version INTEGER NOT NULL DEFAULT 0,
            report_snapshot_json TEXT, completed_at DATETIME, created_by VARCHAR(128) NOT NULL,
            approved_by VARCHAR(128), approved_at DATETIME, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
            CONSTRAINT uq_internal_audit_engagement_code UNIQUE(project_id, program_id, engagement_code),
            CONSTRAINT ck_internal_audit_engagement_period CHECK(planned_end >= planned_start),
            CONSTRAINT ck_internal_audit_engagement_status CHECK(status IN ('DRAFT','APPROVED','IN_PROGRESS','REPORT_DRAFT','COMPLETED','CLOSED','CANCELLED')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(program_id) REFERENCES internal_audit_programs(id) ON DELETE RESTRICT,
            FOREIGN KEY(lead_auditor_user_id) REFERENCES local_users(id) ON DELETE SET NULL
        )""",
        """CREATE TABLE IF NOT EXISTS internal_audit_assignments (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, engagement_id VARCHAR(36) NOT NULL,
            auditor_user_id VARCHAR(36) NOT NULL, assignment_role VARCHAR(16) NOT NULL DEFAULT 'AUDITOR',
            independence_status VARCHAR(24) NOT NULL DEFAULT 'PENDING', conflict_reason TEXT NOT NULL DEFAULT '',
            assessed_by VARCHAR(128) NOT NULL, assessed_at DATETIME NOT NULL,
            CONSTRAINT uq_internal_audit_assignment UNIQUE(project_id, engagement_id, auditor_user_id),
            CONSTRAINT ck_internal_audit_assignment_role CHECK(assignment_role IN ('LEAD','AUDITOR','OBSERVER')),
            CONSTRAINT ck_internal_audit_assignment_independence CHECK(independence_status IN ('PENDING','CLEARED','CONFLICT','EXCEPTION_APPROVED')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(engagement_id) REFERENCES internal_audit_engagements(id) ON DELETE CASCADE,
            FOREIGN KEY(auditor_user_id) REFERENCES local_users(id) ON DELETE RESTRICT
        )""",
        """CREATE TABLE IF NOT EXISTS internal_audit_criterion_results (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, engagement_id VARCHAR(36) NOT NULL,
            criterion_code VARCHAR(64) NOT NULL, criterion_title VARCHAR(255) NOT NULL, result VARCHAR(24) NOT NULL,
            rationale TEXT NOT NULL, evidence_refs_json TEXT NOT NULL DEFAULT '[]', recorded_by VARCHAR(128) NOT NULL,
            reviewed_by VARCHAR(128), reviewed_at DATETIME, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
            CONSTRAINT uq_internal_audit_criterion_result UNIQUE(project_id, engagement_id, criterion_code),
            CONSTRAINT ck_internal_audit_criterion_result CHECK(result IN ('PASS','FAIL','PARTIAL','NOT_APPLICABLE')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(engagement_id) REFERENCES internal_audit_engagements(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS isms_nonconformities (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, nonconformity_code VARCHAR(64) NOT NULL,
            source_type VARCHAR(32) NOT NULL, source_id VARCHAR(36), requirement_reference TEXT NOT NULL,
            description TEXT NOT NULL, objective_evidence TEXT NOT NULL, impact TEXT NOT NULL DEFAULT '',
            severity VARCHAR(16) NOT NULL DEFAULT 'MEDIUM', detected_at DATETIME NOT NULL, owner_user_id VARCHAR(36),
            correction TEXT NOT NULL DEFAULT '', containment TEXT NOT NULL DEFAULT '', cause_analysis TEXT NOT NULL DEFAULT '',
            status VARCHAR(32) NOT NULL DEFAULT 'OPEN', closure_rationale TEXT NOT NULL DEFAULT '', closed_by VARCHAR(128),
            closed_at DATETIME, created_by VARCHAR(128) NOT NULL, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
            CONSTRAINT uq_isms_nonconformity_code UNIQUE(project_id, nonconformity_code),
            CONSTRAINT uq_isms_nonconformity_source UNIQUE(project_id, source_type, source_id),
            CONSTRAINT ck_isms_nonconformity_source_type CHECK(source_type IN ('MANUAL','INTERNAL_AUDIT_FINDING','EXISTING_FINDING','ASSESSMENT_SNAPSHOT','CONTROL_EFFECTIVENESS_REVIEW')),
            CONSTRAINT ck_isms_nonconformity_status CHECK(status IN ('OPEN','CONTAINED','CAUSE_ANALYSIS','ACTION_PLANNED','IMPLEMENTING','EFFECTIVENESS_REVIEW','CLOSED','CANCELLED')),
            CONSTRAINT ck_isms_nonconformity_severity CHECK(severity IN ('LOW','MEDIUM','HIGH','CRITICAL')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(owner_user_id) REFERENCES local_users(id) ON DELETE SET NULL
        )""",
        """CREATE TABLE IF NOT EXISTS internal_audit_findings (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, engagement_id VARCHAR(36) NOT NULL,
            finding_code VARCHAR(64) NOT NULL, finding_type VARCHAR(32) NOT NULL, severity VARCHAR(16) NOT NULL DEFAULT 'MEDIUM',
            criterion_code VARCHAR(64) NOT NULL DEFAULT '', requirement_reference TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL, objective_evidence TEXT NOT NULL, status VARCHAR(24) NOT NULL DEFAULT 'OPEN',
            disposition TEXT NOT NULL DEFAULT '', nonconformity_id VARCHAR(36), created_by VARCHAR(128) NOT NULL,
            created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
            CONSTRAINT uq_internal_audit_finding_code UNIQUE(project_id, engagement_id, finding_code),
            CONSTRAINT ck_internal_audit_finding_type CHECK(finding_type IN ('NONCONFORMITY','OBSERVATION','IMPROVEMENT_OPPORTUNITY')),
            CONSTRAINT ck_internal_audit_finding_severity CHECK(severity IN ('LOW','MEDIUM','HIGH','CRITICAL')),
            CONSTRAINT ck_internal_audit_finding_status CHECK(status IN ('OPEN','DISPOSITIONED','LINKED_TO_NC','CLOSED')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(engagement_id) REFERENCES internal_audit_engagements(id) ON DELETE CASCADE,
            FOREIGN KEY(nonconformity_id) REFERENCES isms_nonconformities(id) ON DELETE SET NULL
        )""",
        """CREATE TABLE IF NOT EXISTS isms_corrective_actions (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, nonconformity_id VARCHAR(36) NOT NULL,
            action_code VARCHAR(64) NOT NULL, description TEXT NOT NULL, owner_user_id VARCHAR(36), due_date DATE NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'OPEN', implementation_notes TEXT NOT NULL DEFAULT '',
            implemented_by VARCHAR(128), implemented_at DATETIME, verification_notes TEXT NOT NULL DEFAULT '',
            verified_by VARCHAR(128), verified_at DATETIME, effectiveness_passed BOOLEAN, created_by VARCHAR(128) NOT NULL,
            created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
            CONSTRAINT uq_isms_corrective_action_code UNIQUE(project_id, nonconformity_id, action_code),
            CONSTRAINT ck_isms_corrective_action_status CHECK(status IN ('OPEN','IN_PROGRESS','IMPLEMENTED','EFFECTIVE','INEFFECTIVE','CANCELLED')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(nonconformity_id) REFERENCES isms_nonconformities(id) ON DELETE RESTRICT,
            FOREIGN KEY(owner_user_id) REFERENCES local_users(id) ON DELETE SET NULL
        )""",
        """CREATE TABLE IF NOT EXISTS isms_management_reviews (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, review_code VARCHAR(64) NOT NULL,
            version_number INTEGER NOT NULL DEFAULT 1, period_start DATE NOT NULL, period_end DATE NOT NULL,
            scope TEXT NOT NULL, chair_user_id VARCHAR(36), status VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
            meeting_date DATETIME, attendees_json TEXT NOT NULL DEFAULT '[]', minutes TEXT NOT NULL DEFAULT '',
            approved_by VARCHAR(128), approved_at DATETIME, completeness_acknowledged_by VARCHAR(128),
            completeness_acknowledged_at DATETIME, supersedes_review_id VARCHAR(36),
            created_by VARCHAR(128) NOT NULL, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
            CONSTRAINT uq_isms_management_review_version UNIQUE(project_id, review_code, version_number),
            CONSTRAINT ck_isms_management_review_period CHECK(period_end >= period_start),
            CONSTRAINT ck_isms_management_review_status CHECK(status IN ('DRAFT','PREPARED','HELD','APPROVED','SUPERSEDED')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(chair_user_id) REFERENCES local_users(id) ON DELETE SET NULL,
            FOREIGN KEY(supersedes_review_id) REFERENCES isms_management_reviews(id) ON DELETE SET NULL
        )""",
        """CREATE TABLE IF NOT EXISTS isms_management_review_snapshots (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, review_id VARCHAR(36) NOT NULL,
            snapshot_version INTEGER NOT NULL, schema_version INTEGER NOT NULL DEFAULT 1, captured_at DATETIME NOT NULL,
            source_fingerprint VARCHAR(64) NOT NULL, payload_json TEXT NOT NULL, completeness_status VARCHAR(16) NOT NULL,
            missing_inputs_json TEXT NOT NULL DEFAULT '[]', created_by VARCHAR(128) NOT NULL,
            CONSTRAINT uq_isms_management_review_snapshot_version UNIQUE(project_id, review_id, snapshot_version),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(review_id) REFERENCES isms_management_reviews(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS isms_management_review_decisions (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, review_id VARCHAR(36) NOT NULL,
            category VARCHAR(24) NOT NULL, description TEXT NOT NULL, rationale TEXT NOT NULL DEFAULT '',
            owner_user_id VARCHAR(36), due_date DATE, status VARCHAR(16) NOT NULL DEFAULT 'OPEN',
            completed_by VARCHAR(128), completed_at DATETIME, created_by VARCHAR(128) NOT NULL,
            created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
            CONSTRAINT ck_isms_management_review_decision_category CHECK(category IN ('SUITABILITY','ADEQUACY','EFFECTIVENESS','CHANGE','RESOURCE','IMPROVEMENT','RISK','OTHER')),
            CONSTRAINT ck_isms_management_review_decision_status CHECK(status IN ('OPEN','IN_PROGRESS','COMPLETED','CANCELLED')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(review_id) REFERENCES isms_management_reviews(id) ON DELETE RESTRICT,
            FOREIGN KEY(owner_user_id) REFERENCES local_users(id) ON DELETE SET NULL
        )""",
        """CREATE TABLE IF NOT EXISTS internal_audit_program_coverage_links (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, program_id VARCHAR(36) NOT NULL,
            entity_type VARCHAR(32) NOT NULL, entity_id VARCHAR(36) NOT NULL, rationale TEXT NOT NULL DEFAULT '',
            created_by VARCHAR(128) NOT NULL, created_at DATETIME NOT NULL,
            CONSTRAINT uq_internal_audit_program_coverage UNIQUE(project_id, program_id, entity_type, entity_id),
            CONSTRAINT ck_internal_audit_program_coverage_type CHECK(entity_type IN ('OBJECTIVE','RISK','ASSET','CONTROL_IMPLEMENTATION','SOA_ITEM')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(program_id) REFERENCES internal_audit_programs(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS internal_audit_engagement_scope_links (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, engagement_id VARCHAR(36) NOT NULL,
            entity_type VARCHAR(32) NOT NULL, entity_id VARCHAR(36) NOT NULL, rationale TEXT NOT NULL DEFAULT '',
            created_by VARCHAR(128) NOT NULL, created_at DATETIME NOT NULL,
            CONSTRAINT uq_internal_audit_engagement_scope UNIQUE(project_id, engagement_id, entity_type, entity_id),
            CONSTRAINT ck_internal_audit_engagement_scope_type CHECK(entity_type IN ('OBJECTIVE','RISK','ASSET','CONTROL_IMPLEMENTATION','SOA_ITEM')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(engagement_id) REFERENCES internal_audit_engagements(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS isms_management_review_decision_links (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, decision_id VARCHAR(36) NOT NULL,
            entity_type VARCHAR(32) NOT NULL, entity_id VARCHAR(36) NOT NULL, relationship VARCHAR(24) NOT NULL DEFAULT 'ADDRESSES',
            rationale TEXT NOT NULL DEFAULT '', created_by VARCHAR(128) NOT NULL, created_at DATETIME NOT NULL,
            CONSTRAINT uq_isms_management_review_decision_link UNIQUE(project_id, decision_id, entity_type, entity_id),
            CONSTRAINT ck_isms_management_review_decision_link_type CHECK(entity_type IN ('OBJECTIVE','RISK','AUDIT_ENGAGEMENT','NONCONFORMITY','CORRECTIVE_ACTION')),
            CONSTRAINT ck_isms_management_review_decision_link_relationship CHECK(relationship IN ('ADDRESSES','TRACKS','REQUIRES')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
            FOREIGN KEY(decision_id) REFERENCES isms_management_review_decisions(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS isms_governance_evidence_links (
            id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) NOT NULL, entity_type VARCHAR(24) NOT NULL,
            entity_id VARCHAR(36) NOT NULL, source_type VARCHAR(32) NOT NULL, source_id VARCHAR(36) NOT NULL,
            purpose TEXT NOT NULL DEFAULT '', created_by VARCHAR(128) NOT NULL, created_at DATETIME NOT NULL,
            CONSTRAINT uq_isms_governance_evidence_link UNIQUE(project_id, entity_type, entity_id, source_type, source_id),
            CONSTRAINT ck_isms_governance_evidence_entity_type CHECK(entity_type IN ('AUDIT_CRITERION','AUDIT_FINDING','NONCONFORMITY','CORRECTIVE_ACTION')),
            CONSTRAINT ck_isms_governance_evidence_source_type CHECK(source_type IN ('DOCUMENT','PASSAGE_EVIDENCE','ASSESSMENT_SNAPSHOT','CONTROL_EVIDENCE')),
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
        )""",
        "CREATE INDEX IF NOT EXISTS ix_internal_audit_program_project_status ON internal_audit_programs(project_id,status)",
        "CREATE INDEX IF NOT EXISTS ix_internal_audit_engagement_project_status ON internal_audit_engagements(project_id,status)",
        "CREATE INDEX IF NOT EXISTS ix_internal_audit_engagement_program ON internal_audit_engagements(project_id,program_id)",
        "CREATE INDEX IF NOT EXISTS ix_internal_audit_assignment_engagement ON internal_audit_assignments(project_id,engagement_id)",
        "CREATE INDEX IF NOT EXISTS ix_internal_audit_criterion_engagement ON internal_audit_criterion_results(project_id,engagement_id)",
        "CREATE INDEX IF NOT EXISTS ix_internal_audit_finding_project_status ON internal_audit_findings(project_id,status)",
        "CREATE INDEX IF NOT EXISTS ix_isms_nonconformity_project_status ON isms_nonconformities(project_id,status)",
        "CREATE INDEX IF NOT EXISTS ix_isms_corrective_action_project_status ON isms_corrective_actions(project_id,status)",
        "CREATE INDEX IF NOT EXISTS ix_isms_corrective_action_due ON isms_corrective_actions(project_id,due_date)",
        "CREATE INDEX IF NOT EXISTS ix_isms_management_review_project_status ON isms_management_reviews(project_id,status)",
        "CREATE INDEX IF NOT EXISTS ix_isms_management_review_snapshot_review ON isms_management_review_snapshots(project_id,review_id,snapshot_version)",
        "CREATE INDEX IF NOT EXISTS ix_isms_management_review_decision_project_status ON isms_management_review_decisions(project_id,status)",
        "CREATE INDEX IF NOT EXISTS ix_isms_management_review_decision_due ON isms_management_review_decisions(project_id,due_date)",
        "CREATE INDEX IF NOT EXISTS ix_internal_audit_program_coverage_entity ON internal_audit_program_coverage_links(project_id,entity_type,entity_id)",
        "CREATE INDEX IF NOT EXISTS ix_internal_audit_engagement_scope_entity ON internal_audit_engagement_scope_links(project_id,entity_type,entity_id)",
        "CREATE INDEX IF NOT EXISTS ix_isms_management_review_decision_link_entity ON isms_management_review_decision_links(project_id,entity_type,entity_id)",
        "CREATE INDEX IF NOT EXISTS ix_isms_governance_evidence_entity ON isms_governance_evidence_links(project_id,entity_type,entity_id)",
    )
    for statement in statements:
        conn.execute(text(statement))

MIGRATIONS: tuple[Migration, ...] = (
    Migration(version=1, name="baseline", func=_baseline),
    Migration(version=2, name="document_intelligence", func=_document_intelligence),
    Migration(version=3, name="passage_evidence", func=_passage_evidence),
    Migration(version=4, name="assessment_snapshots", func=_assessment_snapshots),
    Migration(
        version=5,
        name="assessment_preliminary_status",
        func=_assessment_preliminary_status,
    ),
    Migration(
        version=6,
        name="criterion_provenance",
        func=_criterion_provenance,
    ),
    Migration(
        version=7,
        name="soa_lifecycle",
        func=_soa_lifecycle,
    ),
    Migration(
        version=8,
        name="control_implementation",
        func=_control_implementation,
    ),
    Migration(
        version=9,
        name="risk_treatment_effectiveness",
        func=_risk_treatment_effectiveness,
    ),
    Migration(
        version=10,
        name="risk_review_workflow",
        func=_risk_review_workflow,
    ),
    Migration(
        version=11,
        name="risk_governance",
        func=_risk_governance,
    ),
    Migration(
        version=12,
        name="asset_inventory",
        func=_asset_inventory,
    ),
    Migration(
        version=13,
        name="journey_orchestration",
        func=_journey_orchestration,
    ),
    Migration(
        version=14,
        name="project_uniqueness",
        func=_project_uniqueness,
    ),
    Migration(
        version=15,
        name="project_index_dedup",
        func=_remove_redundant_project_index,
    ),
    Migration(version=16, name="isms_objectives_and_measurements", func=_isms_objectives_and_measurements),
    Migration(version=17, name="isms_governance_operations", func=_isms_governance_operations),

)


def _checksum(migration: Migration) -> str:
    payload = f"{migration.version}:{migration.name}".encode()
    return hashlib.sha256(payload).hexdigest()


def ensure_migrations_table(engine: Engine) -> None:
    """Create the bookkeeping table if it does not exist (idempotent)."""

    with engine.begin() as conn:
        conn.execute(
            text(
                f"CREATE TABLE IF NOT EXISTS {_MIGRATIONS_TABLE} ("
                "version INTEGER PRIMARY KEY, "
                "name TEXT NOT NULL, "
                "applied_at TEXT NOT NULL, "
                "checksum TEXT NOT NULL)"
            )
        )


def get_applied_migrations(engine: Engine) -> dict[int, str]:
    """Return ``{version: applied_at}`` for all recorded migrations."""

    ensure_migrations_table(engine)
    with engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT version, applied_at FROM {_MIGRATIONS_TABLE}")
        ).fetchall()
    return {int(row[0]): str(row[1]) for row in rows}


def get_schema_version(engine: Engine) -> int:
    """Return the highest applied migration version (0 when none)."""

    applied = get_applied_migrations(engine)
    return max(applied) if applied else 0


def pending_migrations(
    engine: Engine, *, target: int | None = None
) -> tuple[Migration, ...]:
    """Return migrations not yet applied, in ascending version order."""

    target = SCHEMA_VERSION if target is None else target
    applied = set(get_applied_migrations(engine))
    return tuple(
        sorted(
            (m for m in MIGRATIONS if m.version not in applied and m.version <= target),
            key=lambda m: m.version,
        )
    )


def verify_integrity(engine: Engine) -> dict[str, Any]:
    """Run read-only SQLite integrity checks.

    Returns a dict with ``integrity_check``, ``foreign_key_check`` and ``ok``.
    Non-SQLite engines are reported as skipped (not failed).
    """

    result: dict[str, Any] = {
        "dialect": engine.dialect.name,
        "integrity_check": [],
        "foreign_key_check": [],
        "ok": True,
    }
    if engine.dialect.name != "sqlite":
        result["integrity_check"] = ["skipped_non_sqlite"]
        result["foreign_key_check"] = ["skipped_non_sqlite"]
        return result
    with engine.connect() as conn:
        result["integrity_check"] = [
            str(row[0]) for row in conn.execute(text("PRAGMA integrity_check")).fetchall()
        ]
        result["foreign_key_check"] = [
            str(tuple(row)) for row in conn.execute(text("PRAGMA foreign_key_check")).fetchall()
        ]
    result["ok"] = result["integrity_check"] in (["ok"], []) and not result["foreign_key_check"]
    return result


def _sorted_migrations(migrations: Sequence[Migration]) -> tuple[Migration, ...]:
    ordered = tuple(sorted(migrations, key=lambda m: m.version))
    versions = [m.version for m in ordered]
    if len(versions) != len(set(versions)):
        raise MigrationError("Duplicate migration versions are not allowed.")
    return ordered


def apply_migrations(
    engine: Engine,
    *,
    target: int | None = None,
    migrations: Sequence[Migration] | None = None,
    dry_run: bool = False,
) -> MigrationResult:
    """Apply all pending migrations up to ``target`` (default ``SCHEMA_VERSION``).

    The operation is idempotent: already-applied versions are skipped. Each
    migration and its bookkeeping row share one transaction. A failure rolls the
    step back and raises :class:`MigrationError` with the explicit result.
    """

    target = SCHEMA_VERSION if target is None else target
    ordered = _sorted_migrations(MIGRATIONS if migrations is None else migrations)

    ensure_migrations_table(engine)
    applied_map = get_applied_migrations(engine)
    current = max(applied_map) if applied_map else 0

    if current > target:
        raise IncompatibleSchemaError(
            f"Database schema version {current} is newer than the supported "
            f"version {target}. Downgrade is not supported; restore a matching "
            "Backup Set or upgrade the application."
        )

    pending = tuple(m for m in ordered if m.version not in applied_map and m.version <= target)
    skipped = tuple(m.version for m in ordered if m.version in applied_map)

    if dry_run or not pending:
        return MigrationResult(
            from_version=current,
            to_version=current,
            applied=(),
            skipped=skipped,
            pending=tuple(m.version for m in pending),
            dry_run=dry_run,
            integrity=verify_integrity(engine),
        )

    applied: list[int] = []
    now = datetime.now(UTC).isoformat()
    for migration in pending:
        try:
            with engine.begin() as conn:
                migration.func(conn)
                conn.execute(
                    text(
                        f"INSERT INTO {_MIGRATIONS_TABLE} "
                        "(version, name, applied_at, checksum) "
                        "VALUES (:version, :name, :applied_at, :checksum)"
                    ),
                    {
                        "version": migration.version,
                        "name": migration.name,
                        "applied_at": now,
                        "checksum": _checksum(migration),
                    },
                )
        except Exception as exc:
            logger.error(
                "Migration %s (%s) failed: %s",
                migration.version,
                migration.name,
                type(exc).__name__,
            )
            raise MigrationError(
                f"Migration {migration.version} ({migration.name}) failed: "
                f"{type(exc).__name__}. The database was not partially changed."
            ) from exc
        applied.append(migration.version)
        logger.info("Applied migration %s (%s)", migration.version, migration.name)

    return MigrationResult(
        from_version=current,
        to_version=max([current, *applied]) if applied else current,
        applied=tuple(applied),
        skipped=skipped,
        pending=(),
        dry_run=False,
        integrity=verify_integrity(engine),
    )