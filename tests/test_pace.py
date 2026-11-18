"""
PACE OCI: single-pixel spectrum with the uncertainties

The maps and spectra without uncertainties are in test_polymer (PACE_OCI test case).
"""

from matplotlib import pyplot as plt

from polymer.main_v5 import run_polymer_dataset
from tests.conftest import savefig
from tests.testcases import get_testcase


def test_pace_polymer_singlepixel(request):
    tc = get_testcase("PACE_OCI")
    l1 = tc["v5_reader"](tc["level1"])

    x, y = tc["px"]["x"], tc["px"]["y"]
    l2 = run_polymer_dataset(
        l1.isel(y=slice(y, y + 1), x=slice(x, x + 1)),
        uncertainties=True,
    ).isel(x=0, y=0).compute()

    for var, c, label in [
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
