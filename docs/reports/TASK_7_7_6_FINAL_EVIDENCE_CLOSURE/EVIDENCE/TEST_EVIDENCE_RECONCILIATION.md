# Test Evidence Reconciliation

No full rerun was performed in 7.7.6 (read-only). Counts are REPORT-BASED unless noted.

| Suite | Reported result | Execution evidence available | Independent status | Limitation |
|---|---|---|---|---|
| Focused D1/D3/D4 (7.7.4) | 21 passed | no raw log | REPORT-BASED | focused subset |
| Navigation+project+journey (7.7.4) | 30 passed, 1 skipped | no raw log | REPORT-BASED | 1 UI skip |
| RBAC/auth (7.7.4) | 92 passed | no raw log | REPORT-BASED | distinct files |
| Final acceptance subset (7.7.5) | 145 passed, 1 skipped | no raw log | REPORT-BASED | 1 UI skip |
| UI AppTests | skipped | n/a | BLOCKED BY ENVIRONMENT | Streamlit absent |
| `test_ui_rbac.py` | collection error | n/a | BLOCKED BY ENVIRONMENT | imports streamlit |
| Browser E2E | not run | n/a | BLOCKED BY ENVIRONMENT | Playwright absent |
| Ruff | not run | n/a | BLOCKED BY ENVIRONMENT | ruff absent |

Overlap analysis:
- The 21 focused tests are a **subset** of the 145-test run (same files included); do not
  add 21 + 145.
- The 92 security/auth tests are in `test_security_regression.py` + `test_authentication.py`;
  the 145 run also included those two files, so 92 **overlaps** the 145 (do not add).
- No raw execution logs are retained; all counts are report-based, not independently
  verified in 7.7.6.

Conclusion: reported results are consistent and non-contradictory; independent
re-execution was not performed and is not claimed.