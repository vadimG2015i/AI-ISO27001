# TASK 7.10.UI-02 Defect Register

**Branch:** `feature/milestone-7-10`
**Date:** 2026-12-08
**Task:** UI-02 — Browser (Playwright) acceptance journeys J1–J10

## Defect Summary

| ID | Severity | Journey | Status | Description |
|----|----------|---------|--------|-------------|
| UI-02-D01 | High | J6 | Open | Evidence Verification human gate accept/reject controls not found on Evidence page |
| UI-02-D02 | High | J8 | Open | Human Review approve/reject controls not found on Statement of Applicability page |
| UI-02-D03 | Medium | J9 | Open | Risk Treatment skip controls not found (skip-reason input, Skip J9 button) |
| UI-02-D04 | Low | J2 | Open | UI document upload via Playwright file input unreliable; document inserted directly into DB |

## UI-02-D01 — J6 Evidence Verification: human gate controls not found

**Severity:** High
**Journey:** J6 — Evidence Verification
**Status:** Open
**Reproducibility:** Consistent

**Description:**
When J6 stage is begun on the Compliance Workspace stepper, the test navigates to the
Evidence page to perform the human gate (accept/reject). No accept/reject buttons are
discoverable on the Evidence page. The page renders evidence documents but does not
expose the human review controls needed to complete J6.

**Expected:** Evidence page should provide accept/reject controls for evidence documents
when J6 human gate is active.

**Actual:** Evidence page shows document list but no accept/reject buttons.

**Evidence:** `docs/reports/UI_02/evidence/screenshots/j6_evidence_verification_no_controls.png`

**Workaround:** None available; J6 cannot be completed through the UI.

## UI-02-D02 — J8 Human Review: approve/reject controls not found

**Severity:** High
**Journey:** J8 — Human Review
**Status:** Open
**Reproducibility:** Consistent

**Description:**
When J8 stage is begun on the Compliance Workspace stepper, the test navigates to the
Statement of Applicability page to perform the human gate (approve/reject). No
approve/reject buttons are discoverable on the SoA page. The page renders SoA content
but does not expose the human review controls needed to complete J8.

**Expected:** Statement of Applicability page should provide approve/reject controls
when J8 human gate is active.

**Actual:** SoA page shows content but no approve/reject buttons.

**Evidence:** `docs/reports/UI_02/evidence/screenshots/j8_human_review_no_controls.png`

**Workaround:** None available; J8 cannot be completed through the UI.

## UI-02-D03 — J9 Risk Treatment: skip controls not found

**Severity:** Medium
**Journey:** J9 — Risk Treatment
**Status:** Open
**Reproducibility:** Consistent

**Description:**
When J9 stage is begun on the Compliance Workspace stepper, no skip-reason input field
or "Skip J9" button is discoverable. The stage cannot be skipped through the UI.

**Expected:** J9 stage should provide a skip-reason text input and a "Skip J9" button.

**Actual:** Neither the skip-reason input nor the Skip J9 button is present.

**Evidence:** `docs/reports/UI_02/evidence/screenshots/j9_no_controls.png`

**Workaround:** None available; J9 cannot be skipped through the UI.

## UI-02-D04 — J2: UI document upload via Playwright unreliable

**Severity:** Low
**Journey:** J2 — Document Upload / Start Journey
**Status:** Open
**Reproducibility:** Consistent

**Description:**
Attempting to upload a document through the Evidence page's `st.file_uploader` using
Playwright's `set_input_files` did not register the file in the UI. The document list
continued to show "No evidence documents" after upload attempt.

**Expected:** File upload through the Evidence page UI should register the document.

**Actual:** Upload did not register; document had to be inserted directly into the test
database to enable journey start.

**Evidence:** `docs/reports/UI_02/evidence/screenshots/j2_upload_blocked.png`

**Workaround:** Insert document record directly into the SQLite test database.

## Resolved / Not Defects

None. All open defects require UI changes to expose human gate controls.

## Recommendation

Review the Compliance Workspace stepper rendering logic in `ui/compliance_workspace.py`
and `ui/compliance_workspace_helpers.py` to ensure human gate stages (J6, J8) render
their domain-specific accept/reject controls on the linked pages, and J9 renders its
skip controls inline. The stepper's stage advancement should also be verified to ensure
PENDING stages become BEGINNABLE after their predecessor completes.
