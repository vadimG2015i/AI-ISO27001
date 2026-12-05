# D3 — J6 Evidence Verification completeness

File: `src/iso_assistant/services/journey_orchestrator_service.py`
Method: `validate_stage_completion()` (J6 branch)

Domain truth: `PassageEvidence.status` ∈ {PROPOSED, ACCEPTED, REJECTED}; the view field
is `status` (not `review_status`). J6 is complete only when EVERY evidence record for the
document carries a human decision.

BEFORE:
```python
            evidence = PassageEvidenceService.list_for_document(
                db, project_id, job.document_id, trusted
            )
            reviewed = [e for e in evidence if getattr(e, "review_status", None) in ("ACCEPTED", "REJECTED")]
            if evidence and not reviewed:
                return False, "Evidence has not been reviewed by a human.", {}
            return True, "", {"document_id": job.document_id}
```
AFTER:
```python
            evidence = PassageEvidenceService.list_for_document(
                db, project_id, job.document_id, trusted
            )
            if not evidence:
                return False, "No evidence is available to verify.", {}
            # J6 is complete only when EVERY evidence record for the document has a
            # human decision (ACCEPTED/REJECTED). A single reviewed record is not
            # sufficient while others remain PROPOSED/unknown.
            unreviewed = [
                e for e in evidence if e.status not in ("ACCEPTED", "REJECTED")
            ]
            if unreviewed:
                return (
                    False,
                    f"{len(unreviewed)} of {len(evidence)} evidence record(s) "
                    "have not been reviewed by a human.",
                    {},
                )
            return True, "", {"document_id": job.document_id}
```
Reason: the old code read a non-existent attribute (`review_status`) — so `reviewed` was
always empty and J6 could never complete when evidence existed — and, if it had worked,
would have accepted a single reviewed record while others stayed PROPOSED.
Verification: `test_j6_requires_all_evidence_reviewed` (no evidence / partial / all reviewed).