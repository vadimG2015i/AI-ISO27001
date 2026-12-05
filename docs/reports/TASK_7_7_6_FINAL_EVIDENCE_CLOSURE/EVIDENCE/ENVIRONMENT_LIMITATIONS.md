# Environment Limitations

| Dependency | State | Consequence |
|---|---|---|
| Streamlit | NOT INSTALLED | UI AppTests skipped/blocked; UI behavior not runtime-verified |
| Playwright | NOT INSTALLED | Browser E2E not executed |
| Ruff | NOT INSTALLED | Lint NOT VERIFIED |
| pytest, sqlalchemy, reportlab, python-docx, openpyxl | INSTALLED | service/unit tests executable |

Status distinctions (not interchangeable):
- **Not installed:** Streamlit, Playwright, Ruff.
- **Not executed:** browser E2E, ruff, full repo regression.
- **Failed:** none observed in executed subsets.
- **Skipped:** UI AppTests (importorskip), 1 compliance-workspace UI test.
- **Passed:** 145-test final subset; 21 focused; 92 security/auth (report-based).

No dependencies were installed during Milestone 7.7 tasks. UI/runtime and lint evidence
remain BLOCKED BY ENVIRONMENT and are not reported as passed.