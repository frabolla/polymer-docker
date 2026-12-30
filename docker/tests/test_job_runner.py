"""State-machine tests for job_runner, with the subprocess mocked out."""
import json
import time
from pathlib import Path

import pytest

import job_runner
import meteo_turn


@pytest.fixture
def runner(tmp_path, monkeypatch):
    job_runner.configure(tmp_path)
    alive: dict[int, bool] = {}
    next_pid = {"v": 424242}
    started = []

    class FakePopen:
        def __init__(self, argv, **kw):
            pid = next_pid["v"]
            next_pid["v"] += 1
            self.pid = pid
            self.argv = argv
            alive[pid] = True
            started.append(argv)

    monkeypatch.setattr(job_runner.subprocess, "Popen", FakePopen)
    monkeypatch.setattr(job_runner, "_pid_alive", lambda pid: alive.get(int(pid), False))
    monkeypatch.setattr(
        job_runner,
        "_kill_process_group",
        lambda pid: alive.__setitem__(int(pid), False),
    )

    def finish(run_id, rc, output=""):
        for cur in job_runner._read_active_unlocked():
            if cur.get("run_id") == run_id:
                alive[int(cur["pid"])] = False
        (job_runner.RUN_DIR / f"{run_id}.result.json").write_text(
            json.dumps({"run_id": run_id, "rc": rc, "output": output, "error": "" if rc == 0 else "boom"})
        )
        job_runner.poll()

    job_runner._runner_started = started
    job_runner._runner_alive = alive
    job_runner._runner_finish = finish
    return job_runner


def _cfg(name, **extra):
    return {"input": f"/data/input/{name}", "sensor": "auto", "fmt": "netcdf4", **extra}


def test_queue_runs_sequentially(runner):
    bid = runner.enqueue([_cfg("A"), _cfg("B")], version="1.0")
    st = runner.state()
    assert st["running"] and st["total_in_batch"] == 2 and st["queued"] == 1

    first = runner.state()["run_id"]
    runner._runner_finish(first, 0)

    st = runner.state()
    assert st["running"] and st["queued"] == 0  # second job started
    runner._runner_finish(st["run_id"], 1)

    assert not runner.state()["running"]
    hist = runner.read_history()
    assert len(hist) == 2
    assert {h["result"] for h in hist} == {"ok", "error (1)"}
    assert all(h["version"] == "1.0" and h["batch_id"] == bid for h in hist)


def test_cancel_clears_queue_and_records(runner):
    runner.enqueue([_cfg("A"), _cfg("B"), _cfg("C")])
    runner.cancel()
    assert not runner.state()["running"]
    assert runner.state()["queued"] == 0
    hist = runner.read_history()
    assert hist and hist[0]["result"].startswith("error")


def test_cancel_keeps_a_result_written_meanwhile(runner):
    runner.enqueue([_cfg("A")])
    rid = runner.state()["run_id"]
    # The job finished on its own just before Cancel was clicked.
    (job_runner.RUN_DIR / f"{rid}.result.json").write_text(
        json.dumps({"run_id": rid, "rc": 0, "output": "/data/output/A.nc", "error": ""})
    )
    runner.cancel()
    assert runner.read_history()[0]["result"] == "ok"


def test_lock_is_released_and_reentrant_across_uses(runner):
    for _ in range(3):
        with job_runner._Lock():
            pass
    runner.enqueue([_cfg("A")])  # would hang if a lock leaked
    assert runner.state()["running"]


def test_failed_cfgs_for_rerun(runner):
    bid = runner.enqueue([_cfg("A"), _cfg("B")])
    runner._runner_finish(runner.state()["run_id"], 1)   # A fails
    runner._runner_finish(runner.state()["run_id"], 0)   # B ok
    failed = runner.failed_cfgs(bid)
    assert [c["input"] for c in failed] == ["/data/input/A"]


def test_prune_keeps_recent(runner, monkeypatch):
    monkeypatch.setattr(job_runner, "KEEP_RUNS", 3)
    for i in range(8):
        (job_runner.RUN_DIR / f"r{i}.cfg.json").parent.mkdir(parents=True, exist_ok=True)
        (job_runner.RUN_DIR / f"r{i}.cfg.json").write_text("{}")
        (job_runner.RUN_DIR / f"r{i}.log").write_text("x")
    job_runner._prune()
    left = sorted(job_runner.RUN_DIR.glob("*.cfg.json"))
    assert len(left) == 3


def test_jobs_log_is_capped(runner, monkeypatch):
    monkeypatch.setattr(job_runner, "JOBS_LOG_MAX_LINES", 5)
    job_runner.JOBS_LOG.write_text("\n".join(f'{{"n":{i}}}' for i in range(50)) + "\n")
    job_runner._prune()
    assert len(job_runner.JOBS_LOG.read_text().splitlines()) == 5


def test_parallel_runs_multiple_jobs_concurrently(runner):
    bid = runner.enqueue([_cfg("A"), _cfg("B"), _cfg("C")], mode="parallel", max_workers=2)
    st = runner.state()
    assert st["running"]
    assert st["max_workers"] == 2
    assert len(st["active"]) == 2
    assert st["queued"] == 1
    assert [a["input_name"] for a in st["active"]] == ["A", "B"]

    first_id = st["active"][0]["run_id"]
    runner._runner_finish(first_id, 0, "/data/output/A.nc")

    st2 = runner.state()
    assert len(st2["active"]) == 2
    assert st2["queued"] == 0
    assert {a["input_name"] for a in st2["active"]} == {"B", "C"}

    for act in list(st2["active"]):
        runner._runner_finish(act["run_id"], 0)

    assert not runner.state()["running"]
    hist = runner.read_history()
    assert len(hist) == 3
    assert all(h["batch_id"] == bid and h["result"] == "ok" for h in hist)


def test_parallel_balances_cpu_cores(runner, monkeypatch):
    monkeypatch.setattr(job_runner.os, "cpu_count", lambda: 8)
    monkeypatch.setattr(
        job_runner, "system_resources",
        lambda: {"cpu_count": 8, "mem_total_mb": 16384, "mem_available_mb": 12000, "mem_total_gb": 16.0},
    )
    cfg_auto = _cfg("A", polymer_kwargs={"multiprocessing": -1})
    out = job_runner._prepare_cfg_for_slot(cfg_auto, max_workers=2)
    assert out["polymer_kwargs"]["multiprocessing"] == 4
    assert out["_balanced_from_mp"] == -1

    cfg_preserved = _cfg("B", balance_cores=False, polymer_kwargs={"multiprocessing": -1})
    out_preserved = job_runner._prepare_cfg_for_slot(cfg_preserved, max_workers=2)
    assert out_preserved["polymer_kwargs"]["multiprocessing"] == -1
    assert "_balanced_from_mp" not in out_preserved


def test_resource_settings_clamp_and_validate(runner, monkeypatch):
    monkeypatch.setattr(
        job_runner,
        "system_resources",
        lambda: {"cpu_count": 8, "mem_total_mb": 16384, "mem_available_mb": 12000, "mem_total_gb": 16.0},
    )
    rs0 = job_runner.get_resource_settings()
    assert rs0["max_cores"] == 8
    assert rs0["max_ram_gb"] == 16.0
    assert rs0["default_multiprocessing"] == 2

    with pytest.raises(ValueError):
        job_runner.set_resource_settings(max_cores=9)
    with pytest.raises(ValueError):
        job_runner.set_resource_settings(max_ram_gb=17.0)
    with pytest.raises(ValueError):
        job_runner.set_resource_settings(max_cores=3, default_multiprocessing=4)

    rs1 = job_runner.set_resource_settings(max_cores=4, max_ram_gb=8.0, default_multiprocessing=3)
    assert rs1["max_cores"] == 4
    assert rs1["max_ram_gb"] == 8.0
    assert rs1["default_multiprocessing"] == 3

    # Lowering max_cores clamps default_multiprocessing automatically.
    rs2 = job_runner.set_resource_settings(max_cores=2)
    assert rs2["default_multiprocessing"] == 2


def test_cancel_single_active_job_starts_next(runner):
    runner.enqueue([_cfg("A"), _cfg("B"), _cfg("C")], mode="parallel", max_workers=2)
    st = runner.state()
    rid_a = st["active"][0]["run_id"]
    rid_b = st["active"][1]["run_id"]
    rid_c = st["queue"][0]["run_id"]

    assert runner.cancel(rid_a) is True
    st2 = runner.state()
    assert len(st2["active"]) == 2
    assert st2["queued"] == 0
    assert {a["run_id"] for a in st2["active"]} == {rid_b, rid_c}

    hist = runner.read_history()
    assert len(hist) == 1
    assert hist[0]["run_id"] == rid_a
    assert hist[0]["error"] == "cancelled"


def test_cancel_single_queued_job(runner):
    runner.enqueue([_cfg("A"), _cfg("B"), _cfg("C")], mode="serial")
    st = runner.state()
    running_id = st["active"][0]["run_id"]
    queued_b = st["queue"][0]["run_id"]
    queued_c = st["queue"][1]["run_id"]

    assert runner.cancel(queued_b) is True
    st2 = runner.state()
    assert len(st2["active"]) == 1
    assert st2["active"][0]["run_id"] == running_id
    assert [q["run_id"] for q in st2["queue"]] == [queued_c]


def test_set_max_workers_starts_queued_jobs(runner):
    runner.enqueue([_cfg("A"), _cfg("B"), _cfg("C")], mode="serial")
    st = runner.state()
    assert len(st["active"]) == 1
    assert st["queued"] == 2
    assert st["max_workers"] == 1

    assert runner.set_max_workers(2) == 2
    st2 = runner.state()
    assert st2["max_workers"] == 2
    assert len(st2["active"]) == 2
    assert st2["queued"] == 1


def test_get_log_rejects_traversal(runner):
    secret = runner.OUTPUT_DIR / "secret.log"
    secret.write_text("top-secret")
    assert runner.get_log("../secret") == ""
    assert runner.get_log("../../etc/passwd") == ""

    runner.RUN_DIR.mkdir(parents=True, exist_ok=True)
    (runner.RUN_DIR / "abcd1234.log").write_text("hello log\n")
    assert "hello log" in runner.get_log("abcd1234")


def test_legacy_current_json_migration(runner):
    runner.RUN_DIR.mkdir(parents=True, exist_ok=True)
    legacy = {
        "run_id": "legacy01",
        "cfg": _cfg("LEGACY_PRODUCT"),
        "batch_id": "b1234567",
        "index": 1,
        "total": 1,
        "pid": 999999,
        "log": str(runner.RUN_DIR / "legacy01.log"),
        "result": str(runner.RUN_DIR / "legacy01.result.json"),
        "started": "2026-01-01T00:00:00",
        "started_ts": 1.0,
    }
    runner.LEGACY_CURRENT.write_text(json.dumps(legacy))
    runner._runner_alive[999999] = True

    st = runner.state()
    assert not runner.LEGACY_CURRENT.exists()
    assert runner.ACTIVE.exists()
    assert st["running"]
    assert len(st["active"]) == 1
    assert st["active"][0]["run_id"] == "legacy01"


def test_batch_progress_and_eta_serial(runner):
    runner.enqueue([_cfg("A"), _cfg("B"), _cfg("C")], mode="serial", max_workers=1)
    active = runner._read_active_unlocked()
    assert len(active) == 1
    Path(active[0]["log"]).write_text(
        "[polymer_job] BLOCKS_TOTAL 10\n"
        + "Processing block: 1\n" * 5
    )
    active[0]["started_ts"] = time.time() - 50
    runner._write_json(runner.ACTIVE, active)

    st = runner.state()
    bp = st["batch_progress"]
    assert bp["total_tasks"] == 3
    assert bp["completed_tasks"] == 0
    assert bp["active_tasks"] == 1
    assert bp["queued_tasks"] == 2
    assert bp["overall_pct"] > 0
    assert 45 <= st["active"][0]["eta_s"] <= 55
    assert 240 <= bp["batch_eta_s"] <= 260


def test_batch_progress_and_eta_parallel(runner):
    runner.enqueue(
        [_cfg("A"), _cfg("B"), _cfg("C"), _cfg("D")],
        mode="parallel",
        max_workers=2,
    )
    active = runner._read_active_unlocked()
    assert len(active) == 2
    now = time.time()
    for cur in active:
        cur["started_ts"] = now - 60
    runner._write_json(runner.ACTIVE, active)
    for cur in active:
        runner._runner_finish(cur["run_id"], 0)

    active2 = runner._read_active_unlocked()
    assert len(active2) == 2
    now2 = time.time()
    for cur in active2:
        cur["started_ts"] = now2 - 20
    runner._write_json(runner.ACTIVE, active2)

    st = runner.state()
    bp = st["batch_progress"]
    assert bp["completed_tasks"] == 2
    assert bp["active_tasks"] == 2
    assert bp["queued_tasks"] == 0
    assert bp["overall_pct"] > 50
    assert 35 <= bp["batch_eta_s"] <= 45
    for av in st["active"]:
        assert av["eta_estimated"] is True
        assert 35 <= av["eta_s"] <= 45


def test_get_job_config_and_protected_run_ids(runner):
    cfg = _cfg("OLCI_1")
    runner.enqueue([cfg, _cfg("OLCI_2")], mode="serial", max_workers=1)
    st = runner.state()
    active_rid = st["active"][0]["run_id"]
    queued_rid = st["queue"][0]["run_id"]

    assert runner.protected_run_ids() == {active_rid, queued_rid}
    assert runner.protected_batch_ids() == {st["active"][0]["batch_id"]}
    assert runner.get_job_config(active_rid)["input"] == "/data/input/OLCI_1"
    assert runner.get_job_config(queued_rid)["input"] == "/data/input/OLCI_2"
    assert runner.get_job_config("../bad") is None
    assert runner.get_job_config("deadbeef") is None


def test_meteo_download_phase_does_not_freeze_at_95_percent(runner):
    # Seed a short completed run in history so fallback_dur_s is small (~30s).
    runner.enqueue([_cfg("PREV")], mode="serial", max_workers=1)
    prev = runner._read_active_unlocked()[0]
    prev["started_ts"] = time.time() - 30
    runner._write_json(runner.ACTIVE, [prev])
    runner._runner_finish(prev["run_id"], 0)

    # Active run still downloading ERA5 after 120s must keep indeterminate progress.
    runner.enqueue([_cfg("PRISMA_NEXT")], mode="serial", max_workers=1)
    active = runner._read_active_unlocked()[0]
    active["started_ts"] = time.time() - 120
    runner._write_json(runner.ACTIVE, [active])
    Path(active["log"]).write_text(
        "Initializing PRISMA product of shape (1000, 1000)\n"
        "Download 2025-04-08 11:00:00 -> /data/ancillary/ERA5/2025/04/08/era5.nc\n"
        "status has been updated to accepted\n"
    )

    st = runner.state()
    av = st["active"][0]
    assert av["phase"] == "meteo"
    assert av["progress_pct"] is None
    assert av["eta_s"] is None
    assert st["batch_progress"]["overall_pct"] == 0.0
    assert st["batch_progress"]["batch_eta_s"] is None


def test_state_exposes_counts_and_kill_skips_dead_pid(tmp_path, monkeypatch):
    job_runner.configure(tmp_path)
    alive: dict[int, bool] = {}
    killed_pg: list[int] = []
    next_pid = {"v": 9001}

    class FakePopen:
        def __init__(self, argv, **kw):
            self.pid = next_pid["v"]
            next_pid["v"] += 1
            alive[self.pid] = True

    monkeypatch.setattr(job_runner.subprocess, "Popen", FakePopen)
    monkeypatch.setattr(job_runner, "_pid_alive", lambda pid: alive.get(int(pid), False))
    monkeypatch.setattr(job_runner.os, "getpgid", lambda pid: pid)
    group_members = {"left": False}

    def fake_killpg(pgid, sig):
        if not group_members["left"]:
            raise ProcessLookupError
        if sig:
            killed_pg.append(pgid)
            group_members["left"] = False

    monkeypatch.setattr(job_runner.os, "killpg", fake_killpg)

    job_runner.enqueue(
        [
            {"input": "/data/input/a.nc", "sensor": "OLCI", "fmt": "netcdf4"},
            {"input": "/data/input/b.nc", "sensor": "OLCI", "fmt": "netcdf4"},
        ],
        mode="serial",
    )
    st = job_runner.state()
    assert st["counts"] == {"running": 1, "queued": 1}

    # Nothing left in the group: nothing is signalled.
    alive[9001] = False
    job_runner._kill_process_group(9001)
    assert killed_pg == []

    # The first process exited but its workers are still there: they are stopped.
    group_members["left"] = True
    job_runner._kill_process_group(9001)
    assert killed_pg == [9001]


def test_poll_terminates_lingering_process_group_when_result_written_early(runner, monkeypatch):
    killed = []
    orig_kill = runner._kill_process_group

    def track_kill(pid):
        killed.append(int(pid))
        orig_kill(pid)

    monkeypatch.setattr(runner, "_kill_process_group", track_kill)
    monkeypatch.setattr(runner.time, "sleep", lambda _s: None)

    runner.enqueue([_cfg("RAM_HOG"), _cfg("NEXT")], mode="serial", max_workers=1)
    cur = runner._read_active_unlocked()[0]
    first_pid = int(cur["pid"])
    # Simulate RAM watchdog writing result.json while worker processes are still alive.
    Path(cur["result"]).write_text(
        json.dumps({"run_id": cur["run_id"], "rc": 1, "output": None, "error": "RAM exceeded"})
    )
    assert runner._runner_alive[first_pid] is True

    runner.poll()
    assert killed == [first_pid]
    assert runner._runner_alive[first_pid] is False
    st = runner.state()
    assert st["counts"] == {"running": 1, "queued": 0}
    assert st["active"][0]["input"] == "/data/input/NEXT"


def test_parallel_jobs_over_the_ram_limit_run_one_at_a_time(runner, monkeypatch):
    monkeypatch.setattr(job_runner.os, "cpu_count", lambda: 8)
    monkeypatch.setattr(job_runner.procgroup, "group_pss_kb", lambda pgid: 0)
    runner.set_resource_settings(max_ram_gb=4.0)
    runner.enqueue([_cfg("A"), _cfg("B")], mode="parallel", max_workers=2)
    assert runner.state()["counts"] == {"running": 2, "queued": 0}
    monkeypatch.setattr(job_runner.procgroup, "group_pss_kb", lambda pgid: 10**9)
    runner.poll()
    assert runner.state()["counts"] == {"running": 1, "queued": 1}
    assert runner._read_queue_unlocked()[0]["solo"] is True
    first = runner._read_active_unlocked()[0]["run_id"]
    runner._runner_finish(first, 0)
    assert runner.state()["counts"] == {"running": 1, "queued": 0}


def test_parallel_workers_never_exceed_the_configured_cores(runner, monkeypatch):
    monkeypatch.setattr(job_runner.os, "cpu_count", lambda: 8)
    runner.set_resource_settings(max_cores=2)
    runner.enqueue([_cfg(n) for n in "ABCD"], mode="parallel", max_workers=16)
    assert runner.get_max_workers() == 2
    assert runner.state()["counts"] == {"running": 2, "queued": 2}


def test_job_that_cannot_start_does_not_block_the_queue(runner, monkeypatch):
    real = job_runner._start

    def flaky(item, max_workers):
        if item["cfg"]["input"].endswith("A"):
            raise OSError("no space left")
        return real(item, max_workers)

    monkeypatch.setattr(job_runner, "_start", flaky)
    runner.enqueue([_cfg("A"), _cfg("B")], mode="serial")
    assert runner.state()["active"][0]["input"] == "/data/input/B"
    assert "no space left" in runner.read_history()[0]["error"]


def test_v5_progress_comes_from_the_write_stage(tmp_path):
    log = tmp_path / "job.log"
    log.write_text(
        "[polymer_job] BLOCKS_TOTAL unknown\nDownloading ERA5 meteo data\n", encoding="utf-8"
    )
    cur = {"run_id": "r1", "log": str(log), "cfg": {"input": "x", "sensor": "auto", "sensor_detected": "olci"},
           "started_ts": 0}
    view = job_runner._format_active(cur)
    assert view["phase"] == "meteo" and view["sensor"] == "olci"

    with log.open("a", encoding="utf-8") as fh:
        fh.write("(i) 15:51:58 Writing:/data/output/x.nc\n\r[####      ] | 10% Completed | 1.0s\r[########  ] | 42% Completed | 2.0s")
    view = job_runner._format_active(cur)
    assert view["phase"] == "processing" and view["progress_pct"] == 42.0


# ----------------------------------------------------------------- blocked jobs
@pytest.fixture
def watched(runner, monkeypatch):
    """A running job with a fake clock and fake activity counters."""
    fake = {"now": 1000.0, "cpu": 0.0, "moved": 0}
    monkeypatch.setattr(job_runner, "_clock", lambda: fake["now"])
    monkeypatch.setattr(job_runner.procgroup, "group_activity", lambda pgid: (fake["cpu"], fake["moved"]))
    runner.enqueue([_cfg("A")])
    log = Path(job_runner._read_active_unlocked()[0]["log"])

    def run_for(minutes, cpu_share=0.0, new_log_lines=False, bytes_per_s=0, bar_pct=None, step_s=60):
        for i in range(int(minutes * 60 / step_s)):
            fake["now"] += step_s
            fake["cpu"] += step_s * cpu_share
            fake["moved"] += step_s * bytes_per_s
            with log.open("a") as fh:
                if new_log_lines:
                    fh.write("WARNING retrying\n")
                if bar_pct is not None:
                    fh.write(f"\r[####      ] | {bar_pct(i)}% Completed | {i}.0s")
            job_runner.poll()
        return job_runner.state()["running"]

    job_runner.poll()
    return runner, log, run_for


def test_a_job_with_no_activity_is_stopped_with_an_error(watched):
    runner, log, run_for = watched
    assert run_for(14)
    assert not run_for(2)
    row = runner.read_history()[0]
    assert row["result"] == "error (1)" and "15" in row["error"]
    assert row["error"] in log.read_text()


def test_a_computing_or_logging_job_is_left_alone(watched):
    _runner, _log, run_for = watched
    assert run_for(60, cpu_share=0.5)
    assert run_for(60, new_log_lines=True)
    # Little CPU but much disk traffic: a computer short of RAM that is swapping.
    assert run_for(60, cpu_share=0.02, bytes_per_s=200_000)


def test_a_blocked_v5_computation_is_found_although_its_bar_is_redrawn(watched):
    runner, log, run_for = watched
    log.write_text("(i) 15:51:58 Writing:/data/output/x.nc\n")
    assert run_for(60, bar_pct=lambda i: i)
    # What a blocked job uses by itself (RAM check, bar) is not activity.
    assert not run_for(17, bar_pct=lambda i: 60, cpu_share=0.05, bytes_per_s=2_000)
    assert "15" in runner.read_history()[0]["error"]


def test_a_computer_that_was_asleep_does_not_stop_the_job(watched):
    _runner, _log, run_for = watched
    assert run_for(8 * 60, step_s=8 * 3600)


def test_a_job_that_hangs_after_its_own_error_keeps_it(watched):
    runner, log, run_for = watched
    result = Path(job_runner._read_active_unlocked()[0]["result"])
    result.write_text(json.dumps({"rc": 1, "output": None, "error": "the real reason"}))
    assert not run_for(17)
    assert runner.read_history()[0]["error"] == "the real reason"
    assert "ERROR" not in log.read_text()


def test_meteo_wait_stops_after_its_own_limit_despite_log_lines(watched):
    runner, log, run_for = watched
    log.write_text("Downloading /data/ancillary/ERA5/x.nc...\n")
    assert run_for(29, new_log_lines=True)
    assert not run_for(3, new_log_lines=True)
    assert "30" in runner.read_history()[0]["error"]


def test_a_request_in_the_copernicus_queue_gets_more_time(watched):
    runner, log, run_for = watched
    log.write_text(
        "Downloading /data/ancillary/ERA5/x.nc...\n2026-12-30 10:00:00,123 INFO Request ID is abc\n"
        "2026-12-30 10:00:01,123 INFO status has been updated to accepted\n"
    )
    assert run_for(119)
    assert not run_for(3)
    assert "Copernicus" in runner.read_history()[0]["error"]


def test_a_slow_meteo_download_is_left_alone(watched):
    _runner, log, run_for = watched
    log.write_text("Downloading /data/ancillary/METEO/x.nc...\n")
    assert run_for(60, bytes_per_s=50_000)


@pytest.mark.parametrize("statuses, expected", [
    ([], "queued"),
    (["accepted"], "queued"),
    (["accepted", "running"], "preparing"),
    (["accepted", "successful"], None),
])
def test_copernicus_queue_state_is_read_from_the_log(runner, statuses, expected):
    runner.enqueue([_cfg("A")])
    log = Path(job_runner._read_active_unlocked()[0]["log"])
    sent = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 600))
    log.write_text(
        "Downloading /data/ancillary/ERA5/x.nc...\n"
        f"{sent},123 INFO Request ID is abc\n"
        + "".join(f"{sent},456 INFO status has been updated to {s}\n" for s in statuses)
    )
    view = runner.state()["active"][0]
    assert view["phase"] == "meteo" and view["meteo_state"] == expected
    if expected:
        assert 590 <= view["meteo_wait_s"] <= 700


def test_a_job_waiting_for_its_copernicus_turn_is_not_stopped(watched):
    runner, log, run_for = watched
    log.write_text(f"{meteo_turn.WAITING}\n")
    assert run_for(5 * 60)
    view = runner.state()["active"][0]
    assert view["meteo_state"] == "turn" and view["phase"] == "meteo"
