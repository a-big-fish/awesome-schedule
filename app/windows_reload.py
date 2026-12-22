"""Windows development server. Never broadcast console Ctrl+C for a file change."""

import os
import sys
from multiprocessing import get_context
from pathlib import Path
from threading import Thread

GRACEFUL_SHUTDOWN_SECONDS = 15


def _sources(root: Path) -> dict[Path, int]:
    files = {}
    # A directory can disappear between scandir and stat while editors or build
    # tools replace files. Ignore that race instead of crashing the reloader.
    for directory, _, names in os.walk(root, onerror=lambda _: None):
        for name in names:
            if not name.endswith(".py"):
                continue
            path = Path(directory) / name
            try:
                files[path] = path.stat().st_mtime_ns
            except FileNotFoundError:  # A save may replace the file during this scan.
                continue
    return files


def supervise(root: Path, port: int) -> None:
    # Only the worker binds the port. EOF requests a graceful shutdown, including
    # when the supervisor disappears. Never restart a worker that exited on its own.
    ctx = get_context("spawn")
    try:
        while True:
            before = _sources(root)
            reader, writer = ctx.Pipe(duplex=False)
            worker = ctx.Process(target=_serve, args=(port, reader))
            worker.start()
            reader.close()
            try:
                while worker.is_alive():
                    worker.join(timeout=1)
                    if worker.is_alive() and _sources(root) != before:
                        break
                else:
                    raise SystemExit(worker.exitcode)
            finally:
                writer.close()
                worker.join()
                worker.close()
    except KeyboardInterrupt:
        pass
    finally:
        print(f"Stopping reloader process [{os.getpid()}]", file=sys.stderr, flush=True)


def _serve(port: int, reader) -> None:
    import uvicorn

    server = uvicorn.Server(uvicorn.Config("app.main:app", host="127.0.0.1", port=port,
                                           timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS))

    def watch_parent() -> None:
        try:
            reader.recv_bytes()
        except EOFError:
            server.should_exit = True
        finally:
            reader.close()

    Thread(target=watch_parent, name="reload-control", daemon=True).start()
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    if not server.started:
        raise SystemExit(1)
