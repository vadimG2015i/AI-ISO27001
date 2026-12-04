"""TASK 6.3.5 real Chromium/Streamlit browser QA.

The Streamlit process is started in a subprocess against an isolated SQLite
database. A test-only runner injects the deterministic ScriptedLLMClient into
``ui.automation_center._RUNTIME``; production composition and business logic
are unchanged. No live LLM, network, or production data is used.
"""

from __future__ import annotations

import base64
import io
import os
import socket
import subprocess
import sys
import textwrap
import time
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iso_assistant.constants import MembershipStatus, UserRole
from iso_assistant.db.connection import Base
from iso_assistant.db.models import (
    Document,
    Evidence,
    EvidenceSourceLocation,
    Finding,
    LocalUser,
    Project,
    ProjectMembership,
    SemanticAnalysisRun,
    WorkflowRun,
)
from iso_assistant.security.bootstrap import BootstrapService
from iso_assistant.security.password_hasher import PasswordHasher

ROOT = Path(__file__).resolve().parents[3]
ARTIFACT_DIR = ROOT / "docs" / "reports" / "task_6_3_5"
SCREENSHOT_DIR = ARTIFACT_DIR / "screenshots"
QUOTE = "Access control is enforced."
PASSWORD = "ChangeMe_123!"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_for_port(port: int, process: subprocess.Popen, timeout: float = 40.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            output = process.stdout.read() if process.stdout else ""
            raise RuntimeError(f"Streamlit exited early: {output}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return
        except OSError:
            time.sleep(0.2)
    raise TimeoutError(f"Streamlit did not listen on port {port}")


def _docx_bytes() -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading("Information Security Policy", level=1)
    doc.add_paragraph("Scope: all information assets.")
    doc.add_paragraph(QUOTE)
    doc.add_heading("Roles", level=2)
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Role"
    table.cell(0, 1).text = "Responsibility"
    table.cell(1, 0).text = "CISO"
    table.cell(1, 1).text = "Owns the ISMS"
    doc.add_paragraph("Политика управления доступом утверждена.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


_RUNNER = textwrap.dedent(
    """
    from __future__ import annotations

    import json

    from iso_assistant.analysis.analyzer_adapter import SemanticDocumentAnalyzer
    from iso_assistant.analysis.engine import SemanticAnalysisEngine
    from iso_assistant.analysis.profile import DEFAULT_ISO27001_PROFILE
    from iso_assistant.llm.contracts import LLMResponse
    from iso_assistant.runtime.composition import create_iso27001_runtime

    QUOTE = "Access control is enforced."


    class ScriptedLLMClient:
        def __init__(self) -> None:
            self.call_count = 0

        def complete(self, request):
            self.call_count += 1
            text = request.prompt.split("<<<DOCUMENT_TEXT\\n", 1)[-1].split(
                "DOCUMENT_TEXT>>>", 1
            )[0]
            idx = text.find(QUOTE)
            findings = []
            if idx >= 0:
                findings.append(
                    {
                        "category": "POTENTIAL_GAP",
                        "statement": f"Политика доступа: {QUOTE}",
                        "local_start_offset": idx,
                        "local_end_offset": idx + len(QUOTE),
                        "source_quote": QUOTE,
                        "justification": "The quote is present verbatim in the chunk.",
                        "requirement_refs": ["A.5.15"],
                        "confidence": 0.9,
                    }
                )
            payload = {
                "summary": "Deterministic browser QA summary.",
                "themes": ["access"],
                "findings": findings,
                "warnings": [],
            }
            return LLMResponse(
                text=json.dumps(payload),
                model=request.model,
                finish_reason="stop",
                provider="fake",
            )


    fake = ScriptedLLMClient()
    engine = SemanticAnalysisEngine(
        fake,
        DEFAULT_ISO27001_PROFILE,
        model="fake-model",
        temperature=0.0,
    )
    import ui.automation_center as automation_center

    automation_center._RUNTIME = create_iso27001_runtime(
        SemanticDocumentAnalyzer(engine)
    )

    from ui.auth import run_app

    run_app()
    """
)


@pytest.fixture()
def browser_env(tmp_path):
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "browser_journey.db"
    upload_dir = tmp_path / "uploads"
    export_dir = tmp_path / "exports"
    upload_dir.mkdir()
    export_dir.mkdir()

    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = session_factory()
    try:
        BootstrapService(db).bootstrap_admin(username="admin", password=PASSWORD)
        admin = db.query(LocalUser).filter(LocalUser.username == "admin").one()
        admin.must_change_password = False
        project = Project(
            name="Проверка интерфейса",
            organization_name="Синтетическая организация",
            scope_description="Изолированный проект для браузерной проверки.",
        )
        other_project = Project(
            name="Другой проект",
            organization_name="Синтетическая организация",
            scope_description="Проект без доступа для проверки изоляции.",
        )
        db.add_all([project, other_project])
        db.flush()
        db.add(
            ProjectMembership(
                user_id=admin.id,
                project_id=project.id,
                status=MembershipStatus.ACTIVE.value,
            )
        )
        hasher = PasswordHasher()
        for username, role in (
            ("analyst", UserRole.ANALYST),
            ("risk_owner", UserRole.RISK_OWNER),
            ("auditor", UserRole.AUDITOR),
        ):
            user = LocalUser(
                id=str(uuid.uuid4()),
                username=username,
                display_name=username.title(),
                global_role=role.value,
                auth_method="LOCAL_PASSWORD",
                is_active=True,
                password_hash=hasher.hash_password(PASSWORD),
                must_change_password=False,
            )
            db.add(user)
            db.flush()
            db.add(
                ProjectMembership(
                    user_id=user.id,
                    project_id=project.id,
                    status=MembershipStatus.ACTIVE.value,
                )
            )
        db.commit()
    finally:
        db.close()

    docx_path = tmp_path / "policy.docx"
    docx_path.write_bytes(_docx_bytes())
    runner_path = tmp_path / "browser_runner.py"
    runner_path.write_text(_RUNNER, encoding="utf-8")

    port = _free_port()
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    env["DATABASE_URL"] = f"sqlite:///{db_path}"
    env["UPLOAD_DIR"] = str(upload_dir)
    env["EXPORT_DIR"] = str(export_dir)
    log_path = ARTIFACT_DIR / "streamlit_debug.log"
    log_file = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(runner_path),
            "--server.port",
            str(port),
            "--server.headless",
            "true",
            "--browser.gatherUsageStats",
            "false",
        ],
        cwd=ROOT,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        _wait_for_port(port, process)
        yield {
            "url": f"http://127.0.0.1:{port}",
            "docx_path": docx_path,
            "export_dir": export_dir,
            "db_path": db_path,
        }
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        log_file.close()


def _new_page(browser, url: str):
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    errors: list[str] = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url, wait_until="domcontentloaded")
    return page, errors


def _login(page, username: str, password: str = PASSWORD) -> None:
    page.get_by_label("Username", exact=True).fill(username)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()


def _nav(page, label: str) -> None:
    page.get_by_test_id("stSidebar").locator("label", has_text=label).click()


def _automation_view(page, label: str) -> None:
    page.get_by_test_id("stMainBlockContainer").locator("label", has_text=label).click()


def _select_first(page, label: str) -> None:
    locator = page.get_by_label(label, exact=True)
    locator.click()
    locator.press("ArrowDown")
    locator.press("Enter")


def _shot(page, name: str) -> None:
    page.screenshot(path=str(SCREENSHOT_DIR / name), full_page=True)


def _assert_clean(page, errors: list[str]) -> None:
    content = page.content()
    assert "Traceback" not in content
    assert "Application error" not in content
    assert errors == []


def test_admin_full_browser_journey(browser_env):
    sync_api = pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import Error as PlaywrightError

    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except PlaywrightError as exc:
            pytest.skip(f"Playwright browser unavailable: {exc}")

        page, errors = _new_page(browser, browser_env["url"])
        try:
            _login(page, "admin")
            page.get_by_text("Project dashboard", exact=True).first.wait_for(
                timeout=30000
            )
            _shot(page, "01_dashboard.png")

            _nav(page, "Evidence")
            page.get_by_text("Evidence management", exact=True).first.wait_for(
                timeout=15000
            )
            page.locator('input[type="file"]').set_input_files(
                str(browser_env["docx_path"])
            )
            page.get_by_role("button", name="Upload document").click()
            page.get_by_text("Document details", exact=True).first.wait_for(
                timeout=30000
            )
            _shot(page, "02_evidence_upload.png")

            _nav(page, "Automation Center")
            page.get_by_text("Workflow catalogue", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_label("filename", exact=True).fill("policy.docx")
            encoded = base64.b64encode(browser_env["docx_path"].read_bytes()).decode()
            page.get_by_label("content_b64", exact=True).fill(encoded)
            page.get_by_role("button", name="Run workflow").click()
            page.get_by_text(
                "Workflow completed successfully.", exact=True
            ).first.wait_for(timeout=60000)
            _shot(page, "03_workflow_success.png")

            _automation_view(page, "History")
            page.get_by_text("Workflow history", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_role("button", name="View details").click()
            page.get_by_text("Execution details", exact=True).first.wait_for(
                timeout=15000
            )
            _shot(page, "04_run_detail.png")

            _automation_view(page, "Findings Review")
            page.get_by_text("Findings view", exact=True).first.wait_for(timeout=15000)
            page.get_by_role("button", name="View details").click()
            page.get_by_text("Finding details", exact=True).first.wait_for(
                timeout=15000
            )
            page.locator("label", has_text="I confirm this decision").click()
            page.get_by_role("button", name="Apply decision").click()
            page.get_by_text("Review history", exact=True).first.wait_for(timeout=15000)
            _shot(page, "05_finding_review.png")

            _automation_view(page, "Assessment Reports")
            page.get_by_text("Reports view", exact=True).first.wait_for(timeout=15000)
            _automation_view(page, "Generate")
            page.get_by_text("Generate assessment report", exact=True).first.wait_for(
                timeout=15000
            )
            generate_button = page.get_by_role("button", name="Generate report")
            generate_button.wait_for(timeout=15000)
            page.wait_for_timeout(1500)
            generate_button.click(force=True)
            page.get_by_text("Assessment report", exact=True).first.wait_for(
                timeout=60000
            )
            _shot(page, "06_report_detail.png")

            for fmt in ("PDF", "DOCX", "XLSX"):
                page.get_by_role("button", name=f"Export {fmt}").click()
                page.get_by_role("button", name=f"Download {fmt} v1").first.wait_for(
                    timeout=60000
                )
            _shot(page, "07_report_exports.png")

            exported = list(Path(browser_env["export_dir"]).iterdir())
            assert len(exported) >= 3
            pdf_path = next(p for p in exported if p.suffix.lower() == ".pdf")
            docx_path = next(p for p in exported if p.suffix.lower() == ".docx")
            xlsx_path = next(p for p in exported if p.suffix.lower() == ".xlsx")
            assert pdf_path.read_bytes().startswith(b"%PDF")
            from pypdf import PdfReader

            pdf_text = "\n".join(
                (page.extract_text() or "") for page in PdfReader(str(pdf_path)).pages
            )
            assert pdf_text.strip()
            from docx import Document

            docx_document = Document(str(docx_path))
            assert any(p.text.strip() for p in docx_document.paragraphs)
            from openpyxl import load_workbook

            workbook = load_workbook(str(xlsx_path), read_only=True)
            assert workbook.sheetnames
            workbook.close()

            _automation_view(page, "Risk Register")
            page.get_by_text("Risk view", exact=True).first.wait_for(timeout=15000)
            _automation_view(page, "Create")
            page.get_by_label("Title", exact=True).fill("Browser QA risk")
            page.get_by_label("Category", exact=True).fill("operational")
            page.get_by_label("Description", exact=True).fill("Synthetic browser risk.")
            page.get_by_role("button", name="Create risk").click()
            page.get_by_text("Risk detail", exact=True).first.wait_for(timeout=15000)
            _shot(page, "08_risk_created.png")

            _automation_view(page, "Assess & treat")
            page.get_by_text("Assess and treat", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_label("Likelihood (1-5)", exact=True).fill("3")
            page.get_by_label("Impact (1-5)", exact=True).fill("4")
            page.get_by_role("button", name="Assess risk").click()
            page.get_by_text("Status: ASSESSED", exact=False).first.wait_for(
                timeout=15000
            )
            page.get_by_label("Treatment plan", exact=True).fill(
                "Reduce likelihood by access review."
            )
            page.get_by_label(
                "Expected residual likelihood (optional)", exact=True
            ).fill("2")
            page.get_by_label("Expected residual impact (optional)", exact=True).fill(
                "3"
            )
            page.get_by_role("button", name="Save treatment plan").click()
            page.get_by_text("Status: TREATMENT_PLANNED", exact=False).first.wait_for(
                timeout=15000
            )
            page.get_by_role("button", name="Start treatment").click()
            page.get_by_text("Status: IN_PROGRESS", exact=False).first.wait_for(
                timeout=15000
            )
            page.get_by_role("button", name="Submit for review").click()
            page.get_by_text("Status: PENDING_REVIEW", exact=False).first.wait_for(
                timeout=15000
            )
            page.get_by_role("button", name="Record review").click()
            page.get_by_text("Status: TREATED", exact=False).first.wait_for(
                timeout=15000
            )
            page.get_by_label("Acceptance justification", exact=True).fill(
                "Accepted by business owner for browser QA."
            )
            page.get_by_role("button", name="Accept risk").click()
            page.get_by_text("Status: ACCEPTED", exact=False).first.wait_for(
                timeout=15000
            )
            _shot(page, "09_risk_accepted.png")

            _assert_clean(page, errors)
        finally:
            page.close()
            browser.close()


def test_persisted_document_browser_journey(browser_env):
    sync_api = pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import Error as PlaywrightError

    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except PlaywrightError as exc:
            pytest.skip(f"Playwright browser unavailable: {exc}")

        page, errors = _new_page(browser, browser_env["url"])
        try:
            _login(page, "admin")
            page.get_by_text("Project dashboard", exact=True).first.wait_for(
                timeout=30000
            )

            _nav(page, "Evidence")
            page.get_by_text("Evidence management", exact=True).first.wait_for(
                timeout=15000
            )
            page.locator('input[type="file"]').set_input_files(
                str(browser_env["docx_path"])
            )
            page.get_by_role("button", name="Upload document").click()
            page.get_by_text("Document details", exact=True).first.wait_for(
                timeout=30000
            )
            page.get_by_role("button", name="Open in Automation Center").click()
            page.get_by_text("Workflow catalogue", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_text(
                "Processing persisted document", exact=False
            ).first.wait_for(timeout=15000)
            _shot(page, "20_persisted_document_selected.png")

            page.get_by_label("filename", exact=True).fill("override.docx")
            page.get_by_label("content_b64", exact=True).fill("not-valid-base64")
            page.get_by_role("button", name="Run workflow").click()
            page.get_by_text(
                "Workflow completed successfully.", exact=True
            ).first.wait_for(timeout=60000)
            _shot(page, "21_persisted_document_success.png")

            _automation_view(page, "History")
            page.get_by_text("Workflow history", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_role("button", name="View details").click()
            page.get_by_text("Execution details", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_text(
                "Source document: policy.docx", exact=False
            ).first.wait_for(timeout=15000)
            _shot(page, "22_persisted_document_run_detail.png")

            _automation_view(page, "Findings Review")
            page.get_by_text("Findings view", exact=True).first.wait_for(timeout=15000)
            page.get_by_role("button", name="View details").click()
            page.get_by_text("Finding details", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_text("Document: policy.docx", exact=False).first.wait_for(
                timeout=15000
            )
            page.get_by_text("Workflow run:", exact=False).first.wait_for(timeout=15000)
            _shot(page, "23_persisted_document_finding.png")

            _automation_view(page, "Assessment Reports")
            page.get_by_text("Reports view", exact=True).first.wait_for(timeout=15000)
            _automation_view(page, "Generate")
            page.get_by_text("Generate assessment report", exact=True).first.wait_for(
                timeout=15000
            )
            generate_button = page.get_by_role("button", name="Generate report")
            generate_button.wait_for(timeout=15000)
            page.wait_for_timeout(1500)
            generate_button.click(force=True)
            page.get_by_text("Assessment report", exact=True).first.wait_for(
                timeout=60000
            )
            page.get_by_text("Documents analysed:", exact=False).first.wait_for(
                timeout=15000
            )
            _shot(page, "24_persisted_document_report.png")

            verify_engine = create_engine(f"sqlite:///{browser_env['db_path']}")
            VerifySession = sessionmaker(
                autocommit=False, autoflush=False, bind=verify_engine
            )
            with VerifySession() as db:
                document = db.query(Document).one()
                assert document.filename == "policy.docx"
                assert (
                    db.query(Document)
                    .filter(Document.filename == "override.docx")
                    .count()
                    == 0
                )
                analysis = db.query(SemanticAnalysisRun).one()
                assert analysis.document_id == document.id
                finding = db.query(Finding).one()
                assert finding.document_id == document.id
                assert finding.workflow_run_id == analysis.workflow_run_id
                evidence = db.query(Evidence).all()
                assert evidence
                assert all(e.document_id == document.id for e in evidence)
                locations = (
                    db.query(EvidenceSourceLocation)
                    .filter(
                        EvidenceSourceLocation.evidence_id.in_([e.id for e in evidence])
                    )
                    .all()
                )
                assert locations
                assert all(loc.document_id == document.id for loc in locations)
                run = db.get(WorkflowRun, analysis.workflow_run_id)
                assert run is not None
                assert run.project_id == document.project_id
            verify_engine.dispose()

            _assert_clean(page, errors)
        finally:
            page.close()
            browser.close()


def test_document_workspace_browser_journey(browser_env):
    sync_api = pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import Error as PlaywrightError

    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except PlaywrightError as exc:
            pytest.skip(f"Playwright browser unavailable: {exc}")

        page, errors = _new_page(browser, browser_env["url"])
        try:
            _login(page, "admin")
            page.get_by_text("Project dashboard", exact=True).first.wait_for(
                timeout=30000
            )

            _nav(page, "Evidence")
            page.get_by_text("Evidence management", exact=True).first.wait_for(
                timeout=15000
            )
            page.locator('input[type="file"]').set_input_files(
                str(browser_env["docx_path"])
            )
            page.get_by_role("button", name="Upload document").click()
            page.get_by_text("Document details", exact=True).first.wait_for(
                timeout=30000
            )
            page.get_by_role("button", name="Open in Automation Center").click()
            page.get_by_text("Workflow catalogue", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_role("button", name="Run workflow").click()
            page.get_by_text(
                "Workflow completed successfully.", exact=True
            ).first.wait_for(timeout=60000)

            _automation_view(page, "Assessment Reports")
            page.get_by_text("Reports view", exact=True).first.wait_for(timeout=15000)
            _automation_view(page, "Generate")
            page.get_by_text("Generate assessment report", exact=True).first.wait_for(
                timeout=15000
            )
            generate_button = page.get_by_role("button", name="Generate report")
            generate_button.wait_for(timeout=15000)
            page.wait_for_timeout(1500)
            generate_button.click(force=True)
            page.get_by_text("Assessment report", exact=True).first.wait_for(
                timeout=60000
            )
            page.get_by_role("button", name="Export PDF").click()
            page.get_by_role("button", name="Download PDF v1").wait_for(timeout=30000)

            _nav(page, "Evidence")
            page.get_by_text("Evidence management", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_text("Document details", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_role("button", name="Open document workspace").click()
            page.get_by_text("Document workspace", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_text("Processing history", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_text("Related risks", exact=True).first.wait_for(timeout=15000)
            page.get_by_text("Assessment reports", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_text("Workflow progress", exact=True).first.wait_for(
                timeout=15000
            )
            for stage in (
                "Document",
                "Processing",
                "Analysis",
                "Findings",
                "Review",
                "Risks",
                "Treatment",
                "Report",
                "Export",
            ):
                page.get_by_text(stage, exact=True).first.wait_for(
                    state="attached", timeout=15000
                )
            _shot(page, "30_document_workspace.png")

            page.get_by_role("button", name="Review findings").click()
            page.get_by_text("Finding details", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_text("Document: policy.docx", exact=False).first.wait_for(
                timeout=15000
            )
            _shot(page, "31_workspace_to_finding.png")

            _nav(page, "Document Workspace")
            page.get_by_text("Document workspace", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_text("Document: policy.docx", exact=False).first.wait_for(
                timeout=15000
            )
            page.get_by_text("Project:", exact=False).first.wait_for(
                state="attached", timeout=15000
            )
            _select_first(page, "Open report")
            page.get_by_role("button", name="Open report detail").click()
            page.get_by_text("Assessment report", exact=True).first.wait_for(
                timeout=15000
            )
            _shot(page, "32_workspace_to_report.png")

            _nav(page, "Document Workspace")
            page.get_by_text("Document workspace", exact=True).first.wait_for(
                timeout=15000
            )
            _select_first(page, "Open workflow run")
            page.get_by_role("button", name="Open run details").click()
            page.get_by_text("Execution details", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_text(
                "Source document: policy.docx", exact=False
            ).first.wait_for(timeout=15000)
            _shot(page, "33_workspace_to_run.png")

            _assert_clean(page, errors)
        finally:
            page.close()
            browser.close()


def test_document_workspace_read_only_browser_scenario(browser_env):
    sync_api = pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import Error as PlaywrightError

    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except PlaywrightError as exc:
            pytest.skip(f"Playwright browser unavailable: {exc}")

        page, errors = _new_page(browser, browser_env["url"])
        try:
            _login(page, "admin")
            page.get_by_text("Project dashboard", exact=True).first.wait_for(
                timeout=30000
            )
            _nav(page, "Evidence")
            page.locator('input[type="file"]').set_input_files(
                str(browser_env["docx_path"])
            )
            page.get_by_role("button", name="Upload document").click()
            page.get_by_text("Document details", exact=True).first.wait_for(
                timeout=30000
            )
            verify_engine = create_engine(f"sqlite:///{browser_env['db_path']}")
            VerifySession = sessionmaker(
                autocommit=False, autoflush=False, bind=verify_engine
            )
            with VerifySession() as db:
                auditor = (
                    db.query(LocalUser).filter(LocalUser.username == "auditor").one()
                )
                document = db.query(Document).one()
                membership = (
                    db.query(ProjectMembership)
                    .filter(
                        ProjectMembership.user_id == auditor.id,
                        ProjectMembership.project_id == document.project_id,
                    )
                    .one_or_none()
                )
                if membership is None:
                    db.add(
                        ProjectMembership(
                            user_id=auditor.id,
                            project_id=document.project_id,
                            status=MembershipStatus.ACTIVE.value,
                        )
                    )
                    db.commit()
            verify_engine.dispose()
            page.get_by_role("button", name="Log out").click()
            _login(page, "auditor")
            page.get_by_text("Project dashboard", exact=True).first.wait_for(
                timeout=30000
            )

            _nav(page, "Evidence")
            page.get_by_text("Evidence management", exact=True).first.wait_for(
                timeout=15000
            )
            _select_first(page, "View details for")
            page.get_by_text("Document details", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_role("button", name="Open document workspace").click()
            page.get_by_text("Document workspace", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_text("Workflow progress", exact=True).first.wait_for(
                timeout=15000
            )
            page.get_by_text(
                "This action is not available for your role.", exact=False
            ).first.wait_for(timeout=15000)
            assert page.get_by_role("button", name="Run analysis").count() == 0
            assert page.get_by_role("button", name="Generate report").count() == 0
            _shot(page, "40_read_only_workspace.png")
            _assert_clean(page, errors)
        finally:
            page.close()
            browser.close()


def test_rbac_and_negative_browser_scenarios(browser_env):
    sync_api = pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import Error as PlaywrightError

    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except PlaywrightError as exc:
            pytest.skip(f"Playwright browser unavailable: {exc}")

        try:
            invalid, invalid_errors = _new_page(browser, browser_env["url"])
            try:
                _login(invalid, "admin", "WrongPassword_1!")
                invalid.get_by_text(
                    "Authentication failed.", exact=False
                ).first.wait_for(timeout=15000)
                _shot(invalid, "10_invalid_login.png")
                _assert_clean(invalid, invalid_errors)
            finally:
                invalid.close()

            auditor, auditor_errors = _new_page(browser, browser_env["url"])
            try:
                _login(auditor, "auditor")
                auditor.get_by_text("Project dashboard", exact=True).first.wait_for(
                    timeout=30000
                )
                _nav(auditor, "Evidence")
                auditor.get_by_text("Evidence management", exact=True).first.wait_for(
                    timeout=15000
                )
                assert (
                    auditor.get_by_role("button", name="Upload document").count() == 0
                )
                auditor.get_by_text(
                    "Upload is not available for your current permissions.", exact=True
                ).first.wait_for(timeout=15000)
                _shot(auditor, "11_auditor_no_upload.png")

                _nav(auditor, "Automation Center")
                auditor.get_by_text("Workflow catalogue", exact=True).first.wait_for(
                    timeout=15000
                )
                _automation_view(auditor, "Risk Register")
                auditor.get_by_text("Risk view", exact=True).first.wait_for(
                    timeout=15000
                )
                _automation_view(auditor, "Create")
                auditor.get_by_label("Title", exact=True).fill("Denied risk")
                auditor.get_by_label("Category", exact=True).fill("operational")
                auditor.get_by_role("button", name="Create risk").click()
                auditor.get_by_text(
                    "You do not have access to the requested project or action.",
                    exact=True,
                ).first.wait_for(timeout=15000)
                _shot(auditor, "12_auditor_risk_denied.png")
                _assert_clean(auditor, auditor_errors)
            finally:
                auditor.close()

            analyst, analyst_errors = _new_page(browser, browser_env["url"])
            try:
                _login(analyst, "analyst")
                analyst.get_by_text("Project dashboard", exact=True).first.wait_for(
                    timeout=30000
                )
                _nav(analyst, "Automation Center")
                analyst.get_by_text("Workflow catalogue", exact=True).first.wait_for(
                    timeout=15000
                )
                analyst.get_by_label("filename", exact=True).fill("policy.docx")
                analyst.get_by_label("content_b64", exact=True).fill("not-valid-base64")
                run_button = analyst.get_by_role("button", name="Run workflow")
                run_button.wait_for(timeout=15000)
                analyst.wait_for_timeout(1000)
                run_button.click(force=True)
                analyst.get_by_text(
                    "Workflow failed: ValueError: Invalid base64 content: Only base64 data is allowed",
                    exact=True,
                ).first.wait_for(timeout=30000)
                _shot(analyst, "13_invalid_workflow_input.png")
                _assert_clean(analyst, analyst_errors)
            finally:
                analyst.close()
        finally:
            browser.close()
