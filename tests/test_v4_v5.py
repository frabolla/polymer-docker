"""
Non-regression between polymer v4 (main.py) and v5 (main_v5.py)

For each sensor supported in v4:
    - test_v4_v5: consistency of the results (assertions on difference statistics)
    - test_speed: processing time of v4 and v5, in single and multiprocessing mode
      (marked as slow; run with `-n0` so that timings are not disturbed by xdist)

Each test writes a row in test_v4_v5_report/, summarized in
test_v4_v5_report/report.md (see `write_report`).
"""

import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
import xarray as xr
from core import env
from eoread.hico import Level1_HICO as Level1_HICO_v5
from eoread.meris import Level1_MERIS as Level1_MERIS_v5
from eoread.nasa import Level1_NASA as Level1_NASA_v5
from eoread.oli import Level1_OLI as Level1_OLI_v5
from eoread.prisma import Level1_PRISMA as Level1_PRISMA_v5

from polymer import prisma
from polymer.hico import F0_hico, bands_hico
from polymer.level1_hico import Level1_HICO as Level1_HICO_v4
from polymer.level1_landsat8 import Level1_OLI
from polymer.level1_prisma import Level1_PRISMA
from polymer.utils import coeff_sun_earth_distance
from tests.common import compare_stats, diff, diff_flags, run_v4, run_v5

from . import conftest

DIR_REPORT = Path(__file__).parent.parent / "test_v4_v5_report"

# Tolerances for v4/v5 consistency
TOL_RTOA_MEDIAN = 1e-6
TOL_RHOW_MEDIAN = 1e-4
TOL_VALID_AGREEMENT = 0.99

# Sensors for which the v5 processing time is broken down into
# Level1 loading and processing (test_speed_v5_breakdown)
SENSORS_BREAKDOWN = ["OLCI"]


TESTCASES = {
    "OLCI": {
        "sample": "LEVEL1_SAMPLE_OLCI",
        "roi": {"x": slice(0, 500), "y": slice(3500, 4000)},
        "roi_speed": {"x": slice(0, 1000), "y": slice(3000, 4000)},
        "chunks_breakdown": 250,
    },
    "MSI": {
        "sample": "LEVEL1_SAMPLE_MSI",
        "roi": {"x": slice(1000, 1400), "y": slice(500, 800)},
        "roi_speed": {"x": slice(0, 1000), "y": slice(500, 1500)},
    },
    "MERIS": {
        "sample": "LEVEL1_SAMPLE_MERIS_N1",
        "v5_reader": lambda p: Level1_MERIS_v5(p),
        "roi": {"x": slice(820, 1020), "y": slice(11370, 11570)},
        "roi_speed": {"x": slice(121, 1121), "y": slice(11000, 12000)},
    },
    "MERIS_SAFE": {
        # MERIS 4th reprocessing (SAFE format)
        "sample": "LEVEL1_SAMPLE_MERIS",
        "roi": {"x": slice(200, 400), "y": slice(8750, 8950)},
        "roi_speed": {"x": slice(121, 1121), "y": slice(8200, 9200)},
    },
    "MODIS": {
        "sample": "LEVEL1C_SAMPLE_MODIS",
        "v5_reader": lambda p: Level1_NASA_v5(p, normalize_orientation=False),
        "roi": {"x": slice(570, 770), "y": slice(690, 890)},
        "roi_speed": {"x": slice(300, 1300), "y": slice(300, 1300)},
    },
    "VIIRS": {
        "sample": "LEVEL1C_SAMPLE_VIIRS",
        "v5_reader": lambda p: Level1_NASA_v5(p, normalize_orientation=False),
        "roi": {"x": slice(1190, 1390), "y": slice(1290, 1490)},
        "roi_speed": {"x": slice(800, 1800), "y": slice(800, 1800)},
    },
    "SeaWiFS": {
        "sample": "LEVEL1C_SAMPLE_SEAWIFS",
        "v5_reader": lambda p: Level1_NASA_v5(p, normalize_orientation=False),
        "roi": {"x": slice(48, 248), "y": slice(1190, 1390)},
        "roi_speed": {"x": slice(0, 248), "y": slice(800, 2800)},
    },
    "OLI": {
        "sample": "LEVEL1_SAMPLE_OLI",
        "v5_reader": lambda p: Level1_OLI_v5(p),
        "roi": {"x": slice(2950, 3150), "y": slice(2350, 2550)},
        "roi_speed": {"x": slice(2500, 3500), "y": slice(2000, 3000)},
    },
    "OLI_cloud": {
        # clouds and sun glint (tests the cloud mask)
        "sample": "LEVEL1_SAMPLE_OLI",
        "v5_reader": lambda p: Level1_OLI_v5(p),
        "roi": {"x": slice(2700, 2900), "y": slice(2200, 2400)},
    },
    "OLI_L9": {
        # v4 does not detect Landsat 9 products, and uses the Landsat 8 SRF
        "sample": "LEVEL1_SAMPLE_OLI_L9",
        "v4_reader": Level1_OLI,
        "v5_reader": lambda p: Level1_OLI_v5(p),
        "roi": {"x": slice(3600, 3800), "y": slice(5200, 5400)},
        "roi_speed": {"x": slice(3200, 4200), "y": slice(4800, 5800)},
    },
    "PRISMA": {
        "sample": "LEVEL1_SAMPLE_PRISMA",
        "v4_reader": Level1_PRISMA,
        # v5 F0 differs from v4 (TSIS-1 integrated over the actual band
        # characteristics, instead of a fixed table): use the v4 F0 for the comparison
        "v5_reader": lambda p: prisma_v4_F0(Level1_PRISMA_v5(p)),
        "roi": {"x": slice(400, 600), "y": slice(400, 600)},
        "roi_speed": {"x": slice(0, 1000), "y": slice(0, 1000)},
    },
    "HICO": {
        # v4 Level1 autodetection does not handle HICO filenames, so the
        # v4 reader is given explicitly; v5 relies on eoread autodetection
        "sample": "LEVEL1_SAMPLE_HICO",
        "v4_reader": Level1_HICO_v4,
        # v5 F0 differs from v4 (LISIRD solar spectrum integrated over the
        # iss_hico SRF, instead of a fixed table): use the v4 F0 for the
        # comparison
        "v5_reader": lambda p: hico_v4_F0(Level1_HICO_v5(p)),
        # open water in the northern Adriatic (Venice area)
        "roi": {"x": slice(25, 225), "y": slice(1075, 1275)},
    },
}


def prisma_v4_F0(ds):
    """
    Provide the v4 F0 table in the PRISMA Level1, instead of the solar
    irradiance integrated over the actual band characteristics in v5, to
    compare the rest of the processing
    """
    nvnir = int(np.argmax(np.diff(ds.cwav.values) < 0)) + 1  # VNIR bands come first
    doy = datetime.fromisoformat(ds.datetime).timetuple().tm_yday
    F0 = np.full(len(ds.bands), np.nan, dtype='float32')  # SWIR bands are not used
    F0[:nvnir] = [prisma.F0[b]*coeff_sun_earth_distance(doy) for b in prisma.bands[:nvnir]]
    ds['F0'] = xr.DataArray(F0, dims=['bands'], attrs={'units': 'mW/cm^2/um'})
    return ds


def hico_v4_F0(ds):
    """
    Provide the v4 F0 table in the HICO Level1, instead of the solar
    irradiance integrated over the actual band characteristics in v5, to
    compare the rest of the processing
    """
    F0 = [F0_hico[bands_hico.index(int(b))] for b in ds.bands]
    ds['F0'] = xr.DataArray(F0, dims=['bands'], attrs={'units': 'mW/cm^2/um'})
    return ds


def get_testcase(name: str) -> dict:
    tc = dict(TESTCASES[name], name=name)
    if "skip" in tc:
        save_row(name, "skip", tc["skip"])
        pytest.skip(tc["skip"])
    try:
        level1 = Path(env.getvar(tc["sample"]))
    except KeyError:
        reason = f'{tc["sample"]} is not defined'
        save_row(name, "skip", reason)
        pytest.skip(reason)
    # Handle nested SEN3/SAFE structure
    nested = level1 / level1.name
    if nested.is_dir():
        level1 = nested
    tc["level1"] = level1
    return tc


@pytest.fixture(params=TESTCASES, ids=str)
def testcase(request):
    return get_testcase(request.param)


def save_row(sensor: str, key: str, value):
    """
    Store a result in the report directory (one json file per sensor and key,
    to avoid concurrent writes) and update the summary
    """
    DIR_REPORT.mkdir(exist_ok=True)
    with open(DIR_REPORT / f"{sensor}.{key}.json", "w") as fp:
        json.dump(value, fp)
    write_report()


def write_report():
    rows = {}
    for f in sorted(DIR_REPORT.glob("*.json")):
        sensor, key = f.name.removesuffix(".json").split(".", 1)
        rows.setdefault(sensor, {})[key] = json.loads(f.read_text())

    def fmt(x, f="{:.2e}"):
        if x is None:
            return "-"
        if isinstance(x, str):
            return x
        return f.format(x)

    lines = [
        "| Sensor | Consistency | Rtoa med / p99 | rho_w med / p99 | valid v4 / v5 / agree "
        "| v4 sync (s) | v5 sync (s) | v4 MP (s) | v5 MP (s) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for sensor in TESTCASES:
        r = rows.get(sensor, {})
        if "skip" in r:
            lines.append(f"| {sensor} | skipped: {r['skip']} |" + " |" * 7)
            continue
        c = r.get("consistency", {})
        t = {k: r.get(f"time_{k}") for k in ["v4_0", "v5_0", "v4_-1", "v5_-1"]}
        stats = c.get("stats", {})
        lines.append(
            f"| {sensor} | {c.get('status', '-')} "
            f"| {fmt(stats.get('Rtoa_median'))} / {fmt(stats.get('Rtoa_p99'))} "
            f"| {fmt(stats.get('rho_w_median'))} / {fmt(stats.get('rho_w_p99'))} "
            f"| {fmt(stats.get('valid_v4'), '{:.3f}')} / {fmt(stats.get('valid_v5'), '{:.3f}')}"
            f" / {fmt(stats.get('valid_agreement'), '{:.3f}')} "
            + "".join(f"| {fmt(t[k], '{:.1f}')} " for k in t)
            + "|"
        )
    lines += [
        "",
        "v5 time breakdown (Level1 loaded in memory before processing, see test_speed_v5_breakdown)",
        "",
        "| Sensor | Level1 load (s) | v5 sync processing (s) | v5 MP processing (s) |",
        "|---|---|---|---|",
    ]
    for sensor in SENSORS_BREAKDOWN:
        r = rows.get(sensor, {})
        lines.append(
            f"| {sensor} "
            + "".join(f"| {fmt(r.get(k), '{:.1f}')} "
                      for k in ["time_v5pre_load", "time_v5pre_0", "time_v5pre_-1"])
            + "|"
        )
    (DIR_REPORT / "report.md").write_text("\n".join(lines) + "\n")


def test_v4_v5(testcase, request):
    """
    Test non-regression from v4 to v5
    """
    name = testcase["name"]
    if "v5_missing" in testcase:
        save_row(name, "consistency", {"status": f"v5 not available: {testcase['v5_missing']}"})
        pytest.xfail(testcase["v5_missing"])

    try:
        v4 = run_v4(testcase)
    except Exception as e:
        save_row(name, "consistency", {"status": f"v4 error: {type(e).__name__}: {e}"[:200]})
        raise
    try:
        v5 = run_v5(testcase)
    except Exception as e:
        save_row(name, "consistency", {"status": f"v5 error: {type(e).__name__}: {e}"[:200]})
        raise

    stats = compare_stats(v4, v5)
    print(json.dumps(stats, indent=2))

    nbands = min(v4.sizes["bands"], v5.sizes["bands"])
    for i in range(nbands):
        for varname in ["Rtoa", "rho_w"]:
            A = v4[varname].isel(bands=i)
            B = v5[varname].isel(bands=i)
            diff(A, f"{varname}({A.bands.values}) v4",
                 B, f"{varname}({B.bands.values}) v5")
            conftest.savefig(request)

    for _ in diff_flags(
        v4.flags,
        v5.flags,
        None,
        v5.flags.flag_meanings.split(),
        plot=True,
    ):
        conftest.savefig(request)

    failures = []
    if stats["nbands_v4"] != stats["nbands_v5"]:
        failures.append(f"number of bands differ ({stats['nbands_v4']} vs {stats['nbands_v5']})")
    if not stats["lat_maxdiff"] < 1e-4:
        failures.append(f"latitudes differ ({stats['lat_maxdiff']:.2e})")
    if not stats["Rtoa_median"] < TOL_RTOA_MEDIAN:
        failures.append(f"Rtoa median diff {stats['Rtoa_median']:.2e}")
    if not stats["rho_w_median"] < TOL_RHOW_MEDIAN:
        failures.append(f"rho_w median diff {stats['rho_w_median']:.2e}")
    if not stats["valid_agreement"] > TOL_VALID_AGREEMENT:
        failures.append(f"valid pixels agreement {stats['valid_agreement']:.3f}")

    save_row(name, "consistency", {
        "status": "OK" if not failures else "FAIL: " + "; ".join(failures),
        "stats": stats,
    })
    assert not failures, failures


@pytest.mark.slow
@pytest.mark.parametrize("multiprocessing", [0, -1], ids=["sync", "mp"])
@pytest.mark.parametrize("version", ["v4", "v5"])
def test_speed(testcase, version, multiprocessing):
    """
    Processing time of v4 and v5 on a larger ROI, writing the default datasets
    """
    name = testcase["name"]
    key = f"time_{version}_{multiprocessing}"
    if "roi_speed" not in testcase:
        pytest.skip("no speed test for this testcase")
    if (version == "v5") and ("v5_missing" in testcase):
        save_row(name, key, None)
        pytest.xfail(testcase["v5_missing"])

    run = {"v4": run_v4, "v5": run_v5}[version]
    t0 = time.perf_counter()
    run(testcase, roi=testcase["roi_speed"], multiprocessing=multiprocessing,
        datasets="default")
    t = time.perf_counter() - t0
    print(f"{name} {version} multiprocessing={multiprocessing}: {t:.1f}s")
    save_row(name, key, t)


@pytest.mark.slow
@pytest.mark.parametrize("multiprocessing", [0, -1], ids=["sync", "mp"])
@pytest.mark.parametrize("name", SENSORS_BREAKDOWN)
def test_speed_v5_breakdown(name, multiprocessing):
    """
    v5 processing time, excluding the Level1 reading

    The Level1 is loaded in memory before running polymer, then rechunked with
    `chunks_breakdown`. This separates the cost of the lazy Level1 reading (a
    large dask graph, expensive to schedule) from the cost
    of the polymer processing itself, to be compared with v4.
    """
    from eoread.autodetect import Level1

    tc = get_testcase(name)
    reader = tc.get("v5_reader", Level1)
    chunks = tc.get("chunks_breakdown", 250)

    t0 = time.perf_counter()
    l1 = reader(tc["level1"]).isel(tc["roi_speed"]).compute()
    l1 = l1.chunk(x=chunks, y=chunks)
    t_load = time.perf_counter() - t0
    save_row(name, "time_v5pre_load", t_load)

    tc_loaded = dict(tc, v5_reader=lambda _: l1)
    t0 = time.perf_counter()
    run_v5(tc_loaded, roi={}, multiprocessing=multiprocessing)
    t = time.perf_counter() - t0
    print(f"{name} v5 (Level1 preloaded in {t_load:.1f}s) "
          f"multiprocessing={multiprocessing}: {t:.1f}s")
    save_row(name, f"time_v5pre_{multiprocessing}", t)
