"""
Polymer v5 on MDB (OC-DB Match-up Database) files: OLCI Level-1 windows
around AERONET-OC sites, compared with the in situ Rrs.
"""

import numpy as np
import pytest
from matplotlib import pyplot as plt

from eoread.flags import GenericFlags
from eoread.readers.olci import Level1_OLCI
from polymer.mdb import (OLCI_BANDS, extract_matchups, level1_mdb,
                         matchup_times, read_mdb, run_polymer_mdb)
from tests.conftest import savefig
from tests.test_samples import sample


@pytest.fixture(scope="module")
def file_mdb():
    return sample("LEVEL1_SAMPLE_MDB")


@pytest.fixture(scope="module")
def l2(file_mdb):
    return run_polymer_mdb(file_mdb)


def test_level1_mdb(file_mdb):
    mdb = read_mdb(file_mdb)
    t = matchup_times(mdb)
    ids = np.flatnonzero((t.year == t[0].year) & (t.month == t[0].month))
    l1 = level1_mdb(mdb, ids)
    nrows, ncols = mdb.sizes["rows"], mdb.sizes["columns"]

    assert dict(l1.sizes) == {"bands": 21, "y": len(ids)*nrows, "x": ncols}
    assert list(l1.bands.values) == OLCI_BANDS
    for name in ["Ltoa", "wav", "F0", "latitude", "longitude", "sza", "vza",
                 "saa", "vaa", "altitude", "horizontal_wind", "sea_level_pressure",
                 "total_column_ozone", "quality_flags"]:
        assert name in l1, name
    assert l1.attrs["sensor"] == "OLCI"
    assert l1.attrs["platform"] == "Sentinel-3B"

    # the windows are stacked along y, in the order of ids
    lat = mdb.satellite_latitude.values[ids]
    np.testing.assert_allclose(
        l1.latitude.values.reshape(len(ids), nrows, ncols), lat, rtol=1e-6)

    # per-column solar flux broadcast along the rows
    F0 = l1.F0.values.reshape(21, len(ids), nrows, ncols)
    np.testing.assert_allclose(F0[:, :, 0, :], F0[:, :, -1, :])

    # flags of the eoread OLCI reader: the site (Venise) is water
    land = Level1_OLCI.getflag(l1, GenericFlags.LAND).values
    centre = land.reshape(len(ids), nrows, ncols)[:, nrows//2, ncols//2]
    assert not centre.any()


def test_polymer_mdb(l2, file_mdb):
    mdb = read_mdb(file_mdb)
    assert dict(l2.sizes)["satellite_id"] == mdb.sizes["satellite_id"]
    assert l2.rho_w.dims == ("satellite_id", "rows", "columns", "bands")
    np.testing.assert_array_equal(l2.satellite_id.values, np.arange(mdb.sizes["satellite_id"]))
    # windows back at their match-up
    np.testing.assert_allclose(l2.latitude.values, mdb.satellite_latitude.values, rtol=1e-6)

    valid = (l2.flags.astype("int64") & 551) == 0
    assert float(valid.mean()) > 0.8   # some match-ups are partly cloudy (0.89 on the sample)
    centre = valid.isel(rows=l2.sizes["rows"]//2, columns=l2.sizes["columns"]//2)
    assert float(centre.mean()) > 0.8


def test_matchups(request, l2, file_mdb):
    """
    Comparison with the AERONET-OC Rrs (3x3 box at the window centre, all
    pixels valid, in situ within 1 hour)
    """
    mu = extract_matchups(l2, file_mdb)
    stats = {}
    for b in mu.bands.values:
        s, i = mu.Rrs_sat.sel(bands=b).values, mu.Rrs_insitu.sel(bands=b).values
        m = np.isfinite(s) & np.isfinite(i)
        if m.sum() < 3:
            continue
        stats[int(b)] = dict(
            N=int(m.sum()),
            bias=float(np.mean(s[m]-i[m])),
            mae=float(np.mean(np.abs(s[m]-i[m]))),
            rel=float(np.median((s[m]-i[m])/i[m])),
            r=float(np.corrcoef(s[m], i[m])[0, 1]),
        )
        print(f"{int(b)}: " + ", ".join(f"{k}={v:.4g}" for k, v in stats[int(b)].items()))

    # Figures
    fig, axs = plt.subplots(1, 2, figsize=(12, 5))
    for b, c in zip([412, 443, 490, 560, 665], ["C4", "C0", "C2", "C1", "C3"]):
        axs[0].plot(mu.Rrs_insitu.sel(bands=b), mu.Rrs_sat.sel(bands=b), ".", color=c,
                    label=f"{b} nm (N={stats[b]['N']}, bias {stats[b]['bias']:+.5f})")
    lim = [0, float(np.nanmax(mu.Rrs_insitu.sel(bands=[412, 443, 490, 560]))) * 1.1]
    axs[0].plot(lim, lim, "k-", lw=0.8)
    axs[0].set_xlim(lim); axs[0].set_ylim(lim)
    axs[0].set_xlabel("AERONET-OC Rrs (sr-1)"); axs[0].set_ylabel("Polymer Rrs (sr-1)")
    axs[0].legend(fontsize=8); axs[0].grid(alpha=0.3)
    ok = np.isfinite(mu.Rrs_sat).all("bands") & np.isfinite(mu.Rrs_insitu.sel(bands=[412, 443, 490, 560, 665])).all("bands")
    for i in np.flatnonzero(ok.values)[:8]:
        line, = axs[1].plot(mu.cwav, mu.Rrs_sat.isel(satellite_id=i), "-")
        axs[1].plot(mu.cwav, mu.Rrs_insitu.isel(satellite_id=i), "o", color=line.get_color(), ms=3)
    axs[1].set_xlim(400, 800); axs[1].grid(alpha=0.3)
    axs[1].set_title("Polymer (lines) vs AERONET-OC (dots)")
    savefig(request)

    for b in [443, 490, 560]:
        assert stats[b]["N"] >= 30
        assert abs(stats[b]["rel"]) < 0.15
        assert stats[b]["r"] > 0.85
