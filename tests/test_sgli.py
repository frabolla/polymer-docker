import numpy as np
import pytest
from eoread.sgli import Level1_SGLI
from matplotlib import pyplot as plt

from polymer.main_v5 import run_polymer_dataset
from tests.conftest import savefig
from tests.test_samples import sample


@pytest.fixture
def product_level1():
    return {
        "path": sample("LEVEL1_SAMPLE_SGLI"),
        # clear water, off the south coast of Australia
        "roi": {"y": slice(4000, 4500), "x": slice(1000, 1500)},
        "px": {"y": 250, "x": 250},
    }


def test_sgli_read(request, product_level1):
    l1 = Level1_SGLI(product_level1["path"])
    roi = l1.isel(product_level1["roi"])
    assert -90 <= float(roi.latitude.min()) and float(roi.latitude.max()) <= 90
    assert -180 <= float(roi.longitude.min()) and float(roi.longitude.max()) <= 180
    assert 0 <= float(roi.sza.min()) and float(roi.sza.max()) < 90

    plt.figure()
    plt.imshow(l1.Rtoa.isel(bands=9), vmin=0, vmax=0.3)
    plt.colorbar()
    savefig(request)


def test_sgli_polymer(request, product_level1):
    l1 = Level1_SGLI(product_level1["path"])
    l2 = run_polymer_dataset(l1.isel(product_level1["roi"])).compute()

    valid = np.isfinite(l2.rho_w).all("bands")
    assert float(valid.mean()) > 0.5
    rho_w_443 = float(l2.rho_w.sel(bands=443).median())
    assert 0 < rho_w_443 < 0.05

    for wav, vmax in [(443, 0.05), (565, 0.03), (673, 0.015)]:
        plt.figure()
        plt.title(f"rho_w({wav})")
        plt.imshow(l2.rho_w.sel(bands=wav), vmin=0, vmax=vmax)
        plt.colorbar()
        savefig(request)

    plt.figure()
    px = l2.isel(product_level1["px"])
    for var in ["Rtoa", "rho_gc", "Rprime", "Ratm", "rho_w"]:
        px[var].plot(label=var)
    plt.legend()
    plt.grid(True)
    savefig(request)
