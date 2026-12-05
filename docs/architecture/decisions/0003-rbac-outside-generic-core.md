# ADR 0003 — RBAC enforcement outside the generic Core

**Status:** Accepted (confirmed in code)

## Context
Authorization must be enforced consistently and fail-closed. Putting RBAC inside generic task
handlers or the Core would scatter checks and risk a handler running before authorization.

## Decision
Enforce authentication, `VIEW_PROJECT`, project access, and the union of each task's
`required_permissions` **in the Service Layer, before any handler runs**. Task handlers never perform
user authorization. Unmappable permission names fail closed.

## Consequences
- Authorization is centralized and testable.
- Handlers remain pure and domain-focused.
- A misconfigured `required_permissions` string causes a fail-closed error rather than silent access.

## Current implementation status
Implemented in `AutomationService.execute_workflow` (`require_trusted_context` →
`require_project_access` → `_require_workflow_permissions`). History/recovery services apply the
same pattern.

## Related code / tests
- `src/iso_assistant/services/automation_service.py` (`_require_workflow_permissions`)
- `src/iso_assistant/services/workflow_history_service.py`, `workflow_recovery_service.py`
- `tests/unit/test_automation_service.py`, `tests/unit/test_workflow_history_and_concurrency.py`,
  `tests/unit/test_workflow_recovery_service.py`