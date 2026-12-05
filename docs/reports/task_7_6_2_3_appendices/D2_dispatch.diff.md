# D2 — Dispatch branch

File: `ui/auth.py`
Method: `run_app()`

BEFORE:
```python
    if selection == "Dashboard":
        render_dashboard(trusted, project)
    elif selection == "Evidence":
        from ui.evidence import render_evidence_page

        render_evidence_page(trusted, project)
```
AFTER:
```python
    if selection == "Dashboard":
        render_dashboard(trusted, project)
    elif selection == "Compliance Workspace":
        from ui.compliance_workspace import render_compliance_workspace

        render_compliance_workspace(trusted, project)
    elif selection == "Evidence":
        from ui.evidence import render_evidence_page

        render_evidence_page(trusted, project)
```
Purpose: route the new sidebar selection to the Stepper page, matching the existing
lazy-import dispatch pattern.