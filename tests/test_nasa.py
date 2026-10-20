#!/usr/bin/env python3
# -*- coding: utf-8 -*-


from pathlib import Path

import numpy as np
import pytest
import xarray as xr
from core.env import getvar
from core.tools import merge
from eoread.make_L1C import makeL1C
from eoread.nasa import Level1_NASA
from matplotlib import pyplot as plt

from polymer.main_v5 import run_polymer_dataset
from tests.conftest import savefig

level1A_hawkeye = {
    # SEAHAWK1_HAWKEYE.20230701T160442.L1A.nc
    "path": Path(getvar("LEVEL1A_SAMPLE_HAWKEYE")),
    "band_nir": 867,
    "poi": {"x": 100, "y": 300},   # Within roi
    "roi": {"x": slice(0, 500), "y": slice(4700, 5200)},
}

# HawkEye L1C (Chesapeake Bay) and the corresponding Polymer v5 product, processed
# with an earlier version of the processing chain (eoread 57fba23, eotools 84beccd,
# core 71527c5, with altitude 0)
dir_ref_hawkeye = Path('/mnt/ceph/user/francois/WIP/202605_Srinivas/')
level1C_hawkeye_ref = {
    "path": dir_ref_hawkeye/'SEAHAWK1_HAWKEYE.20221227T151350.L1C.nc',
    "ref": dir_ref_hawkeye/'SEAHAWK1_HAWKEYE.20221227T151350.L1C.nc.polymer.nc',
    "test_sites": [
        {
            "name": "site1",
            "roi": {"x": slice(0, 500), "y": slice(4700, 5200)},
            "poi": {"x": 300, "y": 300},   # Within roi
        },
        {
            "name": "site2",
            "roi": {"x": slice(0, 500), "y": slice(500, 1000)},
            "poi": {"x": 50, "y": 400},
        },
    ],
}


def test_hawkeye(request):
    l1 = Level1_NASA(makeL1C(level1A_hawkeye["path"])).isel(level1A_hawkeye["roi"])
    l2 = run_polymer_dataset(l1).compute()
    with xr.set_options(display_max_rows=100):
        print(l2)

    assert np.isfinite(l2.rho_w).all('bands').any()

    # Plot area
    l2.rho_w.sel(bands=488).plot(vmin=0, vmax=0.05)
    savefig(request)

    # Plot point of interest
    for varname in ['Ratm', 'rho_w', 'Rprime']:
        l2[varname].sel(level1A_hawkeye['poi']).plot(label=varname)
    plt.legend()
    plt.grid(True)
    savefig(request)


@pytest.mark.skipif(not level1C_hawkeye_ref["ref"].exists(),
                    reason="HawkEye reference product not available")
@pytest.mark.parametrize(
    "site",
    level1C_hawkeye_ref["test_sites"],
    ids=[s["name"] for s in level1C_hawkeye_ref["test_sites"]],
)
def test_hawkeye_ref(request, site):
    """
    Compare with a reference product, processed with an earlier version of the
    processing chain (no assertion on the differences: plots and statistics)
    """
    l2_ref = merge(xr.open_dataset(level1C_hawkeye_ref["ref"])).isel(site["roi"])

    l1 = Level1_NASA(level1C_hawkeye_ref["path"]).isel(site["roi"])
    l2 = run_polymer_dataset(l1, dem='zero').compute()

    ok = np.isfinite(l2_ref.rho_w).all('bands') & np.isfinite(l2.rho_w).all('bands')
    assert ok.any()
    print(f'valid: ref {float(np.isfinite(l2_ref.rho_w).all("bands").mean()):.3f}, '
          f'v5 {float(np.isfinite(l2.rho_w).all("bands").mean()):.3f}')
    for b in l2_ref.bands.values:
        a = l2_ref.rho_w.sel(bands=b).values[ok.values]
        c = l2.rho_w.sel(bands=b).values[ok.values]
        print(f'rho_w({b}): median ref {np.median(a):.4f}, v5 {np.median(c):.4f}, '
              f'median |diff| {np.median(np.abs(c - a)):.2e}')

    vmax = 0.1

    # Plot area
    for ds, title in [(l2, 'rho_w(488)'), (l2_ref, 'rho_w(488) (reference)')]:
        plt.figure()
        ds.rho_w.sel(bands=488).plot.imshow(vmin=0, vmax=vmax, origin='upper')
        plt.plot(site['poi']['x'], site['poi']['y'], 'r+', markersize=10)
        plt.title(title)
        savefig(request)

    # Plot point of interest
    plt.figure()
    for varname in ['Rtoa', 'Ratm', 'rho_r', 'rho_w', 'Rprime']:
        l2[varname].sel(site['poi']).plot(label=varname)
    l2_ref['rho_w'].sel(site['poi']).plot(label='rho_w (reference)', ls='--')
    plt.legend()
    plt.grid(True)
    savefig(request)
