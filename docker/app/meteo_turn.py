"""
One Copernicus ERA5 request at a time.

Parallel jobs share a lock file: a job that has to download ERA5 data holds it
until the data of its scene has arrived, the others wait. Only the timing changes:
the files and the values Polymer reads are the same. The system releases the lock
when its process ends, however it ends.
"""
from __future__ import annotations

import os
from pathlib import Path

# Container-local on purpose: file locks on Windows / macOS bind mounts are unreliable.
LOCK_PATH = Path("/tmp/polymer_copernicus.lock")

# Lines in the job log, read by job_runner (without the word "meteo", which with a
# download line would make it believe that the job is still downloading).
WAITING = "[polymer_job] COPERNICUS_TURN waiting"
ACQUIRED = "[polymer_job] COPERNICUS_TURN acquired"


def _open_lock() -> int:
    """Read-only, so that a lock file created by another user (docker exec) works too."""
    try:
        return os.open(LOCK_PATH, os.O_RDONLY)
    except FileNotFoundError:
        return os.open(LOCK_PATH, os.O_RDONLY | os.O_CREAT, 0o644)


class Turn:
    """`with Turn() as turn:` ... `turn.take()` before the first download."""

    def __init__(self):
        self._fd = None

    def __enter__(self):
        return self

    def take(self) -> None:
        """Wait for this job's turn. Calling it again while holding it does nothing."""
        if self._fd is not None:
            return
        import fcntl

        fd = _open_lock()
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print(WAITING, flush=True)
                fcntl.flock(fd, fcntl.LOCK_EX)
                print(ACQUIRED, flush=True)
        except BaseException:  # cancelled while waiting
            os.close(fd)
            raise
        self._fd = fd

    def release(self) -> None:
        if self._fd is None:
            return
        import fcntl

        fd, self._fd = self._fd, None
        fcntl.flock(fd, fcntl.LOCK_UN)  # closing is not enough if a child process has a copy
        os.close(fd)

    def __exit__(self, *_exc):
        self.release()


def is_waiting(log_path) -> bool:
    """True when the job writing `log_path` is waiting for its turn."""
    try:
        text = Path(log_path).read_text(errors="replace")
    except OSError:
        return False
    return text.rfind(WAITING) > text.rfind(ACQUIRED)
