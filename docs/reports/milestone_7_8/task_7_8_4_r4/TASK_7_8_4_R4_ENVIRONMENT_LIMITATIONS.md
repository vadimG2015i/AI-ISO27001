# TASK 7.8.4-R4 - Environment Limitations

| Limitation | Evidence | Affected gates | Status |
|------------|----------|----------------|--------|
| `httpx` not installed | `F2_unit.log`, `F2_full.log` tracebacks | G1, G9 | BLOCKED BY ENVIRONMENT |
| `streamlit` not installed | `F2_integration.log`, `F2_full.log` | G2, G7, G8 | BLOCKED BY ENVIRONMENT |
| `playwright` not installed | browser fixtures cannot start | G8 | BLOCKED BY ENVIRONMENT |
| `ruff` not installed | `F3_ruff.log`: `No module named ruff` | G6 | BLOCKED BY ENVIRONMENT |
| Missing `docs/reports/evidence_05_6b_e2e_stabilization/` | `F2_unit.log`, `F2_integration.log` | G1, G2 | BLOCKED BY ENVIRONMENT |
| Missing `sqlite_evidence` | `F2_unit.log` | G1 | BLOCKED BY ENVIRONMENT |
| No pre-task baseline commit | Git history | attribution | NOT VERIFIED |

No package was installed, no dependency version was changed, and no test was skipped or weakened to obtain a green result.

Exact blocked commands:

```powershell
python -m ruff check src/iso_assistant/verification tests/unit/verification
# -> C:\Users\home\AppData\Local\Programs\Python\Python314\python.exe: No module named ruff
```

Installation of `httpx`, `streamlit`, `playwright` and `ruff` is left for separate approval.