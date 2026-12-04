"""Extensible document classification taxonomy (Milestone 7.1.2).

The taxonomy is a closed, application-owned set of categories. AI output is
validated against it; arbitrary model-generated category names are never
trusted. Add a category here (and, if needed, a migration/backfill) to extend
the taxonomy without touching the rest of the application.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentCategory:
    """One classification category with indicative keywords."""

    code: str
    label: str
    keywords: tuple[str, ...]
    description: str = ""


DOCUMENT_CATEGORIES: tuple[DocumentCategory, ...] = (
    DocumentCategory(
        "INFORMATION_SECURITY_POLICY",
        "Information Security Policy",
        ("information security policy", "infosec policy", "security policy", "isms policy"),
        "Top-level information security management policy.",
    ),
    DocumentCategory(
        "ACCESS_CONTROL_POLICY",
        "Access Control Policy",
        ("access control policy", "access control", "authentication policy", "password policy"),
        "Access provisioning, authentication and authorization rules.",
    ),
    DocumentCategory(
        "ASSET_MANAGEMENT_POLICY",
        "Asset Management Policy",
        ("asset management", "asset inventory", "asset register", "asset ownership"),
        "Inventory, ownership and classification of assets.",
    ),
    DocumentCategory(
        "RISK_ASSESSMENT",
        "Risk Assessment",
        ("risk assessment", "risk analysis", "risk register", "risk methodology"),
        "Risk identification, analysis and evaluation.",
    ),
    DocumentCategory(
        "RISK_TREATMENT_PLAN",
        "Risk Treatment Plan",
        ("risk treatment", "treatment plan", "risk mitigation", "residual risk"),
        "Selected treatment options, owners and timelines.",
    ),
    DocumentCategory(
        "BUSINESS_CONTINUITY_PLAN",
        "Business Continuity Plan",
        ("business continuity", "continuity plan", "disaster recovery", "bcp", "drp"),
        "Continuity and recovery arrangements.",
    ),
    DocumentCategory(
        "INCIDENT_RESPONSE_PROCEDURE",
        "Incident Response Procedure",
        ("incident response", "security incident", "incident management", "incident report"),
        "Detection, reporting and handling of incidents.",
    ),
    DocumentCategory(
        "CHANGE_MANAGEMENT_PROCEDURE",
        "Change Management Procedure",
        ("change management", "change request", "change control", "change advisory"),
        "Controlled change to systems and processes.",
    ),
    DocumentCategory(
        "SUPPLIER_SECURITY_POLICY",
        "Supplier Security Policy",
        ("supplier security", "third party", "third-party", "vendor management", "supply chain"),
        "Security requirements for suppliers and third parties.",
    ),
    DocumentCategory(
        "HUMAN_RESOURCES_SECURITY_POLICY",
        "Human Resources Security Policy",
        ("human resources security", "hr security", "employee screening", "joiner mover leaver"),
        "People security controls across employment.",
    ),
    DocumentCategory(
        "SECURITY_AWARENESS_AND_TRAINING",
        "Security Awareness and Training",
        ("security awareness", "security training", "awareness programme", "phishing simulation"),
        "Awareness and competence activities.",
    ),
    DocumentCategory(
        "BACKUP_AND_RECOVERY_PROCEDURE",
        "Backup and Recovery Procedure",
        ("backup and recovery", "backup procedure", "restore procedure", "backup policy"),
        "Backup, restore and recovery operations.",
    ),
    DocumentCategory(
        "NETWORK_SECURITY_STANDARD",
        "Network Security Standard",
        ("network security", "network standard", "firewall", "segmentation", "network architecture"),
        "Network protection and segmentation requirements.",
    ),
    DocumentCategory(
        "SYSTEM_SECURITY_PROCEDURE",
        "System Security Procedure",
        ("system hardening", "secure configuration", "system security", "patch management"),
        "Secure configuration and operation of systems.",
    ),
    DocumentCategory(
        "AUDIT_REPORT",
        "Audit Report",
        ("audit report", "audit findings", "audit evidence", "internal audit"),
        "Internal or external audit results.",
    ),
    DocumentCategory(
        "STATEMENT_OF_APPLICABILITY",
        "Statement of Applicability",
        ("statement of applicability", "soa", "applicability"),
        "Statement of Applicability and control exclusions.",
    ),
    DocumentCategory(
        "OTHER",
        "Other / Unknown",
        (),
        "No category matched or classification is inconclusive.",
    ),
)

CATEGORY_BY_CODE: dict[str, DocumentCategory] = {
    category.code: category for category in DOCUMENT_CATEGORIES
}

OTHER_CATEGORY_CODE = "OTHER"


def validate_category(value: str) -> str:
    """Return the canonical category code or raise ``ValueError``.

    Accepts a code (preferred) or an exact, case-insensitive label. Unknown
    values are rejected so AI output cannot introduce trusted categories.
    """

    if not isinstance(value, str) or not value.strip():
        raise ValueError("Category must be a non-empty string.")
    candidate = value.strip()
    if candidate in CATEGORY_BY_CODE:
        return candidate
    lowered = candidate.lower()
    for category in DOCUMENT_CATEGORIES:
        if category.label.lower() == lowered:
            return category.code
    raise ValueError(f"Unknown document category: {candidate!r}")


def classify_by_keywords(text: str) -> list[tuple[str, float]]:
    """Return ``(category_code, score)`` pairs ordered by descending score.

    Deterministic, explainable and independent of any LLM. A score is the
    number of distinct keyword occurrences found in ``text`` (case-insensitive).
    """

    if not text:
        return []
    haystack = text.lower()
    scored: list[tuple[str, float]] = []
    for category in DOCUMENT_CATEGORIES:
        if category.code == OTHER_CATEGORY_CODE:
            continue
        score = 0.0
        for keyword in category.keywords:
            occurrences = haystack.count(keyword)
            if occurrences:
                # Longer, more specific keywords weigh more.
                score += occurrences * (1.0 + min(len(keyword), 40) / 40.0)
        if score > 0:
            scored.append((category.code, round(score, 3)))
    scored.sort(key=lambda item: (-item[1], item[0]))
    return scored


__all__ = [
    "CATEGORY_BY_CODE",
    "DOCUMENT_CATEGORIES",
    "OTHER_CATEGORY_CODE",
    "DocumentCategory",
    "classify_by_keywords",
    "validate_category",
]