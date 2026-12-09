"""Tests for system performance benchmark & core recommendation engine."""
import job_runner
import pytest

import benchmark
import i18n
import setup_status as status


def test_candidate_worker_counts():
    assert benchmark._candidate_worker_counts(1) == [1]
    assert benchmark._candidate_worker_counts(2) == [1, 2]
    assert benchmark._candidate_worker_counts(4) == [1, 2, 4]
    assert benchmark._candidate_worker_counts(6) == [1, 2, 4, 6]
    assert benchmark._candidate_worker_counts(10) == [1, 2, 4, 8]


def test_recommendations_ram_tiers_and_scaling_saturation():
    linear_scaling = [
        {"workers": 1, "elapsed_s": 0.80, "speedup": 1.0, "efficiency": 1.0},
        {"workers": 2, "elapsed_s": 0.42, "speedup": 1.9, "efficiency": 0.95},
        {"workers": 4, "elapsed_s": 0.23, "speedup": 3.5, "efficiency": 0.88},
        {"workers": 8, "elapsed_s": 0.14, "speedup": 5.8, "efficiency": 0.73},
    ]
    fast_disk = {"skipped": False, "write_mb_s": 400.0, "read_mb_s": 900.0, "slow": False}

    # 1. Low Docker RAM (< 7400 MB) must warn and force heavy scenes to multiprocessing=0.
    low = benchmark._compute_recommendations(
        cpu_count=8,
        mem_total_mb=5500,
        host_mem_total_mb=8192,
        scaling=linear_scaling,
        disk=fast_disk,
    )
    assert any(n["code"] == "low_docker_ram" for n in low["notes"])
    assert low["single_scene"]["heavy_mp"] == 0
    assert low["parallel_batch"]["max_workers"] == 1

    # 2. 8 GB Docker tier on 16 GB host: heavy sensors capped tighter than standard sensors.
    minimal = benchmark._compute_recommendations(
        cpu_count=10,
        mem_total_mb=7900,
        host_mem_total_mb=16384,
        scaling=linear_scaling,
        disk=fast_disk,
    )
    assert any(n["code"] == "minimal_docker_ram" for n in minimal["notes"])
    assert minimal["single_scene"]["heavy_mp"] < minimal["single_scene"]["standard_mp"]
    assert minimal["parallel_batch"]["max_workers"] <= 2

    # 3. 16+ GB Docker tier where 8 cores shows <15% gain over 4 cores: stops at best_k=4.
    saturated_scaling = [
        {"workers": 1, "elapsed_s": 0.80, "speedup": 1.0, "efficiency": 1.0},
        {"workers": 2, "elapsed_s": 0.42, "speedup": 1.9, "efficiency": 0.95},
        {"workers": 4, "elapsed_s": 0.24, "speedup": 3.3, "efficiency": 0.83},
        {"workers": 8, "elapsed_s": 0.23, "speedup": 3.45, "efficiency": 0.43},
    ]
    sat = benchmark._compute_recommendations(
        cpu_count=8,
        mem_total_mb=16384,
        host_mem_total_mb=16384,
        scaling=saturated_scaling,
        disk=fast_disk,
    )
    assert any(n["code"] == "scaling_saturated" for n in sat["notes"])
    assert sat["single_scene"]["cpu_cap"] == 4
    assert sat["single_scene"]["standard_mp"] <= 4

    # 4. Slow disk warns and throttles parallel concurrency.
    slow_disk = {"skipped": False, "write_mb_s": 22.0, "read_mb_s": 40.0, "slow": True}
    slow = benchmark._compute_recommendations(
        cpu_count=8,
        mem_total_mb=24576,
        host_mem_total_mb=32768,
        scaling=linear_scaling,
        disk=slow_disk,
    )
    assert any(n["code"] == "slow_disk" for n in slow["notes"])
    assert slow["parallel_batch"]["max_workers"] <= 2

    # 5. All emitted note codes have EN/IT translations in i18n.
    for bundle in (low, minimal, sat, slow):
        for note in bundle["notes"]:
            key = f"ui.bench.note_{note['code']}"
            assert key in i18n._STRINGS, f"Missing i18n key {key}"


def test_measure_disk_io_cleans_up_and_handles_low_space(tmp_path, monkeypatch):
    monkeypatch.setattr(status, "free_space_mb", lambda _p: 5000.0)
    res = benchmark._measure_disk_io(tmp_path, size_mb=1)
    assert res["skipped"] is False
    assert res["write_mb_s"] > 0 and res["read_mb_s"] > 0
    assert list(tmp_path.glob(".polymer_io_bench_*")) == []

    monkeypatch.setattr(status, "free_space_mb", lambda _p: 20.0)
    skipped = benchmark._measure_disk_io(tmp_path, size_mb=16)
    assert skipped["skipped"] is True
    assert skipped["reason"] == "low_free_space"


def test_run_benchmark_persists_and_tracks_staleness(tmp_path, monkeypatch):
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    job_runner.configure(out_dir)

    state = {"cpus": 2, "mem": 8192}
    monkeypatch.setattr(
        job_runner,
        "system_resources",
        lambda: {
            "cpu_count": state["cpus"],
            "mem_total_mb": state["mem"],
            "mem_available_mb": 6000,
            "mem_total_gb": round(state["mem"] / 1024.0, 1),
            "host_mem_total_mb": 16384,
            "host_mem_total_gb": 16.0,
            "docker_ram_status": "minimal",
            "host_ram_status": "optimal",
        },
    )

    assert "benchmark.json" in status._PROTECTED_RUN_FILES
    assert benchmark.get_cached() is None

    res = benchmark.run_benchmark(io_size_mb=1)
    assert res["schema_version"] == benchmark.SCHEMA_VERSION
    assert res["stale"] is False
    assert res["system"]["cpu_count"] == 2
    assert [pt["workers"] for pt in res["compute"]["scaling"]] == [1, 2]
    assert (job_runner.RUN_DIR / "benchmark.json").is_file()

    cached = benchmark.get_cached()
    assert cached is not None
    assert cached["stale"] is False

    # Changing container CPU/RAM limits marks persisted benchmark as stale.
    state["mem"] = 16384
    stale_cached = benchmark.get_cached()
    assert stale_cached is not None
    assert stale_cached["stale"] is True


def test_run_benchmark_rejects_concurrent_run_or_active_jobs(monkeypatch):
    assert benchmark._BENCH_LOCK.acquire(blocking=False)
    try:
        with pytest.raises(benchmark.BenchmarkBusyError):
            benchmark.run_benchmark(io_size_mb=1)
    finally:
        benchmark._BENCH_LOCK.release()

    monkeypatch.setattr(job_runner, "has_active_jobs", lambda: True)
    with pytest.raises(benchmark.BenchmarkBusyError, match="active or queued"):
        benchmark.run_benchmark(io_size_mb=1)


def test_single_thread_blas_env_restores_previous_values(monkeypatch):
    monkeypatch.setenv("OMP_NUM_THREADS", "4")
    monkeypatch.delenv("OPENBLAS_NUM_THREADS", raising=False)
    prev = benchmark._single_thread_blas_env()
    try:
        assert benchmark.os.environ["OMP_NUM_THREADS"] == "1"
        assert benchmark.os.environ["OPENBLAS_NUM_THREADS"] == "1"
    finally:
        benchmark._restore_blas_env(prev)
    assert benchmark.os.environ["OMP_NUM_THREADS"] == "4"
    assert "OPENBLAS_NUM_THREADS" not in benchmark.os.environ
