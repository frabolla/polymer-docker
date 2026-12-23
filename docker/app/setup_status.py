"""
Status checks shown in the 'Setup status' sidebar, plus auxiliary-data
integrity verification.
"""
from __future__ import annotations

import os
import json
import re
import shutil
from pathlib import Path, PurePosixPath, PureWindowsPath

AUXDATA_DIR = Path(
    os.environ.get("DIR_POLYMER_AUXDATA", os.environ.get("DIR_STATIC", "/data/auxdata/static"))
)
ANCILLARY_DIR = Path(
    os.environ.get("DIR_POLYMER_ANCILLARY", os.environ.get("DIR_ANCILLARY", "/data/ancillary"))
)
INPUT_DIR = Path("/data/input")
OUTPUT_DIR = Path("/data/output")

# Files "python -m polymer.get_auxdata" must have produced, with a rough minimum
# size in bytes for the ones large enough that a truncated download is obvious.
# (The full manifest is in polymer/get_auxdata.py.)
AUXDATA_REQUIRED: list[tuple[str, int]] = [
    ("generic/LUT.hdf", 5_000_000),
    ("common/no2_climatology.hdf", 100_000),
    ("common/trop_f_no2_200m.hdf", 10_000),
    ("common/morel_fq.dat", 10_000),
    ("common/AboveRrs_gCoef_w0.dat", 1_000),
    ("common/pope97.dat", 500),
    ("common/k_oz.csv", 200),
]

AUXDATA_SENTINEL = AUXDATA_DIR / "generic" / "LUT.hdf"

# System requirement thresholds (MB = MiB). Using 7400 MiB for the "8 GB" tier
# accounts for hypervisor/kernel reservations on 8 GB hosts & Docker VMs (~7.6-8.0 GiB).
MIN_RAM_MB = 7400
RECOMMENDED_RAM_MB = 15000
MIN_RUN_DISK_MB = 250.0
DISK_SAFETY_MARGIN_MB = 250.0


def ram_tier(mem_total_mb: int | float | None) -> str:
    """Classify memory capacity into 'low' (<8 GB), 'minimal' (8-15 GB), 'optimal' (16+ GB), or 'unknown'."""
    if mem_total_mb is None:
        return "unknown"
    try:
        val = float(mem_total_mb)
    except (TypeError, ValueError):
        return "unknown"
    if val <= 0:
        return "unknown"
    if val < MIN_RAM_MB:
        return "low"
    if val < RECOMMENDED_RAM_MB:
        return "minimal"
    return "optimal"


def host_ram_mb() -> int | None:
    """Optional host physical RAM (MiB) forwarded by the launcher via POLYMER_HOST_RAM_MB."""
    raw = os.environ.get("POLYMER_HOST_RAM_MB", "").strip()
    if not raw:
        return None
    try:
        val = int(float(raw))
        return val if val > 0 else None
    except (TypeError, ValueError):
        return None


def cython_modules_ok() -> bool:
    try:
        import polymer.polymer_main  # noqa: F401
        import polymer.water  # noqa: F401
        import polymer.kmeans1d  # noqa: F401
        return True
    except Exception:
        return False


def verify_auxdata() -> tuple[bool, list[str]]:
    """
    Check the required auxiliary files exist and are not obviously truncated.

    Returns (ok, problems). `problems` lists human-readable issues; empty when ok.
    Tolerant of a file disappearing mid-check (a concurrent download renaming
    its temp file): that just reads as "missing" this time round.
    """
    problems: list[str] = []
    for rel, min_size in AUXDATA_REQUIRED:
        p = AUXDATA_DIR / rel
        try:
            size = p.stat().st_size
        except OSError:
            problems.append(f"missing: {rel}")
            continue
        if size < min_size:
            problems.append(
                f"too small: {rel} ({size} B < {min_size} B) — "
                "download likely incomplete"
            )
    return (not problems), problems


def auxdata_present() -> bool:
    return verify_auxdata()[0]


def auxdata_size_mb() -> float:
    """
    Total size of the auxdata folder, in MB.

    Runs while the download is writing/renaming files (the Setup panel calls it
    every ~2 s), so every stat() is guarded: a file that vanishes between
    rglob() yielding it and stat() is simply skipped.
    """
    if not AUXDATA_DIR.exists():
        return 0.0
    total = 0
    try:
        for f in AUXDATA_DIR.rglob("*"):
            try:
                if f.is_file() and not f.is_symlink():
                    total += f.stat().st_size
            except OSError:
                continue
    except OSError:
        pass
    return total / (1024 * 1024)


def list_input_products() -> list[str]:
    """
    List candidate Level-1 products in /data/input.

    Top-level files and folders, plus one level of `*/GRANULE/*` (Sentinel-2
    products are often given as the granule directory inside a `.SAFE` folder).
    """
    if not INPUT_DIR.exists():
        return []
    out: list[str] = []
    try:
        entries = sorted(INPUT_DIR.iterdir())
    except OSError:
        return []
    for p in entries:
        if p.name.startswith("."):
            continue
        if p.name.startswith("PRS_L2C_STD_"):
            continue  # PRISMA L2C is a companion of the L1, not a product to pick
        out.append(p.name)
        granule = p / "GRANULE"
        try:
            granules = sorted(granule.iterdir()) if granule.is_dir() else []
        except OSError:
            granules = []
        if granules:
            for g in granules:
                if g.is_dir() and not g.name.startswith("."):
                    out.append(f"{p.name}/GRANULE/{g.name}")
    return out


def overall_ready() -> bool:
    return cython_modules_ok() and auxdata_present()


def free_space_mb(path: str | Path = "/data") -> float:
    """Free space on the filesystem holding `path`, in MB (0 on error)."""
    try:
        target = Path(path)
        while not target.exists() and target != target.parent:
            target = target.parent
        return shutil.disk_usage(str(target)).free / (1024 * 1024)
    except Exception:
        return 0.0


def same_filesystem(path_a: str | Path, path_b: str | Path) -> bool:
    """Return True when `path_a` and `path_b` reside on the same underlying filesystem."""
    try:
        a = Path(path_a)
        while not a.exists() and a != a.parent:
            a = a.parent
        b = Path(path_b)
        while not b.exists() and b != b.parent:
            b = b.parent
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return False


def path_size_bytes(path: str | Path) -> int:
    """Total byte size of a file or directory tree using fast non-symlink-following scandir."""
    p = str(path)
    try:
        st = os.lstat(p)
    except OSError:
        return 0
    import stat as _stat

    if _stat.S_ISLNK(st.st_mode):
        try:
            st = os.stat(p)
        except OSError:
            return 0
    if _stat.S_ISREG(st.st_mode):
        return st.st_size
    if not _stat.S_ISDIR(st.st_mode):
        return 0

    total = 0
    stack = [p]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def product_size_bytes(path: str | Path) -> int:
    """Byte size of a Level-1 product, including PRISMA L2C companion when present."""
    p = Path(path)
    total = path_size_bytes(p)
    comp = prisma_l2c_name(p.name)
    if comp:
        comp_path = p.parent / comp
        if comp_path.exists():
            total += path_size_bytes(comp_path)
    return total


def disk_spaces() -> dict[str, float | bool]:
    """Free space (MiB) reported separately for input, output, and cache/ancillary mounts."""
    in_path = INPUT_DIR if INPUT_DIR.exists() else Path("/data")
    out_path = OUTPUT_DIR if OUTPUT_DIR.exists() else Path("/data")
    if ANCILLARY_DIR.exists():
        data_path = ANCILLARY_DIR
    elif AUXDATA_DIR.exists():
        data_path = AUXDATA_DIR
    else:
        data_path = out_path
    return {
        "input_free_mb": round(free_space_mb(in_path), 1),
        "output_free_mb": round(free_space_mb(out_path), 1),
        "data_free_mb": round(free_space_mb(data_path), 1),
        "shared_output_data": same_filesystem(out_path, data_path),
    }


# PRISMA needs BOTH files: the L1 the user selects AND the matching L2C product
# in the same folder (polymer/level1_prisma.py reads geometry from the L2C).
_PRISMA_L1_PREFIX = "PRS_L1_STD_OFFL_"
_PRISMA_L2C_PREFIX = "PRS_L2C_STD_"


def prisma_l2c_name(l1_name: str) -> str | None:
    """Expected PRISMA L2C companion file name for an L1 name (None if not a PRISMA L1)."""
    base = Path(l1_name).name
    if not base.startswith(_PRISMA_L1_PREFIX):
        return None
    return base.replace(_PRISMA_L1_PREFIX, _PRISMA_L2C_PREFIX, 1)


def missing_prisma_companion(l1_path: str | Path) -> str | None:
    """The L2C companion file name if PRISMA requires it and it is absent, else None."""
    p = Path(l1_path)
    comp = prisma_l2c_name(p.name)
    if comp is None:
        return None
    return None if (p.parent / comp).exists() else comp


# ------------------------------------------------------------ working folders
# The container's /data/input and /data/output are Docker bind mounts, so where
# they live on the host is decided *before* the container starts. The interface
# writes the user's choice to config/dirs.env; the launcher passes it to
# `docker compose --env-file` on the next start.
CONFIG_DIR = Path(os.environ.get("HOME", "/data/config"))
WORKDIRS_FILE = CONFIG_DIR / "dirs.env"
_WORKDIR_KEYS = {"input": "POLYMER_INPUT_DIR", "output": "POLYMER_OUTPUT_DIR"}


def _host_base() -> str:
    return os.environ.get("POLYMER_HOST_DIR", "").strip()


def default_workdirs() -> dict[str, str]:
    base = _host_base()
    if not base:
        return {name: "" for name in ("input", "output", "config")}
    sep = "\\" if re.match(r"^[A-Za-z]:[\\/]", base) else "/"
    clean = base.rstrip("/\\")
    return {name: f"{clean}{sep}{name}" for name in ("input", "output", "config")}


def load_workdirs() -> dict:
    """Effective host paths for input/output/config, plus whether they are custom."""
    dirs = default_workdirs()
    custom = False
    try:
        for line in WORKDIRS_FILE.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            for name, env in _WORKDIR_KEYS.items():
                if k.strip() == env and v.strip():
                    dirs[name] = v.strip()
                    custom = True
    except FileNotFoundError:
        pass
    except Exception:
        pass
    dirs["custom"] = custom
    return dirs


# A chosen folder becomes a read-write bind mount of a container that runs as
# root, so system locations and whole disks are refused.
# Compared in lower case: macOS volumes are case-insensitive ("/ETC" is "/etc").
_POSIX_SYSTEM = {
    "bin", "boot", "dev", "etc", "lib", "lib32", "lib64", "libx32", "proc", "root",
    "run", "sbin", "srv", "sys", "usr", "var", "private", "system", "library",
    "applications", "cores",
}
_POSIX_TOO_BROAD = {"/home", "/users", "/volumes", "/mnt", "/media", "/opt", "/tmp"}
_WINDOWS_SYSTEM = {"windows", "program files", "program files (x86)", "programdata", "users"}
# `$` would be expanded by `docker compose --env-file`; quotes / `#` / control
# characters would change how the line is parsed. `:` (outside a Windows drive
# letter) would split the `host:container` volume syntax of docker-compose.yml.
_BAD_CHARS = re.compile(r'[\x00-\x1f\x7f\u0085\u2028\u2029$"\'`#]')


def validate_workdir(value: str) -> str | None:
    """
    Check a host folder typed in the "change folders" dialog.

    Returns None when acceptable (an empty value means "use the default"), else a
    reason code: "chars", "relative", "root", "system" or "parent".
    """
    value = (value or "").strip()
    if not value:
        return None
    if _BAD_CHARS.search(value):
        return "chars"
    if re.match(r"^[A-Za-z]:[\\/]", value):  # Windows drive path
        if ":" in value[2:]:
            return "chars"
        wp = PureWindowsPath(value)
        if ".." in wp.parts:
            return "parent"
        rest = [x.lower() for x in wp.parts[1:]]
        if not rest:
            return "root"
        if rest[0] in _WINDOWS_SYSTEM and (rest[0] != "users" or len(rest) < 2):
            return "system"
        return None
    if value.startswith("/"):
        if ":" in value:
            return "chars"
        if value.startswith("//"):  # UNC-style or doubled root: not a plain folder
            return "system"
        pp = PurePosixPath(value)
        if ".." in pp.parts:
            return "parent"
        rest = pp.parts[1:]
        if not rest:
            return "root"
        if rest[0].lower() in _POSIX_SYSTEM or str(pp).lower().rstrip("/") in _POSIX_TOO_BROAD:
            return "system"
        return None
    return "relative"


def _folder_stats(root: Path, skip_names: set[str] | None = None) -> tuple[float, int]:
    """Return `(size_mb, file_count)` under `root`, tolerating concurrent changes."""
    if not root.is_dir():
        return 0.0, 0
    total = 0
    count = 0
    skip = skip_names or set()
    try:
        for f in root.rglob("*"):
            if f.name in skip or f.name.startswith("."):
                continue
            try:
                if f.is_file() and not f.is_symlink():
                    total += f.stat().st_size
                    count += 1
            except OSError:
                continue
    except OSError:
        pass
    return round(total / (1024 * 1024), 2), count


_PROTECTED_RUN_FILES = {
    "settings.json",
    "active.json",
    "queue.json",
    "benchmark.json",
    "auxdata.json",
    "auxdata.lock",
    "auxdata.result.json",
}


def storage_summary() -> dict:
    """Return size (MB) and file counts of cleanable cache/log folders."""
    gsw_dir = AUXDATA_DIR.parent / "gsw"
    run_dir = OUTPUT_DIR / "_run"
    anc_mb, anc_n = _folder_stats(ANCILLARY_DIR)
    gsw_mb, gsw_n = _folder_stats(gsw_dir)
    run_mb, run_n = _folder_stats(run_dir, skip_names=_PROTECTED_RUN_FILES)
    spaces = disk_spaces()
    return {
        "ancillary": {"size_mb": anc_mb, "files": anc_n},
        "gsw_cache": {"size_mb": gsw_mb, "files": gsw_n},
        "run_logs": {"size_mb": run_mb, "files": run_n},
        "free_space_mb": spaces["output_free_mb"],
        "input_free_space_mb": spaces["input_free_mb"],
        "output_free_space_mb": spaces["output_free_mb"],
    }


def _aux_download_running(run_dir: Path) -> bool:
    """True only while the auxiliary-data download process is actually alive."""
    if (run_dir / "auxdata.result.json").exists():
        return False
    try:
        pid = int(json.loads((run_dir / "auxdata.json").read_text(encoding="utf-8"))["pid"])
        os.kill(pid, 0)
    except PermissionError:
        return True
    except Exception:
        return False
    return True


def cleanup_storage(
    targets: list[str],
    protected_run_ids: set[str] | None = None,
    protected_batch_ids: set[str] | None = None,
) -> dict:
    """
    Delete cached files in selected safe targets (`ancillary`, `gsw_cache`, `run_logs`).
    Preserves directory skeletons and active/queued job files.
    """
    allowed = {"ancillary", "gsw_cache", "run_logs"}
    picked = [t for t in (targets or []) if t in allowed]
    protected = {str(r) for r in (protected_run_ids or set()) if r}
    protected_batches = {str(b) for b in (protected_batch_ids or set()) if b}
    freed = 0
    deleted = 0
    skipped: list[str] = []

    run_dir = OUTPUT_DIR / "_run"
    aux_active = _aux_download_running(run_dir)
    if protected:
        # A queued or running job may be reading the downloaded meteo/GSW files.
        skipped = [t for t in picked if t in ("ancillary", "gsw_cache")]
        picked = [t for t in picked if t not in skipped]

    def _delete_files(base: Path, protect_run: bool = False) -> None:
        nonlocal freed, deleted
        if not base.is_dir():
            return
        for p in list(base.rglob("*")):
            if p.name.startswith("."):
                continue
            if protect_run:
                if p.name in _PROTECTED_RUN_FILES:
                    continue
                if aux_active and p.name == "auxdata.log":
                    continue
                if any(p.name.startswith(f"{rid}.") for rid in protected):
                    continue
                if any(p.name == f"batch_{bid}.json" for bid in protected_batches):
                    continue
            try:
                if p.is_symlink() or not p.is_file():
                    continue
                sz = p.stat().st_size
                p.unlink()
                freed += sz
                deleted += 1
            except OSError:
                continue

    if "ancillary" in picked:
        _delete_files(ANCILLARY_DIR)  # same scope as storage_summary()
    if "gsw_cache" in picked:
        _delete_files(AUXDATA_DIR.parent / "gsw")
    if "run_logs" in picked:
        _delete_files(run_dir, protect_run=True)

    return {
        "deleted_files": deleted,
        "skipped": skipped,
        "freed_mb": round(freed / (1024 * 1024), 2),
        "summary": storage_summary(),
    }


def _other_env_lines() -> list[str]:
    """Settings in dirs.env that are not ours (POLYMER_PORT, POLYMER_DNS, ...)."""
    try:
        text = WORKDIRS_FILE.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    ours = tuple(_WORKDIR_KEYS.values())
    return [
        line
        for line in text.splitlines()
        if line.strip()
        and not line.lstrip().startswith("#")
        and line.partition("=")[0].strip() not in ours
    ]


def _write_env(lines: list[str]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = WORKDIRS_FILE.with_name(WORKDIRS_FILE.name + ".tmp")
    header = "# Written by the Polymer interface. Delete to restore the defaults."
    tmp.write_text("\n".join([header, *lines]) + "\n", encoding="utf-8")
    tmp.replace(WORKDIRS_FILE)


def save_workdirs(input_dir: str, output_dir: str) -> None:
    """Persist an input/output override for the next container start.

    Raises ValueError(reason_code) if either folder is refused by validate_workdir().
    """
    for value in (input_dir, output_dir):
        reason = validate_workdir(value)
        if reason:
            raise ValueError(reason)
    lines = _other_env_lines()
    for value, env in ((input_dir, "POLYMER_INPUT_DIR"), (output_dir, "POLYMER_OUTPUT_DIR")):
        value = (value or "").strip()
        if value:
            lines.append(f"{env}={value}")
    _write_env(lines)


def clear_workdirs() -> None:
    others = _other_env_lines()
    if others:
        _write_env(others)
    else:
        WORKDIRS_FILE.unlink(missing_ok=True)


def app_version() -> str:
    """Version string: env var, then /app/VERSION, then 'dev'."""
    v = os.environ.get("POLYMER_GUI_VERSION", "").strip()
    if v and v != "dev":
        return v
    try:
        f = Path(__file__).parent / "VERSION"
        t = f.read_text(encoding="utf-8").strip()
        if t:
            return t
    except Exception:
        pass
    return v or "dev"


def polymer_version() -> str:
    """Upstream Polymer version from env, pyproject.toml, or package metadata."""
    v = os.environ.get("POLYMER_VERSION", "").strip()
    if v:
        return v.lstrip("vV") if len(v) > 1 and v[0] in ("v", "V") and v[1].isdigit() else v
    try:
        import tomllib

        here = Path(__file__).resolve()
        candidates = [Path("/opt/polymer/pyproject.toml"), here.parent / "pyproject.toml"]
        if len(here.parents) > 2:
            candidates.append(here.parents[2] / "pyproject.toml")
        for candidate in candidates:
            if candidate.is_file():
                data = tomllib.loads(candidate.read_text(encoding="utf-8"))
                pv = str((data.get("project") or {}).get("version") or "").strip()
                if pv:
                    return pv.lstrip("vV") if len(pv) > 1 and pv[0] in ("v", "V") and pv[1].isdigit() else pv
    except Exception:
        pass
    try:
        from importlib.metadata import version as _pkg_version

        pv = _pkg_version("polymer").strip()
        if pv:
            return pv.lstrip("vV") if len(pv) > 1 and pv[0] in ("v", "V") and pv[1].isdigit() else pv
    except Exception:
        pass
    return "?"
