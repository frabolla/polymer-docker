"""
Lightweight FastAPI web server for Polymer atmospheric correction.

Replaces Streamlit to cut idle memory footprint (~35 MB vs ~150 MB), enable
true streaming file uploads/downloads, live multi-job parallel execution,
and background queue progression even when no browser tab is open.

Runs on port 8501 inside the container (localhost-only via docker-compose).
"""
from __future__ import annotations

import asyncio
import json
import os
import signal
import stat as _stat
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote as _url_quote

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import uuid as _uuid

import aux_job
import credentials as cred
import i18n
import job_runner
import params_schema
import quicklook
import setup_status as status
import uploads
from polymer_job import resolve_api, safe_output_name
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

_ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]", "testserver"}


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
    _shutdown_flag_path().unlink(missing_ok=True)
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


@app.middleware("http")
async def _localhost_guard(request: Request, call_next):
    """Block DNS-rebinding requests whose Host header is not localhost."""
    host_hdr = (request.headers.get("host") or "").strip().lower()
    if host_hdr:
        # Strip port (handling IPv6 [::1]:8501)
        if host_hdr.startswith("["):
            host = host_hdr.split("]")[0] + "]"
        else:
            host = host_hdr.split(":")[0]
        if host not in _ALLOWED_HOSTS:
            return JSONResponse({"detail": "Forbidden host"}, status_code=403)
    return await call_next(request)


if STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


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
        raise ValueError("Empty input product name.")
    root = INPUT_DIR.resolve()
    target = (root / cleaned).resolve()
    if target == root or not target.is_relative_to(root):
        raise ValueError(f"Invalid input product path: {rel_name!r}")
    return target


def _safe_existing_output(filename: str) -> Path:
    """Resolve an output file strictly inside OUTPUT_DIR."""
    base = Path(filename or "").name
    if base != filename or base.startswith("_") or Path(base).suffix.lower() not in (".nc", ".hdf"):
        raise HTTPException(status_code=400, detail="Invalid output filename")
    root = OUTPUT_DIR.resolve()
    target = (root / base).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(status_code=404, detail="Output file not found")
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
            out.append(
                (
                    st_.st_mtime,
                    {
                        "name": p.name,
                        "size_bytes": st_.st_size,
                        "size_mb": round(st_.st_size / 1e6, 2),
                        "mtime": datetime.fromtimestamp(st_.st_mtime).isoformat(timespec="seconds"),
                    },
                )
            )
    return [row for _, row in sorted(out, key=lambda x: x[0], reverse=True)]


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
    return {
        "licence_accepted": LICENCE_FLAG.exists(),
        "modules_ok": modules_ok,
        "auxdata_ok": ok_aux,
        "auxdata_problems": aux_problems,
        "auxdata_size_mb": round(status.auxdata_size_mb(), 1),
        "credentials": {
            "earthdata": cs["earthdata"],
            "earthdata_login": cs["earthdata_login"],
            "cds": cs["cds"],
        },
        "skip_creds": skip_creds,
        "configured": bool(modules_ok and ok_aux and (has_creds or skip_creds)),
        "free_space_mb": round(status.free_space_mb(), 1),
        "version": status.app_version(),
        "workdirs": status.load_workdirs(),
        "aux_job": aux_job.status(),
    }


def _build_job_cfg(item: dict[str, Any]) -> dict[str, Any]:
    """Normalize a single job request into the schema expected by polymer_job.py."""
    input_path = str(_resolve_input_path(str(item.get("input", ""))))

    raw_l1 = dict(item.get("l1_kwargs") or {})
    crop_defaults = {"sline": 0, "eline": -1, "scol": 0, "ecol": -1}
    l1_kwargs: dict[str, Any] = {}
    for k, dflt in crop_defaults.items():
        if k in raw_l1 and raw_l1[k] is not None and str(raw_l1[k]).strip() != "":
            try:
                val = int(raw_l1[k])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid integer for {k}: {raw_l1[k]!r}") from exc
            if val != dflt:
                l1_kwargs[k] = val

    pk: dict[str, Any] = dict(item.get("polymer_kwargs") or {})
    # Strip empty/None optional JSON parameters so Polymer defaults apply cleanly.
    pk = {k: v for k, v in pk.items() if v is not None and v != ""}
    pk.setdefault("multiprocessing", -1)

    adv_text = item.get("advanced_text") or ""
    if adv_text:
        pk.update(parse_advanced(str(adv_text)))

    ov_kwargs = item.get("override_kwargs") or {}
    if isinstance(ov_kwargs, dict):
        pk.update({k: v for k, v in ov_kwargs.items() if v is not None and v != ""})

    v5_kwargs = dict(item.get("v5_kwargs") or {})
    v5_kwargs = {k: v for k, v in v5_kwargs.items() if v is not None and v != ""}

    sensor_val = str(item.get("sensor") or "auto")
    api_val = str(item.get("api") or "auto")
    eff_api = resolve_api({"input": input_path, "sensor": sensor_val, "api": api_val})
    fmt_val = "netcdf4" if eff_api == "v5" else str(item.get("fmt") or "hdf4")

    return {
        "input": input_path,
        "sensor": sensor_val,
        "api": api_val,
        "output_dir": str(OUTPUT_DIR),
        "output_name": safe_output_name(str(item.get("output_name") or "")),
        "fmt": fmt_val,
        "resolution": str(item.get("resolution") or "60"),
        "ancillary": str(item.get("ancillary") or "none"),
        "landmask": str(item.get("landmask") or "mask"),
        "process_land": bool(item.get("process_land", False)),
        "cloudmask_enabled": bool(item.get("cloudmask_enabled", True)),
        "gsw_threshold": float(item.get("gsw_threshold", 50.0)),
        "gsw_agg": int(item.get("gsw_agg", 1)),
        "external_mask_path": str(item.get("external_mask_path") or "").strip(),
        "external_mask_var": str(item.get("external_mask_var") or "").strip(),
        "invert_external_mask": bool(item.get("invert_external_mask", False)),
        "custom_mask_mode": str(item.get("custom_mask_mode") or "exclude"),
        "custom_mask_regions": list(item.get("custom_mask_regions") or []),
        "preset": str(item.get("preset") or "none"),
        "balance_cores": bool(item.get("balance_cores", True)),
        "l1_kwargs": l1_kwargs,
        "polymer_kwargs": pk,
        "v5_kwargs": v5_kwargs,
    }


def _autodetect_sensor(path: Path) -> str | None:
    name = path.name
    upper = name.upper()
    if name.startswith(("PRS_L1_STD_OFFL_", "PRS_L2C", "PRS_L2D")):
        return "PRISMA"
    if upper.startswith("PACE_OCI"):
        return "PACE_OCI"
    if "HYPSO" in upper:
        return "HYPSO"
    if name.startswith(("S3A_OL_1_", "S3B_OL_1_")):
        return "OLCI"
    if name.startswith(("S2A_MSIL1C_", "S2B_MSIL1C_", "S2C_MSIL1C_")) or "/GRANULE/" in str(path):
        return "MSI"
    if name.startswith("MER_"):
        return "MERIS"
    if name.startswith("LC08_") or name.startswith("LC09_"):
        return "LANDSAT8"
    return None


# --------------------------------------------------------------- request models
class LangReq(BaseModel):
    lang: str


class NasaCredReq(BaseModel):
    login: str
    password: str


class CdsCredReq(BaseModel):
    key: str = ""


class WorkdirsReq(BaseModel):
    input_dir: str = ""
    output_dir: str = ""


class CreateFolderReq(BaseModel):
    root: str = Field(pattern="^(input|output)$")
    sub: str = ""
    name: str = Field(min_length=1, max_length=120)


class EnqueueReq(BaseModel):
    mode: str = Field(default="serial", pattern="^(serial|parallel)$")
    max_workers: int = Field(default=1, ge=1, le=32)
    jobs: list[dict[str, Any]] = Field(min_length=1)


class WorkersReq(BaseModel):
    max_workers: int = Field(ge=1, le=32)


class CancelReq(BaseModel):
    run_id: str | None = None


class ShutdownReq(BaseModel):
    quit_docker_desktop: bool = False


SHUTDOWN_FLAG_NAME = ".polymer_shutdown_request"


def _shutdown_flag_path() -> Path:
    return CONFIG_DIR / SHUTDOWN_FLAG_NAME


async def _delayed_self_shutdown(delay: float = 2.5) -> None:
    """Fallback: stop the container process if no host launcher runs `docker compose down`."""
    await asyncio.sleep(delay)
    os.kill(os.getpid(), signal.SIGTERM)


def _schedule_self_shutdown() -> None:
    asyncio.create_task(_delayed_self_shutdown())


# -------------------------------------------------------------------- endpoints
@app.get("/api/health")
@app.get("/_stcore/health")
def health():
    return {"status": "ok"}


@app.get("/")
def index():
    html_path = STATIC_DIR / "index.html"
    if not html_path.is_file():
        return Response("Polymer web frontend missing.", status_code=500)
    return FileResponse(str(html_path), media_type="text/html")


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
    }


@app.get("/api/licence")
def get_licence():
    text = LICENCE_FILE.read_text() if LICENCE_FILE.is_file() else ""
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
    i18n.save_lang(req.lang)
    i18n.set_lang(req.lang)
    return {"lang": req.lang, "strings": i18n.get_bundle(req.lang)}


@app.get("/api/status")
def get_status():
    return _setup_snapshot()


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
    if not req.login.strip() or not req.password:
        raise HTTPException(status_code=400, detail="config.nasa_need_both")
    verdict, msg = await asyncio.to_thread(cred.test_earthdata, req.login.strip(), req.password)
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
    key = req.key.strip() or cred.read_cds().get("key", "")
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
    target = (base / rel).resolve() if rel else base
    if target != base and not target.is_relative_to(base):
        raise HTTPException(status_code=400, detail="Invalid folder path")
    if not target.is_dir():
        raise HTTPException(status_code=404, detail="Folder not found")
    rel_clean = "" if target == base else str(target.relative_to(base))
    return base, target, rel_clean


@app.get("/api/folders/browse")
def browse_folders(
    root: str = Query(default="input", pattern="^(input|output)$"),
    sub: str = Query(default=""),
):
    _, target, rel_clean = _resolve_browse_dir(root, sub)
    subdirs: list[str] = []
    try:
        for p in sorted(target.iterdir()):
            if p.is_dir() and not p.name.startswith((".", "_")):
                subdirs.append(p.name)
    except OSError:
        pass
    wd = status.load_workdirs()
    host_base = wd.get(root) or ""
    if host_base:
        sep = "\\" if "\\" in host_base and "/" not in host_base else "/"
        rel_host = rel_clean.replace("/", sep) if rel_clean else ""
        host_path = f"{host_base.rstrip('/\\')}{sep}{rel_host}" if rel_host else host_base
    else:
        host_path = ""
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
    if not clean_name or clean_name != req.name.strip() or clean_name in (".", "..") or clean_name.startswith((".", "_")):
        raise HTTPException(status_code=400, detail="Invalid folder name")
    new_dir = (target / clean_name).resolve()
    if not new_dir.is_relative_to(target):
        raise HTTPException(status_code=400, detail="Invalid folder name")
    new_dir.mkdir(parents=True, exist_ok=True)
    return browse_folders(root=req.root, sub=req.sub)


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
            name = Path(uf.filename or "").name
            ext = Path(name).suffix.lower()
            if not name or name in (".", "..") or ext not in _MASK_EXTS:
                messages.append(
                    f"ignored {name}: allowed extensions {', '.join(sorted(_MASK_EXTS))}"
                )
                continue
            target = (MASKS_DIR / name).resolve()
            if not target.is_relative_to(MASKS_DIR.resolve()):
                messages.append(f"rejected {name}: unsafe path")
                continue
            await asyncio.to_thread(uploads._copy_stream_to_path, uf.file, target)
            messages.append(f"saved: {name}")
        except Exception as exc:
            messages.append(f"failed {uf.filename}: {exc}")
        finally:
            await uf.close()
    return {"messages": messages, "masks": _list_masks()}


@app.delete("/api/masks/{filename}")
def delete_mask(filename: str):
    base = Path(filename or "").name
    if base != filename or base.startswith(".") or Path(base).suffix.lower() not in _MASK_EXTS:
        raise HTTPException(status_code=400, detail="Invalid mask filename")
    root = MASKS_DIR.resolve()
    target = (root / base).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise HTTPException(status_code=404, detail="Mask file not found")
    target.unlink()
    return {"ok": True, "masks": _list_masks()}


# -- inputs & streaming upload
@app.get("/api/inputs")
def list_inputs():
    products = []
    for name in status.list_input_products():
        full = INPUT_DIR / name
        missing_comp = status.missing_prisma_companion(full)
        products.append(
            {
                "name": name,
                "detected_sensor": _autodetect_sensor(full),
                "is_prisma": Path(name).name.startswith("PRS_L1_STD_OFFL_"),
                "missing_companion": missing_comp,
            }
        )
    return {
        "products": products,
        "mask_candidates": _mask_candidates(),
        "masks": _list_masks(),
        "free_space_mb": round(status.free_space_mb(), 1),
    }


@app.post("/api/inputs/upload")
async def upload_inputs(files: list[UploadFile] = File(...)):
    messages: list[str] = []
    for uf in files:
        try:
            msg = await asyncio.to_thread(uploads.save_upload_stream, uf.filename or "", uf.file)
            messages.append(msg)
        finally:
            await uf.close()
    return {"messages": messages, "inputs": list_inputs()}


# -- jobs (serial + parallel)
@app.get("/api/jobs/state")
def jobs_state(batch_id: str | None = Query(default=None)):
    job_runner.poll()
    snap = job_runner.state()
    if batch_id:
        snap["batch_rows"] = job_runner.batch_rows(batch_id)
        snap["batch_failed_count"] = len(job_runner.failed_cfgs(batch_id))
    return snap


@app.get("/api/jobs/stream")
async def jobs_stream(request: Request, batch_id: str | None = Query(default=None)):
    """Server-Sent Events feed for live job & auxdata progress."""
    async def event_gen():
        while True:
            if await request.is_disconnected():
                break
            await asyncio.to_thread(job_runner.poll)
            payload: dict[str, Any] = {
                "jobs": job_runner.state(),
                "aux_job": aux_job.status(),
            }
            if batch_id:
                payload["batch_rows"] = job_runner.batch_rows(batch_id)
                payload["batch_failed_count"] = len(job_runner.failed_cfgs(batch_id))
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            await asyncio.sleep(1.5)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/jobs/enqueue")
def enqueue_jobs(req: EnqueueReq):
    try:
        cfgs = [_build_job_cfg(item) for item in req.jobs]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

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
    failed = job_runner.failed_cfgs(batch_id)
    if not failed:
        raise HTTPException(status_code=404, detail="No failed jobs in this batch")
    new_bid = job_runner.enqueue(failed, version=status.app_version())
    return {"batch_id": new_bid, "count": len(failed), "state": job_runner.state()}


@app.get("/api/jobs/{run_id}/log")
def get_job_log(run_id: str, tail: int = Query(default=400, ge=10, le=5000)):
    return {"run_id": run_id, "log": job_runner.get_log(run_id, tail=tail)}


@app.get("/api/history")
def get_history():
    return {"rows": job_runner.read_history()}


# -- outputs & quicklook
@app.get("/api/outputs")
def list_outputs():
    return {"files": _output_files()}


@app.get("/api/outputs/{filename}/download")
def download_output(filename: str):
    target = _safe_existing_output(filename)
    media = "application/x-netcdf" if target.suffix.lower() == ".nc" else "application/octet-stream"
    return FileResponse(str(target), filename=target.name, media_type=media)


@app.get("/api/outputs/{filename}/vars")
async def output_vars(filename: str):
    target = _safe_existing_output(filename)
    try:
        variables = await asyncio.to_thread(quicklook.list_2d_vars, str(target))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return {"vars": variables}


@app.get("/api/outputs/{filename}/preview")
async def output_preview(filename: str, var: str | None = Query(default=None)):
    target = _safe_existing_output(filename)
    job_runner.RUN_DIR.mkdir(parents=True, exist_ok=True)
    png = job_runner.RUN_DIR / f"_preview_{_uuid.uuid4().hex[:10]}.png"
    try:
        desc = await asyncio.to_thread(quicklook.make_png, str(target), str(png), var or None)
        png_bytes = png.read_bytes()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        png.unlink(missing_ok=True)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"X-Preview-Caption": _url_quote(desc, safe=""), "Cache-Control": "no-store"},
    )


@app.get("/api/chime.wav")
def chime():
    return Response(content=chime_wav_bytes(), media_type="audio/wav")


@app.post("/api/shutdown")
async def shutdown_app(req: ShutdownReq | None = None):
    """Signal the host launcher to stop Docker/script and gracefully terminate the server."""
    quit_desktop = bool(req.quit_docker_desktop) if req else False
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "quit_docker_desktop": quit_desktop,
        "requested_at": datetime.now().isoformat(),
    }
    _shutdown_flag_path().write_text(json.dumps(payload), encoding="utf-8")
    try:
        job_runner.cancel(run_id=None)
    except Exception:
        pass
    _schedule_self_shutdown()
    return {"ok": True, "quit_docker_desktop": quit_desktop}
