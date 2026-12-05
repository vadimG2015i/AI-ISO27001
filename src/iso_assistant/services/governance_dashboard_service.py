"""Read-only continual-improvement dashboard over authoritative governance records."""
from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from iso_assistant.constants import Permission
from iso_assistant.db.models import (
    ISMSCorrectiveAction, ISMSNonconformity, ISMSObjective,
    InternalAuditEngagement, InternalAuditFinding, InternalAuditProgram,
    ManagementReview, ManagementReviewDecision,
)
from iso_assistant.services._isms_governance_common import authorize, now_utc
from iso_assistant.services.isms_governance_service import ISMSGovernanceService


class GovernanceDashboardService:
    """Computes transparent counts/rates; never stores duplicate domain status."""
    @staticmethod
    def build(db: Session, context, project_id: str, *, as_of: date | None = None) -> dict:
        trusted = authorize(db, context, project_id, Permission.VIEW_PROJECT)
        cutoff = as_of or date.today()
        objective_view = ISMSGovernanceService.dashboard(db, trusted, project_id)
        programs = db.query(InternalAuditProgram).filter_by(project_id=project_id).all()
        engagements = db.query(InternalAuditEngagement).filter_by(project_id=project_id).all()
        findings = db.query(InternalAuditFinding).filter_by(project_id=project_id).all()
        ncs = db.query(ISMSNonconformity).filter_by(project_id=project_id).all()
        actions = db.query(ISMSCorrectiveAction).filter_by(project_id=project_id).all()
        reviews = db.query(ManagementReview).filter_by(project_id=project_id).all()
        decisions = db.query(ManagementReviewDecision).filter_by(project_id=project_id).all()

        planned = [e for e in engagements if e.status != "CANCELLED"]
        completed = [e for e in planned if e.status in {"COMPLETED", "CLOSED"}]
        effective = [a for a in actions if a.status == "EFFECTIVE"]
        verified_actions = [a for a in actions if a.status in {"EFFECTIVE", "INEFFECTIVE"}]
        open_ncs = [n for n in ncs if n.status not in {"CLOSED", "CANCELLED"}]
        overdue_actions = [a for a in actions if a.status not in {"EFFECTIVE", "CANCELLED"} and a.due_date < cutoff]
        overdue_decisions = [d for d in decisions if d.status not in {"COMPLETED", "CANCELLED"} and d.due_date and d.due_date < cutoff]
        open_decisions = [d for d in decisions if d.status not in {"COMPLETED", "CANCELLED"}]
        improvement_opportunities = [f for f in findings if f.finding_type == "IMPROVEMENT_OPPORTUNITY" and f.status != "CLOSED"]
        effectiveness_rate = (len(effective) / len(verified_actions)) if verified_actions else None
        audit_completion_rate = (len(completed) / len(planned)) if planned else None

        return {
            "schema_version": 1,
            "project_id": project_id,
            "as_of": cutoff.isoformat(),
            "generated_at": now_utc().isoformat(),
            "objective_performance": objective_view.model_dump(mode="json"),
            "internal_audit": {
                "programme_count": len(programs), "approved_programme_count": sum(p.status == "APPROVED" for p in programs),
                "engagement_count": len(planned), "completed_engagement_count": len(completed),
                "in_progress_engagement_count": sum(e.status == "IN_PROGRESS" for e in engagements),
                "audit_completion_rate": audit_completion_rate,
                "audit_completion_denominator": len(planned),
                "finding_count": len(findings), "open_improvement_opportunities": len(improvement_opportunities),
            },
            "corrective_action": {
                "nonconformity_count": len(ncs), "open_nonconformities": len(open_ncs),
                "closed_nonconformities": sum(n.status == "CLOSED" for n in ncs),
                "corrective_action_count": len(actions), "effective_actions": len(effective),
                "ineffective_actions": sum(a.status == "INEFFECTIVE" for a in actions),
                "verified_action_count": len(verified_actions), "effectiveness_rate": effectiveness_rate,
                "effectiveness_denominator": len(verified_actions), "overdue_actions": len(overdue_actions),
            },
            "management_review": {
                "review_count": len(reviews), "approved_reviews": sum(r.status == "APPROVED" for r in reviews),
                "open_decisions": len(open_decisions), "overdue_decisions": len(overdue_decisions),
                "decisions_completed": sum(d.status == "COMPLETED" for d in decisions),
            },
            "data_quality": {
                "no_audit_programme": not programs,
                "no_audit_engagements": not planned,
                "no_nonconformities": not ncs,
                "no_management_reviews": not reviews,
                "undefined_rates": [name for name, value in (
                    ("audit_completion_rate", audit_completion_rate),
                    ("corrective_action_effectiveness_rate", effectiveness_rate),
                ) if value is None],
                "missing_values_are_null_not_zero": True,
            },
            "source_counts": {
                "objectives": objective_view.total_objectives, "audit_programmes": len(programs),
                "audit_engagements": len(planned), "audit_findings": len(findings),
                "nonconformities": len(ncs), "corrective_actions": len(actions),
                "management_reviews": len(reviews), "management_review_decisions": len(decisions),
            },
        }
