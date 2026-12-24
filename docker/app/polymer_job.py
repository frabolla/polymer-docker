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
            # Lossless float32 ENVI cube adds ~1.25x uncompressed output footprint.
            envi_factor = 1.8 if sensor in ("prisma", "hico") else (1.5 if sensor == "msi" and res_m == "10" else 1.1)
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
    if _land_mode(cfg) == "process" or bool(cfg.get("process_land")):
        scene_mb *= 1.15
    if cfg.get("cloudmask_enabled") is False:
        scene_mb *= 1.10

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
            raise ValueError("Parameter 'datasets' must be a non-empty JSON list of dataset names.")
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
        raise ValueError(f"Unknown v4_dataset_preset: {preset!r}")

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
        raise ValueError(f"Unknown preset: {preset!r}")
    for k, v in base.items():
        pk.setdefault(k, v)


def normalize_calib(pk: dict) -> None:
    """Ensure JSON-decoded `calib` dict uses positive integer band keys and positive float gains."""
    calib = pk.get("calib")
    if calib is None:
        return
    if not isinstance(calib, dict):
        raise ValueError("Parameter 'calib' must be a JSON object mapping wavelength (int) to gain (float).")
    if not calib:
        raise ValueError("Parameter 'calib' cannot be empty; use null to disable calibration.")
    normalized: dict[int, float] = {}
    for k, v in calib.items():
        if isinstance(k, bool):
            raise ValueError(f"Invalid band key in 'calib': {k!r}")
        if isinstance(k, int):
            band = k
        elif isinstance(k, float) and math.isfinite(k) and k.is_integer():
            band = int(k)
        elif isinstance(k, str) and re.fullmatch(r"[+-]?\d+(?:\.0+)?", k.strip()):
            band = int(k.strip().split(".", 1)[0])
        else:
            raise ValueError(f"Invalid band key in 'calib': {k!r} (expected positive integer wavelength in nm).")
        if band <= 0:
            raise ValueError(f"Invalid band key in 'calib': {k!r} (expected positive integer wavelength in nm).")
        if band in normalized:
            raise ValueError(f"Duplicate band key in 'calib': {band}")
        if isinstance(v, bool):
            raise ValueError(f"Invalid gain value for band {band} in 'calib': {v!r}")
        try:
            gain = float(v)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid gain value for band {band} in 'calib': {v!r}") from exc
        if not math.isfinite(gain) or gain <= 0:
            raise ValueError(f"Invalid gain value for band {band} in 'calib': {v!r} (expected positive finite number).")
        normalized[band] = gain
    pk["calib"] = normalized


def validate_weights(pk: dict) -> None:
    """Validate optional `weights_corr` / `weights_oc` sequences (never strings/expressions)."""
    for key in ("weights_corr", "weights_oc"):
        val = pk.get(key)
        if val is None:
            continue
        if not isinstance(val, (list, tuple)) or not val:
            raise ValueError(
                f"Parameter '{key}' must be a non-empty JSON list of non-negative numbers "
                "(string expressions are not allowed)."
            )
        cleaned: list[float] = []
        for item in val:
            if isinstance(item, bool):
                raise ValueError(f"Invalid weight value in '{key}': {item!r}")
            try:
                num = float(item)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid weight value in '{key}': {item!r}") from exc
            if not math.isfinite(num) or num < 0:
                raise ValueError(
                    f"Invalid weight value in '{key}': {item!r} (expected finite number >= 0)."
                )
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
            raise ValueError("External mask path must stay inside /data/input or /data/auxdata/masks.")
        if in_input.is_file():
            resolved = in_input
        elif in_masks.is_relative_to(masks_root) and in_masks.is_file():
            resolved = in_masks
        else:
            resolved = in_input
    else:
        resolved = p.resolve()
    if not (resolved.is_relative_to(input_root) or resolved.is_relative_to(masks_root)):
        raise ValueError("External mask path must be inside /data/input or /data/auxdata/masks.")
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
        raise ValueError(f"Band {bidx} not found in {name} (it has {count}).")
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
        raise FileNotFoundError(f"External mask file not found: {resolved.name}")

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
                raise RuntimeError(f"Could not open GeoTIFF mask: {resolved.name}")
            bidx = _mask_band(var_name, ds.RasterCount, resolved.name)
            arr = ds.GetRasterBand(bidx).ReadAsArray()
            ds = None  # close the file
    elif ext == ".hdf":
        from pyhdf.SD import SD

        sd = SD(str(resolved))
        try:
            datasets = sd.datasets()
            if not datasets:
                raise ValueError(f"No datasets found in HDF4 mask: {resolved.name}")
            if var_name:
                if var_name not in datasets:
                    raise KeyError(f"Dataset {var_name!r} not found in {resolved.name}")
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
                raise ValueError(f"No datasets found in HDF5 mask: {resolved.name}")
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
                        raise KeyError(f"Dataset {var_name!r} not found in {resolved.name}")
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
                raise ValueError(f"No variables found in NetCDF mask: {resolved.name}")
            if var_name:
                if var_name not in ds.variables:
                    raise KeyError(f"Variable {var_name!r} not found in {resolved.name}")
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
        raise ValueError(f"External mask must be 2D, got shape {arr.shape}")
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
        raise ValueError(
            f"Crop bounds rows {r0}:{r1}, cols {c0}:{c1} are outside full scene "
            f"{(int(total_h), int(total_w))} for external_mask."
        )

    raise ValueError(
        f"External mask shape {mask.shape} does not match Level-1 shape {(h, w)}"
        + (f" (or full scene {(int(total_h), int(total_w))})" if total_h and total_w else "")
        + "."
    )


def build_level1(cfg: dict):
    from polymer.v4.level1 import Level1

    src = cfg["input"]
    suffix = Path(src).suffix.lower()
    sensor = effective_v4_sensor(cfg)
    l1_kwargs = dict(cfg.get("l1_kwargs") or {})

    if suffix == ".csv":
        ascii_sensor = _ASCII_SENSORS.get(sensor)
        if not ascii_sensor:
            raise ValueError(
                f"ASCII CSV input requires sensor OLCI, MERIS, MODIS, VIIRS or SeaWiFS (got '{sensor or 'auto'}')."
            )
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
        return Ancillary_ERA5()
    if kind == "ecmwft":
        return "ECMWFT"
    if kind == "nasa":
        from polymer.v4.ancillary import Ancillary_NASA
        return Ancillary_NASA()
    raise ValueError(f"Unknown ancillary source: {kind!r}")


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
        def download(self, dt):
            target = self.directory / dt.strftime(self.pattern)
            if not target.exists():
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
    label = f"{sensor.upper()} product" if sensor not in ("", "auto") else "product"
    return (
        f"Polymer API v5 cannot crop this {label} in the same pixel coordinates as "
        "v4: its reader re-orients the image per file. Process the full scene, or "
        "choose API v4 (or Auto) for a crop."
    )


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
    """Optionally export a lossless native-grid ENVI cube (.envi + .hdr) next to `output_path`."""
    if not bool(cfg.get("export_envi", False)):
        return None
    out_p = Path(output_path)
    if not out_p.is_file():
        return None
    envi_p = out_p.with_suffix(".envi")
    try:
        import quicklook

        print(f"[polymer_job] Exporting lossless ENVI cube -> {envi_p}", flush=True)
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
        raise ValueError(f"Invalid 'rod_version': {val!r} (expected 4 or 5).")
    try:
        rv = int(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid 'rod_version': {val!r} (expected 4 or 5).") from exc
    if rv not in (4, 5):
        raise ValueError(f"Invalid 'rod_version': {rv!r} (expected 4 or 5).")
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
        return (
            "This is a PRISMA Level-2 file. Select the Level-1 product "
            f"({_PRISMA_L1_PREFIX}...he5) as input: its L2C companion is found "
            "automatically in the same folder."
        )
    if prisma_l2c_companion(src, api) is not None:
        return None
    if src.name.startswith(_PRISMA_L1_PREFIX):
        expected = src.name.replace(_PRISMA_L1_PREFIX, _PRISMA_L2C_PREFIX, 1)
    else:
        expected = f"{_PRISMA_L2C_PREFIX}..."
    if api == "v4":
        return (
            "PRISMA needs both files: the L1 and its L2C companion "
            f"'{expected}' in the same folder (this one is missing). Polymer API "
            "v4 only finds it under this exact name."
        )
    return (
        "PRISMA needs both files: the L1 and its L2C companion "
        f"'{expected}' (or a single PRS_L2C_* file with the same acquisition "
        "time) in the same folder (this one is missing)."
    )


def _preflight(cfg: dict) -> str | None:
    """Cheap input checks before doing any real work. Returns an error string or None."""
    raw_input = str(cfg.get("input") or "").strip()
    if not raw_input:
        return "No input product specified."
    src = Path(raw_input)
    if not src.exists():
        return f"Input file not found: {src.name} (in data/input/)."

    sensor = resolve_sensor(cfg)
    eff_sensor = effective_v4_sensor(cfg)
    api = resolve_api(cfg)

    if api == "v4" and sensor in _V5_ONLY_SENSORS:
        return (
            f"Sensor '{sensor}' requires Polymer API v5. Switch API to 'auto' "
            "or 'v5' in the Processing tab."
        )
    if api == "v5" and sensor not in ("", "auto") and sensor not in _V5_SUPPORTED_SENSORS:
        return (
            f"Polymer API v5 does not support sensor '{sensor}'. "
            "Choose a supported sensor or switch API to 'v4'."
        )
    if eff_sensor == "hawkeye" and ".L1A" in src.name.upper() and ".L1C" not in src.name.upper():
        return (
            "SeaHawk HawkEye requires a Level-1C (.L1C) product converted beforehand "
            "with NASA OBPG l2gen (raw L1A files cannot be converted inside this container)."
        )

    if api == "v5" and has_crop(cfg.get("l1_kwargs")) and not v5_crop_supported(cfg):
        return _v5_crop_error(cfg)

    raw_out_name = str(cfg.get("output_name") or "")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_out_name):
        return "Invalid output file name: control characters are not allowed."
    name = safe_output_name(raw_out_name)
    if name:
        if api == "v5" and name.lower().endswith(".hdf"):
            return (
                "Polymer API v5 writes NetCDF (.nc) files only. Remove the '.hdf' "
                "extension from the output file name."
            )
        out = Path(cfg.get("output_dir") or "/data/output") / name
        if out.resolve() == src.resolve():
            return (
                "The output file name is the same as the input product: it would "
                "be overwritten. Choose a different output name."
            )

    kind = (cfg.get("ancillary") or "auto").lower()
    if src.suffix.lower() == ".csv":
        if api == "v5":
            return "ASCII CSV inputs are supported with Polymer API v4 only."
        if eff_sensor not in _ASCII_SENSORS:
            return (
                "ASCII CSV input requires choosing sensor OLCI, MERIS, MODIS, "
                "VIIRS, or SeaWiFS."
            )
        try:
            with src.open(encoding="utf-8-sig", errors="replace") as fh:
                columns = {c.strip().strip('"') for c in fh.readline().split(";")}
        except OSError:
            columns = set()
        if columns and "DETECTOR" not in columns:
            return (
                "The ASCII CSV file needs a DETECTOR column (';' separated; use 0 if unknown): "
                "Polymer's CSV reader requires it."
            )

    if kind == "ecmwft":
        if api == "v5":
            return (
                "Embedded ECMWF ('ECMWFT') is only supported for Sentinel-2 MSI "
                "with Polymer API v4."
            )
        if eff_sensor not in ("", "auto", "msi"):
            return (
                f"Embedded ECMWF ('ECMWFT') is only supported for Sentinel-2 MSI "
                f"(not '{eff_sensor}'). Choose NASA Earthdata, Copernicus ERA5, or 'none'."
            )
    if kind == "nasa" and not _has_nasa_credentials():
        return (
            "NASA Earthdata was chosen as the meteorological source, but no "
            "Earthdata account is saved. Add it in the Setup tab, or choose ERA5."
        )
    if kind == "era5" and not _has_cds_credentials():
        return (
            "Copernicus ERA5 was chosen as the meteorological source, but no CDS "
            "key is saved. Add it in the Setup tab, or choose NASA."
        )

    preset = str(cfg.get("preset") or "none").strip() or "none"
    if preset not in ("none", "v3_5", "minabs2_OLCI", "minabs2_MSI"):
        return f"Unknown preset: {preset!r}"
    if str(cfg.get("fmt") or "netcdf4") not in ("netcdf4", "hdf4"):
        return f"Unknown output format: {cfg.get('fmt')!r}"
    if _land_mode(cfg) not in ("mask", "process", "gsw"):
        return f"Unknown land handling: {cfg.get('landmask')!r}"
    if eff_sensor == "msi" and str(cfg.get("resolution") or "60") not in ("10", "20", "60"):
        return f"Invalid Sentinel-2 resolution: {cfg.get('resolution')!r} (10, 20 or 60)."

    if sensor == "prisma":
        if kind == "none":
            return (
                "PRISMA cannot use built-in climatologies ('none'). Choose NASA "
                "Earthdata or Copernicus ERA5 as the meteorological source."
            )
        l2c_err = _prisma_l2c_error(src, api)
        if l2c_err:
            return l2c_err
        if not _has_meteo_credentials():
            # Both Polymer v4 and v5 need it for PRISMA: no API fallback helps.
            return (
                "PRISMA needs meteorological data (ozone / wind / pressure) that "
                "Polymer downloads from NASA Earthdata or Copernicus ERA5, with "
                "both Polymer API v4 and v5. Add a NASA Earthdata account or a "
                "Copernicus CDS key in the Setup tab, then run again."
            )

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
            return (
                f"The '{eff_sensor}' reader does not support the GSW land mask. Pick "
                "'Mask land out (default)' or 'Correct land pixels too' for "
                "Land handling."
            )
        try:
            agg = int(cfg.get("gsw_agg") if cfg.get("gsw_agg") is not None else 1)
        except (TypeError, ValueError):
            return f"GSW aggregation factor must be a power of 2 (got {cfg.get('gsw_agg')!r})."
        if agg <= 0 or (agg & (agg - 1)) != 0:
            return f"GSW aggregation factor must be a power of 2 (got {agg})."
        try:
            thr = float(cfg.get("gsw_threshold") if cfg.get("gsw_threshold") is not None else 50.0)
        except (TypeError, ValueError):
            return f"GSW water threshold must be between 0 and 100 (got {cfg.get('gsw_threshold')!r})."
        if not math.isfinite(thr) or not (0.0 <= thr <= 100.0):
            return f"GSW water threshold must be between 0 and 100 (got {thr})."

    l1_kw = dict(cfg.get("l1_kwargs") or {})
    for k in ("sline", "eline", "scol", "ecol"):
        val = l1_kw.get(k)
        if val not in (None, ""):
            if isinstance(val, bool):
                return f"Crop parameter '{k}' must be an integer (got {val!r})."
            try:
                int(val)
            except (TypeError, ValueError):
                return f"Crop parameter '{k}' must be an integer (got {val!r})."
    sline = _opt_int(l1_kw.get("sline"), 0)
    eline = _opt_int(l1_kw.get("eline"), -1)
    scol = _opt_int(l1_kw.get("scol"), 0)
    ecol = _opt_int(l1_kw.get("ecol"), -1)
    if sline < 0 or scol < 0:
        return f"Crop start indices sline/scol must be >= 0 (got sline={sline}, scol={scol})."
    if eline >= 0 and eline <= sline:
        return f"Crop end line 'eline' ({eline}) must be greater than 'sline' ({sline}), or negative."
    if ecol >= 0 and ecol <= scol:
        return f"Crop end column 'ecol' ({ecol}) must be greater than 'scol' ({scol}), or negative."
    res = str(cfg.get("resolution") or "60")
    factor = {"20": 3, "10": 6}.get(res)
    if api == "v4" and eff_sensor == "msi" and factor:
        # The full grid is a multiple of the factor, so for an open end only
        # the start (and a negative end) matters.
        for start, end, names in ((sline, eline, "sline/eline"), (scol, ecol, "scol/ecol")):
            size = (end if end >= 0 else end + 1) - start
            if size % factor:
                return (
                    f"Sentinel-2 at {res} m: the cropped size ({names}) must be a "
                    f"multiple of {factor} with Polymer API v4."
                )
    if api == "v4" and _is_crop_active(l1_kw) and (
        src.suffix.lower() == ".csv" or _is_snap_netcdf_v4(src, eff_sensor, api)
    ):
        return (
            "Crop bounds (sline/eline/scol/ecol) are not supported for ASCII CSV "
            "or SNAP NetCDF inputs in Polymer v4."
        )

    ext_mask = (cfg.get("external_mask_path") or "").strip()
    regions = cfg.get("custom_mask_regions") or []
    if api == "v5" and eff_sensor == "pace_oci":
        given = [
            k for k in ("bands_corr", "bands_oc", "bands_rw")
            if (cfg.get("polymer_kwargs") or {}).get(k) not in (None, "", [])
        ]
        if given and len(given) != 3:
            return (
                "For PACE OCI with Polymer v5, set the three band lists (bands_corr, "
                "bands_oc, bands_rw) together, or none of them."
            )
    if api == "v5" and (ext_mask or regions):
        return (
            "External mask files and rectangular mask regions are supported with "
            "Polymer API v4 only."
        )
    if ext_mask:
        try:
            mp = _resolve_external_mask_path(ext_mask)
        except ValueError as exc:
            return str(exc)
        if not mp.is_file():
            return f"External mask file not found: {mp.name}."

    pk_in = dict(cfg.get("polymer_kwargs") or {})
    alt_raw = pk_in.get("altitude")
    if alt_raw not in (None, ""):
        if isinstance(alt_raw, bool):
            return f"Invalid 'altitude' value: {alt_raw!r}"
        try:
            alt_f = float(alt_raw)
        except (TypeError, ValueError):
            return f"Invalid 'altitude' value: {alt_raw!r}"
        if not math.isfinite(alt_f):
            return f"Invalid 'altitude' value: {alt_raw!r}"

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
            return (
                "Pixel-level uncertainty estimation (uncertainties=1) in Polymer v4 is only "
                "supported for native Sentinel-3 OLCI (.SEN3) and Sentinel-2 MSI (.SAFE) "
                f"products (not '{src_label}')."
            )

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
                return (
                    f"Requested uncertainty datasets ({', '.join(unc_requested)}) require "
                    "uncertainties=1."
                )

        partial_raw = pk_in.get("partial")
        if partial_raw not in (None, ""):
            if isinstance(partial_raw, bool):
                return f"Invalid 'partial' value: {partial_raw!r}"
            try:
                partial_val = int(partial_raw)
            except (TypeError, ValueError):
                return f"Invalid 'partial' value: {partial_raw!r}"
            if partial_val >= 1:
                if explicit_ds is None:
                    return (
                        f"Partial processing (partial={partial_val}) skips atmospheric "
                        "optimization, so default Level-2 datasets (Rw, logchl, logfb) are "
                        "not produced. Specify an explicit 'datasets' list with only "
                        "pre-optimization variables (e.g. [\"latitude\", \"longitude\", "
                        "\"bitmask\", \"Rtoa\"])."
                    )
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
                    return (
                        f"Partial processing (partial={partial_val}) does not compute "
                        f"optimization datasets: {', '.join(bad_opt)}."
                    )

    if api == "v5":
        v5 = dict(cfg.get("v5_kwargs") or {})
        if v5.get("outputs") == "named":
            names = v5.get("outputs_names")
            if (
                not isinstance(names, list)
                or not names
                or any(not isinstance(n, str) or not n.strip() for n in names)
            ):
                return "Polymer API v5 output mode 'named' requires a non-empty list of variable names in 'outputs_names'."

    # Verify the destination filesystem has enough free space before starting.
    disk_est = estimate_job_disk_mb(cfg)
    out_dir = Path(cfg.get("output_dir") or "/data/output")
    out_free_mb = _dir_free_mb(out_dir)
    if out_free_mb < disk_est["required_output_mb"]:
        return (
            f"Insufficient free disk space in output folder ({out_dir}): "
            f"{out_free_mb:.0f} MB available, at least ~{disk_est['required_output_mb']:.0f} MB required "
            f"(~{disk_est['estimated_output_mb']:.0f} MB output + {disk_est['safety_margin_mb']:.0f} MB safety margin)."
        )
    if disk_est["cache_mb"] > 0:
        cache_dir = (DATA_ROOT / "ancillary") if (DATA_ROOT / "ancillary").exists() else DATA_ROOT
        data_free_mb = _dir_free_mb(cache_dir)
        if data_free_mb < disk_est["required_data_mb"]:
            return (
                f"Insufficient free disk space in data folder ({cache_dir}) for ancillary/GSW cache: "
                f"{data_free_mb:.0f} MB available, at least ~{disk_est['required_data_mb']:.0f} MB required."
            )
        if _status.same_filesystem(out_dir, cache_dir):
            shared_free_mb = min(out_free_mb, data_free_mb)
            combined_req_mb = (
                disk_est["estimated_output_mb"]
                + disk_est["cache_mb"]
                + disk_est["safety_margin_mb"]
            )
            if shared_free_mb < combined_req_mb:
                return (
                    f"Insufficient combined free disk space on shared volume ({out_dir}): "
                    f"{shared_free_mb:.0f} MB available, at least ~{combined_req_mb:.0f} MB required "
                    f"(~{disk_est['estimated_output_mb']:.0f} MB output + ~{disk_est['cache_mb']:.0f} MB cache + {disk_est['safety_margin_mb']:.0f} MB safety margin)."
                )

    if (
        api == "v4"
        and eff_sensor in _V4_NEEDS_METEO_SENSORS
        and (kind == "none" or (kind == "auto" and _auto_ancillary_kind() is None))
    ):
        # These v4 readers turn "no ancillary" into Ancillary_NASA() on their own.
        other = ", or 'ECMWFT' (embedded ECMWF)" if eff_sensor == "msi" else ""
        return (
            f"Sensor '{eff_sensor}' has no built-in climatologies: choose NASA "
            f"Earthdata or Copernicus ERA5 as the meteorological source{other}."
        )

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
        warnings.append(
            "Could not auto-detect sensor from filename; consider choosing the sensor explicitly."
        )
    if api == "v4" and src.suffix.lower() == ".csv":
        info.append("Input format: ASCII CSV (Level1_ASCII)")
        if sensor in ("modis", "viirs", "seawifs"):
            warnings.append(
                "CSV columns TOAR_xx are read as top-of-atmosphere reflectances, "
                "pi*L/(F0*cos(sun zenith)), already corrected for polarisation: "
                "radiances would give wrong or empty results."
            )
    elif _is_snap_netcdf_v4(src, sensor, api):
        info.append("Input format: SNAP NetCDF (Level1_NETCDF)")

    kind = (cfg.get("ancillary") or "auto").lower()
    if api == "v4" and sensor == "msi" and kind == "none":
        if not _has_nasa_credentials():
            warnings.append(
                "Level1_MSI treats ancillary 'none' as NASA Earthdata fallback, and no Earthdata account is saved. Choose 'ECMWFT' (embedded ECMWF) or 'ERA5'."
            )
        else:
            warnings.append(
                "Level1_MSI treats ancillary 'none' as NASA Earthdata fallback; choose 'ECMWFT' to use embedded Sentinel-2 ECMWF data."
            )

    pk_in = dict(cfg.get("polymer_kwargs") or {})
    alt_raw = pk_in.get("altitude")
    try:
        alt_val = float(alt_raw) if alt_raw not in (None, "") and not isinstance(alt_raw, bool) else 0.0
    except (TypeError, ValueError):
        alt_val = 0.0
    if alt_val != 0.0:
        if api == "v5":
            warnings.append("Polymer API v5 uses the DEM option rather than scalar 'altitude'.")
        elif sensor in ("prisma", "hico") or src.suffix.lower() == ".csv":
            warnings.append(f"The '{sensor}'/CSV reader ignores scalar 'altitude'.")

    if api == "v5":
        glint = str(pk_in.get("glint_precorrection", "")).strip().lower()
        if glint in ("false", "0", "no"):
            warnings.append("Polymer API v5 ignores 'glint_precorrection' (used by v4 only).")
        reject = pk_in.get("BITMASK_REJECT")
        if reject not in (None, "") and str(reject) != "1023":
            warnings.append("Polymer API v5 ignores 'BITMASK_REJECT' (used by v4 only).")

    try:
        if int(pk_in.get("partial") or 0) > 0:
            warnings.append(
                f"Partial processing mode ({pk_in.get('partial')}) is active: full atmospheric optimization will be skipped."
            )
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
            warnings.append("ASCII CSV reader ignores GSW/geographic land masks.")
        has_tiles = GSW_DIR.is_dir() and any(
            p for p in GSW_DIR.iterdir() if not p.name.startswith(".")
        )
        if has_tiles:
            info.append("GSW tiles cached locally.")
        else:
            warnings.append("GSW cache is empty: required tiles will be downloaded during run.")
        try:
            thr_val = float(cfg.get("gsw_threshold") if cfg.get("gsw_threshold") is not None else 50.0)
            if api == "v5" and thr_val != 50.0:
                warnings.append("Polymer API v5 ignores custom GSW water threshold (uses default).")
        except (TypeError, ValueError):
            pass

    if api == "v5" and (kind == "nasa" or (kind == "auto" and _auto_ancillary_kind() == "nasa")):
        ed = cred.read_earthdata(migrate=False)
        if ed.get("mode") == "token":
            warnings.append(
                "Polymer API v5 reads NASA Earthdata credentials from .netrc and ignores Bearer tokens. "
                "Switch NASA Earthdata to username/password in Setup, or use API v4."
            )

    if bool(cfg.get("postprocess_olci", False)):
        if sensor in ("olci", "auto", ""):
            if api == "v4" and str(cfg.get("fmt") or "netcdf4").lower() == "hdf4":
                warnings.append("OLCI post-processing (STREAK + CLOUD_EDGE) requires NetCDF4 output and will be skipped for HDF4.")
            else:
                if api == "v4":
                    ds_v4 = resolve_v4_datasets(cfg)
                    if ds_v4 is not None and ("logchl" not in ds_v4 or "bitmask" not in ds_v4):
                        warnings.append(
                            "OLCI post-processing requires both 'logchl' and 'bitmask' in v4 output datasets."
                        )
                info.append("OLCI post-processing enabled: adds STREAK and CLOUD_EDGE flags (includes logchl).")
        else:
            warnings.append(f"OLCI post-processing is enabled but ignored for sensor '{sensor}'.")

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
                    errors.append(f"External mask must be 2D, got shape {shape}.")
        except Exception:
            pass
        crop_active = _is_crop_active(cfg.get("l1_kwargs") or {})
        if crop_active:
            warnings.append(
                "Crop is active: if the external mask has full-scene dimensions, it will be cropped automatically."
            )

    for reg in cfg.get("custom_mask_regions") or []:
        if not isinstance(reg, dict):
            continue
        try:
            rs0 = _opt_int(reg.get("sline"), 0)
            re1 = _opt_int(reg.get("eline"), -1)
            cs0 = _opt_int(reg.get("scol"), 0)
            ce1 = _opt_int(reg.get("ecol"), -1)
            if (re1 >= 0 and re1 <= rs0) or (ce1 >= 0 and ce1 <= cs0):
                warnings.append(
                    "A custom mask region has empty bounds (eline <= sline or ecol <= scol) and will have no effect."
                )
                break
        except (TypeError, ValueError):
            warnings.append("A custom mask region has non-integer bounds.")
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


_ERROR_HINTS = [
    (
        ("authenticating to NASA EarthData", "urs.earthdata", "401 Unauthorized",
         "Username/Password Authentication Failed"),
        "The NASA Earthdata login failed or is missing. Open the Setup tab and "
        "enter (or correct) your Earthdata username and password, then run again.",
    ),
    (
        ("does not exist.Please create it for hosting ERA5", "ancillary/ERA5\" does not"),
        "The ERA5 data folder is missing inside the container. Rebuild the image "
        "(docker compose build) — newer images create it automatically at startup.",
    ),
    (
        ("licence", "not agreed to the required terms", "required licences",
         "Terms and conditions have not been accepted"),
        "Your Copernicus account has not accepted the ERA5 licence yet. Sign in at "
        "cds.climate.copernicus.eu, open the 'ERA5 hourly data on single levels' "
        "dataset, accept its terms at the bottom of the page, then run again.",
    ),
    (
        ("401 Client Error", "Authorization failed", "invalid_token",
         "Bad token", "403 Client Error"),
        "The Copernicus CDS key was not accepted. Re-copy it from your CDS "
        "profile page into the Setup tab, then run again.",
    ),
    (
        ("Maximum number queued requests", "The job has been rejected"),
        "Copernicus CDS rejected the ERA5 request because too many requests are "
        "already queued on your account or on the CDS server. Check or cancel "
        "pending requests at cds.climate.copernicus.eu/requests (or switch to "
        "NASA Earthdata) and retry.",
    ),
    (
        # downstream symptom when the meteo/ozone download failed
        ("polymer/ancillary.py", "polymer/ancillary_era5.py",
         "polymer/v4/ancillary.py", "polymer/v4/ancillary_era5.py",
         "eoread/ancillary/"),
        "The meteorological data (ozone / wind / pressure) could not be "
        "downloaded. Check your NASA Earthdata account or Copernicus CDS key "
        "in the Setup tab — it is missing, wrong, or the service is unreachable.",
    ),
    (
        ("Unable to detect sensor",),
        "Polymer could not tell which sensor this file is from. Pick the sensor "
        "explicitly in the Processing tab instead of leaving it on 'auto'.",
    ),
    (
        ("LUT.hdf", "No such file or directory: '/data/auxdata", "get_auxdata"),
        "The auxiliary data is missing or incomplete. Use 'Download / update "
        "auxiliary data' on the Setup tab, then run again.",
    ),
    (
        ("/data/ancillary", "METEO does not exist"),
        "The ancillary-data folder is missing inside the container. Rebuild the "
        "image (docker compose build) so the latest fix is applied.",
    ),
    (
        ("wget: not found", "wget: command not found"),
        "'wget' is missing from the image. Rebuild it (docker compose build) so "
        "the latest fix is applied.",
    ),
    (
        ("MemoryError", "Cannot allocate memory", "Killed"),
        "The container ran out of memory. Reduce parallel jobs or raise the "
        "memory limit in Docker Desktop -> Settings -> Resources, then run again.",
    ),
]


def _humanize_error(text: str) -> str:
    """Turn a raw traceback / message into one plain-language sentence for the user."""
    for needles, message in _ERROR_HINTS:
        if any(n in text for n in needles):
            return message
    last = text.strip().splitlines()[-1] if text.strip() else "unknown error"
    return f"Processing failed: {last}"


def v5_level1_reader(sensor: str) -> tuple[str, str] | None:
    """
    `(module, class)` of the explicit Polymer v5 Level-1 reader for `sensor`, or
    None when polymer.main.read_level1 can dispatch the product by its name.

    See _V5_EXPLICIT_READERS for why these sensors cannot go through read_level1.
    """
    return _V5_EXPLICIT_READERS.get((sensor or "").lower())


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
    cls = getattr(importlib.import_module(module_name), class_name)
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
            raise ValueError(_v5_crop_error(cfg))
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
                msg = (
                    f"Job stopped because physical RAM usage ({used_gb:.2f} GB) exceeded "
                    f"the configured limit ({limit_gb:.1f} GB). Lower 'multiprocessing' or raise "
                    f"Max RAM in Settings."
                )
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
    except Exception:
        tb = traceback.format_exc()
        traceback.print_exc()
        friendly = _humanize_error(tb)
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
    except Exception:
        tb = traceback.format_exc()
        traceback.print_exc()  # full detail stays in the job log
        friendly = _humanize_error(tb)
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--run-id", default="", dest="run_id")
    ap.add_argument("--result", default="")
    _a = ap.parse_args()
    try:
        sys.exit(run(_a))
    except SystemExit:
        raise
    except Exception:
        tb = traceback.format_exc()
        traceback.print_exc()
        _write_result(_a.result, _a.run_id, 1, None, _humanize_error(tb))
        sys.exit(1)
