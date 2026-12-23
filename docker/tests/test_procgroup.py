"""Process-group helpers, exercised on real (short-lived) processes."""
import os
import subprocess
import sys
import time

import pytest

import procgroup

pytestmark = pytest.mark.skipif(not hasattr(os, "killpg"), reason="POSIX only")


def _start_group(tmp_path, leader_waits: bool):
    """A session leader with one child that ignores SIGTERM."""
    ready = tmp_path / "ready"
    child = (
        "import signal,time,pathlib;signal.signal(signal.SIGTERM, signal.SIG_IGN);"
        f"pathlib.Path({str(ready)!r}).touch();time.sleep(60)"
    )
    leader = f"import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',{child!r}])"
    if leader_waits:
        leader += ";time.sleep(60)"
    proc = subprocess.Popen([sys.executable, "-c", leader], start_new_session=True)
    for _ in range(200):
        if ready.exists():
            return proc
        time.sleep(0.05)
    proc.kill()
    pytest.fail("child did not start")


@pytest.mark.parametrize("leader_waits", [True, False])
def test_kill_group_stops_workers(tmp_path, leader_waits):
    proc = _start_group(tmp_path, leader_waits)
    if not leader_waits:
        proc.wait(timeout=10)  # the leader is gone, its worker is still running
    assert procgroup.group_alive(proc.pid)
    procgroup.kill_group(proc.pid, b"python", b"Python", grace_s=0.5)
    assert procgroup.wait_group(proc.pid, 5.0)


def test_kill_group_never_signals_itself(monkeypatch):
    sent = []
    monkeypatch.setattr(procgroup.os, "killpg", lambda pgid, sig: sent.append(pgid))
    procgroup.kill_group(os.getpgrp())
    procgroup.kill_group(1)
    procgroup.kill_group(0)
    assert sent == []
