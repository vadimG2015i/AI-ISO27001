"""Domain models and exceptions for Phase 3 Domain Configuration (Milestone 3.1).

Defines:
- RiskAssessmentModel: Likelihood, Impact, 5x5 scoring, inherent/residual calculation.
- Exceptions for domain boundary validation.
- User/RBAC domain context for authorization checks.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from iso_assistant.constants import (
    IMPACT_DESCRIPTIONS,
    LIKELIHOOD_DESCRIPTIONS,
    ROLE_PERMISSIONS,
    ComplianceStatus,
    GapAssessmentWorkflowStatus,
    Permission,
    RiskLevel,
    RiskStatus,
    RiskTreatmentStrategy,
    SoAWorkflowStatus,
    UserRole,
    calculate_risk_level,
)


class DomainValidationError(ValueError):
    """Raised when domain constraints or scales are violated."""


class UnauthorizedActionError(PermissionError):
    """Raised when an actor lacks the required permission for a domain action."""


@dataclass(frozen=True)
class UserContext:
    """Security/Identity context of the actor performing an operation.

    ``project_ids`` is the set of projects the authenticated principal is
    authorized to access. It defaults to an empty set so that a context
    constructed without an explicit scope is denied by default (fail-closed).
    A real deployment must populate this from the identity provider / project
    membership table; callers must never widen it from request data.
    """

    user_id: str
    role: UserRole
    email: str | None = None
    project_ids: frozenset[str] = frozenset()
    session_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.user_id, str) or not self.user_id.strip():
            raise DomainValidationError("user_id must be a non-empty string.")

        if not isinstance(self.role, UserRole):
            try:
                role = UserRole(self.role)
            except (TypeError, ValueError):
                raise DomainValidationError(
                    f"Unknown user role: {self.role!r}"
                ) from None
            object.__setattr__(self, "role", role)

        if self.project_ids is None:
            object.__setattr__(self, "project_ids", frozenset())
        elif isinstance(self.project_ids, str):
            raise DomainValidationError(
                "project_ids must be a collection of project IDs, not a single string."
            )
        else:
            try:
                scopes = frozenset(self.project_ids)
            except TypeError:
                raise DomainValidationError(
                    "project_ids must be an iterable of strings."
                ) from None
            if not all(isinstance(pid, str) and pid for pid in scopes):
                raise DomainValidationError(
                    "project_ids must contain only non-empty strings."
                )
            object.__setattr__(self, "project_ids", scopes)

        if self.session_id is not None:
            if not isinstance(self.session_id, str) or not self.session_id.strip():
                raise DomainValidationError(
                    "session_id must be a non-empty string when provided."
                )
            object.__setattr__(self, "session_id", self.session_id.strip())

    def is_trusted(self) -> bool:
        """Returns True when this context is bound to an internal session id."""
        return isinstance(self.session_id, str) and bool(self.session_id.strip())

    def require_trusted(self) -> None:
        """Raises UnauthorizedActionError when the context is not session-bound."""
        if not self.is_trusted():
            raise UnauthorizedActionError(
                "Session revalidation required: UserContext is not bound to a live session."
            )

    def has_permission(self, permission: Permission) -> bool:
        """Checks if user's role grants the requested permission."""
        granted = ROLE_PERMISSIONS.get(self.role, set())
        return permission in granted

    def require_permission(self, permission: Permission) -> None:
        """Enforces permission check, raising UnauthorizedActionError if missing."""
        if not isinstance(permission, Permission):
            raise DomainValidationError(f"Invalid permission: {permission!r}")
        if not self.has_permission(permission):
            raise UnauthorizedActionError(
                f"User '{self.user_id}' with role '{self.role.value}' lacks required permission '{permission.value}'."
            )

    def has_project_access(self, project_id: str) -> bool:
        """Returns True only if this principal is a member of ``project_id``."""
        return isinstance(project_id, str) and project_id in self.project_ids

    def require_project_access(self, project_id: str) -> None:
        """Enforces project membership, raising UnauthorizedActionError if absent."""
        if not isinstance(project_id, str) or not project_id:
            raise DomainValidationError("project_id must be a non-empty string.")
        if not self.has_project_access(project_id):
            raise UnauthorizedActionError(
                f"User '{self.user_id}' is not authorized to access project '{project_id}'."
            )


def require_user_context(user_context: UserContext | None) -> UserContext:
    """Validates that an authenticated context was supplied.

    Security-critical entry points call this before any authorization check so
    that omitting ``user_context`` fails closed instead of silently skipping
    RBAC and project-isolation checks.
    """
    if user_context is None:
        raise UnauthorizedActionError(
            "Authentication required: a valid UserContext must be supplied for this operation."
        )
    if not isinstance(user_context, UserContext):
        raise UnauthorizedActionError("Invalid authentication context supplied.")
    return user_context


def require_trusted_context(
    user_context: UserContext | None,
    db: Session | None = None,
) -> UserContext:
    """Validates that a session-bound context was supplied and revalidates it.

    Fail-closed service-boundary guard:
    - ``user_context`` must be a non-null ``UserContext``.
    - ``session_id`` must be present (no legacy fallback).
    - ``db`` must be provided (revalidation requires a live session).
    - The session is revalidated against the database (existence, user_id
      match, revoked_at, expires_at, user active, ACTIVE memberships).
    - Returns a *fresh* ``UserContext`` derived from the database so that
      stale roles/project memberships cannot be carried forward.
    """
    context = require_user_context(user_context)
    if not context.is_trusted():
        raise UnauthorizedActionError(
            "Session revalidation required: UserContext is not bound to a live session."
        )
    if db is None:
        raise UnauthorizedActionError(
            "Session revalidation required: a database session is required."
        )
    try:
        sc = SessionContext.revalidate(
            db, context.session_id, expected_user_id=context.user_id
        )
    except UnauthorizedActionError:
        raise
    except Exception:  # noqa: BLE001 - revalidation must fail closed on any DB error
        raise UnauthorizedActionError(
            "Authentication required: could not verify the supplied session."
        ) from None
    return sc.user_context


def require_admin_permission(
    user_context: UserContext | None,
    permission: Permission,
    db: Session | None = None,
) -> UserContext:
    """Fail-closed administrator permission guard for service boundaries.

    Requires a session-bound context, an administrator role, and the given
    permission. When ``db`` is supplied the session is revalidated against the
    database first. Returns the (possibly refreshed) trusted context.
    """

    context = require_user_context(user_context)
    if db is not None:
        context = require_trusted_context(context, db=db)
    elif not context.is_trusted():
        raise UnauthorizedActionError(
            "Session revalidation required: UserContext is not bound to a live session."
        )
    if context.role != UserRole.ADMINISTRATOR:
        raise UnauthorizedActionError("Administrator role is required.")
    context.require_permission(permission)
    return context


@dataclass
class SessionContext:
    """Wraps a freshly revalidated session together with its UserContext.

    Service methods receive a SessionContext (or a trusted UserContext) and
    can assert that the underlying session row is still active. This makes
    session revocation observable at the service boundary without leaking
    session internals into the domain model.
    """

    session: Any
    user_context: UserContext

    @property
    def is_trusted(self) -> bool:
        """True when the wrapped session is still active at revalidation time."""
        return bool(self.session is not None and self.session.is_active())

    def require_trusted(self) -> UserContext:
        """Returns the trusted UserContext or raises if the session is gone."""
        if not self.is_trusted:
            raise UnauthorizedActionError(
                "Session revalidation failed: session is no longer active."
            )
        return self.user_context

    @classmethod
    def revalidate(
        cls,
        db: Session,
        session_id: str | None,
        *,
        expected_user_id: str | None = None,
        now: datetime | None = None,
    ) -> "SessionContext":
        """Revalidates an internal session id and returns a fresh SessionContext.

        Queries AuthSession by id (internal UUID, not bearer token), checks
        revoked_at, expires_at, user_id match, user active, ACTIVE memberships,
        and derives a fresh UserContext.
        """
        from iso_assistant.constants import MembershipStatus
        from iso_assistant.db.models import AuthSession, ProjectMembership

        if not isinstance(session_id, str) or not session_id.strip():
            raise UnauthorizedActionError(
                "Authentication required: a session id is required."
            )

        current_time = now if now is not None else datetime.now(UTC)
        session = (
            db.query(AuthSession).filter(AuthSession.id == session_id.strip()).first()
        )
        if session is None:
            raise UnauthorizedActionError(
                "Authentication required: invalid session id."
            )

        if session.revoked_at is not None:
            raise UnauthorizedActionError(
                "Authentication required: session is expired or revoked."
            )

        expires_at = session.expires_at
        if expires_at is None:
            raise UnauthorizedActionError(
                "Authentication required: session is expired or revoked."
            )
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= current_time:
            raise UnauthorizedActionError(
                "Authentication required: session is expired or revoked."
            )

        if expected_user_id is not None and session.user_id != expected_user_id:
            raise UnauthorizedActionError(
                "Authentication required: session does not belong to the supplied user."
            )

        user = session.user
        if user is None or not user.is_active:
            raise UnauthorizedActionError(
                "Authentication required: user account is inactive."
            )

        project_ids = frozenset(
            membership.project_id
            for membership in db.query(ProjectMembership)
            .filter(
                ProjectMembership.user_id == user.id,
                ProjectMembership.status == MembershipStatus.ACTIVE.value,
            )
            .all()
        )

        context = UserContext(
            user_id=user.id,
            role=UserRole(user.global_role),
            project_ids=project_ids,
            session_id=session.id,
        )
        return cls(session=session, user_context=context)


class RiskAssessmentModel(BaseModel):
    """Encapsulates 5x5 risk assessment calculations and validation.

    Ensures that likelihood and impact strictly lie within [1, 5] and that
    risk score and qualitative bands are derived deterministically.
    """

    likelihood: int = Field(
        ...,
        ge=1,
        le=5,
        description="Likelihood score from 1 (Rare) to 5 (Almost Certain)",
    )
    impact: int = Field(
        ...,
        ge=1,
        le=5,
        description="Impact score from 1 (Insignificant) to 5 (Catastrophic)",
    )
    score: int | None = Field(
        default=None, description="Calculated score = likelihood * impact (1-25)"
    )
    level: RiskLevel | None = Field(default=None, description="Qualitative risk band")

    @model_validator(mode="after")
    def compute_score_and_level(self) -> "RiskAssessmentModel":
        calculated_score = self.likelihood * self.impact
        if self.score is not None and self.score != calculated_score:
            raise DomainValidationError(
                f"Provided risk score {self.score} does not match likelihood * impact ({calculated_score})"
            )
        self.score = calculated_score
        self.level = calculate_risk_level(calculated_score)
        return self

    @property
    def likelihood_description(self) -> str:
        return LIKELIHOOD_DESCRIPTIONS.get(self.likelihood, "")

    @property
    def impact_description(self) -> str:
        return IMPACT_DESCRIPTIONS.get(self.impact, "")


class InherentResidualRiskEvaluation(BaseModel):
    """Evaluates inherent risk vs residual risk, enforcing Phase 3 invariants."""

    inherent: RiskAssessmentModel
    residual: RiskAssessmentModel | None = None
    treatment_strategy: RiskTreatmentStrategy = RiskTreatmentStrategy.MITIGATE
    treatment_details: str | None = None
    treatment_verified: bool = False

    @model_validator(mode="after")
    def validate_residual_risk_invariants(self) -> "InherentResidualRiskEvaluation":
        """In Phase 3, residual risk cannot be lower than inherent risk purely due to

        the presence of a treatment plan without verification or explicit assessment.
        """
        if (
            self.residual is not None
            and not self.treatment_verified
            and self.residual.score < self.inherent.score
        ):
            raise DomainValidationError(
                f"Unverified risk reduction prohibited: residual risk score ({self.residual.score}) "
                f"cannot be lower than inherent risk score ({self.inherent.score}) without verified treatment (treatment_verified=True)."
            )
        return self


class DomainConfigSummary(BaseModel):
    """Overview of configured domain thresholds, statuses, and permissions."""

    supported_compliance_statuses: list[str] = [s.value for s in ComplianceStatus]
    supported_gap_workflow_statuses: list[str] = [
        s.value for s in GapAssessmentWorkflowStatus
    ]
    supported_risk_statuses: list[str] = [s.value for s in RiskStatus]
    supported_soa_workflow_statuses: list[str] = [s.value for s in SoAWorkflowStatus]
    supported_roles: list[str] = [r.value for r in UserRole]
    risk_matrix_scale: str = "5x5"
    max_risk_score: int = 25
    min_risk_score: int = 1
