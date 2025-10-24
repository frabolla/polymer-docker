"""
Polymer v5 processing of the EUMETSAT OC-DB Match-up Database (MDB) files

https://ocdb.eumetsat.int/docs/ocdb-MDB-user-manual.html

An MDB file contains, for each match-up (dimension `satellite_id`), a window
of `rows` x `columns` pixels of an OLCI Level-1 (EFR) product around an in situ
site, and the in situ measurements (AERONET-OC) within +/- 24 hours.

    >>> from polymer.mdb import run_polymer_mdb, extract_matchups  # doctest: +SKIP
    >>> l2 = run_polymer_mdb('MDB_S3B_OLCI_L1_AERONET_Venise.nc')   # doctest: +SKIP
    >>> mu = extract_matchups(l2, 'MDB_S3B_OLCI_L1_AERONET_Venise.nc')  # doctest: +SKIP

The match-up windows are stacked along `y` and processed as an OLCI Level-1
dataset, in the format of the eoread OLCI reader (eoread.readers.olci), so that
the OLCI defaults of Polymer apply (band set, vicarious calibration, embedded
meteorological data).
"""

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from polymer.main_v5 import run_polymer_dataset
from polymer.params import Params

OLCI_BANDS = [f'Oa{i:02d}' for i in range(1, 22)]

# Nominal central wavelengths of the OLCI bands (as eoread.readers.olci)
OLCI_CWAV = [400., 412.5, 442.5, 490., 510., 560., 620., 665., 673.75, 681.25,
             708.75, 753.75, 761.25, 764.375, 767.5, 778.75, 865., 885., 900.,
             940., 1020.]

PLATFORMS = {'S3A': 'Sentinel-3A', 'S3B': 'Sentinel-3B'}
SRF_GETTER_ARG = {'Sentinel-3A': 'sentinel3_1_olci',
                  'Sentinel-3B': 'sentinel3_2_olci'}

# The in situ variables use an undeclared fill value (~9.97e36)
FILL_THRESHOLD = 1e30


def read_mdb(filename: Path | str) -> xr.Dataset:
    """
    Read an MDB file (all variables in memory), with the undeclared fill values
    of the floating point variables replaced by NaN.
    """
    ds = xr.open_dataset(filename, decode_times=False).load()
    for name, var in ds.data_vars.items():
        if np.issubdtype(var.dtype, np.floating):
            ds[name] = var.where(np.abs(var) < FILL_THRESHOLD)
    sensor = ds.attrs.get('sensor', '').lower()
    if sensor != 'olci':
        raise NotImplementedError(f'MDB sensor {sensor!r} is not supported (OLCI only)')
    ds.attrs['filename'] = str(filename)
    return ds


def matchup_times(mdb: xr.Dataset) -> pd.DatetimeIndex:
    """Acquisition time (UTC) of each match-up"""
    return pd.to_datetime(mdb.satellite_time.values, unit='s', utc=True)


def level1_mdb(mdb: xr.Dataset, ids=None, chunks: int | None = None) -> xr.Dataset:
    """
    Level-1 dataset of the match-ups `ids` (indices along `satellite_id`, all
    match-ups by default), in the format of eoread.readers.olci.Level1_OLCI.

    The windows (rows x columns) are stacked along `y`: match-up `ids[i]`
    occupies the lines i*rows to (i+1)*rows-1. The `datetime` attribute is
    the mean acquisition time of the match-ups (it is used to select the month
    of the NO2 climatology: process the match-ups of a single month together,
    see `run_polymer_mdb`).

    chunks: number of lines of each dask chunk (default: 4 windows)
    """
    if ids is None:
        ids = np.arange(mdb.sizes['satellite_id'])
    ids = np.atleast_1d(ids)
    sub = mdb.isel(satellite_id=ids)
    n, nrows, ncols = len(ids), mdb.sizes['rows'], mdb.sizes['columns']

    def window(name, dtype='float32') -> xr.DataArray:
        # (satellite_id, rows, columns) -> (y, x)
        data = sub[name].values.reshape(n*nrows, ncols).astype(dtype)
        return xr.DataArray(data, dims=('y', 'x'), attrs=sub[name].attrs)

    def per_column(name) -> xr.DataArray:
        # (satellite_id, satellite_bands, columns) -> (bands, y, x)
        data = np.repeat(sub[name].values[:, :, None, :], nrows, axis=2)  # (n, bands, rows, columns)
        data = data.transpose(1, 0, 2, 3).reshape(len(OLCI_BANDS), n*nrows, ncols)
        return xr.DataArray(data.astype('float32'), dims=('bands', 'y', 'x'),
                            attrs=sub[name].attrs)

    ds = xr.Dataset()

    # TOA radiance
    ds['Ltoa'] = xr.concat(
        [window(f'satellite_{b}_radiance') for b in OLCI_BANDS], dim='bands')
    ds['Ltoa'].attrs['units'] = 'mW.m-2.sr-1.nm-1'

    # Geolocation and geometry
    for name_mdb, name in [('satellite_latitude', 'latitude'),
                           ('satellite_longitude', 'longitude'),
                           ('satellite_altitude', 'altitude'),
                           ('satellite_SZA', 'sza'),
                           ('satellite_SAA', 'saa'),
                           ('satellite_OZA', 'vza'),
                           ('satellite_OAA', 'vaa')]:
        ds[name] = window(name_mdb)

    # Meteorological data (ECMWF, from the OLCI tie points)
    wind = sub.satellite_horizontal_wind.values
    ds['horizontal_wind'] = xr.DataArray(
        np.sqrt(wind[..., 0]**2 + wind[..., 1]**2).reshape(n*nrows, ncols).astype('float32'),
        dims=('y', 'x'), attrs={'units': 'm.s-1'})
    for name_mdb, name in [('satellite_sea_level_pressure', 'sea_level_pressure'),
                           ('satellite_humidity', 'humidity'),
                           ('satellite_total_ozone', 'total_column_ozone'),
                           ('satellite_total_columnar_water_vapour', 'total_columnar_water_vapour')]:
        ds[name] = window(name_mdb)
    for name in ['total_column_ozone', 'total_columnar_water_vapour']:
        ds[name].attrs['units'] = 'kg.m-2'   # 'Kg.m-2' in the MDB

    # Spectral characterisation, per column of the window (detector), as the
    # per-pixel variables of the OLCI reader
    ds['wav'] = per_column('satellite_lambda0')
    ds['wav'].attrs['units'] = 'nm'
    ds['F0'] = per_column('satellite_solar_flux')    # seasonally corrected
    ds['F0'].attrs['units'] = 'mW.m-2.nm-1'

    # Flags
    ds['quality_flags'] = window('satellite_quality_flags', dtype='uint32')
    ds['detector_index'] = window('satellite_detector_index', dtype='int16')

    ds = ds.assign_coords(
        bands=OLCI_BANDS,
        cwav=('bands', np.array(OLCI_CWAV, dtype='float64')),
        y=np.arange(n*nrows), x=np.arange(ncols),
    )
    ds = ds.transpose('bands', 'y', 'x')
    ds = ds.chunk({'bands': -1, 'y': chunks or 4*nrows, 'x': -1})

    platform = PLATFORMS[mdb.attrs['satellite']]
    t = matchup_times(mdb)[ids]
    ds.attrs.update({
        'sensor': 'OLCI',
        'platform': platform,
        'product_name': Path(mdb.attrs['filename']).name,
        'datetime': (t[0] + (t - t[0]).mean()).isoformat(),
        'resolution': 300,
        '_flag_reader': 'eoread.readers.olci.Level1_OLCI',
        '_srf_getter': 'eotools.srf.get_SRF_olci',
        '_srf_getter_arg': SRF_GETTER_ARG[platform],
        'mdb_satellite_id': ids.tolist(),
        'mdb_rows': nrows,
    })
    return ds


def unstack_windows(l2: xr.Dataset, ids, nrows: int) -> xr.Dataset:
    """
    Reverse the stacking of `level1_mdb`: (y, x) -> (satellite_id, rows, columns)
    """
    ids = np.atleast_1d(ids)
    out = xr.Dataset(attrs=l2.attrs)
    for name, var in l2.data_vars.items():
        name = str(name)   # plain str (the processors name their outputs with Var)
        if 'y' not in var.dims:
            out[name] = var
            continue
        var = var.transpose('y', 'x', ...)
        data = np.asarray(var.values)
        data = data.reshape(len(ids), nrows, *data.shape[1:])
        out[name] = xr.DataArray(
            data, dims=('satellite_id', 'rows', 'columns', *var.dims[2:]),
            attrs=var.attrs)
    out = out.assign_coords(satellite_id=ids)
    if 'bands' in l2.coords:
        out = out.assign_coords(bands=l2.bands.values)
    return out


def run_polymer_mdb(filename: Path | str, group: str = 'month', **kwargs) -> xr.Dataset:
    """
    Process all the match-ups of an MDB file with Polymer v5.

    The match-ups are processed in groups (one Polymer run per group), with
    the mean acquisition time of the group as `datetime`:
        - 'month' (default): the match-ups of the same month (the NO2
          climatology is monthly)
        - 'matchup': one run per match-up (slower)
        - 'all': a single run

    kwargs are passed to `run_polymer_dataset` (Polymer parameters, and the
    output selection, by default the level2 outputs).

    Returns a Level-2 dataset with dimensions (satellite_id, rows, columns,
    bands), with the acquisition time of each match-up (`satellite_time`).
    """
    mdb = read_mdb(filename)
    nrows = mdb.sizes['rows']
    times = matchup_times(mdb)
    if group == 'month':
        keys = [f'{t.year}-{t.month:02d}' for t in times]
    elif group == 'matchup':
        keys = list(range(len(times)))
    elif group == 'all':
        keys = [0]*len(times)
    else:
        raise ValueError(group)
    kwargs.setdefault('outputs', 'tags')
    kwargs.setdefault('outputs_tags', ['level2'])

    results = []
    for key in dict.fromkeys(keys):
        ids = np.array([i for i, k in enumerate(keys) if k == key])
        l1 = level1_mdb(mdb, ids)
        l2 = run_polymer_dataset(l1, **kwargs).compute(scheduler='sync')
        results.append(unstack_windows(l2, ids, nrows))

    l2 = xr.concat(results, dim='satellite_id', combine_attrs='drop_conflicts')
    l2 = l2.sortby('satellite_id')
    l2['satellite_time'] = ('satellite_id', mdb.satellite_time.values[l2.satellite_id.values])
    l2['satellite_time'].attrs = mdb.satellite_time.attrs
    l2.attrs.update({'mdb_file': Path(filename).name, 'mdb_group': group})
    for name in ['mdb_satellite_id', 'datetime', 'product_name']:
        l2.attrs.pop(name, None)
    # boolean parameters as strings (netCDF attributes), as in the Polymer
    # output files
    l2.attrs.update({k: str(v) for k, v in l2.attrs.items()
                     if isinstance(v, (bool, np.bool_))})
    return l2


def extract_matchups(
    l2: xr.Dataset,
    mdb: xr.Dataset | Path | str,
    half_window: int = 1,
    max_dt: float = 3600.,
    bitmask: int = 551,
) -> xr.Dataset:
    """
    Pair the Polymer Rrs (rho_w/pi) at the window centre with the in situ Rrs
    of the MDB.

    half_window: the satellite value is the median of the valid pixels in a
        (2*half_window+1)^2 box at the window centre; the match-up is kept only
        if all pixels of the box are valid (flags & bitmask == 0)
    max_dt: maximum time difference between the satellite and the in situ
        measurement (s); the closest in situ measurement is used

    Returns a dataset with dimensions (satellite_id, bands) with the variables
    Rrs_sat, Rrs_insitu, and the time difference dt (s). Match-ups that do
    not pass the criteria are NaN.
    """
    if not isinstance(mdb, xr.Dataset):
        mdb = read_mdb(mdb)
    mdb = mdb.isel(satellite_id=l2.satellite_id.values)
    cy, cx = mdb.sizes['rows']//2, mdb.sizes['columns']//2
    box = dict(rows=slice(cy-half_window, cy+half_window+1),
               columns=slice(cx-half_window, cx+half_window+1))

    # satellite
    flags = l2.flags.isel(box).astype('int64')
    valid_box = ((flags & bitmask) == 0).all(('rows', 'columns'))
    rho_w = l2.rho_w.isel(box)
    Rrs_sat = (rho_w/np.pi).median(('rows', 'columns')).where(valid_box)

    # in situ: closest measurement in time, for the OLCI band of each Polymer
    # band (Polymer labels the OLCI bands Oa01...Oa21 with params.bands_l1)
    labels = list(Params('OLCI').bands_l1)
    iband = [labels.index(int(b)) for b in Rrs_sat.bands.values]
    dt = mdb.time_difference.fillna(np.inf)
    i_closest = dt.argmin('insitu_id')
    dt_closest = dt.isel(insitu_id=i_closest).where(lambda x: np.isfinite(x))
    Rrs_insitu = xr.concat(
        [mdb[f'insitu_{OLCI_BANDS[i]}_Rrs'].isel(insitu_id=i_closest) for i in iband],
        dim='bands').assign_coords(bands=Rrs_sat.bands.values)
    Rrs_insitu = Rrs_insitu.where(dt_closest <= max_dt)

    out = xr.Dataset({
        'Rrs_sat': Rrs_sat.where(dt_closest <= max_dt),
        'Rrs_insitu': Rrs_insitu.transpose(*Rrs_sat.dims),
        'dt': dt_closest,
        'valid_box': valid_box,
    })
    out['cwav'] = ('bands', [OLCI_CWAV[i] for i in iband])
    return out
