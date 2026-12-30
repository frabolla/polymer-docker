"""PRISMA on Polymer v5 (and the other explicitly opened v5 Level-1 readers).

Covers the API choice for PRISMA, the explicit eoread readers used instead of
polymer.main.read_level1, the L2C companion preflight for both APIs and the v4
reader when v4 is chosen explicitly. Polymer and eoread are replaced by fake
modules, so no scientific stack is needed (the name-dispatch regression test at
the end runs only where hygeos-core is installed, e.g. in the container image).
"""
import sys
import types
from pathlib import Path

import pytest

import polymer_job as pj

L1_NAME = "PRS_L1_STD_OFFL_20210721102700_20210721102705_0001.he5"
L2C_NAME = "PRS_L2C_STD_20210721102700_20210721102705_0001.he5"


def _prisma(tmp_path, l2c=True, creds=True, monkeypatch=None, **extra):
    l1 = tmp_path / L1_NAME
    l1.write_bytes(b"x")
    if l2c:
        (tmp_path / L2C_NAME).write_bytes(b"x")
    if monkeypatch is not None:
        monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: creds)
        monkeypatch.setattr(pj, "_has_cds_credentials", lambda: False)
        monkeypatch.setattr(pj, "_has_meteo_credentials", lambda: creds)
    return {"input": str(l1), "sensor": "auto", "api": "auto", "ancillary": "auto", **extra}


# --------------------------------------------------------------- API selection
def test_prisma_auto_uses_v5():
    cfg = {"input": f"/data/input/{L1_NAME}", "sensor": "auto", "api": "auto"}
    assert pj.resolve_sensor(cfg) == "prisma"
    assert pj.resolve_api(cfg) == "v5"
    assert pj.resolve_api({**cfg, "sensor": "PRISMA"}) == "v5"
    assert pj.resolve_api({**cfg, "ancillary": "ERA5"}) == "v5"


def test_prisma_explicit_api_choice_wins():
    cfg = {"input": f"/data/input/{L1_NAME}", "sensor": "PRISMA"}
    assert pj.resolve_api({**cfg, "api": "v4"}) == "v4"
    assert pj.resolve_api({**cfg, "api": "v5"}) == "v5"


@pytest.mark.parametrize(
    "extra",
    [
        {"fmt": "hdf4"},
        {"output_name": "prisma_out.hdf"},
        {"external_mask_path": "/data/auxdata/masks/m.npy"},
        {"custom_mask_regions": [{"sline": 0, "eline": 10, "scol": 0, "ecol": 10}]},
        {"polymer_kwargs": {"v4_dataset_preset": "all"}},
        {"polymer_kwargs": {"datasets": ["Rw", "bitmask"]}},
    ],
)
def test_prisma_auto_falls_back_to_v4_only_for_v4_only_options(extra):
    cfg = {"input": f"/data/input/{L1_NAME}", "sensor": "auto", "api": "auto", **extra}
    assert pj.resolve_api(cfg) == "v4"


def test_prisma_without_credentials_is_blocked_not_sent_to_v4(tmp_path, monkeypatch):
    cfg = _prisma(tmp_path, creds=False, monkeypatch=monkeypatch)
    assert pj.resolve_api(cfg) == "v5"  # no silent fallback to v4
    err = pj._preflight(cfg)
    assert err and "NASA Earthdata" in err and "v4 and v5" in err
    # Same block when v4 is chosen explicitly: v4 PRISMA needs meteo data too.
    err_v4 = pj._preflight({**cfg, "api": "v4"})
    assert err_v4 and "v4 and v5" in err_v4


def test_prisma_v5_preflight_ok_with_credentials_and_l2c(tmp_path, monkeypatch):
    cfg = _prisma(tmp_path, monkeypatch=monkeypatch)
    assert pj._preflight(cfg) is None
    assert pj._preflight({**cfg, "api": "v4"}) is None


# --------------------------------------------------------------- L2C companion
@pytest.mark.parametrize("api", ["v4", "v5"])
def test_prisma_missing_l2c_blocked_for_both_apis(tmp_path, monkeypatch, api):
    cfg = _prisma(tmp_path, l2c=False, monkeypatch=monkeypatch, api=api)
    err = pj._preflight(cfg)
    assert err and "L2C companion" in err and L2C_NAME in err


def test_prisma_l2c_lookup_matches_each_reader(tmp_path):
    l1 = tmp_path / L1_NAME
    l1.write_bytes(b"x")
    assert pj.prisma_l2c_companion(l1, "v5") is None
    assert pj.prisma_l2c_companion(l1, "v4") is None

    # A renamed L2C with the same acquisition start time: eoread (v5) finds it,
    # polymer.v4.level1_prisma (exact name only) does not.
    other = tmp_path / "PRS_L2C_STD_20210721102700_20210721102705_0001_copy.he5"
    other.write_bytes(b"x")
    assert pj.prisma_l2c_companion(l1, "v5") == other
    assert pj.prisma_l2c_companion(l1, "v4") is None

    exact = tmp_path / L2C_NAME
    exact.write_bytes(b"x")
    assert pj.prisma_l2c_companion(l1, "v5") == exact
    assert pj.prisma_l2c_companion(l1, "v4") == exact


def test_prisma_v5_timestamp_fallback_is_not_ambiguous(tmp_path):
    l1 = tmp_path / L1_NAME
    l1.write_bytes(b"x")
    for suffix in ("a", "b"):
        (tmp_path / f"PRS_L2C_STD_20210721102700_20210721102705_{suffix}.he5").write_bytes(b"x")
    assert pj.prisma_l2c_companion(l1, "v5") is None  # two candidates: none chosen


def test_prisma_v5_preflight_accepts_timestamp_matched_l2c(tmp_path, monkeypatch):
    cfg = _prisma(tmp_path, l2c=False, monkeypatch=monkeypatch)
    (tmp_path / "PRS_L2C_STD_20210721102700_20210721102705_9999.he5").write_bytes(b"x")
    assert pj._preflight(cfg) is None  # v5 (auto)
    err = pj._preflight({**cfg, "api": "v4"})
    assert err and "exact name" in err


def test_prisma_l2_file_selected_as_input(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "_has_meteo_credentials", lambda: True)
    monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: True)
    l2c = tmp_path / L2C_NAME
    l2c.write_bytes(b"x")
    err = pj._preflight({"input": str(l2c), "sensor": "auto", "ancillary": "NASA"})
    assert err and "Level-1" in err


# --------------------------------------------------------------- v5 readers
EXPECTED_V5_READERS = {
    "prisma": ("eoread.readers.prisma", "Level1_PRISMA"),
    "pace_oci": ("eoread.readers.pace", "Level1B_PACE_OCI"),
    "hypso": ("eoread.readers.hypso", "Level1B_HYPSO"),
    "sgli": ("eoread.readers.sgli", "Level1B_SGLI"),
    "venus": ("eoread.readers.venus", "Level1C_VENUS"),
    "enmap": ("polymer.sensors.enmap", "Level1B_EnMAP"),
    "modis": ("eoread.readers.nasa", "Level1_NASA"),
    "viirs": ("eoread.readers.nasa", "Level1_NASA"),
    "seawifs": ("eoread.readers.nasa", "Level1_NASA"),
    "hawkeye": ("eoread.readers.nasa", "Level1_NASA"),
}


def test_v5_reader_table():
    for sensor, reader in EXPECTED_V5_READERS.items():
        assert pj.v5_level1_reader(sensor) == reader, sensor
    for sensor in ("olci", "msi", "meris", "landsat8", "hico", "auto", ""):
        assert pj.v5_level1_reader(sensor) is None, sensor


def _install_fake_reader(monkeypatch, module_name, class_name, calls):
    class FakeReader:
        def __new__(cls, path, **kw):
            calls.append((class_name, Path(path), kw))
            return {"opened_by": class_name}

    mod = types.ModuleType(module_name)
    setattr(mod, class_name, FakeReader)
    parts = module_name.split(".")
    for i in range(1, len(parts)):
        parent = ".".join(parts[:i])
        if parent not in sys.modules:
            monkeypatch.setitem(sys.modules, parent, types.ModuleType(parent))
    monkeypatch.setitem(sys.modules, module_name, mod)


@pytest.mark.parametrize(
    "sensor,fname",
    [
        ("PRISMA", L1_NAME),
        ("PACE_OCI", "PACE_OCI.20250430T130447.L1B.V3.nc"),
        ("HYPSO", "vancouver_2022-07-30_1825Z-l1b.nc"),
        ("SGLI", "GC1SG1_201912050159F05712_1BSG_VNRDQ_1007.h5"),
        ("VENUS", "VENUS-XS_20230116-112657-000_L1C_VILAINE_C_V3-1"),
    ],
)
def test_v5_level1_input_opens_explicit_reader(monkeypatch, sensor, fname):
    module_name, class_name = EXPECTED_V5_READERS[sensor.lower()]
    calls = []
    _install_fake_reader(monkeypatch, module_name, class_name, calls)
    cfg = {"input": f"/data/input/{fname}", "sensor": sensor}
    ds = pj._v5_level1_input(cfg, chunks=500, level1_kwargs={"verbose": True})
    assert ds == {"opened_by": class_name}
    assert calls == [(class_name, Path(cfg["input"]), {"chunks": 500, "verbose": True})]


def test_v5_level1_input_prisma_autodetected(monkeypatch):
    calls = []
    _install_fake_reader(monkeypatch, "eoread.readers.prisma", "Level1_PRISMA", calls)
    ds = pj._v5_level1_input({"input": f"/data/input/{L1_NAME}", "sensor": "auto"})
    assert ds == {"opened_by": "Level1_PRISMA"}
    assert calls[0][2] == {}  # no chunks: reader default


@pytest.mark.parametrize(
    "sensor,fname",
    [
        ("OLCI", "S3A_OL_1_EFR____20160720T093226_20160720T093526_20241003T153523_0179_006_307_1980_MAR_R_NT_004.SEN3"),
        ("MSI", "S2B_MSIL1C_20250320T104639_N0511_R051_T31UDS_20250320T142408.SAFE"),
        ("HICO", "H2014069115230.L1B_ISS.nc"),
    ],
)
def test_v5_level1_input_path_for_name_dispatched_sensors(sensor, fname):
    cfg = {"input": f"/data/input/{fname}", "sensor": sensor}
    assert pj._v5_level1_input(cfg, chunks=500) == Path(cfg["input"])


def _fake_run_polymer(monkeypatch, captured):
    mod_v5 = types.ModuleType("polymer.main")

    def fake_run_polymer(level1, **kw):
        captured["level1"] = level1
        captured.update(kw)
        return Path("/data/output/out.nc")

    mod_v5.run_polymer = fake_run_polymer
    monkeypatch.setitem(sys.modules, "polymer", types.ModuleType("polymer"))
    monkeypatch.setitem(sys.modules, "polymer.main", mod_v5)


def test_run_v5_prisma_passes_opened_dataset(tmp_path, monkeypatch):
    calls, captured = [], {}
    _install_fake_reader(monkeypatch, "eoread.readers.prisma", "Level1_PRISMA", calls)
    _fake_run_polymer(monkeypatch, captured)
    monkeypatch.setattr(pj, "prisma_v5_flips", lambda path: "")  # no flip for this file
    pj._run_v5(
        {
            "input": f"/data/input/{L1_NAME}",
            "sensor": "auto",
            "output_dir": str(tmp_path),
            "ancillary": "none",
            "l1_kwargs": {"sline": 100, "eline": 400, "scol": 50, "ecol": -1},
            "v5_kwargs": {"chunks": 256},
        },
        {},
    )
    assert captured["level1"] == {"opened_by": "Level1_PRISMA"}
    assert calls[0][2] == {"chunks": 256}
    # Crop -> v5 roi on the eoread (y, x) dims; split_bands left to the
    # sensor default (False for hyperspectral PRISMA).
    assert captured["roi"] == {"y": slice(100, 400), "x": slice(50, None)}
    assert captured["split_bands"] is None
    assert "level1_kwargs" not in captured  # ignored by run_polymer for datasets


def test_run_v5_msi_keeps_path_and_level1_kwargs(tmp_path, monkeypatch):
    captured = {}
    _fake_run_polymer(monkeypatch, captured)
    src = "/data/input/S2B_MSIL1C_20250320T104639_N0511_R051_T31UDS_20250320T142408.SAFE"
    pj._run_v5(
        {"input": src, "sensor": "MSI", "resolution": "20", "output_dir": str(tmp_path), "ancillary": "none"},
        {},
    )
    assert captured["level1"] == Path(src)
    assert captured["level1_kwargs"] == {"resolution": 20}


# --------------------------------------------------------------- v4 reader
def test_prisma_explicit_v4_uses_v4_reader(monkeypatch):
    calls = []

    class FakeV4Reader:
        def __init__(self, path, **kw):
            calls.append((path, kw))

    for name in ("polymer", "polymer.v4"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    lvl1 = types.ModuleType("polymer.v4.level1")
    lvl1.Level1 = object
    prisma_v4 = types.ModuleType("polymer.v4.level1_prisma")
    prisma_v4.Level1_PRISMA = FakeV4Reader
    monkeypatch.setitem(sys.modules, "polymer.v4.level1", lvl1)
    monkeypatch.setitem(sys.modules, "polymer.v4.level1_prisma", prisma_v4)

    cfg = {"input": f"/data/input/{L1_NAME}", "sensor": "auto", "api": "v4", "ancillary": "none"}
    assert pj.resolve_api(cfg) == "v4"
    l1 = pj.build_level1(cfg)
    assert isinstance(l1, FakeV4Reader)
    assert calls and calls[0][0] == cfg["input"]


# --------------------------------------------------------------- UPG-01 regression
NAME_DISPATCH_CASES = [
    # (sensor, real product name, dispatched by read_level1?)
    ("prisma", L1_NAME, False),
    ("pace_oci", "PACE_OCI.20250430T130447.L1B.V3.nc", False),
    ("hypso", "vancouver_2022-07-30_1825Z-l1b.nc", False),
    ("sgli", "GC1SG1_201912050159F05712_1BSG_VNRDQ_1007.h5", False),
    ("venus", "VENUS-XS_20230116-112657-000_L1C_VILAINE_C_V3-1", False),
    ("olci", "S3A_OL_1_EFR____20160720T093226_20160720T093526_20241003T153523_0179_006_307_1980_MAR_R_NT_004.SEN3", True),
    ("msi", "S2B_MSIL1C_20250320T104639_N0511_R051_T31UDS_20250320T142408.SAFE", True),
    ("meris", "ENV_ME_1_RRG____20071102T084033_20071102T092429_________________2636_063_050______DSI_R_NT____.SEN3", True),
    ("hico", "H2014069115230.L1B_ISS.nc", True),
    ("landsat8", "LC08_L1TP_044034_20250620_20250627_02_T1", True),
]


def _read_level1_dispatches(name: str) -> bool:
    """What polymer.main.read_level1 does with the name before opening any file."""
    from hygeos_core.geo.product_name import get_pattern

    try:
        pattern = get_pattern(Path(name).stem)
    except Exception:
        return False  # "No pattern matches product ID"
    reader = pattern.get("reader")
    # read_level1 asserts the reader then calls reader.split(): a NaN cell
    # (PACE-OCI row without reader) passes the assert and fails on split().
    return isinstance(reader, str) and bool(reader.strip()) and reader.strip() != "_"


@pytest.mark.parametrize("sensor,name,dispatched", NAME_DISPATCH_CASES)
def test_read_level1_name_dispatch_regression(sensor, name, dispatched):
    pytest.importorskip("hygeos_core.geo.product_name")
    assert _read_level1_dispatches(name) is dispatched, (
        f"hygeos-core now {'dispatches' if not dispatched else 'rejects'} {name}: "
        "review _V5_EXPLICIT_READERS"
    )
    # Every product that read_level1 cannot dispatch must be opened explicitly.
    assert (pj.v5_level1_reader(sensor) is not None) is (not dispatched)


# --------------------------------------------------------------- UPG-08: v5 crop orientation
def test_build_v5_roi_mirrors_flipped_axes():
    l1 = {"sline": 100, "eline": 400, "scol": 50, "ecol": -1}
    assert pj.build_v5_roi(l1) == {"y": slice(100, 400), "x": slice(50, None)}
    assert pj.build_v5_roi(l1, "x") == {"y": slice(100, 400), "x": slice(None, -50)}
    assert pj.build_v5_roi(l1, "y") == {"y": slice(-400, -100), "x": slice(50, None)}
    assert pj.build_v5_roi({"sline": 0, "eline": 200}, "y") == {"y": slice(-200, None)}
    assert pj.build_v5_roi({}, "yx") is None


@pytest.mark.parametrize("flips", ["", "y", "x", "yx"])
@pytest.mark.parametrize(
    "l1",
    [
        {"sline": 3, "eline": 9, "scol": 2, "ecol": 7},
        {"sline": 0, "eline": 5},
        {"scol": 4},
        {"sline": 6, "eline": -1, "scol": 0, "ecol": 3},
    ],
)
def test_v5_roi_selects_the_same_pixels_as_the_v4_crop(flips, l1):
    np = pytest.importorskip("numpy")
    native = np.arange(12 * 10).reshape(12, 10)  # v4 grid: one id per pixel
    canonical = native
    if "y" in flips:
        canonical = canonical[::-1, :]
    if "x" in flips:
        canonical = canonical[:, ::-1]
    crop = pj._native_crop(l1)
    ys = slice(*crop.get("y", (0, None)))
    xs = slice(*crop.get("x", (0, None)))
    roi = pj.build_v5_roi(l1, flips)
    got = canonical[roi.get("y", slice(None)), roi.get("x", slice(None))]
    assert sorted(got.ravel()) == sorted(native[ys, xs].ravel())


def _write_prisma_geo(path, lat_rows_increase, lon_cols_increase, shape=(6, 5)):
    h5py = pytest.importorskip("h5py")
    np = pytest.importorskip("numpy")
    ny, nx = shape
    lat = np.linspace(45.0, 45.5, ny)[:, None] * np.ones((1, nx))
    lon = np.linspace(10.0, 10.5, nx)[None, :] * np.ones((ny, 1))
    if not lat_rows_increase:
        lat = lat[::-1, :]
    if not lon_cols_increase:
        lon = lon[:, ::-1]
    with h5py.File(path, "w") as f:
        g = f.create_group(pj._PRISMA_HCO_GEO)
        g["Latitude_VNIR"] = lat.astype("float32")
        g["Longitude_VNIR"] = lon.astype("float32")


@pytest.mark.parametrize(
    "lat_up,lon_up,expected",
    [(True, True, ""), (False, True, "y"), (True, False, "x"), (False, False, "yx")],
)
def test_prisma_v5_flips_mirror_eoread_orientation(tmp_path, lat_up, lon_up, expected):
    p = tmp_path / L1_NAME
    _write_prisma_geo(p, lat_up, lon_up)
    assert pj.prisma_v5_flips(p) == expected
    assert pj.v5_native_flips({"input": str(p), "sensor": "auto"}) == expected


def test_run_v5_prisma_crop_is_mapped_to_the_reoriented_grid(tmp_path, monkeypatch):
    calls, captured = [], {}
    _install_fake_reader(monkeypatch, "eoread.readers.prisma", "Level1_PRISMA", calls)
    _fake_run_polymer(monkeypatch, captured)
    p = tmp_path / L1_NAME
    _write_prisma_geo(p, lat_rows_increase=True, lon_cols_increase=False)  # eoread flips x
    pj._run_v5(
        {
            "input": str(p),
            "sensor": "auto",
            "output_dir": str(tmp_path),
            "ancillary": "none",
            "l1_kwargs": {"sline": 100, "eline": 400, "scol": 50, "ecol": 300},
        },
        {},
    )
    assert captured["roi"] == {"y": slice(100, 400), "x": slice(-300, -50)}


@pytest.mark.parametrize(
    "fname,sensor,flips",
    [
        ("S2B_MSIL1C_20250320T104639_N0511_R051_T31UDS_20250320T142408.SAFE", "MSI", "y"),
        ("LC08_L1TP_044034_20250620_20250627_02_T1", "LANDSAT8", "y"),
        ("MER_RR__1PRACR20080101_100000_000026252065_00122_30500_0000.N1", "MERIS", "y"),
        ("VENUS-XS_20230116-112657-000_L1C_VILAINE_C_V3-1", "VENUS", "y"),
        ("vancouver_2022-07-30_1825Z-l1b.nc", "HYPSO", "y"),
        ("PACE_OCI.20250430T130447.L1B.V3.nc", "PACE_OCI", ""),
    ],
)
def test_v5_static_flips(fname, sensor, flips):
    cfg = {"input": f"/data/input/{fname}", "sensor": sensor}
    assert pj.v5_crop_supported(cfg)
    assert pj.v5_native_flips(cfg) == flips


CROP = {"sline": 10, "eline": 200}
OLCI_NAME = "S3A_OL_1_EFR____20160720T093226_20160720T093526_20241003T153523_0179_006_307_1980_MAR_R_NT_004.SEN3"


@pytest.mark.parametrize(
    "fname,sensor,api",
    [
        (L1_NAME, "auto", "v5"),  # PRISMA: mapped per file
        ("S2B_MSIL1C_20250320T104639_N0511_R051_T31UDS_20250320T142408.SAFE", "MSI", "v5"),
        ("MER_RR__1PRACR20080101_100000_000026252065_00122_30500_0000.N1", "MERIS", "v5"),
        (OLCI_NAME, "OLCI", "v4"),  # flip decided per file by eoread: crop is v4-only
        ("ENV_ME_1_RRG____20071102T084033_20071102T092429_________________2636_063_050______DSI_R_NT____.SEN3", "MERIS", "v4"),
        ("H2014069115230.L1B_ISS.nc", "HICO", "v4"),
        ("A2024001120000.L1C.nc", "MODIS", "v4"),
        ("GC1SG1_201912050159F05712_1BSG_VNRDQ_1007.h5", "SGLI", "v5"),  # v5-only: no fallback
    ],
)
def test_auto_api_with_crop(fname, sensor, api):
    cfg = {"input": f"/data/input/{fname}", "sensor": sensor, "api": "auto", "l1_kwargs": dict(CROP)}
    assert pj.resolve_api(cfg) == api
    # Without a crop every v5-capable sensor stays on v5.
    assert pj.resolve_api({**cfg, "l1_kwargs": {}}) == "v5"


def test_preflight_rejects_v5_crop_without_orientation_mapping(tmp_path, monkeypatch):
    monkeypatch.setattr(pj, "_has_nasa_credentials", lambda: True)
    monkeypatch.setattr(pj, "_auto_ancillary_kind", lambda: "nasa")
    olci = tmp_path / OLCI_NAME
    olci.mkdir()
    cfg = {"input": str(olci), "sensor": "OLCI", "api": "v5", "ancillary": "NASA", "l1_kwargs": dict(CROP)}
    err = pj._preflight(cfg)
    assert err and "cannot crop" in err and "OLCI" in err
    assert pj._preflight({**cfg, "l1_kwargs": {}}) is None
    assert pj._preflight({**cfg, "api": "auto"}) is None  # auto -> v4 crop

    sgli = tmp_path / "GC1SG1_201912050159F05712_1BSG_VNRDQ_1007.h5"
    sgli.write_bytes(b"x")
    err = pj._preflight({"input": str(sgli), "sensor": "SGLI", "api": "auto", "ancillary": "NASA", "l1_kwargs": dict(CROP)})
    assert err and "cannot crop" in err


def test_run_v5_refuses_unmapped_crop(tmp_path, monkeypatch):
    _fake_run_polymer(monkeypatch, {})
    with pytest.raises(ValueError, match="cannot crop"):
        pj._run_v5(
            {"input": f"/data/input/{OLCI_NAME}", "sensor": "OLCI", "output_dir": str(tmp_path),
             "ancillary": "none", "l1_kwargs": dict(CROP)},
            {},
        )


# --------------------------------------------------------------- low-RAM radiance cubes
def test_low_ram_cubes_leave_an_unknown_reader_untouched():
    mod = types.ModuleType("reader_without_lazy_dset")
    assert pj._use_low_ram_prisma_cubes(mod) is False
    assert vars(mod).get("_lazy_dset") is None


def test_low_ram_cubes_applied_once_and_only_to_the_cubes():
    calls = []

    def original(path, h5file, name, chunks=None):
        calls.append((name, chunks))
        return "original"

    mod = types.ModuleType("reader")
    mod._lazy_dset = original
    assert pj._use_low_ram_prisma_cubes(mod) is True
    patched = mod._lazy_dset
    assert pj._use_low_ram_prisma_cubes(mod) is True
    assert mod._lazy_dset is patched
    assert patched("f", {}, "g/VNIR_PIXEL_SAT_ERR_MATRIX") == "original"
    assert patched("f", {}, "g/Latitude_VNIR", (500, 500)) == "original"
    assert calls == [("g/VNIR_PIXEL_SAT_ERR_MATRIX", None), ("g/Latitude_VNIR", (500, 500))]


def _tiny_prisma(folder: Path) -> Path:
    """A small product with the structure read by eoread: overlapping VNIR / SWIR bands."""
    import h5py
    import numpy as np

    rng = np.random.default_rng(0)
    ny, nx = 12, 10
    l1, l2c = folder / L1_NAME, folder / L2C_NAME
    lat = np.linspace(41, 40, ny)[:, None] * np.ones((1, nx))
    lon = np.linspace(12, 13, nx)[None, :] * np.ones((ny, 1))
    with h5py.File(l1, "w") as f:
        f.attrs["Product_ID"] = np.bytes_("PRS_L1_STD")
        f.attrs["Product_StartTime"] = np.bytes_("2021-07-21T10:27:00.000000")
        data = f.create_group("HDFEOS/SWATHS/PRS_L1_HCO/Data Fields")
        geo = f.create_group("HDFEOS/SWATHS/PRS_L1_HCO/Geolocation Fields")
        for key, cw in {"Vnir": [977.0, 967.0, 500.0, 406.0, 0.0], "Swir": [1100.0, 972.0, 943.0, 0.0]}.items():
            f.attrs[f"List_Cw_{key}"] = np.array(cw, "float32")
            f.attrs[f"List_Fwhm_{key}"] = np.full(len(cw), 10.0, "float32")
            f.attrs[f"ScaleFactor_{key}"] = np.float32(97.3)
            f.attrs[f"Offset_{key}"] = np.float32(1.7)
            cube = rng.integers(0, 65535, (ny, len(cw), nx), dtype="uint16")
            cube[3, :, 4] = 65535  # invalid pixel
            # One compressed chunk for the whole cube, as in the real product.
            data.create_dataset(f"{key.upper()}_Cube", data=cube, chunks=cube.shape, compression="gzip")
            data[f"{key.upper()}_PIXEL_SAT_ERR_MATRIX"] = np.zeros(cube.shape, "uint8")
        for mask in ("LandCover_Mask", "Cloud_Mask"):
            data[mask] = np.zeros((ny, nx), "uint8")
        geo["Latitude_VNIR"], geo["Longitude_VNIR"] = lat, lon
    with h5py.File(l2c, "w") as f:
        g = f.create_group("HDFEOS/SWATHS/PRS_L2C_HCO/Geometric Fields")
        for name in ("Solar_Zenith_Angle", "Observing_Angle", "Rel_Azimuth_Angle"):
            g[name] = np.full((ny, nx), 30.0)
    return l1


def test_low_ram_cubes_give_the_same_bytes_as_eoread(tmp_path, monkeypatch):
    """The data handed to Polymer must be exactly eoread's: every band, SWIR included."""
    prisma = pytest.importorskip("eoread.readers.prisma")
    l1 = _tiny_prisma(tmp_path)
    released = prisma.Level1_PRISMA(l1)
    released = {v: (released[v].dims, released[v].chunks, released[v].values) for v in released.variables}

    monkeypatch.setattr(prisma, "_lazy_dset", prisma._lazy_dset)  # restored after the test
    ds = pj._v5_level1_input({"input": str(l1), "sensor": "PRISMA"})
    assert getattr(prisma._lazy_dset, "_polymer_gui", False)
    assert list(ds.variables) == list(released)
    assert ds["Ltoa"].sizes["bands"] == 7
    for name, (dims, chunks, values) in released.items():
        assert ds[name].dims == dims and ds[name].chunks == chunks, name
        assert ds[name].dtype == values.dtype, name
        assert ds[name].values.tobytes() == values.tobytes(), name


def test_low_ram_cubes_read_a_cube_only_when_one_of_its_bands_is_used(tmp_path, monkeypatch):
    prisma = pytest.importorskip("eoread.readers.prisma")
    l1 = _tiny_prisma(tmp_path)
    monkeypatch.setattr(prisma, "_lazy_dset", prisma._lazy_dset)
    read = []
    getitem = pj._PrismaCube.__getitem__
    monkeypatch.setattr(
        pj._PrismaCube, "__getitem__",
        lambda self, key: (read.append(self.h5path.rsplit("/", 1)[-1]), getitem(self, key))[1],
    )
    ds = pj._v5_level1_input({"input": str(l1), "sensor": "PRISMA"})
    assert read == []
    vnir = ds.bands_group.values == "bands_vnir"
    ds["Ltoa"].isel(bands=vnir).values
    assert set(read) == {"VNIR_Cube"}
    ds["Ltoa"].isel(bands=~vnir).values
    assert set(read) == {"VNIR_Cube", "SWIR_Cube"}
