from pathlib import Path

from matplotlib import pyplot as plt
import pytest
from polymer.main_v5 import run_polymer_dataset
from eoread.pace import Level1B_PACE_OCI
from core.tests.conftest import savefig
from core.tests.graphics import xrimshow
from tests.test_samples import sample


@pytest.fixture(
    params=[
        {
            "key": "LEVEL1_SAMPLE_PACE_OCI",
            "roi": {"y": slice(1680, None), "x": slice(700, 900)},
            "px": {"y": 15, "x": 150},
        },
    ]
)
def product_level1(request):
    param = request.param
    param['path'] = sample(param['key'])
    return param


def test_pace_reader(request, product_level1):
    l1 = Level1B_PACE_OCI(product_level1["path"])

    l1.Rtoa.sel(bands="852").isel(**product_level1["roi"]).plot()

    if "px" in product_level1:
        px = product_level1["px"]
        plt.plot([px["x"]], [px["y"]], "r+")

    savefig(request)


@pytest.mark.parametrize('uncertainties', [True, False])
def test_pace_polymer(request, product_level1, uncertainties: bool):
    l1 = Level1B_PACE_OCI(product_level1["path"])

    l2 = run_polymer_dataset(l1, uncertainties=uncertainties).sel(product_level1["roi"])

    plt.figure()
    _, ax, _ = xrimshow(l2.rho_w.sel(bands=500, method="nearest"), vmin=0)
    ax.plot([product_level1['px']['x']], [product_level1['px']['y']], 'ro')
    savefig(request)

    if uncertainties:
        plt.figure()
        xrimshow(l2.rho_w_unc.sel(bands=500, method="nearest"), vmin=0)
        ax.plot([product_level1['px']['x']], [product_level1['px']['y']], 'ro')
        savefig(request)


def test_pace_polymer_singlepixel(request, product_level1):
    l1 = Level1B_PACE_OCI(product_level1["path"])

    if "px" not in product_level1:
        return

    y = product_level1["roi"]["y"].start + product_level1["px"]["y"]
    x = product_level1["roi"]["x"].start + product_level1["px"]["x"]
    l2 = run_polymer_dataset(
        l1.sel(
            y=slice(y, y + 1),
            x=slice(x, x + 1),
        ),
        uncertainties=True,
    ).isel(x=0, y=0).compute()

    for var, c, label in [
        # ("Rtoa", "b", "Rtoa"),
        # ("rho_gc", "g", "rho_gc"),
        ("Ratm", "g", 'Ratm'),
        ("rho_rc", "b", 'rho_rc'),
        ("rho_w", "k", 'rho_w (± uncertainty)'),
    ]:
        l2[var].plot(label=label, color=c)  # type: ignore
    
    (l2['rho_w'] + l2['rho_w_unc']/2).plot(ls='--', color='k') # type: ignore
    (l2['rho_w'] - l2['rho_w_unc']/2).plot(ls='--', color='k') # type: ignore

    plt.plot(
        l2.bands_corr, [0 for _ in l2.bands_corr], "r.", label="bands used by Polymer AC"
    )

    plt.legend()
    plt.grid(True)
    savefig(request)
