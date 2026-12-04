"""Passage-backed evidence and control traceability (Milestone 7.2.1).

The service extends the existing evidence/control architecture without changing
the finding-scoped ``Evidence`` table or legacy document-level
``ControlEvidenceLink`` rows. It provides:

* creation of evidence from a persisted :class:`DocumentPassage`;
* deterministic passage suggestions for an ISO control;
* explicit PROPOSED/ACCEPTED/REJECTED review;
* passage-to-control associations with the same review semantics;
* source-integrity checks that report CURRENT/STALE/MISSING without silently
  re-pointing evidence to a different passage.

All operations require a trusted context, enforce project isolation and write
audit rows in the caller's transaction.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import (
    Document,
    DocumentPassage,
    Finding,
    ISOControl,
    PassageEvidence,
    PassageEvidenceControlLink,
)
from iso_assistant.db.repository import PassageEvidenceRepository
from iso_assistant.domain_config import UserContext, require_trusted_context
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.services.control_mapping import CONTROL_KEYWORD_RULES
from iso_assistant.services.document_intelligence_service import (
    DocumentIntelligenceService,
)
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)

__all__ = [
    "SOURCE_CURRENT",
    "SOURCE_MISSING",
    "SOURCE_STALE",
    "STATUS_ACCEPTED",
    "STATUS_PROPOSED",
    "STATUS_REJECTED",
    "ControlLinkView",
    "PassageEvidenceControlLinkView",
    "PassageEvidenceError",
    "PassageEvidenceNotFoundError",
    "PassageEvidenceService",
    "PassageEvidenceValidationError",
    "PassageEvidenceView",
]

STATUS_PROPOSED = "PROPOSED"
STATUS_ACCEPTED = "ACCEPTED"
STATUS_REJECTED = "REJECTED"
VALID_STATUSES = (STATUS_PROPOSED, STATUS_ACCEPTED, STATUS_REJECTED)

SOURCE_CURRENT = "CURRENT"
SOURCE_STALE = "STALE"
SOURCE_MISSING = "MISSING"

ORIGIN_MANUAL = "MANUAL"
ORIGIN_SUGGESTED = "SUGGESTED"

_MAPPING_MANUAL = "MANUAL_AUDITOR"
_MAPPING_RULE = "AUTOMATED_RULE"


class PassageEvidenceError(RuntimeError):
    """Base error for passage evidence operations."""


class PassageEvidenceNotFoundError(PassageEvidenceError):
    """Raised when passage evidence is not available to the caller."""


class PassageEvidenceValidationError(PassageEvidenceError):
    """Raised when source provenance or a control reference is invalid."""


class ControlLinkView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    link_id: str
    control_id: str
    control_title: str | None
    mapping_source: str
    mapping_reason: str
    confidence_score: float | None
    review_status: str
    reviewed_by: str | None
    reviewed_at: datetime | None
    created_by: str
    created_at: datetime


class PassageEvidenceView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence_id: str
    project_id: str
    document_id: str | None
    document_filename: str | None
    passage_id: str | None
    passage_key: str
    section_key: str | None
    source_quote: str
    start_offset: int
    end_offset: int
    content_hash: str
    origin: str
    status: str
    review_notes: str | None
    created_by: str
    created_at: datetime
    reviewed_by: str | None
    reviewed_at: datetime | None
    source_status: str
    control_links: list[ControlLinkView]


class PassageEvidenceControlLinkView(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    evidence: PassageEvidenceView
    link: ControlLinkView


def _now() -> datetime:
    return datetime.now(UTC)


def _stable_hash(*parts: object) -> str:
    payload = "|".join(str(part) for part in parts).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class PassageEvidenceService:
    """Create, review and query passage-backed evidence."""

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _trusted(
        db: Session,
        user_context: UserContext | None,
        permission: Permission,
        project_id: str | None = None,
    ) -> UserContext:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(permission)
        if project_id is not None:
            trusted.require_project_access(project_id)
        return trusted

    @staticmethod
    def _get_control(db: Session, control_id: str) -> ISOControl:
        control = db.get(ISOControl, control_id)
        if control is None:
            raise PassageEvidenceValidationError(
                f"Control with id '{control_id}' does not exist."
            )
        return control

    @staticmethod
    def _get_scoped(
        db: Session, project_id: str, evidence_id: str
    ) -> PassageEvidence:
        evidence = PassageEvidenceRepository.get(db, evidence_id)
        if evidence is None or evidence.project_id != project_id:
            raise PassageEvidenceNotFoundError(
                "Passage evidence is not available."
            )
        return evidence

    @staticmethod
    def _source_status(
        evidence: PassageEvidence, passage: DocumentPassage | None
    ) -> str:
        if passage is None:
            return SOURCE_MISSING
        if (
            passage.passage_key != evidence.passage_key
            or passage.section_key != evidence.section_key
            or passage.content_hash != evidence.content_hash
            or passage.start_offset != evidence.start_offset
            or passage.end_offset != evidence.end_offset
            or passage.text != evidence.source_quote
        ):
            return SOURCE_STALE
        return SOURCE_CURRENT

    @staticmethod
    def source_status(
        evidence: PassageEvidence, passage: DocumentPassage | None
    ) -> str:
        """Return the source integrity status without loading other records."""

        return PassageEvidenceService._source_status(evidence, passage)

    @staticmethod
    def _link_view(
        db: Session, link: PassageEvidenceControlLink
    ) -> ControlLinkView:
        control = db.get(ISOControl, link.control_id)
        return ControlLinkView(
            link_id=link.id,
            control_id=link.control_id,
            control_title=control.title if control is not None else None,
            mapping_source=link.mapping_source,
            mapping_reason=link.mapping_reason,
            confidence_score=link.confidence_score,
            review_status=link.review_status,
            reviewed_by=link.reviewed_by,
            reviewed_at=link.reviewed_at,
            created_by=link.created_by,
            created_at=link.created_at,
        )

    @classmethod
    def _view(
        cls,
        db: Session,
        evidence: PassageEvidence,
        passage: DocumentPassage | None,
        links: list[PassageEvidenceControlLink],
    ) -> PassageEvidenceView:
        document = (
            db.get(Document, evidence.document_id)
            if evidence.document_id
            else None
        )
        return PassageEvidenceView(
            evidence_id=evidence.id,
            project_id=evidence.project_id,
            document_id=evidence.document_id,
            document_filename=document.filename if document is not None else None,
            passage_id=evidence.passage_id,
            passage_key=evidence.passage_key,
            section_key=evidence.section_key,
            source_quote=evidence.source_quote,
            start_offset=evidence.start_offset,
            end_offset=evidence.end_offset,
            content_hash=evidence.content_hash,
            origin=evidence.origin,
            status=evidence.status,
            review_notes=evidence.review_notes,
            created_by=evidence.created_by,
            created_at=evidence.created_at,
            reviewed_by=evidence.reviewed_by,
            reviewed_at=evidence.reviewed_at,
            source_status=cls._source_status(evidence, passage),
            control_links=[cls._link_view(db, link) for link in links],
        )

    # ------------------------------------------------------------------
    # Association
    # ------------------------------------------------------------------

    @staticmethod
    def _associate(
        db: Session,
        evidence: PassageEvidence,
        control_id: str,
        *,
        mapping_source: str,
        mapping_reason: str,
        confidence_score: float | None,
        created_by: str,
        can_accept: bool = False,
    ) -> PassageEvidenceControlLink | None:
        PassageEvidenceService._get_control(db, control_id)
        existing = PassageEvidenceRepository.find_link(db, evidence.id, control_id)
        if existing is not None:
            return None

        accepted = mapping_source == _MAPPING_MANUAL and can_accept
        now = _now()
        link = PassageEvidenceControlLink(
            project_id=evidence.project_id,
            passage_evidence_id=evidence.id,
            control_id=control_id,
            mapping_source=mapping_source,
            mapping_reason=mapping_reason,
            confidence_score=confidence_score,
            review_status=STATUS_ACCEPTED if accepted else STATUS_PROPOSED,
            reviewed_by=created_by if accepted else None,
            reviewed_at=now if accepted else None,
            created_by=created_by,
        )
        db.add(link)
        db.flush()
        AuditLogger.log_action(
            db=db,
            project_id=evidence.project_id,
            action=AuditAction.EVIDENCE_CONTROL_ASSOCIATED,
            entity_type="PassageEvidenceControlLink",
            entity_id=link.id,
            performed_by=created_by,
            new_state={
                "evidence_id": evidence.id,
                "control_id": control_id,
                "mapping_source": mapping_source,
                "review_status": link.review_status,
            },
            comment="Passage evidence associated with an ISO control.",
        )
        return link

    # ------------------------------------------------------------------
    # Creation
    # ------------------------------------------------------------------

    @staticmethod
    def create_from_passage(
        db: Session,
        project_id: str,
        passage_id: str,
        user_context: UserContext | None,
        *,
        control_ids: list[str] | None = None,
        origin: str = ORIGIN_MANUAL,
        finding_id: str | None = None,
        mapping_reason: str | None = None,
        commit: bool = True,
    ) -> PassageEvidenceView:
        """Create passage-backed evidence from a trusted, persisted passage.

        Caller-supplied offsets, hashes and text are never accepted. The source
        snapshot is derived from the stored passage. Set ``commit=False`` to
        keep the operation in the caller's transaction.
        """

        trusted = PassageEvidenceService._trusted(
            db, user_context, Permission.RUN_ANALYSIS, project_id
        )
        if origin not in (ORIGIN_MANUAL, ORIGIN_SUGGESTED):
            raise PassageEvidenceValidationError(
                "origin must be MANUAL or SUGGESTED."
            )

        passage = PassageEvidenceRepository.get_passage(db, project_id, passage_id)
        if passage is None:
            raise PassageEvidenceNotFoundError(
                "Passage is not available in this project."
            )
        if passage.project_id != project_id:
            raise PassageEvidenceValidationError(
                "Passage does not belong to this project."
            )

        document = db.get(Document, passage.document_id)
        if document is None or document.project_id != project_id:
            raise PassageEvidenceValidationError(
                "Passage document does not belong to this project."
            )

        if finding_id is not None:
            finding = db.get(Finding, finding_id)
            if finding is None or finding.project_id != project_id:
                raise PassageEvidenceValidationError(
                    "Finding does not belong to this project."
                )
            if finding.document_id not in (None, passage.document_id):
                raise PassageEvidenceValidationError(
                    "Finding is linked to a different document."
                )

        existing = PassageEvidenceRepository.find_existing(
            db,
            project_id,
            passage.passage_key,
            passage.content_hash,
            origin,
        )
        if existing is None:
            evidence = PassageEvidence(
                project_id=project_id,
                document_id=passage.document_id,
                passage_id=passage.id,
                finding_id=finding_id,
                passage_key=passage.passage_key,
                section_key=passage.section_key,
                source_quote=passage.text,
                start_offset=passage.start_offset,
                end_offset=passage.end_offset,
                content_hash=passage.content_hash,
                origin=origin,
                status=STATUS_PROPOSED,
                created_by=trusted.user_id,
            )
            db.add(evidence)
            db.flush()
            AuditLogger.log_action(
                db=db,
                project_id=project_id,
                action=(
                    AuditAction.EVIDENCE_SUGGESTED
                    if origin == ORIGIN_SUGGESTED
                    else AuditAction.EVIDENCE_CREATED_FROM_PASSAGE
                ),
                entity_type="PassageEvidence",
                entity_id=evidence.id,
                performed_by=trusted.user_id,
                new_state={
                    "document_id": evidence.document_id,
                    "passage_key": evidence.passage_key,
                    "content_hash": evidence.content_hash,
                    "origin": evidence.origin,
                    "status": evidence.status,
                },
                comment="Passage evidence created.",
            )
        else:
            evidence = existing

        reason = mapping_reason or "Manually created from a stored passage."
        for control_id in control_ids or []:
            PassageEvidenceService._associate(
                db,
                evidence,
                control_id,
                mapping_source=(
                    _MAPPING_MANUAL
                    if origin == ORIGIN_MANUAL
                    else _MAPPING_RULE
                ),
                mapping_reason=reason,
                confidence_score=None,
                created_by=trusted.user_id,
                can_accept=trusted.has_permission(Permission.REVIEW_GAP_ASSESSMENT),
            )

        if commit:
            try:
                db.commit()
            except Exception:
                db.rollback()
                raise
            db.refresh(evidence)
        links = PassageEvidenceRepository.list_links(db, evidence.id)
        passage_row = (
            PassageEvidenceRepository.get_passage(db, project_id, evidence.passage_id)
            if evidence.passage_id
            else None
        )
        return PassageEvidenceService._view(db, evidence, passage_row, links)

    @staticmethod
    def create_from_passage_key(
        db: Session,
        project_id: str,
        document_id: str,
        passage_key: str,
        user_context: UserContext | None,
        *,
        control_ids: list[str] | None = None,
        origin: str = ORIGIN_MANUAL,
        finding_id: str | None = None,
        mapping_reason: str | None = None,
        commit: bool = True,
    ) -> PassageEvidenceView:
        """Create evidence from a project-scoped document/passage key."""

        trusted = PassageEvidenceService._trusted(
            db, user_context, Permission.RUN_ANALYSIS, project_id
        )
        document = db.get(Document, document_id)
        if document is None or document.project_id != project_id:
            raise PassageEvidenceValidationError(
                "Document does not belong to this project."
            )
        passage = PassageEvidenceRepository.get_passage_by_key_scoped(
            db, project_id, document_id, passage_key
        )
        if passage is None:
            raise PassageEvidenceNotFoundError(
                "Passage is not available in this project."
            )
        return PassageEvidenceService.create_from_passage(
            db,
            project_id,
            passage.id,
            trusted,
            control_ids=control_ids,
            origin=origin,
            finding_id=finding_id,
            mapping_reason=mapping_reason,
            commit=commit,
        )

    @staticmethod
    def suggest_for_control(
        db: Session,
        project_id: str,
        control_id: str,
        user_context: UserContext | None,
        *,
        limit: int = 5,
    ) -> list[PassageEvidenceView]:
        """Deterministically propose real passages for a control.

        Suggestions are always PROPOSED and never create a compliance decision.
        """

        trusted = PassageEvidenceService._trusted(
            db, user_context, Permission.RUN_ANALYSIS, project_id
        )
        control = PassageEvidenceService._get_control(db, control_id)
        if limit < 1:
            raise PassageEvidenceValidationError("limit must be at least 1.")

        keywords = list(CONTROL_KEYWORD_RULES.get(control_id, []))
        title_terms = [
            term
            for term in control.title.lower().replace("/", " ").split()
            if len(term) > 3
        ]
        query = " ".join(dict.fromkeys(keywords + title_terms + [control.title]))
        if not query.strip():
            return []

        retrieved = DocumentIntelligenceService.retrieve(
            db, project_id, query, trusted, limit=max(limit * 3, limit)
        )
        created: list[PassageEvidenceView] = []
        try:
            for result in retrieved:
                passage = PassageEvidenceRepository.get_passage_by_key(
                    db, result.document_id, result.passage_id
                )
                if passage is None or passage.project_id != project_id:
                    continue
                view = PassageEvidenceService.create_from_passage(
                    db,
                    project_id,
                    passage.id,
                    trusted,
                    control_ids=[control_id],
                    origin=ORIGIN_SUGGESTED,
                    mapping_reason=(
                        "Deterministic lexical match against control keywords."
                    ),
                    commit=False,
                )
                created.append(view)
                if len(created) >= limit:
                    break

            if created:
                AuditLogger.log_action(
                    db=db,
                    project_id=project_id,
                    action=AuditAction.EVIDENCE_SUGGESTED,
                    entity_type="ISOControl",
                    entity_id=control_id,
                    performed_by=trusted.user_id,
                    new_state={"suggested_count": len(created), "limit": limit},
                    comment="Deterministic passage suggestions generated.",
                )
            db.commit()
        except Exception:
            db.rollback()
            raise
        return created

    # ------------------------------------------------------------------
    # Review
    # ------------------------------------------------------------------

    @staticmethod
    def review_evidence(
        db: Session,
        evidence_id: str,
        decision: str,
        user_context: UserContext | None,
        *,
        notes: str | None = None,
    ) -> PassageEvidenceView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.REVIEW_GAP_ASSESSMENT)
        evidence = PassageEvidenceRepository.get(db, evidence_id)
        if evidence is None:
            raise PassageEvidenceNotFoundError("Passage evidence not found.")
        trusted.require_project_access(evidence.project_id)
        if decision not in (STATUS_ACCEPTED, STATUS_REJECTED):
            raise PassageEvidenceValidationError(
                "decision must be ACCEPTED or REJECTED."
            )
        if decision == STATUS_ACCEPTED:
            passage = (
                PassageEvidenceRepository.get_passage(
                    db, evidence.project_id, evidence.passage_id
                )
                if evidence.passage_id
                else None
            )
            source_status = PassageEvidenceService._source_status(evidence, passage)
            if source_status != SOURCE_CURRENT:
                raise PassageEvidenceValidationError(
                    f"Evidence cannot be accepted while source integrity is {source_status}."
                )

        previous = evidence.status
        evidence.status = decision
        evidence.reviewed_by = trusted.user_id
        evidence.reviewed_at = _now()
        evidence.review_notes = notes
        try:
            db.flush()
            AuditLogger.log_action(
                db=db,
                project_id=evidence.project_id,
                action=(
                    AuditAction.EVIDENCE_ACCEPTED
                    if decision == STATUS_ACCEPTED
                    else AuditAction.EVIDENCE_REJECTED
                ),
                entity_type="PassageEvidence",
                entity_id=evidence.id,
                performed_by=trusted.user_id,
                previous_state={"status": previous},
                new_state={"status": decision, "notes": notes},
                comment="Passage evidence review decision recorded.",
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
        db.refresh(evidence)
        links = PassageEvidenceRepository.list_links(db, evidence.id)
        passage = (
            PassageEvidenceRepository.get_passage(
                db, evidence.project_id, evidence.passage_id
            )
            if evidence.passage_id
            else None
        )
        return PassageEvidenceService._view(db, evidence, passage, links)

    @staticmethod
    def review_link(
        db: Session,
        link_id: str,
        decision: str,
        user_context: UserContext | None,
        *,
        notes: str | None = None,
    ) -> ControlLinkView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.REVIEW_GAP_ASSESSMENT)
        link = db.get(PassageEvidenceControlLink, link_id)
        if link is None:
            raise PassageEvidenceNotFoundError("Control link not found.")
        trusted.require_project_access(link.project_id)
        if decision not in (STATUS_ACCEPTED, STATUS_REJECTED):
            raise PassageEvidenceValidationError(
                "decision must be ACCEPTED or REJECTED."
            )
        if decision == STATUS_ACCEPTED:
            evidence = PassageEvidenceRepository.get(db, link.passage_evidence_id)
            if evidence is None or evidence.project_id != link.project_id:
                raise PassageEvidenceValidationError(
                    "Linked evidence is not available in this project."
                )
            if evidence.status != STATUS_ACCEPTED:
                raise PassageEvidenceValidationError(
                    "A control link cannot be accepted before the evidence is accepted."
                )
            passage = (
                PassageEvidenceRepository.get_passage(
                    db, evidence.project_id, evidence.passage_id
                )
                if evidence.passage_id
                else None
            )
            source_status = PassageEvidenceService._source_status(evidence, passage)
            if source_status != SOURCE_CURRENT:
                raise PassageEvidenceValidationError(
                    f"Control link cannot be accepted while source integrity is {source_status}."
                )

        previous = link.review_status
        link.review_status = decision
        link.reviewed_by = trusted.user_id
        link.reviewed_at = _now()
        link.review_notes = notes
        try:
            db.flush()
            AuditLogger.log_action(
                db=db,
                project_id=link.project_id,
                action=AuditAction.EVIDENCE_CONTROL_ASSOCIATED,
                entity_type="PassageEvidenceControlLink",
                entity_id=link.id,
                performed_by=trusted.user_id,
                previous_state={"review_status": previous},
                new_state={"review_status": decision, "notes": notes},
                comment="Passage evidence control association reviewed.",
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
        db.refresh(link)
        return PassageEvidenceService._link_view(db, link)

    @staticmethod
    def remove_link(
        db: Session,
        link_id: str,
        user_context: UserContext | None,
        *,
        reason: str | None = None,
    ) -> None:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.REVIEW_GAP_ASSESSMENT)
        link = db.get(PassageEvidenceControlLink, link_id)
        if link is None:
            raise PassageEvidenceNotFoundError("Control link not found.")
        trusted.require_project_access(link.project_id)
        project_id = link.project_id
        previous = {
            "evidence_id": link.passage_evidence_id,
            "control_id": link.control_id,
            "review_status": link.review_status,
        }
        try:
            db.delete(link)
            db.flush()
            AuditLogger.log_action(
                db=db,
                project_id=project_id,
                action=AuditAction.EVIDENCE_CONTROL_REMOVED,
                entity_type="PassageEvidenceControlLink",
                entity_id=link_id,
                performed_by=trusted.user_id,
                previous_state=previous,
                comment=reason or "Passage evidence control association removed.",
            )
            db.commit()
        except Exception:
            db.rollback()
            raise

    # ------------------------------------------------------------------
    # Reads
    # ------------------------------------------------------------------

    @staticmethod
    def get(
        db: Session,
        evidence_id: str,
        user_context: UserContext | None,
        *,
        project_id: str | None = None,
    ) -> PassageEvidenceView:
        trusted = require_trusted_context(user_context, db=db)
        trusted.require_permission(Permission.VIEW_PROJECT)
        evidence = PassageEvidenceRepository.get(db, evidence_id)
        if evidence is None:
            raise PassageEvidenceNotFoundError("Passage evidence not found.")
        trusted.require_project_access(evidence.project_id)
        if project_id is not None and evidence.project_id != project_id:
            raise PassageEvidenceNotFoundError("Passage evidence not found.")
        links = PassageEvidenceRepository.list_links(db, evidence.id)
        passage = (
            PassageEvidenceRepository.get_passage(
                db, evidence.project_id, evidence.passage_id
            )
            if evidence.passage_id
            else None
        )
        return PassageEvidenceService._view(db, evidence, passage, links)

    @staticmethod
    def list_for_document(
        db: Session,
        project_id: str,
        document_id: str,
        user_context: UserContext | None,
        *,
        include_reviewed: bool = True,
    ) -> list[PassageEvidenceView]:
        PassageEvidenceService._trusted(
            db, user_context, Permission.VIEW_PROJECT, project_id
        )
        rows = PassageEvidenceRepository.list_for_document(
            db, project_id, document_id, include_reviewed=include_reviewed
        )
        views: list[PassageEvidenceView] = []
        for evidence in rows:
            links = PassageEvidenceRepository.list_links(db, evidence.id)
            passage = (
                PassageEvidenceRepository.get_passage(
                    db, project_id, evidence.passage_id
                )
                if evidence.passage_id
                else None
            )
            views.append(
                PassageEvidenceService._view(db, evidence, passage, links)
            )
        return views

    @staticmethod
    def list_for_control(
        db: Session,
        project_id: str,
        control_id: str,
        user_context: UserContext | None,
        *,
        include_rejected: bool = False,
    ) -> list[PassageEvidenceControlLinkView]:
        PassageEvidenceService._trusted(
            db, user_context, Permission.VIEW_PROJECT, project_id
        )
        PassageEvidenceService._get_control(db, control_id)
        rows = PassageEvidenceRepository.list_for_control(
            db, project_id, control_id, include_rejected=include_rejected
        )
        views: list[PassageEvidenceControlLinkView] = []
        for evidence, link in rows:
            passage = (
                PassageEvidenceRepository.get_passage(
                    db, project_id, evidence.passage_id
                )
                if evidence.passage_id
                else None
            )
            views.append(
                PassageEvidenceControlLinkView(
                    evidence=PassageEvidenceService._view(
                        db, evidence, passage, [link]
                    ),
                    link=PassageEvidenceService._link_view(db, link),
                )
            )
        return views