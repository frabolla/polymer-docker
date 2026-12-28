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
                     | "PACE_OCI" | "HYPSO",
    "api":     "auto" | "v4" | "v5",
    "output_dir": "/data/output",
    "output_name": "",           # optional: explicit file name
    "fmt":     "netcdf4" | "hdf4",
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
    "v5_kwargs":     {"dem": "", "split_bands": true, "outputs": "tags",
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
import shutil
import sys
import traceback
from pathlib import Path

import credentials as cred
import i18n
import setup_status as _status

DATA_ROOT = Path(os.environ.get("DIR_DATA", "/data"))
GSW_DIR = DATA_ROOT / "auxdata" / "gsw"

# Readers whose constructor accepts `landmask=` (Level1_NASA / the generic
# Level1 dispatcher do not).
_LANDMASK_SENSORS = {"olci", "msi", "meris", "prisma", "hico", "landsat8"}
_ALTITUDE_SENSORS = {"olci", "msi", "meris", "modis", "viirs", "seawifs", "landsat8", "auto", ""}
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
_V5_ONLY_SENSORS = {"pace_oci", "hypso"}
_V5_SUPPORTED_SENSORS = {"olci", "pace_oci", "hypso"}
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
    sensor = effective_v4_sensor(cfg) if api == "v4" else resolve_sensor(cfg)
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
    sensor = effective_v4_sensor(cfg) if api == "v4" else resolve_sensor(cfg)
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
    elif sensor in ("prisma", "hico", "pace_oci", "hypso"):
        scene_mb = 1100.0
    elif sensor in ("olci", "meris", "landsat8"):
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
            if req_mp < 0 or req_mp > max(1, per_job):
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

    from polymer.level2 import (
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
    return sensor


def _autodetect_v4_sensor(input_path: str | Path) -> str | None:
    """Mirror polymer.level1.Level1.autodetect() (+ MERIS SAFE / MSI GRANULE) in pure Python."""
    raw = str(input_path or "")
    b = Path(raw).name
    if (b.startswith("MER_RR") or b.startswith("MER_FR") or b.startswith("MER_")) and b.endswith((".N1", ".SEN3")):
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
    }.get(detected)


def effective_v4_sensor(cfg: dict) -> str:
    """Resolve sensor for v4 dispatch, falling back to Level1 filename autodetection."""
    sensor = resolve_sensor(cfg)
    if sensor in ("", "auto"):
        return _autodetect_v4_sensor(cfg.get("input", "")) or "auto"
    return sensor


def resolve_api(cfg: dict) -> str:
    """Determine Polymer API ('v4' or 'v5') from explicit choice and sensor."""
    api = (cfg.get("api") or "auto").lower()
    sensor = resolve_sensor(cfg)
    if api in ("v4", "v5"):
        return api
    if sensor in _V5_ONLY_SENSORS:
        return "v5"
    return "v4"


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
        from polymer.gsw import GSW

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
                bidx = int(var_name) if (var_name and var_name.isdigit()) else 1
                arr = src.read(bidx)
        except ImportError:
            from osgeo import gdal

            ds = gdal.Open(str(resolved))
            if ds is None:
                raise _explained(RuntimeError(i18n.t("err.mask.open", name=resolved.name)))
            arr = ds.ReadAsArray()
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

        ds = xr.open_dataset(str(resolved))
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
):
    """
    Build a 2D uint8 mask from user-defined rectangular regions.

    Each region is `{"sline": int, "eline": int, "scol": int, "ecol": int}`.
    - mode="exclude": pixels INSIDE any region are masked (1); outside are 0.
    - mode="include": pixels INSIDE any region are kept (0); outside are masked (1).
    """
    import numpy as np

    h, w = int(shape[0]), int(shape[1])
    hit = np.zeros((h, w), dtype=bool)
    for reg in regions or []:
        r0 = max(0, _opt_int(reg.get("sline"), 0))
        r1 = _opt_int(reg.get("eline"), h)
        r1 = h if r1 < 0 else min(h, r1)
        c0 = max(0, _opt_int(reg.get("scol"), 0))
        c1 = _opt_int(reg.get("ecol"), w)
        c1 = w if c1 < 0 else min(w, c1)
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
    from polymer.level1 import Level1

    src = cfg["input"]
    suffix = Path(src).suffix.lower()
    sensor = effective_v4_sensor(cfg)
    l1_kwargs = dict(cfg.get("l1_kwargs") or {})

    if suffix == ".csv":
        ascii_sensor = _ASCII_SENSORS.get(sensor)
        if not ascii_sensor:
            raise _explained(ValueError(i18n.t("err.pf.csv_sensor")))
        from polymer.level1_ascii import Level1_ASCII
        from polymer.params import dir_static

        ascii_kw: dict = {"sensor": ascii_sensor}
        if ascii_sensor == "MERIS":
            # level1_ascii defaults to dir_static / '/meris/smile/v2/' (absolute path bug)
            ascii_kw["dir_smile"] = str(dir_static / "meris" / "smile" / "v2")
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
            if lm is not _KEEP:
                l1_kwargs["landmask"] = lm
        from polymer.level1_netcdf import Level1_NETCDF
        return Level1_NETCDF(src, **l1_kwargs)

    if sensor in _LANDMASK_SENSORS:
        lm = _resolve_landmask(cfg)
        if lm is not _KEEP:
            l1_kwargs["landmask"] = lm

    if sensor in ("", "auto"):
        return Level1(src, **l1_kwargs)

    if sensor == "olci":
        from polymer.level1_olci import Level1_OLCI
        return Level1_OLCI(src, **l1_kwargs)
    if sensor == "msi":
        from polymer.level1_msi import Level1_MSI
        res = str(cfg.get("resolution") or "60")
        return Level1_MSI(src, resolution=res, **l1_kwargs)
    if sensor == "meris":
        from polymer.level1_meris import Level1_MERIS
        return Level1_MERIS(src, **l1_kwargs)
    if sensor in ("modis", "viirs", "seawifs"):
        from polymer.level1_nasa import Level1_MODIS, Level1_SeaWiFS, Level1_VIIRS
        cls = {"modis": Level1_MODIS, "viirs": Level1_VIIRS, "seawifs": Level1_SeaWiFS}[sensor]
        return cls(src, **l1_kwargs)
    if sensor == "prisma":
        from polymer.level1_prisma import Level1_PRISMA
        return Level1_PRISMA(src, **l1_kwargs)
    if sensor == "landsat8":
        from polymer.level1_landsat8 import Level1_OLI
        return Level1_OLI(src, **l1_kwargs)
    if sensor == "hico":
        from polymer.level1_hico import Level1_HICO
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
        from polymer.ancillary_era5 import Ancillary_ERA5
        return Ancillary_ERA5()
    if kind == "ecmwft":
        return "ECMWFT"
    if kind == "nasa":
        from polymer.ancillary import Ancillary_NASA
        return Ancillary_NASA()
    raise ValueError(f"Unknown ancillary source: {kind!r}")


def build_v5_ancillary(kind: str):
    """Build an eoread-compatible ancillary reader for Polymer v5."""
    kind = (kind or "auto").lower()
    if kind == "auto":
        kind = _auto_ancillary_kind() or "none"
    if kind == "none":
        return None
    if kind == "nasa":
        from eoread.ancillary_nasa import Ancillary_NASA
        return Ancillary_NASA()
    if kind == "era5":
        try:
            from eoread.ancillary_era5 import Ancillary_ERA5
            return Ancillary_ERA5()
        except ImportError as exc:
            raise _explained(ValueError(i18n.t("err.pf.v5_era5"))) from exc
    raise ValueError(f"Unknown ancillary source: {kind!r}")


def safe_output_name(name: str) -> str:
    """
    Reduce a user-typed output name to a bare file name inside the output folder.

    Directory parts (including Windows-style ones) and ASCII control characters
    are dropped, so the name can never point outside the output folder.
    "" means "automatic name".
    """
    cleaned = "".join(ch for ch in (name or "") if ord(ch) >= 32 and ord(ch) != 127)
    base = cleaned.replace("\\", "/").strip().rsplit("/", 1)[-1].strip()
    return "" if base in ("", ".", "..") else base


def build_level2(cfg: dict):
    from polymer.level2 import Level2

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

    if name:
        filename = str(Path(out_dir) / name)
        return Level2(filename=filename, **l2_kwargs)
    ext = ".polymer.nc" if fmt == "netcdf4" else ".polymer.hdf"
    return Level2(outdir=out_dir, ext=ext, **l2_kwargs)


def build_v5_roi(l1_kwargs: dict) -> dict | None:
    """Convert crop bounds (sline/eline/scol/ecol) into Polymer v5 roi dict."""
    sline = l1_kwargs.get("sline")
    eline = l1_kwargs.get("eline")
    scol = l1_kwargs.get("scol")
    ecol = l1_kwargs.get("ecol")
    roi: dict = {}
    if (sline is not None and int(sline) > 0) or (eline is not None and int(eline) >= 0):
        y0 = int(sline) if sline is not None else 0
        y1 = int(eline) if (eline is not None and int(eline) >= 0) else None
        roi["y"] = slice(y0, y1)
    if (scol is not None and int(scol) > 0) or (ecol is not None and int(ecol) >= 0):
        x0 = int(scol) if scol is not None else 0
        x1 = int(ecol) if (ecol is not None and int(ecol) >= 0) else None
        roi["x"] = slice(x0, x1)
    return roi or None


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
) -> None:
    if not path:
        return
    try:
        p = Path(path)
        tmp = p.with_suffix(p.suffix + ".tmp")
        payload = {"run_id": run_id, "rc": rc, "output": output, "error": error}
        if envi:
            payload["envi"] = envi
        tmp.write_text(json.dumps(payload, ensure_ascii=False))
        tmp.replace(p)  # atomic
    except Exception:
        pass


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
    return (Path(os.environ.get("HOME", "/data/config")) / ".cdsapirc").exists()


def _has_meteo_credentials() -> bool:
    return _has_nasa_credentials() or _has_cds_credentials()


def _v5_era5_supported() -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec("eoread.ancillary_era5") is not None
    except ModuleNotFoundError:
        return False


def _preflight(cfg: dict) -> str | None:
    """Cheap input checks before doing any real work. Returns an error string or None."""
    raw_input = str(cfg.get("input") or "").strip()
    if not raw_input:
        return i18n.t("err.pf.no_input")
    src = Path(raw_input)
    if not src.exists():
        return i18n.t("err.pf.input_missing", name=src.name)

    sensor = resolve_sensor(cfg)
    api = resolve_api(cfg)

    if api == "v4" and sensor in _V5_ONLY_SENSORS:
        return i18n.t("err.pf.needs_v5", sensor=sensor)
    if api == "v5" and sensor not in ("", "auto") and sensor not in _V5_SUPPORTED_SENSORS:
        return i18n.t("err.pf.v5_only", sensor=sensor)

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
    eff_sensor = effective_v4_sensor(cfg)
    if src.suffix.lower() == ".csv":
        if api == "v5":
            return i18n.t("err.pf.csv_v5")
        if eff_sensor not in _ASCII_SENSORS:
            return i18n.t("err.pf.csv_sensor")

    if kind == "ecmwft":
        if api == "v5":
            return i18n.t("err.pf.ecmwft_v5")
        if eff_sensor not in ("", "auto", "msi"):
            return i18n.t("err.pf.ecmwft_sensor", sensor=eff_sensor)
    if kind == "nasa" and not _has_nasa_credentials():
        return i18n.t("err.pf.nasa_missing")
    if kind == "era5" and not _has_cds_credentials():
        return i18n.t("err.pf.era5_missing")
    if api == "v5" and kind == "era5" and not _v5_era5_supported():
        return i18n.t("err.pf.v5_era5")

    if api == "v5" and (kind == "none" or (kind == "auto" and _auto_ancillary_kind() is None)):
        # run_polymer_dataset needs total_column_ozone, horizontal_wind and
        # sea_level_pressure, which only an ancillary provider adds: v5 has no
        # built-in climatology fallback.
        return i18n.t("err.pf.v5_needs_meteo")

    if sensor == "prisma":
        if kind == "none":
            return i18n.t("err.pf.prisma_no_climatology")
        if src.name.startswith("PRS_L1_STD_OFFL_"):
            companion = src.with_name(
                src.name.replace("PRS_L1_STD_OFFL_", "PRS_L2C_STD_", 1)
            )
            if not companion.exists():
                return i18n.t("err.pf.prisma_companion_v4", expected=companion.name)
        if not _has_meteo_credentials():
            return i18n.t("err.pf.prisma_meteo")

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
    if api == "v4" and _is_crop_active(l1_kw) and (
        src.suffix.lower() == ".csv" or _is_snap_netcdf_v4(src, eff_sensor, api)
    ):
        return i18n.t("err.pf.crop_unsupported")

    ext_mask = (cfg.get("external_mask_path") or "").strip()
    regions = cfg.get("custom_mask_regions") or []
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
    sensor = effective_v4_sensor(cfg) if api == "v4" else resolve_sensor(cfg)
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

    if api == "v5" and cfg.get("cloudmask_enabled") is False:
        warnings.append(i18n.t("err.warn.v5_cloudmask"))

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


def _v5_level1_input(cfg: dict, chunks=None):
    """Level-1 input for run_polymer: a Path, or an already opened xr.Dataset.

    eoread.autodetect.Level1 (used by run_polymer for Path inputs) cannot
    detect PACE OCI or HYPSO products: core/geo/patterns.csv has no HYPSO
    entry, and its PACE-OCI entry has no reader and never matches real
    "PACE_OCI.<time>.L1B.V3.nc" names. Open those with their eoread reader
    and hand the dataset to run_polymer instead.
    """
    path = Path(cfg["input"])
    sensor = resolve_sensor(cfg)
    kw = {"chunks": chunks} if chunks else {}
    if sensor == "pace_oci":
        from eoread.pace import Level1B_PACE_OCI
        return _pace_v5_compat(Level1B_PACE_OCI(path, **kw))
    if sensor == "hypso":
        from eoread.hypso import Level1_HYPSO
        return Level1_HYPSO(path, **kw)
    return path


def _pace_v5_compat(ds):
    """Adapt the pinned eoread PACE OCI dataset to what polymer.main_v5 expects.

    - band coordinates are strings ("400", ...) sorted as text, while the
      PACE band filters in polymer.params compare them to numbers and
      require increasing wavelengths: make them integers, sorted;
    - the terrain height is named "height", while run_polymer_dataset
      asserts an "altitude" variable when no DEM is configured;
    - the watermask (0 land, 1 water) is cast to float32 with the other
      geolocation variables, while eoread.pace.FlagsReader_PACE computes the
      LAND flag as `~water`, which fails on floats: make it boolean.
    """
    if ds["bands"].dtype.kind in "USO":
        ds = ds.assign_coords(bands=ds["bands"].astype(int))
    ds = ds.sortby("bands")
    if "altitude" not in ds and "height" in ds:
        ds = ds.rename_vars(height="altitude")
    if "water" in ds and ds["water"].dtype.kind == "f":
        attrs = dict(ds["water"].attrs)
        ds["water"] = ds["water"] > 0  # NaN (no data) -> not water -> LAND
        ds["water"].attrs.update(attrs)
    return ds


def _run_v5(cfg: dict, pk: dict) -> Path:
    from polymer.main_v5 import run_polymer

    out_dir = Path(cfg.get("output_dir") or "/data/output")
    out_dir.mkdir(parents=True, exist_ok=True)
    name = safe_output_name(cfg.get("output_name") or "")
    file_out = (out_dir / name) if name else None

    v5 = dict(cfg.get("v5_kwargs") or {})
    mp = int(pk.pop("multiprocessing", 0) or 0)
    pk.pop("external_mask", None)
    _pop_non_solver_kwargs(pk)
    roi = build_v5_roi(dict(cfg.get("l1_kwargs") or {}))

    call_kw: dict = {
        "dir_out": None if file_out else out_dir,
        "file_out": file_out,
        "roi": roi,
        "multiprocessing": mp,
        "split_bands": bool(v5.get("split_bands", True)),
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

    dem = (v5.get("dem") or "").strip()
    if dem:
        pk["dem"] = dem

    if _land_mode(cfg) == "gsw":
        pk["gsw_agg"] = int(cfg.get("gsw_agg", 1))

    anc_kind = (cfg.get("ancillary") or "auto").lower()
    if anc_kind in ("auto", "none", "nasa", "era5"):
        pk["ancillary"] = build_v5_ancillary(anc_kind)
    else:
        raise ValueError(f"Unknown ancillary source: {anc_kind!r}")

    if resolve_sensor(cfg) in ("pace_oci", "hypso"):
        # polymer.main_v5.init() calls hasattr(params, "bands_l1"), but
        # Params.__getattr__ raises KeyError (not AttributeError) for keys that
        # the sensor defaults do not set, as for OCI and HYPSO.
        pk.setdefault("bands_l1", None)

    level1 = _v5_level1_input(cfg, call_kw.get("chunks"))
    return run_polymer(level1, **call_kw, **pk)


def _process_group_pss_kb(pgid: int) -> int | None:
    """Best-effort total Proportional Set Size (kB) for all processes in `pgid` on Linux."""
    proc = Path("/proc")
    if not proc.is_dir():
        return None
    total_kb = 0
    seen = 0
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        try:
            if os.getpgid(pid) != pgid:
                continue
            smaps = (entry / "smaps_rollup").read_text()
        except Exception:
            continue
        for ln in smaps.splitlines():
            if ln.startswith("Pss:"):
                parts = ln.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    total_kb += int(parts[1])
                    seen += 1
                break
    return total_kb if seen else None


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

    def _watch():
        while not stop_ev.wait(1.0):
            pss_kb = _process_group_pss_kb(pgid)
            if pss_kb is not None and pss_kb > limit_kb:
                used_gb = pss_kb / (1024 * 1024)
                msg = i18n.t("err.job.ram_limit", used=f"{used_gb:.2f}", limit=f"{limit_gb:.1f}")
                print(f"[polymer_job] ERROR: {msg}", flush=True)
                _write_result(result_path, run_id, 1, None, msg)
                try:
                    os.killpg(pgid, signal.SIGTERM)
                except Exception:
                    os._exit(1)
                if not stop_ev.wait(2.0):
                    try:
                        os.killpg(pgid, signal.SIGKILL)
                    except Exception:
                        os._exit(1)
                return

    t = threading.Thread(target=_watch, daemon=True)
    t.start()
    return stop_ev


def run(args) -> int:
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
    threads = "1" if mp != 0 else str(max_cores)
    os.environ.setdefault("OMP_NUM_THREADS", threads)
    os.environ.setdefault("OPENBLAS_NUM_THREADS", threads)
    os.environ.setdefault("MKL_NUM_THREADS", threads)
    ram_stop_ev = _start_ram_watchdog(cfg.get("max_ram_gb"), args.result, args.run_id)

    api = resolve_api(cfg)
    resolved = effective_v4_sensor(cfg) if api == "v4" else resolve_sensor(cfg)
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
                from polymer.main import run_atm_corr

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

    envi_out = _maybe_export_envi(cfg, out)
    if ram_stop_ev is not None:
        ram_stop_ev.set()
    print(f"[polymer_job] COMPLETED -> {out}", flush=True)
    _write_result(args.result, args.run_id, 0, out, "", envi=envi_out)
    return 0


if __name__ == "__main__":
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
