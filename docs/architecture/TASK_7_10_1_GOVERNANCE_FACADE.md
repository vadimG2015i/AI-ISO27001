# TASK 7.10.1 — ISMS Governance Facade & Service Boundary

## Objective

Provide one stable import boundary for governance operations while retaining the existing domain services as the authoritative implementation.

## Public API

Module: `iso_assistant.services.governance_facade`

- `GovernanceServiceFacade` — immutable service bundle.
- `governance_services` — canonical facade instance.
- `get_governance_services()` — accessor returning the canonical instance.

Domains:

| Facade attribute | Existing implementation |
|---|---|
| `objectives` | `ISMSGovernanceService` |
| `internal_audits` | `InternalAuditService` |
| `corrective_actions` | `CorrectiveActionService` |
| `management_reviews` | `ManagementReviewService` |
| `dashboard` | `GovernanceDashboardService` |

## Rules

- The facade must not duplicate business logic.
- Callers supply the existing SQLAlchemy session and trusted context.
- Existing authorization, project isolation, validation, audit logging and transaction ownership remain unchanged.
- Governance UI modules use the facade; old service module imports remain supported for compatibility.
- Do not introduce a generic application-wide service locator or dynamic string resolution.

## Acceptance evidence

- Facade identity, immutability and public operation tests.
- Existing governance tests.
- UI syntax/compilation.
- No migration, schema or database change.
