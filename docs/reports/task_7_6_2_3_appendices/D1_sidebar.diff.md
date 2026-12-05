# D1 — Sidebar navigation entry

File: `ui/auth.py`
Method: `render_sidebar()`

BEFORE:
```python
            pages.extend(
                [
                    "Evidence",
                    "Document Workspace",
                    "Control Monitoring",
                    "Asset Inventory",
                    "Automation Center",
```
AFTER:
```python
            pages.extend(
                [
                    "Compliance Workspace",
                    "Evidence",
                    "Document Workspace",
                    "Control Monitoring",
                    "Asset Inventory",
                    "Automation Center",
```
Purpose: expose the new Compliance Workspace as the first project-scoped page.
Note: visibility is only a hint; the page and services enforce RBAC/project access.