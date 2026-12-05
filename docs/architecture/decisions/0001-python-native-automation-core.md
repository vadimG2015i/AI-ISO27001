# ADR 0001 — Python-native Automation Core

**Status:** Accepted (confirmed in code)

## Context
The product needs multi-step automation (document processing, and future domain workflows) without
tying the core to a heavyweight external orchestration framework. The team wanted a core that is
testable in-process, has no network/DB dependency, and can be embedded in the existing Python app.

## Decision
Build a **Python-native** Automation Core in `src/iso_assistant/automation/`. It is a plain
Python package (Pydantic models + a sequential executor) with **no** dependency on Streamlit, the
database session, or ISO-specific authorization. Third-party orchestration engines
(LangGraph/Temporal/Celery) are **not** used as the product core.

## Consequences
- The core is fast to unit-test and has no runtime infrastructure requirements.
- There is no distributed/queue capability in the core; that is deferred to a future worker runtime
  (spec milestone 6.3).
- The core must stay free of `iso_assistant.ai`, `iso_assistant.db`, and `ui` imports; this boundary
  is enforced by review and by the import graph.

## Current implementation status
Implemented. `src/iso_assistant/automation/**` contains contracts, registry, workflow
models/validation/compiler, execution state, input resolver, and the sequential executor.

## Related code / tests
- `src/iso_assistant/automation/contracts.py`, `registry/task_registry.py`,
  `workflow/*`, `execution/*`
- `tests/unit/automation/**`