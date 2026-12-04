"""Document ingestion and lifecycle management service."""

import json
import os
import stat
from pathlib import Path

from sqlalchemy.orm import Session

from iso_assistant.config import settings
from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import Document, Project
from iso_assistant.db.repository import DocumentRepository
from iso_assistant.domain_config import UserContext, require_trusted_context
from iso_assistant.extractors.base import DocumentExtractionError, ExtractedDocument
from iso_assistant.extractors.factory import ExtractorFactory
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.security.file_validator import (
    DocumentValidationError,
    DuplicateDocumentError,
    FileValidator,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)


class DocumentPostCommitError(RuntimeError):
    """Raised when persistence succeeded but post-commit refresh failed."""

    def __init__(self, document_id: str) -> None:
        self.document_id = document_id
        super().__init__("Document was committed but could not be refreshed.")


class DocumentPersistenceError(DocumentValidationError):
    """Raised when document persistence fails before the transaction commits."""


def _cleanup_owned_file(
    path: Path,
    upload_dir: Path,
    file_identity: tuple[int, int] | None,
) -> None:
    """Remove the exclusively created regular file within the upload directory."""
    try:
        resolved_root = upload_dir.resolve()
        resolved_parent = path.parent.resolve()
        if resolved_parent != resolved_root and resolved_root not in resolved_parent.parents:
            logger.warning("Skipped upload cleanup outside the upload directory.")
            return

        current = path.lstat()
        if not stat.S_ISREG(current.st_mode):
            logger.warning("Skipped upload cleanup because the stored path is not a regular file.")
            return
        if file_identity is not None and (current.st_dev, current.st_ino) != file_identity:
            logger.warning("Skipped upload cleanup because file ownership changed.")
            return
        path.unlink(missing_ok=True)
    except FileNotFoundError:
        return
    except (OSError, RuntimeError) as cleanup_err:
        logger.warning(
            "Failed to clean up an upload artifact (error_type=%s).",
            type(cleanup_err).__name__,
        )


class DocumentService:
    """Orchestrates secure file validation, storage, parsing, and database persistence."""

    @classmethod
    def ingest_document(
        cls,
        db: Session,
        project_id: str,
        filename: str,
        content: bytes,
        upload_dir: Path | None = None,
        raise_on_extraction_error: bool = False,
        user_context: UserContext | None = None,
    ) -> Document:
        """Processes an uploaded compliance artifact through the ingestion pipeline.

        Pipeline Stages:
        1. Security validation (size, extension, MIME magic signature, path sanitization).
        2. Deduplication check via SHA-256 hash.
        3. Secure file storage in designated upload directory (outside source directories).
        4. Document text and table extraction.
        5. Database persistence with extraction status and metadata.
        6. Audit trail logging.

        Args:
            db: Active SQLAlchemy database session.
            project_id: ID of the compliance project workspace.
            filename: Original user-provided filename.
            content: Raw binary content of the file.
            upload_dir: Optional custom storage directory (defaults to settings.upload_dir).
            raise_on_extraction_error: Retained for call compatibility. Extraction failures
                                       always raise DocumentExtractionError regardless of value.
            user_context: Authenticated actor. Must have UPLOAD_DOCUMENT permission and
                          membership in ``project_id``.

        Returns:
            Persisted Document entity.

        Raises:
            DocumentValidationError: If security or format checks fail.
            DuplicateDocumentError: If an identical document has already been ingested.
            DocumentExtractionError: If extraction fails or returns an unsupported status.
            DocumentPersistenceError: If document persistence fails before commit.
            DocumentPostCommitError: If persistence succeeds but the committed
                                     entity cannot be refreshed.
        """
        user_context = require_trusted_context(user_context, db=db)
        user_context.require_permission(Permission.UPLOAD_DOCUMENT)

        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise DocumentValidationError(f"Project with id '{project_id}' does not exist.")
        user_context.require_project_access(project_id)

        # 1. Security validation
        val_result = FileValidator.validate_file(filename, content)
        if not val_result.is_valid:
            logger.warning("File validation rejected an upload.")
            raise DocumentValidationError(val_result.error_message or "File validation failed.")

        # 2. Deduplication check via SHA-256
        existing = DocumentRepository.find_by_hash(db, project_id, val_result.sha256_hash)
        if existing:
            logger.info("Duplicate upload rejected for project %s.", project_id)
            raise DuplicateDocumentError(
                f"Document with identical content already exists: '{existing.filename}' (ID: {existing.id})."
            )

        # 3. Secure file storage
        target_dir = Path(upload_dir or settings.upload_dir).resolve()

        # Guard: Never store inside source code directories
        src_dir = (Path(__file__).resolve().parent.parent).resolve()
        if target_dir == src_dir or src_dir in target_dir.parents:
            raise DocumentValidationError("Upload directory cannot be located inside source code directories.")

        target_dir.mkdir(parents=True, exist_ok=True)
        safe_name = FileValidator.generate_safe_storage_name(
            val_result.sanitized_filename, val_result.sha256_hash
        )
        stored_file_path = (target_dir / safe_name).resolve()

        # Guard against path traversal within safe_name
        if not stored_file_path.is_relative_to(target_dir):
            raise DocumentValidationError("Generated storage path escapes upload directory.")

        # Exclusive creation prevents overwrites and establishes file ownership.
        file_created_by_current_op = False
        file_identity: tuple[int, int] | None = None
        try:
            with open(stored_file_path, "xb") as f:
                file_created_by_current_op = True
                file_stat = os.fstat(f.fileno())
                file_identity = (file_stat.st_dev, file_stat.st_ino)
                written = f.write(content)
                if written != len(content):
                    raise OSError("Incomplete document write.")
        except FileExistsError as exists_err:
            if file_created_by_current_op:
                _cleanup_owned_file(stored_file_path, target_dir, file_identity)
                logger.error(
                    "Failed to write uploaded document (error_type=%s).",
                    type(exists_err).__name__,
                )
                raise DocumentValidationError("Failed to securely store uploaded file.") from exists_err
            logger.error("Storage collision detected for uploaded document.")
            raise DocumentValidationError(
                f"Storage collision: file already exists in destination: {stored_file_path.name}"
            ) from exists_err
        except Exception as write_err:
            if file_created_by_current_op:
                _cleanup_owned_file(stored_file_path, target_dir, file_identity)
            logger.error(
                "Failed to write uploaded document (error_type=%s).",
                type(write_err).__name__,
            )
            raise DocumentValidationError("Failed to securely store uploaded file.") from write_err

        # 4. Text extraction
        extracted_doc: ExtractedDocument | None = None
        extraction_status = "SUCCESS"
        processing_error: str | None = None
        raw_text: str = ""
        metadata: dict = {
            "sanitized_filename": val_result.sanitized_filename,
            "detected_mime_type": val_result.detected_mime_type,
        }

        try:
            extractor = ExtractorFactory.get_extractor(val_result.sanitized_filename)
            extracted_doc = extractor.extract(content, val_result.sanitized_filename)
            extraction_status = extracted_doc.extraction_status
            if extraction_status not in {"SUCCESS", "EMPTY", "PARTIAL"}:
                raise DocumentExtractionError("Document extraction failed.")
            raw_text = extracted_doc.raw_text
            metadata.update(extracted_doc.metadata)
            metadata["page_count"] = extracted_doc.page_count
            metadata["sheet_count"] = extracted_doc.sheet_count
            metadata["table_count"] = extracted_doc.table_count
            metadata["character_count"] = extracted_doc.character_count
            metadata["word_count"] = extracted_doc.estimated_word_count
            if extracted_doc.warnings:
                metadata["warnings"] = extracted_doc.warnings
        except DocumentExtractionError as extract_err:
            logger.warning(
                "Document extraction failed (error_type=%s).",
                type(extract_err).__name__,
            )
            if file_created_by_current_op:
                _cleanup_owned_file(stored_file_path, target_dir, file_identity)
            raise DocumentExtractionError("Document extraction failed.") from extract_err
        except Exception as extraction_err:
            logger.error(
                "Unexpected document extraction failure (error_type=%s).",
                type(extraction_err).__name__,
            )
            if file_created_by_current_op:
                _cleanup_owned_file(stored_file_path, target_dir, file_identity)
            raise DocumentExtractionError("Document extraction failed.") from extraction_err

        # 5. Database persistence
        doc_entity = Document(
            project_id=project_id,
            filename=val_result.sanitized_filename,
            stored_path=str(stored_file_path),
            file_type=(extracted_doc.file_type if extracted_doc else val_result.file_extension.lstrip(".").upper()),
            file_extension=val_result.file_extension,
            file_hash=val_result.sha256_hash,
            file_size_bytes=val_result.file_size_bytes,
            extraction_status=extraction_status,
            raw_text=raw_text,
            extracted_metadata=json.dumps(metadata),
            processing_error=processing_error,
        )

        try:
            persisted_doc = DocumentRepository.save_document(db, doc_entity)
            # 6. Audit trail logging — same transaction as the document insert.
            AuditLogger.log_action(
                db=db,
                project_id=project_id,
                action=AuditAction.DOCUMENT_UPLOAD,
                entity_type="Document",
                entity_id=persisted_doc.id,
                performed_by=user_context.user_id,
                new_state={
                    "filename": persisted_doc.filename,
                    "file_hash": persisted_doc.file_hash,
                    "file_size": persisted_doc.file_size_bytes,
                    "status": persisted_doc.extraction_status,
                },
                comment=f"Ingested document '{persisted_doc.filename}' ({persisted_doc.file_type}).",
            )
            document_id = persisted_doc.id
            db.commit()
        except Exception as db_err:
            try:
                db.rollback()
            except Exception as rollback_err:  # noqa: BLE001 - preserve the original persistence failure
                logger.error(
                    "Document rollback failed (error_type=%s).",
                    type(rollback_err).__name__,
                )
            logger.error(
                "Document persistence failed (error_type=%s). Removing orphan file.",
                type(db_err).__name__,
            )
            if file_created_by_current_op:
                _cleanup_owned_file(stored_file_path, target_dir, file_identity)
            raise DocumentPersistenceError("Failed to persist document.") from db_err

        try:
            db.refresh(persisted_doc)
        except Exception as refresh_err:
            try:
                db.rollback()
            except Exception as rollback_err:  # noqa: BLE001 - preserve committed outcome reporting
                logger.error(
                    "Post-commit read cleanup failed (error_type=%s).",
                    type(rollback_err).__name__,
                )
            logger.error(
                "Document was committed but refresh failed (error_type=%s).",
                type(refresh_err).__name__,
            )
            raise DocumentPostCommitError(document_id) from refresh_err

        logger.info(
            "Document ingestion completed (ID: %s, Status: %s).",
            persisted_doc.id,
            persisted_doc.extraction_status,
        )
        return persisted_doc

    @classmethod
    def get_document(
        cls,
        db: Session,
        document_id: str,
        user_context: UserContext | None = None,
    ) -> Document | None:
        """Retrieves a document record by ID, enforcing project access."""
        user_context = require_trusted_context(user_context, db=db)
        user_context.require_permission(Permission.VIEW_PROJECT)

        doc = DocumentRepository.find_by_id(db, document_id)
        if doc:
            user_context.require_project_access(doc.project_id)
        return doc

    @classmethod
    def read_document_bytes(
        cls,
        db: Session,
        document_id: str,
        user_context: UserContext | None = None,
    ) -> bytes:
        """Return the stored source bytes for a document after access checks.

        The path is resolved inside the configured upload directory. Symlinks and
        paths outside that directory are rejected. No path or storage detail is
        included in raised errors.
        """
        user_context = require_trusted_context(user_context, db=db)
        user_context.require_permission(Permission.VIEW_PROJECT)

        doc = DocumentRepository.find_by_id(db, document_id)
        if doc is None:
            raise DocumentValidationError("Document not found.")
        user_context.require_project_access(doc.project_id)

        if not doc.stored_path:
            raise DocumentValidationError("Document content is not available.")

        raw_path = Path(doc.stored_path)
        allowed_base = Path(settings.upload_dir).resolve()
        candidate = (allowed_base / raw_path) if not raw_path.is_absolute() else raw_path
        try:
            resolved = candidate.resolve()
        except OSError as err:
            raise DocumentValidationError("Document content is not available.") from err

        if resolved == allowed_base or not resolved.is_relative_to(allowed_base):
            raise DocumentValidationError("Document content is not available.")
        if not resolved.is_file():
            raise DocumentValidationError("Document content is not available.")

        try:
            return resolved.read_bytes()
        except OSError as err:
            raise DocumentValidationError("Document content is not available.") from err

    @classmethod
    def list_documents(
        cls,
        db: Session,
        project_id: str,
        user_context: UserContext | None = None,
    ) -> list[Document]:
        """Returns all ingested documents for a specific compliance workspace."""
        user_context = require_trusted_context(user_context, db=db)
        user_context.require_permission(Permission.VIEW_PROJECT)
        user_context.require_project_access(project_id)
        return DocumentRepository.list_project_documents(db, project_id)

    @classmethod
    def delete_document(
        cls,
        db: Session,
        document_id: str,
        delete_stored_file: bool = True,
        user_context: UserContext | None = None,
    ) -> bool:
        """Deletes a document from the database and optionally removes the physical file."""
        user_context = require_trusted_context(user_context, db=db)
        user_context.require_permission(Permission.DELETE_DOCUMENT)

        doc = DocumentRepository.find_by_id(db, document_id)
        if not doc:
            return False

        user_context.require_project_access(doc.project_id)

        project_id = doc.project_id
        stored_path = doc.stored_path
        filename = doc.filename

        # Persist the delete and its audit record atomically, then remove the
        # physical file. If the transaction fails the row remains and the file
        # is left untouched.
        try:
            success = DocumentRepository.delete_document(db, document_id)
            if success:
                AuditLogger.log_action(
                    db=db,
                    project_id=project_id,
                    action=AuditAction.DOCUMENT_DELETE,
                    entity_type="Document",
                    entity_id=document_id,
                    performed_by=user_context.user_id,
                    previous_state={
                        "filename": filename,
                        "stored_path": Path(stored_path).name if stored_path else None,
                    },
                    comment=f"Deleted document '{filename}'.",
                )
                db.commit()
        except Exception:
            db.rollback()
            raise

        if not success:
            return False

        # Remove physical file if requested
        if delete_stored_file and stored_path:
            raw_path = Path(stored_path)
            allowed_base = Path(settings.upload_dir).resolve()

            # Ensure relative paths are treated relative to allowed_base
            candidate = (allowed_base / raw_path) if not raw_path.is_absolute() else raw_path

            # Strict security checks:
            # 1. Do NOT delete directories or root paths.
            # 2. Check if candidate path is a symlink.
            #    - If it is a symlink, never follow it to delete the target.
            #    - Reject deletion if the symlink or its target escapes allowed_base.
            # 3. For regular files, candidate must resolve strictly inside allowed_base.
            try:
                # Do not follow symlinks when checking existence
                if candidate.is_symlink():
                    resolved_target = candidate.resolve()
                    # Check if the symlink file itself is within upload_dir
                    parent_resolved = candidate.parent.resolve()
                    if not (parent_resolved == allowed_base or parent_resolved.is_relative_to(allowed_base)):
                        logger.warning("Refused to delete symlink outside upload directory.")
                    elif not (resolved_target == allowed_base or resolved_target.is_relative_to(allowed_base)):
                        logger.warning("Refused to delete symlink targeting outside upload directory.")
                    else:
                        # Safely unlink the symlink itself (not the target!)
                        candidate.unlink(missing_ok=True)
                elif candidate.is_dir():
                    logger.warning("Refused to delete a directory as stored evidence.")
                elif candidate.exists():
                    resolved_file = candidate.resolve()
                    if resolved_file == allowed_base or not resolved_file.is_relative_to(allowed_base):
                        logger.warning("Refused to delete a stored file outside upload directory.")
                    else:
                        candidate.unlink(missing_ok=True)
            except OSError as err:
                logger.error(
                    "Error inspecting or deleting stored evidence (error_type=%s).",
                    type(err).__name__,
                )

        return True
