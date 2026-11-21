"""Repository layer providing clean CRUD abstraction for all compliance entities."""

from sqlalchemy.orm import Session

from iso_assistant.constants import Permission
from iso_assistant.db.models import (
    AuditLog,
    Document,
    GapAssessment,
    ISOControl,
    Project,
    RiskItem,
)
from iso_assistant.domain_config import (
    DomainValidationError,
    UserContext,
    require_trusted_context,
)


class ProjectRepository:
    """Data access operations for projects and associated compliance records."""

    @staticmethod
    def get_or_create_default_project(db: Session, *, commit: bool = True) -> Project:
        """Retrieves the first project or creates the default initial workspace.

        ``commit=False`` keeps the operation inside the caller's transaction so
        bootstrap can create the project, administrator, membership, and security
        event atomically. The default ``commit=True`` preserves the existing
        convenience-helper behaviour.
        """
        project = db.query(Project).first()
        if not project:
            project = Project(
                name="Default ISO 27001 Workspace",
                organization_name="Enterprise Organization",
                scope_description="Primary Information Security Management System (ISMS) scope.",
            )
            db.add(project)
            if commit:
                db.commit()
            else:
                db.flush()
            db.refresh(project)
        return project

    @staticmethod
    def get_project(db: Session, project_id: str) -> Project | None:
        """Finds project by its primary key ID."""
        return db.query(Project).filter(Project.id == project_id).first()

    @staticmethod
    def delete_project(
        db: Session,
        project_id: str,
        user_context: UserContext | None = None,
        *,
        commit: bool = True,
    ) -> None:
        """Deletes a project while preserving its audit history.

        Refuses deletion when any audit records exist. Audit history is the
        non-repudiation evidence for the project and must be archived through a
        dedicated retention process before the project can be removed.

        ``commit=True`` (default) preserves existing caller behavior for this
        authorized administrative operation. Callers that need service-owned
        transaction boundaries may pass ``commit=False``.
        """
        user_context = require_trusted_context(user_context, db=db)
        user_context.require_permission(Permission.ADMIN_CONFIG)

        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise DomainValidationError(f"Project with id '{project_id}' does not exist.")
        user_context.require_project_access(project_id)

        audit_count = db.query(AuditLog).filter(AuditLog.project_id == project_id).count()
        if audit_count:
            raise DomainValidationError(
                f"Cannot delete project '{project_id}': {audit_count} audit log record(s) exist. "
                "Archive the audit history before deleting the project."
            )

        # Defensive check for legacy SQLite schemas where audit_logs.project_id FK
        # may still cascade on delete. No destructive migration is performed.
        try:
            from iso_assistant.db.connection import get_audit_logs_fk_ondelete

            ondelete = get_audit_logs_fk_ondelete(db.get_bind())
        except Exception:  # noqa: BLE001 - defensive read-only inspection; fail-safe below
            ondelete = None
        if ondelete and ondelete.upper() == "CASCADE":
            raise DomainValidationError(
                "Cannot delete project: legacy audit_logs foreign key uses ON DELETE CASCADE, "
                "which can destroy audit history. Run database diagnostics and perform a "
                "managed, non-destructive migration/backup before project deletion."
            )

        db.delete(project)
        if commit:
            db.commit()
        else:
            db.flush()


class DocumentRepository:
    """Data access operations for uploaded documents and parsed contents."""

    @staticmethod
    def find_by_hash(db: Session, project_id: str, file_hash: str) -> Document | None:
        """Checks if a document with the identical cryptographic hash was already ingested."""
        return (
            db.query(Document)
            .filter(Document.project_id == project_id, Document.file_hash == file_hash)
            .first()
        )

    @staticmethod
    def find_by_id(db: Session, document_id: str) -> Document | None:
        """Finds a document by its primary key ID."""
        return db.query(Document).filter(Document.id == document_id).first()

    @staticmethod
    def save_document(db: Session, document: Document) -> Document:
        """Persists ingested document metadata and extracted text.

        Transaction ownership: this method flushes but does not commit. The
        caller must commit the document together with its audit record.
        """
        db.add(document)
        db.flush()
        db.refresh(document)
        return document

    @staticmethod
    def list_project_documents(db: Session, project_id: str) -> list[Document]:
        """Lists all uploaded documents for a project."""
        return db.query(Document).filter(Document.project_id == project_id).all()

    @staticmethod
    def delete_document(db: Session, document_id: str) -> bool:
        """Removes a document from the database by its ID.

        Transaction ownership: this method flushes but does not commit. The
        caller must commit the delete together with its audit record.
        """
        doc = db.query(Document).filter(Document.id == document_id).first()
        if doc:
            db.delete(doc)
            db.flush()
            return True
        return False


class ControlRepository:
    """Data access operations for standard ISO 27001 control catalog."""

    @staticmethod
    def count_controls(db: Session) -> int:
        """Counts existing baseline controls in database."""
        return db.query(ISOControl).count()

    @staticmethod
    def bulk_insert_controls(db: Session, controls: list[ISOControl], *, commit: bool = True) -> None:
        """Populates ISO 27001:2022 baseline controls in bulk.

        ``commit=True`` preserves existing seeding behavior. Pass ``commit=False``
        to keep inserts in the caller's transaction.
        """
        db.bulk_save_objects(controls)
        if commit:
            db.commit()
        else:
            db.flush()

    @staticmethod
    def get_all_controls(db: Session) -> list[ISOControl]:
        """Returns all reference controls ordered by ID."""
        return db.query(ISOControl).order_by(ISOControl.id).all()

    @staticmethod
    def get_control(db: Session, control_id: str) -> ISOControl | None:
        """Finds a specific control by its identifier (e.g. 'A.5.1')."""
        return db.query(ISOControl).filter(ISOControl.id == control_id).first()


class GapAssessmentRepository:
    """Data access operations for Gap Assessments."""

    @staticmethod
    def get_assessments_for_project(db: Session, project_id: str) -> list[GapAssessment]:
        """Retrieves all assessment records for a project."""
        return db.query(GapAssessment).filter(GapAssessment.project_id == project_id).all()

    @staticmethod
    def upsert_ai_assessment(
        db: Session, assessment: GapAssessment, *, commit: bool = False
    ) -> GapAssessment:
        """Saves or updates an AI-generated assessment draft.

        Defaults to ``commit=False`` (flush/refresh only) so callers can own the
        transaction and pair business changes with audit records atomically.
        """
        db.add(assessment)
        if commit:
            db.commit()
        else:
            db.flush()
        db.refresh(assessment)
        return assessment


class RiskRepository:
    """Data access operations for Risk Register items."""

    @staticmethod
    def get_project_risks(db: Session, project_id: str) -> list[RiskItem]:
        """Retrieves all risk items for a project."""
        return db.query(RiskItem).filter(RiskItem.project_id == project_id).all()

    @staticmethod
    def save_risk(db: Session, risk_item: RiskItem, *, commit: bool = False) -> RiskItem:
        """Persists a new or updated risk item.

        Defaults to ``commit=False`` (flush/refresh only) so callers can own the
        transaction and pair business changes with audit records atomically.
        """
        db.add(risk_item)
        if commit:
            db.commit()
        else:
            db.flush()
        db.refresh(risk_item)
        return risk_item
