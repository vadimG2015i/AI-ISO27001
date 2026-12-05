# Milestone 7.9 — Complete Integrated Delivery

**Package:** TASKS 7.9.1–7.9.6
**Date:** 2026-12-04
**Status:** source-snapshot implementation package; live-checkout apply/acceptance pending

## 1. What is included

This is one combined implementation package for the entire Milestone 7.9 governance cycle:

- 7.9.1 — ISMS Objectives & Measurement Foundation;
- 7.9.2 — Risk-Based Internal Audit;
- 7.9.3 — Nonconformity & Corrective Actions;
- 7.9.4 — Management Review;
- 7.9.5 — Continual Improvement Dashboard;
- 7.9.6 — end-to-end service acceptance and closure evidence.

The package contains one combined patch, documentation, completion/test reports, acceptance matrix, residual-action register, full source/test appendices and SHA-256 manifests.

**Important:** use `MILESTONE_7_9_COMPLETE_IMPLEMENTATION.patch` as the only patch if applying the whole milestone. Do not apply the older standalone `TASK_7_9_1_ISMS_OBJECTIVES_IMPLEMENTATION.patch` as well; the combined patch already includes TASK 7.9.1.

## 2. Provenance and compatibility boundary

The source basis is the supplied `docs(3).zip` archive (15,457,104 bytes), with root project metadata reconstructed from the previously supplied `README.zip`, and the prior TASK 7.9.1 implementation integrated into that baseline. The source archive has no `.git` metadata. The patch was validated against a reconstructed copy of that source snapshot, not the live Windows working tree.

No claim is made that the package is byte-identical to the current checkout. The live branch, HEAD and local modifications must be checked before application. Preserve all pre-existing working-tree changes.

## 3. Safe application procedure (PowerShell)

Run from the actual repository root:

```powershell
git status --short
git rev-parse --abbrev-ref HEAD
git rev-parse HEAD
git -c core.whitespace=cr-at-eol apply --check .\MILESTONE_7_9_COMPLETE_IMPLEMENTATION.patch
```

If and only if the apply check exits with code 0, inspect the reported status and then apply:

```powershell
git -c core.whitespace=cr-at-eol apply .\MILESTONE_7_9_COMPLETE_IMPLEMENTATION.patch
git -c core.whitespace=cr-at-eol diff --check
git status --short
```

If the check reports a conflict, stop and preserve the output. Do not use `--reject`, `--3way`, force, reset, clean, checkout, stash, rebase or branch switching to bypass it. Send the conflict output and relevant current file contents so a minimal patch can be prepared against the actual tree.

## 4. Database safety

The package raises the schema version to 17. Before starting the application after patch application, back up the actual application database. Prefer validating the 16 → 17 migration on a database copy first. Verify the migration result and SQLite integrity/foreign-key checks before using the application database.

The migration is additive and creates the governance tables listed in the completion report. No historical risk, SoA, finding, assessment or AuditLog rows are rewritten.

## 5. Live verification commands

Targeted verification command:

```powershell
$env:PYTHONPATH = "src"
pytest -q tests/unit/governance tests/unit/test_migrations.py tests/unit/test_authentication.py tests/unit/services/test_project_service.py tests/unit/ui/test_navigation_targets.py --disable-warnings --maxfail=1
```

Also run the configured Ruff command and perform manual Streamlit/browser acceptance in the project's installed environment. Full repository regression is a milestone/release gate and was not represented as completed in this package.

## 6. Delivery contents

- `MILESTONE_7_9_COMPLETE_IMPLEMENTATION.patch` — one patch for TASKS 7.9.1–7.9.6.
- `reports/` — completion report, test evidence, final acceptance matrix, residual-action register and prior 7.9.0/7.9.1 reports.
- `documentation/` — full changed Milestone 7.9 documentation.
- `source_appendices/` — complete copies of all created/modified Python source and test files.
- `SOURCE_FILE_INVENTORY.txt` — source appendix inventory, sizes and SHA-256.
- `DELIVERY_SHA256SUMS.txt` — package artifact manifest.

## 7. Git disposition

No commit or push is included or authorized. Do not commit until the patch is applied in the live checkout, the application/migration is verified, and the user accepts the UI and test results.
