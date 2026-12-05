class InformationAsset(Base):
    """A managed information asset (TASK 7.6.1).

    An asset is a first-class domain entity, not free text on a risk. It carries
    ownership, classification/criticality, an explicit lifecycle and managed
    relationships to other assets, risks, controls and evidence. Assets are
    project-scoped and never physically deleted when linked; the lifecycle moves
    them to INACTIVE/DISPOSED instead so history is preserved.
    """

    __tablename__ = "information_assets"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "asset_code", name="uq_information_assets_project_code"
        ),
        Index("ix_information_assets_project_status", "project_id", "status"),
        Index("ix_information_assets_project_category", "project_id", "category"),
        Index("ix_information_assets_project_owner", "project_id", "owner_user_id"),
        Index(
            "ix_information_assets_project_criticality",
            "project_id",
            "business_criticality",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    asset_code = Column(String(64), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=False, default="")
    category = Column(String(64), nullable=False)
    asset_type = Column(String(64), nullable=False, default="")

    owner_user_id = Column(
        String(36), ForeignKey("local_users.id", ondelete="SET NULL"), nullable=True
    )
    custodian_user_id = Column(
        String(36), ForeignKey("local_users.id", ondelete="SET NULL"), nullable=True
    )
    organizational_area = Column(String(128), nullable=False, default="")
    registration_source = Column(String(64), nullable=False, default="MANUAL")

    confidentiality = Column(String(32), nullable=False, default="")
    integrity = Column(String(32), nullable=False, default="")
    availability = Column(String(32), nullable=False, default="")
    business_criticality = Column(String(32), nullable=False, default="")
    information_classification = Column(String(32), nullable=False, default="")
    regulatory_relevance = Column(Text, nullable=False, default="")

    status = Column(String(32), nullable=False, default="DRAFT")
    archived_at = Column(DateTime, nullable=True)

    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    project = relationship("Project", back_populates="assets")


class AssetRelationship(Base):
    """A managed relationship between two assets in the same project."""

    __tablename__ = "asset_relationships"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "asset_id",
            "related_asset_id",
            "relationship_type",
            name="uq_asset_relationships_identity",
        ),
        Index("ix_asset_relationships_asset", "asset_id"),
        Index("ix_asset_relationships_related", "related_asset_id"),
        Index("ix_asset_relationships_project", "project_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    asset_id = Column(
        String(36),
        ForeignKey("information_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    related_asset_id = Column(
        String(36),
        ForeignKey("information_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    relationship_type = Column(String(32), nullable=False)
    rationale = Column(Text, nullable=False, default="")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class AssetRiskLink(Base):
    """A managed link between an asset and a risk, with relation + rationale."""

    __tablename__ = "asset_risk_links"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "asset_id",
            "risk_id",
            name="uq_asset_risk_links_identity",
        ),
        Index("ix_asset_risk_links_asset", "asset_id"),
        Index("ix_asset_risk_links_risk", "risk_id"),
        Index("ix_asset_risk_links_project", "project_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    asset_id = Column(
        String(36),
        ForeignKey("information_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    risk_id = Column(
        String(36),
        ForeignKey("risks.id", ondelete="CASCADE"),
        nullable=False,
    )
    relation_type = Column(String(32), nullable=False, default="AFFECTS")
    rationale = Column(Text, nullable=False, default="")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class AssetControlLink(Base):
    """A managed link between an asset and an implemented control."""

    __tablename__ = "asset_control_links"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "asset_id",
            "control_id",
            name="uq_asset_control_links_identity",
        ),
        Index("ix_asset_control_links_asset", "asset_id"),
        Index("ix_asset_control_links_control", "control_id"),
        Index("ix_asset_control_links_project", "project_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    asset_id = Column(
        String(36),
        ForeignKey("information_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    control_id = Column(
        String(32),
        ForeignKey("iso_controls.id", ondelete="CASCADE"),
        nullable=False,
    )
    purpose = Column(Text, nullable=False, default="")
    provenance = Column(String(64), nullable=False, default="MANUAL")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)


class AssetEvidenceLink(Base):
    """A managed link between an asset and passage evidence.

    This does not duplicate Evidence/PassageEvidence; it only records an
    asset-to-evidence association with provenance. It never asserts conformity.
    """

    __tablename__ = "asset_evidence_links"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "asset_id",
            "passage_evidence_id",
            name="uq_asset_evidence_links_identity",
        ),
        Index("ix_asset_evidence_links_asset", "asset_id"),
        Index("ix_asset_evidence_links_evidence", "passage_evidence_id"),
        Index("ix_asset_evidence_links_project", "project_id"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    asset_id = Column(
        String(36),
        ForeignKey("information_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    passage_evidence_id = Column(
        String(36),
        ForeignKey("passage_evidence.id", ondelete="CASCADE"),
        nullable=False,
    )
    purpose = Column(Text, nullable=False, default="")
    provenance = Column(String(64), nullable=False, default="MANUAL")
    created_by = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC), nullable=False)
