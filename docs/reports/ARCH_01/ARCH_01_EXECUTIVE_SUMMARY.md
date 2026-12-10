# ARCH-01 Executive Summary — Universal Core / ISO 27001 Domain Boundary Audit

**Audit status: COMPLETE WITH LIMITATIONS** (read-only; no tests executed; scanner executed read-only). Baseline verified live: branch `feature/milestone-7-10`, HEAD `54f0f7b4bf301d5a711530329526ecf00b3e50dc` (= expected), upstream `origin/feature/milestone-7-10`, index empty, 326 pre-existing status lines preserved (105 modified/deleted worktree, 221 untracked). Production: **NO-GO** (unchanged). This audit does not declare Phase 8 implemented or the platform ready for a second domain.

## Bottom line

The product has a **real but narrow** protected core: the automation contracts/registry/workflow/execution modules and `iso_assistant.platform` contracts are domain-neutral today and machine-enforced by a local import-boundary scanner (re-run read-only for this audit: `OK: no forbidden imports`, exit 0; `POINT_EXCEPTIONS` empty). Around that core, however, the application is still a **single-domain ISO monolith**: registration is hard-coded to ISO, the shared vocabulary (permissions, roles, audit actions, statuses) lives in top-level ISO modules imported by security/worker/CLI code, persistence is one 75-table ISO-dominated schema with no domain ownership, audit/provider/persistence adapters as neutral contracts do not exist, and the Streamlit UI imports concrete services **and** database internals directly with no shell/DTO boundary. A second domain today could not register, persist, authorize, or present itself without editing core-adjacent modules — the hypothetical second-domain test scores **0 PASS / 5 PARTIAL / 5 FAIL**.

## Most important boundary violations (detail: FINDINGS_REGISTER)

- **HIGH ×4:** (F01) ISO vocabulary in shared top-level modules (`constants.py` Permission/UserRole/AuditAction; `domain_config.py`) imported by `security/*`, `worker/runtime.py`, CLIs; (F02) no domain registration/manifest mechanism — `register_iso27001_tasks()`/`create_iso27001_runtime()` hard-coded in `runtime/composition.py:112/132`; (F03) UI → DB/services direct coupling (33 UI→services, 23 UI→db edges; 15 UI files import `db.connection`, several `db.models`/`db.repository`); (F04) single mixed schema — 75 tables incl. platform tables (`workflow_runs`, `task_queue`, `audit_logs`) inside ISO `db/models.py`, migrations v1–v19 global list, no per-domain ownership.
- **MEDIUM ×8:** no neutral AuditEvent/AuditSink (F05); no PersistenceAdapter (observer only, F06); no ProviderAdapter + legacy analyzer global + hard-coded provider switch (F07); `AutomationService` monolith bridge with a circular pair to `task_queue_service` (F08/F10); global `settings` singleton + ISO `domain_config` (F09); AuthorizationExtension transitional fallback, adapter ignores `Identity` (F12); worker runtime ISO-coupled vocabulary (F13); no contract/domain versioning rules (F15).
- **Positive (INFORMATIONAL):** protected-core scanner PASS with empty exceptions (F11); domain handlers correctly live outside protected core (`automation/tasks/iso27001/*` importing services/db is the *allowed* domain→infra direction).

## Capability summary

Of 22 Universal Core capabilities: **IMPLEMENTED 3** (shared contracts for automation core, task execution, workflow execution — within the protected core), **PARTIALLY IMPLEMENTED 11** (bootstrap, auth, authorization extension, project isolation, audit (concrete only), worker runtime (engineering), file infrastructure, configuration, observability (partial), testing (partial), deployment coherence), **DOCUMENTED ONLY 2** (extension mechanism design, domain migrations design), **NOT IMPLEMENTED 6** (domain registration, domain manifest, persistence neutrality, provider adapter registration, UI composition, versioning). Detail: `ARCH_01_UNIVERSAL_CORE_CAPABILITY_MATRIX.md`.

## Readiness for Phase 8

Ready to **start** Phase 8 — the protected core scanner and neutral contracts give a safe base — but the work is substantial: registration/manifests, persistence/audit/provider contracts, shell DTOs, and schema ownership are all ahead. M7.12's closure was real (scanner, contracts, authz wiring) and is not reopened; AUTO-02 engineering completion does not advance core completeness, and open G4–G7 gates do not invalidate that engineering.

## Recommended next decision & first package

**Decision for owner:** approve Phase 8 work package **P8-01 (boundary & contracts hardening: extend scanner to UI/services directions, de-ISO shared vocabulary behind neutral contracts, remove transitional authz default)** followed by **P8-02 (domain manifest/registration)** — see `ARCH_01_PHASE8_IMPLEMENTATION_SEQUENCE.md`. No second domain should be selected until P8-01…P8-03 exit criteria are met.

*Classification result: 214 Python modules classified (CORE 21, SHARED_CONTRACT 4, ISO_DOMAIN 62, APPLICATION_SHELL 22, ADAPTER 15, MIXED 47, UNCLEAR 43). Full map: `ARCH_01_CURRENT_ARCHITECTURE_AS_IS.md` + appendix inventory.*
