"""API and security tests for the FastAPI server."""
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

    monkeypatch.setattr(status, "INPUT_DIR", inp_dir)
    monkeypatch.setattr(status, "OUTPUT_DIR", out_dir)
    monkeypatch.setattr(status, "CONFIG_DIR", cfg_dir)
    monkeypatch.setattr(status, "WORKDIRS_FILE", cfg_dir / "dirs.env")
    monkeypatch.setattr(status, "AUXDATA_DIR", aux_dir / "static")

    monkeypatch.setattr(uploads, "INPUT_DIR", inp_dir)
    monkeypatch.setattr(i18n, "_LANG_FILE", cfg_dir / ".polymer_lang")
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

    with TestClient(server.app) as c:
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
    assert resp.json() == {"ok": True, "quit_docker_desktop": True}
    assert scheduled == [True]

    flag = server._shutdown_flag_path()
    assert flag.is_file()
    data = _json.loads(flag.read_text(encoding="utf-8"))
    assert data["quit_docker_desktop"] is True
