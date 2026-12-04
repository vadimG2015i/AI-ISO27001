"""Repository layer providing clean CRUD abstraction for all compliance entities."""

from sqlalchemy.orm import Session

from iso_assistant.constants import Permission
from iso_assistant.db.models import (
    AuditLog,
    Document,
    DocumentClassification,
    DocumentPassage,
    DocumentSection,
    GapAssessment,
    ISOControl,
    PassageEvidence,
    PassageEvidenceControlLink,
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


class DocumentIntelligenceRepository:
    """Data access for document classification, sections and passages (7.1.2)."""

    @staticmethod
    def get_classification(
        db: Session, document_id: str
    ) -> DocumentClassification | None:
        return (
            db.query(DocumentClassification)
            .filter(DocumentClassification.document_id == document_id)
            .first()
        )

    @staticmethod
    def upsert_classification(
        db: Session, classification: DocumentClassification
    ) -> DocumentClassification:
        """Insert or update the single classification row for a document.

        Flushes but does not commit; the caller owns the transaction.
        """

        existing = DocumentIntelligenceRepository.get_classification(
            db, classification.document_id
        )
        if existing is None:
            db.add(classification)
            db.flush()
            db.refresh(classification)
            return classification

        existing.project_id = classification.project_id
        existing.category = classification.category
        existing.secondary_categories = classification.secondary_categories
        existing.confidence = classification.confidence
        existing.method = classification.method
        existing.explanation = classification.explanation
        existing.status = classification.status
        existing.review_status = classification.review_status
        existing.provider = classification.provider
        existing.model = classification.model
        existing.classifier_version = classification.classifier_version
        existing.reviewed_by = classification.reviewed_by
        existing.reviewed_at = classification.reviewed_at
        db.flush()
        db.refresh(existing)
        return existing

    @staticmethod
    def list_sections(db: Session, document_id: str) -> list[DocumentSection]:
        return (
            db.query(DocumentSection)
            .filter(DocumentSection.document_id == document_id)
            .order_by(DocumentSection.order_index)
            .all()
        )

    @staticmethod
    def get_classifications_for_documents(
        db: Session, document_ids: list[str]
    ) -> dict[str, DocumentClassification]:
        if not document_ids:
            return {}
        rows = (
            db.query(DocumentClassification)
            .filter(DocumentClassification.document_id.in_(document_ids))
            .all()
        )
        return {row.document_id: row for row in rows}

    @staticmethod
    def replace_structure(
        db: Session,
        document_id: str,
        sections: list[DocumentSection],
        passages: list[DocumentPassage],
    ) -> None:
        """Replace all derived sections/passages for a document atomically.

        Existing evidence/findings reference document offsets, not passage ids,
        so rebuilding derived structure does not invalidate them.
        """

        db.query(DocumentPassage).filter(
            DocumentPassage.document_id == document_id
        ).delete(synchronize_session=False)
        db.query(DocumentSection).filter(
            DocumentSection.document_id == document_id
        ).delete(synchronize_session=False)
        if sections:
            db.add_all(sections)
        if passages:
            db.add_all(passages)
        db.flush()

    @staticmethod
    def list_passages(
        db: Session,
        project_id: str,
        *,
        document_id: str | None = None,
        section_key: str | None = None,
        category: str | None = None,
        limit: int | None = None,
    ) -> list[DocumentPassage]:
        query = db.query(DocumentPassage).filter(
            DocumentPassage.project_id == project_id
        )
        if document_id is not None:
            query = query.filter(DocumentPassage.document_id == document_id)
        if section_key is not None:
            query = query.filter(DocumentPassage.section_key == section_key)
        if category is not None:
            query = query.join(
                DocumentClassification,
                DocumentClassification.document_id == DocumentPassage.document_id,
            ).filter(DocumentClassification.category == category)
        query = query.order_by(
            DocumentPassage.document_id, DocumentPassage.order_index
        )
        if limit is not None:
            query = query.limit(limit)
        return query.all()


class PassageEvidenceRepository:
    """Data access for passage-backed evidence and control links (7.2.1)."""

    @staticmethod
    def get_passage(
        db: Session, project_id: str, passage_id: str
    ) -> DocumentPassage | None:
        return (
            db.query(DocumentPassage)
            .filter(
                DocumentPassage.id == passage_id,
                DocumentPassage.project_id == project_id,
            )
            .first()
        )

    @staticmethod
    def get_passage_by_key(
        db: Session, document_id: str, passage_key: str
    ) -> DocumentPassage | None:
        return (
            db.query(DocumentPassage)
            .filter(
                DocumentPassage.document_id == document_id,
                DocumentPassage.passage_key == passage_key,
            )
            .first()
        )

    @staticmethod
    def get_passage_by_key_scoped(
        db: Session, project_id: str, document_id: str, passage_key: str
    ) -> DocumentPassage | None:
        return (
            db.query(DocumentPassage)
            .filter(
                DocumentPassage.project_id == project_id,
                DocumentPassage.document_id == document_id,
                DocumentPassage.passage_key == passage_key,
            )
            .first()
        )

    @staticmethod
    def find_existing(
        db: Session,
        project_id: str,
        passage_key: str,
        content_hash: str,
        origin: str,
    ) -> PassageEvidence | None:
        return (
            db.query(PassageEvidence)
            .filter(
                PassageEvidence.project_id == project_id,
                PassageEvidence.passage_key == passage_key,
                PassageEvidence.content_hash == content_hash,
                PassageEvidence.origin == origin,
            )
            .first()
        )

    @staticmethod
    def get(db: Session, evidence_id: str) -> PassageEvidence | None:
        return db.get(PassageEvidence, evidence_id)

    @staticmethod
    def list_for_document(
        db: Session,
        project_id: str,
        document_id: str,
        *,
        include_reviewed: bool = True,
        limit: int | None = None,
    ) -> list[PassageEvidence]:
        query = db.query(PassageEvidence).filter(
            PassageEvidence.project_id == project_id,
            PassageEvidence.document_id == document_id,
        )
        if not include_reviewed:
            query = query.filter(PassageEvidence.status == "PROPOSED")
        query = query.order_by(PassageEvidence.created_at.asc())
        if limit is not None:
            query = query.limit(limit)
        return query.all()

    @staticmethod
    def list_for_documents(
        db: Session,
        project_id: str,
        document_ids: list[str],
    ) -> list[PassageEvidence]:
        if not document_ids:
            return []
        return (
            db.query(PassageEvidence)
            .filter(
                PassageEvidence.project_id == project_id,
                PassageEvidence.document_id.in_(document_ids),
            )
            .order_by(PassageEvidence.created_at.asc())
            .all()
        )

    @staticmethod
    def list_for_control(
        db: Session,
        project_id: str,
        control_id: str,
        *,
        include_rejected: bool = False,
        limit: int | None = None,
    ) -> list[tuple[PassageEvidence, PassageEvidenceControlLink]]:
        query = (
            db.query(PassageEvidence, PassageEvidenceControlLink)
            .join(
                PassageEvidenceControlLink,
                PassageEvidenceControlLink.passage_evidence_id == PassageEvidence.id,
            )
            .filter(
                PassageEvidence.project_id == project_id,
                PassageEvidenceControlLink.control_id == control_id,
            )
        )
        if not include_rejected:
            query = query.filter(
                PassageEvidenceControlLink.review_status != "REJECTED"
            )
        query = query.order_by(PassageEvidence.created_at.asc())
        if limit is not None:
            query = query.limit(limit)
        return query.all()

    @staticmethod
    def list_links(
        db: Session, passage_evidence_id: str
    ) -> list[PassageEvidenceControlLink]:
        return (
            db.query(PassageEvidenceControlLink)
            .filter(
                PassageEvidenceControlLink.passage_evidence_id
                == passage_evidence_id
            )
            .order_by(PassageEvidenceControlLink.created_at.asc())
            .all()
        )

    @staticmethod
    def list_links_for_evidence(
        db: Session, passage_evidence_ids: list[str]
    ) -> list[PassageEvidenceControlLink]:
        if not passage_evidence_ids:
            return []
        return (
            db.query(PassageEvidenceControlLink)
            .filter(
                PassageEvidenceControlLink.passage_evidence_id.in_(
                    passage_evidence_ids
                )
            )
            .order_by(PassageEvidenceControlLink.created_at.asc())
            .all()
        )

    @staticmethod
    def get_link(
        db: Session, project_id: str, link_id: str
    ) -> PassageEvidenceControlLink | None:
        return (
            db.query(PassageEvidenceControlLink)
            .filter(
                PassageEvidenceControlLink.id == link_id,
                PassageEvidenceControlLink.project_id == project_id,
            )
            .first()
        )

    @staticmethod
    def find_link(
        db: Session, passage_evidence_id: str, control_id: str
    ) -> PassageEvidenceControlLink | None:
        return (
            db.query(PassageEvidenceControlLink)
            .filter(
                PassageEvidenceControlLink.passage_evidence_id
                == passage_evidence_id,
                PassageEvidenceControlLink.control_id == control_id,
            )
            .first()
        )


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
