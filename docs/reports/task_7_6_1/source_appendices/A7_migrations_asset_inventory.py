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


MIGRATIONS: tuple[Migration, ...] = (
