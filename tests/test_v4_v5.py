"""
Non-regression between polymer v4 (polymer/v4/main.py) and v5 (polymer/main.py)

For each sensor supported in v4:
    - test_v4_v5: consistency of the results (assertions on difference statistics)
    - test_speed: processing time of v4 and v5, in single and multiprocessing mode
      (marked as slow; run with `-n0` so that timings are not disturbed by xdist)

Each test writes a row in test_v4_v5_report/, summarized in
test_v4_v5_report/report.md (see `write_report`).
"""

import json
import re
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
import xarray as xr

from polymer.v4 import prisma
from polymer.v4.hico import F0_hico, bands_hico
from polymer.params import Params
from polymer.v4.utils import coeff_sun_earth_distance
from tests import testcases
from tests.common import compare_stats, diff, diff_flags, run_v4, run_v5
from tests.testcases import TESTCASES_V4

from . import conftest

DIR_REPORT = Path(__file__).parent.parent / "test_v4_v5_report"

# Global attributes: the processing parameters (keys of Params) are compared.
# v4 and v5 are run with the default parameters of each sensor.
# Parameters whose value may differ: platform (not known in v4), split_bands
# (v5 is run here with split_bands=False, to compare the 3D spectral variables)
PARAMS_DIFFERENT = {"platform", "split_bands"}
# Parameters whose value differs for some test cases
PARAMS_DIFFERENT_TESTCASE = {
    # v5.0 sets the v4 central wavelengths and Rayleigh optical depths
    # explicitly (v4: None, internal tables)
    "MSI": {"cwav", "odr"},
    # v5 uses the Landsat 9 SRF (v4: Landsat 8); bands_l1: see OLI
    "OLI_L9": {"cwav", "odr", "bands_l1"},
    # bands_l1 is written in the order of the Level1 bands (eoread v2: sorted by
    # wavelength, so that B9 at 1375 nm comes before B6 at 1610 nm)
    "OLI": {"bands_l1"},
    "OLI_cloud": {"bands_l1"},
    # v4: function, v5: the list returned by this function
    "PRISMA": {"bands_l1"},
    # sensor name: VIIRSN, VIIRSJ1 or VIIRSJ2 in v4, VIIRS in v5
    "VIIRSN": {"sensor"},
    "VIIRSJ1": {"sensor"},
    "VIIRSJ2": {"sensor"},
}

# Tolerances for v4/v5 consistency
TOL_RTOA_MEDIAN = 1e-6
TOL_RHOW_MEDIAN = 1e-4
TOL_VALID_AGREEMENT = 0.99
TOL_LAND_AGREEMENT = 0.999
# Land flag agreement for some test cases
TOL_LAND_AGREEMENT_TESTCASE = {
    # GSW land mask in both versions, but v4 uses the first GSW release (and
    # floor indexing), v5 the GSW v1.4 2021 (nearest neighbour): agreement 0.997
    "MSI": 0.995,
}


def attr_str(value) -> str:
    """
    String of an attribute value, without the memory addresses of the objects
    (e.g. "<Ancillary_NASA object at 0x7f...>")
    """
    return re.sub(r" at 0x[0-9a-f]+", "", str(value))


def prisma_v4_F0(ds):
    """
    Provide the v4 F0 table in the PRISMA Level1, instead of the solar
    irradiance integrated over the actual band characteristics in v5, to
    compare the rest of the processing
    """
    cwav = ds.cwav.values
    if 'bands_group' in ds.coords:
        # eoread v2: bands sorted by wavelength, VNIR/SWIR group in bands_group
        ivnir = np.flatnonzero(ds.bands_group.values == 'bands_vnir')
        ivnir = ivnir[np.argsort(cwav[ivnir], kind='stable')]
    else:
        # eoread v1: VNIR bands first
        ivnir = np.arange(int(np.argmax(np.diff(cwav) < 0)) + 1)
    doy = datetime.fromisoformat(ds.datetime).timetuple().tm_yday
    F0 = np.full(len(ds.bands), np.nan, dtype='float32')  # SWIR bands are not used
    F0[ivnir] = [prisma.F0[b]*coeff_sun_earth_distance(doy) for b in prisma.bands[:len(ivnir)]]
    ds['F0'] = xr.DataArray(F0, dims=['bands'], attrs={'units': 'mW/cm^2/um'})
    return ds


def hico_v4_F0(ds):
    """
    Provide the v4 F0 table in the HICO Level1, instead of the solar
    irradiance integrated over the actual band characteristics in v5, to
    compare the rest of the processing
    """
    # band of the v4 table nearest to the central wavelength of each band
    F0 = [F0_hico[int(np.abs(np.array(bands_hico) - c).argmin())] for b, c in
          zip(ds.bands.values, ds.cwav.values)]
    ds['F0'] = xr.DataArray(F0, dims=['bands'], attrs={'units': 'mW/cm^2/um'})
    return ds


# v5 F0 differs from v4 for these sensors (solar spectrum integrated over the
# actual band characteristics, instead of a fixed table): the v4 F0 is used in
# v5 to compare the rest of the processing
V4_F0 = {"PRISMA": prisma_v4_F0, "HICO": hico_v4_F0}


def get_testcase(name: str) -> dict:
    """
    Test case from tests.testcases, with the v4 F0 for the v4/v5 comparison;
    the skips are written to the report
    """
    try:
        tc = testcases.get_testcase(name)
    except pytest.skip.Exception as e:
        save_row(name, "skip", str(e))
        raise
    if name in V4_F0:
        reader = tc["v5_reader"]
        tc["v5_reader"] = lambda p, **kw: V4_F0[name](reader(p, **kw))
    return tc


@pytest.fixture(params=TESTCASES_V4, ids=str)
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
    for sensor in TESTCASES_V4:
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
    if not stats["land_agreement"] > TOL_LAND_AGREEMENT_TESTCASE.get(name, TOL_LAND_AGREEMENT):
        failures.append(f"land flag agreement {stats['land_agreement']:.4f} "
                        f"(land v4 {stats['land_v4']:.3f}, v5 {stats['land_v5']:.3f})")

    # Global attributes: the processing parameters are stored as in v4
    params = set(dict(Params(v5.attrs["sensor"], platform=v5.attrs.get("platform")).items()))
    params_v4 = set(v4.attrs) & params
    missing = sorted(params_v4 - set(v5.attrs))
    allowed = PARAMS_DIFFERENT | PARAMS_DIFFERENT_TESTCASE.get(name, set())
    different = sorted(
        k for k in (params_v4 & set(v5.attrs)) - allowed
        if attr_str(v4.attrs[k]) != attr_str(v5.attrs[k])
    )
    for k in different:
        print(f"attribute {k}: v4 {str(v4.attrs[k])[:100]} | v5 {str(v5.attrs[k])[:100]}")
    # other v4 attributes (Level1 metadata, run information): not compared
    print("v4 attributes not in v5 (not parameters):",
          sorted(set(v4.attrs) - set(v5.attrs) - params))
    if missing:
        failures.append(f"parameters missing in v5 attributes: {missing}")
    if different:
        failures.append(f"parameters differ in attributes: {different}")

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

    The v5 chunk size can be set with `chunks_speed`, for a number of chunks
    per worker representative of a full scene.
    """
    name = testcase["name"]
    key = f"time_{version}_{multiprocessing}"
    if "roi_speed" not in testcase:
        pytest.skip("no speed test for this testcase")
    if (version == "v5") and ("v5_missing" in testcase):
        save_row(name, key, None)
        pytest.xfail(testcase["v5_missing"])

    if (version == "v5") and ("chunks_speed" in testcase):
        from polymer.main import read_level1 as Level1
        reader = testcase.get("v5_reader", Level1)
        chunks = testcase["chunks_speed"]
        testcase = dict(testcase, v5_reader=lambda p, **kw: reader(p, chunks=chunks, **kw))

    run = {"v4": run_v4, "v5": run_v5}[version]
    t0 = time.perf_counter()
    run(testcase, roi=testcase["roi_speed"], multiprocessing=multiprocessing,
        datasets="default")
    t = time.perf_counter() - t0
    print(f"{name} {version} multiprocessing={multiprocessing}: {t:.1f}s")
    save_row(name, key, t)

