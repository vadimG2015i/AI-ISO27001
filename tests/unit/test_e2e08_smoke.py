from unittest.mock import MagicMock, patch

from docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files import (
    RuntimeContext,
    streamlit_smoke,
)


def _ctx(tmp_path):
    return RuntimeContext(run_id="r", runtime_root=tmp_path / "rt", database_path=tmp_path / "rt" / "e.db",
                          upload_dir=tmp_path / "rt" / "uploads", log_dir=tmp_path / "rt" / "logs", port=1234)


def test_smoke_env_paths(tmp_path):
    ctx = _ctx(tmp_path)
    (tmp_path / "rt" / "uploads").mkdir(parents=True, exist_ok=True)
    (tmp_path / "rt" / "logs").mkdir(parents=True, exist_ok=True)
    with patch("docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files.harness") as h:
        h.StreamlitProc.return_value.start.return_value = None
        h.StreamlitProc.return_value.stop.return_value = None
        h.make_env.return_value = MagicMock()
        streamlit_smoke(ctx)
        env = h.make_env.return_value
        # paths assigned
        assert env.db_path == ctx.database_path
        assert env.upload_dir == ctx.upload_dir


def test_smoke_port_used(tmp_path):
    ctx = _ctx(tmp_path)
    (tmp_path / "rt" / "uploads").mkdir(parents=True, exist_ok=True)
    (tmp_path / "rt" / "logs").mkdir(parents=True, exist_ok=True)
    with patch("docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files.harness") as h:
        h.StreamlitProc.return_value.start.return_value = None
        h.StreamlitProc.return_value.stop.return_value = None
        h.make_env.return_value = MagicMock()
        streamlit_smoke(ctx)
        assert h.make_env.call_args.kwargs.get("port") == ctx.port or h.make_env.call_args.args[1] == ctx.port


def test_smoke_success(tmp_path):
    ctx = _ctx(tmp_path)
    (tmp_path / "rt" / "uploads").mkdir(parents=True, exist_ok=True)
    (tmp_path / "rt" / "logs").mkdir(parents=True, exist_ok=True)
    with patch("docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files.harness") as h:
        h.StreamlitProc.return_value.start.return_value = None
        h.StreamlitProc.return_value.stop.return_value = None
        h.make_env.return_value = MagicMock()
        res = streamlit_smoke(ctx)
        assert res["started"] is True


def test_smoke_timeout(tmp_path):
    ctx = _ctx(tmp_path)
    (tmp_path / "rt" / "uploads").mkdir(parents=True, exist_ok=True)
    (tmp_path / "rt" / "logs").mkdir(parents=True, exist_ok=True)
    with patch("docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files.harness") as h:
        h.StreamlitProc.return_value.start.side_effect = RuntimeError("timeout")
        h.StreamlitProc.return_value.stop.return_value = None
        h.make_env.return_value = MagicMock()
        res = streamlit_smoke(ctx)
        assert res["started"] is False


def test_smoke_stop_called(tmp_path):
    ctx = _ctx(tmp_path)
    (tmp_path / "rt" / "uploads").mkdir(parents=True, exist_ok=True)
    (tmp_path / "rt" / "logs").mkdir(parents=True, exist_ok=True)
    with patch("docs.reports.evidence_05_6b_e2e_stabilization.run_e2e08_invalid_files.harness") as h:
        h.StreamlitProc.return_value.start.return_value = None
        h.StreamlitProc.return_value.stop.return_value = None
        h.make_env.return_value = MagicMock()
        streamlit_smoke(ctx)
        h.StreamlitProc.return_value.stop.assert_called()
