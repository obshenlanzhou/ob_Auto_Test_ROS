"""Cross-process exclusive lock for one retrieval index directory.

Standard library only: POSIX ``fcntl.flock`` and Windows ``msvcrt.locking``.
The OS releases the lock when the owning process exits, so a killed builder
cannot leave a permanent stale lock. Callers exclude the same index directory
including different roots using the same cache.

Errors surface as ``RetrievalError("index_lock_*")`` so CLI/MCP users get a
stable code instead of a traceback. ``core`` is imported lazily: this module
can be imported during ``core`` import without a cycle.
"""
from __future__ import annotations

import errno
import os
import time
from contextlib import contextmanager
from pathlib import Path

LOCK_FILENAME = ".index.lock"
DEFAULT_LOCK_TIMEOUT = 30.0
_POLL_SECONDS = 0.05

if os.name == "nt":  # pragma: no cover - exercised only on native Windows
    import msvcrt

    def _try_lock(handle) -> bool:
        try:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                return False
            raise _error("index_lock_error", f"cannot lock index directory: {exc}") from exc

    def _unlock(handle) -> None:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _try_lock(handle) -> bool:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            return False
        except OSError as exc:
            raise _error("index_lock_error", f"cannot lock index directory: {exc}") from exc

    def _unlock(handle) -> None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


lock_path = lambda index_dir: Path(index_dir) / LOCK_FILENAME


def _error(code: str, message: str):
    from .core import RetrievalError
    return RetrievalError(code, message)


@contextmanager
def index_lock(index_dir: str | os.PathLike, timeout: float = DEFAULT_LOCK_TIMEOUT):
    """Hold an exclusive advisory lock for ``index_dir``; bounded wait.

    Raises ``index_lock_timeout`` if another process holds it past ``timeout``
    and ``index_lock_error`` if the lock file cannot be created/used.
    """
    path = lock_path(index_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(path, "a+b")
    except OSError as exc:
        raise _error("index_lock_error", f"index directory is not writable ({exc}): {path.parent}") from exc
    try:
        if os.name == "nt":
            try:
                if os.fstat(handle.fileno()).st_size == 0:
                    handle.write(b"\0")
                    handle.flush()
            except OSError as exc:
                raise _error("index_lock_error", f"cannot prepare lock byte: {exc}") from exc
        deadline = time.monotonic() + max(0.0, float(timeout))
        while not _try_lock(handle):
            if time.monotonic() >= deadline:
                raise _error(
                    "index_lock_timeout",
                    f"timed out after {timeout:.0f}s waiting for another index build in {path.parent}")
            time.sleep(_POLL_SECONDS)
        try:
            yield
        finally:
            try:
                _unlock(handle)
            except OSError:
                pass
    finally:
        handle.close()
