#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
Examples of Polymer processing

The Level1 products are read with eoread: the reader is selected from the
product name. The processing parameters (see polymer.params.Params) are passed
as keyword arguments.
"""

from pathlib import Path

from polymer.main import read_level1, run_polymer, run_polymer_dataset


def example_olci():
    """
    Sentinel-3 OLCI processing

    The Level1 is the uncompressed product folder. The output file is written
    to `dir_out`, and named after the Level1 product (with extension `ext`).
    """
    run_polymer(
        'S3A_OL_1_EFR____20160720T093226_20160720T093526_20241003T153523_0179_006_307_1980_MAR_R_NT_004.SEN3',
        dir_out='/path/to/level2/',
        multiprocessing=-1,  # one thread per CPU core (0: single-threaded)
    )


def example_msi():
    """
    Sentinel-2 MSI processing, on a region of interest

    `level1_kwargs` are passed to the eoread reader: here, resampling to 20 m
    (default: 10 m)
    """
    run_polymer(
        'S2B_MSIL1C_20250320T104639_N0511_R051_T31UDS_20250320T142408.SAFE',
        file_out='/path/to/level2/output.nc',  # explicit output file name
        level1_kwargs={'resolution': 20},
        roi={'y': slice(0, 1000), 'x': slice(0, 1000)},  # in pixels
        if_exists='overwrite',  # or "skip", "backup", "error" (default)
    )


def example_modis():
    """
    MODIS processing, including some custom parameters and output variables

    The NASA Level1C products (MODIS, SeaWiFS, VIIRS, see README.md) are read
    with the eoread reader Level1_NASA, and passed to run_polymer as a dataset.
    """
    from eoread.readers.nasa import Level1_NASA
    run_polymer(
        Level1_NASA('A2008106124500.L1C'),
        dir_out='/path/to/level2/',
        # processing parameters (see polymer.params.Params)
        dem='copernicus',  # altitude from the Copernicus DEM (not in the Level1C)
        thres_Rcloud=0.1,
        calib=None,  # deactivate the vicarious calibration
        # output variables: tags "level2" (default), "ancillary", "geometry", "debug"
        outputs_tags=['level2', 'ancillary'],
        split_bands=False,  # spectral variables as 3D variables (rho_w)
    )


def example_ancillary_era5():
    """
    Use ERA5 ancillary data, instead of the default (NASA ancillary data, or the
    meteorological data embedded in the MERIS and OLCI products)

    Requires the cdsapi module and a CDS API key.
    """
    from eoread.ancillary.era5 import ERA5
    run_polymer(
        'S2B_MSIL1C_20250320T104639_N0511_R051_T31UDS_20250320T142408.SAFE',
        dir_out='/path/to/level2/',
        ancillary=ERA5(),
    )


def example_dataset():
    """
    Process a Level1 dataset in memory (xarray), without writing an output file

    The processing is lazy (dask): the results are computed when accessed.
    """
    import matplotlib.pyplot as plt

    l1 = read_level1('S3A_OL_1_EFR____[...].SEN3')
    l1 = l1.isel(y=slice(1000, 1100), x=slice(1000, 1100))
    l2 = run_polymer_dataset(l1, outputs='tags', outputs_tags=['level2'])

    # spectrum of the pixel at (0, 0)
    px = dict(y=0, x=0)
    rho_w = l2.rho_w.isel(px).compute()
    cwav = l2.cwav.isel(px) if 'y' in l2.cwav.dims else l2.cwav
    plt.plot(cwav, rho_w, '.-')
    plt.xlabel('Wavelength (nm)')
    plt.ylabel('Water reflectance')
    plt.show()


def example_batch_processing():
    """
    Batch processing of Sentinel-3 OLCI: the products already processed are skipped
    """
    for filename in sorted(Path('/path/to/level1/').glob('S3*.SEN3')):
        run_polymer(filename, dir_out='/path/to/level2/', if_exists='skip')


def example_mdb():
    """
    Processing of an OC-DB match-up database file (OLCI), and extraction of the
    match-ups
    """
    from polymer.mdb import run_polymer_mdb, extract_matchups
    l2 = run_polymer_mdb('MDB_S3B_OLCI_L1_AERONET_Venise.nc')
    return extract_matchups(l2, 'MDB_S3B_OLCI_L1_AERONET_Venise.nc')


if __name__ == "__main__":
    example_olci()
