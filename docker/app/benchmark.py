"""
Lightweight system performance benchmark and core-count advisor for Polymer GUI.

Runs inside the container (2-4 seconds total) with zero external satellite files:
  A. Reads effective container CPU quota, container RAM, and forwarded host RAM.
  B. Measures single-core compute throughput using Polymer's Cython Nelder-Mead
     kernel when available (falling back to a pure-NumPy spectral optimization
     kernel in test/pure-Python environments).
  C. Measures multi-core parallel speedup across worker counts and records actual
     per-worker physical memory (PSS via /proc/<pid>/smaps_rollup, RSS fallback).
  D. Measures sequential write/read disk throughput on the output directory.

Persists results to `<OUTPUT_DIR>/_run/benchmark.json` so recommendations remain
visible across browser reloads and detect if Docker RAM/CPU limits changed.
"""
from __future__ import annotations

import multiprocessing as mp
import os
import platform
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np


SCHEMA_VERSION = 1

# Conservative Polymer runtime memory constants (MiB) calibrated against real
# single-scene runs inside Linux containers:
#   - Standard scenes (OLCI/MODIS/VIIRS): ~600 MiB base + ~450 MiB per worker subprocess
#   - Dense high-res scenes (MSI 10m / PRISMA / v5): ~2400 MiB base scene buffer + ~1100 MiB per worker
BASE_PROCESS_RAM_MB = 600.0
STANDARD_WORKER_RAM_MB = 450.0
HEAVY_BASE_RAM_MB = 2400.0
HEAVY_WORKER_RAM_MB = 1100.0

# Keep 20% container RAM headroom for OS/page-cache/FastAPI GUI/temporary spikes.
USABLE_RAM_FRACTION = 0.80

# Stop recommending extra worker cores once marginal speedup drops below 15%.
MIN_MARGINAL_GAIN = 0.15

# Default temporary I/O benchmark file size (16 MiB keeps test fast ~0.1-0.4s).
DEFAULT_IO_SIZE_MB = 16

_BENCH_LOCK = threading.Lock()
_JOB_GATE = threading.Lock()  # queuing a job and starting a benchmark exclude each other
# A worker killed by the kernel would otherwise leave the pool waiting forever.
_POOL_TIMEOUT_S = 120.0
_BLAS_THREAD_VARS = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)
_WORKER_BARRIER: Any = None
_WORKER_NM_TEST: Any = None


class BenchmarkBusyError(RuntimeError):
    """Raised when a performance benchmark is already running or Polymer jobs are active."""


def is_running() -> bool:
    """Return True while a performance benchmark is actively executing."""
    return _BENCH_LOCK.locked()


def _read_proc_mem_mb(pid: int) -> float | None:
    """Best-effort physical memory (MiB) for `pid` via /proc/<pid>/smaps_rollup or status."""
    smaps = Path(f"/proc/{pid}/smaps_rollup")
    try:
        for line in smaps.read_text().splitlines():
            if line.startswith("Pss:"):
                kb = int(line.split()[1])
                return round(kb / 1024.0, 1)
    except Exception:
        pass
    status_file = Path(f"/proc/{pid}/status")
    try:
        for line in status_file.read_text().splitlines():
            if line.startswith("VmRSS:"):
                kb = int(line.split()[1])
                return round(kb / 1024.0, 1)
    except Exception:
        pass
    return None


def _self_rss_mb() -> float | None:
    """Fallback physical memory for the current worker process."""
    val = _read_proc_mem_mb(os.getpid())
    if val is not None:
        return val
    try:
        import resource

        ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # macOS reports bytes, Linux reports KiB
        div = (1024.0 * 1024.0) if platform.system() == "Darwin" else 1024.0
        return round(ru / div, 1)
    except Exception:
        return None


def _detect_engine() -> str:
    try:
        import polymer.neldermead  # noqa: F401

        return "polymer_cython"
    except Exception:
        return "numpy_kernel"


def _load_nm_test() -> Any:
    global _WORKER_NM_TEST
    if _WORKER_NM_TEST is not None:
        return _WORKER_NM_TEST
    from polymer.neldermead import test as nm_test

    _WORKER_NM_TEST = nm_test
    return nm_test


def _init_pool_worker(engine: str, barrier: Any) -> None:
    """Initializer run once by every spawned worker before taking tasks."""
    global _WORKER_BARRIER
    _WORKER_BARRIER = barrier
    if engine == "polymer_cython":
        try:
            _load_nm_test()
        except Exception:
            pass


def _run_compute_chunk(args: tuple[int, int, str]) -> dict[str, Any]:
    """
    Worker unit: run `iterations` optimization + spectral reflectance math passes.

    Kept at module top-level with zero FastAPI imports so spawned worker
    processes start fast and record clean per-worker memory footprints.
    """
    seed, iterations, engine = args
    rng = np.random.default_rng(seed)

    # Simulate an 8-band water reflectance + atmospheric polynomial inversion block.
    wav = np.array([412.5, 442.5, 490.0, 510.0, 560.0, 620.0, 665.0, 865.0], dtype=np.float32)
    basis = np.vstack([
        np.power(wav / 550.0, 0.0),
        np.power(wav / 550.0, -1.0),
        np.power(wav / 550.0, -4.0),
    ]).astype(np.float32)  # (3, 8)
    pinv_basis = np.linalg.pinv(basis.T)  # (3, 8)
    r_toa = rng.uniform(0.01, 0.14, size=(256, 8)).astype(np.float32)

    if engine == "polymer_cython":
        try:
            nm_test = _load_nm_test()
        except Exception:
            nm_test = None
    else:
        nm_test = None

    acc = 0.0
    for _ in range(max(1, iterations)):
        if nm_test is not None:
            nm_test()
        # Vectorized spectral linear unmixing step (mirrors polynomial atm removal).
        coef = r_toa @ pinv_basis.T
        resid = r_toa - coef @ basis
        acc += float(np.sum(resid * resid))

    return {
        "pid": os.getpid(),
        "mem_mb": _self_rss_mb(),
        "checksum": acc,
    }


def _warmup_worker(engine: str) -> dict[str, Any]:
    """Run one untimed kernel pass and synchronize across all `k` pool workers."""
    _run_compute_chunk((42, 1, engine))
    if _WORKER_BARRIER is not None:
        try:
            _WORKER_BARRIER.wait(timeout=5.0)
        except Exception:
            pass
    return {"pid": os.getpid(), "mem_mb": _self_rss_mb()}


def _candidate_worker_counts(cpu_count: int) -> list[int]:
    """Return sorted distinct worker counts to test (at most 4 points)."""
    pts = [1]
    for c in (2, 4, 8):
        if c <= cpu_count and c not in pts:
            pts.append(c)
    if 2 <= cpu_count <= 6 and cpu_count not in pts and len(pts) < 4:
        pts.append(cpu_count)
        pts.sort()
    return pts


def _calibrate_iterations(engine: str, target_s: float = 0.45) -> int:
    """Choose iteration count so 1-core timed work takes roughly `target_s` seconds."""
    probe = 24 if engine == "polymer_cython" else 200
    dt = 0.0
    for _ in range(5):
        t0 = time.perf_counter()
        _run_compute_chunk((1, probe, engine))
        dt = time.perf_counter() - t0
        if dt >= 0.025 or probe >= 50000:
            break
        probe *= 3
    dt = max(1e-4, dt)
    scaled = int(round(probe * (target_s / dt)))
    return max(8, min(scaled, 250000))


def _measure_disk_io(target_dir: Path, size_mb: int = DEFAULT_IO_SIZE_MB) -> dict[str, Any]:
    """Measure sequential write + fsync and sequential read MB/s on `target_dir`."""
    import setup_status as status

    target_dir.mkdir(parents=True, exist_ok=True)
    free_mb = status.free_space_mb(target_dir)
    if free_mb is not None and free_mb < max(64.0, size_mb * 2.5):
        return {
            "skipped": True,
            "reason": "low_free_space",
            "free_mb": round(free_mb, 1),
            "size_mb": 0,
            "write_mb_s": None,
            "read_mb_s": None,
            "slow": False,
        }

    test_bytes = max(1, int(size_mb)) * 1024 * 1024
    # Pseudo-random incompressible 1 MiB chunk avoids filesystem zero-page compression skew.
    block = os.urandom(1024 * 1024)
    tmp_path = target_dir / f".polymer_io_bench_{os.getpid()}.tmp"
    write_mb_s = None
    read_mb_s = None
    try:
        t0 = time.perf_counter()
        with tmp_path.open("wb") as fh:
            for _ in range(max(1, int(size_mb))):
                fh.write(block)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        w_dt = max(1e-4, time.perf_counter() - t0)
        write_mb_s = round((test_bytes / (1024.0 * 1024.0)) / w_dt, 1)

        with tmp_path.open("rb") as fh:
            # Drop the cached pages, otherwise this measures RAM, not the disk.
            if hasattr(os, "posix_fadvise"):
                try:
                    os.posix_fadvise(fh.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
                except OSError:
                    pass
            t1 = time.perf_counter()
            total_read = 0
            while True:
                buf = fh.read(1024 * 1024)
                if not buf:
                    break
                total_read += len(buf)
        r_dt = max(1e-4, time.perf_counter() - t1)
        read_mb_s = round((total_read / (1024.0 * 1024.0)) / r_dt, 1)
    except OSError as exc:
        return {
            "skipped": True,
            "reason": str(exc),
            "free_mb": round(free_mb, 1) if free_mb is not None else None,
            "size_mb": 0,
            "write_mb_s": None,
            "read_mb_s": None,
            "slow": False,
        }
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass

    slow = (write_mb_s is not None and write_mb_s < 50.0) or (read_mb_s is not None and read_mb_s < 80.0)
    return {
        "skipped": False,
        "free_mb": round(free_mb, 1) if free_mb is not None else None,
        "size_mb": round(test_bytes / (1024.0 * 1024.0), 1),
        "write_mb_s": write_mb_s,
        "read_mb_s": read_mb_s,
        "slow": slow,
    }


def _compute_recommendations(
    *,
    cpu_count: int,
    mem_total_mb: int | float | None,
    host_mem_total_mb: int | float | None,
    scaling: list[dict[str, Any]],
    disk: dict[str, Any],
    measured_worker_mb: float | None = None,
) -> dict[str, Any]:
    """
    Combine measured multi-core scaling, disk speed, and container RAM into
    safe single-scene and parallel-batch recommendations.
    """
    cpus = max(1, int(cpu_count or 1))
    ram_mb = float(mem_total_mb) if mem_total_mb else 8192.0
    usable_ram_mb = ram_mb * USABLE_RAM_FRACTION

    # Anchor worker budgets with real measured per-worker baseline if unusually large.
    worker_floor = float(measured_worker_mb or 0.0)
    std_worker_mb = max(STANDARD_WORKER_RAM_MB, worker_floor)
    heavy_worker_mb = max(HEAVY_WORKER_RAM_MB, worker_floor * 1.5)

    def _ram_cap(base_mb: float, worker_mb: float) -> int:
        headroom = usable_ram_mb - base_mb
        if headroom < worker_mb:
            return 0
        return int(headroom // worker_mb)

    ram_cap_std = _ram_cap(BASE_PROCESS_RAM_MB, std_worker_mb)
    ram_cap_heavy = _ram_cap(HEAVY_BASE_RAM_MB, heavy_worker_mb)
    if ram_mb < 7400:
        # Low-RAM container (< 8 GB tier): avoid multiprocessing pool overhead for heavy scenes.
        ram_cap_heavy = 0

    # Walk scaling points to find the highest core count with meaningful (>= 15%) marginal gain.
    sorted_pts = sorted(scaling, key=lambda r: int(r["workers"]))
    best_scaling_k = 1
    scaling_saturated_at = None
    if sorted_pts:
        prev_sp = float(sorted_pts[0].get("speedup") or 1.0)
        best_scaling_k = int(sorted_pts[0]["workers"])
        for pt in sorted_pts[1:]:
            k = int(pt["workers"])
            sp = float(pt.get("speedup") or 1.0)
            gain = (sp - prev_sp) / max(prev_sp, 1e-6)
            if gain >= MIN_MARGINAL_GAIN:
                best_scaling_k = k
                prev_sp = sp
            else:
                scaling_saturated_at = k
                break

    # If benchmark tested up to 8 and host has >8 CPUs with near-linear scaling at 8, allow up to cpu_usable.
    cpu_usable = max(1, cpus - 1) if cpus >= 4 else cpus
    if (
        scaling_saturated_at is None
        and sorted_pts
        and sorted_pts[-1]["workers"] < cpu_usable
        and (sorted_pts[-1].get("efficiency") or 0.0) >= 0.75
    ):
        cpu_cap = cpu_usable
    else:
        cpu_cap = min(best_scaling_k, cpu_usable)

    standard_mp = 0 if ram_cap_std == 0 else max(1, min(ram_cap_std, cpu_cap))
    heavy_mp = 0 if ram_cap_heavy == 0 else max(1, min(ram_cap_heavy, cpu_cap))
    # A single worker process only costs memory: 0 runs the same work in-process.
    standard_mp = 0 if standard_mp == 1 else standard_mp
    heavy_mp = 0 if heavy_mp == 1 else heavy_mp

    rec_max_cores = max(1, min(cpus, max(cpu_cap, standard_mp if standard_mp > 0 else 1)))
    rec_default_mp = standard_mp

    # Balanced multi-file batch recommendation:
    # Check concurrent worker counts 1..min(4, rec_max_cores) and pick the highest
    # concurrency whose combined RAM fits inside 80% container RAM with good efficiency.
    max_batch_cap = 1 if ram_mb < 7400 else (2 if ram_mb < 15000 else 4)
    if disk.get("slow"):
        max_batch_cap = min(max_batch_cap, 2)

    rec_batch_workers = 1
    rec_batch_mp = rec_default_mp
    for bw in range(1, min(max_batch_cap, rec_max_cores) + 1):
        per_job = rec_max_cores // bw
        mp_per_job = 0 if per_job <= 1 else per_job
        per_slot_ram = BASE_PROCESS_RAM_MB + (mp_per_job * std_worker_mb if mp_per_job > 0 else 0.0)
        if bw * per_slot_ram <= usable_ram_mb:
            rec_batch_workers = bw
            rec_batch_mp = mp_per_job

    # Recommended RAM cap setting mirrors container RAM cleanly (rounded down to 0.5 GB).
    rec_max_ram_gb = None
    if mem_total_mb:
        rec_max_ram_gb = round(max(1.0, int((ram_mb / 1024.0) * 2) / 2.0), 1)

    notes: list[dict[str, Any]] = []
    if ram_mb < 7400:
        notes.append({
            "code": "low_docker_ram",
            "severity": "warn",
            "params": {"ram_gb": round(ram_mb / 1024.0, 1)},
        })
    elif ram_mb < 15000:
        notes.append({
            "code": "minimal_docker_ram",
            "severity": "info",
            "params": {
                "ram_gb": round(ram_mb / 1024.0, 1),
                "host_note": f" (host {round(float(host_mem_total_mb) / 1024.0, 1)} GB)" if host_mem_total_mb else "",
            },
        })
    if heavy_mp < standard_mp:
        notes.append({
            "code": "heavy_ram_capped",
            "severity": "info",
            "params": {"heavy_mp": heavy_mp, "std_mp": standard_mp},
        })
    if scaling_saturated_at is not None:
        notes.append({
            "code": "scaling_saturated",
            "severity": "info",
            "params": {"saturated_at": scaling_saturated_at, "best_k": best_scaling_k},
        })
    if disk.get("slow"):
        notes.append({
            "code": "slow_disk",
            "severity": "warn",
            "params": {
                "write_mb_s": disk.get("write_mb_s") or 0,
                "read_mb_s": disk.get("read_mb_s") or 0,
            },
        })
    if not notes:
        notes.append({
            "code": "optimal",
            "severity": "ok",
            "params": {"std_mp": standard_mp},
        })

    return {
        "max_cores": rec_max_cores,
        "max_ram_gb": rec_max_ram_gb,
        "default_multiprocessing": rec_default_mp,
        "single_scene": {
            "standard_mp": standard_mp,
            "heavy_mp": heavy_mp,
            "ram_cap_standard": ram_cap_std,
            "ram_cap_heavy": ram_cap_heavy,
            "cpu_cap": cpu_cap,
        },
        "parallel_batch": {
            "max_workers": rec_batch_workers,
            "multiprocessing_per_job": rec_batch_mp,
        },
        "notes": notes,
    }


def _with_staleness(data: dict | None) -> dict | None:
    if not isinstance(data, dict):
        return None
    import job_runner

    hw = job_runner.system_resources()
    cur_cpus = int(hw.get("cpu_count") or 0)
    cur_ram = hw.get("mem_total_mb")
    prev_sys = data.get("system") or {}
    stale = False
    try:
        if cur_cpus and prev_sys.get("cpu_count") and int(prev_sys["cpu_count"]) != cur_cpus:
            stale = True
        if cur_ram and prev_sys.get("mem_total_mb") and abs(int(prev_sys["mem_total_mb"]) - int(cur_ram)) > 256:
            stale = True
    except (AttributeError, TypeError, ValueError):
        return None  # damaged benchmark.json: same as never measured
    out = dict(data)
    out["stale"] = stale
    return out


def get_cached() -> dict | None:
    """Return the last persisted benchmark result from `<OUTPUT_DIR>/_run/benchmark.json`, or None."""
    import job_runner

    p = job_runner.RUN_DIR / "benchmark.json"
    with job_runner._Lock():
        data = job_runner._read_json(p, None)
    return _with_staleness(data)


@contextmanager
def blocking_benchmark():
    """Hold back the benchmark while a job is queued; refuse if it is running."""
    with _JOB_GATE:
        if is_running():
            raise BenchmarkBusyError("Benchmark already in progress")
        yield


def run_benchmark(*, io_size_mb: int = DEFAULT_IO_SIZE_MB) -> dict[str, Any]:
    """
    Execute the full 4-phase performance benchmark inside the container, compute
    core/worker recommendations, and persist them to `RUN_DIR/benchmark.json`.
    """
    import job_runner

    if not _BENCH_LOCK.acquire(blocking=False):
        raise BenchmarkBusyError("Benchmark already in progress")
    try:
        with _JOB_GATE:  # wait for a job that is being queued right now
            active = job_runner.has_active_jobs()
        if active:
            raise BenchmarkBusyError(
                "Cannot run performance benchmark while Polymer jobs are active or queued"
            )
        return _run_benchmark_impl(io_size_mb=io_size_mb)
    finally:
        _BENCH_LOCK.release()


def _single_thread_blas_env() -> dict[str, str | None]:
    """Force 1 BLAS/OpenMP thread per spawned worker to avoid multi-core oversubscription."""
    prev: dict[str, str | None] = {}
    for var in _BLAS_THREAD_VARS:
        prev[var] = os.environ.get(var)
        os.environ[var] = "1"
    return prev


def _restore_blas_env(prev: dict[str, str | None]) -> None:
    for var, val in prev.items():
        if val is None:
            os.environ.pop(var, None)
        else:
            os.environ[var] = val


def _run_benchmark_impl(*, io_size_mb: int = DEFAULT_IO_SIZE_MB) -> dict[str, Any]:
    import job_runner

    t_start = time.perf_counter()
    hw = job_runner.system_resources()
    cpus = max(1, int(hw.get("cpu_count") or os.cpu_count() or 1))
    mem_total_mb = hw.get("mem_total_mb")
    mem_avail_mb = hw.get("mem_available_mb")
    host_mem_mb = hw.get("host_mem_total_mb")

    engine = _detect_engine()
    total_iters = _calibrate_iterations(engine, target_s=0.45)
    # Represent synthetic work scale in pixels/sec for intuitive display (256 rows/pass * 128 virtual px = 32768 units/iter).
    virtual_pixels_per_iter = 256 * 128 if engine == "numpy_kernel" else 256 * 64
    total_virtual_pixels = total_iters * virtual_pixels_per_iter

    candidate_ks = _candidate_worker_counts(cpus)
    scaling: list[dict[str, Any]] = []
    worker_mem_samples: list[float] = []
    t_single: float | None = None

    # Always spawn clean workers rather than forking inside multi-threaded uvicorn.
    try:
        mp_ctx = mp.get_context("spawn")
    except ValueError:
        mp_ctx = mp.get_context()

    prev_blas_env = _single_thread_blas_env()
    try:
        for k in candidate_ks:
            if k == 1:
                # Run k=1 in a freshly spawned single-thread-BLAS worker so baseline timing
                # and RSS are apples-to-apples with multi-worker runs.
                with mp_ctx.Pool(
                    processes=1,
                    initializer=_init_pool_worker,
                    initargs=(engine, None),
                ) as pool:
                    pool.map_async(_warmup_worker, [engine], chunksize=1).get(_POOL_TIMEOUT_S)
                    t0 = time.perf_counter()
                    res = pool.apply_async(_run_compute_chunk, ((100, total_iters, engine),)).get(_POOL_TIMEOUT_S)
                    elapsed = max(1e-4, time.perf_counter() - t0)
                if res.get("mem_mb") is not None:
                    worker_mem_samples.append(float(res["mem_mb"]))
                t_single = elapsed
                speedup = 1.0
            else:
                # Split work into up to 2*k chunks (never exceeding total_iters) for balanced scheduling.
                n_chunks = min(max(1, total_iters), k * 2)
                per_chunk = total_iters // n_chunks
                rem = total_iters - (per_chunk * n_chunks)
                tasks = [
                    (200 + idx, per_chunk + (1 if idx < rem else 0), engine)
                    for idx in range(n_chunks)
                ]
                try:
                    barrier = mp_ctx.Barrier(k)
                except Exception:
                    barrier = None
                with mp_ctx.Pool(
                    processes=k,
                    initializer=_init_pool_worker,
                    initargs=(engine, barrier),
                ) as pool:
                    # Synchronously warm all k workers (including Cython imports) before starting timer.
                    pool.map_async(_warmup_worker, [engine] * k, chunksize=1).get(_POOL_TIMEOUT_S)
                    t0 = time.perf_counter()
                    results = pool.map_async(_run_compute_chunk, tasks, chunksize=1).get(_POOL_TIMEOUT_S)
                    elapsed = max(1e-4, time.perf_counter() - t0)
                mem_vals = [float(r["mem_mb"]) for r in results if r.get("mem_mb") is not None]
                if mem_vals:
                    worker_mem_samples.append(sum(mem_vals) / len(mem_vals))
                speedup = round((t_single or elapsed) / elapsed, 2)

            throughput_kpix_s = round((total_virtual_pixels / elapsed) / 1000.0, 1)
            scaling.append({
                "workers": k,
                "elapsed_s": round(elapsed, 3),
                "speedup": speedup,
                "efficiency": round(speedup / k, 2),
                "throughput_kpix_s": throughput_kpix_s,
            })
    finally:
        _restore_blas_env(prev_blas_env)

    measured_worker_mb = (
        round(sum(worker_mem_samples) / len(worker_mem_samples), 1)
        if worker_mem_samples
        else None
    )

    disk = _measure_disk_io(job_runner.OUTPUT_DIR, size_mb=io_size_mb)
    rec = _compute_recommendations(
        cpu_count=cpus,
        mem_total_mb=mem_total_mb,
        host_mem_total_mb=host_mem_mb,
        scaling=scaling,
        disk=disk,
        measured_worker_mb=measured_worker_mb,
    )

    single_row = scaling[0] if scaling else {}
    best_row = max(scaling, key=lambda r: float(r.get("speedup") or 0.0), default={})

    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "duration_s": round(time.perf_counter() - t_start, 2),
        "engine": engine,
        "system": {
            "arch": platform.machine() or "unknown",
            "cpu_count": cpus,
            "mem_total_mb": mem_total_mb,
            "mem_available_mb": mem_avail_mb,
            "mem_total_gb": hw.get("mem_total_gb"),
            "host_mem_total_mb": host_mem_mb,
            "host_mem_total_gb": hw.get("host_mem_total_gb"),
            "docker_ram_status": hw.get("docker_ram_status"),
            "host_ram_status": hw.get("host_ram_status"),
        },
        "compute": {
            "single_core_s": single_row.get("elapsed_s"),
            "single_core_kpix_s": single_row.get("throughput_kpix_s"),
            "peak_speedup": best_row.get("speedup"),
            "peak_workers": best_row.get("workers"),
            "measured_worker_mb": measured_worker_mb,
            "scaling": scaling,
        },
        "disk": disk,
        "recommendation": rec,
        "stale": False,
    }

    with job_runner._Lock():
        job_runner.RUN_DIR.mkdir(parents=True, exist_ok=True)
        job_runner._write_json(job_runner.RUN_DIR / "benchmark.json", payload)

    return payload
