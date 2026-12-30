#!/usr/bin/env python
"""
Run a single Polymer job as an independent subprocess (v4 or v5 API).

Usage:
    python polymer_job.py --config /path/to/job.json [--run-id ID] [--result PATH]

Structure of job.json:
{
    "input":   "/data/input/S3A_..._.SEN3",
    "sensor":  "auto" | "OLCI" | "MSI" | "MERIS" | "MODIS" | "VIIRS"
                     | "SeaWiFS" | "PRISMA" | "LANDSAT8" | "HICO"
                     | "PACE_OCI" | "HYPSO" | "ENMAP" | "SGLI"
                     | "VENUS" | "HAWKEYE",
    "api":     "auto" | "v4" | "v5",
    "output_dir": "/data/output",
    "output_name": "",           # optional: explicit file name
    "fmt":     "netcdf4" | "hdf4",
    "postprocess_olci": false,   # optional: apply polymer.postprocess_olci (STREAK + CLOUD_EDGE)
    "resolution": "60",          # MSI only: "10" | "20" | "60"
    "ancillary": "auto" | "NASA" | "ERA5" | "none",
    "landmask": "mask" | "process" | "gsw",
    "process_land": false,       # optional: clear LAND bit even when using GSW/default
    "gsw_threshold": 50.0,       # GSW water-% threshold (0..100)
    "gsw_agg": 1,                # GSW aggregation factor (power of 2: 1,2,4,8,16)
    "external_mask_path": "",    # optional: path inside /data/ to an .nc/.hdf mask file
    "preset": "none" | "v3_5" | "minabs2_OLCI" | "minabs2_MSI",
    "l1_kwargs":     {"sline": 0, "eline": -1, "scol": 0, "ecol": -1},
    "polymer_kwargs": {"multiprocessing": 2, "normalize": 3, ...},
    "v5_kwargs":     {"dem": "", "split_bands": "auto", "outputs": "tags",
                      "outputs_tags": ["level2"], "chunks": null}
}

The subprocess prints progress to stdout:
  [polymer_job] BLOCKS_TOTAL <n|unknown>   once, near the start
  Processing block: ...                     one line per block (from Polymer v4)
  [polymer_job] COMPLETED -> <path>         on success
It exits 0 on success, 1 on error (full traceback on stderr). If --result is
given, a small JSON summary is written there on exit.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import signal
import threading
import sys
import traceback
from pathlib import Path

import credentials as cred
import i18n
import meteo_turn
import procgroup
import setup_status as _status

DATA_ROOT = Path(os.environ.get("DIR_DATA", "/data"))
GSW_DIR = DATA_ROOT / "auxdata" / "gsw"

# Readers whose constructor accepts `landmask=` (Level1_NASA / the generic
# Level1 dispatcher do not).
_LANDMASK_SENSORS = {"olci", "msi", "meris", "prisma", "hico", "landsat8"}
_ALTITUDE_SENSORS = {"olci", "msi", "meris", "modis", "viirs", "seawifs", "landsat8", "auto", ""}
_V4_NEEDS_METEO_SENSORS = {"modis", "viirs", "seawifs", "landsat8", "hico", "msi"}
_ASCII_SENSORS = {
    "olci": "OLCI",
    "meris": "MERIS",
    "modis": "MODIS",
    "viirs": "VIIRS",
    "seawifs": "SeaWiFS",
}
_V4_DATASET_PRESETS = {
    "default",
    "default+analysis",
    "default+ancillary",
    "default+analysis+ancillary",
    "all",
}
_V4_UNCERTAINTY_SENSORS = {"olci", "msi"}
_V4_UNCERTAINTY_DATASETS = {"logchl_unc", "logfb_unc", "rho_w_unc"}
_V4_OPTIMIZATION_DATASETS = {
    "Rw",
    "logchl",
    "logfb",
    "Ratm",
    "Rwmod",
    "niter",
    "fa",
    "SPM",
    "eps",
    "logchl_unc",
    "logfb_unc",
    "rho_w_unc",
}
_V4_OPTIMIZATION_BAND_PREFIXES = ("Rw", "Ratm", "Rwmod", "rho_w_unc")
_V5_ONLY_SENSORS = {"pace_oci", "hypso", "enmap", "sgli", "venus", "hawkeye"}
_V5_SUPPORTED_SENSORS = {
    "olci",
    "msi",
    "meris",
    "modis",
    "viirs",
    "seawifs",
    "prisma",
    "landsat8",
    "hico",
    "pace_oci",
    "hypso",
    "enmap",
    "sgli",
    "venus",
    "hawkeye",
}
_V5_EMBEDDED_METEO_SENSORS = {"olci", "meris"}
_V5_NASA_L1C_SENSORS = {"modis", "viirs", "seawifs", "hawkeye"}
# Polymer v5 Level-1 readers opened explicitly, as in upstream tests/testcases.py.
# polymer.main.read_level1 picks the eoread reader from the product name via
# hygeos_core.geo.product_name, which has no pattern for PRISMA, HYPSO, SGLI,
# EnMAP or the NASA L1C files, a PACE-OCI pattern without a reader (read_level1
# then fails on it), and a VENUS pattern that does not match the distributed
# names. Every other v5 sensor (OLCI, MSI, MERIS, OLI, HICO) is passed as a Path.
_V5_EXPLICIT_READERS: dict[str, tuple[str, str]] = {
    "prisma": ("eoread.readers.prisma", "Level1_PRISMA"),
    "pace_oci": ("eoread.readers.pace", "Level1B_PACE_OCI"),
    "hypso": ("eoread.readers.hypso", "Level1B_HYPSO"),
    "sgli": ("eoread.readers.sgli", "Level1B_SGLI"),
    "venus": ("eoread.readers.venus", "Level1C_VENUS"),
    "enmap": ("polymer.sensors.enmap", "Level1B_EnMAP"),
    **{s: ("eoread.readers.nasa", "Level1_NASA") for s in _V5_NASA_L1C_SENSORS},
}
# Mirrors polymer.main.TagOutputs so OLCI post-processing can auto-include `logchl`
# without forcing the full `debug` tag set into the output NetCDF.
_V5_TAG_OUTPUT_VARS: dict[str, list[str]] = {
    "level2": ["latitude", "longitude", "flags", "rho_w", "cwav", "Rnir", "Rgli", "SPM"],
    "ancillary": ["total_column_ozone", "altitude", "horizontal_wind", "sea_level_pressure"],
    "geometry": ["raa", "sza", "vza"],
    "debug": [
        "total_column_ozone",
        "altitude",
        "horizontal_wind",
        "sea_level_pressure",
        "cwav",
        "Rtoa",
        "rho_gc",
        "rho_r",
        "rho_rg",
        "t_d",
        "rho_rc",
        "logchl",
        "logfb",
        "niter",
        "Ratm",
        "Rwmod",
        "eps",
    ],
}
_KEEP = object()  # sentinel: leave the reader's own landmask default alone


def _dir_free_mb(path: str | Path) -> float:
    return _status.free_space_mb(path)


def _product_size_mb(src: str | Path) -> float:
    return _status.product_size_bytes(src) / (1024 * 1024)


def _crop_scale_factor(cfg: dict, sensor: str, res_m: str = "60") -> float:
    """Approximate fraction of scene pixels kept when crop bounds (sline/eline/scol/ecol) are set."""
    l1_kw = dict(cfg.get("l1_kwargs") or {})
    if not _is_crop_active(l1_kw):
        return 1.0
    try:
        sline = _opt_int(l1_kw.get("sline"), 0)
        eline = _opt_int(l1_kw.get("eline"), -1)
        scol = _opt_int(l1_kw.get("scol"), 0)
        ecol = _opt_int(l1_kw.get("ecol"), -1)
    except (TypeError, ValueError):
        return 1.0

    ref_pixels = {
        ("msi", "10"): 10980 * 10980,
        ("msi", "20"): 5490 * 5490,
        ("msi", "60"): 1830 * 1830,
    }.get((sensor, res_m))
    if ref_pixels is None:
        ref_pixels = {
            "olci": 4090 * 4865,
            "meris": 2241 * 4481,
            "landsat8": 7700 * 7600,
            "prisma": 1000 * 1000,
            "hico": 2000 * 512,
        }.get(sensor, 3000 * 3000)

    if eline > sline >= 0 and ecol > scol >= 0:
        area = (eline - sline) * (ecol - scol)
        return max(0.15, min(1.0, area / float(ref_pixels)))
    return 0.65


def estimate_job_disk_mb(cfg: dict) -> dict[str, float]:
    """Estimate output and cache disk requirements (MiB) for a single Polymer job."""
    src = Path(cfg.get("input", ""))
    api = resolve_api(cfg)
    sensor = effective_v4_sensor(cfg)
    res_m = str(cfg.get("resolution") or "60")
    crop_scale = _crop_scale_factor(cfg, sensor, res_m)
    input_mb = _product_size_mb(src) if src.exists() else 0.0

    pk = dict(cfg.get("polymer_kwargs") or {})
    v5 = dict(cfg.get("v5_kwargs") or {})
    fmt = "netcdf4" if api == "v5" else str(cfg.get("fmt") or "netcdf4").lower()
    compress = pk.get("compress") if "compress" in pk else cfg.get("compress", True)
    export_envi = bool(cfg.get("export_envi", False))

    if input_mb < 1.0:
        # Empty/placeholder files in unit tests or missing input: keep minimal estimate.
        est_out_mb = 5.0
    else:
        if api == "v5":
            outputs_mode = str(v5.get("outputs") or "tags")
            tags = v5.get("outputs_tags") or ["level2"]
            base_ratio = 1.35 if (outputs_mode == "all" or "debug" in tags) else 0.70
        else:
            if sensor == "msi":
                base_ratio = {"10": 1.25, "20": 0.75, "60": 0.45}.get(res_m, 0.55)
            elif sensor in ("prisma", "hico"):
                base_ratio = 0.65
            else:
                base_ratio = 0.50

            preset = str(pk.get("v4_dataset_preset") or cfg.get("v4_dataset_preset") or "default").lower()
            if preset == "all":
                base_ratio *= 1.65
            elif preset == "default+analysis+ancillary":
                base_ratio *= 1.45
            elif preset in ("default+analysis", "default+ancillary"):
                base_ratio *= 1.25
            elif pk.get("datasets"):
                base_ratio *= 1.3

            try:
                want_unc = bool(int(pk.get("uncertainties", 0))) if pk.get("uncertainties") is not None else False
            except (TypeError, ValueError):
                want_unc = bool(pk.get("uncertainties"))
            if want_unc:
                base_ratio *= 1.20
            if fmt == "hdf4" or compress is False:
                base_ratio *= 1.75

        est_out_mb = max(25.0, input_mb * base_ratio * crop_scale)
        if export_envi:
            # Uncompressed float32 cube on a North-up grid: about twice the pixels of a tilted
            # swath, nearly the same number for MSI tiles. Keep in sync with js/estimate.js.
            if sensor in ("prisma", "hico"):
                envi_factor = 1.8
            elif sensor == "msi":
                envi_factor = 1.5 if res_m == "10" else 1.1
            else:
                envi_factor = 4.0
            est_out_mb += max(30.0, input_mb * envi_factor * crop_scale)

    kind = (cfg.get("ancillary") or "auto").lower()
    cache_mb = 0.0
    if kind in ("nasa", "era5", "auto"):
        cache_mb += 150.0
    if _land_mode(cfg) == "gsw":
        has_gsw = GSW_DIR.is_dir() and any(p for p in GSW_DIR.iterdir() if not p.name.startswith("."))
        if not has_gsw:
            cache_mb += 180.0

    safety_mb = _status.DISK_SAFETY_MARGIN_MB
    return {
        "input_mb": round(input_mb, 1),
        "estimated_output_mb": round(est_out_mb, 1),
        "cache_mb": round(cache_mb, 1),
        "safety_margin_mb": round(safety_mb, 1),
        "required_output_mb": round(est_out_mb + safety_mb, 1),
        "required_data_mb": round(cache_mb + safety_mb, 1),
    }


def estimate_batch_disk_mb(cfgs: list[dict]) -> dict[str, float]:
    """Aggregate estimated output and cache disk space (MiB) across a job batch."""
    per_job = [estimate_job_disk_mb(c) for c in cfgs]
    total_input = sum(x["input_mb"] for x in per_job)
    total_out = sum(x["estimated_output_mb"] for x in per_job)
    max_cache = max((x["cache_mb"] for x in per_job), default=0.0)
    safety = _status.DISK_SAFETY_MARGIN_MB
    return {
        "input_mb": round(total_input, 1),
        "estimated_output_mb": round(total_out, 1),
        "cache_mb": round(max_cache, 1),
        "safety_margin_mb": round(safety, 1),
        "required_output_mb": round(total_out + safety, 1),
        "required_data_mb": round(max_cache + safety, 1),
    }


# Hyperspectral sensors on v5: bands read by default (polymer.params.Params.bands_read,
# PACE counted from its band filter). Same table in static/js/estimate.js.
_V5_HYPERSPECTRAL_BANDS = {"prisma": 63, "hico": 81, "hypso": 114, "enmap": 91, "pace_oci": 236}


def _crop_size(cfg: dict, height: int, width: int) -> tuple[int, int]:
    """Rows and columns selected by the crop (sline/eline/scol/ecol) of a height x width scene."""
    kw = dict(cfg.get("l1_kwargs") or {})
    size = []
    for first, last, full in (("sline", "eline", height), ("scol", "ecol", width)):
        try:
            a, b = _opt_int(kw.get(first), 0), _opt_int(kw.get(last), -1)
        except (TypeError, ValueError):
            a, b = 0, -1
        n = (min(b, full) if b >= 0 else full) - max(a, 0)
        size.append(n if n > 0 else full)
    return size[0], size[1]


def _hyperspectral_v5_mb(cfg: dict, sensor: str, crop_scale: float, threads: int, factor: float) -> float:
    """
    Scene and solver memory of a hyperspectral v5 job, on top of the 600 MiB of the process.

    Each thread holds one block (500 x 500 pixels unless `chunks` says otherwise) in
    all bands. Measured on a PRISMA scene (12 and 63 bands, 1 to 3 threads, crops and
    full scene) with the band-by-band reader; the other sensors are scaled by bands.
    """
    chunks = dict(cfg.get("v5_kwargs") or {}).get("chunks")
    if isinstance(chunks, dict):
        # A negative size means the whole dimension (dask): count it as 1000 pixels.
        sides = [int(chunks.get(axis, 500) or 500) for axis in ("y", "x")]
        block = math.prod(n if n > 0 else 1000 for n in sides)
    else:
        block = 500 * 500
    pixels = max(1, threads) * block
    if sensor == "prisma":
        rows, cols = _crop_size(cfg, 1000, 1000)
        pixels = min(pixels, rows * cols)
    return 650.0 * crop_scale + 25.0 * _V5_HYPERSPECTRAL_BANDS[sensor] * pixels / 250_000 * factor


def _prisma_v4_mb(cfg: dict, processes: int, factor: float) -> float:
    """
    Whole memory of a PRISMA v4 job, measured on crops and a full scene (0, 2, 4 processes).

    v4 works on strips of 100 full-width rows: the width counts, and with several
    processes a few strips are read ahead of the ones being processed.
    """
    rows, cols = _crop_size(cfg, 1000, 1000)
    width = cols / 1000
    strips = min(math.ceil(rows / 100), processes + 3) if processes > 0 else 0
    return 290.0 + 1200.0 * width * factor + strips * (100.0 + 330.0 * width)


def estimate_job_ram_mb(
    cfg: dict,
    *,
    max_cores: int | None = None,
    mp_override: int | None = None,
) -> dict[str, float | int]:
    """Estimate peak physical RAM (MiB) for one Polymer subprocess."""
    api = resolve_api(cfg)
    sensor = effective_v4_sensor(cfg)
    res_m = str(cfg.get("resolution") or "60")
    crop_scale = _crop_scale_factor(cfg, sensor, res_m)
    hw_cpus = max(1, os.cpu_count() or 1)
    cap_cores = max(1, int(max_cores or cfg.get("max_cores") or hw_cpus))

    pk = dict(cfg.get("polymer_kwargs") or {})
    v5 = dict(cfg.get("v5_kwargs") or {})
    raw_mp = mp_override if mp_override is not None else pk.get("multiprocessing", 0)
    try:
        mp_val = int(raw_mp if raw_mp is not None else 0)
    except (TypeError, ValueError):
        mp_val = 0
    if mp_val < 0:
        eff_mp = cap_cores
    elif mp_val == 0:
        eff_mp = 0
    else:
        eff_mp = min(mp_val, cap_cores)

    base_mb = 620.0 if api == "v5" else 480.0
    if sensor == "msi":
        scene_mb = {"10": 2200.0, "20": 950.0, "60": 380.0}.get(res_m, 450.0)
    elif sensor in ("prisma", "hico", "pace_oci", "hypso", "enmap"):
        scene_mb = 1100.0
    elif sensor in ("olci", "meris", "landsat8", "sgli", "venus"):
        scene_mb = 500.0
    else:
        scene_mb = 350.0
    scene_mb *= crop_scale

    # Active solver working set increases when land or cloud masking is turned off.
    mask_factor = 1.0
    if _land_mode(cfg) == "process" or bool(cfg.get("process_land")):
        mask_factor *= 1.15
    if cfg.get("cloudmask_enabled") is False:
        mask_factor *= 1.10
    scene_mb *= mask_factor

    # Child worker memory per parallel core inside the job.
    if eff_mp > 0:
        per_worker = (420.0 if api == "v5" else 310.0) + 0.25 * scene_mb
        if api == "v5" and isinstance(v5.get("chunks"), dict):
            ch_y = int(v5["chunks"].get("y", 200) or 200)
            ch_x = int(v5["chunks"].get("x", 200) or 200)
            if ch_y * ch_x > 250_000:
                per_worker *= 1.2
            elif ch_y * ch_x <= 40_000:
                per_worker *= 0.85
        workers_mb = eff_mp * per_worker
    else:
        workers_mb = 0.0

    if api == "v5" and sensor in _V5_HYPERSPECTRAL_BANDS:
        base_mb, workers_mb = 600.0, 0.0
        scene_mb = _hyperspectral_v5_mb(cfg, sensor, crop_scale, eff_mp, mask_factor)
    elif api == "v4" and sensor == "prisma":
        base_mb, workers_mb = 0.0, 0.0
        scene_mb = _prisma_v4_mb(cfg, eff_mp, mask_factor)

    extra_mb = 0.0
    if _land_mode(cfg) == "gsw":
        try:
            agg = max(1, int(cfg.get("gsw_agg", 1)))
        except (TypeError, ValueError):
            agg = 1
        gsw_base = 520.0 if (sensor == "msi" and res_m == "10") else 360.0
        extra_mb += max(120.0, (gsw_base / math.sqrt(agg)) * max(0.35, crop_scale))

    if (cfg.get("external_mask_path") or "").strip():
        extra_mb += (320.0 if (sensor == "msi" and res_m == "10") else 160.0) * max(0.35, crop_scale)

    try:
        want_unc = bool(int(pk.get("uncertainties", 0))) if pk.get("uncertainties") is not None else False
    except (TypeError, ValueError):
        want_unc = bool(pk.get("uncertainties"))
    if want_unc:
        extra_mb += 240.0

    if api == "v4":
        preset = str(pk.get("v4_dataset_preset") or cfg.get("v4_dataset_preset") or "default").lower()
        if preset == "all":
            extra_mb += 280.0
        elif preset != "default":
            extra_mb += 140.0
    else:
        outputs_mode = str(v5.get("outputs") or "tags")
        tags = v5.get("outputs_tags") or ["level2"]
        if outputs_mode == "all" or "debug" in tags:
            extra_mb += 300.0

    if bool(cfg.get("export_envi", False)):
        extra_mb += 220.0

    est_mb = base_mb + scene_mb + workers_mb + extra_mb
    return {
        "estimated_mb": round(est_mb, 0),
        "min_mb": round(est_mb * 0.80, 0),
        "max_mb": round(est_mb * 1.25, 0),
        "effective_mp": eff_mp,
    }


def estimate_batch_ram_mb(
    cfgs: list[dict],
    *,
    max_workers: int = 1,
    balance_cores: bool = True,
    max_cores: int | None = None,
    docker_ram_mb: float | None = None,
    max_ram_gb: float | None = None,
) -> dict:
    """Estimate total concurrent peak RAM (MiB / GiB) across parallel job slots."""
    hw_cpus = max(1, os.cpu_count() or 1)
    cap_cores = max(1, int(max_cores or hw_cpus))
    slots = max(1, min(int(max_workers or 1), max(1, len(cfgs))))

    job_ests: list[dict] = []
    for c in cfgs:
        pk = dict(c.get("polymer_kwargs") or {})
        raw_mp = pk.get("multiprocessing", 0)
        try:
            req_mp = int(raw_mp if raw_mp is not None else 0)
        except (TypeError, ValueError):
            req_mp = 0
        mp_override = None
        if slots > 1 and balance_cores:
            per_job = cap_cores // slots
            balanced = 0 if per_job <= 1 else per_job
            # Same rule as job_runner._prepare_cfg_for_slot, which runs the jobs.
            if req_mp < 0 or req_mp > max(1, per_job) or (per_job <= 1 and req_mp == 1):
                mp_override = balanced
        job_ests.append(estimate_job_ram_mb(c, max_cores=cap_cores, mp_override=mp_override))

    heaviest = sorted(job_ests, key=lambda x: x["estimated_mb"], reverse=True)[:slots]
    server_overhead_mb = 140.0
    total_mb = server_overhead_mb + sum(float(x["estimated_mb"]) for x in heaviest)
    min_mb = server_overhead_mb + sum(float(x["min_mb"]) for x in heaviest)
    max_mb = server_overhead_mb + sum(float(x["max_mb"]) for x in heaviest)

    limit_mb: float | None = None
    if docker_ram_mb is not None and docker_ram_mb > 0:
        limit_mb = float(docker_ram_mb)
    if max_ram_gb is not None and max_ram_gb > 0:
        cfg_mb = float(max_ram_gb) * 1024.0
        limit_mb = cfg_mb if limit_mb is None else min(limit_mb, cfg_mb)

    pct = round((total_mb / limit_mb) * 100.0, 1) if limit_mb else None
    if limit_mb is None:
        status = "unknown"
    elif total_mb > limit_mb * 0.95:
        status = "critical"
    elif total_mb > limit_mb * 0.72:
        status = "warn"
    else:
        status = "ok"

    return {
        "estimated_mb": round(total_mb, 0),
        "min_mb": round(min_mb, 0),
        "max_mb": round(max_mb, 0),
        "estimated_gb": round(total_mb / 1024.0, 1),
        "min_gb": round(min_mb / 1024.0, 1),
        "max_gb": round(max_mb / 1024.0, 1),
        "limit_mb": round(limit_mb, 0) if limit_mb is not None else None,
        "limit_gb": round(limit_mb / 1024.0, 1) if limit_mb is not None else None,
        "pct": pct,
        "status": status,
        "active_slots": slots,
        "effective_mp_per_job": heaviest[0]["effective_mp"] if heaviest else 0,
    }


def _is_crop_active(l1_kw: dict) -> bool:
    return (
        l1_kw.get("sline") not in (None, "", 0)
        or l1_kw.get("scol") not in (None, "", 0)
        or l1_kw.get("eline") not in (None, "", -1)
        or l1_kw.get("ecol") not in (None, "", -1)
    )


def _is_snap_netcdf_v4(src: str | Path, sensor: str, api: str) -> bool:
    if api != "v4":
        return False
    if Path(src).suffix.lower() != ".nc":
        return False
    return sensor in ("", "auto", "olci", "meris", "msi")


def _pop_non_solver_kwargs(pk: dict) -> None:
    """Remove UI/Level2-only keys before passing kwargs to Polymer solvers."""
    for key in ("v4_dataset_preset", "datasets", "compress"):
        pk.pop(key, None)


def resolve_v4_datasets(cfg: dict) -> list[str] | None:
    """Resolve Polymer v4 Level2 `datasets=` list from explicit list, preset, and uncertainties."""
    pk = dict(cfg.get("polymer_kwargs") or {})
    explicit = pk.get("datasets") if "datasets" in pk else cfg.get("datasets")
    if explicit is not None:
        if (
            not isinstance(explicit, list)
            or not explicit
            or any(not isinstance(item, str) or not item.strip() for item in explicit)
        ):
            raise _explained(ValueError(i18n.t("err.param.datasets")))
        seen: set[str] = set()
        out: list[str] = []
        for item in explicit:
            name = item.strip()
            if name not in seen:
                seen.add(name)
                out.append(name)
        return out

    preset = str(
        pk.get("v4_dataset_preset") or cfg.get("v4_dataset_preset") or "default"
    ).strip().lower()
    if preset not in _V4_DATASET_PRESETS:
        raise _explained(ValueError(i18n.t("err.param.dataset_preset", preset=repr(preset))))

    try:
        want_unc = bool(int(pk.get("uncertainties", 0))) if pk.get("uncertainties") is not None else False
    except (TypeError, ValueError):
        want_unc = bool(pk.get("uncertainties"))

    if preset == "default" and not want_unc:
        return None

    from polymer.v4.level2 import (
        analysis_datasets,
        ancillary_datasets,
        default_datasets,
        uncertainty_datasets,
    )

    parts = list(default_datasets)
    if "analysis" in preset or preset == "all":
        parts.extend(analysis_datasets)
    if "ancillary" in preset or preset == "all":
        parts.extend(ancillary_datasets)
    if want_unc:
        parts.extend(uncertainty_datasets)

    seen_p: set[str] = set()
    ordered: list[str] = []
    for ds_name in parts:
        if ds_name not in seen_p:
            seen_p.add(ds_name)
            ordered.append(ds_name)
    return ordered


def resolve_sensor(cfg: dict) -> str:
    """Sensor to use: the explicit choice, or a name-based guess for 'auto'."""
    sensor = (cfg.get("sensor") or "auto").lower()
    if sensor in ("", "auto"):
        name = Path(cfg["input"]).name
        upper = name.upper()
        if name.startswith("PRS_L1_STD_OFFL_") or name.startswith(("PRS_L2C", "PRS_L2D")):
            return "prisma"
        if upper.startswith("PACE_OCI"):
            return "pace_oci"
        if "HYPSO" in upper:
            return "hypso"
        if "ENMAP" in upper:
            return "enmap"
        if "GC1SG1" in upper or "SGLI" in upper:
            return "sgli"
        if "VENUS" in upper or upper.startswith("VE_VM01_"):
            return "venus"
        if "HAWKEYE" in upper or "SEAHAWK" in upper:
            return "hawkeye"
        if "HICO" in upper:
            return "hico"
    return sensor


def _autodetect_v4_sensor(input_path: str | Path) -> str | None:
    """Mirror polymer.v4.level1.Level1.autodetect() (+ MERIS SAFE / MSI GRANULE) in pure Python."""
    raw = str(input_path or "")
    b = Path(raw).name
    if (b.startswith("MER_RR") or b.startswith("MER_FR") or b.startswith("MER_") or b.startswith("ENV_ME_1")) and b.endswith((".N1", ".SEN3")):
        return "meris"
    if (b.startswith("S3A_OL_1") or b.startswith("S3B_OL_1")) and b.endswith(".SEN3"):
        return "olci"
    if (b.startswith("V") or "_VIIRS" in b) and ".L1C" in b:
        return "viirs"
    if b.startswith("A") and ".L1C" in b:
        return "modis"
    if b.startswith("S") and ".L1C" in b:
        return "seawifs"
    if b[:3] in ("S2A", "S2B", "S2C") or "/GRANULE/" in raw.replace("\\", "/"):
        return "msi"
    if b.startswith(("LC8", "LC08", "LC09")):
        return "landsat8"
    return None


def detect_sensor_label(input_path: str | Path) -> str | None:
    """Return canonical uppercase sensor name for UI display, or None if unknown."""
    detected = resolve_sensor({"input": str(input_path), "sensor": "auto"})
    if detected in ("", "auto"):
        detected = _autodetect_v4_sensor(input_path) or ""
    if not detected or detected == "auto":
        return None
    return {
        "olci": "OLCI",
        "msi": "MSI",
        "meris": "MERIS",
        "modis": "MODIS",
        "viirs": "VIIRS",
        "seawifs": "SeaWiFS",
        "prisma": "PRISMA",
        "landsat8": "LANDSAT8",
        "hico": "HICO",
        "pace_oci": "PACE_OCI",
        "hypso": "HYPSO",
        "enmap": "ENMAP",
        "sgli": "SGLI",
        "venus": "VENUS",
        "hawkeye": "HAWKEYE",
    }.get(detected)


def effective_v4_sensor(cfg: dict) -> str:
    """Resolve sensor for dispatch, falling back to Level1 filename autodetection."""
    sensor = resolve_sensor(cfg)
    if sensor in ("", "auto"):
        return _autodetect_v4_sensor(cfg.get("input", "")) or "auto"
    return sensor


def resolve_api(cfg: dict) -> str:
    """
    Determine Polymer API ('v4' or 'v5') from explicit choice, sensor, and options.

    In Polymer v5.0.0, 'auto' defaults to 'v5' for all supported sensors
    (PRISMA included: v5 opens it with eoread.readers.prisma.Level1_PRISMA, see
    _V5_EXPLICIT_READERS) and falls back to 'v4' only when a v4-only input or
    feature is requested. Missing meteo credentials never trigger the fallback:
    _preflight reports them instead. Keep in sync with resolveEffectiveApi /
    hasV4OnlyOption in static/js/schema.js. The v4-only inputs and features are:
      - ASCII CSV input
      - SNAP subsetted NetCDF (.nc) for OLCI/MERIS/MSI/unknown sensor
      - HDF4 output format or '.hdf' output filename
      - Embedded Sentinel-2 ECMWF ('ECMWFT') ancillary
      - External mask file or custom rectangular mask regions
      - A crop (sline/eline/scol/ecol) of a product whose v5 reader re-orients
        the image per file in a way not mirrored here (see v5_crop_supported)
      - Explicit v4 dataset preset (other than 'default') or explicit v4 'datasets' list
    """
    api = (cfg.get("api") or "auto").lower()
    if api in ("v4", "v5"):
        return api

    sensor = resolve_sensor(cfg)
    if sensor in _V5_ONLY_SENSORS:
        return "v5"

    src = Path(cfg.get("input") or "")
    suffix = src.suffix.lower()
    if suffix == ".csv":
        return "v4"

    eff_sensor = effective_v4_sensor(cfg)
    if suffix == ".nc" and eff_sensor in ("", "auto", "olci", "meris", "msi"):
        return "v4"

    fmt = str(cfg.get("fmt") or "netcdf4").lower()
    out_name = safe_output_name(cfg.get("output_name") or "")
    if fmt == "hdf4" or out_name.lower().endswith(".hdf"):
        return "v4"

    anc = (cfg.get("ancillary") or "auto").lower()
    if anc == "ecmwft":
        return "v4"

    if (cfg.get("external_mask_path") or "").strip() or (cfg.get("custom_mask_regions") or []):
        return "v4"

    if has_crop(cfg.get("l1_kwargs")) and not v5_crop_supported(cfg):
        return "v4"

    pk = dict(cfg.get("polymer_kwargs") or {})
    v4_preset = str(pk.get("v4_dataset_preset") or cfg.get("v4_dataset_preset") or "default").strip().lower()
    if v4_preset not in ("", "default") or pk.get("datasets") is not None or cfg.get("datasets") is not None:
        return "v4"

    return "v5"


def _land_mode(cfg: dict) -> str:
    m = (cfg.get("landmask") or "mask").lower()
    return {"default": "mask", "none": "process", "no": "process", "off": "process"}.get(m, m)


def _resolve_landmask(cfg: dict):
    """Turn the UI's land-handling choice into what a Level1 reader expects."""
    mode = _land_mode(cfg)
    if mode == "mask":
        return _KEEP
    if mode == "process":
        return None  # drop any geographic land mask
    if mode == "gsw":
        from polymer.v4.gsw import GSW

        GSW_DIR.mkdir(parents=True, exist_ok=True)
        threshold = float(cfg.get("gsw_threshold", 50.0))
        agg = int(cfg.get("gsw_agg", 1))
        return GSW(directory=str(GSW_DIR), threshold=threshold, agg=agg)
    return _KEEP


def apply_land_mode(cfg: dict, pk: dict) -> None:
    """
    'process' land handling (or explicit `process_land=True`) also needs
    BITMASK_INVALID without the LAND bit (1), or Polymer still skips land pixels
    flagged by the reader (PRISMA reads them from LandCover_Mask regardless of
    the geographic mask). A value the user typed explicitly wins.
    """
    if _land_mode(cfg) == "process" or bool(cfg.get("process_land")):
        from params_schema import BITMASK_INVALID_PROCESS_LAND

        pk.setdefault("BITMASK_INVALID", BITMASK_INVALID_PROCESS_LAND)


def apply_preset(cfg: dict, pk: dict) -> None:
    """Merge a named Polymer parameter preset under explicit user kwargs."""
    preset = (cfg.get("preset") or "none").strip()
    if not preset or preset == "none":
        return
    from polymer import params as _pp

    mapping = {
        "v3_5": getattr(_pp, "params_v3_5", None),
        "minabs2_OLCI": getattr(_pp, "params_minabs2_OLCI", None),
        "minabs2_MSI": getattr(_pp, "params_minabs2_MSI", None),
    }
    base = mapping.get(preset)
    if not isinstance(base, dict):
        raise _explained(ValueError(i18n.t("err.pf.preset", preset=repr(preset))))
    for k, v in base.items():
        pk.setdefault(k, v)


def normalize_calib(pk: dict) -> None:
    """Ensure JSON-decoded `calib` dict uses positive integer band keys and positive float gains."""
    calib = pk.get("calib")
    if calib is None:
        return
    if not isinstance(calib, dict):
        raise _explained(ValueError(i18n.t("err.param.calib_object")))
    if not calib:
        raise _explained(ValueError(i18n.t("err.param.calib_empty")))
    normalized: dict[int, float] = {}
    for k, v in calib.items():
        if isinstance(k, bool):
            raise _explained(ValueError(i18n.t("err.param.calib_key", band=repr(k))))
        if isinstance(k, int):
            band = k
        elif isinstance(k, float) and math.isfinite(k) and k.is_integer():
            band = int(k)
        elif isinstance(k, str) and re.fullmatch(r"[+-]?\d+(?:\.0+)?", k.strip()):
            band = int(k.strip().split(".", 1)[0])
        else:
            raise _explained(ValueError(i18n.t("err.param.calib_key", band=repr(k))))
        if band <= 0:
            raise _explained(ValueError(i18n.t("err.param.calib_key", band=repr(k))))
        if band in normalized:
            raise _explained(ValueError(i18n.t("err.param.calib_dup", band=band)))
        if isinstance(v, bool):
            raise _explained(ValueError(i18n.t("err.param.calib_gain", band=band, value=repr(v))))
        try:
            gain = float(v)
        except (TypeError, ValueError) as exc:
            raise _explained(ValueError(i18n.t("err.param.calib_gain", band=band, value=repr(v)))) from exc
        if not math.isfinite(gain) or gain <= 0:
            raise _explained(ValueError(i18n.t("err.param.calib_gain", band=band, value=repr(v))))
        normalized[band] = gain
    pk["calib"] = normalized


def validate_weights(pk: dict) -> None:
    """Validate optional `weights_corr` / `weights_oc` sequences (never strings/expressions)."""
    for key in ("weights_corr", "weights_oc"):
        val = pk.get(key)
        if val is None:
            continue
        if not isinstance(val, (list, tuple)) or not val:
            raise _explained(ValueError(i18n.t("err.param.weights_list", name=key)))
        cleaned: list[float] = []
        for item in val:
            if isinstance(item, bool):
                raise _explained(ValueError(i18n.t("err.param.weights_value", name=key, value=repr(item))))
            try:
                num = float(item)
            except (TypeError, ValueError) as exc:
                raise _explained(ValueError(i18n.t("err.param.weights_value", name=key, value=repr(item)))) from exc
            if not math.isfinite(num) or num < 0:
                raise _explained(ValueError(i18n.t("err.param.weights_value", name=key, value=repr(item))))
            cleaned.append(num)
        pk[key] = cleaned


def _resolve_external_mask_path(path_str: str) -> Path:
    """Validate that an external mask path stays strictly inside /data/input or /data/auxdata/masks."""
    p = Path(path_str)
    input_root = (DATA_ROOT / "input").resolve()
    masks_root = (DATA_ROOT / "auxdata" / "masks").resolve()
    if not p.is_absolute():
        in_input = (input_root / p).resolve()
        in_masks = (masks_root / p).resolve()
        if not in_input.is_relative_to(input_root):
            raise _explained(ValueError(i18n.t("err.pf.mask_outside")))
        if in_input.is_file():
            resolved = in_input
        elif in_masks.is_relative_to(masks_root) and in_masks.is_file():
            resolved = in_masks
        else:
            resolved = in_input
    else:
        resolved = p.resolve()
    if not (resolved.is_relative_to(input_root) or resolved.is_relative_to(masks_root)):
        raise _explained(ValueError(i18n.t("err.pf.mask_outside")))
    return resolved


def apply_cloud_mode(cfg: dict, pk: dict) -> None:
    """Disable Polymer's cloud mask cleanly when `cloudmask_enabled` is False."""
    if cfg.get("cloudmask_enabled") is False:
        pk["thres_Rcloud"] = -1.0
        pk["thres_Rcloud_std"] = -1.0


def _mask_band(var_name: str, count: int, name: str) -> int:
    """1-based band of a GeoTIFF mask chosen with the "variable" field."""
    bidx = int(var_name) if (var_name and var_name.isdigit()) else 1
    if not 1 <= bidx <= count:
        raise _explained(ValueError(i18n.t("err.mask.band", name=name, band=bidx, count=count)))
    return bidx


def load_external_mask(
    path_str: str,
    var_name: str = "",
    invert: bool = False,
):
    """Load a 2D mask array from NetCDF, HDF, GeoTIFF, or NumPy inside /data/."""
    import numpy as np

    resolved = _resolve_external_mask_path(path_str)
    if not resolved.is_file():
        raise _explained(FileNotFoundError(i18n.t("err.pf.mask_missing", name=resolved.name)))

    ext = resolved.suffix.lower()
    arr = None
    if ext == ".npy":
        arr = np.load(str(resolved), allow_pickle=False)
    elif ext in (".tif", ".tiff"):
        try:
            import rasterio

            with rasterio.open(str(resolved)) as src:
                arr = src.read(_mask_band(var_name, src.count, resolved.name))
        except ImportError:
            from osgeo import gdal

            ds = gdal.Open(str(resolved))
            if ds is None:
                raise _explained(RuntimeError(i18n.t("err.mask.open", name=resolved.name)))
            bidx = _mask_band(var_name, ds.RasterCount, resolved.name)
            arr = ds.GetRasterBand(bidx).ReadAsArray()
            ds = None  # close the file
    elif ext == ".hdf":
        from pyhdf.SD import SD

        sd = SD(str(resolved))
        try:
            datasets = sd.datasets()
            if not datasets:
                raise _explained(ValueError(i18n.t("err.mask.empty", name=resolved.name)))
            if var_name:
                if var_name not in datasets:
                    raise _missing_mask_var(resolved.name, var_name, datasets)
                key = var_name
            else:
                key = "mask" if "mask" in datasets else next(iter(datasets))
            arr = sd.select(key).get()
        finally:
            sd.end()
    elif ext == ".h5":
        import h5py

        with h5py.File(str(resolved), "r") as h5:
            datasets: list[tuple[str, object]] = []

            def _collect(name, obj):
                if isinstance(obj, h5py.Dataset):
                    datasets.append((name, obj))

            h5.visititems(_collect)
            if not datasets:
                raise _explained(ValueError(i18n.t("err.mask.empty", name=resolved.name)))
            chosen = None
            var_clean = var_name.strip("/") if var_name else ""
            if var_clean:
                if var_name in h5 and isinstance(h5[var_name], h5py.Dataset):
                    chosen = h5[var_name]
                elif var_clean in h5 and isinstance(h5[var_clean], h5py.Dataset):
                    chosen = h5[var_clean]
                else:
                    chosen = next(
                        (obj for path, obj in datasets if path == var_clean or path.rsplit("/", 1)[-1] == var_clean),
                        None,
                    )
                    if chosen is None:
                        raise _missing_mask_var(resolved.name, var_name, [n for n, _ in datasets])
            if chosen is None:
                chosen = next(
                    (
                        obj
                        for path, obj in datasets
                        if (path == "mask" or path.rsplit("/", 1)[-1] == "mask") and getattr(obj, "ndim", 0) >= 2
                    ),
                    None,
                )
            if chosen is None:
                chosen = next((obj for _, obj in datasets if getattr(obj, "ndim", 0) == 2), None)
            if chosen is None:
                chosen = next((obj for _, obj in datasets if getattr(obj, "ndim", 0) >= 2), datasets[0][1])
            arr = chosen[()]
    else:
        import xarray as xr

        # mask_and_scale=False: with the default decoding a mask whose
        # _FillValue is 0 would turn every 0 ("keep") into NaN, which then
        # compares as "masked" and hides the whole scene.
        ds = xr.open_dataset(str(resolved), mask_and_scale=False)
        try:
            if not ds.data_vars and not ds.variables:
                raise _explained(ValueError(i18n.t("err.mask.empty", name=resolved.name)))
            if var_name:
                if var_name not in ds.variables:
                    raise _missing_mask_var(resolved.name, var_name, ds.variables)
                key = var_name
            elif "mask" in ds.data_vars:
                key = "mask"
            elif ds.data_vars:
                key = next(iter(ds.data_vars))
            else:
                key = next(iter(ds.variables))
            arr = ds[key].values
        finally:
            ds.close()

    arr = np.asarray(arr)
    if arr.ndim > 2:
        arr = np.squeeze(arr)
    if arr.ndim != 2:
        raise _explained(ValueError(i18n.t("err.pf.mask_not_2d", shape=arr.shape)))
    mask_bool = (arr != 0)
    if invert:
        mask_bool = ~mask_bool
    return mask_bool.astype(np.uint8)


def _opt_int(val, default: int) -> int:
    if val is None or val == "":
        return default
    return int(val)


def build_regions_mask(
    shape: tuple[int, int],
    regions: list[dict],
    mode: str = "exclude",
    offset: tuple[int, int] = (0, 0),
):
    """
    Build a 2D uint8 mask from user-defined rectangular regions.

    Each region is `{"sline": int, "eline": int, "scol": int, "ecol": int}`.
    - mode="exclude": pixels INSIDE any region are masked (1); outside are 0.
    - mode="include": pixels INSIDE any region are kept (0); outside are masked (1).
    """
    import numpy as np

    h, w = int(shape[0]), int(shape[1])
    off_r, off_c = int(offset[0]), int(offset[1])
    hit = np.zeros((h, w), dtype=bool)
    for reg in regions or []:
        r0 = max(0, _opt_int(reg.get("sline"), 0) - off_r)
        r1 = _opt_int(reg.get("eline"), -1)
        r1 = h if r1 < 0 else max(0, min(h, r1 - off_r))
        c0 = max(0, _opt_int(reg.get("scol"), 0) - off_c)
        c1 = _opt_int(reg.get("ecol"), -1)
        c1 = w if c1 < 0 else max(0, min(w, c1 - off_c))
        if r0 < r1 and c0 < c1:
            hit[r0:r1, c0:c1] = True
    mask_bool = (~hit) if (mode or "exclude").lower() == "include" else hit
    return mask_bool.astype(np.uint8)


def fit_external_mask_to_level1(mask, l1, l1_kwargs: dict | None = None):
    """
    Ensure `mask` matches `(l1.height, l1.width)`, auto-cropping from full-scene
    dimensions when `sline`/`eline`/`scol`/`ecol` crop is active.
    """
    raw_h = getattr(l1, "height", None)
    raw_w = getattr(l1, "width", None)
    if raw_h is None or raw_w is None:
        raise ValueError("Level-1 dimensions are unavailable to validate external_mask.")
    h = int(raw_h)
    w = int(raw_w)
    if h <= 0 or w <= 0:
        raise ValueError(f"Invalid Level-1 shape {(h, w)} for external_mask.")
    if mask.shape == (h, w):
        return mask

    total_h = getattr(l1, "totalheight", None)
    total_w = getattr(l1, "totalwidth", None)
    if total_h is not None and total_w is not None and mask.shape == (int(total_h), int(total_w)):
        kw = l1_kwargs or {}
        raw_r0 = getattr(l1, "sline", None)
        if raw_r0 is None:
            raw_r0 = kw.get("sline", 0)
        raw_c0 = getattr(l1, "scol", None)
        if raw_c0 is None:
            raw_c0 = kw.get("scol", 0)
        r0 = int(raw_r0) if raw_r0 not in (None, "") else 0
        c0 = int(raw_c0) if raw_c0 not in (None, "") else 0
        r1 = r0 + h
        c1 = c0 + w
        if 0 <= r0 < r1 <= int(total_h) and 0 <= c0 < c1 <= int(total_w):
            print(
                f"[polymer_job] Cropped external_mask from {mask.shape} to {(h, w)} "
                f"(rows {r0}:{r1}, cols {c0}:{c1})",
                flush=True,
            )
            return mask[r0:r1, c0:c1]
        raise _explained(ValueError(i18n.t(
            "err.mask.outside_scene", r0=r0, r1=r1, c0=c0, c1=c1, size=(int(total_h), int(total_w)),
        )))

    scene = f"{(h, w)}"
    if total_h and total_w and (int(total_h), int(total_w)) != (h, w):
        scene += f" / {(int(total_h), int(total_w))}"
    raise _explained(ValueError(i18n.t("err.mask.shape", mask=mask.shape, scene=scene)))


def build_level1(cfg: dict):
    from polymer.v4.level1 import Level1

    src = cfg["input"]
    suffix = Path(src).suffix.lower()
    sensor = effective_v4_sensor(cfg)
    l1_kwargs = dict(cfg.get("l1_kwargs") or {})

    if suffix == ".csv":
        ascii_sensor = _ASCII_SENSORS.get(sensor)
        if not ascii_sensor:
            raise _explained(ValueError(i18n.t("err.pf.csv_sensor")))
        from polymer.v4.level1_ascii import Level1_ASCII
        from polymer.params import dir_static

        ascii_kw: dict = {"sensor": ascii_sensor}
        if ascii_sensor == "MERIS":
            # level1_ascii defaults to dir_static / '/meris/smile/v2/' (absolute path bug)
            ascii_kw["dir_smile"] = str(dir_static / "meris" / "smile" / "v2")
        if ascii_sensor not in ("MERIS", "OLCI"):
            # Two upstream defects (hygeos/polymer issue 31, polymer/ stays as
            # upstream): the default headers ask for F0/LAMBDA0 columns that these
            # sensors never define, and DETECTOR is read but not loaded.
            # Without F0, radiances cannot be converted: TOAR_xx are reflectances.
            ascii_kw["TOAR"] = "reflectance"
            from polymer.v4.level1_ascii import headers_default

            ascii_kw["headers"] = {k: v for k, v in headers_default.items() if k not in ("F0", "LAMBDA0")}
            ascii_kw["additional_headers"] = ["DETECTOR"]
        return Level1_ASCII(src, **ascii_kw)

    anc = build_ancillary(cfg.get("ancillary", "auto"))
    if anc is not None:
        l1_kwargs["ancillary"] = anc

    # Polymer v4 reads `block.altitude` from Level1 rather than `params.altitude`,
    # so forward non-default scalar `altitude` to Level1 readers that accept it.
    if sensor in _ALTITUDE_SENSORS and "altitude" not in l1_kwargs:
        alt_raw = (cfg.get("polymer_kwargs") or {}).get("altitude")
        if alt_raw not in (None, "") and not isinstance(alt_raw, bool):
            alt_val = float(alt_raw)
            if alt_val != 0.0:
                l1_kwargs["altitude"] = alt_val

    if _is_snap_netcdf_v4(src, sensor, "v4"):
        for crop_k in ("sline", "eline", "scol", "ecol"):
            l1_kwargs.pop(crop_k, None)
        if sensor in _LANDMASK_SENSORS or _land_mode(cfg) != "mask":
            lm = _resolve_landmask(cfg)
            # Level1_NETCDF defaults to no land mask at all: ask for the product's one.
            l1_kwargs["landmask"] = "default" if lm is _KEEP else lm
        from polymer.v4.level1_netcdf import Level1_NETCDF
        return Level1_NETCDF(src, **l1_kwargs)

    if sensor in _LANDMASK_SENSORS:
        lm = _resolve_landmask(cfg)
        if lm is not _KEEP:
            l1_kwargs["landmask"] = lm

    if sensor in ("", "auto"):
        return Level1(src, **l1_kwargs)

    if sensor == "olci":
        from polymer.v4.level1_olci import Level1_OLCI
        return Level1_OLCI(src, **l1_kwargs)
    if sensor == "msi":
        from polymer.v4.level1_msi import Level1_MSI
        res = str(cfg.get("resolution") or "60")
        return Level1_MSI(src, resolution=res, **l1_kwargs)
    if sensor == "meris":
        from polymer.v4.level1_meris import Level1_MERIS
        return Level1_MERIS(src, **l1_kwargs)
    if sensor in ("modis", "viirs", "seawifs"):
        from polymer.v4.level1_nasa import Level1_MODIS, Level1_SeaWiFS, Level1_VIIRS
        cls = {"modis": Level1_MODIS, "viirs": Level1_VIIRS, "seawifs": Level1_SeaWiFS}[sensor]
        return cls(src, **l1_kwargs)
    if sensor == "prisma":
        from polymer.v4.level1_prisma import Level1_PRISMA
        return Level1_PRISMA(src, **l1_kwargs)
    if sensor == "landsat8":
        from polymer.v4.level1_landsat8 import Level1_OLI
        return Level1_OLI(src, **l1_kwargs)
    if sensor == "hico":
        from polymer.v4.level1_hico import Level1_HICO
        return Level1_HICO(src, **l1_kwargs)

    raise ValueError(f"Unknown sensor: {sensor!r}")


def _auto_ancillary_kind() -> str | None:
    """
    Which ancillary source 'auto' means, from the configured credentials.

    Never assumes NASA: saved NASA Earthdata credentials win, then a Copernicus
    `.cdsapirc` (ERA5). Nothing configured -> None (no meteo download attempted).
    """
    if _has_nasa_credentials():
        return "nasa"
    if _has_cds_credentials():
        return "era5"
    return None


def build_ancillary(kind: str):
    kind = (kind or "auto").lower()
    if kind == "auto":
        kind = _auto_ancillary_kind() or "none"
    if kind == "none":
        return None
    if kind == "era5":
        from polymer.v4.ancillary_era5 import Ancillary_ERA5
        return _one_era5_request_at_a_time(Ancillary_ERA5())
    if kind == "ecmwft":
        return "ECMWFT"
    if kind == "nasa":
        from polymer.v4.ancillary import Ancillary_NASA
        return Ancillary_NASA()
    raise ValueError(f"Unknown ancillary source: {kind!r}")


def _one_era5_request_at_a_time(anc):
    """Make the v4 ERA5 provider wait its turn before downloading (see meteo_turn)."""
    turn = meteo_turn.Turn()
    get, download = anc.get, anc.ERA5.download_era5

    def download_in_turn(dt):
        if not os.path.exists(os.path.join(anc.ERA5.directory, dt.strftime(anc.ERA5.pattern))):
            turn.take()
        return download(dt)  # skips a file another job fetched in the meantime

    def get_in_turn(param, date):
        with turn:
            return get(param, date)

    anc.ERA5.download_era5 = download_in_turn
    anc.get = get_in_turn
    return anc


def _era5_v5_provider():
    """
    ERA5 provider of eoread 2.0.x, with two defects worked around.

    - `ERA5.download()` raises FileExistsError when the hourly file is already in
      the cache (hygeos-core's `filegen` refuses existing files by default), so
      only the first job for a given hour could work.
    - Copernicus now names the time dimension `valid_time`; `ERA5.get()`
      interpolates over `time` and fails. The v4 reader accepts both names.
    """
    from eoread.ancillary import era5

    class CachedERA5(era5.ERA5):
        turn = meteo_turn.Turn()

        def get(self, dt):
            with self.turn:  # held until both hourly files of the scene are here
                return super().get(dt)

        def download(self, dt):
            target = self.directory / dt.strftime(self.pattern)
            if not target.exists():
                self.turn.take()
            if not target.exists():  # another job may have fetched it meanwhile
                # With the turn in hand, a lock file is what a killed job left behind.
                Path(f"{target}.lock").unlink(missing_ok=True)
                self.download_file(target, dt=dt)
            ds = era5.open_ERA5(target)
            if "time" not in ds.coords and "valid_time" in ds.coords:
                ds = ds.rename({"valid_time": "time"})
            return ds

    return CachedERA5()


def build_v5_ancillary(kind: str):
    """Build an eoread v2 ancillary reader for Polymer v5."""
    kind = (kind or "auto").lower()
    if kind == "auto":
        kind = _auto_ancillary_kind() or "none"
    if kind == "none":
        return None
    if kind == "nasa":
        from eoread.ancillary.nasa import Ancillary_NASA
        return Ancillary_NASA()
    if kind == "era5":
        return _era5_v5_provider()
    raise ValueError(f"Unknown ancillary source: {kind!r}")


def safe_output_name(name: str) -> str:
    """
    Reduce a user-typed output name to a bare file name inside the output folder.

    Directory parts (including Windows-style ones) and ASCII control characters
    are dropped, so the name can never point outside the output folder. Every
    other character outside [A-Za-z0-9._-] is replaced with '_': upstream
    polymer.v4.utils.safemove moves the finished file with `os.system("mv ...")`,
    so spaces or shell metacharacters would break the move or reach the shell.
    Leading '_' and '.' are dropped: names starting with '_' are the app's own
    files in the output folder (_jobs.log, _run/) and dotfiles are hidden.
    "" means "automatic name".
    """
    cleaned = "".join(ch for ch in (name or "") if ord(ch) >= 32 and ord(ch) != 127)
    base = cleaned.replace("\\", "/").strip().rsplit("/", 1)[-1].strip()
    if base in ("", ".", ".."):
        return ""
    return _UNSAFE_NAME_CHARS.sub("_", base).lstrip("._")


# Characters allowed in Level-2 file names (see safe_output_name).
_UNSAFE_NAME_CHARS = re.compile(r"[^A-Za-z0-9._-]")


def v4_auto_output_name(cfg: dict, ext: str) -> str:
    """
    Safe Level-2 file name for a v4 job without an explicit output name, or ""
    to keep Polymer's own automatic name (<input name><ext>).

    Polymer v4 names the output after the Level-1 product and moves it with a
    shell `mv` (polymer.v4.utils.safemove), so an input name with spaces or
    shell metacharacters gets the same '_' replacement as safe_output_name.
    """
    in_name = Path(str(cfg.get("input") or "")).name
    if not in_name or not _UNSAFE_NAME_CHARS.search(in_name):
        return ""
    return safe_output_name(in_name + ext)


def build_level2(cfg: dict):
    from polymer.v4.level2 import Level2

    fmt = cfg.get("fmt", "netcdf4")
    out_dir = cfg.get("output_dir") or "/data/output"
    name = safe_output_name(cfg.get("output_name") or "")
    Path(out_dir).mkdir(parents=True, exist_ok=True)

    pk = dict(cfg.get("polymer_kwargs") or {})
    l2_kwargs: dict = {"fmt": fmt, "overwrite": True}
    datasets = resolve_v4_datasets(cfg)
    if datasets is not None:
        l2_kwargs["datasets"] = datasets
    compress = pk.get("compress") if "compress" in pk else cfg.get("compress", True)
    if compress is False:
        l2_kwargs["compress"] = False

    ext = ".polymer.nc" if fmt == "netcdf4" else ".polymer.hdf"
    name = name or v4_auto_output_name(cfg, ext)
    if name:
        filename = str(Path(out_dir) / name)
        return Level2(filename=filename, **l2_kwargs)
    return Level2(outdir=out_dir, ext=ext, **l2_kwargs)


def _native_crop(l1_kwargs: dict) -> dict[str, tuple[int, int | None]]:
    """
    Crop bounds (sline/eline/scol/ecol) as `{"y"|"x": (start, stop)}` slices of
    the native product grid, as Polymer v4 applies them (stop None = to the
    end). Axes without a crop are left out.
    """
    # An empty form field ("") means "no limit", like a missing value.
    sline, eline, scol, ecol = (
        None if l1_kwargs.get(k) in ("", None) else l1_kwargs.get(k)
        for k in ("sline", "eline", "scol", "ecol")
    )
    out: dict[str, tuple[int, int | None]] = {}
    if (sline is not None and int(sline) > 0) or (eline is not None and int(eline) >= 0):
        y0 = int(sline) if sline is not None else 0
        y1 = int(eline) if (eline is not None and int(eline) >= 0) else None
        out["y"] = (y0, y1)
    if (scol is not None and int(scol) > 0) or (ecol is not None and int(ecol) >= 0):
        x0 = int(scol) if scol is not None else 0
        x1 = int(ecol) if (ecol is not None and int(ecol) >= 0) else None
        out["x"] = (x0, x1)
    return out


def has_crop(l1_kwargs: dict | None) -> bool:
    """True when sline/eline/scol/ecol select less than the full scene."""
    return bool(_native_crop(dict(l1_kwargs or {})))


def build_v5_roi(l1_kwargs: dict, flips: str = "") -> dict | None:
    """
    Convert crop bounds (sline/eline/scol/ecol) into a Polymer v5 roi dict.

    The bounds are given in the native product orientation (as in v4), while
    run_polymer applies `roi` to the eoread dataset, which the reader may have
    flipped to its canonical south-up / west-to-east orientation. `flips` lists
    the flipped axes ("y", "x", "yx" or "", see v5_native_flips): the native
    range [start, stop) on a flipped axis of length n is [n - stop, n - start),
    written with negative indices so that n is not needed.
    """
    roi: dict = {}
    for axis, (start, stop) in _native_crop(l1_kwargs).items():
        if axis in flips:
            roi[axis] = slice(-stop if stop else None, -start if start else None)
        else:
            roi[axis] = slice(start, stop)
    return roi or None


# Axes that a Polymer v5 (eoread) reader always flips with respect to the native
# product grid, in which the GUI crop is defined (as in v4). The readers of
# OLCI, MERIS SAFE, HICO, the NASA L1C sensors and SGLI decide the flip per file
# from geolocation that is not probed here, so a crop of those products is a
# v4-only option. PRISMA is decided per file in prisma_v5_flips().
_V5_STATIC_FLIPS: dict[str, str] = {
    "msi": "y",
    "landsat8": "y",
    "venus": "y",
    "hypso": "y",
    "pace_oci": "",
    "enmap": "",
}
_PRISMA_HCO_GEO = "HDFEOS/SWATHS/PRS_L1_HCO/Geolocation Fields"


def prisma_v5_flips(l1_path: str | Path) -> str:
    """
    Axes that eoread.readers.prisma.Level1_PRISMA flips for this file.

    Mirrors Level1_PRISMA._orient: rows are flipped when the (float32) latitude
    decreases from the first to the last row at the centre column, columns when
    the longitude decreases from the first to the last column at the centre row.
    """
    import h5py
    import numpy as np

    with h5py.File(l1_path, "r") as f:
        lat = f[f"{_PRISMA_HCO_GEO}/Latitude_VNIR"]
        lon = f[f"{_PRISMA_HCO_GEO}/Longitude_VNIR"]
        ny, nx = lat.shape
        cy, cx = ny // 2, nx // 2
        flips = ""
        if np.float32(lat[0, cx]) > np.float32(lat[-1, cx]):
            flips += "y"
        if np.float32(lon[cy, 0]) > np.float32(lon[cy, -1]):
            flips += "x"
    return flips


def v5_crop_supported(cfg: dict) -> bool:
    """True when a crop can be mapped onto the v5 (eoread) grid for this input."""
    sensor = effective_v4_sensor(cfg)
    if sensor == "prisma":
        return True
    if sensor == "meris":
        # Level1_MERIS (N1) always flips rows; the SAFE reader decides per file.
        return Path(str(cfg.get("input") or "")).suffix.upper() == ".N1"
    return sensor in _V5_STATIC_FLIPS


def v5_native_flips(cfg: dict) -> str | None:
    """Axes the v5 reader flips for this input, or None when unknown."""
    if not v5_crop_supported(cfg):
        return None
    sensor = effective_v4_sensor(cfg)
    if sensor == "prisma":
        return prisma_v5_flips(cfg["input"])
    if sensor == "meris":
        return "y"
    return _V5_STATIC_FLIPS[sensor]


def _v5_crop_error(cfg: dict) -> str:
    sensor = effective_v4_sensor(cfg)
    product = i18n.t("err.pf.product")
    label = f"{sensor.upper()} {product}" if sensor not in ("", "auto") else product
    return i18n.t("err.pf.crop_v5", product=label)


def blocks_for_level1(probe) -> int | None:
    """Compute total block count from an already-initialized Level1 reader."""
    try:
        h = getattr(probe, "height", None)
        w = getattr(probe, "width", None)
        if h is None or w is None:
            return None
        h_int, w_int = int(h), int(w)
        bs = getattr(probe, "blocksize", 100)
        if isinstance(bs, (tuple, list)):
            bsy, bsx = int(bs[0]), int(bs[1])
            if bsy <= 0 or bsx <= 0:
                return None
            return math.ceil(h_int / bsy) * math.ceil(w_int / bsx)
        bsy = int(bs)
        if bsy <= 0:
            return None
        return 0 if w_int <= 0 else math.ceil(h_int / bsy)
    except Exception as exc:  # never fatal — progress is a nice-to-have
        print(f"[polymer_job] block estimate skipped ({exc})", flush=True)
        return None


def estimate_total_blocks(cfg: dict) -> int | None:
    """Best-effort: open the Level-1 once to read its shape and block size."""
    # PRISMA's reader downloads ancillary data in __init__ and has no context
    # manager, so probing it would do that expensive work twice. Skip it.
    if resolve_api(cfg) == "v5" or effective_v4_sensor(cfg) == "prisma":
        return None
    try:
        with build_level1(cfg) as probe:
            return blocks_for_level1(probe)
    except Exception as exc:  # never fatal — progress is a nice-to-have
        print(f"[polymer_job] block estimate skipped ({exc})", flush=True)
        return None


def _write_result(
    path: str,
    run_id: str,
    rc: int,
    output: str | None,
    error: str,
    envi: str | None = None,
    postprocess_olci: bool = False,
) -> None:
    if not path:
        return
    try:
        p = Path(path)
        tmp = p.with_suffix(p.suffix + ".tmp")
        payload = {"run_id": run_id, "rc": rc, "output": output, "error": error}
        if envi:
            payload["envi"] = envi
        if postprocess_olci:
            payload["postprocess_olci"] = True
        tmp.write_text(json.dumps(payload, ensure_ascii=False))
        tmp.replace(p)  # atomic
    except Exception:
        pass


def _infer_olci_postprocess_kernel(cfg: dict, out_p: Path) -> tuple[int, int] | None:
    """Fallback RR/FR kernel from L1 input name when output was renamed (and possibly cropped)."""
    out_upper = out_p.name.upper()
    if "_ERR" in out_upper or "_EFR" in out_upper:
        return None
    in_upper = Path(str(cfg.get("input") or "")).name.upper()
    if "_ERR" in in_upper:
        return (13, 13)
    if "_EFR" in in_upper:
        return (49, 49)
    return None


def _maybe_postprocess_olci(cfg: dict, output_path: str) -> bool:
    """Optionally apply polymer.postprocess_olci (STREAK + CLOUD_EDGE) in place for OLCI NetCDF outputs."""
    if not bool(cfg.get("postprocess_olci", False)):
        return False
    out_p = Path(output_path)
    if not out_p.is_file():
        return False
    if out_p.suffix.lower() != ".nc":
        print("[polymer_job] WARNING: OLCI post-processing skipped (requires NetCDF output).", flush=True)
        return False
    eff_sensor = effective_v4_sensor(cfg)
    if eff_sensor not in ("olci", "auto", ""):
        print(f"[polymer_job] OLCI post-processing skipped for sensor '{eff_sensor}'.", flush=True)
        return False
    try:
        import tempfile
        from polymer.postprocess_olci import olci_postprocess

        kernel = _infer_olci_postprocess_kernel(cfg, out_p)
        print(f"[polymer_job] Applying OLCI post-processing (STREAK + CLOUD_EDGE) -> {out_p.name}", flush=True)
        with tempfile.TemporaryDirectory(dir=str(out_p.parent)) as tmp_dir:
            tmp_dir_p = Path(tmp_dir)
            if kernel is not None:
                olci_postprocess(out_p, tmp_dir_p, kernel=kernel)
            else:
                olci_postprocess(out_p, tmp_dir_p)
            processed = tmp_dir_p / out_p.name
            if processed.is_file():
                os.replace(str(processed), str(out_p))
        print(f"[polymer_job] OLCI post-processing completed -> {out_p.name}", flush=True)
        return True
    except Exception as exc:
        print(f"[polymer_job] WARNING: OLCI post-processing skipped ({exc})", flush=True)
        return False


def _maybe_export_envi(cfg: dict, output_path: str) -> str | None:
    """Optionally export a North-up ENVI cube (.envi + .hdr) next to `output_path`."""
    if not bool(cfg.get("export_envi", False)):
        return None
    out_p = Path(output_path)
    if not out_p.is_file():
        return None
    envi_p = out_p.with_suffix(".envi")
    try:
        import quicklook

        print(f"[polymer_job] Exporting North-up ENVI cube -> {envi_p}", flush=True)
        bin_p, hdr_p, bands = quicklook.export_envi(str(out_p), str(envi_p))
        print(f"[polymer_job] ENVI -> {bin_p} + {hdr_p.name} ({len(bands)} bands)", flush=True)
        return str(bin_p)
    except Exception as exc:
        print(f"[polymer_job] WARNING: ENVI export skipped ({exc})", flush=True)
        return None


def _has_nasa_credentials() -> bool:
    return cred.has_earthdata()


def _has_cds_credentials() -> bool:
    cds_rc = os.environ.get("CDSAPI_RC")
    if cds_rc and Path(cds_rc).exists():
        return True
    return bool(cred.read_cds().get("key"))


def _has_meteo_credentials() -> bool:
    return _has_nasa_credentials() or _has_cds_credentials()


def _normalize_split_bands(val) -> bool | None:
    """Normalize v5 split_bands value: 'auto'/None/'' -> None (sensor default), else bool."""
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = val.strip().lower()
        if low in ("", "auto", "none", "null", "default"):
            return None
        if low in ("true", "1", "yes"):
            return True
        if low in ("false", "0", "no"):
            return False
    return bool(val)


def normalize_rod_version(pk: dict) -> None:
    """Validate and normalize `rod_version` (4 or 5) if provided."""
    if "rod_version" not in pk or pk["rod_version"] in (None, ""):
        pk.pop("rod_version", None)
        return
    val = pk["rod_version"]
    if isinstance(val, bool):
        raise _explained(ValueError(i18n.t("err.param.rod_version", value=repr(val))))
    try:
        rv = int(val)
    except (TypeError, ValueError) as exc:
        raise _explained(ValueError(i18n.t("err.param.rod_version", value=repr(val)))) from exc
    if rv not in (4, 5):
        raise _explained(ValueError(i18n.t("err.param.rod_version", value=repr(rv))))
    pk["rod_version"] = rv


_PRISMA_L1_PREFIX = "PRS_L1_STD_OFFL_"
_PRISMA_L2C_PREFIX = "PRS_L2C_STD_"


def prisma_l2c_companion(l1: Path, api: str = "v5") -> Path | None:
    """
    The PRISMA Level-2C companion of Level-1 product `l1` (it carries the
    per-pixel viewing angles), or None when it is not on disk.

    - v4 (polymer.v4.level1_prisma) only looks for the standard name
      PRS_L1_STD_OFFL_<...> -> PRS_L2C_STD_<...>;
    - v5 (eoread.readers.prisma) tries that name first, then a single
      PRS_L2C_*_<start>_*.he5 file with the same acquisition start time.
    """
    l1 = Path(l1)
    if l1.name.startswith(_PRISMA_L1_PREFIX):
        cand = l1.with_name(l1.name.replace(_PRISMA_L1_PREFIX, _PRISMA_L2C_PREFIX, 1))
        if cand.exists():
            return cand
    if api == "v4":
        return None
    m = re.search(r"_(\d{14})_(\d{14})_", l1.name)
    if m:
        hits = sorted(l1.parent.glob(f"PRS_L2C_*_{m.group(1)}_*.he5"))
        if len(hits) == 1:
            return hits[0]
    return None


def _prisma_l2c_error(src: Path, api: str) -> str | None:
    """Preflight message when the PRISMA L2C companion of `src` cannot be found."""
    if src.name.upper().startswith("PRS_L2"):
        return i18n.t("err.pf.prisma_l2_file", prefix=_PRISMA_L1_PREFIX)
    if prisma_l2c_companion(src, api) is not None:
        return None
    if src.name.startswith(_PRISMA_L1_PREFIX):
        expected = src.name.replace(_PRISMA_L1_PREFIX, _PRISMA_L2C_PREFIX, 1)
    else:
        expected = f"{_PRISMA_L2C_PREFIX}..."
    if api == "v4":
        return i18n.t("err.pf.prisma_companion_v4", expected=expected)
    return i18n.t("err.pf.prisma_companion", expected=expected)


def _preflight(cfg: dict) -> str | None:
    """Cheap input checks before doing any real work. Returns an error string or None."""
    raw_input = str(cfg.get("input") or "").strip()
    if not raw_input:
        return i18n.t("err.pf.no_input")
    src = Path(raw_input)
    if not src.exists():
        return i18n.t("err.pf.input_missing", name=src.name)

    sensor = resolve_sensor(cfg)
    eff_sensor = effective_v4_sensor(cfg)
    api = resolve_api(cfg)

    if api == "v4" and sensor in _V5_ONLY_SENSORS:
        return i18n.t("err.pf.needs_v5", sensor=sensor)
    if api == "v5" and sensor not in ("", "auto") and sensor not in _V5_SUPPORTED_SENSORS:
        return i18n.t("err.pf.v5_no_sensor", sensor=sensor)
    if eff_sensor == "hawkeye" and ".L1A" in src.name.upper() and ".L1C" not in src.name.upper():
        return i18n.t("err.pf.hawkeye_l1a")

    if api == "v5" and has_crop(cfg.get("l1_kwargs")) and not v5_crop_supported(cfg):
        return _v5_crop_error(cfg)

    raw_out_name = str(cfg.get("output_name") or "")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_out_name):
        return i18n.t("err.pf.outname_control")
    name = safe_output_name(raw_out_name)
    if name:
        if api == "v5" and name.lower().endswith(".hdf"):
            return i18n.t("err.pf.v5_hdf_name")
        out = Path(cfg.get("output_dir") or "/data/output") / name
        if out.resolve() == src.resolve():
            return i18n.t("err.pf.outname_same")

    kind = (cfg.get("ancillary") or "auto").lower()
    if src.suffix.lower() == ".csv":
        if api == "v5":
            return i18n.t("err.pf.csv_v5")
        if eff_sensor not in _ASCII_SENSORS:
            return i18n.t("err.pf.csv_sensor")
        try:
            with src.open(encoding="utf-8-sig", errors="replace") as fh:
                columns = {c.strip().strip('"') for c in fh.readline().split(";")}
        except OSError:
            columns = set()
        if columns and "DETECTOR" not in columns:
            return i18n.t("err.pf.csv_detector")

    if kind == "ecmwft":
        if api == "v5":
            return i18n.t("err.pf.ecmwft_v5")
        if eff_sensor not in ("", "auto", "msi"):
            return i18n.t("err.pf.ecmwft_sensor", sensor=eff_sensor)
    if kind == "nasa" and not _has_nasa_credentials():
        return i18n.t("err.pf.nasa_missing")
    if kind == "era5" and not _has_cds_credentials():
        return i18n.t("err.pf.era5_missing")

    preset = str(cfg.get("preset") or "none").strip() or "none"
    if preset not in ("none", "v3_5", "minabs2_OLCI", "minabs2_MSI"):
        return i18n.t("err.pf.preset", preset=repr(preset))
    if str(cfg.get("fmt") or "netcdf4") not in ("netcdf4", "hdf4"):
        return i18n.t("err.pf.fmt", fmt=repr(cfg.get("fmt")))
    if _land_mode(cfg) not in ("mask", "process", "gsw"):
        return f"Unknown land handling: {cfg.get('landmask')!r}"
    if eff_sensor == "msi" and str(cfg.get("resolution") or "60") not in ("10", "20", "60"):
        return f"Invalid Sentinel-2 resolution: {cfg.get('resolution')!r} (10, 20 or 60)."

    if sensor == "prisma":
        if kind == "none":
            return i18n.t("err.pf.prisma_no_climatology")
        l2c_err = _prisma_l2c_error(src, api)
        if l2c_err:
            return l2c_err
        if not _has_meteo_credentials():
            # Both Polymer v4 and v5 need it for PRISMA: no API fallback helps.
            return i18n.t("err.pf.prisma_meteo")

    if (
        api == "v5"
        and eff_sensor not in _V5_EMBEDDED_METEO_SENSORS
        and (kind == "none" or (kind == "auto" and _auto_ancillary_kind() is None))
    ):
        # In Polymer v5, only OLCI and MERIS carry embedded meteorological data;
        # all other sensors require an ancillary provider (NASA Earthdata or ERA5).
        # Switching to v4 is no remedy in general: the v4 NASA/MSI/Landsat-8/HICO
        # readers turn ancillary None into Ancillary_NASA(), which needs an
        # Earthdata account. Only MSI has an alternative (embedded ECMWF, v4).
        msg = (
            "Polymer API v5 needs meteorological data (ozone / wind / pressure) "
            "for this sensor and has no built-in climatologies: only OLCI and "
            "MERIS embed them in the Level-1 product. Add a NASA Earthdata "
            "account or a Copernicus CDS key in the Setup tab and choose NASA or "
            "ERA5 as the meteorological source."
        )
        if eff_sensor == "msi":
            msg += (
                " For Sentinel-2 MSI you can also choose 'ECMWFT' (ECMWF data "
                "embedded in the product), which runs with Polymer API v4."
            )
        return msg

    if (cfg.get("landmask") or "").lower() == "gsw":
        eff_sensor = effective_v4_sensor(cfg)
        if api == "v4" and eff_sensor not in _LANDMASK_SENSORS and eff_sensor not in ("", "auto"):
            return i18n.t("err.pf.gsw_sensor", sensor=eff_sensor)
        try:
            agg = int(cfg.get("gsw_agg") if cfg.get("gsw_agg") is not None else 1)
        except (TypeError, ValueError):
            return i18n.t("err.pf.gsw_agg", value=repr(cfg.get('gsw_agg')))
        if agg <= 0 or (agg & (agg - 1)) != 0:
            return i18n.t("err.pf.gsw_agg", value=agg)
        try:
            thr = float(cfg.get("gsw_threshold") if cfg.get("gsw_threshold") is not None else 50.0)
        except (TypeError, ValueError):
            return i18n.t("err.pf.gsw_threshold", value=repr(cfg.get('gsw_threshold')))
        if not math.isfinite(thr) or not (0.0 <= thr <= 100.0):
            return i18n.t("err.pf.gsw_threshold", value=thr)

    l1_kw = dict(cfg.get("l1_kwargs") or {})
    for k in ("sline", "eline", "scol", "ecol"):
        val = l1_kw.get(k)
        if val not in (None, ""):
            if isinstance(val, bool):
                return i18n.t("err.pf.crop_int", field=k, value=repr(val))
            try:
                int(val)
            except (TypeError, ValueError):
                return i18n.t("err.pf.crop_int", field=k, value=repr(val))
    sline = _opt_int(l1_kw.get("sline"), 0)
    eline = _opt_int(l1_kw.get("eline"), -1)
    scol = _opt_int(l1_kw.get("scol"), 0)
    ecol = _opt_int(l1_kw.get("ecol"), -1)
    if sline < 0 or scol < 0:
        return i18n.t("err.pf.crop_start", sline=sline, scol=scol)
    if eline >= 0 and eline <= sline:
        return i18n.t("err.pf.crop_end_line", eline=eline, sline=sline)
    if ecol >= 0 and ecol <= scol:
        return i18n.t("err.pf.crop_end_col", ecol=ecol, scol=scol)
    res = str(cfg.get("resolution") or "60")
    factor = {"20": 3, "10": 6}.get(res)
    if api == "v4" and eff_sensor == "msi" and factor:
        # The full grid is a multiple of the factor, so for an open end only
        # the start (and a negative end) matters.
        for start, end, names in ((sline, eline, "sline/eline"), (scol, ecol, "scol/ecol")):
            size = (end if end >= 0 else end + 1) - start
            if size % factor:
                return i18n.t("err.pf.msi_multiple", res=res, names=names, factor=factor)
    if api == "v4" and _is_crop_active(l1_kw) and (
        src.suffix.lower() == ".csv" or _is_snap_netcdf_v4(src, eff_sensor, api)
    ):
        return i18n.t("err.pf.crop_unsupported")

    ext_mask = (cfg.get("external_mask_path") or "").strip()
    regions = cfg.get("custom_mask_regions") or []
    if api == "v5" and eff_sensor == "pace_oci":
        given = [
            k for k in ("bands_corr", "bands_oc", "bands_rw")
            if (cfg.get("polymer_kwargs") or {}).get(k) not in (None, "", [])
        ]
        if given and len(given) != 3:
            return i18n.t("err.pf.pace_bands")
    if api == "v5" and (ext_mask or regions):
        return i18n.t("err.pf.v5_mask")
    if ext_mask:
        try:
            mp = _resolve_external_mask_path(ext_mask)
        except ValueError as exc:
            return str(exc)
        if not mp.is_file():
            return i18n.t("err.pf.mask_missing", name=mp.name)

    pk_in = dict(cfg.get("polymer_kwargs") or {})
    alt_raw = pk_in.get("altitude")
    if alt_raw not in (None, ""):
        if isinstance(alt_raw, bool):
            return i18n.t("err.pf.altitude", value=repr(alt_raw))
        try:
            alt_f = float(alt_raw)
        except (TypeError, ValueError):
            return i18n.t("err.pf.altitude", value=repr(alt_raw))
        if not math.isfinite(alt_f):
            return i18n.t("err.pf.altitude", value=repr(alt_raw))

    try:
        normalize_calib(pk_in)
        validate_weights(pk_in)
        normalize_rod_version(pk_in)
        if api == "v4":
            resolve_v4_datasets(cfg)
    except ValueError as exc:
        return str(exc)

    if api == "v4":
        try:
            want_unc = bool(int(pk_in.get("uncertainties", 0))) if pk_in.get("uncertainties") is not None else False
        except (TypeError, ValueError):
            want_unc = bool(pk_in.get("uncertainties"))
        if want_unc and (
            src.suffix.lower() == ".csv"
            or _is_snap_netcdf_v4(src, eff_sensor, api)
            or (eff_sensor not in _V4_UNCERTAINTY_SENSORS and eff_sensor not in ("", "auto"))
        ):
            src_label = "ASCII CSV" if src.suffix.lower() == ".csv" else (
                "SNAP NetCDF" if _is_snap_netcdf_v4(src, eff_sensor, api) else eff_sensor
            )
            return i18n.t("err.pf.unc_sensor", source=src_label)

        explicit_ds = pk_in.get("datasets") if "datasets" in pk_in else cfg.get("datasets")
        if explicit_ds is not None and not want_unc:
            unc_requested = [
                d.strip()
                for d in explicit_ds
                if isinstance(d, str)
                and (
                    d.strip() in _V4_UNCERTAINTY_DATASETS
                    or re.fullmatch(r"rho_w_unc\d+", d.strip())
                )
            ]
            if unc_requested:
                return i18n.t("err.pf.unc_datasets", names=", ".join(unc_requested))

        partial_raw = pk_in.get("partial")
        if partial_raw not in (None, ""):
            if isinstance(partial_raw, bool):
                return i18n.t("err.pf.partial_value", value=repr(partial_raw))
            try:
                partial_val = int(partial_raw)
            except (TypeError, ValueError):
                return i18n.t("err.pf.partial_value", value=repr(partial_raw))
            if partial_val >= 1:
                if explicit_ds is None:
                    return i18n.t("err.pf.partial_datasets", value=partial_val)
                bad_opt = [
                    d.strip()
                    for d in explicit_ds
                    if isinstance(d, str)
                    and (
                        d.strip() in _V4_OPTIMIZATION_DATASETS
                        or any(
                            re.fullmatch(rf"{re.escape(pref)}\d+", d.strip())
                            for pref in _V4_OPTIMIZATION_BAND_PREFIXES
                        )
                    )
                ]
                if bad_opt:
                    return i18n.t("err.pf.partial_optim", value=partial_val, names=", ".join(bad_opt))

    if api == "v5":
        v5 = dict(cfg.get("v5_kwargs") or {})
        if v5.get("outputs") == "named":
            names = v5.get("outputs_names")
            if (
                not isinstance(names, list)
                or not names
                or any(not isinstance(n, str) or not n.strip() for n in names)
            ):
                return i18n.t("err.pf.v5_named")

    # Verify the destination filesystem has enough free space before starting.
    disk_est = estimate_job_disk_mb(cfg)
    out_dir = Path(cfg.get("output_dir") or "/data/output")
    out_free_mb = _dir_free_mb(out_dir)
    if out_free_mb < disk_est["required_output_mb"]:
        return i18n.t(
            "err.pf.disk_output", path=out_dir, free=f"{out_free_mb:.0f}",
            need=f"{disk_est['required_output_mb']:.0f}", est=f"{disk_est['estimated_output_mb']:.0f}",
            margin=f"{disk_est['safety_margin_mb']:.0f}",
        )
    if disk_est["cache_mb"] > 0:
        cache_dir = (DATA_ROOT / "ancillary") if (DATA_ROOT / "ancillary").exists() else DATA_ROOT
        data_free_mb = _dir_free_mb(cache_dir)
        if data_free_mb < disk_est["required_data_mb"]:
            return i18n.t(
                "err.pf.disk_data", path=cache_dir, free=f"{data_free_mb:.0f}",
                need=f"{disk_est['required_data_mb']:.0f}",
            )
        if _status.same_filesystem(out_dir, cache_dir):
            shared_free_mb = min(out_free_mb, data_free_mb)
            combined_req_mb = (
                disk_est["estimated_output_mb"]
                + disk_est["cache_mb"]
                + disk_est["safety_margin_mb"]
            )
            if shared_free_mb < combined_req_mb:
                return i18n.t(
                    "err.pf.disk_shared", path=out_dir, free=f"{shared_free_mb:.0f}",
                    need=f"{combined_req_mb:.0f}", est=f"{disk_est['estimated_output_mb']:.0f}",
                    cache=f"{disk_est['cache_mb']:.0f}", margin=f"{disk_est['safety_margin_mb']:.0f}",
                )

    if (
        api == "v4"
        and eff_sensor in _V4_NEEDS_METEO_SENSORS
        and (kind == "none" or (kind == "auto" and _auto_ancillary_kind() is None))
    ):
        # These v4 readers turn "no ancillary" into Ancillary_NASA() on their own.
        other = i18n.t("err.pf.meteo_other_msi") if eff_sensor == "msi" else ""
        return i18n.t("err.pf.meteo_needed", sensor=eff_sensor, other=other)

    return None


def _probe_mask_shape(mp: Path) -> tuple[int, ...] | None:
    """Best-effort fast shape inspection of an external mask file."""
    ext = mp.suffix.lower()
    try:
        if ext == ".npy":
            import numpy as np

            arr = np.load(str(mp), mmap_mode="r", allow_pickle=False)
            return tuple(int(x) for x in arr.shape)
        if ext in (".tif", ".tiff"):
            import rasterio

            with rasterio.open(str(mp)) as src:
                return (int(src.height), int(src.width))
    except Exception:
        return None
    return None


def inspect_job_preflight(cfg: dict) -> dict:
    """
    Structured pre-run check for UI feedback without executing Polymer.

    Returns `{input, input_name, sensor, api, ok, errors, warnings, info}`.
    """
    src = Path(cfg.get("input", ""))
    api = resolve_api(cfg)
    sensor = effective_v4_sensor(cfg)
    errors: list[str] = []
    warnings: list[str] = []
    info: list[str] = [f"Sensor: {sensor} · API: {api}"]

    err = _preflight(cfg)
    if err:
        errors.append(err)

    if api == "v4" and sensor == "auto" and not _is_snap_netcdf_v4(src, sensor, api):
        warnings.append(i18n.t("err.warn.sensor_auto"))
    if api == "v4" and src.suffix.lower() == ".csv":
        info.append("Input format: ASCII CSV (Level1_ASCII)")
        if sensor in ("modis", "viirs", "seawifs"):
            warnings.append(i18n.t("err.warn.csv_reflectance"))
    elif _is_snap_netcdf_v4(src, sensor, api):
        info.append("Input format: SNAP NetCDF (Level1_NETCDF)")

    kind = (cfg.get("ancillary") or "auto").lower()
    if api == "v4" and sensor == "msi" and kind == "none":
        key = "err.warn.msi_none" if _has_nasa_credentials() else "err.warn.msi_none_no_account"
        warnings.append(i18n.t(key))

    pk_in = dict(cfg.get("polymer_kwargs") or {})
    alt_raw = pk_in.get("altitude")
    try:
        alt_val = float(alt_raw) if alt_raw not in (None, "") and not isinstance(alt_raw, bool) else 0.0
    except (TypeError, ValueError):
        alt_val = 0.0
    if alt_val != 0.0:
        if api == "v5":
            warnings.append(i18n.t("err.warn.v5_altitude"))
        elif sensor in ("prisma", "hico") or src.suffix.lower() == ".csv":
            warnings.append(i18n.t("err.warn.reader_altitude", sensor=sensor))

    if api == "v5":
        glint = str(pk_in.get("glint_precorrection", "")).strip().lower()
        if glint in ("false", "0", "no"):
            warnings.append(i18n.t("err.warn.v5_glint"))
        reject = pk_in.get("BITMASK_REJECT")
        if reject not in (None, "") and str(reject) != "1023":
            warnings.append(i18n.t("err.warn.v5_bitmask"))

    try:
        if int(pk_in.get("partial") or 0) > 0:
            warnings.append(i18n.t("err.warn.partial", value=pk_in.get("partial")))
    except (TypeError, ValueError):
        pass

    if api == "v4" and not errors:
        try:
            ds_list = resolve_v4_datasets(cfg)
            if ds_list is not None:
                info.append(f"v4 datasets: {len(ds_list)} selected")
        except ValueError:
            pass

    if _land_mode(cfg) == "gsw":
        if api == "v4" and src.suffix.lower() == ".csv":
            warnings.append(i18n.t("err.warn.csv_gsw"))
        has_tiles = GSW_DIR.is_dir() and any(
            p for p in GSW_DIR.iterdir() if not p.name.startswith(".")
        )
        if has_tiles:
            info.append("GSW tiles cached locally.")
        else:
            warnings.append(i18n.t("err.warn.gsw_empty"))
        try:
            thr_val = float(cfg.get("gsw_threshold") if cfg.get("gsw_threshold") is not None else 50.0)
            if api == "v5" and thr_val != 50.0:
                warnings.append(i18n.t("err.warn.v5_gsw_threshold"))
        except (TypeError, ValueError):
            pass

    if api == "v5" and (kind == "nasa" or (kind == "auto" and _auto_ancillary_kind() == "nasa")):
        ed = cred.read_earthdata(migrate=False)
        if ed.get("mode") == "token":
            warnings.append(i18n.t("err.warn.v5_token"))

    if bool(cfg.get("postprocess_olci", False)):
        if sensor in ("olci", "auto", ""):
            if api == "v4" and str(cfg.get("fmt") or "netcdf4").lower() == "hdf4":
                warnings.append(i18n.t("err.warn.olci_pp_hdf"))
            else:
                if api == "v4":
                    ds_v4 = resolve_v4_datasets(cfg)
                    if ds_v4 is not None and ("logchl" not in ds_v4 or "bitmask" not in ds_v4):
                        warnings.append(i18n.t("err.warn.olci_pp_datasets"))
                info.append("OLCI post-processing enabled: adds STREAK and CLOUD_EDGE flags (includes logchl).")
        else:
            warnings.append(i18n.t("err.warn.olci_pp_sensor", sensor=sensor))

    ext_mask = (cfg.get("external_mask_path") or "").strip()
    if ext_mask and not errors:
        try:
            mp = _resolve_external_mask_path(ext_mask)
            shape = _probe_mask_shape(mp)
            shape_txt = f" ({'×'.join(str(x) for x in shape)})" if shape else ""
            info.append(f"External mask: {mp.name}{shape_txt}")
            if shape is not None:
                non_singleton = [d for d in shape if d != 1]
                if len(shape) < 2 or (len(shape) > 2 and len(non_singleton) != 2):
                    errors.append(i18n.t("err.pf.mask_not_2d", shape=shape))
        except Exception:
            pass
        crop_active = _is_crop_active(cfg.get("l1_kwargs") or {})
        if crop_active:
            warnings.append(i18n.t("err.warn.crop_mask"))

    for reg in cfg.get("custom_mask_regions") or []:
        if not isinstance(reg, dict):
            continue
        try:
            rs0 = _opt_int(reg.get("sline"), 0)
            re1 = _opt_int(reg.get("eline"), -1)
            cs0 = _opt_int(reg.get("scol"), 0)
            ce1 = _opt_int(reg.get("ecol"), -1)
            if (re1 >= 0 and re1 <= rs0) or (ce1 >= 0 and ce1 <= cs0):
                warnings.append(i18n.t("err.warn.region_empty"))
                break
        except (TypeError, ValueError):
            warnings.append(i18n.t("err.warn.region_int"))
            break

    disk_est = estimate_job_disk_mb(cfg)
    ram_est = estimate_job_ram_mb(cfg)
    if disk_est["input_mb"] > 0:
        info.append(
            f"Input: {disk_est['input_mb']:.1f} MB · Est. output: ~{disk_est['estimated_output_mb']:.0f} MB · Est. peak RAM: ~{ram_est['estimated_mb'] / 1024:.1f} GB"
        )
    else:
        info.append(f"Est. peak RAM: ~{ram_est['estimated_mb'] / 1024:.1f} GB")

    return {
        "input": str(src),
        "input_name": src.name,
        "sensor": sensor,
        "api": api,
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "info": info,
        "disk": disk_est,
        "ram": ram_est,
    }


# (key, any of these, and also any of these) in order of priority: the first match
# wins, so the precise causes come before the generic ones. {detail} in a message
# is the last line of the traceback.
_CDS_CONTEXT = ("ancillary_era5", "cdsapi", "cds.climate", "ancillary/era5")
_ERROR_HINTS = [
    ("disk_full", ("No space left on device", "[Errno 28]", "Disk quota exceeded"), ()),
    ("era5_folder", ("does not exist.Please create it for hosting ERA5", "ancillary/ERA5\" does not",
                     "ancillary/ERA5' does not"), ()),
    ("missing_wget", ("wget: not found", "wget: command not found"), ()),
    ("dns", ("Temporary failure in name resolution", "Name or service not known", "Could not resolve host",
             "unable to resolve host address", "getaddrinfo failed", "NameResolutionError",
             "Failed to resolve"), ()),
    ("certificate", ("CERTIFICATE_VERIFY_FAILED", "certificate verify failed",
                     "cannot verify urs.earthdata"), ()),
    ("network", ("Read timed out", "ConnectTimeout", "Connection timed out", "Connection refused",
                 "Network is unreachable", "Max retries exceeded", "Connection reset by peer",
                 "RemoteDisconnected"), ()),
    ("earthdata", ("authenticating to NASA EarthData", "urs.earthdata", "401 Unauthorized",
                   "Username/Password Authentication Failed"), ()),
    ("cds_licence", ("not agreed to the required terms", "required licences", "licences not accepted",
                     "Terms and conditions have not been accepted"), ()),
    ("cds_queue", ("Maximum number queued requests", "The job has been rejected"), ()),
    ("cds_key", ("401 Client Error", "Authorization failed", "invalid_token", "Bad token",
                 "403 Client Error"), _CDS_CONTEXT),
    ("memory", ("MemoryError", "Cannot allocate memory", "Unable to allocate", "std::bad_alloc", "Killed"), ()),
    ("prisma_l2c", ("PRS_L2C",), ("No such file", "FileNotFoundError", "not found")),
    ("damaged_input", ("NetCDF: HDF error", "HDF error", "NetCDF: Unknown file format", "truncated file",
                       "file signature not found", "BadZipFile", "not a valid HDF"), ()),
    ("permission", ("PermissionError", "Permission denied", "Read-only file system", "[Errno 13]",
                    "[Errno 30]"), ()),
    # downstream symptom when the meteo/ozone download failed
    ("meteo", ("polymer/ancillary.py", "polymer/ancillary_era5.py", "polymer/v4/ancillary.py",
               "polymer/v4/ancillary_era5.py", "eoread/ancillary/"), ()),
    ("sensor", ("Unable to detect sensor",), ()),
    ("auxdata", ("LUT.hdf", "No such file or directory: '/data/auxdata", "get_auxdata"), ()),
    ("missing_folder", ("METEO does not exist", "/data/ancillary"), ("does not exist",)),
    ("product_incomplete", ("FileNotFoundError", "No such file or directory"), ("/data/input/",)),
]


def _humanize_error(text: str) -> str:
    """Turn a raw traceback / message into what happened and what to do."""
    lines = text.strip().splitlines()
    detail = lines[-1].strip()[:300] if lines else i18n.t("err.job.unknown_detail")
    for key, needles, context in _ERROR_HINTS:
        if not any(n in text for n in needles):
            continue
        if context and not any(c in text for c in context):
            continue
        return i18n.t(f"err.job.{key}", detail=detail)
    return i18n.t("err.job.unknown", detail=detail)


def _explained(exc: Exception) -> Exception:
    """Mark an exception whose message is already written for the user."""
    exc.explained = True
    return exc


def _friendly_error(exc: BaseException, tb: str) -> str:
    if getattr(exc, "explained", False) and exc.args:
        return str(exc.args[0])
    return _humanize_error(tb)


def _missing_mask_var(name: str, var: str, available) -> Exception:
    names = ", ".join(str(v) for v in list(available)[:12]) or "-"
    return _explained(KeyError(i18n.t("err.mask.no_var", name=name, var=var, available=names)))


def v5_level1_reader(sensor: str) -> tuple[str, str] | None:
    """
    `(module, class)` of the explicit Polymer v5 Level-1 reader for `sensor`, or
    None when polymer.main.read_level1 can dispatch the product by its name.

    See _V5_EXPLICIT_READERS for why these sensors cannot go through read_level1.
    """
    return _V5_EXPLICIT_READERS.get((sensor or "").lower())


class _PrismaCube:
    """
    One PRISMA radiance cube (HDF5 dataset), decompressed once and kept as stored.

    The product holds each cube as a single compressed chunk, so reading any part
    costs the whole decompression: the raw values (uint16, unmodified) are read at
    the first request and every later request is a slice of them.
    """

    def __init__(self, path, h5path: str, shape, dtype):
        self.path, self.h5path = str(path), h5path
        self.shape, self.dtype, self.ndim = tuple(shape), dtype, len(shape)
        self._lock = threading.Lock()
        self._raw = None

    def __getitem__(self, key):
        with self._lock:
            if self._raw is None:
                import h5py

                with h5py.File(self.path, "r") as f:
                    self._raw = f[self.h5path][()]
        return self._raw[key]


def _use_low_ram_prisma_cubes(module) -> bool:
    """
    Make eoread's PRISMA reader scale its radiance cubes band by band.

    `module` is eoread.readers.prisma. As released (2.0.1) it converts each whole
    cube to float64 in one dask block (about 4 GB, whatever the crop), and sorting
    the bands makes the SWIR cube part of every block even when no SWIR band is
    used. Here only the dask blocks of the raw cubes change (one per band): the
    values, the scaling formula, the bands offered to Polymer and their order stay
    those of eoread, so the Level-2 output is bit-identical. A SWIR band requested
    by Polymer is read as usual.

    Returns False, leaving the reader untouched, if eoread no longer has the
    function replaced here.
    """
    original = getattr(module, "_lazy_dset", None)
    if original is None:
        return False
    if getattr(original, "_polymer_gui", False):
        return True

    def lazy_dset(path, h5file, name, chunks=None):
        if chunks is not None or not str(name).endswith("_Cube"):
            return original(path, h5file, name, chunks)
        import dask.array as da
        import numpy as np

        dset = h5file[name]
        rows, _bands, cols = dset.shape
        cube = _PrismaCube(path, str(dset.name), dset.shape, dset.dtype)
        # `meta` given: dask would otherwise probe (and load) the cube right away.
        return da.from_array(
            cube, chunks=(min(rows, 500), 1, cols), name=False,
            meta=np.empty((0, 0, 0), dtype=dset.dtype),
        )

    lazy_dset._polymer_gui = True
    module._lazy_dset = lazy_dset
    return True


def _v5_level1_input(cfg: dict, chunks=None, level1_kwargs: dict | None = None):
    """
    Level-1 input for polymer.main.run_polymer: a Path or an already-opened xr.Dataset.

    Sensors listed in _V5_EXPLICIT_READERS (PRISMA, PACE OCI, HYPSO, SGLI, VENUS,
    EnMAP and the NASA L1C sensors) are opened here with their reader, as the
    upstream tests do, and the dataset is handed to run_polymer. The others (OLCI,
    MSI, MERIS, OLI, HICO) are returned as a Path: run_polymer then reads them
    with read_level1 and applies `chunks` / `level1_kwargs` itself.
    """
    path = Path(cfg["input"])
    reader = v5_level1_reader(effective_v4_sensor(cfg))
    if reader is None:
        return path
    import importlib

    module_name, class_name = reader
    module = importlib.import_module(module_name)
    if module_name == "eoread.readers.prisma":
        _use_low_ram_prisma_cubes(module)
    cls = getattr(module, class_name)
    kw = dict(level1_kwargs or {})
    if chunks:
        kw["chunks"] = chunks
    return cls(path, **kw)


def _ensure_v5_olci_postprocess_outputs(call_kw: dict, pk: dict) -> None:
    """
    Ensure Polymer v5 outputs contain `logchl` and `flags` when OLCI post-processing
    is enabled (`polymer.postprocess_olci` requires both, while `logchl` only carries
    the `debug` tag in Polymer v5's `TagOutputs`).
    """
    mode = call_kw.get("outputs") or "tags"
    if mode in ("all", "created_modified"):
        return
    if mode == "named":
        names = list(call_kw.get("outputs_names") or [])
        for req in ("flags", "logchl"):
            if req not in names:
                names.append(req)
        call_kw["outputs_names"] = names
        return
    if mode == "tags":
        tags = list(call_kw.get("outputs_tags") or ["level2"])
        if "debug" in tags:
            return
        want_unc = bool(pk.get("uncertainties"))
        selected: list[str] = []
        for tag in tags:
            for var in _V5_TAG_OUTPUT_VARS.get(tag, ()):
                if var not in selected:
                    selected.append(var)
            if want_unc and tag == "level2" and "rho_w_unc" not in selected:
                selected.append("rho_w_unc")
        for req in ("flags", "logchl"):
            if req not in selected:
                selected.append(req)
        call_kw["outputs"] = "named"
        call_kw["outputs_names"] = selected
        call_kw["outputs_tags"] = None


def _run_v5(cfg: dict, pk: dict) -> Path:
    from polymer.main import run_polymer

    out_dir = Path(cfg.get("output_dir") or "/data/output")
    out_dir.mkdir(parents=True, exist_ok=True)
    name = safe_output_name(cfg.get("output_name") or "")
    file_out = (out_dir / name) if name else None

    v5 = dict(cfg.get("v5_kwargs") or {})
    mp = int(pk.pop("multiprocessing", 0) or 0)
    pk.pop("external_mask", None)
    _pop_non_solver_kwargs(pk)
    normalize_rod_version(pk)
    l1_crop = dict(cfg.get("l1_kwargs") or {})
    flips = ""
    if has_crop(l1_crop):
        flips = v5_native_flips(cfg)
        if flips is None:
            raise _explained(ValueError(_v5_crop_error(cfg)))
    roi = build_v5_roi(l1_crop, flips)
    if roi:
        print(
            f"[polymer_job] v5 crop: native {_native_crop(l1_crop)} -> roi {roi} "
            f"(axes flipped by the reader: {flips or 'none'})",
            flush=True,
        )

    sensor = effective_v4_sensor(cfg)
    call_kw: dict = {
        "dir_out": None if file_out else out_dir,
        "file_out": file_out,
        "roi": roi,
        "multiprocessing": mp,
        "split_bands": _normalize_split_bands(v5.get("split_bands")),
        "if_exists": "overwrite",
        "outputs": v5.get("outputs") or "tags",
        "outputs_tags": v5.get("outputs_tags") or ["level2"],
        "verbose": True,
    }
    if v5.get("chunks"):
        call_kw["chunks"] = v5["chunks"]
    if v5.get("outputs") == "named" and isinstance(v5.get("outputs_names"), list):
        call_kw["outputs_names"] = [
            n.strip() if isinstance(n, str) else n for n in v5["outputs_names"]
        ]
    if bool(cfg.get("postprocess_olci", False)) and sensor in ("olci", "auto", ""):
        _ensure_v5_olci_postprocess_outputs(call_kw, pk)
    level1_kwargs: dict = {}
    if sensor == "msi":
        level1_kwargs["resolution"] = int(cfg.get("resolution") or 60)

    dem = (v5.get("dem") or "").strip()
    if dem:
        pk["dem"] = dem

    land_mode = _land_mode(cfg)
    if land_mode == "gsw":
        pk["gsw_agg"] = int(cfg.get("gsw_agg", 1))
    elif land_mode == "process":
        # Override sensor defaults (MSI/VENUS/HYPSO set gsw_agg by default) so GSW
        # tiles are not unnecessarily downloaded when land pixels are processed.
        pk["gsw_agg"] = None

    anc_kind = (cfg.get("ancillary") or "auto").lower()
    if anc_kind in ("auto", "none", "nasa", "era5"):
        pk["ancillary"] = build_v5_ancillary(anc_kind)
    else:
        raise ValueError(f"Unknown ancillary source: {anc_kind!r}")

    level1 = _v5_level1_input(cfg, call_kw.get("chunks"), level1_kwargs)
    if isinstance(level1, Path) and level1_kwargs:
        # read_level1 receives them through run_polymer (ignored for datasets).
        call_kw["level1_kwargs"] = level1_kwargs
    return run_polymer(level1, **call_kw, **pk)


def _start_ram_watchdog(max_ram_gb, result_path: str, run_id: str):
    """Background daemon that aborts the job cleanly if physical PSS exceeds `max_ram_gb`."""
    try:
        limit_gb = float(max_ram_gb) if max_ram_gb not in (None, "") else 0.0
    except (TypeError, ValueError):
        return None
    if limit_gb <= 0 or not Path("/proc").is_dir():
        return None
    import signal
    import threading
    import time

    limit_kb = int(limit_gb * 1024 * 1024)
    stop_ev = threading.Event()
    pgid = os.getpgrp()
    # Run by hand from a shell, the group is the shell's: never signal it.
    own_group = pgid == os.getpid()

    def _watch():
        while not stop_ev.wait(1.0):
            pss_kb = procgroup.group_pss_kb(pgid)
            if pss_kb is not None and pss_kb > limit_kb:
                used_gb = pss_kb / (1024 * 1024)
                msg = i18n.t("err.job.ram_limit", used=f"{used_gb:.2f}", limit=f"{limit_gb:.1f}")
                print(f"[polymer_job] ERROR: {msg}", flush=True)
                _write_result(result_path, run_id, 1, None, msg)
                if not own_group:
                    os._exit(1)
                _ABORTING.set()  # this process ignores its own SIGTERM below
                try:
                    os.killpg(pgid, signal.SIGTERM)
                    time.sleep(2.0)
                    os.killpg(pgid, signal.SIGKILL)  # workers that did not stop
                except Exception:
                    pass
                os._exit(1)

    t = threading.Thread(target=_watch, daemon=True)
    t.start()
    return stop_ev


_ABORTING = threading.Event()


def _on_sigterm(_signum, _frame):
    """Cancel: unwind normally so the temporary credential folder is removed."""
    if not _ABORTING.is_set():
        raise SystemExit(143)


def run(args) -> int:
    watchdogs: list = []
    try:
        return _run(args, watchdogs)
    finally:  # also on the early error returns
        for stop in watchdogs:
            if stop is not None:
                stop.set()


def _run(args, watchdogs: list) -> int:
    cfg = json.loads(Path(args.config).read_text())

    pk = dict(cfg.get("polymer_kwargs") or {})
    apply_land_mode(cfg, pk)
    apply_cloud_mode(cfg, pk)
    hw_cpus = max(1, os.cpu_count() or 1)
    try:
        max_cores = int(cfg.get("max_cores") or hw_cpus)
    except (TypeError, ValueError):
        max_cores = hw_cpus
    max_cores = max(1, min(max_cores, hw_cpus))
    mp = int(pk.get("multiprocessing", 0) or 0)
    if mp < 0:
        if max_cores < hw_cpus:
            pk["multiprocessing"] = max_cores
            mp = max_cores
    elif mp > max_cores:
        pk["multiprocessing"] = max_cores
        mp = max_cores

    os.environ.setdefault("MALLOC_ARENA_MAX", "2")
    # Only for runs outside Docker: the image already pins these to 1.
    threads = "1" if mp != 0 else str(max_cores)
    os.environ.setdefault("OMP_NUM_THREADS", threads)
    os.environ.setdefault("OPENBLAS_NUM_THREADS", threads)
    os.environ.setdefault("MKL_NUM_THREADS", threads)
    watchdogs.append(_start_ram_watchdog(cfg.get("max_ram_gb"), args.result, args.run_id))

    api = resolve_api(cfg)
    resolved = effective_v4_sensor(cfg)
    print(f"[polymer_job] run-id  = {args.run_id or '-'}", flush=True)
    print(f"[polymer_job] input   = {cfg['input']}", flush=True)
    print(
        f"[polymer_job] sensor  = {cfg.get('sensor', 'auto')}"
        + (f" -> {resolved}" if resolved != (cfg.get('sensor') or 'auto').lower() else "")
        + f"  (api={api})",
        flush=True,
    )
    print(f"[polymer_job] output  = {cfg.get('output_dir')}  ({cfg.get('fmt')})", flush=True)
    if "_balanced_from_mp" in cfg:
        print(
            f"[polymer_job] parallel core balance: multiprocessing "
            f"{cfg['_balanced_from_mp']} -> {mp}",
            flush=True,
        )
    print(f"[polymer_job] kwargs  = {pk}", flush=True)

    err = _preflight(cfg)
    if err:
        print(f"[polymer_job] ERROR: {err}", flush=True)
        _write_result(args.result, args.run_id, 1, None, err)
        return 1

    try:
        apply_preset(cfg, pk)
        normalize_calib(pk)
        validate_weights(pk)
        normalize_rod_version(pk)
        ext_mask = (cfg.get("external_mask_path") or "").strip()
        if ext_mask:
            pk["external_mask"] = load_external_mask(
                ext_mask,
                var_name=str(cfg.get("external_mask_var") or "").strip(),
                invert=bool(cfg.get("invert_external_mask", False)),
            )
    except Exception as exc:
        tb = traceback.format_exc()
        traceback.print_exc()
        friendly = _friendly_error(exc, tb)
        print(f"[polymer_job] ERROR: {friendly}", flush=True)
        _write_result(args.result, args.run_id, 1, None, friendly)
        return 1

    try:
        with cred.earthdata_runtime_env():
            if api == "v5":
                print("[polymer_job] BLOCKS_TOTAL unknown", flush=True)
                out = str(_run_v5(cfg, pk))
            else:
                from contextlib import ExitStack
                from polymer.v4.main import run_atm_corr

                l1 = build_level1(cfg)
                regions = cfg.get("custom_mask_regions") or []
                has_ext_mask = pk.get("external_mask") is not None
                with ExitStack() as stack:
                    target_l1 = l1
                    if getattr(l1, "height", None) is not None and getattr(l1, "width", None) is not None:
                        total = blocks_for_level1(l1)
                        shape = (int(l1.height), int(l1.width))
                        if has_ext_mask:
                            pk["external_mask"] = fit_external_mask_to_level1(
                                pk["external_mask"], l1, cfg.get("l1_kwargs") or {}
                            )
                    else:
                        try:
                            opened = stack.enter_context(l1)
                        except Exception as exc:
                            if regions or has_ext_mask:
                                raise
                            print(f"[polymer_job] block estimate skipped ({exc})", flush=True)
                            total = None
                            shape = None
                        else:
                            target_l1 = opened
                            total = blocks_for_level1(opened)
                            oh = getattr(opened, "height", None)
                            ow = getattr(opened, "width", None)
                            shape = (int(oh), int(ow)) if (regions and oh is not None and ow is not None) else None
                            if has_ext_mask:
                                pk["external_mask"] = fit_external_mask_to_level1(
                                    pk["external_mask"], opened, cfg.get("l1_kwargs") or {}
                                )
                    print(f"[polymer_job] BLOCKS_TOTAL {total if total else 'unknown'}", flush=True)

                    if regions:
                        import numpy as np

                        if shape is None:
                            raise RuntimeError("Could not determine Level-1 dimensions for custom mask regions.")
                        reg_mask = build_regions_mask(
                            shape,
                            regions,
                            mode=str(cfg.get("custom_mask_mode") or "exclude"),
                            offset=(
                                _opt_int((cfg.get("l1_kwargs") or {}).get("sline"), 0),
                                _opt_int((cfg.get("l1_kwargs") or {}).get("scol"), 0),
                            ),
                        )
                        if "external_mask" in pk and pk["external_mask"] is not None:
                            pk["external_mask"] = np.logical_or(
                                pk["external_mask"] != 0, reg_mask != 0
                            ).astype(np.uint8)
                        else:
                            pk["external_mask"] = reg_mask
                    l2 = build_level2(cfg)
                    _pop_non_solver_kwargs(pk)
                    result = run_atm_corr(target_l1, l2, **pk)
                    out = str(getattr(result, "filename", None) or cfg.get("output_dir"))
    except Exception as exc:
        tb = traceback.format_exc()
        traceback.print_exc()  # full detail stays in the job log
        friendly = _friendly_error(exc, tb)
        print(f"[polymer_job] ERROR: {friendly}", flush=True)
        _write_result(args.result, args.run_id, 1, None, friendly)
        return 1

    olci_pp = _maybe_postprocess_olci(cfg, out)
    envi_out = _maybe_export_envi(cfg, out)
    print(f"[polymer_job] COMPLETED -> {out}", flush=True)
    _write_result(args.result, args.run_id, 0, out, "", envi=envi_out, postprocess_olci=olci_pp)
    return 0


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _on_sigterm)
    i18n.set_lang(i18n.load_saved_lang())
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--run-id", default="", dest="run_id")
    ap.add_argument("--result", default="")
    _a = ap.parse_args()
    try:
        sys.exit(run(_a))
    except SystemExit:
        raise
    except Exception as exc:
        tb = traceback.format_exc()
        traceback.print_exc()
        _write_result(_a.result, _a.run_id, 1, None, _friendly_error(exc, tb))
        sys.exit(1)
