"""
Helpers for the process groups of the background jobs.

Every job is started with `start_new_session=True`, so its process group id is
the pid of its first process. The group can outlive that process (worker pools,
Dask workers), so liveness and signals are always checked on the whole group.
"""
from __future__ import annotations

import os
import signal
import time
from pathlib import Path


def _only_zombies(pgid: int) -> bool:
    """True when /proc shows members of `pgid` and every one of them has exited."""
    found = False
    try:
        entries = list(Path("/proc").iterdir())
    except OSError:
        return False
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:  # "pid (name) state ppid pgrp ..."
            fields = (entry / "stat").read_text().rsplit(")", 1)[1].split()
            if int(fields[2]) != pgid:
                continue
        except (OSError, IndexError, ValueError):
            continue
        if fields[0] not in ("Z", "X", "x"):
            return False
        found = True
    return found


def group_alive(pgid: int) -> bool:
    """True while some process of the group is still running (zombies do not count)."""
    try:
        os.killpg(pgid, 0)
    except OSError:
        return False
    return not _only_zombies(pgid)


def pid_reused(pid: int, *markers: bytes) -> bool:
    """
    True only when /proc shows that `pid` now runs something else (none of
    `markers` in its command line). A dead or zombie process is not "reused".
    """
    try:
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return False
    return bool(cmd) and not any(m in cmd for m in markers)


def _reap(pid: int) -> None:
    """Collect `pid` if it is our finished child, so its group can disappear."""
    try:
        os.waitpid(pid, os.WNOHANG)
    except Exception:
        pass


def wait_group(pid: int, timeout_s: float) -> bool:
    """Wait up to `timeout_s` for the group to be empty. True when it is."""
    for _ in range(max(1, int(timeout_s / 0.05))):
        _reap(pid)
        if not group_alive(pid):
            return True
        time.sleep(0.05)
    return False


def kill_group(pid: int, *markers: bytes, grace_s: float = 2.0) -> None:
    """
    Stop every process of the group led by `pid`: SIGTERM, then SIGKILL.

    Nothing is signalled if the pid was reused by an unrelated program, or for
    our own group.
    """
    if pid <= 1 or pid == os.getpgrp() or pid_reused(pid, *markers):
        return
    _reap(pid)
    if not group_alive(pid):
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pid, sig)
        except OSError:
            return
        if wait_group(pid, grace_s):
            return


def group_pss_kb(pgid: int) -> int | None:
    """Best-effort total Proportional Set Size (kB) of the processes in `pgid` (Linux)."""
    proc = Path("/proc")
    if not proc.is_dir():
        return None
    total_kb = 0
    seen = 0
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if os.getpgid(int(entry.name)) != pgid:
                continue
        except Exception:
            continue
        key = "Pss:"
        try:
            smaps = (entry / "smaps_rollup").read_text()
        except Exception:
            try:  # not readable on some kernels: resident size is close enough
                smaps, key = (entry / "status").read_text(), "VmRSS:"
            except Exception:
                continue
        for ln in smaps.splitlines():
            if ln.startswith(key):
                parts = ln.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    total_kb += int(parts[1])
                    seen += 1
                break
    return total_kb if seen else None
