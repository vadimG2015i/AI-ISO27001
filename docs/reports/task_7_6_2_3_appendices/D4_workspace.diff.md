# D4 — New Stepper page

File: `ui/compliance_workspace.py` (created)

New file. Substantive structure (full file is new):

```python
def _run(trusted, project, fn, success_msg):
    db = _open_db()
    try:
        fn(db)
        db.commit()
    except JourneyConflictError:
        db.rollback(); db.close(); st.warning(GENERIC_CONFLICT); st.rerun(); return
    except (JourneyNotFoundError, UnauthorizedActionError):
        db.rollback(); db.close(); st.error(GENERIC_ACCESS_ERROR); return
    except (JourneyTransitionError, JourneyStageError, JourneyRecoveryRequiredError) as exc:
        db.rollback(); db.close(); st.error(str(exc)); return
    ...
    db.close(); st.success(success_msg); st.rerun()

def render_compliance_workspace(trusted, project):
    st.title("Compliance Workspace")
    if project is None:
        st.info("Select a project to run the compliance workspace."); return
    ...  # list_journeys -> get_journey; start form when none
    _render_journey_controls(...)   # Pause/Resume/Recover/Cancel (guarded by helpers)
    _render_stepper(...)            # J2..J10 rows; current-stage actions only
```

Purpose: a single page that reflects Journey state and calls the orchestrator/domain
services; human gates (J6/J8) show a warning and link to the domain page instead of
auto-completing; J9 offers skip-with-reason only. No SQL, no ORM writes, caller-owned
transaction, RBAC enforced by services.
Verification: `tests/integration/ui/test_compliance_workspace.py` (skipped without
Streamlit) + orchestrator suites.