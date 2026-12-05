# TASK 7.8.4-R4 Remediation Report

| Field | Value |
|-------|-------|
| Branch | `feature/document-ingestion` |
| HEAD | `6616788c5d4cd59bc9c989ad10a8fcd5c7157354` |
| Task status | BLOCKED BY ENVIRONMENT |
| Acceptance | Independent review required; not claimed |

## Findings

| ID | Problem | Fix | Test | Result | Residual |
|----|---------|-----|------|--------|----------|
| R4-AUD-01 | Fallback parser accepted name-like prefixes; requirements parser turned malformed entries into `False` | Full-string fallback regex; requirements parser returns `None` for malformed/unsupported entries and includes | `test_fallback_parser_*`, `test_requirements_*` | 159 passed, 2 skipped | Fallback is a conservative subset when `packaging` absent |
| R4-AUD-02 | G3/G4 cited R3 evidence | Re-pointed to R2 test-evidence report; no R4 re-run claimed | n/a | n/a | G3/G4 remain R2 evidence |
| R4-AUD-03 | Historical ENV findings lost | Restored ENV-01/02/03 with mapping to R4-04/R4-05 | n/a | n/a | None |
| R4-AUD-04 | Manifest incomplete | Remediation manifest includes all artifacts and the R4 source manifest; exclusions stated | machine check | 13/13 hashes | Bundle hash reported here, not embedded |
| R4-AUD-05 | No final Git snapshot | Final snapshot after artifacts | `git status` etc. | exit 0 | Untracked count varies with report files |

## Verification

| Command | Exit | Result |
|---------|-----:|--------|
| `python -m pytest tests/unit/verification -q --tb=short -p no:cacheprovider` | 0 | 159 passed, 2 skipped |
| `python -m pytest tests/unit -q --tb=short -p no:cacheprovider` | 2 | 10 collection errors |
| `python -m pytest tests/integration -q --tb=short -p no:cacheprovider` | 2 | 4 skipped, 9 collection errors |
| `python -m pytest tests/unit tests/integration --continue-on-collection-errors -q --tb=short -p no:cacheprovider` | 1 | 8 failed, 2155 passed, 24 skipped, 27 errors |
| `git diff --check` | 0 | clean |
| `python -m ruff check src/iso_assistant/verification tests/unit/verification` | 1 | BLOCKED BY ENVIRONMENT |

## Blockers

`httpx`, `streamlit`, `playwright`, `ruff` absent; evidence artifacts missing. No dependency installed, no test weakened. Full acceptance remains BLOCKED BY ENVIRONMENT.

## Changed files

- `src/iso_assistant/verification/capabilities.py`
- `tests/unit/verification/test_capabilities.py`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_GATE_ASSESSMENT.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_FINDINGS_REGISTER.md`
- `docs/reports/milestone_7_8/task_7_8_4_r4/TASK_7_8_4_R4_SOURCE_MANIFEST.md`