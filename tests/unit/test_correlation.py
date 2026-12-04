"""Focused tests for the correlation context variable."""

from __future__ import annotations

import uuid

import pytest

from iso_assistant.utils import correlation as correlation_module
from iso_assistant.utils.correlation import (
    get_correlation_id,
    use_correlation_id,
)


@pytest.fixture()
def isolated_correlation():
    token = correlation_module._correlation_id.set(None)
    yield
    correlation_module._correlation_id.reset(token)


def test_context_can_be_set_and_read(isolated_correlation):
    correlation_id = str(uuid.uuid4())

    with use_correlation_id(correlation_id) as current:
        assert current == correlation_id
        assert get_correlation_id() == correlation_id

    assert get_correlation_id() is None


def test_previous_value_is_restored(isolated_correlation):
    outer = str(uuid.uuid4())
    inner = str(uuid.uuid4())

    with use_correlation_id(outer):
        with use_correlation_id(inner):
            assert get_correlation_id() == inner
        assert get_correlation_id() == outer

    assert get_correlation_id() is None


def test_sequential_operations_do_not_inherit_id(isolated_correlation):
    first = str(uuid.uuid4())
    second = str(uuid.uuid4())

    with use_correlation_id(first):
        assert get_correlation_id() == first

    with use_correlation_id(second):
        assert get_correlation_id() == second

    assert get_correlation_id() is None


def test_nested_context_restores_outer_value(isolated_correlation):
    outer = str(uuid.uuid4())
    inner = str(uuid.uuid4())

    with use_correlation_id(outer):
        with use_correlation_id(inner):
            assert get_correlation_id() == inner
        assert get_correlation_id() == outer


def test_empty_context_is_safe(isolated_correlation):
    with use_correlation_id(None) as current:
        assert current is None
        assert get_correlation_id() is None

    with use_correlation_id("   ") as current:
        assert current is None
        assert get_correlation_id() is None
