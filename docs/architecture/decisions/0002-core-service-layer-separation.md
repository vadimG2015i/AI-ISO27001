# ADR 0002 — Separation of Core and Service Layer

**Status:** Accepted (confirmed in code)

## Context
The generic Automation Core must remain domain-agnostic, but the application needs authentication,
project isolation, RBAC, and DB persistence around execution. Mixing these into the core would couple
generic execution to ISO-specific concerns.

## Decision
Introduce a thin **Service Layer** (`src/iso_assistant/services/automation_service.py`,
`automation_center_service.py`) that is the *only* place where application identity/RBAC/project
scope meet generic execution. The Core knows nothing about users or projects; the Service Layer
orchestrates validation → authorization → compilation → execution and adds persistence/history/
recovery.

## Consequences
- Core stays reusable and testable without an app context.
- All security enforcement lives in one auditable place (the Service Layer).
- The Service Layer depends on the Core, never the reverse.

## Current implementation status
Implemented. `AutomationService.execute_workflow` enforces checks then delegates to the Core;
`AutomationCenterService` is the UI-independent facade.

## Related code / tests
- `src/iso_assistant/services/automation_service.py`, `automation_center_service.py`
- `tests/unit/test_automation_service.py`, `tests/unit/test_automation_center_service.py`