from __future__ import annotations

import hashlib
import importlib.util
import json
import socket
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[2]
STAB = ROOT / "docs" / "reports" / "evidence_05_6b_e2e_stabilization"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(STAB))

from sqlite_evidence import sqlite_snapshot_copy

from iso_assistant.extractors.base import DocumentExtractionError
from iso_assistant.extractors.pdf_extractor import PdfExtractor
from iso_assistant.security.file_validator import FileValidator

HARNESS_SPEC = importlib.util.spec_from_file_location(
    "task14_e2e_harness",
    STAB / "harness.py",
)
assert HARNESS_SPEC and HARNESS_SPEC.loader
harness = importlib.util.module_from_spec(HARNESS_SPEC)
sys.modules[HARNESS_SPEC.name] = harness
HARNESS_SPEC.loader.exec_module(harness)


class FakeLocator:
    def __init__(self, page, text="", exists=True, visible=True):
        self.page = page
        self.text = text
        self.exists = exists
        self.visible = visible
        self.generation = page.generation
        self.first = self
        self.last = self

    def inner_text(self, timeout=None):
        del timeout
        self._assert_fresh()
        return self.text or self.page.body

    def wait_for(self, state="visible", timeout=None):
        del timeout
        self._assert_fresh()
        if state == "visible":
            if not self.count() or not self.is_visible():
                raise TimeoutError(self.text or "Locator is not visible")
            if self.text and self.text.lower() not in self.page.body.lower():
                raise TimeoutError(self.text)
        elif state == "hidden" and self.count() and self.is_visible():
            raise TimeoutError(self.text or "Locator is not hidden")
        elif state == "attached" and not self.count():
            raise TimeoutError(self.text or "Locator is not attached")

    def count(self):
        return int(self.exists)

    def is_visible(self):
        return self.exists and self.visible

    def nth(self, index):
        if index == 0:
            return self
        return FakeLocator(self.page, self.text, exists=False, visible=False)

    def scroll_into_view_if_needed(self, timeout=None):
        del timeout
        self._assert_fresh()

    def bounding_box(self):
        self._assert_fresh()
        return {"x": 10, "y": 10, "width": 100, "height": 20}

    def screenshot(self, timeout=None):
        del timeout
        self._assert_fresh()
        self.page.element_screenshot_generation = self.page.generation
        return self.page.element_screenshot_data or b"element-image"

    def _assert_fresh(self):
        if self.generation != self.page.generation:
            raise RuntimeError("stale locator")


class FakePage:
    def __init__(
        self,
        body,
        next_body=None,
        screenshot_data=None,
        locator_states=None,
    ):
        self.body = body
        self.next_body = next_body
        self.generation = 0
        self.locator_states = locator_states or {}
        self.screenshot_data = screenshot_data
        self.screenshot_generation = None
        self.element_screenshot_data = None
        self.element_screenshot_generation = None
        self.target_generations = []
        self.viewport_size = {"width": 800, "height": 600}

    def locator(self, selector):
        exists, visible = self.locator_states.get(
            selector,
            (selector == "body", selector == "body"),
        )
        return FakeLocator(
            self,
            "",
            exists=exists,
            visible=visible,
        )

    def get_by_text(self, text, exact=False):
        self.target_generations.append(self.generation)
        del exact
        exists = text.lower() in self.body.lower()
        return SimpleNamespace(
            first=FakeLocator(self, text, exists=exists, visible=exists),
            last=FakeLocator(self, text, exists=exists, visible=exists),
        )

    def wait_for_timeout(self, milliseconds):
        del milliseconds
        if self.next_body is not None:
            self.body = self.next_body
            self.next_body = None
            self.generation += 1

    def screenshot(self, full_page, timeout):
        del full_page, timeout
        self.screenshot_generation = self.generation
        return self.screenshot_data or f"image:{self.body}".encode()


def _recorder(tmp_path, scenario="E2E-11-02"):
    out = tmp_path / "run"
    shots = out / "screenshots"
    shots.mkdir(parents=True)
    env = SimpleNamespace(out=out, shots=shots, scenario=scenario)
    return harness.Recorder(env)


def test_screenshot_waits_for_rerun_and_reacquires_target(tmp_path):
    recorder = _recorder(tmp_path)
    page = FakePage("Loading", next_body="Document details valid.pdf")

    path = recorder.shot(
        page,
        "E2E-11-02_details",
        expected_state=("Document details", "valid.pdf"),
        target_text="Document details",
    )

    assert (recorder.env.out / path).read_bytes() == b"image:Document details valid.pdf"
    assert page.screenshot_generation == 1
    assert page.target_generations[-1] == page.screenshot_generation


def test_element_screenshot_captures_the_reacquired_target(tmp_path):
    recorder = _recorder(tmp_path)
    selector = '[data-testid="stDataFrame"]'
    page = FakePage(
        "Evidence documents valid.pdf",
        locator_states={selector: (True, True)},
    )
    page.element_screenshot_data = b"table-only"

    path = recorder.shot(
        page,
        "E2E-11-02_list",
        expected_state=("Evidence documents", "valid.pdf"),
        target_selector=selector,
        element_only=True,
    )

    assert (recorder.env.out / path).read_bytes() == b"table-only"
    assert page.element_screenshot_generation == page.generation


@pytest.mark.parametrize(
    ("exists", "visible"),
    [(False, False), (True, False)],
)
def test_fake_locator_visible_wait_rejects_missing_or_hidden(exists, visible):
    page = FakePage("Evidence documents")
    locator = FakeLocator(page, "Evidence documents", exists, visible)

    with pytest.raises(TimeoutError):
        locator.wait_for(state="visible")

def test_task11_alert_delta_requires_a_new_exact_message():
    assert harness._task11_new_texts(
        ["Old warning", "Same message"],
        ["Old warning", "Same message", "Same message"],
    ) == ["Same message"]

def test_task11_missing_log_does_not_pass_disclosure_check():
    assert harness._task11_internal_failure_details_check(
        None, "", "TASK11_MARKER", True
    ) == "NOT VERIFIED"
    assert harness._task11_internal_failure_details_check(
        "safe log", "", "TASK11_MARKER", True
    ) is True
    assert harness._task11_internal_failure_details_check(
        "TASK11_MARKER", "", "TASK11_MARKER", True
    ) is False

def test_task11_witness_is_bound_to_run_and_filename(tmp_path):
    env = SimpleNamespace(
        runtime=tmp_path,
        run_id="run-unique",
    )
    witness_path = harness._task11_witness_path(env, "corrupt.pdf")
    witness_path.parent.mkdir(parents=True)
    witness_path.write_text(
        json.dumps(
            {
                "run_id": "run-unique",
                "filename": "corrupt.pdf",
                "stage": "extractor",
                "outcome": "raised",
                "error_type": "DocumentExtractionError",
            }
        ),
        encoding="utf-8",
    )

    witness = harness._task11_read_witness(env, "corrupt.pdf")

    assert witness["stage"] == "extractor"
    assert witness["outcome"] == "raised"
    assert harness._task11_checks_result(
        {"log": "NOT VERIFIED", "witness": True}
    ) == "NOT VERIFIED"
    env.run_id = "another-run"
    assert harness._task11_read_witness(env, "corrupt.pdf") is None

@pytest.mark.parametrize(
    "injector_name",
    [
        "_task11_inject_failed_extraction",
        "_task11_inject_corrupt_pdf_witness",
        "_task11_inject_post_commit_refresh_failure",
    ],
)
def test_task11_injector_source_is_valid_python(tmp_path, injector_name):
    runtime = tmp_path / injector_name
    runtime.mkdir()
    env = SimpleNamespace(runtime=runtime, run_id="run-unique")

    getattr(harness, injector_name)(env)

    source = (runtime / "sitecustomize.py").read_text(encoding="utf-8")
    compile(source, str(runtime / "sitecustomize.py"), "exec")

def test_corrupt_pdf_passes_signature_validation_then_fails_extraction():
    content = (
        b"%PDF-1.4\nCorrupted byte stream with missing xref and trailer tokens."
    )
    validation = FileValidator.validate_file("corrupt.pdf", content)

    assert validation.is_valid
    assert validation.file_extension == ".pdf"
    assert validation.detected_mime_type == "application/pdf"
    with pytest.raises(DocumentExtractionError):
        PdfExtractor().extract(content, "corrupt.pdf")

def test_generated_alpha_marker_is_extractable():
    marker = "TASK20_ALPHA_ONLY_MARKER_run-unique"
    content = harness.pdf_bytes("Alpha Isolation", marker)

    extracted = PdfExtractor().extract(content, "alpha_isolation.pdf")

    assert marker in extracted.raw_text

def test_element_screenshot_fails_for_missing_target_locator(tmp_path):
    recorder = _recorder(tmp_path)
    selector = '[data-testid="stDataFrame"]'
    page = FakePage(
        "Evidence documents valid.pdf",
        locator_states={selector: (False, False)},
    )

    with pytest.raises(TimeoutError, match="Locator is not visible"):
        recorder.shot(
            page,
            "E2E-11-02_missing_row",
            expected_state=("Evidence documents", "valid.pdf"),
            target_selector=selector,
            element_only=True,
        )

    assert not list(recorder.env.shots.iterdir())


def test_screenshot_fails_without_expected_state(tmp_path):
    recorder = _recorder(tmp_path)
    page = FakePage("Loading")

    with pytest.raises(TimeoutError, match="Expected UI state"):
        recorder.shot(
            page,
            "E2E-11-02_missing",
            expected_state="Document details",
            target_text="Document details",
            timeout=50,
        )

    assert not list(recorder.env.shots.iterdir())


def test_screenshot_rejects_an_unexpected_ui_state(tmp_path):
    recorder = _recorder(tmp_path)
    page = FakePage("Evidence documents Document details")

    with pytest.raises(RuntimeError, match="Unexpected UI state"):
        recorder.shot(
            page,
            "E2E-11-02_list",
            expected_state="Evidence documents",
            forbidden_state=("Document details",),
        )

    assert not list(recorder.env.shots.iterdir())


def test_screenshot_rejects_duplicate_images_for_distinct_states(tmp_path):
    recorder = _recorder(tmp_path)
    first = FakePage("Alpha", screenshot_data=b"same-image")
    second = FakePage("Beta", screenshot_data=b"same-image")
    recorder.shot(
        first,
        "E2E-11-07_alpha",
        expected_state="Alpha",
        target_text="Alpha",
    )

    with pytest.raises(RuntimeError, match="distinct UI states are identical"):
        recorder.shot(
            second,
            "E2E-11-07_beta",
            expected_state="Beta",
            target_text="Beta",
            distinct_from=("E2E-11-07_alpha",),
        )

    assert not (recorder.env.shots / "E2E-11-07_beta.png").exists()


def test_aggregate_requires_every_scenario_and_teardown():
    results = [{"id": "E2E-11-02", "status": "PASS"}]

    assert harness.aggregate_run_status(results, ["E2E-11-02"], "PASS") == "PASS"
    assert harness.aggregate_run_status(results, ["E2E-11-02", "E2E-11-03"], "PASS") == "NOT VERIFIED"
    assert harness.aggregate_run_status(results, ["E2E-11-02"], "FAIL") == "FAIL"
    assert harness.aggregate_run_status(
        [{"id": "E2E-11-02", "status": "FAIL"}],
        ["E2E-11-02"],
        "PASS",
    ) == "FAIL"


def test_make_env_refuses_to_reuse_existing_run_artifacts(tmp_path, monkeypatch):
    monkeypatch.setattr(harness, "STAB", tmp_path)
    out = (
        tmp_path
        / "groups"
        / "task11__task14-existing"
        / "scenarios"
        / "E2E-11-02"
    )
    out.mkdir(parents=True)
    existing = out / "results.json"
    existing.write_text('{"existing": true}', encoding="utf-8")

    with pytest.raises(FileExistsError, match="Run output cannot be used"):
        harness.make_env("task11", 8761, "E2E-11-02", "task14-existing")

    assert existing.read_text(encoding="utf-8") == '{"existing": true}'


def test_supervisor_persists_the_child_process_exit_code(tmp_path, monkeypatch):
    monkeypatch.setattr(harness, "STAB", tmp_path)
    run_id = "task14-exit-code"

    def fake_worker(command, timeout):
        del command, timeout
        out = (
            tmp_path
            / "groups"
            / f"task11__{run_id}"
            / "scenarios"
            / "E2E-11-02"
        )
        out.mkdir(parents=True, exist_ok=True)
        (out / "results.json").write_text(
            json.dumps([{"id": "E2E-11-02", "status": "PASS"}]),
            encoding="utf-8",
        )
        (out / "diagnostics.json").write_text(
            json.dumps({"diagnostics": []}),
            encoding="utf-8",
        )
        (out / "summary.json").write_text(
            json.dumps(
                {
                    "results": [{"id": "E2E-11-02", "status": "PASS"}],
                    "run": {"teardown_status": "PASS"},
                }
            ),
            encoding="utf-8",
        )
        return {
            "pid": 123,
            "exit_code": 7,
            "observed_return_code": 7,
            "termination": "NORMAL",
        }

    monkeypatch.setattr(harness, "_run_supervised_process", fake_worker)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as check_socket:
        check_socket.bind(("127.0.0.1", 0))
        port = check_socket.getsockname()[1]
    args = SimpleNamespace(
        group="task11",
        scenario=["E2E-11-02"],
        port=port,
    )

    assert harness.supervise_run(args, run_id) == 7
    out = tmp_path / "groups" / f"task11__{run_id}" / "scenarios" / "E2E-11-02"
    metadata = json.loads((out / "run_metadata.json").read_text(encoding="utf-8"))
    assert metadata["exit_code"] == 7
    assert metadata["exit_code_status"] == "RECORDED"
    assert metadata["status"] == "FAIL"
    assert metadata["scenario_id"] == "E2E-11-02"
    assert metadata["run_id"] == run_id
    assert metadata["port"] == port
    assert metadata["started_at"] and metadata["finished_at"]
    assert metadata["teardown_status"] == "PASS"
    assert metadata["paths"]["diagnostics_json"] == "diagnostics.json"


def test_worker_exception_and_timeout_are_not_recorded_as_success():
    exception_result = harness._run_supervised_process(
        [sys.executable, "-c", "raise RuntimeError('worker exception')"],
        timeout=5,
    )
    timeout_result = harness._run_supervised_process(
        [sys.executable, "-c", "import time; time.sleep(10)"],
        timeout=0.1,
    )

    assert exception_result["termination"] == "NORMAL"
    assert exception_result["exit_code"] != 0
    assert timeout_result["termination"] == "TIMEOUT"
    assert timeout_result["exit_code"] is None


def test_timeout_metadata_keeps_unknown_exit_code_unrecorded(tmp_path, monkeypatch):
    monkeypatch.setattr(harness, "STAB", tmp_path)
    monkeypatch.setattr(
        harness,
        "_run_supervised_process",
        lambda command, timeout: {
            "pid": 456,
            "exit_code": None,
            "observed_return_code": -15,
            "termination": "TIMEOUT",
        },
    )
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as check_socket:
        check_socket.bind(("127.0.0.1", 0))
        port = check_socket.getsockname()[1]
    args = SimpleNamespace(
        group="task11",
        scenario=["E2E-11-03"],
        port=port,
    )

    assert harness.supervise_run(args, "task14-timeout") == 2
    out = (
        tmp_path
        / "groups"
        / "task11__task14-timeout"
        / "scenarios"
        / "E2E-11-03"
    )
    metadata = json.loads((out / "run_metadata.json").read_text(encoding="utf-8"))
    assert metadata["exit_code"] is None
    assert metadata["exit_code_status"] == "NOT RECORDED"
    assert metadata["process_termination"] == "TIMEOUT"
    assert metadata["status"] == "NOT VERIFIED"


def test_hash_verification_retains_all_three_hashes(tmp_path):
    source = tmp_path / "source.pdf"
    source_bytes = b"evidence"
    source.write_bytes(source_bytes)
    digest = hashlib.sha256(source_bytes).hexdigest()

    verification = harness._task11_hash_verification(
        source,
        {
            "id": "document-1",
            "filename": source.name,
            "file_hash": digest,
            "file_size_bytes": len(source_bytes),
            "physical_sha256": digest,
            "physical_size_bytes": len(source_bytes),
        },
    )

    assert verification["source_file_sha256"] == digest
    assert verification["stored_file_sha256"] == digest
    assert verification["database_file_hash"] == digest
    assert verification["verified"] is True
    mismatch = harness._task11_hash_verification(
        source,
        {
            "id": "document-1",
            "filename": source.name,
            "file_hash": "0" * 64,
            "file_size_bytes": len(source_bytes),
            "physical_sha256": digest,
            "physical_size_bytes": len(source_bytes),
        },
    )
    assert mismatch["verified"] is False


def test_sqlite_snapshot_reads_wal_without_touching_source_files(tmp_path):
    source_db = tmp_path / "source.db"
    connection = sqlite3.connect(source_db)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA wal_autocheckpoint=0")
    connection.execute("CREATE TABLE evidence (value TEXT NOT NULL)")
    connection.commit()
    connection.execute("INSERT INTO evidence(value) VALUES ('visible-from-wal')")
    connection.commit()
    assert Path(f"{source_db}-wal").exists()

    before = {
        path.name: path.read_bytes()
        for path in tmp_path.iterdir()
        if path.is_file()
    }
    with sqlite_snapshot_copy(source_db) as snapshot:
        snapshot_connection = sqlite3.connect(snapshot)
        try:
            value = snapshot_connection.execute(
                "SELECT value FROM evidence"
            ).fetchone()[0]
        finally:
            snapshot_connection.close()
        with harness.read_db_session(source_db) as (_, db):
            orm_value = db.execute(
                text("SELECT value FROM evidence")
            ).scalar_one()
        during = {
            path.name: path.read_bytes()
            for path in tmp_path.iterdir()
            if path.is_file()
        }
        assert value == "visible-from-wal"
        assert orm_value == "visible-from-wal"
        assert during == before

    after = {
        path.name: path.read_bytes()
        for path in tmp_path.iterdir()
        if path.is_file()
    }
    assert after == before
    connection.close()
