# Source & Test Inventory

All paths repository-relative. Full contents are embedded in
`docs/reports/TASK_7_7_4_SOURCE_CODE_AND_AUDIT_PACKAGE.md` (verified by SHA-256 at 7.7.4).

## Source
| Path | Status | Role |
|---|---|---|
| `ui/navigation.py` | untracked | NAV_PAGE_TARGETS, PROJECT_SCOPED_STATE_KEYS, resolve_renderer |
| `ui/auth.py` | modified | session, project selector, create form, safe dispatch |
| `src/iso_assistant/services/project_service.py` | untracked | create_project (RBAC/validation/audit) |
| `src/iso_assistant/db/models.py` | modified (prior) | Project, ProjectMembership (no unique index) |
| `src/iso_assistant/db/migrations.py` | untracked (prior) | schema; no project unique index |
| `src/iso_assistant/constants.py` | modified (prior) | AuditAction.PROJECT_CREATED |

## Tests
| Path | Status | Role |
|---|---|---|
| `tests/unit/ui/test_navigation_targets.py` | untracked | resolver + key classification |
| `tests/unit/services/test_project_service.py` | untracked | create/RBAC/validation/dup/rollback |
| `tests/integration/compliance_workspace/test_journey_project_isolation.py` | untracked | isolation |
| `tests/integration/ui/test_create_project_ui.py` | untracked | AppTest (blocked) |
| `tests/integration/ui/test_navigation_ui.py` | untracked | AppTest (blocked) |
| `tests/unit/test_security_regression.py` | untracked | RBAC/isolation |
| `tests/unit/test_authentication.py` | untracked | session/auth |

## Reports
See DOCUMENT_SOURCE_INDEX.md.