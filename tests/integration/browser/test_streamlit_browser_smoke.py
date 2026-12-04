import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from iso_assistant.constants import MembershipStatus
from iso_assistant.db.connection import Base
from iso_assistant.db.models import LocalUser, Project, ProjectMembership
from iso_assistant.security.bootstrap import BootstrapService

ROOT = Path(__file__).resolve().parents[3]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_for_port(port: int, process: subprocess.Popen, timeout: float = 30.0) -> None:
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


@pytest.fixture()
def streamlit_url(tmp_path):
    db_path = tmp_path / "browser.db"
    upload_dir = tmp_path / "uploads"
    export_dir = tmp_path / "exports"
    upload_dir.mkdir()
    export_dir.mkdir()

    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = session_factory()
    try:
        BootstrapService(db).bootstrap_admin(username="admin", password="ChangeMe_123!")
        admin = db.query(LocalUser).filter(LocalUser.username == "admin").one()
        admin.must_change_password = False
        project = Project(
            name="Проверка интерфейса",
            organization_name="Синтетическая организация",
            scope_description="Изолированный проект для браузерной проверки.",
        )
        db.add(project)
        db.flush()
        db.add(
            ProjectMembership(
                user_id=admin.id,
                project_id=project.id,
                status=MembershipStatus.ACTIVE.value,
            )
        )
        db.commit()
    finally:
        db.close()

    port = _free_port()
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    env["DATABASE_URL"] = f"sqlite:///{db_path}"
    env["UPLOAD_DIR"] = str(upload_dir)
    env["EXPORT_DIR"] = str(export_dir)
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(ROOT / "ui" / "app.py"),
            "--server.port",
            str(port),
            "--server.headless",
            "true",
            "--browser.gatherUsageStats",
            "false",
        ],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        _wait_for_port(port, process)
        yield f"http://127.0.0.1:{port}"
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def test_browser_smoke_all_modules(streamlit_url):
    sync_api = pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import Error as PlaywrightError

    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=True)
        except PlaywrightError as exc:
            pytest.skip(f"Playwright browser unavailable: {exc}")

        page_errors = []
        try:
            page = browser.new_page()
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.goto(streamlit_url, wait_until="domcontentloaded")
            page.get_by_label("Username", exact=True).fill("admin")
            page.get_by_label("Password", exact=True).fill("ChangeMe_123!")
            page.get_by_role("button", name="Sign in").click()

            page.get_by_text("Project dashboard", exact=True).wait_for(timeout=30000)
            page.get_by_test_id("stSidebar").locator("label", has_text="Automation Center").click()
            page.get_by_text("Workflows", exact=True).first.wait_for(timeout=15000)

            main = page.get_by_test_id("stMainBlockContainer")
            main.locator("label", has_text="Findings Review").click()
            page.get_by_text("Findings view", exact=True).first.wait_for(timeout=15000)

            main.locator("label", has_text="Assessment Reports").click()
            page.get_by_text("Reports view", exact=True).first.wait_for(timeout=15000)

            main.locator("label", has_text="Risk Register").click()
            page.get_by_text("Risk view", exact=True).first.wait_for(timeout=15000)

            content = page.content()
            assert "Traceback" not in content
            assert "Application error" not in content
            assert page_errors == []
        finally:
            browser.close()