"""Read-only Data Integrity inventory and verification (Milestone 6.4.4).

This module implements the *read-only* half of Milestone 6.4.4:

* inventory the real links between the relational database and the file system;
* verify existence, size, SHA-256 and path safety of stored artifacts;
* detect broken references, orphan files, duplicates and inconsistent state.

It never mutates the database or the file system, never deletes or moves files
and never repairs anything. Controlled lifecycle actions live in
``data_lifecycle_service`` and are exposed to the UI through
``data_integrity_app_service``.

Security notes:

* Callers must pass a trusted ``UserContext``; the service revalidates it and
  requires ``Permission.ADMIN_CONFIG`` (administrator only).
* Diagnostic messages never contain document content, secrets or absolute
  server paths. File references are reported relative to their storage root.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path

from sqlalchemy.orm import Session

from iso_assistant.constants import Permission
from iso_assistant.domain_config import UserContext, require_admin_permission
from iso_assistant.services.backup_set_service import (
    _is_temp_name,
    _lstat_regular_file,
    _path_is_symlink_or_reparse,
    _sha256_file,
)

# Categories are stable identifiers used by the dashboard and the report.
CATEGORY_DOCUMENT = "document"
CATEGORY_EXPORT = "assessment_report_export"
CATEGORY_FILE = "filesystem"


class IntegrityIssueCode(str, Enum):
    """Stable problem codes required by the specification."""

    MISSING_FILE = "MISSING_FILE"
    ORPHAN_FILE = "ORPHAN_FILE"
    HASH_MISMATCH = "HASH_MISMATCH"
    SIZE_MISMATCH = "SIZE_MISMATCH"
    BROKEN_REFERENCE = "BROKEN_REFERENCE"
    INVALID_PATH = "INVALID_PATH"
    DUPLICATE_REFERENCE = "DUPLICATE_REFERENCE"
    INCONSISTENT_STATE = "INCONSISTENT_STATE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class IntegrityIssue:
    """A single, safe-to-display integrity finding."""

    code: IntegrityIssueCode
    category: str
    entity_type: str
    entity_id: str
    project_id: str | None
    path: str | None
    detail: str


@dataclass(frozen=True)
class IntegrityInventory:
    """Structured, immutable result of one inventory run."""

    run_id: str
    checked_at: str
    project_id: str | None
    issues: tuple[IntegrityIssue, ...]
    files_scanned: int
    references_checked: int
    counts: dict[str, int] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _safe_relative(root: Path, path: Path) -> str | None:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return None


def _walk_regular_files(root: Path) -> list[tuple[str, Path]]:
    """Return ``(relative_posix, path)`` for regular, non-symlink files."""

    results: list[tuple[str, Path]] = []
    stack = [root]
    while stack:
        directory = stack.pop()
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            if _is_temp_name(entry.name):
                                continue
                            results.append(
                                (Path(entry.path).relative_to(root).as_posix(), Path(entry.path))
                            )
                    except OSError:
                        continue
        except OSError:
            continue
    return results


class DataIntegrityService:
    """Read-only inventory of database/file-system consistency."""

    def __init__(self, upload_dir: Path, export_dir: Path) -> None:
        self.upload_dir = Path(os.path.abspath(upload_dir.expanduser())).resolve(strict=False)
        self.export_dir = Path(os.path.abspath(export_dir.expanduser())).resolve(strict=False)

    # -- public API ---------------------------------------------------------

    def inventory(
        self,
        db: Session,
        user_context: UserContext | None,
        project_id: str | None = None,
    ) -> IntegrityInventory:
        """Run a read-only integrity inventory.

        The operation is scoped to ``project_id`` when supplied. A system-wide
        inventory (``project_id is None``) requires an administrator and is
        explicitly marked as such in the result.
        """

        context = require_admin_permission(user_context, Permission.ADMIN_CONFIG, db=db)
        if project_id is not None:
            context.require_project_access(project_id)

        run_id = uuid.uuid4().hex
        issues: list[IntegrityIssue] = []
        warnings: list[str] = []
        files_scanned = 0
        references_checked = 0

        referenced_paths: set[str] = set()
        duplicate_paths: dict[str, list[tuple[str, str]]] = {}

        # 1. Documents and their original files.
        document_rows = self._query_documents(db, project_id)
        for row in document_rows:
            references_checked += 1
            self._verify_file_reference(
                issues=issues,
                category=CATEGORY_DOCUMENT,
                entity_type="Document",
                entity_id=str(row.id),
                project_id=row.project_id,
                raw_path=row.stored_path,
                root=self.upload_dir,
                expected_hash=row.file_hash,
                expected_size=row.file_size_bytes,
                referenced_paths=referenced_paths,
                duplicate_paths=duplicate_paths,
            )

        # 2. Assessment report exports and their artifacts.
        export_rows = self._query_exports(db, project_id)
        for row in export_rows:
            references_checked += 1
            self._verify_file_reference(
                issues=issues,
                category=CATEGORY_EXPORT,
                entity_type="AssessmentReportExport",
                entity_id=str(row.id),
                project_id=row.project_id,
                raw_path=row.storage_path,
                root=self.export_dir,
                expected_hash=row.sha256,
                expected_size=row.size_bytes,
                referenced_paths=referenced_paths,
                duplicate_paths=duplicate_paths,
            )
            # An export must point at an existing report version.
            if not self._report_exists(db, str(row.report_id)):
                issues.append(
                    IntegrityIssue(
                        code=IntegrityIssueCode.BROKEN_REFERENCE,
                        category=CATEGORY_EXPORT,
                        entity_type="AssessmentReportExport",
                        entity_id=str(row.id),
                        project_id=row.project_id,
                        path=None,
                        detail="Export references a missing assessment report.",
                    )
                )

        # 3. Evidence / finding / analysis references to documents.
        references_checked += self._verify_document_references(db, project_id, issues)

        # 4. Orphan files (present on disk, not referenced by any row).
        files_scanned = self._scan_orphans(issues, referenced_paths, project_id)

        # 5. Duplicate references to the same physical file.
        for relative, owners in duplicate_paths.items():
            if len(owners) > 1:
                issues.append(
                    IntegrityIssue(
                        code=IntegrityIssueCode.DUPLICATE_REFERENCE,
                        category=CATEGORY_FILE,
                        entity_type="File",
                        entity_id=relative,
                        project_id=None,
                        path=relative,
                        detail="Multiple records reference the same stored file.",
                    )
                )

        if project_id is None:
            warnings.append("system_wide_inventory")
        if not self.upload_dir.is_dir():
            warnings.append("upload_root_missing")
        if not self.export_dir.is_dir():
            warnings.append("export_root_missing")

        counts: dict[str, int] = {}
        for issue in issues:
            counts[issue.code.value] = counts.get(issue.code.value, 0) + 1

        issues.sort(key=lambda item: (item.code.value, item.category, item.entity_id))
        return IntegrityInventory(
            run_id=run_id,
            checked_at=_now(),
            project_id=project_id,
            issues=tuple(issues),
            files_scanned=files_scanned,
            references_checked=references_checked,
            counts=counts,
            warnings=tuple(warnings),
        )

    # -- query helpers ------------------------------------------------------

    @staticmethod
    def _query_documents(db: Session, project_id: str | None):
        from iso_assistant.db.models import Document

        query = db.query(Document)
        if project_id is not None:
            query = query.filter(Document.project_id == project_id)
        return query.all()

    @staticmethod
    def _query_exports(db: Session, project_id: str | None):
        from iso_assistant.db.models import AssessmentReportExport

        query = db.query(AssessmentReportExport)
        if project_id is not None:
            query = query.filter(AssessmentReportExport.project_id == project_id)
        return query.all()

    @staticmethod
    def _report_exists(db: Session, report_id: str) -> bool:
        from iso_assistant.db.models import AssessmentReport

        return (
            db.query(AssessmentReport.id)
            .filter(AssessmentReport.id == report_id)
            .first()
            is not None
        )

    # -- verification helpers ----------------------------------------------

    def _verify_file_reference(
        self,
        *,
        issues: list[IntegrityIssue],
        category: str,
        entity_type: str,
        entity_id: str,
        project_id: str | None,
        raw_path: str | None,
        root: Path,
        expected_hash: str | None,
        expected_size: int | None,
        referenced_paths: set[str],
        duplicate_paths: dict[str, list[tuple[str, str]]],
    ) -> None:
        if raw_path is None or not str(raw_path).strip():
            issues.append(
                IntegrityIssue(
                    code=IntegrityIssueCode.BROKEN_REFERENCE,
                    category=category,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    project_id=project_id,
                    path=None,
                    detail="Record has no stored file reference.",
                )
            )
            return

        resolved, relative, problem = self._resolve_under_root(root, str(raw_path))
        if problem is not None:
            issues.append(
                IntegrityIssue(
                    code=problem,
                    category=category,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    project_id=project_id,
                    path=None,
                    detail="Stored path is unsafe or escapes the storage root.",
                )
            )
            return

        assert resolved is not None and relative is not None
        referenced_paths.add(relative)
        duplicate_paths.setdefault(relative, []).append((entity_type, entity_id))

        if not _lstat_regular_file(resolved):
            issues.append(
                IntegrityIssue(
                    code=IntegrityIssueCode.MISSING_FILE,
                    category=category,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    project_id=project_id,
                    path=relative,
                    detail="Referenced file does not exist or is not a regular file.",
                )
            )
            return

        try:
            actual_size = resolved.stat().st_size
        except OSError:
            issues.append(
                IntegrityIssue(
                    code=IntegrityIssueCode.UNKNOWN,
                    category=category,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    project_id=project_id,
                    path=relative,
                    detail="Referenced file could not be inspected.",
                )
            )
            return

        if expected_size is not None and actual_size != expected_size:
            issues.append(
                IntegrityIssue(
                    code=IntegrityIssueCode.SIZE_MISMATCH,
                    category=category,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    project_id=project_id,
                    path=relative,
                    detail="File size differs from the stored metadata.",
                )
            )

        if expected_hash:
            try:
                actual_hash = _sha256_file(resolved)
            except Exception:  # noqa: BLE001 - unsafe/unreadable file
                issues.append(
                    IntegrityIssue(
                        code=IntegrityIssueCode.UNKNOWN,
                        category=category,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        project_id=project_id,
                        path=relative,
                        detail="File could not be hashed safely.",
                    )
                )
                return
            if actual_hash.lower() != str(expected_hash).lower():
                issues.append(
                    IntegrityIssue(
                        code=IntegrityIssueCode.HASH_MISMATCH,
                        category=category,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        project_id=project_id,
                        path=relative,
                        detail="SHA-256 differs from the stored checksum.",
                    )
                )

    def _resolve_under_root(
        self, root: Path, raw: str
    ) -> tuple[Path | None, str | None, IntegrityIssueCode | None]:
        """Resolve ``raw`` inside ``root`` without following unsafe links."""

        if _path_is_symlink_or_reparse(root):
            return None, None, IntegrityIssueCode.INVALID_PATH
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            candidate = root / candidate
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError):
            return None, None, IntegrityIssueCode.INVALID_PATH
        if candidate != resolved or not resolved.is_relative_to(root):
            return None, None, IntegrityIssueCode.INVALID_PATH
        relative = _safe_relative(root, resolved)
        if relative is None or not relative:
            return None, None, IntegrityIssueCode.INVALID_PATH
        if _path_is_symlink_or_reparse(resolved):
            return None, None, IntegrityIssueCode.INVALID_PATH
        return resolved, relative, None

    def _verify_document_references(
        self, db: Session, project_id: str | None, issues: list[IntegrityIssue]
    ) -> int:
        """Verify that rows referencing documents point at existing documents."""

        from iso_assistant.db.models import (
            AssessmentReport,
            ControlEvidenceLink,
            Evidence,
            EvidenceSourceLocation,
            Finding,
            SemanticAnalysisRun,
        )

        checked = 0
        document_ids = self._document_ids(db, project_id)

        def add(entity_type: str, entity_id: object, ref_project: object, document_id: object) -> None:
            nonlocal checked
            checked += 1
            if document_id is None:
                return
            if str(document_id) not in document_ids:
                issues.append(
                    IntegrityIssue(
                        code=IntegrityIssueCode.BROKEN_REFERENCE,
                        category=CATEGORY_DOCUMENT,
                        entity_type=entity_type,
                        entity_id=str(entity_id),
                        project_id=str(ref_project) if ref_project else None,
                        path=None,
                        detail="Record references a missing document.",
                    )
                )

        evidence_query = db.query(Evidence)
        location_query = db.query(EvidenceSourceLocation)
        finding_query = db.query(Finding)
        link_query = db.query(ControlEvidenceLink)
        analysis_query = db.query(SemanticAnalysisRun)
        report_query = db.query(AssessmentReport)
        if project_id is not None:
            evidence_query = evidence_query.filter(Evidence.project_id == project_id)
            location_query = location_query.join(Evidence, Evidence.id == EvidenceSourceLocation.evidence_id).filter(
                Evidence.project_id == project_id
            )
            finding_query = finding_query.filter(Finding.project_id == project_id)
            link_query = link_query.filter(ControlEvidenceLink.project_id == project_id)
            analysis_query = analysis_query.filter(SemanticAnalysisRun.project_id == project_id)
            report_query = report_query.filter(AssessmentReport.project_id == project_id)

        for row in evidence_query.all():
            add("Evidence", row.id, row.project_id, row.document_id)
        for row in location_query.all():
            add("EvidenceSourceLocation", row.id, None, row.document_id)
        for row in finding_query.all():
            add("Finding", row.id, row.project_id, row.document_id)
        for row in link_query.all():
            # ``evidence_id`` is a FK to documents.id (historical naming).
            add("ControlEvidenceLink", row.id, row.project_id, row.evidence_id)
        for row in analysis_query.all():
            add("SemanticAnalysisRun", row.analysis_id, row.project_id, row.document_id)

        for row in report_query.all():
            for document_id in self._json_id_list(str(row.document_ids_json)):
                add("AssessmentReport", row.id, row.project_id, document_id)
        return checked

    @staticmethod
    def _document_ids(db: Session, project_id: str | None) -> set[str]:
        from typing import Any

        from iso_assistant.db.models import Document

        query: Any = db.query(Document.id)
        if project_id is not None:
            query = query.filter(Document.project_id == project_id)
        return {str(row[0]) for row in query.all()}

    @staticmethod
    def _json_id_list(raw: str | None) -> list[str]:
        if not raw:
            return []
        import json

        try:
            value = json.loads(raw)
        except (TypeError, ValueError):
            return []
        if isinstance(value, list):
            return [str(item) for item in value if item]
        return []

    def _scan_orphans(
        self,
        issues: list[IntegrityIssue],
        referenced_paths: set[str],
        project_id: str | None,
    ) -> int:
        scanned = 0
        for category, root in (
            (CATEGORY_DOCUMENT, self.upload_dir),
            (CATEGORY_EXPORT, self.export_dir),
        ):
            if not root.is_dir():
                continue
            for relative, path in _walk_regular_files(root):
                scanned += 1
                key = f"{category}/{relative}"
                if key in referenced_paths or relative in referenced_paths:
                    continue
                if not _lstat_regular_file(path):
                    continue
                issues.append(
                    IntegrityIssue(
                        code=IntegrityIssueCode.ORPHAN_FILE,
                        category=CATEGORY_FILE,
                        entity_type="File",
                        entity_id=key,
                        project_id=project_id,
                        path=key,
                        detail="File exists but no database record references it.",
                    )
                )
        return scanned