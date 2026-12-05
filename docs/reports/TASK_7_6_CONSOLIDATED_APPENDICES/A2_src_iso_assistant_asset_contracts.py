"""Asset Inventory domain contracts (TASK 7.6.1).

Read models returned by :class:`AssetInventoryService`. Pydantic v2 with closed
schemas. These are presentation/service contracts only; the ORM models in
``iso_assistant.db.models`` remain the persistence source of truth.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class AssetError(ValueError):
    """Base error for asset inventory operations."""


class AssetNotFoundError(LookupError):
    """Raised when an asset does not exist within the project."""


class AssetIntegrityError(ValueError):
    """Raised when an asset operation violates an integrity invariant."""


class AssetTransitionError(ValueError):
    """Raised when a lifecycle transition is not allowed."""


class AssetSummary(BaseModel):
    """Lightweight list row for an asset."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: str
    asset_code: str
    name: str
    category: str
    asset_type: str
    status: str
    owner_user_id: str | None
    custodian_user_id: str | None
    business_criticality: str
    information_classification: str
    confidentiality: str
    integrity: str
    availability: str
    created_at: datetime
    updated_at: datetime


class AssetView(BaseModel):
    """Full asset detail including classification and ownership."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: str
    project_id: str
    asset_code: str
    name: str
    description: str
    category: str
    asset_type: str
    owner_user_id: str | None
    custodian_user_id: str | None
    organizational_area: str
    registration_source: str
    confidentiality: str
    integrity: str
    availability: str
    business_criticality: str
    information_classification: str
    regulatory_relevance: str
    status: str
    archived_at: datetime | None
    created_by: str
    created_at: datetime
    updated_at: datetime


class AssetRelationshipView(BaseModel):
    """One managed asset-to-asset relationship."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    relationship_id: str
    asset_id: str
    related_asset_id: str
    related_asset_code: str
    related_asset_name: str
    relationship_type: str
    rationale: str
    created_by: str
    created_at: datetime


class AssetRiskLinkView(BaseModel):
    """One asset-to-risk link with risk context (read model)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    link_id: str
    risk_id: str
    risk_title: str
    risk_status: str
    inherent_risk_level: str | None
    residual_risk_level: str | None
    treatment_status: str
    relation_type: str
    rationale: str
    created_by: str
    created_at: datetime


class AssetControlLinkView(BaseModel):
    """One asset-to-control link.

    This is a *catalog* association to an ``ISOControl``. It is NOT evidence of
    implementation; ``implementation_status`` is a best-effort read-only projection
    from the project's ``ControlImplementation`` (None when no implementation row
    exists). SoA applicability is obtained separately through the SoA service.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    link_id: str
    control_id: str
    control_title: str | None
    purpose: str
    provenance: str
    implementation_status: str | None = None
    created_by: str
    created_at: datetime


class LinkableRisk(BaseModel):
    """A project risk selectable for linking to an asset (UI read model)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    risk_id: str
    title: str
    treatment_status: str


class AssetEvidenceLinkView(BaseModel):
    """One asset-to-evidence link."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    link_id: str
    passage_evidence_id: str
    purpose: str
    provenance: str
    created_by: str
    created_at: datetime


class AssetRiskContext(BaseModel):
    """Asset-centric view of linked risks and controls/evidence (read model)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset: AssetView
    relationships: list[AssetRelationshipView] = Field(default_factory=list)
    risks: list[AssetRiskLinkView] = Field(default_factory=list)
    controls: list[AssetControlLinkView] = Field(default_factory=list)
    evidence: list[AssetEvidenceLinkView] = Field(default_factory=list)


class RiskAssetContext(BaseModel):
    """Risk-centric view of linked assets (read model)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    risk_id: str
    assets: list[AssetSummary] = Field(default_factory=list)


class AssetHistoryEntry(BaseModel):
    """One audit history entry for an asset."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    action: str
    performed_by: str
    timestamp: datetime
    comment: str | None
    new_state: dict | None


__all__ = [
    "AssetControlLinkView",
    "AssetError",
    "AssetEvidenceLinkView",
    "AssetHistoryEntry",
    "AssetIntegrityError",
    "AssetNotFoundError",
    "AssetRelationshipView",
    "AssetRiskContext",
    "AssetRiskLinkView",
    "AssetSummary",
    "AssetTransitionError",
    "AssetView",
    "LinkableRisk",
    "RiskAssetContext",
]