"""
test_v4_v5, should be added to test_polymer (?)
"""

from pathlib import Path

import matplotlib.patches as patches
import numpy as np
import pytest
from core import env
from core.env import getdir
from core.files.fileutils import mdir
from core.monitor import Chrono
from core.tests import pytest_utils
from core.tests.graphics import xrimshow
from eoread import autodetect, olci
from eoread.common import timeit
from matplotlib import pyplot as plt

from polymer.level1 import Level1
from polymer.level1_olci import Level1_OLCI
from polymer.level2 import Level2, OutputExists
from polymer.level2_nc import Level2_NETCDF
from polymer.main import run_atm_corr
from polymer.main_v5 import run_polymer, run_polymer_dataset
from tests.common import diff, diff_flags, load_polymer, plot, plot_spectra, run_v4, run_v5
from tests.test_samples import sample
from tests.test_polymer import testcase

from . import conftest


def test_v4_v5(testcase, request):
    """
    Test non-regression from v4 to v5
    """

    v4 = run_v4(testcase)
    v5 = run_v5(testcase)

    for b in v5.bands.values:
        diff(v4.Rtoa.sel(bands=b), f'rho_toa({b}) v4',
             v5.Rtoa.sel(bands=b), f'rho_toa({b}) v5')
        conftest.savefig(request)
    
    # for varname in ['Rtoa', 'Rprime']:
    #     diff(v4[varname], f'{varname} v4',
    #          v5[varname], f'{varname} v5')
    #     conftest.savefig(request)

    # diff(v4.flags, 'bitmask v4',
    #         v5.flags, 'flags v5', percentile=0)
    # conftest.savefig(request)

    for _ in diff_flags(
        v4.flags,
        v5.flags,
        None, # v4.flags.description.split(","),
        v5.flags.flag_meanings.split(),
        plot=True
    ):
        conftest.savefig(request)
