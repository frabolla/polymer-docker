"""
Uncertainties in polymer v5 (TOA uncertainty model from Ltyp/sigma_typ)
"""

from pathlib import Path

import numpy as np
import pytest
from core import env
from eoread.autodetect import Level1
from eotools.units import convert

from polymer.main_v5 import run_polymer_dataset
from polymer.params import Params
from tests.testcases import TESTCASES

# 100x100 regions of valid water pixels in the samples of test_v4_v5
ROIS = {
    "OLCI": {"x": slice(250, 350), "y": slice(3700, 3800)},
    "MSI": {"x": slice(1000, 1100), "y": slice(500, 600)},
    "MODIS": {"x": slice(570, 670), "y": slice(690, 790)},
    "VIIRS": {"x": slice(1190, 1290), "y": slice(1290, 1390)},
    "MERIS_N1": {"x": slice(820, 920), "y": slice(11370, 11470)},
    "MERIS_SAFE": {"x": slice(250, 350), "y": slice(8750, 8850)},
}


@pytest.mark.parametrize("name", list(ROIS))
def test_uncertainties(name):
    tc = TESTCASES[name]
    level1 = Path(env.getvar(tc["sample"]))
    if (level1/level1.name).is_dir():
        level1 = level1/level1.name
    ds = tc["v5_reader"](level1) if "v5_reader" in tc else Level1(level1)

    l2 = run_polymer_dataset(
        ds.isel(ROIS[name]), dem="zero", uncertainties=True, outputs="all"
    ).compute()

    assert np.isfinite(l2.rho_w).all("bands").mean() > 0.9
    assert np.isfinite(l2.rho_w_unc).all("bands").mean() > 0.9

    # Rtoa relative uncertainty: sigma_typ/sqrt(Ltyp*Ltoa) (SNR at Ltyp)
    params = Params(ds.attrs["sensor"], platform=ds.attrs.get("platform"))
    for b in [b for b in l2.bands.values if b in params.Ltyp]:
        F0 = convert(l2.F0.sel(bands=b), "W/m^2/um")
        Ltoa = l2.Rtoa.sel(bands=b)*F0*l2.mus/np.pi
        rel = np.sqrt(l2.Rtoa_var.sel(bands=b))/l2.Rtoa.sel(bands=b)
        expected = params.sigma_typ[b]/np.sqrt(params.Ltyp[b]*Ltoa)
        assert np.allclose(rel, expected, rtol=1e-3, equal_nan=True)
