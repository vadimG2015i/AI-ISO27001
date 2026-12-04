"""Unit tests for versioned risk profiles (TASK 6.3.1)."""

from __future__ import annotations

import pytest

from iso_assistant.risk.contracts import RiskLevel
from iso_assistant.risk.profiles import (
    DEMO_5X5_PROFILE,
    calculate_risk_level,
    get_profile,
    list_profiles,
    risk_score,
)


def test_demo_profile_is_explicitly_an_example():
    assert DEMO_5X5_PROFILE.is_example is True
    assert "example" in DEMO_5X5_PROFILE.title.lower()
    assert "not" in DEMO_5X5_PROFILE.description.lower()
    assert DEMO_5X5_PROFILE.required_fields == ("likelihood", "impact")


def test_profile_registry_returns_versioned_copy():
    profile = get_profile("DEMO_5X5", "1.0.0")
    assert profile is DEMO_5X5_PROFILE
    assert any(p.profile_id == "DEMO_5X5" for p in list_profiles())


def test_unknown_profile_fails_closed():
    with pytest.raises(KeyError):
        get_profile("NOPE", "1.0.0")


@pytest.mark.parametrize(
    ("likelihood", "impact", "expected"),
    [
        (1, 1, RiskLevel.LOW),
        (1, 4, RiskLevel.LOW),
        (1, 5, RiskLevel.MEDIUM),
        (3, 3, RiskLevel.MEDIUM),
        (2, 5, RiskLevel.HIGH),
        (4, 4, RiskLevel.HIGH),
        (4, 5, RiskLevel.CRITICAL),
        (5, 5, RiskLevel.CRITICAL),
    ],
)
def test_calculate_risk_level_is_deterministic(likelihood, impact, expected):
    first = calculate_risk_level(DEMO_5X5_PROFILE, likelihood, impact)
    second = calculate_risk_level(DEMO_5X5_PROFILE, likelihood, impact)
    assert first is expected
    assert second is expected
    assert risk_score(likelihood, impact) == likelihood * impact


@pytest.mark.parametrize("value", [0, 6, -1])
def test_rating_outside_scale_is_rejected(value):
    with pytest.raises(ValueError):
        calculate_risk_level(DEMO_5X5_PROFILE, value, 3)
    with pytest.raises(ValueError):
        calculate_risk_level(DEMO_5X5_PROFILE, 3, value)


def test_non_integer_rating_is_rejected():
    with pytest.raises(TypeError):
        calculate_risk_level(DEMO_5X5_PROFILE, True, 3)
    with pytest.raises(TypeError):
        calculate_risk_level(DEMO_5X5_PROFILE, 3, 2.5)


def test_profile_scale_has_all_five_levels():
    assert set(DEMO_5X5_PROFILE.likelihood_scale) == {1, 2, 3, 4, 5}
    assert set(DEMO_5X5_PROFILE.impact_scale) == {1, 2, 3, 4, 5}