"""
Polymer v4 and v5 on the common test cases (tests/testcases.py): maps and
single-pixel spectra
"""

import matplotlib.patches as patches
import numpy as np
import pytest
from hygeos_core.tests import pytest_utils
from hygeos_core.tests.graphics import xrimshow

from tests.common import plot, plot_spectra, run_v4, run_v5
from tests.testcases import TESTCASES, get_testcase, read_v5
from polymer.ancillary import Ancillary_NASA
from polymer.ancillary_era5 import Ancillary_ERA5

from . import conftest


@pytest.fixture(params=TESTCASES, ids=str)
def testcase(request):
    return get_testcase(request.param)


def test_browse(request, testcase):
    """
    simple scene view for all testcases
    """
    ds = read_v5(testcase)
    # band nearest to 865 nm
    ds = ds.isel(bands=int(np.abs(ds.cwav.values - 865).argmin()))
    if "Rtoa" in ds:
        data, vmax = ds.Rtoa, 0.2
    elif "F0" in ds:
        data, vmax = np.pi*ds.Ltoa/(ds.F0*np.cos(np.radians(ds.sza))), 0.2
    else:
        # no F0 in the Level1 (computed by polymer v5 from the SRF): browse Ltoa
        data = ds.Ltoa.compute()
        vmax = float(np.nanpercentile(data, 95))
    fig, ax, im = xrimshow(data, vmin=0, vmax=vmax)
    fig.colorbar(im, ax=ax)
    rect = patches.Rectangle(
        (testcase["roi"]["x"].start, testcase["roi"]["y"].start),
        testcase["roi"]["x"].stop - testcase["roi"]["x"].start,
        testcase["roi"]["y"].stop - testcase["roi"]["y"].start,
        linewidth=2,
        edgecolor="red",
        facecolor="none",
    )
    ax.add_patch(rect)
    conftest.savefig(request)


def skip_v5_only(testcase: dict):
    if not testcase.get("v4", True):
        pytest.skip("sensor processed only in v5")


@pytest.mark.parametrize("multiprocessing", **pytest_utils.parametrize_dict({
    'sync': 0,
    # 'para': -1,
}))
def test_v4(request, testcase, multiprocessing):
    """Run polymer v4 and plot results for the current testcase."""
    skip_v5_only(testcase)
    ds = run_v4(testcase, BITMASK_INVALID=0, multiprocessing=multiprocessing)   # FIXME: BITMASK_INVALID
    plot(request, testcase, ds)

@pytest.mark.parametrize("ancillary", **pytest_utils.parametrize_dict({
    'ERA5': Ancillary_ERA5,
    'NASA': Ancillary_NASA,
}))
def test_v4_ancillary(request, testcase, ancillary):
    """
    Run polymer v4 with external ancillary data (instead of the
    ancillary data embedded in the level1, when available)
    """
    skip_v5_only(testcase)
    ds = run_v4(testcase, level1_kwargs={'ancillary': ancillary()})
    plot(request, testcase, ds)


def test_v4_px(request, testcase: dict):
    """Run polymer v4 on a single central pixel only."""
    skip_v5_only(testcase)
    px = testcase["px"]
    roi = {
        "x": slice(px["x"], px["x"] + 1),
        "y": slice(px["y"], px["y"] + 1),
    }
    # Build a testcase with the 1x1 ROI so _px_roi computes (0, 0)
    tc = {**testcase, "roi": roi}
    ds = run_v4(tc, roi=roi)
    plot_spectra(request, tc, ds)


@pytest.mark.parametrize("multiprocessing", **pytest_utils.parametrize_dict({
    'sync': 0,
    # 'para': -1,
}))
def test_v5(request, testcase: dict, multiprocessing: int):
    ds = run_v5(testcase, multiprocessing=multiprocessing)
    plot(request, testcase, ds)

    # some water pixels are processed
    assert np.isfinite(ds.rho_w).all("bands").any()

    # interpolation backend (numba by default) written to the output file
    assert ds.attrs["interpolation_backend"] == "numba"


def test_v5_attributes():
    """
    The output product stores the processing parameters and the processing
    environment (versions, date, duration)
    """
    from polymer.main_v5 import provenance_modules
    from polymer.params import Params

    tc = get_testcase("OLCI")
    px = tc["px"]
    roi = {"x": slice(px["x"], px["x"] + 1), "y": slice(px["y"], px["y"] + 1)}
    ds = run_v5(tc, roi=roi)

    for name in provenance_modules:
        assert ds.attrs[f"{name}_version"] != "unknown", name

    for k in ["date_created", "history", "processing_duration",
              "l2_filename", "l2_format"]:
        assert k in ds.attrs, k

    params = Params("OLCI")
    missing = [k for k, _ in params.items() if k not in ds.attrs]
    assert not missing, missing

    assert not [k for k in ds.attrs if k.startswith("_")]


def test_v5_px(request, testcase: dict):
    """Run polymer v5 on a single central pixel only."""
    px = testcase["px"]
    roi = {
        "x": slice(px["x"], px["x"] + 1),
        "y": slice(px["y"], px["y"] + 1),
    }
    # Build a testcase with the 1x1 ROI so _px_roi computes (0, 0)
    tc = {**testcase, "roi": roi}
    ds = run_v5(tc, roi=roi)
    plot_spectra(request, tc, ds)
    assert ds.attrs["interpolation_backend"] == "numba"
