"""
Stabilized Playwright E2E harness for TASK 05.6B.
Real Streamlit + real backend + temp SQLite/uploads only. No mock backend, no user DB changes.
"""
from __future__ import annotations
# ruff: noqa

import argparse
import hashlib
import io
import json
import os
import re
import socket
import subprocess
import sys
import time
import traceback
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
STAB = Path(__file__).resolve().parent
SRC = ROOT / "src"
for pth in (str(ROOT), str(SRC)):
    if pth not in sys.path:
        sys.path.insert(0, pth)
os.environ.setdefault("PYTHONPATH", str(SRC))

from reportlab.pdfgen import canvas
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iso_assistant.constants import AuditAction, MembershipStatus, Permission, UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.models import AuditLog, AuthSession, Document, LocalUser, Project, ProjectMembership
from iso_assistant.db.standards_loader import seed_database_standards
from iso_assistant.domain_config import UnauthorizedActionError, UserContext
from iso_assistant.security.file_validator import FileValidator
from iso_assistant.services.document_service import DocumentService
from sqlite_evidence import sqlite_snapshot_copy

from iso_assistant.domain_config import UserContext
from iso_assistant.security.authentication import AuthenticationService
from iso_assistant.security.bootstrap import BootstrapService
from iso_assistant.security.password_hasher import PasswordHasher
from iso_assistant.security.user_management import UserManagementService
from iso_assistant.services.document_service import DocumentService

CREDS = {
    "admin": {"u": "admin", "bootstrap": "ChangeMe_123!", "p": "NewAdmin_123!"},
    "analyst_a": {"u": "analyst_a", "p": "AnalystA_12345!"},
    "analyst_b": {"u": "analyst_b", "p": "AnalystB_12345!"},
    "auditor_a": {"u": "auditor_a", "p": "AuditorA_12345!"},
    "no_access": {"u": "no_access", "p": "NoAccess_12345!"},
    "must_change": {"u": "mustchg", "p": "TempPass_12345!", "new": "NewPass_12345!"},
}
REDACT = [v for c in CREDS.values() for k, v in c.items() if k in ("p", "bootstrap", "new") and v]

GROUP_SCENARIOS = {
    "diag_e2e03": ["E2E-03"],
    "diag_e2e04": ["E2E-04"],
    "auth": ["E2E-01", "E2E-02", "E2E-03", "E2E-10"],
    "project": ["E2E-04", "E2E-07"],
    "evidence": ["E2E-05", "E2E-06", "E2E-08", "E2E-09"],
    "authorization": ["E2E-11", "E2E-12", "MAP-01"],
    "task11": [
        "E2E-11-01",
        "E2E-11-02",
        "E2E-11-03",
        "E2E-11-04",
        "E2E-11-05",
        "E2E-11-06",
        "E2E-11-07",
        "E2E-11-08",
    ],
    "all": ["E2E-01","E2E-02","E2E-03","E2E-04","E2E-05","E2E-06","E2E-07","E2E-08","E2E-09","E2E-10","E2E-11","E2E-12","MAP-01"],
}
SCENARIO_META = {
    "E2E-01": ("Unauthorized access", "Open protected pages without auth; verify guard and no protected data."),
    "E2E-02": ("Login", "Valid login shows authorized interface."),
    "E2E-03": ("Mandatory password change", "Gate, direct block before change, change succeeds, access continues."),
    "E2E-04": ("Project Selector", "Project list/switch reflected in dashboard/evidence; context isolated."),
    "E2E-05": ("Evidence Upload", "Valid upload in Project A: safe message, listed, DB record with correct project_id."),
    "E2E-06": ("Evidence persistence", "After reload document persists without duplicate."),
    "E2E-07": ("Project Isolation", "A evidence not shown in B UI; backend denies cross-project access."),
    "E2E-08": ("Invalid File Validation", "Invalid files give safe messages, no bad persist, no sensitive leaks."),
    "E2E-09": ("Duplicate Evidence", "Same file twice deduped with safe message, no second record."),
    "E2E-10": ("Logout", "Logout, direct URL, refresh guarded."),
    "E2E-11": ("Session revocation", "Revoked session rejected on next request/reload."),
    "E2E-12": ("RBAC", "Analyst/auditor/no-access and backend authorization checks."),
    "MAP-01": ("Mapping / Review", "Supported mapping/review with audit/RBAC/project isolation; no unlink."),
    "E2E-11-01": ("Evidence UI access", "Administrator login opens the Evidence page and upload controls."),
    "E2E-11-02": ("Valid PDF upload", "Upload the existing valid PDF fixture through the browser UI and verify DB, file, hash, and audit."),
    "E2E-11-03": ("Invalid upload and failed extraction", "Reject an unsupported executable and a FAILED extraction without artifacts or sensitive UI/log details."),
    "E2E-11-04": ("Corrupt PDF upload", "Reject a corrupt PDF without partial artifacts and retain prior evidence."),
    "E2E-11-05": ("Evidence deletion", "Delete an uploaded document through the browser UI and verify DB and audit state."),
    "E2E-11-06": ("Evidence role permissions", "Verify admin, analyst, auditor, and no-access UI and backend permission boundaries."),
    "E2E-11-07": ("Evidence project isolation", "Verify Alpha evidence is not visible or accessible from a Beta-only account."),
    "E2E-11-08": ("Post-commit UI recovery", "Inject a refresh failure after commit and verify warning, persistence, and re-login visibility."),
}

DOM_TIMEOUT = 10000
NAV_TIMEOUT = 20000
ACTION_WAIT = 15000
SCENARIO_WALL = 240
RUN_TIMEOUT_SECONDS = SCENARIO_WALL + 120

def now_iso():
    return datetime.now(UTC).isoformat()

def redact(text):
    if text is None: return ""
    out = str(text)
    for v in REDACT:
        if v: out = out.replace(v, "***REDACTED***")
    return out

def safe_json(obj):
    try: return json.loads(json.dumps(obj, default=str, ensure_ascii=False))
    except Exception: return redact(str(obj))

def pdf_bytes(title="Evidence", text="Access control evidence A.5.15"):
    buf = io.BytesIO(); c = canvas.Canvas(buf)
    c.setTitle(title); c.drawString(72, 750, title); c.drawString(72, 720, text)
    c.showPage(); c.save(); return buf.getvalue()

def sensitive_hits(text):
    markers = ["Traceback","stored_path","password_hash","token_hash","sqlite3.","DATABASE_URL","auth_session_token"]
    return sorted({m for m in markers if m in (text or "") or m.lower() in (text or "").lower()})

def guarded(text):
    t = (text or "").lower()
    return any(x in t for x in ["sign in","administrator setup","no active administrator","session is no longer valid"])

@dataclass
class Env:
    group: str
    scenario: str | None
    out: Path
    runtime: Path
    db_path: Path
    upload_dir: Path
    shots: Path
    logs: Path
    port: int
    base: str
    run_id: str | None = None
    @property
    def results_json(self): return self.out / "results.json"
    @property
    def diag_json(self): return self.out / "diagnostics.json"
    @property
    def report_md(self): return self.out / "report.md"
    @property
    def summary_json(self): return self.out / "summary.json"

def make_env(
    group,
    port,
    scenario=None,
    run_id=None,
    fresh=True,
    allow_existing_metadata=False,
):
    base = STAB / "groups"
    if run_id:
        out = base / f"{group}__{run_id}" / ("scenarios/" + scenario if scenario else "")
        if scenario:
            out = base / f"{group}__{run_id}" / "scenarios" / scenario
    elif scenario:
        out = base / group / "scenarios" / scenario
    else:
        out = base / group
    runtime = out / "runtime"; db_path = runtime / "e2e.db"; upload_dir = runtime / "uploads"
    shots = out / "screenshots"; logs = out / "logs"
    metadata_path = out / "run_metadata.json"
    if out.exists():
        existing_files = [
            path for path in out.rglob("*")
            if path.is_file() or path.is_symlink()
        ]
        unexpected_files = [
            path for path in existing_files
            if not (allow_existing_metadata and path == metadata_path)
        ]
        if unexpected_files:
            action = "reuse" if not fresh else "overwrite"
            raise FileExistsError(
                f"Run output cannot be used for {action}: {unexpected_files[0].name}"
            )
        if metadata_path.exists() and not allow_existing_metadata:
            raise FileExistsError("Run metadata already exists.")
        if allow_existing_metadata:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if (
                metadata.get("status") != "RUNNING"
                or metadata.get("run_id") != run_id
                or metadata.get("scenario_id") != scenario
            ):
                raise FileExistsError("Existing run metadata does not match this run.")
    else:
        out.mkdir(parents=True)
    for d in (out, runtime, upload_dir, shots, logs): d.mkdir(parents=True, exist_ok=True)
    if db_path.exists() or Path(f"{db_path}-wal").exists() or Path(f"{db_path}-shm").exists():
        raise FileExistsError("Run database already exists; refusing to reuse its output.")
    if any(upload_dir.iterdir()):
        raise FileExistsError("Run upload directory is not empty; refusing to reuse it.")
    return Env(
        group,
        scenario,
        out,
        runtime,
        db_path,
        upload_dir,
        shots,
        logs,
        port,
        f"http://127.0.0.1:{port}",
        run_id,
    )

def wait_port(port, timeout=120):
    deadline = time.time()+timeout
    while time.time()<deadline:
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
            s.settimeout(1)
            if s.connect_ex(("127.0.0.1",port))==0: return True
        time.sleep(0.4)
    return False

def wait_port_closed(port, timeout=5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.25)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return True
        time.sleep(0.2)
    return False

class StreamlitProc:
    def __init__(self, env): self.env=env; self.proc=None; self.fh=None; self.log_path=env.logs/"streamlit.log"
    def start(self, timeout=120):
        self.fh=open(self.log_path,"w",encoding="utf-8",errors="replace")
        penv=os.environ.copy()
        penv["DATABASE_URL"]=f"sqlite:///{self.env.db_path.as_posix()}"
        penv["UPLOAD_DIR"]=str(self.env.upload_dir)
        penv["TASK11_RUN_ID"] = self.env.run_id or ""
        import_paths = [str(SRC)]
        if (self.env.runtime / "sitecustomize.py").is_file():
            import_paths.insert(0, str(self.env.runtime))
        penv["PYTHONPATH"] = os.pathsep.join(import_paths)
        cmd=[sys.executable,"-m","streamlit","run",str(ROOT/"ui"/"app.py"),
             "--server.headless=true",f"--server.port={self.env.port}","--server.address=127.0.0.1",
             "--browser.gatherUsageStats=false","--server.fileWatcherType=none"]
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name=="nt" else 0
        self.proc=subprocess.Popen(cmd,cwd=str(ROOT),env=penv,stdout=self.fh,stderr=subprocess.STDOUT,creationflags=creationflags)
        if not wait_port(self.env.port, timeout):
            raise RuntimeError(f"Streamlit not ready on {self.env.port} within {timeout}s")
    def stop(self):
        stopped = True
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate(); self.proc.wait(timeout=10)
            except Exception:
                try: self.proc.kill(); self.proc.wait(timeout=5)
                except Exception: stopped = False
            stopped = stopped and self.proc.poll() is not None
        self.proc=None
        if self.fh:
            try: self.fh.flush(); self.fh.close()
            except Exception: pass
            self.fh=None
        return stopped

def db_session(db_path):
    engine=create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SL=sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, SL()

@contextmanager
def read_db_session(db_path):
    with sqlite_snapshot_copy(Path(db_path)) as snapshot_path:
        engine, db = db_session(snapshot_path)
        try:
            yield engine, db
        finally:
            db.close()
            engine.dispose()

def diagnostic_snapshot(env, note=""):
    snap={"timestamp":now_iso(),"note":note}
    try:
        with read_db_session(env.db_path) as (_, db):
            users=db.query(LocalUser).all()
            snap["users"]=[{"username":u.username,"active":bool(u.is_active),"must_change":bool(u.must_change_password),"role":u.global_role,"id":u.id} for u in users]
            snap["projects"]=[{"id":p.id,"name":p.name} for p in db.query(Project).all()]
            snap["memberships"]=[{"user_id":m.user_id,"project_id":m.project_id,"status":m.status} for m in db.query(ProjectMembership).all()]
            snap["documents"]=[{"id":d.id,"project_id":d.project_id,"filename":d.filename,"status":d.extraction_status,"file_hash":d.file_hash,"file_size_bytes":d.file_size_bytes} for d in db.query(Document).all()]
            snap["sessions_active"]=db.query(AuthSession).filter(AuthSession.revoked_at.is_(None)).count()
            snap["sessions_revoked"]=db.query(AuthSession).filter(AuthSession.revoked_at.isnot(None)).count()
            snap["audit_control_mapped"]=db.query(AuditLog).filter(AuditLog.action==AuditAction.CONTROL_MAPPED.value).count()
            snap["audit_upload"]=db.query(AuditLog).filter(AuditLog.action==AuditAction.DOCUMENT_UPLOAD.value).count()
    except Exception as e:
        snap["db_error"]=f"SQLite diagnostic snapshot failed: {type(e).__name__}"
    return safe_json(snap)

def setup_base_data(env, include_seed_doc=False):
    engine,db=db_session(env.db_path); Base.metadata.create_all(bind=engine)
    try:
        seed_database_standards(db); db.commit()
        existing_admin = db.query(LocalUser).filter(LocalUser.username==CREDS["admin"]["u"]).first()
        if existing_admin is None:
            admin=BootstrapService(db).bootstrap_admin(CREDS["admin"]["u"], CREDS["admin"]["bootstrap"])
            token=AuthenticationService(db).authenticate(CREDS["admin"]["u"], CREDS["admin"]["bootstrap"])
            admin_ctx=AuthenticationService(db).validate_session(token)
            um=UserManagementService(db)
            um.change_own_password(admin_ctx, CREDS["admin"]["bootstrap"], CREDS["admin"]["p"], session_token=token)
            AuthenticationService(db).logout(token)
        else:
            admin = existing_admin
            # ensure password is known state
            try:
                admin.password_hash = PasswordHasher().hash_password(CREDS["admin"]["p"])
                admin.must_change_password = False
                admin.is_active = True
                db.commit(); db.refresh(admin)
            except Exception:
                db.rollback(); db.refresh(admin)
        pa = db.query(Project).filter(Project.name=="Project Alpha").first()
        pb = db.query(Project).filter(Project.name=="Project Beta").first()
        if not pa:
            pa=Project(name="Project Alpha", organization_name="OrgA", scope_description="Scope A"); db.add(pa)
        if not pb:
            pb=Project(name="Project Beta", organization_name="OrgB", scope_description="Scope B"); db.add(pb)
        db.commit(); db.refresh(pa); db.refresh(pb)
        # ensure admin memberships
        for pid in (pa.id, pb.id):
            if not db.query(ProjectMembership).filter(ProjectMembership.user_id==admin.id, ProjectMembership.project_id==pid).first():
                db.add(ProjectMembership(user_id=admin.id, project_id=pid, status=MembershipStatus.ACTIVE.value))
        db.commit()
        hasher=PasswordHasher(); users={}
        def mk(username,display,role,password,pids,must_change=False):
            u=db.query(LocalUser).filter(LocalUser.username==username).first()
            if not u:
                u=LocalUser(username=username,display_name=display,global_role=role.value,auth_method="LOCAL_PASSWORD",
                            is_active=True,must_change_password=must_change,failed_login_count=0,password_hash=hasher.hash_password(password))
                db.add(u); db.commit(); db.refresh(u)
            else:
                u.display_name=display; u.global_role=role.value; u.auth_method="LOCAL_PASSWORD"; u.is_active=True
                u.must_change_password=must_change; u.failed_login_count=0; u.password_hash=hasher.hash_password(password)
                db.commit(); db.refresh(u)
            # reset memberships to desired for this user
            for m in db.query(ProjectMembership).filter(ProjectMembership.user_id==u.id).all():
                db.delete(m)
            db.commit()
            for pid in pids:
                db.add(ProjectMembership(user_id=u.id, project_id=pid, status=MembershipStatus.ACTIVE.value))
            db.commit(); users[username]=u.id; return u
        mk(CREDS["analyst_a"]["u"],"Analyst A",UserRole.ANALYST,CREDS["analyst_a"]["p"],[pa.id])
        mk(CREDS["analyst_b"]["u"],"Analyst B",UserRole.ANALYST,CREDS["analyst_b"]["p"],[pb.id])
        mk(CREDS["auditor_a"]["u"],"Auditor A",UserRole.AUDITOR,CREDS["auditor_a"]["p"],[pa.id,pb.id])
        mk(CREDS["no_access"]["u"],"No Access",UserRole.ANALYST,CREDS["no_access"]["p"],[])
        mk(CREDS["must_change"]["u"],"Must Change",UserRole.ANALYST,CREDS["must_change"]["p"],[pa.id],must_change=True)
        if include_seed_doc:
            t=AuthenticationService(db).authenticate(CREDS["admin"]["u"],CREDS["admin"]["p"])
            c=AuthenticationService(db).validate_session(t)
            DocumentService.ingest_document(db,pa.id,"seed_evidence.pdf",pdf_bytes("Seed","Seed evidence"),user_context=c)
            AuthenticationService(db).logout(t)
        db.commit()
        return {"project_a":pa.id,"project_b":pb.id,"users":users}
    finally:
        db.close(); engine.dispose()

class Recorder:
    def __init__(self, env):
        self.env=env
        self.results=[]
        self.diags=[]
        self.console=[]
        self.screenshot_hashes={}

    def shot(
        self,
        page,
        name,
        *,
        expected_state=None,
        forbidden_state=(),
        target_text=None,
        target_selector=None,
        element_only=False,
        distinct_from=(),
        timeout=DOM_TIMEOUT,
    ):
        if name.startswith("E2E-11-") and not expected_state:
            raise ValueError(f"{name} requires an expected UI state.")
        if expected_state:
            states = (expected_state,) if isinstance(expected_state, str) else tuple(expected_state)
            forbidden = (
                (forbidden_state,)
                if isinstance(forbidden_state, str)
                else tuple(forbidden_state)
            )
            deadline = time.monotonic() + timeout / 1000
            stable_observations = 0
            while time.monotonic() < deadline:
                body = body_text(page).lower()
                if any(state.lower() in body for state in forbidden):
                    raise RuntimeError(
                        f"Unexpected UI state was present for screenshot {name}."
                    )
                if all(state.lower() in body for state in states):
                    stable_observations += 1
                    if stable_observations >= 2:
                        break
                else:
                    stable_observations = 0
                page.wait_for_timeout(200)
            else:
                raise TimeoutError(
                    f"Expected UI state was not reached for screenshot {name}."
                )

            status_widget = page.locator('[data-testid="stStatusWidget"]')
            if status_widget.count() and status_widget.is_visible():
                status_widget.wait_for(state="hidden", timeout=timeout)
            spinner = page.locator('[data-testid="stSpinner"]')
            if spinner.count() and spinner.is_visible():
                spinner.wait_for(state="hidden", timeout=timeout)

            if target_selector:
                target = page.locator(target_selector).last
                target.wait_for(state="visible", timeout=timeout)
                target.scroll_into_view_if_needed(timeout=timeout)
                target = page.locator(target_selector).last
                target.wait_for(state="visible", timeout=timeout)
            elif target_text:
                target = page.get_by_text(target_text, exact=False).first
                target.wait_for(state="visible", timeout=timeout)
                target.scroll_into_view_if_needed(timeout=timeout)
                target = page.get_by_text(target_text, exact=False).first
                target.wait_for(state="visible", timeout=timeout)
                box = target.bounding_box()
                viewport = page.viewport_size
                if not box or not viewport or not (
                    box["x"] < viewport["width"]
                    and box["x"] + box["width"] > 0
                    and box["y"] < viewport["height"]
                    and box["y"] + box["height"] > 0
                ):
                    raise RuntimeError(
                        f"Expected screenshot target is outside the viewport: {name}."
                    )

        p=self.env.shots/f"{name}.png"
        if p.exists():
            raise FileExistsError(f"Screenshot already exists: {p.name}")
        if element_only:
            if not expected_state or not target_selector:
                raise ValueError(
                    f"{name} requires expected_state and target_selector for element capture."
                )
            image = target.screenshot(timeout=15000)
        else:
            image = page.screenshot(
                full_page=expected_state is None,
                timeout=15000,
            )
        if not image:
            raise RuntimeError("Browser screenshot was not saved.")
        image_hash = hashlib.sha256(image).hexdigest()
        duplicate = next(
            (
                previous_name
                for previous_name in distinct_from
                if self.screenshot_hashes.get(previous_name) == image_hash
            ),
            None,
        )
        if duplicate:
            raise RuntimeError(
                f"Screenshots for distinct UI states are identical: {duplicate} and {name}."
            )
        p.write_bytes(image)
        if not p.is_file() or p.stat().st_size == 0:
            raise RuntimeError("Browser screenshot was not saved.")
        self.screenshot_hashes[name] = image_hash
        return p.relative_to(self.env.out).as_posix()
    def diag(self, **kw): self.diags.append(safe_json(kw))
    def record(self, sid, status, actual, evidence=None, reason=None, diagnostic=None):
        meta = SCENARIO_META.get(sid, (sid, sid))
        name,desc = meta
        self.results.append({"id":sid,"name":name,"status":status,"description":desc,
            "actual":redact(actual),"evidence":evidence or [],"reason":redact(reason) if reason else None,
            "timestamp":now_iso(),"diagnostic":safe_json(diagnostic) if diagnostic else None})
        print(f"[{status}] {sid} {name} :: {redact(reason or actual)[:180]}", flush=True)
    def flush(self):
        return self.save()
    def save(self):
        self.env.results_json.write_text(json.dumps(self.results, indent=2, ensure_ascii=False), encoding="utf-8")
        self.env.diag_json.write_text(json.dumps({"console_errors":self.console,"diagnostics":self.diags,
            "snapshot":diagnostic_snapshot(self.env,"final")}, indent=2, ensure_ascii=False), encoding="utf-8")
        counts={}
        for r in self.results: counts[r["status"]]=counts.get(r["status"],0)+1
        lines=[f"# Group {self.env.group} / scenario {self.env.scenario or 'ALL'}","","Timestamp: "+now_iso(),"",
               "## Results","| Scenario | Result | Evidence |","|---|---|---|"]
        for r in self.results:
            ev="<br>".join((r.get("evidence") or [])[:3]) or "-"; rs=f" — {r['reason']}" if r.get('reason') else ""
            lines.append(f"| {r['id']} {r['name']} | {r['status']} | {ev}{rs} |")
        lines+=["","## Counts"]+[f"- {k}: {v}" for k,v in counts.items()]
        lines+=["","## Browser console/page errors","```",json.dumps(self.console[:120], indent=2, ensure_ascii=False),"```"]
        self.env.report_md.write_text("\n".join(lines), encoding="utf-8")
        return counts

def body_text(page):
    try: return redact(page.locator("body").inner_text(timeout=6000))
    except Exception:
        try: return redact(page.content()[:15000])
        except Exception: return ""

def wait_for_any(page, predicates, timeout=ACTION_WAIT, step=350):
    deadline=time.time()+timeout/1000.0
    while time.time()<deadline:
        t=body_text(page)
        for name,fn in predicates:
            try:
                if fn(t): return name,t
            except Exception: pass
        page.wait_for_timeout(step)
    return None, body_text(page)

def do_login(page, env, username, password):
    page.goto(env.base, wait_until="domcontentloaded", timeout=NAV_TIMEOUT)
    page.get_by_label("Username").wait_for(state="visible", timeout=DOM_TIMEOUT)
    page.get_by_label("Username").fill(username)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()
    name,t=wait_for_any(page,[
        ("gate", lambda x: "password change required" in x.lower() or "must change your password" in x.lower()),
        ("dashboard", lambda x: ("project dashboard" in x.lower() or "signed in" in x.lower() or "active project" in x.lower()) and "password change required" not in x.lower()),
        ("no_access", lambda x: "no accessible projects" in x.lower()),
        ("auth_fail", lambda x: "authentication failed" in x.lower() or "check your credentials" in x.lower()),
    ], timeout=15000)
    return name, t

def do_logout(page):
    try:
        page.get_by_role("button", name="Log out").wait_for(state="visible", timeout=5000)
        page.get_by_role("button", name="Log out").click()
        page.get_by_text(re.compile(r"sign in", re.I)).first.wait_for(state="visible", timeout=10000)
        return True
    except Exception:
        return False

def select_project(page, name):
    try:
        page.get_by_label("Active project").wait_for(state="visible", timeout=10000)
        page.get_by_label("Active project").click(timeout=5000)
        page.get_by_role("option", name=re.compile(re.escape(name))).wait_for(state="visible", timeout=5000)
        page.get_by_role("option", name=re.compile(re.escape(name))).click(timeout=5000)
        page.get_by_text(re.compile(re.escape(name), re.I)).first.wait_for(state="visible", timeout=8000)
        return True
    except Exception:
        try:
            page.locator('[data-testid="stSelectbox"]').first.click(timeout=4000)
            page.get_by_role("option", name=re.compile(re.escape(name))).click(timeout=4000)
            page.get_by_text(re.compile(re.escape(name), re.I)).first.wait_for(state="visible", timeout=8000)
            return True
        except Exception:
            return False

def nav(page, label):
    for _ in range(2):
        try:
            page.get_by_text(label, exact=True).first.wait_for(state="visible", timeout=7000)
            page.get_by_text(label, exact=True).first.click(timeout=4000)
            return True
        except Exception: pass
    try:
        page.locator('[data-testid="stRadio"]').get_by_text(label, exact=True).click(timeout=4000)
        return True
    except Exception:
        return False

def upload_ui(page, path):
    try:
        file_input = page.locator('input[type="file"]').first
        file_input.wait_for(state="attached", timeout=10000)
        with page.expect_response(
            lambda response: "upload_file" in response.url.lower(),
            timeout=15000,
        ) as upload_response:
            file_input.set_input_files(str(path))
        if not upload_response.value.ok:
            return f"file_upload_http_{upload_response.value.status}"
    except Exception as ex:
        return f"file_selection_exception:{type(ex).__name__}"
    try:
        btn = page.get_by_role("button", name="Upload document")
        btn.wait_for(state="visible", timeout=8000)
        btn.click(timeout=15000)
    except Exception as ex:
        return body_text(page) or f"file_selection_or_click_exception:{type(ex).__name__}"
    _,t=wait_for_any(page,[
        ("ok", lambda x: any(s in x.lower() for s in ["uploaded","processed","status:"])),
        ("dup", lambda x: "already exists" in x.lower() or "duplicate" in x.lower()),
        ("err", lambda x: any(s in x.lower() for s in ["could not","failed","invalid","size","limit","allowed","unsupported","select a file","not allowed","error","rejected","too large"])),
    ], timeout=20000)
    return t

def open_details(page, filename):
    try:
        page.get_by_label("View details for").wait_for(state="visible", timeout=8000)
        page.get_by_label("View details for").click(timeout=5000)
        page.get_by_role("option", name=re.compile(re.escape(filename))).wait_for(state="visible", timeout=5000)
        page.get_by_role("option", name=re.compile(re.escape(filename))).click(timeout=5000)
        page.wait_for_timeout(600); return True
    except Exception:
        return False


def trusted_context_for_user(env, username, project_name=None):
    with read_db_session(env.db_path) as (_, db):
        u = db.query(LocalUser).filter(LocalUser.username==username).first()
        if not u:
            return None, {"error":"user not found"}
        memberships = db.query(ProjectMembership).filter(
            ProjectMembership.user_id==u.id,
            ProjectMembership.status==MembershipStatus.ACTIVE.value,
        ).all()
        pids = {m.project_id for m in memberships}
        proj = db.query(Project).filter(Project.name==project_name).first() if project_name else None
        ctx = UserContext(user_id=u.id, role=UserRole(u.global_role), project_ids=frozenset(pids))
        return ctx, {
            "user_id": u.id,
            "username": u.username,
            "active": bool(u.is_active),
            "must_change": bool(u.must_change_password),
            "role": u.global_role,
            "project_ids": sorted(list(pids)),
            "project_id": proj.id if proj else None,
            "has_project_access": (proj.id in pids) if proj else None,
        }

def service_list_docs(env, username, project_name):
    with read_db_session(env.db_path) as (_, db):
        u = db.query(LocalUser).filter(LocalUser.username==username).first()
        proj = db.query(Project).filter(Project.name==project_name).first()
        if not u or not proj:
            return {"error":"missing user/project", "project_id": proj.id if proj else None}
        memberships = db.query(ProjectMembership).filter(
            ProjectMembership.user_id==u.id,
            ProjectMembership.status==MembershipStatus.ACTIVE.value,
        ).all()
        pids = {m.project_id for m in memberships}
        ctx = UserContext(user_id=u.id, role=UserRole(u.global_role), project_ids=frozenset(pids))
        docs = []
        err = None
        try:
            docs = DocumentService.list_documents(db, proj.id, user_context=ctx)
        except Exception as ex:
            err = f"{type(ex).__name__}: {ex}"
        return {
            "project_id": proj.id,
            "project_ids": sorted(list(pids)),
            "doc_ids": [d.id for d in docs],
            "filenames": [d.filename for d in docs],
            "count": len(docs),
            "error": err,
        }

def db_doc_snapshot(env, filename, project_name):
    with read_db_session(env.db_path) as (_, db):
        pa = db.query(Project).filter(Project.name==project_name).first()
        docs = db.query(Document).filter(Document.project_id==pa.id, Document.filename==filename).all() if pa else []
        all_docs = db.query(Document).filter(Document.project_id==pa.id).all() if pa else []
        return {
            "project_id": pa.id if pa else None,
            "count": len(docs),
            "ids": [d.id for d in docs],
            "statuses": [d.extraction_status for d in docs],
            "all_count": len(all_docs),
            "all_filenames": [d.filename for d in all_docs],
        }

# ---------- scenario implementations ----------

def record_outcome(rec, sid, name, status, actual, evidence=None, reason=None, diag=None):
    rec.record(sid, status, actual, evidence or [], reason, diag)

def scenario_e2e03(env, page, rec):
    sid="E2E-03"; name="Mandatory password change"
    try:
        # ensure clean session
        try: page.context.clear_cookies()
        except Exception: pass
        name_state,t = do_login(page, env, "mustchg", "TempPass_12345!")
        s1 = rec.shot(page, "E2E-03_gate")
        gate_ok = (name_state=="gate") or ("password change required" in body_text(page).lower())
        rec.diag(step="gate", state=name_state, text=body_text(page)[:1200], shot=s1)
        # direct protected nav blocked while in gate
        blocked_ok = False; s2 = s1
        try:
            # try clicking nav items if present
            for label in ["Dashboard","Evidence","Settings"]:
                try:
                    page.get_by_text(label, exact=True).first.click(timeout=1500); page.wait_for_timeout(600)
                except Exception: pass
            t2 = body_text(page)
            blocked_ok = "password change required" in t2.lower() or guarded(t2)
            s2 = rec.shot(page, "E2E-03_direct_blocked")
        except Exception as e:
            t2 = f"nav_exc:{type(e).__name__}:{e}"
            s2 = rec.shot(page, "E2E-03_direct_exc")
        rec.diag(step="direct_block", text=(t2 or "")[:1200], shot=s2)
        # perform password change
        changed = False; after_ok = False; s3 = s2; err = None
        try:
            page.get_by_label("Current password").wait_for(state="visible", timeout=8000)
            page.get_by_label("Current password").fill("TempPass_12345!")
            page.get_by_label("New password", exact=True).fill("NewPass_12345!")
            page.get_by_label("Confirm new password").fill("NewPass_12345!")
            page.get_by_role("button", name="Update password").click()
            st,t3 = wait_for_any(page,[
                ("ok", lambda x: "password updated" in x.lower() or "project dashboard" in x.lower() or ("active project" in x.lower() and "password change required" not in x.lower())),
                ("fail", lambda x: "authentication failed" in x.lower() or "could not" in x.lower() or "error" in x.lower()),
            ], timeout=15000)
            s3 = rec.shot(page, "E2E-03_after_change")
            txt3 = body_text(page)
            # DB check
            eng,db = db_session(env.db_path)
            try:
                u = db.query(LocalUser).filter(LocalUser.username=="mustchg").first()
                db_flag = bool(u and not u.must_change_password)
            finally:
                db.close(); eng.dispose()
            after_ok = (st=="ok") or (db_flag and "password change required" not in txt3.lower() and not guarded(txt3))
            changed = db_flag or after_ok
            rec.diag(step="after_change", wait_state=st, text=txt3[:1200], db_flag_cleared=db_flag, shot=s3)
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
            s3 = rec.shot(page, "E2E-03_change_exc")
            rec.diag(step="change_exc", error=err, text=body_text(page)[:1200], shot=s3)
        ok = gate_ok and blocked_ok and changed and after_ok
        reason = None if ok else ("condition failed: " + ",".join([k for k,v in {"gate":gate_ok,"direct_block":blocked_ok,"changed":changed,"after_ok":after_ok}.items() if not v]) + (f" ({err})" if err else ""))
        record_outcome(rec, sid, name, "PASS" if ok else "FAIL",
                       f"gate={gate_ok} blocked={blocked_ok} changed={changed} after_ok={after_ok}",
                       [s1,s2,s3], reason)
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        record_outcome(rec, sid, name, "FAIL", "exception", [rec.shot(page, "E2E-03_exc")], f"{type(e).__name__}: {e}")

def scenario_e2e04(env, page, rec):
    sid="E2E-04"; name="Project Selector"
    try:
        try: page.context.clear_cookies()
        except Exception: pass
        st,t = do_login(page, env, "auditor_a", "AuditorA_12345!")
        s0 = rec.shot(page, "E2E-04_login")
        txt0 = body_text(page).lower()
        sa = select_project(page, "Project Alpha")
        nav(page, "Dashboard"); page.wait_for_timeout(800); tda = body_text(page); sda = rec.shot(page, "E2E-04_dash_alpha")
        nav(page, "Evidence"); page.wait_for_timeout(800); tea = body_text(page); sea = rec.shot(page, "E2E-04_ev_alpha")
        sb = select_project(page, "Project Beta")
        nav(page, "Dashboard"); page.wait_for_timeout(800); tdb = body_text(page); sdb = rec.shot(page, "E2E-04_dash_beta")
        nav(page, "Evidence"); page.wait_for_timeout(800); teb = body_text(page); seb = rec.shot(page, "E2E-04_ev_beta")
        ctx_a = "project alpha" in (tda+" "+tea).lower()
        ctx_b = "project beta" in (tdb+" "+teb).lower()
        # list/availability evidenced by ability to select each assigned project and context reflection
        has_a = sa or "project alpha" in txt0
        has_b = sb or "project beta" in txt0
        ok = st == "dashboard" and sa and sb and ctx_a and ctx_b
        rec.diag(step="e2e04", login=st, has_a_text="project alpha" in txt0, has_b_text="project beta" in txt0, sa=sa, sb=sb, ctx_a=ctx_a, ctx_b=ctx_b)
        record_outcome(rec, sid, name, "PASS" if ok else "FAIL",
                       f"login={st} has_a={has_a} has_b={has_b} sel_a={sa} sel_b={sb} ctx_a={ctx_a} ctx_b={ctx_b}",
                       [s0,sda,sea,sdb,seb], None if ok else "not confirmed")
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        record_outcome(rec, sid, name, "FAIL", "exception", [rec.shot(page, "E2E-04_exc")], f"{type(e).__name__}: {e}")

def scenario_e2e08(env, page, rec):
    sid="E2E-08"; name="Invalid File Validation"
    cases = [
        ("bad.exe", b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00"*64, "exe"),
        ("bad_script.txt", b"#!/bin/bash\necho bad\n", "txt/disallowed"),
        ("bad_macro.docm", b"PK\x03\x04macro", "docm"),
    ]
    ev=[]; details=[]; all_ok=True
    try:
        st,_ = do_login(page, env, "admin", "NewAdmin_123!")
        select_project(page, "Project Alpha"); nav(page, "Evidence")
        for fname, content, kind in cases:
            pth = env.runtime / fname
            pth.write_bytes(content)
            try:
                page.goto(env.base, wait_until="domcontentloaded", timeout=NAV_TIMEOUT); page.wait_for_timeout(1200)
                select_project(page, "Project Alpha"); nav(page, "Evidence"); page.wait_for_timeout(800)
            except Exception:
                try: select_project(page, "Project Alpha"); nav(page, "Evidence")
                except Exception: pass
            eng,db=db_session(env.db_path)
            try:
                pa=db.query(Project).filter(Project.name=="Project Alpha").first()
                pre_docs = db.query(Document).filter(Document.project_id==pa.id).count() if pa else 0
            finally:
                db.close(); eng.dispose()
            try:
                t = upload_ui(page, pth)
            except Exception as ex:
                t = f"upload_exception:{type(ex).__name__}"
            txt = body_text(page)
            s = rec.shot(page, f"E2E-08_{kind.replace('/','_')}")
            ev.append(s)
            combined = ((t or "") + "\n" + (txt or "")).lower()
            safe_msg = any(x in combined for x in ["not allowed","invalid","unsupported","could not","failed","select a file","allowed","extension","type","too large","limit","size","error","rejected","does not","mismatch","signature"])
            eng,db=db_session(env.db_path)
            try:
                pa=db.query(Project).filter(Project.name=="Project Alpha").first()
                post_docs = db.query(Document).filter(Document.project_id==pa.id).count() if pa else -1
                bad = db.query(Document).filter(Document.project_id==pa.id, Document.filename==fname).first() if pa else None
            finally:
                db.close(); eng.dispose()
            no_persist = (post_docs == pre_docs) and (bad is None)
            no_leak = not sensitive_hits(t or "") and not sensitive_hits(txt)
            success_indicated = ("uploaded" in combined or "processed" in combined) and "could not" not in combined and "failed" not in combined and "already exists" not in combined
            ok = no_persist and no_leak and (safe_msg or (not success_indicated)) and not success_indicated
            all_ok = all_ok and ok
            details.append({"case":fname,"kind":kind,"safe_msg":safe_msg,"no_persist":no_persist,"pre":pre_docs,"post":post_docs,"no_leak":no_leak,"text_hint":combined[:180]})
            rec.diag(step="E2E-08", case=fname, safe_msg=safe_msg, no_persist=no_persist, pre=pre_docs, post=post_docs, no_leak=no_leak)
        record_outcome(rec, sid, name, "PASS" if all_ok else "FAIL", json.dumps(details, ensure_ascii=False), ev, None if all_ok else "one or more cases failed")
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        record_outcome(rec, sid, name, "FAIL", "exception", ev+[rec.shot(page, "E2E-08_exc")], f"{type(e).__name__}: {e}")
    try: do_logout(page)
    except Exception: pass

# MAP-01: check UI capability in document details; attempt supported mapping if available
def scenario_map01(env, page, rec):
    sid="MAP-01"; name="Mapping / Review"
    ev=[]
    try:
        st,_ = do_login(page, env, "admin", "NewAdmin_123!")
        select_project(page, "Project Alpha"); nav(page, "Evidence")
        page.wait_for_timeout(1200)
        # ensure a document exists and open details
        target = "valid_evidence.pdf"
        eng,db=db_session(env.db_path)
        try:
            pa=db.query(Project).filter(Project.name=="Project Alpha").first()
            doc=db.query(Document).filter(Document.project_id==pa.id).first() if pa else None
            if doc: target = doc.filename
        finally:
            db.close(); eng.dispose()
        if not evidence_listed(page, target, timeout=6000):
            # upload one
            pth = env.runtime/"map_evidence.pdf"; pth.write_bytes(pdf_bytes("Map","Evidence for mapping"))
            upload_ui(page, pth); page.wait_for_timeout(2000); target="map_evidence.pdf"
        opened = open_details(page, target) or evidence_listed(page, target)
        txt = body_text(page).lower(); ev.append(rec.shot(page, "MAP-01_evidence"))
        has_mapping_ui = any(x in txt for x in ["map to iso control","add mapping","mapping reason","linked iso controls","control mapping"])
        if not has_mapping_ui:
            # try opening details explicitly again
            try:
                page.get_by_label("View details for").click(timeout=4000)
                page.wait_for_timeout(600)
            except Exception: pass
            txt = body_text(page).lower(); ev.append(rec.shot(page, "MAP-01_details"))
            has_mapping_ui = any(x in txt for x in ["map to iso control","add mapping","mapping reason","linked iso controls","control mapping"])
        if not has_mapping_ui:
            record_outcome(rec, sid, name, "NOT APPLICABLE", "No mapping/review UI controls visible in tested state", ev, "Mapping UI not available in tested state")
        else:
            # attempt to add mapping if controls available
            mapped=False; audit_ok=False; reason="manual/extended flow required"
            try:
                page.get_by_label(re.compile("Mapping reason", re.I)).fill("E2E mapping reason", timeout=6000)
                page.get_by_role("button", name="Add mapping").click(timeout=6000)
                page.wait_for_timeout(3500)
                txt2 = body_text(page).lower(); ev.append(rec.shot(page, "MAP-01_after_map"))
                mapped = "mapping recorded" in txt2 or "linked iso controls" in txt2
                eng,db=db_session(env.db_path)
                try:
                    pa=db.query(Project).filter(Project.name=="Project Alpha").first()
                    if pa:
                        audit_ok = db.query(AuditLog).filter(AuditLog.project_id==pa.id, AuditLog.action==AuditAction.CONTROL_MAPPED.value).count()>=1
                finally:
                    db.close(); eng.dispose()
                if mapped and audit_ok:
                    record_outcome(rec, sid, name, "PASS", f"mapped={mapped} audit={audit_ok}", ev, None)
                    return
                reason = f"mapped={mapped} audit={audit_ok}"
            except Exception as ex:
                reason = f"map_attempt_failed:{type(ex).__name__}"
                rec.diag(step="map_attempt", error=str(ex))
            record_outcome(rec, sid, name, "NOT VERIFIED", "Mapping UI present but supported mapping flow not fully verified", ev, reason)
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        record_outcome(rec, sid, name, "FAIL", "exception", ev+[rec.shot(page, "MAP-01_exc")], f"{type(e).__name__}: {e}")
    try: do_logout(page)
    except Exception: pass

# Stubs for other scenarios to keep harness runnable per-group; full implementations can be extended.
def scenario_e2e01(env, page, rec):
    sid="E2E-01"; name="Unauthorized access"
    ev=[]
    try:
        try: page.context.clear_cookies()
        except Exception: pass
        page.goto(env.base, wait_until="domcontentloaded", timeout=NAV_TIMEOUT); page.wait_for_timeout(2500)
        t_home = body_text(page); ev.append(rec.shot(page,"E2E-01_home"))
        g = guarded(t_home)
        for pp,label in [("/Document_Upload","document_upload"),("/Settings","settings"),("/Gap_Analysis","gap_analysis")]:
            page.goto(env.base+pp, wait_until="domcontentloaded", timeout=NAV_TIMEOUT); page.wait_for_timeout(2500)
            tt=body_text(page); ev.append(rec.shot(page,f"E2E-01_direct_{label}"))
            low = tt.lower().replace("evidence (placeholder)","")
            g = g and guarded(tt) and "evidence documents" not in low
        sens = sensitive_hits(t_home)
        ok = g and not sens
        record_outcome(rec, sid, name, "PASS" if ok else "FAIL",
                       f"guarded={g} sensitive={sens}", ev, None if ok else f"guard={g} sens={sens}")
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        record_outcome(rec, sid, name, "FAIL", "exception", ev+[rec.shot(page,"E2E-01_exc")], f"{type(e).__name__}: {e}")

def scenario_e2e02(env, page, rec):
    sid="E2E-02"; name="Login"
    ev=[]
    try:
        try: page.context.clear_cookies()
        except Exception: pass
        st,t = do_login(page, env, "analyst_a", "AnalystA_12345!")
        ev.append(rec.shot(page,"E2E-02_login"))
        txt = body_text(page).lower()
        ok = st=="dashboard" and ("project dashboard" in txt or "signed in" in txt or "active project" in txt) and "password change required" not in txt
        sens = sensitive_hits(body_text(page))
        record_outcome(rec, sid, name, "PASS" if ok and not sens else "FAIL", f"login={st} ok={ok} sens={sens}", ev, None if ok and not sens else "login not confirmed")
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        record_outcome(rec, sid, name, "FAIL", "exception", ev+[rec.shot(page,"E2E-02_exc")], f"{type(e).__name__}: {e}")
    try: do_logout(page)
    except Exception: pass

def evidence_listed(page, filename, timeout=15000):
    deadline=time.time()+timeout/1000
    needle = filename.lower()
    probed = False
    while time.time()<deadline:
        try:
            txt = body_text(page).lower()
            if needle in txt:
                return True
        except Exception:
            pass
        # probe details selector once after some wait (avoid repeated rerun-triggering clicks)
        if not probed and time.time() + 2 < deadline:
            probed = True
            try:
                sel = page.get_by_label("View details for")
                if sel.count() > 0:
                    sel.first.click(timeout=2000)
                    page.wait_for_timeout(500)
                    found = False
                    try:
                        found = page.get_by_role("option", name=re.compile(re.escape(filename), re.I)).count() > 0
                    except Exception:
                        found = False
                    if not found:
                        try:
                            lb = page.locator('[role="listbox"]')
                            if lb.count()>0:
                                found = needle in lb.first.inner_text(timeout=1500).lower()
                        except Exception:
                            pass
                    try: page.keyboard.press("Escape")
                    except Exception: pass
                    page.wait_for_timeout(300)
                    if found:
                        return True
            except Exception:
                try: page.keyboard.press("Escape")
                except Exception: pass
        page.wait_for_timeout(600)
    # final text check
    try:
        return needle in body_text(page).lower()
    except Exception:
        return False

def scenario_e2e05(env, page, rec):
    sid="E2E-05"; name="Evidence Upload"
    ev=[]
    try:
        valid = env.runtime/"valid_evidence.pdf"; valid.write_bytes(pdf_bytes("Valid Evidence","Policy evidence A.5.15"))
        st,_ = do_login(page, env, "admin", "NewAdmin_123!")
        select_project(page, "Project Alpha"); nav(page, "Evidence")
        t = upload_ui(page, valid)
        # allow rerun/list refresh
        try:
            page.wait_for_timeout(2500)
            select_project(page, "Project Alpha"); nav(page, "Evidence"); page.wait_for_timeout(1500)
        except Exception: pass
        ev.append(rec.shot(page,"E2E-05_upload"))
        txt = body_text(page)
        msg_ok = any(x in txt.lower() for x in ["uploaded","processed","status"])
        listed = evidence_listed(page, "valid_evidence.pdf")
        eng,db=db_session(env.db_path); db_ok=False
        try:
            pa=db.query(Project).filter(Project.name=="Project Alpha").first()
            doc=db.query(Document).filter(Document.project_id==pa.id, Document.filename=="valid_evidence.pdf").first() if pa else None
            db_ok = bool(doc and pa and str(doc.project_id)==str(pa.id))
        finally:
            db.close(); eng.dispose()
        sens = sensitive_hits(txt)
        ok = msg_ok and listed and db_ok and not sens
        record_outcome(rec, sid, name, "PASS" if ok else "FAIL", f"msg={msg_ok} listed={listed} db={db_ok} sens={sens}", ev, None if ok else "verification failed")
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        record_outcome(rec, sid, name, "FAIL", "exception", ev+[rec.shot(page,"E2E-05_exc")], f"{type(e).__name__}: {e}")
    try: do_logout(page)
    except Exception: pass

def _save_e2e06_diag(rec, data):
    try:
        p = rec.env.out / "e2e06_diagnostics.json"
        existing = []
        if p.exists():
            try: existing = json.loads(p.read_text(encoding="utf-8"))
            except Exception: existing = []
        existing.append(safe_json(data))
        p.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass

def scenario_e2e06(env, page, rec):
    sid="E2E-06"; name="Evidence persistence"
    ev=[]
    try:
        st_login,_ = do_login(page, env, "admin", "NewAdmin_123!")
        select_project(page, "Project Alpha"); nav(page, "Evidence")
        try: page.get_by_text("Evidence documents").wait_for(state="visible", timeout=15000)
        except Exception: pass
        page.wait_for_timeout(1500)
        txt_before = body_text(page)
        listed_before = evidence_listed(page, "valid_evidence.pdf", timeout=12000)
        db_before = db_doc_snapshot(env, "valid_evidence.pdf", "Project Alpha")
        svc_before = service_list_docs(env, "admin", "Project Alpha")
        _, auth_ctx = trusted_context_for_user(env, "admin", "Project Alpha")
        before = {
            "phase": "before_reload",
            "login_state": st_login,
            "listed": listed_before,
            "ui_has_no_docs_msg": "no evidence documents have been uploaded for this project" in txt_before.lower(),
            "active_project_text": "project alpha" in txt_before.lower(),
            "db": db_before,
            "service": svc_before,
            "auth_context": auth_ctx,
            "ui_hint": txt_before[:800],
        }
        rec.diag(**before); _save_e2e06_diag(rec, before)

        page.reload(wait_until="domcontentloaded", timeout=NAV_TIMEOUT)
        wait_for_any(page, [
            ("ready", lambda x: "sign in" in x.lower() or "project dashboard" in x.lower() or "active project" in x.lower() or "evidence" in x.lower() or "password change required" in x.lower()),
        ], timeout=20000)
        page.wait_for_timeout(2500)

        for attempt in range(4):
            txt_now = body_text(page)
            low = txt_now.lower()
            # if session lost or unexpected gate, record but continue checks
            try: select_project(page, "Project Alpha")
            except Exception: pass
            nav(page, "Evidence")
            try:
                page.get_by_text("Evidence documents", exact=False).first.wait_for(state="visible", timeout=10000)
                break
            except Exception:
                page.wait_for_timeout(1200)
        page.wait_for_timeout(2000)
        txt_after = body_text(page)
        ev.append(rec.shot(page,"E2E-06_reload"))
        listed = evidence_listed(page, "valid_evidence.pdf", timeout=15000)
        db_after = db_doc_snapshot(env, "valid_evidence.pdf", "Project Alpha")
        svc_after = service_list_docs(env, "admin", "Project Alpha")
        _, auth_ctx_after = trusted_context_for_user(env, "admin", "Project Alpha")
        after = {
            "phase": "after_reload",
            "listed": listed,
            "ui_has_no_docs_msg": "no evidence documents have been uploaded for this project" in txt_after.lower(),
            "active_project_text": "project alpha" in txt_after.lower(),
            "session_guarded": guarded(txt_after) and "project dashboard" not in txt_after.lower(),
            "db": db_after,
            "service": svc_after,
            "auth_context": auth_ctx_after,
            "ui_hint": txt_after[:900],
        }
        rec.diag(**after); _save_e2e06_diag(rec, after)

        cnt = db_after.get("count", 0)
        svc_has = "valid_evidence.pdf" in (svc_after.get("filenames") or [])
        ok = listed and cnt==1 and svc_has
        reason = None
        if not ok:
            if cnt != 1:
                reason = "DB missing/changed after reload"
            elif not svc_has:
                reason = f"Service list does not return document (project_ids={svc_after.get('project_ids')} err={svc_after.get('error')})"
            elif not listed:
                reason = f"UI does not show document after reload (listed_before={listed_before} ui_no_docs_msg={after['ui_has_no_docs_msg']} active_project_alpha={after['active_project_text']})"
            else:
                reason = "Persistence/visibility mismatch"
        record_outcome(rec, sid, name, "PASS" if ok else "FAIL",
                       f"listed_before={listed_before} listed={listed} db_count={cnt} svc_has={svc_has} ui_no_docs_msg={after['ui_has_no_docs_msg']} active_project_alpha={after['active_project_text']}",
                       ev, reason, {"before": before, "after": after})
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        _save_e2e06_diag(rec, {"phase":"exception", "error": traceback.format_exc()})
        record_outcome(rec, sid, name, "FAIL", "exception", ev+[rec.shot(page,"E2E-06_exc")], f"{type(e).__name__}: {e}")
    try: do_logout(page)
    except Exception: pass

def scenario_e2e09(env, page, rec):
    sid="E2E-09"; name="Duplicate Evidence"
    ev=[]
    try:
        dup = env.runtime/"dup_same.pdf"; dup.write_bytes(pdf_bytes("Duplicate Evidence","Same hash dedup"))
        st,_ = do_login(page, env, "admin", "NewAdmin_123!")
        select_project(page, "Project Alpha"); nav(page, "Evidence")
        upload_ui(page, dup); t1=body_text(page); ev.append(rec.shot(page,"E2E-09_first"))
        upload_ui(page, dup); t2=body_text(page); ev.append(rec.shot(page,"E2E-09_second"))
        safe_msg = ("already exists" in t2.lower() or "duplicate" in t2.lower() or "could not be uploaded" in t2.lower())
        h = hashlib.sha256(dup.read_bytes()).hexdigest()
        eng,db=db_session(env.db_path)
        try:
            pa=db.query(Project).filter(Project.name=="Project Alpha").first()
            cnt=db.query(Document).filter(Document.project_id==pa.id, Document.file_hash==h).count() if pa else -1
        finally:
            db.close(); eng.dispose()
        sens = sensitive_hits(t1+t2)
        ok = safe_msg and cnt==1 and not sens
        record_outcome(rec, sid, name, "PASS" if ok else "FAIL", f"safe_msg={safe_msg} db_same_hash={cnt} sens={sens}", ev, None if ok else "dedup not confirmed")
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        record_outcome(rec, sid, name, "FAIL", "exception", ev+[rec.shot(page,"E2E-09_exc")], f"{type(e).__name__}: {e}")
    try: do_logout(page)
    except Exception: pass

def scenario_e2e10(env, page, rec):
    sid="E2E-10"; name="Logout"
    ev=[]
    try:
        st,_ = do_login(page, env, "admin", "NewAdmin_123!")
        do_logout(page)
        t=body_text(page); ev.append(rec.shot(page,"E2E-10_after_logout"))
        logged_out = guarded(t) and "project dashboard" not in t.lower().split("sign in")[0]
        page.goto(env.base+"/Document_Upload", wait_until="domcontentloaded", timeout=NAV_TIMEOUT); page.wait_for_timeout(2500)
        t2=body_text(page); ev.append(rec.shot(page,"E2E-10_direct"))
        low2 = t2.lower().replace("evidence (placeholder)","")
        direct = guarded(t2) and "evidence documents" not in low2
        page.reload(wait_until="domcontentloaded", timeout=NAV_TIMEOUT); page.wait_for_timeout(2500)
        t3=body_text(page); ev.append(rec.shot(page,"E2E-10_refresh"))
        refr = guarded(t3)
        ok = logged_out and direct and refr
        record_outcome(rec, sid, name, "PASS" if ok else "FAIL", f"logout={logged_out} direct={direct} refresh={refr}", ev, None if ok else "post-logout access issue")
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        record_outcome(rec, sid, name, "FAIL", "exception", ev+[rec.shot(page,"E2E-10_exc")], f"{type(e).__name__}: {e}")

def scenario_e2e11(env, page, rec):
    sid="E2E-11"; name="Session revocation"
    ev=[]
    try:
        st,_ = do_login(page, env, "analyst_a", "AnalystA_12345!")
        ev.append(rec.shot(page,"E2E-11_logged_in"))
        eng,db=db_session(env.db_path); revoked=0
        try:
            u=db.query(LocalUser).filter(LocalUser.username=="analyst_a").first()
            if u:
                for sess in db.query(AuthSession).filter(AuthSession.user_id==u.id, AuthSession.revoked_at.is_(None)).all():
                    sess.revoked_at=datetime.now(UTC); revoked+=1
                db.commit()
        finally:
            db.close(); eng.dispose()
        page.reload(wait_until="domcontentloaded", timeout=NAV_TIMEOUT); page.wait_for_timeout(3500)
        t=body_text(page); ev.append(rec.shot(page,"E2E-11_after_revoke"))
        denied = guarded(t) and "project dashboard" not in t.lower().split("sign in")[0]
        ok = revoked>=1 and denied
        record_outcome(rec, sid, name, "PASS" if ok else "FAIL", f"revoked={revoked} denied={denied}", ev, None if ok else "not confirmed")
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        record_outcome(rec, sid, name, "FAIL", "exception", ev+[rec.shot(page,"E2E-11_exc")], f"{type(e).__name__}: {e}")
    try: do_logout(page)
    except Exception: pass

def scenario_e2e07(env, page, rec):
    sid="E2E-07"; name="Project Isolation"
    ev=[]
    try:
        # seed evidence in Project A as admin
        valid = env.runtime/"alpha_iso.pdf"; valid.write_bytes(pdf_bytes("Alpha ISO","Project A evidence"))
        st,_ = do_login(page, env, "admin", "NewAdmin_123!")
        select_project(page, "Project Alpha"); nav(page, "Evidence")
        upload_ui(page, valid); ev.append(rec.shot(page,"E2E-07_seed_a"))
        do_logout(page)
        eng,db=db_session(env.db_path)
        try:
            pa=db.query(Project).filter(Project.name=="Project Alpha").first()
            pb=db.query(Project).filter(Project.name=="Project Beta").first()
            doc_a=db.query(Document).filter(Document.project_id==pa.id, Document.filename=="alpha_iso.pdf").first() if pa else None
            user_b=db.query(LocalUser).filter(LocalUser.username=="analyst_b").first()
            doc_a_id=doc_a.id if doc_a else None; pb_id=pb.id if pb else None; user_b_id=user_b.id if user_b else None
        finally:
            db.close(); eng.dispose()
        st,_ = do_login(page, env, "analyst_b", "AnalystB_12345!")
        select_project(page, "Project Beta"); nav(page, "Evidence")
        t=body_text(page); ev.append(rec.shot(page,"E2E-07_project_beta"))
        ui_hidden = "alpha_iso.pdf" not in t.lower()
        do_logout(page)
        backend_denied=False
        eng,db=db_session(env.db_path)
        try:
            if doc_a_id and user_b_id and pb_id:
                ctx=UserContext(user_id=user_b_id, role=UserRole.ANALYST, project_ids=frozenset({pb_id}))
                try:
                    got=DocumentService.get_document(db, doc_a_id, user_context=ctx)
                    backend_denied=(got is None)
                except Exception:
                    backend_denied=True
            else:
                backend_denied=False
        finally:
            db.close(); eng.dispose()
        ok = ui_hidden and backend_denied
        record_outcome(rec, sid, name, "PASS" if ok else "FAIL",
                       f"ui_hidden_in_B={ui_hidden} backend_denied_cross_project={backend_denied}",
                       ev, None if ok else "isolation failed")
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        record_outcome(rec, sid, name, "FAIL", "exception", ev+[rec.shot(page,"E2E-07_exc")], f"{type(e).__name__}: {e}")
    try: do_logout(page)
    except Exception: pass

def scenario_e2e12(env, page, rec):
    sid="E2E-12"; name="RBAC"
    ev=[]; details=[]
    try:
        # Analyst: view/upload ok, no mapping UI/action
        st,_ = do_login(page, env, "analyst_a", "AnalystA_12345!")
        select_project(page, "Project Alpha"); nav(page, "Evidence")
        t = body_text(page); ev.append(rec.shot(page,"E2E-12_analyst"))
        analyst_view = "evidence" in t.lower() or "documents" in t.lower()
        a_pdf=env.runtime/"analyst_rbac.pdf"; a_pdf.write_bytes(pdf_bytes("Analyst RBAC","rbac"))
        upload_ui(page,a_pdf); t_up=body_text(page); ev.append(rec.shot(page,"E2E-12_analyst_upload"))
        analyst_upload = ("analyst_rbac.pdf" in t_up.lower() or "uploaded" in t_up.lower() or "status" in t_up.lower())
        open_details(page,"analyst_rbac.pdf") or open_details(page,"alpha_iso.pdf") or open_details(page,"valid_evidence.pdf")
        t_det=body_text(page); ev.append(rec.shot(page,"E2E-12_analyst_detail"))
        no_map_ui = ("add mapping" not in t_det.lower() and "mapping reason" not in t_det.lower()) or "review permissions" in t_det.lower() or "read-only" in t_det.lower()
        do_logout(page)
        details.append(f"analyst_view={analyst_view} upload={analyst_upload} no_map_ui={no_map_ui}")

        # no-access user
        st,_ = do_login(page, env, "no_access", "NoAccess_12345!")
        t_na=body_text(page); ev.append(rec.shot(page,"E2E-12_no_access"))
        blocked = ("no accessible projects" in t_na.lower() or "select an accessible project" in t_na.lower() or guarded(t_na))
        page.goto(env.base+"/Document_Upload", wait_until="domcontentloaded", timeout=NAV_TIMEOUT); page.wait_for_timeout(2500)
        t_na2=body_text(page); ev.append(rec.shot(page,"E2E-12_no_access_direct"))
        no_alpha = "alpha_iso.pdf" not in t_na2.lower() and "valid_evidence.pdf" not in t_na2.lower()
        try: do_logout(page)
        except Exception: pass
        details.append(f"no_access_blocked={blocked} no_alpha={no_alpha}")

        # backend auth: analyst cannot map
        backend_denied=True
        eng,db=db_session(env.db_path)
        try:
            pa=db.query(Project).filter(Project.name=="Project Alpha").first()
            u=db.query(LocalUser).filter(LocalUser.username=="analyst_a").first()
            doc=db.query(Document).filter(Document.project_id==pa.id).first() if pa else None
            from iso_assistant.db.repository import ControlRepository
            from iso_assistant.services.control_mapping import ControlMappingService
            ctrls=ControlRepository.get_all_controls(db)
            if pa and u and doc and ctrls:
                ctx=UserContext(user_id=u.id, role=UserRole.ANALYST, project_ids=frozenset({pa.id}))
                try:
                    ControlMappingService.map_evidence_to_control(db, pa.id, ctrls[0].id, doc.id, "should be denied", user_context=ctx)
                    backend_denied=False
                except Exception:
                    backend_denied=True
        finally:
            db.close(); eng.dispose()
        details.append(f"backend_analyst_map_denied={backend_denied}")

        ok = analyst_view and analyst_upload and no_map_ui and blocked and no_alpha and backend_denied
        record_outcome(rec, sid, name, "PASS" if ok else "FAIL", "; ".join(details), ev, None if ok else "RBAC conditions not fully met")
    except Exception as e:
        rec.diag(step="exception", error=traceback.format_exc())
        record_outcome(rec, sid, name, "FAIL", "exception", ev+[rec.shot(page,"E2E-12_exc")], f"{type(e).__name__}: {e}")
    try: do_logout(page)
    except Exception: pass

def _task11_fixture(env, filename):
    source = STAB / "fixtures" / "e2e08_valid.pdf"
    if not source.is_file():
        raise FileNotFoundError("The existing valid PDF fixture is unavailable.")
    target = env.runtime / filename
    target.write_bytes(source.read_bytes())
    return target

def _task11_state(env):
    with read_db_session(env.db_path) as (_, db):
        projects = {p.name: p.id for p in db.query(Project).all()}
        users = {u.username: u.id for u in db.query(LocalUser).all()}
        documents = []
        for doc in db.query(Document).order_by(Document.filename, Document.project_id).all():
            path = Path(doc.stored_path)
            resolved_upload_dir = env.upload_dir.resolve()
            try:
                path_is_safe = path.resolve().is_relative_to(resolved_upload_dir)
            except OSError:
                path_is_safe = False
            file_exists = path.is_file()
            physical_bytes = path.read_bytes() if file_exists else None
            physical_hash = (
                hashlib.sha256(physical_bytes).hexdigest()
                if physical_bytes is not None
                else None
            )
            documents.append({
                "id": doc.id,
                "project_id": doc.project_id,
                "filename": doc.filename,
                "file_hash": doc.file_hash,
                "file_size_bytes": doc.file_size_bytes,
                "extraction_status": doc.extraction_status,
                "stored_name": path.name,
                "file_exists": file_exists,
                "path_is_safe": path_is_safe,
                "physical_sha256": physical_hash,
                "physical_size_bytes": len(physical_bytes) if physical_bytes is not None else None,
                "physical_hash_matches": file_exists and physical_hash == doc.file_hash,
            })
        audit_all = [
            {
                "id": row.id,
                "action": row.action,
                "entity_type": row.entity_type,
                "project_id": row.project_id,
                "entity_id": row.entity_id,
                "performed_by": row.performed_by,
                "timestamp": row.timestamp.isoformat() if row.timestamp else None,
            }
            for row in db.query(AuditLog)
            .order_by(AuditLog.id)
            .all()
        ]
        audit_rows = [
            row for row in audit_all
            if row["action"] in {
                AuditAction.DOCUMENT_UPLOAD.value,
                AuditAction.DOCUMENT_DELETE.value,
            }
        ]

    physical_files = []
    for path in sorted(env.upload_dir.rglob("*")):
        if path.is_file() and not path.is_symlink():
            physical_files.append({
                "name": path.relative_to(env.upload_dir).as_posix(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            })
    return {
        "projects": projects,
        "users": users,
        "documents": documents,
        "audit": audit_rows,
        "audit_all": audit_all,
        "physical_files": physical_files,
    }

def _task11_safe_ui(text, env, marker=None):
    lower = (text or "").lower()
    leaks = sensitive_hits(text)
    for path in (ROOT, env.runtime, env.db_path, env.upload_dir):
        if str(path).lower() in lower or path.as_posix().lower() in lower:
            leaks.append("absolute_path")
    if marker and marker.lower() in lower:
        leaks.append("injected_error_marker")
    return not leaks, sorted(set(leaks))

def _task11_alert_texts(page):
    alerts = page.locator('[data-testid="stAlert"]')
    return [
        " ".join(alerts.nth(index).inner_text(timeout=3000).split())
        for index in range(alerts.count())
        if alerts.nth(index).is_visible()
    ]

def _task11_new_texts(before, after):
    remaining = list(before)
    added = []
    for text in after:
        if text in remaining:
            remaining.remove(text)
        else:
            added.append(text)
    return added

def _task11_wait_for_fresh_alert(page, before, expected_text, timeout=12000):
    deadline = time.monotonic() + timeout / 1000
    latest = []
    while time.monotonic() < deadline:
        latest = _task11_alert_texts(page)
        added = _task11_new_texts(before, latest)
        if expected_text in added:
            return expected_text, added
        page.wait_for_timeout(200)
    return None, _task11_new_texts(before, latest)

def _task11_witness_path(env, filename):
    if Path(filename).name != filename:
        raise ValueError("Witness filename must be a basename.")
    return env.runtime / "witnesses" / f"{filename}.json"

def _task11_read_witness(env, filename):
    path = _task11_witness_path(env, filename)
    if not env.run_id or not path.is_file():
        return None
    witness = json.loads(path.read_text(encoding="utf-8"))
    if witness.get("run_id") != env.run_id or witness.get("filename") != filename:
        return None
    return witness

def _task11_log_text(env):
    path = env.logs / "streamlit.log"
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8", errors="replace")

def _task11_internal_failure_details_check(fault_log, browser_error_text, marker, ui_safe):
    if fault_log is None:
        return "NOT VERIFIED"
    return (
        ui_safe
        and marker not in fault_log
        and marker.lower() not in browser_error_text.lower()
        and "Traceback" not in fault_log
    )

def _task11_filename_visible_in_evidence_list(page, filename):
    data_frames = page.locator('[data-testid="stDataFrame"]')
    for index in range(data_frames.count()):
        data_frame = data_frames.nth(index)
        if not data_frame.is_visible():
            continue
        if filename.lower() in data_frame.inner_text(timeout=3000).lower():
            return True
        matches = data_frame.get_by_text(filename, exact=True)
        if any(matches.nth(match_index).is_visible() for match_index in range(matches.count())):
            return True
    return False

def _task11_details_option_texts(page):
    selector = page.get_by_label("View details for")
    selector.wait_for(state="visible", timeout=8000)
    selector.click(timeout=5000)
    options = page.get_by_role("option")
    options.first.wait_for(state="visible", timeout=5000)
    texts = [
        options.nth(index).inner_text(timeout=2000)
        for index in range(options.count())
    ]
    page.keyboard.press("Escape")
    return texts

def _task11_details_filename_visible(page, filename):
    locator = page.get_by_text(f"Filename: {filename}", exact=False)
    return any(locator.nth(index).is_visible() for index in range(locator.count()))

def _task11_upload_controls_visible(page):
    try:
        page.get_by_text("Select document", exact=True).wait_for(
            state="visible", timeout=10000
        )
        page.get_by_role("button", name="Upload document").wait_for(
            state="visible", timeout=10000
        )
        return True
    except Exception:
        return False

def _task11_show_evidence_list(page):
    heading = page.get_by_text("Evidence documents", exact=True)
    heading.wait_for(state="visible", timeout=15000)
    heading.scroll_into_view_if_needed(timeout=5000)
    state, _ = wait_for_any(
        page,
        [
            ("list", lambda value: re.search(r"Showing \d+ of \d+ document", value, re.I) is not None),
            (
                "empty",
                lambda value: "No evidence documents have been uploaded for this project."
                in value,
            ),
        ],
        timeout=10000,
    )
    if state == "empty":
        empty_state = page.get_by_text(
            "No evidence documents have been uploaded for this project.",
            exact=True,
        )
        empty_state.wait_for(state="visible", timeout=5000)
        empty_state.scroll_into_view_if_needed(timeout=5000)
        return False
    if state != "list":
        raise TimeoutError("Evidence list or empty state was not rendered.")
    data_frame = page.locator('[data-testid="stDataFrame"]')
    data_frame.wait_for(state="visible", timeout=10000)
    data_frame.scroll_into_view_if_needed(timeout=5000)
    return True

def _task11_wait_for_filename(page, filename, timeout=12000):
    try:
        page.get_by_text(filename, exact=True).first.wait_for(
            state="visible", timeout=timeout
        )
        return True
    except Exception:
        return False

def _task11_record(rec, sid, actual, checks, evidence=None, details=None):
    evidence = evidence or []
    def evidence_exists(path):
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = rec.env.out / candidate
        return candidate.is_file() and candidate.stat().st_size > 0

    checks = dict(checks)
    checks["browser_screenshots_saved"] = bool(evidence) and all(
        evidence_exists(path) for path in evidence
    )
    failed_checks = [
        name for name, result in checks.items()
        if result is False
    ]
    unverified_checks = [
        name for name, result in checks.items()
        if result == "NOT VERIFIED" or result is not True and result is not False
    ]
    status = (
        "FAIL" if failed_checks
        else "NOT VERIFIED" if unverified_checks
        else "PASS"
    )
    rec.diag(
        scenario=sid,
        checks=checks,
        failed_checks=failed_checks,
        unverified_checks=unverified_checks,
        details=details or {},
    )
    record_outcome(
        rec,
        sid,
        SCENARIO_META[sid][0],
        status,
        actual,
        evidence,
        (
            "failed: " + ", ".join(failed_checks)
            if failed_checks
            else "not verified: " + ", ".join(unverified_checks)
            if unverified_checks
            else None
        ),
        {"checks": checks, "details": details or {}},
    )

def _task11_checks_result(checks):
    if any(result is False for result in checks.values()):
        return False
    if any(
        result == "NOT VERIFIED" or result is not True and result is not False
        for result in checks.values()
    ):
        return "NOT VERIFIED"
    return all(result is True for result in checks.values())

def _task11_admin_evidence(page, env):
    login_state, _ = do_login(page, env, CREDS["admin"]["u"], CREDS["admin"]["p"])
    project_selected = select_project(page, "Project Alpha")
    evidence_opened = nav(page, "Evidence")
    page.get_by_text("Evidence management", exact=True).wait_for(
        state="visible", timeout=15000
    )
    return login_state == "dashboard" and project_selected and evidence_opened

def _task11_hash_verification(source_path, document):
    source_path = Path(source_path)
    source_bytes = source_path.read_bytes()
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    stored_hash = document.get("physical_sha256")
    database_hash = document.get("file_hash")
    source_size = len(source_bytes)
    stored_size = document.get("physical_size_bytes")
    database_size = document.get("file_size_bytes")
    comparisons = {
        "source_equals_stored": bool(stored_hash and source_hash == stored_hash),
        "source_equals_database": bool(database_hash and source_hash == database_hash),
        "stored_equals_database": bool(stored_hash and database_hash and stored_hash == database_hash),
    }
    sizes_match = (
        stored_size is not None
        and database_size is not None
        and source_size == stored_size == database_size
    )
    return {
        "filename": document.get("filename", source_path.name),
        "document_id": document.get("id"),
        "source_file_sha256": source_hash,
        "stored_file_sha256": stored_hash,
        "database_file_hash": database_hash,
        "source_size_bytes": source_size,
        "stored_size_bytes": stored_size,
        "database_size_bytes": database_size,
        "comparisons": comparisons,
        "sizes_match": sizes_match,
        "verified": all(comparisons.values()) and sizes_match,
    }


def _task11_upload_record(env, project_name, filename, source_path=None):
    state = _task11_state(env)
    project_id = state["projects"].get(project_name)
    documents = [
        row for row in state["documents"]
        if row["project_id"] == project_id and row["filename"] == filename
    ]
    if len(documents) != 1:
        return None, state
    document = documents[0]
    audit = [
        row for row in state["audit"]
        if row["action"] == AuditAction.DOCUMENT_UPLOAD.value
        and row["entity_id"] == document["id"]
    ]
    result = {
        "document": document,
        "upload_audit": audit,
        "expected_actor": state["users"].get(CREDS["admin"]["u"]),
    }
    if source_path is not None:
        result["hash_verification"] = _task11_hash_verification(source_path, document)
    return result, state


def _task11_wait_for_upload(
    env,
    project_name,
    filename,
    page=None,
    timeout=15,
    source_path=None,
):
    deadline = time.time() + timeout
    latest = (None, _task11_state(env))
    while time.time() < deadline:
        latest = _task11_upload_record(
            env,
            project_name,
            filename,
            source_path=source_path,
        )
        upload, state = latest
        document = upload["document"] if upload else {}
        visible = page is None or filename.lower() in body_text(page).lower()
        hashes_verified = (
            source_path is None
            or bool(upload and upload.get("hash_verification", {}).get("verified"))
        )
        if (
            upload
            and len(upload["upload_audit"]) == 1
            and document.get("file_exists")
            and document.get("physical_hash_matches")
            and hashes_verified
            and visible
        ):
            return latest
        if page is None:
            time.sleep(0.25)
        else:
            page.wait_for_timeout(250)
    return latest

def _task11_open_details(page, filename):
    details_heading = page.get_by_text("Document details", exact=True)
    if (
        details_heading.count() > 0
        and details_heading.first.is_visible()
        and _task11_details_filename_visible(page, filename)
    ):
        return True
    try:
        selector = page.get_by_label("View details for")
        selector.wait_for(state="visible", timeout=10000)
        selector.click(timeout=5000)
        options = page.get_by_role("option")
        options.first.wait_for(state="visible", timeout=5000)
        selected = False
        for index in range(options.count()):
            option = options.nth(index)
            if filename.lower() in option.inner_text(timeout=2000).lower():
                option.click(timeout=5000)
                selected = True
                break
        if not selected:
            return False
        details_heading = page.get_by_text("Document details", exact=True)
        details_heading.wait_for(state="visible", timeout=10000)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if _task11_details_filename_visible(page, filename):
                return True
            page.wait_for_timeout(200)
        return False
    except Exception:
        return False

def _task11_ui_delete(page, filename):
    if not _task11_open_details(page, filename):
        return False, body_text(page), False, "details_not_opened"
    stage = "details_wait"
    try:
        page.get_by_text("Document details", exact=True).wait_for(
            state="visible", timeout=10000
        )
        stage = "checkbox_wait"
        checkbox_container = page.locator('[data-testid="stCheckbox"]').filter(
            has_text="I understand and want to delete this document."
        )
        checkbox_container.wait_for(state="visible", timeout=10000)
        stage = "checkbox_check"
        checkbox = checkbox_container.get_by_role("checkbox")
        if not checkbox.is_checked():
            checkbox.click(timeout=5000, force=True)
        if not checkbox.is_checked():
            checkbox_container.locator("label").click(timeout=5000, force=True)
        if not checkbox.is_checked():
            return False, body_text(page), False, "confirmation_checkbox_not_checked"
        stage = "delete_button_wait"
        delete_button = page.get_by_role("button", name="Delete document")
        delete_button.wait_for(state="visible", timeout=5000)
        enable_deadline = time.time() + 5
        while time.time() < enable_deadline and not delete_button.is_enabled():
            page.wait_for_timeout(100)
        if not delete_button.is_enabled():
            return False, body_text(page), False, "delete_button_disabled_after_confirmation"
        stage = "delete_button_click"
        delete_button.click(timeout=5000)
        deadline = time.time() + 15
        message_seen = False
        text = body_text(page)
        while time.time() < deadline:
            text = body_text(page)
            message_seen = message_seen or "best effort" in text.lower()
            if "document record deleted" in text.lower() or filename.lower() not in text.lower():
                return True, text, message_seen, None
            page.wait_for_timeout(250)
        return False, text, message_seen, "delete_result_timeout"
    except Exception as exc:
        return False, body_text(page), False, f"{stage}:{type(exc).__name__}"

_TASK11_WITNESS_PREAMBLE = '''import json
import os
from pathlib import Path

def _task11_write_witness(filename, stage, outcome, error_type=None, document_id=None):
    run_id = os.environ.get("TASK11_RUN_ID", "")
    if not run_id or Path(filename).name != filename:
        raise RuntimeError("TASK 11 witness identity is unavailable.")
    directory = Path(__file__).resolve().parent / "witnesses"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (filename + ".json")
    if path.exists():
        raise FileExistsError("TASK 11 witness already exists.")
    witness = {
        "run_id": run_id,
        "filename": filename,
        "stage": stage,
        "outcome": outcome,
    }
    if error_type:
        witness["error_type"] = error_type
    if document_id:
        witness["document_id"] = document_id
    with path.open("x", encoding="utf-8") as handle:
        json.dump(witness, handle, sort_keys=True)
'''

def _task11_require_run_id(env):
    if not env.run_id:
        raise ValueError("TASK 11 witness runs require an explicit Run ID.")

def _task11_inject_post_commit_refresh_failure(env):
    _task11_require_run_id(env)
    injector = _TASK11_WITNESS_PREAMBLE + '''from sqlalchemy.orm import Session
from iso_assistant.db.models import Document

_original_commit = Session.commit
_original_add = Session.add
_original_refresh = Session.refresh

def _add_and_mark(self, instance, *args, **kwargs):
    result = _original_add(self, instance, *args, **kwargs)
    if isinstance(instance, Document):
        self.info["task11_document_pending_commit"] = instance
    return result

def _commit_and_mark(self, *args, **kwargs):
    pending_document = self.info.pop("task11_document_pending_commit", None)
    result = _original_commit(self, *args, **kwargs)
    if pending_document is not None:
        self.info["task11_committed_before_refresh"] = (
            pending_document.id,
            pending_document.filename,
        )
    return result

def _refresh_and_fail_once(self, instance, *args, **kwargs):
    committed = self.info.get("task11_committed_before_refresh")
    if (
        isinstance(instance, Document)
        and committed
        and instance.id == committed[0]
    ):
        self.info.pop("task11_committed_before_refresh", None)
        _task11_write_witness(
            instance.filename,
            "post_commit_refresh",
            "injected",
            document_id=instance.id,
        )
        raise RuntimeError("TASK11_POST_COMMIT_REFRESH_FAILURE_MARKER")
    return _original_refresh(self, instance, *args, **kwargs)

Session.add = _add_and_mark
Session.commit = _commit_and_mark
Session.refresh = _refresh_and_fail_once
'''
    (env.runtime / "sitecustomize.py").write_text(injector, encoding="utf-8")

def _task11_inject_failed_extraction(env):
    _task11_require_run_id(env)
    injector = _TASK11_WITNESS_PREAMBLE + '''from iso_assistant.extractors.base import ExtractedDocument
from iso_assistant.extractors.factory import ExtractorFactory
from iso_assistant.security.file_validator import FileValidator

_original_get_extractor = ExtractorFactory.get_extractor
_original_validate_file = FileValidator.validate_file

def _validate_file(cls, filename, content):
    result = _original_validate_file(filename, content)
    if filename == "unsupported_payload.exe":
        outcome = (
            "rejected_extension"
            if not result.is_valid and result.file_extension == ".exe"
            else "unexpected_validation_result"
        )
        _task11_write_witness(filename, "validation", outcome)
    return result

class _FailedExtraction:
    def extract(self, content, filename):
        del content
        result = ExtractedDocument(
            filename=filename,
            raw_text="",
            extraction_status="FAILED",
            error_message="TASK11_FAILED_EXTRACTION_SECRET_MARKER",
        )
        _task11_write_witness(filename, "extractor", "returned_FAILED")
        return result

def _get_extractor(cls, filename):
    if filename == "failed_extraction.pdf":
        return _FailedExtraction()
    return _original_get_extractor(filename)

FileValidator.validate_file = classmethod(_validate_file)
ExtractorFactory.get_extractor = classmethod(_get_extractor)
'''
    (env.runtime / "sitecustomize.py").write_text(injector, encoding="utf-8")

def _task11_inject_corrupt_pdf_witness(env):
    _task11_require_run_id(env)
    injector = _TASK11_WITNESS_PREAMBLE + '''from iso_assistant.extractors.factory import ExtractorFactory

_original_get_extractor = ExtractorFactory.get_extractor

class _WitnessExtractor:
    def __init__(self, delegate):
        self.delegate = delegate

    def extract(self, content, filename):
        try:
            result = self.delegate.extract(content, filename)
        except Exception as exc:
            _task11_write_witness(
                filename,
                "extractor",
                "raised",
                error_type=type(exc).__name__,
            )
            raise
        _task11_write_witness(
            filename,
            "extractor",
            "returned_" + str(getattr(result, "extraction_status", "UNKNOWN")),
        )
        return result

def _get_extractor(cls, filename):
    extractor = _original_get_extractor(filename)
    if filename == "corrupt.pdf":
        return _WitnessExtractor(extractor)
    return extractor

ExtractorFactory.get_extractor = classmethod(_get_extractor)
'''
    (env.runtime / "sitecustomize.py").write_text(injector, encoding="utf-8")

def _task11_backend_denials(env, username, project_name, delete_document_id):
    before = _task11_state(env)
    context, context_info = trusted_context_for_user(env, username, project_name)
    if context is None:
        return {"upload_denied": False, "delete_denied": False, "unchanged": False}, context_info

    upload_denied = False
    engine, db = db_session(env.db_path)
    try:
        try:
            DocumentService.ingest_document(
                db,
                before["projects"][project_name],
                "forbidden_upload.pdf",
                pdf_bytes("Forbidden upload", "RBAC boundary check"),
                upload_dir=env.upload_dir,
                user_context=context,
            )
        except UnauthorizedActionError:
            upload_denied = True
    finally:
        db.close()
        engine.dispose()

    delete_denied = False
    engine, db = db_session(env.db_path)
    try:
        try:
            DocumentService.delete_document(
                db, delete_document_id, user_context=context
            )
        except UnauthorizedActionError:
            delete_denied = True
    finally:
        db.close()
        engine.dispose()
    after = _task11_state(env)
    return {
        "upload_denied": upload_denied,
        "delete_denied": delete_denied,
        "unchanged": before == after,
    }, context_info

def scenario_task11_01(env, page, rec):
    sid = "E2E-11-01"
    try:
        login_state, _ = do_login(page, env, CREDS["admin"]["u"], CREDS["admin"]["p"])
        project_selected = select_project(page, "Project Alpha")
        evidence_opened = nav(page, "Evidence")
        page.get_by_text("Evidence management", exact=True).wait_for(
            state="visible", timeout=15000
        )
        text = body_text(page)
        ui_safe, leaks = _task11_safe_ui(text, env)
        shot = rec.shot(
            page,
            sid,
            expected_state=("Evidence management", "Select document", "Upload document"),
            target_text="Evidence management",
        )
        checks = {
            "admin_login": login_state == "dashboard",
            "alpha_selected": project_selected,
            "evidence_page_open": evidence_opened and "evidence management" in text.lower(),
            "upload_control_visible_and_enabled": _task11_upload_controls_visible(page),
            "no_ui_exception_or_path_leak": ui_safe,
        }
        _task11_record(rec, sid, "Evidence access and upload control", checks, [shot], {"leaks": leaks})
    except Exception as exc:
        rec.diag(step=sid, error=traceback.format_exc())
        record_outcome(rec, sid, SCENARIO_META[sid][0], "FAIL", type(exc).__name__, [], str(exc))

def scenario_task11_02(env, page, rec):
    sid = "E2E-11-02"
    try:
        opened = _task11_admin_evidence(page, env)
        fixture = _task11_fixture(env, "valid_fixture.pdf")
        upload_text = upload_ui(page, fixture) or ""
        _task11_wait_for_upload(
            env,
            "Project Alpha",
            "valid_fixture.pdf",
            page,
            source_path=fixture,
        )
        _task11_show_evidence_list(page)
        list_shot = rec.shot(
            page,
            f"{sid}_evidence_list",
            expected_state=("Evidence documents", "valid_fixture.pdf", "Showing"),
            target_selector='[data-testid="stDataFrame"]',
            element_only=True,
        )
        document_details_visible = _task11_open_details(
            page, "valid_fixture.pdf"
        )
        text = body_text(page)
        details_shot = rec.shot(
            page,
            f"{sid}_document_details",
            expected_state=("Document details", "valid_fixture.pdf"),
            target_text="Document details",
            distinct_from=(f"{sid}_evidence_list",),
        )
        upload, state = _task11_upload_record(
            env,
            "Project Alpha",
            "valid_fixture.pdf",
            source_path=fixture,
        )
        ui_safe, leaks = _task11_safe_ui(text, env)
        audit = upload["upload_audit"] if upload else []
        document = upload["document"] if upload else {}
        checks = {
            "evidence_page_open": opened,
            "success_visible": "uploaded" in upload_text.lower(),
            "document_list_and_details_visible": (
                document_details_visible
                and "Document details" in text
                and "valid_fixture.pdf" in text.lower()
            ),
            "document_record": upload is not None,
            "safe_stored_file_and_hash": bool(
                document.get("file_exists")
                and document.get("path_is_safe")
                and document.get("physical_hash_matches")
            ),
            "source_file_stored_file_database_hashes_match": bool(
                upload
                and upload.get("hash_verification", {}).get("verified")
            ),
            "audit_matches_project_entity_actor": bool(
                len(audit) == 1
                and audit[0]["project_id"] == state["projects"].get("Project Alpha")
                and audit[0]["entity_id"] == document.get("id")
                and audit[0]["performed_by"] == upload.get("expected_actor")
            ),
            "no_cross_project_record": not any(
                row["filename"] == "valid_fixture.pdf"
                and row["project_id"] == state["projects"].get("Project Beta")
                for row in state["documents"]
            ),
            "no_ui_exception_or_path_leak": ui_safe,
        }
        _task11_record(
            rec,
            sid,
            "Browser upload plus visible Evidence list, details, database, file, hash, and audit checks",
            checks,
            [list_shot, details_shot],
            {
                "leaks": leaks,
                "hash_verification": upload.get("hash_verification") if upload else None,
            },
        )
    except Exception as exc:
        rec.diag(step=sid, error=traceback.format_exc())
        record_outcome(rec, sid, SCENARIO_META[sid][0], "FAIL", type(exc).__name__, [], str(exc))

def _task11_attempt_negative_upload(
    env,
    page,
    rec,
    filename,
    content,
    expected_message,
    marker=None,
    witness_expectation=None,
    precondition_checks=None,
    internal_error_types=(),
):
    before = _task11_state(env)
    bad_file = env.runtime / filename
    bad_file.write_bytes(content)
    source_bytes = bad_file.read_bytes()
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    witness_path = _task11_witness_path(env, filename)
    if witness_expectation and witness_path.exists():
        raise FileExistsError("A witness already exists for this run and filename.")
    alerts_before = _task11_alert_texts(page)
    upload_text = upload_ui(page, bad_file) or ""
    fresh_alert, added_alerts = _task11_wait_for_fresh_alert(
        page,
        alerts_before,
        expected_message,
    )
    if fresh_alert != expected_message:
        raise RuntimeError("The expected fresh rejection alert was not observed.")
    scenario_id = rec.env.scenario
    if not scenario_id:
        raise RuntimeError("Scenario ID is required for negative-upload evidence.")
    alert_selector = (
        '[data-testid="stAlert"]:has-text("'
        + expected_message.replace('"', '\\"')
        + '")'
    )
    shot = rec.shot(
        page,
        f"{scenario_id}_{filename}",
        expected_state=expected_message,
        target_selector=alert_selector,
        element_only=True,
        distinct_from=tuple(
            name
            for name in rec.screenshot_hashes
            if name.startswith(f"{scenario_id}_")
        ),
    )
    list_visible = _task11_show_evidence_list(page)
    prior_filename = "prior_evidence.pdf"
    prior_visible_in_list = _task11_filename_visible_in_evidence_list(
        page, prior_filename
    )
    rejected_visible_in_list = _task11_filename_visible_in_evidence_list(
        page, filename
    )
    prior_document_reachable = _task11_open_details(page, "prior_evidence.pdf")
    details_options = _task11_details_option_texts(page)
    prior_visible_in_details = _task11_details_filename_visible(
        page, prior_filename
    )
    rejected_visible_in_details = _task11_details_filename_visible(page, filename)
    final_text = body_text(page)
    after = _task11_state(env)
    witness = _task11_read_witness(env, filename)
    witness_matches = (
        not witness_expectation
        or bool(
            witness
            and all(
                witness.get(key) == value
                for key, value in witness_expectation.items()
            )
        )
    )
    ui_safe, leaks = _task11_safe_ui(
        fresh_alert + "\n" + upload_text + "\n" + final_text, env, marker
    )
    combined = (
        fresh_alert + "\n" + upload_text + "\n" + final_text
    ).lower()
    success_claim = "document uploaded and processed" in combined
    fault_log = _task11_log_text(env)
    browser_errors = [
        item for item in rec.console
        if item.get("type") in {"error", "pageerror"}
    ]
    browser_error_text = "\n".join(item.get("text", "") for item in browser_errors)
    internal_type_leaked = any(
        error_type.lower() in combined
        for error_type in internal_error_types
    )
    prior_documents_before = [
        row for row in before["documents"]
        if row["filename"] == prior_filename
    ]
    prior_document_id = (
        prior_documents_before[0]["id"]
        if len(prior_documents_before) == 1
        else None
    )
    prior_documents_after = [
        row for row in after["documents"]
        if row["id"] == prior_document_id
    ] if prior_document_id else []
    new_audit_rows = [
        row for row in after["audit"]
        if row not in before["audit"]
    ]
    conditions = dict(precondition_checks or {})
    checks = {
        "fresh_expected_safe_rejection_alert": fresh_alert == expected_message,
        "expected_validation_or_extraction_witness": witness_matches,
        "no_success_claim": not success_claim,
        "no_new_document_rows": before["documents"] == after["documents"],
        "no_document_upload_audit": not any(
            row["action"] == AuditAction.DOCUMENT_UPLOAD.value
            for row in new_audit_rows
        ),
        "no_document_delete_audit": not any(
            row["action"] == AuditAction.DOCUMENT_DELETE.value
            for row in new_audit_rows
        ),
        "no_remaining_or_partial_upload_file": (
            before["physical_files"] == after["physical_files"]
        ),
        "rejected_filename_absent_from_evidence_list": (
            list_visible and prior_visible_in_list and not rejected_visible_in_list
        ),
        "rejected_filename_absent_from_details": (
            prior_visible_in_details
            and prior_filename in "\n".join(details_options)
            and filename not in "\n".join(details_options)
            and not rejected_visible_in_details
        ),
        "prior_document_remains_available_in_ui": (
            prior_document_reachable
            and prior_visible_in_details
            and len(prior_documents_after) == 1
            and prior_documents_after[0] == prior_documents_before[0]
        ),
        "prior_document_remains_available_in_database": (
            len(prior_documents_before) == 1
            and len(prior_documents_after) == 1
            and prior_documents_after[0]["file_exists"]
            and prior_documents_after[0]["physical_hash_matches"]
        ),
        "source_hash_matches_uploaded_input_bytes": (
            source_bytes == content
            and source_hash == hashlib.sha256(content).hexdigest()
        ),
        "app_remains_usable": _task11_upload_controls_visible(page),
        "no_ui_exception_or_path_leak": ui_safe,
        "no_internal_exception_type_in_ui": not internal_type_leaked,
        "test_marker_not_in_browser_errors": (
            marker is None or marker.lower() not in browser_error_text.lower()
        ),
        "internal_failure_marker_not_logged": (
            True if marker is None
            else "NOT VERIFIED" if fault_log is None
            else marker not in fault_log
        ),
        "no_internal_stack_trace_logged": (
            "NOT VERIFIED" if fault_log is None
            else "Traceback" not in fault_log
        ),
    }
    checks.update(conditions)
    hash_verification = {
        "filename": filename,
        "source_file_sha256": source_hash,
        "source_size_bytes": len(source_bytes),
        "source_matches_requested_bytes": source_bytes == content,
        "persistence_rejected": before == after,
    }
    return checks, shot, {
        "leaks": leaks,
        "before": before,
        "after": after,
        "alerts_before": alerts_before,
        "new_alerts": added_alerts,
        "expected_alert": expected_message,
        "witness": witness,
        "browser_errors": browser_errors,
        "hash_verification": hash_verification,
    }

def _task11_negative_upload(
    env,
    page,
    rec,
    sid,
    filename,
    content,
    expected_message,
    witness_expectation,
    precondition_checks=None,
    internal_error_types=(),
):
    opened = _task11_admin_evidence(page, env)
    prior = _task11_fixture(env, "prior_evidence.pdf")
    upload_ui(page, prior)
    prior_upload, _ = _task11_wait_for_upload(
        env,
        "Project Alpha",
        "prior_evidence.pdf",
        page,
        source_path=prior,
    )
    prior_upload_succeeded = bool(
        prior_upload
        and len(prior_upload["upload_audit"]) == 1
        and prior_upload["document"].get("physical_hash_matches")
        and prior_upload.get("hash_verification", {}).get("verified")
    )
    checks, shot, details = _task11_attempt_negative_upload(
        env,
        page,
        rec,
        filename,
        content,
        expected_message,
        witness_expectation=witness_expectation,
        precondition_checks=precondition_checks,
        internal_error_types=internal_error_types,
    )
    checks.update({
        "evidence_page_open": opened,
        "prior_upload_succeeded": prior_upload_succeeded,
    })
    details["prior_upload_hash_verification"] = (
        prior_upload.get("hash_verification") if prior_upload else None
    )
    _task11_record(
        rec,
        sid,
        (
            f"fresh_rejection={checks['fresh_expected_safe_rejection_alert']} "
            f"no_new_documents={checks['no_new_document_rows']}"
        ),
        checks,
        [shot],
        details,
    )

def scenario_task11_03(env, page, rec):
    sid = "E2E-11-03"
    marker = "TASK11_FAILED_EXTRACTION_SECRET_MARKER"
    validation_message = (
        "The selected document is invalid or exceeds the configured upload limit."
    )
    extraction_message = "The document could not be uploaded."
    try:
        opened = _task11_admin_evidence(page, env)
        prior = _task11_fixture(env, "prior_evidence.pdf")
        upload_ui(page, prior)
        prior_upload, _ = _task11_wait_for_upload(
            env,
            "Project Alpha",
            "prior_evidence.pdf",
            page,
            source_path=prior,
        )
        prior_succeeded = bool(
            prior_upload
            and len(prior_upload["upload_audit"]) == 1
            and prior_upload["document"].get("physical_hash_matches")
            and prior_upload.get("hash_verification", {}).get("verified")
        )
        extension_checks, extension_shot, extension_details = (
            _task11_attempt_negative_upload(
                env,
                page,
                rec,
                "unsupported_payload.exe",
                b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 64,
                validation_message,
                witness_expectation={
                    "stage": "validation",
                    "outcome": "rejected_extension",
                },
            )
        )
        failed_content = pdf_bytes(
            "Failed extraction",
            "Unique content to reach the extractor status validation.",
        )
        extraction_checks, extraction_shot, extraction_details = (
            _task11_attempt_negative_upload(
                env,
                page,
                rec,
                "failed_extraction.pdf",
                failed_content,
                extraction_message,
                marker,
                witness_expectation={
                    "stage": "extractor",
                    "outcome": "returned_FAILED",
                },
            )
        )
        checks = {
            "evidence_page_open": opened,
            "prior_upload_succeeded": prior_succeeded,
            "unsupported_extension_rejected": _task11_checks_result(
                extension_checks
            ),
            "failed_extraction_rejected_without_artifacts": _task11_checks_result(
                extraction_checks
            ),
        }
        _task11_record(
            rec,
            sid,
            "unsupported extension and FAILED extraction rejected without artifacts",
            checks,
            [extension_shot, extraction_shot],
            {
                "extension_checks": extension_checks,
                "extraction_checks": extraction_checks,
                "extension_leaks": extension_details["leaks"],
                "extraction_leaks": extraction_details["leaks"],
                "extension_hash_verification": extension_details["hash_verification"],
                "extraction_hash_verification": extraction_details["hash_verification"],
                "prior_upload_hash_verification": (
                    prior_upload.get("hash_verification") if prior_upload else None
                ),
            },
        )
    except Exception as exc:
        rec.diag(step=sid, error=traceback.format_exc())
        record_outcome(rec, sid, SCENARIO_META[sid][0], "FAIL", type(exc).__name__, [], str(exc))

def scenario_task11_04(env, page, rec):
    sid = "E2E-11-04"
    try:
        corrupt_content = (
            b"%PDF-1.4\nCorrupted byte stream with missing xref and trailer tokens."
        )
        validation = FileValidator.validate_file("corrupt.pdf", corrupt_content)
        signature_validation_passed = (
            validation.is_valid
            and validation.file_extension == ".pdf"
            and validation.detected_mime_type == "application/pdf"
        )
        _task11_negative_upload(
            env, page, rec, sid, "corrupt.pdf",
            corrupt_content,
            "The document could not be uploaded.",
            witness_expectation={
                "stage": "extractor",
                "outcome": "raised",
                "error_type": "DocumentExtractionError",
            },
            precondition_checks={
                "pdf_signature_validation_passed": signature_validation_passed,
            },
            internal_error_types=("DocumentExtractionError", "PdfReadError"),
        )
    except Exception as exc:
        rec.diag(step=sid, error=traceback.format_exc())
        record_outcome(rec, sid, SCENARIO_META[sid][0], "FAIL", type(exc).__name__, [], str(exc))

def scenario_task11_05(env, page, rec):
    sid = "E2E-11-05"
    try:
        opened = _task11_admin_evidence(page, env)
        fixture = _task11_fixture(env, "delete_candidate.pdf")
        upload_text = upload_ui(page, fixture) or ""
        before, _ = _task11_wait_for_upload(
            env,
            "Project Alpha",
            "delete_candidate.pdf",
            page,
            source_path=fixture,
        )
        deleted, text, safe_message_seen, delete_error = _task11_ui_delete(
            page, "delete_candidate.pdf"
        )
        wait_for_any(
            page,
            [
                (
                    "empty",
                    lambda value: "no evidence documents have been uploaded"
                    in value.lower(),
                ),
                ("list", lambda value: "showing " in value.lower()),
            ],
            timeout=15000,
        )
        state = _task11_state(env)
        _task11_show_evidence_list(page)
        shot = rec.shot(
            page,
            sid,
            expected_state=(
                "Evidence documents",
                "No evidence documents have been uploaded for this project.",
            ),
            target_text="No evidence documents have been uploaded for this project.",
        )
        doc_id = before["document"]["id"] if before else None
        delete_audits = [
            row for row in state["audit"]
            if row["action"] == AuditAction.DOCUMENT_DELETE.value and row["entity_id"] == doc_id
        ]
        ui_safe, leaks = _task11_safe_ui(text, env)
        checks = {
            "evidence_page_open": opened,
            "upload_succeeded": bool(
                before
                and len(before["upload_audit"]) == 1
                and before["document"].get("physical_hash_matches")
                and before.get("hash_verification", {}).get("verified")
            ),
            "delete_confirmed_in_ui": deleted,
            "document_record_removed": not any(
                row["id"] == doc_id for row in state["documents"]
            ),
            "delete_audit_recorded": bool(
                len(delete_audits) == 1
                and delete_audits[0]["project_id"] == state["projects"].get("Project Alpha")
                and delete_audits[0]["performed_by"] == state["users"].get(CREDS["admin"]["u"])
            ),
            "ui_does_not_claim_confirmed_file_cleanup": (
                safe_message_seen
                or not any(
                    claim in text.lower()
                    for claim in ("file deleted", "stored file was deleted")
                )
            ),
            "no_ui_exception_or_path_leak": ui_safe,
        }
        remaining_file = bool(
            before and before["document"]["stored_name"]
            in {item["name"] for item in state["physical_files"]}
        )
        _task11_record(
            rec,
            sid,
            f"deleted_record=True physical_file_remaining={remaining_file}",
            checks,
            [shot],
            {
                "leaks": leaks,
                "physical_file_remaining": remaining_file,
                "delete_error": delete_error,
                "hash_verification": before.get("hash_verification") if before else None,
            },
        )
    except Exception as exc:
        rec.diag(step=sid, error=traceback.format_exc())
        record_outcome(rec, sid, SCENARIO_META[sid][0], "FAIL", type(exc).__name__, [], str(exc))

def scenario_task11_06(env, page, rec):
    sid = "E2E-11-06"
    evidence = []
    try:
        admin_open = _task11_admin_evidence(page, env)
        alpha_fixture = _task11_fixture(env, "rbac_alpha.pdf")
        upload_ui(page, alpha_fixture)
        admin_alpha_record, _ = _task11_wait_for_upload(
            env,
            "Project Alpha",
            "rbac_alpha.pdf",
            page,
            source_path=alpha_fixture,
        )
        admin_alpha_upload = bool(admin_alpha_record)
        admin_beta_selected = select_project(page, "Project Beta")
        beta_fixture = _task11_fixture(env, "rbac_beta.pdf")
        upload_ui(page, beta_fixture)
        admin_beta_record, state = _task11_wait_for_upload(
            env,
            "Project Beta",
            "rbac_beta.pdf",
            page,
            source_path=beta_fixture,
        )
        admin_beta_upload = bool(admin_beta_record)
        alpha_doc = next(
            (row for row in state["documents"] if row["filename"] == "rbac_alpha.pdf"), None
        )
        beta_doc = next(
            (row for row in state["documents"] if row["filename"] == "rbac_beta.pdf"), None
        )
        admin_controls = _task11_upload_controls_visible(page)
        admin_can_delete = _task11_open_details(page, "rbac_beta.pdf")
        admin_delete_button = page.get_by_role("button", name="Delete document")
        admin_can_delete = (
            admin_can_delete
            and admin_delete_button.is_visible()
            and not admin_delete_button.is_enabled()
        )
        evidence.append(rec.shot(
            page,
            "E2E-11-06_admin",
            expected_state=("Document details", "rbac_beta.pdf"),
            target_text="Document details",
        ))
        admin_logout = do_logout(page)

        analyst_login, _ = do_login(page, env, CREDS["analyst_a"]["u"], CREDS["analyst_a"]["p"])
        analyst_alpha = select_project(page, "Project Alpha") and nav(page, "Evidence")
        page.get_by_text("Evidence management", exact=True).wait_for(
            state="visible", timeout=15000
        )
        analyst_text = body_text(page)
        analyst_visible = "evidence documents" in analyst_text.lower()
        analyst_can_upload = _task11_upload_controls_visible(page)
        analyst_upload = env.runtime / "analyst_allowed.pdf"
        analyst_upload.write_bytes(pdf_bytes("Analyst allowed", "Unique analyst-upload content"))
        upload_ui(page, analyst_upload)
        analyst_upload_record, analyst_state = _task11_wait_for_upload(
            env,
            "Project Alpha",
            "analyst_allowed.pdf",
            page,
            source_path=analyst_upload,
        )
        analyst_upload_ok = bool(analyst_upload_record)
        _task11_show_evidence_list(page)
        analyst_upload_shot = rec.shot(
            page,
            "E2E-11-06_analyst_upload",
            expected_state=("Evidence documents", "analyst_allowed.pdf", "Showing"),
            target_selector='[data-testid="stDataFrame"]',
            element_only=True,
        )
        analyst_document_id = (
            analyst_upload_record["document"]["id"] if analyst_upload_record else None
        )
        analyst_deleted, analyst_delete_text, _, analyst_delete_error = (
            _task11_ui_delete(page, "analyst_allowed.pdf")
        )
        _task11_show_evidence_list(page)
        analyst_delete_shot = rec.shot(
            page,
            "E2E-11-06_analyst_delete",
            expected_state=("Evidence documents", "Showing"),
            target_text="Evidence documents",
            distinct_from=("E2E-11-06_analyst_upload",),
        )
        analyst_after_delete = _task11_state(env)
        analyst_delete_audits = [
            row for row in analyst_after_delete["audit"]
            if row["action"] == AuditAction.DOCUMENT_DELETE.value
            and row["entity_id"] == analyst_document_id
        ]
        analyst_can_delete_in_scope = bool(
            analyst_deleted
            and analyst_document_id
            and not any(
                row["id"] == analyst_document_id
                for row in analyst_after_delete["documents"]
            )
            and len(analyst_delete_audits) == 1
            and analyst_delete_audits[0]["performed_by"]
            == analyst_after_delete["users"].get("analyst_a")
        )
        analyst_beta_unavailable = not select_project(page, "Project Beta")
        page.get_by_label("Active project").click(timeout=5000)
        project_options = page.get_by_role("option")
        project_options.first.wait_for(state="visible", timeout=5000)
        option_texts = [
            project_options.nth(index).inner_text(timeout=2000)
            for index in range(project_options.count())
        ]
        analyst_beta_unavailable = (
            analyst_beta_unavailable
            and not any("Project Beta" in option for option in option_texts)
        )
        analyst_project_shot = rec.shot(
            page,
            "E2E-11-06_analyst_project_options",
            expected_state=("Project Alpha",),
            target_text="Project Alpha",
        )
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass
        analyst_cross_denials, _ = _task11_backend_denials(
            env,
            "analyst_a",
            "Project Beta",
            beta_doc["id"] if beta_doc else "",
        )
        evidence.append(analyst_project_shot)
        analyst_logout = do_logout(page)

        auditor_login, _ = do_login(page, env, CREDS["auditor_a"]["u"], CREDS["auditor_a"]["p"])
        auditor_alpha = select_project(page, "Project Alpha") and nav(page, "Evidence")
        page.get_by_text("Evidence management", exact=True).wait_for(
            state="visible", timeout=15000
        )
        auditor_details_opened = _task11_open_details(page, "rbac_alpha.pdf")
        auditor_text = body_text(page)
        auditor_can_view = (
            "evidence documents" in auditor_text.lower()
            and auditor_details_opened
            and "Document details" in auditor_text
        )
        auditor_can_upload = _task11_upload_controls_visible(page)
        auditor_can_delete = page.get_by_role(
            "button", name="Delete document"
        ).is_visible()
        auditor_denials, _ = _task11_backend_denials(
            env,
            "auditor_a",
            "Project Alpha",
            alpha_doc["id"] if alpha_doc else "",
        )
        auditor_safe, auditor_leaks = _task11_safe_ui(body_text(page), env)
        evidence.append(rec.shot(
            page,
            "E2E-11-06_auditor",
            expected_state=("Document details", "rbac_alpha.pdf"),
            target_text="Document details",
        ))
        auditor_logout = do_logout(page)

        no_access_login, no_access_text = do_login(
            page, env, CREDS["no_access"]["u"], CREDS["no_access"]["p"]
        )
        no_access_blocked = (
            "no accessible projects are assigned to your account" in no_access_text.lower()
        )
        no_access_has_no_evidence = "rbac_alpha.pdf" not in body_text(page).lower()
        evidence.append(rec.shot(
            page,
            "E2E-11-06_no_access",
            expected_state=("No accessible projects are assigned to your account",),
            target_text="No accessible projects are assigned to your account",
        ))
        no_access_denials, _ = _task11_backend_denials(
            env,
            "no_access",
            "Project Alpha",
            alpha_doc["id"] if alpha_doc else "",
        )
        final_state = _task11_state(env)
        evidence.extend([analyst_upload_shot, analyst_delete_shot])
        checks = {
            "admin_upload_and_delete_controls": admin_open and admin_alpha_upload and admin_beta_selected and admin_beta_upload and admin_controls and admin_can_delete,
            "analyst_allowed_project_operations": analyst_login == "dashboard" and analyst_alpha and analyst_visible and analyst_can_upload and analyst_upload_ok and analyst_upload_record.get("hash_verification", {}).get("verified") and analyst_can_delete_in_scope and analyst_state["users"].get("analyst_a") is not None,
            "analyst_cross_project_ui_and_backend_denied": analyst_beta_unavailable and analyst_cross_denials["upload_denied"] and analyst_cross_denials["delete_denied"] and analyst_cross_denials["unchanged"],
            "auditor_view_only_ui_and_backend_denied": auditor_login == "dashboard" and auditor_alpha and auditor_can_view and not auditor_can_upload and not auditor_can_delete and auditor_denials["upload_denied"] and auditor_denials["delete_denied"] and auditor_denials["unchanged"] and auditor_safe,
            "no_access_blocked": no_access_blocked and no_access_has_no_evidence and not _task11_upload_controls_visible(page),
            "no_access_backend_operations_denied": no_access_denials["upload_denied"] and no_access_denials["delete_denied"] and no_access_denials["unchanged"],
            "expected_role_audits": (
                any(row["performed_by"] == final_state["users"].get("analyst_a") and row["action"] == AuditAction.DOCUMENT_UPLOAD.value for row in final_state["audit"])
                and any(row["performed_by"] == final_state["users"].get("analyst_a") and row["action"] == AuditAction.DOCUMENT_DELETE.value and row["entity_id"] == analyst_document_id for row in final_state["audit"])
            ),
            "all_upload_hashes_verified": bool(
                admin_alpha_record
                and admin_beta_record
                and analyst_upload_record
                and admin_alpha_record.get("hash_verification", {}).get("verified")
                and admin_beta_record.get("hash_verification", {}).get("verified")
                and analyst_upload_record.get("hash_verification", {}).get("verified")
            ),
        }
        _task11_record(
            rec,
            sid,
            "admin=upload/delete; analyst=Alpha upload/delete only; auditor=view only; no-access=blocked",
            checks,
            evidence,
            {
                "analyst_denials": analyst_cross_denials,
                "auditor_denials": auditor_denials,
                "auditor_leaks": auditor_leaks,
                "analyst_login": analyst_login,
                "analyst_project_selected": analyst_alpha,
                "analyst_visible": analyst_visible,
                "analyst_upload_control": analyst_can_upload,
                "analyst_upload_ok": analyst_upload_ok,
                "analyst_delete_via_ui": analyst_can_delete_in_scope,
                "analyst_delete_error": analyst_delete_error,
                "analyst_delete_text_hint": analyst_delete_text[:200],
                "analyst_delete_audit": analyst_delete_audits,
                "no_access_denials": no_access_denials,
                "auditor_login": auditor_login,
                "auditor_project_selected": auditor_alpha,
                "admin_delete_control": admin_can_delete,
                "analyst_beta_unavailable": analyst_beta_unavailable,
                "auditor_view": auditor_can_view,
                "auditor_details_opened": auditor_details_opened,
                "auditor_upload_control": auditor_can_upload,
                "auditor_delete_control": auditor_can_delete,
                "no_access_login_state": no_access_login,
                "no_access_text_hint": no_access_text[:300],
                "upload_hash_verifications": {
                    "admin_alpha": admin_alpha_record.get("hash_verification") if admin_alpha_record else None,
                    "admin_beta": admin_beta_record.get("hash_verification") if admin_beta_record else None,
                    "analyst_alpha": analyst_upload_record.get("hash_verification") if analyst_upload_record else None,
                },
                "admin_logout": admin_logout,
                "analyst_logout": analyst_logout,
                "auditor_logout": auditor_logout,
            },
        )
    except Exception as exc:
        rec.diag(step=sid, error=traceback.format_exc())
        record_outcome(rec, sid, SCENARIO_META[sid][0], "FAIL", type(exc).__name__, evidence, str(exc))

def scenario_task11_07(env, page, rec):
    sid = "E2E-11-07"
    try:
        if not env.run_id:
            raise ValueError("E2E-11-07 requires an explicit Run ID for its test marker.")
        marker = f"TASK20_ALPHA_ONLY_MARKER_{env.run_id}"
        admin_open = _task11_admin_evidence(page, env)
        fixture = env.runtime / "alpha_isolation.pdf"
        fixture.write_bytes(pdf_bytes("Alpha Isolation", marker))
        upload_ui(page, fixture)
        alpha_upload, _ = _task11_wait_for_upload(
            env,
            "Project Alpha",
            "alpha_isolation.pdf",
            page,
            source_path=fixture,
        )
        alpha_list_visible = (
            _task11_show_evidence_list(page)
            and _task11_filename_visible_in_evidence_list(
                page, "alpha_isolation.pdf"
            )
        )
        alpha_details_visible = _task11_open_details(
            page, "alpha_isolation.pdf"
        )
        alpha_shot = rec.shot(
            page,
            "E2E-11-07_alpha",
            expected_state=("Document details", "alpha_isolation.pdf"),
            target_text="Document details",
        )
        state_before_denials = _task11_state(env)
        alpha_project_id = state_before_denials["projects"].get("Project Alpha")
        beta_project_id = state_before_denials["projects"].get("Project Beta")
        target_id = alpha_upload["document"]["id"] if alpha_upload else None
        target_before_rows = [
            row for row in state_before_denials["documents"]
            if row["id"] == target_id
        ] if target_id else []
        document_is_alpha = bool(
            alpha_project_id
            and len(target_before_rows) == 1
            and target_before_rows[0]["project_id"] == alpha_project_id
        )
        admin_context, admin_context_info = trusted_context_for_user(
            env, "admin", "Project Alpha"
        )
        admin_document = None
        if target_id and admin_context:
            with read_db_session(env.db_path) as (_, db):
                admin_document = DocumentService.get_document(
                    db, target_id, user_context=admin_context
                )
        admin_get_matches = bool(
            admin_document
            and admin_document.id == target_id
            and admin_document.project_id == alpha_project_id
        )
        admin_marker_available = bool(
            admin_get_matches and marker in (admin_document.raw_text or "")
        )

        alpha_text = body_text(page)
        beta_selected = select_project(page, "Project Beta")
        page.get_by_text(
            "No evidence documents have been uploaded for this project.",
            exact=True,
        ).wait_for(state="visible", timeout=15000)
        beta_text = body_text(page)
        beta_shot = rec.shot(
            page,
            "E2E-11-07_admin_beta",
            expected_state=(
                "No evidence documents have been uploaded for this project.",
            ),
            target_text="No evidence documents have been uploaded for this project.",
            distinct_from=("E2E-11-07_alpha",),
        )
        beta_hidden = "alpha_isolation.pdf" not in beta_text.lower()
        admin_logout = do_logout(page)

        analyst_login, _ = do_login(page, env, CREDS["analyst_b"]["u"], CREDS["analyst_b"]["p"])
        analyst_beta = select_project(page, "Project Beta") and nav(page, "Evidence")
        page.get_by_text(
            "No evidence documents have been uploaded for this project.",
            exact=True,
        ).wait_for(state="visible", timeout=15000)
        analyst_text = body_text(page)
        analyst_empty_state = page.get_by_text(
            "No evidence documents have been uploaded for this project.",
            exact=True,
        ).is_visible()
        analyst_details_heading_absent = (
            page.get_by_text("Document details", exact=True).count() == 0
        )
        analyst_detail_options = _task11_details_option_texts(page)
        analyst_hidden = "alpha_isolation.pdf" not in analyst_text.lower()
        analyst_alpha_unavailable = not select_project(page, "Project Alpha")
        project_options = page.get_by_role("option")
        if not project_options.count() or not project_options.first.is_visible():
            page.get_by_label("Active project").click(timeout=5000)
        project_options.first.wait_for(state="visible", timeout=5000)
        analyst_option_texts = [
            project_options.nth(index).inner_text(timeout=2000)
            for index in range(project_options.count())
        ]
        analyst_alpha_unavailable = (
            analyst_alpha_unavailable
            and not any("Project Alpha" in option for option in analyst_option_texts)
        )
        analyst_shot = rec.shot(
            page,
            "E2E-11-07_analyst_beta",
            expected_state=("Project Beta",),
            target_text="Project Beta",
            distinct_from=("E2E-11-07_alpha",),
        )
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass

        analyst_context, analyst_context_info = trusted_context_for_user(
            env, "analyst_b", "Project Beta"
        )
        analyst_context_is_beta_only = bool(
            analyst_context
            and analyst_context.role == UserRole.ANALYST
            and beta_project_id in analyst_context.project_ids
            and alpha_project_id not in analyst_context.project_ids
        )
        audit_before = list(state_before_denials["audit_all"])
        backend_get_denied = False
        backend_list_denied = False
        returned_get_marker = False
        returned_list_marker = False
        backend_error_types = []
        if target_id and analyst_context:
            with read_db_session(env.db_path) as (_, db):
                try:
                    found = DocumentService.get_document(
                        db, target_id, user_context=analyst_context
                    )
                    backend_get_denied = False
                    returned_get_marker = bool(
                        found and marker in (found.raw_text or "")
                    )
                except UnauthorizedActionError:
                    backend_get_denied = True
                except Exception as exc:
                    backend_error_types.append(type(exc).__name__)
                try:
                    listed_documents = DocumentService.list_documents(
                        db, alpha_project_id, user_context=analyst_context
                    )
                    backend_list_denied = False
                    returned_list_marker = any(
                        marker in (item.raw_text or "")
                        for item in listed_documents
                    )
                except UnauthorizedActionError:
                    backend_list_denied = True
                except Exception as exc:
                    backend_error_types.append(type(exc).__name__)

        state_after_denials = _task11_state(env)
        target_after_rows = [
            row for row in state_after_denials["documents"]
            if row["id"] == target_id
        ] if target_id else []
        target_unchanged = bool(
            len(target_before_rows) == 1
            and len(target_after_rows) == 1
            and target_after_rows[0] == target_before_rows[0]
            and target_after_rows[0]["file_exists"]
            and target_after_rows[0]["physical_hash_matches"]
        )
        upload_audit = [
            row for row in state_before_denials["audit_all"]
            if row["action"] == AuditAction.DOCUMENT_UPLOAD.value
            and row["entity_id"] == target_id
        ]
        expected_admin_id = state_before_denials["users"].get(
            CREDS["admin"]["u"]
        )
        upload_audit_valid = bool(
            len(upload_audit) == 1
            and upload_audit[0]["entity_type"] == "Document"
            and upload_audit[0]["project_id"] == alpha_project_id
            and upload_audit[0]["performed_by"] == expected_admin_id
        )
        before_audit_ids = {row["id"] for row in audit_before}
        denial_audit_events = [
            row for row in state_after_denials["audit_all"]
            if row["id"] not in before_audit_ids
        ]
        final_text = body_text(page)
        analyst_surfaces = "\n".join(
            [
                analyst_text,
                final_text,
                *analyst_detail_options,
                *analyst_option_texts,
            ]
        )
        ui_safe, leaks = _task11_safe_ui(
            beta_text + analyst_surfaces, env, marker
        )
        marker_absent_from_analyst_surfaces = marker.lower() not in analyst_surfaces.lower()
        checks = {
            "admin_upload_succeeded": (
                admin_open
                and bool(alpha_upload)
                and alpha_list_visible
                and len(target_before_rows) == 1
            ),
            "admin_alpha_visible": alpha_details_visible and "alpha_isolation.pdf" in alpha_text.lower(),
            "admin_service_reads_same_alpha_document": (
                document_is_alpha and admin_get_matches
            ),
            "admin_service_can_read_test_marker": admin_marker_available,
            "same_admin_beta_hides_alpha": beta_selected and beta_hidden,
            "beta_only_user_hides_and_cannot_select_alpha": (
                analyst_login == "dashboard"
                and analyst_beta
                and analyst_empty_state
                and analyst_hidden
                and analyst_alpha_unavailable
                and analyst_context_is_beta_only
            ),
            "analyst_cannot_open_alpha_details": (
                analyst_details_heading_absent
                and "alpha_isolation.pdf"
                not in "\n".join(analyst_detail_options).lower()
            ),
            "backend_cross_project_get_denied": backend_get_denied,
            "backend_cross_project_list_denied": backend_list_denied,
            "same_document_and_file_unchanged_after_denials": target_unchanged,
            "upload_audit_actor_project_entity_verified": upload_audit_valid,
            "denial_audit_snapshot_captured": (
                isinstance(audit_before, list)
                and isinstance(state_after_denials["audit_all"], list)
            ),
            "denial_audit_policy": "NOT VERIFIED",
            "alpha_marker_absent_from_analyst_surfaces": (
                marker_absent_from_analyst_surfaces
                and not returned_get_marker
                and not returned_list_marker
            ),
            "source_file_stored_file_database_hashes_match": bool(
                alpha_upload
                and alpha_upload.get("hash_verification", {}).get("verified")
            ),
            "no_ui_exception_or_path_leak": ui_safe,
        }
        _task11_record(
            rec,
            sid,
            (
                f"admin_beta_hidden={beta_hidden} "
                f"analyst_beta_hidden={analyst_hidden} "
                f"backend_get_denied={backend_get_denied} "
                f"backend_list_denied={backend_list_denied}"
            ),
            checks,
            [alpha_shot, beta_shot, analyst_shot],
            {
                "leaks": leaks,
                "admin_logout": admin_logout,
                "hash_verification": alpha_upload.get("hash_verification") if alpha_upload else None,
                "analyst_project_options": analyst_option_texts,
                "analyst_detail_options": analyst_detail_options,
                "analyst_context": analyst_context_info,
                "admin_context": admin_context_info,
                "document_id": target_id,
                "alpha_project_id": alpha_project_id,
                "beta_project_id": beta_project_id,
                "admin_document_id": getattr(admin_document, "id", None),
                "admin_document_project_id": getattr(
                    admin_document, "project_id", None
                ),
                "admin_marker_available": admin_marker_available,
                "denial_audit_before": audit_before,
                "denial_audit_after": state_after_denials["audit_all"],
                "denial_audit_events_after": denial_audit_events,
                "audit_action_types_in_current_contract": [
                    action.value for action in AuditAction
                ],
                "denial_audit_policy_status": "NOT VERIFIED: denial-event policy is not defined",
                "backend_error_types": backend_error_types,
                "screenshots_are_supplementary_not_pixel_assertions": True,
            },
        )
    except Exception as exc:
        rec.diag(step=sid, error=traceback.format_exc())
        record_outcome(rec, sid, SCENARIO_META[sid][0], "FAIL", type(exc).__name__, [], str(exc))

def scenario_task11_08(env, page, rec):
    sid = "E2E-11-08"
    marker = "TASK11_POST_COMMIT_REFRESH_FAILURE_MARKER"
    filename = "post_commit_fault.pdf"
    warning_text = (
        "The document was saved, but upload confirmation could not be refreshed. "
        "Check the Evidence list before retrying."
    )
    duplicate_text = "This document already exists in the selected project."
    try:
        opened = _task11_admin_evidence(page, env)
        fixture = _task11_fixture(env, filename)
        witness_path = _task11_witness_path(env, filename)
        if witness_path.exists():
            raise FileExistsError("A post-commit witness already exists for this run.")
        alerts_before_upload = _task11_alert_texts(page)
        upload_text = upload_ui(page, fixture) or ""
        fresh_warning, warning_alerts = _task11_wait_for_fresh_alert(
            page,
            alerts_before_upload,
            warning_text,
        )
        upload, state_before_relogin = _task11_wait_for_upload(
            env,
            "Project Alpha",
            filename,
            page,
            source_path=fixture,
        )
        immediate_text = body_text(page)
        if fresh_warning != warning_text:
            raise RuntimeError("The complete fresh post-commit warning was not observed.")
        warning_selector = (
            '[data-testid="stAlert"]:has-text('
            '"The document was saved, but upload confirmation could not be refreshed."'
            ')'
        )
        immediate_shot = rec.shot(
            page,
            "E2E-11-08_warning",
            expected_state=warning_text,
            target_selector=warning_selector,
            element_only=True,
        )
        warning_visible = all(
            part.lower() in fresh_warning.lower()
            for part in (
                "The document was saved",
                "upload confirmation could not be refreshed",
                "Check the Evidence list before retrying.",
            )
        )
        success_visible = "document uploaded and processed" in immediate_text.lower()
        actor_id = state_before_relogin["users"].get(CREDS["admin"]["u"])
        initial_visible = filename in immediate_text.lower()
        post_commit_witness = _task11_read_witness(env, filename)
        logout_ok = do_logout(page)
        relogin_page = page.context.new_page()
        relogin_page.on(
            "console",
            lambda msg: rec.console.append({"type": msg.type, "text": redact(msg.text)}),
        )
        relogin_page.on(
            "pageerror",
            lambda err: rec.console.append({"type": "pageerror", "text": redact(str(err))}),
        )
        relogin_state, _ = do_login(
            relogin_page, env, CREDS["admin"]["u"], CREDS["admin"]["p"]
        )
        project_selected = select_project(relogin_page, "Project Alpha")
        evidence_opened = nav(relogin_page, "Evidence")
        relogin_page.get_by_text("Evidence documents", exact=True).wait_for(
            state="visible", timeout=15000
        )
        list_summary_visible = _task11_show_evidence_list(relogin_page)
        relogin_list_shot = rec.shot(
            relogin_page,
            "E2E-11-08_relogin_list",
            expected_state=("Evidence documents", "post_commit_fault.pdf", "Showing"),
            target_selector='[data-testid="stDataFrame"]',
            element_only=True,
            distinct_from=("E2E-11-08_warning",),
        )
        document_details_visible = _task11_open_details(
            relogin_page, filename
        )
        details_shot = rec.shot(
            relogin_page,
            "E2E-11-08_relogin_document_details",
            expected_state=("Document details", filename),
            target_text="Document details",
            distinct_from=("E2E-11-08_relogin_list",),
        )
        relogin_text = body_text(relogin_page)
        alerts_before_retry = _task11_alert_texts(relogin_page)
        retry_text = upload_ui(relogin_page, fixture) or ""
        fresh_duplicate_alert, duplicate_alerts = _task11_wait_for_fresh_alert(
            relogin_page,
            alerts_before_retry,
            duplicate_text,
        )
        state_after_relogin = _task11_state(env)
        ui_safe, leaks = _task11_safe_ui(
            immediate_text + upload_text + relogin_text + retry_text, env, marker
        )
        document = upload["document"] if upload else {}
        audit = upload["upload_audit"] if upload else []
        final_document_rows = [
            row for row in state_after_relogin["documents"]
            if row["filename"] == filename
        ]
        final_document = next(
            (
                row for row in final_document_rows
                if row["id"] == document.get("id")
            ),
            None,
        )
        final_hash_verification = (
            _task11_hash_verification(fixture, final_document)
            if final_document
            else None
        )
        final_upload_audits = [
            row for row in state_after_relogin["audit"]
            if row["action"] == AuditAction.DOCUMENT_UPLOAD.value
            and row["entity_id"] == document.get("id")
        ]
        source_hash = hashlib.sha256(fixture.read_bytes()).hexdigest()
        matching_physical_files = [
            row for row in state_after_relogin["physical_files"]
            if row["sha256"] == source_hash
        ]
        fault_log = _task11_log_text(env)
        browser_errors = [
            item for item in rec.console
            if item.get("type") in {"error", "pageerror"}
        ]
        browser_error_text = "\n".join(
            item.get("text", "") for item in browser_errors
        )
        checks = {
            "evidence_page_open": opened,
            "post_commit_warning_complete_and_not_success": (
                fresh_warning == warning_text
                and warning_visible
                and not success_visible
            ),
            "post_commit_test_witness_matches_database_id": bool(
                post_commit_witness
                and post_commit_witness.get("stage") == "post_commit_refresh"
                and post_commit_witness.get("outcome") == "injected"
                and post_commit_witness.get("document_id") == document.get("id")
            ),
            "exactly_one_document_and_upload_audit_committed": bool(
                upload
                and sum(
                    row["filename"] == filename
                    for row in state_before_relogin["documents"]
                ) == 1
                and len(audit) == 1
                and audit[0]["entity_type"] == "Document"
                and audit[0]["project_id"] == state_before_relogin["projects"].get("Project Alpha")
                and audit[0]["entity_id"] == document.get("id")
                and audit[0]["performed_by"] == actor_id
            ),
            "physical_file_and_source_stored_database_hashes_match": bool(
                document.get("file_exists")
                and document.get("path_is_safe")
                and document.get("physical_hash_matches")
                and upload.get("hash_verification", {}).get("verified")
            ),
            "immediate_evidence_list_visible": initial_visible,
            "logout_succeeded": logout_ok,
            "relogin_and_duplicate_retry_are_safe": (
                relogin_state == "dashboard"
                and project_selected
                and evidence_opened
                and list_summary_visible
                and document_details_visible
                and _task11_details_filename_visible(relogin_page, filename)
                and filename in relogin_text.lower()
                and fresh_duplicate_alert == duplicate_text
                and "document uploaded and processed" not in retry_text.lower()
                and len(final_document_rows) == 1
                and final_document is not None
                and final_document.get("file_exists")
                and final_document.get("path_is_safe")
                and final_document.get("physical_hash_matches")
                and bool(final_hash_verification and final_hash_verification["verified"])
                and len(final_upload_audits) == 1
                and final_upload_audits[0]["project_id"]
                == state_after_relogin["projects"].get("Project Alpha")
                and final_upload_audits[0]["entity_id"] == document.get("id")
                and final_upload_audits[0]["performed_by"] == actor_id
                and len(matching_physical_files) == 1
            ),
            "duplicate_retry_has_fresh_safe_message": (
                fresh_duplicate_alert == duplicate_text
            ),
            "internal_failure_details_not_disclosed": (
                _task11_internal_failure_details_check(
                    fault_log,
                    browser_error_text,
                    marker,
                    ui_safe,
                )
            ),
            "required_streamlit_log_exists": (
                True if fault_log is not None else "NOT VERIFIED"
            ),
            "no_ui_exception": (
                "traceback"
                not in (immediate_text + relogin_text + retry_text).lower()
                and "runtimeerror"
                not in (immediate_text + relogin_text + retry_text).lower()
            ),
        }
        _task11_record(
            rec,
            sid,
            (
                f"warning={warning_visible} persisted={bool(upload)} "
                f"logout={logout_ok} duplicate_retry={fresh_duplicate_alert == duplicate_text}"
            ),
            checks,
            [immediate_shot, relogin_list_shot, details_shot],
            {
                "leaks": leaks,
                "post_commit_witness": post_commit_witness,
                "alerts_before_upload": alerts_before_upload,
                "new_warning_alerts": warning_alerts,
                "alerts_before_duplicate_retry": alerts_before_retry,
                "new_duplicate_alerts": duplicate_alerts,
                "browser_errors": browser_errors,
                "upload_text_hint": upload_text[:200],
                "hash_verification": (
                    upload.get("hash_verification") if upload else None
                ),
                "post_relogin_hash_verification": final_hash_verification,
                "matching_physical_file_count": len(matching_physical_files),
                "screenshots_are_supplementary_not_pixel_assertions": True,
            },
        )
    except Exception as exc:
        rec.diag(step=sid, error=traceback.format_exc())
        record_outcome(rec, sid, SCENARIO_META[sid][0], "FAIL", type(exc).__name__, [], str(exc))

def scenario_stub(env, page, rec, sid, name, note="Not implemented in this stabilization slice"):
    try:
        s = rec.shot(page, f"{sid}_stub")
    except Exception:
        s = None
    record_outcome(rec, sid, name, "NOT VERIFIED", note, [s] if s else [], note)

SCENARIO_IMPL = {
    "E2E-01": scenario_e2e01,
    "E2E-02": scenario_e2e02,
    "E2E-03": scenario_e2e03,
    "E2E-04": scenario_e2e04,
    "E2E-05": scenario_e2e05,
    "E2E-06": scenario_e2e06,
    "E2E-07": scenario_e2e07,
    "E2E-08": scenario_e2e08,
    "E2E-09": scenario_e2e09,
    "E2E-10": scenario_e2e10,
    "E2E-11": scenario_e2e11,
    "E2E-12": scenario_e2e12,
    "E2E-11-01": scenario_task11_01,
    "E2E-11-02": scenario_task11_02,
    "E2E-11-03": scenario_task11_03,
    "E2E-11-04": scenario_task11_04,
    "E2E-11-05": scenario_task11_05,
    "E2E-11-06": scenario_task11_06,
    "E2E-11-07": scenario_task11_07,
    "E2E-11-08": scenario_task11_08,
    "MAP-01": scenario_map01,
}

ALL_SCENARIOS = ["E2E-01","E2E-02","E2E-03","E2E-04","E2E-05","E2E-06","E2E-07","E2E-08","E2E-09","E2E-10","E2E-11","E2E-12","MAP-01"]
GROUPS = dict(GROUP_SCENARIOS)
GROUPS.setdefault("mapping", ["MAP-01"])


def resolve_scenarios(group, scenario_filter=None):
    scenarios = GROUPS.get(group)
    if not scenarios:
        raise ValueError(f"Unknown group: {group}")
    if scenario_filter:
        scenarios = [scenario for scenario in scenarios if scenario in scenario_filter] or scenarios
    if group == "task11" and len(scenarios) != 1:
        raise ValueError("Run each TASK 11 browser scenario separately for isolated state.")
    return scenarios


def aggregate_run_status(results, required_scenarios, teardown_status):
    if any(result.get("status") == "FAIL" for result in results):
        return "FAIL"
    if teardown_status == "FAIL":
        return "FAIL"
    results_by_id = {
        result.get("id"): result.get("status")
        for result in results
        if result.get("id") in required_scenarios
    }
    if any(results_by_id.get(scenario) != "PASS" for scenario in required_scenarios):
        return "NOT VERIFIED"
    if teardown_status != "PASS":
        return "NOT VERIFIED"
    return "PASS"


def run_group(
    group,
    port,
    scenario_filter=None,
    run_id=None,
    allow_existing_metadata=False,
):
    scenarios = resolve_scenarios(group, scenario_filter)
    env = make_env(
        group,
        port,
        scenario=scenarios[0] if len(scenarios) == 1 else None,
        run_id=run_id,
        allow_existing_metadata=allow_existing_metadata,
    )
    rec = Recorder(env)
    env.results_json.write_text("[]", encoding="utf-8")
    rec.diag(
        event="start",
        group=group,
        run_id=run_id,
        scenarios=scenarios,
        db="runtime/e2e.db",
        upload="runtime/uploads",
        port=port,
    )
    srv = StreamlitProc(env)
    exit_code = 0
    streamlit_stopped = False
    port_closed = False

    try:
        setup_base_data(env, include_seed_doc=("E2E-07" in scenarios))
        if "E2E-11-03" in scenarios:
            _task11_inject_failed_extraction(env)
        if "E2E-11-04" in scenarios:
            _task11_inject_corrupt_pdf_witness(env)
        if "E2E-11-08" in scenarios:
            _task11_inject_post_commit_refresh_failure(env)
        srv.start()

        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                for sid in scenarios:
                    context = browser.new_context(viewport={"width": 1400, "height": 900})
                    page = context.new_page()
                    page.on(
                        "console",
                        lambda msg: rec.console.append(
                            {"type": msg.type, "text": redact(msg.text)}
                        ),
                    )
                    page.on(
                        "pageerror",
                        lambda err: rec.console.append(
                            {"type": "pageerror", "text": redact(str(err))}
                        ),
                    )
                    impl = SCENARIO_IMPL.get(sid)
                    try:
                        if impl:
                            impl(env, page, rec)
                        else:
                            scenario_stub(env, page, rec, sid, sid)
                    except Exception as scenario_error:
                        rec.diag(
                            step="scenario_exception",
                            scenario=sid,
                            error=traceback.format_exc(),
                        )
                        if not any(result.get("id") == sid for result in rec.results):
                            rec.record(
                                sid,
                                "FAIL",
                                "scenario exception",
                                [],
                                f"{type(scenario_error).__name__}: {scenario_error}",
                            )
                    finally:
                        try:
                            context.close()
                        except Exception as close_error:
                            rec.diag(
                                step="context_close",
                                scenario=sid,
                                error=type(close_error).__name__,
                            )
                            rec.record(
                                "TEARDOWN",
                                "FAIL",
                                "Browser context could not be closed.",
                                [],
                                type(close_error).__name__,
                            )
                    rec.flush()
            finally:
                try:
                    browser.close()
                except Exception as close_error:
                    rec.diag(step="browser_close", error=type(close_error).__name__)
                    rec.record(
                        "TEARDOWN",
                        "FAIL",
                        "Playwright browser could not be closed.",
                        [],
                        type(close_error).__name__,
                    )
    except Exception as run_error:
        rec.diag(event="run_exception", error=traceback.format_exc())
        rec.record(
            "EXEC",
            "FAIL",
            "harness exception",
            [],
            f"{type(run_error).__name__}: {run_error}",
        )
        exit_code = 2
    finally:
        try:
            streamlit_stopped = srv.stop()
            port_closed = wait_port_closed(port)
        except Exception as stop_error:
            rec.diag(event="teardown_error", error=type(stop_error).__name__)
        teardown_status = (
            "PASS"
            if streamlit_stopped
            and port_closed
            and not any(
                result.get("id") == "TEARDOWN" and result.get("status") == "FAIL"
                for result in rec.results
            )
            else "FAIL"
        )
        rec.diag(
            event="teardown",
            streamlit_stopped=streamlit_stopped,
            port_closed=port_closed,
            status=teardown_status,
        )
        rec.diag(event="end", snapshot=diagnostic_snapshot(env, "end"))
        if teardown_status == "FAIL":
            rec.record(
                "TEARDOWN",
                "FAIL",
                "Streamlit process, browser, or listening port teardown was not verified.",
                [],
                "teardown verification failed",
            )
            exit_code = 2
        rec.flush()

    overall = aggregate_run_status(rec.results, scenarios, teardown_status)
    counts = {
        status: sum(1 for result in rec.results if result["status"] == status)
        for status in ("PASS", "FAIL", "NOT VERIFIED", "NOT APPLICABLE")
    }
    summary = {
        "group": group,
        "overall": overall,
        "counts": counts,
        "results": rec.results,
        "run": {
            "scenario_ids": scenarios,
            "run_id": run_id,
            "port": port,
            "teardown_status": teardown_status,
        },
    }
    env.summary_json.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=True))
    if exit_code:
        return exit_code
    return 0 if overall == "PASS" else 1 if overall == "FAIL" else 2


def _run_supervised_process(command, timeout):
    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    process = subprocess.Popen(command, cwd=str(ROOT), creationflags=creationflags)
    try:
        return_code = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        return {
            "pid": process.pid,
            "exit_code": None,
            "observed_return_code": process.returncode,
            "termination": "TIMEOUT",
        }
    except KeyboardInterrupt:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        return {
            "pid": process.pid,
            "exit_code": None,
            "observed_return_code": process.returncode,
            "termination": "INTERRUPTED",
        }
    if return_code in (130, -2, 3221225786):
        termination = "INTERRUPTED"
    elif return_code < 0:
        termination = "FORCE_STOPPED"
    else:
        termination = "NORMAL"
    return {
        "pid": process.pid,
        "exit_code": return_code if termination == "NORMAL" else None,
        "observed_return_code": return_code,
        "termination": termination,
    }


def _write_json(path, value):
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def supervise_run(args, run_id):
    scenarios = resolve_scenarios(args.group, args.scenario)
    scenario_id = scenarios[0] if len(scenarios) == 1 else None
    out = STAB / "groups" / f"{args.group}__{run_id}"
    if scenario_id:
        out = out / "scenarios" / scenario_id
    out.mkdir(parents=True, exist_ok=False)
    metadata_path = out / "run_metadata.json"
    started_at = now_iso()
    metadata = {
        "schema_version": 1,
        "scenario_id": scenario_id,
        "scenario_ids": scenarios,
        "run_id": run_id,
        "port": args.port,
        "started_at": started_at,
        "finished_at": None,
        "exit_code": None,
        "exit_code_status": "NOT RECORDED",
        "process_termination": "RUNNING",
        "status": "RUNNING",
        "reason": None,
        "teardown_status": "NOT RECORDED",
        "paths": {
            "run_metadata_json": "run_metadata.json",
            "results_json": "results.json",
            "summary_json": "summary.json",
            "diagnostics_json": "diagnostics.json",
            "screenshots": "screenshots/",
            "streamlit_log": "logs/streamlit.log",
        },
    }
    _write_json(metadata_path, metadata)

    process_result = None
    startup_error = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as check_socket:
            check_socket.bind(("127.0.0.1", args.port))
        command = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--_worker",
            "--group",
            args.group,
            "--port",
            str(args.port),
            "--run-id",
            run_id,
        ]
        for scenario in args.scenario or []:
            command.extend(["--scenario", scenario])
        process_result = _run_supervised_process(command, RUN_TIMEOUT_SECONDS)
    except Exception as exc:
        startup_error = f"{type(exc).__name__}: {exc}"

    results_path = out / "results.json"
    diagnostics_path = out / "diagnostics.json"
    summary_path = out / "summary.json"
    if not results_path.exists():
        _write_json(results_path, [])
    if not diagnostics_path.exists():
        _write_json(
            diagnostics_path,
            {
                "console_errors": [],
                "diagnostics": [
                    {"event": "supervisor_failure", "reason": startup_error}
                ],
                "snapshot": None,
            },
        )
    results = json.loads(results_path.read_text(encoding="utf-8"))
    worker_summary = (
        json.loads(summary_path.read_text(encoding="utf-8"))
        if summary_path.exists()
        else {}
    )
    worker_run = worker_summary.get("run", {})
    teardown_status = worker_run.get("teardown_status", "NOT VERIFIED")
    if startup_error:
        status = "FAIL"
        reason = startup_error
        teardown_status = "NOT VERIFIED"
    elif process_result and process_result["termination"] in (
        "TIMEOUT",
        "INTERRUPTED",
        "FORCE_STOPPED",
    ):
        status = aggregate_run_status(results, scenarios, "NOT VERIFIED")
        if status != "FAIL":
            status = "NOT VERIFIED"
        reason = (
            "Worker timed out; its natural process exit code was not recorded."
            if process_result["termination"] == "TIMEOUT"
            else (
                "Worker was interrupted; its natural process exit code was not recorded."
                if process_result["termination"] == "INTERRUPTED"
                else "Worker was force-stopped; teardown and natural completion were not verified."
            )
        )
        teardown_status = "NOT VERIFIED"
    else:
        status = aggregate_run_status(results, scenarios, teardown_status)
        if process_result and process_result["exit_code"] != 0 and status != "FAIL":
            status = "FAIL"
        if status == "PASS":
            reason = None
        elif status == "FAIL":
            failed = next(
                (result for result in results if result.get("status") == "FAIL"),
                None,
            )
            reason = (
                failed.get("reason") or failed.get("actual")
                if failed
                else f"Worker exited with code {process_result['exit_code'] if process_result else 'NOT RECORDED'}."
            )
        else:
            reason = "One or more required scenario results or teardown records are missing."

    exit_code = process_result["exit_code"] if process_result else None
    metadata.update(
        {
            "finished_at": now_iso(),
            "exit_code": exit_code,
            "exit_code_status": "RECORDED" if exit_code is not None else "NOT RECORDED",
            "process_termination": (
                process_result["termination"] if process_result else "NOT STARTED"
            ),
            "process_id": process_result.get("pid") if process_result else None,
            "observed_return_code": (
                process_result.get("observed_return_code") if process_result else None
            ),
            "supervisor_exit_code": (
                exit_code
                if exit_code is not None
                else 2
            ),
            "status": status,
            "reason": redact(reason) if reason else None,
            "teardown_status": teardown_status,
        }
    )
    worker_summary.update(
        {
            "group": args.group,
            "overall": status,
            "results": results,
            "run": {
                **worker_run,
                "scenario_ids": scenarios,
                "run_id": run_id,
                "port": args.port,
                "exit_code": exit_code,
                "exit_code_status": metadata["exit_code_status"],
                "status": status,
                "teardown_status": teardown_status,
                "reason": metadata["reason"],
            },
        }
    )
    _write_json(summary_path, worker_summary)
    _write_json(metadata_path, metadata)
    if status == "PASS":
        return 0
    if status == "FAIL":
        return exit_code if exit_code not in (None, 0) else 1
    return 2


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", required=True, choices=list(GROUPS.keys()))
    ap.add_argument("--port", type=int, default=8610)
    ap.add_argument("--scenario", action="append")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--_worker", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    run_id = args.run_id
    if run_id is None:
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,80}", run_id) or ".." in run_id:
        raise ValueError("Run ID must be a safe path component.")
    if args.port < 1 or args.port > 65535:
        raise ValueError("Port must be between 1 and 65535.")
    if args._worker:
        return run_group(
            args.group,
            args.port,
            args.scenario,
            run_id=run_id,
            allow_existing_metadata=True,
        )
    return supervise_run(args, run_id)

if __name__ == "__main__":
    raise SystemExit(main())
