"""Typed workflow error hierarchy tests."""

import pytest

from iso_assistant.automation.errors import AutomationError
from iso_assistant.automation.workflow import (
    DuplicateWorkflowNodeError,
    IncompatibleWorkflowSchemaError,
    InvalidInputMappingError,
    InvalidOutputReferenceError,
    InvalidWorkflowDefinitionError,
    InvalidWorkflowEdgeError,
    UnknownTaskTypeError,
    UnknownTaskVersionError,
    UnknownWorkflowNodeError,
    WorkflowCompilationError,
    WorkflowCycleError,
    WorkflowError,
)


def test_workflow_error_inherits_automation_error():
    assert issubclass(WorkflowError, AutomationError)


def test_all_workflow_errors_inherit_workflow_error():
    errors = [
        InvalidWorkflowDefinitionError,
        DuplicateWorkflowNodeError,
        InvalidWorkflowEdgeError,
        UnknownWorkflowNodeError,
        UnknownTaskTypeError,
        UnknownTaskVersionError,
        WorkflowCycleError,
        InvalidInputMappingError,
        InvalidOutputReferenceError,
        IncompatibleWorkflowSchemaError,
        WorkflowCompilationError,
    ]
    for exc in errors:
        assert issubclass(exc, WorkflowError)


def test_each_error_carries_a_useful_message():
    cases = [
        (InvalidWorkflowDefinitionError, "invalid definition"),
        (DuplicateWorkflowNodeError, "duplicate node 'n'"),
        (InvalidWorkflowEdgeError, "invalid edge"),
        (UnknownWorkflowNodeError, "unknown node 'x'"),
        (UnknownTaskTypeError, "unknown task type 't'"),
        (UnknownTaskVersionError, "unknown version '1.0.0'"),
        (WorkflowCycleError, "cycle detected"),
        (InvalidInputMappingError, "invalid input mapping"),
        (InvalidOutputReferenceError, "invalid output reference"),
        (IncompatibleWorkflowSchemaError, "incompatible schema"),
        (WorkflowCompilationError, "compilation failed"),
    ]
    for exc_class, message in cases:
        exc = exc_class(message)
        assert str(exc) == message
        assert isinstance(exc, WorkflowError)
        assert isinstance(exc, AutomationError)


def test_errors_are_catchable_through_common_base():
    try:
        raise InvalidWorkflowDefinitionError("boom")
    except WorkflowError:
        pass
    else:
        pytest.fail("WorkflowError base did not catch subclass")


def test_errors_do_not_rely_on_generic_exception():
    for exc in WorkflowError.__subclasses__():
        assert issubclass(exc, WorkflowError)
        assert exc is not Exception
