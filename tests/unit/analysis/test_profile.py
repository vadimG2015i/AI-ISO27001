"""Unit tests for the versionable ISO 27001 analysis profile (TASK 6.2.1)."""

from dataclasses import FrozenInstanceError

import pytest

from iso_assistant.analysis.profile import (
    DEFAULT_ISO27001_PROFILE,
    PROFILE_ID,
    PROFILE_VERSION,
    STANDARD_EDITION,
    AnalysisProfile,
    build_iso27001_profile,
    load_iso27001_profile,
)


def test_default_profile_uses_existing_catalog():
    # The catalog is loaded from the existing non-copyrighted structural data,
    # not fabricated here.
    assert DEFAULT_ISO27001_PROFILE.catalog_size() > 0
    assert "A.5.15" in DEFAULT_ISO27001_PROFILE.control_catalog


def test_default_profile_identity():
    assert DEFAULT_ISO27001_PROFILE.profile_id == PROFILE_ID
    assert DEFAULT_ISO27001_PROFILE.version == PROFILE_VERSION
    assert DEFAULT_ISO27001_PROFILE.standard_edition == STANDARD_EDITION


def test_profile_is_immutable():
    with pytest.raises(FrozenInstanceError):
        DEFAULT_ISO27001_PROFILE.version = "9.9.9"  # type: ignore[misc]


def test_profile_instructions_mention_untrusted_data():
    assert "UNTRUSTED DATA" in DEFAULT_ISO27001_PROFILE.model_instructions
    assert "non-conformity" in DEFAULT_ISO27001_PROFILE.model_instructions


def test_empty_catalog_is_supported_without_fabrication():
    profile = build_iso27001_profile(control_catalog={})
    assert profile.catalog_size() == 0
    assert "No structural control catalog" in profile.model_instructions


def test_custom_catalog_override():
    profile = build_iso27001_profile(control_catalog={"A.5.1": "Policies"})
    assert profile.control_catalog["A.5.1"] == "Policies"
    assert profile.catalog_size() == 1


def test_load_known_version():
    profile = load_iso27001_profile(PROFILE_VERSION)
    assert isinstance(profile, AnalysisProfile)
    assert profile.version == PROFILE_VERSION


def test_load_unknown_version_raises():
    with pytest.raises(ValueError, match="Unknown analysis profile version"):
        load_iso27001_profile("0.0.0")


def test_profile_version_is_configurable():
    profile = build_iso27001_profile(profile_version="2.0.0")
    assert profile.version == "2.0.0"