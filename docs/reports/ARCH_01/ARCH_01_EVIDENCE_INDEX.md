# ARCH-01 Evidence Index

## Method & commands (read-only)

| Action | Command / method | Result |
|---|---|---|
| Git snapshot before | `git branch --show-current`, `rev-parse HEAD`, upstream, `status --short` → `%TEMP%\kilo\arch01\status_before.txt` | `feature/milestone-7-10` @ `54f0f7b…`, 326 lines (105 worktree M/D, 221 untracked), index empty |
| Static inventory | TEMP python AST script over `src/`, `ui/`, `tools/`: modules/imports/classes + `db/models.py` tables + `db/migrations.py` version | 214 modules, 72,939 lines, 723 internal edges, 75 tables, SCHEMA_VERSION=19 (v1–19) → `%TEMP%\kilo\arch01_inventory.json` |
| Edge grouping | TEMP script: group edges, UI targets, constants importers, circular pairs | services→db 46, ui→services 33, ui→db 23, services→automation 25; 5 circular pairs |
| Boundary scanner | `python -B -m tools.architecture.import_boundary src` (Phase D venv, bytecode suppressed) | `OK: no forbidden imports in Platform Core`, exit 0 |
| Classification | TEMP script rules over inventory → appendix inventory | CORE 21, SHARED_CONTRACT 4, ISO_DOMAIN 62, APPLICATION_SHELL 22, ADAPTER 15, MIXED 47, UNCLEAR 43 |
| Link validation | TEMP markdown link checker over ARCH-01 + canonical (same method as DOC-03) | see COMPLETION_REPORT |
| Git preservation after | branch/HEAD/index/status re-check | see COMPLETION_REPORT |

No test suites run (read-only constraint). No DB opened/migrated. No packages installed. Scanner is pure AST reading — writes nothing (bytecode suppressed via `-B`/`PYTHONDONTWRITEBYTECODE`).

## Claim → evidence map (selected)

| Claim | Evidence |
|---|---|
| Protected core clean | `tools/architecture/rules.py` CORE_PREFIXES/FORBIDDEN_PREFIXES, `POINT_EXCEPTIONS=()`; scanner exit 0 |
| Neutral contracts exist | `src/iso_assistant/platform/contracts.py:26 Identity, :56 AuthorizationDecision, :80 AuthorizationExtension, :106 TaskRegistryProtocol, :136 Runtime` |
| Hard-coded ISO registration | `src/iso_assistant/runtime/composition.py:112,132,174,196,221`; `src/iso_assistant/automation/bootstrap.py:create_default_registry` |
| ISO vocabulary leakage | `src/iso_assistant/constants.py:79,88,118,354`; importers per inventory (security/*, worker/runtime, cli, backup_cli, ai/pipeline/service) |
| UI→DB coupling | edges ui→db 23; files: auth (`db.models`,`db.repository`,`standards_loader`), document_workspace, evidence, compliance_workspace, evidence_to_control (+ `db.connection` ×15 files) |
| Observer-only persistence | `automation/execution/observer.py:52`, `services/workflow_persistence_observer.py:79` |
| Concrete audit | `security/audit_logger.py:31 log_action`, `AuditLog` table `db/models.py:541` |
| Settings singleton | `config.py:19 Settings`, `:423 settings = Settings()` |
| Schema v19, 75 tables | `db/migrations.py SCHEMA_VERSION = 19`; `db/models.py` __tablename__ parse (inventory) |
| Provider hard switch | `runtime/composition.py:221 create_default_analyzer`; `llm/provider_identity.py` allowlist; `llm/contracts.py:79 LLMClient` |
| Circular pairs | static pairs list (F10) from inventory edges |

## Deliverables (this directory)

`ARCH_01_EXECUTIVE_SUMMARY.md`, `ARCH_01_CURRENT_ARCHITECTURE_AS_IS.md`, `ARCH_01_CORE_DOMAIN_BOUNDARY_MATRIX.md`, `ARCH_01_DATABASE_BOUNDARY_ASSESSMENT.md`, `ARCH_01_UNIVERSAL_CORE_CAPABILITY_MATRIX.md`, `ARCH_01_SECOND_DOMAIN_INDEPENDENCE_TEST.md`, `ARCH_01_PHASE8_GAP_ANALYSIS.md`, `ARCH_01_TARGET_ARCHITECTURE_PROPOSAL.md`, `ARCH_01_PHASE8_IMPLEMENTATION_SEQUENCE.md`, `ARCH_01_FINDINGS_REGISTER.md`, `ARCH_01_EVIDENCE_INDEX.md` (this file), `ARCH_01_COMPLETION_REPORT.md`, `ARCH_01_APPENDIX_MODULE_INVENTORY_P01.txt`, `ARCH_01_APPENDIX_MODULE_INVENTORY_P02.txt`, `ARCH_01_SHA256SUMS.txt`. Sizes/hashes in SHA256SUMS (generated last).
