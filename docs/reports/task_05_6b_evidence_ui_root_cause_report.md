# TASK 05.6B — Evidence UI Root Cause Investigation Report

**Task:** `TASK 05.6B — EVIDENCE UI ROOT CAUSE INVESTIGATION` (read-only; no fixes implemented)  
**Investigation date:** 2026-11-18  
**Primary reproducible diagnostic run:** `post_reload_diag_20261118_0627`  
**Run directory:** `docs/reports/evidence_05_6b_e2e_stabilization/groups/e2e06_investigation__post_reload_diag_20261118_0627/`  
**Status:** E2E-06 reproducible diagnostic **FAIL** (per run classification); **root cause NOT PROVEN from available evidence** (unresolved with specific narrowing).

> Scope honored: read-only investigation of Evidence UI execution path. No application, auth/session, RBAC/authorization, model/schema, `DocumentService`, `ControlMappingService`, upload/delete, or business logic modified. No fixes implemented. E2E-07–12 and TASK 05.7 not started. Existing worktree changes and prior E2E artifacts preserved.

---

## 1. Files and functions traced

| Area | File | Key functions / symbols |
|---|---|---|
| Direct Streamlit page entry (Evidence/Document Upload) | `ui/pages/1_📁_Document_Upload.py` | Module-level flow: `require_trusted_session()` → `get_valid_selected_project(trusted)` → `render_sidebar(trusted, project)` → `render_evidence_page(trusted, project)` |
| Main app entry / alternate navigation | `ui/app.py` | `run_app()` via `ui.auth` |
| Trusted session, project, shell, navigation | `ui/auth.py` | `_ensure_app_initialized`, `resolve_trusted_session`, `_username_for_context`, `require_trusted_session`, `render_login_screen`, `render_password_change_screen`, `list_accessible_projects`, `get_valid_selected_project`, `render_project_selector`, `render_sidebar`, `run_app` (routes `"Evidence"` to `render_evidence_page`) |
| Evidence UI (presentation/service orchestration) | `ui/evidence.py` | `_open_db`, `list_project_documents`, `get_document`, `ingest_document`, `delete_document`, `filter_sort_paginate`, `document_table_rows`, `render_details`, `render_evidence_page` |
| Session-state intent (no trusted identity storage) | `ui/state.py` | Compatibility placeholder; removed untrusted active project/user keys |
| Backend list path (compared) | `src/iso_assistant/services/document_service.py` | `DocumentService.list_documents(db, project_id, user_context=...)` |
| Repository list path | `src/iso_assistant/db/repository.py` | `DocumentRepository.list_project_documents(db, project_id)`; `ProjectRepository.get_or_create_default_project` (context for default workspace observed post-login) |

Supporting diagnostic artifacts reviewed: `e2e06_post_reload_result.json`, `e2e06_post_reload_diagnostic_report.md`, `post_reload_page_text.txt`, `post_reload_controls.json`, `post_reload_db_snapshot.json`, `post_reload_service_snapshot.json`, `browser_console.json`, `failed_requests.json`, `steps.jsonl`, and screenshots (`post_reload_domcontentloaded.png`, `post_reload_ready.png`, `post_reload_failure.png`).

---

## 2. Exact call chain from Evidence page to `DocumentService`

### 2.1 Direct page entry: `ui/pages/1_📁_Document_Upload.py`
1. `trusted = require_trusted_session()` (`ui.auth`).
2. `project = get_valid_selected_project(trusted)` (`ui.auth`).
3. `render_sidebar(trusted, project)` (`ui.auth`).
4. `render_evidence_page(trusted, project)` (`ui.evidence`).

### 2.2 Trusted session resolution (`ui.auth`)
- `require_trusted_session()` → `_ensure_app_initialized()` (idempotent `init_db`, baseline standards seed if needed) → `resolve_trusted_session()`.
- `resolve_trusted_session()` reads opaque token from `st.session_state["auth_session_token"]`; opens `SessionLocal()`; calls `AuthenticationService(db).validate_session(token)` to obtain trusted `UserContext` (DB-derived: session/user/memberships/role/project access set); fetches username/display name and `must_change_password` via `UserManagementService.get_user`; returns `TrustedSession(token, context, username, display_name, must_change_password)`. On invalid/expired/error it clears auth state and returns `None` (page gate then shows login/expired flow).
- Mandatory password change gates protected render unless allowed.

### 2.3 Active project retrieval/validation (`ui.auth`)
- `get_valid_selected_project(trusted)`:
  - `projects = list_accessible_projects(trusted.context)`.
  - `list_accessible_projects` queries DB for `Project` joined with active `ProjectMembership` for `context.user_id`, filtered to `Project.id in context.project_ids`, ordered by name; returns `AccessibleProject(id,name,organization_name,scope_description)` list. On exception returns empty (fail-closed).
  - Reads `st.session_state["selected_project_id"]`; if missing/invalid vs allowed IDs, defaults to first accessible project and stores it; returns matching `AccessibleProject` (or first).
- `render_project_selector(trusted)` (used in `run_app`/UI flow) presents accessible projects and writes selected id to `st.session_state["selected_project_id"]`, then returns `get_valid_selected_project(trusted)`.

### 2.4 Evidence render and document load (`ui/evidence.py`)
- `render_evidence_page(trusted, project)`:
  - Renders header/caption.
  - If `project is None` → warning "Select an accessible project..." and return.
  - If `not trusted.context.has_permission(Permission.VIEW_PROJECT)` → access error and return.
  - Upload section (permission-gated): submits via `DocumentService.ingest_document(db, project.id, filename, content, user_context=trusted.context)` in a fresh DB session (`_open_db()` / `SessionLocal()`).
  - `st.divider()`; `st.subheader("Evidence documents")`.
  - `docs = list_project_documents(trusted, project)`:
    - `db = _open_db()` (`SessionLocal()`), try `DocumentService.list_documents(db, project.id, user_context=trusted.context)`, finally `db.close()`.
  - If exception → safe error and return.
  - If `not docs` → `st.info("No evidence documents have been uploaded for this project.")` and return (no filters/table/details rendered).
  - If docs present → computes filters/options, calls `filter_sort_paginate(...)`, renders caption `Showing {len(page_docs)} of {total} document(s)...`, `st.dataframe(document_table_rows(page_docs))`, details selector (`"View details for"` options built from page docs), and on selection loads `DocumentService.get_document` and `render_details` (mappings, preview, delete/map actions as permitted).

### 2.5 Backend enforcement (`DocumentService` / repository)
- `DocumentService.list_documents(db, project_id, user_context)`:
  - `require_user_context(user_context)`.
  - `user_context.require_permission(Permission.VIEW_PROJECT)`.
  - `user_context.require_project_access(project_id)`.
  - `return DocumentRepository.list_project_documents(db, project_id)`.
- `DocumentRepository.list_project_documents`: `db.query(Document).filter(Document.project_id == project_id).all()`.

---

## 3. Comparison: independent diagnostic call vs UI call

| Aspect | Independent trusted call (diagnostic, `post_reload_diag_20261118_0627`) | UI call path (`ui/evidence.py` via authenticated Streamlit session) | Comparison |
|---|---|---|---|
| DB target | Temp SQLite `.../e2e06_investigation__post_reload_diag_20261118_0627/runtime/e2e.db` (diagnostic process) | `SessionLocal()` in Streamlit process started with `DATABASE_URL=sqlite:///<same temp db path>` (run env per investigation script) | **Same isolated run DB intended/configured**; Streamlit and diagnostic read same runtime DB file for this run. |
| User identity source | DB lookup by username `admin` | `AuthenticationService.validate_session(token)` → DB-derived `TrustedSession.context.user_id/role` for logged-in user | Both DB-derived/trusted (not UI-constructed). |
| Role | `ADMINISTRATOR` | From validated session context (`TrustedSession` for admin in recovery) | Consistent. |
| Active/target project | `Project Alpha` (`project_id` from DB by name) | `project` arg = `get_valid_selected_project(trusted)` / selector-stored id validated against accessible active projects | Recovery evidence shows `Project: Project Alpha` in UI and project selector used for Alpha; **project object/id expected to match selected Project Alpha**. |
| Membership/access context | Active memberships loaded from DB; `UserContext(..., project_ids=frozenset(active membership ids))`; `has_active_project_access: true` | `context` from `validate_session` includes memberships/project_ids; project validated as accessible to context | DB snapshot shows Project Alpha membership exists and active for admin; trusted service context had access. **No evidence of membership loss.** |
| `user_context` passed to service | Explicit trusted `UserContext` (reconstructed independently of browser) | `trusted.context` from resolved trusted session | Both trusted, DB-backed. |
| `project_id` passed to `list_documents` | `Project Alpha` id from DB | `project.id` of validated selected accessible project | **Code path correct**; runtime value not directly instrumented in UI (see gaps). |
| Service invocation | `DocumentService.list_documents(db, pa.id, user_context=ctx)` | `DocumentService.list_documents(db, project.id, user_context=trusted.context)` | Same API/contract. |
| Returned documents (captured) | `service_document_count: 1`, `service_has_target: true`, filename `valid_evidence.pdf`, `error: null` (post-reload snapshot) | Not directly logged; **inferred from recovery page text**: list controls/caption fragment `"Evidence documents"..."Search..."..."Showing "` rendered (non-empty branch) rather than empty-state message | **Service capability proven correct**; **UI branch implies non-empty `docs` returned** but filename not confirmed visible in captured text (truncation/representation caveat). |
| Subsequent filtering | None | `filter_sort_paginate(docs, search, status, type, sort_by, sort_desc, page, 10)` with default widget state (fresh session after reload/login) | Defaults should include all docs; no evidence of active filter hiding doc. |
| DB/session instance | Diagnostic-owned SQLAlchemy session/engine to same DB file | App-owned `SessionLocal()` per call in Streamlit process | Different session objects, same DB; no commit-visibility issue evidenced. |
| Post-reload auth state | N/A (browser-independent) | Reload dropped browser/app session to login; normal login restored dashboard, project selection, Evidence navigation | Session loss on reload observed; backend data/session rows/memberships remained valid. |

**Documented actual values (from diagnostic artifacts):**
- Authenticated user: `admin` (active, `must_change_password=false`, `ADMINISTRATOR`), user exists in DB.
- Active project (target): `Project Alpha` exists in DB; recovery UI shows `Project: Project Alpha` and project selector used for Alpha (`project_selected: true`).
- Membership/access: active membership for Project Alpha exists; trusted context has active project access.
- Session rows for user: 2; active/unrevoked/unexpired: 1 (post-reload snapshot).
- Trusted `DocumentService.list_documents(Project Alpha)`: count 1, includes `valid_evidence.pdf`, no error.
- Browser after reload (ready): login form visible; authenticated nav/project selector not visible.
- Recovery: login succeeded (`dashboard`), project selector visible, Project Alpha selected, Evidence navigated, recovery completed; `document_filename_visible_after_recovery: false` per text probe.

---

## 4. Evidence supporting / constraining root-cause determination

**Strongly supported by captured evidence:**
1. **Persistence and backend correctness:** `post_reload_db_snapshot.json` confirms `document_exists_in_project=true`, target `valid_evidence.pdf` in Project Alpha (`SUCCESS`), correct user/project/membership state. `post_reload_service_snapshot.json` confirms trusted DB-derived `DocumentService.list_documents` returns the document for Project Alpha with access and no error.
2. **Reload/session behavior:** Post-reload ready state shows login form and no authenticated/project UI (`post_reload_page_text.txt`, `post_reload_controls.json`, screenshots `post_reload_domcontentloaded.png`, `post_reload_ready.png`; indicators `login_form_visible=true`, others false). Browser console/page errors and failed requests empty.
3. **Recovery reached Evidence for Project Alpha:** `steps.jsonl` and result show normal login success, project selection and Evidence navigation success, recovery completed. `recovery_page_text_hint` includes authenticated shell, `Project: Project Alpha`, `Evidence management`, upload/list controls, filters, and caption fragment `Showing ` — consistent with Evidence page non-empty branch rendering (not the empty-state `No evidence documents have been uploaded for this project.` path).
4. **No direct evidence of wrong identity/role/membership in DB:** Admin active, admin role, Project Alpha membership present, active session row(s) present as recorded.

**Evidence gaps / limitations preventing proof of a single UI defect:**
1. **Post-recovery page text truncated:** `recovery_page_text_hint` ends at `Showing `; full list/table/detail-selector text not preserved. The diagnostic visibility probe checked only plain body text for filename/empty-state/heading/project (`ui_document_visibility`) and did not probe the `View details for` selectbox options.
2. **Streamlit rendering representation:** `st.dataframe` content may not be reliably captured as plain filename text in all DOM/text snapshots; details options require interaction to be enumerated. Therefore `document_filename_visible_after_recovery=false` (text probe) does **not** by itself prove the document was absent from rendered UI state.
3. **No UI-side parameter instrumentation:** Actual runtime `project.id`, `trusted.context.user_id/project_ids`, and `len(docs)` returned inside `render_evidence_page`/`list_project_documents` during recovery were not logged (investigation script captured DB/service independently, not UI internals). Static code shows correct parameter passing, but runtime values in that render are not directly evidenced.
4. **App structure complexity:** Both `ui/auth.run_app()` (sidebar radio navigation rendering Evidence in-place) and Streamlit multipage file `ui/pages/1_📁_Document_Upload.py` exist; diagnostic recovery navigated via text click (`Evidence`) in the rendered UI, but the exact Streamlit page/render context instance is not independently proven beyond observed UI state.

---

## 5. Root-cause classification

**Classification: `unresolved` (not proven).**

**Narrowing based on evidence:**
- **Ruled out (proven not the cause):** database persistence loss; trusted `DocumentService.list_documents` failure for correct DB-derived admin/Project Alpha context; missing user/project/membership in DB at post-reload capture; explicit browser console/page/request failures in captured logs.
- **Observed contributing behavior:** browser reload resulted in loss of authenticated Streamlit/browser session state (login required). DB/session records remained; normal re-authentication and project/Evidence navigation completed.
- **Not proven:** a specific application defect in Evidence UI parameter passing, filtering, DB/session selection, or rendering. The failing signal (`document filename not visible in recovery text probe`) is ambiguous because (a) recovery text is truncated before list content and (b) the non-empty Evidence list branch appears to have rendered (`Showing ...` with filters present, no empty-state text evidenced), so the UI may have received/rendered data not captured by the filename text probe.

A hypothesis (e.g. stale Streamlit state, selector/project mismatch, dataframe visibility artifact, or render-path issue) is **not** a root cause.

---

## 6. Whether a fix is justified

**Not justified at this time.** No specific, reproducibly proven application root cause has been established. Implementing a fix now would be speculative and risks changing correct auth/project/service behavior without evidence. A fix is justified only after a follow-up diagnostic run captures definitive post-recovery UI evidence (see proposed minimal instrumentation and capture additions).

---

## 7. Minimal proposed fix (not implemented)

**No fix proposed for implementation yet** because root cause is unresolved/unproven.

**If/when a proven cause is identified,** the fix must remain minimal and scoped to the proven defect only, without altering models, migrations, auth/session services, RBAC/authorization semantics, `DocumentService`, `ControlMappingService`, upload/deletion business logic, or security invariants. Examples of *conditional* minimal directions (only applicable if proven):
- If proven to be **UI parameter mismatch** (wrong `project_id`/`user_context`): correct the specific argument source in `ui/evidence.py` or the specific caller path while preserving trusted context/project validation.
- If proven to be **Streamlit state/rerun restoration defect** affecting selected project/list refresh: reset/derive only the specific stale state keys at the specific transition point.
- If proven to be **filter/pagination empty-page artifact**: correct only the pagination/filter edge condition.
- If proven to be **detection-only artifact** (document actually rendered): no application fix; adjust diagnostic visibility checks to conclusively observe rendered list/detail options.

---

## 8. Explicit unresolved questions

1. During recovery render of `render_evidence_page` (after successful login + Project Alpha selection + Evidence navigation), what were the actual runtime values of `project.id`, `trusted.context.user_id`, `trusted.context.project_ids` (and access to that project), and `len(docs)` returned by `list_project_documents`?
2. Did the rendered Evidence view actually contain `valid_evidence.pdf` in the dataframe and/or in the `View details for` selectbox options (opened state) after recovery, despite the filename text probe returning false?
3. Was the "Showing X of Y document(s)" caption in recovery `Showing 1 of 1` (or another count), and was the empty-state message absent? (recovery text is truncated before this value.)
4. Is the observed post-reload session loss (login required despite active/unrevoked/unexpired session rows in DB) expected Streamlit/browser session behavior in this architecture, or a separate session-restoration issue? (This affects interpretation but does not by itself explain missing document if DB/service are correct and recovery completed.)
5. Does navigation occur through `ui.auth.run_app()` in-app radio routing, the multipage `ui/pages/1_📁_Document_Upload.py` entry, or both in a way that produces divergent state? A targeted trace is needed to confirm the active render context in the failing case.

---

## 9. Minimal temporary diagnostic instrumentation proposal (if needed; not applied)

Static tracing and existing artifacts are insufficient to prove runtime UI parameters and definitive post-recovery rendered content. If authorized later, add **temporary, reversible, run-scoped** diagnostics only (no behavior changes), e.g.:
- In `ui/evidence.py` around `render_evidence_page`/`list_project_documents`: log to a run-specific file (path provided via env var, e.g. `E2E06_UI_DIAG_PATH`) only safe fields: timestamp, boolean flags, counts, `project.id`, `trusted.context.user_id`, `sorted(list(trusted.context.project_ids))`, `has_project_access`, `len(docs)`, and document IDs/filenames count/hash-like non-sensitive markers as appropriate — **no tokens, cookies, passwords, hashes of credentials, raw text, stored paths, secrets, or tracebacks**.
- Guarded by an explicit env flag (e.g. `E2E06_UI_DIAG=1`) so default behavior is unchanged; remove after diagnosis.
- In investigation script, capture post-recovery: full (untruncated) visible page text, explicit empty-state presence, "Showing X of Y" text, and probe/open `View details for` options for target filename (bounded wait), with screenshot.

This is a proposal only; no instrumentation was added in this investigation.

---

## 10. Conclusion

- **Reproducible failure:** Yes (diagnostic run `post_reload_diag_20261118_0627`, `FAIL`, run completed, teardown clean).
- **Proven facts:** DB, memberships, and trusted `DocumentService` access remain correct for `valid_evidence.pdf` in Project Alpha after reload; reload requires login; normal login/project/Evidence recovery completes but the filename was not confirmed visible by the captured text probe.
- **Root cause:** **Unresolved / not proven.** Available evidence rules out DB/service/list correctness but is insufficient to prove a specific UI parameter, state, filtering, or rendering defect versus an observation/capture limitation.
- **Fix:** Not implemented and not justified without proof.
