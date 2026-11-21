"""Control Mapping Service for linking Document Evidence to ISO/IEC 27001:2022 Controls.

Responsibilities:
- Deterministic and rule-based candidate mapping (evidence <-> control).
- Bidirectional queries: get all controls for an evidence, get all evidence for a control.
- Deduplication and idempotency: prevents duplicate links.
- Human review workflow: accept, reject, or modify mappings with audit tracking.
- Non-conflation guard: automated mapping does NOT equal compliance approval or Gap Assessment approval.
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from iso_assistant.constants import AuditAction, Permission
from iso_assistant.db.models import ControlEvidenceLink, Document, ISOControl
from iso_assistant.domain_config import UserContext, require_trusted_context
from iso_assistant.security.audit_logger import AuditLogger
from iso_assistant.utils.logger import get_logger

logger = get_logger(__name__)


# Deterministic keyword dictionary mapping controls to indicative domain terms
CONTROL_KEYWORD_RULES: dict[str, list[str]] = {
    "A.5.15": ["access control", "user access", "privileged access", "credentials", "authentication", "authorization"],
    "A.5.16": ["identity management", "user identity", "onboarding", "deprovisioning", "user registration"],
    "A.5.17": ["authentication information", "passwords", "mfa", "multi-factor", "tokens", "pin"],
    "A.5.18": ["access rights", "access review", "quarterly review", "least privilege", "role-based"],
    "A.5.19": ["supplier", "third party", "vendor", "partner security", "supply chain"],
    "A.5.20": ["supplier agreement", "vendor contract", "sla", "supplier security requirements"],
    "A.5.23": ["cloud services", "saas", "iaas", "paas", "cloud security"],
    "A.5.24": ["incident management", "security incident", "incident response", "incident detection"],
    "A.5.25": ["incident assessment", "security event", "incident classification", "security weakness"],
    "A.5.29": ["business continuity", "disaster recovery", "disruption", "resilience", "redundancy"],
    "A.5.30": ["ict readiness", "backup recovery", "failover", "rto", "rpo"],
    "A.5.31": ["legal requirements", "statutory", "regulatory", "compliance obligations"],
    "A.5.32": ["intellectual property", "copyright", "proprietary", "patent", "trademark"],
    "A.5.33": ["protection of records", "record retention", "archiving", "tamper protection"],
    "A.5.34": ["privacy", "pii", "gdpr", "personal data", "data protection"],
    "A.5.35": ["independent review", "audit", "compliance inspection", "external review"],
    "A.6.1": ["screening", "background check", "pre-employment", "vetting"],
    "A.6.2": ["terms of employment", "employment agreement", "contractual obligations", "job description"],
    "A.6.3": ["security awareness", "training", "education", "phishing campaign"],
    "A.6.4": ["disciplinary process", "security breach sanction", "policy violation"],
    "A.6.5": ["responsibilities after termination", "offboarding", "exit interview", "asset return"],
    "A.7.1": ["physical perimeter", "security perimeter", "fences", "gates", "biometric entry"],
    "A.7.2": ["physical entry", "badge access", "reception", "visitor log", "mantrap"],
    "A.7.3": ["securing offices", "rooms and facilities", "server room", "data center"],
    "A.7.4": ["physical security monitoring", "cctv", "surveillance", "intrusion alarm"],
    "A.8.1": ["endpoint devices", "laptop", "mobile device", "workstation", "mdm", "edr"],
    "A.8.2": ["privileged access rights", "admin account", "root", "pam", "superuser"],
    "A.8.3": ["information access restriction", "need to know", "data classification access"],
    "A.8.5": ["secure authentication", "sso", "saml", "oidc", "biometrics"],
    "A.8.7": ["malware", "antivirus", "endpoint protection", "ransomware", "trojan"],
    "A.8.8": ["vulnerability management", "vulnerability scan", "patching", "cve", "penetration test"],
    "A.8.9": ["configuration management", "baseline configuration", "hardening", "iac"],
    "A.8.10": ["information deletion", "data erasure", "crypto shredding", "degaussing"],
    "A.8.11": ["data masking", "pseudonymization", "anonymization", "tokenization"],
    "A.8.12": ["data leakage prevention", "dlp", "exfiltration", "clipboard restrictions"],
    "A.8.13": ["backup", "backup restoration", "snapshot", "immutable backup", "recovery drill"],
    "A.8.15": ["logging", "audit log", "siem", "event log", "log retention", "syslog"],
    "A.8.16": ["monitoring", "network monitoring", "soc", "intrusion detection", "alerting"],
    "A.8.20": ["network security", "firewall", "vpn", "routing", "switch security"],
    "A.8.21": ["security of network services", "isp", "bandwidth", "leased line"],
    "A.8.22": ["segregation of networks", "vlan", "dmz", "microsegmentation", "subnets"],
    "A.8.23": ["web filtering", "url categorization", "proxy", "dns filter"],
    "A.8.24": ["cryptography", "encryption", "tls", "aes", "kms", "key management"],
    "A.8.25": ["secure development", "sdlc", "devsecops", "secure lifecycle"],
    "A.8.28": ["secure coding", "code review", "owasp", "sast", "source code security"],
    "Clause.4.1": ["context of the organization", "external and internal issues", "business environment"],
    "Clause.4.2": ["interested parties", "stakeholders", "regulatory requirements", "customer expectations"],
    "Clause.4.3": ["scope of the isms", "isms boundaries", "organizational scope", "applicable boundaries"],
    "Clause.5.1": ["management commitment", "leadership", "security objectives", "resource allocation"],
    "Clause.5.2": ["security policy", "information security policy", "management approval"],
    "Clause.5.3": ["roles and responsibilities", "ciso", "security officer", "raci"],
    "Clause.6.1.2": ["risk assessment process", "risk methodology", "threat and vulnerability identification"],
    "Clause.6.1.3": ["risk treatment process", "statement of applicability", "soa", "treatment plan"],
    "Clause.7.2": ["competence", "security qualifications", "employee skills"],
    "Clause.7.3": ["awareness", "security culture", "policy dissemination"],
    "Clause.8.1": ["operational planning", "control execution", "isms operations"],
    "Clause.9.1": ["monitoring and measurement", "kpi", "security metrics", "performance evaluation"],
    "Clause.9.2": ["internal audit", "audit program", "audit schedule", "lead auditor"],
    "Clause.9.3": ["management review", "executive review", "annual isms review"],
    "Clause.10.1": ["continual improvement", "corrective actions", "nonconformity"],
}


class ControlMappingService:
    """Provides traceable bidirectional mapping between compliance evidence and ISO 27001 controls."""

    @staticmethod
    def map_evidence_to_control(
        db: Session,
        project_id: str,
        control_id: str,
        evidence_id: str,
        mapping_reason: str,
        mapping_source: str = "MANUAL_AUDITOR",
        confidence_score: float | None = None,
        user_context: UserContext | None = None,
    ) -> ControlEvidenceLink:
        """Creates a traceable link between a Document (evidence) and an ISO Control.

        Guarantees:
        - Control and Document must exist and belong to the same project scope.
        - Idempotent: returns existing link if already present without duplicating.
        - Audit trail logging.
        """
        user_context = require_trusted_context(user_context, db=db)
        user_context.require_permission(Permission.REVIEW_GAP_ASSESSMENT)
        user_context.require_project_access(project_id)

        control = db.query(ISOControl).filter(ISOControl.id == control_id).first()
        if not control:
            raise ValueError(f"Control with id '{control_id}' does not exist.")

        document = db.query(Document).filter(Document.id == evidence_id, Document.project_id == project_id).first()
        if not document:
            raise ValueError(f"Evidence document with id '{evidence_id}' does not exist in project '{project_id}'.")

        # Check existing mapping to preserve idempotency
        existing = (
            db.query(ControlEvidenceLink)
            .filter(
                ControlEvidenceLink.project_id == project_id,
                ControlEvidenceLink.control_id == control_id,
                ControlEvidenceLink.evidence_id == evidence_id,
            )
            .first()
        )
        if existing:
            return existing

        link = ControlEvidenceLink(
            project_id=project_id,
            control_id=control_id,
            evidence_id=evidence_id,
            mapping_source=mapping_source,
            mapping_reason=mapping_reason,
            confidence_score=confidence_score,
            review_status="PROPOSED" if mapping_source != "MANUAL_AUDITOR" else "ACCEPTED",
            reviewed_by=user_context.user_id,
            reviewed_at=datetime.now(UTC),
        )
        try:
            db.add(link)
            db.flush()
            AuditLogger.log_action(
                db=db,
                project_id=project_id,
                action=AuditAction.CONTROL_MAPPED,
                entity_type="ControlEvidenceLink",
                entity_id=link.id,
                performed_by=user_context.user_id,
                new_state={
                    "control_id": control_id,
                    "evidence_id": evidence_id,
                    "mapping_source": mapping_source,
                    "review_status": link.review_status,
                },
                comment=f"Mapped evidence {evidence_id} to control {control_id}: {mapping_reason}",
            )
            db.commit()
            db.refresh(link)
        except IntegrityError:
            db.rollback()
            # Handle concurrent insert race safely
            existing = (
                db.query(ControlEvidenceLink)
                .filter(
                    ControlEvidenceLink.project_id == project_id,
                    ControlEvidenceLink.control_id == control_id,
                    ControlEvidenceLink.evidence_id == evidence_id,
                )
                .first()
            )
            if existing:
                return existing
            raise
        except Exception:
            db.rollback()
            raise

        return link

    @classmethod
    def discover_mappings_for_document(
        cls,
        db: Session,
        project_id: str,
        document_id: str,
        user_context: UserContext | None = None,
    ) -> list[ControlEvidenceLink]:
        """Scans document text using deterministic keyword rules to propose candidate mappings.

        IMPORTANT:
        - Proposed mappings have review_status='PROPOSED'.
        - They do NOT represent compliance verdicts or approved Gap Assessments.
        - Only human auditors can formally accept or reject candidate mappings.
        """
        user_context = require_trusted_context(user_context, db=db)
        user_context.require_permission(Permission.REVIEW_GAP_ASSESSMENT)
        user_context.require_project_access(project_id)

        document = db.query(Document).filter(Document.id == document_id, Document.project_id == project_id).first()
        if not document or not document.raw_text:
            return []

        text_lower = document.raw_text.lower()
        created_links: list[ControlEvidenceLink] = []

        for control_id, keywords in CONTROL_KEYWORD_RULES.items():
            matched_keywords = [kw for kw in keywords if kw in text_lower]
            if matched_keywords:
                # Deterministic confidence based on proportion of matched domain terms
                confidence = min(round(len(matched_keywords) / max(len(keywords) // 2, 1), 2), 1.0)
                reason = f"Automated keyword rule match on terms: {', '.join(matched_keywords)}"
                link = cls.map_evidence_to_control(
                    db=db,
                    project_id=project_id,
                    control_id=control_id,
                    evidence_id=document_id,
                    mapping_reason=reason,
                    mapping_source="AUTOMATED_RULE",
                    confidence_score=confidence,
                    user_context=user_context,
                )
                created_links.append(link)

        return created_links

    @staticmethod
    def get_evidence_for_control(
        db: Session,
        project_id: str,
        control_id: str,
        include_rejected: bool = False,
        user_context: UserContext | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieves all evidence documents mapped to a specific ISO Control."""
        user_context = require_trusted_context(user_context, db=db)
        user_context.require_permission(Permission.VIEW_PROJECT)
        user_context.require_project_access(project_id)

        query = (
            db.query(ControlEvidenceLink, Document)
            .join(Document, ControlEvidenceLink.evidence_id == Document.id)
            .filter(
                ControlEvidenceLink.project_id == project_id,
                ControlEvidenceLink.control_id == control_id,
            )
        )
        if not include_rejected:
            query = query.filter(ControlEvidenceLink.review_status != "REJECTED")

        results = query.all()
        return [
            {
                "mapping_id": link.id,
                "control_id": link.control_id,
                "evidence_id": doc.id,
                "filename": doc.filename,
                "file_type": doc.file_type,
                "mapping_source": link.mapping_source,
                "mapping_reason": link.mapping_reason,
                "confidence_score": link.confidence_score,
                "review_status": link.review_status,
                "reviewed_by": link.reviewed_by,
                "reviewed_at": link.reviewed_at,
            }
            for link, doc in results
        ]

    @staticmethod
    def get_controls_for_evidence(
        db: Session,
        project_id: str,
        evidence_id: str,
        include_rejected: bool = False,
        user_context: UserContext | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieves all ISO Controls mapped to a specific evidence document."""
        user_context = require_trusted_context(user_context, db=db)
        user_context.require_permission(Permission.VIEW_PROJECT)
        user_context.require_project_access(project_id)

        query = (
            db.query(ControlEvidenceLink, ISOControl)
            .join(ISOControl, ControlEvidenceLink.control_id == ISOControl.id)
            .filter(
                ControlEvidenceLink.project_id == project_id,
                ControlEvidenceLink.evidence_id == evidence_id,
            )
        )
        if not include_rejected:
            query = query.filter(ControlEvidenceLink.review_status != "REJECTED")

        results = query.all()
        return [
            {
                "mapping_id": link.id,
                "control_id": ctrl.id,
                "title": ctrl.title,
                "category": ctrl.category,
                "theme": ctrl.theme,
                "mapping_source": link.mapping_source,
                "mapping_reason": link.mapping_reason,
                "confidence_score": link.confidence_score,
                "review_status": link.review_status,
                "reviewed_by": link.reviewed_by,
                "reviewed_at": link.reviewed_at,
            }
            for link, ctrl in results
        ]

    @staticmethod
    def review_mapping(
        db: Session,
        mapping_id: str,
        decision: str,  # ACCEPTED or REJECTED
        user_context: UserContext,
        notes: str | None = None,
    ) -> ControlEvidenceLink:
        """Human review action allowing auditor to accept, reject, or modify an evidence mapping.

        Preserves:
        - Audit trail logging of human reviewer identity, timestamp, and notes.
        - Previous state vs new state.
        """
        user_context = require_trusted_context(user_context, db=db)
        user_context.require_permission(Permission.REVIEW_GAP_ASSESSMENT)

        if decision not in ("ACCEPTED", "REJECTED", "MODIFIED"):
            raise ValueError(f"Invalid review decision '{decision}'. Must be ACCEPTED, REJECTED, or MODIFIED.")

        link = db.query(ControlEvidenceLink).filter(ControlEvidenceLink.id == mapping_id).first()
        if not link:
            raise ValueError(f"Mapping with id '{mapping_id}' not found.")
        user_context.require_project_access(link.project_id)

        prev_status = link.review_status
        link.review_status = decision
        link.reviewed_by = user_context.user_id
        link.reviewed_at = datetime.now(UTC)
        link.review_notes = notes

        try:
            db.flush()
            AuditLogger.log_action(
                db=db,
                project_id=link.project_id,
                action=AuditAction.CONTROL_MAPPED,
                entity_type="ControlEvidenceLink",
                entity_id=link.id,
                performed_by=user_context.user_id,
                previous_state={"review_status": prev_status},
                new_state={"review_status": decision, "notes": notes},
                comment=f"Auditor {user_context.user_id} reviewed mapping {mapping_id}: {decision}. Notes: {notes or 'None'}",
            )
            db.commit()
            db.refresh(link)
        except Exception:
            db.rollback()
            raise
        return link
