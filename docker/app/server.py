"""
Lightweight FastAPI web server for Polymer atmospheric correction.

Replaces Streamlit to cut idle memory footprint (~35 MB vs ~150 MB), enable
true streaming file uploads/downloads, live multi-job parallel execution,
and background queue progression even when no browser tab is open.

Runs on port 8501 inside the container (localhost-only via docker-compose).
"""
from __future__ import annotations

import asyncio
import io
import json
import math
import os
import re
import signal
import stat as _stat
import threading
import time
import zipfile
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote as _url_quote, urlparse as _urlparse

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask
from starlette.requests import ClientDisconnect

import uuid as _uuid

import aux_job
import benchmark
import credentials as cred
import i18n
import job_runner
import params_schema
import quicklook
import setup_status as status
import updater
import uploads
from polymer_job import (
    detect_sensor_label,
    effective_v4_sensor,
    estimate_batch_disk_mb,
    estimate_batch_ram_mb,
    inspect_job_preflight,
    resolve_api,
    safe_output_name,
    validate_weights,
)
from sound import chime_wav_bytes

APP_DIR = Path(__file__).parent
STATIC_DIR = APP_DIR / "static"
LICENCE_FILE = APP_DIR / "LICENCE.TXT"
CONFIG_DIR = Path(os.environ.get("HOME", "/data/config"))
LICENCE_FLAG = CONFIG_DIR / ".polymer_licence_accepted"
SKIP_CREDS_FLAG = CONFIG_DIR / ".polymer_skip_creds"
OUTPUT_DIR = Path("/data/output")
INPUT_DIR = Path("/data/input")
MASKS_DIR = Path("/data/auxdata/masks")
_MASK_EXTS = {".nc", ".hdf", ".h5", ".tif", ".tiff", ".npy"}

_HOST_RE = re.compile(r"(localhost|127\.0\.0\.1|\[::1\])(?::(\d{1,5}))?")
_PROFILE_MAX_BYTES = 64 * 1024
_EXPORT_MARGIN_MB = 64
_SNAPSHOT_TTL_S = 1.2
_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _background_poll_interval() -> float:
    return 2.0


async def _poll_loop() -> None:
    """Advance queued jobs continuously even when no browser tab is open."""
    while True:
        try:
            await asyncio.to_thread(job_runner.poll)
        except Exception:
            pass
        await asyncio.sleep(_background_poll_interval())


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    global _shutting_down
    _shutting_down = False
    _shutdown_flag_path().unlink(missing_ok=True)
    _open_folder_req_path().unlink(missing_ok=True)
    _open_folder_ack_path().unlink(missing_ok=True)
    try:
        cred.read_earthdata(migrate=True)
    except Exception:
        pass
    cred.migrate_cds()
    uploads.remove_unfinished()
    i18n.set_lang(i18n.load_saved_lang())
    task = asyncio.create_task(_poll_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Polymer Web GUI", docs_url=None, redoc_url=None, lifespan=_lifespan)


def _origin_allowed(url_value: str, host_hdr: str) -> bool:
    """True if an Origin/Referer is this same app: local host name *and* same port."""
    raw = (url_value or "").strip()
    if not raw or raw.lower() == "null":
        return False
    try:
        parsed = _urlparse(raw)
    except Exception:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    return parsed.netloc.lower() == host_hdr


@app.middleware("http")
async def _localhost_guard(request: Request, call_next):
    """Block DNS-rebinding (Host check) and cross-site mutating requests (CSRF)."""
    host_hdr = (request.headers.get("host") or "").strip().lower()
    match = _HOST_RE.fullmatch(host_hdr)
    if not match or not 1 <= int(match.group(2) or 80) <= 65535:
        return JSONResponse({"detail": "Forbidden host"}, status_code=403)

    path = request.url.path
    if "\x00" in path or "%00" in (request.url.query or ""):
        return JSONResponse({"detail": "Invalid request"}, status_code=400)

    mutating = request.method.upper() in _MUTATING_METHODS
    sec_fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
    # Another web page (even one on another localhost port) must not drive the API.
    if (mutating or path.startswith("/api/")) and sec_fetch_site not in ("", "same-origin", "none"):
        return JSONResponse({"detail": "Forbidden cross-site request"}, status_code=403)
    if mutating:
        origin = request.headers.get("origin")
        if origin is not None:
            if not _origin_allowed(origin, host_hdr):
                return JSONResponse({"detail": "Forbidden origin"}, status_code=403)
        else:
            referer = request.headers.get("referer")
            if referer is not None and not _origin_allowed(referer, host_hdr):
                return JSONResponse({"detail": "Forbidden referer"}, status_code=403)

    response = await call_next(request)
    if mutating:  # the open tabs must see the effect of this request at once
        _invalidate_stream_snapshot()
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault(
        "Content-Security-Policy", "frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
    )
    return response


class _RevalidatedFiles(StaticFiles):
    """Static files the browser checks again on every load.

    Only app.js carries ?v=<mtime>: the modules it imports do not, and without
    this a browser could mix old modules with new ones after an update.
    """

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


if STATIC_DIR.is_dir():
    app.mount("/static", _RevalidatedFiles(directory=str(STATIC_DIR)), name="static")


# ---------------------------------------------------------------------- helpers
def parse_advanced(text: str) -> dict[str, Any]:
    """Turn 'key = value' lines into a dict (values decoded as JSON when possible)."""
    out: dict[str, Any] = {}
    for raw in (text or "").splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        k, _, v = raw.partition("=")
        k, v = k.strip(), v.strip()
        if not k:
            continue
        try:
            out[k] = json.loads(v)
        except Exception:
            out[k] = v
    return out


def _resolve_input_path(rel_name: str) -> Path:
    """Resolve an input product relative to INPUT_DIR, blocking path traversal."""
    cleaned = (rel_name or "").strip().lstrip("/")
    if not cleaned:
        raise ValueError(i18n.t("err.api.input_empty"))
    root = INPUT_DIR.resolve()
    target = (root / cleaned).resolve()
    if target == root or not target.is_relative_to(root):
        raise ValueError(i18n.t("err.api.input_path", path=repr(rel_name)))
    return target


def _safe_existing_output(filename: str, allow_extra: bool = False) -> Path:
    """Resolve an output file strictly inside OUTPUT_DIR."""
    base = Path(filename or "").name
    allowed = (".nc", ".hdf", ".envi", ".hdr", ".tif", ".tiff") if allow_extra else (".nc", ".hdf")
    if base != filename or base.startswith("_") or Path(base).suffix.lower() not in allowed:
        raise HTTPException(status_code=400, detail=i18n.t("err.api.output_name"))
    root = OUTPUT_DIR.resolve()
    target = (root / base).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(status_code=404, detail=i18n.t("err.api.output_missing"))
    return target


def _output_files() -> list[dict]:
    if not OUTPUT_DIR.exists():
        return []
    out: list[tuple[float, dict]] = []
    try:
        entries = list(OUTPUT_DIR.iterdir())
    except OSError:
        return []
    for p in entries:
        if p.suffix.lower() not in (".nc", ".hdf") or p.name.startswith("_"):
            continue
        try:
            st_ = p.stat()
        except OSError:
            continue
        if _stat.S_ISREG(st_.st_mode):
            envi_p = p.with_suffix(".envi")
            hdr_p = p.with_suffix(".hdr")
            envi_name = ""
            envi_hdr_name = ""
            envi_mb = None
            try:
                if envi_p.is_file() and hdr_p.is_file():
                    est = envi_p.stat()
                    hst = hdr_p.stat()
                    if (
                        _stat.S_ISREG(est.st_mode)
                        and _stat.S_ISREG(hst.st_mode)
                        and est.st_mtime >= st_.st_mtime
                        and quicklook.envi_is_current(hdr_p)
                    ):
                        envi_name = envi_p.name
                        envi_hdr_name = hdr_p.name
                        extra = sum(f.stat().st_size for f in quicklook.envi_extra_files(hdr_p))
                        envi_mb = round((est.st_size + hst.st_size + extra) / 1e6, 2)
            except OSError:
                pass
            out.append(
                (
                    st_.st_mtime,
                    {
                        "name": p.name,
                        "size_bytes": st_.st_size,
                        "size_mb": round(st_.st_size / 1e6, 2),
                        "mtime": datetime.fromtimestamp(st_.st_mtime).isoformat(timespec="seconds"),
                        "envi_file": envi_name,
                        "envi_hdr_file": envi_hdr_name,
                        "envi_size_mb": envi_mb,
                    },
                )
            )
    return [row for _, row in sorted(out, key=lambda x: x[0], reverse=True)]


def _safe_companion(path: Path) -> Path | None:
    """A sibling of an output (.tif, .envi, ...) that is a real file inside OUTPUT_DIR."""
    try:
        if path.is_symlink() or not path.is_file():
            return None
        resolved = path.resolve()
        return resolved if resolved.is_relative_to(OUTPUT_DIR.resolve()) else None
    except OSError:
        return None


def _list_masks() -> list[dict]:
    """List external mask files in MASKS_DIR (deletable) and INPUT_DIR (read-only)."""
    items: list[dict] = []
    for label, base_dir, deletable in (
        ("auxdata/masks", MASKS_DIR, True),
        ("input", INPUT_DIR, False),
    ):
        if not base_dir.is_dir():
            continue
        try:
            for p in sorted(base_dir.iterdir()):
                if p.is_file() and p.suffix.lower() in _MASK_EXTS and not p.name.startswith("."):
                    try:
                        sz = p.stat().st_size
                    except OSError:
                        sz = 0
                    items.append(
                        {
                            "name": p.name,
                            "path": f"/data/{label}/{p.name}",
                            "source": label,
                            "size_kb": round(sz / 1024, 1),
                            "deletable": deletable,
                        }
                    )
        except OSError:
            continue
    return items


def _mask_candidates() -> list[str]:
    """Candidate external mask file paths."""
    return [m["path"] for m in _list_masks()]


def _setup_snapshot() -> dict:
    ok_aux, aux_problems = status.verify_auxdata()
    cs = cred.status()
    modules_ok = status.cython_modules_ok()
    has_creds = bool(cs["earthdata"] or cs["cds"])
    skip_creds = SKIP_CREDS_FLAG.exists()
    spaces = status.disk_spaces()
    return {
        "licence_accepted": LICENCE_FLAG.exists(),
        "modules_ok": modules_ok,
        "auxdata_ok": ok_aux,
        "auxdata_problems": aux_problems,
        "auxdata_size_mb": round(status.auxdata_size_mb(), 1),
        "credentials": {
            "earthdata": cs["earthdata"],
            "earthdata_mode": cs.get("earthdata_mode", ""),
            "earthdata_login": cs["earthdata_login"],
            "cds": cs["cds"],
        },
        "skip_creds": skip_creds,
        "configured": bool(modules_ok and ok_aux and (has_creds or skip_creds)),
        "free_space_mb": spaces["output_free_mb"],
        "input_free_space_mb": spaces["input_free_mb"],
        "output_free_space_mb": spaces["output_free_mb"],
        "version": status.app_version(),
        "polymer_version": status.polymer_version(),
        "workdirs": status.load_workdirs(),
        "aux_job": aux_job.status(),
    }


def _build_job_cfg(item: dict[str, Any]) -> dict[str, Any]:
    """Normalize a single job request into the schema expected by polymer_job.py."""
    input_path = str(_resolve_input_path(str(item.get("input", ""))))

    raw_l1_obj = item.get("l1_kwargs") or {}
    if not isinstance(raw_l1_obj, dict):
        raise ValueError(i18n.t("err.api.bad_field", name="l1_kwargs"))
    raw_l1 = dict(raw_l1_obj)
    crop_defaults = {"sline": 0, "eline": -1, "scol": 0, "ecol": -1}
    l1_kwargs: dict[str, Any] = {}
    for k, dflt in crop_defaults.items():
        if k in raw_l1 and raw_l1[k] is not None and str(raw_l1[k]).strip() != "":
            if isinstance(raw_l1[k], bool):
                raise ValueError(i18n.t("err.api.integer", name=k, value=repr(raw_l1[k])))
            try:
                val = int(raw_l1[k])
            except (TypeError, ValueError) as exc:
                raise ValueError(i18n.t("err.api.integer", name=k, value=repr(raw_l1[k]))) from exc
            if val != dflt:
                l1_kwargs[k] = val

    rset = job_runner.get_resource_settings()
    raw_pk = item.get("polymer_kwargs") or {}
    if not isinstance(raw_pk, dict):
        raise ValueError(i18n.t("err.api.bad_field", name="polymer_kwargs"))
    # Strip empty/None optional JSON parameters so Polymer defaults apply cleanly.
    pk = {k: v for k, v in raw_pk.items() if v is not None and v != ""}
    pk.setdefault("multiprocessing", rset["default_multiprocessing"])

    adv_text = item.get("advanced_text") or ""
    if adv_text:
        pk.update(parse_advanced(str(adv_text)))

    ov_kwargs = item.get("override_kwargs") or {}
    if isinstance(ov_kwargs, dict):
        pk.update({k: v for k, v in ov_kwargs.items() if v != ""})

    validate_weights(pk)
    for key, value in pk.items():
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(i18n.t("err.api.number", name=key, value=repr(value)))

    if "multiprocessing" in pk:
        try:
            if isinstance(pk["multiprocessing"], bool):
                raise ValueError
            mp_val = int(pk["multiprocessing"])
        except (TypeError, ValueError, OverflowError):
            mp_val = rset["default_multiprocessing"]
        pk["multiprocessing"] = max(-1, min(mp_val, rset["max_cores"]))

    raw_v5 = item.get("v5_kwargs") or {}
    if not isinstance(raw_v5, dict):
        raise ValueError(i18n.t("err.api.bad_field", name="v5_kwargs"))
    v5_kwargs = {k: v for k, v in raw_v5.items() if v is not None and v != ""}

    raw_regions = item.get("custom_mask_regions") or []
    if not isinstance(raw_regions, list):
        raise ValueError(i18n.t("err.api.bad_field", name="custom_mask_regions"))

    raw_thr = item.get("gsw_threshold")
    try:
        gsw_thr = float(50.0 if raw_thr in (None, "") else raw_thr)
    except (TypeError, ValueError) as exc:
        raise ValueError(i18n.t("err.api.number", name="gsw_threshold", value=repr(raw_thr))) from exc
    if not math.isfinite(gsw_thr):
        raise ValueError(i18n.t("err.api.number", name="gsw_threshold", value=repr(raw_thr)))

    raw_agg = item.get("gsw_agg")
    if isinstance(raw_agg, bool):
        raise ValueError(i18n.t("err.api.integer", name="gsw_agg", value=repr(raw_agg)))
    try:
        gsw_agg = int(1 if raw_agg in (None, "") else raw_agg)
    except (TypeError, ValueError) as exc:
        raise ValueError(i18n.t("err.api.integer", name="gsw_agg", value=repr(raw_agg))) from exc

    sensor_val = str(item.get("sensor") or "auto")
    api_val = str(item.get("api") or "auto")
    raw_output_name = str(item.get("output_name") or "")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_output_name):
        raise ValueError(i18n.t("err.pf.outname_control"))
    clean_output_name = safe_output_name(raw_output_name)
    raw_fmt = str(item.get("fmt") or "netcdf4")
    anc_val = str(item.get("ancillary") or "none")
    ext_mask_val = str(item.get("external_mask_path") or "").strip()

    eff_api = resolve_api(
        {
            "input": input_path,
            "sensor": sensor_val,
            "api": api_val,
            "fmt": raw_fmt,
            "output_name": clean_output_name,
            "ancillary": anc_val,
            "external_mask_path": ext_mask_val,
            "custom_mask_regions": list(raw_regions),
            "polymer_kwargs": pk,
            "l1_kwargs": l1_kwargs,
        }
    )
    fmt_val = "netcdf4" if eff_api == "v5" else raw_fmt

    detected = effective_v4_sensor({"input": input_path, "sensor": sensor_val})

    return {
        "input": input_path,
        "sensor": sensor_val,
        "sensor_detected": detected,
        "api": api_val,
        "output_dir": str(OUTPUT_DIR),
        "output_name": clean_output_name,
        "fmt": fmt_val,
        "export_envi": bool(item.get("export_envi", False)),
        "postprocess_olci": bool(item.get("postprocess_olci", False)),
        "resolution": str(item.get("resolution") or "60"),
        "ancillary": anc_val,
        "landmask": str(item.get("landmask") or "mask"),
        "process_land": bool(item.get("process_land", False)),
        "cloudmask_enabled": bool(item.get("cloudmask_enabled", True)),
        "gsw_threshold": gsw_thr,
        "gsw_agg": gsw_agg,
        "external_mask_path": ext_mask_val,
        "external_mask_var": str(item.get("external_mask_var") or "").strip(),
        "invert_external_mask": bool(item.get("invert_external_mask", False)),
        "custom_mask_mode": str(item.get("custom_mask_mode") or "exclude"),
        "custom_mask_regions": list(raw_regions),
        "preset": str(item.get("preset") or "none"),
        "balance_cores": bool(item.get("balance_cores", True)),
        "max_cores": rset["max_cores"],
        "max_ram_gb": rset["max_ram_gb"],
        "l1_kwargs": l1_kwargs,
        "polymer_kwargs": pk,
        "v5_kwargs": v5_kwargs,
    }


def _autodetect_sensor(path: Path) -> str | None:
    return detect_sensor_label(path)


# --------------------------------------------------------------- request models
class LangReq(BaseModel):
    lang: str


class NasaCredReq(BaseModel):
    mode: str = Field(default="password", pattern="^(password|token)$")
    login: str = ""
    password: str = ""
    token: str = ""


class CdsCredReq(BaseModel):
    key: str = ""


class WorkdirsReq(BaseModel):
    input_dir: str = ""
    output_dir: str = ""


class CreateFolderReq(BaseModel):
    root: str = Field(pattern="^(input|output)$")
    sub: str = ""
    name: str = Field(min_length=1, max_length=120)


class OpenFolderReq(BaseModel):
    kind: str = Field(pattern="^(input|output|config)$")
    sub: str = ""


class EnqueueReq(BaseModel):
    mode: str = Field(default="serial", pattern="^(serial|parallel)$")
    max_workers: int = Field(default=1, ge=1, le=32)
    jobs: list[dict[str, Any]] = Field(min_length=1)


class WorkersReq(BaseModel):
    max_workers: int = Field(ge=1, le=32)


class ResourceSettingsReq(BaseModel):
    max_cores: int | None = None
    max_ram_gb: float | None = None
    default_multiprocessing: int | None = None


class UpdatePrefsReq(BaseModel):
    auto_check: bool


class CancelReq(BaseModel):
    run_id: str | None = None


class ShutdownReq(BaseModel):
    quit_docker_desktop: bool = False
    close_browser_tab: bool = False


class PreflightReq(BaseModel):
    jobs: list[dict[str, Any]] = Field(min_length=1)
    mode: str = Field(default="serial", pattern="^(serial|parallel)$")
    max_workers: int = Field(default=1, ge=1, le=32)
    balance_cores: bool = True


class ProfileReq(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    data: dict[str, Any]


class CleanupReq(BaseModel):
    targets: list[str] = Field(min_length=1)


_PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,79}\Z")


def _profiles_dir() -> Path:
    return CONFIG_DIR / "profiles"


def _safe_profile_path(name: str) -> Path:
    cleaned = (name or "").strip()
    if not _PROFILE_NAME_RE.match(cleaned) or ".." in cleaned or "/" in cleaned or "\\" in cleaned:
        raise HTTPException(status_code=400, detail=i18n.t("err.api.profile_name"))
    root = _profiles_dir().resolve()
    target = root / f"{cleaned}.json"
    if target.is_symlink() or not target.resolve().is_relative_to(root):
        raise HTTPException(status_code=400, detail=i18n.t("err.api.profile_name"))
    return target


def _list_profiles() -> list[dict]:
    pdir = _profiles_dir()
    if not pdir.is_dir():
        return []
    rows: list[tuple[float, dict]] = []
    for p in pdir.glob("*.json"):
        if p.name.startswith("."):
            continue
        try:
            st_ = p.stat()
            raw = json.loads(p.read_text(encoding="utf-8"))
            data = raw.get("data") if isinstance(raw, dict) else {}
            rows.append(
                (
                    st_.st_mtime,
                    {
                        "name": p.stem,
                        "updated_at": datetime.fromtimestamp(st_.st_mtime).isoformat(timespec="seconds"),
                        "sensor": (data or {}).get("sensor", "auto"),
                        "api": (data or {}).get("api", "auto"),
                        "landmask": (data or {}).get("landmask", "mask"),
                    },
                )
            )
        except Exception:
            continue
    return [row for _, row in sorted(rows, key=lambda x: x[0], reverse=True)]


SHUTDOWN_FLAG_NAME = ".polymer_shutdown_request"
OPEN_FOLDER_REQ_NAME = ".polymer_open_folder_request"
OPEN_FOLDER_ACK_NAME = ".polymer_open_folder_ack"
_open_folder_lock: asyncio.Lock | None = None


def _shutdown_flag_path() -> Path:
    return CONFIG_DIR / SHUTDOWN_FLAG_NAME


def _open_folder_req_path() -> Path:
    return CONFIG_DIR / OPEN_FOLDER_REQ_NAME


def _open_folder_ack_path() -> Path:
    return CONFIG_DIR / OPEN_FOLDER_ACK_NAME


def _open_folder_wait_seconds() -> float:
    return 2.2


def _open_folder_poll_interval() -> float:
    return 0.1


def _get_open_folder_lock() -> asyncio.Lock:
    global _open_folder_lock
    if _open_folder_lock is None:
        _open_folder_lock = asyncio.Lock()
    return _open_folder_lock


async def _delayed_self_shutdown(delay: float = 2.5) -> None:
    """Fallback: stop the container process if no host launcher runs `docker compose down`."""
    await asyncio.sleep(delay)
    os.kill(os.getpid(), signal.SIGTERM)


_shutting_down = False
_shutdown_task: asyncio.Task | None = None


def _schedule_self_shutdown() -> None:
    global _shutdown_task, _shutting_down
    _shutting_down = True  # ends the SSE streams so uvicorn can stop
    # Keep a reference: the event loop only holds tasks weakly.
    _shutdown_task = asyncio.create_task(_delayed_self_shutdown())


def _write_shutdown_flag(payload: dict) -> None:
    flag = _shutdown_flag_path()
    tmp = flag.with_name(flag.name + ".tmp")
    tmp.write_text(json.dumps(payload), encoding="utf-8")
    tmp.replace(flag)


# -------------------------------------------------------------------- endpoints
@app.get("/api/health")
@app.get("/_stcore/health")
def health():
    return {"status": "ok"}


def _index_html() -> str:
    """index.html with ?v=<mtime> on the JS/CSS so a browser never mixes an old app.js with a new backend."""
    html_path = STATIC_DIR / "index.html"
    stamp = 0
    for path in (STATIC_DIR / "app.js", STATIC_DIR / "style.css", *STATIC_DIR.glob("js/**/*.js")):
        try:
            stamp = max(stamp, int(path.stat().st_mtime))
        except OSError:
            pass
    return html_path.read_text(encoding="utf-8").replace("__ASSET_V__", str(stamp))


@app.get("/")
def index():
    if not (STATIC_DIR / "index.html").is_file():
        return Response("Polymer web frontend missing.", status_code=500)
    return Response(_index_html(), media_type="text/html", headers={"Cache-Control": "no-cache"})


@app.get("/beta")
@app.get("/beta/")
def legacy_beta():
    """The former /beta preview is now the default interface: keep old bookmarks working."""
    return RedirectResponse(url="/", status_code=308)


@app.get("/api/bootstrap")
def bootstrap():
    job_runner.poll()
    lang = i18n.load_saved_lang()
    i18n.set_lang(lang)
    return {
        "lang": lang,
        "languages": i18n.LANGUAGES,
        "strings": i18n.get_bundle(lang),
        "schema": params_schema.to_dict(),
        "setup": _setup_snapshot(),
        "jobs": job_runner.state(),
        "resource_settings": job_runner.get_resource_settings(),
        "benchmark": benchmark.get_cached(),
        "profiles": _list_profiles(),
        "update": updater.get_cached_status(status.app_version()),
    }


@app.get("/api/licence")
def get_licence():
    text = LICENCE_FILE.read_text(encoding="utf-8", errors="replace") if LICENCE_FILE.is_file() else ""
    return {"accepted": LICENCE_FLAG.exists(), "text": text}


@app.post("/api/licence/accept")
def accept_licence():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    LICENCE_FLAG.write_text(datetime.now().isoformat())
    return {"ok": True}


@app.post("/api/setup/skip-creds")
def skip_creds():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    SKIP_CREDS_FLAG.write_text(datetime.now().isoformat())
    return {"ok": True, "setup": _setup_snapshot()}


@app.post("/api/lang")
def set_language(req: LangReq):
    if req.lang not in i18n.LANGUAGES:
        raise HTTPException(status_code=400, detail="Unsupported language")
    if not i18n.save_lang(req.lang):
        raise HTTPException(status_code=500, detail=i18n.t("err.api.lang_save"))
    i18n.set_lang(req.lang)
    return {"lang": req.lang, "strings": i18n.get_bundle(req.lang)}


@app.get("/api/settings/resources")
def get_resource_settings():
    return {"resource_settings": job_runner.get_resource_settings()}


@app.post("/api/settings/resources")
def update_resource_settings(req: ResourceSettingsReq):
    try:
        updated = job_runner.set_resource_settings(
            max_cores=req.max_cores,
            max_ram_gb=req.max_ram_gb,
            default_multiprocessing=req.default_multiprocessing,
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"resource_settings": updated, "jobs": job_runner.state()}


@app.get("/api/settings/benchmark")
def get_benchmark():
    return {"benchmark": benchmark.get_cached()}


@app.post("/api/settings/benchmark/run")
async def run_benchmark_endpoint():
    try:
        result = await asyncio.to_thread(benchmark.run_benchmark)
    except benchmark.BenchmarkBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=i18n.t("err.api.benchmark_failed", detail=str(exc)))
    return {"benchmark": result}


@app.post("/api/settings/benchmark/apply")
def apply_benchmark_recommendation():
    cached = benchmark.get_cached()
    if not cached or not isinstance(cached.get("recommendation"), dict):
        raise HTTPException(status_code=404, detail=i18n.t("err.api.no_benchmark"))
    rec = cached["recommendation"]
    hw = job_runner.system_resources()
    hw_cpus = max(1, int(hw.get("cpu_count") or 1))
    hw_ram_gb = hw.get("mem_total_gb")

    try:
        raw_cores = rec.get("max_cores")
        clamped_cores = (
            max(1, min(int(raw_cores), hw_cpus))
            if raw_cores is not None
            else None
        )

        raw_ram = rec.get("max_ram_gb")
        clamped_ram: float | None = None
        if raw_ram is not None:
            r = round(float(raw_ram), 1)
            if hw_ram_gb is not None:
                if float(hw_ram_gb) >= 1.0:
                    clamped_ram = max(1.0, min(r, float(hw_ram_gb)))
            else:
                clamped_ram = max(1.0, r)

        raw_mp = rec.get("default_multiprocessing")
        eff_cap = clamped_cores if clamped_cores is not None else hw_cpus
        clamped_mp: int | None = None
        if raw_mp is not None:
            mp_val = int(raw_mp)
            clamped_mp = 0 if mp_val < -1 else min(mp_val, eff_cap)

        updated = job_runner.set_resource_settings(
            max_cores=clamped_cores,
            max_ram_gb=clamped_ram,
            default_multiprocessing=clamped_mp,
        )
        bw = (rec.get("parallel_batch") or {}).get("max_workers")
        if bw is not None:
            job_runner.set_max_workers(int(bw))
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"resource_settings": updated, "jobs": job_runner.state(), "benchmark": cached}


@app.get("/api/status")
def get_status():
    return _setup_snapshot()


@app.get("/api/update")
async def get_update_status(force: bool = Query(default=False)):
    return await asyncio.to_thread(updater.check_for_updates, status.app_version(), force=force)


@app.post("/api/update/prefs")
def set_update_prefs(req: UpdatePrefsReq):
    updater.save_prefs(req.auto_check)
    return updater.get_cached_status(status.app_version())


# -- auxdata
@app.post("/api/auxdata/start")
def auxdata_start():
    started = aux_job.start()
    return {"started": started, "status": aux_job.status()}


@app.post("/api/auxdata/cancel")
def auxdata_cancel():
    aux_job.cancel()
    return {"status": aux_job.status()}


@app.post("/api/auxdata/clear")
def auxdata_clear():
    aux_job.clear()
    return {"status": aux_job.status()}


@app.get("/api/auxdata/status")
def auxdata_status():
    ok_aux, problems = status.verify_auxdata()
    return {
        **aux_job.status(),
        "auxdata_ok": ok_aux,
        "problems": problems,
        "size_mb": round(status.auxdata_size_mb(), 1),
    }


# -- credentials (passwords / API keys are NEVER returned in responses)
@app.post("/api/credentials/nasa")
def save_nasa(req: NasaCredReq):
    if req.mode == "token":
        tok = req.token.strip()
        if cred.invalid_credential_chars(tok):
            raise HTTPException(status_code=400, detail="config.cred_invalid_chars")
        if not tok:
            raise HTTPException(status_code=400, detail="config.nasa_need_token")
        cred.write_earthdata_token(tok)
        return {"ok": True, "setup": _setup_snapshot()}

    if cred.invalid_credential_chars(req.login, req.password):
        raise HTTPException(status_code=400, detail="config.cred_invalid_chars")
    if not req.login.strip() or not req.password:
        raise HTTPException(status_code=400, detail="config.nasa_need_both")
    cred.write_earthdata(req.login.strip(), req.password)
    return {"ok": True, "setup": _setup_snapshot()}


@app.delete("/api/credentials/nasa")
def remove_nasa():
    cred.clear_earthdata()
    return {"ok": True, "setup": _setup_snapshot()}


@app.post("/api/credentials/nasa/test")
async def test_nasa(req: NasaCredReq):
    if req.mode == "token":
        tok = req.token.strip()
        if cred.invalid_credential_chars(tok):
            raise HTTPException(status_code=400, detail="config.cred_invalid_chars")
        if not tok:
            saved = await asyncio.to_thread(cred.read_earthdata, migrate=False)
            if saved.get("mode") == "token":
                tok = saved.get("token", "")
        if not tok:
            raise HTTPException(status_code=400, detail="config.nasa_need_token")
        verdict, msg = await asyncio.to_thread(cred.test_earthdata, token=tok)
        return {"verdict": verdict, "message": msg}

    login = req.login.strip()
    pw = req.password
    if cred.invalid_credential_chars(req.login, pw):
        raise HTTPException(status_code=400, detail="config.cred_invalid_chars")
    if not pw:
        saved = await asyncio.to_thread(cred.read_earthdata, migrate=False)
        if saved.get("mode") == "password" and (not login or login == saved.get("login")):
            login = saved.get("login", "")
            pw = saved.get("password", "")
    if not login or not pw:
        raise HTTPException(status_code=400, detail="config.nasa_need_both")
    verdict, msg = await asyncio.to_thread(cred.test_earthdata, login, pw)
    return {"verdict": verdict, "message": msg}


@app.post("/api/credentials/cds")
def save_cds(req: CdsCredReq):
    key = req.key.strip()
    if cred.invalid_credential_chars(key):
        raise HTTPException(status_code=400, detail="config.cred_invalid_chars")
    if not key:
        raise HTTPException(status_code=400, detail="config.cds_need_key")
    cred.write_cds(key)
    return {"ok": True, "setup": _setup_snapshot()}


@app.delete("/api/credentials/cds")
def remove_cds():
    cred.clear_cds()
    return {"ok": True, "setup": _setup_snapshot()}


@app.post("/api/credentials/cds/test")
async def test_cds(req: CdsCredReq):
    if cred.invalid_credential_chars(req.key.strip()):
        raise HTTPException(status_code=400, detail="config.cred_invalid_chars")
    key = req.key.strip() or (await asyncio.to_thread(cred.read_cds)).get("key", "")
    if not key:
        raise HTTPException(status_code=400, detail="config.cds_need_key")
    verdict, msg = await asyncio.to_thread(cred.test_cds, key)
    return {"verdict": verdict, "message": msg}


# -- workdirs
@app.post("/api/workdirs")
def save_workdirs(req: WorkdirsReq):
    try:
        status.save_workdirs(req.input_dir, req.output_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"folders.invalid.{exc}")
    return {"ok": True, "workdirs": status.load_workdirs()}


@app.delete("/api/workdirs")
def reset_workdirs():
    status.clear_workdirs()
    return {"ok": True, "workdirs": status.load_workdirs()}


# -- folder browser inside mounted /data/input and /data/output
def _resolve_browse_dir(root_kind: str, sub: str) -> tuple[Path, Path, str]:
    base = (INPUT_DIR if root_kind == "input" else OUTPUT_DIR).resolve()
    base.mkdir(parents=True, exist_ok=True)
    rel = (sub or "").strip().strip("/")
    if "\x00" in rel or any(part.startswith((".", "_")) for part in Path(rel).parts):
        raise HTTPException(status_code=400, detail=i18n.t("err.api.folder_path"))
    target = (base / rel).resolve() if rel else base
    if target != base and not target.is_relative_to(base):
        raise HTTPException(status_code=400, detail=i18n.t("err.api.folder_path"))
    if not target.is_dir():
        raise HTTPException(status_code=404, detail=i18n.t("err.api.folder_missing"))
    rel_clean = "" if target == base else str(target.relative_to(base))
    return base, target, rel_clean


@app.get("/api/folders/browse")
def browse_folders(
    root: str = Query(default="input", pattern="^(input|output)$"),
    sub: str = Query(default=""),
):
    base, target, rel_clean = _resolve_browse_dir(root, sub)
    subdirs: list[str] = []
    try:
        for p in sorted(target.iterdir()):
            if p.is_dir() and not p.name.startswith((".", "_")) and p.resolve().is_relative_to(base):
                subdirs.append(p.name)
    except OSError:
        pass
    host_path = _format_host_folder_path(root, rel_clean)
    return {
        "root": root,
        "sub": rel_clean,
        "host_path": host_path,
        "container_path": str(target),
        "subdirs": subdirs,
    }


@app.post("/api/folders/create")
def create_folder(req: CreateFolderReq):
    _, target, _ = _resolve_browse_dir(req.root, req.sub)
    clean_name = Path(req.name.strip()).name
    if not clean_name or clean_name != req.name.strip() or clean_name in (".", "..") or clean_name.startswith((".", "_")) or any(
        ord(c) < 32 or ord(c) == 127 or c == "\\" for c in clean_name
    ):
        raise HTTPException(status_code=400, detail=i18n.t("err.api.folder_name"))
    new_dir = (target / clean_name).resolve()
    if not new_dir.is_relative_to(target):
        raise HTTPException(status_code=400, detail=i18n.t("err.api.folder_name"))
    try:
        new_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise HTTPException(status_code=400, detail=i18n.t("err.api.folder_name"))
    return browse_folders(root=req.root, sub=req.sub)


def _format_host_folder_path(kind: str, rel_clean: str) -> str:
    wd = status.load_workdirs()
    host_base = wd.get(kind) or ""
    if not host_base:
        return ""
    if rel_clean:
        sep = "\\" if "\\" in host_base and "/" not in host_base else "/"
        rel_host = rel_clean.replace("/", sep)
        trimmed = host_base.rstrip("/\\")
        return f"{trimmed}{sep}{rel_host}"
    return host_base


@app.post("/api/folders/open")
async def open_host_folder(req: OpenFolderReq):
    """Ask the host launcher TUI to open a mounted Polymer folder in the OS file manager."""
    rel_clean = ""
    if req.sub.strip():
        if req.kind == "config":
            raise HTTPException(status_code=400, detail=i18n.t("err.api.folder_path"))
        _, _, rel_clean = await asyncio.to_thread(_resolve_browse_dir, req.kind, req.sub)

    host_path = await asyncio.to_thread(_format_host_folder_path, req.kind, rel_clean)
    req_id = _uuid.uuid4().hex[:12]
    req_path = _open_folder_req_path()
    ack_path = _open_folder_ack_path()
    payload = json.dumps(
        {
            "id": req_id,
            "kind": req.kind,
            "sub": rel_clean,
            "requested_at": datetime.now().isoformat(),
        }
    )

    def _write_request() -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        ack_path.unlink(missing_ok=True)
        tmp_path = req_path.with_name(req_path.name + ".tmp")
        tmp_path.write_text(payload, encoding="utf-8")
        tmp_path.replace(req_path)

    async with _get_open_folder_lock():
        await asyncio.to_thread(_write_request)

        deadline = asyncio.get_running_loop().time() + _open_folder_wait_seconds()
        poll_s = _open_folder_poll_interval()
        try:
            while asyncio.get_running_loop().time() < deadline:
                if ack_path.is_file():
                    try:
                        ack = json.loads(ack_path.read_text(encoding="utf-8"))
                    except Exception:
                        ack = None
                    if isinstance(ack, dict) and ack.get("id") == req_id:
                        ack_path.unlink(missing_ok=True)
                        req_path.unlink(missing_ok=True)
                        if ack.get("ok"):
                            return {"ok": True, "opened": True, "host_path": host_path}
                        return {
                            "ok": False,
                            "opened": False,
                            "reason": str(ack.get("error") or "failed"),
                            "host_path": host_path,
                        }
                await asyncio.sleep(poll_s)
        finally:
            req_path.unlink(missing_ok=True)

    return {"ok": False, "opened": False, "reason": "no_launcher", "host_path": host_path}


# -- masks manager (list, upload, delete)
@app.get("/api/masks")
def list_masks():
    return {"masks": _list_masks()}


@app.post("/api/masks/upload")
async def upload_masks(files: list[UploadFile] = File(...)):
    MASKS_DIR.mkdir(parents=True, exist_ok=True)
    messages: list[str] = []
    for uf in files:
        try:
            name = Path((uf.filename or "").replace("\\", "/")).name
            ext = Path(name).suffix.lower()
            if not name or name in (".", "..") or name.startswith(".") or ext not in _MASK_EXTS:
                messages.append(
                    i18n.t("err.up.mask_type", name=name, types=", ".join(sorted(_MASK_EXTS)))
                )
                continue
            target = (MASKS_DIR / name).resolve()
            if not target.is_relative_to(MASKS_DIR.resolve()):
                messages.append(i18n.t("err.up.mask_path", name=name))
                continue
            await asyncio.to_thread(uploads._copy_stream_to_path, uf.file, target)
            messages.append(f"saved: {name}")
        except Exception as exc:
            messages.append(i18n.t("err.up.save", name=uf.filename, detail=exc))
        finally:
            await uf.close()
    return {"messages": messages, "masks": await asyncio.to_thread(_list_masks)}


@app.delete("/api/masks/{filename}")
def delete_mask(filename: str):
    base = Path(filename or "").name
    if base != filename or base.startswith(".") or Path(base).suffix.lower() not in _MASK_EXTS:
        raise HTTPException(status_code=400, detail=i18n.t("err.api.mask_name"))
    root = MASKS_DIR.resolve()
    target = root / base
    if target.is_symlink() or not target.is_file():
        raise HTTPException(status_code=404, detail=i18n.t("err.api.mask_missing"))
    target.unlink()
    return {"ok": True, "masks": _list_masks()}


# -- inputs & streaming upload
@app.get("/api/inputs")
def list_inputs():
    products = []
    for name in status.list_input_products():
        full = INPUT_DIR / name
        missing_comp = status.missing_prisma_companion(full)
        size_mb = round(status.product_size_bytes(full) / (1024 * 1024), 1)
        products.append(
            {
                "name": name,
                "detected_sensor": _autodetect_sensor(full),
                "is_prisma": Path(name).name.startswith("PRS_L1_STD_OFFL_"),
                "missing_companion": missing_comp,
                "size_mb": size_mb,
            }
        )
    spaces = status.disk_spaces()
    return {
        "products": products,
        "mask_candidates": _mask_candidates(),
        "masks": _list_masks(),
        "free_space_mb": spaces["output_free_mb"],
        "input_free_space_mb": spaces["input_free_mb"],
        "output_free_space_mb": spaces["output_free_mb"],
    }


@app.post("/api/inputs/upload")
async def upload_input(request: Request, name: str = Query(..., max_length=1024)):
    """One file per request, sent as the raw body.

    It is written directly into the input folder: a multipart form would first
    copy the whole file to /tmp, on the Docker disk.
    """
    incoming = await asyncio.to_thread(uploads.IncomingFile, name)
    try:
        buffer = bytearray()
        async for chunk in request.stream():
            buffer += chunk
            if len(buffer) >= uploads._CHUNK_SIZE:
                await asyncio.to_thread(incoming.write, bytes(buffer))
                buffer.clear()
        if buffer:
            await asyncio.to_thread(incoming.write, bytes(buffer))
        message = await asyncio.to_thread(incoming.finish)
    except ClientDisconnect:
        return Response(status_code=400)  # nobody is there to read it
    finally:
        incoming.abort()  # a dropped connection leaves no partial file
    return {"messages": [message], "inputs": await asyncio.to_thread(list_inputs)}


# -- jobs (serial + parallel)
@app.get("/api/jobs/state")
def jobs_state(batch_id: str | None = Query(default=None)):
    batch_id = _clean_batch_id(batch_id)
    job_runner.poll()
    snap = job_runner.state()
    if batch_id:
        snap["batch_rows"] = job_runner.batch_rows(batch_id)
        snap["batch_failed_count"] = len(job_runner.failed_cfgs(batch_id))
    return snap


def _clean_batch_id(batch_id: str | None) -> str | None:
    if batch_id and not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", batch_id):
        raise HTTPException(status_code=400, detail="Invalid batch id")
    return batch_id


_snapshot_lock = threading.Lock()
_snapshot: tuple[str, float, dict[str, Any]] | None = None


def _invalidate_stream_snapshot() -> None:
    global _snapshot
    _snapshot = None


def _shared_stream_base() -> dict[str, Any]:
    """Queue and download state, read once for all the open tabs."""
    global _snapshot
    with _snapshot_lock:
        key, now = str(job_runner.RUN_DIR), time.monotonic()
        cached = _snapshot
        if cached is None or cached[0] != key or now - cached[1] > _SNAPSHOT_TTL_S:
            job_runner.poll()
            cached = (key, now, {"jobs": job_runner.state(), "aux_job": aux_job.status()})
            _snapshot = cached
        return dict(cached[2])


def _collect_stream_snapshot(batch_id: str | None) -> dict[str, Any]:
    payload = _shared_stream_base()
    if batch_id:
        payload["batch_rows"] = job_runner.batch_rows(batch_id)
        payload["batch_failed_count"] = len(job_runner.failed_cfgs(batch_id))
    return payload


@app.get("/api/jobs/stream")
async def jobs_stream(request: Request, batch_id: str | None = Query(default=None)):
    """Server-Sent Events feed for live job & auxdata progress."""
    batch_id = _clean_batch_id(batch_id)

    async def event_gen():
        while not _shutting_down:
            if await request.is_disconnected():
                break
            try:
                payload = await asyncio.to_thread(_collect_stream_snapshot, batch_id)
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            except Exception:  # a half-written state file must not end the stream
                yield ": retry\n\n"
            await asyncio.sleep(1.5)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _effective_output_required_mb(spaces: dict[str, Any], disk_batch: dict[str, float]) -> float:
    """Include ancillary/GSW cache in output requirement when output and data share a volume."""
    if disk_batch["cache_mb"] > 0 and spaces.get("shared_output_data"):
        return round(
            disk_batch["estimated_output_mb"]
            + disk_batch["cache_mb"]
            + disk_batch["safety_margin_mb"],
            1,
        )
    return disk_batch["required_output_mb"]


def _check_batch_disk_or_raise(cfgs: list[dict[str, Any]]) -> None:
    """Verify output (and data cache) mounts have enough free space for the whole batch."""
    spaces = status.disk_spaces()
    disk_batch = estimate_batch_disk_mb(cfgs)
    req_out_mb = _effective_output_required_mb(spaces, disk_batch)
    if spaces["output_free_mb"] < req_out_mb:
        raise HTTPException(
            status_code=400,
            detail=i18n.t(
                "err.api.batch_disk_output", path=OUTPUT_DIR,
                free=f"{spaces['output_free_mb']:.0f}", need=f"{req_out_mb:.0f}",
            ),
        )
    if disk_batch["cache_mb"] > 0 and spaces["data_free_mb"] < disk_batch["required_data_mb"]:
        raise HTTPException(
            status_code=400,
            detail=i18n.t(
                "err.api.batch_disk_data",
                free=f"{spaces['data_free_mb']:.0f}", need=f"{disk_batch['required_data_mb']:.0f}",
            ),
        )


@app.post("/api/jobs/enqueue")
def enqueue_jobs(req: EnqueueReq):
    with _jobs_allowed():
        return _enqueue_jobs(req)


@contextmanager
def _jobs_allowed():
    """HTTP 409 while the benchmark runs; it cannot start until the block ends."""
    try:
        with benchmark.blocking_benchmark():
            yield
    except benchmark.BenchmarkBusyError:
        raise HTTPException(
            status_code=409,
            detail=i18n.t("err.api.bench_busy_jobs"),
        )


def _enqueue_jobs(req: EnqueueReq):
    try:
        cfgs = [_build_job_cfg(item) for item in req.jobs]
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    _check_batch_disk_or_raise(cfgs)

    mw = 1 if req.mode == "serial" else max(2, req.max_workers)
    batch_id = job_runner.enqueue(
        cfgs,
        version=status.app_version(),
        max_workers=mw,
        mode=req.mode,
    )
    return {"batch_id": batch_id, "count": len(cfgs), "state": job_runner.state()}


@app.post("/api/jobs/settings")
def update_workers(req: WorkersReq):
    mw = job_runner.set_max_workers(req.max_workers)
    return {"max_workers": mw, "state": job_runner.state()}


@app.post("/api/jobs/cancel")
def cancel_jobs(req: CancelReq | None = None):
    run_id = req.run_id if req else None
    ok = job_runner.cancel(run_id=run_id)
    return {"cancelled": ok, "state": job_runner.state()}


@app.post("/api/jobs/rerun-failed/{batch_id}")
def rerun_failed(batch_id: str):
    _clean_batch_id(batch_id)
    with _jobs_allowed():
        failed = job_runner.failed_cfgs(batch_id)
        if not failed:
            raise HTTPException(status_code=404, detail=i18n.t("err.api.no_failed"))
        _check_batch_disk_or_raise(failed)
        new_bid = job_runner.enqueue(failed, version=status.app_version())
    return {"batch_id": new_bid, "count": len(failed), "state": job_runner.state()}


@app.get("/api/jobs/{run_id}/log")
def get_job_log(run_id: str, tail: int = Query(default=400, ge=10, le=5000)):
    return {"run_id": run_id, "log": job_runner.get_log(run_id, tail=tail)}


@app.get("/api/jobs/{run_id}/config")
def get_job_config(run_id: str):
    cfg = job_runner.get_job_config(run_id)
    if cfg is None:
        raise HTTPException(status_code=404, detail=i18n.t("err.api.no_config"))
    return {"run_id": run_id, "cfg": cfg}


@app.post("/api/jobs/preflight")
def preflight_jobs(req: PreflightReq):
    ok_aux, aux_problems = status.verify_auxdata()
    spaces = status.disk_spaces()
    free_mb = spaces["output_free_mb"]
    results: list[dict[str, Any]] = []
    valid_cfgs: list[dict[str, Any]] = []
    for item in req.jobs:
        try:
            cfg = _build_job_cfg(item)
        except (ValueError, TypeError) as exc:
            results.append(
                {
                    "input": str(item.get("input") or ""),
                    "input_name": Path(str(item.get("input") or "")).name,
                    "sensor": str(item.get("sensor") or "auto"),
                    "api": str(item.get("api") or "auto"),
                    "ok": False,
                    "errors": [str(exc)],
                    "warnings": [],
                    "info": [],
                }
            )
            continue
        valid_cfgs.append(cfg)
        results.append(inspect_job_preflight(cfg))

    disk_batch = estimate_batch_disk_mb(valid_cfgs) if valid_cfgs else {
        "input_mb": 0.0,
        "estimated_output_mb": 0.0,
        "cache_mb": 0.0,
        "safety_margin_mb": status.DISK_SAFETY_MARGIN_MB,
        "required_output_mb": status.DISK_SAFETY_MARGIN_MB,
        "required_data_mb": status.DISK_SAFETY_MARGIN_MB,
    }
    eff_req_out_mb = _effective_output_required_mb(spaces, disk_batch)
    if eff_req_out_mb > disk_batch["required_output_mb"]:
        disk_batch = {**disk_batch, "required_output_mb": eff_req_out_mb}
    disk_out_ok = spaces["output_free_mb"] >= disk_batch["required_output_mb"]
    disk_data_ok = disk_batch["cache_mb"] <= 0 or spaces["data_free_mb"] >= disk_batch["required_data_mb"]
    disk_ok = bool(disk_out_ok and disk_data_ok)
    disk_tight = bool(
        disk_ok
        and (
            spaces["output_free_mb"] < disk_batch["required_output_mb"] * 1.5
            or spaces["output_free_mb"] < 500
        )
    )

    res = job_runner.system_resources()
    rset = job_runner.get_resource_settings()
    mw = 1 if req.mode == "serial" else min(max(2, req.max_workers), rset["max_cores"])
    ram_batch = estimate_batch_ram_mb(
        valid_cfgs,
        max_workers=mw,
        balance_cores=req.balance_cores,
        max_cores=rset.get("max_cores"),
        docker_ram_mb=res.get("mem_total_mb"),
        max_ram_gb=rset.get("max_ram_gb"),
    ) if valid_cfgs else None

    return {
        "ok": bool(ok_aux and disk_ok and all(r["ok"] for r in results)),
        "auxdata_ok": ok_aux,
        "auxdata_problems": aux_problems,
        "free_space_mb": free_mb,
        "input_free_space_mb": spaces["input_free_mb"],
        "output_free_space_mb": spaces["output_free_mb"],
        "disk_ok": disk_ok,
        "disk_out_ok": disk_out_ok,
        "disk_data_ok": disk_data_ok,
        "disk_tight": disk_tight,
        "low_disk": (not disk_ok) or disk_tight,
        "disk_estimate": disk_batch,
        "ram_estimate": ram_batch,
        "resources": res,
        "results": results,
    }


@app.get("/api/profiles")
def list_profiles():
    return {"profiles": _list_profiles()}


@app.post("/api/profiles")
def save_profile(req: ProfileReq):
    target = _safe_profile_path(req.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "name": target.stem,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "data": req.data,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if len(text.encode("utf-8")) > _PROFILE_MAX_BYTES:
        raise HTTPException(status_code=400, detail=i18n.t("err.api.profile_large"))
    tmp = target.with_name(f".{target.stem}.{_uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    return {"ok": True, "name": target.stem, "profiles": _list_profiles()}


@app.get("/api/profiles/{name}")
def load_profile(name: str):
    target = _safe_profile_path(name)
    if not target.is_file():
        raise HTTPException(status_code=404, detail=i18n.t("err.api.profile_missing"))
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=i18n.t("err.api.profile_broken", detail=str(exc)))
    data = raw.get("data") if isinstance(raw, dict) else {}
    if not isinstance(data, dict):
        data = {}
    return {"name": target.stem, "data": data}


@app.delete("/api/profiles/{name}")
def delete_profile(name: str):
    target = _safe_profile_path(name)
    if not target.is_file():
        raise HTTPException(status_code=404, detail=i18n.t("err.api.profile_missing"))
    target.unlink()
    return {"ok": True, "profiles": _list_profiles()}


@app.get("/api/storage/summary")
def get_storage_summary():
    return status.storage_summary()


@app.post("/api/storage/cleanup")
def run_storage_cleanup(req: CleanupReq):
    protected = job_runner.protected_run_ids()
    protected_batches = job_runner.protected_batch_ids()
    return status.cleanup_storage(
        req.targets,
        protected_run_ids=protected,
        protected_batch_ids=protected_batches,
    )


_SECRET_KEYS = (
    r"(?:[\w-]*(?:password|passwd|pwd|secret|token|api[_-]?key)|authorization|private-token|cookie|set-cookie)"
)
_SECRET_PATTERNS = (
    # .netrc, on one line ("machine x login u password p") or one token per line.
    (re.compile(r"(?im)(machine\s+\S+[^\r\n]*?\blogin\s+)(?:\"[^\"\r\n]*\"|\S+)(\s+password\s+)(?:\"[^\"\r\n]*\"|\S+)"), r"\1<redacted>\2<redacted>"),
    (re.compile(r"(?im)^(\s*(?:login|password)[ \t]+)(?:\"[^\"\r\n]*\"|[^\s:=]+)[ \t]*$"), r"\1<redacted>"),
    # JSON: "password": "..."
    (re.compile(r"(?i)(\"" + _SECRET_KEYS + r"\"\s*:\s*)\"(?:\\.|[^\"\\\r\n])*\""), r'\1"<redacted>"'),
    # Headers carry several words: drop the rest of the line.
    (re.compile(r"(?im)\b((?:authorization|private-token|cookie|set-cookie)\s*[:=]\s*)[^\r\n\"']+"), r"\1<redacted>"),
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{8,}"), r"\1<redacted>"),
    (re.compile(r"(?i)\b([\w-]*(?:password|passwd|pwd|secret|token|api[_-]?key))(\s*[:=]\s*)(\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s,;&\"]+)"), r"\1\2<redacted>"),
    (re.compile(r"(?im)^(\s*key\s*:\s*)\S+"), r"\1<redacted>"),
    (re.compile(r"(https?://)[^/\s:@]+:[^/\s@]+@"), r"\1<redacted>:<redacted>@"),
)
_HOME_PATH_RE = re.compile(r"(?i)((?:/Users/|/home/|[A-Z]:\\{1,2}Users\\{1,2}))[^/\\\"\r\n]+")
_LOG_TAIL_BYTES = 256 * 1024


def _redact_secrets(text: str) -> str:
    """Scrub credential lines/tokens and host user names before they go into diagnostics.zip."""
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return _HOME_PATH_RE.sub(r"\1<user>", text)


def _tail_text(path: Path, lines: int = 500) -> str:
    """Last `lines` lines of a log, without loading a multi-GB file into memory."""
    with path.open("rb") as fh:
        size = fh.seek(0, os.SEEK_END)
        fh.seek(max(0, size - _LOG_TAIL_BYTES))
        data = fh.read()
    return "\n".join(data.decode("utf-8", errors="replace").splitlines()[-lines:]) + "\n"


@app.get("/api/diagnostics/bundle")
def download_diagnostics_bundle():
    """Stream an anonymized ZIP diagnostic bundle (no credentials ever included)."""
    buf = io.BytesIO()
    setup_snap = _setup_snapshot()
    creds = setup_snap.get("credentials")
    if isinstance(creds, dict) and creds.get("earthdata_login"):
        creds["earthdata_login"] = "<redacted>"
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        snap = {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "setup": setup_snap,
            "jobs": job_runner.state(),
            "storage": status.storage_summary(),
        }
        zf.writestr("diagnostics.json", _redact_secrets(json.dumps(snap, ensure_ascii=False, indent=2)))
        if job_runner.JOBS_LOG.is_file():
            try:
                zf.writestr("jobs_log.jsonl", _redact_secrets(_tail_text(job_runner.JOBS_LOG)))
            except OSError:
                pass
        if aux_job.LOG.is_file():
            try:
                zf.writestr("auxdata.log", _redact_secrets(_tail_text(aux_job.LOG)))
            except OSError:
                pass
        if job_runner.RUN_DIR.is_dir():
            cfg_entries: list[tuple[float, Path]] = []
            for p in job_runner.RUN_DIR.glob("*.cfg.json"):
                try:
                    cfg_entries.append((p.stat().st_mtime, p))
                except OSError:
                    continue
            cfgs = [p for _, p in sorted(cfg_entries, key=lambda x: x[0], reverse=True)[:20]]
            for cfg_p in cfgs:
                rid = cfg_p.name[: -len(".cfg.json")]
                for suffix in (".cfg.json", ".result.json", ".log"):
                    fp = job_runner.RUN_DIR / f"{rid}{suffix}"
                    if fp.is_file():
                        try:
                            if suffix == ".log":
                                text = _tail_text(fp)
                            else:
                                text = fp.read_text(encoding="utf-8", errors="replace")
                            zf.writestr(f"runs/{fp.name}", _redact_secrets(text))
                        except OSError:
                            pass
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="polymer-diagnostics-{stamp}.zip"'},
    )


@app.get("/api/history")
def get_history():
    return {"rows": job_runner.read_history()}


# -- outputs & quicklook
@app.get("/api/outputs")
def list_outputs():
    return {"files": _output_files()}


@app.get("/api/outputs/{filename}/download")
def download_output(filename: str):
    target = _safe_existing_output(filename, allow_extra=True)
    ext = target.suffix.lower()
    if ext == ".nc":
        media = "application/x-netcdf"
    elif ext in (".tif", ".tiff"):
        media = "image/tiff"
    elif ext == ".hdr":
        media = "text/plain"
    else:
        media = "application/octet-stream"
    return FileResponse(str(target), filename=target.name, media_type=media)


async def _require_export_space(target: Path, *, var: str | None, copies: int) -> None:
    """Refuse an export that would fill the disk (skipped when the size is unknown)."""
    size = await asyncio.to_thread(quicklook.estimate_export_bytes, str(target), var)
    if size:
        await _require_free_bytes(size * copies)


async def _require_free_bytes(need: int) -> None:
    free_mb = await asyncio.to_thread(status.free_space_mb, job_runner.RUN_DIR)
    need_mb = need / (1024 * 1024) + _EXPORT_MARGIN_MB
    if free_mb is not None and free_mb < need_mb:
        raise HTTPException(
            status_code=507,
            detail=i18n.t("err.export_no_space", need=f"{need_mb:.0f}", free=f"{free_mb:.0f}"),
        )


@app.get("/api/outputs/{filename}/envi")
async def output_envi(filename: str):
    import shutil
    import tempfile

    target = _safe_existing_output(filename)
    comp_bin = target.with_suffix(".envi")
    comp_hdr = target.with_suffix(".hdr")

    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", target.stem).strip("._") or "export"
    job_runner.RUN_DIR.mkdir(parents=True, exist_ok=True)
    use_companion = False
    try:
        if (
            _safe_companion(comp_bin)
            and _safe_companion(comp_hdr)
            and comp_bin.stat().st_mtime >= target.stat().st_mtime
            and quicklook.envi_is_current(comp_hdr)
            and all(_safe_companion(p) for p in quicklook.envi_extra_files(comp_hdr))
        ):
            use_companion = True
            companion_bytes = comp_bin.stat().st_size + sum(
                p.stat().st_size for p in quicklook.envi_extra_files(comp_hdr)
            )
    except OSError:
        use_companion = False
    if use_companion:  # only the zip is written
        await _require_free_bytes(companion_bytes)
    else:
        # A North-up cube is 2-3 times the sensor grid; plus the zip and the work files.
        await _require_export_space(target, var=None, copies=7)
    tmp_dir = Path(tempfile.mkdtemp(prefix="_envi_", dir=str(job_runner.RUN_DIR)))
    zip_path = tmp_dir / f"{safe_stem}_envi.zip"

    try:
        if use_companion:
            bin_path, hdr_path = comp_bin, comp_hdr
        else:
            gen_bin = tmp_dir / f"{safe_stem}.envi"
            bin_path, hdr_path, _ = await asyncio.to_thread(
                quicklook.export_envi, str(target), str(gen_bin)
            )

        def _pack():
            aux_path = Path(f"{bin_path}.aux.xml")
            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
                zf.write(bin_path, arcname=bin_path.name)
                zf.write(hdr_path, arcname=hdr_path.name)
                for extra in quicklook.envi_extra_files(hdr_path):
                    zf.write(extra, arcname=extra.name)
                if _safe_companion(aux_path) or (not use_companion and aux_path.is_file()):
                    zf.write(aux_path, arcname=aux_path.name)

        await asyncio.to_thread(_pack)
    except Exception as exc:
        await asyncio.to_thread(shutil.rmtree, tmp_dir, True)
        raise HTTPException(status_code=500, detail=i18n.t("err.api.export_failed", detail=str(exc)))
    except BaseException:  # client went away (CancelledError)
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    return FileResponse(
        str(zip_path),
        filename=f"{safe_stem}_envi.zip",
        media_type="application/zip",
        background=BackgroundTask(shutil.rmtree, tmp_dir, True),
    )


@app.get("/api/outputs/{filename}/vars")
async def output_vars(filename: str):
    target = _safe_existing_output(filename)
    try:
        variables = await asyncio.to_thread(quicklook.list_2d_vars, str(target))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=i18n.t("err.api.preview_failed", detail=str(exc)))
    return {"vars": variables}


@app.get("/api/outputs/{filename}/preview")
async def output_preview(
    filename: str,
    var: str | None = Query(default=None),
    north_up: bool = Query(default=False),
):
    target = _safe_existing_output(filename)
    job_runner.RUN_DIR.mkdir(parents=True, exist_ok=True)
    png = job_runner.RUN_DIR / f"_preview_{_uuid.uuid4().hex[:10]}.png"
    try:
        kwargs = {"north_up": True} if north_up else {}
        desc = await asyncio.to_thread(quicklook.make_png, str(target), str(png), var or None, **kwargs)
        png_bytes = await asyncio.to_thread(png.read_bytes)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=i18n.t("err.api.preview_failed", detail=str(exc)))
    finally:
        png.unlink(missing_ok=True)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"X-Preview-Caption": _url_quote(desc, safe=""), "Cache-Control": "no-store"},
    )


@app.get("/api/outputs/{filename}/flags-preview")
async def output_flags_preview(
    filename: str,
    flag: str | None = Query(default=None),
    north_up: bool = Query(default=False),
):
    target = _safe_existing_output(filename)
    job_runner.RUN_DIR.mkdir(parents=True, exist_ok=True)
    png = job_runner.RUN_DIR / f"_flags_{_uuid.uuid4().hex[:10]}.png"
    try:
        kwargs = {"north_up": True} if north_up else {}
        desc = await asyncio.to_thread(quicklook.make_flags_png, str(target), str(png), flag or None, **kwargs)
        png_bytes = await asyncio.to_thread(png.read_bytes)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=i18n.t("err.api.preview_failed", detail=str(exc)))
    finally:
        png.unlink(missing_ok=True)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"X-Preview-Caption": _url_quote(desc, safe=""), "Cache-Control": "no-store"},
    )


@app.get("/api/outputs/{filename}/geotiff")
async def output_geotiff(
    filename: str,
    var: str | None = Query(default=None),
    all_bands: bool = Query(default=False),
):
    target = _safe_existing_output(filename)
    if all_bands and not var:
        companion = target.with_suffix(".tif")
        try:
            if _safe_companion(companion) and companion.stat().st_mtime >= target.stat().st_mtime:
                return FileResponse(str(companion), filename=companion.name, media_type="image/tiff")
        except OSError:
            pass
    job_runner.RUN_DIR.mkdir(parents=True, exist_ok=True)
    # A north-up grid can be about twice as large as the native one.
    await _require_export_space(target, var=var, copies=2)
    tif = job_runner.RUN_DIR / f"_export_{_uuid.uuid4().hex[:10]}.tif"
    try:
        if all_bands and not var:
            await asyncio.to_thread(quicklook.export_geotiff, str(target), str(tif), None, True)
        else:
            await asyncio.to_thread(quicklook.export_geotiff, str(target), str(tif), var or None)
    except Exception as exc:
        tif.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=i18n.t("err.api.export_failed", detail=str(exc)))
    except BaseException:  # client went away (CancelledError)
        tif.unlink(missing_ok=True)
        raise
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", target.stem).strip("._") or "export"
    safe_var = re.sub(r"[^A-Za-z0-9._-]+", "_", var or "").strip("._")
    suffix = "_all_bands" if (all_bands and not var) else (f"_{safe_var}" if safe_var else "")
    out_name = f"{safe_stem}{suffix}.tif"
    return FileResponse(
        str(tif),
        filename=out_name,
        media_type="image/tiff",
        headers={"Content-Disposition": f'attachment; filename="{out_name}"'},
        background=BackgroundTask(tif.unlink, True),
    )


@app.get("/api/chime.wav")
def chime():
    return Response(content=chime_wav_bytes(), media_type="audio/wav")


@app.post("/api/shutdown")
async def shutdown_app(req: ShutdownReq | None = None):
    """Signal the host launcher to stop Docker/script and gracefully terminate the server."""
    quit_desktop = bool(req.quit_docker_desktop) if req else False
    close_tab = bool(req.close_browser_tab) if req else False
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "quit_docker_desktop": quit_desktop,
        "close_browser_tab": close_tab,
        "requested_at": datetime.now().isoformat(),
    }
    for cancel, args in ((job_runner.cancel, (None,)), (aux_job.cancel, ())):
        try:
            await asyncio.to_thread(cancel, *args)
        except Exception:
            pass
    _schedule_self_shutdown()
    # The launcher stops the container as soon as it sees the flag: write it only
    # after the jobs are cancelled and this answer has been sent.
    return JSONResponse(
        {"ok": True, "quit_docker_desktop": quit_desktop, "close_browser_tab": close_tab},
        background=BackgroundTask(_write_shutdown_flag, payload),
    )
