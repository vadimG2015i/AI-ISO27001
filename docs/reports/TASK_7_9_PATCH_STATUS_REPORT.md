# TASK 7.9-PATCH-STATUS — Milestone 7.9.1–7.9.6 Patch Integration Audit

**Project:** AI-ISO27001
**Branch:** `feature/document-ingestion`
**HEAD:** `66c94f8d1721abc62bd17c7ed06cdea723ffe7ad`
**Date:** 2026-12-04
**Mode:** Audit only — no patch applied, no source/test/doc/migration modified, no Git state changed.

---

## 1. Patches found (root)

| Patch | Bytes | SHA-256 |
|---|---:|---|
| `MILESTONE_7_9_NEW_FILES.patch` | 205167 | `763a953d5584c8b0a4cde52bbd450496ee76bc16c90cfac34ea63cb464061d67` |
| `MILESTONE_7_9_CODE_ONLY.patch` | 279016 | `32ff2046f0ab997124cfbef0c71a60d60749b80659e29cf2a718c0b386f2e8e0` |
| `MILESTONE_7_9_COMPLETE_IMPLEMENTATION.patch` | 404806 | `2f79b2e78613fd99f419a577befad82333ac3efd9bdf2e303eab7a71293068e2` |
| `TASK_7_9_0_ISMS_GOVERNANCE.patch` | 51642 | `2b1914bc1ac15f150f42b6e7c8ad348221f1f5f8ca82b8e2219360564c647b43` |
| `TASK_7_9_1_ISMS_OBJECTIVES_IMPLEMENTATION.patch` | 186327 | `91aebf46f0d0af8ba663ad61a35675e5dd50c22440867b730d3ae4fd4edf3d7e` |

Relationship: `NEW_FILES` (14 new files) ⊂ `CODE_ONLY` (22 files = 14 new + 8 existing) ⊂ `COMPLETE` (38 files = CODE_ONLY + 16 docs). `TASK_7_9_0` is docs-only; `TASK_7_9_1` is a 23-file subset (15 code + 8 docs). The code-only patch intentionally excludes documentation the owner does not want installed.

`git apply --check` returns exit 1 for **all five** patches. This is expected (code already present; some docs already exist) and, per the task, is **not** proof of integration status — status below is content-based (fraction of each patch's added lines actually present in the current file).

## 2. Integration status — `MILESTONE_7_9_NEW_FILES.patch` (14 files)

All 14 files exist and match the patch byte-for-byte (including its special characters). Status: **FULLY_INTEGRATED**.

| File | Added lines present | Status |
|---|---:|---|
| governance/__init__.py | 29/29 | FULLY_INTEGRATED |
| governance/contracts.py | 86/86 | FULLY_INTEGRATED |
| governance/errors.py | 11/11 | FULLY_INTEGRATED |
| services/_isms_governance_common.py | 76/76 | FULLY_INTEGRATED |
| services/corrective_action_service.py | 220/220 | FULLY_INTEGRATED |
| services/governance_dashboard_service.py | 82/82 | FULLY_INTEGRATED |
| services/internal_audit_service.py | 321/321 | FULLY_INTEGRATED |
| services/isms_governance_service.py | 640/641 | FULLY_INTEGRATED (vs NEW_FILES) |
| services/management_review_service.py | 282/282 | FULLY_INTEGRATED |
| tests/unit/governance/__init__.py | 1/1 | FULLY_INTEGRATED |
| tests/unit/governance/test_isms_governance_service.py | 276/276 | FULLY_INTEGRATED |
| tests/unit/governance/test_milestone_7_9_operations.py | 313/313 | FULLY_INTEGRATED |
| ui/isms_governance.py | 290/299 | FULLY_INTEGRATED (vs NEW_FILES) |
| ui/isms_governance_extended.py | 297/312 | FULLY_INTEGRATED (vs NEW_FILES) |

> **Encoding defect (upstream, in NEW_FILES):** the NEW_FILES patch stores em/en dashes and middle dots as **triple-encoded mojibake** (bytes `C3 83 C2 A2 …`). The applied files reproduce this exactly. The characters are corrupted relative to correct typography but the code is complete and functional.

## 3. Integration status — `MILESTONE_7_9_CODE_ONLY.patch` (22 files)

Content-based vs CODE_ONLY (which uses correct Unicode):

| File | Added lines present | Status |
|---|---:|---|
| constants.py | 54/54 | FULLY_INTEGRATED |
| db/migrations.py | 307/307 | FULLY_INTEGRATED |
| db/models.py | 455/455 | FULLY_INTEGRATED |
| governance/__init__.py | 29/29 | FULLY_INTEGRATED |
| governance/contracts.py | 86/86 | FULLY_INTEGRATED |
| governance/errors.py | 11/11 | FULLY_INTEGRATED |
| services/__init__.py | 10/10 | FULLY_INTEGRATED |
| services/_isms_governance_common.py | 76/76 | FULLY_INTEGRATED |
| services/corrective_action_service.py | 220/220 | FULLY_INTEGRATED |
| services/governance_dashboard_service.py | 82/82 | FULLY_INTEGRATED |
| services/internal_audit_service.py | 321/321 | FULLY_INTEGRATED |
| services/isms_governance_service.py | 640/641 | PARTIALLY_INTEGRATED (1 en-dash line, encoding) |
| services/management_review_service.py | 282/282 | FULLY_INTEGRATED |
| tests/unit/governance/__init__.py | 1/1 | FULLY_INTEGRATED |
| tests/unit/governance/test_isms_governance_service.py | 276/276 | FULLY_INTEGRATED |
| tests/unit/governance/test_milestone_7_9_operations.py | 313/313 | FULLY_INTEGRATED |
| tests/unit/test_migrations.py | 54/54 | FULLY_INTEGRATED |
| tests/unit/ui/test_navigation_targets.py | 4/4 | FULLY_INTEGRATED |
| ui/auth.py | 1/1 | FULLY_INTEGRATED |
| ui/isms_governance.py | 290/299 | PARTIALLY_INTEGRATED (9 special-char lines, encoding) |
| ui/isms_governance_extended.py | 297/312 | PARTIALLY_INTEGRATED (15 special-char lines, encoding) |
| ui/navigation.py | 6/6 | FULLY_INTEGRATED |

The 3 "partial" files differ from CODE_ONLY **only** on lines containing `—`, `–`, `·`, where the files carry NEW_FILES's mojibake instead of CODE_ONLY's correct characters. All logic/structure is present. This is a divergence **between the two patches**, not missing integration.

## 4. `MILESTONE_7_9_COMPLETE_IMPLEMENTATION.patch` (38 files)

- 22 code files: identical status to CODE_ONLY (19 FULLY, 3 PARTIAL-encoding).
- 16 documentation files: **NOT_APPLICABLE** — excluded by design (owner does not want docs installed). Some already exist as pre-existing user files (`CHANGELOG.md`, `docs/DOCUMENTATION_INDEX.md`, `docs/MILESTONE_7_9_PRODUCT_ROADMAP.md`, `docs/architecture/MILESTONE_7_9_ISMS_GOVERNANCE_ARCHITECTURE.md`, `docs/reports/TASK_7_9_0_ARCHITECTURE_ROADMAP.md`); the rest are absent. These were **not** installed by this task and must not be overwritten.

## 5. `TASK_7_9_0_ISMS_GOVERNANCE.patch` (4 files)

All 4 are documentation → **NOT_APPLICABLE** (docs excluded by design).

## 6. `TASK_7_9_1_ISMS_OBJECTIVES_IMPLEMENTATION.patch` (23 files)

- 8 documentation files → **NOT_APPLICABLE**.
- 15 code files → all **FULLY_INTEGRATED** except `services/isms_governance_service.py` and `ui/isms_governance.py` which are **PARTIALLY_INTEGRATED** for the same encoding reason (13 FULLY, 2 PARTIAL).

## 7. Confirmed Milestone 7.9 checkpoints (content-verified)

| Checkpoint | Result |
|---|---|
| Governance ORM models | 19/19 present, `configure_mappers()` OK, 73 tables |
| Migration 16 & 17 | present; functions defined before registry (no NameError) |
| Migration registry / SCHEMA_VERSION | `SCHEMA_VERSION=17`, `MIGRATIONS`=17 entries |
| Governance services | 5/5 exported from `iso_assistant.services` |
| Contracts & errors | `iso_assistant.governance.contracts` / `.errors` import OK |
| UI modules | `ui.isms_governance.render_isms_governance`, `ui.isms_governance_extended.render_governance_extension` present |
| Navigation & authorization | `"ISMS Governance"` in `NAV_PAGE_TARGETS`; 5/5 project-scoped keys; `ui/auth.py` dispatch entry |
| Milestone 7.9 tests | `tests/unit/governance/` (3 files) present |
| Service exports | 5/5 in `services/__all__` |

## 8. Summary table

| Patch | Files | Fully integrated | Partial | Missing | Conflicts | Recommendation |
|---|---:|---:|---:|---:|---:|---|
| MILESTONE_7_9_NEW_FILES | 14 | 14 | 0 | 0 | 0 (encoding defect in 3) | Do NOT re-apply (already present) |
| MILESTONE_7_9_CODE_ONLY | 22 | 19 | 3 | 0 | 3 (encoding) | Do NOT re-apply; reconcile 3 files' chars if needed |
| MILESTONE_7_9_COMPLETE_IMPLEMENTATION | 38 | 19 | 3 | 0 | 3 + 16 docs N/A | Do NOT re-apply; do NOT install docs |
| TASK_7_9_0_ISMS_GOVERNANCE | 4 | 0 | 0 | 0 | 4 docs N/A | Do NOT apply (docs excluded) |
| TASK_7_9_1_ISMS_OBJECTIVES_IMPLEMENTATION | 23 | 13 | 2 | 0 | 2 (encoding) + 8 docs N/A | Do NOT re-apply; docs excluded |

## 9. Missing / partial / conflicts

- **Missing:** none for code. Documentation files are intentionally absent (owner exclusion) — not a defect.
- **Partial (encoding):** `services/isms_governance_service.py`, `ui/isms_governance.py`, `ui/isms_governance_extended.py` — special-character lines are mojibake (from NEW_FILES) vs correct Unicode in CODE_ONLY. Logic complete.
- **Conflicts/divergence:** the two patches disagree on Unicode encoding of the same lines; files follow NEW_FILES.
- **No functional/undefined-name defects found;** all 7.9 checkpoints verified.

## 10. Safe-to-apply / must-not-reapply

- **Must NOT re-apply:** all five patches (code already integrated; re-apply would conflict/duplicate). `git apply --check` fails for all.
- **Safe to apply:** none required for code. Documentation is excluded by owner decision — do not install.
- **Do not delete** patches or `*.pre_7_9_*.bak` backups.

## 11. Conclusion

**`PATCHES_REQUIRE_MANUAL_RECONCILIATION`**

All Milestone 7.9.1–7.9.6 **code** is already integrated and verified (19/19 models, migrations v17, 5/5 services, UI, navigation, tests). No code patch should be re-applied. The only open item is a **Unicode-encoding divergence** in 3 files (mojibake special characters inherited from NEW_FILES vs correct characters in CODE_ONLY), which requires manual reconciliation only if correct typography is required. Documentation patches are intentionally not applicable.

### Next-stage actions (require separate user approval)
1. Do NOT apply/re-apply any 7.9 patch.
2. If correct typography is required, manually replace the mojibake sequences in `ui/isms_governance.py`, `ui/isms_governance_extended.py`, and the single en-dash line in `services/isms_governance_service.py` with the CODE_ONLY characters.
3. Do NOT install documentation from the patches (owner exclusion).
4. No Git commit/push/reset/checkout/clean; preserve all existing changes and backups.

---

**Report SHA-256:** see `TASK_7_9_PATCH_STATUS_REPORT.sha256` (this report's digest is recorded there).