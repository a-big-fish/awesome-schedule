from unittest.mock import patch

import pytest

from app.windows_reload import supervise
from app.main import BASE_DIR, main


def test_normal_server_has_no_reload_supervisor():
    with patch("uvicorn.run") as run:
        main([])
    run.assert_called_once_with("app.main:app", host="127.0.0.1", port=8291,
                                reload=False, reload_dirs=None)


def test_dev_server_watches_only_application_sources():
    with patch("app.main.sys.platform", "linux"), patch("uvicorn.run") as run:
        main(["--reload", "--port", "8292"])
    run.assert_called_once_with("app.main:app", host="127.0.0.1", port=8292,
                                reload=True, reload_dirs=[str(BASE_DIR)])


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
