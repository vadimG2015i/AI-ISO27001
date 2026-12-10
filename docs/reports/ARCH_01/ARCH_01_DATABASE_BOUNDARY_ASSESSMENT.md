# ARCH-01 Database Boundary Assessment

> Scope: `src/iso_assistant/db/models.py` (75 tables parsed), `db/migrations.py` (SCHEMA_VERSION=19, versions 1–19), connection/repository modules. No DB was opened or migrated in this read-only audit. **VERIFIED FACT** unless marked INFERENCE.

## 1. Table ownership (as-is)

**Platform-candidate tables (generic mechanics, ISO-hosted schema):** `projects` (Project:33), `audit_logs` (AuditLog:541), `local_users` (1495), `project_memberships` (1583), `auth_sessions` (1653), `security_events` (1689), `workflow_runs` (1727), `workflow_node_runs` (1789), `task_queue` (1835), `task_attempts` (1883). Even these carry ISO-context FKs (e.g. project membership ties identity to the ISO `projects` table; audit rows use ISO `AuditAction` enum values).

**ISO-domain tables (majority, ~65):** `iso_controls`, `control_evidence_links`, `gap_assessments`, `risk_items` + full risk family (`risks`, `risk_treatments`, residual/acceptance/review/escalation tables), `soa_items/versions/version_items`, `control_implementations`, `control_effectiveness_reviews`, `ai_risk_draft_runs`, `semantic_analysis_runs`, `findings`, `evidence` + source locations, `assessment_reports/exports`, criterion sets/links, `assessment_snapshots/jobs`, asset family (`information_assets`, relationships, links), document intelligence family (`document_classifications/sections/passages`, `passage_evidence` + control links), ISMS governance family (objectives/metrics, internal audit programs/engagements/findings, nonconformities/corrective actions, management reviews + links), `documents` (ingestion — generic mechanics, ISO usage).

**Mixed-responsibility tables:** `documents` (generic ingestion fields + ISO classification linkage via separate tables), `evidence`/`findings` (generic shape, ISO semantics via FKs to controls/assets), `workflow_runs`/`task_queue` (generic execution rows whose audit/permission vocabulary is ISO), `audit_logs` (generic columns, ISO enum domain).

## 2. Coupling findings

- **F04 (HIGH):** single `models.py` + single migration chain v1–v19; every migration assumes the ISO schema universe. A second domain's tables would have to join the same chain/file — domain-owned migrations are impossible today. Migration v19 (AUTO-02) adds only `task_queue`/`task_attempts` — even platform-execution tables landed inside the ISO schema module.
- Shared generic entities embed ISO assumptions: `projects` is the tenancy root for ISO membership/permissions; `AuditAction` enum (constants.py:354) enumerates ISO actions inside the generic audit table's domain; foreign keys from evidence/passage tables to `iso_controls` hard-bind retrieval infrastructure to the domain.
- Project isolation is real (membership-scoped queries) but is **project** isolation, not **domain** isolation: there is one domain, so no cross-domain leakage test exists.

## 3. Target ownership map (recommendation — no immediate rewrite)

| Group | Target owner | Examples | Migration rule |
|---|---|---|---|
| Platform | Core schema (namespaced `platform_*` or schema-owned module) | users/sessions/memberships, audit_events, workflow_runs, task_queue | Core migrations only; versioned independently |
| ISO Domain | ISO Domain Pack schema module | iso_controls, risk family, SoA, governance, assessment* | Domain migrations run only when pack installed |
| Shared ingestion | Core document infrastructure (generic fields) | documents, passages (generic part) | Core; domain links in domain schema |
| Mixed today | Split by column/FK audit | audit_logs→audit_events+ISO action mapping; evidence→generic evidence + domain links | Strangler: new tables first, views/compat second |

**INFERENCE:** strangler approach (new neutral tables alongside, dual-write off, cut over per consumer) fits the codebase better than big-bang schema rewrite; `PersistenceAdapter` (P8-03) should mediate during transition.

## 4. Second-domain DB verdict

Independent domain entities/versioning: **FAIL today** (see SECOND_DOMAIN test #2/#9). Nothing prevents *adding* tables to the monolith schema, but ownership, isolation and independent migration/versioning do not exist.
