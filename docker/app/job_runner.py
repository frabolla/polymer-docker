"""
Background job runner for Polymer processing (serial and parallel).

Each job is an independent detached subprocess (`polymer_job.py`) whose output
streams to a per-run log file. State persists in files under `/data/output/_run/`
so jobs survive browser refreshes, tab closes, and server restarts.

Supports:
- Serial mode (`max_workers = 1`): runs one image at a time sequentially.
- Parallel mode (`max_workers = N`): runs up to N images concurrently, with
  automatic per-job CPU core balancing to avoid oversubscription / OOM.
- Enqueueing new batches while jobs are already running.
- Per-job or full-queue cancellation.

Public API:
    enqueue(cfgs, version="", max_workers=None, mode=None) -> batch_id
    poll()                     -> None
    state()                    -> dict
    cancel(run_id=None)        -> bool
    get_max_workers()          -> int
    set_max_workers(n)         -> int
    get_log(run_id, tail=400)  -> str
    batch_rows(batch_id)       -> list[dict]
    failed_cfgs(batch_id)      -> list[dict]
    read_history()             -> list[dict]
    system_resources()         -> dict
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

import i18n
import meteo_turn
import procgroup

APP_DIR = Path(__file__).parent
OUTPUT_DIR = Path("/data/output")
RUN_DIR = OUTPUT_DIR / "_run"
ACTIVE = RUN_DIR / "active.json"
LEGACY_CURRENT = RUN_DIR / "current.json"
QUEUE = RUN_DIR / "queue.json"
SETTINGS = RUN_DIR / "settings.json"
LOCK = RUN_DIR / ".lock"
JOBS_LOG = OUTPUT_DIR / "_jobs.log"

# Housekeeping limits.
KEEP_RUNS = 40          # per-run file sets kept under _run/
JOBS_LOG_MAX_LINES = 500
MAX_WORKERS_HARD_CAP = 32

_PROC_RE = re.compile(r"Processing block:")
# Polymer v5 logs "Writing: <file>" and then a dask progress bar while it computes.
_WRITING_RE = re.compile(r"Writing:")
_DASK_PCT_RE = re.compile(r"\]\s*\|\s*(\d{1,3})% Completed")
_TOTAL_RE = re.compile(r"BLOCKS_TOTAL (\d+)")
_RUN_ID_RE = re.compile(r"^[a-fA-F0-9_-]{4,64}$")
STALE_ANCILLARY_LOCK_S = 600

# A job is stopped as blocked after this long without any sign of activity.
STALL_LIMIT_S = 15 * 60
METEO_LIMIT_S = 30 * 60  # the meteo server does not answer
# Copernicus has accepted the request: its queue can legitimately take hours, and
# stopping the job means asking again.
METEO_QUEUE_LIMIT_S = 2 * 3600
# Activity is judged over windows of this length: CPU use above this share of one
# core, or this many bytes per second read, written or swapped. Both are above what
# the RAM watchdog and the progress bar of a blocked job use on their own.
STALL_WINDOW_S = 60
STALL_CPU_SHARE = 0.2
STALL_BYTES_PER_S = 16 * 1024
_clock = time.monotonic

# The dask progress bar is redrawn with a new elapsed time even when nothing moves
# (its "\r" is read as "\n" from the log).
_DASK_BAR_RE = re.compile(r"\n?\[[# ]*\]\s*\|\s*\d{1,3}% Completed[^\n\[]*")

# Messages of the Copernicus client: "<time> INFO Request ID is ..." and
# "... status has been updated to accepted|running|successful".
_CDS_REQUEST_RE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ INFO Request ID is", re.M)
_CDS_STATUS_RE = re.compile(r"status has been updated to (\w+)")


def configure(output_dir) -> None:
    """Repoint all paths at `output_dir` (used by the test suite)."""
    global OUTPUT_DIR, RUN_DIR, ACTIVE, LEGACY_CURRENT, QUEUE, SETTINGS, LOCK, JOBS_LOG
    OUTPUT_DIR = Path(output_dir)
    RUN_DIR = OUTPUT_DIR / "_run"
    ACTIVE = RUN_DIR / "active.json"
    LEGACY_CURRENT = RUN_DIR / "current.json"
    QUEUE = RUN_DIR / "queue.json"
    SETTINGS = RUN_DIR / "settings.json"
    LOCK = RUN_DIR / ".lock"
    JOBS_LOG = OUTPUT_DIR / "_jobs.log"


# ------------------------------------------------------------------ small helpers
def _read_json(p: Path, default):
    try:
        return json.loads(p.read_text())
    except Exception:
        return default


def _write_json(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    tmp.replace(p)


def _pid_alive(pid: int) -> bool:
    # Reap it if it is our (finished) child, so it does not linger as a zombie.
    try:
        os.waitpid(pid, os.WNOHANG)
    except ChildProcessError:
        pass
    except Exception:
        pass
    try:
        os.kill(pid, 0)
    except (OSError, ProcessLookupError):
        return False
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        state_char = stat.rsplit(")", 1)[1].split()[0]
        if state_char in ("Z", "X", "x"):  # zombie / dead
            return False
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes()
        return b"polymer_job" in cmd  # guard against PID reuse
    except (FileNotFoundError, ProcessLookupError):
        # With /proc available the process has just gone; without it we cannot tell.
        return not Path("/proc/self/stat").exists()
    except Exception:
        return True


def system_resources() -> dict:
    """Best-effort host/container CPU and memory info (for UI guidance)."""
    cpus = max(1, os.cpu_count() or 1)
    # Respect cgroup CPU quota inside Docker containers when lower than host CPU count.
    try:
        raw_cpu_max = Path("/sys/fs/cgroup/cpu.max").read_text().strip().split()
        if len(raw_cpu_max) == 2 and raw_cpu_max[0].isdigit() and raw_cpu_max[1].isdigit():
            q, p = int(raw_cpu_max[0]), int(raw_cpu_max[1])
            if q > 0 and p > 0:
                cpus = max(1, min(cpus, max(1, round(q / p))))
    except Exception:
        try:
            q = int(Path("/sys/fs/cgroup/cpu/cpu.cfs_quota_us").read_text().strip())
            p = int(Path("/sys/fs/cgroup/cpu/cpu.cfs_period_us").read_text().strip())
            if q > 0 and p > 0:
                cpus = max(1, min(cpus, max(1, round(q / p))))
        except Exception:
            pass

    total_mb: int | None = None
    avail_mb: int | None = None
    try:
        meminfo = Path("/proc/meminfo").read_text()
        vals: dict[str, int] = {}
        for line in meminfo.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].endswith(":"):
                vals[parts[0][:-1]] = int(parts[1])  # kB
        if "MemTotal" in vals:
            total_mb = vals["MemTotal"] // 1024
        if "MemAvailable" in vals:
            avail_mb = vals["MemAvailable"] // 1024
        elif "MemFree" in vals:
            avail_mb = vals["MemFree"] // 1024
    except Exception:
        pass

    # Respect cgroup memory limit inside Docker containers when lower than host RAM.
    for cgroup_max, cgroup_cur in (
        ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory.current"),
        ("/sys/fs/cgroup/memory/memory.limit_in_bytes", "/sys/fs/cgroup/memory/memory.usage_in_bytes"),
    ):
        try:
            raw_max = Path(cgroup_max).read_text().strip()
            if raw_max.isdigit():
                lim_mb = int(raw_max) // (1024 * 1024)
                if 64 <= lim_mb < (total_mb or 10**9):
                    total_mb = lim_mb
                    raw_cur = Path(cgroup_cur).read_text().strip()
                    if raw_cur.isdigit():
                        used_mb = int(raw_cur) // (1024 * 1024)
                        avail_mb = max(0, lim_mb - used_mb)
            break
        except Exception:
            continue

    import setup_status as _st

    host_mb = _st.host_ram_mb()
    return {
        "cpu_count": cpus,
        "mem_total_mb": total_mb,
        "mem_available_mb": avail_mb,
        "mem_total_gb": round(total_mb / 1024, 1) if total_mb is not None else None,
        "host_mem_total_mb": host_mb,
        "host_mem_total_gb": round(host_mb / 1024, 1) if host_mb is not None else None,
        "docker_ram_status": _st.ram_tier(total_mb),
        "host_ram_status": _st.ram_tier(host_mb),
        "min_ram_gb": 8.0,
        "recommended_ram_gb": 16.0,
    }


class _Lock:
    """
    Exclusive lock on RUN_DIR/.lock (flock).

    The kernel releases it when the holder exits, so a crashed process can never
    leave it stuck. Each `with _Lock()` opens its own file description, so it
    also serialises concurrent threads/requests in the same process.
    """

    def __enter__(self):
        RUN_DIR.mkdir(parents=True, exist_ok=True)
        self._fd = os.open(str(LOCK), os.O_CREAT | os.O_RDWR, 0o644)
        fcntl.flock(self._fd, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        try:
            fcntl.flock(self._fd, fcntl.LOCK_UN)
        finally:
            os.close(self._fd)


# ------------------------------------------------------------------ concurrency
def _read_settings_unlocked() -> dict:
    s = _read_json(SETTINGS, {})
    if not isinstance(s, dict):
        s = {}
    mw = s.get("max_workers", 1)
    try:
        mw = int(mw)
    except Exception:
        mw = 1
    s["max_workers"] = max(1, min(mw, MAX_WORKERS_HARD_CAP))
    return s


def _normalize_resource_settings(raw: dict, hw: dict | None = None) -> dict:
    hw = hw or system_resources()
    hw_cpus = max(1, int(hw.get("cpu_count") or 1))
    hw_ram_gb = hw.get("mem_total_gb")

    raw_cores = raw.get("max_cores")
    try:
        max_cores = int(raw_cores) if raw_cores is not None else hw_cpus
    except (TypeError, ValueError):
        max_cores = hw_cpus
    max_cores = max(1, min(max_cores, hw_cpus))

    raw_ram = raw.get("max_ram_gb")
    max_ram_gb: float | None = None
    if hw_ram_gb is not None:
        try:
            val_ram = float(raw_ram) if raw_ram is not None else float(hw_ram_gb)
        except (TypeError, ValueError):
            val_ram = float(hw_ram_gb)
        max_ram_gb = round(max(1.0, min(val_ram, float(hw_ram_gb))), 1)
    elif raw_ram is not None:
        try:
            max_ram_gb = round(max(1.0, float(raw_ram)), 1)
        except (TypeError, ValueError):
            max_ram_gb = None

    raw_mp = raw.get("default_multiprocessing")
    default_mp_fallback = min(2, max_cores)
    try:
        default_mp = int(raw_mp) if raw_mp is not None else default_mp_fallback
    except (TypeError, ValueError):
        default_mp = default_mp_fallback
    if default_mp < -1:
        default_mp = 0
    elif default_mp > max_cores:
        default_mp = max_cores

    return {
        "max_cores": max_cores,
        "max_ram_gb": max_ram_gb,
        "default_multiprocessing": default_mp,
        "hw_cpus": hw_cpus,
        "hw_ram_gb": hw_ram_gb,
    }


def get_resource_settings() -> dict:
    return _normalize_resource_settings(_read_settings_unlocked())


def set_resource_settings(
    *,
    max_cores: int | None = None,
    max_ram_gb: float | None = None,
    default_multiprocessing: int | None = None,
) -> dict:
    hw = system_resources()
    hw_cpus = max(1, int(hw.get("cpu_count") or 1))
    hw_ram_gb = hw.get("mem_total_gb")

    with _Lock():
        s = _read_settings_unlocked()
        cur = _normalize_resource_settings(s, hw=hw)

        if max_cores is not None:
            if isinstance(max_cores, bool):
                raise ValueError(i18n.t("err.res.integer", name="max_cores"))
            c = int(max_cores)
            if c < 1 or c > hw_cpus:
                raise ValueError(i18n.t("err.res.cores", max=hw_cpus))
            s["max_cores"] = c
            eff_cores = c
        else:
            eff_cores = cur["max_cores"]

        if max_ram_gb is not None:
            if isinstance(max_ram_gb, bool):
                raise ValueError(i18n.t("err.res.integer", name="max_ram_gb"))
            r = round(float(max_ram_gb), 1)
            if r < 1.0:
                raise ValueError(i18n.t("err.res.ram_min"))
            if hw_ram_gb is not None and r > float(hw_ram_gb) + 1e-6:
                raise ValueError(i18n.t("err.res.ram_max", max=hw_ram_gb))
            s["max_ram_gb"] = min(r, float(hw_ram_gb)) if hw_ram_gb is not None else r

        if default_multiprocessing is not None:
            if isinstance(default_multiprocessing, bool):
                raise ValueError(i18n.t("err.res.integer", name="default_multiprocessing"))
            mp = int(default_multiprocessing)
            if mp < -1 or mp > eff_cores:
                raise ValueError(i18n.t("err.res.mp", max=eff_cores))
            s["default_multiprocessing"] = mp
        elif cur["default_multiprocessing"] > eff_cores:
            s["default_multiprocessing"] = eff_cores

        # Ensure max_workers also respects configured max_cores.
        if s["max_workers"] > eff_cores:
            s["max_workers"] = eff_cores

        _write_json(SETTINGS, s)
        return _normalize_resource_settings(s, hw=hw)


def get_max_workers() -> int:
    return _read_settings_unlocked()["max_workers"]


def set_max_workers(n: int) -> int:
    with _Lock():
        max_cores = get_resource_settings()["max_cores"]
        val = max(1, min(int(n), MAX_WORKERS_HARD_CAP, max_cores))
        s = _read_settings_unlocked()
        s["max_workers"] = val
        _write_json(SETTINGS, s)
    poll()
    return val


def _valid_entries(data, keys: set[str]) -> list[dict]:
    """Drop anything in a state file that is not a complete job entry."""
    if not isinstance(data, list):
        return []
    return [x for x in data if isinstance(x, dict) and keys <= x.keys() and isinstance(x.get("cfg"), dict)]


def _read_queue_unlocked() -> list[dict]:
    return _valid_entries(_read_json(QUEUE, []), {"run_id", "cfg"})


def _read_active_unlocked() -> list[dict]:
    # Migrate legacy single-job current.json if found on disk.
    if LEGACY_CURRENT.exists() and not ACTIVE.exists():
        legacy = _read_json(LEGACY_CURRENT, None)
        LEGACY_CURRENT.unlink(missing_ok=True)
        if isinstance(legacy, dict):
            _write_json(ACTIVE, [legacy])
            return [legacy]
    return _valid_entries(_read_json(ACTIVE, []), {"run_id", "cfg", "pid", "log", "result"})


# ------------------------------------------------------------------- job history
def _append_history(row: dict) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with JOBS_LOG.open("a") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_history() -> list[dict]:
    if not JOBS_LOG.exists():
        return []
    rows = []
    for ln in JOBS_LOG.read_text().splitlines():
        try:
            rows.append(json.loads(ln))
        except Exception:
            pass
    return rows[::-1]


def batch_rows(batch_id: str) -> list[dict]:
    return [r for r in read_history() if r.get("batch_id") == batch_id][::-1]


# --------------------------------------------------------------------- lifecycle
def _prepare_cfg_for_slot(cfg: dict, max_workers: int) -> dict:
    """
    Copy cfg, attach configured resource limits, and balance per-job `multiprocessing`
    when running multiple images in parallel (unless `balance_cores` is disabled).
    """
    out = json.loads(json.dumps(cfg))
    rset = get_resource_settings()
    cpus = max(1, min(os.cpu_count() or 1, rset["max_cores"]))
    out["max_cores"] = cpus
    if rset["max_ram_gb"] is not None:
        out["max_ram_gb"] = rset["max_ram_gb"]

    pk = dict(out.get("polymer_kwargs") or {})
    if max_workers > 1 and out.get("balance_cores", True):
        req_mp = pk.get("multiprocessing", rset["default_multiprocessing"])
        try:
            req_mp = int(req_mp)
        except Exception:
            req_mp = rset["default_multiprocessing"]
        per_job = cpus // max_workers
        # When running multiple images concurrently, using 0 (single-process per
        # image) whenever per_job <= 1 avoids spawning worker pools and cuts RAM
        # dramatically. If the user asked for -1 (all cores) or more than per_job,
        # clamp to the balanced share.
        balanced = 0 if per_job <= 1 else per_job
        # multiprocessing=1 is one extra worker process: twice the RAM of 0, no speed-up.
        if req_mp < 0 or req_mp > max(1, per_job) or (per_job <= 1 and req_mp == 1):
            pk["multiprocessing"] = balanced
            out["_balanced_from_mp"] = req_mp
    elif "multiprocessing" in pk:
        try:
            req_mp = int(pk["multiprocessing"])
        except Exception:
            req_mp = rset["default_multiprocessing"]
        if req_mp > cpus:
            pk["multiprocessing"] = cpus
        elif req_mp < -1:
            pk["multiprocessing"] = 0
    out["polymer_kwargs"] = pk
    return out


def enqueue(
    cfgs: list[dict],
    version: str = "",
    max_workers: int | None = None,
    mode: str | None = None,
) -> str:
    """
    Add a batch of job configs to the queue and start workers up to `max_workers`.

    `mode`: optional "serial" (sets max_workers=1) or "parallel" (uses max_workers>=2).
    """
    batch_id = uuid.uuid4().hex[:8]
    total = len(cfgs)
    items = []
    for i, cfg in enumerate(cfgs, 1):
        items.append(
            {
                "run_id": uuid.uuid4().hex[:12],
                "cfg": cfg,
                "batch_id": batch_id,
                "index": i,
                "total": total,
                "version": version,
            }
        )
    with _Lock():
        RUN_DIR.mkdir(parents=True, exist_ok=True)
        s = _read_settings_unlocked()
        val: int | None = None
        if mode == "serial":
            val = 1
        elif max_workers is not None:
            val = max(1, min(int(max_workers), MAX_WORKERS_HARD_CAP))
            if mode == "parallel":
                val = max(2, val)
        elif mode == "parallel":
            val = max(2, s["max_workers"])
        if val is not None:
            # Never more parallel jobs than the CPU cores allowed in Settings.
            s["max_workers"] = min(val, _normalize_resource_settings(s)["max_cores"])
            _write_json(SETTINGS, s)

        _write_json(RUN_DIR / f"batch_{batch_id}.json", items)  # for "re-run failed"
        q = _read_queue_unlocked()
        q.extend(items)
        _write_json(QUEUE, q)
    poll()
    return batch_id


def failed_cfgs(batch_id: str) -> list[dict]:
    """The job configs of the failed runs in `batch_id` (for a re-run)."""
    items = _read_json(RUN_DIR / f"batch_{batch_id}.json", [])
    if not items:
        return []
    bad = {r["run_id"] for r in batch_rows(batch_id) if r.get("result") != "ok"}
    return [it["cfg"] for it in items if it["run_id"] in bad]


def _start(item: dict, max_workers: int) -> dict:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    rid = item["run_id"]
    cfg_path = RUN_DIR / f"{rid}.cfg.json"
    log_path = RUN_DIR / f"{rid}.log"
    res_path = RUN_DIR / f"{rid}.result.json"

    effective_cfg = _prepare_cfg_for_slot(item["cfg"], max_workers)
    _write_json(cfg_path, effective_cfg)

    res_path.unlink(missing_ok=True)  # clear any result from a previous run_id collision
    log_fh = open(log_path, "wb")
    try:
        proc = subprocess.Popen(
            [
                sys.executable,
                str(APP_DIR / "polymer_job.py"),
                "--config", str(cfg_path),
                "--run-id", rid,
                "--result", str(res_path),
            ],
            stdout=log_fh,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env={**os.environ},
        )
    finally:
        log_fh.close()  # the child holds its own copy of the fd

    return {
        **item,
        "cfg": effective_cfg,
        "orig_cfg": item["cfg"],
        "pid": proc.pid,
        "log": str(log_path),
        "result": str(res_path),
        "started": datetime.now().isoformat(timespec="seconds"),
        "started_ts": time.time(),
    }


def _finalize(cur: dict) -> None:
    res = _read_json(Path(cur["result"]), {})
    rc = res.get("rc")
    err = res.get("error") or ""
    if rc is None:
        # Process ended without writing a result (container stopped, OOM kill...)
        rc = 1
        err = err or i18n.t("err.job.no_result")
    row = {
        "when": cur.get("started", datetime.now().isoformat(timespec="seconds")),
        "input": cur["cfg"].get("input", ""),
        "sensor": _sensor_of(cur["cfg"]),
        "api": cur["cfg"].get("api", "auto"),
        "format": cur["cfg"].get("fmt", ""),
        "duration_s": round(time.time() - cur.get("started_ts", time.time()), 1),
        "result": "ok" if rc == 0 else f"error ({rc})",
        "output": res.get("output") or "",
        "envi": res.get("envi") or "",
        "error": err,
        "run_id": cur["run_id"],
        "batch_id": cur.get("batch_id", ""),
        "version": cur.get("version", ""),
    }
    _append_history(row)


def _sorted_by_mtime(paths) -> list[Path]:
    entries: list[tuple[float, Path]] = []
    for p in paths:
        try:
            entries.append((p.stat().st_mtime, p))
        except OSError:
            continue
    return [p for _, p in sorted(entries, key=lambda x: x[0])]


def _prune(
    active_ids: set[str] | None = None,
    active_batch_ids: set[str] | None = None,
) -> None:
    """Cap the size of _run/ and _jobs.log so they do not grow forever."""
    keep_ids = active_ids or set()
    keep_batches = active_batch_ids or set()
    try:
        cfgs = _sorted_by_mtime(RUN_DIR.glob("*.cfg.json"))
        for old in cfgs[:-KEEP_RUNS]:
            rid = old.name[: -len(".cfg.json")]
            if rid in keep_ids:
                continue
            for suffix in (".cfg.json", ".log", ".result.json", ".result.json.tmp"):
                (RUN_DIR / f"{rid}{suffix}").unlink(missing_ok=True)
        batches = _sorted_by_mtime(RUN_DIR.glob("batch_*.json"))
        for old in batches[:-KEEP_RUNS]:
            bid = old.name[len("batch_") : -len(".json")]
            if bid in keep_batches:
                continue
            old.unlink(missing_ok=True)
    except Exception:
        pass
    try:
        if JOBS_LOG.exists():
            lines = JOBS_LOG.read_text().splitlines()
            if len(lines) > JOBS_LOG_MAX_LINES:
                tmp = JOBS_LOG.with_name(f".{JOBS_LOG.name}.{uuid.uuid4().hex[:6]}.tmp")
                tmp.write_text("\n".join(lines[-JOBS_LOG_MAX_LINES:]) + "\n")
                tmp.replace(JOBS_LOG)
    except Exception:
        pass


def _kill_process_group(pid: int) -> None:
    """Stop the job's whole process group, also when its first process already exited."""
    procgroup.kill_group(pid, b"polymer_job")


def _clear_stale_ancillary_locks() -> None:
    """A killed job can leave a meteo `.lock` behind that blocks the next download."""
    try:
        import setup_status as _st

        limit = time.time() - STALE_ANCILLARY_LOCK_S
        for p in Path(_st.ANCILLARY_DIR).rglob("*.lock"):
            if p.stat().st_mtime < limit:
                p.unlink(missing_ok=True)
    except OSError:
        pass


def _record_start_failure(item: dict, exc: Exception) -> None:
    res = RUN_DIR / f"{item['run_id']}.result.json"
    try:
        _write_json(res, {"run_id": item["run_id"], "rc": 1, "output": None,
                          "error": i18n.t("err.job.no_start", detail=exc)})
        _finalize({**item, "result": str(res)})
    except OSError:
        pass


def _fill_slots(running: list[dict], q: list[dict]) -> bool:
    """
    Start queued jobs while slots are free, moving them from `q` to `running`.
    Returns True when `q` or `running` changed.
    """
    if not q:
        return False
    # Never exceed the CPU cores allowed in Settings, whatever settings.json says.
    max_workers = min(_read_settings_unlocked()["max_workers"], get_resource_settings()["max_cores"])
    if not running:
        _clear_stale_ancillary_locks()
    changed = False
    while q and len(running) < max_workers:
        nxt = q[0]
        # A job stopped for using too much RAM next to others runs again on its own.
        if running and (nxt.get("solo") or any(c.get("solo") for c in running)):
            break
        try:
            started = _start(nxt, 1 if nxt.get("solo") else max_workers)
        except Exception as exc:  # one broken job must not block the queue for good
            q.pop(0)
            _record_start_failure(nxt, exc)
            changed = True
            continue
        q.pop(0)
        running.append(started)
        changed = True
    return changed


def _over_ram_budget(running: list[dict]) -> dict | None:
    """
    The per-job watchdog only sees its own job. When parallel jobs together use
    more than the RAM limit, return the most recently started one.
    """
    if len(running) < 2:
        return None
    limit_gb = get_resource_settings()["max_ram_gb"]
    if not limit_gb:
        return None
    total_kb = sum(procgroup.group_pss_kb(int(c["pid"])) or 0 for c in running)
    if total_kb <= limit_gb * 1024 * 1024:
        return None
    return max(running, key=lambda c: c.get("started_ts", 0))


def _requeue_solo(cur: dict, running: list[dict], q: list[dict]) -> None:
    print(f"[job_runner] RAM limit exceeded by parallel jobs: {cur['run_id']} will run again on its own", flush=True)
    _kill_process_group(int(cur["pid"]))
    Path(cur["result"]).unlink(missing_ok=True)
    running.remove(cur)
    item = {k: cur[k] for k in ("run_id", "batch_id", "index", "total", "version") if k in cur}
    q.insert(0, {**item, "cfg": cur.get("orig_cfg", cur["cfg"]), "solo": True})


def _phase_of(log_path: str) -> str:
    done, _total, phase = _progress(log_path)
    if not done and _write_stage_pct(log_path) is not None:
        return "processing"  # the meteo download lines above are history by now
    return phase


def _log_mark(log_path: str) -> list:
    """Changes when the log has new messages or a new percentage, not a redrawn bar."""
    try:
        text = Path(log_path).read_text(errors="replace")
    except OSError:
        return [0, None]
    return [len(_DASK_BAR_RE.sub("", text)), _write_stage_pct(log_path)]


def _stall_limit(phase: str, log_path: str) -> tuple[int, str]:
    """(seconds without activity allowed in `phase`, key of the error shown after them)."""
    if phase != "meteo":
        return STALL_LIMIT_S, "err.job.stalled"
    if _meteo_wait(log_path)[0]:
        return METEO_QUEUE_LIMIT_S, "err.job.meteo_queue_stalled"
    return METEO_LIMIT_S, "err.job.meteo_stalled"


def _stall_error(cur: dict) -> str | None:
    """
    The error to stop `cur` with when it is blocked, or None while it shows activity.

    Keeps its bookkeeping in cur["activity"]. While waiting for the meteo server,
    status and retry messages in the log are not progress.
    """
    if meteo_turn.is_waiting(cur["log"]):
        # Idle on purpose; the job holding the turn is watched. Start afresh after.
        cur.pop("activity", None)
        return None
    now = _clock()
    mark = cur.get("activity")
    if not isinstance(mark, dict) or "idle_s" not in mark or now < mark["ts"]:
        mark = None
    if mark and now - mark["ts"] < STALL_WINDOW_S:
        return None
    used = procgroup.group_activity(int(cur["pid"]))
    if used is None:
        return None  # no /proc: nothing to judge from
    cpu, moved = used
    phase = _phase_of(cur["log"])
    log = _log_mark(cur["log"])
    idle_s = 0.0
    if mark:
        gap = now - mark["ts"]
        busy = (
            phase != mark["phase"]
            or abs(cpu - mark["cpu"]) > STALL_CPU_SHARE * gap
            or abs(moved - mark["moved"]) > STALL_BYTES_PER_S * gap
            or (phase != "meteo" and log != mark["log"])
        )
        if not busy:
            # A long gap (computer asleep, app restarted) counts as two windows at most.
            idle_s = mark["idle_s"] + min(gap, 2 * STALL_WINDOW_S)
    cur["activity"] = {"ts": now, "cpu": cpu, "moved": moved, "log": log, "phase": phase, "idle_s": idle_s}
    limit, key = _stall_limit(phase, cur["log"])
    if idle_s < limit:
        return None
    print(f"[job_runner] stopping blocked job {cur['run_id']} (phase: {phase})", flush=True)
    return i18n.t(key, minutes=round(limit / 60), hours=round(limit / 3600))


def _stop_stalled(cur: dict, msg: str) -> None:
    _kill_process_group(int(cur["pid"]))
    res = Path(cur["result"])
    if _read_json(res, {}).get("rc") is not None:
        return  # it had finished, with a result of its own, and hung on exit
    try:
        with open(cur["log"], "a") as fh:
            fh.write(f"\n[polymer_job] ERROR: {msg}\n")
    except OSError:
        pass
    _write_json(res, {"run_id": cur["run_id"], "rc": 1, "output": None, "error": msg})


def poll() -> None:
    """Heartbeat: finalize finished jobs and start queued ones up to max_workers."""
    with _Lock():
        active = _read_active_unlocked()
        still_running: list[dict] = []
        finalized_any = False
        marks_changed = False

        for cur in active:
            pid = int(cur["pid"])
            has_res = Path(cur["result"]).exists()
            alive = _pid_alive(pid) and not procgroup.pid_reused(pid, str(cur["run_id"]).encode())
            if has_res or not alive:
                # Give a process that just wrote its result a moment to exit, then
                # stop lingering workers (RAM watchdog abort, crash, OOM kill) before
                # freeing the slot for the next queued job.
                procgroup.wait_group(pid, 0.5)
                _kill_process_group(pid)
                _finalize(cur)
                finalized_any = True
            else:
                mark = cur.get("activity")
                blocked = _stall_error(cur)
                marks_changed = marks_changed or cur.get("activity") != mark
                if blocked:
                    _stop_stalled(cur, blocked)
                    _finalize(cur)
                    finalized_any = True
                else:
                    still_running.append(cur)

        q = _read_queue_unlocked()
        requeued = _over_ram_budget(still_running)
        if requeued is not None:
            _requeue_solo(requeued, still_running, q)
        changed = finalized_any or requeued is not None
        try:
            changed = _fill_slots(still_running, q) or changed
        finally:
            if changed or marks_changed or len(still_running) != len(active):
                _write_json(ACTIVE, still_running)
                _write_json(QUEUE, q)
        if finalized_any:
            keep_ids = {c["run_id"] for c in still_running}
            keep_ids.update(it.get("run_id", "") for it in q if it.get("run_id"))
            keep_batches = {c.get("batch_id", "") for c in (*still_running, *q) if c.get("batch_id")}
            _prune(keep_ids, keep_batches)


def cancel(run_id: str | None = None) -> bool:
    """
    Cancel a single job (`run_id` active or queued), or cancel ALL jobs & clear
    the queue when `run_id` is None.
    """
    cancelled = False
    with _Lock():
        active = _read_active_unlocked()
        q = _read_queue_unlocked()

        if run_id is None:
            _write_json(QUEUE, [])
            for cur in active:
                _kill_process_group(int(cur["pid"]))
                res = Path(cur["result"])
                if not res.exists():
                    _write_json(
                        res,
                        {
                            "run_id": cur["run_id"],
                            "rc": 130,
                            "output": None,
                            "error": "cancelled",
                        },
                    )
                _finalize(cur)
                cancelled = True
            if q:
                cancelled = True
            _write_json(ACTIVE, [])
            if active:
                _prune()
            return cancelled

        # Try removing from queue first.
        new_q = [item for item in q if item.get("run_id") != run_id]
        if len(new_q) != len(q):
            _write_json(QUEUE, new_q)
            return True

        # Otherwise look among active jobs.
        remaining: list[dict] = []
        for cur in active:
            if cur.get("run_id") == run_id:
                _kill_process_group(int(cur["pid"]))
                res = Path(cur["result"])
                if not res.exists():
                    _write_json(
                        res,
                        {
                            "run_id": cur["run_id"],
                            "rc": 130,
                            "output": None,
                            "error": "cancelled",
                        },
                    )
                _finalize(cur)
                cancelled = True
            else:
                remaining.append(cur)

        if cancelled:
            # Fill freed slot immediately from queue if anything is waiting.
            try:
                _fill_slots(remaining, q)
            finally:
                _write_json(ACTIVE, remaining)
                _write_json(QUEUE, q)
            keep_ids = {c["run_id"] for c in remaining}
            keep_ids.update(it.get("run_id", "") for it in q if it.get("run_id"))
            keep_batches = {c.get("batch_id", "") for c in (*remaining, *q) if c.get("batch_id")}
            _prune(keep_ids, keep_batches)

    return cancelled


def _progress(log_path: str) -> tuple[int, int | None, str]:
    try:
        text = Path(log_path).read_text(errors="replace")
    except Exception:
        return 0, None, "reading"
    done = len(_PROC_RE.findall(text))
    m = _TOTAL_RE.search(text)
    total = int(m.group(1)) if m else None
    if done > 0:
        phase = "processing"
    else:
        low = text.lower()
        # Later phases win: the download lines stay in the log after it has ended.
        if "initializing output" in low or "starting processing" in low:
            phase = "starting"
        elif "download" in low and ("era5" in low or "meteo" in low or "ancillary" in low):
            phase = "meteo"
        else:
            phase = "reading"
    return done, total, phase


def log_tail(log_path: str, n: int = 400) -> str:
    try:
        lines = Path(log_path).read_text(errors="replace").splitlines()
        return "\n".join(lines[-n:])
    except Exception:
        return ""


def get_log(run_id: str, tail: int = 400) -> str:
    """Safely read the log of `run_id`."""
    if not _RUN_ID_RE.match(run_id or ""):
        return ""
    return log_tail(str(RUN_DIR / f"{run_id}.log"), n=tail)


def get_job_config(run_id: str) -> dict | None:
    """Return the saved job config dict for `run_id`, or None if not found."""
    if not _RUN_ID_RE.match(run_id or ""):
        return None
    cfg_path = RUN_DIR / f"{run_id}.cfg.json"
    if cfg_path.is_file():
        data = _read_json(cfg_path, None)
        if isinstance(data, dict):
            return data
    if RUN_DIR.is_dir():
        for bp in sorted(RUN_DIR.glob("batch_*.json"), reverse=True):
            items = _read_json(bp, [])
            if isinstance(items, list):
                for it in items:
                    if isinstance(it, dict) and it.get("run_id") == run_id and isinstance(it.get("cfg"), dict):
                        return it["cfg"]
    return None


def protected_run_ids() -> set[str]:
    """Run IDs currently active or queued (must not be deleted during cleanup)."""
    with _Lock():
        active = _read_active_unlocked()
        q = _read_json(QUEUE, [])
    ids = {str(it.get("run_id")) for it in active if it.get("run_id")}
    ids.update(str(it.get("run_id")) for it in q if it.get("run_id"))
    return ids


def protected_batch_ids() -> set[str]:
    """Batch IDs currently active or queued (protect their batch_*.json during cleanup)."""
    with _Lock():
        active = _read_active_unlocked()
        q = _read_json(QUEUE, [])
    bids = {str(it.get("batch_id")) for it in active if it.get("batch_id")}
    bids.update(str(it.get("batch_id")) for it in q if it.get("batch_id"))
    return bids


def _sensor_of(cfg: dict) -> str:
    return cfg.get("sensor_detected") or cfg.get("sensor", "auto")


def _write_stage_pct(log_path: str) -> float | None:
    """Percentage of the v5 computation, once Polymer has started writing the output."""
    try:
        text = Path(log_path).read_text(errors="replace")
    except OSError:
        return None
    writing = None
    for writing in _WRITING_RE.finditer(text):
        pass
    if writing is None:
        return None
    found = _DASK_PCT_RE.findall(text, writing.end())
    return float(min(100, int(found[-1]))) if found else None


def _meteo_wait(log_path: str) -> tuple[str | None, int | None]:
    """
    ("queued" | "preparing", seconds since the request) while the last Copernicus
    request of the log is not ready, else (None, None).
    """
    try:
        text = Path(log_path).read_text(errors="replace")
    except OSError:
        return None, None
    request = None
    for request in _CDS_REQUEST_RE.finditer(text):
        pass
    if request is None:
        return None, None
    statuses = _CDS_STATUS_RE.findall(text, request.end())
    last = statuses[-1] if statuses else "accepted"
    state_ = {"accepted": "queued", "running": "preparing"}.get(last)
    if state_ is None:
        return None, None
    try:
        sent = datetime.strptime(request.group(1), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return state_, None
    return state_, max(0, round((datetime.now() - sent).total_seconds()))


def _format_active(cur: dict, fallback_dur_s: float | None = None) -> dict:
    done, total, phase = _progress(cur["log"])
    mp = (cur["cfg"].get("polymer_kwargs") or {}).get("multiprocessing", 0)
    if mp and done:
        # With worker processes Polymer v4 prints every block as it is queued, not
        # as it completes, so the count says nothing about progress.
        done, total = 0, None
    elapsed = max(0, round(time.time() - cur.get("started_ts", time.time())))
    eta_s: int | None = None
    eta_estimated = False
    progress_pct: float | None = None

    write_pct = None if done else _write_stage_pct(cur["log"])
    if write_pct is not None:
        phase = "processing"  # the meteo download lines above are history by now

    if write_pct:
        # Finishing touches still follow 100%.
        progress_pct = min(99.0, write_pct)
        eta_s = max(1, int(elapsed / write_pct * (100.0 - write_pct)))
        eta_estimated = True
    elif total and total > 0:
        progress_pct = round(min(100.0, (done / total) * 100.0), 1)
        if done > 0 and done < total:
            eta_s = max(1, int(elapsed / done * (total - done)))
        elif done >= total:
            eta_s = 0
    elif fallback_dur_s and fallback_dur_s > 0 and phase != "meteo":
        eta_s = max(0, int(round(fallback_dur_s - elapsed)))
        eta_estimated = True
        progress_pct = round(min(95.0, (elapsed / fallback_dur_s) * 100.0), 1)

    meteo_state, meteo_wait_s = _meteo_wait(cur["log"]) if phase == "meteo" else (None, None)
    if meteo_turn.is_waiting(cur["log"]):
        phase, meteo_state, meteo_wait_s = "meteo", "turn", None
        progress_pct, eta_s, eta_estimated = None, None, False

    return {
        "run_id": cur["run_id"],
        "meteo_state": meteo_state,
        "meteo_wait_s": meteo_wait_s,
        "meteo_limit_s": METEO_QUEUE_LIMIT_S,
        "input": cur["cfg"].get("input", ""),
        "input_name": Path(cur["cfg"].get("input", "")).name,
        "sensor": _sensor_of(cur["cfg"]),
        "api": cur["cfg"].get("api", "auto"),
        "batch_id": cur.get("batch_id", ""),
        "index": cur.get("index", 1),
        "total_in_batch": cur.get("total", 1),
        "started": cur.get("started", ""),
        "elapsed_s": elapsed,
        "eta_s": eta_s,
        "eta_estimated": eta_estimated,
        "progress_pct": progress_pct,
        "blocks_done": done,
        "blocks_total": total,
        "phase": phase,
        "log": cur["log"],
        "mp": mp,
    }


def _estimate_avg_task_duration(
    active_views: list[dict],
    completed_rows: list[dict],
    history_rows: list[dict],
) -> float | None:
    """Estimate typical duration (s) of a single task from batch/active/history."""
    # 1) Completed successful tasks from the active batch(es)
    batch_ok = [
        float(r["duration_s"])
        for r in completed_rows
        if r.get("result") == "ok" and float(r.get("duration_s") or 0) > 0
    ]
    if batch_ok:
        return sum(batch_ok) / len(batch_ok)

    # 2) Projected total duration of active tasks that report block progress
    projected: list[float] = []
    for av in active_views:
        if av.get("blocks_total") and av.get("blocks_done", 0) > 0 and av.get("elapsed_s", 0) > 0:
            projected.append(av["elapsed_s"] * av["blocks_total"] / av["blocks_done"])
    if projected:
        return sum(projected) / len(projected)

    # 3) Recent successful runs in history (prefer matching sensor)
    active_sensors = {av.get("sensor", "auto") for av in active_views}
    hist_ok = [
        float(r["duration_s"])
        for r in history_rows[:30]
        if r.get("result") == "ok"
        and float(r.get("duration_s") or 0) > 0
        and (not active_sensors or r.get("sensor", "auto") in active_sensors)
    ]
    if not hist_ok:
        hist_ok = [
            float(r["duration_s"])
            for r in history_rows[:30]
            if r.get("result") == "ok" and float(r.get("duration_s") or 0) > 0
        ]
    if hist_ok:
        return sum(hist_ok[:10]) / min(len(hist_ok), 10)
    return None


def _compute_batch_progress(
    active_views: list[dict],
    queue_views: list[dict],
    max_workers: int,
    history_rows: list[dict],
) -> dict:
    """Overall multi-task progress bar and parallel-aware total ETA."""
    active_batches = sorted(
        {
            x.get("batch_id", "")
            for x in (*active_views, *queue_views)
            if x.get("batch_id")
        }
    )
    if not active_batches:
        return {
            "active_batches": [],
            "total_tasks": 0,
            "completed_tasks": 0,
            "ok_tasks": 0,
            "failed_tasks": 0,
            "active_tasks": 0,
            "queued_tasks": 0,
            "overall_pct": 0.0,
            "batch_eta_s": None,
            "avg_task_s": None,
        }

    batch_set = set(active_batches)
    done_rows = [r for r in history_rows if r.get("batch_id") in batch_set]
    ok_tasks = sum(1 for r in done_rows if r.get("result") == "ok")
    failed_tasks = len(done_rows) - ok_tasks
    completed_tasks = len(done_rows)
    active_tasks = len(active_views)
    queued_tasks = len(queue_views)
    total_tasks = max(completed_tasks + active_tasks + queued_tasks, 1)

    avg_dur = _estimate_avg_task_duration(active_views, done_rows, history_rows)

    # Fractional progress across active tasks
    active_frac_sum = 0.0
    for av in active_views:
        if av.get("progress_pct") is not None:
            active_frac_sum += min(1.0, max(0.0, av["progress_pct"] / 100.0))
        elif avg_dur and avg_dur > 0 and av.get("phase") != "meteo":
            active_frac_sum += min(0.95, av.get("elapsed_s", 0) / avg_dur)

    overall_pct = round(
        min(100.0, ((completed_tasks + active_frac_sum) / total_tasks) * 100.0), 1
    )

    # Greedy worker-slot simulation for total ETA across serial (W=1) and parallel (W>1)
    batch_eta_s: int | None = None
    slots: list[float] = []
    can_estimate = True
    for av in active_views:
        if av.get("eta_s") is not None:
            slots.append(float(av["eta_s"]))
        elif avg_dur is not None and av.get("phase") != "meteo":
            slots.append(max(0.0, avg_dur - float(av.get("elapsed_s", 0))))
        else:
            can_estimate = False
            break

    if can_estimate:
        w = max(1, int(max_workers))
        if len(slots) > w:  # the limit was lowered: queued jobs wait for the longest ones
            slots = sorted(slots)[-w:]
        while len(slots) < w and queued_tasks > 0:
            slots.append(0.0)
        if queued_tasks > 0:
            if avg_dur is None:
                can_estimate = False
            else:
                for _ in range(queued_tasks):
                    idx = min(range(len(slots)), key=lambda i: slots[i])
                    slots[idx] += avg_dur
        if can_estimate and slots:
            batch_eta_s = max(0, int(round(max(slots))))

    return {
        "active_batches": active_batches,
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "ok_tasks": ok_tasks,
        "failed_tasks": failed_tasks,
        "active_tasks": active_tasks,
        "queued_tasks": queued_tasks,
        "overall_pct": overall_pct,
        "batch_eta_s": batch_eta_s,
        "avg_task_s": round(avg_dur, 1) if avg_dur is not None else None,
    }


def _apply_fallback_eta(view: dict, fallback_dur_s: float | None) -> dict:
    """Fill estimated ETA/progress when block totals are unavailable without re-reading logs."""
    if view.get("blocks_total") and view["blocks_total"] > 0:
        return view
    if fallback_dur_s and fallback_dur_s > 0 and view.get("phase") != "meteo":
        elapsed = view.get("elapsed_s", 0)
        view = {
            **view,
            "eta_s": max(0, int(round(fallback_dur_s - elapsed))),
            "eta_estimated": True,
            "progress_pct": round(min(95.0, (elapsed / fallback_dur_s) * 100.0), 1),
        }
    return view


def has_active_jobs() -> bool:
    """Return True if any Polymer job is currently running or queued."""
    poll()
    with _Lock():
        active = _read_active_unlocked()
        q = _read_queue_unlocked()
    return bool(active or q)


def state() -> dict:
    """Snapshot for the UI. Call poll() first."""
    with _Lock():
        active = _read_active_unlocked()
        q = _read_queue_unlocked()
        max_workers = _read_settings_unlocked()["max_workers"]
    history_rows = read_history() if (active or q) else []

    # Read each active log once, then apply fallback ETA in-memory for tasks without blocks_total.
    prelim_views = [_format_active(c) for c in active]
    active_batches = {
        x.get("batch_id", "") for x in (*active, *q) if x.get("batch_id")
    }
    done_in_batches = [r for r in history_rows if r.get("batch_id") in active_batches]
    avg_dur = _estimate_avg_task_duration(prelim_views, done_in_batches, history_rows)

    active_views = [_apply_fallback_eta(v, avg_dur) for v in prelim_views]
    queue_views = [
        {
            "run_id": it.get("run_id", ""),
            "input": it.get("cfg", {}).get("input", ""),
            "input_name": Path(it.get("cfg", {}).get("input", "")).name,
            "sensor": _sensor_of(it.get("cfg", {})),
            "api": it.get("cfg", {}).get("api", "auto"),
            "batch_id": it.get("batch_id", ""),
            "index": it.get("index", 1),
            "total_in_batch": it.get("total", 1),
        }
        for it in q
    ]

    batch_progress = _compute_batch_progress(
        active_views, queue_views, max_workers, history_rows
    )

    snap: dict = {
        "running": len(active_views) > 0,
        "counts": {
            "running": len(active_views),
            "queued": len(queue_views),
        },
        "active": active_views,
        "queued": len(queue_views),
        "queue": queue_views,
        "max_workers": max_workers,
        "batch_progress": batch_progress,
        "resources": system_resources(),
        "resource_settings": get_resource_settings(),
    }
    # Backward-compatible top-level summary from the first active job.
    if active_views:
        first = active_views[0]
        snap.update(
            {
                "run_id": first["run_id"],
                "input": first["input"],
                "sensor": first["sensor"],
                "batch_id": first["batch_id"],
                "index": first["index"],
                "total_in_batch": first["total_in_batch"],
                "started": first["started"],
                "elapsed_s": first["elapsed_s"],
                "eta_s": first["eta_s"],
                "blocks_done": first["blocks_done"],
                "blocks_total": first["blocks_total"],
                "log": first["log"],
            }
        )
    return snap
