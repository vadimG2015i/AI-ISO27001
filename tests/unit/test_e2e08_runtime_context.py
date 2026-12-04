

from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
    close_runtime_context,
    create_runtime_context,
)


def test_runtime_unique_root(tmp_path):
    c1 = create_runtime_context("r1", tmp_path)
    c2 = create_runtime_context("r2", tmp_path)
    assert c1.runtime_root != c2.runtime_root
    close_runtime_context(c1)
    close_runtime_context(c2)


def test_db_and_uploads_inside_root(tmp_path):
    c = create_runtime_context("r3", tmp_path)
    assert c.database_path.parent == c.runtime_root
    assert c.upload_dir.parent == c.runtime_root
    close_runtime_context(c)


def test_two_contexts_different_db(tmp_path):
    c1 = create_runtime_context("r4", tmp_path)
    c2 = create_runtime_context("r5", tmp_path)
    assert c1.database_path != c2.database_path
    close_runtime_context(c1)
    close_runtime_context(c2)


def test_two_contexts_different_upload(tmp_path):
    c1 = create_runtime_context("r6", tmp_path)
    c2 = create_runtime_context("r7", tmp_path)
    assert c1.upload_dir != c2.upload_dir
    close_runtime_context(c1)
    close_runtime_context(c2)


def test_port_allocation(tmp_path):
    c1 = create_runtime_context("r8", tmp_path)
    c2 = create_runtime_context("r9", tmp_path)
    assert c1.port != c2.port
    close_runtime_context(c1)
    close_runtime_context(c2)


def test_cleanup_isolation(tmp_path):
    c1 = create_runtime_context("r10", tmp_path)
    c2 = create_runtime_context("r11", tmp_path)
    (c1.upload_dir / "f.txt").write_text("x")
    close_runtime_context(c1)
    assert not c1.runtime_root.exists()
    assert c2.runtime_root.exists()
    close_runtime_context(c2)


def test_cleanup_closes_sessions(tmp_path):
    c = create_runtime_context("r12", tmp_path)
    class S:
        def __init__(self):
            self.closed = False
        def close(self):
            self.closed = True
    s = S()
    c.sessions.append(s)
    _SESSION_REGISTRY = None
    # register manually via module list
    from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
        _SESSION_REGISTRY as reg,
    )
    reg.append(s)
    close_runtime_context(c)
    assert s.closed is True


def test_repeated_cleanup_safe(tmp_path):
    c = create_runtime_context("r13", tmp_path)
    close_runtime_context(c)
    close_runtime_context(c)
