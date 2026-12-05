# Test Evidence — Task 7.1.2

## Commands

```powershell
$env:PYTHONPATH="src;."
.\.venv\Scripts\python.exe -m pytest tests\unit\test_document_intelligence_service.py tests\integration\services\test_document_intelligence_service.py -q
.\.venv\Scripts\python.exe -m pytest tests\unit -q
.\.venv\Scripts\python.exe -m pytest tests\integration -q
.\.venv\Scripts\python.exe -m ruff check <changed files>
```

## Results

| Suite | Result |
|---|---|
| New unit + integration | 11 passed |
| Full unit | 1534 passed, 11 skipped |
| Full integration | 330 passed, 6 skipped |
| Ruff | All checks passed |
| Browser RBAC scenario rerun | 1 passed |

## Notes

* The initial full integration run exposed tests that hard-coded schema version
  `1`. Those tests were updated to use `SCHEMA_VERSION` / `MIGRATIONS` rather
  than weakening assertions.
* The browser RBAC scenario failed once on a 30s timeout and passed on rerun;
  it is unrelated to document intelligence.
* No live LLM, network, production database, or external service was used.