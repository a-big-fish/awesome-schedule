from unittest.mock import patch

import pytest

from app.windows_reload import supervise
from app.main import BASE_DIR, main


def test_normal_server_has_no_reload_supervisor():
    with patch("uvicorn.run") as run:
        main([])
    run.assert_called_once_with("app.main:app", host="127.0.0.1", port=8291,
                                reload=False, reload_dirs=None, timeout_graceful_shutdown=15)


def test_dev_server_watches_only_application_sources():
    with patch("app.main.sys.platform", "linux"), patch("uvicorn.run") as run:
        main(["--reload", "--port", "8292"])
    run.assert_called_once_with("app.main:app", host="127.0.0.1", port=8292,
                                reload=True, reload_dirs=[str(BASE_DIR)], timeout_graceful_shutdown=15)


def test_reload_worker_bounds_graceful_shutdown_for_long_lived_streams():
    from app import windows_reload

    with patch("uvicorn.Config") as config, patch("uvicorn.Server") as server, \
            patch.object(windows_reload, "Thread") as thread:
        server.return_value.started = True
        windows_reload._serve(8292, object())
    config.assert_called_once_with("app.main:app", host="127.0.0.1", port=8292,
                                   timeout_graceful_shutdown=15)
    server.return_value.run.assert_called_once_with()
    thread.return_value.start.assert_called_once_with()


def test_large_pages_are_gzip_compressed(tmp_path):
    from fastapi.testclient import TestClient
    from app.core.config import Settings
    from app.main import create_app

    settings = Settings(_env_file=None, app_mode="local", storage_backend="memory",
                        performance_db_path=str(tmp_path / "performance.sqlite3"),
                        log_dir=str(tmp_path / "logs"))
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.get("/my-schedule", headers={"Accept-Encoding": "gzip"})
        assert response.status_code == 200
        assert response.headers.get("content-encoding") == "gzip"


def test_startup_gate_fails_fast_while_metadata_warmup_runs(tmp_path):
    from fastapi.testclient import TestClient
    from app.core.config import Settings
    from app.main import create_app

    settings = Settings(_env_file=None, app_mode="local", storage_backend="memory",
                        performance_db_path=str(tmp_path / "performance.sqlite3"),
                        log_dir=str(tmp_path / "logs"))
    app = create_app(settings)
    with TestClient(app) as client:
        app.state.startup_ready = False
        response = client.get("/my-schedule", follow_redirects=False)
        assert response.status_code == 503
        assert response.headers.get("Retry-After") == "1"
        app.state.startup_ready = True


def test_reload_source_scan_ignores_directories_removed_during_scan(tmp_path, monkeypatch):
    from app import windows_reload

    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text("", encoding="utf-8")

    def walk(root, onerror=None):
        yield str(tmp_path / "app"), [], ["main.py"]
        if onerror:
            onerror(FileNotFoundError(2, "No such file or directory", str(tmp_path / "app" / "gone")))

    monkeypatch.setattr(windows_reload.os, "walk", walk)
    sources = windows_reload._sources(tmp_path)
    assert tmp_path / "app" / "main.py" in sources


def test_windows_reload_uses_private_control_channel():
    with patch("app.main.sys.platform", "win32"), patch("app.windows_reload.supervise") as supervise:
        main(["--reload"])
    supervise.assert_called_once_with(BASE_DIR, 8291)


@pytest.mark.parametrize("interrupted", [True, False])
def test_shutdown_closes_pipe_waits_and_never_respawns(tmp_path, interrupted):
    with patch("app.windows_reload.get_context") as context:
        ctx = context.return_value
        ctx.Pipe.return_value = (ctx.reader, ctx.writer)
        worker = ctx.Process.return_value
        if interrupted:
            worker.join.side_effect = [KeyboardInterrupt, None]
            supervise(tmp_path, 8291)
        else:
            worker.is_alive.return_value = False
            worker.exitcode = 3
            with pytest.raises(SystemExit) as stopped:
                supervise(tmp_path, 8291)
            assert stopped.value.code == 3
        worker.start.assert_called_once()
        ctx.writer.close.assert_called_once()
        worker.join.assert_called_with()
        worker.close.assert_called_once()
