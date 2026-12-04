"""Pytest configuration for live OpenAI integration tests (tests/integration/llm_live/).

All tests are gated behind the ISO_ASSISTANT_RUN_LLM_INTEGRATION environment
variable. Without it, every test is skipped and no OpenAI client is created and
no network call is made.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

from iso_assistant.llm.openai_adapter import OpenAIAdapter

RUN_LIVE = os.environ.get("ISO_ASSISTANT_RUN_LLM_INTEGRATION") == "1"


@pytest.fixture(autouse=True)
def live_config() -> dict[str, str]:
    """Validate live-test configuration for every test in this package.

    * opt-in off  → skip the test (no client, no network)
    * opt-in on, missing key/model → explicit configuration error
    * opt-in on, all present → return {api_key, model}
    """

    if not RUN_LIVE:
        pytest.skip(
            "Live OpenAI integration tests require ISO_ASSISTANT_RUN_LLM_INTEGRATION=1"
        )

    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        pytest.fail(
            "ISO_ASSISTANT_RUN_LLM_INTEGRATION=1 but OPENAI_API_KEY is missing or empty"
        )

    model = os.environ.get("ISO_ASSISTANT_OPENAI_MODEL", "")
    if not model:
        pytest.fail(
            "ISO_ASSISTANT_RUN_LLM_INTEGRATION=1 but ISO_ASSISTANT_OPENAI_MODEL is missing or empty"
        )

    return {"api_key": api_key, "model": model}


@pytest.fixture
def live_api_key(live_config: dict[str, str]) -> str:
    """Return the OpenAI API key from validated live configuration."""
    return live_config["api_key"]


@pytest.fixture
def live_model(live_config: dict[str, str]) -> str:
    """Return the OpenAI model from validated live configuration."""
    return live_config["model"]


@pytest.fixture
def live_adapter(live_api_key: str) -> Iterator[OpenAIAdapter]:
    """Create a real OpenAIAdapter configured with the live API key.

    The adapter uses max_retries=0 (default) — no retry logic is added.
    No API call is made during construction. The adapter is closed after
    the test completes, including when the test fails.
    """

    adapter = OpenAIAdapter(api_key=live_api_key)
    try:
        yield adapter
    finally:
        adapter.close()


__all__ = []
