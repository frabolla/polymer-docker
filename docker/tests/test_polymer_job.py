"""Pure-Python helpers in polymer_job (no Polymer import needed)."""
import sys
import threading
import types
from pathlib import Path

import pytest

import polymer_job as pj


def _cfg(name, sensor="auto", **extra):
    return {"input": f"/data/input/{name}", "sensor": sensor, **extra}


def test_resolve_sensor_autocorrects_prisma():
    assert pj.resolve_sensor(_cfg("PRS_L1_STD_OFFL_x.he5")) == "prisma"
    assert pj.resolve_sensor(_cfg("PRS_L2C_STD_x.he5")) == "prisma"
    assert pj.resolve_sensor(_cfg("S3A_OL_1_EFR.SEN3")) == "auto"
    assert pj.resolve_sensor(_cfg("whatever.nc", sensor="OLCI")) == "olci"


def test_resolve_sensor_detects_v5_and_new_sensors():
    assert pj.resolve_sensor(_cfg("PACE_OCI.20240401T120000.L1B.nc")) == "pace_oci"
    assert pj.resolve_sensor(_cfg("pace_oci_test.nc")) == "pace_oci"
    assert pj.resolve_sensor(_cfg("HYPSO1_20240101_l1b.nc")) == "hypso"
    assert pj.resolve_sensor(_cfg("scene_hypso_capture.nc")) == "hypso"
    assert pj.resolve_sensor(_cfg("ENMAP01-____L1B-DT0000001_20240101.ZIP")) == "enmap"
    assert pj.resolve_sensor(_cfg("GC1SG1_202401010101A00000_L1B_SGLIQ_2000.h5")) == "sgli"
    assert pj.resolve_sensor(_cfg("VE_VM01_VSC_L1VALD_SITE_20240101")) == "venus"
    assert pj.resolve_sensor(_cfg("SEAHAWK1_HAWKEYE.20240101T100000.L1A.nc")) == "hawkeye"


def test_resolve_api_routing():
    # Polymer v5.0.0: 'auto' defaults to v5 for all supported sensors.
    assert pj.resolve_api(_cfg("PACE_OCI.20240401.nc")) == "v5"
    assert pj.resolve_api(_cfg("HYPSO1_scene.nc")) == "v5"
    assert pj.resolve_api(_cfg("ENMAP01_L1B_scene")) == "v5"
    assert pj.resolve_api(_cfg("GC1SG1_20240101_L1B.h5")) == "v5"
    assert pj.resolve_api(_cfg("VE_VM01_VSC_L1VALD_SITE")) == "v5"
    assert pj.resolve_api(_cfg("SEAHAWK1_HAWKEYE.L1A.nc")) == "v5"
    assert pj.resolve_api(_cfg("S3A_OL_1_EFR.SEN3", sensor="OLCI")) == "v5"
    assert pj.resolve_api(_cfg("S3A_OL_1_EFR.SEN3", sensor="OLCI", api="auto")) == "v5"
    assert pj.resolve_api(_cfg("S3A_OL_1_EFR.SEN3", sensor="OLCI", api="v4")) == "v4"
    assert pj.resolve_api(_cfg("S2A_MSIL1C_2024.SAFE", sensor="MSI")) == "v5"
    # Automatic fallback to v4 for v4-only inputs/options:
    assert pj.resolve_api(_cfg("extract.csv", sensor="OLCI")) == "v4"
    assert pj.resolve_api(_cfg("subset_olci.nc", sensor="OLCI")) == "v4"
    assert pj.resolve_api(_cfg("S3A_OL_1_EFR.SEN3", sensor="OLCI", fmt="hdf4")) == "v4"
    assert pj.resolve_api(_cfg("S3A_OL_1_EFR.SEN3", sensor="OLCI", output_name="out.hdf")) == "v4"
    assert pj.resolve_api(_cfg("S2A_MSIL1C.SAFE", sensor="MSI", ancillary="ECMWFT")) == "v4"
    assert pj.resolve_api(_cfg("S3A_OL_1_EFR.SEN3", sensor="OLCI", external_mask_path="m.npy")) == "v4"
    assert pj.resolve_api(_cfg("S3A_OL_1_EFR.SEN3", sensor="OLCI", custom_mask_regions=[{"sline": 0, "eline": 5}])) == "v4"
    assert pj.resolve_api(_cfg("S3A_OL_1_EFR.SEN3", sensor="OLCI", polymer_kwargs={"v4_dataset_preset": "all"})) == "v4"


def test_preflight_api_sensor_compatibility(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: "nasa")
    monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: True)

    for fname, sensor in (
        ("PACE_OCI_test.nc", "PACE_OCI"),
        ("HYPSO_test.nc", "HYPSO"),
        ("ENMAP01_test", "ENMAP"),
        ("GC1SG1_test.h5", "SGLI"),
        ("VE_VM01_test", "VENUS"),
        ("SEAHAWK1_HAWKEYE_test.nc", "HAWKEYE"),
    ):
        p = tmp_path / fname
        p.write_bytes(b"x")
        err = pj._preflight({"input": str(p), "sensor": sensor, "api": "v4"})
        assert err and "v5" in err, sensor
        assert pj._preflight({"input": str(p), "sensor": sensor, "api": "v5", "ancillary": "NASA"}) is None

    # PRISMA and MSI are now supported in Polymer v5.0.0!
    prisma = tmp_path / "PRS_L1_STD_OFFL_test.he5"
    prisma.write_bytes(b"x")
    (tmp_path / "PRS_L2C_STD_test.he5").write_bytes(b"x")
    assert pj._preflight({"input": str(prisma), "sensor": "PRISMA", "api": "v5", "ancillary": "NASA"}) is None

    msi = tmp_path / "S2A_MSIL1C.SAFE"
    msi.mkdir()
    assert pj._preflight({"input": str(msi), "sensor": "MSI", "api": "v5", "ancillary": "NASA"}) is None


def test_preflight_auto_v5_without_meteo_blocks_with_clear_message(tmp_path, monkeypatch):
    # UPG-02(b): "auto" stays on v5 without credentials and the job is blocked;
    # the message never suggests v4 as a generic remedy (v4 readers fall back to
    # NASA Earthdata too), only ECMWFT for MSI.
    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: None)
    monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: False)
    monkeypatch.setattr(pj, "_has_cds_credentials", lambda: False)
    msi = tmp_path / "S2A_MSIL1C_2024.SAFE"
    msi.mkdir()
    cfg_msi = {"input": str(msi), "sensor": "auto", "api": "auto", "ancillary": "none"}
    assert pj.resolve_api(cfg_msi) == "v5"
    err = pj._preflight(cfg_msi)
    assert err and "NASA" in err and "ERA5" in err and "ECMWFT" in err
    assert "switch API to v4" not in err

    l8 = tmp_path / "LC08_L1TP_190029_20240101_20240110_02_T1"
    l8.mkdir()
    err_l8 = pj._preflight({"input": str(l8), "sensor": "auto", "api": "auto", "ancillary": "auto"})
    assert err_l8 and "NASA" in err_l8 and "ECMWFT" not in err_l8

    # OLCI embeds meteo data: no block in v5.
    olci = tmp_path / "S3A_OL_1_EFR____2024.SEN3"
    olci.mkdir()
    assert pj._preflight({"input": str(olci), "sensor": "auto", "api": "auto", "ancillary": "none"}) is None


def test_preflight_missing_input(tmp_path):
    err = pj._preflight({"input": str(tmp_path / "nope.he5"), "sensor": "OLCI"})
    assert err and "not found" in err


def test_preflight_prisma_missing_l2c(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "_has_meteo_credentials", lambda: True)
    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: "nasa")
    l1 = tmp_path / "PRS_L1_STD_OFFL_20210101_20210101_0001.he5"
    l1.write_bytes(b"x")
    err = pj._preflight({"input": str(l1), "sensor": "auto", "api": "v4"})
    assert err and "L2C companion" in err

    (tmp_path / "PRS_L2C_STD_20210101_20210101_0001.he5").write_bytes(b"x")
    assert pj._preflight({"input": str(l1), "sensor": "auto", "api": "v4"}) is None
    assert pj._preflight({"input": str(l1), "sensor": "auto"}) is None


def test_preflight_prisma_needs_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "_has_meteo_credentials", lambda: False)
    l1 = tmp_path / "PRS_L1_STD_OFFL_a_b_0001.he5"
    l1.write_bytes(b"x")
    (tmp_path / "PRS_L2C_STD_a_b_0001.he5").write_bytes(b"x")
    err = pj._preflight({"input": str(l1), "sensor": "PRISMA"})
    assert err and ("Earthdata" in err or "CDS" in err)


def test_preflight_prisma_rejects_climatology_even_with_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "_has_meteo_credentials", lambda: True)
    l1 = tmp_path / "PRS_L1_STD_OFFL_a_b_0001.he5"
    l1.write_bytes(b"x")
    (tmp_path / "PRS_L2C_STD_a_b_0001.he5").write_bytes(b"x")
    err = pj._preflight({"input": str(l1), "sensor": "PRISMA", "ancillary": "none"})
    assert err and "climatologies" in err


def test_preflight_v5_rejects_hdf_and_external_masks(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: "nasa")  # v5 needs meteo
    inp = tmp_path / "input"
    inp.mkdir()
    pace = inp / "PACE_OCI_scene.nc"
    pace.write_bytes(b"x")
    mask = inp / "m.npy"
    mask.write_bytes(b"x")

    err_hdf = pj._preflight({
        "input": str(pace),
        "sensor": "PACE_OCI",
        "api": "v5",
        "output_name": "out.hdf",
    })
    assert err_hdf and "NetCDF" in err_hdf

    err_mask = pj._preflight({
        "input": str(pace),
        "sensor": "PACE_OCI",
        "api": "v5",
        "external_mask_path": "m.npy",
    })
    assert err_mask and "v4 only" in err_mask

    err_reg = pj._preflight({
        "input": str(pace),
        "sensor": "PACE_OCI",
        "api": "v5",
        "custom_mask_regions": [{"sline": 0, "eline": 10, "scol": 0, "ecol": 10}],
    })
    assert err_reg and "v4 only" in err_reg


def test_resolve_landmask_modes():
    assert pj._resolve_landmask({}) is pj._KEEP
    assert pj._resolve_landmask({"landmask": "mask"}) is pj._KEEP
    assert pj._resolve_landmask({"landmask": "process"}) is None
    assert pj._resolve_landmask({"landmask": "PROCESS"}) is None
    # backward-compatible aliases from the earlier naming
    assert pj._resolve_landmask({"landmask": "default"}) is pj._KEEP
    assert pj._resolve_landmask({"landmask": "none"}) is None


def test_apply_land_mode_sets_bitmask():
    from params_schema import BITMASK_INVALID_PROCESS_LAND

    pk: dict = {}
    pj.apply_land_mode({"landmask": "process"}, pk)
    assert pk["BITMASK_INVALID"] == BITMASK_INVALID_PROCESS_LAND

    pk = {}
    pj.apply_land_mode({"landmask": "gsw", "process_land": True}, pk)
    assert pk["BITMASK_INVALID"] == BITMASK_INVALID_PROCESS_LAND

    pk = {}
    pj.apply_land_mode({"landmask": "mask"}, pk)
    assert "BITMASK_INVALID" not in pk

    pk = {"BITMASK_INVALID": 0}  # a value from Advanced params wins
    pj.apply_land_mode({"landmask": "process"}, pk)
    assert pk["BITMASK_INVALID"] == 0


def test_build_v5_roi_empty_form_fields_mean_no_limit():
    assert pj.build_v5_roi({"sline": "", "eline": "", "scol": "", "ecol": ""}) is None
    assert pj.build_v5_roi({"sline": "", "eline": 10}) == {"y": slice(0, 10)}


def test_load_external_mask_netcdf_fillvalue_zero(tmp_path, monkeypatch):
    import pytest

    np = pytest.importorskip("numpy")
    xr = pytest.importorskip("xarray")
    pytest.importorskip("netCDF4")
    arr = np.zeros((3, 3), dtype="uint8")
    arr[1, 1] = 1
    ds = xr.Dataset({"mask": (("y", "x"), arr)})
    ds["mask"].encoding["_FillValue"] = 0
    (tmp_path / "masks").mkdir()
    ds.to_netcdf(tmp_path / "masks" / "m.nc")
    monkeypatch.setattr(pj, "_resolve_external_mask_path", lambda p: tmp_path / "masks" / "m.nc")
    loaded = pj.load_external_mask("m.nc")
    # Only the pixel set to 1 is masked: _FillValue=0 must not turn zeros into NaN.
    assert loaded.sum() == 1 and loaded[1, 1] == 1


def test_build_v5_roi():
    assert pj.build_v5_roi({}) is None
    assert pj.build_v5_roi({"sline": 0, "eline": -1, "scol": 0, "ecol": -1}) is None
    assert pj.build_v5_roi({"sline": 10, "eline": 200, "scol": 5, "ecol": 100}) == {
        "y": slice(10, 200),
        "x": slice(5, 100),
    }
    assert pj.build_v5_roi({"sline": 10, "eline": -1}) == {"y": slice(10, None)}
    assert pj.build_v5_roi({"scol": 0, "ecol": 50}) == {"x": slice(0, 50)}


def test_preflight_gsw_needs_dataset(tmp_path, monkeypatch):
    l1 = tmp_path / "scene.he5"
    l1.write_bytes(b"x")
    monkeypatch.setattr(pj, "GSW_DIR", tmp_path / "gsw")  # empty / missing is allowed (auto-downloaded)
    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: "nasa")

    assert pj._preflight({"input": str(l1), "sensor": "MSI", "landmask": "gsw"}) is None

    err_agg = pj._preflight({"input": str(l1), "sensor": "MSI", "landmask": "gsw", "gsw_agg": 3})
    assert err_agg and "power of 2" in err_agg

    err_thr = pj._preflight({"input": str(l1), "sensor": "MSI", "landmask": "gsw", "gsw_threshold": 150})
    assert err_thr and "between 0 and 100" in err_thr


def test_preflight_gsw_rejected_for_unsupported_sensor(tmp_path):
    l1 = tmp_path / "A2004181.L1C"
    l1.write_bytes(b"x")
    err = pj._preflight({"input": str(l1), "sensor": "MODIS", "api": "v4", "landmask": "gsw"})
    assert err and "does not support the GSW land mask" in err


def test_preflight_external_mask_validation(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "DATA_ROOT", tmp_path)
    inp = tmp_path / "input"
    inp.mkdir()
    l1 = inp / "S3A_OL_1_EFR.SEN3"
    l1.mkdir()

    err_missing = pj._preflight({
        "input": str(l1),
        "sensor": "OLCI",
        "external_mask_path": "missing_mask.nc",
    })
    assert err_missing and "External mask file not found" in err_missing

    err_trav_rel = pj._preflight({
        "input": str(l1),
        "sensor": "OLCI",
        "external_mask_path": "../../etc/passwd",
    })
    assert err_trav_rel and "/data/" in err_trav_rel

    err_trav_abs = pj._preflight({
        "input": str(l1),
        "sensor": "OLCI",
        "external_mask_path": "/etc/passwd",
    })
    assert err_trav_abs and "/data/" in err_trav_abs

    mask = inp / "my_mask.nc"
    mask.write_bytes(b"x")
    assert pj._preflight({
        "input": str(l1),
        "sensor": "OLCI",
        "external_mask_path": "my_mask.nc",
    }) is None


def test_humanize_error_known_cases():
    assert "Earthdata login failed" in pj._humanize_error(
        "wget ... Username/Password Authentication Failed"
    )
    assert "meteorological data" in pj._humanize_error(
        'File "/opt/polymer/polymer/ancillary.py", line 333\nTypeError: ... has no len()'
    )
    assert "sensor" in pj._humanize_error("Exception: Unable to detect sensor for file X")
    assert "auxiliary data" in pj._humanize_error(
        "FileNotFoundError: [Errno 2] No such file or directory: '/data/auxdata/static/generic/LUT.hdf'"
    )
    assert "out of memory" in pj._humanize_error("MemoryError")
    # unknown -> echoes the last line
    assert "boom" in pj._humanize_error("Traceback...\nRuntimeError: boom")


def test_humanize_error_era5_cases():
    assert "ERA5 data folder" in pj._humanize_error(
        'File ".../polymer/ancillary_era5.py", line 125\n'
        'Exception: Directory "/data/ancillary/ERA5" does not exist.'
        'Please create it for hosting ERA5 files.'
    )
    assert "licence" in pj._humanize_error(
        "ancillary_era5.py ...\nException: required licences not accepted: Terms "
        "and conditions have not been accepted"
    ).lower()
    assert "CDS key" in pj._humanize_error(
        "ancillary_era5.py ...\nHTTPError: 401 Client Error: Unauthorized"
    )
    msg_q = pj._humanize_error(
        "ancillary_era5.py ...\nrequests.exceptions.HTTPError: 400 Client Error: Bad Request\n"
        "The job has been rejected\n"
        "Maximum number queued requests for this dataset has been reached."
    )
    assert "already queued" in msg_q and "cds.climate.copernicus.eu/requests" in msg_q


def test_auto_ancillary_kind(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert pj._auto_ancillary_kind() is None
    (tmp_path / ".cdsapirc").write_text("url: https://cds/api\nkey: abc\n")
    assert pj._auto_ancillary_kind() == "era5"
    (tmp_path / ".netrc").write_text(
        "machine urs.earthdata.nasa.gov login a password b\n"
    )
    assert pj._auto_ancillary_kind() == "nasa"  # Earthdata wins when both exist


def test_auto_ancillary_recognizes_encrypted_nasa_token(tmp_path, monkeypatch):
    import credentials as cred

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(cred, "SECRET_KEY_PATH", tmp_path / "sec" / "cred.key")
    cred.write_earthdata_token("bearer-tok-123")
    assert pj._has_nasa_credentials() is True
    assert pj._auto_ancillary_kind() == "nasa"


def test_build_ancillary_none_and_unknown():
    assert pj.build_ancillary("none") is None
    try:
        pj.build_ancillary("bogus")
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("expected ValueError for an unknown source")


def test_safe_output_name_stays_in_output_folder():
    assert pj.safe_output_name("result.nc") == "result.nc"
    assert pj.safe_output_name("../config/.netrc") == "netrc"
    assert pj.safe_output_name("_jobs.log") == "jobs.log"
    assert pj.safe_output_name("_run") == "run"
    assert pj.safe_output_name("__.") == ""
    assert pj.safe_output_name("/etc/passwd") == "passwd"
    assert pj.safe_output_name("..\\..\\x.hdf") == "x.hdf"
    assert pj.safe_output_name("  ") == ""
    assert pj.safe_output_name("..") == ""


def test_preflight_refuses_overwriting_the_input(tmp_path):
    l1 = tmp_path / "S3A_OL_1_EFR.SEN3"
    l1.mkdir()
    cfg = {"input": str(l1), "sensor": "OLCI", "output_dir": str(tmp_path),
           "output_name": l1.name}
    assert "same as the input" in pj._preflight(cfg)


def test_preflight_chosen_ancillary_needs_its_account(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    l1 = tmp_path / "S3A_OL_1_EFR.SEN3"
    l1.mkdir()
    cfg = {"input": str(l1), "sensor": "OLCI"}
    assert "Earthdata" in pj._preflight({**cfg, "ancillary": "NASA"})
    assert "CDS" in pj._preflight({**cfg, "ancillary": "ERA5"})
    (tmp_path / ".cdsapirc").write_text("url: x\nkey: y\n")
    assert pj._preflight({**cfg, "ancillary": "ERA5"}) is None
    assert pj._preflight({**cfg, "ancillary": "none"}) is None


def test_apply_cloud_mode_disables_thresholds():
    pk: dict = {}
    pj.apply_cloud_mode({"cloudmask_enabled": False}, pk)
    assert pk["thres_Rcloud"] == -1.0
    assert pk["thres_Rcloud_std"] == -1.0

    pk_true = {"thres_Rcloud": 0.2}
    pj.apply_cloud_mode({"cloudmask_enabled": True}, pk_true)
    assert pk_true == {"thres_Rcloud": 0.2}

    pk_omitted: dict = {}
    pj.apply_cloud_mode({}, pk_omitted)
    assert pk_omitted == {}


def test_build_regions_mask_exclude_and_include():
    import pytest

    np = pytest.importorskip("numpy")
    regions = [{"sline": 2, "eline": 5, "scol": 1, "ecol": 4}]

    excl = pj.build_regions_mask((10, 10), regions, mode="exclude")
    assert excl.dtype == np.uint8
    assert excl.shape == (10, 10)
    assert int(excl.sum()) == 9
    assert np.all(excl[2:5, 1:4] == 1)

    incl = pj.build_regions_mask((10, 10), regions, mode="include")
    assert incl.dtype == np.uint8
    assert incl.shape == (10, 10)
    assert int(incl.sum()) == 91
    assert np.all(incl[2:5, 1:4] == 0)


def test_load_external_mask_npy_and_invert(tmp_path, monkeypatch):
    import pytest

    np = pytest.importorskip("numpy")
    monkeypatch.setattr(pj, "DATA_ROOT", tmp_path)
    inp = tmp_path / "input"
    inp.mkdir()
    raw = np.array(
        [
            [0, 5, 0, 2],
            [1, 0, 3, 0],
            [0, 0, 0, 0],
            [9, 9, 0, 1],
        ],
        dtype=np.int16,
    )
    mask_path = inp / "roi.npy"
    np.save(mask_path, raw)

    loaded = pj.load_external_mask("roi.npy", invert=False)
    assert loaded.dtype == np.uint8
    expected = (raw != 0).astype(np.uint8)
    assert np.array_equal(loaded, expected)

    inverted = pj.load_external_mask("roi.npy", invert=True)
    assert inverted.dtype == np.uint8
    assert np.array_equal(inverted, 1 - expected)


def test_effective_v4_sensor_and_auto_gsw_preflight(tmp_path):
    assert pj.effective_v4_sensor(_cfg("S3A_OL_1_EFR.SEN3")) == "olci"
    assert pj.effective_v4_sensor(_cfg("S2A_MSIL1C_2024.SAFE")) == "msi"
    assert pj.effective_v4_sensor(_cfg("S2B_MSIL1C.SAFE/GRANULE/L1C_T32")) == "msi"
    assert pj.effective_v4_sensor(_cfg("MER_RR__1P.N1")) == "meris"
    assert pj.effective_v4_sensor(_cfg("MER_FR__1P.SEN3")) == "meris"
    assert pj.effective_v4_sensor(_cfg("LC08_L1TP.tar")) == "landsat8"
    assert pj.effective_v4_sensor(_cfg("LC09_L1TP.tar")) == "landsat8"
    assert pj.effective_v4_sensor(_cfg("A2004181.L1C")) == "modis"
    assert pj.effective_v4_sensor(_cfg("V2020001.L1C")) == "viirs"
    assert pj.effective_v4_sensor(_cfg("S2000001.L1C")) == "seawifs"

    modis = tmp_path / "A2004181.L1C"
    modis.write_bytes(b"x")
    err = pj._preflight({"input": str(modis), "sensor": "auto", "api": "v4", "landmask": "gsw"})
    assert err and "does not support the GSW land mask" in err


def test_blocks_for_level1_scalar_and_tuple():
    import types

    # OLCI / MSI / MERIS / PRISMA / HICO use scalar blocksize -> full-width row strips
    assert pj.blocks_for_level1(types.SimpleNamespace(height=200, width=300, blocksize=100)) == 2
    assert pj.blocks_for_level1(types.SimpleNamespace(height=1000, width=1000, blocksize=100)) == 10
    assert pj.blocks_for_level1(types.SimpleNamespace(height=4000, width=4865, blocksize=100)) == 40
    assert pj.blocks_for_level1(types.SimpleNamespace(height=1830, width=1830, blocksize=198)) == 10

    # NASA / Landsat8 use 2-tuple (bsy, bsx)
    assert pj.blocks_for_level1(types.SimpleNamespace(height=200, width=300, blocksize=(100, 100))) == 6
    assert pj.blocks_for_level1(types.SimpleNamespace(height=200, width=300, blocksize=(500, 400))) == 1

    # Invalid / missing dimensions
    assert pj.blocks_for_level1(types.SimpleNamespace(height=None, width=300, blocksize=100)) is None
    assert pj.blocks_for_level1(types.SimpleNamespace(height=200, width=300, blocksize=0)) is None
    assert pj.blocks_for_level1(types.SimpleNamespace(height=200, width=300, blocksize=(100, 0))) is None


def test_build_level1_applies_landmask_when_sensor_auto(monkeypatch):
    import sys
    import types

    calls = []

    class DummyOLCI:
        def __init__(self, src, **kwargs):
            calls.append((src, kwargs))

    mod_l1 = types.ModuleType("polymer.v4.level1")
    mod_l1.Level1 = object
    mod_olci = types.ModuleType("polymer.v4.level1_olci")
    mod_olci.Level1_OLCI = DummyOLCI
    monkeypatch.setitem(sys.modules, "polymer", types.ModuleType("polymer"))
    monkeypatch.setitem(sys.modules, "polymer.v4", types.ModuleType("polymer.v4"))
    monkeypatch.setitem(sys.modules, "polymer.v4.level1", mod_l1)
    monkeypatch.setitem(sys.modules, "polymer.v4.level1_olci", mod_olci)

    pj.build_level1({
        "input": "/data/input/S3A_OL_1_EFR.SEN3",
        "sensor": "auto",
        "ancillary": "none",
        "landmask": "process",
    })
    assert len(calls) == 1
    assert calls[0][1].get("landmask") is None


def test_run_opens_level1_only_once_for_blocks_and_regions(tmp_path, monkeypatch, capsys):
    import json
    import pytest
    import sys
    import types

    pytest.importorskip("numpy")

    l1_file = tmp_path / "S3A_OL_1_EFR.SEN3"
    l1_file.mkdir()
    cfg_path = tmp_path / "job.json"
    res_path = tmp_path / "res.json"
    cfg_path.write_text(json.dumps({
        "input": str(l1_file),
        "sensor": "OLCI",
        "output_dir": str(tmp_path),
        "fmt": "netcdf4",
        "ancillary": "none",
        "custom_mask_regions": [{"sline": 0, "eline": 2, "scol": 0, "ecol": 2}],
    }))

    build_calls = []

    class DummyL1:
        height = 200
        width = 300
        blocksize = 100

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    def fake_build_level1(cfg):
        build_calls.append(cfg["input"])
        return DummyL1()

    class DummyL2:
        filename = str(tmp_path / "out.nc")

    captured_pk = {}
    mod_main = types.ModuleType("polymer.v4.main")

    def fake_run_atm_corr(l1, l2, **pk):
        captured_pk.update(pk)
        return l2

    mod_main.run_atm_corr = fake_run_atm_corr
    monkeypatch.setitem(sys.modules, "polymer", types.ModuleType("polymer"))
    monkeypatch.setitem(sys.modules, "polymer.v4", types.ModuleType("polymer.v4"))
    monkeypatch.setitem(sys.modules, "polymer.v4.main", mod_main)
    monkeypatch.setattr(pj, "build_level1", fake_build_level1)
    monkeypatch.setattr(pj, "build_level2", lambda cfg: DummyL2())

    args = types.SimpleNamespace(config=str(cfg_path), run_id="r1", result=str(res_path))
    rc = pj.run(args)
    assert rc == 0
    assert len(build_calls) == 1
    out = capsys.readouterr().out
    assert "[polymer_job] BLOCKS_TOTAL 2" in out
    assert captured_pk["external_mask"].shape == (200, 300)


def test_resolve_external_mask_path_checks_masks_dir_and_blocks_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "DATA_ROOT", tmp_path)
    inp = tmp_path / "input"
    inp.mkdir()
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    (cfg_dir / ".netrc").write_text("secret")
    masks_dir = tmp_path / "auxdata" / "masks"
    masks_dir.mkdir(parents=True)
    m = masks_dir / "coast.npy"
    m.write_bytes(b"x")

    assert pj._resolve_external_mask_path("coast.npy") == m.resolve()
    for bad in ("../../etc/passwd", "../config/.netrc", "../../config/.netrc", str(tmp_path)):
        try:
            pj._resolve_external_mask_path(bad)
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError(f"expected ValueError for {bad!r}")

    # Directory inside /data/ must be rejected by _preflight
    l1 = inp / "S3A_OL_1_EFR.SEN3"
    l1.mkdir()
    err_dir = pj._preflight({
        "input": str(l1),
        "sensor": "OLCI",
        "external_mask_path": str(inp),
    })
    assert err_dir and "External mask file not found" in err_dir


def test_normalize_calib_and_preflight(tmp_path):
    pk = {"calib": {"443": 1.01, "560": "0.99", 665: 1, "754.0": 1.02, 865.0: 1.0}}
    pj.normalize_calib(pk)
    assert pk["calib"] == {443: 1.01, 560: 0.99, 665: 1.0, 754: 1.02, 865: 1.0}
    assert all(isinstance(k, int) for k in pk["calib"])

    pk_none = {"calib": None}
    pj.normalize_calib(pk_none)
    assert pk_none["calib"] is None

    for bad in (
        [1.0],
        {},
        {"abc": 1.0},
        {"-443": 1.0},
        {"--443": 1.0},
        {-443: 1.0},
        {"0": 1.0},
        {0: 1.0},
        {"443.5": 1.0},
        {443.5: 1.0},
        {"443²": 1.0},
        {"443": 1.0, "443.0": 1.01},
        {"443": "bad"},
        {"443": True},
        {"443": 0},
        {"443": -0.5},
        {"443": float("nan")},
        {"443": float("inf")},
        {True: 1.0},
    ):
        try:
            pj.normalize_calib({"calib": bad})
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError(f"expected ValueError for calib={bad!r}")

    l1 = tmp_path / "S3A_OL_1_EFR.SEN3"
    l1.mkdir()
    err = pj._preflight({"input": str(l1), "sensor": "OLCI", "polymer_kwargs": {"calib": {"bad": 1.0}}})
    assert err and "calib" in err


def test_preflight_v5_named_outputs_validation(tmp_path, monkeypatch):
    import sys
    import types

    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: "nasa")  # v5 needs meteo

    pace = tmp_path / "PACE_OCI_test.nc"
    pace.write_bytes(b"x")
    for bad_v5 in (
        {"outputs": "named"},
        {"outputs": "named", "outputs_names": []},
        {"outputs": "named", "outputs_names": ["   "]},
        {"outputs": "named", "outputs_names": [None]},
        {"outputs": "named", "outputs_names": [123]},
        {"outputs": "named", "outputs_names": ["rho_w", ""]},
    ):
        err = pj._preflight({
            "input": str(pace),
            "sensor": "PACE_OCI",
            "api": "v5",
            "v5_kwargs": bad_v5,
        })
        assert err and "outputs_names" in err

    assert pj._preflight({
        "input": str(pace),
        "sensor": "PACE_OCI",
        "api": "v5",
        "v5_kwargs": {"outputs": "named", "outputs_names": ["rho_w", "flags"]},
    }) is None

    captured = {}
    mod_v5 = types.ModuleType("polymer.main")

    def fake_run_polymer(inp, **kw):
        captured.update(kw)
        return tmp_path / "out.nc"

    mod_v5.run_polymer = fake_run_polymer
    monkeypatch.setitem(sys.modules, "polymer", types.ModuleType("polymer"))
    monkeypatch.setitem(sys.modules, "polymer.main", mod_v5)
    monkeypatch.setattr(pj, "_v5_level1_input", lambda cfg, chunks=None, level1_kwargs=None: cfg["input"])
    pj._run_v5(
        {
            "input": str(pace),
            "output_dir": str(tmp_path),
            "ancillary": "none",
            "v5_kwargs": {"outputs": "named", "outputs_names": [" rho_w ", " flags"]},
        },
        {},
    )
    assert captured["outputs"] == "named"
    assert captured["outputs_names"] == ["rho_w", "flags"]
    assert captured["split_bands"] is None


def test_load_external_mask_h5_nested_dataset(tmp_path, monkeypatch):
    import pytest
    import sys
    import types

    np = pytest.importorskip("numpy")
    monkeypatch.setattr(pj, "DATA_ROOT", tmp_path)
    masks_dir = tmp_path / "auxdata" / "masks"
    masks_dir.mkdir(parents=True)
    h5_file = masks_dir / "nested.h5"
    h5_file.write_bytes(b"placeholder")

    arr = np.array([[0, 1], [2, 0]], dtype=np.uint8)
    cube = np.zeros((3, 2, 2), dtype=np.uint8)

    class FakeDataset:
        def __init__(self, data):
            self._data = data
            self.ndim = data.ndim

        def __getitem__(self, item):
            return self._data

    class FakeH5File:
        def __init__(self, path, mode):
            self._items = {
                "grp/cube": FakeDataset(cube),
                "grp/custom": FakeDataset(arr),
            }

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def __contains__(self, key):
            return key in self._items

        def __getitem__(self, key):
            return self._items[key]

        def visititems(self, fn):
            for k, v in self._items.items():
                fn(k, v)

    fake_h5py = types.ModuleType("h5py")
    fake_h5py.Dataset = FakeDataset
    fake_h5py.File = FakeH5File
    monkeypatch.setitem(sys.modules, "h5py", fake_h5py)

    loaded = pj.load_external_mask("nested.h5", var_name="custom")
    assert loaded.dtype == np.uint8
    assert np.array_equal(loaded, np.array([[0, 1], [1, 0]], dtype=np.uint8))

    loaded_slash = pj.load_external_mask("nested.h5", var_name="/grp/custom")
    assert np.array_equal(loaded_slash, np.array([[0, 1], [1, 0]], dtype=np.uint8))

    # Empty var_name prefers 2D dataset over earlier 3D cube
    loaded_auto = pj.load_external_mask("nested.h5")
    assert np.array_equal(loaded_auto, np.array([[0, 1], [1, 0]], dtype=np.uint8))

    try:
        pj.load_external_mask("nested.h5", var_name="missing")
    except KeyError:
        pass
    else:  # pragma: no cover
        raise AssertionError("expected KeyError for missing HDF5 dataset")


def test_build_regions_mask_handles_none_and_empty_bounds():
    import pytest

    np = pytest.importorskip("numpy")
    m = pj.build_regions_mask(
        (4, 5),
        [{"sline": "", "eline": None, "scol": 2, "ecol": ""}],
        mode="exclude",
    )
    assert m.shape == (4, 5)
    assert np.array_equal(m[:, :2], np.zeros((4, 2), dtype=np.uint8))
    assert np.array_equal(m[:, 2:], np.ones((4, 3), dtype=np.uint8))


def test_fit_external_mask_to_level1_crops_full_scene_and_rejects_mismatch():
    import pytest
    import types

    np = pytest.importorskip("numpy")
    full = np.arange(20, dtype=np.uint8).reshape(4, 5)
    l1_cropped = types.SimpleNamespace(
        height=2, width=3, totalheight=4, totalwidth=5, sline=1, scol=2
    )
    out = pj.fit_external_mask_to_level1(full, l1_cropped, {"sline": 1, "scol": 2})
    assert out.shape == (2, 3)
    assert np.array_equal(out, full[1:3, 2:5])

    exact = np.ones((2, 3), dtype=np.uint8)
    assert pj.fit_external_mask_to_level1(exact, l1_cropped) is exact

    bad = np.ones((3, 3), dtype=np.uint8)
    try:
        pj.fit_external_mask_to_level1(bad, l1_cropped)
    except ValueError as exc:
        assert "does not match" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected ValueError for mismatched mask shape")


def test_inspect_job_preflight_reports_info_warnings_and_errors(tmp_path, monkeypatch):
    import pytest

    np = pytest.importorskip("numpy")
    monkeypatch.setattr(pj, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(pj, "GSW_DIR", tmp_path / "gsw")
    inp = tmp_path / "input"
    inp.mkdir()
    l1 = inp / "S3A_OL_1_EFR.SEN3"
    l1.mkdir()
    mask = inp / "roi.npy"
    np.save(mask, np.zeros((8, 12), dtype=np.uint8))

    res = pj.inspect_job_preflight({
        "input": str(l1),
        "sensor": "auto",
        "landmask": "gsw",
        "external_mask_path": "roi.npy",
        "l1_kwargs": {"sline": 1, "eline": 5},
    })
    assert res["ok"] is True
    assert res["sensor"] == "olci"
    assert any("8×12" in line for line in res["info"])
    assert any("GSW cache is empty" in w for w in res["warnings"])
    assert any("Crop is active" in w for w in res["warnings"])


def test_fit_external_mask_negative_eline_and_sline_none():
    import pytest
    import types

    np = pytest.importorskip("numpy")
    full = np.arange(30, dtype=np.uint8).reshape(5, 6)
    # eline=-2 on height=5, sline=1 -> height = 5 - 1 + (-2 + 1) = 3; ecol=-1, scol=2 -> width = 4
    l1_neg = types.SimpleNamespace(
        height=3, width=4, totalheight=5, totalwidth=6, sline=None, scol=None
    )
    out = pj.fit_external_mask_to_level1(full, l1_neg, {"sline": 1, "eline": -2, "scol": 2, "ecol": -1})
    assert out.shape == (3, 4)
    assert np.array_equal(out, full[1:4, 2:6])

    # Out-of-bounds crop relative to full scene raises clear ValueError
    l1_oob = types.SimpleNamespace(
        height=4, width=4, totalheight=5, totalwidth=6, sline=3, scol=0
    )
    with pytest.raises(ValueError, match="outside full scene"):
        pj.fit_external_mask_to_level1(full, l1_oob)


def test_run_lazy_level1_wrapper_single_open_and_autocrop(tmp_path, monkeypatch):
    import json
    import pytest
    import sys
    import types

    np = pytest.importorskip("numpy")
    monkeypatch.setattr(pj, "DATA_ROOT", tmp_path)
    inp = tmp_path / "input"
    inp.mkdir()
    l1_dir = inp / "custom_scene.dat"
    l1_dir.mkdir()
    full_mask = np.arange(20, dtype=np.uint8).reshape(4, 5)
    np.save(inp / "full.npy", full_mask)

    cfg_path = tmp_path / "job.json"
    res_path = tmp_path / "res.json"
    cfg_path.write_text(json.dumps({
        "input": str(l1_dir),
        "sensor": "auto",
        "output_dir": str(tmp_path),
        "fmt": "netcdf4",
        "ancillary": "none",
        "external_mask_path": "full.npy",
        "l1_kwargs": {"sline": 1, "eline": 3, "scol": 1, "ecol": 4},
        "custom_mask_regions": [{"sline": 0, "eline": 1, "scol": 0, "ecol": 1}],
    }))

    enter_count = {"n": 0}

    class OpenedL1:
        height = 2
        width = 3
        totalheight = 4
        totalwidth = 5
        sline = 1
        scol = 1
        blocksize = 10

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    class LazyWrapper:
        def __enter__(self):
            enter_count["n"] += 1
            assert enter_count["n"] == 1
            return OpenedL1()

        def __exit__(self, *args):
            pass

    captured = {}
    mod_main = types.ModuleType("polymer.v4.main")

    def fake_run_atm_corr(l1_arg, l2_arg, **pk):
        captured["l1_arg"] = l1_arg
        captured["pk"] = pk
        return l2_arg

    mod_main.run_atm_corr = fake_run_atm_corr
    monkeypatch.setitem(sys.modules, "polymer", types.ModuleType("polymer"))
    monkeypatch.setitem(sys.modules, "polymer.v4", types.ModuleType("polymer.v4"))
    monkeypatch.setitem(sys.modules, "polymer.v4.main", mod_main)
    monkeypatch.setattr(pj, "build_level1", lambda cfg: LazyWrapper())
    monkeypatch.setattr(pj, "build_level2", lambda cfg: types.SimpleNamespace(filename=str(tmp_path / "out.nc")))

    args = types.SimpleNamespace(config=str(cfg_path), run_id="r_lazy", result=str(res_path))
    assert pj.run(args) == 0
    assert enter_count["n"] == 1
    assert isinstance(captured["l1_arg"], OpenedL1)
    assert captured["pk"]["external_mask"].shape == (2, 3)
    assert captured["pk"]["external_mask"][0, 0] == 1  # custom region applied


def test_preflight_crop_bounds_and_3d_mask(tmp_path, monkeypatch):
    import pytest

    np = pytest.importorskip("numpy")
    monkeypatch.setattr(pj, "DATA_ROOT", tmp_path)
    inp = tmp_path / "input"
    inp.mkdir()
    l1 = inp / "S3A_OL_1_EFR.SEN3"
    l1.mkdir()

    assert "No input product" in pj._preflight({"input": ""})
    assert "must be >= 0" in pj._preflight({"input": str(l1), "l1_kwargs": {"sline": -1}})
    assert "must be greater than" in pj._preflight({"input": str(l1), "l1_kwargs": {"sline": 10, "eline": 5}})
    assert "must be greater than" in pj._preflight({"input": str(l1), "l1_kwargs": {"scol": 5, "ecol": 5}})

    cube = inp / "cube.npy"
    np.save(cube, np.zeros((3, 4, 5), dtype=np.uint8))
    res = pj.inspect_job_preflight({
        "input": str(l1),
        "external_mask_path": "cube.npy",
        "custom_mask_regions": [{"sline": 5, "eline": 2, "scol": 0, "ecol": -1}],
    })
    assert res["ok"] is False
    assert any("must be 2D" in e for e in res["errors"])
    assert any("empty bounds" in w for w in res["warnings"])


def test_build_ancillary_ecmwft_and_preflight(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "DATA_ROOT", tmp_path)
    assert pj.build_ancillary("ECMWFT") == "ECMWFT"

    olci = tmp_path / "S3A_OL_1_EFR.SEN3"
    olci.mkdir()
    assert "Sentinel-2 MSI" in pj._preflight({
        "input": str(olci), "sensor": "OLCI", "ancillary": "ECMWFT",
    })
    assert "Sentinel-2 MSI" in pj._preflight({
        "input": str(olci), "sensor": "OLCI", "api": "v5", "ancillary": "ECMWFT",
    })

    msi = tmp_path / "S2A_MSIL1C_2024.SAFE"
    msi.mkdir()
    assert pj._preflight({
        "input": str(msi), "sensor": "MSI", "ancillary": "ECMWFT",
    }) is None

    res = pj.inspect_job_preflight({
        "input": str(msi), "sensor": "MSI", "api": "v4", "ancillary": "none",
    })
    assert any("NASA Earthdata fallback" in w for w in res["warnings"])


def test_build_level1_altitude_forwarding(tmp_path, monkeypatch):
    import sys
    import types

    calls = []

    class DummyReader:
        def __init__(self, src, **kwargs):
            calls.append((src, kwargs))

    mod_olci = types.ModuleType("polymer.v4.level1_olci")
    mod_olci.Level1_OLCI = DummyReader
    mod_prisma = types.ModuleType("polymer.v4.level1_prisma")
    mod_prisma.Level1_PRISMA = DummyReader
    mod_hico = types.ModuleType("polymer.v4.level1_hico")
    mod_hico.Level1_HICO = DummyReader
    monkeypatch.setitem(sys.modules, "polymer", types.ModuleType("polymer"))
    monkeypatch.setitem(sys.modules, "polymer.v4", types.ModuleType("polymer.v4"))
    monkeypatch.setitem(sys.modules, "polymer.v4.level1_olci", mod_olci)
    monkeypatch.setitem(sys.modules, "polymer.v4.level1_prisma", mod_prisma)
    monkeypatch.setitem(sys.modules, "polymer.v4.level1_hico", mod_hico)
    monkeypatch.setitem(sys.modules, "polymer.v4.level1", types.SimpleNamespace(Level1=object))

    pj.build_level1({
        "input": "/data/input/S3A_OL_1.SEN3",
        "sensor": "OLCI",
        "ancillary": "none",
        "polymer_kwargs": {"altitude": 450.0},
    })
    assert calls[-1][1]["altitude"] == 450.0

    pj.build_level1({
        "input": "/data/input/PRS_L1_STD_OFFL_123.he5",
        "sensor": "PRISMA",
        "ancillary": "none",
        "polymer_kwargs": {"altitude": 450.0},
    })
    assert "altitude" not in calls[-1][1]

    pj.build_level1({
        "input": "/data/input/iss_hico.nc",
        "sensor": "HICO",
        "ancillary": "none",
        "polymer_kwargs": {"altitude": 450.0},
    })
    assert "altitude" not in calls[-1][1]

    f_olci = tmp_path / "S3A_OL_1.SEN3"
    f_olci.mkdir()
    res_v5 = pj.inspect_job_preflight({
        "input": str(f_olci), "sensor": "OLCI", "api": "v5",
        "polymer_kwargs": {"altitude": 250.0},
    })
    assert any("DEM" in w for w in res_v5["warnings"])


def test_csv_and_snap_netcdf_dispatch_and_preflight(tmp_path, monkeypatch):
    import sys
    import types

    csv_file = tmp_path / "extract.csv"
    csv_file.write_text("col1;col2;DETECTOR\n1;2;0\n")
    nc_file = tmp_path / "subset_olci.nc"
    nc_file.write_text("nc")

    assert "sensor OLCI, MERIS" in pj._preflight({
        "input": str(csv_file), "sensor": "auto", "ancillary": "none",
    })
    assert "Crop bounds" in pj._preflight({
        "input": str(csv_file), "sensor": "MERIS", "ancillary": "none",
        "l1_kwargs": {"sline": 10},
    })
    assert "Crop bounds" in pj._preflight({
        "input": str(nc_file), "sensor": "auto", "ancillary": "none",
        "l1_kwargs": {"eline": 50},
    })

    calls = []

    class DummyL1:
        def __init__(self, src, **kwargs):
            calls.append((src, kwargs))

    monkeypatch.setitem(sys.modules, "polymer", types.ModuleType("polymer"))
    monkeypatch.setitem(sys.modules, "polymer.v4", types.ModuleType("polymer.v4"))
    monkeypatch.setitem(sys.modules, "polymer.v4.level1", types.SimpleNamespace(Level1=object))
    monkeypatch.setitem(sys.modules, "polymer.v4.level1_ascii", types.SimpleNamespace(Level1_ASCII=DummyL1))
    monkeypatch.setitem(sys.modules, "polymer.v4.level1_netcdf", types.SimpleNamespace(Level1_NETCDF=DummyL1))
    monkeypatch.setitem(sys.modules, "polymer.params", types.SimpleNamespace(dir_static=tmp_path / "static"))

    pj.build_level1({"input": str(csv_file), "sensor": "MERIS", "ancillary": "none"})
    assert calls[-1][1]["sensor"] == "MERIS"
    assert calls[-1][1]["dir_smile"].endswith("meris/smile/v2")

    pj.build_level1({
        "input": str(nc_file), "sensor": "auto", "ancillary": "none",
        "l1_kwargs": {"sline": 0, "eline": -1, "scol": 0, "ecol": -1},
    })
    assert "sline" not in calls[-1][1]


def test_build_level2_datasets_compress_and_run_pops_ui_keys(tmp_path, monkeypatch):
    import json
    import sys
    import types

    l2_calls = []

    class FakeLevel2:
        def __init__(self, **kwargs):
            l2_calls.append(kwargs)
            self.filename = str(tmp_path / "out.nc")

    mod_l2 = types.SimpleNamespace(
        Level2=FakeLevel2,
        default_datasets=["latitude", "Rw", "logchl"],
        analysis_datasets=["Rtoa", "niter"],
        ancillary_datasets=["ozone"],
        uncertainty_datasets=["logchl_unc", "rho_w_unc"],
    )
    monkeypatch.setitem(sys.modules, "polymer", types.ModuleType("polymer"))
    monkeypatch.setitem(sys.modules, "polymer.v4", types.ModuleType("polymer.v4"))
    monkeypatch.setitem(sys.modules, "polymer.v4.level2", mod_l2)

    pj.build_level2({"fmt": "netcdf4", "output_dir": str(tmp_path)})
    assert "datasets" not in l2_calls[-1]
    assert "compress" not in l2_calls[-1]

    pj.build_level2({
        "fmt": "netcdf4", "output_dir": str(tmp_path),
        "polymer_kwargs": {"uncertainties": 1},
    })
    assert "logchl_unc" in l2_calls[-1]["datasets"]

    pj.build_level2({
        "fmt": "netcdf4", "output_dir": str(tmp_path),
        "polymer_kwargs": {"v4_dataset_preset": "default+analysis+ancillary", "compress": False},
    })
    assert "niter" in l2_calls[-1]["datasets"]
    assert "ozone" in l2_calls[-1]["datasets"]
    assert l2_calls[-1]["compress"] is False

    pj.build_level2({
        "fmt": "netcdf4", "output_dir": str(tmp_path),
        "polymer_kwargs": {"datasets": ["Rw443", "logchl"]},
    })
    assert l2_calls[-1]["datasets"] == ["Rw443", "logchl"]

    l1_dir = tmp_path / "S3A_OL_1_EFR.SEN3"
    l1_dir.mkdir()
    cfg_path = tmp_path / "job.json"
    res_path = tmp_path / "res.json"
    cfg_path.write_text(json.dumps({
        "input": str(l1_dir), "sensor": "OLCI", "output_dir": str(tmp_path),
        "fmt": "netcdf4", "ancillary": "none",
        "polymer_kwargs": {
            "v4_dataset_preset": "default+analysis",
            "datasets": ["Rw443", "logchl"],
            "compress": False,
        },
    }))

    captured_pk = {}

    class DummyL1:
        height = 10
        width = 10
        blocksize = 10

    monkeypatch.setattr(pj, "build_level1", lambda cfg: DummyL1())
    monkeypatch.setitem(
        sys.modules, "polymer.v4.main",
        types.SimpleNamespace(run_atm_corr=lambda l1, l2, **pk: captured_pk.update(pk) or l2),
    )
    rc = pj.run(types.SimpleNamespace(config=str(cfg_path), run_id="r_ds", result=str(res_path)))
    assert rc == 0
    for stripped in ("v4_dataset_preset", "datasets", "compress"):
        assert stripped not in captured_pk


def test_resolve_external_mask_blocks_config_absolute_path(tmp_path, monkeypatch):
    import pytest

    monkeypatch.setattr(pj, "DATA_ROOT", tmp_path)
    (tmp_path / "input").mkdir()
    (tmp_path / "auxdata" / "masks").mkdir(parents=True)
    cfg = tmp_path / "config"
    cfg.mkdir()
    secret = cfg / ".earthdata.enc"
    secret.write_text("enc")
    with pytest.raises(ValueError):
        pj._resolve_external_mask_path(str(secret))


def test_v5_era5_reuses_cached_file_and_accepts_valid_time(tmp_path, monkeypatch):
    """eoread 2.0.1 refuses cached hourly files and the `valid_time` dimension."""
    import sys
    import types
    from datetime import datetime

    downloads = []

    class FakeDataset:
        def __init__(self, coords):
            self.coords = set(coords)

        def rename(self, names):
            return FakeDataset({names.get(c, c) for c in self.coords})

    class FakeERA5:
        directory = tmp_path
        pattern = "era5_%Y%m%d_%H%M%S.nc"

        def download_file(self, target, dt):
            if target.exists():
                raise FileExistsError(target)
            downloads.append(target.name)
            target.write_bytes(b"x")

    mod_era5 = types.ModuleType("eoread.ancillary.era5")
    mod_era5.ERA5 = FakeERA5
    mod_era5.open_ERA5 = lambda target: FakeDataset({"valid_time", "latitude"})
    pkg_anc = types.ModuleType("eoread.ancillary")
    pkg_anc.era5 = mod_era5
    monkeypatch.setitem(sys.modules, "eoread", types.ModuleType("eoread"))
    monkeypatch.setitem(sys.modules, "eoread.ancillary", pkg_anc)
    monkeypatch.setitem(sys.modules, "eoread.ancillary.era5", mod_era5)

    provider = pj.build_v5_ancillary("era5")
    for _ in range(2):  # the second job of the same hour finds the file cached
        ds = provider.download(datetime(2025, 4, 8, 10))
        assert ds.coords == {"time", "latitude"}
    assert downloads == ["era5_20250408_100000.nc"]

    mod_era5.open_ERA5 = lambda target: FakeDataset({"time", "latitude"})
    assert provider.download(datetime(2025, 4, 8, 10)).coords == {"time", "latitude"}


def test_v5_era5_preflight_token_warning_and_auto_ancillary(tmp_path, monkeypatch):
    import sys
    import types

    pace = tmp_path / "PACE_OCI.20240401.nc"
    pace.write_bytes(b"x")
    monkeypatch.setattr(pj, "_has_cds_credentials", lambda: True)
    monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: False)

    # Polymer v5.0.0 natively supports Copernicus ERA5 via eoread.ancillary.era5.ERA5!
    assert pj._preflight({"input": str(pace), "sensor": "PACE_OCI", "api": "v5", "ancillary": "ERA5"}) is None

    mod_era5 = types.ModuleType("eoread.ancillary.era5")
    mod_era5.ERA5 = type("ERA5", (), {})
    mod_nasa = types.ModuleType("eoread.ancillary.nasa")
    mod_nasa.Ancillary_NASA = lambda: "nasa_obj"
    monkeypatch.setitem(sys.modules, "eoread", types.ModuleType("eoread"))
    pkg_anc = types.ModuleType("eoread.ancillary")
    pkg_anc.era5 = mod_era5
    monkeypatch.setitem(sys.modules, "eoread.ancillary", pkg_anc)
    monkeypatch.setitem(sys.modules, "eoread.ancillary.era5", mod_era5)
    monkeypatch.setitem(sys.modules, "eoread.ancillary.nasa", mod_nasa)
    assert isinstance(pj.build_v5_ancillary("ERA5"), mod_era5.ERA5)
    assert pj.build_v5_ancillary("NASA") == "nasa_obj"

    monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: True)
    monkeypatch.setattr(pj.cred, "read_earthdata", lambda migrate=False: {"mode": "token", "token": "t"})
    pf = pj.inspect_job_preflight({"input": str(pace), "sensor": "PACE_OCI", "api": "v5", "ancillary": "NASA"})
    assert any("Bearer" in w for w in pf["warnings"])
    # Cloudmask disabling is supported in v5.0.0 (no obsolete warning).
    pf_nc = pj.inspect_job_preflight({"input": str(pace), "sensor": "PACE_OCI", "api": "v5", "ancillary": "NASA", "cloudmask_enabled": False})
    assert not any("ignores disabling cloud mask" in w for w in pf_nc["warnings"])

    captured = {}
    mod_v5 = types.ModuleType("polymer.main")
    mod_v5.run_polymer = lambda inp, **kw: (captured.update(kw) or tmp_path / "out.nc")
    monkeypatch.setitem(sys.modules, "polymer", types.ModuleType("polymer"))
    monkeypatch.setitem(sys.modules, "polymer.main", mod_v5)
    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: None)
    monkeypatch.setattr(pj, "_v5_level1_input", lambda cfg, chunks=None, level1_kwargs=None: cfg["input"])
    pj._run_v5({"input": str(pace), "output_dir": str(tmp_path), "ancillary": "auto"}, {})
    assert "ancillary" in captured and captured["ancillary"] is None


def test_preflight_v5_requires_meteo_ancillary_except_olci_meris(tmp_path, monkeypatch):
    """In v5.0.0, only OLCI and MERIS have embedded meteo; other sensors need NASA or ERA5."""
    pace = tmp_path / "PACE_OCI.20260827T095703.L1B.V3.nc"
    pace.write_bytes(b"x")
    base = {"input": str(pace), "sensor": "PACE_OCI", "api": "v5"}

    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: None)
    for kind in ("none", "auto"):
        err = pj._preflight({**base, "ancillary": kind})
        assert err and "NASA" in err and "ERA5" in err, kind

    # OLCI and MERIS embed meteo in Level-1, so ancillary="none" is valid in v5.
    olci = tmp_path / "S3A_OL_1_EFR.SEN3"
    olci.mkdir()
    assert pj._preflight({"input": str(olci), "sensor": "OLCI", "api": "v5", "ancillary": "none"}) is None
    meris = tmp_path / "MER_RR__1P.N1"
    meris.write_bytes(b"x")
    assert pj._preflight({"input": str(meris), "sensor": "MERIS", "api": "v5", "ancillary": "none"}) is None

    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: "nasa")
    monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: True)
    assert pj._preflight({**base, "ancillary": "auto"}) is None
    assert pj._preflight({**base, "ancillary": "NASA"}) is None


def test_v5_readers_msi_resolution_nasa_l1c_enmap_rod_and_split_bands(tmp_path, monkeypatch):
    """v5.0.0 passes MSI resolution via level1_kwargs, opens NASA L1C & EnMAP, supports rod_version & split_bands=None."""
    import sys
    import types
    from pathlib import Path

    opened = []

    def fake_reader(name):
        def reader(path, **kw):
            opened.append((name, Path(path).name, kw))
            return f"dataset:{name}"
        return reader

    mod_nasa = types.ModuleType("eoread.readers.nasa")
    mod_nasa.Level1_NASA = fake_reader("nasa")
    mod_enmap = types.ModuleType("polymer.sensors.enmap")
    mod_enmap.Level1B_EnMAP = fake_reader("enmap")
    monkeypatch.setitem(sys.modules, "eoread", types.ModuleType("eoread"))
    monkeypatch.setitem(sys.modules, "eoread.readers", types.ModuleType("eoread.readers"))
    monkeypatch.setitem(sys.modules, "eoread.readers.nasa", mod_nasa)
    monkeypatch.setitem(sys.modules, "polymer", types.ModuleType("polymer"))
    monkeypatch.setitem(sys.modules, "polymer.sensors", types.ModuleType("polymer.sensors"))
    monkeypatch.setitem(sys.modules, "polymer.sensors.enmap", mod_enmap)

    captured = []
    kwargs_seen = []
    mod_v5 = types.ModuleType("polymer.main")
    mod_v5.run_polymer = lambda inp, **kw: (
        captured.append(inp) or kwargs_seen.append(kw) or tmp_path / "out.nc"
    )
    monkeypatch.setitem(sys.modules, "polymer.main", mod_v5)
    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: None)

    msi = tmp_path / "S2A_MSIL1C_2024.SAFE"
    modis = tmp_path / "A2008106124500.L1C"
    enmap = tmp_path / "ENMAP01-____L1B-DT00001"
    hawkeye = tmp_path / "SEAHAWK1_HAWKEYE.20240101T100000.L1C.nc"
    olci = tmp_path / "S3A_OL_1_EFR.SEN3"
    base = {"output_dir": str(tmp_path), "ancillary": "none"}

    pj._run_v5({**base, "input": str(msi), "sensor": "MSI", "resolution": "20", "landmask": "process"}, {"rod_version": "5"})
    pj._run_v5({**base, "input": str(modis), "sensor": "MODIS", "v5_kwargs": {"chunks": 256, "split_bands": "true"}}, {})
    pj._run_v5({**base, "input": str(enmap), "sensor": "ENMAP", "v5_kwargs": {"split_bands": "false"}}, {})
    pj._run_v5({**base, "input": str(hawkeye), "sensor": "HAWKEYE"}, {})
    pj._run_v5({**base, "input": str(olci), "sensor": "OLCI", "postprocess_olci": True}, {})

    assert opened == [
        ("nasa", modis.name, {"chunks": 256}),
        ("enmap", enmap.name, {}),
        ("nasa", hawkeye.name, {}),
    ]
    assert captured == [msi, "dataset:nasa", "dataset:enmap", "dataset:nasa", olci]
    assert kwargs_seen[0]["level1_kwargs"] == {"resolution": 20}
    assert kwargs_seen[0]["rod_version"] == 5
    assert kwargs_seen[0]["split_bands"] is None
    assert kwargs_seen[0]["gsw_agg"] is None
    assert kwargs_seen[1]["split_bands"] is True
    assert kwargs_seen[2]["split_bands"] is False
    assert kwargs_seen[3]["split_bands"] is None
    # OLCI post-processing auto-includes logchl + flags without pulling the full debug tag set.
    assert kwargs_seen[4]["outputs"] == "named"
    assert "logchl" in kwargs_seen[4]["outputs_names"]
    assert "flags" in kwargs_seen[4]["outputs_names"]
    assert "rho_w" in kwargs_seen[4]["outputs_names"]
    assert "Rtoa" not in kwargs_seen[4]["outputs_names"]


def test_preflight_hawkeye_rejects_l1a_and_allows_l1c(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: True)
    l1a = tmp_path / "SEAHAWK1_HAWKEYE.20240101T100000.L1A.nc"
    l1c = tmp_path / "SEAHAWK1_HAWKEYE.20240101T100000.L1C.nc"
    l1a.write_bytes(b"x")
    l1c.write_bytes(b"x")

    err = pj._preflight({"input": str(l1a), "sensor": "HAWKEYE", "api": "v5", "ancillary": "NASA"})
    assert err and "l2gen" in err and "L1C" in err
    assert pj._preflight({"input": str(l1c), "sensor": "HAWKEYE", "api": "v5", "ancillary": "NASA"}) is None


def test_optional_postprocess_olci(tmp_path, monkeypatch):
    import sys
    import types
    from pathlib import Path

    out_nc = tmp_path / "S3A_OL_1_EFR.polymer.nc"
    out_nc.write_bytes(b"before")
    custom_nc = tmp_path / "custom_crop.nc"
    custom_nc.write_bytes(b"before-custom")
    called = []

    def fake_olci_postprocess(filename, dir_out, **kw):
        called.append((Path(filename).name, Path(dir_out), kw))
        (Path(dir_out) / Path(filename).name).write_bytes(b"after-streak-cloud-edge")

    mod_pp = types.ModuleType("polymer.postprocess_olci")
    mod_pp.olci_postprocess = fake_olci_postprocess
    monkeypatch.setitem(sys.modules, "polymer", types.ModuleType("polymer"))
    monkeypatch.setitem(sys.modules, "polymer.postprocess_olci", mod_pp)

    assert pj._maybe_postprocess_olci({"input": "/data/input/S3A_OL_1_EFR.SEN3", "sensor": "OLCI", "postprocess_olci": True}, str(out_nc)) is True
    assert len(called) == 1 and called[0][2] == {}
    assert out_nc.read_bytes() == b"after-streak-cloud-edge"

    # Custom output name falls back to L1 product name to infer RR/FR kernel.
    assert pj._maybe_postprocess_olci({"input": "/data/input/S3B_OL_1_ERR____20240101.SEN3", "sensor": "OLCI", "postprocess_olci": True}, str(custom_nc)) is True
    assert len(called) == 2 and called[1][2] == {"kernel": (13, 13)}
    assert custom_nc.read_bytes() == b"after-streak-cloud-edge"

    # Skips non-OLCI and disabled flag cleanly.
    assert pj._maybe_postprocess_olci({"input": "/data/input/S2A.SAFE", "sensor": "MSI", "postprocess_olci": True}, str(out_nc)) is False
    assert pj._maybe_postprocess_olci({"input": "/data/input/S3A_OL_1_EFR.SEN3", "sensor": "OLCI", "postprocess_olci": False}, str(out_nc)) is False


def test_optional_envi_export_records_result_and_tolerates_failure(tmp_path, monkeypatch):
    import json
    from pathlib import Path
    import sys
    import types

    out_nc = tmp_path / "scene.polymer.nc"
    out_nc.write_bytes(b"nc-data")
    calls = []

    fake_ql = types.ModuleType("quicklook")

    def fake_export_envi(src, dst):
        calls.append((src, dst))
        bin_p = Path(dst)
        hdr_p = bin_p.with_suffix(".hdr")
        bin_p.write_bytes(b"\x00\x00\x80\x3f")
        hdr_p.write_text("ENVI\nsamples = 1\nlines = 1\nbands = 1\n", encoding="utf-8")
        return bin_p, hdr_p, ["Rw443"]

    fake_ql.export_envi = fake_export_envi
    monkeypatch.setitem(sys.modules, "quicklook", fake_ql)

    envi_out = pj._maybe_export_envi({"export_envi": True}, str(out_nc))
    assert envi_out == str(tmp_path / "scene.polymer.envi")
    assert Path(envi_out).is_file()
    assert Path(envi_out).with_suffix(".hdr").is_file()
    assert calls == [(str(out_nc), str(tmp_path / "scene.polymer.envi"))]

    # Disabled flag skips export cleanly.
    assert pj._maybe_export_envi({"export_envi": False}, str(out_nc)) is None
    assert pj._maybe_export_envi({}, str(out_nc)) is None

    # Failures in ENVI export must warn and return None without failing the job.
    fake_ql.export_envi = lambda src, dst: (_ for _ in ()).throw(RuntimeError("disk full"))
    assert pj._maybe_export_envi({"export_envi": True}, str(out_nc)) is None

    res_file = tmp_path / "res.json"
    pj._write_result(str(res_file), "r1", 0, str(out_nc), "", envi=envi_out)
    assert json.loads(res_file.read_text())["envi"] == envi_out


def test_preflight_blocks_insufficient_output_and_data_disk_space(tmp_path, monkeypatch):
    inp = tmp_path / "in"
    out = tmp_path / "out"
    inp.mkdir()
    out.mkdir()
    scene = inp / "S3A_OL_1_EFR.SEN3"
    scene.mkdir()
    (scene / "band.nc").write_bytes(b"0" * (2 * 1024 * 1024))  # 2 MB

    cfg = {
        "input": str(scene),
        "sensor": "OLCI",
        "output_dir": str(out),
        "ancillary": "none",
    }

    # Enough space passes.
    monkeypatch.setattr(pj, "_dir_free_mb", lambda p: 2000.0)
    assert pj._preflight(cfg) is None

    # Low free space in output folder blocks preflight.
    monkeypatch.setattr(pj, "_dir_free_mb", lambda p: 100.0 if str(p) == str(out) else 5000.0)
    err_out = pj._preflight(cfg)
    assert err_out and "Insufficient free disk space in output folder" in err_out

    # Low free space in /data when ancillary cache is needed blocks preflight.
    monkeypatch.setattr(pj, "DATA_ROOT", tmp_path / "data")
    monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: True)
    cfg_nasa = {**cfg, "ancillary": "NASA"}
    monkeypatch.setattr(pj, "_dir_free_mb", lambda p: 200.0 if str(p) == str(tmp_path / "data") else 5000.0)
    err_data = pj._preflight(cfg_nasa)
    assert err_data and "Insufficient free disk space in data folder" in err_data

    # Shared volume with ~410 MB free passes individual output (~275 MB) and cache (~400 MB)
    # checks alone, yet must block because combined output + cache + margin (~425 MB) exceeds it,
    # even if concurrent I/O causes >1 MB drift between the two statvfs readings.
    monkeypatch.setattr(pj, "_dir_free_mb", lambda p: 410.0 if str(p) == str(out) else 415.0)
    err_shared = pj._preflight(cfg_nasa)
    assert err_shared and "combined free disk space" in err_shared


def test_estimate_ram_and_disk_reflect_settings(tmp_path):
    msi_dir = tmp_path / "S2A_MSIL1C_2024.SAFE"
    msi_dir.mkdir()
    (msi_dir / "img.jp2").write_bytes(b"0" * (4 * 1024 * 1024))

    cfg_60 = {
        "input": str(msi_dir),
        "sensor": "MSI",
        "resolution": "60",
        "polymer_kwargs": {"multiprocessing": 2},
    }
    cfg_10 = {
        **cfg_60,
        "resolution": "10",
        "export_envi": True,
        "landmask": "gsw",
        "gsw_agg": 1,
    }
    cfg_crop = {
        **cfg_10,
        "l1_kwargs": {"sline": 0, "eline": 1000, "scol": 0, "ecol": 1000},
    }

    r_60 = pj.estimate_job_ram_mb(cfg_60, max_cores=8)
    r_10 = pj.estimate_job_ram_mb(cfg_10, max_cores=8)
    r_crop = pj.estimate_job_ram_mb(cfg_crop, max_cores=8)
    assert r_10["estimated_mb"] > r_60["estimated_mb"]
    assert r_crop["estimated_mb"] < r_10["estimated_mb"]

    d_60 = pj.estimate_job_disk_mb(cfg_60)
    d_10 = pj.estimate_job_disk_mb(cfg_10)
    assert d_10["estimated_output_mb"] > d_60["estimated_output_mb"]

    batch = pj.estimate_batch_ram_mb(
        [cfg_10, cfg_10],
        max_workers=2,
        balance_cores=True,
        max_cores=4,
        docker_ram_mb=4096,
    )
    assert batch["active_slots"] == 2
    assert batch["status"] in ("warn", "critical")


def test_validate_weights_rejects_strings_before_polymer(tmp_path):
    import pytest

    pk = {"weights_corr": [1, 1, 0.5], "weights_oc": (1, 0, 2.5)}
    pj.validate_weights(pk)
    assert pk["weights_corr"] == [1.0, 1.0, 0.5]
    assert pk["weights_oc"] == [1.0, 0.0, 2.5]

    for bad in (
        "__import__('os').system('id')",
        "[1, 1, 1]",
        [],
        {"a": 1},
        [True, 1],
        [-0.1, 1],
        [float("nan")],
        [float("inf")],
    ):
        with pytest.raises(ValueError):
            pj.validate_weights({"weights_corr": bad})
        with pytest.raises(ValueError):
            pj.validate_weights({"weights_oc": bad})

    # _preflight must also reject string expressions for weights_corr / weights_oc.
    l1_dir = tmp_path / "S3A_OL_1_EFR.SEN3"
    l1_dir.mkdir()
    err = pj._preflight({
        "input": str(l1_dir),
        "sensor": "OLCI",
        "output_dir": str(tmp_path),
        "ancillary": "none",
        "polymer_kwargs": {"weights_corr": "__import__('os').system('echo pwned')"},
    })
    assert err and "weights_corr" in err



def test_output_names_are_shell_safe_for_upstream_safemove(tmp_path):
    # polymer/ stays identical to upstream, whose v4 safemove runs `mv` through
    # os.system: Level-2 names are reduced to [A-Za-z0-9._-] before Polymer.
    assert pj.safe_output_name("my scene (1).polymer.nc") == "my_scene__1_.polymer.nc"
    assert pj.safe_output_name("out; touch x $(id).nc") == "out__touch_x___id_.nc"
    assert pj.safe_output_name("acqua-è_2024.nc") == "acqua-__2024.nc"
    assert pj.safe_output_name("S2A_MSIL1C.polymer.nc") == "S2A_MSIL1C.polymer.nc"

    # Automatic v4 names keep Polymer's naming unless the input name is unsafe.
    assert pj.v4_auto_output_name({"input": "/data/input/S3A_OL_1_EFR.SEN3"}, ".polymer.nc") == ""
    assert (
        pj.v4_auto_output_name({"input": "/data/input/my scene (1).nc"}, ".polymer.nc")
        == "my_scene__1_.nc.polymer.nc"
    )

    # Control characters are stripped by safe_output_name and rejected by _preflight.
    assert pj.safe_output_name("bad\x00name\n.nc") == "badname.nc"
    l1_dir = tmp_path / "S3A_OL_1_EFR.SEN3"
    l1_dir.mkdir()
    err = pj._preflight({
        "input": str(l1_dir),
        "sensor": "OLCI",
        "output_dir": str(tmp_path),
        "output_name": "evil\nname.nc",
        "ancillary": "none",
    })
    assert err and "control characters" in err.lower()


def test_v4_dataset_preset_all_and_uncertainties_and_partial_preflight(tmp_path, monkeypatch):
    import sys
    import types

    mod_l2 = types.SimpleNamespace(
        default_datasets=["latitude", "Rw", "logchl", "logfb"],
        analysis_datasets=["Rtoa", "niter"],
        ancillary_datasets=["ozone"],
        uncertainty_datasets=["logchl_unc", "logfb_unc", "rho_w_unc"],
    )
    monkeypatch.setitem(sys.modules, "polymer", types.ModuleType("polymer"))
    monkeypatch.setitem(sys.modules, "polymer.v4", types.ModuleType("polymer.v4"))
    monkeypatch.setitem(sys.modules, "polymer.v4.level2", mod_l2)

    # Preset "all" without uncertainties=1 must NOT request uncertainty datasets (would crash Level2.write).
    ds_all_no_unc = pj.resolve_v4_datasets({
        "polymer_kwargs": {"v4_dataset_preset": "all", "uncertainties": 0},
    })
    assert "niter" in ds_all_no_unc
    assert "ozone" in ds_all_no_unc
    assert "logchl_unc" not in ds_all_no_unc
    assert "rho_w_unc" not in ds_all_no_unc

    # Preset "all" WITH uncertainties=1 includes uncertainty datasets.
    ds_all_unc = pj.resolve_v4_datasets({
        "polymer_kwargs": {"v4_dataset_preset": "all", "uncertainties": 1},
    })
    assert "logchl_unc" in ds_all_unc
    assert "rho_w_unc" in ds_all_unc

    monkeypatch.setattr(pj, "_dir_free_mb", lambda _p: 50_000.0)

    # uncertainties=1 allowed on native OLCI .SEN3 and MSI .SAFE in v4.
    olci = tmp_path / "S3A_OL_1_EFR.SEN3"
    olci.mkdir()
    assert pj._preflight({
        "input": str(olci),
        "sensor": "OLCI",
        "api": "v4",
        "output_dir": str(tmp_path),
        "ancillary": "none",
        "polymer_kwargs": {"uncertainties": 1},
    }) is None

    msi = tmp_path / "S2A_MSIL1C_2024.SAFE"
    msi.mkdir()
    assert pj._preflight({
        "input": str(msi),
        "sensor": "MSI",
        "api": "v4",
        "output_dir": str(tmp_path),
        "ancillary": "ECMWFT",
        "polymer_kwargs": {"uncertainties": 1},
    }) is None

    # uncertainties=1 blocked on unsupported v4 sensors (MERIS, MODIS, SNAP NetCDF, CSV).
    meris = tmp_path / "MER_RR__1P.N1"
    meris.write_text("x")
    err_meris = pj._preflight({
        "input": str(meris),
        "sensor": "MERIS",
        "api": "v4",
        "output_dir": str(tmp_path),
        "ancillary": "none",
        "polymer_kwargs": {"uncertainties": 1},
    })
    assert err_meris and "uncertainties=1" in err_meris

    snap_nc = tmp_path / "subset_olci.nc"
    snap_nc.write_text("x")
    err_snap = pj._preflight({
        "input": str(snap_nc),
        "sensor": "OLCI",
        "output_dir": str(tmp_path),
        "ancillary": "none",
        "polymer_kwargs": {"uncertainties": 1},
    })
    assert err_snap and "SNAP NetCDF" in err_snap

    csv_in = tmp_path / "points.csv"
    csv_in.write_text("LAT;LON;DETECTOR\n")
    err_csv = pj._preflight({
        "input": str(csv_in),
        "sensor": "OLCI",
        "output_dir": str(tmp_path),
        "ancillary": "none",
        "polymer_kwargs": {"uncertainties": 1},
    })
    assert err_csv and "ASCII CSV" in err_csv

    # Explicit uncertainty dataset without uncertainties=1 is blocked.
    err_exp_unc = pj._preflight({
        "input": str(olci),
        "sensor": "OLCI",
        "api": "v4",
        "output_dir": str(tmp_path),
        "ancillary": "none",
        "polymer_kwargs": {"datasets": ["latitude", "logchl_unc"]},
    })
    assert err_exp_unc and "uncertainties=1" in err_exp_unc

    # partial>=1 requires explicit pre-optimization datasets in v4.
    err_partial_default = pj._preflight({
        "input": str(olci),
        "sensor": "OLCI",
        "api": "v4",
        "output_dir": str(tmp_path),
        "ancillary": "none",
        "polymer_kwargs": {"partial": 1},
    })
    assert err_partial_default and "partial=1" in err_partial_default

    err_partial_opt = pj._preflight({
        "input": str(olci),
        "sensor": "OLCI",
        "api": "v4",
        "output_dir": str(tmp_path),
        "ancillary": "none",
        "polymer_kwargs": {"partial": 1, "datasets": ["latitude", "Rw443"]},
    })
    assert err_partial_opt and "Rw443" in err_partial_opt

    assert pj._preflight({
        "input": str(olci),
        "sensor": "OLCI",
        "api": "v4",
        "output_dir": str(tmp_path),
        "ancillary": "none",
        "polymer_kwargs": {"partial": 1, "datasets": ["latitude", "longitude", "bitmask", "Rtoa"]},
    }) is None


def test_preflight_msi_crop_must_cover_whole_pixels_with_v4(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: True)
    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: "nasa")
    safe = tmp_path / "S2A_MSIL1C_2024.SAFE"
    safe.mkdir()
    base = {"input": str(safe), "sensor": "MSI", "api": "v4", "ancillary": "nasa"}

    def check(res, **crop):
        return pj._preflight({**base, "resolution": res, "l1_kwargs": crop}) or ""

    assert "multiple of 6" in check("10", sline=0, eline=100)
    assert "multiple of 3" in check("20", scol=1)
    assert "multiple of" not in check("10", sline=6, eline=606, scol=0, ecol=-1)
    assert "multiple of" not in check("20", sline=3, eline=-4)
    assert "multiple of" not in check("60", sline=1, eline=8)


def test_preflight_pace_v5_band_lists_go_together(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: True)
    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: "nasa")
    src = tmp_path / "PACE_OCI_test.nc"
    src.write_bytes(b"x")
    cfg = {"input": str(src), "sensor": "PACE_OCI", "api": "v5", "ancillary": "nasa",
           "polymer_kwargs": {"bands_corr": [443, 555]}}
    assert "three band lists" in (pj._preflight(cfg) or "")
    cfg["polymer_kwargs"] = {}
    assert "three band lists" not in (pj._preflight(cfg) or "")


def test_csv_without_detector_column_is_refused_with_a_clear_message(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: True)
    src = tmp_path / "points.csv"
    src.write_text("LAT;LON\n1;2\n")
    err = pj._preflight({"input": str(src), "sensor": "MODIS", "api": "v4", "ancillary": "nasa"})
    assert err and "DETECTOR" in err


@pytest.mark.parametrize("sensor, warned", [("MODIS", True), ("VIIRS", True), ("SeaWiFS", True), ("OLCI", False)])
def test_csv_preflight_says_which_unit_the_toa_columns_need(tmp_path, sensor, warned):
    src = tmp_path / "points.csv"
    src.write_text("LAT;LON;DETECTOR\n1;2;0\n")
    res = pj.inspect_job_preflight({"input": str(src), "sensor": sensor, "api": "auto"})
    assert any("reflectances" in w for w in res["warnings"]) is warned


def test_apply_preset_fills_only_missing_parameters(monkeypatch):
    fake = types.ModuleType("polymer.params")
    fake.params_v3_5 = {"a": 1, "b": 2}
    package = types.ModuleType("polymer")
    package.params = fake
    monkeypatch.setitem(sys.modules, "polymer", package)
    monkeypatch.setitem(sys.modules, "polymer.params", fake)

    chosen = {"b": 9}
    pj.apply_preset({"preset": "v3_5"}, chosen)
    assert chosen == {"a": 1, "b": 9}
    pj.apply_preset({"preset": "none"}, chosen)
    with pytest.raises(ValueError, match="Unknown preset"):
        pj.apply_preset({"preset": "nope"}, {})


def test_ram_watchdog_is_off_without_a_limit():
    for limit in (None, "", 0, "abc"):
        assert pj._start_ram_watchdog(limit, "unused", "run") is None


@pytest.mark.skipif(not Path("/proc").is_dir(), reason="the watchdog reads /proc (Linux)")
def test_ram_watchdog_stops_a_job_over_the_limit(tmp_path, monkeypatch):
    stopped = threading.Event()
    monkeypatch.setattr(pj.procgroup, "group_pss_kb", lambda pgid: 10**9)
    monkeypatch.setattr(pj.os, "getpgrp", lambda: pj.os.getpid() + 1)  # never signal a real group
    monkeypatch.setattr(pj.os, "_exit", lambda code: stopped.set() or sys.exit(code))
    result = tmp_path / "result.json"
    stop = pj._start_ram_watchdog(1, str(result), "run")
    try:
        assert stopped.wait(5)
    finally:
        stop.set()
    assert "RAM" in result.read_text()


@pytest.mark.parametrize("sensor", ["modis", "viirs", "seawifs", "olci", "meris"])
def test_csv_reader_arguments_work_around_the_upstream_defects(monkeypatch, sensor):
    seen = {}

    def fake_reader(src, **kwargs):
        seen.update(kwargs)

    package, v4, ascii_mod, params = (types.ModuleType(n) for n in (
        "polymer", "polymer.v4", "polymer.v4.level1_ascii", "polymer.params"))
    level1 = types.ModuleType("polymer.v4.level1")
    level1.Level1 = None
    ascii_mod.Level1_ASCII = fake_reader
    ascii_mod.headers_default = {"F0": 1, "LAMBDA0": 2, "LAT": "LAT"}
    params.dir_static = Path("/data/auxdata/static")
    for module in (package, v4, ascii_mod, params, level1):
        monkeypatch.setitem(sys.modules, module.__name__, module)

    pj.build_level1({"input": "/data/input/points.csv", "sensor": sensor})
    if sensor in ("olci", "meris"):
        assert "headers" not in seen and "TOAR" not in seen
    else:
        assert seen["headers"] == {"LAT": "LAT"} and seen["TOAR"] == "reflectance"
        assert seen["additional_headers"] == ["DETECTOR"]
