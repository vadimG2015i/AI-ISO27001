"""Versioned risk assessment profiles and deterministic level calculation.

The profile is data, not business logic: it defines scales, thresholds and
required fields. Multiple profiles may exist; projects select one by id/version.
The bundled profile is explicitly an **example**, not an ISO-mandated matrix.
"""

from __future__ import annotations

from dataclasses import dataclass

from iso_assistant.risk.contracts import RiskLevel


@dataclass(frozen=True)
class RiskAssessmentProfile:
    """A versioned, reproducible risk scoring methodology."""

    profile_id: str
    version: str
    title: str
    description: str
    likelihood_scale: dict[int, str]
    impact_scale: dict[int, str]
    thresholds: tuple[tuple[int, RiskLevel], ...]
    required_fields: tuple[str, ...] = ("likelihood", "impact")
    is_example: bool = False

    def level_for_score(self, score: int) -> RiskLevel:
        for max_score, level in self.thresholds:
            if score <= max_score:
                return level
        return self.thresholds[-1][1]


DEMO_5X5_PROFILE = RiskAssessmentProfile(
    profile_id="DEMO_5X5",
    version="1.0.0",
    title="Demonstration 5x5 profile (example only)",
    description=(
        "Example likelihood x impact matrix for demonstration and tests. "
        "It is NOT prescribed by ISO/IEC 27001:2022 and must not be presented "
        "as a universal or mandatory methodology."
    ),
    likelihood_scale={
        1: "Rare",
        2: "Unlikely",
        3: "Possible",
        4: "Likely",
        5: "Almost certain",
    },
    impact_scale={
        1: "Insignificant",
        2: "Minor",
        3: "Moderate",
        4: "Major",
        5: "Catastrophic",
    },
    thresholds=(
        (4, RiskLevel.LOW),
        (9, RiskLevel.MEDIUM),
        (16, RiskLevel.HIGH),
        (25, RiskLevel.CRITICAL),
    ),
    required_fields=("likelihood", "impact"),
    is_example=True,
)

_PROFILES: dict[tuple[str, str], RiskAssessmentProfile] = {
    (DEMO_5X5_PROFILE.profile_id, DEMO_5X5_PROFILE.version): DEMO_5X5_PROFILE
}


def list_profiles() -> list[RiskAssessmentProfile]:
    return list(_PROFILES.values())


def get_profile(profile_id: str, version: str) -> RiskAssessmentProfile:
    try:
        return _PROFILES[(profile_id, version)]
    except KeyError as exc:
        raise KeyError(f"Unknown risk assessment profile '{profile_id}' v'{version}'.") from exc


def _validate_rating(value: int, scale: dict[int, str], name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{name} must be an integer rating.")
    if value not in scale:
        raise ValueError(f"{name} rating {value} is outside the profile scale.")
    return value


def calculate_risk_level(
    profile: RiskAssessmentProfile, likelihood: int, impact: int
) -> RiskLevel:
    """Deterministically compute the inherent risk level for a profile version."""

    _validate_rating(likelihood, profile.likelihood_scale, "likelihood")
    _validate_rating(impact, profile.impact_scale, "impact")
    return profile.level_for_score(likelihood * impact)


def risk_score(likelihood: int, impact: int) -> int:
    return likelihood * impact


__all__ = [
    "DEMO_5X5_PROFILE",
    "RiskAssessmentProfile",
    "calculate_risk_level",
    "get_profile",
    "list_profiles",
    "risk_score",
]