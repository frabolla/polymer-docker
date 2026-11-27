"""Pure-Python helpers in polymer_job (no Polymer import needed)."""
import polymer_job as pj


def _cfg(name, sensor="auto", **extra):
    return {"input": f"/data/input/{name}", "sensor": sensor, **extra}


def test_resolve_sensor_autocorrects_prisma():
    assert pj.resolve_sensor(_cfg("PRS_L1_STD_OFFL_x.he5")) == "prisma"
    assert pj.resolve_sensor(_cfg("PRS_L2C_STD_x.he5")) == "prisma"
    assert pj.resolve_sensor(_cfg("S3A_OL_1_EFR.SEN3")) == "auto"
    assert pj.resolve_sensor(_cfg("whatever.nc", sensor="OLCI")) == "olci"


def test_resolve_sensor_detects_pace_oci_and_hypso():
    assert pj.resolve_sensor(_cfg("PACE_OCI.20240401T120000.L1B.nc")) == "pace_oci"
    assert pj.resolve_sensor(_cfg("pace_oci_test.nc")) == "pace_oci"
    assert pj.resolve_sensor(_cfg("HYPSO1_20240101_l1b.nc")) == "hypso"
    assert pj.resolve_sensor(_cfg("scene_hypso_capture.nc")) == "hypso"


def test_resolve_api_routing():
    assert pj.resolve_api(_cfg("PACE_OCI.20240401.nc")) == "v5"
    assert pj.resolve_api(_cfg("HYPSO1_scene.nc")) == "v5"
    assert pj.resolve_api(_cfg("S3A_OL_1_EFR.SEN3", sensor="OLCI")) == "v4"
    assert pj.resolve_api(_cfg("S3A_OL_1_EFR.SEN3", sensor="OLCI", api="auto")) == "v4"
    assert pj.resolve_api(_cfg("S3A_OL_1_EFR.SEN3", sensor="OLCI", api="v5")) == "v5"


def test_preflight_api_sensor_compatibility(tmp_path):
    pace = tmp_path / "PACE_OCI_test.nc"
    pace.write_bytes(b"x")
    err_pace = pj._preflight({"input": str(pace), "sensor": "PACE_OCI", "api": "v4"})
    assert err_pace and "v5" in err_pace

    hypso = tmp_path / "HYPSO_test.nc"
    hypso.write_bytes(b"x")
    err_hypso = pj._preflight({"input": str(hypso), "sensor": "HYPSO", "api": "v4"})
    assert err_hypso and "v5" in err_hypso

    prisma = tmp_path / "PRS_L1_STD_OFFL_test.he5"
    prisma.write_bytes(b"x")
    err_prisma = pj._preflight({"input": str(prisma), "sensor": "PRISMA", "api": "v5"})
    assert err_prisma and "OLCI, PACE OCI and HYPSO only" in err_prisma

    msi = tmp_path / "S2A_MSIL1C.SAFE"
    msi.mkdir()
    err_msi = pj._preflight({"input": str(msi), "sensor": "MSI", "api": "v5"})
    assert err_msi and "OLCI, PACE OCI and HYPSO only" in err_msi


def test_preflight_missing_input(tmp_path):
    err = pj._preflight({"input": str(tmp_path / "nope.he5"), "sensor": "OLCI"})
    assert err and "not found" in err


def test_preflight_prisma_missing_l2c(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "_has_meteo_credentials", lambda: True)
    l1 = tmp_path / "PRS_L1_STD_OFFL_20210101_20210101_0001.he5"
    l1.write_bytes(b"x")
    err = pj._preflight({"input": str(l1), "sensor": "auto"})
    assert err and "L2C companion" in err

    (tmp_path / "PRS_L2C_STD_20210101_20210101_0001.he5").write_bytes(b"x")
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

    assert pj._preflight({"input": str(l1), "sensor": "MSI", "landmask": "gsw"}) is None

    err_agg = pj._preflight({"input": str(l1), "sensor": "MSI", "landmask": "gsw", "gsw_agg": 3})
    assert err_agg and "power of 2" in err_agg

    err_thr = pj._preflight({"input": str(l1), "sensor": "MSI", "landmask": "gsw", "gsw_threshold": 150})
    assert err_thr and "between 0 and 100" in err_thr


def test_preflight_gsw_rejected_for_unsupported_sensor(tmp_path):
    l1 = tmp_path / "A2004181.L1C"
    l1.write_bytes(b"x")
    err = pj._preflight({"input": str(l1), "sensor": "MODIS", "landmask": "gsw"})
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


def test_auto_ancillary_kind(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert pj._auto_ancillary_kind() is None
    (tmp_path / ".cdsapirc").write_text("url: https://cds/api\nkey: abc\n")
    assert pj._auto_ancillary_kind() == "era5"
    (tmp_path / ".netrc").write_text(
        "machine urs.earthdata.nasa.gov login a password b\n"
    )
    assert pj._auto_ancillary_kind() == "nasa"  # Earthdata wins when both exist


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
    assert pj.safe_output_name("../config/.netrc") == ".netrc"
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
