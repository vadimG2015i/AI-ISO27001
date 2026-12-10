# Documentation Disposition Matrix

> **DOC-03 (2026-12-10).** Baseline inventory: 2,266 files under `README.md` + `docs/**` (1,045 md, 440 txt, 287 py appendices, 209 log, 170 png, 27 json, 17 patch, 17 pyc, 8 zip, other). Full per-file inventory with SHA-256: `reports/DOC_03/DOC_03_DOCUMENTATION_INVENTORY_P01…P16.txt` (hashes captured at DOC-03 baseline, before DOC-03 rewrites). Identical-content groups: `reports/DOC_03/DOC_03_DUPLICATE_GROUPS.txt` (156 groups, 438 files). **DOC-03 deletes nothing.** Every candidate below requires a separate owner-approved cleanup task.

## 1. Category counts (baseline)

| Category | All files | of which .md |
|---|---:|---:|
| CANONICAL | 23 | 23 |
| CURRENT_STATUS | 1 | 1 |
| ROADMAP | 2 | 2 |
| HISTORICAL | 1 | 1 |
| SPECIFICATION | 43 | 43 |
| ADR | 11 | 11 |
| REPORT | 964 | 964 |
| EVIDENCE | 1,204 | 0 |
| DEPRECATION_CANDIDATE | 17 | 0 |
| **Total** | **2,266** | **1,045** |

DUPLICATE_CANDIDATE is an orthogonal flag: 438 files (156 groups) are byte-identical to at least one other file — overwhelmingly repeated evidence logs/manifests across phase evidence directories (e.g. `SHA256SUMS.txt` ×26 by name, `APPENDICES_INDEX.md` ×22 by name — names repeat without content equality in most cases; content groups are listed in the duplicate-groups file).

## 2. Canonical set (KEEP — updated by DOC-03)

| Path | SHA-256 at baseline* | Disposition |
|---|---|---|
| `README.md` | see inventory P01 | CANONICAL — rewritten (Phase 1–9 plan) |
| `docs/MASTER_ROADMAP.md` | see inventory | ROADMAP — rewritten as strategic canonical |
| `docs/IMPLEMENTATION_STATUS.md` | see inventory | CURRENT_STATUS — rewritten, single status truth |
| `docs/REQUIREMENTS_TRACEABILITY.md` | see inventory | CANONICAL — rewritten |
| `docs/DOCUMENTATION_INDEX.md` | see inventory | CANONICAL — rewritten |
| `docs/ACCEPTANCE_MATRIX.md` | see inventory | CANONICAL — general model prepended, 6.4.7 preserved |
| `docs/PROJECT_CONTINUATION_BACKLOG.md` | see inventory | ROADMAP — preserved + DOC-03 addendum |
| `docs/PROJECT_CONTINUATION_ROADMAP.md` | see inventory | HISTORICAL — superseded banner added, content preserved |
| `docs/DOCUMENTATION_DISPOSITION_MATRIX.md` | new | CANONICAL (this file) |
| `docs/PHASE_DOCUMENTATION_COVERAGE_MATRIX.md` | new | CANONICAL |

\* Baseline hashes predate DOC-03 rewrites; current hashes are in `reports/DOC_03/DOC_03_SHA256SUMS.txt` (DOC-03 outputs).

## 3. Overlapping-responsibility resolutions (no merges by name similarity)

| Cluster | Resolution | Canonical after DOC-03 |
|---|---|---|
| MASTER_ROADMAP vs PROJECT_CONTINUATION_ROADMAP | Different eras/scopes (Phase-6-only vs DOC-01 continuation @`aafa881`). MASTER becomes Phase 1–9 strategic; CONTINUATION becomes historical pointer (content kept). | `MASTER_ROADMAP.md` |
| README vs DOCUMENTATION_INDEX | README = product + plan narrative; INDEX = catalog. Cross-linked, no duplication of catalog in README. | both, distinct roles |
| AI_PIPELINE vs MILESTONE_7_AI_PIPELINE vs PHASE2_SPECIFICATION | Complementary: target semantics (PHASE2), pipeline design (AI_PIPELINE), M7 incarnation (M7_AI_PIPELINE). Keep all; PHASE2 §9.3 is the reconciliation point. | `PHASE2_SPECIFICATION.md` |
| ARCHITECTURE vs MILESTONE_7_TARGET_ARCHITECTURE vs platform/ARCHITECTURE_TO_BE | AS-IS vs target vs platform target — different artifacts. Keep all; Phase 8 spec reconciles. | `ARCHITECTURE.md` (as-built) |
| PHASE6_OVERVIEW vs AUTOMATION_ENGINE_SPECIFICATION | As-built overview vs target spec (6.0–6.9). Keep both. | both, labeled |
| platform/ 9 docs | Phase B design set @`aafa881`/v18 — valuable design history, **not** a status record (stale on CI enforcement, schema, P2.1 wording). Keep all; statuses live in Phase 8 spec §7. Rename/namespace ADR proposals in future cleanup (not DOC-03). | `PHASE8_PLATFORM_CORE_SPECIFICATION.md` (consolidated) |
| Old milestone roadmaps (M7_9/M7_10 product roadmaps) | Historical planning artifacts; keep. Navigation via PHASE7_OVERVIEW. | `PHASE7_OVERVIEW.md` (index only) |

## 4. Duplicate candidates (KEEP in DOC-03 — future cleanup only with owner approval)

Exact-content groups (156) are dominated by: repeated `final_git_status.txt`/`git_diff_*.txt`/`summary.txt` evidence copies across AUTO_02 phase dirs; repeated appendix copies of source files (`automation_service.py` ×5 by name, `task_queue_service.py` ×3, `phase_f_sitecustomize.py` ×6, worker tool scripts ×3); repeated `SHA256SUMS` manifests per evidence dir. **Why keep:** each copy is bound to its phase evidence provenance (manifests hash *that directory's* contents; deleting copies would break per-dir verification and historical reproducibility). **Future option (separate task):** content-addressed evidence store — out of scope, requires reference migration. No file is deleted on name similarity (explicit DOC-03 rule).

## 5. Deprecation candidates

| Candidate | Exact paths | Reason | Canonical replacement | Links to update | Recommendation |
|---|---|---|---|---|---|
| 17 `.pyc` in evidence dirs (`__pycache__`, phase_d acceptance `python-pycache/…`) | see inventory (category DEPRECATION_CANDIDATE) | Bytecode caches captured inside evidence packages | none (regenerable) | none known (evidence manifests may list them!) | **KEEP for now** — manifests hash them; deletion is a separate evidence-surgery decision. Listed for owner. |
| `PROJECT_CONTINUATION_ROADMAP.md` as active plan | `docs/PROJECT_CONTINUATION_ROADMAP.md` | Superseded by MASTER_ROADMAP + DOC-03 status | `MASTER_ROADMAP.md` | Added banner; internal links unchanged | HISTORICAL (done, no deletion) |
| Pre-DOC-03 status claims inside README/MASTER/STATUS/TRACEABILITY/ACCEPTANCE (old baselines `b55bafc`/`aafa881`, "Phase 2 not implemented") | canonical files | Factually stale vs code | DOC-03 rewrites | Done in DOC-03 | Resolved by rewrite |
| Platform folder as status source | `docs/architecture/platform/*` | Design snapshot misread as status | Phase 8 spec §7 | INDEX/PHASE8 references | Label only; keep files |

## 6. Explicit KEEP list (never delete without separate approved task)

All `docs/reports/**` completion reports, source appendices (`.py` snapshots), `.patch` files, `.zip` deliveries, test logs, screenshots (170 png), manifests (`SHA256SUMS*`, `BUNDLE_SHA256.txt`, …), ADR records, DOC_03 outputs. If in doubt: KEEP (DOC-03 rule).
