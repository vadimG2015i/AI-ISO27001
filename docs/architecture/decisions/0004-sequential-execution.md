# ADR 0004 — Sequential execution

**Status:** Accepted (confirmed in code)

## Context
The first workflows are linear (extract → prepare → chunk). The team needed a correct, deterministic
executor before considering parallelism, which adds scheduling and state-machine complexity.

## Decision
Execute compiled plans **sequentially**, node by node, in the deterministic topological order produced
by the compiler (Kahn's algorithm with lexicographic tie-break). On the first failure, stop and return
a structured `ExecutionResult`. No async, no parallel branches, no retry execution.

## Consequences
- Deterministic, easy-to-reason execution and testing.
- `RetryPolicy` is declared on `TaskMetadata` but **not** acted upon (documented limitation).
- Controlled parallelism / branching is deferred to spec milestone 6.7.

## Current implementation status
Implemented in `SequentialWorkflowExecutor`. Stateless across runs; each `execute()` builds fresh
state.

## Related code / tests
- `src/iso_assistant/automation/execution/sequential_executor.py`
- `tests/unit/automation/execution/test_sequential_executor.py`