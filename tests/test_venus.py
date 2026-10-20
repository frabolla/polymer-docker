"""
Venµs processing for CNES
"""


from pathlib import Path
from typing import Dict
from core.tests.pytest_utils import parametrize_dict
from matplotlib import pyplot as plt
import numpy as np
import pytest
from eoread.venus import Level1_VENUS
from polymer.main_v5 import run_polymer_dataset

from . import conftest


root = Path("/mnt/ceph/data/VENUS/")
level1_brest = root/"VENUS-XS_20231027-110043-000_L1C_BREST_D_V3-1"
level1_vilaine = root/"VENUS-XS_20230116-112657-000_L1C_VILAINE_C_V3-1"
level1_saloum = root/"VENUS-XS_20231125-110808-000_L1C_SALOUM_C_V3-1"
level1_martinique_1 = root/"VENUS-XS_20230922-142812-000_L1C_MARTINIQ_C_V3-1"
level1_martinique_2 = root/"VENUS-XS_20231119-142100-000_L1C_MARTINIQ_D_V3-1"

testcases = {
    'VILAINE-GLOBAL': {
        'level1': level1_vilaine,
        'roi': {'x': slice(None, None, 10), 'y': slice(None, None, 10)},
    },
    'VILAINE-ZOOM': {
        'level1': level1_vilaine,
        'roi': {'x': slice(6000, 8200, 2), 'y': slice(1500, 3000, 2)},
        'px': {'x': 500, 'y': 500},
    },
    'BREST-GLOBAL': {
        'level1': level1_brest,
        'roi': {'x': slice(None, None, 10), 'y': slice(None, None, 10)},
    },
    'BREST-ZOOM': {
        'level1': level1_brest,
        'roi': {'x': slice(7000, 8000, 5), 'y': slice(2500, 5500, 5)},
        'px': {'x': 100, 'y': 300},
    },
    'SALOUM-GLOBAL': {
        'level1': level1_saloum,
        'roi': {'x': slice(None, None, 10), 'y': slice(None, None, 10)},
    },
    'SALOUM-ZOOM': {
        'level1': level1_saloum,
        'roi': {'x': slice(8000, 10000, 2), 'y': slice(1000, 4000, 2)},
        'px': {'x': 200, 'y': 500},
        # no water in the GSW land mask over this area (narrow channels)
        'water': False,
    },
    'MARTINIQUE1-GLOBAL': {
        'level1': level1_martinique_1,
        'roi': {'x': slice(None, None, 10), 'y': slice(None, None, 10)},
    },
    'MARTINIQUE1-ZOOM1': {
        'level1': level1_martinique_1,
        'roi': {'x': slice(5200, 7000, 1), 'y': slice(9000, 10400, 1)},
        'px': {'x': 300, 'y': 900},
    },
    'MARTINIQUE1-ZOOM2': {
        'level1': level1_martinique_1,
        'roi': {'x': slice(6000, 8000, 2), 'y': slice(4000, 5000, 2)},
    },
    'MARTINIQUE2-GLOBAL': {
        'level1': level1_martinique_2,
        'roi': {'x': slice(None, None, 10), 'y': slice(None, None, 10)},
    },
    'MARTINIQUE2-ZOOM1': {
        'level1': level1_martinique_2,
        'roi': {'x': slice(6000, 8000, 3), 'y': slice(5000, 6000, 3)},
    },

}


@pytest.mark.parametrize('testcase', **parametrize_dict(testcases))
def test_venus_v5(request, testcase: Dict):
    ds = Level1_VENUS(testcase['level1'])
    ds = ds.isel(testcase['roi'])

    ds = run_polymer_dataset(ds)
    
    # Trigger the compute
    print(ds)
    ds = ds[[
        'Rtoa',
        'latitude',
        'longitude',
        'horizontal_wind',
        'total_column_ozone',
        'Rprime',
        'Ratm',
        'Rgli',
        'rho_gc',
        'rho_w',
        ]].compute(scheduler='sync')

    # some water pixels are processed, with plausible reflectances
    valid = np.isfinite(ds.rho_w).all('bands')
    if testcase.get('water', True):
        assert valid.any()
        assert 0 < float(ds.rho_w.sel(bands=555).where(valid).median()) < 0.15
    else:
        assert not valid.any()

    for desc, data, kwargs in [
        ('Rtoa865', ds.Rtoa.sel(bands=865), {'vmin': 0, 'vmax': 0.2}),
        ('rho_w_443', ds.rho_w.sel(bands=443), {'vmin': 0, 'vmax': 0.08}),
        ('rho_w_555', ds.rho_w.sel(bands=555), {'vmin': 0, 'vmax': 0.08}),
        ('rho_w_667', ds.rho_w.sel(bands=667), {'vmin': 0, 'vmax': 0.05}),
        ]:
        plt.figure(figsize=plt.figaspect(data))
        data.plot.imshow(origin="upper",
                         cmap='viridis',
                         **kwargs)
        if 'px' in testcase:
            plt.plot([testcase['px']['x']], [testcase['px']['y']], 'r+')
        plt.title(desc)
        conftest.savefig(request, dpi=200)
    
    if 'px' in testcase:
        plt.figure()
        px = ds.isel(testcase['px'])
        for varname in [
            'Rtoa',
            'rho_gc',
            'Rprime',
            'rho_w',
            'Ratm',
            ]:
            px[varname].plot(label=varname)
        plt.axis(xmin=400, xmax=800, ymin=-0.15, ymax=0.25)
        plt.legend()
        plt.grid(True)
        conftest.savefig(request)

