# Architecture Decision Records (ADRs)

Confirmed architectural decisions for AI-ISO27001, each backed by code and tests.

> **Rule:** an ADR is only recorded here if the decision is **visible in the code**. Decisions that
> cannot be confirmed are marked "requires confirmation" and are not asserted as fact.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-python-native-automation-core.md) | Python-native Automation Core | Accepted |
| [0002](0002-core-service-layer-separation.md) | Separation of Core and Service Layer | Accepted |
| [0003](0003-rbac-outside-generic-core.md) | RBAC enforcement outside the generic Core | Accepted |
| [0004](0004-sequential-execution.md) | Sequential execution | Accepted |
| [0005](0005-persistence-observer.md) | PersistenceObserver write-through | Accepted |
| [0006](0006-executor-per-run.md) | A separate executor instance per run | Accepted |
| [0007](0007-transactional-persistence-observer.md) | Transactional persistence observer | Accepted |
| [0008](0008-observer-error-isolation.md) | Safe handling of observer errors | Accepted |
| [0009](0009-recovery-without-reexecution.md) | Workflow recovery without automatic re-execution | Accepted |

See also `../../IMPLEMENTATION_STATUS.md` and `../../MASTER_ROADMAP.md`.