"""
Uncertainties in polymer v5

The TOA uncertainty (Rtoa_var) is checked against the sensor noise model:
SNR at Ltyp (Ltyp/sigma_typ in Params), or the OCI SNR table for PACE.
"""

import numpy as np
import pytest
from eotools.units import convert

from polymer.main_v5 import run_polymer_dataset
from polymer.params import Params
from polymer.uncertainties import TOA_Uncertainties_PACE
from tests.testcases import get_testcase, read_v5

# 100x100 regions with water pixels in the samples of tests/testcases.py
ROIS = {
    "OLCI": {"x": slice(250, 350), "y": slice(3700, 3800)},
    "MSI": {"x": slice(1000, 1100), "y": slice(500, 600)},
    "MODIS": {"x": slice(570, 670), "y": slice(690, 790)},
    "VIIRSN": {"x": slice(1190, 1290), "y": slice(1290, 1390)},
    "VIIRSJ1": {"x": slice(1900, 2000), "y": slice(3000, 3100)},
    "VIIRSJ2": {"x": slice(1400, 1500), "y": slice(1450, 1550)},
    "MERIS_N1": {"x": slice(820, 920), "y": slice(11370, 11470)},
    "MERIS_SAFE": {"x": slice(250, 350), "y": slice(8750, 8850)},
    # Antarctic scene: mostly ice and clouds, with some open water
    "PACE_OCI": {"x": slice(800, 900), "y": slice(1600, 1700)},
}


@pytest.mark.parametrize("name", list(ROIS))
def test_uncertainties(name):
    tc = get_testcase(name)
    ds = read_v5(tc)

    l2 = run_polymer_dataset(
        ds.isel(ROIS[name]), dem="zero", uncertainties=True, outputs="all"
    ).compute()

    # some water pixels, with an uncertainty where rho_w is valid
    # (a few pixels have NaN in some bands: the covariance of the marine
    # parameters estimated around the minimum is not always positive-definite,
    # e.g. 7 of 9988 MODIS pixels)
    valid = np.isfinite(l2.rho_w).all("bands")
    assert valid.any()
    assert np.isfinite(l2.rho_w_unc).all("bands").values[valid.values].mean() > 0.999

    # Rtoa relative uncertainty vs the sensor noise model (L in W/m²/sr/µm)
    F0 = convert(l2.F0, "W/m^2/um")
    Ltoa = l2.Rtoa*F0*l2.mus/np.pi
    rel = np.sqrt(l2.Rtoa_var)/l2.Rtoa
    if name == "PACE_OCI":
        # SNR = L/sqrt(c1 + c2*L)
        model = TOA_Uncertainties_PACE(l2)
        expected = np.sqrt(model.c1 + model.c2*Ltoa)/Ltoa
        assert np.allclose(rel, expected, rtol=1e-3, equal_nan=True)
    else:
        # SNR at Ltyp: sigma_typ/sqrt(Ltyp*Ltoa)
        params = Params(ds.attrs["sensor"], platform=ds.attrs.get("platform"))
        bands = [b for b in l2.bands.values if b in params.Ltyp]
        assert bands
        for b in bands:
            expected = params.sigma_typ[b]/np.sqrt(params.Ltyp[b]*Ltoa.sel(bands=b))
            assert np.allclose(rel.sel(bands=b), expected, rtol=1e-3, equal_nan=True)
