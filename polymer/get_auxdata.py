#!/usr/bin/env python

"""
Fetch the static auxiliary data files required by Polymer (look-up table, water
model tables, spectral response functions...).

The files are stored in the directory `polymer.params.dir_static`
(see README, section "Auxiliary data").

The files required by Polymer v5 are downloaded automatically on first use (when
instantiating `polymer.params.Params`). Running this module downloads all files,
including those only used by Polymer v4:

    python -m polymer.get_auxdata
"""

from pathlib import Path

from hygeos_core import log
from hygeos_core.network.download import download_url

URL_AUXDATA = "https://download.hygeos.com/POLYMER/auxdata/"

# Files required by Polymer v5
AUXDATA_V5 = [
    "generic/LUT.hdf",
    "common/morel_fq.dat",
    "common/AboveRrs_gCoef_w0.dat",
    "common/AboveRrs_gCoef_w10.dat",
    "common/AboveRrs_gCoef_w5.dat",
    "common/aph_bricaud_1995.txt",
    "common/aph_bricaud_1998.txt",
    "common/morel_buiteveld_bsw.txt",
    "common/palmer74.dat",
    "common/pope97.dat",
    "common/raman_westberry13.txt",
    "common/astarmin_average_2015_SLSTR.txt",
    "common/astarmin_average.txt",
    "common/Matsuoka11_aphy_Table1_JGR.csv",
    "common/k_oz.csv",
    "common/SOLAR_SPECTRUM_WMO_86",
    "common/vegetation.grass.avena.fatua.vswir.vh352.ucsb.asd.spectrum.txt",
    # Landsat8 OLI
    "oli/Ball_BA_RSR.v1.2.xlsx",
]

# Additional files only used by Polymer v4
AUXDATA_V4 = [
    "common/no2_climatology.hdf",
    "common/trop_f_no2_200m.hdf",
    # MERIS
    "meris/smile/v2/sun_spectral_flux_rr.txt",
    "meris/smile/v2/central_wavelen_rr.txt",
    "meris/smile/v2/sun_spectral_flux_fr.txt",
    "meris/smile/v2/central_wavelen_fr.txt",
    # MODIS
    "modisa/HMODISA_RSRs.txt",
    # SeaWiFS
    "seawifs/SeaWiFS_RSRs.txt",
    # VIIRSN
    "viirs/VIIRSN_IDPSv3_RSRs.txt",
    # MSI
    "msi/S2-SRF_COPE-GSEG-EOPG-TN-15-0007_3.0_S2A.csv",
    "msi/S2-SRF_COPE-GSEG-EOPG-TN-15-0007_3.0_S2B.csv",
    "msi/S2-SRF_COPE-GSEG-EOPG-TN-15-0007_3.0_S2C.csv",
]


def get_auxdata(
    files: list[str] | None = None,
    directory: Path | None = None,
    URL: str = URL_AUXDATA,
) -> list[Path]:
    """
    Download the auxiliary data files that are missing in `directory`.

    Args:
        files: list of files to download, relative to `URL` and `directory`.
            Defaults to all files (v5 and v4).
        directory: target directory, defaults to `polymer.params.dir_static`
        URL: base URL of the auxiliary data

    Returns:
        the list of downloaded files
    """
    if directory is None:
        from polymer.params import dir_static
        directory = dir_static
    if files is None:
        files = AUXDATA_V5 + AUXDATA_V4

    missing = [rpath for rpath in files if not (Path(directory) / rpath).exists()]
    if missing:
        log.info(f"Downloading {len(missing)} Polymer auxiliary data file(s) "
                 f"to {directory}")
    downloaded = []
    for rpath in missing:
        target_dir = (Path(directory) / rpath).parent
        target_dir.mkdir(parents=True, exist_ok=True)
        # the lock timeout lets concurrent processes wait for each other's download
        downloaded.append(download_url(URL + rpath, target_dir, lock_timeout=600))

    return downloaded


if __name__ == "__main__":
    get_auxdata()
