"""API and security tests for the FastAPI server."""
import json
import posixpath
import re
from pathlib import Path
import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

import aux_job  # noqa: E402
import credentials as cred  # noqa: E402
import i18n  # noqa: E402
import job_runner  # noqa: E402
import server  # noqa: E402
import setup_status as status  # noqa: E402
import updater  # noqa: E402
import uploads  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    cfg_dir = tmp_path / "config"
    inp_dir = tmp_path / "input"
    out_dir = tmp_path / "output"
    aux_dir = tmp_path / "auxdata"
    cfg_dir.mkdir()
    inp_dir.mkdir()
    out_dir.mkdir()
    aux_dir.mkdir()

    monkeypatch.setattr(server, "CONFIG_DIR", cfg_dir)
    monkeypatch.setattr(server, "LICENCE_FLAG", cfg_dir / ".polymer_licence_accepted")
    monkeypatch.setattr(server, "SKIP_CREDS_FLAG", cfg_dir / ".polymer_skip_creds")
    monkeypatch.setattr(server, "INPUT_DIR", inp_dir)
    monkeypatch.setattr(server, "OUTPUT_DIR", out_dir)
    monkeypatch.setattr(server, "MASKS_DIR", aux_dir / "masks")

    job_runner.configure(out_dir)

    monkeypatch.setattr(cred, "CONFIG_DIR", cfg_dir)
    monkeypatch.setattr(cred, "NETRC", cfg_dir / ".netrc")
    monkeypatch.setattr(cred, "CDSAPIRC", cfg_dir / ".cdsapirc")
    monkeypatch.setattr(cred, "EARTHDATA_ENC", cfg_dir / ".earthdata.enc")
    monkeypatch.setattr(cred, "SECRET_KEY_PATH", tmp_path / "secrets" / "cred.key")

    monkeypatch.setattr(status, "INPUT_DIR", inp_dir)
    monkeypatch.setattr(status, "OUTPUT_DIR", out_dir)
    monkeypatch.setattr(status, "CONFIG_DIR", cfg_dir)
    monkeypatch.setattr(status, "WORKDIRS_FILE", cfg_dir / "dirs.env")
    monkeypatch.setattr(status, "AUXDATA_DIR", aux_dir / "static")

    monkeypatch.setattr(uploads, "INPUT_DIR", inp_dir)
    monkeypatch.setattr(i18n, "_LANG_FILE", cfg_dir / ".polymer_lang")
    monkeypatch.setattr(updater, "CONFIG_DIR", cfg_dir)
    monkeypatch.setenv(updater.DISABLE_ENV_VAR, "1")
    aux_job.configure(out_dir / "_run", aux_dir)

    # Mock subprocess spawning in job_runner so enqueue/cancel never launch real jobs.
    alive: dict[int, bool] = {}
    next_pid = {"v": 515151}

    class FakePopen:
        def __init__(self, argv, **kw):
            pid = next_pid["v"]
            next_pid["v"] += 1
            self.pid = pid
            self.argv = argv
            alive[pid] = True

    monkeypatch.setattr(job_runner.subprocess, "Popen", FakePopen)
    monkeypatch.setattr(job_runner, "_pid_alive", lambda pid: alive.get(int(pid), False))
    monkeypatch.setattr(
        job_runner,
        "_kill_process_group",
        lambda pid: alive.__setitem__(int(pid), False),
    )

    with TestClient(server.app, base_url="http://localhost:8501") as c:
        yield c


def test_health_endpoints(client):
    for path in ("/api/health", "/_stcore/health"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


def test_host_header_guard_blocks_dns_rebinding(client):
    bad = client.get("/api/health", headers={"Host": "evil.example.com"})
    assert bad.status_code == 403

    good = client.get("/api/health", headers={"Host": "localhost:8501"})
    assert good.status_code == 200
    assert good.json() == {"status": "ok"}


def test_bootstrap_returns_expected_sections(client):
    resp = client.get("/api/bootstrap")
    assert resp.status_code == 200
    data = resp.json()
    for key in ("lang", "strings", "schema", "setup", "jobs"):
        assert key in data
    assert data["lang"] in data["languages"]
    assert "PARAM_GROUPS" in data["schema"]
    assert data["schema"]["L2_FLAGS"]["POSTFILTER"] == 256
    import importlib.util
    common_path = Path(__file__).resolve().parents[2] / "polymer" / "common.py"
    spec = importlib.util.spec_from_file_location("polymer_common", common_path)
    polymer_common = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(polymer_common)
    expected_flags = {**polymer_common.L2FLAGS, **polymer_common.L2FLAGS_POLYMER}
    assert data["schema"]["L2_FLAGS"] == expected_flags
    assert data["setup"]["licence_accepted"] is False


def test_licence_accept_persists_flag(client):
    assert not server.LICENCE_FLAG.exists()
    assert client.get("/api/licence").json()["accepted"] is False

    resp = client.post("/api/licence/accept")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}
    assert server.LICENCE_FLAG.exists()
    assert client.get("/api/licence").json()["accepted"] is True


def test_credentials_saved_and_secrets_never_exposed(client):
    cds_secret = "cds-super-secret-key-999"
    r_cds = client.post("/api/credentials/cds", json={"key": cds_secret})
    assert r_cds.status_code == 200
    assert cds_secret not in r_cds.text
    assert r_cds.json()["setup"]["credentials"]["cds"] is True

    nasa_pw = "nasa-super-secret-pass-888"
    r_nasa = client.post(
        "/api/credentials/nasa",
        json={"login": "earthuser", "password": nasa_pw},
    )
    assert r_nasa.status_code == 200
    assert nasa_pw not in r_nasa.text
    assert r_nasa.json()["setup"]["credentials"]["earthdata"] is True
    assert r_nasa.json()["setup"]["credentials"]["earthdata_login"] == "earthuser"

    r_status = client.get("/api/status")
    assert r_status.status_code == 200
    assert cds_secret not in r_status.text
    assert nasa_pw not in r_status.text

    # API Bearer token mode saves encrypted and is never returned in responses.
    nasa_tok = "nasa-super-secret-bearer-token-777"
    r_tok = client.post("/api/credentials/nasa", json={"mode": "token", "token": nasa_tok})
    assert r_tok.status_code == 200
    assert nasa_tok not in r_tok.text
    c_tok = r_tok.json()["setup"]["credentials"]
    assert c_tok["earthdata"] is True
    assert c_tok["earthdata_mode"] == "token"
    assert c_tok["earthdata_login"] == ""
    assert not (server.CONFIG_DIR / ".netrc").exists()
    assert nasa_tok not in (server.CONFIG_DIR / ".earthdata.enc").read_text(encoding="utf-8")


def test_enqueue_serial_parallel_and_rejects_traversal(client):
    r_bad = client.post(
        "/api/jobs/enqueue",
        json={"mode": "serial", "max_workers": 1, "jobs": [{"input": "../config/.netrc"}]},
    )
    assert r_bad.status_code == 400

    r_ser = client.post(
        "/api/jobs/enqueue",
        json={
            "mode": "serial",
            "max_workers": 1,
            "jobs": [{"input": "A.nc"}, {"input": "B.nc"}],
        },
    )
    assert r_ser.status_code == 200
    st_ser = r_ser.json()["state"]
    assert st_ser["max_workers"] == 1
    assert len(st_ser["active"]) == 1
    assert st_ser["queued"] == 1

    client.post("/api/jobs/cancel", json={})

    r_par = client.post(
        "/api/jobs/enqueue",
        json={
            "mode": "parallel",
            "max_workers": 2,
            "jobs": [{"input": "A.nc"}, {"input": "B.nc"}, {"input": "C.nc"}],
        },
    )
    assert r_par.status_code == 200
    st_par = r_par.json()["state"]
    assert st_par["max_workers"] == 2
    assert len(st_par["active"]) == 2
    assert st_par["queued"] == 1


def test_enqueue_v5_normalizes_fmt_to_netcdf4(client):
    r_v5 = client.post(
        "/api/jobs/enqueue",
        json={
            "mode": "serial",
            "max_workers": 1,
            "jobs": [{"input": "PACE_OCI.20240401.nc", "fmt": "hdf4"}],
        },
    )
    assert r_v5.status_code == 200
    rid = r_v5.json()["state"]["active"][0]["run_id"]
    cfg_saved = server.json.loads((job_runner.RUN_DIR / f"{rid}.cfg.json").read_text())
    assert cfg_saved["fmt"] == "netcdf4"
    client.post("/api/jobs/cancel", json={})


def test_cancel_single_and_all_jobs(client):
    enq = client.post(
        "/api/jobs/enqueue",
        json={
            "mode": "parallel",
            "max_workers": 2,
            "jobs": [{"input": "A.nc"}, {"input": "B.nc"}, {"input": "C.nc"}],
        },
    )
    first_id = enq.json()["state"]["active"][0]["run_id"]

    r_one = client.post("/api/jobs/cancel", json={"run_id": first_id})
    assert r_one.status_code == 200
    assert r_one.json()["cancelled"] is True
    assert len(r_one.json()["state"]["active"]) == 2
    assert r_one.json()["state"]["queued"] == 0

    r_all = client.post("/api/jobs/cancel", json={})
    assert r_all.status_code == 200
    assert r_all.json()["cancelled"] is True
    assert r_all.json()["state"]["running"] is False
    assert r_all.json()["state"]["active"] == []
    assert r_all.json()["state"]["queued"] == 0


def test_output_download_and_rejections(client):
    nc_file = server.OUTPUT_DIR / "product_out.nc"
    nc_file.write_bytes(b"CDF-payload")
    (server.OUTPUT_DIR / "_jobs.log").write_text("internal log\n")

    ok = client.get("/api/outputs/product_out.nc/download")
    assert ok.status_code == 200
    assert ok.content == b"CDF-payload"

    bad_log = client.get("/api/outputs/_jobs.log/download")
    assert bad_log.status_code == 400

    bad_trav_encoded = client.get("/api/outputs/..%2Fsecret.nc/download")
    assert bad_trav_encoded.status_code in (400, 404)

    bad_trav = client.get("/api/outputs/../secret.nc/download")
    assert bad_trav.status_code in (400, 404)


def test_workdirs_rejects_unsafe_paths(client):
    bad = client.post("/api/workdirs", json={"input_dir": "/etc", "output_dir": ""})
    assert bad.status_code == 400

    ok = client.post(
        "/api/workdirs",
        json={"input_dir": "/Users/alice/in", "output_dir": "/Users/alice/out"},
    )
    assert ok.status_code == 200
    assert ok.json()["workdirs"]["custom"] is True


def test_masks_upload_list_and_delete(client):
    import io

    r_up = client.post(
        "/api/masks/upload",
        files=[
            ("files", ("roi_mask.npy", io.BytesIO(b"NUMPY-MOCK"), "application/octet-stream")),
            ("files", (".hidden.nc", io.BytesIO(b"DOT-MOCK"), "application/octet-stream")),
            ("files", ("C:\\fakepath\\win_mask.h5", io.BytesIO(b"H5-MOCK"), "application/octet-stream")),
        ],
    )
    assert r_up.status_code == 200
    msgs = r_up.json()["messages"]
    assert any("saved: roi_mask.npy" in m for m in msgs)
    assert any("ignored .hidden.nc" in m for m in msgs)
    assert any("saved: win_mask.h5" in m for m in msgs)

    r_list = client.get("/api/masks")
    assert r_list.status_code == 200
    masks = r_list.json()["masks"]
    uploaded = [m for m in masks if m["name"] == "roi_mask.npy"]
    assert len(uploaded) == 1
    assert uploaded[0]["deletable"] is True
    assert uploaded[0]["source"] == "auxdata/masks"
    assert any(m["name"] == "win_mask.h5" for m in masks)

    r_del = client.delete("/api/masks/roi_mask.npy")
    assert r_del.status_code == 200
    assert r_del.json()["ok"] is True
    assert all(m["name"] != "roi_mask.npy" for m in client.get("/api/masks").json()["masks"])

    assert client.delete("/api/masks/../x.nc").status_code in (400, 404)
    assert client.delete("/api/masks/..%2Fx.nc").status_code in (400, 404)
    assert client.delete("/api/masks/bad.txt").status_code == 400


def test_enqueue_preserves_calib_null_and_advanced_bitmask(client):
    r_enq = client.post(
        "/api/jobs/enqueue",
        json={
            "mode": "serial",
            "max_workers": 1,
            "jobs": [
                {
                    "input": "A.nc",
                    "polymer_kwargs": {"calib": {"443": 1.01}},
                    "advanced_text": "BITMASK_INVALID = 0",
                    "override_kwargs": {"calib": None},
                }
            ],
        },
    )
    assert r_enq.status_code == 200
    rid = r_enq.json()["state"]["active"][0]["run_id"]
    cfg_saved = server.json.loads((job_runner.RUN_DIR / f"{rid}.cfg.json").read_text())
    assert cfg_saved["polymer_kwargs"]["BITMASK_INVALID"] == 0
    assert "calib" in cfg_saved["polymer_kwargs"]
    assert cfg_saved["polymer_kwargs"]["calib"] is None
    client.post("/api/jobs/cancel", json={})


def test_folders_browse_and_create(client):
    r_create = client.post(
        "/api/folders/create",
        json={"root": "input", "name": "campaign_a"},
    )
    assert r_create.status_code == 200
    assert "campaign_a" in r_create.json()["subdirs"]

    r_browse = client.get("/api/folders/browse", params={"root": "input"})
    assert r_browse.status_code == 200
    assert "campaign_a" in r_browse.json()["subdirs"]

    r_trav = client.get("/api/folders/browse", params={"root": "input", "sub": "../config"})
    assert r_trav.status_code == 400


def test_shutdown_writes_signal_and_schedules_exit(client, monkeypatch):
    import json as _json

    scheduled = []
    monkeypatch.setattr(server, "_schedule_self_shutdown", lambda: scheduled.append(True))

    resp = client.post("/api/shutdown", json={"quit_docker_desktop": True})
    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "quit_docker_desktop": True, "close_browser_tab": False}
    assert scheduled == [True]

    flag = server._shutdown_flag_path()
    assert flag.is_file()
    data = _json.loads(flag.read_text(encoding="utf-8"))
    assert data["quit_docker_desktop"] is True
    assert data["close_browser_tab"] is False

    resp2 = client.post("/api/shutdown", json={"quit_docker_desktop": False, "close_browser_tab": True})
    assert resp2.status_code == 200
    assert resp2.json() == {"ok": True, "quit_docker_desktop": False, "close_browser_tab": True}
    assert _json.loads(flag.read_text(encoding="utf-8"))["close_browser_tab"] is True


def test_default_multiprocessing_is_two():
    import params_schema

    common_mp = next(p for p in params_schema.COMMON_PARAMS if p["name"] == "multiprocessing")
    crop_group = next(g for g in params_schema.PARAM_GROUPS if g["id"] == "crop")
    group_mp = next(p for p in crop_group["params"] if p["name"] == "multiprocessing")
    assert common_mp["default"] == 2
    assert group_mp["default"] == 2
    cfg = server._build_job_cfg({"input": "scene.SEN3"})
    assert cfg["polymer_kwargs"]["multiprocessing"] == 2


def test_profiles_crud_and_safe_names(client):
    r_save = client.post(
        "/api/profiles",
        json={"name": "OLCI-coast", "data": {"sensor": "OLCI", "landmask": "gsw"}},
    )
    assert r_save.status_code == 200
    assert any(p["name"] == "OLCI-coast" for p in r_save.json()["profiles"])

    r_get = client.get("/api/profiles/OLCI-coast")
    assert r_get.status_code == 200
    assert r_get.json()["data"]["landmask"] == "gsw"

    for bad_name in ("../evil", "foo/bar", "foo\\bar", "bad\nline", "   "):
        assert client.post("/api/profiles", json={"name": bad_name, "data": {}}).status_code in (400, 422)
    assert client.get("/api/profiles/..%2Fevil").status_code in (400, 404)
    assert client.delete("/api/profiles/..%2Fevil").status_code in (400, 404)
    assert client.get("/api/profiles/.hidden").status_code == 400
    assert client.delete("/api/profiles/bad..name").status_code == 400
    assert client.get("/api/profiles/missing").status_code == 404
    assert client.delete("/api/profiles/missing").status_code == 404

    r_del = client.delete("/api/profiles/OLCI-coast")
    assert r_del.status_code == 200
    assert all(p["name"] != "OLCI-coast" for p in r_del.json()["profiles"])


def test_preflight_endpoint_handles_bad_types_and_crop_bounds(client):
    (server.INPUT_DIR / "S3A_OL_1_EFR.SEN3").mkdir(exist_ok=True)
    r_bad = client.post(
        "/api/jobs/preflight",
        json={"jobs": [{"input": "S3A_OL_1_EFR.SEN3", "gsw_threshold": "notnum"}]},
    )
    assert r_bad.status_code == 200
    assert r_bad.json()["results"][0]["ok"] is False

    r_crop = client.post(
        "/api/jobs/preflight",
        json={"jobs": [{"input": "S3A_OL_1_EFR.SEN3", "l1_kwargs": {"sline": 20, "eline": 10}}]},
    )
    assert r_crop.status_code == 200
    assert r_crop.json()["results"][0]["ok"] is False
    assert any("eline" in e for e in r_crop.json()["results"][0]["errors"])


def test_preflight_endpoint_and_job_config_endpoint(client, tmp_path):
    (server.INPUT_DIR / "S3A_OL_1_EFR.SEN3").mkdir(exist_ok=True)
    r_pf = client.post(
        "/api/jobs/preflight",
        json={"jobs": [{"input": "S3A_OL_1_EFR.SEN3", "sensor": "auto", "landmask": "mask"}]},
    )
    assert r_pf.status_code == 200
    body = r_pf.json()
    assert body["results"][0]["ok"] is True
    assert body["results"][0]["sensor"] == "olci"

    r_enq = client.post(
        "/api/jobs/enqueue",
        json={"mode": "serial", "max_workers": 1, "jobs": [{"input": "S3A_OL_1_EFR.SEN3", "landmask": "process"}]},
    )
    assert r_enq.status_code == 200
    rid = r_enq.json()["state"]["active"][0]["run_id"]
    r_cfg = client.get(f"/api/jobs/{rid}/config")
    assert r_cfg.status_code == 200
    assert r_cfg.json()["cfg"]["landmask"] == "process"
    assert client.get("/api/jobs/doesnotexist/config").status_code == 404
    client.post("/api/jobs/cancel", json={})


def test_storage_cleanup_and_diagnostics_bundle_excludes_credentials(client, tmp_path, monkeypatch):
    import io as _io
    import json as _json
    import zipfile as _zf

    (server.CONFIG_DIR / ".netrc").write_text("machine urs.earthdata.nasa.gov login myuser password SUPERSECRET")
    (server.CONFIG_DIR / ".cdsapirc").write_text("url: https://cds/api\nkey: SUPERSECRETKEY\n")
    (job_runner.RUN_DIR).mkdir(parents=True, exist_ok=True)
    (job_runner.RUN_DIR / "sample123.log").write_text(
        "The NASA Earthdata login failed.\npassword=LEAKED_PW\n"
    )
    (job_runner.RUN_DIR / "sample123.cfg.json").write_text('{"input": "A.nc"}')

    custom_aux_log = tmp_path / "monkey_auxdata.log"
    custom_aux_log.write_text("aux download ok\n")
    monkeypatch.setattr(aux_job, "LOG", custom_aux_log)

    custom_jobs_log = tmp_path / "monkey_jobs.log"
    custom_jobs_log.write_text('{"run_id": "sample123", "result": "ok"}\n')
    monkeypatch.setattr(job_runner, "JOBS_LOG", custom_jobs_log)

    # Enqueue a live job so its run_id and batch_*.json are protected during cleanup
    (server.INPUT_DIR / "LIVE.nc").write_bytes(b"x")
    r_enq = client.post(
        "/api/jobs/enqueue",
        json={"mode": "serial", "max_workers": 1, "jobs": [{"input": "LIVE.nc"}]},
    )
    assert r_enq.status_code == 200
    live_rid = r_enq.json()["state"]["active"][0]["run_id"]
    live_bid = r_enq.json()["batch_id"]

    r_sum = client.get("/api/storage/summary")
    assert r_sum.status_code == 200
    assert "run_logs" in r_sum.json()

    r_diag = client.get("/api/diagnostics/bundle")
    assert r_diag.status_code == 200
    assert r_diag.headers["content-type"] == "application/zip"
    with _zf.ZipFile(_io.BytesIO(r_diag.content)) as zf:
        names = zf.namelist()
        assert "diagnostics.json" in names
        assert "auxdata.log" in names
        assert "jobs_log.jsonl" in names
        assert "runs/sample123.log" in names
        assert not any(".netrc" in n or ".cdsapirc" in n for n in names)
        raw_all = b"".join(zf.read(n) for n in names)
        assert b"SUPERSECRET" not in raw_all
        assert b"LEAKED_PW" not in raw_all
        assert b"myuser" not in raw_all
        assert b"Earthdata login failed" in zf.read("runs/sample123.log")
        diag = _json.loads(zf.read("diagnostics.json"))
        assert diag["setup"]["credentials"]["earthdata_login"] == "<redacted>"

    r_clean = client.post("/api/storage/cleanup", json={"targets": ["run_logs"]})
    assert r_clean.status_code == 200
    assert r_clean.json()["deleted_files"] >= 2
    assert not (job_runner.RUN_DIR / "sample123.log").exists()
    assert (job_runner.RUN_DIR / f"{live_rid}.cfg.json").is_file()
    assert (job_runner.RUN_DIR / f"batch_{live_bid}.json").is_file()
    client.post("/api/jobs/cancel", json={})


def test_quicklook_flags_and_geotiff_endpoints(client, monkeypatch):
    out_nc = server.OUTPUT_DIR / "scene.polymer.nc"
    out_nc.write_bytes(b"NC-MOCK")

    def fake_flags(src, out_png, flag=None):
        Path_out = server.Path(out_png)
        Path_out.write_bytes(b"\x89PNG\r\n\x1a\nFAKE")
        return f"Flags ({flag or 'summary'})"

    def fake_geotiff(src, out_tif, var=None):
        server.Path(out_tif).write_bytes(b"II*\x00FAKE-TIFF")
        return var or "RGB"

    monkeypatch.setattr(server.quicklook, "make_flags_png", fake_flags)
    monkeypatch.setattr(server.quicklook, "export_geotiff", fake_geotiff)

    r_flag = client.get("/api/outputs/scene.polymer.nc/flags-preview", params={"flag": "LAND"})
    assert r_flag.status_code == 200
    assert r_flag.headers["content-type"] == "image/png"
    assert "LAND" in r_flag.headers["x-preview-caption"]

    seen_calls = []

    def fake_preview_north(src, out_png, var=None, north_up=False):
        seen_calls.append(("preview", var, north_up))
        server.Path(out_png).write_bytes(b"\x89PNG\r\n\x1a\nFAKE")
        return f"Preview ({var or 'auto'}, north_up={north_up})"

    def fake_flags_north(src, out_png, flag=None, north_up=False):
        seen_calls.append(("flags", flag, north_up))
        server.Path(out_png).write_bytes(b"\x89PNG\r\n\x1a\nFAKE")
        return f"Flags ({flag or 'summary'}, north_up={north_up})"

    monkeypatch.setattr(server.quicklook, "make_png", fake_preview_north)
    monkeypatch.setattr(server.quicklook, "make_flags_png", fake_flags_north)

    r_p_nu = client.get("/api/outputs/scene.polymer.nc/preview", params={"var": "logchl", "north_up": "true"})
    assert r_p_nu.status_code == 200
    r_f_nu = client.get("/api/outputs/scene.polymer.nc/flags-preview", params={"north_up": "true"})
    assert r_f_nu.status_code == 200
    assert seen_calls == [("preview", "logchl", True), ("flags", None, True)]

    r_tif = client.get("/api/outputs/scene.polymer.nc/geotiff", params={"var": "logchl"})
    assert r_tif.status_code == 200
    assert r_tif.headers["content-type"] == "image/tiff"
    assert "scene.polymer_logchl.tif" in r_tif.headers["content-disposition"]

    r_inj = client.get(
        "/api/outputs/scene.polymer.nc/geotiff",
        params={"var": 'logchl";evil="1\r\nX-Evil: yes'},
    )
    assert r_inj.status_code == 200
    cd = r_inj.headers["content-disposition"]
    assert cd.startswith('attachment; filename="') and cd.endswith('.tif"')
    assert cd.count('"') == 2
    assert "\r" not in cd and "\n" not in cd and ";" in cd.split("filename=")[0]


def test_root_serves_web_ui_with_cache_busted_assets(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "/static/app.js?v=" in r.text
    assert "/static/style.css?v=" in r.text
    assert "__ASSET_V__" not in r.text
    assert r.headers.get("cache-control") == "no-cache"

    assert 'type="module"' in r.text

    # The entry point and every module it imports, directly or not, are served.
    seen, todo, source = set(), ["/static/app.js"], ""
    while todo:
        url = todo.pop()
        if url in seen:
            continue
        seen.add(url)
        r_js = client.get(url)
        assert r_js.status_code == 200, url
        assert "javascript" in r_js.headers["content-type"], url
        assert r_js.headers.get("cache-control") == "no-cache", url
        source += r_js.text
        for target in re.findall(r'from "(\.[^"]+)";', r_js.text):
            todo.append(posixpath.normpath(posixpath.join(posixpath.dirname(url), target)))
    assert len(seen) > 20
    assert "buildJobsPayload" in source
    assert "/api/jobs/enqueue" in source

    r_css = client.get("/static/style.css")
    assert r_css.status_code == 200
    assert '[data-theme="dark"]' in r_css.text

    # Old /beta bookmarks are redirected to the (now default) interface.
    for path in ("/beta", "/beta/"):
        r_old = client.get(path, follow_redirects=False)
        assert r_old.status_code == 308
        assert r_old.headers["location"] == "/"

    # The page is behind the same DNS-rebinding guard as the API.
    assert client.get("/", headers={"Host": "evil.example.com"}).status_code == 403


def test_open_folder_endpoint_acks_timeout_and_traversal(client, monkeypatch):
    import json as _json
    import threading as _threading
    import time as _time

    monkeypatch.setenv("POLYMER_HOST_DIR", "/host/data")
    monkeypatch.setattr(server, "_open_folder_poll_interval", lambda: 0.02)

    # 1. Timeout when no launcher responds; request file must be cleaned up.
    monkeypatch.setattr(server, "_open_folder_wait_seconds", lambda: 0.08)
    r_none = client.post("/api/folders/open", json={"kind": "input"})
    assert r_none.status_code == 200
    assert r_none.json() == {
        "ok": False,
        "opened": False,
        "reason": "no_launcher",
        "host_path": "/host/data/input",
    }
    assert not server._open_folder_req_path().exists()

    # 2. Launcher acknowledges a valid subfolder open request.
    (server.OUTPUT_DIR / "campaign_b").mkdir(exist_ok=True)
    monkeypatch.setattr(server, "_open_folder_wait_seconds", lambda: 1.5)
    seen_req = {}

    def fake_launcher():
        req_p = server._open_folder_req_path()
        ack_p = server._open_folder_ack_path()
        for _ in range(100):
            if req_p.is_file():
                payload = _json.loads(req_p.read_text(encoding="utf-8"))
                seen_req.update(payload)
                req_p.unlink(missing_ok=True)
                ack_p.write_text(_json.dumps({"id": payload["id"], "ok": True}), encoding="utf-8")
                return
            _time.sleep(0.01)

    th = _threading.Thread(target=fake_launcher, daemon=True)
    th.start()
    r_ok = client.post("/api/folders/open", json={"kind": "output", "sub": "campaign_b"})
    th.join(timeout=2)
    assert r_ok.status_code == 200
    assert r_ok.json() == {
        "ok": True,
        "opened": True,
        "host_path": "/host/data/output/campaign_b",
    }
    assert seen_req["kind"] == "output" and seen_req["sub"] == "campaign_b"

    # 3. Traversal and invalid inputs are rejected.
    assert client.post("/api/folders/open", json={"kind": "input", "sub": "../config"}).status_code == 400
    assert client.post("/api/folders/open", json={"kind": "config", "sub": "profiles"}).status_code == 400
    assert client.post("/api/folders/open", json={"kind": "etc"}).status_code == 422


def test_csrf_origin_and_sec_fetch_guard_blocks_cross_site_mutations(client):
    assert client.post(
        "/api/licence/accept",
        headers={"Origin": "https://evil.example"},
    ).status_code == 403
    assert client.post(
        "/api/licence/accept",
        headers={"Origin": "null"},
    ).status_code == 403
    assert client.post(
        "/api/licence/accept",
        headers={"Referer": "https://evil.example/page"},
    ).status_code == 403
    assert client.post(
        "/api/licence/accept",
        headers={"Sec-Fetch-Site": "cross-site"},
    ).status_code == 403
    assert client.get("/api/health", headers={"Host": ""}).status_code == 403

    # Same-origin localhost request is allowed.
    ok = client.post(
        "/api/licence/accept",
        headers={"Origin": "http://localhost:8501", "Sec-Fetch-Site": "same-origin"},
    )
    assert ok.status_code == 200


def test_default_format_netcdf4_and_envi_outputs(client, monkeypatch):
    import io
    import zipfile
    import params_schema

    assert params_schema.OUTPUT_FORMATS[0] == "netcdf4"

    (server.INPUT_DIR / "S3A_OL_1_EFR.SEN3").mkdir()
    r_default = client.post(
        "/api/jobs/enqueue",
        json={"mode": "serial", "max_workers": 1, "jobs": [{"input": "S3A_OL_1_EFR.SEN3"}]},
    )
    assert r_default.status_code == 200
    rid_def = r_default.json()["state"]["active"][0]["run_id"]
    cfg_def = client.get(f"/api/jobs/{rid_def}/config").json()["cfg"]
    assert cfg_def["fmt"] == "netcdf4"
    assert cfg_def["export_envi"] is False

    r_enq = client.post(
        "/api/jobs/enqueue",
        json={"mode": "serial", "max_workers": 1, "jobs": [{"input": "S3A_OL_1_EFR.SEN3", "export_envi": True}]},
    )
    assert r_enq.status_code == 200
    st_enq = r_enq.json()["state"]
    rid = (st_enq["queue"] or st_enq["active"])[-1]["run_id"]
    cfg = client.get(f"/api/jobs/{rid}/config").json()["cfg"]
    assert cfg["export_envi"] is True

    # Companion .envi + .hdr is surfaced on /api/outputs and downloadable as a zip or individual files.
    nc = server.OUTPUT_DIR / "scene.polymer.nc"
    envi_bin = server.OUTPUT_DIR / "scene.polymer.envi"
    envi_hdr = server.OUTPUT_DIR / "scene.polymer.hdr"
    envi_aux = server.OUTPUT_DIR / "scene.polymer.envi.aux.xml"
    nc.write_bytes(b"nc")
    envi_bin.write_bytes(b"ENVI-BIN")
    envi_hdr.write_text("ENVI\n", encoding="utf-8")
    envi_aux.write_text("<PAMDataset />\n", encoding="utf-8")

    files = client.get("/api/outputs").json()["files"]
    assert len(files) == 1
    assert files[0]["name"] == "scene.polymer.nc"
    assert files[0]["envi_file"] == "scene.polymer.envi"
    assert files[0]["envi_hdr_file"] == "scene.polymer.hdr"

    dl_bin = client.get("/api/outputs/scene.polymer.envi/download")
    assert dl_bin.status_code == 200
    assert dl_bin.content == b"ENVI-BIN"

    dl_hdr = client.get("/api/outputs/scene.polymer.hdr/download")
    assert dl_hdr.status_code == 200
    assert dl_hdr.content == b"ENVI\n"

    # The second cube, when the header names it, goes in the same archive.
    extra_bin = server.OUTPUT_DIR / "scene.polymer_extra.envi"
    extra_hdr = server.OUTPUT_DIR / "scene.polymer_extra.hdr"
    extra_bin.write_bytes(b"X" * 20000)
    extra_hdr.write_text("ENVI\n", encoding="utf-8")
    envi_hdr.write_text("ENVI\ndescription = {in scene.polymer_extra.envi}\n", encoding="utf-8")
    listed = client.get("/api/outputs").json()["files"]
    assert len(listed) == 1 and listed[0]["envi_size_mb"] >= 0.02
    with zipfile.ZipFile(io.BytesIO(client.get("/api/outputs/scene.polymer.nc/envi").content)) as zf:
        assert {"scene.polymer_extra.envi", "scene.polymer_extra.hdr"} <= set(zf.namelist())
    extra_bin.unlink()
    assert client.get("/api/outputs").json()["files"][0]["envi_file"] == ""
    extra_hdr.unlink()
    envi_hdr.write_text("ENVI\n", encoding="utf-8")

    zip_resp = client.get("/api/outputs/scene.polymer.nc/envi")
    assert zip_resp.status_code == 200
    assert zip_resp.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
        assert sorted(zf.namelist()) == [
            "scene.polymer.envi",
            "scene.polymer.envi.aux.xml",
            "scene.polymer.hdr",
        ]
        assert zf.read("scene.polymer.envi") == b"ENVI-BIN"

    # Stale companion ENVI older than a re-generated .nc must not be advertised as fresh.
    import os as _os

    _os.utime(envi_bin, (1000, 1000))
    stale_files = client.get("/api/outputs").json()["files"]
    assert stale_files[0]["envi_file"] == ""
    assert stale_files[0]["envi_size_mb"] is None

    # Without companion files, /envi generates on-demand via quicklook.export_envi.
    envi_bin.unlink()
    envi_hdr.unlink()
    envi_aux.unlink()
    seen = []

    def fake_export_envi(src, dst):
        from pathlib import Path

        seen.append((src, dst))
        bp = Path(dst)
        hp = bp.with_suffix(".hdr")
        bp.write_bytes(b"GEN-ENVI")
        hp.write_text("ENVI\nsamples = 1\n", encoding="utf-8")
        return bp, hp, ["Rw443"]

    monkeypatch.setattr(server.quicklook, "export_envi", fake_export_envi)
    gen_resp = client.get("/api/outputs/scene.polymer.nc/envi")
    assert gen_resp.status_code == 200
    assert len(seen) == 1
    with zipfile.ZipFile(io.BytesIO(gen_resp.content)) as zf:
        assert sorted(zf.namelist()) == ["scene.polymer.envi", "scene.polymer.hdr"]
        assert zf.read("scene.polymer.envi") == b"GEN-ENVI"


def test_resource_settings_validation_and_job_caps(client, monkeypatch):
    import job_runner

    monkeypatch.setattr(
        job_runner,
        "system_resources",
        lambda: {"cpu_count": 6, "mem_total_mb": 8192, "mem_available_mb": 6000, "mem_total_gb": 8.0},
    )

    boot = client.get("/api/bootstrap").json()
    assert boot["resource_settings"]["hw_cpus"] == 6
    assert boot["resource_settings"]["hw_ram_gb"] == 8.0
    assert boot["resource_settings"]["default_multiprocessing"] == 2

    # Exceeding available CPU cores, RAM, or usable cores for multiprocessing must fail with 400.
    assert client.post("/api/settings/resources", json={"max_cores": 7}).status_code == 400
    assert client.post("/api/settings/resources", json={"max_ram_gb": 9.0}).status_code == 400
    assert client.post("/api/settings/resources", json={"max_cores": 3, "default_multiprocessing": 4}).status_code == 400

    ok = client.post(
        "/api/settings/resources",
        json={"max_cores": 4, "max_ram_gb": 6.5, "default_multiprocessing": 3},
    )
    assert ok.status_code == 200
    rs = ok.json()["resource_settings"]
    assert rs["max_cores"] == 4
    assert rs["max_ram_gb"] == 6.5
    assert rs["default_multiprocessing"] == 3

    cfg = server._build_job_cfg({"input": "scene.SEN3"})
    assert cfg["max_cores"] == 4
    assert cfg["max_ram_gb"] == 6.5
    assert cfg["polymer_kwargs"]["multiprocessing"] == 3

    # Explicit multiprocessing exceeding max_cores is capped.
    cfg_capped = server._build_job_cfg({"input": "scene.SEN3", "polymer_kwargs": {"multiprocessing": 16}})
    assert cfg_capped["polymer_kwargs"]["multiprocessing"] == 4


def test_preflight_and_enqueue_enforce_disk_space_and_return_ram_estimate(client, monkeypatch):
    s2 = server.INPUT_DIR / "S2A_MSIL1C_2024.SAFE"
    s2.mkdir(exist_ok=True)
    (s2 / "tile.jp2").write_bytes(b"x" * 2048)

    r_in = client.get("/api/inputs")
    assert r_in.status_code == 200
    in_body = r_in.json()
    assert "input_free_space_mb" in in_body and "output_free_space_mb" in in_body
    assert any(p["name"] == "S2A_MSIL1C_2024.SAFE" and "size_mb" in p for p in in_body["products"])

    # Simulate low output disk space (< 250 MB safety margin).
    monkeypatch.setattr(
        status,
        "disk_spaces",
        lambda: {"input_free_mb": 5000.0, "output_free_mb": 120.0, "data_free_mb": 5000.0},
    )
    r_pf = client.post(
        "/api/jobs/preflight",
        json={"jobs": [{"input": "S2A_MSIL1C_2024.SAFE", "sensor": "MSI", "resolution": "10"}]},
    )
    assert r_pf.status_code == 200
    pf = r_pf.json()
    assert pf["disk_ok"] is False
    assert pf["disk_out_ok"] is False
    assert pf["ok"] is False
    assert pf["ram_estimate"]["estimated_gb"] > 1.0

    r_enq = client.post(
        "/api/jobs/enqueue",
        json={"mode": "serial", "max_workers": 1, "jobs": [{"input": "S2A_MSIL1C_2024.SAFE"}]},
    )
    assert r_enq.status_code == 400
    assert "Insufficient free disk space" in r_enq.json()["detail"]

    # Shared output/data volume must enforce combined requirement even with >1 MB drift.
    spaces_shared = {
        "input_free_mb": 5000.0,
        "output_free_mb": 410.0,
        "data_free_mb": 415.0,
        "shared_output_data": True,
    }
    disk_batch = {
        "estimated_output_mb": 25.0,
        "cache_mb": 150.0,
        "safety_margin_mb": 250.0,
        "required_output_mb": 275.0,
        "required_data_mb": 400.0,
    }
    assert server._effective_output_required_mb(spaces_shared, disk_batch) == 425.0


def test_benchmark_endpoints_and_apply(client, monkeypatch):
    import benchmark

    monkeypatch.setattr(
        job_runner,
        "system_resources",
        lambda: {"cpu_count": 6, "mem_total_mb": 16384, "mem_available_mb": 12000, "mem_total_gb": 16.0},
    )

    assert client.get("/api/settings/benchmark").json() == {"benchmark": None}
    assert client.post("/api/settings/benchmark/apply").status_code == 404

    sample_payload = {
        "schema_version": 1,
        "timestamp": "2026-12-09T12:00:00+00:00",
        "duration_s": 1.2,
        "engine": "numpy_kernel",
        "system": {"arch": "arm64", "cpu_count": 6, "mem_total_mb": 16384, "mem_total_gb": 16.0},
        "compute": {
            "single_core_s": 0.25,
            "single_core_kpix_s": 120.0,
            "peak_speedup": 4.2,
            "peak_workers": 6,
            "measured_worker_mb": 65.0,
            "scaling": [{"workers": 1, "elapsed_s": 0.25, "speedup": 1.0, "efficiency": 1.0}],
        },
        "disk": {"skipped": False, "write_mb_s": 350.0, "read_mb_s": 900.0, "slow": False},
        "recommendation": {
            "max_cores": 5,
            "max_ram_gb": 16.0,
            "default_multiprocessing": 4,
            "single_scene": {"standard_mp": 4, "heavy_mp": 3},
            "parallel_batch": {"max_workers": 2, "multiprocessing_per_job": 2},
            "notes": [{"code": "optimal", "severity": "ok", "params": {"std_mp": 4}}],
        },
        "stale": False,
    }

    def fake_run():
        with job_runner._Lock():
            job_runner.RUN_DIR.mkdir(parents=True, exist_ok=True)
            job_runner._write_json(job_runner.RUN_DIR / "benchmark.json", sample_payload)
        return sample_payload

    monkeypatch.setattr(benchmark, "run_benchmark", fake_run)

    r_run = client.post("/api/settings/benchmark/run")
    assert r_run.status_code == 200
    assert r_run.json()["benchmark"]["recommendation"]["default_multiprocessing"] == 4

    boot = client.get("/api/bootstrap").json()
    assert boot["benchmark"]["recommendation"]["max_cores"] == 5

    r_apply = client.post("/api/settings/benchmark/apply")
    assert r_apply.status_code == 200
    rs = r_apply.json()["resource_settings"]
    assert rs["max_cores"] == 5
    assert rs["max_ram_gb"] == 16.0
    assert rs["default_multiprocessing"] == 4
    assert r_apply.json()["jobs"]["max_workers"] == 2

    # If Docker CPU/RAM limits are lowered after the benchmark (stale recommendation),
    # applying must clamp cleanly to current hardware instead of failing with HTTP 400.
    monkeypatch.setattr(
        job_runner,
        "system_resources",
        lambda: {"cpu_count": 3, "mem_total_mb": 8192, "mem_available_mb": 6000, "mem_total_gb": 8.0},
    )
    r_apply_stale = client.post("/api/settings/benchmark/apply")
    assert r_apply_stale.status_code == 200
    rs_stale = r_apply_stale.json()["resource_settings"]
    assert rs_stale["max_cores"] == 3
    assert rs_stale["max_ram_gb"] == 8.0
    assert rs_stale["default_multiprocessing"] == 3

    # Busy lock returns 409 Conflict for both benchmark start and job enqueue.
    def raise_busy():
        raise benchmark.BenchmarkBusyError("Benchmark already in progress")

    monkeypatch.setattr(benchmark, "run_benchmark", raise_busy)
    assert client.post("/api/settings/benchmark/run").status_code == 409

    monkeypatch.setattr(benchmark, "is_running", lambda: True)
    r_enq_busy = client.post(
        "/api/jobs/enqueue",
        json={"mode": "serial", "max_workers": 1, "jobs": [{"input": "S2A_MSIL1C_2024.SAFE"}]},
    )
    assert r_enq_busy.status_code == 409


def test_guard_rejects_loose_host_foreign_port_and_cross_site_reads(client):
    for host in ("testserver", "localhost:evil.com", "[::1]junk", "localhost:99999"):
        assert client.get("/api/health", headers={"Host": host}).status_code == 403, host
    other_port = client.post("/api/auxdata/cancel", headers={"Origin": "http://localhost:3000"})
    assert other_port.status_code == 403
    for site in ("cross-site", "same-site"):
        resp = client.get("/api/update", headers={"Sec-Fetch-Site": site})
        assert resp.status_code == 403, site
    ok = client.get("/api/health", headers={"Sec-Fetch-Site": "same-origin"})
    assert ok.status_code == 200 and ok.headers["x-content-type-options"] == "nosniff"


def test_output_companion_symlink_is_never_served(client, tmp_path):
    secret = tmp_path / "secret.key"
    secret.write_text("TOPSECRET")
    out = server.OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    (out / "scene.nc").write_bytes(b"not-really-netcdf")
    (out / "scene.tif").symlink_to(secret)
    assert server._safe_companion(out / "scene.tif") is None
    resp = client.get("/api/outputs/scene.nc/geotiff?all_bands=true")
    assert b"TOPSECRET" not in resp.content


def test_export_is_refused_when_it_cannot_fit(client, monkeypatch):
    server.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (server.OUTPUT_DIR / "big.nc").write_bytes(b"x")
    monkeypatch.setattr(server.quicklook, "estimate_export_bytes", lambda *a: 10**12)
    monkeypatch.setattr(server.status, "free_space_mb", lambda *a: 100.0)
    for url in ("/api/outputs/big.nc/geotiff", "/api/outputs/big.nc/envi"):
        resp = client.get(url)
        assert resp.status_code == 507 and "MB" in resp.json()["detail"], url


def test_ready_envi_only_needs_room_for_the_zip(client, monkeypatch):
    server.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (server.OUTPUT_DIR / "big.nc").write_bytes(b"x")
    (server.OUTPUT_DIR / "big.envi").write_bytes(b"ENVI-BIN")
    hdr = server.OUTPUT_DIR / "big.hdr"
    hdr.write_text("ENVI\n", encoding="utf-8")
    monkeypatch.setattr(server.quicklook, "estimate_export_bytes", lambda *a: 10**12)
    monkeypatch.setattr(server.status, "free_space_mb", lambda *a: 10_000.0)
    assert client.get("/api/outputs/big.nc/envi").status_code == 200
    # Written in sensor geometry by an earlier version: it has to be made again.
    hdr.write_text("ENVI\ngeo points = {1, 1, 45, 10}\n", encoding="utf-8")
    assert client.get("/api/outputs/big.nc/envi").status_code == 507


def test_open_tabs_share_one_status_reading(client, monkeypatch):
    calls = []
    monkeypatch.setattr(server.job_runner, "poll", lambda: calls.append(1))
    server._invalidate_stream_snapshot()
    server._collect_stream_snapshot(None)
    server._collect_stream_snapshot(None)
    assert len(calls) == 1
    client.post("/api/jobs/cancel", json={})  # any change drops the shared copy
    server._collect_stream_snapshot(None)
    assert len(calls) == 2


def test_upload_inputs_saves_the_file_and_lists_it(client):
    body = b"data" * 700_000  # several chunks
    resp = client.post("/api/inputs/upload?name=my%20scene.nc", content=body)
    assert resp.status_code == 200
    assert (server.INPUT_DIR / "my scene.nc").read_bytes() == body
    assert resp.json()["messages"] == ["saved: my scene.nc"]
    assert [p["name"] for p in resp.json()["inputs"]["products"]] == ["my scene.nc"]
    assert client.post("/api/inputs/upload", content=b"x").status_code == 422
    other_site = {"origin": "https://evil.example"}
    assert client.post("/api/inputs/upload?name=b.nc", content=b"x", headers=other_site).status_code == 403
    assert not (server.INPUT_DIR / "b.nc").exists()


def test_job_stream_sends_the_queue_state(client, monkeypatch):
    real = server._collect_stream_snapshot

    def once(batch_id):
        monkeypatch.setattr(server, "_shutting_down", True)  # ends the stream
        return real(batch_id)

    monkeypatch.setattr(server, "_collect_stream_snapshot", once)
    resp = client.get("/api/jobs/stream")
    assert resp.headers["content-type"].startswith("text/event-stream")
    event = json.loads(resp.text.split("data: ", 1)[1].split("\n", 1)[0])
    assert "jobs" in event and "aux_job" in event
    assert client.get("/api/jobs/stream?batch_id=../x").status_code == 400


def test_job_log_route_returns_the_tail(client, monkeypatch):
    monkeypatch.setattr(server.job_runner, "get_log", lambda run_id, tail: f"{run_id}:{tail}")
    assert client.get("/api/jobs/abc/log?tail=20").json() == {"run_id": "abc", "log": "abc:20"}
    assert client.get("/api/jobs/abc/log?tail=1").status_code == 422


def test_credential_test_routes_report_the_verdict(client, monkeypatch):
    monkeypatch.setattr(server.cred, "test_earthdata", lambda *a, **k: ("ok", "fine"))
    monkeypatch.setattr(server.cred, "test_cds", lambda *a, **k: ("bad", "wrong key"))
    nasa = client.post("/api/credentials/nasa/test", json={"mode": "password", "login": "u", "password": "p"})
    assert nasa.json() == {"verdict": "ok", "message": "fine"}
    cds = client.post("/api/credentials/cds/test", json={"key": "abc"})
    assert cds.json()["verdict"] == "bad"
    assert client.post("/api/credentials/nasa/test", json={"mode": "password"}).status_code == 400


def test_auxdata_routes_drive_the_download(client, monkeypatch):
    calls = []
    for name in ("start", "cancel", "clear"):
        monkeypatch.setattr(server.aux_job, name, lambda n=name: calls.append(n) or True)
    for name in ("start", "cancel", "clear"):
        assert client.post(f"/api/auxdata/{name}").status_code == 200
    assert calls == ["start", "cancel", "clear"]


def test_small_setting_routes(client, monkeypatch):
    assert client.post("/api/setup/skip-creds").json()["ok"] is True
    assert server.SKIP_CREDS_FLAG.exists()
    assert client.post("/api/lang", json={"lang": "it"}).status_code == 200
    assert client.post("/api/lang", json={"lang": "xx"}).status_code == 400
    assert client.post("/api/jobs/settings", json={"max_workers": 2}).json()["max_workers"] == 2
    assert client.get("/api/jobs/state").status_code == 200
    assert "problems" in client.get("/api/auxdata/status").json()
    chime = client.get("/api/chime.wav")
    assert chime.status_code == 200 and chime.content[:4] == b"RIFF"
    assert client.post("/api/jobs/rerun-failed/no-such-batch").status_code == 404
