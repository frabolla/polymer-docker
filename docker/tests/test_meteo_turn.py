"""Copernicus gets one ERA5 request at a time, also with parallel jobs."""
import os
import threading
import time
from datetime import datetime
from pathlib import Path

import pytest

import meteo_turn
import polymer_job as pj


@pytest.fixture(autouse=True)
def lock(tmp_path, monkeypatch):
    monkeypatch.setattr(meteo_turn, "LOCK_PATH", tmp_path / "copernicus.lock")


def test_second_job_waits_until_the_first_has_its_data(tmp_path, capsys):
    order = []

    def second():
        with meteo_turn.Turn() as turn:
            turn.take()
            order.append("second")

    with meteo_turn.Turn() as turn:
        turn.take()
        turn.take()  # holding it already
        thread = threading.Thread(target=second)
        thread.start()
        time.sleep(0.3)
        order.append("first done")
    thread.join(5)
    assert order == ["first done", "second"]
    out = capsys.readouterr().out
    assert out.index(meteo_turn.WAITING) < out.index(meteo_turn.ACQUIRED)


def test_a_failed_download_frees_the_turn():
    with pytest.raises(RuntimeError):
        with meteo_turn.Turn() as turn:
            turn.take()
            raise RuntimeError("rejected")
    with meteo_turn.Turn() as turn:
        turn.take()  # would hang if the lock were still held


def test_a_child_process_does_not_keep_the_turn():
    with meteo_turn.Turn() as turn:
        turn.take()
        copy = os.dup(turn._fd)  # what a forked worker inherits
    assert not _locked()
    os.close(copy)


def test_the_lock_file_of_another_user_is_enough():
    meteo_turn.LOCK_PATH.touch()
    meteo_turn.LOCK_PATH.chmod(0o444)
    with meteo_turn.Turn() as turn:
        turn.take()


def test_waiting_state_is_read_from_the_log(tmp_path):
    log = tmp_path / "job.log"
    log.write_text("start\n")
    assert not meteo_turn.is_waiting(log)
    log.write_text(f"{meteo_turn.WAITING}\n")
    assert meteo_turn.is_waiting(log)
    log.write_text(f"{meteo_turn.WAITING}\n{meteo_turn.ACQUIRED}\n")
    assert not meteo_turn.is_waiting(log)


class _FakeERA5:
    pattern = "%H.nc"

    def __init__(self, directory):
        self.directory = str(directory)
        self.held = []

    def download_era5(self, dt):
        target = Path(self.directory) / dt.strftime(self.pattern)
        self.held.append(_locked())
        target.write_text("data")
        return str(target)


def _locked() -> bool:
    import fcntl

    with open(meteo_turn.LOCK_PATH) as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def test_v4_provider_holds_the_turn_only_while_downloading(tmp_path):
    class Anc:
        ERA5 = _FakeERA5(tmp_path)

        def get(self, param, date):
            for hour in (10, 11):
                self.ERA5.download_era5(datetime(2025, 4, 8, hour))
            return param, _locked()

    anc = pj._one_era5_request_at_a_time(Anc())
    assert anc.get("ozone", None) == ("ozone", True)
    assert anc.ERA5.held == [True, True] and not _locked()
    assert anc.get("wind_speed", None) == ("wind_speed", False)  # cached: no waiting
