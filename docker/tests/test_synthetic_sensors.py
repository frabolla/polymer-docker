"""Synthetic smoke tests for all supported Polymer sensors (v4 and v5).

Two tiers of tests live here:
1. Pure-Python contract tests (filename autodetection and polymer_job sensor
   routing), which always run — including in the lean local/CI environment.
2. Full atmospheric-correction smoke tests using synthetic in-memory/CSV/xarray
   scenes for every supported v4 sensor (OLCI, MSI, MERIS, MODIS, VIIRS,
   SeaWiFS, PRISMA, LANDSAT8/OLI, HICO) and v5 sensor (OLCI, PACE_OCI, HYPSO).
   These skip cleanly when Polymer's compiled Cython extensions are absent
   (outside the Docker image) and run in full inside the container.
"""
from __future__ import annotations

from collections import OrderedDict
from datetime import datetime
import importlib.util
from pathlib import Path
import sys

import numpy as np
import pytest

# Ensure `docker/app` (for `polymer_job`) is importable, and fall back to
# repo root for `polymer.*` only if not already installed in site-packages.
REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "docker" / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))

import polymer_job


def _load_v4_level1_class():
    """Load polymer/v4/level1.py directly without triggering polymer/__init__.py check_dependencies()."""
    spec = importlib.util.spec_from_file_location(
        "_polymer_v4_level1_standalone",
        REPO_ROOT / "polymer" / "v4" / "level1.py",
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.Level1


Level1 = _load_v4_level1_class()


# ---------------------------------------------------------------------------
# Tier 1: Pure-Python sensor autodetect & job routing (always runs)
# ---------------------------------------------------------------------------

AUTODETECT_SAMPLES = [
    ("S3A_OL_1_EFR____20240101T100000_20240101T100300_20240101T120000_0179_100_001_1980_MAR_O_NT_003.SEN3", "olci"),
    ("S3B_OL_1_ERR____20240101T100000_20240101T100300_20240101T120000_0179_100_001_1980_MAR_O_NT_003.SEN3", "olci"),
    ("S2A_MSIL1C_20240101T100000_N0510_R051_T31UDS_20240101T120000.SAFE", "msi"),
    ("S2B_MSIL1C_20240101T100000_N0510_R051_T31UDS_20240101T120000.SAFE", "msi"),
    ("S2C_MSIL1C_20250101T100000_N0511_R051_T31UDS_20250101T120000.SAFE", "msi"),
    ("MER_RR__1PRACR20050501_092849_000026372036_00480_16566_0000.N1", "meris"),
    ("MER_FR__1PRACR20050501_092849_000026372036_00480_16566_0000.N1", "meris"),
    ("ENV_ME_1_FRG____20050501T092849_20050501T093149_20180101T000000_0180_037_079______LR1_R_NT_004.SEN3", "meris"),
    ("A2004181120500.L1C", "modis"),
    ("V2020001120000.L1C", "viirs"),
    ("SNPP_VIIRS.20200101T120000.L1C.nc", "viirs"),
    ("S2004181120500.L1C", "seawifs"),
    ("LC08_L1TP_191030_20200101_20200101_01_T1", "landsat8"),
]


def test_polymer_has_no_direct_numpy_trapz_calls():
    """Ensure polymer/ does not call removed np.trapz() directly under NumPy 2.x."""
    offenders = [
        str(p.relative_to(REPO_ROOT))
        for p in (REPO_ROOT / "polymer").rglob("*.py")
        if "np.trapz(" in p.read_text(encoding="utf-8", errors="ignore")
    ]
    assert offenders == []


@pytest.mark.parametrize("filename,expected_sensor", AUTODETECT_SAMPLES)
def test_level1_autodetect_all_sensors(filename: str, expected_sensor: str):
    l1 = Level1(filename)
    assert l1.sensor == expected_sensor


@pytest.mark.parametrize(
    "sensor,expected_api",
    [
        ("OLCI", "v5"),
        ("MSI", "v5"),
        ("MERIS", "v5"),
        ("MODIS", "v5"),
        ("VIIRS", "v5"),
        ("SeaWiFS", "v5"),
        ("PRISMA", "v5"),
        ("LANDSAT8", "v5"),
        ("HICO", "v5"),
        ("PACE_OCI", "v5"),
        ("HYPSO", "v5"),
        ("ENMAP", "v5"),
        ("SGLI", "v5"),
        ("VENUS", "v5"),
        ("HAWKEYE", "v5"),
    ],
)
def test_polymer_job_supported_sensors_api_resolution(sensor: str, expected_api: str):
    cfg = {"sensor": sensor, "api": "auto", "input": "/data/input/dummy"}
    assert polymer_job.resolve_api(cfg) == expected_api


# ---------------------------------------------------------------------------
# Tier 2: Full Polymer v4 synthetic pipeline (requires compiled Cython)
# ---------------------------------------------------------------------------

V4_SENSORS = [
    "OLCI",
    "MSI",
    "MERIS",
    "MODIS",
    "VIIRS",
    "SeaWiFS",
    "PRISMA",
    "OLI",
    "HICO",
]


def _synthetic_rtoa(bands: list[int | float], h: int, w: int) -> np.ndarray:
    """Create a physically plausible clear-water TOA reflectance cube."""
    wav = np.asarray(bands, dtype="float32")
    # Rayleigh + water-like monotonic decay from blue to NIR/SWIR
    spectrum = (0.06 * (443.0 / np.maximum(wav, 400.0)) ** 2.2 + 0.005).astype("float32")
    cube = np.broadcast_to(spectrum, (h, w, len(bands))).copy()
    return cube


class _SyntheticLevel1:
    """Minimal Level1_base-compatible reader yielding synthetic water blocks."""

    def __init__(self, sensor: str, height: int = 6, width: int = 6):
        self.sensor = sensor
        self.height = height
        self.width = width
        self.shape = (height, width)
        self.sline = 0
        self.scol = 0
        self.filename = f"synthetic_{sensor}.dat"

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def attributes(self, fmt: str = "%Y-%m-%d %H:%M:%S") -> OrderedDict:
        return OrderedDict([
            ("l1_filename", self.filename),
            ("sensor", self.sensor),
            ("start_time", datetime(2024, 6, 15, 10, 30, 0).strftime(fmt)),
        ])

    def blocks(self, bands: list[int | float]):
        from polymer.v4.block import Block
        from polymer.v4.bodhaine import rod

        h, w = self.height, self.width
        block = Block(size=(h, w), offset=(0, 0), bands=list(bands))
        block.Rtoa = _synthetic_rtoa(bands, h, w)
        wav_1d = np.asarray(bands, dtype="float32")
        block.wavelen = np.broadcast_to(wav_1d, (h, w, len(bands))).copy()
        block.cwavelen = wav_1d

        tau_1d = np.asarray([rod(float(b)) for b in bands], dtype="float32")
        block.tau_r = np.broadcast_to(tau_1d, (h, w, len(bands))).copy()

        block.bitmask = np.zeros((h, w), dtype="uint16")
        block.latitude = np.full((h, w), 43.0, dtype="float32")
        block.longitude = np.full((h, w), 12.0, dtype="float32")
        block.sza = np.full((h, w), 30.0, dtype="float32")
        block.vza = np.full((h, w), 15.0, dtype="float32")
        block.saa = np.full((h, w), 150.0, dtype="float32")
        block.vaa = np.full((h, w), 60.0, dtype="float32")
        block.ozone = np.full((h, w), 300.0, dtype="float32")
        block.wind_speed = np.full((h, w), 5.0, dtype="float32")
        block.surf_press = np.full((h, w), 1013.25, dtype="float32")
        block.altitude = np.zeros((h, w), dtype="float32")
        block.month = 6
        yield block


def _require_polymer_cython():
    """Skip synthetic pipeline tests when Polymer Cython/v5 runtime deps are absent (lean CI)."""
    try:
        import polymer.polymer_main  # noqa: F401
    except ImportError as exc:
        pytest.skip(f"Polymer compiled runtime not available: {exc}")


@pytest.mark.parametrize("sensor", V4_SENSORS)
def test_v4_synthetic_pipeline_all_sensors(tmp_path: Path, sensor: str):
    """Run Polymer v4 end-to-end on a 6x6 synthetic water block for every v4 sensor."""
    _require_polymer_cython()
    netCDF4 = pytest.importorskip("netCDF4")

    from polymer.v4.level2_nc import Level2_NETCDF
    from polymer.v4.main import run_atm_corr

    l1 = _SyntheticLevel1(sensor=sensor, height=6, width=6)
    l2 = Level2_NETCDF(outdir=str(tmp_path), overwrite=True)

    res = run_atm_corr(l1, l2, multiprocessing=0, verbose=False)
    out_path = Path(res.filename)
    assert out_path.exists() and out_path.stat().st_size > 0

    with netCDF4.Dataset(out_path, "r") as ds:
        assert "bitmask" in ds.variables
        assert "logchl" in ds.variables
        rw_vars = [v for v in ds.variables if v.startswith("Rw")]
        assert len(rw_vars) > 0
        rw0 = np.asarray(ds.variables[rw_vars[0]][:])
        assert rw0.shape == (6, 6)
        assert np.isfinite(rw0).any(), f"All Rw pixels are NaN for {sensor}"


@pytest.mark.parametrize("sensor", ["OLCI", "MERIS", "MODIS", "VIIRS", "SeaWiFS"])
def test_v4_synthetic_ascii_all_sensors(tmp_path: Path, sensor: str):
    """Run Polymer v4 via Level1_ASCII on a synthetic CSV for each ASCII-supported sensor."""
    _require_polymer_cython()
    netCDF4 = pytest.importorskip("netCDF4")

    from polymer.v4.level1_ascii import (
        BANDS_MERIS,
        BANDS_MODIS,
        BANDS_OLCI,
        BANDS_SEAWIFS,
        BANDS_VIIRS,
        Level1_ASCII,
        headers_default,
    )
    from polymer.v4.level2_nc import Level2_NETCDF
    from polymer.v4.main import run_atm_corr

    bands_map = {
        "OLCI": BANDS_OLCI,
        "MERIS": BANDS_MERIS,
        "MODIS": BANDS_MODIS,
        "VIIRS": BANDS_VIIRS,
        "SeaWiFS": BANDS_SEAWIFS,
    }
    bands = bands_map[sensor]

    cols = [
        "LAT",
        "LON",
        "TIME",
        "OZONE_ECMWF",
        "WINDM",
        "PRESS_ECMWF",
        "ALTITUDE",
        "SUN_ZENITH",
        "VIEW_ZENITH",
        "DELTA_AZIMUTH",
    ] + [f"Rtoa_{b}" for b in bands]

    rtoa_vals = _synthetic_rtoa(bands, 1, 1)[0, 0]
    row = [
        "43.0",
        "12.0",
        "20240615T103000Z",
        "300.0",
        "5.0",
        "1013.25",
        "0.0",
        "30.0",
        "15.0",
        "90.0",
    ] + [f"{float(v):.6f}" for v in rtoa_vals]

    if sensor not in ("OLCI", "MERIS"):
        # Polymer's CSV reader needs a detector column for every sensor.
        cols += ["DETECTOR"]
        row += ["0"]
    else:
        cols += ["DETECTOR"] + [f"F0_{i+1:02d}" for i in range(len(bands))] + [f"LAMBDA0_{i+1:02d}" for i in range(len(bands))]
        row += ["0"] + ["1800.0" for _ in bands] + [f"{float(b):.1f}" for b in bands]

    csv_path = tmp_path / f"synthetic_{sensor}.csv"
    csv_path.write_text(";".join(cols) + "\n" + ";".join(row) + "\n", encoding="utf-8")

    headers = dict(headers_default)
    headers["TOA"] = lambda i, b: f"Rtoa_{b}"

    try:
        if sensor in ("OLCI", "MERIS"):
            l1 = Level1_ASCII(str(csv_path), sensor=sensor, TOAR="reflectance", headers=headers, verbose=False)
        else:
            # Through the app, which works around the upstream reader's defects.
            # The app expects the default column names.
            default_names = [f"TOAR_{i+1:02d}" for i in range(len(bands))]
            cols = cols[:10] + default_names + ["DETECTOR"]
            row = row[:10] + row[10:10 + len(bands)] + ["0"]
            csv_path.write_text(";".join(cols) + "\n" + ";".join(row) + "\n", encoding="utf-8")
            import polymer_job

            l1 = polymer_job.build_level1({"input": str(csv_path), "sensor": sensor})
        l2 = Level2_NETCDF(outdir=str(tmp_path), overwrite=True)
        res = run_atm_corr(l1, l2, multiprocessing=0, verbose=False)
    except NameError as exc:
        if "tau_r_seadas_virrsn" in str(exc):
            pytest.xfail("Upstream polymer/level1_ascii.py has typo 'tau_r_seadas_virrsn'")
        raise
    except FileNotFoundError as exc:
        if sensor == "MERIS" and "sun_spectral_flux_rr.txt" in str(exc):
            pytest.xfail("MERIS Level1_ASCII requires external dir_smile files")
        raise

    out_path = Path(res.filename)
    assert out_path.exists() and out_path.stat().st_size > 0
    with netCDF4.Dataset(out_path, "r") as ds:
        rw_vars = [v for v in ds.variables if v.startswith("Rw")]
        assert len(rw_vars) > 0
        assert np.isfinite(np.asarray(ds.variables[rw_vars[0]][:])).any()


# ---------------------------------------------------------------------------
# Tier 3: Full Polymer v5 synthetic pipeline (requires Cython + eoread/eotools)
# ---------------------------------------------------------------------------

V5_SENSORS = [
    ("OLCI", "Sentinel-3A", [400, 412, 443, 490, 510, 560, 620, 665, 674, 681, 709, 754, 779, 865, 885, 1020]),
    ("OCI", "PACE", [412, 442, 490, 510, 555, 665, 748, 859, 865, 1040]),
    (
        "HYPSO",
        "HYPSO-1",
        [
            401, 404, 408, 411, 415, 418, 422, 425, 429, 432, 436, 439, 443, 446, 450, 453,
            457, 460, 464, 467, 471, 474, 478, 481, 485, 488, 492, 495, 499, 502, 506, 509,
            513, 516, 520, 523, 526, 530, 533, 537, 540, 544, 547, 551, 554, 558, 561, 565,
            568, 572, 575, 579, 582, 585, 589, 592, 596, 599, 603, 606, 610, 613, 617, 620,
            623, 627, 630, 634, 637, 641, 644, 648, 651, 654, 658, 661, 665, 668, 672, 675,
            678, 682, 685, 689, 692, 696, 699, 702, 706, 709, 713, 716, 719, 723, 726, 730,
            733, 737, 740, 743, 747, 750, 754, 757, 760, 764, 767, 771, 774, 777, 781, 784,
            787, 791,
        ],
    ),
    (
        "ENMAP",
        "EnMAP",
        [
            418, 423, 429, 434, 439, 444, 449, 454, 458, 463, 468, 472, 477, 482,
            486, 491, 496, 500, 505, 510, 515, 520, 525, 530, 535, 540, 545, 550,
            555, 560, 566, 571, 576, 582, 587, 593, 599, 604, 610, 616, 622, 628,
            634, 640, 647, 653, 659, 666, 672, 679, 685, 692, 699, 706, 713, 720,
            727, 734, 741, 748, 755, 763, 770, 778, 785, 793, 800, 808, 816, 823,
            831, 839, 847, 855, 863, 871, 879, 887, 895, 903, 911, 919, 927, 935,
            944, 952, 960, 968, 976, 984, 992,
        ],
    ),
]


class _SyntheticFlagsReader:
    """Minimal eoread flag reader (FlagsReaderBase interface): all flags False."""

    def requires(self) -> list[str]:
        return []

    def dims_like(self) -> str:
        return "latitude"

    def getflag(self, ds, flag_name):
        import xarray as xr

        return xr.zeros_like(ds["latitude"], dtype=bool)


@pytest.mark.parametrize("sensor,platform,bands", V5_SENSORS, ids=[s[0] for s in V5_SENSORS])
def test_v5_synthetic_pipeline_all_sensors(tmp_path: Path, sensor: str, platform: str, bands: list[int]):
    """Run Polymer v5 end-to-end on a 4x4 synthetic xarray.Dataset for every v5 sensor."""
    _require_polymer_cython()
    xr = pytest.importorskip("xarray")
    pytest.importorskip("eoread")
    pytest.importorskip("eotools")

    from polymer.main import run_polymer

    h, w = 4, 4
    rtoa = _synthetic_rtoa(bands, h, w)
    # Transpose to (bands, y, x) as expected by eoread/v5
    rtoa_byx = np.moveaxis(rtoa, -1, 0)

    ds = xr.Dataset(
        data_vars={
            "Rtoa": (("bands", "y", "x"), rtoa_byx),
            "cwav": (("bands",), np.asarray(bands, dtype="float32")),
            "latitude": (("y", "x"), np.full((h, w), 43.0, dtype="float32")),
            "longitude": (("y", "x"), np.full((h, w), 12.0, dtype="float32")),
            "sza": (("y", "x"), np.full((h, w), 30.0, dtype="float32")),
            "vza": (("y", "x"), np.full((h, w), 15.0, dtype="float32")),
            "raa": (("y", "x"), np.full((h, w), 90.0, dtype="float32")),
            "total_column_ozone": (("y", "x"), np.full((h, w), 0.00642, dtype="float32"), {"units": "kg m-2"}),
            "horizontal_wind": (("y", "x"), np.full((h, w), 5.0, dtype="float32"), {"units": "m s-1"}),
            "sea_level_pressure": (("y", "x"), np.full((h, w), 1013.25, dtype="float32"), {"units": "hPa"}),
            "l1_flags": (("y", "x"), np.zeros((h, w), dtype="uint16")),
        },
        coords={"bands": bands},
        attrs={
            "sensor": sensor,
            "platform": platform,
            "product_name": f"synthetic_{sensor}",
            "datetime": "2024-06-15T10:30:00Z",
            "_flag_reader": f"{__name__}._SyntheticFlagsReader",
        },
    )

    extra_kw = {"gsw_agg": None}  # no GSW land-mask tile to download for a 4x4 scene
    if sensor in ("OCI", "HYPSO", "ENMAP"):
        # Avoid network download of NASA k_no2.txt / k_oz.csv in offline tests
        extra_kw["K_NO2"] = {b: 0.0 for b in bands}
        extra_kw["K_OZ"] = {b: 0.0 for b in bands}

    out_file = run_polymer(
        ds,
        dir_out=tmp_path,
        dem="zero",
        ancillary=None,
        bands_l1=None,
        split_bands=False,
        multiprocessing=0,
        verbose=False,
        if_exists="overwrite",
        **extra_kw,
    )
    assert out_file.exists() and out_file.stat().st_size > 0
    with xr.open_dataset(out_file) as out_ds:
        assert "rho_w" in out_ds
        assert "SPM" in out_ds
        assert "flags" in out_ds
        assert np.isfinite(out_ds["rho_w"].values).any()
