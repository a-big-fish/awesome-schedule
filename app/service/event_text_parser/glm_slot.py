"""Non-blocking single GLM slot shared by workers on the same host."""
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import gettempdir
from threading import Lock
from typing import Iterator


_LOCAL_SLOT = Lock()
_SLOT_FILE = Path(gettempdir()) / "awesome-schedule-glm-4-7-flash.lock"


@contextmanager
def try_glm_slot() -> Iterator[bool]:
    """Skip the remote call immediately if another local process owns the slot."""
    if not _LOCAL_SLOT.acquire(blocking=False):
        yield False
        return
    handle = None
    try:
        try:
            handle = _SLOT_FILE.open("a+b")
            handle.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
        else:
            yield True
    finally:
        if handle is not None:
            handle.close()
        _LOCAL_SLOT.release()
